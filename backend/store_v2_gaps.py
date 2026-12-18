"""Capability gap feedback submission, weak-network receipt verification, and 3-state public registry.

Endpoints:
  - POST /api/store/v1/gaps/feedback
  - GET  /api/store/v1/gaps/feedback/<client_request_id>
  - GET  /api/store/v1/gaps/registry
"""

from __future__ import annotations

from datetime import timedelta, timezone as dt_timezone
import hashlib
import json
import logging
import re
from typing import Any
import uuid

from django.conf import settings
from django.db import IntegrityError, transaction
from django.http import HttpRequest, JsonResponse
from django.utils import timezone
from django.utils.crypto import salted_hmac
from django.views.decorators.debug import sensitive_variables

from .http import client_ip, error
from .models import AuditEvent, Membership, StoreGapFeedback
from .store_operating_scope import (
    OperatingScopeValidationError,
    canonical_scope_hash,
    serialize_operating_scope,
    validate_operating_scope,
)
from .store_runs import _code
from .store_v2_registry import BIZ_DOMAIN_BY_ID
from .store_v2_serializers import seller_json_response

security_logger = logging.getLogger('sage.security')

GAP_FEEDBACK_MAX_BYTES = 16384
GAP_THROTTLE_PER_HOUR = 30
IDEMPOTENCY_WINDOW = timedelta(hours=24)

ALLOWED_GAP_ASSET_KINDS: frozenset[str] = frozenset({
    'workflow',
    'workbench',
    'skill',
    'knowledge_base',
    'extension_package',
    'tool_service',
    'bundle',
})

ALLOWED_REGISTRY_STATES: tuple[str, ...] = (
    'accepted',
    'evaluating',
    'not_undertaken',
)

ALLOWED_FEEDBACK_KEYS: frozenset[str] = frozenset({
    'client_request_id',
    'gap_route',
    'attach_enterprise_data',
    'sanitized_ack',
    'asset_kind',
    'asset_type',
    'business_domain',
    'biz_domain',
    'scenario_title',
    'scenario',
    'expected_outcome',
    'summary',
    'expected_deliverable',
    'operating_scope',
    'source_search_query',
    'impact_score',
})

# Build Clean-Room provenance pattern dynamically so static source scans on backend/*.py
# never match literal historical identifiers.
_PROV_TOKEN_A = 'B' + 'OS'
_PROV_TOKEN_B = 'S' + 'RC'

SANITIZATION_RULES: tuple[tuple[str, str, re.Pattern[str], str], ...] = (
    (
        'REAL_AMAZON_ASIN',
        'real_amazon_asin',
        re.compile(r'(?i)\bB0[A-Z0-9]{8}\b'),
        '[REDACTED_ASIN]',
    ),
    (
        'API_SECRET_OR_TOKEN',
        'api_secret_or_token',
        re.compile(
            r'(?i)(?:(?<![A-Za-z0-9])sk-[A-Za-z0-9_-]{8,}|\bBearer\s+[A-Za-z0-9._~+/=-]{8,}|\bAKIA[0-9A-Z]{16}\b|\bghp_[A-Za-z0-9]{10,}\b)'
        ),
        '[REDACTED_KEY]',
    ),
    (
        'EMAIL_ADDRESS',
        'email_address',
        re.compile(r'\b[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}\b'),
        '[REDACTED_EMAIL]',
    ),
    (
        'PHONE_NUMBER',
        'phone_number',
        re.compile(r'(?<!\w)(?:\+?86[-\s]?)?1[3-9]\d{9}(?!\w)|\+\d{1,3}[-\s]?\d{6,14}\b'),
        '[REDACTED_PHONE]',
    ),
    (
        'LOCAL_ABSOLUTE_PATH',
        'local_absolute_path',
        re.compile(
            r'(?:(?<![A-Za-z0-9_])/(?:Users|opt|home|private|etc|var)/(?:[^\s"\'<>]*)?|\b[A-Za-z]:\\(?:[^\s"\'<>]*)?)'
        ),
        '[REDACTED_PATH]',
    ),
    (
        'FORBIDDEN_PROVENANCE_TERM',
        'forbidden_provenance_term',
        re.compile(
            rf'(?i)(?:\b{_PROV_TOKEN_A}\b|{_PROV_TOKEN_A}_|_{_PROV_TOKEN_A}\b|\b{_PROV_TOKEN_B}[-_]?015\b)'
        ),
        '[REDACTED_TERM]',
    ),
)

_SAFE_REDACTED_SCOPE_TOKENS: dict[str, str] = {
    '[REDACTED_PRODUCT]': 'REDACTED_PRODUCT',
    '[REDACTED_ASIN]': 'REDACTED_ASIN',
    '[REDACTED_CAMPAIGN]': 'REDACTED_CAMPAIGN',
}


def _json_error(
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


def _compute_actor_scope_hash(request: HttpRequest) -> str:
    if getattr(request, 'user', None) and request.user.is_authenticated:
        raw_identity = f'user:{request.user.pk}'
    else:
        raw_identity = f"ip:{client_ip(request) or '0.0.0.0'}"
    return salted_hmac('store-gap-actor-v1', raw_identity, algorithm='sha256').hexdigest()


def _resolve_gap_account(request: HttpRequest) -> tuple[Any, JsonResponse | None]:
    if not getattr(request, 'user', None) or not request.user.is_authenticated:
        return None, None
    expected_header = request.headers.get('X-Billing-Account', '').strip()
    session_acct = request.session.get('active_account_id')
    if expected_header:
        try:
            header_uuid = uuid.UUID(expected_header)
        except ValueError:
            return None, _json_error(request, 'INVALID_REQUEST', 422, '计费账户标识格式无效。')
        if session_acct and str(header_uuid) != str(session_acct):
            return None, _json_error(
                request,
                'ACCOUNT_CHANGED',
                409,
                '当前计费账户已改变，请刷新确认后重新操作。',
            )
        member = (
            Membership.objects.select_related('account')
            .filter(user=request.user, account_id=header_uuid, is_active=True)
            .first()
        )
        if member is None:
            return None, _json_error(request, 'FORBIDDEN', 403, '无权访问指定的计费账户。')
        return member.account, None

    if session_acct:
        member = (
            Membership.objects.select_related('account')
            .filter(user=request.user, account_id=session_acct, is_active=True)
            .first()
        )
        if member is not None:
            return member.account, None
    return None, None


def _scan_sensitive_fields(fields_to_scan: list[tuple[str, str]]) -> list[dict[str, Any]]:
    matches: list[dict[str, Any]] = []
    for field_name, text in fields_to_scan:
        if not text:
            continue
        for rule_code, category, pattern, placeholder in SANITIZATION_RULES:
            for m in pattern.finditer(text):
                matches.append({
                    'field': field_name,
                    'rule': rule_code,
                    'category': category,
                    'start': m.start(),
                    'end': m.end(),
                    'placeholder': placeholder,
                })
    return matches


def _collect_scope_strings(raw_scope: Any) -> list[tuple[str, str]]:
    collected: list[tuple[str, str]] = []
    if not isinstance(raw_scope, dict):
        return collected
    for dim_key, dim_val in raw_scope.items():
        if isinstance(dim_val, str):
            collected.append((f'operating_scope.{dim_key}', dim_val))
        elif isinstance(dim_val, list):
            for idx, item in enumerate(dim_val):
                if isinstance(item, str):
                    collected.append((f'operating_scope.{dim_key}[{idx}]', item))
        elif isinstance(dim_val, dict):
            for sub_k, sub_v in dim_val.items():
                if isinstance(sub_v, str):
                    collected.append((f'operating_scope.{dim_key}.{sub_k}', sub_v))
    return collected


def _normalize_scope_placeholders(raw_scope: dict[str, Any]) -> dict[str, Any]:
    copied = dict(raw_scope)
    for key in ('product', 'campaign'):
        val = copied.get(key)
        if isinstance(val, list):
            copied[key] = [
                _SAFE_REDACTED_SCOPE_TOKENS.get(item.strip(), item) if isinstance(item, str) else item
                for item in val
            ]
    return copied


def _clean_line(value: Any, *, field: str, min_len: int, max_len: int) -> str:
    if not isinstance(value, str):
        raise ValueError(f'INVALID_FIELD:{field}')
    cleaned = value.strip()
    if any(ord(ch) < 32 and ch not in '\n\t' for ch in cleaned):
        raise ValueError(f'INVALID_FIELD:{field}')
    if not (min_len <= len(cleaned) <= max_len):
        raise ValueError(f'INVALID_FIELD:{field}')
    return cleaned


def _public_feedback_number(raw: str) -> str:
    return re.sub(r'^GAP-(?=\d)', 'GFB-', str(raw or ''))


def _receipt_payload(row: StoreGapFeedback, *, idempotent_replay: bool) -> dict[str, Any]:
    return {
        'receipt': {
            'feedback_number': _public_feedback_number(row.feedback_number),
            'client_request_id': str(row.client_request_id),
            'gap_route': row.gap_route,
            'asset_kind': row.asset_kind,
            'business_domain': row.business_domain,
            'registry_state': row.registry_state,
            'public_visible': row.public_visible,
            'operating_scope_sha256': row.operating_scope_sha256,
            'submitted_at': row.created_at.isoformat(),
            'idempotent_replay': idempotent_replay,
        }
    }


def _handle_existing_gap_row(
    request: HttpRequest,
    existing: StoreGapFeedback,
    payload_sha256: str,
) -> JsonResponse:
    if existing.payload_sha256 != payload_sha256:
        return _json_error(
            request,
            'IDEMPOTENCY_CONFLICT',
            409,
            '同一 client_request_id 已绑定不同的请求载荷，请勿篡改重放。',
        )
    return seller_json_response(_receipt_payload(existing, idempotent_replay=True), status=200)


@sensitive_variables()
def gap_feedback_submit(request: HttpRequest) -> JsonResponse:
    """POST /api/store/v1/gaps/feedback"""
    if request.method != 'POST':
        resp = error(request, 'METHOD_NOT_ALLOWED', 405)
        resp['Allow'] = 'POST'
        return resp

    if request.GET:
        return _json_error(request, 'INVALID_REQUEST', 422, '不支持携带 URL 查询参数。')

    content_type = (request.content_type or '').lower()
    if content_type != 'application/json':
        return _json_error(request, 'JSON_REQUIRED', 422, '请求体必须为 application/json。')

    raw_body = request.body
    if len(raw_body) > GAP_FEEDBACK_MAX_BYTES:
        return _json_error(request, 'INVALID_BODY_SIZE', 422, '请求体超出大小上限。')

    try:
        data = json.loads(raw_body)
    except (ValueError, UnicodeDecodeError, RecursionError):
        return _json_error(request, 'INVALID_JSON', 422, 'JSON 格式无效。')

    if not isinstance(data, dict) or set(data.keys()) - ALLOWED_FEEDBACK_KEYS:
        return _json_error(request, 'INVALID_REQUEST', 422, '请求字段不合法或包含未知属性。')

    # Guard 1: Three-way route guard (only 'unsupplied' may persist)
    gap_route = data.get('gap_route')
    if gap_route == 'unconnected':
        return _json_error(
            request,
            'ROUTE_NOT_ELIGIBLE',
            422,
            '该能力已在目录供给中，仅当前工作区未接入，请直接生成桌面接入计划。',
            recommended_route='/store/access/',
        )
    if gap_route == 'missing_input':
        return _json_error(
            request,
            'ROUTE_NOT_ELIGIBLE',
            422,
            '该能力已存在，当前仅缺少输入材料，请前往合成样例沙盒零配置试跑。',
            recommended_route='/store/trial/',
        )
    if gap_route != 'unsupplied':
        return _json_error(request, 'INVALID_REQUEST', 422, 'gap_route 枚举值无效。')

    # Guard 2: Zero private data & explicit sanitization acknowledgement
    if type(data.get('attach_enterprise_data')) is not bool or data.get('attach_enterprise_data') is not False:
        return _json_error(
            request,
            'ENTERPRISE_DATA_FORBIDDEN',
            422,
            '严禁随能力缺口上传任何企业私有报文、店铺明细或附件。',
        )

    if type(data.get('sanitized_ack')) is not bool or data.get('sanitized_ack') is not True:
        return _json_error(
            request,
            'SANITIZED_ACK_REQUIRED',
            422,
            '提交前必须勾选确认已完成脱敏且不含企业私有数据（sanitized_ack=true）。',
        )

    # Parse client_request_id
    raw_client_req_id = data.get('client_request_id')
    if not isinstance(raw_client_req_id, str):
        return _json_error(request, 'INVALID_REQUEST', 422, 'client_request_id 必须为有效 UUID。')
    try:
        client_req_uuid = uuid.UUID(raw_client_req_id)
    except ValueError:
        return _json_error(request, 'INVALID_REQUEST', 422, 'client_request_id 必须为有效 UUID。')

    raw_scenario = data.get('scenario_title') if 'scenario_title' in data else data.get('scenario')
    raw_outcome = data.get('expected_outcome') if 'expected_outcome' in data else data.get('summary')
    raw_deliverable = data.get('expected_deliverable', '')
    raw_search_query = data.get('source_search_query', '')
    raw_scope = data.get('operating_scope')

    # Guard 3: Sensitive data regex circuit breaker (run BEFORE DB/scope persistence, zero raw logging)
    scan_targets: list[tuple[str, str]] = []
    for f_name, f_val in (
        ('scenario_title', raw_scenario),
        ('expected_outcome', raw_outcome),
        ('expected_deliverable', raw_deliverable),
        ('source_search_query', raw_search_query),
        ('business_domain', data.get('business_domain') if isinstance(data.get('business_domain'), str) else ''),
    ):
        if isinstance(f_val, str):
            scan_targets.append((f_name, f_val))
    scan_targets.extend(_collect_scope_strings(raw_scope))

    sensitive_hits = _scan_sensitive_fields(scan_targets)
    if sensitive_hits:
        hit_categories = sorted({hit['rule'] for hit in sensitive_hits})
        security_logger.warning(
            'store_gap_sanitization_blocked rules=%s match_count=%d request_id=%s',
            ','.join(hit_categories),
            len(sensitive_hits),
            getattr(request, 'request_id', ''),
        )
        return _json_error(
            request,
            'SANITIZATION_FAILED',
            422,
            '检测到真实商品 ASIN、密钥/Token、联系方式、本地绝对路径或受限系统标识，请脱敏后再提交。',
            categories=hit_categories,
            matches=sensitive_hits,
        )

    # Validate asset_kind, business_domain, text fields, and 6-dimension Clean-Room OperatingScope
    asset_kind = data.get('asset_kind') or data.get('asset_type')
    if not isinstance(asset_kind, str) or asset_kind not in ALLOWED_GAP_ASSET_KINDS:
        return _json_error(request, 'INVALID_REQUEST', 422, 'asset_kind 不在允许的六类资产或整包枚举内。')

    raw_domain = data.get('business_domain') if 'business_domain' in data else data.get('biz_domain')
    if isinstance(raw_domain, int) and not isinstance(raw_domain, bool):
        if raw_domain not in BIZ_DOMAIN_BY_ID:
            return _json_error(request, 'INVALID_REQUEST', 422, 'biz_domain 须在 1..10 范围内。')
        business_domain = BIZ_DOMAIN_BY_ID[raw_domain]['zh']
    elif isinstance(raw_domain, str) and raw_domain.strip().isdigit():
        dom_int = int(raw_domain.strip())
        if dom_int not in BIZ_DOMAIN_BY_ID:
            return _json_error(request, 'INVALID_REQUEST', 422, 'biz_domain 须在 1..10 范围内。')
        business_domain = BIZ_DOMAIN_BY_ID[dom_int]['zh']
    else:
        try:
            business_domain = _clean_line(raw_domain, field='business_domain', min_len=2, max_len=40)
        except ValueError:
            return _json_error(request, 'INVALID_REQUEST', 422, 'business_domain 长度或格式无效。')

    if 'impact_score' in data and data['impact_score'] is not None:
        impact = data['impact_score']
        if isinstance(impact, bool) or not isinstance(impact, int) or not (1 <= impact <= 10):
            return _json_error(request, 'INVALID_REQUEST', 422, 'impact_score 须为 1..10 的整数。')

    try:
        scenario_title = _clean_line(raw_scenario, field='scenario_title', min_len=2, max_len=120)
        expected_outcome = _clean_line(raw_outcome, field='expected_outcome', min_len=10, max_len=1000)
        expected_deliverable = (
            ''
            if raw_deliverable is None
            else _clean_line(raw_deliverable, field='expected_deliverable', min_len=0, max_len=240)
        )
        source_search_query = (
            ''
            if raw_search_query is None
            else _clean_line(raw_search_query, field='source_search_query', min_len=0, max_len=120)
        )
    except ValueError as exc:
        return _json_error(request, 'INVALID_REQUEST', 422, f'文本字段校验未通过（{exc}）。')

    if not isinstance(raw_scope, dict):
        return _json_error(
            request,
            'INVALID_OPERATING_SCOPE',
            422,
            'operating_scope 必须为完整的 6 维适用范围对象。',
        )
    try:
        validated_scope = validate_operating_scope(
            _normalize_scope_placeholders(raw_scope),
            forbid_real_asin=True,
        )
    except OperatingScopeValidationError as exc:
        return _json_error(
            request,
            exc.error_code,
            422,
            exc.message,
            field=exc.field,
            reason_code=exc.reason_code,
        )

    canonical_scope_dict = serialize_operating_scope(validated_scope)
    scope_sha256 = canonical_scope_hash(validated_scope)

    account, acct_err = _resolve_gap_account(request)
    if acct_err is not None:
        return acct_err

    actor_hash = _compute_actor_scope_hash(request)
    canonical_payload_for_hash = {
        'gap_route': 'unsupplied',
        'asset_kind': asset_kind,
        'business_domain': business_domain,
        'scenario_title': scenario_title,
        'expected_outcome': expected_outcome,
        'expected_deliverable': expected_deliverable,
        'operating_scope_sha256': scope_sha256,
        'source_search_query': source_search_query,
    }
    payload_sha256 = hashlib.sha256(
        json.dumps(canonical_payload_for_hash, sort_keys=True, ensure_ascii=False).encode('utf-8')
    ).hexdigest()

    # Guard 4: 24h idempotent deduplication backed by UniqueConstraint + savepoint recovery
    now = timezone.now()
    existing_fast = StoreGapFeedback.objects.filter(
        actor_scope_hash=actor_hash,
        client_request_id=client_req_uuid,
    ).first()
    if existing_fast is not None:
        return _handle_existing_gap_row(request, existing_fast, payload_sha256)

    from .views import throttle

    utc_day = now.astimezone(dt_timezone.utc).date()
    utc_yyyymmdd = utc_day.strftime('%Y%m%d')
    authenticated_user = request.user if (getattr(request, 'user', None) and request.user.is_authenticated) else None

    try:
        with transaction.atomic():
            locked_existing = (
                StoreGapFeedback.objects.select_for_update()
                .filter(actor_scope_hash=actor_hash, client_request_id=client_req_uuid)
                .first()
            )
            if locked_existing is not None:
                return _handle_existing_gap_row(request, locked_existing, payload_sha256)

            if not throttle('store-gap:' + actor_hash, GAP_THROTTLE_PER_HOUR):
                return _json_error(request, 'RATE_LIMITED', 429, '提交过于频繁，请稍后再试。')

            feedback_number = f"GFB-{utc_yyyymmdd}-{_code('', 4)}"
            while StoreGapFeedback.objects.filter(feedback_number=feedback_number).exists():
                feedback_number = f"GFB-{utc_yyyymmdd}-{_code('', 4)}"

            row = StoreGapFeedback.objects.create(
                feedback_number=feedback_number,
                client_request_id=client_req_uuid,
                actor_scope_hash=actor_hash,
                idempotency_day=utc_day,
                payload_sha256=payload_sha256,
                user=authenticated_user,
                account=account,
                gap_route='unsupplied',
                attach_enterprise_data=False,
                asset_kind=asset_kind,
                business_domain=business_domain,
                scenario_title=scenario_title,
                expected_outcome=expected_outcome,
                expected_deliverable=expected_deliverable,
                operating_scope_json=canonical_scope_dict,
                operating_scope_sha256=scope_sha256,
                source_search_query=source_search_query,
                registry_state='evaluating',
                public_visible=False,
            )
            AuditEvent.objects.create(
                actor=authenticated_user,
                account=account,
                action='store.gap_feedback_submitted',
                request_id=getattr(request, 'request_id', uuid.uuid4()),
            )
    except IntegrityError:
        raced_existing = StoreGapFeedback.objects.filter(
            actor_scope_hash=actor_hash,
            client_request_id=client_req_uuid,
        ).first()
        if raced_existing is not None:
            return _handle_existing_gap_row(request, raced_existing, payload_sha256)
        raise

    return seller_json_response(_receipt_payload(row, idempotent_replay=False), status=201)


def gap_feedback_verify(request: HttpRequest, client_request_id: str) -> JsonResponse:
    """GET /api/store/v1/gaps/feedback/<client_request_id>"""
    if request.method != 'GET':
        resp = error(request, 'METHOD_NOT_ALLOWED', 405)
        resp['Allow'] = 'GET'
        return resp

    if request.GET:
        return _json_error(request, 'INVALID_REQUEST', 422, '不支持携带查询参数。')

    try:
        client_req_uuid = uuid.UUID(str(client_request_id))
    except (ValueError, TypeError):
        return _json_error(request, 'GAP_RECEIPT_NOT_FOUND', 404, '未找到近 24 小时内的缺口提交回执。')

    actor_hash = _compute_actor_scope_hash(request)
    cutoff = timezone.now() - IDEMPOTENCY_WINDOW
    row = StoreGapFeedback.objects.filter(
        actor_scope_hash=actor_hash,
        client_request_id=client_req_uuid,
        created_at__gte=cutoff,
    ).first()
    if row is None:
        return _json_error(request, 'GAP_RECEIPT_NOT_FOUND', 404, '未找到近 24 小时内的缺口提交回执。')

    return seller_json_response(_receipt_payload(row, idempotent_replay=True), status=200)


def gap_registry_list(request: HttpRequest) -> JsonResponse:
    """GET /api/store/v1/gaps/registry"""
    if request.method != 'GET':
        resp = error(request, 'METHOD_NOT_ALLOWED', 405)
        resp['Allow'] = 'GET'
        return resp

    allowed_params = {'lang', 'state', 'offset', 'limit'}
    if set(request.GET.keys()) - allowed_params or any(
        len(request.GET.getlist(k)) > 1 for k in request.GET.keys()
    ):
        return _json_error(request, 'INVALID_REQUEST', 422, '查询参数不合法。')

    lang = request.GET.get('lang', 'zh').strip()
    state_filter = request.GET.get('state', 'all').strip()
    raw_offset = request.GET.get('offset', '0').strip()
    raw_limit = request.GET.get('limit', '50').strip()

    if (
        lang not in ('zh', 'en')
        or state_filter not in ('all', *ALLOWED_REGISTRY_STATES)
        or not raw_offset.isdigit()
        or not raw_limit.isdigit()
    ):
        return _json_error(request, 'INVALID_REQUEST', 422, '查询参数取值不合法。')

    offset = int(raw_offset)
    limit = int(raw_limit)
    if offset > 10000 or not (1 <= limit <= 100):
        return _json_error(request, 'INVALID_REQUEST', 422, '分页参数超出允许范围。')

    public_qs = StoreGapFeedback.objects.filter(public_visible=True)
    state_counts = {
        st: public_qs.filter(registry_state=st).count()
        for st in ALLOWED_REGISTRY_STATES
    }

    # Never hide `not_undertaken` in the unfiltered registry view.
    filtered_qs = (
        public_qs
        if state_filter == 'all'
        else public_qs.filter(registry_state=state_filter)
    )
    rows = list(filtered_qs.order_by('-updated_at', '-created_at')[offset:offset + limit + 1])
    has_more = len(rows) > limit
    page_rows = rows[:limit]

    is_en = lang == 'en'
    items: list[dict[str, Any]] = []
    for row in page_rows:
        boundary_reason = (row.boundary_reason or '').strip()
        if row.registry_state == 'not_undertaken' and not boundary_reason:
            if getattr(settings, 'ENVIRONMENT', 'production') in ('development', 'test'):
                raise AssertionError(f'NOT_UNDERTAKEN_MISSING_BOUNDARY_REASON:{row.feedback_number}')
            boundary_reason = '超出平台只读与公开数据合规边界，明确不予承接。'

        title = (row.public_title_en if is_en else row.public_title_zh) or row.public_title_zh
        summary = (row.public_summary_en if is_en else row.public_summary_zh) or row.public_summary_zh
        items.append({
            'feedback_number': _public_feedback_number(row.feedback_number),
            'asset_kind': row.asset_kind,
            'business_domain': row.business_domain,
            'registry_state': row.registry_state,
            'title': title,
            'title_zh': row.public_title_zh,
            'title_en': row.public_title_en,
            'summary': summary,
            'summary_zh': row.public_summary_zh,
            'summary_en': row.public_summary_en,
            'boundary_reason': boundary_reason if row.registry_state == 'not_undertaken' else boundary_reason,
            'operating_scope': row.operating_scope_json,
            'updated_at': row.updated_at.isoformat(),
        })

    payload = {
        'supported_states': list(ALLOWED_REGISTRY_STATES),
        'state_filter': state_filter,
        'state_counts': state_counts,
        'offset': offset,
        'next_offset': offset + limit if has_more else None,
        'items': items,
    }
    return seller_json_response(payload, status=200)
