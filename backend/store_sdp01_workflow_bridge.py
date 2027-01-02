"""Fail-open SDP-01 public benchmark bridge for 17 mapped declarative workflow packs.

Maps eligible workflow packs onto the 5 locked generic Epoch-1.6 workflow profiles
without modifying contracts-pin.json, workflow_packs/* schemas, or private billing.
Seller-visible text appends only to the 6 locked `evidence_passport` keys;
machine-readable audit traces live exclusively in `StoreRun.engine["sdp01_public_benchmark"]`.
"""

from __future__ import annotations

import logging
import re
from typing import Any

from django.conf import settings

from . import store_sdp01_adapter as adapter
from . import store_sdp01_live_policy as live_policy
from .store_sdp01_bundle_deliverables import sanitize_seller_deliverable_text

logger = logging.getLogger('sage')

LOCKED_WORKFLOW_PROFILES: frozenset[str] = frozenset({
    'voc_opportunity_chain', 'content_compliance_audit',
    'ad_creative_diagnosis', 'product_storyboard_pack', 'viral_remake_pack',
})
LOCKED_SCOPE_CHANNELS: frozenset[str] = frozenset({
    'amazon', 'shopify', 'tiktok_shop', 'meta_ads', 'tiktok_ads',
    'google_ads', 'youtube', 'instagram', 'reddit',
})
_SAFE_TOKEN_RE = re.compile(r'^[a-z0-9][a-z0-9_-]{1,63}$')
_MARKET_RE = re.compile(r'^(?!UK$|EU$|GLOBAL$)[A-Z]{2}$')
_MARKET_ALIASES: dict[str, str] = {'UK': 'GB'}
_QUALIFIED_EVIDENCE_GRADES: frozenset[str] = frozenset({'L3_live_single', 'L4_authorized_live'})
_PASSPORT_MAX_LEN: dict[str, int] = {'data_completeness_zh': 300, 'methodology_zh': 500, 'abstention_boundaries_zh': 400}
_CHANNEL_MATCHERS: tuple[tuple[str, str], ...] = (
    ('amazon', 'amazon'), ('shopify', 'shopify'), ('tiktok shop', 'tiktok_shop'),
    ('tiktok content', 'tiktok_ads'), ('tiktok ads', 'tiktok_ads'), ('tiktok_ads', 'tiktok_ads'),
    ('tiktok_shop', 'tiktok_shop'), ('meta', 'meta_ads'), ('google', 'google_ads'),
    ('youtube', 'youtube'), ('instagram', 'instagram'), ('reddit', 'reddit'),
)
_PROFILE_DEFAULT_CHANNELS: dict[str, list[str]] = {
    'ad_creative_diagnosis': ['meta_ads', 'tiktok_ads'],
    'viral_remake_pack': ['tiktok_shop', 'youtube', 'instagram'],
}

WORKFLOW_PACK_SDP01_MAP: dict[str, dict[str, Any]] = {
    'assortment-price-band-health': {'mapping_level': 'direct', 'workflow_profile': 'voc_opportunity_chain', 'slice_kinds': ('TrendBenchmarkSlice', 'ReviewSlice'), 'prefer_single_slice': None},
    'category-strategy-tam-planner': {'mapping_level': 'direct', 'workflow_profile': 'voc_opportunity_chain', 'slice_kinds': ('TrendBenchmarkSlice', 'ReviewSlice'), 'prefer_single_slice': None},
    'demand-forecast-anomaly-guard': {'mapping_level': 'partial', 'workflow_profile': 'voc_opportunity_chain', 'slice_kinds': ('TrendBenchmarkSlice',), 'prefer_single_slice': 'TrendBenchmarkSlice'},
    'omnichannel-expansion-pnl-model': {'mapping_level': 'partial', 'workflow_profile': 'voc_opportunity_chain', 'slice_kinds': ('TrendBenchmarkSlice', 'ReviewSlice'), 'prefer_single_slice': 'TrendBenchmarkSlice'},
    'multilingual-listing-launch-gate': {'mapping_level': 'direct', 'workflow_profile': 'content_compliance_audit', 'slice_kinds': ('CompetitorListingSlice',), 'prefer_single_slice': 'CompetitorListingSlice'},
    'store-account-health-poa-audit': {'mapping_level': 'partial', 'workflow_profile': 'content_compliance_audit', 'slice_kinds': ('CompetitorListingSlice',), 'prefer_single_slice': 'CompetitorListingSlice'},
    'target-margin-pricing-simulator': {'mapping_level': 'direct', 'workflow_profile': 'content_compliance_audit', 'slice_kinds': ('CompetitorListingSlice',), 'prefer_single_slice': 'CompetitorListingSlice'},
    'integrated-campaign-budget-iroas': {'mapping_level': 'direct', 'workflow_profile': 'ad_creative_diagnosis', 'slice_kinds': ('AdCreativeSignalSlice', 'TrendBenchmarkSlice'), 'prefer_single_slice': None},
    'multichannel-ad-budget-iroas': {'mapping_level': 'direct', 'workflow_profile': 'ad_creative_diagnosis', 'slice_kinds': ('AdCreativeSignalSlice', 'TrendBenchmarkSlice'), 'prefer_single_slice': None},
    'sku-unit-economics-clv': {'mapping_level': 'partial', 'workflow_profile': 'ad_creative_diagnosis', 'slice_kinds': ('AdCreativeSignalSlice', 'TrendBenchmarkSlice'), 'prefer_single_slice': None},
    'creator-affiliate-roi-commission': {'mapping_level': 'direct', 'workflow_profile': 'viral_remake_pack', 'slice_kinds': ('ViralContentSlice', 'AdCreativeSignalSlice', 'ReviewSlice'), 'prefer_single_slice': 'ViralContentSlice'},
    'listing-claim-compliance-gate': {'mapping_level': 'direct', 'workflow_profile': 'content_compliance_audit', 'slice_kinds': ('CompetitorListingSlice',), 'prefer_single_slice': 'CompetitorListingSlice'},
    'livestream-conversion-risk-audit': {'mapping_level': 'direct', 'workflow_profile': 'viral_remake_pack', 'slice_kinds': ('ViralContentSlice', 'AdCreativeSignalSlice', 'ReviewSlice'), 'prefer_single_slice': 'ViralContentSlice'},
    'pdp-video-cro-funnel-experiment': {'mapping_level': 'direct', 'workflow_profile': 'ad_creative_diagnosis', 'slice_kinds': ('AdCreativeSignalSlice', 'TrendBenchmarkSlice'), 'prefer_single_slice': None},
    'search-ranking-drift-bias-audit': {'mapping_level': 'partial', 'workflow_profile': 'voc_opportunity_chain', 'slice_kinds': ('TrendBenchmarkSlice', 'ReviewSlice'), 'prefer_single_slice': 'TrendBenchmarkSlice'},
    'presale-advisory-routing-guard': {'mapping_level': 'partial', 'workflow_profile': 'voc_opportunity_chain', 'slice_kinds': ('TrendBenchmarkSlice', 'ReviewSlice'), 'prefer_single_slice': 'ReviewSlice'},
    'pr-media-sentiment-fact-audit': {'mapping_level': 'partial', 'workflow_profile': 'viral_remake_pack', 'slice_kinds': ('ViralContentSlice', 'AdCreativeSignalSlice', 'ReviewSlice'), 'prefer_single_slice': 'ViralContentSlice'},
}


def get_pack_sdp01_mapping(slug: str) -> dict[str, Any] | None:
    return WORKFLOW_PACK_SDP01_MAP.get(slug) if isinstance(slug, str) else None


def is_hybrid_benchmark_enabled(slug: str) -> bool:
    if not bool(getattr(settings, 'STORE_WF_PACK_SDP01_HYBRID_ENABLED', False)):
        return False
    if adapter.is_explicit_gap_workflow(slug):
        return False
    entry = WORKFLOW_PACK_SDP01_MAP.get(slug)
    return entry is not None and entry.get('mapping_level') in ('direct', 'partial')


def _normalize_channels(raw_channels: Any, profile: str) -> list[str]:
    out: list[str] = []
    for raw in (raw_channels if isinstance(raw_channels, (list, tuple)) else ()):
        low = str(raw or '').strip().lower()
        if low in LOCKED_SCOPE_CHANNELS and low not in out:
            out.append(low)
            continue
        for needle, mapped in _CHANNEL_MATCHERS:
            if needle in low and mapped not in out:
                out.append(mapped)
                break
    return out or list(_PROFILE_DEFAULT_CHANNELS.get(profile, ['amazon', 'shopify']))


def _normalize_markets(raw_markets: Any) -> list[str]:
    if isinstance(raw_markets, (list, tuple)):
        mapped = (_MARKET_ALIASES.get(s, s) for s in (str(x or '').strip().upper() for x in raw_markets))
        out = [m for m in mapped if _MARKET_RE.fullmatch(m)]
        if out:
            return list(dict.fromkeys(out))
    return ['US']


def build_pack_operating_scope(slug: str, spec: dict[str, Any] | None, hydrated_inputs: dict[str, Any] | None) -> tuple[dict[str, Any], str]:
    meta = spec.get('meta') if isinstance(spec, dict) and isinstance(spec.get('meta'), dict) else {}
    data = hydrated_inputs if isinstance(hydrated_inputs, dict) else {}
    profile = str((WORKFLOW_PACK_SDP01_MAP.get(slug) or {}).get('workflow_profile') or '')
    raw_brand = data.get('brand_alias') or data.get('category_scope') or slug or 'sage-store'
    brand_tok = re.sub(r'[^a-z0-9_-]+', '-', str(raw_brand).strip().lower()).strip('-_')[:64]
    if not _SAFE_TOKEN_RE.fullmatch(brand_tok):
        brand_tok = 'sage-store-scope'
    raw_days = data.get('review_window_days') or data.get('period_days') or 90
    days = int(raw_days) if isinstance(raw_days, int) and not isinstance(raw_days, bool) and 1 <= raw_days <= 366 else 90
    scope = {
        'schema_version': '1.0', 'brand': [brand_tok], 'market': _normalize_markets(meta.get('markets')),
        'channel': _normalize_channels(meta.get('channels'), profile), 'product': '*',
        'period': {'mode': 'rolling_days', 'days': days}, 'campaign': '*',
    }
    return scope, live_policy.canonical_sha256(scope)


def _build_trace(mapping: dict[str, Any], status: str, **extra: Any) -> dict[str, Any]:
    return {
        'status': status, 'mapping_level': mapping['mapping_level'], 'workflow_profile': mapping['workflow_profile'],
        'slice_kinds': list(mapping['slice_kinds']), 'dataset_version_ids': list(extra.get('dataset_version_ids') or ()),
        'bundle_id': str(extra.get('bundle_id') or ''), 'merkle_sha256': str(extra.get('merkle_sha256') or ''),
        'resolution_tier': str(extra.get('resolution_tier') or ''), 'source_evidence_grade': str(extra.get('source_evidence_grade') or ''),
        'cache_disposition': str(extra.get('cache_disposition') or ''), 'sample_count': max(0, int(extra.get('sample_count') or 0)),
        'estimated_cost_cny': str(extra.get('estimated_cost_cny') or '0.000000'), 'fallback_reason': extra.get('fallback_reason'),
    }


def fetch_supplementary_benchmark(slug: str, spec: dict[str, Any] | None, hydrated_inputs: dict[str, Any] | None, *, run: Any = None, client: Any = None) -> dict[str, Any] | None:
    if not is_hybrid_benchmark_enabled(slug):
        return None
    mapping = WORKFLOW_PACK_SDP01_MAP[slug]
    try:
        mode = adapter.get_substrate_mode()
        effective_mode = getattr(client, 'mode', None) if (client is not None and mode == 'fixture_fallback') else mode
        if effective_mode not in ('sdp01_shadow_verify', 'sdp01_live_primary'):
            return {'attached': False, 'trace': _build_trace(mapping, 'skipped_offline_no_live_key', fallback_reason='substrate_mode_fixture_fallback')}
        scope, scope_hash = build_pack_operating_scope(slug, spec, hydrated_inputs)
        prefer_single = mapping['prefer_single_slice']
        live_charge = bool(getattr(settings, 'STORE_WORKFLOW_LIVE_CHARGE_ENABLED', False))
        route_lock = {'provider_route': 'lake_cache_only'} if not live_charge else {}
        timeout_sec = float(getattr(settings, 'STORE_WF_PACK_SDP01_TIMEOUT_SECONDS', 3.5) or 3.5)
        if effective_mode == 'sdp01_shadow_verify':
            op = 'resolve' if prefer_single else 'resolve_workflow_bundle'
            req = {'operating_scope': scope, 'operating_scope_sha256': scope_hash, **route_lock, **({'slice_kind': prefer_single} if prefer_single else {'workflow_profile': mapping['workflow_profile'], 'workflow_profile_override': mapping['workflow_profile']})}
            receipt = adapter.run_shadow_probe(op, req, run=run, slug=slug, client=client, timeout_seconds=timeout_sec)
            ok = bool(receipt and getattr(receipt, 'ok', False))
            return {'attached': False, 'trace': _build_trace(mapping, 'shadow_probed', fallback_reason=None if ok else 'shadow_probe_degraded')}
        if client is None and not adapter.substrate_live_ready():
            return {'attached': False, 'trace': _build_trace(mapping, 'skipped_offline_no_live_key', fallback_reason='bridge_credentials_missing')}
        req_in = {'operating_scope': scope, 'operating_scope_sha256': scope_hash, 'workflow_profile_override': mapping['workflow_profile'], 'allow_lake_miss_fallback': False, **route_lock, **({'slice_kind': prefer_single} if prefer_single else {})}
        res = adapter.resolve_live_slice(slug, req_in, run=run, client=client, use_bundle=(prefer_single is None), timeout_seconds=timeout_sec)
        if res.get('status') == 'accepted':
            return {'attached': False, 'trace': _build_trace(mapping, 'degraded_async_pending', fallback_reason='async_accepted')}
        raw = res.get('raw') if isinstance(res.get('raw'), dict) else {}
        dids = list(dict.fromkeys(d for d in (raw.get('dataset_version_id'), *(r.get('dataset_version_id') for r in (raw.get('slice_refs') or ()) if isinstance(r, dict))) if isinstance(d, str) and d))
        est_cost = '0.000000' if not live_charge else str(res.get('estimated_cost_cny') or '0.000000')
        sample_count = max(0, int(res.get('sample_count') or 0))
        grade = str(res.get('source_evidence_grade') or '').strip()
        tier = str(res.get('resolution_tier') or '').strip()
        merkle = str(res.get('merkle_sha256') or raw.get('bundle_merkle_sha256') or raw.get('merkle_sha256') or '')
        common = dict(sample_count=sample_count, dataset_version_ids=dids, bundle_id=res.get('bundle_id') or raw.get('bundle_id') or '', merkle_sha256=merkle, resolution_tier=tier, source_evidence_grade=grade, cache_disposition=res.get('cache_disposition') or '', estimated_cost_cny=est_cost)
        if grade not in _QUALIFIED_EVIDENCE_GRADES or tier == 'dr_fallback_after_lake_miss' or sample_count <= 0:
            reason = 'dr_fallback_disallowed' if tier == 'dr_fallback_after_lake_miss' else (f'unqualified_grade:{grade or "missing"}' if grade not in _QUALIFIED_EVIDENCE_GRADES else 'zero_sample_count')
            return {'attached': False, 'sample_count': sample_count, 'trace': _build_trace(mapping, 'degraded_unqualified_benchmark', fallback_reason=reason, **common)}
        return {'attached': True, 'sample_count': sample_count, 'trace': _build_trace(mapping, 'attached', **common)}
    except Exception as exc:  # noqa: BLE001 - strictly fail-open so private runs never fail
        code = str(getattr(exc, 'code', None) or type(exc).__name__)[:48]
        logger.warning('sdp01_wf_bridge_fail_open slug=%s code=%s', slug, code)
        return {'attached': False, 'trace': _build_trace(mapping, 'degraded_bridge_error', fallback_reason=code)}


def merge_benchmark_into_evidence_passport(evidence_passport: dict[str, Any], benchmark_res: dict[str, Any] | None) -> dict[str, Any]:
    if not isinstance(evidence_passport, dict) or not isinstance(benchmark_res, dict) or benchmark_res.get('attached') is not True:
        return evidence_passport
    sample_count = max(0, int(benchmark_res.get('sample_count') or 0))
    additions = {
        'data_completeness_zh': f'已附公开市场基准对照样本（{sample_count} 条，快照已通过完整性核验）',
        'methodology_zh': '辅以公开市场基准数据进行宏观交叉参照',
        'abstention_boundaries_zh': '公开市场基准仅作外围趋势、价格或合规参照，不替代或改写本次私域表格确定性核算数值',
    }
    for key, suffix in additions.items():
        if key in evidence_passport and isinstance(evidence_passport[key], str):
            limit = _PASSPORT_MAX_LEN[key]
            base = sanitize_seller_deliverable_text(adapter.strip_html_and_bidi(evidence_passport[key].rstrip('。'), limit=limit))
            tail = sanitize_seller_deliverable_text(adapter.strip_html_and_bidi(f'；{suffix}。', limit=limit))
            if len(base) + len(tail) > limit:
                keep = max(0, limit - len(tail) - 1)
                base = (base[:keep].rstrip('；，, ') + '…') if keep > 0 else ''
            merged = sanitize_seller_deliverable_text(adapter.strip_html_and_bidi(f'{base}{tail}' if base else tail.lstrip('；'), limit=limit))
            evidence_passport[key] = merged[:limit]
    return evidence_passport


def apply_supplementary_benchmark(slug: str, spec: dict[str, Any] | None, hydrated_inputs: dict[str, Any] | None, result_json: dict[str, Any], *, run: Any = None, client: Any = None, sample_trial: bool = False) -> dict[str, Any] | None:
    if sample_trial or not isinstance(result_json, dict) or result_json.get('verdict') == 'INDETERMINATE_MISSING_INPUT':
        return None
    res = fetch_supplementary_benchmark(slug, spec, hydrated_inputs, run=run, client=client)
    if not isinstance(res, dict):
        return None
    if res.get('attached') is True and isinstance(result_json.get('evidence_passport'), dict):
        merge_benchmark_into_evidence_passport(result_json['evidence_passport'], res)
    return res.get('trace') if isinstance(res.get('trace'), dict) else None
