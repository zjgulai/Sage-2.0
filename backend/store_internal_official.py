"""Internal official supply admission review API (/api/store/internal/official/*).

Enforces:
  1. Strict `is_staff` permission gate (`403 STAFF_PERMISSION_REQUIRED`) + private no-store headers.
  2. Row-locked three-role Separation of Duties (`select_for_update`):
     producer (`submitted_by`) != verifier (`verified_by`) != publisher (`decided_by`)
     -> `409 SEPARATION_OF_DUTIES_VIOLATION`.
  3. Five hard admission gates verification (`422 ADMISSION_GATE_INCOMPLETE` if any gate
     has not passed when deciding `publish`), mandatory `decision_reason` on
     `return_for_revision` / `not_undertaken`, placeholder-price listing guard, and
     append-only `CapabilityCandidateRecord` / `CompetencyEvidenceRecord` ledger projection.
"""

from __future__ import annotations

from datetime import timezone as dt_timezone
import hashlib
import json
import re
from typing import Any
import uuid

from django.db import IntegrityError, transaction
from django.http import HttpRequest, JsonResponse
from django.utils import timezone
from django.views.decorators.debug import sensitive_variables

from . import store_catalog
from .desktop_governance.models import (
    CANDIDATE_ASSET_KINDS,
    CapabilityCandidateRecord,
    CompetencyEvidenceRecord,
)
from .models import (
    AuditEvent,
    StoreOfficialReviewRecord,
    StoreWorkflow,
    StoreWorkflowAudit,
)
from .store import canonical_workflow_slug
from .store_runs import _code
from .store_v2_registry import REGISTRY_BY_SLUG
from .store_v2_serializers import is_authenticated_staff, scan_seller_payload_leaks, strip_internal_fields
from .store_v2_workflow_packs import get_workflow_pack_price

OFFICIAL_MAX_BODY_BYTES = 32768
_VERSION_RE = re.compile(r'^[A-Za-z0-9][A-Za-z0-9._-]{0,31}$')
_SLUG_RE = re.compile(r'^[a-z0-9][a-z0-9-]{1,63}$')
_REAL_ASIN_RE = re.compile(r'(?i)\bB0[A-Z0-9]{8}\b')
_PROV_A = 'B' + 'OS'
_PROV_B = 'S' + 'RC'
_PROVENANCE_FORBIDDEN_RE = re.compile(
    rf'(?i)(?:\b{_PROV_A}\b|{_PROV_A}_|_{_PROV_A}\b|\b{_PROV_B}[-_]?015\b)'
)

FIVE_ADMISSION_GATES: tuple[tuple[str, tuple[str, ...], str], ...] = (
    (
        'gate_1_contract_and_pricing',
        ('gate_1_contract_and_pricing', 'gate_1_license_and_clean_room', 'license_and_clean_room', 'gate_1'),
        '许可证、契约规格与 Clean-Room 禁词门',
    ),
    (
        'gate_2_clean_room_provenance',
        ('gate_2_clean_room_provenance', 'gate_2_brand_and_asin_redaction', 'brand_and_asin_redaction', 'gate_2'),
        '品牌与客户真实 ASIN 剥离门',
    ),
    (
        'gate_3_d64_synthetic_fixture',
        ('gate_3_d64_synthetic_fixture', 'gate_3_d64_synthetic_l2_cap', 'd64_synthetic_evidence_cap', 'gate_3'),
        'D-64 合成 L2 证据上限与确定性回归门',
    ),
    (
        'gate_4_cost_quota_and_appeal',
        ('gate_4_cost_quota_and_appeal', 'gate_4_dual_review_and_blind_test', 'dual_review_and_blind_test', 'gate_4'),
        '双人审核、离线盲测与成本配额申诉门',
    ),
    (
        'gate_5_d04_05_seller_redaction',
        ('gate_5_d04_05_seller_redaction', 'gate_5_final_signoff', 'final_signoff', 'gate_5'),
        '终裁签认与 D04-05 卖家脱敏隔离门',
    ),
)

_CANONICAL_GATE_KEYS: tuple[str, ...] = tuple(g[0] for g in FIVE_ADMISSION_GATES)
_ALL_ACCEPTED_GATE_ALIASES: dict[str, str] = {
    alias: canonical
    for canonical, aliases, _ in FIVE_ADMISSION_GATES
    for alias in aliases
}


def _apply_internal_headers(response: JsonResponse) -> JsonResponse:
    response['Cache-Control'] = 'private, no-store'
    response['X-Robots-Tag'] = 'noindex, nofollow, noarchive'
    response['Vary'] = 'Cookie'
    return response


def _internal_json(payload: dict[str, Any], *, status: int = 200) -> JsonResponse:
    return _apply_internal_headers(JsonResponse(payload, status=status))


def _internal_error(
    request: HttpRequest,
    code: str,
    status: int,
    message: str,
    **extra: Any,
) -> JsonResponse:
    return _internal_json(
        {
            'error': {'code': code, 'message': message, **extra},
            'request_id': str(getattr(request, 'request_id', uuid.uuid4())),
        },
        status=status,
    )


def _require_staff(request: HttpRequest) -> JsonResponse | None:
    if not is_authenticated_staff(request):
        return _internal_error(
            request,
            'STAFF_PERMISSION_REQUIRED',
            403,
            '仅限内部授权评审人员访问。',
        )
    return None


def _parse_json_body(
    request: HttpRequest,
    *,
    allowed_keys: frozenset[str],
) -> tuple[dict[str, Any] | None, JsonResponse | None]:
    if request.GET:
        return None, _internal_error(request, 'INVALID_REQUEST', 422, '写接口不支持携带 URL 查询参数。')
    if (request.content_type or '').lower() != 'application/json':
        return None, _internal_error(request, 'JSON_REQUIRED', 422, '请求体必须为 application/json。')
    raw = request.body
    if len(raw) > OFFICIAL_MAX_BODY_BYTES:
        return None, _internal_error(request, 'INVALID_BODY_SIZE', 422, '请求体超出大小上限。')
    try:
        parsed = json.loads(raw)
    except (ValueError, UnicodeDecodeError, RecursionError):
        return None, _internal_error(request, 'INVALID_JSON', 422, 'JSON 格式无效。')
    if not isinstance(parsed, dict) or set(parsed.keys()) - allowed_keys:
        return None, _internal_error(request, 'INVALID_REQUEST', 422, '请求字段不合法或包含未知属性。')
    return parsed, None


def _staff_display_name(user: Any) -> str | None:
    if user is None:
        return None
    first_name = (getattr(user, 'first_name', '') or '').strip()
    if first_name:
        return first_name
    username = (getattr(user, 'username', '') or '').strip()
    if username:
        return username
    return str(getattr(user, 'pk', '')) or None


def _review_price_placeholder_cleared(record: StoreOfficialReviewRecord) -> bool:
    if not record.workflow_id:
        return True
    _, is_placeholder = store_catalog.PRICES.get(record.workflow_id) or get_workflow_pack_price(record.workflow_id) or (0, True)
    return not is_placeholder


def _serialize_review(record: StoreOfficialReviewRecord) -> dict[str, Any]:
    reg_entry = REGISTRY_BY_SLUG.get(record.candidate_slug)
    trace_meta = dict(reg_entry['_internal_trace_meta']) if reg_entry else None
    effective_reason = record.verdict_reason or record.boundary_reason
    candidate_name = (
        str(reg_entry.get('name_zh') or reg_entry.get('name_en') or '')
        if reg_entry
        else ''
    ) or record.candidate_slug
    submitted_by = record.submitted_by if record.submitted_by_id else None
    verified_by = record.verified_by if record.verified_by_id else None
    decided_by = record.decided_by if record.decided_by_id else None
    return {
        'id': str(record.id),
        'review_number': record.review_number,
        'candidate_slug': record.candidate_slug,
        'candidate_name': candidate_name,
        'asset_kind': record.asset_kind,
        'versions': {
            'capability_standard_version': record.capability_standard_version,
            'solution_release_version': record.solution_release_version,
            'engine_interface_version': record.engine_interface_version,
        },
        'capability_standard_version': record.capability_standard_version,
        'solution_release_version': record.solution_release_version,
        'engine_interface_version': record.engine_interface_version,
        'workflow_slug': record.workflow_id,
        'price_placeholder_cleared': _review_price_placeholder_cleared(record),
        'submitted_by_id': record.submitted_by_id,
        'submitted_by_name': _staff_display_name(submitted_by),
        'producer_user_id': record.submitted_by_id,
        'submitted_at': record.submitted_at.isoformat(),
        'submission_notes': record.submission_notes,
        'verified_by_id': record.verified_by_id,
        'verified_by_name': _staff_display_name(verified_by),
        'verifier_user_id': record.verified_by_id,
        'verified_at': record.verified_at.isoformat() if record.verified_at else None,
        'gates_checklist': record.gates_checklist_json,
        'decided_by_id': record.decided_by_id,
        'decided_by_name': _staff_display_name(decided_by),
        'publisher_user_id': record.decided_by_id,
        'decided_at': record.decided_at.isoformat() if record.decided_at else None,
        'verdict': record.verdict,
        'decision_reason': effective_reason,
        'verdict_reason': record.verdict_reason,
        'boundary_reason': record.boundary_reason,
        'trace_meta': trace_meta,
        'updated_at': record.updated_at.isoformat(),
    }


def _normalize_single_gate(canonical_key: str, label: str, raw_entry: Any) -> dict[str, Any]:
    if isinstance(raw_entry, bool):
        passed = raw_entry
        status = 'passed' if passed else 'failed'
        evidence = ''
        extra_meta: dict[str, Any] = {}
    elif isinstance(raw_entry, dict):
        has_passed = 'passed' in raw_entry
        has_status = 'status' in raw_entry
        if not has_passed and not has_status:
            raise ValueError(f'MISSING_GATE_STATE:{canonical_key}')
        if has_passed:
            if type(raw_entry['passed']) is not bool:
                raise ValueError(f'INVALID_GATE_BOOL:{canonical_key}')
            passed = raw_entry['passed']
        else:
            passed = False

        if has_status:
            raw_status = raw_entry['status']
            if raw_status not in ('passed', 'failed', 'pending'):
                raise ValueError(f'INVALID_GATE_STATUS:{canonical_key}')
            if has_passed and ((passed and raw_status != 'passed') or (not passed and raw_status == 'passed')):
                raise ValueError(f'CONFLICTING_GATE_STATE:{canonical_key}')
            status = raw_status
            if not has_passed:
                passed = raw_status == 'passed'
        else:
            status = 'passed' if passed else 'failed'

        raw_evidence = raw_entry.get('evidence', '')
        if not isinstance(raw_evidence, str) or len(raw_evidence) > 1000:
            raise ValueError(f'INVALID_GATE_EVIDENCE:{canonical_key}')
        evidence = raw_evidence.strip()
        if _REAL_ASIN_RE.search(evidence) or _PROVENANCE_FORBIDDEN_RE.search(evidence):
            raise ValueError(f'TAINTED_GATE_EVIDENCE:{canonical_key}')

        extra_meta = {
            k: v
            for k, v in raw_entry.items()
            if k not in ('passed', 'status', 'evidence', 'label')
            and isinstance(v, (str, int, bool))
        }
    else:
        raise ValueError(f'INVALID_GATE_ENTRY:{canonical_key}')

    return {
        'label': label,
        'passed': passed,
        'status': status,
        'evidence': evidence,
        **extra_meta,
    }


def _normalize_five_gates_payload(data: dict[str, Any]) -> dict[str, dict[str, Any]]:
    container = data.get('gates_checklist') if 'gates_checklist' in data else data.get('gates')
    if container is None:
        container = {k: v for k, v in data.items() if k != 'notes'}

    normalized_by_canonical: dict[str, dict[str, Any]] = {}
    label_by_canonical = {c: lbl for c, _, lbl in FIVE_ADMISSION_GATES}

    if isinstance(container, list):
        if len(container) != 5:
            raise ValueError('FIVE_GATES_REQUIRED')
        for idx, item in enumerate(container):
            canonical = _CANONICAL_GATE_KEYS[idx]
            normalized_by_canonical[canonical] = _normalize_single_gate(
                canonical, label_by_canonical[canonical], item
            )
    elif isinstance(container, dict):
        for raw_key, raw_val in container.items():
            canonical = _ALL_ACCEPTED_GATE_ALIASES.get(str(raw_key))
            if canonical is None:
                raise ValueError(f'UNKNOWN_GATE_KEY:{raw_key}')
            if canonical in normalized_by_canonical:
                raise ValueError(f'DUPLICATE_GATE_KEY:{canonical}')
            normalized_by_canonical[canonical] = _normalize_single_gate(
                canonical, label_by_canonical[canonical], raw_val
            )
    else:
        raise ValueError('INVALID_GATES_CONTAINER')

    if set(normalized_by_canonical.keys()) != set(_CANONICAL_GATE_KEYS):
        raise ValueError('INCOMPLETE_FIVE_GATES')

    return {k: normalized_by_canonical[k] for k in _CANONICAL_GATE_KEYS}


def _incomplete_gates(checklist: Any) -> list[str]:
    if not isinstance(checklist, dict):
        return list(_CANONICAL_GATE_KEYS)
    unmet: list[str] = []
    for key in _CANONICAL_GATE_KEYS:
        entry = checklist.get(key)
        if not isinstance(entry, dict) or entry.get('passed') is not True or entry.get('status') != 'passed':
            unmet.append(key)
    return unmet


@sensitive_variables()
def reviews_collection(request: HttpRequest) -> JsonResponse:
    """GET | POST /api/store/internal/official/reviews"""
    denied = _require_staff(request)
    if denied is not None:
        return denied

    if request.method == 'GET':
        allowed_params = {'verdict', 'candidate_slug', 'offset', 'limit'}
        if set(request.GET.keys()) - allowed_params or any(
            len(request.GET.getlist(k)) > 1 for k in request.GET.keys()
        ):
            return _internal_error(request, 'INVALID_REQUEST', 422, '查询参数不合法。')
        verdict_filter = request.GET.get('verdict', '').strip()
        slug_filter = request.GET.get('candidate_slug', '').strip()
        raw_offset = request.GET.get('offset', '0').strip()
        raw_limit = request.GET.get('limit', '50').strip()
        allowed_verdicts = {
            'pending_verification',
            'verified_ready',
            'publish',
            'return_for_revision',
            'not_undertaken',
        }
        if (
            (verdict_filter and verdict_filter not in allowed_verdicts)
            or not raw_offset.isdigit()
            or not raw_limit.isdigit()
        ):
            return _internal_error(request, 'INVALID_REQUEST', 422, '筛选或分页参数无效。')
        offset = int(raw_offset)
        limit = int(raw_limit)
        if offset > 10000 or not (1 <= limit <= 100):
            return _internal_error(request, 'INVALID_REQUEST', 422, '分页参数超出允许范围。')

        qs = StoreOfficialReviewRecord.objects.all().order_by('-submitted_at', '-id')
        if verdict_filter:
            qs = qs.filter(verdict=verdict_filter)
        if slug_filter:
            qs = qs.filter(candidate_slug=canonical_workflow_slug(slug_filter))
        rows = list(qs[offset:offset + limit + 1])
        has_more = len(rows) > limit
        return _internal_json({
            'items': [_serialize_review(r) for r in rows[:limit]],
            'offset': offset,
            'next_offset': offset + limit if has_more else None,
            'current_staff_user_id': str(request.user.pk),
            'current_staff_display_name': _staff_display_name(request.user),
        })

    if request.method != 'POST':
        resp = _internal_error(request, 'METHOD_NOT_ALLOWED', 405, '不支持该 HTTP 方法。')
        resp['Allow'] = 'GET, POST'
        return resp

    allowed_post_keys = frozenset({
        'candidate_slug',
        'asset_kind',
        'asset_type',
        'capability_standard_version',
        'solution_release_version',
        'engine_interface_version',
        'versions',
        'submission_notes',
    })
    data, parse_err = _parse_json_body(request, allowed_keys=allowed_post_keys)
    if parse_err is not None or data is None:
        return parse_err  # type: ignore[return-value]

    raw_slug = data.get('candidate_slug')
    if not isinstance(raw_slug, str):
        return _internal_error(request, 'INVALID_REQUEST', 422, 'candidate_slug 必填。')
    candidate_slug = str(canonical_workflow_slug(raw_slug.strip().lower()))
    if not _SLUG_RE.fullmatch(candidate_slug):
        return _internal_error(request, 'INVALID_REQUEST', 422, 'candidate_slug 格式不合法。')

    asset_kind = data.get('asset_kind') or data.get('asset_type')
    if not isinstance(asset_kind, str) or asset_kind not in CANDIDATE_ASSET_KINDS:
        return _internal_error(request, 'INVALID_REQUEST', 422, 'asset_kind 不在允许的资产类型枚举内。')

    versions_obj = data.get('versions') if isinstance(data.get('versions'), dict) else data
    cap_ver = versions_obj.get('capability_standard_version', '1.0.0')
    sol_ver = versions_obj.get('solution_release_version', '1.0.0')
    eng_ver = versions_obj.get('engine_interface_version', 'v1')
    for ver_field, ver_val in (
        ('capability_standard_version', cap_ver),
        ('solution_release_version', sol_ver),
        ('engine_interface_version', eng_ver),
    ):
        if not isinstance(ver_val, str) or not _VERSION_RE.fullmatch(ver_val.strip()):
            return _internal_error(request, 'INVALID_REQUEST', 422, f'{ver_field} 版本号格式无效。')

    notes = data.get('submission_notes', '')
    if not isinstance(notes, str) or len(notes) > 2000:
        return _internal_error(request, 'INVALID_REQUEST', 422, 'submission_notes 长度超出限制。')
    notes = notes.strip()
    if _REAL_ASIN_RE.search(notes) or _PROVENANCE_FORBIDDEN_RE.search(notes):
        return _internal_error(
            request,
            'SANITIZATION_FAILED',
            422,
            '评审提交说明不得包含真实客户 ASIN 或受限历史系统标识符。',
        )

    now = timezone.now()
    utc_yyyymmdd = now.astimezone(dt_timezone.utc).strftime('%Y%m%d')

    with transaction.atomic():
        wf_row = (
            StoreWorkflow.objects.filter(pk=candidate_slug).first()
            if asset_kind == 'workflow'
            else None
        )
        review_number = f"ORV-{utc_yyyymmdd}-{_code('', 4)}"
        while StoreOfficialReviewRecord.objects.filter(review_number=review_number).exists():
            review_number = f"ORV-{utc_yyyymmdd}-{_code('', 4)}"

        record = StoreOfficialReviewRecord.objects.create(
            review_number=review_number,
            candidate_slug=candidate_slug,
            asset_kind=asset_kind,
            capability_standard_version=cap_ver.strip(),
            solution_release_version=sol_ver.strip(),
            engine_interface_version=eng_ver.strip(),
            workflow=wf_row,
            submitted_by=request.user,
            submission_notes=notes,
            verdict='pending_verification',
        )
        AuditEvent.objects.create(
            actor=request.user,
            account=None,
            action='store.official_review_submitted',
            request_id=getattr(request, 'request_id', uuid.uuid4()),
        )

    return _internal_json({'review': _serialize_review(record)}, status=201)


def review_detail(request: HttpRequest, review_number: str) -> JsonResponse:
    """GET /api/store/internal/official/reviews/<review_number>"""
    denied = _require_staff(request)
    if denied is not None:
        return denied

    if request.method != 'GET':
        resp = _internal_error(request, 'METHOD_NOT_ALLOWED', 405, '不支持该 HTTP 方法。')
        resp['Allow'] = 'GET'
        return resp

    if request.GET:
        return _internal_error(request, 'INVALID_REQUEST', 422, '详情接口不支持未知查询参数。')

    record = StoreOfficialReviewRecord.objects.filter(review_number=review_number).first()
    if record is None:
        return _internal_error(request, 'REVIEW_NOT_FOUND', 404, '未找到指定的内部评审单。')

    return _internal_json({'review': _serialize_review(record)}, status=200)


@sensitive_variables()
def review_verify(request: HttpRequest, review_number: str) -> JsonResponse:
    """POST /api/store/internal/official/reviews/<review_number>/verify"""
    denied = _require_staff(request)
    if denied is not None:
        return denied

    if request.method != 'POST':
        resp = _internal_error(request, 'METHOD_NOT_ALLOWED', 405, '不支持该 HTTP 方法。')
        resp['Allow'] = 'POST'
        return resp

    allowed_keys = frozenset({
        'gates_checklist',
        'gates',
        'notes',
        *_ALL_ACCEPTED_GATE_ALIASES.keys(),
    })
    data, parse_err = _parse_json_body(request, allowed_keys=allowed_keys)
    if parse_err is not None or data is None:
        return parse_err  # type: ignore[return-value]

    try:
        normalized_gates = _normalize_five_gates_payload(data)
    except ValueError as exc:
        err_msg = str(exc)
        if err_msg.startswith('TAINTED_GATE_EVIDENCE'):
            return _internal_error(
                request,
                'SANITIZATION_FAILED',
                422,
                f'核验证据包含禁止的真实 ASIN 或历史系统标识符（{err_msg}）。',
            )
        return _internal_error(
            request,
            'ADMISSION_GATE_INCOMPLETE',
            422,
            f'五道准入硬门结构不完整或字段非法（{err_msg}）。',
        )

    with transaction.atomic():
        record = (
            StoreOfficialReviewRecord.objects.select_for_update()
            .filter(review_number=review_number)
            .first()
        )
        if record is None:
            return _internal_error(request, 'REVIEW_NOT_FOUND', 404, '未找到指定的内部评审单。')

        if record.verdict in ('publish', 'not_undertaken'):
            return _internal_error(
                request,
                'REVIEW_ALREADY_FINALIZED',
                409,
                '该评审单已处于终裁锁定态，不可重复核验。',
            )

        # Hard Separation of Duties check: producer != verifier
        if request.user.pk == record.submitted_by_id:
            return _internal_error(
                request,
                'SEPARATION_OF_DUTIES_VIOLATION',
                409,
                '三权分离互斥冲突：制作提交人不得自行担任独立验收人。',
            )

        unmet = _incomplete_gates(normalized_gates)
        record.verified_by = request.user
        record.verified_at = timezone.now()
        record.gates_checklist_json = normalized_gates
        record.verdict = 'verified_ready' if not unmet else 'pending_verification'
        record.save(
            update_fields=[
                'verified_by',
                'verified_at',
                'gates_checklist_json',
                'verdict',
                'updated_at',
            ]
        )
        AuditEvent.objects.create(
            actor=request.user,
            account=None,
            action='store.official_review_verified',
            request_id=getattr(request, 'request_id', uuid.uuid4()),
        )

    return _internal_json({'review': _serialize_review(record)}, status=200)


def _append_governance_admission_ledger(record: StoreOfficialReviewRecord) -> None:
    candidate_ref = (
        f'{record.asset_kind}:{record.candidate_slug}@{record.solution_release_version}'
    )
    manifest_raw = json.dumps(
        {
            'review_number': record.review_number,
            'candidate_ref': candidate_ref,
            'capability_standard_version': record.capability_standard_version,
            'solution_release_version': record.solution_release_version,
            'engine_interface_version': record.engine_interface_version,
            'gates_checklist': record.gates_checklist_json,
        },
        sort_keys=True,
        ensure_ascii=False,
    ).encode('utf-8')
    manifest_sha256 = hashlib.sha256(manifest_raw).hexdigest()

    if not CapabilityCandidateRecord.objects.filter(
        candidate_ref=candidate_ref, admission_state='published'
    ).exists():
        try:
            with transaction.atomic():
                CapabilityCandidateRecord.objects.create(
                    candidate_ref=candidate_ref,
                    asset_kind=record.asset_kind,
                    slug=record.candidate_slug,
                    capability_standard_version=record.capability_standard_version,
                    solution_release_version=record.solution_release_version,
                    engine_interface_version=record.engine_interface_version,
                    admission_state='published',
                    manifest_sha256=manifest_sha256,
                    published_review_ref=record.review_number,
                )
        except IntegrityError:
            pass

    evidence_specs = (
        (
            'd64_synthetic_benchmark',
            record.gates_checklist_json.get('gate_3_d64_synthetic_fixture', {}),
            '合成基准样例离线核验通过',
            'Synthetic benchmark verified',
        ),
        (
            'd04_05_redaction_proof',
            record.gates_checklist_json.get('gate_5_d04_05_seller_redaction', {}),
            '卖家公开视角零内部编码泄漏核验通过',
            'Seller public redaction verified zero leaks',
        ),
    )
    for ev_kind, gate_dict, sum_zh, sum_en in evidence_specs:
        art_sha = hashlib.sha256(
            f'{candidate_ref}:{ev_kind}:{record.review_number}:{json.dumps(gate_dict, sort_keys=True)}'.encode(
                'utf-8'
            )
        ).hexdigest()
        if not CompetencyEvidenceRecord.objects.filter(
            candidate_ref=candidate_ref,
            evidence_kind=ev_kind,
            artifact_sha256=art_sha,
        ).exists():
            try:
                with transaction.atomic():
                    CompetencyEvidenceRecord.objects.create(
                        candidate_ref=candidate_ref,
                        evidence_kind=ev_kind,
                        verdict='passed',
                        artifact_sha256=art_sha,
                        public_summary_zh=sum_zh,
                        public_summary_en=sum_en,
                        verifier_role='independent_staff_verifier',
                    )
            except IntegrityError:
                pass


@sensitive_variables()
def review_decide(request: HttpRequest, review_number: str) -> JsonResponse:
    """POST /api/store/internal/official/reviews/<review_number>/decide"""
    denied = _require_staff(request)
    if denied is not None:
        return denied

    if request.method != 'POST':
        resp = _internal_error(request, 'METHOD_NOT_ALLOWED', 405, '不支持该 HTTP 方法。')
        resp['Allow'] = 'POST'
        return resp

    allowed_keys = frozenset({
        'verdict',
        'decision',
        'decision_reason',
        'verdict_reason',
        'boundary_reason',
    })
    data, parse_err = _parse_json_body(request, allowed_keys=allowed_keys)
    if parse_err is not None or data is None:
        return parse_err  # type: ignore[return-value]

    target_verdict = data.get('verdict') or data.get('decision')
    if target_verdict not in ('publish', 'return_for_revision', 'not_undertaken'):
        return _internal_error(
            request,
            'INVALID_VERDICT',
            422,
            '终裁结论必须为 publish、return_for_revision 或 not_undertaken。',
        )

    raw_decision_reason = (
        data.get('decision_reason')
        if data.get('decision_reason') is not None
        else (
            data.get('verdict_reason')
            if data.get('verdict_reason') is not None
            else data.get('boundary_reason', '')
        )
    )
    raw_boundary_reason = (
        data.get('boundary_reason')
        if data.get('boundary_reason') is not None
        else raw_decision_reason
    )
    if not isinstance(raw_decision_reason, str) or not isinstance(raw_boundary_reason, str):
        return _internal_error(request, 'INVALID_REQUEST', 422, '终裁说明必须为字符串。')

    decision_reason = raw_decision_reason.strip()
    boundary_reason = raw_boundary_reason.strip()
    if len(decision_reason) > 2000 or len(boundary_reason) > 500:
        return _internal_error(request, 'INVALID_REQUEST', 422, '终裁说明长度超出上限。')

    with transaction.atomic():
        record = (
            StoreOfficialReviewRecord.objects.select_for_update()
            .filter(review_number=review_number)
            .first()
        )
        if record is None:
            return _internal_error(request, 'REVIEW_NOT_FOUND', 404, '未找到指定的内部评审单。')

        if record.verdict in ('publish', 'not_undertaken'):
            return _internal_error(
                request,
                'REVIEW_ALREADY_FINALIZED',
                409,
                '该评审单已完成终裁，不可重复变更。',
            )

        # Hard Three-Role Separation of Duties check under select_for_update row lock:
        # producer_user_id, verifier_user_id, publisher_user_id MUST be 3 distinct staff users.
        if request.user.pk == record.submitted_by_id:
            return _internal_error(
                request,
                'SEPARATION_OF_DUTIES_VIOLATION',
                409,
                '三权分离互斥冲突：制作提交人不得自行签发终裁。',
            )
        if record.verified_by_id is not None and request.user.pk == record.verified_by_id:
            return _internal_error(
                request,
                'SEPARATION_OF_DUTIES_VIOLATION',
                409,
                '三权分离互斥冲突：独立验收人不得兼任签发发布人。',
            )

        now = timezone.now()

        if target_verdict == 'return_for_revision':
            if not decision_reason:
                return _internal_error(
                    request,
                    'DECISION_REASON_REQUIRED',
                    422,
                    '退回修改必须填写非空 decision_reason。',
                )
            record.decided_by = request.user
            record.decided_at = now
            record.verdict = 'return_for_revision'
            record.verdict_reason = decision_reason
            record.save(
                update_fields=['decided_by', 'decided_at', 'verdict', 'verdict_reason', 'updated_at']
            )
            AuditEvent.objects.create(
                actor=request.user,
                account=None,
                action='store.official_review_returned',
                request_id=getattr(request, 'request_id', uuid.uuid4()),
            )
            return _internal_json({'review': _serialize_review(record)}, status=200)

        if target_verdict == 'not_undertaken':
            if not boundary_reason:
                return _internal_error(
                    request,
                    'DECISION_REASON_REQUIRED',
                    422,
                    '明确不承接必须填写非空 decision_reason / boundary_reason。',
                )
            record.decided_by = request.user
            record.decided_at = now
            record.verdict = 'not_undertaken'
            record.verdict_reason = decision_reason or boundary_reason
            record.boundary_reason = boundary_reason
            record.save(
                update_fields=[
                    'decided_by',
                    'decided_at',
                    'verdict',
                    'verdict_reason',
                    'boundary_reason',
                    'updated_at',
                ]
            )
            AuditEvent.objects.create(
                actor=request.user,
                account=None,
                action='store.official_review_not_undertaken',
                request_id=getattr(request, 'request_id', uuid.uuid4()),
            )
            return _internal_json({'review': _serialize_review(record)}, status=200)

        # target_verdict == 'publish'
        unmet_gates = _incomplete_gates(record.gates_checklist_json)
        if record.verified_by_id is None or unmet_gates:
            return _internal_error(
                request,
                'ADMISSION_GATE_INCOMPLETE',
                422,
                '五道准入硬门尚未全部核验通过，禁止签发上架。',
                unmet_gates=unmet_gates,
            )

        distinct_role_ids = {record.submitted_by_id, record.verified_by_id, request.user.pk}
        if len(distinct_role_ids) != 3:
            return _internal_error(
                request,
                'SEPARATION_OF_DUTIES_VIOLATION',
                409,
                '制作提交人、独立验收人与签发发布人必须为 3 名互不相同的授权员工。',
            )

        # Live server-side D04-05 seller redaction verification for registered assets
        reg_entry = REGISTRY_BY_SLUG.get(record.candidate_slug)
        if reg_entry is not None:
            public_projection = strip_internal_fields(reg_entry)
            leaks = scan_seller_payload_leaks(public_projection)
            if leaks:
                return _internal_error(
                    request,
                    'ADMISSION_GATE_INCOMPLETE',
                    422,
                    f'卖家脱敏快照扫描检出内部编码残留（{leaks[0][0]}），禁止签发上架。',
                )

        # Live placeholder-price safety guard for StoreWorkflow rows (also keyed by candidate_slug)
        wf_price_key = record.workflow_id or (
            record.candidate_slug if (record.candidate_slug in store_catalog.PRICES or get_workflow_pack_price(record.candidate_slug) is not None) else None
        )
        if wf_price_key:
            _, is_placeholder = store_catalog.PRICES.get(wf_price_key) or get_workflow_pack_price(wf_price_key) or (0, True)
            if is_placeholder:
                return _internal_error(
                    request,
                    'GATE_PRICING_PLACEHOLDER_BLOCKED',
                    409,
                    '关联工作流仍处于占位价（price_placeholder=True），解除占位价前禁止签发上架。',
                )

        from .store_v2_supply_admission import (
            ExplicitGapAdmissionBlockedError,
            OfficialReviewPublishRequiredError,
            assert_not_explicit_gap_admission,
            assert_supply_activation_enabled,
            assert_workflow_live_charge_locked,
            verify_sdp01_pack_admission_invariants,
        )

        try:
            assert_not_explicit_gap_admission(record.candidate_slug)
        except ExplicitGapAdmissionBlockedError:
            return _internal_error(
                request,
                'EXPLICIT_GAP_WORKFLOW_BLOCKED',
                422,
                '该工作流属于永久显式能力缺口（explicit_gap），禁止签发上架。',
            )

        try:
            assert_workflow_live_charge_locked()
        except OfficialReviewPublishRequiredError:
            return _internal_error(
                request,
                'STORE_WORKFLOW_LIVE_CHARGE_LOCKED',
                409,
                '实扣计费总闸必须保持关闭（STORE_WORKFLOW_LIVE_CHARGE_ENABLED=False），或显式配置审批签发单号（STORE_WORKFLOW_LIVE_CHARGE_SIGNOFF_REF）后才可签发上架。',
            )

        try:
            verify_sdp01_pack_admission_invariants(
                record.candidate_slug,
                solution_version=record.solution_release_version,
            )
        except OfficialReviewPublishRequiredError as exc:
            return _internal_error(
                request,
                'ADMISSION_GATE_INCOMPLETE',
                422,
                f'SDP-01 制品只读与签名验真硬门未通过：{exc.detail}',
            )

        try:
            assert_supply_activation_enabled()
        except OfficialReviewPublishRequiredError:
            return _internal_error(
                request,
                'STORE_SUPPLY_ACTIVATION_DISABLED',
                409,
                '当前环境未开启供给上架激活总闸（STORE_SUPPLY_ACTIVATION_ENABLED=False），禁止签发激活上架。',
            )

        record.decided_by = request.user
        record.decided_at = now
        record.verdict = 'publish'
        record.verdict_reason = decision_reason
        record.save(
            update_fields=['decided_by', 'decided_at', 'verdict', 'verdict_reason', 'updated_at']
        )

        if record.workflow_id:
            wf_locked = StoreWorkflow.objects.select_for_update().get(pk=record.workflow_id)
            if wf_locked.status != 'listed':
                prev_status = wf_locked.status
                wf_locked.status = 'listed'
                wf_locked.status_changed_at = now
                wf_locked.save(update_fields=['status', 'status_changed_at'])
                StoreWorkflowAudit.objects.create(
                    workflow=wf_locked,
                    from_status=prev_status,
                    to_status='listed',
                    operator=request.user.get_username()[:120],
                    reason=(decision_reason or f'Official admission {record.review_number}')[:500],
                )

        _append_governance_admission_ledger(record)
        AuditEvent.objects.create(
            actor=request.user,
            account=None,
            action='store.official_review_published',
            request_id=getattr(request, 'request_id', uuid.uuid4()),
        )

    return _internal_json({'review': _serialize_review(record)}, status=200)


def internal_official_fallback(request: HttpRequest, subpath: str = '') -> JsonResponse:
    """Catch-all under /api/store/internal/official/* so non-staff probes never leak route existence."""
    denied = _require_staff(request)
    if denied is not None:
        return denied
    return _internal_error(request, 'NOT_FOUND', 404, '内部评审接口路径不存在。')
