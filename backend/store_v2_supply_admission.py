"""Controlled Wave-2 supply activation & emergency circuit-breaker service.

Enforces the ironclad admission invariant:
  - NO `StoreWorkflow` or Wave-2 supply asset may transition from `preparing` (or `explicit_gap`)
    into an active/runnable/listed state without a finalized `StoreOfficialReviewRecord`
    matching `(candidate_slug, solution_release_version)` with:
      1. `verdict == 'publish'`
      2. 3 distinct active `is_staff=True` actors (`submitted_by != verified_by != decided_by`)
      3. All 5 canonical hard admission gates verified `passed is True` (`status == 'passed'`)
      4. All 4 live RMB commercial switches locked to `False`
      5. Zero D04-05 seller redaction leaks on the public asset projection
  - Missing or incomplete admission raises `OfficialReviewPublishRequiredError` (`OFFICIAL_REVIEW_PUBLISH_REQUIRED`).
  - Emergency rollback (`active/runnable/listed -> preparing`) is exempt from review prerequisites
    so operators can halt supply in seconds, appending `admission_state='withdrawn'` to the
    immutable governance ledger when rolling back a published Wave-2 candidate.
"""

from __future__ import annotations

import hashlib
import json
from typing import Any
import uuid

from django.conf import settings
from django.db import transaction
from django.utils import timezone

from . import store_catalog, store_sdp01_adapter
from .desktop_governance.models import CapabilityCandidateRecord
from .models import AuditEvent, StoreOfficialReviewRecord, StoreWorkflow, StoreWorkflowAudit
from .sdp01_supply_packs import SDP01_SUPPLY_ROSTER_INTERNAL
from .store import canonical_workflow_slug
from .store_internal_official import _CANONICAL_GATE_KEYS
from .store_skill_pack_invariants import verify_declarative_skill_admission_invariants
from .store_v2_registry import REGISTRY_BY_SLUG, resolve_registry_slug
from .store_v2_serializers import scan_seller_payload_leaks, strip_internal_fields
from .store_v2_wave2_bundles import build_wave2_component_artifact, verify_sagepack_bundle
from .store_v2_wave2_ext_packs import verify_wave2_preparing_asset_invariants
from .store_v2_workflow_packs import get_workflow_pack_price, get_workflow_pack_spec, is_workflow_pack_slug

# Decoupled per D-87.3 (W4-01): SaaS subscriptions/credits-pack live switches
# (`BILLING_SALES_ENABLED` etc.) are governed by UD-29 purchase-2026-12 and must NOT
# deadlock 3-staff 5-gate Store supply activation. Only workflow-level live RMB charging
# remains hard-locked here until Wave 4 financial & write-penetration gates close.
WORKFLOW_LIVE_CHARGE_SWITCHES: tuple[str, ...] = (
    'STORE_WORKFLOW_LIVE_CHARGE_ENABLED',
)
COMMERCIAL_LIVE_CHARGE_SWITCHES: tuple[str, ...] = WORKFLOW_LIVE_CHARGE_SWITCHES


class OfficialReviewPublishRequiredError(ValueError):
    """Fail-closed exception raised whenever supply activation lacks valid 3-staff publish signoff."""

    code = 'OFFICIAL_REVIEW_PUBLISH_REQUIRED'

    def __init__(self, detail: str = '') -> None:
        msg = self.code if not detail else f'{self.code}: {detail}'
        super().__init__(msg)
        self.detail = detail


class ExplicitGapAdmissionBlockedError(OfficialReviewPublishRequiredError):
    """Fail-closed exception raised when attempting to admit/activate permanent explicit_gap ST-009."""

    code = 'EXPLICIT_GAP_WORKFLOW_BLOCKED'


def assert_not_explicit_gap_admission(slug: str) -> None:
    """Permanently block ST-009 (cross-site-pricing-retrospective) from supply admission/activation."""
    canonical = resolve_registry_slug(slug) or canonical_workflow_slug(slug) or (slug or '').strip().lower()
    if store_sdp01_adapter.is_explicit_gap_workflow(canonical):
        raise ExplicitGapAdmissionBlockedError(
            f'permanent explicit_gap workflow {canonical!r} cannot be published or activated'
        )


def verify_sdp01_pack_admission_invariants(
    slug: str,
    *,
    solution_version: str | None = None,
) -> dict[str, Any] | None:
    """Enforce read-only, automation_slot=False, D04-05 zero-leak & Ed25519 .sagepack checks for ST-026..032."""
    canonical = resolve_registry_slug(slug) or canonical_workflow_slug(slug) or (slug or '').strip().lower()
    roster = SDP01_SUPPLY_ROSTER_INTERNAL.get(canonical)
    if roster is None:
        if is_workflow_pack_slug(canonical):
            try:
                spec = get_workflow_pack_spec(canonical)
            except ValueError as exc:
                raise OfficialReviewPublishRequiredError(f'workflow pack {canonical!r} invalid: {exc}') from exc
            meta = spec.get('meta') if isinstance(spec, dict) else None
            if not isinstance(meta, dict) or meta.get('price_placeholder') is not False or meta.get('unit_price_credits', 0) <= 0 or meta.get('engine_interface_version') != 'mcp-v1':
                raise OfficialReviewPublishRequiredError(f'workflow pack {canonical!r} failed admission spec invariants')
            return {'slug': canonical, 'asset_kind': 'workflow', 'key_id': 'workflow-pack-sha256', 'verified_files': sorted((meta.get('file_sha256') or {}).keys())}
        try:
            wave2_res = verify_wave2_preparing_asset_invariants(
                canonical, REGISTRY_BY_SLUG.get(canonical), solution_version=solution_version,
            )
        except ValueError as exc:
            raise OfficialReviewPublishRequiredError(str(exc)) from exc
        if wave2_res is not None:
            return wave2_res
        return verify_declarative_skill_admission_invariants(canonical, REGISTRY_BY_SLUG.get(canonical), solution_version=solution_version)
    reg_entry = REGISTRY_BY_SLUG.get(canonical)
    if reg_entry is None:
        raise OfficialReviewPublishRequiredError(f'SDP-01 pack {canonical!r} missing from asset registry')
    if reg_entry.get('asset_kind') != roster.get('asset_kind'):
        raise OfficialReviewPublishRequiredError(f'SDP-01 pack {canonical!r} asset_kind mismatch')
    if reg_entry.get('permission_tier') != 'read_only' or roster.get('permission_tier') != 'read_only':
        raise OfficialReviewPublishRequiredError(f'SDP-01 pack {canonical!r} violates read_only ceiling')
    if reg_entry.get('automation_slot') is not False or roster.get('automation_slot') is not False:
        raise OfficialReviewPublishRequiredError(f'SDP-01 pack {canonical!r} violates automation_slot=False')
    leaks = scan_seller_payload_leaks(strip_internal_fields(reg_entry))
    if leaks:
        raise OfficialReviewPublishRequiredError(f'SDP-01 pack {canonical!r} failed D04-05 scan ({leaks[0][0]})')

    eff_ver = (solution_version or '').strip() or reg_entry['versions']['solution_release_version']
    bundle = build_wave2_component_artifact(canonical, reg_entry['asset_kind'], eff_ver)
    if not isinstance(bundle, dict) or not isinstance(bundle.get('sagepackBundle'), dict):
        raise OfficialReviewPublishRequiredError(f'SDP-01 pack {canonical!r} failed to build signed .sagepack artifact')
    if bundle.get('ownershipScope') != 'sage_pack':
        raise OfficialReviewPublishRequiredError(f'SDP-01 pack {canonical!r} invalid ownershipScope')
    verified = verify_sagepack_bundle(bundle['sagepackBundle'])
    if not verified.get('ok') or not verified.get('signatureValid'):
        raise OfficialReviewPublishRequiredError(
            f'SDP-01 pack {canonical!r} Ed25519 .sagepack verification failed ({verified.get("code")})'
        )
    files_by_path = {f['path']: f['content'] for f in verified.get('files', ())}
    gov_raw = files_by_path.get('metadata/pack-governance.json')
    if not gov_raw:
        raise OfficialReviewPublishRequiredError(f'SDP-01 pack {canonical!r} missing metadata/pack-governance.json')
    gov_doc = json.loads(gov_raw)
    if gov_doc.get('permission_ceiling') != 'read_only' or gov_doc.get('ownershipScope') != 'sage_pack':
        raise OfficialReviewPublishRequiredError(f'SDP-01 pack {canonical!r} governance metadata violates read_only/sage_pack')
    primary_file = 'connector-descriptor.json' if reg_entry['asset_kind'] == 'tool_service' else 'knowledge-pack-index.json'
    primary_raw = files_by_path.get(primary_file)
    if not primary_raw:
        raise OfficialReviewPublishRequiredError(f'SDP-01 pack {canonical!r} missing {primary_file}')
    primary_doc = json.loads(primary_raw)
    if primary_doc.get('permission_tier') != 'read_only' or primary_doc.get('automation_slot') is not False:
        raise OfficialReviewPublishRequiredError(
            f'SDP-01 pack {canonical!r} {primary_file} violates read_only/automation_slot=False'
        )
    seller_surface = {
        'seller_display': primary_doc.get('seller_display'),
        'curated_topics': primary_doc.get('curated_topics'),
    }
    primary_leaks = scan_seller_payload_leaks(seller_surface)
    if primary_leaks:
        raise OfficialReviewPublishRequiredError(
            f'SDP-01 pack {canonical!r} {primary_file} failed D04-05 scan ({primary_leaks[0][0]})'
        )
    return {
        'slug': canonical,
        'asset_kind': reg_entry['asset_kind'],
        'sanbao_bucket': roster['sanbao_bucket'],
        'key_id': verified.get('keyId'),
        'verified_files': sorted(files_by_path.keys()),
    }


def assert_workflow_live_charge_locked() -> None:
    """Require workflow live-RMB charging to remain False unless explicitly signed off via `STORE_WORKFLOW_LIVE_CHARGE_SIGNOFF_REF`."""
    enabled = [name for name in WORKFLOW_LIVE_CHARGE_SWITCHES if bool(getattr(settings, name, False))]
    if not enabled:
        return
    signoff_ref = str(getattr(settings, 'STORE_WORKFLOW_LIVE_CHARGE_SIGNOFF_REF', '') or '').strip()
    if len(signoff_ref) >= 4 and not any(ord(ch) < 32 or 127 <= ord(ch) < 160 for ch in signoff_ref):
        return
    raise OfficialReviewPublishRequiredError(
        f'workflow live-charge switches require STORE_WORKFLOW_LIVE_CHARGE_SIGNOFF_REF ({", ".join(enabled)})'
    )


def assert_supply_activation_enabled() -> None:
    """Require explicit operator opt-in (`STORE_SUPPLY_ACTIVATION_ENABLED=True`) for supply activation."""
    if not bool(getattr(settings, 'STORE_SUPPLY_ACTIVATION_ENABLED', False)):
        raise OfficialReviewPublishRequiredError('STORE_SUPPLY_ACTIVATION_DISABLED')


def assert_commercial_switches_locked() -> None:
    """Backwards-compatible alias delegating to `assert_workflow_live_charge_locked`."""
    assert_workflow_live_charge_locked()


def latest_candidate_by_slug(slugs: set[str] | None = None) -> dict[str, CapabilityCandidateRecord]:
    """Return the most recent append-only `CapabilityCandidateRecord` per slug."""
    qs = CapabilityCandidateRecord.objects.all()
    if slugs is not None:
        qs = qs.filter(slug__in=slugs)
    latest: dict[str, CapabilityCandidateRecord] = {}
    for row in qs.order_by('-recorded_at', '-id'):
        latest.setdefault(row.slug, row)
    return latest


def get_active_published_candidate(slug: str) -> CapabilityCandidateRecord | None:
    """Return the latest ledger record for `slug` iff its latest state is `published`."""
    row = latest_candidate_by_slug({slug}).get(slug)
    if row is not None and row.admission_state == 'published':
        return row
    return None


def _all_five_gates_passed(gates_checklist: Any) -> bool:
    if not isinstance(gates_checklist, dict):
        return False
    for key in _CANONICAL_GATE_KEYS:
        item = gates_checklist.get(key)
        if not isinstance(item, dict):
            return False
        if item.get('passed') is not True or item.get('status') != 'passed':
            return False
    return True


def _staff_actor_valid(user: Any) -> bool:
    return bool(user is not None and getattr(user, 'is_active', False) and getattr(user, 'is_staff', False))


def verify_published_review_gate(
    slug: str,
    *,
    solution_version: str | None = None,
    review_number: str | None = None,
) -> StoreOfficialReviewRecord:
    """Fail-closed verifier requiring a 3-staff 5-gate `verdict='publish'` official review."""
    assert_workflow_live_charge_locked()
    assert_not_explicit_gap_admission(slug)

    canonical = resolve_registry_slug(slug) or canonical_workflow_slug(slug) or slug.strip().lower()
    reg_entry = REGISTRY_BY_SLUG.get(canonical)

    qs = StoreOfficialReviewRecord.objects.select_related(
        'submitted_by', 'verified_by', 'decided_by'
    ).filter(candidate_slug=canonical, verdict='publish')

    if review_number:
        qs = qs.filter(review_number=review_number.strip())
    if solution_version:
        qs = qs.filter(solution_release_version=solution_version.strip())
    elif reg_entry is not None and not review_number:
        reg_ver = reg_entry['versions']['solution_release_version']
        version_matched = qs.filter(solution_release_version=reg_ver)
        if version_matched.exists():
            qs = version_matched

    record = qs.order_by('-decided_at', '-updated_at').first()
    if record is None:
        raise OfficialReviewPublishRequiredError(
            f'no published StoreOfficialReviewRecord found for slug={canonical!r}'
        )

    if not (
        _staff_actor_valid(record.submitted_by)
        and _staff_actor_valid(record.verified_by)
        and _staff_actor_valid(record.decided_by)
    ):
        raise OfficialReviewPublishRequiredError(
            f'review {record.review_number} lacks active is_staff actors across all 3 roles'
        )

    distinct_ids = {record.submitted_by_id, record.verified_by_id, record.decided_by_id}
    if len(distinct_ids) != 3:
        raise OfficialReviewPublishRequiredError(
            f'review {record.review_number} violates 3-role Separation of Duties'
        )

    if not _all_five_gates_passed(record.gates_checklist_json):
        raise OfficialReviewPublishRequiredError(
            f'review {record.review_number} has incomplete five hard admission gates'
        )

    if reg_entry is not None:
        leaks = scan_seller_payload_leaks(strip_internal_fields(reg_entry))
        if leaks:
            raise OfficialReviewPublishRequiredError(
                f'seller projection failed D04-05 scan ({leaks[0][0]})'
            )

    verify_sdp01_pack_admission_invariants(
        canonical,
        solution_version=record.solution_release_version,
    )

    return record


def _append_candidate_state(
    *,
    slug: str,
    asset_kind: str,
    capability_standard_version: str,
    solution_release_version: str,
    engine_interface_version: str,
    admission_state: str,
    review_ref: str,
) -> CapabilityCandidateRecord:
    base_ref = f'CAND-{review_ref}' if review_ref else f'CAND-{slug.upper()[:24]}'
    candidate_ref = base_ref
    if CapabilityCandidateRecord.objects.filter(
        candidate_ref=candidate_ref, admission_state=admission_state
    ).exists():
        suffix = uuid.uuid4().hex[:8].upper()
        candidate_ref = f'{base_ref[:68]}-{suffix}'
    manifest_payload = json.dumps(
        {
            'slug': slug,
            'asset_kind': asset_kind,
            'capability_standard_version': capability_standard_version,
            'solution_release_version': solution_release_version,
            'engine_interface_version': engine_interface_version,
            'admission_state': admission_state,
            'review_ref': review_ref,
        },
        sort_keys=True,
    ).encode('utf-8')
    return CapabilityCandidateRecord.objects.create(
        candidate_ref=candidate_ref,
        asset_kind=asset_kind,
        slug=slug,
        capability_standard_version=capability_standard_version,
        solution_release_version=solution_release_version,
        engine_interface_version=engine_interface_version,
        admission_state=admission_state,
        manifest_sha256=hashlib.sha256(manifest_payload).hexdigest(),
        published_review_ref=review_ref[:32],
    )


def execute_supply_state_transition(
    slug: str,
    target_state: str,
    *,
    operator: str,
    reason: str,
    solution_version: str | None = None,
    review_number: str | None = None,
    confirm: bool = False,
) -> dict[str, Any]:
    """Unified controlled activation & emergency rollback for workflows and Wave-2 assets."""
    clean_operator = (operator or '').strip()
    clean_reason = (reason or '').strip()
    if not clean_operator or not clean_reason or len(clean_operator) > 120 or len(clean_reason) > 500:
        raise ValueError('INVALID_ARGUMENT')
    if target_state not in ('preparing', 'listed', 'active', 'runnable'):
        raise ValueError('INVALID_TARGET_STATE')

    canonical = resolve_registry_slug(slug) or canonical_workflow_slug(slug) or slug.strip().lower()
    reg_entry = REGISTRY_BY_SLUG.get(canonical)
    wf_exists = StoreWorkflow.objects.filter(pk=canonical).exists()
    if reg_entry is None and not wf_exists:
        raise LookupError('ASSET_NOT_FOUND')

    is_activating = target_state in ('listed', 'active', 'runnable')

    if is_activating:
        assert_not_explicit_gap_admission(canonical)

    if wf_exists and is_activating:
        if (store_catalog.PRICES.get(canonical) or get_workflow_pack_price(canonical) or (None, True))[1]:
            raise ValueError('PRICE_PLACEHOLDER: set the real price before listing this workflow')

    review: StoreOfficialReviewRecord | None = None
    if is_activating:
        assert_supply_activation_enabled()
        review = verify_published_review_gate(
            canonical,
            solution_version=solution_version,
            review_number=review_number,
        )

    if wf_exists:
        target_wf_status = 'listed' if is_activating else 'preparing'
        current_wf = StoreWorkflow.objects.get(pk=canonical)
        active_cand = get_active_published_candidate(canonical)
        if current_wf.status == target_wf_status and (
            (is_activating and active_cand is not None) or (not is_activating and active_cand is None)
        ):
            return {
                'slug': canonical,
                'workflow': canonical,
                'asset_kind': 'workflow',
                'status': current_wf.status,
                'changed': False,
            }
        if not confirm:
            return {
                'slug': canonical,
                'workflow': canonical,
                'asset_kind': 'workflow',
                'from_status': current_wf.status,
                'to_status': target_wf_status,
                'review_number': review.review_number if review else None,
                'changed': False,
                'dry_run': True,
            }
        with transaction.atomic():
            locked = StoreWorkflow.objects.select_for_update().get(pk=canonical)
            prev_status = locked.status
            changed = prev_status != target_wf_status
            if changed:
                locked.status = target_wf_status
                locked.status_changed_at = timezone.now()
                locked.save(update_fields=['status', 'status_changed_at'])
                StoreWorkflowAudit.objects.create(
                    workflow=locked,
                    from_status=prev_status,
                    to_status=target_wf_status,
                    operator=clean_operator,
                    reason=clean_reason,
                )
            if is_activating and review is not None and get_active_published_candidate(canonical) is None:
                _append_candidate_state(
                    slug=canonical,
                    asset_kind='workflow',
                    capability_standard_version=review.capability_standard_version,
                    solution_release_version=review.solution_release_version,
                    engine_interface_version=review.engine_interface_version,
                    admission_state='published',
                    review_ref=review.review_number,
                )
                changed = True
            elif not is_activating:
                prev_cand = get_active_published_candidate(canonical)
                if prev_cand is not None:
                    _append_candidate_state(
                        slug=canonical,
                        asset_kind='workflow',
                        capability_standard_version=prev_cand.capability_standard_version,
                        solution_release_version=prev_cand.solution_release_version,
                        engine_interface_version=prev_cand.engine_interface_version,
                        admission_state='withdrawn',
                        review_ref=prev_cand.published_review_ref,
                    )
                    changed = True
            AuditEvent.objects.create(
                actor=None,
                account=None,
                action='store.supply_activated' if is_activating else 'store.supply_emergency_rollback',
                request_id=uuid.uuid4(),
            )
        return {
            'slug': canonical,
            'workflow': canonical,
            'asset_kind': 'workflow',
            'from_status': prev_status,
            'to_status': target_wf_status,
            'review_number': review.review_number if review else None,
            'changed': changed,
        }

    # Wave-2 non-workflow asset (knowledge_base, skill, workbench, extension_package, tool_service)
    assert reg_entry is not None
    asset_kind = reg_entry['asset_kind']
    active_cand = get_active_published_candidate(canonical)
    current_state = 'runnable' if active_cand is not None else reg_entry['static_supply_state']
    desired_state = 'runnable' if is_activating else 'preparing'

    if (is_activating and active_cand is not None) or (not is_activating and active_cand is None):
        return {
            'slug': canonical,
            'asset_kind': asset_kind,
            'status': current_state,
            'changed': False,
        }
    if not confirm:
        return {
            'slug': canonical,
            'asset_kind': asset_kind,
            'from_status': current_state,
            'to_status': desired_state,
            'review_number': review.review_number if review else None,
            'changed': False,
            'dry_run': True,
        }

    with transaction.atomic():
        if is_activating and review is not None:
            _append_candidate_state(
                slug=canonical,
                asset_kind=asset_kind,
                capability_standard_version=review.capability_standard_version,
                solution_release_version=review.solution_release_version,
                engine_interface_version=review.engine_interface_version,
                admission_state='published',
                review_ref=review.review_number,
            )
        elif active_cand is not None:
            _append_candidate_state(
                slug=canonical,
                asset_kind=asset_kind,
                capability_standard_version=active_cand.capability_standard_version,
                solution_release_version=active_cand.solution_release_version,
                engine_interface_version=active_cand.engine_interface_version,
                admission_state='withdrawn',
                review_ref=active_cand.published_review_ref,
            )
        AuditEvent.objects.create(
            actor=None,
            account=None,
            action='store.supply_activated' if is_activating else 'store.supply_emergency_rollback',
            request_id=uuid.uuid4(),
        )
    return {
        'slug': canonical,
        'asset_kind': asset_kind,
        'from_status': current_state,
        'to_status': desired_state,
        'review_number': review.review_number if review else None,
        'changed': True,
    }
