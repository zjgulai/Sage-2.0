"""Kilo-scale faceted catalog search and compact projection engine.

Phase 1: single-pass lightweight filtering + 8-dimension facet counting.
Phase 2: slice BEFORE projecting so `view=compact&page_size=24` runs <= 10 SQL
queries and < 35 KB payload with zero D04-05 leakage.
"""
from __future__ import annotations

from collections import Counter
import math
from typing import Any

from django.http import HttpRequest, JsonResponse

from . import store_catalog, store_runs
from .desktop_governance.models import CapabilityCandidateRecord, WorkflowRef
from .http import error
from .models import Membership, StoreAccessReceipt, StoreWorkflow
from .store_skill_tier_policy import PLAN_TIER_ORDER, normalize_plan_tier, project_skill_tier_metadata, resolve_account_highest_plan_tier
from .store_v2_catalog import (
    ALLOWED_SUPPLY_STATES, _build_composition_previews, _executor_configured, _is_slug_reusable_in_workspace,
    _load_workspace_context, _parse_positive_int, _project_catalog_item, _resolve_optional_member, _validate_single_query_params,
)
from .store_v2_registry import ASSET_KINDS, ASSET_REGISTRY, BIZ_DOMAIN_ID_BY_LABEL
from .store_v2_seat_roles import get_role_slug_for_skill_slug, validate_public_seat_role_param
from .store_v2_serializers import resolve_catalog_perspective, seller_json_response, staff_trace_json_response
from .store_v2_skill_packs import ALLOWED_SKILL_CATEGORIES, ALLOWED_SKILL_LAYERS
from .store_v2_workflow_packs import get_workflow_pack_price
from .store_v2_starter_packs_api import CATEGORY_CORE_SLUGS_BY_KEY

ALLOWED_SEARCH_PARAMS: frozenset[str] = frozenset({
    'lang', 'kind', 'asset_type', 'domain', 'biz_domain', 'problem_family', 'platform', 'channel',
    'market', 'state', 'supply_state', 'interface_l4', 'q', 'page', 'page_size', 'perspective',
    'view', 'include_facets', 'include_composition', 'plan_tier', 'skill_layer', 'seat_role', 'category',
})
_PF_MAP: dict[str, frozenset[str]] = {
    'pf-compliance-audit': frozenset({'visual_compliance'}), 'pf-return-sentiment': frozenset({'review_sentiment'}),
    'pf-voc-opportunity': frozenset({'opportunity_discovery'}), 'pf-ad-attribution': frozenset({'ad_attribution'}),
    'pf-public-collection': frozenset({'public_data_collection', 'mcp_integration', 'input_channel'}),
    'pf-brand-nps': frozenset({'satisfaction_baseline'}), 'pf-video-creative': frozenset({'video_creative'}),
    'pf-policy-readiness': frozenset({'supply_compliance', 'locale_adaptation'}),
}
_IL4_COMPAT = {'l1': frozenset({'l1', 'web_and_mcp'}), 'l2': frozenset({'l2', 'desktop_mount'}), 'l0': frozenset({'l0', 'readonly_pack'})}
_CH_COMPAT = {'shopify': frozenset({'shopify', 'shopify_dtc'}), 'shopify_dtc': frozenset({'shopify', 'shopify_dtc'}), 'meta_cross': frozenset({'meta_cross', 'meta_ads'})}
_CAT_ALIASES = {'bulky_home_furniture': 'bulky_home', 'kids_pet_safety': 'kids_pets', 'apparel_footwear_bags': 'apparel_footwear'}
_ALLOWED_KINDS = frozenset(ASSET_KINDS) | {'bundle', 'role_template', 'all'}
_LIST_GATE_REASONS = {'CREATE_ACCESS_PLAN': '未挂载桌面回执', 'VERIFY_ACCESS_RECEIPT': '待桌面挂载回执', 'SIGN_IN_TO_CHECK_QUOTA': '登录后核验额度', 'PREVIEW_SYNTHETIC_SAMPLE': '引擎未就绪，仅可试跑样例', 'REGISTER_DEMAND_OR_TRIAL_SAMPLE': '前置门禁未满足，暂不计费', 'SUBMIT_GAP_FEEDBACK': '显式供给缺口', 'REGISTER_DEMAND_OR_GAP': '显式供给缺口，欢迎提报'}
_LIST_PRICING_KEYS = ('billing_mode', 'unit_label', 'unit_price_credits', 'price_placeholder', 'display_text', 'trial_units', 'trial_available')


def _parse_biz_domains(raw_biz: str | None, raw_dom: str | None) -> frozenset[int] | None:
    token = raw_biz if raw_biz is not None else raw_dom
    if not token:
        return None
    out: set[int] = set()
    for part in token.split(','):
        p = part.strip()
        if p.isdigit() or (p.startswith('-') and p[1:].isdigit()):
            val = int(p)
            if not (1 <= val <= 10):
                raise ValueError('INVALID_REQUEST')
            out.add(val)
        elif p and (mapped := BIZ_DOMAIN_ID_BY_LABEL.get(p.lower())) is not None:
            out.add(mapped)
        else:
            raise ValueError('INVALID_REQUEST')
    return frozenset(out)


def _parse_bool(raw: str | None, *, default: bool) -> bool:
    if not raw:
        return default
    if raw in ('0', '1'):
        return raw == '1'
    raise ValueError('INVALID_REQUEST')


def _parse_search_params(request: HttpRequest) -> tuple[dict[str, Any] | None, JsonResponse | None]:
    try:
        p = _validate_single_query_params(request, ALLOWED_SEARCH_PARAMS)
        lang, view = p.get('lang', 'zh'), p.get('view', 'full')
        if lang not in ('zh', 'en') or view not in ('full', 'compact'):
            raise ValueError('INVALID_REQUEST')
        persp, include_trace, denied = resolve_catalog_perspective(request, p.get('perspective'))
        if denied is not None:
            return None, denied
        kind, supply = p.get('asset_type') or p.get('kind') or 'all', p.get('supply_state') or p.get('state') or ''
        pf, ch = p.get('problem_family', '').lower(), (p.get('platform') or p.get('channel') or '').lower()
        mk, il4, q = p.get('market', '').upper(), p.get('interface_l4', '').lower(), p.get('q', '').lower()
        tier = '' if (rt := p.get('plan_tier', '').lower().replace('-', '_')) in ('', 'all') else rt
        layer = '' if (rl := p.get('skill_layer', '').lower()) in ('', 'all') else rl
        cat = '' if (rc := p.get('category', '').lower().replace('-', '_')) in ('', 'all') else _CAT_ALIASES.get(rc, rc)
        if kind not in _ALLOWED_KINDS or (supply and supply not in ALLOWED_SUPPLY_STATES) or len(pf) > 64 or len(ch) > 40 or len(il4) > 40 or len(q) > 80 or (mk and (len(mk) != 2 or not mk.isalpha())) or (tier and tier not in PLAN_TIER_ORDER) or (layer and layer not in ALLOWED_SKILL_LAYERS) or (cat and cat not in ALLOWED_SKILL_CATEGORIES):
            raise ValueError('INVALID_REQUEST')
        return {
            'lang': lang, 'view': view, 'perspective': persp, 'include_trace': include_trace,
            'include_facets': _parse_bool(p.get('include_facets'), default=True),
            'include_composition': _parse_bool(p.get('include_composition'), default=(view == 'full' and kind == 'all')),
            'kind': kind, 'biz_domains': _parse_biz_domains(p.get('biz_domain'), p.get('domain')),
            'supply': supply, 'pf': pf, 'ch': ch, 'mk': mk, 'il4': il4, 'q': q, 'tier': tier, 'layer': layer,
            'seat_role': validate_public_seat_role_param(p.get('seat_role', '')), 'cat': cat,
            'page': _parse_positive_int(p.get('page'), default=1, minimum=1, maximum=1000),
            'page_size': _parse_positive_int(p.get('page_size'), default=(24 if view == 'compact' else 200), minimum=1, maximum=300),
        }, None
    except ValueError:
        return None, error(request, 'INVALID_REQUEST', 422, '查询参数不合法。')


def _load_compact_context(member: Membership | None) -> dict[str, Any]:
    """Minimal <= 6 DB query context for `view=compact` (total <= 10 SQL incl. auth)."""
    account = member.account if member is not None else None
    workflows_by_slug = {row.slug: row for row in StoreWorkflow.objects.only('slug', 'status')}
    latest: dict[str, tuple[str, str]] = {}
    for s, st, ver in CapabilityCandidateRecord.objects.order_by('-recorded_at', '-id').values_list('slug', 'admission_state', 'solution_release_version'):
        latest.setdefault(s, (st, ver))
    beta_set, mounted, plan_tier = set(), set(), 'free'
    if account is not None:
        plan_tier, beta_set = resolve_account_highest_plan_tier(account), store_runs.beta_slugs(account)
        mounted.update(WorkflowRef.objects.filter(account=account, enabled=True).values_list('workflow_slug', flat=True))
        for receipts in StoreAccessReceipt.objects.filter(account=account, overall_state__in=('succeeded', 'partial_blocked', 'pending')).order_by('-created_at').values_list('item_receipts_json', flat=True)[:20]:
            mounted.update(str(r['slug']) for r in (receipts or ()) if isinstance(r, dict) and r.get('state') == 'succeeded' and r.get('slug'))
    return {
        'account': account, 'account_plan_tier': plan_tier, 'workflows_by_slug': workflows_by_slug,
        'published_versions': {s: ver for s, (st, ver) in latest.items() if st == 'published'},
        'beta_set': beta_set, 'mounted_slugs': mounted, 'authorized_connectors': set(), 'has_active_api_key': False,
    }


def _resolve_supply_state(entry: dict[str, Any], ctx: dict[str, Any], runnable_slugs: tuple[str, ...], is_pub: bool) -> str:
    slug, kind = entry['slug'], entry['asset_kind']
    if entry['static_supply_state'] == 'explicit_gap' and not is_pub:
        return 'explicit_gap'
    wf = ctx['workflows_by_slug'].get(slug)
    if kind == 'workflow' and wf is not None:
        return 'preparing' if slug not in runnable_slugs else ('runnable' if (wf.status == 'listed' or slug in ctx['beta_set']) else 'preparing')
    return 'runnable' if is_pub else entry['static_supply_state']


def _project_compact_item(
    entry: dict[str, Any], *, state: str, role_slug: str | None, lang: str, include_trace: bool, ctx: dict[str, Any], runnable_slugs: tuple[str, ...],
) -> dict[str, Any]:
    slug, kind, is_en, account = entry['slug'], entry['asset_kind'], lang == 'en', ctx['account']
    if kind == 'workflow' and slug in store_catalog.PRICES:
        unit_price, billing_mode = store_catalog.PRICES[slug][0], 'per_outcome_unit'
        display_text, trial_avail = store_catalog.describe(slug, 'en' if is_en else 'zh')['price'], (slug == 'content-review' and state == 'runnable')
    elif kind == 'workflow' and (wf_price := get_workflow_pack_price(slug)) is not None:
        unit_price, billing_mode = wf_price[0], 'per_outcome_unit'
        display_text, trial_avail = (f'{unit_price} credits / run' if is_en else f'{unit_price} credits / 次'), False
    else:
        unit_price, billing_mode = entry.get('unit_price_credits', 0), entry.get('billing_mode', 'included_with_workspace')
        display_text, trial_avail = ('0 credit' if unit_price == 0 else f'{unit_price} credits'), False
    eng = _executor_configured(slug) if (kind == 'workflow' and slug in runnable_slugs) else False
    if state == 'explicit_gap' or (kind == 'workflow' and slug not in runnable_slugs) or kind in ('knowledge_base', 'extension_package'):
        runtime = 'not_executable'
    elif kind == 'workflow' and slug in runnable_slugs:
        runtime = 'degraded_sample_only' if (state != 'runnable' or not eng) else ('blocked_prerequisite' if account is None else 'ready')
    else:
        runtime = 'degraded_sample_only' if state == 'preparing' else ('blocked_prerequisite' if (entry.get('required_connectors') and slug not in ctx['mounted_slugs']) else 'ready')

    reuse_slugs = dict.fromkeys((*(d['slug'] for d in entry['dependencies']['all']), slug))
    reused = sum(1 for dep_slug in reuse_slugs if _is_slug_reusable_in_workspace(dep_slug, ctx)[0])
    channels, markets = list(entry['channels']), ('*' if entry['markets'] == '*' else list(entry['markets']))
    dto: dict[str, Any] = {
        'slug': slug, 'canonical_slug': slug, 'aliases': list(entry['aliases']), 'asset_kind': kind, 'asset_type': kind,
        'biz_domain': entry['biz_domain_id'], 'problem_family': entry['problem_family'], 'interface_l4': entry['interface_l4'],
        'name': entry['name_en'] if is_en else entry['name_zh'], 'name_zh': entry['name_zh'], 'name_en': entry['name_en'],
        'summary': entry['summary_en'] if is_en else entry['summary_zh'],
        'capability_graph': {'l1_domain': entry['domain_en'] if is_en else entry['domain_zh'], 'l1_domain_zh': entry['domain_zh'], 'l1_domain_en': entry['domain_en'], 'l2_value_stream': entry['l2_en'] if is_en else entry['l2_zh']},
        'declared_supply_state': state, 'runtime_gate_state': runtime, 'skill_layer': entry.get('skill_layer', 'atomic'),
        'category': entry.get('category', 'general'), 'channels': channels, 'markets': markets,
        'supported_operating_scope': {'channels': channels, 'markets': markets, 'max_permission_tier': 'read_only'},
        'pinned_version': ctx['published_versions'].get(slug) or entry['versions']['solution_release_version'], 'unit_price_credits': unit_price,
        'pricing': {'billing_mode': billing_mode, 'unit_price_credits': unit_price, 'display_text': display_text, 'trial_available': trial_avail},
        'workspace_reuse': {'evaluated': account is not None, 'reused_count': reused, 'delta_count': len(reuse_slugs) - reused},
    }
    if role_slug:
        dto['seat_role'] = role_slug
    dto.update(project_skill_tier_metadata(entry, account, resolved_tier=ctx['account_plan_tier']))
    if include_trace:
        dto['trace_meta'] = dict(entry['_internal_trace_meta'])
    return dto


def _trim_full_list_item(dto: dict[str, Any], lang: str, *, workflow_list_slim: bool = False) -> dict[str, Any]:
    """Keep required list-mode structural keys while trimming repetitive detail prose."""
    if isinstance(pr := dto.get('pricing'), dict):
        dto['pricing'] = {k: pr[k] for k in _LIST_PRICING_KEYS if k in pr}
    if workflow_list_slim:
        for k in ('gates_7d', 'deliverable_anatomy', 'competency_evidence', 'negative_boundaries', 'dependencies'):
            dto.pop(k, None)
        if dto.get('demand_signup') is None:
            dto.pop('demand_signup', None)
        if isinstance(wr := dto.get('workspace_reuse'), dict):
            dto['workspace_reuse'] = {k: wr[k] for k in ('evaluated', 'reused_count', 'delta_count') if k in wr}
        if isinstance(cg := dto.get('capability_graph'), dict):
            dto['capability_graph'] = {k: cg[k] for k in ('l1_domain', 'l1_domain_zh', 'l1_domain_en', 'l2_value_stream') if k in cg}
        return dto
    lk, bk, sk = ('label_en', 'badge_label_en', 'public_summary_en') if lang == 'en' else ('label_zh', 'badge_label_zh', 'public_summary_zh')
    if isinstance(gates := dto.get('gates_7d'), list):
        dto['gates_7d'] = [{'dimension': g['dimension'], 'order': g['order'], 'state': g['state']} if g.get('state') in ('passed', 'not_applicable') else {'dimension': g['dimension'], 'order': g['order'], 'state': g['state'], 'owner_role': g['owner_role'], 'blocker_reason': _LIST_GATE_REASONS.get(a['action_code'], g['blocker_reason']) if isinstance(a, dict) else g['blocker_reason'], 'remediation_action': {'action_code': a['action_code'], lk: a[lk], 'target_route': a['target_route']} if isinstance(a, dict) else None} for g in gates for a in (g.get('remediation_action'),)]
    if isinstance(da := dto.get('deliverable_anatomy'), dict):
        dto['deliverable_anatomy'] = {'synthetic': da['synthetic'], 'fixture_ref': da['fixture_ref'], 'benchmark_states': [{'verdict_state': b['verdict_state'], bk: b[bk], 'clause_code': b['clause_code']} for b in da.get('benchmark_states') or ()]}
    if isinstance(nb := dto.get('negative_boundaries'), dict):
        dto['negative_boundaries'] = {'not_done': nb['not_done']}
    if isinstance(ev := dto.get('competency_evidence'), list):
        dto['competency_evidence'] = [{'evidence_kind': e['evidence_kind'], 'verdict': e['verdict'], sk: e[sk]} for e in ev]
    return dto


def _matches_filters(
    entry: dict[str, Any], *, state: str, req_tier: str, layer: str, cat: str, role_slug: str | None,
    cfg: dict[str, Any], pf_set: frozenset[str] | None, ch_set: frozenset[str] | None, il4_set: frozenset[str] | None, cat_core: tuple[str, ...],
) -> bool:
    slug, kind, epf = entry['slug'], entry['asset_kind'], entry['problem_family'].lower()
    if (cfg['kind'] != 'all' and (cfg['kind'] in ('bundle', 'role_template') or kind != cfg['kind'])) or (cfg['biz_domains'] is not None and entry['biz_domain_id'] not in cfg['biz_domains']) or (cfg['pf'] and epf != cfg['pf'] and (pf_set is None or epf not in pf_set)) or (ch_set is not None and not (ch_set & set(entry['channels']))) or (cfg['mk'] and entry['markets'] != '*' and cfg['mk'] not in entry['markets']) or (cfg['supply'] and state != cfg['supply']) or (il4_set is not None and entry['interface_l4'].lower() not in il4_set) or (cfg['tier'] and req_tier != cfg['tier']) or (cfg['layer'] and (kind != 'skill' or layer != cfg['layer'])) or (cfg['seat_role'] and role_slug != cfg['seat_role']) or (cfg['cat'] and cat != cfg['cat'] and not (cfg['cat'] != 'general' and slug in cat_core)):
        return False
    return not cfg['q'] or any(cfg['q'] in str(t).lower() for t in (slug, *entry['aliases'], entry['name_zh'], entry['name_en'], entry['summary_zh'], entry['summary_en'], epf, entry['domain_zh'], entry['domain_en'], entry['l2_zh'], entry['l2_en']))


def execute_catalog_search(request: HttpRequest) -> JsonResponse:
    """Two-phase faceted catalog search supporting `view=full` and `view=compact`."""
    cfg, err_resp = _parse_search_params(request)
    if err_resp is not None or cfg is None:
        return err_resp  # type: ignore[return-value]
    member, is_compact = _resolve_optional_member(request), cfg['view'] == 'compact'
    ctx = _load_compact_context(member) if is_compact else _load_workspace_context(request, member)
    pub_map, runnable_slugs = (ctx['published_versions'] if is_compact else ctx['published_candidates']), store_runs.effective_runnable_slugs()
    by_kind, by_state = Counter({k: 0 for k in ASSET_KINDS}), Counter({'runnable': 0, 'preparing': 0, 'explicit_gap': 0})
    by_dom, by_tier = Counter(), Counter({'free': 0, 'pro': 0, 'pro_plus': 0, 'ultra': 0})
    by_ch, by_mk, by_layer, by_role = Counter(), Counter(), Counter(), Counter()
    pf_set, ch_set = (_PF_MAP.get(cfg['pf']) if cfg['pf'] else None), (_CH_COMPAT.get(cfg['ch'], frozenset({cfg['ch']})) if cfg['ch'] else None)
    il4_set, cat_core = (_IL4_COMPAT.get(cfg['il4'], frozenset({cfg['il4']})) if cfg['il4'] else None), (CATEGORY_CORE_SLUGS_BY_KEY.get(cfg['cat'], ()) if cfg['cat'] else ())

    matched: list[tuple[dict[str, Any], str, str | None]] = []
    for entry in ASSET_REGISTRY:
        slug, kind = entry['slug'], entry['asset_kind']
        state, req_tier = _resolve_supply_state(entry, ctx, runnable_slugs, slug in pub_map), normalize_plan_tier(entry.get('min_plan_tier') or 'free')
        layer, cat, role_slug = entry.get('skill_layer', 'atomic'), entry.get('category', 'general'), get_role_slug_for_skill_slug(slug)
        by_kind[kind] += 1
        by_state[state] += 1
        if cfg['include_facets']:
            by_dom[str(entry['biz_domain_id'])] += 1
            by_tier[req_tier] += 1
            by_ch.update(entry['channels'])
            by_mk.update(('*',) if entry['markets'] == '*' else entry['markets'])
            if kind == 'skill':
                by_layer[layer] += 1
            if role_slug:
                by_role[role_slug] += 1
        if _matches_filters(entry, state=state, req_tier=req_tier, layer=layer, cat=cat, role_slug=role_slug, cfg=cfg, pf_set=pf_set, ch_set=ch_set, il4_set=il4_set, cat_core=cat_core):
            matched.append((entry, state, role_slug))

    page, page_size, total_filtered = cfg['page'], cfg['page_size'], len(matched)
    total_pages = max(1, math.ceil(total_filtered / page_size)) if total_filtered else 0
    sliced = matched[(page - 1) * page_size : page * page_size]
    items = (
        [_project_compact_item(e, state=st, role_slug=rs, lang=cfg['lang'], include_trace=cfg['include_trace'], ctx=ctx, runnable_slugs=runnable_slugs) for e, st, rs in sliced]
        if is_compact else [_trim_full_list_item(_project_catalog_item(e, lang=cfg['lang'], include_trace=cfg['include_trace'], ctx=ctx), cfg['lang'], workflow_list_slim=(cfg['kind'] == 'workflow')) for e, _, _ in sliced]
    )
    payload: dict[str, Any] = {
        'authenticated': bool(getattr(request, 'user', None) and request.user.is_authenticated),
        'account_id': str(ctx['account'].pk) if ctx['account'] is not None else None, 'perspective': cfg['perspective'],
        'summary_counts': {'total': len(ASSET_REGISTRY), 'by_kind': dict(by_kind), 'by_supply_state': dict(by_state)},
        'pagination': {'page': page, 'page_size': page_size, 'total_items': total_filtered, 'total_pages': total_pages}, 'items': items,
    }
    if cfg['include_facets']:
        payload['facets'] = {'by_kind': dict(by_kind), 'by_supply_state': dict(by_state), 'by_biz_domain': dict(by_dom), 'by_plan_tier': dict(by_tier), 'by_channel': dict(by_ch), 'by_market': dict(by_mk), 'by_skill_layer': dict(by_layer), 'by_seat_role': dict(by_role)}
    if cfg['include_composition']:
        payload['composition_previews'] = _build_composition_previews(cfg['lang'])
    if cfg['include_trace']:
        return staff_trace_json_response(payload)
    return seller_json_response(payload)
