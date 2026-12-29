"""Stage 3 SDP-01 live routing, staleness tiering, integrity, and DR fallback policy.

Enforces ``live_controlled`` + ``lake_cache_only`` defaults in live/shadow modes
(locked while ``STORE_WORKFLOW_LIVE_CHARGE_ENABLED`` is False), K5-K8 slice-tiered
``max_staleness_hours`` defaults (720h/168h), shared-catalog scope/Merkle verification,
conservative evidence-grade selection, and bounded 409 lake-cache-miss DR fallback.
"""

from __future__ import annotations

from collections.abc import Sequence
import hashlib
import hmac
import json
import re
from typing import Any

from django.conf import settings

MAX_STALENESS_HOURS_CEILING: int = 2160
SLICE_DEFAULT_MAX_STALENESS_HOURS: dict[str, int] = {
    'ReviewSlice': 168,
    'ViralContentSlice': 168,
    'AdCreativeSignalSlice': 168,
    'CompetitorListingSlice': 720,
    'TrendBenchmarkSlice': 720,
}
_INT_STR_RE = re.compile(r'^[+-]?[0-9]+$')

LIVE_SUBSTRATE_MODES: frozenset[str] = frozenset({'sdp01_live_primary', 'sdp01_shadow_verify'})
VALID_PROVIDER_ROUTES: frozenset[str] = frozenset({
    'lake_cache_only', 'upstream_social_provider',
    'upstream_actor_provider', 'upstream_ad_transparency_provider',
})
EVIDENCE_GRADE_RANK: dict[str, int] = {'L2_fixture_local': 2, 'L3_live_single': 3, 'L4_authorized_live': 4}
LAKE_CACHE_MISS_CODE = 'DATA_SUBSTRATE_LAKE_CACHE_MISS'
CANONICAL_BLOCK_KEYS: frozenset[str] = frozenset({
    'block_id', 'source_uri_sha256', 'captured_at', 'content_excerpt',
    'instruction_execution_allowed', 'bidi_and_html_stripped', 'sanitized_by_gate',
})
_HEX64_RE = re.compile(r'^[0-9a-f]{64}$')


def has_explicit_offline_intent(input_json: dict[str, Any]) -> bool:
    """Return True when the caller explicitly requested an offline fixture run."""
    raw_mode = str(input_json.get('execution_mode') or '').strip().lower()
    raw_fid = str(input_json.get('fixture_id') or '').strip()
    return raw_mode == 'offline' or bool(raw_fid) or isinstance(input_json.get('offline_fixture_ref'), dict)


def upstream_provider_route_for_slice(slice_kind: str) -> str:
    """Map slice kinds to their upstream provider route for explicit live requests."""
    if slice_kind in ('ReviewSlice', 'CompetitorListingSlice'):
        return 'upstream_actor_provider'
    return 'upstream_ad_transparency_provider' if slice_kind == 'AdCreativeSignalSlice' else 'upstream_social_provider'


def select_resolve_mode_and_route(
    slice_kind: str, input_json: dict[str, Any], *, substrate_mode: str, default_fid: str,
) -> tuple[str, str, str | None]:
    """Select ``(execution_mode, provider_route, fixture_id_or_none)`` for single-slice resolve."""
    raw_mode = str(input_json.get('execution_mode') or '').strip().lower()
    explicit_route = str(input_json.get('provider_route') or '').strip()
    raw_fid = str(input_json.get('fixture_id') or '').strip()
    raw_ref = input_json.get('offline_fixture_ref')
    if has_explicit_offline_intent(input_json):
        ref_fid = str(raw_ref.get('fixture_id') or '').strip() if isinstance(raw_ref, dict) else ''
        return ('offline', explicit_route or 'lake_cache_only', raw_fid or ref_fid or default_fid)
    if substrate_mode in LIVE_SUBSTRATE_MODES:
        live_charge = bool(getattr(settings, 'STORE_WORKFLOW_LIVE_CHARGE_ENABLED', False))
        cfg_route = str(getattr(settings, 'SAGE_BRIDGE_DEFAULT_PROVIDER_ROUTE', 'lake_cache_only') or 'lake_cache_only').strip()
        if cfg_route not in VALID_PROVIDER_ROUTES:
            cfg_route = 'lake_cache_only'
        return ('live_controlled', explicit_route or ('lake_cache_only' if not live_charge else cfg_route), None)
    if raw_mode == 'live_controlled':
        return ('live_controlled', explicit_route or upstream_provider_route_for_slice(slice_kind), None)
    return ('offline', explicit_route or 'lake_cache_only', raw_fid or default_fid)


def select_bundle_execution_mode(input_json: dict[str, Any], *, substrate_mode: str) -> str:
    """Select ``execution_mode`` for multi-slice bundle resolve requests."""
    if has_explicit_offline_intent(input_json):
        return 'offline'
    if str(input_json.get('execution_mode') or '').strip().lower() == 'live_controlled':
        return 'live_controlled'
    return 'live_controlled' if substrate_mode in LIVE_SUBSTRATE_MODES else 'offline'


def _parse_staleness_hours(raw: Any) -> int | None:
    if isinstance(raw, bool):
        return None
    if isinstance(raw, int):
        return raw if 1 <= raw <= MAX_STALENESS_HOURS_CEILING else None
    if isinstance(raw, str) and _INT_STR_RE.fullmatch(s := raw.strip()):
        val = int(s, 10)
        return val if 1 <= val <= MAX_STALENESS_HOURS_CEILING else None
    return None


def resolve_max_staleness_hours(raw: Any, slice_kinds: Sequence[str] | None) -> int:
    """Resolve ``max_staleness_hours`` via caller override -> settings env -> strictest slice tier."""
    for candidate in (raw, getattr(settings, 'SAGE_BRIDGE_DEFAULT_MAX_STALENESS_HOURS', '')):
        if (parsed := _parse_staleness_hours(candidate)) is not None:
            return parsed
    kinds = (slice_kinds,) if isinstance(slice_kinds, str) else (slice_kinds or ())
    bound = tuple(s for s in kinds if isinstance(s, str) and s) or ('ReviewSlice',)
    return min(SLICE_DEFAULT_MAX_STALENESS_HOURS.get(sk, 168) for sk in bound)


def canonical_sha256(obj: Any) -> str:
    """Compute canonical JSON SHA-256 hex digest matching ``data_achieve``."""
    return hashlib.sha256(json.dumps(obj, sort_keys=True, separators=(',', ':'), ensure_ascii=False).encode('utf-8')).hexdigest()


def compute_blocks_merkle_sha256(blocks: list[dict[str, Any]]) -> str:
    """Compute binary Merkle root over canonical evidence blocks."""
    if not blocks:
        return canonical_sha256([])
    layer = [canonical_sha256(blk) for blk in blocks]
    while len(layer) > 1:
        layer = [
            hashlib.sha256(f'{layer[i]}:{layer[i + 1] if i + 1 < len(layer) else layer[i]}'.encode('utf-8')).hexdigest()
            for i in range(0, len(layer), 2)
        ]
    return layer[0]


def _extract_grade(obj: dict[str, Any]) -> str:
    passport = obj.get('provenance_passport') if isinstance(obj.get('provenance_passport'), dict) else {}
    return str(passport.get('source_evidence_grade') or obj.get('source_evidence_grade') or '').strip()


def verify_slice_integrity(
    slc: dict[str, Any], *, expected_merkle: str | None = None, error_cls: type[Exception],
) -> dict[str, Any]:
    """Verify operating-scope digest and Merkle anchor/tree without rejecting shared scopes."""
    scope, raw_scope_hash = slc.get('operating_scope'), slc.get('operating_scope_sha256')
    if isinstance(scope, dict) and isinstance(raw_scope_hash, str):
        if not hmac.compare_digest(canonical_sha256(scope), raw_scope_hash.strip().lower()):
            raise error_cls('SLICE_SCOPE_HASH_MISMATCH', status_code=502, detail='Slice operating_scope_sha256 mismatch')
    raw_merkle = slc.get('merkle_sha256')
    if raw_merkle is not None:
        slc_merkle = str(raw_merkle).strip().lower()
        if not _HEX64_RE.fullmatch(slc_merkle):
            raise error_cls('SLICE_MERKLE_INVALID', status_code=502, detail='Malformed slice merkle_sha256')
        if isinstance(expected_merkle, str) and len(expected_merkle.strip()) == 64:
            if not hmac.compare_digest(slc_merkle, expected_merkle.strip().lower()):
                raise error_cls('SLICE_MERKLE_MISMATCH', status_code=502, detail='Slice merkle_sha256 mismatch against resolved anchor')
        blocks = slc.get('untrusted_evidence_blocks')
        if isinstance(blocks, list) and blocks and all(isinstance(b, dict) and set(b.keys()) == CANONICAL_BLOCK_KEYS for b in blocks):
            if not hmac.compare_digest(compute_blocks_merkle_sha256(blocks), slc_merkle):
                raise error_cls('SLICE_MERKLE_MISMATCH', status_code=502, detail='Slice evidence blocks Merkle tree mismatch')
    scope_d = scope if isinstance(scope, dict) else {}
    iso = slc.get('scope_isolation') if isinstance(slc.get('scope_isolation'), dict) else {}
    is_shared = slc.get('visibility_scope') == 'shared_sanitized_catalog' or scope_d.get('product') == '*' or iso.get('isolation_level') in ('L2', 'L3')
    return {'source_evidence_grade': _extract_grade(slc) or None, 'dataset_version_id': str(slc.get('dataset_version_id') or ''), 'is_shared_catalog': is_shared}


def allow_lake_miss_fallback(input_json: dict[str, Any]) -> bool:
    """Return True when 409 lake-cache-miss may fall back once to offline DR."""
    raw = input_json.get('allow_lake_miss_fallback')
    if raw is not None:
        return raw if isinstance(raw, bool) else str(raw).strip().lower() not in ('0', 'false', 'no')
    return bool(getattr(settings, 'SAGE_BRIDGE_ALLOW_LAKE_MISS_DR_FALLBACK', True))


def is_lake_cache_miss_error(exc: Exception) -> bool:
    """Return True for a bridge 409 ``DATA_SUBSTRATE_LAKE_CACHE_MISS`` error."""
    return getattr(exc, 'status_code', None) == 409 and str(getattr(exc, 'code', '') or '').strip() == LAKE_CACHE_MISS_CODE


def pick_conservative_grade(grades: list[str], *, fallback: str = '') -> str:
    """Pick the lowest-ranked known evidence grade among ``grades``."""
    ranked = [(EVIDENCE_GRADE_RANK[g], g) for g in grades if g in EVIDENCE_GRADE_RANK]
    return min(ranked, key=lambda pair: pair[0])[1] if ranked else fallback


def derive_cache_disposition(resp: dict[str, Any]) -> str:
    """Derive effective ``cache_disposition`` from top-level response or ``slice_refs``."""
    raw = str(resp.get('cache_disposition') or '').strip()
    if raw:
        return raw
    refs = resp.get('slice_refs')
    if isinstance(refs, list) and refs and all(isinstance(r, dict) and r.get('cache_disposition') == 'fresh_lake_hit' for r in refs):
        return 'fresh_lake_hit'
    return ''


from .store_sdp01_bundle_deliverables import extract_slice_record_count as _slice_count


def _record_slice_count(counts: dict[str, int], slice_kind: str, val: int | None) -> None:
    if slice_kind and val is not None:
        counts[slice_kind] = min(counts[slice_kind], val) if slice_kind in counts else val


def hydrate_slice_evidence_with_meta(
    live_client: Any, resp: dict[str, Any], *, run_coro: Any, extract_raw: Any, sanitize_blocks: Any,
    sdk_error_cls: type[Exception], map_sdk_error: Any, error_cls: type[Exception],
    requested_mode: str = 'live_controlled', dr_fallback: bool = False,
) -> tuple[list[dict[str, Any]], dict[str, Any]]:
    """Verify slice integrity before G2 sanitization and stamp resolution metadata."""
    collected: list[dict[str, Any]] = []
    grades: list[str] = []
    slice_sample_counts: dict[str, int] = {}
    any_shared = False

    if resp.get('untrusted_evidence_blocks') is not None or isinstance(resp.get('untrusted_evidence_excerpt'), dict):
        info = verify_slice_integrity(resp, expected_merkle=resp.get('merkle_sha256'), error_cls=error_cls)
        if info['source_evidence_grade']:
            grades.append(info['source_evidence_grade'])
        any_shared = any_shared or info['is_shared_catalog']
        refs = resp.get('slice_refs') if isinstance(resp.get('slice_refs'), list) else ()
        for ref in (r for r in refs if isinstance(r, dict)):
            if (rg := _extract_grade(ref)):
                grades.append(rg)
            any_shared = any_shared or ref.get('visibility_scope') == 'shared_sanitized_catalog'
            _record_slice_count(slice_sample_counts, str(ref.get('slice_kind') or ''), _slice_count(ref))
        collected = extract_raw(resp)
        if not refs and resp.get('slice_kind'):
            _record_slice_count(slice_sample_counts, str(resp['slice_kind']), _slice_count(resp) if _slice_count(resp) is not None else len(collected))
    elif live_client is not None and hasattr(live_client, 'get_slice'):
        refs = resp.get('slice_refs')
        targets = (
            [(str(r['slice_kind']), str(r['dataset_version_id']), r.get('merkle_sha256'), _slice_count(r)) for r in refs if isinstance(r, dict) and r.get('slice_kind') and r.get('dataset_version_id')]
            if isinstance(refs, list) and refs
            else ([(str(resp['slice_kind']), str(resp['dataset_version_id']), resp.get('merkle_sha256'), _slice_count(resp))] if resp.get('slice_kind') and resp.get('dataset_version_id') else [])
        )
        for sk, dvid, exp_m, ref_cnt in targets:
            _record_slice_count(slice_sample_counts, sk, ref_cnt)
            try:
                slc = run_coro(live_client.get_slice(sk, dvid))
            except sdk_error_cls as exc:
                if getattr(exc, 'status_code', None) == 404:
                    continue
                raise map_sdk_error(exc) from None
            if not isinstance(slc, dict):
                continue
            info = verify_slice_integrity(slc, expected_merkle=exp_m, error_cls=error_cls)
            if info['source_evidence_grade']:
                grades.append(info['source_evidence_grade'])
            any_shared = any_shared or info['is_shared_catalog']
            if not resp.get('merkle_sha256') and not resp.get('bundle_merkle_sha256') and slc.get('merkle_sha256'):
                resp['merkle_sha256'] = slc['merkle_sha256']
            slc_cnt = _slice_count(slc)
            if slc.get('untrusted_evidence_blocks') is not None:
                san_blks = sanitize_blocks(slc.get('untrusted_evidence_blocks'))
                collected.extend(san_blks)
                slc_cnt = len(san_blks) if (slc_cnt is None and ref_cnt is None) else slc_cnt
            _record_slice_count(slice_sample_counts, sk, slc_cnt)
    elif isinstance(resp.get('slice_refs'), list):
        for ref in (r for r in resp['slice_refs'] if isinstance(r, dict)):
            _record_slice_count(slice_sample_counts, str(ref.get('slice_kind') or ''), _slice_count(ref))

    if dr_fallback:
        grade, tier = 'L2_fixture_local', 'dr_fallback_after_lake_miss'
    elif requested_mode == 'offline':
        grade, tier = pick_conservative_grade(grades, fallback='L2_fixture_local'), 'offline_fixture'
    else:
        grade, tier = pick_conservative_grade(grades, fallback=''), ('tier2_shared_catalog_hit' if any_shared else 'live_lake_hit')

    meta = {
        'source_evidence_grade': grade, 'resolution_tier': tier, 'cache_disposition': derive_cache_disposition(resp),
        'estimated_cost_cny': str(resp.get('actual_total_cost_cny') or resp.get('estimated_cost_cny') or '0.000000'),
        'slice_sample_counts': slice_sample_counts,
    }
    for key in ('source_evidence_grade', 'resolution_tier', 'cache_disposition', 'estimated_cost_cny'):
        if meta[key]:
            resp[key] = meta[key]
    return collected, meta


def hydrate_slice_evidence(live_client: Any, resp: dict[str, Any], **kwargs: Any) -> list[dict[str, Any]]:
    return hydrate_slice_evidence_with_meta(live_client, resp, **kwargs)[0]
