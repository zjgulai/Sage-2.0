"""Lifecycle governance APIs: owned, entitlements, versions, and 6-step exit (TKT-09 Part 3).

Endpoints:
  - GET  /api/store/v1/governance/owned
  - GET  /api/store/v1/governance/entitlements
  - GET  /api/store/v1/governance/versions
  - POST /api/store/v1/governance/versions/switch
  - POST /api/store/v1/governance/exit/preview
  - POST /api/store/v1/governance/exit/execute
  - GET  /api/store/v1/governance/exit/<exit_code>
"""

from __future__ import annotations

from datetime import timezone as dt_timezone
import re
from typing import Any
import uuid

from django.db import IntegrityError, transaction
from django.http import HttpRequest, JsonResponse
from django.utils import timezone
from django.views.decorators.debug import sensitive_variables

from . import store_runs
from .commerce.models import Subscription
from .desktop_governance.models import ConnectorConnection, KnowledgeBase, OperationStep, WorkflowRef
from .http import error
from .models import (
    AuditEvent, BillingAccount, Membership, StoreAccessPlan, StoreAccessReceipt,
    StoreAccountBudget, StoreApiKey, StoreAppeal, StoreBetaAccess, StoreFile,
    StoreLifecycleExitTicket, StoreRun, StoreRunMatterBinding, StoreWorkflow,
)
from .store_operating_scope import OperatingScopeValidationError, diff_operating_scope, validate_operating_scope
from .store_runs import _code
from .store_v2_catalog import _load_workspace_context, _project_catalog_item
from .store_v2_registry import REGISTRY_BY_SLUG, resolve_registry_slug
from .store_v2_serializers import seller_json_response
from .store_v2_trial_remote import parse_json_object, resolve_tenant_member

ALLOWED_VERSION_STRATEGIES: frozenset[str] = frozenset({'FOLLOW', 'EXTEND', 'INDEPENDENT'})
_VERSION_TOKEN_RE = re.compile(r'^[A-Za-z0-9][A-Za-z0-9._-]{0,31}$')
_WORK_ORDER_RE = re.compile(r'^#?([A-Z]{1,4}-\d{1,6})$')

EXIT_STEP_KEYS: tuple[str, ...] = (
    'revoke_credentials',
    'stop_inflight_and_triggers',
    'reconcile_obligations',
    'unmount_workspace_refs',
    'terminate_entitlement_binding',
    'export_history_and_purge_request',
)
_SHORT_EXIT_KEY_MAP: dict[str, str] = {
    'revoke': 'revoke_credentials',
    'stop': 'stop_inflight_and_triggers',
    'reconcile': 'reconcile_obligations',
    'unmount': 'unmount_workspace_refs',
    'terminate': 'terminate_entitlement_binding',
    'export_and_purge': 'export_history_and_purge_request',
    **{k: k for k in EXIT_STEP_KEYS},
}

PIN_DISCLAIMERS: dict[str, Any] = {
    'does_not_extend_commercial_entitlement': True,
    'does_not_retain_revoked_permissions': True,
    'notice_zh': '锁定旧版（pin）不延长商业权益或试用有效期，亦不保留已被撤回的连接器或知识库权限。',
    'notice_en': 'Pinning an older version neither extends commercial entitlement validity nor retains revoked permissions.',
}

_CANDIDATE_VERSION_DELTAS: dict[tuple[str, str], dict[str, Any]] = {
    ('voc-opportunity-insight', '1.4.0'): {
        'added_connectors': ['shopify_public_catalog_readonly'],
        'engine_interface_version': 'mcp-voc-insight-v1',
        'permission_tier': 'read_only',
    },
    ('ad-diagnosis', '1.4.0'): {
        'added_connectors': ['amazon_ads_report_readonly'],
        'engine_interface_version': 'mcp-ad-diagnosis-v1',
        'permission_tier': 'read_only',
    },
}


def _json_err(request: HttpRequest, code: str, status: int, message: str, **extra: Any) -> JsonResponse:
    req_id = str(getattr(request, 'request_id', uuid.uuid4()))
    resp = JsonResponse({'error': {'code': code, 'message': message, **extra}, 'request_id': req_id}, status=status)
    resp['Cache-Control'] = 'no-store'
    return resp


def _require_get_member(
    request: HttpRequest,
    *,
    allowed_query: frozenset[str] = frozenset(),
) -> tuple[Membership | None, JsonResponse | None]:
    if request.method != 'GET':
        resp = error(request, 'METHOD_NOT_ALLOWED', 405)
        resp['Allow'] = 'GET'
        return None, resp
    if set(request.GET.keys()) - allowed_query or any(len(request.GET.getlist(k)) > 1 for k in request.GET.keys()):
        return None, _json_err(request, 'INVALID_REQUEST', 422, '查询参数不合法。')
    return resolve_tenant_member(request, write=False)


def _require_post_member(
    request: HttpRequest,
    *,
    allowed_keys: frozenset[str],
    manager_only: bool = False,
) -> tuple[Membership | None, dict[str, Any] | None, JsonResponse | None]:
    if request.method != 'POST':
        resp = error(request, 'METHOD_NOT_ALLOWED', 405)
        resp['Allow'] = 'POST'
        return None, None, resp
    data, parse_err = parse_json_object(request, allowed_keys=allowed_keys)
    if parse_err is not None or data is None:
        return None, None, parse_err
    member, denied = resolve_tenant_member(request, write=True)
    if denied is not None or member is None:
        return None, None, denied
    if manager_only and member.role not in ('owner', 'billing_admin'):
        return None, None, _json_err(request, 'FORBIDDEN', 403, '仅账户所有者或计费管理员可执行该治理操作。')
    return member, data, None


def _step_row(order: int, step_key: str, enabled: bool, state: str, **extra: Any) -> dict[str, Any]:
    return {'order': order, 'step_key': step_key, 'enabled': enabled, 'state': state, **extra}


def _collect_adopted_slugs_with_sources(account: BillingAccount) -> dict[str, list[str]]:
    sources_by_slug: dict[str, list[str]] = {}

    def _add(slug: str, tag: str) -> None:
        bucket = sources_by_slug.setdefault(slug, [])
        if tag not in bucket:
            bucket.append(tag)

    for rcpt in StoreAccessReceipt.objects.filter(
        account=account, overall_state__in=('succeeded', 'partial_blocked')
    ).order_by('-created_at')[:30]:
        for it in rcpt.item_receipts_json or []:
            if isinstance(it, dict) and it.get('slug') in REGISTRY_BY_SLUG:
                _add(str(it['slug']), 'desktop_mounted' if it.get('state') == 'succeeded' else 'desktop_partial_blocked')

    for beta_slug in StoreBetaAccess.objects.filter(account=account).values_list('workflow_id', flat=True):
        if beta_slug in REGISTRY_BY_SLUG:
            _add(beta_slug, 'controlled_beta')

    for wf_slug in WorkflowRef.objects.filter(account=account, enabled=True).values_list('workflow_slug', flat=True):
        canonical = resolve_registry_slug(wf_slug)
        if canonical:
            _add(canonical, 'desktop_automation')

    if KnowledgeBase.objects.filter(account=account, scope='sage_pack').exists() or sources_by_slug:
        for slug, entry in REGISTRY_BY_SLUG.items():
            if entry.get('builtin_sage_pack'):
                _add(slug, 'sage_pack_builtin')

    return sources_by_slug


def governance_owned_view(request: HttpRequest) -> JsonResponse:
    """GET /api/store/v1/governance/owned"""
    member, denied = _require_get_member(request, allowed_query=frozenset({'lang'}))
    if denied is not None or member is None:
        return denied  # type: ignore[return-value]
    lang = request.GET.get('lang', 'zh').strip()
    if lang not in ('zh', 'en'):
        return _json_err(request, 'INVALID_REQUEST', 422, 'lang 仅支持 zh 或 en。')

    account = member.account
    adopted_map = _collect_adopted_slugs_with_sources(account)
    ctx = _load_workspace_context(request, member)

    items: list[dict[str, Any]] = []
    for slug in sorted(adopted_map.keys()):
        projected = _project_catalog_item(REGISTRY_BY_SLUG[slug], lang=lang, include_trace=False, ctx=ctx)
        projected['adoption_sources'] = adopted_map[slug]
        items.append(projected)

    return seller_json_response({
        'account': {'id': str(account.pk), 'name': account.name, 'kind': account.kind, 'role': member.role},
        'zero_second_ledger': True,
        'workspace_governance_summary': {
            'active_connectors_count': ConnectorConnection.objects.filter(account=account, revoked_at__isnull=True).count(),
            'knowledge_bases_count': KnowledgeBase.objects.filter(account=account).count(),
            'enabled_automations_count': WorkflowRef.objects.filter(account=account, enabled=True).count(),
        },
        'total': len(items),
        'items': items,
    })


def governance_entitlements_view(request: HttpRequest) -> JsonResponse:
    """GET /api/store/v1/governance/entitlements"""
    member, denied = _require_get_member(request)
    if denied is not None or member is None:
        return denied  # type: ignore[return-value]

    account = member.account
    if account.kind == 'personal':
        verification_state, primary_admin_confirmed, formal_activation_allowed = 'personal_verified', True, True
    else:
        owner_ids = list(
            Membership.objects.filter(account=account, role='owner', is_active=True).values_list('user_id', flat=True)
        )
        primary_admin_confirmed = bool(owner_ids) and (
            StoreAccessPlan.objects.filter(account=account, created_by_id__in=owner_ids).exists()
            or Subscription.objects.filter(
                account=account, superseded_at__isnull=True, cancel_confirmed_at__isnull=True
            ).exists()
            or AuditEvent.objects.filter(account=account, action='billing.entity_confirmed').exists()
        )
        verification_state = (
            'enterprise_primary_admin_confirmed'
            if primary_admin_confirmed
            else 'pending_primary_admin_confirmation'
        )
        formal_activation_allowed = primary_admin_confirmed

    budget_row = StoreAccountBudget.objects.filter(account=account).first()
    active_keys = StoreApiKey.objects.filter(account=account, revoked_at__isnull=True).count()
    cr_wf = StoreWorkflow.objects.filter(pk='content-review').first()
    cr_trial_avail = bool(store_runs.trial_available(account, cr_wf)) if cr_wf is not None else False
    boundaries = {
        'live_rmb_deduction_enabled': False,
        'max_connector_permission_tier': 'read_only',
        'license_is_not_auto_mount': True,
        'unsubscribe_is_not_auto_uninstall': True,
    }
    return seller_json_response({
        'account': {'id': str(account.pk), 'name': account.name, 'kind': account.kind, 'role': member.role},
        'entity_verification': {
            'entity_kind': account.kind,
            'verification_state': verification_state,
            'primary_admin_confirmed': primary_admin_confirmed,
            'formal_activation_allowed': formal_activation_allowed,
        },
        'formal_activation_allowed': formal_activation_allowed,
        'commercial_boundaries': boundaries,
        **boundaries,
        'funding': store_runs.funding(account, 'web', member),
        'quota_summary': {
            'monthly_budget_credits': budget_row.monthly_budget if budget_row else None,
            'month_spent_credits': store_runs.month_spent(account),
            'month_reserved_credits': store_runs.month_reserved(account),
            'active_api_keys_count': active_keys,
            'api_keys_limit': 20,
        },
        'trial_entitlements': [
            {'workflow': 'content-review', 'trial_units': store_runs.TRIAL_UNITS, 'trial_available': cr_trial_avail}
        ],
    })


def _extract_abi_major(abi_version: str) -> str:
    m = re.search(r'-v(\d+)$', abi_version.strip())
    return m.group(1) if m else abi_version.strip().split('.')[0]


def _latest_plan_for_slug(account: BillingAccount, slug: str) -> StoreAccessPlan | None:
    qs = StoreAccessPlan.objects.filter(account=account).exclude(
        plan_state__in=('superseded', 'expired', 'failed')
    ).order_by('-created_at')[:20]
    for plan in qs:
        for it in plan.items_json or []:
            if isinstance(it, dict) and it.get('slug') == slug:
                return plan
    return None


def _compute_four_dim_version_diff(
    *,
    slug: str,
    target_version: str,
    baseline_plan: StoreAccessPlan | None,
    requested_scope_raw: dict[str, Any] | None,
    requested_permission_tier: str,
    requested_connectors: list[str] | None,
    target_engine_abi: str | None,
) -> dict[str, Any]:
    reg = REGISTRY_BY_SLUG[slug]
    base_connectors = set(reg.get('required_connectors') or ())
    base_abi = reg['versions']['engine_interface_version']
    base_version = reg['versions']['solution_release_version']

    if baseline_plan is not None:
        for it in baseline_plan.items_json or []:
            if isinstance(it, dict) and it.get('slug') == slug:
                base_version = str(it.get('pinned_version') or base_version)
                base_abi = str(it.get('engine_interface_version') or base_abi)
                base_connectors.update(it.get('required_connectors') or [])

    cand_delta = _CANDIDATE_VERSION_DELTAS.get((slug, target_version), {})
    target_conns = set(base_connectors) | set(cand_delta.get('added_connectors', ()))
    if requested_connectors is not None:
        target_conns.update(requested_connectors)

    effective_target_tier = requested_permission_tier or cand_delta.get('permission_tier', 'read_only')
    effective_target_abi = (
        target_engine_abi
        or cand_delta.get('engine_interface_version')
        or (f'{base_abi}-major2' if target_version.startswith('2.') else base_abi)
    )

    added_connectors = sorted(target_conns - base_connectors)
    perm_escalated = effective_target_tier != 'read_only'
    abi_breaking = _extract_abi_major(base_abi) != _extract_abi_major(effective_target_abi)

    expanded_dims: list[str] = []
    narrowed_dims: list[str] = []
    if requested_scope_raw is not None:
        req_scope = validate_operating_scope(requested_scope_raw, forbid_real_asin=True)
        if baseline_plan is not None and baseline_plan.operating_scope_json:
            base_scope = validate_operating_scope(baseline_plan.operating_scope_json)
        else:
            base_scope = validate_operating_scope({
                'schema_version': '1.0', 'brand': '*', 'market': ['US'],
                'channel': list(reg['channels']), 'product': '*',
                'period': {'mode': 'rolling_days', 'days': 90}, 'campaign': '*',
            })
        s_diff = diff_operating_scope(base_scope, req_scope)
        expanded_dims, narrowed_dims = s_diff['expanded_dimensions'], s_diff['narrowed_dimensions']

    escalation_detected = bool(perm_escalated or added_connectors or expanded_dims or abi_breaking)
    return {
        'current_pinned_version': base_version,
        'target_version': target_version,
        'permission_escalation_detected': escalation_detected,
        'four_dim_diff': {
            'permission_tier': {'current': 'read_only', 'target': effective_target_tier, 'escalated': perm_escalated},
            'external_connections': {
                'baseline_connectors': sorted(base_connectors),
                'added_connectors': added_connectors,
                'escalated': bool(added_connectors),
            },
            'operating_scope': {
                'expanded_dimensions': expanded_dims,
                'narrowed_dimensions': narrowed_dims,
                'is_expansion': bool(expanded_dims),
            },
            'engine_interface_abi': {'current_abi': base_abi, 'target_abi': effective_target_abi, 'breaking': abi_breaking},
        },
        'escalation_diff': {
            'permission_tier_escalated': perm_escalated,
            'added_connectors': added_connectors,
            'expanded_scope_dimensions': expanded_dims,
            'engine_abi_breaking': abi_breaking,
        },
    }


def governance_versions_view(request: HttpRequest) -> JsonResponse:
    """GET /api/store/v1/governance/versions"""
    member, denied = _require_get_member(request)
    if denied is not None or member is None:
        return denied  # type: ignore[return-value]

    account = member.account
    adopted = _collect_adopted_slugs_with_sources(account)
    target_slugs = sorted(adopted.keys()) or ['content-review', 'voc-opportunity-insight', 'ad-diagnosis']

    rows: list[dict[str, Any]] = []
    for slug in target_slugs:
        reg = REGISTRY_BY_SLUG[slug]
        plan = _latest_plan_for_slug(account, slug)
        gov_meta = ((plan.gate_snapshot_json or {}).get('version_governance', {}) if plan else {}).get(slug, {})
        pinned_ver = str(gov_meta.get('pinned_version') or reg['versions']['solution_release_version'])
        strategy = str(gov_meta.get('strategy') or 'FOLLOW')
        latest_ver = '1.4.0' if (slug, '1.4.0') in _CANDIDATE_VERSION_DELTAS else reg['versions']['solution_release_version']
        diff_info = _compute_four_dim_version_diff(
            slug=slug, target_version=latest_ver, baseline_plan=plan,
            requested_scope_raw=None, requested_permission_tier='read_only',
            requested_connectors=None, target_engine_abi=None,
        )
        rows.append({
            'slug': slug, 'asset_kind': reg['asset_kind'], 'name_zh': reg['name_zh'], 'name_en': reg['name_en'],
            'pinned_version': pinned_ver, 'latest_release_version': latest_ver, 'strategy': strategy,
            'is_pinned': strategy == 'INDEPENDENT' or bool(gov_meta.get('is_pinned')),
            'active_plan_code': plan.plan_code if plan else None,
            'permission_escalation_detected': diff_info['permission_escalation_detected'],
            'four_dim_diff': diff_info['four_dim_diff'], 'pin_disclaimers': PIN_DISCLAIMERS,
        })

    return seller_json_response({'account_id': str(account.pk), 'pin_disclaimers': PIN_DISCLAIMERS, 'items': rows})


@sensitive_variables()
def governance_version_switch_view(request: HttpRequest) -> JsonResponse:
    """POST /api/store/v1/governance/versions/switch"""
    member, data, denied = _require_post_member(
        request,
        allowed_keys=frozenset({
            'slug', 'strategy', 'action', 'target_version', 'requested_operating_scope',
            'requested_permission_tier', 'requested_connectors', 'target_engine_interface_version', 'client_request_id',
        }),
        manager_only=True,
    )
    if denied is not None or member is None or data is None:
        return denied  # type: ignore[return-value]

    canonical = resolve_registry_slug(str(data.get('slug') or ''))
    if canonical is None:
        return _json_err(request, 'ASSET_NOT_FOUND', 404, '未找到指定的能力资产。')

    strategy = str(data.get('strategy') or 'FOLLOW').strip().upper()
    if strategy not in ALLOWED_VERSION_STRATEGIES:
        return _json_err(request, 'INVALID_REQUEST', 422, 'strategy 须为 FOLLOW、EXTEND 或 INDEPENDENT。')

    action = str(data.get('action') or ('pin' if strategy == 'INDEPENDENT' else 'switch')).strip().lower()
    if action not in ('switch', 'pin'):
        return _json_err(request, 'INVALID_REQUEST', 422, 'action 仅支持 switch 或 pin。')

    target_version = str(data.get('target_version') or '').strip()
    if not _VERSION_TOKEN_RE.fullmatch(target_version):
        return _json_err(request, 'INVALID_REQUEST', 422, 'target_version 格式不合法。')

    req_tier = str(data.get('requested_permission_tier') or 'read_only').strip()
    req_conns = data.get('requested_connectors')
    if req_conns is not None and (
        not isinstance(req_conns, list) or not all(isinstance(c, str) and c.strip() for c in req_conns)
    ):
        return _json_err(request, 'INVALID_REQUEST', 422, 'requested_connectors 必须为字符串数组。')

    req_scope = data.get('requested_operating_scope')
    if req_scope is not None and not isinstance(req_scope, dict):
        return _json_err(request, 'INVALID_OPERATING_SCOPE', 422, 'requested_operating_scope 必须为对象。')

    target_abi = data.get('target_engine_interface_version')
    if target_abi is not None and (not isinstance(target_abi, str) or not _VERSION_TOKEN_RE.fullmatch(target_abi)):
        return _json_err(request, 'INVALID_REQUEST', 422, 'target_engine_interface_version 格式无效。')

    baseline_plan = _latest_plan_for_slug(member.account, canonical)
    try:
        diff_result = _compute_four_dim_version_diff(
            slug=canonical, target_version=target_version, baseline_plan=baseline_plan,
            requested_scope_raw=req_scope, requested_permission_tier=req_tier,
            requested_connectors=req_conns, target_engine_abi=target_abi,
        )
    except OperatingScopeValidationError as exc:
        return _json_err(request, exc.error_code, 422, exc.message, field=exc.field, reason_code=exc.reason_code)

    if diff_result['permission_escalation_detected']:
        from_code = baseline_plan.plan_code if baseline_plan else ''
        route = (
            f'/store/access/?mode=upgrade&from={from_code}&slug={canonical}'
            if from_code else f'/store/access/?mode=upgrade&slug={canonical}'
        )
        return _json_err(
            request, 'REQUIRES_UPGRADE_ACCESS_PLAN', 409,
            '检测到目标版本扩大了权限、外部连接器或 6 维经营范围，禁止静默切换，请重新签发升级接入计划。',
            permission_escalation_detected=True,
            four_dim_diff=diff_result['four_dim_diff'],
            escalation_diff=diff_result['escalation_diff'],
            upgrade_plan_prefill={
                'plan_kind': 'upgrade',
                'supersedes_plan_code': baseline_plan.plan_code if baseline_plan else None,
                'selected_slugs': [canonical],
                'target_version': target_version,
                'target_route': route,
            },
        )

    is_pinned = action == 'pin' or strategy == 'INDEPENDENT'
    with transaction.atomic():
        if baseline_plan is not None:
            locked_plan = StoreAccessPlan.objects.select_for_update().get(pk=baseline_plan.pk)
            snap = dict(locked_plan.gate_snapshot_json or {})
            ver_gov = dict(snap.get('version_governance') or {})
            ver_gov[canonical] = {
                'strategy': strategy, 'action': action, 'pinned_version': target_version,
                'is_pinned': is_pinned, 'updated_at': timezone.now().isoformat(),
            }
            snap['version_governance'] = ver_gov
            locked_plan.gate_snapshot_json = snap
            locked_plan.save(update_fields=['gate_snapshot_json', 'updated_at'])

        AuditEvent.objects.create(
            actor=request.user, account=member.account,
            action='store.version_strategy_updated', request_id=getattr(request, 'request_id', uuid.uuid4()),
        )

    return seller_json_response({
        'version_binding': {
            'slug': canonical, 'strategy': strategy, 'action': action, 'pinned_version': target_version,
            'is_pinned': is_pinned, 'permission_escalation_detected': False,
            'four_dim_diff': diff_result['four_dim_diff'], 'pin_disclaimers': PIN_DISCLAIMERS,
        }
    })


def _parse_exit_actions_matrix(data: dict[str, Any]) -> tuple[dict[str, bool] | None, str | None]:
    raw_matrix = (
        data.get('actions_matrix')
        if 'actions_matrix' in data
        else (data.get('step_actions') if 'step_actions' in data else data.get('actions'))
    )
    if raw_matrix is None:
        return {k: True for k in EXIT_STEP_KEYS}, None
    if not isinstance(raw_matrix, dict):
        return None, 'actions_matrix 必须为包含 6 项独立分步布尔开关的对象。'

    mapped: dict[str, bool] = {}
    for raw_k, raw_v in raw_matrix.items():
        canonical_k = _SHORT_EXIT_KEY_MAP.get(str(raw_k))
        if canonical_k is None or canonical_k in mapped:
            return None, f'actions_matrix 含未知或重复步骤键：{raw_k}。'
        if type(raw_v) is not bool:
            return None, f'步骤 {canonical_k} 开关必须为严格布尔值，禁止静默合并。'
        mapped[canonical_k] = raw_v

    if set(mapped.keys()) != set(EXIT_STEP_KEYS):
        missing = sorted(set(EXIT_STEP_KEYS) - set(mapped.keys()))
        return None, f'6 项退出动作不可缺省或静默合一，缺少：{", ".join(missing)}。'
    if mapped['unmount_workspace_refs'] and not (mapped['revoke_credentials'] and mapped['reconcile_obligations']):
        return None, '执行工作区卸载前必须同时勾选撤权与未结义务对账步骤。'
    if not any(mapped.values()):
        return None, '至少须勾选一项退出执行动作。'
    return mapped, None


def _resolve_handover_assignee(
    account: BillingAccount, raw_assignee: Any
) -> tuple[dict[str, str] | None, tuple[str, str] | None]:
    if raw_assignee is None or isinstance(raw_assignee, bool) or not str(raw_assignee).strip():
        return None, ('HANDOVER_ASSIGNEE_REQUIRED', '退出执行必须指定非空接续责任人（handover_assignee）。')
    token = str(raw_assignee).strip()
    active_members = list(Membership.objects.select_related('user').filter(account=account, is_active=True))
    for m in active_members:
        if token in {str(m.pk), str(m.user_id), m.user.username}:
            return {'membership_id': str(m.pk), 'user_id': str(m.user_id), 'username': m.user.username, 'role': m.role}, None
    if account.kind == 'personal' and token == 'self' and active_members:
        m = active_members[0]
        return {'membership_id': str(m.pk), 'user_id': str(m.user_id), 'username': m.user.username, 'role': m.role}, None
    return None, ('HANDOVER_ASSIGNEE_INVALID', '指定的 handover_assignee 不属于当前计费账户的活跃成员。')


def _lock_entry(slug: str, source: str, occupied_by: str, action: str) -> dict[str, str]:
    return {'slug': slug, 'lock_code': 'SHARED_DEPENDENCY_LOCKED', 'lock_source': source, 'occupied_by': occupied_by, 'action': action}


def _evaluate_shared_dependency_locks(
    account: BillingAccount, target_slug: str, raw_work_orders: Any
) -> tuple[list[dict[str, Any]], list[dict[str, Any]]]:
    """Return (direct_blocking_locks_on_target, retained_shared_subdependency_locks)."""
    direct_locks: list[dict[str, Any]] = []
    sub_locks: list[dict[str, Any]] = []

    if isinstance(raw_work_orders, list):
        for wo in raw_work_orders:
            m = _WORK_ORDER_RE.fullmatch(str(wo).strip())
            if m:
                direct_locks.append(_lock_entry(target_slug, 'active_work_order', f'#{m.group(1)}', 'block_unmount'))

    for b in StoreRunMatterBinding.objects.filter(
        account=account, run__workflow_id=target_slug, recipient_acceptance_state='pending_independent_recipient'
    ):
        direct_locks.append(_lock_entry(target_slug, 'pending_matter_acceptance', f"#{b.matter_ref.lstrip('#')}", 'block_unmount'))

    for step in OperationStep.objects.select_related('operation').filter(
        operation__account=account, state__in=('pending', 'unknown_timeout')
    )[:10]:
        if step.operation.object_ref and target_slug in step.operation.object_ref:
            direct_locks.append(_lock_entry(target_slug, 'inflight_governance_operation', str(step.operation.id), 'block_unmount'))

    adopted_others = set(_collect_adopted_slugs_with_sources(account).keys()) - {target_slug}
    for other_slug in sorted(adopted_others):
        other_entry = REGISTRY_BY_SLUG.get(other_slug)
        if other_entry and target_slug in {d['slug'] for d in other_entry['dependencies']['all']}:
            direct_locks.append(_lock_entry(target_slug, 'cross_capability_dependency', other_slug, 'block_unmount'))

    reg = REGISTRY_BY_SLUG[target_slug]
    for conn in ConnectorConnection.objects.filter(account=account, revoked_at__isnull=True):
        experts = list(conn.affected_expert_ids or [])
        wf_refs = [s for s in (conn.affected_workflow_slugs or []) if s != target_slug]
        if conn.connector_type in (reg.get('required_connectors') or ()) and (experts or wf_refs):
            occupiers = ','.join([f'expert:{e}' for e in experts] + wf_refs)
            if reg['asset_kind'] == 'tool_service':
                direct_locks.append(_lock_entry(target_slug, 'cross_expert_connector_occupancy', occupiers, 'block_unmount'))
            else:
                sub_locks.append(_lock_entry(conn.connector_type, 'cross_expert_connector_occupancy', occupiers, 'retain_shared'))

    for dep_slug in [d['slug'] for d in reg['dependencies']['all']]:
        shared_consumers = [
            other_s for other_s in sorted(adopted_others)
            if other_s == dep_slug or any(d['slug'] == dep_slug for d in REGISTRY_BY_SLUG[other_s]['dependencies']['all'])
        ]
        if shared_consumers:
            sub_locks.append(_lock_entry(dep_slug, 'shared_component_in_use', ','.join(shared_consumers), 'retain_shared'))

    return direct_locks, sub_locks


def _build_export_manifest(account: BillingAccount, slug: str) -> dict[str, Any]:
    now = timezone.now()
    eligible_runs = list(
        StoreRun.objects.filter(
            account=account, workflow_id=slug, state='delivered', purged_at__isnull=True, retain_until__gt=now
        ).order_by('-created_at')[:50]
    )
    return {
        'generated_at': now.isoformat(),
        'eligible_runs_count': len(eligible_runs),
        'runs': [
            {
                'run_id': r.number,
                'delivered_at': r.finished_at.isoformat() if r.finished_at else None,
                'retain_until': r.retain_until.isoformat(),
            }
            for r in eligible_runs
        ],
    }


def _serialize_exit_ticket(ticket: StoreLifecycleExitTicket, *, idempotent_replay: bool = False) -> dict[str, Any]:
    return {
        'exit_id': str(ticket.id), 'exit_code': ticket.exit_code, 'account_id': str(ticket.account_id),
        'target_slug': ticket.target_slug, 'target_asset_kind': ticket.target_asset_kind,
        'overall_state': ticket.overall_state, 'steps': list(ticket.steps_json or []),
        'shared_dependency_locks': list(ticket.shared_dependency_locks_json or []),
        'export_manifest': ticket.export_manifest_json, 'purge_requested': ticket.purge_requested,
        'unsubscribe_is_not_auto_uninstall': True, 'idempotent_replay': idempotent_replay,
        'created_at': ticket.created_at.isoformat(), 'updated_at': ticket.updated_at.isoformat(),
    }


@sensitive_variables()
def governance_exit_preview_view(request: HttpRequest) -> JsonResponse:
    """POST /api/store/v1/governance/exit/preview (Zero side-effect impact assessment)."""
    member, data, denied = _require_post_member(
        request,
        allowed_keys=frozenset({'slug', 'request_data_purge', 'actions_matrix', 'active_work_orders', 'force_unmount_shared'}),
    )
    if denied is not None or member is None or data is None:
        return denied  # type: ignore[return-value]

    canonical = resolve_registry_slug(str(data.get('slug') or ''))
    if canonical is None:
        return _json_err(request, 'ASSET_NOT_FOUND', 404, '未找到指定的能力资产。')

    actions_matrix, matrix_err = _parse_exit_actions_matrix(data)
    if matrix_err is not None or actions_matrix is None:
        return _json_err(request, 'INVALID_EXIT_ACTIONS_MATRIX', 422, matrix_err or '退出矩阵不合法。')

    account = member.account
    direct_locks, sub_locks = _evaluate_shared_dependency_locks(account, canonical, data.get('active_work_orders'))
    return seller_json_response({
        'preview': {
            'target_slug': canonical,
            'target_asset_kind': REGISTRY_BY_SLUG[canonical]['asset_kind'],
            'handover_assignee_required': True,
            'actions_matrix': actions_matrix,
            'inflight_runs_count': StoreRun.objects.filter(account=account, workflow_id=canonical, state__in=('queued', 'running')).count(),
            'open_appeals_count': StoreAppeal.objects.filter(account=account, run__workflow_id=canonical, state='open').count(),
            'unsettled_reconciliations_count': StoreRun.objects.filter(account=account, workflow_id=canonical).exclude(settle_error='').count(),
            'direct_blocking_locks': direct_locks,
            'shared_dependency_locks': sub_locks,
            'blocked_by_shared_lock': bool(direct_locks or (bool(data.get('force_unmount_shared')) and sub_locks)),
            'export_manifest': _build_export_manifest(account, canonical),
            'unsubscribe_is_not_auto_uninstall': True,
        }
    })


@sensitive_variables()
def governance_exit_execute_view(request: HttpRequest) -> JsonResponse:
    """POST /api/store/v1/governance/exit/execute (6-step state machine + handover + shared lock)."""
    member, data, denied = _require_post_member(
        request,
        allowed_keys=frozenset({
            'slug', 'idempotency_key', 'client_request_id', 'handover_assignee', 'handover_member_id',
            'actions_matrix', 'step_actions', 'actions', 'request_data_purge',
            'force_unmount_shared', 'cascade_unmount_dependencies', 'active_work_orders', 'confirm',
        }),
        manager_only=True,
    )
    if denied is not None or member is None or data is None:
        return denied  # type: ignore[return-value]

    canonical = resolve_registry_slug(str(data.get('slug') or ''))
    if canonical is None:
        return _json_err(request, 'ASSET_NOT_FOUND', 404, '未找到指定的能力资产。')

    raw_handover = data.get('handover_assignee') if 'handover_assignee' in data else data.get('handover_member_id')
    assignee_info, assignee_err = _resolve_handover_assignee(member.account, raw_handover)
    if assignee_err is not None or assignee_info is None:
        err_code, err_msg = assignee_err  # type: ignore[misc]
        return _json_err(request, err_code, 422, err_msg)

    actions_matrix, matrix_err = _parse_exit_actions_matrix(data)
    if matrix_err is not None or actions_matrix is None:
        return _json_err(request, 'INVALID_EXIT_ACTIONS_MATRIX', 422, matrix_err or '退出动作矩阵无效。')

    if 'confirm' in data and data['confirm'] is not True:
        return _json_err(request, 'CONFIRMATION_REQUIRED', 422, '执行退出必须显式确认 confirm=true。')

    purge_requested = bool(data.get('request_data_purge', False))
    force_unmount_shared = bool(data.get('force_unmount_shared', False) or data.get('cascade_unmount_dependencies', False))
    idem_key = str(
        data.get('idempotency_key') or data.get('client_request_id')
        or request.headers.get('Idempotency-Key') or uuid.uuid4()
    ).strip()[:128]

    account = member.account
    now = timezone.now()
    utc_yyyymmdd = now.astimezone(dt_timezone.utc).strftime('%Y%m%d')

    try:
        with transaction.atomic():
            BillingAccount.objects.select_for_update().get(pk=account.pk)

            existing = StoreLifecycleExitTicket.objects.filter(account=account, idempotency_key=idem_key).first()
            if existing is not None:
                return seller_json_response({'exit_ticket': _serialize_exit_ticket(existing, idempotent_replay=True)}, status=200)

            direct_locks, sub_locks = _evaluate_shared_dependency_locks(account, canonical, data.get('active_work_orders'))
            if actions_matrix['unmount_workspace_refs'] and (direct_locks or (force_unmount_shared and sub_locks)):
                return _json_err(
                    request, 'SHARED_DEPENDENCY_LOCKED', 409,
                    '目标组件存在在途工单或跨专家/跨能力共享依赖占用，禁止强拆卸载。',
                    locks=direct_locks if direct_locks else sub_locks,
                )

            open_appeals_exists = StoreAppeal.objects.filter(account=account, run__workflow_id=canonical, state='open').exists()
            unsettled_exists = StoreRun.objects.filter(account=account, workflow_id=canonical).exclude(settle_error='').exists()
            if purge_requested and open_appeals_exists:
                return _json_err(request, 'PURGE_BLOCKED_BY_OPEN_APPEAL', 409, '存在未决申诉单，争议结清前禁止物理清退关联附件字节。')

            steps_record: list[dict[str, Any]] = []

            # Step 1: revoke_credentials
            if actions_matrix['revoke_credentials']:
                revoked_keys = 0
                for key_row in StoreApiKey.objects.select_for_update().filter(account=account, revoked_at__isnull=True):
                    wf_list = list(key_row.workflows or [])
                    if canonical in wf_list:
                        remaining = [w for w in wf_list if w != canonical]
                        key_row.workflows = remaining
                        if not remaining:
                            key_row.revoked_at = now
                            key_row.save(update_fields=['workflows', 'revoked_at'])
                        else:
                            key_row.save(update_fields=['workflows'])
                        revoked_keys += 1
                steps_record.append(_step_row(1, 'revoke_credentials', True, 'completed', affected_keys=revoked_keys))
            else:
                steps_record.append(_step_row(1, 'revoke_credentials', False, 'skipped'))

            # Step 2: stop_inflight_and_triggers
            waiting_stop = False
            if actions_matrix['stop_inflight_and_triggers']:
                disabled_refs = WorkflowRef.objects.filter(account=account, workflow_slug=canonical, enabled=True).update(enabled=False)
                for inflight in StoreRun.objects.filter(account=account, workflow_id=canonical, state__in=('queued', 'running')):
                    try:
                        if store_runs.request_cancel(inflight).state in ('queued', 'running'):
                            waiting_stop = True
                    except store_runs.StoreError:
                        pass
                steps_record.append(
                    _step_row(2, 'stop_inflight_and_triggers', True, 'waiting_stop_confirm' if waiting_stop else 'completed', disabled_automations=disabled_refs)
                )
            else:
                steps_record.append(_step_row(2, 'stop_inflight_and_triggers', False, 'skipped'))

            # Step 3: reconcile_obligations
            obligation_blocked = open_appeals_exists or unsettled_exists
            if actions_matrix['reconcile_obligations']:
                steps_record.append(_step_row(3, 'reconcile_obligations', True, 'blocked_unsettled_obligation' if obligation_blocked else 'completed'))
            else:
                steps_record.append(_step_row(3, 'reconcile_obligations', False, 'skipped'))

            # Step 4: unmount_workspace_refs
            if actions_matrix['unmount_workspace_refs'] and not obligation_blocked:
                steps_record.append(
                    _step_row(4, 'unmount_workspace_refs', True, 'awaiting_host_unmount', retained_shared_dependencies=[lk['slug'] for lk in sub_locks])
                )
            else:
                steps_record.append(
                    _step_row(4, 'unmount_workspace_refs', actions_matrix['unmount_workspace_refs'], 'blocked_unsettled_obligation' if obligation_blocked else 'skipped')
                )

            # Step 5: terminate_entitlement_binding
            if actions_matrix['terminate_entitlement_binding'] and not obligation_blocked:
                StoreBetaAccess.objects.filter(account=account, workflow_id=canonical).delete()
                steps_record.append(_step_row(5, 'terminate_entitlement_binding', True, 'completed', main_subscription_untouched=True))
            else:
                steps_record.append(
                    _step_row(5, 'terminate_entitlement_binding', actions_matrix['terminate_entitlement_binding'], 'blocked_unsettled_obligation' if obligation_blocked else 'skipped')
                )

            # Step 6: export_history_and_purge_request
            export_manifest = _build_export_manifest(account, canonical)
            export_manifest['handover_assignee'] = assignee_info
            export_manifest['actions_matrix'] = actions_matrix
            if actions_matrix['export_history_and_purge_request'] and not obligation_blocked:
                purged_files = 0
                if purge_requested:
                    for f_row in StoreFile.objects.filter(account=account, run__workflow_id=canonical, deleted_at__isnull=True):
                        store_runs._remove(f_row.storage_name)
                        f_row.deleted_at = now
                        f_row.save(update_fields=['deleted_at'])
                        purged_files += 1
                steps_record.append(_step_row(6, 'export_history_and_purge_request', True, 'completed', purged_files_count=purged_files))
            else:
                steps_record.append(_step_row(6, 'export_history_and_purge_request', actions_matrix['export_history_and_purge_request'], 'skipped'))

            if obligation_blocked:
                overall_state = 'blocked_obligation'
            elif actions_matrix['unmount_workspace_refs']:
                overall_state = 'awaiting_host_unmount'
            elif waiting_stop:
                overall_state = 'in_progress'
            else:
                overall_state = 'completed'

            exit_code = f"EX-{utc_yyyymmdd}-{_code('', 4)}"
            while StoreLifecycleExitTicket.objects.filter(exit_code=exit_code).exists():
                exit_code = f"EX-{utc_yyyymmdd}-{_code('', 4)}"

            ticket = StoreLifecycleExitTicket.objects.create(
                exit_code=exit_code, account=account, initiated_by=request.user,
                target_slug=canonical, target_asset_kind=REGISTRY_BY_SLUG[canonical]['asset_kind'],
                idempotency_key=idem_key, overall_state=overall_state, steps_json=steps_record,
                shared_dependency_locks_json=sub_locks, export_manifest_json=export_manifest,
                purge_requested=purge_requested,
            )
            AuditEvent.objects.create(
                actor=request.user, account=account,
                action='store.lifecycle_exit_executed', request_id=getattr(request, 'request_id', uuid.uuid4()),
            )
    except IntegrityError:
        raced = StoreLifecycleExitTicket.objects.filter(account=account, idempotency_key=idem_key).first()
        if raced is not None:
            return seller_json_response({'exit_ticket': _serialize_exit_ticket(raced, idempotent_replay=True)}, status=200)
        raise

    return seller_json_response({'exit_ticket': _serialize_exit_ticket(ticket, idempotent_replay=False)}, status=201)


def governance_exit_detail_view(request: HttpRequest, exit_code: str) -> JsonResponse:
    """GET /api/store/v1/governance/exit/<exit_code>"""
    member, denied = _require_get_member(request)
    if denied is not None or member is None:
        return denied  # type: ignore[return-value]

    ticket = StoreLifecycleExitTicket.objects.filter(account=member.account, exit_code=exit_code).first()
    if ticket is None:
        return _json_err(request, 'EXIT_TICKET_NOT_FOUND', 404, '未找到该退出治理工单。')

    return seller_json_response({'exit_ticket': _serialize_exit_ticket(ticket)})
