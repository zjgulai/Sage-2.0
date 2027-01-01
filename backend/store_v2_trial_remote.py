"""Controlled synthetic trial sandbox and remote run governance APIs (TKT-09 Part 1).

Endpoints:
  - GET  /api/store/v1/trials/synthetic
  - GET  /api/store/v1/runs/<number>/governance
  - POST /api/store/v1/runs/<number>/stop
  - POST /api/store/v1/runs/<number>/bind-matter
  - POST /api/store/v1/runs/<number>/confirm-matter-receipt
"""

from __future__ import annotations

from functools import lru_cache
import json
from pathlib import Path
import re
from typing import Any
import uuid

from django.db import IntegrityError, transaction
from django.http import HttpRequest, JsonResponse
from django.utils import timezone
from django.views.decorators.debug import sensitive_variables

from . import store_catalog, store_runs, store_sdp01_adapter
from .http import error
from .models import (
    AuditEvent,
    Membership,
    StoreRun,
    StoreRunMatterBinding,
)
from .store_v2_registry import REGISTRY_BY_SLUG, resolve_registry_slug
from .store_v2_serializers import seller_json_response
from .store_v2_workflow_packs import get_workflow_pack_price

SYNTHETIC_FIXTURE_PATH = Path(__file__).resolve().parent / 'fixtures' / 'store_synthetic_v1.json'
MAX_BODY_BYTES = 16384

# Strict sanitized matter code regex: optional leading '#', 1..4 uppercase ASCII letters,
# hyphen, 1..6 digits (e.g., M-204, #M-204, WO-108). Rejects real ASINs, long text, and PII.
_MATTER_REF_RE = re.compile(r'^#?([A-Z]{1,4}-\d{1,6})$')
_RUN_NUMBER_RE = re.compile(r'^R[0-9A-Z]{9}$|^SR-[0-9A-Z-]{4,20}$')


def _json_err(
    request: HttpRequest,
    code: str,
    status: int,
    message: str,
    **extra: Any,
) -> JsonResponse:
    resp = JsonResponse(
        {
            'error': {'code': code, 'message': message, **extra},
            'request_id': str(getattr(request, 'request_id', uuid.uuid4())),
        },
        status=status,
    )
    resp['Cache-Control'] = 'no-store'
    return resp


def parse_json_object(
    request: HttpRequest,
    *,
    allowed_keys: frozenset[str],
) -> tuple[dict[str, Any] | None, JsonResponse | None]:
    if request.GET:
        return None, _json_err(request, 'INVALID_REQUEST', 422, '写操作不支持携带 URL 查询参数。')
    if (request.content_type or '').lower() != 'application/json':
        return None, _json_err(request, 'JSON_REQUIRED', 422, '请求体必须为 application/json。')
    raw = request.body
    if len(raw) > MAX_BODY_BYTES:
        return None, _json_err(request, 'INVALID_BODY_SIZE', 422, '请求体超出大小上限。')
    try:
        data = json.loads(raw)
    except (ValueError, UnicodeDecodeError, RecursionError):
        return None, _json_err(request, 'INVALID_JSON', 422, 'JSON 格式无效。')
    if not isinstance(data, dict) or set(data.keys()) - allowed_keys:
        return None, _json_err(request, 'INVALID_REQUEST', 422, '请求字段不合法或包含未知属性。')
    return data, None


def resolve_tenant_member(
    request: HttpRequest,
    *,
    write: bool,
) -> tuple[Membership | None, JsonResponse | None]:
    """Authenticate Web session user and verify X-Billing-Account tenant ownership."""
    if not getattr(request, 'user', None) or not request.user.is_authenticated:
        return None, _json_err(request, 'AUTH_REQUIRED', 401, '请先登录。')

    header_raw = request.headers.get('X-Billing-Account', '').strip()
    session_acct = request.session.get('active_account_id')

    if write and not header_raw:
        return None, _json_err(request, 'ACCOUNT_REQUIRED', 400, '写操作必须携带 X-Billing-Account 请求头。')

    if header_raw:
        try:
            header_uuid = uuid.UUID(header_raw)
        except ValueError:
            return None, _json_err(request, 'INVALID_REQUEST', 422, 'X-Billing-Account 格式无效。')

        member = (
            Membership.objects.select_related('account')
            .filter(user=request.user, account_id=header_uuid, is_active=True)
            .order_by('pk')
            .first()
        )
        if member is None:
            return None, _json_err(request, 'FORBIDDEN', 403, '无权访问指定的计费账户。')

        if session_acct and str(session_acct) != str(header_uuid):
            return None, _json_err(
                request,
                'ACCOUNT_CHANGED',
                409,
                '当前计费账户已改变，请刷新确认后重新操作。',
            )
        return member, None

    if session_acct:
        member = (
            Membership.objects.select_related('account')
            .filter(user=request.user, account_id=session_acct, is_active=True)
            .order_by('pk')
            .first()
        )
        if member is not None:
            return member, None

    # STORE-42: only fall back automatically when the user has exactly one active
    # billing membership; multi-account users must pass X-Billing-Account explicitly.
    active_memberships = list(
        Membership.objects.select_related('account')
        .filter(user=request.user, is_active=True)
        .order_by('pk')[:2]
    )
    if not active_memberships:
        return None, _json_err(request, 'FORBIDDEN', 403, '当前用户未绑定活跃计费账户。')
    if len(active_memberships) > 1:
        return None, _json_err(
            request,
            'ACCOUNT_REQUIRED',
            400,
            '当前用户存在多个活跃计费账户，请显式指定 X-Billing-Account 请求头。',
        )
    return active_memberships[0], None


def _resolve_optional_member(request: HttpRequest) -> Membership | None:
    if not getattr(request, 'user', None) or not request.user.is_authenticated:
        return None
    member, err = resolve_tenant_member(request, write=False)
    return member if err is None else None


@lru_cache(maxsize=1)
def _load_synthetic_fixture() -> dict[str, Any]:
    return json.loads(SYNTHETIC_FIXTURE_PATH.read_text(encoding='utf-8'))


def _visible_run_for_member(member: Membership, number: str) -> StoreRun | None:
    if not isinstance(number, str) or not _RUN_NUMBER_RE.fullmatch(number):
        return None
    qs = StoreRun.objects.filter(account=member.account).select_related(
        'workflow', 'quote', 'started_by', 'confirmed_by', 'key'
    )
    if member.role not in ('owner', 'billing_admin'):
        qs = qs.filter(started_by=member.user, key__isnull=True)
    return qs.filter(number=number).first()


def build_d08_08_stop_release_audit(run: StoreRun) -> dict[str, Any]:
    """D08-08: Separate execution stop status from credit reservation release verification."""
    if run.state in ('queued', 'running'):
        exec_state = 'stop_requested' if run.cancel_requested else 'running'
        exec_detail = (
            '已记录停止执行请求，正在等待底层执行器安全收尾。'
            if run.cancel_requested
            else '运行仍在进行中，尚未收到停止指令。'
        )
    elif run.state == 'cancelled':
        exec_state = 'stopped'
        exec_detail = f'任务已终止，计费合格单元 {run.billable_units}/{run.units}。'
    else:
        exec_state = 'already_terminated'
        exec_detail = f'运行已处于终态（{run.state}），无需重复停止。'

    if run.state in ('queued', 'running'):
        rel_state = 'held'
        released_credits = 0
    elif bool(run.settle_error) or store_sdp01_adapter.is_run_reconciliation_pending(run):
        rel_state = 'reconciliation_pending'
        released_credits = 0
    elif run.state in ('cancelled', 'failed') and run.charged == 0:
        rel_state = 'released_zero_charge'
        released_credits = int(run.reserved)
    elif 0 < run.charged < run.reserved:
        rel_state = 'partially_settled_remainder_released'
        released_credits = max(0, int(run.reserved) - int(run.charged))
    elif run.reserved > 0 and run.charged >= run.reserved:
        rel_state = 'fully_settled'
        released_credits = 0
    else:
        rel_state = 'released_zero_charge'
        released_credits = 0

    settlement_7x7 = store_sdp01_adapter.build_store_run_7x7_settlement(run)
    return {
        'execution_stop_state': exec_state,
        'execution_stop_detail': exec_detail,
        'reservation_release_state': rel_state,
        'reservation_id': run.reservation_id or None,
        'reserved_credits': int(run.reserved),
        'settled_credits': int(run.charged),
        'released_credits': released_credits,
        'reconciliation_pending': bool(run.settle_error) or settlement_7x7['reconciliation_required'],
        'run_stop_state': settlement_7x7['run_stop_state'],
        'quota_settlement_state': settlement_7x7['quota_settlement_state'],
    }


def _serialize_matter_binding(binding: StoreRunMatterBinding) -> dict[str, Any]:
    clean_code = binding.matter_ref.lstrip('#')
    return {
        'binding_id': str(binding.id),
        'matter_ref': clean_code,
        'display_matter_ref': f'#{clean_code}',
        'execution_context': binding.execution_context,
        're_executed': binding.re_executed,
        'additional_credits_charged': binding.additional_credits_charged,
        'requires_independent_receiver_acceptance': binding.requires_independent_recipient_acceptance,
        'requires_independent_recipient_acceptance': binding.requires_independent_recipient_acceptance,
        'recipient_acceptance_state': binding.recipient_acceptance_state,
        'bound_by_id': str(binding.bound_by_id),
        'independent_recipient_id': (
            str(binding.independent_recipient_id) if binding.independent_recipient_id else None
        ),
        'recipient_decided_at': (
            binding.recipient_decided_at.isoformat() if binding.recipient_decided_at else None
        ),
        'created_at': binding.created_at.isoformat(),
    }


def _governance_envelope(run: StoreRun, *, idempotent_replay: bool | None = None) -> dict[str, Any]:
    binding = StoreRunMatterBinding.objects.filter(run=run).first()
    serialized_binding = _serialize_matter_binding(binding) if binding is not None else None
    payload: dict[str, Any] = {
        'run_id': run.number,
        'workflow': run.workflow_id,
        'run_state': run.state,
        'execution_mode': 'standalone',
        'execution_context': 'matter_linked' if binding is not None else 'standalone',
        'auto_create_matter': False,
        'stop_and_release_audit': build_d08_08_stop_release_audit(run),
        'matter_binding': serialized_binding,
        'bound_matters': [serialized_binding] if serialized_binding is not None else [],
    }
    if idempotent_replay is not None:
        payload['idempotent_replay'] = idempotent_replay
    return payload


def synthetic_trial_view(request: HttpRequest) -> JsonResponse:
    """GET /api/store/v1/trials/synthetic"""
    if request.method != 'GET':
        resp = error(request, 'METHOD_NOT_ALLOWED', 405)
        resp['Allow'] = 'GET'
        return resp

    allowed_params = {'slug', 'instance', 'lang'}
    if set(request.GET.keys()) - allowed_params or any(
        len(request.GET.getlist(k)) > 1 for k in request.GET.keys()
    ):
        return _json_err(request, 'INVALID_REQUEST', 422, '查询参数不合法。')

    raw_slug = request.GET.get('slug', 'content-review').strip()
    instance_key = request.GET.get('instance', 'inst_syn_01').strip()
    lang = request.GET.get('lang', 'zh').strip()
    if lang not in ('zh', 'en'):
        return _json_err(request, 'INVALID_REQUEST', 422, 'lang 仅支持 zh 或 en。')

    canonical = resolve_registry_slug(raw_slug)
    if canonical is None:
        return _json_err(request, 'ASSET_NOT_FOUND', 404, '未找到指定的能力资产。')

    entry = REGISTRY_BY_SLUG[canonical]
    fixture = _load_synthetic_fixture()
    instances_by_key = {inst['instance_key']: inst for inst in fixture.get('instances', [])}
    if instance_key not in instances_by_key:
        return _json_err(request, 'INVALID_REQUEST', 422, 'instance 必须为 inst_syn_01..inst_syn_03。')

    selected_instance = instances_by_key[instance_key]
    is_en = lang == 'en'

    isolation_policy = {
        'source_tier': 'SOURCED_SYNTHETIC',
        'credits_consumed': 0,
        'max_trial_images': store_runs.TRIAL_UNITS,
        'auto_recycle_hours': 72,
        'isolation_notice': (
            'Synthetic sandbox runs consume 0 credit; controlled trials cap at 5 images with 72h isolated review window and automatic retention cleanup.'
            if is_en
            else '来源分级合成样例消耗 0 credit；受控首单试跑最多支持 5 张图，输入与交付在 72h 隔离验收窗后按留存规则自动回收。'
        ),
    }

    # Only Wave-1 StoreWorkflows (non-explicit_gap workflows) open web sandbox playback;
    # the remaining 5 asset classes and explicit_gap workflows return explicit_gap guidance.
    is_wave1_workflow = (
        entry['asset_kind'] == 'workflow' and entry['static_supply_state'] != 'explicit_gap'
    )
    if not is_wave1_workflow:
        return seller_json_response({
            'synthetic': True,
            'fixture_standard': fixture.get('fixture_standard', 'D-64-v1'),
            'source_tier': 'SOURCED_SYNTHETIC',
            'slug': canonical,
            'asset_kind': entry['asset_kind'],
            'sandbox_eligible': False,
            'supply_state': 'explicit_gap',
            'declared_supply_state': entry['static_supply_state'],
            'quota_and_isolation_policy': isolation_policy,
            'gap_redirect': {
                'reason_code': 'WAVE2_ASSET_EXPLICIT_GAP_REDIRECT',
                'recommended_route': f"/store/gap/?q={canonical}&kind={entry['asset_kind']}",
                'access_plan_route': f'/store/access/?slug={canonical}',
                'message': (
                    'Web sandbox playback is reserved for Wave-1 workflows; submit structured gap feedback or create a declarative desktop AccessPlan.'
                    if is_en
                    else '网页沙盒试跑仅向波 1 工作流开放；后五类资产或波 2 显式缺口请前往缺口反馈或生成桌面接入计划。'
                ),
            },
        })

    member = _resolve_optional_member(request)
    account = member.account if member is not None else None
    wf_row = store_runs.workflow_row(canonical)
    access_state = store_runs.access(account, wf_row) if wf_row is not None else 'preparing'
    runnable = access_state in ('listed', 'beta') and canonical in store_runs.effective_runnable_slugs()
    trial_supported = canonical == 'content-review'
    trial_avail = bool(
        account is not None
        and wf_row is not None
        and runnable
        and trial_supported
        and store_runs.trial_available(account, wf_row)
    )
    unit_price, placeholder = store_catalog.PRICES.get(canonical) or get_workflow_pack_price(canonical) or (0, True)

    return seller_json_response({
        'synthetic': True,
        'fixture_standard': fixture.get('fixture_standard', 'D-64-v1'),
        'source_tier': 'SOURCED_SYNTHETIC',
        'slug': canonical,
        'asset_kind': 'workflow',
        'name': entry['name_en'] if is_en else entry['name_zh'],
        'sandbox_eligible': True,
        'supply_state': 'runnable' if runnable else 'preparing',
        'quota_and_isolation_policy': isolation_policy,
        'selected_instance': {
            'instance_key': selected_instance['instance_key'],
            'title': selected_instance['title'],
            'category': selected_instance['category'],
            'product_ref': selected_instance.get('product_ref', 'SYN0000101'),
            'operating_scope': selected_instance['operating_scope'],
            'synthetic': True,
        },
        'available_instances': [
            {'instance_key': inst['instance_key'], 'title': inst['title'], 'synthetic': True}
            for inst in fixture.get('instances', [])
        ],
        'deliverable_anatomy': {
            'synthetic': True,
            'fixture_ref': entry['fixture_ref'],
            'benchmark_states': [dict(b) for b in entry['benchmarks']],
        },
        'simulated_settlement': {
            'synthetic': True,
            'unit_price_credits': unit_price,
            'price_placeholder': placeholder,
            'reserved_credits': 0,
            'charged_credits': 0,
            'released_credits': 0,
            'billing_effect': 'zero_charge_synthetic_sandbox',
        },
        'real_trial_bridge': {
            'authenticated': bool(getattr(request, 'user', None) and request.user.is_authenticated),
            'account_id': str(account.pk) if account is not None else None,
            'runnable': runnable,
            'beta': access_state == 'beta',
            'trial_units': store_runs.TRIAL_UNITS if trial_supported else 0,
            'trial_available': trial_avail,
            'target_route': f'/store/remote/?slug={canonical}',
        },
    })


def run_governance_view(request: HttpRequest, number: str) -> JsonResponse:
    """GET /api/store/v1/runs/<number>/governance"""
    if request.method != 'GET':
        resp = error(request, 'METHOD_NOT_ALLOWED', 405)
        resp['Allow'] = 'GET'
        return resp
    if request.GET:
        return _json_err(request, 'INVALID_REQUEST', 422, '不支持携带未知查询参数。')

    member, denied = resolve_tenant_member(request, write=False)
    if denied is not None or member is None:
        return denied  # type: ignore[return-value]

    run = _visible_run_for_member(member, number)
    if run is None:
        return _json_err(request, 'RUN_NOT_FOUND', 404, '未找到该运行记录或无权访问。')

    return seller_json_response(_governance_envelope(run))


@sensitive_variables()
def run_stop_view(request: HttpRequest, number: str) -> JsonResponse:
    """POST /api/store/v1/runs/<number>/stop (D08-08 dual-core stop & reservation audit)."""
    if request.method != 'POST':
        resp = error(request, 'METHOD_NOT_ALLOWED', 405)
        resp['Allow'] = 'POST'
        return resp

    _, parse_err = parse_json_object(request, allowed_keys=frozenset({'client_request_id', 'reason'}))
    if parse_err is not None:
        return parse_err

    member, denied = resolve_tenant_member(request, write=True)
    if denied is not None or member is None:
        return denied  # type: ignore[return-value]

    visible = _visible_run_for_member(member, number)
    if visible is None:
        return _json_err(request, 'RUN_NOT_FOUND', 404, '未找到该运行记录或无权访问。')

    should_request_cancel = False
    with transaction.atomic():
        locked = StoreRun.objects.select_for_update().get(pk=visible.pk)
        if locked.state in ('queued', 'running'):
            should_request_cancel = True
        AuditEvent.objects.create(
            actor=request.user,
            account=member.account,
            action='store.run_stop_requested',
            request_id=getattr(request, 'request_id', uuid.uuid4()),
        )

    if should_request_cancel:
        try:
            store_runs.request_cancel(visible)
        except store_runs.StoreError as exc:
            if exc.code != 'RUN_FINISHED':
                return _json_err(request, exc.code, exc.status, exc.message)

    refreshed = StoreRun.objects.select_related('workflow', 'quote').get(pk=visible.pk)
    return seller_json_response(_governance_envelope(refreshed))


@sensitive_variables()
def run_bind_matter_view(request: HttpRequest, number: str, *, member: Membership | None = None) -> JsonResponse:
    """POST /api/store/v1/runs/<number>/bind-matter (also forwarded from desktop bearer)."""
    if request.method != 'POST':
        resp = error(request, 'METHOD_NOT_ALLOWED', 405)
        resp['Allow'] = 'POST'
        return resp

    data, parse_err = parse_json_object(
        request,
        allowed_keys=frozenset({'matter_ref', 'client_request_id'}),
    )
    if parse_err is not None or data is None:
        return parse_err  # type: ignore[return-value]

    if member is None:
        member, denied = resolve_tenant_member(request, write=True)
        if denied is not None or member is None:
            return denied  # type: ignore[return-value]

    raw_matter = data.get('matter_ref')
    if not isinstance(raw_matter, str):
        return _json_err(request, 'INVALID_MATTER_REF', 422, 'matter_ref 必须为脱敏事项引用号（如 M-204）。')
    matched = _MATTER_REF_RE.fullmatch(raw_matter.strip())
    if not matched:
        return _json_err(
            request,
            'INVALID_MATTER_REF',
            422,
            '事项号必须匹配 ^[A-Z]{1,4}-\\d{1,6}$（例如 M-204），禁止夹带标题、正文或隐私信息。',
        )
    normalized_code = matched.group(1)

    raw_req_id = data.get('client_request_id') or request.headers.get('X-Client-Request-Id')
    if raw_req_id is not None:
        if not isinstance(raw_req_id, str):
            return _json_err(request, 'INVALID_REQUEST', 422, 'client_request_id 必须为有效 UUID。')
        try:
            uuid.UUID(raw_req_id)
        except ValueError:
            return _json_err(request, 'INVALID_REQUEST', 422, 'client_request_id 必须为有效 UUID。')

    visible = _visible_run_for_member(member, number)
    if visible is None:
        return _json_err(request, 'RUN_NOT_FOUND', 404, '未找到该运行记录或无权访问。')

    try:
        with transaction.atomic():
            locked = StoreRun.objects.select_for_update().get(pk=visible.pk)
            if locked.state != 'delivered' or locked.purged_at is not None:
                return _json_err(
                    request,
                    'RUN_NOT_DELIVERED',
                    409,
                    '仅已交付且尚在留存期内的运行结果允许绑定获准事项引用。',
                )

            existing = StoreRunMatterBinding.objects.filter(run=locked).first()
            if existing is not None:
                if existing.matter_ref.lstrip('#') == normalized_code:
                    return seller_json_response(
                        _governance_envelope(locked, idempotent_replay=True),
                        status=200,
                    )
                return _json_err(
                    request,
                    'MATTER_ALREADY_BOUND',
                    409,
                    f'该运行已绑定事项 {existing.matter_ref}，不可覆写绑定其他事项。',
                )

            StoreRunMatterBinding.objects.create(
                run=locked,
                account=member.account,
                bound_by=request.user,
                matter_ref=normalized_code,
                execution_context='matter_linked',
                re_executed=False,
                additional_credits_charged=0,
                requires_independent_recipient_acceptance=True,
                recipient_acceptance_state='pending_independent_recipient',
            )
            AuditEvent.objects.create(
                actor=request.user,
                account=member.account,
                action='store.run_matter_bound',
                request_id=getattr(request, 'request_id', uuid.uuid4()),
            )
    except IntegrityError:
        existing = StoreRunMatterBinding.objects.filter(run=visible).first()
        if existing is not None and existing.matter_ref.lstrip('#') == normalized_code:
            return seller_json_response(
                _governance_envelope(visible, idempotent_replay=True),
                status=200,
            )
        return _json_err(request, 'MATTER_ALREADY_BOUND', 409, '该运行已绑定事项引用。')

    return seller_json_response(_governance_envelope(visible, idempotent_replay=False), status=201)


@sensitive_variables()
def run_confirm_matter_receipt_view(request: HttpRequest, number: str, *, member: Membership | None = None) -> JsonResponse:
    """POST /api/store/v1/runs/<number>/confirm-matter-receipt (also forwarded from desktop bearer)."""
    if request.method != 'POST':
        resp = error(request, 'METHOD_NOT_ALLOWED', 405)
        resp['Allow'] = 'POST'
        return resp

    data, parse_err = parse_json_object(
        request,
        allowed_keys=frozenset({'decision', 'client_request_id'}),
    )
    if parse_err is not None or data is None:
        return parse_err  # type: ignore[return-value]

    decision = data.get('decision', 'accept')
    if decision not in ('accept', 'reject'):
        return _json_err(request, 'INVALID_REQUEST', 422, 'decision 仅支持 accept 或 reject。')

    if member is None:
        member, denied = resolve_tenant_member(request, write=True)
        if denied is not None or member is None:
            return denied  # type: ignore[return-value]

    run = StoreRun.objects.filter(account=member.account, number=number).first()
    if run is None:
        return _json_err(request, 'RUN_NOT_FOUND', 404, '未找到该运行记录。')

    with transaction.atomic():
        locked_run = StoreRun.objects.select_for_update().get(pk=run.pk)
        binding = StoreRunMatterBinding.objects.select_for_update().filter(run=locked_run).first()
        if binding is None:
            return _json_err(request, 'MATTER_BINDING_NOT_FOUND', 404, '该运行尚未绑定任何事项。')

        if request.user.pk in {locked_run.started_by_id, binding.bound_by_id}:
            return _json_err(
                request,
                'INDEPENDENT_RECIPIENT_REQUIRED',
                409,
                '独立接收人守卫：运行发起人或事项绑定发起人不得自行确认验收。',
            )

        binding.independent_recipient = request.user
        binding.recipient_acceptance_state = (
            'accepted_by_recipient' if decision == 'accept' else 'rejected_by_recipient'
        )
        binding.recipient_decided_at = timezone.now()
        binding.save(
            update_fields=[
                'independent_recipient',
                'recipient_acceptance_state',
                'recipient_decided_at',
            ]
        )
        AuditEvent.objects.create(
            actor=request.user,
            account=member.account,
            action='store.run_matter_receipt_decided',
            request_id=getattr(request, 'request_id', uuid.uuid4()),
        )

    return seller_json_response(_governance_envelope(locked_run))
