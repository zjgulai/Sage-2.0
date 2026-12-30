"""Fail-closed 3-staff 5-gate batch admission service for declarative skill packs.

Enforces:
  - STORE_SUPPLY_ACTIVATION_ENABLED=True and STORE_WORKFLOW_LIVE_CHARGE_ENABLED=False
  - 3 distinct active is_staff=True actors (submitter != verifier != decider)
  - Independent transaction.atomic() per slug (0 DB writes on dry_run=True)
  - Never silently overrides emergency rollback (admission_state == 'withdrawn')
  - Open reviews require explicit resume=True and keep 3-role SoD under select_for_update()
  - Zero raw SQL and zero secrets / real ASIN / provenance literals in receipts or evidence
"""

from __future__ import annotations

from datetime import timezone as dt_timezone
import hashlib
import re
from typing import Any
import uuid

from django.contrib.auth import get_user_model
from django.db import transaction
from django.utils import timezone

from .models import AuditEvent, StoreOfficialReviewRecord
from .store_internal_official import (
    _CANONICAL_GATE_KEYS,
    _append_governance_admission_ledger,
    _code,
    _incomplete_gates,
    _normalize_five_gates_payload,
)
from .store_v2_registry import REGISTRY_BY_SLUG, resolve_registry_slug
from .store_v2_supply_admission import (
    OfficialReviewPublishRequiredError,
    assert_not_explicit_gap_admission,
    assert_supply_activation_enabled,
    assert_workflow_live_charge_locked,
    latest_candidate_by_slug,
    verify_sdp01_pack_admission_invariants,
)
from .store_v2_wave2_bundles import build_wave2_skill_bundle_payload, canonical_json_bytes

_SLUG_TOKEN_RE = re.compile(r'^[a-z0-9][a-z0-9-]{1,63}$')
_OPEN_VERDICTS: tuple[str, ...] = ('pending_verification', 'verified_ready')


class BatchAdmissionError(RuntimeError):
    """Fail-closed error carrying a canonical error code and HTTP-aligned status."""

    def __init__(self, code: str, detail: str = '', *, status: int = 409) -> None:
        self.code = code
        self.detail = detail
        self.status = status
        super().__init__(code if not detail else f'{code}: {detail}')


def parse_slug_list(raw_slugs: str) -> list[str]:
    """Parse comma- or whitespace-separated skill slugs, preserving order without duplicates."""
    seen: set[str] = set()
    ordered: list[str] = []
    for token in re.split(r'[\s,]+', (raw_slugs or '').strip()):
        slug = token.strip().lower()
        if not slug or slug in seen:
            continue
        if not _SLUG_TOKEN_RE.fullmatch(slug):
            raise BatchAdmissionError('INVALID_SLUG', f'invalid slug token {slug!r}', status=422)
        seen.add(slug)
        ordered.append(slug)
    return ordered


def _is_valid_staff_user(user: Any) -> bool:
    return bool(user is not None and getattr(user, 'is_active', False) and getattr(user, 'is_staff', False))


def _resolve_three_distinct_staff(submitter_id: int, verifier_id: int, decider_id: int) -> tuple[Any, Any, Any]:
    ids = (int(submitter_id), int(verifier_id), int(decider_id))
    if len(set(ids)) != 3:
        raise BatchAdmissionError('SEPARATION_OF_DUTIES_VIOLATION', 'submitter, verifier, and decider must be 3 distinct staff users')
    by_id = {u.pk: u for u in get_user_model().objects.filter(pk__in=ids)}
    actors = tuple(by_id.get(uid) for uid in ids)
    if not all(_is_valid_staff_user(actor) for actor in actors):
        raise BatchAdmissionError('SEPARATION_OF_DUTIES_VIOLATION', 'all 3 actors must exist, be active, and hold is_staff=True')
    return actors  # type: ignore[return-value]


def _artifact_sha256_for_skill(slug: str, sol_ver: str) -> str:
    bundle = build_wave2_skill_bundle_payload(slug, sol_ver)
    if isinstance(bundle, dict) and isinstance(bundle.get('files'), list):
        return hashlib.sha256(canonical_json_bytes(bundle['files'])).hexdigest()
    return hashlib.sha256(f'{slug}:{sol_ver}'.encode('utf-8')).hexdigest()


def _build_sanitized_five_gates(slug: str, sol_ver: str, inv_result: dict[str, Any] | None) -> dict[str, dict[str, Any]]:
    artifact_sha = _artifact_sha256_for_skill(slug, sol_ver)
    key_id = str((inv_result or {}).get('key_id') or 'declarative-skill-gate')
    gov_sha = str((inv_result or {}).get('governance_bundle_sha256') or artifact_sha)
    evidence = f'artifact_sha256={artifact_sha} key_id={key_id} gov_sha256={gov_sha}'
    normalized = _normalize_five_gates_payload({
        'gates_checklist': {k: {'passed': True, 'status': 'passed', 'evidence': evidence} for k in _CANONICAL_GATE_KEYS}
    })
    unmet = _incomplete_gates(normalized)
    if unmet:
        raise BatchAdmissionError('ADMISSION_GATE_INCOMPLETE', f'incomplete gates: {",".join(unmet)}', status=422)
    return normalized


def _new_review_number(now: Any) -> str:
    utc_day = now.astimezone(dt_timezone.utc).strftime('%Y%m%d')
    review_number = f"ORV-{utc_day}-{_code('', 4)}"
    while StoreOfficialReviewRecord.objects.filter(review_number=review_number).exists():
        review_number = f"ORV-{utc_day}-{_code('', 4)}"
    return review_number


def _admit_single_skill(
    raw_slug: str,
    *,
    submitter: Any,
    verifier: Any,
    decider: Any,
    dry_run: bool,
    resume: bool,
    prefetched_latest: dict[str, Any] | None = None,
    prefetched_published: set[str] | None = None,
) -> dict[str, Any]:
    canonical = resolve_registry_slug(raw_slug) or raw_slug.strip().lower()
    reg_entry = REGISTRY_BY_SLUG.get(canonical)
    if reg_entry is None:
        raise BatchAdmissionError('ASSET_NOT_FOUND', f'unknown skill slug {canonical!r}', status=404)
    if reg_entry.get('asset_kind') != 'skill':
        raise BatchAdmissionError('INVALID_ASSET_KIND', f'{canonical!r} is not a skill asset', status=422)
    if reg_entry.get('static_supply_state') == 'explicit_gap':
        raise BatchAdmissionError('EXPLICIT_GAP_SKILL_BLOCKED', f'{canonical!r} is an explicit_gap skill', status=422)

    versions = reg_entry['versions']
    cap_ver = str(versions['capability_standard_version'])
    sol_ver = str(versions['solution_release_version'])
    eng_ver = str(versions['engine_interface_version'])

    assert_not_explicit_gap_admission(canonical)
    pre_cand = prefetched_latest.get(canonical) if prefetched_latest is not None else latest_candidate_by_slug({canonical}).get(canonical)
    if pre_cand is not None:
        if pre_cand.admission_state == 'withdrawn':
            raise BatchAdmissionError(
                'WITHDRAWN_ROLLBACK_LOCKED', f'{canonical!r} was rolled back (withdrawn); manual review required'
            )
        has_pub = (
            canonical in prefetched_published
            if prefetched_published is not None
            else StoreOfficialReviewRecord.objects.filter(candidate_slug=canonical, verdict='publish').exists()
        )
        if pre_cand.admission_state == 'published' and has_pub:
            return {
                'slug': canonical, 'status': 'skipped_already_published',
                'solution_release_version': sol_ver, 'artifact_sha256': _artifact_sha256_for_skill(canonical, sol_ver),
                'key_id': '',
            }
    inv_result = verify_sdp01_pack_admission_invariants(canonical, solution_version=sol_ver)
    artifact_sha = _artifact_sha256_for_skill(canonical, sol_ver)
    key_id = str((inv_result or {}).get('key_id') or '')

    with transaction.atomic():
        latest_cand = latest_candidate_by_slug({canonical}).get(canonical)
        if latest_cand is not None:
            if latest_cand.admission_state == 'withdrawn':
                raise BatchAdmissionError(
                    'WITHDRAWN_ROLLBACK_LOCKED', f'{canonical!r} was rolled back (withdrawn); manual review required'
                )
            if latest_cand.admission_state == 'published' and StoreOfficialReviewRecord.objects.filter(
                candidate_slug=canonical, verdict='publish'
            ).exists():
                return {
                    'slug': canonical, 'status': 'skipped_already_published',
                    'solution_release_version': sol_ver, 'artifact_sha256': artifact_sha, 'key_id': key_id,
                }

        open_qs = StoreOfficialReviewRecord.objects.filter(candidate_slug=canonical, verdict__in=_OPEN_VERDICTS)
        if not dry_run:
            open_qs = open_qs.select_for_update()
        open_record = open_qs.order_by('-submitted_at', '-id').first()
        if open_record is not None:
            if not resume:
                raise BatchAdmissionError(
                    'OPEN_REVIEW_EXISTS_REQUIRE_RESUME', f'{canonical!r} has open review {open_record.review_number}; pass --resume'
                )
            if open_record.submitted_by_id in {verifier.pk, decider.pk}:
                raise BatchAdmissionError(
                    'SEPARATION_OF_DUTIES_VIOLATION', f'open review {open_record.review_number} submitter collides with verifier/decider'
                )
            if open_record.verdict == 'verified_ready':
                if open_record.verified_by_id is None or open_record.verified_by_id == decider.pk:
                    raise BatchAdmissionError(
                        'SEPARATION_OF_DUTIES_VIOLATION', f'open review {open_record.review_number} verifier collides with decider'
                    )
                if _incomplete_gates(open_record.gates_checklist_json):
                    raise BatchAdmissionError(
                        'ADMISSION_GATE_INCOMPLETE', f'open review {open_record.review_number} gates are incomplete', status=422
                    )

        if dry_run:
            return {
                'slug': canonical, 'status': 'would_resume' if open_record is not None else 'would_publish',
                'solution_release_version': sol_ver,
                'review_number': open_record.review_number if open_record is not None else None,
                'artifact_sha256': artifact_sha, 'key_id': key_id,
            }

        now = timezone.now()
        resumed = open_record is not None
        if open_record is None:
            record = StoreOfficialReviewRecord.objects.create(
                review_number=_new_review_number(now), candidate_slug=canonical, asset_kind='skill',
                capability_standard_version=cap_ver, solution_release_version=sol_ver,
                engine_interface_version=eng_ver, workflow=None, submitted_by=submitter,
                submission_notes=f'Batch skill admission submitted (artifact_sha256={artifact_sha}).',
                verdict='pending_verification',
            )
            AuditEvent.objects.create(
                actor=submitter, account=None, action='store.official_review_submitted', request_id=uuid.uuid4()
            )
        else:
            record = open_record

        if record.verdict == 'pending_verification':
            record.verified_by = verifier
            record.verified_at = now
            record.gates_checklist_json = _build_sanitized_five_gates(canonical, sol_ver, inv_result)
            record.verdict = 'verified_ready'
            record.save(update_fields=['verified_by', 'verified_at', 'gates_checklist_json', 'verdict', 'updated_at'])
            AuditEvent.objects.create(
                actor=verifier, account=None, action='store.official_review_verified', request_id=uuid.uuid4()
            )

        if len({record.submitted_by_id, record.verified_by_id, decider.pk}) != 3 or _incomplete_gates(record.gates_checklist_json):
            raise BatchAdmissionError(
                'SEPARATION_OF_DUTIES_VIOLATION', f'review {record.review_number} failed final 3-role/5-gate verification'
            )

        record.decided_by = decider
        record.decided_at = now
        record.verdict = 'publish'
        record.verdict_reason = f'Batch 3-staff 5-gate skill admission approved (artifact_sha256={artifact_sha}).'
        record.save(update_fields=['decided_by', 'decided_at', 'verdict', 'verdict_reason', 'updated_at'])
        _append_governance_admission_ledger(record)
        AuditEvent.objects.create(
            actor=decider, account=None, action='store.official_review_published', request_id=uuid.uuid4()
        )
        return {
            'slug': canonical, 'status': 'published', 'resumed': resumed, 'review_number': record.review_number,
            'solution_release_version': sol_ver, 'artifact_sha256': artifact_sha, 'key_id': key_id,
        }


def run_skill_batch_admission(
    slugs: list[str],
    *,
    submitter_id: int,
    verifier_id: int,
    decider_id: int,
    dry_run: bool = True,
    resume: bool = False,
) -> dict[str, Any]:
    """Run fail-closed batch admission across `slugs` and return a sanitized receipt dict."""
    if not slugs:
        raise BatchAdmissionError('EMPTY_SLUG_LIST', 'at least one skill slug is required', status=422)
    try:
        assert_supply_activation_enabled()
        assert_workflow_live_charge_locked()
    except OfficialReviewPublishRequiredError as exc:
        raise BatchAdmissionError(exc.code, exc.detail) from exc

    submitter, verifier, decider = _resolve_three_distinct_staff(submitter_id, verifier_id, decider_id)
    canonicals = {resolve_registry_slug(s) or s.strip().lower() for s in slugs if isinstance(s, str) and s.strip()}
    prefetched_latest = latest_candidate_by_slug(canonicals) if canonicals else {}
    prefetched_published = (
        set(StoreOfficialReviewRecord.objects.filter(candidate_slug__in=canonicals, verdict='publish').values_list('candidate_slug', flat=True).distinct())
        if canonicals else set()
    )
    results: list[dict[str, Any]] = []
    counts: dict[str, int] = {'total': len(slugs), 'failed': 0}

    for slug in slugs:
        try:
            row = _admit_single_skill(
                slug, submitter=submitter, verifier=verifier, decider=decider, dry_run=dry_run, resume=resume,
                prefetched_latest=prefetched_latest, prefetched_published=prefetched_published,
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
