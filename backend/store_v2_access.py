"""Declarative AccessPlan signed snapshots and Sanbao desktop AccessReceipt pairing (TKT-09 Part 2).

Security boundaries (ADR-006 & SPEC-02 §3):
  - Web track (`/api/store/v1/access-plans*`): Session + CSRF + X-Billing-Account.
    Issues immutable zero-credential HMAC-SHA256 signed plans (`AP-YYYYMMDD-XXXX`) and
    reads latest host receipt status. Physically contains ZERO endpoints or helpers that
    self-sign or mutate `StoreAccessReceipt` from the Web track.
  - Desktop track (`/api/desktop/store/access-plans/*` via `desktop_store.py`):
    Exclusively authenticated by Logto Bearer JWT (`scope=desktop.store`) + `X-Billing-Account`
    (never reads Django Web session). Enforces tenant equality (`403 ACCOUNT_MISMATCH`),
    digest/signature verification (`422 PLAN_DIGEST_MISMATCH`), idempotency, and
    `partial_blocked` lock whenever any required (`all`) component is not `succeeded`.
"""

from __future__ import annotations

from datetime import datetime, timedelta, timezone as dt_timezone
import hashlib
import json
import re
import secrets
from typing import Any
import uuid

from django.conf import settings
from django.db import IntegrityError, transaction
from django.http import HttpRequest, JsonResponse
from django.utils import timezone
from django.utils.crypto import constant_time_compare, salted_hmac
from django.views.decorators.debug import sensitive_variables

from . import store_catalog, store_runs
from .desktop_governance.models import ConnectorConnection, KnowledgeBase, WorkflowRef
from .http import error
from .models import (
    AuditEvent,
    BillingAccount,
    Membership,
    StoreAccessPlan,
    StoreAccessReceipt,
    StoreApiKey,
)
from .store_operating_scope import (
    OperatingScopeValidationError,
    canonical_scope_hash,
    serialize_operating_scope,
    validate_operating_scope,
)
from .store_runs import _code
from .store_skill_tier_policy import enforce_skill_tier_response
from .store_v2_registry import REGISTRY_BY_SLUG, SOLUTION_BUNDLE_BY_SLUG, resolve_registry_slug
from .store_v2_serializers import seller_json_response
from .store_v2_supply_admission import get_active_published_candidate, latest_candidate_by_slug
from .store_v2_trial_remote import parse_json_object, resolve_tenant_member
from .store_v2_wave2_bundles import (
    build_artifact_delivery_descriptor,
    build_wave2_component_artifact,
    resolve_desktop_wire_seat_id,
)

PLAN_TTL = timedelta(hours=24)
CLAIM_TICKET_TTL = timedelta(minutes=5)
CLAIM_PENDING_TIMEOUT = timedelta(minutes=15)
MAX_PLAN_ITEMS = 64
SIGNING_KEY_ID = 'sage-store-ap-k1'
SIGNING_DOMAIN = 'sage-store-access-plan-v1'

ALLOWED_PLAN_KINDS: frozenset[str] = frozenset({'initial', 'upgrade', 'scope_change'})
ALLOWED_ITEM_RECEIPT_STATES: frozenset[str] = frozenset({'succeeded', 'failed', 'pending', 'unknown'})
_PLAN_CODE_RE = re.compile(r'^AP-\d{8}-[A-Z0-9]{4,8}$')

_SANBAO_BUCKET_MAP: dict[str, tuple[str, str]] = {
    'workflow': ('工作流', 'workflow'),
    'workbench': ('专家', 'specialist_workbench'),
    'knowledge_base': ('知识中心', 'knowledge_base'),
    'extension_package': ('扩展', 'extension_package'),
    'tool_service': ('扩展', 'connector'),
    'skill': ('扩展', 'skill'),
}


def _json_err(request: HttpRequest, code: str, status: int, message: str, **extra: Any) -> JsonResponse:
    req_id = str(getattr(request, 'request_id', uuid.uuid4()))
    resp = JsonResponse({'error': {'code': code, 'message': message, **extra}, 'request_id': req_id}, status=status)
    resp['Cache-Control'] = 'no-store'
    return resp


def _canonical_json_bytes(payload: dict[str, Any]) -> bytes:
    return json.dumps(payload, sort_keys=True, separators=(',', ':'), ensure_ascii=False).encode('utf-8')


def sign_access_plan_payload(payload: dict[str, Any]) -> tuple[str, str]:
    """Return (payload_sha256, hmac_sha256_signature) over canonical JSON bytes."""
    raw = _canonical_json_bytes(payload)
    digest = hashlib.sha256(raw).hexdigest()
    sig = salted_hmac(SIGNING_DOMAIN, raw, algorithm='sha256').hexdigest()
    return digest, sig


def verify_access_plan_signature(payload: dict[str, Any], expected_signature: str) -> bool:
    _, computed = sign_access_plan_payload(payload)
    return constant_time_compare(computed, expected_signature)


def _sanbao_bucket_for_kind(asset_kind: str) -> tuple[str, str]:
    return _SANBAO_BUCKET_MAP.get(asset_kind, ('扩展', asset_kind))


_EXPLICIT_GAP_INTERFACE_RE = re.compile(r'^gap-[a-z0-9-]+-v[0-9]+(?:\.[0-9]+)*$')


def _expand_plan_items(
    raw_selection: Any,
) -> tuple[list[dict[str, Any]] | None, tuple[str, int, str] | None]:
    """Validate selected items, enforce read_only tier, and expand dependencies.all closure."""
    if not isinstance(raw_selection, list) or not (1 <= len(raw_selection) <= MAX_PLAN_ITEMS):
        return None, ('INVALID_REQUEST', 422, f'selected_slugs 须为 1..{MAX_PLAN_ITEMS} 项非空列表。')

    latest_cands = latest_candidate_by_slug()
    published_cands = {k: v for k, v in latest_cands.items() if v.admission_state == 'published'}

    ordered_slugs: list[str] = []
    optional_bundle_slugs: list[str] = []
    automation_slugs: set[str] = set()
    explicit_set: set[str] = set()

    def _register_canonical_slug(canonical: str, *, enable_auto: bool) -> tuple[str, int, str] | None:
        entry = REGISTRY_BY_SLUG[canonical]
        cand = published_cands.get(canonical)
        eff_engine_iface = (
            cand.engine_interface_version if cand is not None else entry['versions']['engine_interface_version']
        )
        if entry['static_supply_state'] == 'explicit_gap' and cand is None:
            return ('EXPLICIT_GAP_NOT_MOUNTABLE', 422, f'资产 {canonical} 属于显式供给缺口，暂不支持生成挂载计划，请前往缺口反馈。')
        if _EXPLICIT_GAP_INTERFACE_RE.fullmatch(eff_engine_iface):
            return ('OFFICIAL_REVIEW_PUBLISH_REQUIRED', 409, f'资产 {canonical} 属于显式供给缺口或未发布，暂不支持生成挂载计划，请前往缺口反馈。')
        if canonical not in explicit_set:
            explicit_set.add(canonical)
            ordered_slugs.append(canonical)
        if enable_auto and entry['asset_kind'] == 'workflow':
            automation_slugs.add(canonical)
        return None

    for raw_item in raw_selection:
        if isinstance(raw_item, str):
            raw_slug, req_tier, enable_auto = raw_item, 'read_only', False
        elif isinstance(raw_item, dict):
            raw_slug = raw_item.get('slug', '')
            req_tier = raw_item.get('permission_tier', 'read_only')
            enable_auto = bool(raw_item.get('enable_automation', False))
        else:
            return None, ('INVALID_REQUEST', 422, '计划资产项格式无效。')

        if req_tier != 'read_only':
            return None, ('PERMISSION_TIER_EXCEEDS_STORE_BOUNDARY', 422, 'Sage Store 接入计划权限上限锁定为 read_only，拒绝高危写或执行扩权。')

        norm_token = raw_slug.strip().lower() if isinstance(raw_slug, str) else ''
        bundle = SOLUTION_BUNDLE_BY_SLUG.get(norm_token)
        if bundle is not None:
            for member_slug in bundle['included_assets']:
                err = _register_canonical_slug(member_slug, enable_auto=enable_auto)
                if err is not None:
                    return None, err
            for opt_slug in bundle.get('optional_preparing_assets', ()):
                opt_entry = REGISTRY_BY_SLUG.get(opt_slug)
                if opt_entry is None:
                    continue
                opt_cand = published_cands.get(opt_slug)
                opt_iface = (
                    opt_cand.engine_interface_version
                    if opt_cand is not None
                    else opt_entry['versions']['engine_interface_version']
                )
                if (opt_entry['static_supply_state'] == 'explicit_gap' and opt_cand is None) or _EXPLICIT_GAP_INTERFACE_RE.fullmatch(opt_iface):
                    continue
                if opt_slug not in explicit_set and opt_slug not in optional_bundle_slugs:
                    optional_bundle_slugs.append(opt_slug)
            continue

        canonical = resolve_registry_slug(raw_slug)
        if canonical is None:
            return None, ('ASSET_NOT_FOUND', 404, f'未找到指定的能力资产：{raw_slug}。')
        err = _register_canonical_slug(canonical, enable_auto=enable_auto)
        if err is not None:
            return None, err

    expanded: list[dict[str, Any]] = []
    visited: set[str] = set()

    def _visit(slug: str, *, is_direct: bool, is_optional: bool = False) -> tuple[str, int, str] | None:
        if slug in visited:
            return None
        visited.add(slug)
        reg = REGISTRY_BY_SLUG[slug]
        for dep in reg['dependencies']['all']:
            dep_slug = dep['slug']
            dep_reg = REGISTRY_BY_SLUG.get(dep_slug)
            if dep_reg is None:
                continue
            if dep_reg['static_supply_state'] == 'explicit_gap' and dep_slug not in published_cands:
                return ('REQUIRED_DEPENDENCY_UNAVAILABLE', 422, f'必选依赖 {dep_slug} 属于显式供给缺口（兼容码 EXPLICIT_GAP_NOT_MOUNTABLE），暂无法生成接入计划。')
            dep_err = _visit(dep_slug, is_direct=False, is_optional=is_optional)
            if dep_err is not None:
                return dep_err
        cand = published_cands.get(slug)
        pinned_ver = cand.solution_release_version if cand is not None else reg['versions']['solution_release_version']
        cap_std_ver = (
            cand.capability_standard_version if cand is not None else reg['versions']['capability_standard_version']
        )
        eng_iface_ver = (
            cand.engine_interface_version if cand is not None else reg['versions']['engine_interface_version']
        )
        bucket_zh, sub_kind = _sanbao_bucket_for_kind(reg['asset_kind'])
        is_admitted = cand is not None or bool(reg.get('builtin_sage_pack') and reg['static_supply_state'] == 'runnable')
        artifact_delivery = build_artifact_delivery_descriptor(
            slug, reg['asset_kind'], pinned_ver, is_admitted=is_admitted
        )
        dep_tier = 'optional' if is_optional else 'all'
        origin = 'optional_bundle_member' if is_optional else ('selected' if is_direct else 'required_dependency')
        expanded.append({
            'slug': slug,
            'asset_kind': reg['asset_kind'],
            'name_zh': reg['name_zh'],
            'name_en': reg['name_en'],
            'pinned_version': pinned_ver,
            'capability_standard_version': cap_std_ver,
            'engine_interface_version': eng_iface_ver,
            'dependency_tier': dep_tier,
            'required': not is_optional,
            'selection_origin': origin,
            'permission_tier': 'read_only',
            'sanbao_bucket': bucket_zh,
            'sanbao_sub_kind': sub_kind,
            'automation_slot': slug in automation_slugs,
            'required_connectors': list(reg.get('required_connectors') or ()),
            'artifact_delivery': artifact_delivery,
            '_internal_seat_id': resolve_desktop_wire_seat_id(slug),
        })
        return None

    for s in ordered_slugs:
        if (err := _visit(s, is_direct=True, is_optional=False)) is not None:
            return None, err
    for opt_s in optional_bundle_slugs:
        if (err := _visit(opt_s, is_direct=False, is_optional=True)) is not None:
            return None, err

    if len(expanded) > MAX_PLAN_ITEMS:
        return None, ('INVALID_REQUEST', 422, f'展开必选依赖后总组件数超过上限 {MAX_PLAN_ITEMS}。')
    return expanded, None


def _compute_reuse_and_sanbao_mapping(
    account: BillingAccount,
    member: Membership,
    items: list[dict[str, Any]],
) -> tuple[dict[str, Any], dict[str, list[str]]]:
    mounted_slugs = set(
        WorkflowRef.objects.filter(account=account, enabled=True).values_list('workflow_slug', flat=True)
    )
    for rcpt in StoreAccessReceipt.objects.filter(
        account=account, overall_state__in=('succeeded', 'partial_blocked')
    ).order_by('-created_at')[:20]:
        for item_r in rcpt.item_receipts_json or []:
            if isinstance(item_r, dict) and item_r.get('state') == 'succeeded' and item_r.get('slug'):
                mounted_slugs.add(str(item_r['slug']))

    authorized_conns = set(
        ConnectorConnection.objects.filter(
            account=account, auth_state='authorized', permission_tier='read_only', revoked_at__isnull=True
        ).values_list('connector_type', flat=True)
    )
    has_active_key = StoreApiKey.objects.filter(account=account, revoked_at__isnull=True).exists()
    has_sage_pack_kb = KnowledgeBase.objects.filter(account=account, scope='sage_pack').exists()

    reused_components: list[dict[str, Any]] = []
    added_components: list[dict[str, Any]] = []
    needed_connectors: set[str] = set()
    est_unit_credits = 0
    sanbao_buckets: dict[str, list[str]] = {'工作流': [], '专家': [], '知识中心': [], '扩展': [], '自动化': []}

    for item in items:
        slug, kind = item['slug'], item['asset_kind']
        reg = REGISTRY_BY_SLUG[slug]
        sanbao_buckets[item['sanbao_bucket']].append(slug)
        if kind == 'workflow' and (item.get('automation_slot') or slug in mounted_slugs):
            sanbao_buckets['自动化'].append(slug)

        for conn_t in item['required_connectors']:
            if conn_t not in authorized_conns:
                needed_connectors.add(conn_t)

        if kind == 'workflow' and slug in store_catalog.PRICES:
            est_unit_credits += int(store_catalog.PRICES[slug][0])

        is_reused = (
            bool(reg.get('builtin_sage_pack'))
            or (kind == 'knowledge_base' and has_sage_pack_kb and bool(reg.get('builtin_sage_pack')))
            or slug == 'web-direct-upload-channel'
            or (slug == 'store-remote-mcp-gateway' and has_active_key)
            or slug in mounted_slugs
        )
        row = {'slug': slug, 'asset_kind': kind, 'version': item['pinned_version'], 'sanbao_bucket': item['sanbao_bucket']}
        (reused_components if is_reused else added_components).append(row)

    fund = store_runs.funding(account, 'web', member)
    reuse_diff = {
        'reused_components': reused_components,
        'added_components': added_components,
        'permission_deltas': [{'connector_type': c, 'required_tier': 'read_only'} for c in sorted(needed_connectors)],
        'quota_impact': {
            'billing_mode': 'per_outcome_unit',
            'estimated_unit_credits': est_unit_credits,
            'available_credits': str(fund.get('available', '0')),
            'live_deduction_enabled': bool(getattr(settings, 'STORE_WORKFLOW_LIVE_CHARGE_ENABLED', False)),
        },
        'sanbao_resource_mapping': sanbao_buckets,
    }
    return reuse_diff, sanbao_buckets


def _effective_receipt_state(plan: StoreAccessPlan, latest_receipt: StoreAccessReceipt | None) -> str:
    if latest_receipt is not None:
        return latest_receipt.overall_state
    if plan.plan_state == 'claimed_pending' and plan.claimed_at is not None and (timezone.now() - plan.claimed_at) <= CLAIM_PENDING_TIMEOUT:
        return 'pending'
    return 'unknown'


def _serialize_receipt(receipt: StoreAccessReceipt) -> dict[str, Any]:
    return {
        'receipt_id': str(receipt.id),
        'overall_state': receipt.overall_state,
        'retained_safe_components': receipt.retained_safe_components,
        'host_instance_id': receipt.host_instance_id,
        'host_version': receipt.host_version,
        'plan_sha256': receipt.plan_sha256,
        'items': list(receipt.item_receipts_json or []),
        'reported_at': receipt.reported_at.isoformat(),
        'created_at': receipt.created_at.isoformat(),
        'host_signature_verification_state': 'unverified',
    }


def _seller_safe_offline_envelope(plan: StoreAccessPlan) -> dict[str, Any]:
    """Seller-facing envelope: canonical digest/signature + seat_id-free display_summary."""
    raw_payload = dict(plan.payload_json or {})
    display_items = [{k: v for k, v in it.items() if k != 'seat_id'} for it in raw_payload.get('items', ()) if isinstance(it, dict)]
    summary_keys = ('schema_version', 'plan_id', 'plan_code', 'plan_kind', 'account_id', 'issued_at',
                    'expires_at', 'max_permission_tier', 'operating_scope', 'operating_scope_sha256', 'sanbao_resource_mapping')
    display_summary = {**{k: raw_payload.get(k) for k in summary_keys}, 'component_count': len(display_items), 'items': display_items}
    return {
        'format': 'sage.store.access_plan_envelope.v1', 'payload_sha256': plan.payload_sha256,
        'wire_payload_sha256': plan.payload_sha256, 'signing_key_id': plan.signing_key_id,
        'signature_alg': plan.signature_alg, 'signature': plan.signature,
        'display_summary': display_summary,
    }


def _serialize_plan_web(plan: StoreAccessPlan, *, idempotent_replay: bool | None = None) -> dict[str, Any]:
    latest_receipt = plan.receipts.order_by('-created_at', '-id').first()
    receipt_state = _effective_receipt_state(plan, latest_receipt)
    # Zero-credential launch URI: carries only short plan_code (no Cookie, no Token, no API Key).
    dto: dict[str, Any] = {
        'plan_id': str(plan.id),
        'plan_code': plan.plan_code,
        'account_id': str(plan.account_id),
        'plan_kind': plan.plan_kind,
        'plan_state': plan.plan_state,
        'receipt_overall_state': receipt_state,
        'issued_at': plan.created_at.isoformat(),
        'expires_at': plan.expires_at.isoformat(),
        'operating_scope': plan.operating_scope_json,
        'operating_scope_sha256': plan.operating_scope_sha256,
        'items': list(plan.items_json or []),
        'reuse_diff': plan.reuse_diff_json,
        'sanbao_resource_mapping': (plan.reuse_diff_json or {}).get('sanbao_resource_mapping', {}),
        'launch_uri': f'sage://store/access-plan?code={plan.plan_code}',
        'offline_bundle': {
            'filename': f'{plan.plan_code}.sage-plan.json',
            'readonly_import_summary': {
                'plan_code': plan.plan_code,
                'component_count': len(plan.items_json or []),
                'max_permission_tier': 'read_only',
                'contains_credentials': False,
            },
            'envelope': _seller_safe_offline_envelope(plan),
        },
        'latest_receipt': _serialize_receipt(latest_receipt) if latest_receipt is not None else None,
    }
    if idempotent_replay is not None:
        dto['idempotent_replay'] = idempotent_replay
    return dto


@sensitive_variables()
def access_plans_collection_view(request: HttpRequest) -> JsonResponse:
    """GET | POST /api/store/v1/access-plans (Web Session + CSRF + X-Billing-Account)."""
    if request.method == 'GET':
        if set(request.GET.keys()) - {'offset', 'limit'} or any(
            len(request.GET.getlist(k)) > 1 for k in request.GET.keys()
        ):
            return _json_err(request, 'INVALID_REQUEST', 422, '查询参数不合法。')
        raw_offset = request.GET.get('offset', '0').strip()
        raw_limit = request.GET.get('limit', '20').strip()
        if not raw_offset.isdigit() or not raw_limit.isdigit():
            return _json_err(request, 'INVALID_REQUEST', 422, '分页参数必须为非负整数。')
        offset, limit = int(raw_offset), int(raw_limit)
        if offset > 10000 or not (1 <= limit <= 50):
            return _json_err(request, 'INVALID_REQUEST', 422, '分页参数超出允许范围。')

        member, denied = resolve_tenant_member(request, write=False)
        if denied is not None or member is None:
            return denied  # type: ignore[return-value]

        rows = list(
            StoreAccessPlan.objects.filter(account=member.account)
            .prefetch_related('receipts')
            .order_by('-created_at')[offset:offset + limit + 1]
        )
        return seller_json_response({
            'account_id': str(member.account_id),
            'offset': offset,
            'next_offset': offset + limit if len(rows) > limit else None,
            'items': [_serialize_plan_web(p) for p in rows[:limit]],
        })

    if request.method != 'POST':
        resp = error(request, 'METHOD_NOT_ALLOWED', 405)
        resp['Allow'] = 'GET, POST'
        return resp

    data, parse_err = parse_json_object(
        request,
        allowed_keys=frozenset({
            'client_request_id',
            'plan_kind',
            'supersedes_plan_code',
            'operating_scope',
            'selected_slugs',
            'items',
        }),
    )
    if parse_err is not None or data is None:
        return parse_err  # type: ignore[return-value]

    member, denied = resolve_tenant_member(request, write=True)
    if denied is not None or member is None:
        return denied  # type: ignore[return-value]

    plan_kind = data.get('plan_kind', 'initial')
    if plan_kind not in ALLOWED_PLAN_KINDS:
        return _json_err(request, 'INVALID_REQUEST', 422, 'plan_kind 须为 initial、upgrade 或 scope_change。')

    raw_req_id = data.get('client_request_id') or request.headers.get('X-Client-Request-Id')
    client_req_str: str | None = None
    if raw_req_id is not None:
        if not isinstance(raw_req_id, str):
            return _json_err(request, 'INVALID_REQUEST', 422, 'client_request_id 必须为有效 UUID。')
        try:
            client_req_str = str(uuid.UUID(raw_req_id))
        except ValueError:
            return _json_err(request, 'INVALID_REQUEST', 422, 'client_request_id 必须为有效 UUID。')

    raw_scope = data.get('operating_scope')
    if not isinstance(raw_scope, dict):
        return _json_err(request, 'INVALID_OPERATING_SCOPE', 422, 'operating_scope 必填。')
    try:
        validated_scope = validate_operating_scope(raw_scope, forbid_real_asin=True)
    except OperatingScopeValidationError as exc:
        return _json_err(request, exc.error_code, 422, exc.message, field=exc.field, reason_code=exc.reason_code)
    scope_dict = serialize_operating_scope(validated_scope)
    scope_sha256 = canonical_scope_hash(validated_scope)

    raw_selection = data.get('selected_slugs') if 'selected_slugs' in data else data.get('items')
    expanded_items, item_err = _expand_plan_items(raw_selection)
    if item_err is not None or expanded_items is None:
        err_code, err_status, err_msg = item_err  # type: ignore[misc]
        return _json_err(request, err_code, err_status, err_msg)
    if (tier_err := enforce_skill_tier_response(request, member.account, [REGISTRY_BY_SLUG[it['slug']] for it in expanded_items if it['slug'] in REGISTRY_BY_SLUG])) is not None:
        return tier_err

    supersedes_code = data.get('supersedes_plan_code')
    if supersedes_code is not None and not isinstance(supersedes_code, str):
        return _json_err(request, 'INVALID_REQUEST', 422, 'supersedes_plan_code 格式无效。')

    request_intent_digest = hashlib.sha256(
        _canonical_json_bytes({
            'plan_kind': plan_kind,
            'supersedes_plan_code': supersedes_code or '',
            'operating_scope_sha256': scope_sha256,
            'slugs': [item['slug'] for item in expanded_items],
        })
    ).hexdigest()

    now = timezone.now()
    utc_yyyymmdd = now.astimezone(dt_timezone.utc).strftime('%Y%m%d')

    with transaction.atomic():
        BillingAccount.objects.select_for_update().get(pk=member.account_id)

        if client_req_str is not None:
            existing = StoreAccessPlan.objects.filter(
                account=member.account,
                gate_snapshot_json__client_request_id=client_req_str,
            ).first()
            if existing is not None:
                prev_digest = (existing.gate_snapshot_json or {}).get('request_digest')
                if prev_digest and prev_digest != request_intent_digest:
                    return _json_err(
                        request, 'IDEMPOTENCY_CONFLICT', 409, '同一 client_request_id 已绑定不同的接入计划载荷。'
                    )
                return seller_json_response(
                    {'access_plan': _serialize_plan_web(existing, idempotent_replay=True)}, status=200
                )

        supersedes_row: StoreAccessPlan | None = None
        if supersedes_code:
            supersedes_row = (
                StoreAccessPlan.objects.select_for_update()
                .filter(account=member.account, plan_code=supersedes_code.strip())
                .first()
            )
            if supersedes_row is None:
                return _json_err(request, 'ACCESS_PLAN_NOT_FOUND', 404, '未找到待替代的原接入计划。')
            if supersedes_row.plan_state in ('issued', 'claimed_pending', 'partial_blocked'):
                supersedes_row.plan_state = 'superseded'
                supersedes_row.save(update_fields=['plan_state', 'updated_at'])

        reuse_diff, sanbao_mapping = _compute_reuse_and_sanbao_mapping(member.account, member, expanded_items)

        plan_id = uuid.uuid4()
        plan_code = f"AP-{utc_yyyymmdd}-{_code('', 4)}"
        while StoreAccessPlan.objects.filter(plan_code=plan_code).exists():
            plan_code = f"AP-{utc_yyyymmdd}-{_code('', 4)}"

        expires_at = now + PLAN_TTL
        claim_ticket = secrets.token_urlsafe(32)
        claim_ticket_hash = hashlib.sha256(claim_ticket.encode('utf-8')).hexdigest()

        wire_items: list[dict[str, Any]] = []
        for it in expanded_items:
            wire_item: dict[str, Any] = {
                'slug': it['slug'],
                'asset_kind': it['asset_kind'],
                'pinned_version': it['pinned_version'],
                'capability_standard_version': it['capability_standard_version'],
                'engine_interface_version': it['engine_interface_version'],
                'dependency_tier': it['dependency_tier'],
                'required': it['required'],
                'permission_tier': 'read_only',
                'sanbao_bucket': it['sanbao_bucket'],
                'required_connectors': it['required_connectors'],
            }
            if it.get('artifact_delivery'):
                wire_item['artifact_delivery'] = it['artifact_delivery']
            if it.get('_internal_seat_id'):
                wire_item['seat_id'] = it['_internal_seat_id']
            wire_items.append(wire_item)

        payload_json: dict[str, Any] = {
            'schema_version': 'sage.store.access_plan.v1',
            'plan_id': str(plan_id),
            'plan_code': plan_code,
            'plan_kind': plan_kind,
            'account_id': str(member.account_id),
            'created_by_user_id': str(request.user.pk),
            'issued_at': now.isoformat(),
            'expires_at': expires_at.isoformat(),
            'max_permission_tier': 'read_only',
            'operating_scope': scope_dict,
            'operating_scope_sha256': scope_sha256,
            'sanbao_resource_mapping': sanbao_mapping,
            'items': wire_items,
        }
        payload_sha256, signature = sign_access_plan_payload(payload_json)

        gate_snapshot = {
            'supply_gate': 'passed',
            'entitlement_gate': 'passed',
            'scope_gate': 'passed',
            'compliance_gate': 'passed',
            'host_receipt_gate': 'unknown',
            'client_request_id': client_req_str,
            'request_digest': request_intent_digest,
        }

        plan = StoreAccessPlan.objects.create(
            id=plan_id,
            plan_code=plan_code,
            account=member.account,
            created_by=request.user,
            plan_kind=plan_kind,
            supersedes_plan=supersedes_row,
            operating_scope_json=scope_dict,
            operating_scope_sha256=scope_sha256,
            items_json=expanded_items,
            reuse_diff_json=reuse_diff,
            gate_snapshot_json=gate_snapshot,
            payload_json=payload_json,
            payload_sha256=payload_sha256,
            signature_alg='hmac-sha256',
            signing_key_id=SIGNING_KEY_ID,
            signature=signature,
            claim_ticket_hash=claim_ticket_hash,
            claim_ticket_expires_at=now + CLAIM_TICKET_TTL,
            plan_state='issued',
            expires_at=expires_at,
        )
        AuditEvent.objects.create(
            actor=request.user,
            account=member.account,
            action='store.access_plan_issued',
            request_id=getattr(request, 'request_id', uuid.uuid4()),
        )

    return seller_json_response({'access_plan': _serialize_plan_web(plan, idempotent_replay=False)}, status=201)


def access_plan_detail_view(request: HttpRequest, plan_code: str) -> JsonResponse:
    """GET /api/store/v1/access-plans/<plan_code> (Read-only; Web track NEVER writes receipts)."""
    if request.method != 'GET':
        resp = error(request, 'METHOD_NOT_ALLOWED', 405)
        resp['Allow'] = 'GET'
        return resp
    if request.GET:
        return _json_err(request, 'INVALID_REQUEST', 422, '不支持未知查询参数。')

    member, denied = resolve_tenant_member(request, write=False)
    if denied is not None or member is None:
        return denied  # type: ignore[return-value]

    if not _PLAN_CODE_RE.fullmatch(plan_code or ''):
        return _json_err(request, 'ACCESS_PLAN_NOT_FOUND', 404, '未找到该接入计划。')

    plan = StoreAccessPlan.objects.filter(account=member.account, plan_code=plan_code).first()
    if plan is None:
        return _json_err(request, 'ACCESS_PLAN_NOT_FOUND', 404, '未找到该接入计划。')

    return seller_json_response({'access_plan': _serialize_plan_web(plan)})


# ---- Sanbao Desktop Bearer Track Handlers (called exclusively via backend/desktop_store.py) ----

def _desktop_pull_plan(request: HttpRequest, member: Membership, plan_code: str) -> JsonResponse:
    if request.method != 'GET':
        resp = error(request, 'METHOD_NOT_ALLOWED', 405)
        resp['Allow'] = 'GET'
        return resp

    if set(request.GET.keys()) - {'ticket'} or len(request.GET.getlist('ticket')) > 1:
        return _json_err(request, 'INVALID_REQUEST', 422, '查询参数不合法。')

    plan = StoreAccessPlan.objects.filter(plan_code=plan_code).first()
    if plan is None:
        return _json_err(request, 'ACCESS_PLAN_NOT_FOUND', 404, '未找到指定的接入计划。')

    if member.account_id != plan.account_id:
        return _json_err(
            request, 'ACCOUNT_MISMATCH', 403, '当前桌面客户端所选企业/计费账户与该接入计划归属不一致。'
        )

    now = timezone.now()
    if plan.expires_at <= now or plan.plan_state == 'superseded':
        return _json_err(
            request, 'ACCESS_PLAN_EXPIRED_OR_SUPERSEDED', 410, '该接入计划已过期或已被新版本计划替代，请重新签发。'
        )

    raw_ticket = request.GET.get('ticket', '').strip()
    with transaction.atomic():
        locked = StoreAccessPlan.objects.select_for_update().get(pk=plan.pk)
        if raw_ticket:
            if (
                not locked.claim_ticket_hash
                or locked.claim_ticket_expires_at is None
                or locked.claim_ticket_expires_at <= now
            ):
                return _json_err(request, 'CLAIM_TICKET_EXPIRED', 410, '一次性唤起票据已过期或已消费。')
            ticket_digest = hashlib.sha256(raw_ticket.encode('utf-8')).hexdigest()
            if not constant_time_compare(ticket_digest, locked.claim_ticket_hash):
                return _json_err(request, 'INVALID_CLAIM_TICKET', 403, '一次性唤起票据校验失败。')
            locked.claim_ticket_hash = ''

        if locked.plan_state == 'issued':
            locked.plan_state = 'claimed_pending'
            locked.claimed_at = now
        locked.save(update_fields=['claim_ticket_hash', 'plan_state', 'claimed_at', 'updated_at'])

    latest_receipt = locked.receipts.order_by('-created_at', '-id').first()
    resp = JsonResponse({
        'plan_id': str(locked.id),
        'plan_code': locked.plan_code,
        'account_id': str(locked.account_id),
        'plan_state': locked.plan_state,
        'receipt_overall_state': _effective_receipt_state(locked, latest_receipt),
        'envelope': {
            'format': 'sage.store.access_plan_envelope.v1',
            'payload': locked.payload_json,
            'payload_sha256': locked.payload_sha256,
            'wire_payload_sha256': locked.payload_sha256,
            'signing_key_id': locked.signing_key_id,
            'signature_alg': locked.signature_alg,
            'signature': locked.signature,
        },
        'verification_hint': {
            'expected_account_id': str(locked.account_id),
            'expected_payload_sha256': locked.payload_sha256,
            'expected_wire_payload_sha256': locked.payload_sha256,
            'max_permission_tier': 'read_only',
        },
    })
    resp['Cache-Control'] = 'no-store'
    return resp


def _desktop_pull_artifact(request: HttpRequest, member: Membership, plan_code: str, slug: str) -> JsonResponse:
    """GET /api/desktop/store/access-plans/<plan_code>/artifacts/<slug> (signed .sagepack / SKILL.md)."""
    if request.method != 'GET':
        resp = error(request, 'METHOD_NOT_ALLOWED', 405)
        resp['Allow'] = 'GET'
        return resp
    if request.GET:
        return _json_err(request, 'INVALID_REQUEST', 422, '不支持未知查询参数。')

    plan = StoreAccessPlan.objects.filter(plan_code=plan_code).first()
    if plan is None:
        return _json_err(request, 'ACCESS_PLAN_NOT_FOUND', 404, '未找到指定的接入计划。')
    if member.account_id != plan.account_id:
        return _json_err(request, 'ACCOUNT_MISMATCH', 403, '当前账户与接入计划归属不一致。')
    if plan.expires_at <= timezone.now() or plan.plan_state == 'superseded':
        return _json_err(request, 'ACCESS_PLAN_EXPIRED_OR_SUPERSEDED', 410, '接入计划已过期或已被替代。')

    plan_item = next(
        (it for it in (plan.payload_json or {}).get('items', ()) if isinstance(it, dict) and it.get('slug') == slug),
        None,
    )
    if plan_item is None:
        return _json_err(request, 'ASSET_NOT_FOUND', 404, '该资产不属于当前接入计划。')

    reg_entry = REGISTRY_BY_SLUG.get(slug)
    if reg_entry is not None and (tier_err := enforce_skill_tier_response(request, member.account, [reg_entry])) is not None:
        return tier_err
    active_cand = get_active_published_candidate(slug)
    is_builtin_admitted = bool(reg_entry and reg_entry.get('builtin_sage_pack') and reg_entry['static_supply_state'] == 'runnable')
    if active_cand is None and not is_builtin_admitted:
        return _json_err(
            request,
            'OFFICIAL_REVIEW_PUBLISH_REQUIRED',
            409,
            '该波 2 资产尚未通过官方五道硬门签发或已被紧急熔断撤回，禁止下发可挂载包体。',
        )

    bundle_payload = build_wave2_component_artifact(slug, plan_item['asset_kind'], plan_item['pinned_version'])
    if bundle_payload is None:
        return _json_err(request, 'ARTIFACT_BUNDLE_NOT_AVAILABLE', 404, '该资产类型采用远端托管或引用，无可下载本地包。')

    resp = JsonResponse({
        'plan_code': plan.plan_code,
        'artifact_delivery': plan_item.get('artifact_delivery'),
        'bundle': bundle_payload,
    })
    resp['Cache-Control'] = 'no-store'
    return resp


def _parse_iso_datetime(raw_value: Any) -> datetime | None:
    if raw_value is None:
        return timezone.now()
    if not isinstance(raw_value, str) or not raw_value.strip():
        return None
    try:
        dt = datetime.fromisoformat(raw_value.strip().replace('Z', '+00:00'))
    except ValueError:
        return None
    return dt.replace(tzinfo=dt_timezone.utc) if timezone.is_naive(dt) else dt


@sensitive_variables()
def _desktop_report_receipt(request: HttpRequest, member: Membership, plan_code: str) -> JsonResponse:
    if request.method != 'POST':
        resp = error(request, 'METHOD_NOT_ALLOWED', 405)
        resp['Allow'] = 'POST'
        return resp

    data, parse_err = parse_json_object(
        request,
        allowed_keys=frozenset({
            'idempotency_key',
            'host_instance_id',
            'host_version',
            'plan_sha256',
            'retained_safe_components',
            'retain_safe_components',
            'reported_at',
            'host_signature',
            'host_key_id',
            'items',
        }),
    )
    if parse_err is not None or data is None:
        return parse_err  # type: ignore[return-value]

    idem_key = data.get('idempotency_key') or request.headers.get('Idempotency-Key', '')
    host_instance_id = data.get('host_instance_id')
    host_version = data.get('host_version', '')
    plan_sha256 = data.get('plan_sha256')
    host_signature = data.get('host_signature', '')
    host_key_id = data.get('host_key_id')
    if host_key_id is not None and (
        not isinstance(host_key_id, str) or not (1 <= len(host_key_id.strip()) <= 64)
    ):
        return _json_err(request, 'INVALID_REQUEST', 422, 'host_key_id 格式不合法。')
    raw_items = data.get('items')
    retain_flag = (
        data.get('retained_safe_components')
        if 'retained_safe_components' in data
        else data.get('retain_safe_components', False)
    )

    if (
        not isinstance(idem_key, str) or not (1 <= len(idem_key.strip()) <= 128)
        or not isinstance(host_instance_id, str) or not (1 <= len(host_instance_id.strip()) <= 120)
        or not isinstance(host_version, str) or not (1 <= len(host_version.strip()) <= 32)
        or not isinstance(plan_sha256, str)
        or not isinstance(host_signature, str) or len(host_signature) > 256
        or type(retain_flag) is not bool
        or not isinstance(raw_items, list) or not raw_items
    ):
        return _json_err(request, 'INVALID_REQUEST', 422, '宿主回执必填字段格式不合法。')

    reported_at = _parse_iso_datetime(data.get('reported_at'))
    if reported_at is None:
        return _json_err(request, 'INVALID_REQUEST', 422, 'reported_at 必须为 ISO-8601 时间戳。')

    idem_key = idem_key.strip()
    request_sha256 = hashlib.sha256(
        _canonical_json_bytes({
            'plan_sha256': plan_sha256.strip(),
            'host_instance_id': host_instance_id.strip(),
            'retained_safe_components': retain_flag,
            'items': raw_items,
        })
    ).hexdigest()

    plan_probe = StoreAccessPlan.objects.filter(plan_code=plan_code).first()
    if plan_probe is None:
        return _json_err(request, 'ACCESS_PLAN_NOT_FOUND', 404, '未找到指定的接入计划。')
    if member.account_id != plan_probe.account_id:
        return _json_err(
            request, 'ACCOUNT_MISMATCH', 403, '当前桌面客户端所选企业/计费账户与该接入计划归属不一致。'
        )

    now = timezone.now()
    try:
        with transaction.atomic():
            plan = StoreAccessPlan.objects.select_for_update().get(pk=plan_probe.pk)

            existing = StoreAccessReceipt.objects.filter(plan=plan, idempotency_key=idem_key).first()
            if existing is not None:
                if existing.request_sha256 != request_sha256:
                    return _json_err(request, 'IDEMPOTENCY_CONFLICT', 409, '同一 idempotency_key 已绑定不同回执内容。')
                return seller_json_response({
                    'plan_code': plan.plan_code,
                    'plan_state': plan.plan_state,
                    'receipt': _serialize_receipt(existing),
                    'idempotent_replay': True,
                })

            if not verify_access_plan_signature(plan.payload_json, plan.signature) or (
                plan_sha256.strip() != plan.payload_sha256
            ):
                return _json_err(
                    request, 'PLAN_DIGEST_MISMATCH', 422, '宿主上报的 plan_sha256 与服务端签名计划快照不一致，拒绝回写。'
                )

            if plan.plan_state == 'succeeded':
                return _json_err(request, 'PLAN_ALREADY_FINALIZED', 409, '该接入计划已完成全量挂载终态锁定，禁止回退覆盖。')

            if plan.expires_at <= now or plan.plan_state == 'superseded':
                return _json_err(request, 'ACCESS_PLAN_EXPIRED_OR_SUPERSEDED', 410, '该接入计划已过期或已被替代。')

            plan_items_by_slug = {
                str(it['slug']): it for it in (plan.items_json or []) if isinstance(it, dict) and it.get('slug')
            }
            required_slugs = {s for s, it in plan_items_by_slug.items() if it.get('required', True) is not False}

            normalized_receipt_items: list[dict[str, Any]] = []
            seen_slugs: set[str] = set()
            for raw_it in raw_items:
                if not isinstance(raw_it, dict):
                    return _json_err(request, 'INVALID_REQUEST', 422, 'items 元素必须为对象。')
                r_slug = str(raw_it.get('slug') or '').strip()
                r_state = str(raw_it.get('state') or '').strip()
                if r_slug not in plan_items_by_slug or r_slug in seen_slugs or r_state not in ALLOWED_ITEM_RECEIPT_STATES:
                    return _json_err(
                        request, 'INVALID_RECEIPT_ITEM', 422, f'分项回执组件 {r_slug} 不属于当前计划或四态枚举非法。'
                    )
                seen_slugs.add(r_slug)
                plan_meta = plan_items_by_slug[r_slug]
                normalized_receipt_items.append({
                    'slug': r_slug,
                    'asset_kind': str(raw_it.get('asset_kind') or plan_meta['asset_kind']),
                    'required': bool(plan_meta.get('required', True)),
                    'state': r_state,
                    'retained_safe': bool(raw_it.get('retained_safe', r_state == 'succeeded')),
                    'reason_code': str(raw_it.get('reason_code') or '')[:80],
                    'message': str(raw_it.get('message') or '')[:300],
                })

            if not required_slugs.issubset(seen_slugs):
                return _json_err(
                    request, 'INCOMPLETE_RECEIPT_ITEMS', 422, '宿主分项回执必须覆盖接入计划中的全部必选（all）组件。'
                )

            states_by_slug = {it['slug']: it['state'] for it in normalized_receipt_items}
            succeeded_count = sum(1 for st in states_by_slug.values() if st == 'succeeded')
            all_required_succeeded = all(states_by_slug.get(s) == 'succeeded' for s in required_slugs)
            all_items_succeeded = succeeded_count == len(normalized_receipt_items)

            # Hard invariant: if any required (`all`) item is not succeeded, lock to `partial_blocked`
            # even when `retain_safe_components=True`.
            if all_required_succeeded and all_items_succeeded:
                overall_state, next_plan_state = 'succeeded', 'succeeded'
            elif succeeded_count >= 1:
                overall_state, next_plan_state = 'partial_blocked', 'partial_blocked'
            elif all(st == 'failed' for st in states_by_slug.values()):
                overall_state, next_plan_state = 'failed', 'failed'
            elif any(st == 'pending' for st in states_by_slug.values()):
                overall_state, next_plan_state = 'pending', 'claimed_pending'
            else:
                overall_state = 'unknown'
                next_plan_state = 'claimed_pending' if plan.claimed_at else 'issued'

            receipt = StoreAccessReceipt.objects.create(
                plan=plan,
                account=member.account,
                reported_by=member.user,
                idempotency_key=idem_key,
                request_sha256=request_sha256,
                host_instance_id=host_instance_id.strip(),
                host_version=host_version.strip(),
                plan_sha256=plan_sha256.strip(),
                overall_state=overall_state,
                retained_safe_components=retain_flag and succeeded_count >= 1,
                item_receipts_json=normalized_receipt_items,
                host_signature=host_signature.strip(),
                reported_at=reported_at,
            )

            plan.plan_state = next_plan_state
            plan.claimed_at = plan.claimed_at or now
            plan.claimed_host_instance_id = host_instance_id.strip()
            plan.save(update_fields=['plan_state', 'claimed_at', 'claimed_host_instance_id', 'updated_at'])
            AuditEvent.objects.create(
                actor=member.user,
                account=member.account,
                action='store.desktop_access_receipt_recorded',
                request_id=getattr(request, 'request_id', uuid.uuid4()),
            )
    except IntegrityError:
        raced = StoreAccessReceipt.objects.filter(plan=plan_probe, idempotency_key=idem_key).first()
        if raced is not None and raced.request_sha256 == request_sha256:
            refreshed = StoreAccessPlan.objects.get(pk=plan_probe.pk)
            return seller_json_response({
                'plan_code': refreshed.plan_code,
                'plan_state': refreshed.plan_state,
                'receipt': _serialize_receipt(raced),
                'idempotent_replay': True,
            })
        return _json_err(request, 'IDEMPOTENCY_CONFLICT', 409, '并发回执幂等键冲突。')

    return seller_json_response({
        'plan_code': plan.plan_code,
        'plan_state': plan.plan_state,
        'receipt': _serialize_receipt(receipt),
        'idempotent_replay': False,
    })


def desktop_dispatch(request: HttpRequest, member: Membership, path: str) -> JsonResponse | None:
    """Dispatch `access-plans/<plan_code>[/receipt|/artifacts/<slug>]` from `backend/desktop_store.py`."""
    art = re.fullmatch(r'access-plans/([A-Za-z0-9-]+)/artifacts/([A-Za-z0-9][A-Za-z0-9._-]{0,127})', path)
    if art:
        return _desktop_pull_artifact(request, member, art.group(1), art.group(2))
    matched = re.fullmatch(r'access-plans/([A-Za-z0-9-]+)(?:/(receipt))?', path)
    if not matched:
        return None
    plan_code, action = matched.groups()
    return _desktop_pull_plan(request, member, plan_code) if action is None else _desktop_report_receipt(request, member, plan_code)
