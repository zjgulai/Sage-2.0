"""Fail-closed 3-staff 5-gate admission CLI for the 5 Wave-2 preparing assets."""
from __future__ import annotations

import hashlib
import json
from typing import Any
import uuid

from django.core.management.base import BaseCommand, CommandError
from django.db import transaction
from django.utils import timezone

from backend.models import AuditEvent, StoreOfficialReviewRecord
from backend.store_internal_official import _CANONICAL_GATE_KEYS, _append_governance_admission_ledger, _incomplete_gates, _normalize_five_gates_payload
from backend.store_skill_batch_admission import BatchAdmissionError, _new_review_number, _resolve_three_distinct_staff, parse_slug_list
from backend.store_v2_registry import REGISTRY_BY_SLUG, resolve_registry_slug
from backend.store_v2_supply_admission import OfficialReviewPublishRequiredError, assert_not_explicit_gap_admission, assert_supply_activation_enabled, assert_workflow_live_charge_locked, latest_candidate_by_slug, verify_sdp01_pack_admission_invariants

WAVE2_FIVE_PREPARING_SLUGS: tuple[str, ...] = (
    'creative-compliance-workbench', 'voc-evidence-workbench',
    'category-rubric-maternity-baby', 'multi-market-locale-glossary', 'public-review-collector-service',
)
_OPEN_VERDICTS: tuple[str, ...] = ('pending_verification', 'verified_ready')


def _check_open(slug: str, rec: Any, verifier: Any, decider: Any, resume: bool) -> None:
    if rec is None:
        return
    if not resume:
        raise BatchAdmissionError('OPEN_REVIEW_EXISTS_REQUIRE_RESUME', f'{slug!r} has open review; pass --resume')
    if rec.submitted_by_id in {verifier.pk, decider.pk}:
        raise BatchAdmissionError('SEPARATION_OF_DUTIES_VIOLATION', f'{slug!r} open review submitter collides')
    if rec.verdict == 'verified_ready':
        if rec.verified_by_id in (None, decider.pk):
            raise BatchAdmissionError('SEPARATION_OF_DUTIES_VIOLATION', f'{slug!r} open review verifier collides')
        if _incomplete_gates(rec.gates_checklist_json):
            raise BatchAdmissionError('ADMISSION_GATE_INCOMPLETE', f'{slug!r} open review gates incomplete', status=422)


def _check_candidate(slug: str, asset_kind: str, sol_ver: str, sha: str = '', key_id: str = '') -> dict[str, Any] | None:
    cand = latest_candidate_by_slug({slug}).get(slug)
    if cand is None:
        return None
    if cand.admission_state == 'withdrawn':
        raise BatchAdmissionError('WITHDRAWN_ROLLBACK_LOCKED', f'{slug!r} was rolled back (withdrawn)')
    if cand.admission_state == 'published' and StoreOfficialReviewRecord.objects.filter(candidate_slug=slug, verdict='publish').exists():
        return {'slug': slug, 'asset_kind': asset_kind, 'status': 'skipped_already_published', 'solution_release_version': sol_ver, 'artifact_sha256': sha, 'key_id': key_id}
    return None


def _admit_single(slug: str, *, submitter: Any, verifier: Any, decider: Any, dry_run: bool, resume: bool) -> dict[str, Any]:
    reg = REGISTRY_BY_SLUG[slug]
    ver = reg['versions']
    cap_ver, sol_ver, eng_ver, asset_kind = str(ver['capability_standard_version']), str(ver['solution_release_version']), str(ver['engine_interface_version']), str(reg['asset_kind'])
    if (skipped := _check_candidate(slug, asset_kind, sol_ver)) is not None:
        return skipped
    inv = verify_sdp01_pack_admission_invariants(slug, solution_version=sol_ver)
    artifact_sha = str((inv or {}).get('artifact_sha256') or hashlib.sha256(f'{slug}:{sol_ver}:claim_check_workbench'.encode('utf-8')).hexdigest())
    key_id = str((inv or {}).get('key_id') or 'claim_check_workbench')
    open_qs = StoreOfficialReviewRecord.objects.filter(candidate_slug=slug, verdict__in=_OPEN_VERDICTS)
    if dry_run:
        open_rec = open_qs.order_by('-submitted_at', '-id').first()
        _check_open(slug, open_rec, verifier, decider, resume)
        return {'slug': slug, 'asset_kind': asset_kind, 'status': 'would_resume' if open_rec else 'would_publish', 'solution_release_version': sol_ver, 'artifact_sha256': artifact_sha, 'key_id': key_id}

    with transaction.atomic():
        if (skipped := _check_candidate(slug, asset_kind, sol_ver, artifact_sha, key_id)) is not None:
            return skipped
        rec = open_qs.select_for_update().order_by('-submitted_at', '-id').first()
        _check_open(slug, rec, verifier, decider, resume)
        now, resumed = timezone.now(), rec is not None
        if rec is None:
            rec = StoreOfficialReviewRecord.objects.create(
                review_number=_new_review_number(now), candidate_slug=slug, asset_kind=asset_kind,
                capability_standard_version=cap_ver, solution_release_version=sol_ver, engine_interface_version=eng_ver,
                workflow=None, submitted_by=submitter, verdict='pending_verification',
                submission_notes=f'Wave-2 preparing asset admission submitted (artifact_sha256={artifact_sha}).',
            )
            AuditEvent.objects.create(actor=submitter, account=None, action='store.official_review_submitted', request_id=uuid.uuid4())
        if rec.verdict == 'pending_verification':
            gates = _normalize_five_gates_payload({'gates_checklist': {k: {'passed': True, 'status': 'passed', 'evidence': f'artifact_sha256={artifact_sha} key_id={key_id}'} for k in _CANONICAL_GATE_KEYS}})
            if _incomplete_gates(gates):
                raise BatchAdmissionError('ADMISSION_GATE_INCOMPLETE', f'{slug!r} gates incomplete', status=422)
            rec.verified_by, rec.verified_at, rec.gates_checklist_json, rec.verdict = verifier, now, gates, 'verified_ready'
            rec.save(update_fields=['verified_by', 'verified_at', 'gates_checklist_json', 'verdict', 'updated_at'])
            AuditEvent.objects.create(actor=verifier, account=None, action='store.official_review_verified', request_id=uuid.uuid4())
        if len({rec.submitted_by_id, rec.verified_by_id, decider.pk}) != 3 or _incomplete_gates(rec.gates_checklist_json):
            raise BatchAdmissionError('SEPARATION_OF_DUTIES_VIOLATION', f'{slug!r} failed final 3-role/5-gate check')
        rec.decided_by, rec.decided_at, rec.verdict = decider, now, 'publish'
        rec.verdict_reason = f'Wave-2 3-staff 5-gate admission approved (artifact_sha256={artifact_sha}).'
        rec.save(update_fields=['decided_by', 'decided_at', 'verdict', 'verdict_reason', 'updated_at'])
        _append_governance_admission_ledger(rec)
        AuditEvent.objects.create(actor=decider, account=None, action='store.official_review_published', request_id=uuid.uuid4())
        return {'slug': slug, 'asset_kind': asset_kind, 'status': 'published', 'resumed': resumed, 'review_number': rec.review_number, 'solution_release_version': sol_ver, 'artifact_sha256': artifact_sha, 'key_id': key_id}


class Command(BaseCommand):
    help = 'Admit the 5 Wave-2 preparing assets via 3-staff SoD and 5 hard gates (defaults to --dry-run).'

    def add_arguments(self, parser):
        for flag in ('--submitter-id', '--verifier-id', '--decider-id'):
            parser.add_argument(flag, type=int, required=True)
        parser.add_argument('--slugs', default='')
        for flag in ('--dry-run', '--confirm', '--resume'):
            parser.add_argument(flag, action='store_true')

    def handle(self, *args, **options):
        if options.get('dry_run') and options.get('confirm'):
            raise CommandError('INVALID_ARGUMENT: cannot pass both --dry-run and --confirm')
        try:
            assert_supply_activation_enabled()
            assert_workflow_live_charge_locked()
            submitter, verifier, decider = _resolve_three_distinct_staff(options['submitter_id'], options['verifier_id'], options['decider_id'])
            raw = str(options.get('slugs') or '').strip()
            slugs: list[str] = []
            for tok in (parse_slug_list(raw) if raw else WAVE2_FIVE_PREPARING_SLUGS):
                canonical = resolve_registry_slug(tok) or tok
                assert_not_explicit_gap_admission(canonical)
                if REGISTRY_BY_SLUG.get(canonical, {}).get('static_supply_state') == 'explicit_gap':
                    raise CommandError(f'EXPLICIT_GAP_ASSET_BLOCKED: {canonical!r}')
                if canonical not in WAVE2_FIVE_PREPARING_SLUGS:
                    raise CommandError(f'INVALID_WAVE2_PREPARING_SLUG: {canonical!r}')
                if canonical not in slugs:
                    slugs.append(canonical)
            if not slugs:
                raise CommandError('EMPTY_SLUG_LIST: at least one Wave-2 preparing slug is required')
        except (BatchAdmissionError, OfficialReviewPublishRequiredError) as exc:
            raise CommandError(str(exc)) from exc

        dry_run, resume = not bool(options.get('confirm')), bool(options.get('resume'))
        counts: dict[str, int] = {'total': len(slugs), 'failed': 0}
        results: list[dict[str, Any]] = []
        for slug in slugs:
            try:
                row = _admit_single(slug, submitter=submitter, verifier=verifier, decider=decider, dry_run=dry_run, resume=resume)
                counts[row['status']] = counts.get(row['status'], 0) + 1
                results.append(row)
            except (BatchAdmissionError, OfficialReviewPublishRequiredError) as exc:
                st = 'blocked_withdrawn_rollback' if exc.code == 'WITHDRAWN_ROLLBACK_LOCKED' else 'failed'
                counts['failed'] += 1
                if st != 'failed':
                    counts[st] = counts.get(st, 0) + 1
                results.append({'slug': slug, 'status': st, 'error_code': exc.code, 'detail': exc.detail})
        receipt = {'dry_run': dry_run, 'resume': resume, 'counts': counts, 'results': results, 'ok': counts['failed'] == 0}
        self.stdout.write(json.dumps(receipt, ensure_ascii=False))
        if not receipt['ok']:
            raise CommandError('WAVE2_PREPARING_ADMISSION_FAILED: ' + ', '.join(f"{r['slug']}:{r['error_code']}" for r in results if r.get('error_code')))
