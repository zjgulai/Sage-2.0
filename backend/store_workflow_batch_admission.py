"""Fail-closed 3-staff 5-gate batch admission service for declarative workflow packs.

Enforces:
  - STORE_SUPPLY_ACTIVATION_ENABLED=True and STORE_WORKFLOW_LIVE_CHARGE_ENABLED=False
  - 3 distinct active is_staff=True actors (submitter != verifier != decider)
  - Independent transaction.atomic() per slug (0 DB writes on dry_run=True)
  - Never silently overrides emergency rollback (admission_state == 'withdrawn')
  - Open reviews require explicit resume=True and keep 3-role SoD under select_for_update()
  - Zero raw SQL and zero secrets / real ASIN / provenance literals in receipts or evidence
"""

from __future__ import annotations

import hashlib
from typing import Any
import uuid

from django.db import transaction
from django.utils import timezone

from .models import AuditEvent, StoreOfficialReviewRecord, StoreWorkflow, StoreWorkflowAudit
from .store_internal_official import _CANONICAL_GATE_KEYS, _append_governance_admission_ledger, _incomplete_gates, _normalize_five_gates_payload
from .store_skill_batch_admission import BatchAdmissionError, _OPEN_VERDICTS, _new_review_number, _resolve_three_distinct_staff, parse_slug_list
from .store_v2_registry import REGISTRY_BY_SLUG, resolve_registry_slug
from .store_v2_supply_admission import (
    OfficialReviewPublishRequiredError, assert_not_explicit_gap_admission, assert_supply_activation_enabled,
    assert_workflow_live_charge_locked, latest_candidate_by_slug, verify_sdp01_pack_admission_invariants,
)
from .store_v2_wave2_bundles import canonical_json_bytes
from .store_v2_workflow_packs import get_workflow_pack_spec, is_workflow_pack_slug

__all__ = ['BatchAdmissionError', 'parse_slug_list', 'run_workflow_batch_admission']


def _artifact_sha256_for_workflow_pack(slug: str, sol_ver: str, meta: dict[str, Any]) -> str:
    file_hashes = meta.get('file_sha256')
    if isinstance(file_hashes, dict) and file_hashes:
        return hashlib.sha256(canonical_json_bytes(file_hashes)).hexdigest()
    return hashlib.sha256(f'{slug}:{sol_ver}'.encode('utf-8')).hexdigest()


def _build_sanitized_five_gates(artifact_sha: str, inv_result: dict[str, Any] | None) -> dict[str, dict[str, Any]]:
    key_id = str((inv_result or {}).get('key_id') or 'workflow-pack-sha256')
    evidence = f'artifact_sha256={artifact_sha} key_id={key_id}'
    normalized = _normalize_five_gates_payload({
        'gates_checklist': {k: {'passed': True, 'status': 'passed', 'evidence': evidence} for k in _CANONICAL_GATE_KEYS}
    })
    unmet = _incomplete_gates(normalized)
    if unmet:
        raise BatchAdmissionError('ADMISSION_GATE_INCOMPLETE', f'incomplete gates: {",".join(unmet)}', status=422)
    return normalized


def _validate_workflow_pack_spec(canonical: str) -> dict[str, Any]:
    try:
        spec = get_workflow_pack_spec(canonical)
    except ValueError as exc:
        raise BatchAdmissionError('WORKFLOW_PACK_INVALID', str(exc), status=422) from exc
    if spec is None or not isinstance(spec.get('meta'), dict):
        raise BatchAdmissionError('ASSET_NOT_FOUND', f'unknown workflow pack {canonical!r}', status=404)
    meta = spec['meta']
    price = meta.get('unit_price_credits')
    if type(price) is not int or price <= 0 or meta.get('price_placeholder') is not False:
        raise BatchAdmissionError('WORKFLOW_PACK_PRICE_INVALID', f'{canonical!r} requires positive non-placeholder price', status=422)
    if meta.get('engine_interface_version') != 'mcp-v1':
        raise BatchAdmissionError('WORKFLOW_PACK_INTERFACE_INVALID', f'{canonical!r} must use engine_interface_version=mcp-v1', status=422)
    return spec


def _check_already_published_or_withdrawn(
    canonical: str, cand: Any, *, has_pub: bool, is_listed: bool, sol_ver: str, artifact_sha: str, key_id: str,
) -> dict[str, Any] | None:
    if cand is None:
        return None
    if cand.admission_state == 'withdrawn':
        raise BatchAdmissionError('WITHDRAWN_ROLLBACK_LOCKED', f'{canonical!r} was rolled back (withdrawn); manual review required')
    if cand.admission_state == 'published' and has_pub and is_listed:
        return {
            'slug': canonical, 'status': 'skipped_already_published',
            'solution_release_version': sol_ver, 'artifact_sha256': artifact_sha, 'key_id': key_id,
        }
    return None


def _admit_single_workflow(
    raw_slug: str, *, submitter: Any, verifier: Any, decider: Any, dry_run: bool, resume: bool,
    prefetched_latest: dict[str, Any] | None = None, prefetched_published: set[str] | None = None,
    prefetched_listed_wf: set[str] | None = None,
) -> dict[str, Any]:
    canonical = resolve_registry_slug(raw_slug) or raw_slug.strip().lower()
    reg_entry = REGISTRY_BY_SLUG.get(canonical)
    if reg_entry is None:
        raise BatchAdmissionError('ASSET_NOT_FOUND', f'unknown workflow slug {canonical!r}', status=404)
    if reg_entry.get('asset_kind') != 'workflow' or not is_workflow_pack_slug(canonical):
        raise BatchAdmissionError('INVALID_ASSET_KIND', f'{canonical!r} is not a declarative workflow pack', status=422)
    if reg_entry.get('static_supply_state') == 'explicit_gap':
        raise BatchAdmissionError('EXPLICIT_GAP_WORKFLOW_BLOCKED', f'{canonical!r} is an explicit_gap workflow', status=422)

    versions = reg_entry['versions']
    cap_ver, sol_ver, eng_ver = (
        str(versions['capability_standard_version']), str(versions['solution_release_version']), str(versions['engine_interface_version'])
    )
    assert_not_explicit_gap_admission(canonical)
    meta = _validate_workflow_pack_spec(canonical)['meta']
    artifact_sha = _artifact_sha256_for_workflow_pack(canonical, sol_ver, meta)

    pre_cand = prefetched_latest.get(canonical) if prefetched_latest is not None else latest_candidate_by_slug({canonical}).get(canonical)
    pre_skip = _check_already_published_or_withdrawn(
        canonical, pre_cand,
        has_pub=(canonical in prefetched_published if prefetched_published is not None else StoreOfficialReviewRecord.objects.filter(candidate_slug=canonical, verdict='publish').exists()),
        is_listed=(canonical in prefetched_listed_wf if prefetched_listed_wf is not None else StoreWorkflow.objects.filter(slug=canonical, status='listed').exists()),
        sol_ver=sol_ver, artifact_sha=artifact_sha, key_id='',
    )
    if pre_skip is not None:
        return pre_skip

    inv_result = verify_sdp01_pack_admission_invariants(canonical, solution_version=sol_ver)
    key_id = str((inv_result or {}).get('key_id') or '')

    with transaction.atomic():
        locked_skip = _check_already_published_or_withdrawn(
            canonical, latest_candidate_by_slug({canonical}).get(canonical),
            has_pub=StoreOfficialReviewRecord.objects.filter(candidate_slug=canonical, verdict='publish').exists(),
            is_listed=StoreWorkflow.objects.filter(slug=canonical, status='listed').exists(),
            sol_ver=sol_ver, artifact_sha=artifact_sha, key_id=key_id,
        )
        if locked_skip is not None:
            return locked_skip

        open_qs = StoreOfficialReviewRecord.objects.filter(candidate_slug=canonical, verdict__in=_OPEN_VERDICTS)
        open_record = (open_qs if dry_run else open_qs.select_for_update()).order_by('-submitted_at', '-id').first()
        if open_record is not None:
            if not resume:
                raise BatchAdmissionError('OPEN_REVIEW_EXISTS_REQUIRE_RESUME', f'{canonical!r} has open review {open_record.review_number}; pass --resume')
            if open_record.submitted_by_id in {verifier.pk, decider.pk}:
                raise BatchAdmissionError('SEPARATION_OF_DUTIES_VIOLATION', f'open review {open_record.review_number} submitter collides with verifier/decider')
            if open_record.verdict == 'verified_ready':
                if open_record.verified_by_id is None or open_record.verified_by_id == decider.pk:
                    raise BatchAdmissionError('SEPARATION_OF_DUTIES_VIOLATION', f'open review {open_record.review_number} verifier collides with decider')
                if _incomplete_gates(open_record.gates_checklist_json):
                    raise BatchAdmissionError('ADMISSION_GATE_INCOMPLETE', f'open review {open_record.review_number} gates are incomplete', status=422)

        if dry_run:
            return {
                'slug': canonical, 'status': 'would_resume' if open_record is not None else 'would_publish',
                'solution_release_version': sol_ver, 'review_number': open_record.review_number if open_record is not None else None,
                'artifact_sha256': artifact_sha, 'key_id': key_id,
            }

        now = timezone.now()
        resumed = open_record is not None
        prev_wf = StoreWorkflow.objects.select_for_update().filter(pk=canonical).first()
        prev_status = prev_wf.status if prev_wf is not None else 'preparing'
        wf_row, wf_created = StoreWorkflow.objects.update_or_create(
            slug=canonical,
            defaults={'name_zh': str(meta['name_zh'])[:60], 'name_en': str(meta['name_en'])[:120], 'status': 'listed', 'status_changed_at': now},
        )
        if wf_created or prev_status != 'listed':
            StoreWorkflowAudit.objects.create(
                workflow=wf_row, from_status=prev_status, to_status='listed',
                operator=decider.get_username()[:120], reason=f'Batch workflow admission {canonical} ({sol_ver})'[:500],
            )

        if open_record is None:
            record = StoreOfficialReviewRecord.objects.create(
                review_number=_new_review_number(now), candidate_slug=canonical, asset_kind='workflow',
                capability_standard_version=cap_ver, solution_release_version=sol_ver,
                engine_interface_version=eng_ver, workflow=wf_row, submitted_by=submitter,
                submission_notes=f'Batch workflow admission submitted (artifact_sha256={artifact_sha}).',
                verdict='pending_verification',
            )
            AuditEvent.objects.create(actor=submitter, account=None, action='store.official_review_submitted', request_id=uuid.uuid4())
        else:
            record = open_record
            if record.workflow_id != wf_row.pk:
                record.workflow = wf_row
                record.save(update_fields=['workflow', 'updated_at'])

        if record.verdict == 'pending_verification':
            record.verified_by, record.verified_at = verifier, now
            record.gates_checklist_json = _build_sanitized_five_gates(artifact_sha, inv_result)
            record.verdict = 'verified_ready'
            record.save(update_fields=['verified_by', 'verified_at', 'gates_checklist_json', 'verdict', 'updated_at'])
            AuditEvent.objects.create(actor=verifier, account=None, action='store.official_review_verified', request_id=uuid.uuid4())

        if len({record.submitted_by_id, record.verified_by_id, decider.pk}) != 3 or _incomplete_gates(record.gates_checklist_json):
            raise BatchAdmissionError('SEPARATION_OF_DUTIES_VIOLATION', f'review {record.review_number} failed final 3-role/5-gate verification')

        record.decided_by, record.decided_at, record.verdict = decider, now, 'publish'
        record.verdict_reason = f'Batch 3-staff 5-gate workflow admission approved (artifact_sha256={artifact_sha}).'
        record.save(update_fields=['decided_by', 'decided_at', 'verdict', 'verdict_reason', 'updated_at'])
        _append_governance_admission_ledger(record)
        AuditEvent.objects.create(actor=decider, account=None, action='store.official_review_published', request_id=uuid.uuid4())
        return {
            'slug': canonical, 'status': 'published', 'resumed': resumed, 'review_number': record.review_number,
            'solution_release_version': sol_ver, 'artifact_sha256': artifact_sha, 'key_id': key_id,
        }


def run_workflow_batch_admission(
    slugs: list[str], *, submitter_id: int, verifier_id: int, decider_id: int,
    dry_run: bool = True, resume: bool = False,
) -> dict[str, Any]:
    """Run fail-closed batch admission across workflow pack `slugs` and return a sanitized receipt dict."""
    if not slugs:
        raise BatchAdmissionError('EMPTY_SLUG_LIST', 'at least one workflow slug is required', status=422)
    try:
        assert_supply_activation_enabled()
        assert_workflow_live_charge_locked()
    except OfficialReviewPublishRequiredError as exc:
        raise BatchAdmissionError(exc.code, exc.detail) from exc

    submitter, verifier, decider = _resolve_three_distinct_staff(submitter_id, verifier_id, decider_id)
    canonicals = {resolve_registry_slug(s) or s.strip().lower() for s in slugs if isinstance(s, str) and s.strip()}
    prefetched_latest = latest_candidate_by_slug(canonicals) if canonicals else {}
    prefetched_published = set(StoreOfficialReviewRecord.objects.filter(candidate_slug__in=canonicals, verdict='publish').values_list('candidate_slug', flat=True).distinct()) if canonicals else set()
    prefetched_listed_wf = set(StoreWorkflow.objects.filter(slug__in=canonicals, status='listed').values_list('slug', flat=True)) if canonicals else set()
    results: list[dict[str, Any]] = []
    counts: dict[str, int] = {'total': len(slugs), 'failed': 0}

    for slug in slugs:
        try:
            row = _admit_single_workflow(
                slug, submitter=submitter, verifier=verifier, decider=decider, dry_run=dry_run, resume=resume,
                prefetched_latest=prefetched_latest, prefetched_published=prefetched_published, prefetched_listed_wf=prefetched_listed_wf,
            )
            counts[row['status']] = counts.get(row['status'], 0) + 1
            results.append(row)
        except (BatchAdmissionError, OfficialReviewPublishRequiredError) as exc:
            err_code = exc.code
            row_status = 'blocked_withdrawn_rollback' if err_code == 'WITHDRAWN_ROLLBACK_LOCKED' else 'failed'
            counts[row_status] = counts.get(row_status, 0) + 1
            if row_status != 'failed':
                counts['failed'] += 1
            results.append({'slug': slug, 'status': row_status, 'error_code': err_code, 'detail': exc.detail})

    return {'dry_run': dry_run, 'resume': resume, 'counts': counts, 'results': results, 'ok': counts['failed'] == 0}
