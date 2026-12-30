"""Data-driven read-only skill pack loader (`backend/skill_packs/<slug>/`).

Zero disk writes. Fail-closed validates declarative skill packs once into memory,
exposing registry entries (internal codes strictly in `_internal_trace_meta`), wire
seat mappings, and Sage.app-compatible atomic `bundle.files` payloads.
"""
from __future__ import annotations

from functools import lru_cache
import json
import os
from pathlib import Path
import re
import stat
from typing import Any

from .sdp01_supply_packs import _benchmarks
from .store_operating_scope import ISO_3166_ALPHA2_MARKETS as ISO_3166_ALPHA2

SKILL_PACKS_DIR = Path(__file__).resolve().parent / 'skill_packs'
ENGINE_INTERFACE_VERSION = 'skill-cv-v1'
SKILL_ID_RE = re.compile(r'^[a-z0-9][a-z0-9-]{0,62}$')
SEAT_ID_RE = re.compile(r'^(MGT-00[1-3]|AGT-0(0[1-9]|[1-4][0-9]|50))$')
RESERVED_SLASH_DIRECTIVES: frozenset[str] = frozenset({
    'spec', 'outcome', 'loop', 'goal', 'plan', 'compact', 'clear', 'help',
})
ALLOWED_MIN_PLAN_TIERS: frozenset[str] = frozenset({'free', 'pro', 'pro_plus', 'ultra', 'teams', 'enterprise'})
ALLOWED_SUPPLY_STATES: frozenset[str] = frozenset({'preparing', 'runnable', 'explicit_gap'})
_BIZ_DOMAIN_INFO: dict[int, tuple[str, str, str]] = {
    1: ('经营与组织', 'Operations & Organization', 'D01-OPS'), 2: ('产品与创新', 'Product & Innovation', 'D02-PRODUCT'),
    3: ('供应与履约', 'Supply & Fulfillment', 'D03-SUPPLY'), 4: ('渠道经营', 'Channel Operations', 'D04-CHANNEL'),
    5: ('品牌与增长', 'Brand & Growth', 'D05-GROWTH'), 6: ('服务与体验', 'Service & Experience', 'D06-SERVICE'),
    7: ('财务与合规', 'Finance & Compliance', 'D07-FINANCE'), 8: ('数据与AI运行', 'Data & AI Operations', 'D08-PLATFORM'),
    9: ('跨站点生态协同', 'Cross-Marketplace Synergy', 'D09-SYNERGY'), 10: ('平台治理与安全', 'Platform Governance & Security', 'D10-SECURITY'),
}
_REQUIRED_META_KEYS: frozenset[str] = frozenset({
    'slug', 'asset_kind', 'pinned_version', 'capability_standard_version',
    'engine_interface_version', 'sanbao_bucket', 'permission_tier', 'automation_slot',
    'billing_mode', 'unit_price_credits', 'min_plan_tier', 'static_supply_state',
    'biz_domain_id', 'problem_family', 'interface_l4', 'channels', 'markets',
    'fixture_ref', 'clause_prefix', 'name_zh', 'name_en', 'summary_zh', 'summary_en',
    'graph', 'not_done_zh', 'not_done_en', 'delivery', '_internal_trace_meta',
})
_OPTIONAL_META_KEYS: frozenset[str] = frozenset({'skill_layer', 'channels', 'category'})
ALLOWED_SKILL_LAYERS: frozenset[str] = frozenset({'atomic', 'role', 'channel_market', 'composite', 'category'})
ALLOWED_SKILL_CATEGORIES: frozenset[str] = frozenset({
    '3c_electronics', 'bulky_home', 'beauty_personal_care', 'kids_pets', 'apparel_footwear', 'general',
})
B1_CANONICAL_CHANNELS: frozenset[str] = frozenset({
    'amazon', 'tiktok_shop', 'shopify_dtc', 'walmart', 'temu_shein',
    'eu_jp_latam_mp', 'offline_b2b', 'cross_channel',
})
_LEGACY_S1_S4_CHANNELS: frozenset[str] = frozenset({
    'shopify', 'google_ads', 'instagram', 'meta_ads', 'reddit', 'tiktok_ads', 'youtube',
})
ALLOWED_CHANNELS: frozenset[str] = B1_CANONICAL_CHANNELS | _LEGACY_S1_S4_CHANNELS
_REQUIRED_GRAPH_KEYS = ('l2_zh', 'l2_en', 'l3_zh', 'l3_en', 'l4_zh', 'l4_en')
_TEXT_META_KEYS = (
    'name_zh', 'name_en', 'summary_zh', 'summary_en',
    'not_done_zh', 'not_done_en', 'fixture_ref', 'clause_prefix',
)


def _non_empty_str(value: Any) -> bool:
    return isinstance(value, str) and bool(value.strip())


def _is_str_list(value: Any) -> bool:
    return isinstance(value, list) and bool(value) and all(_non_empty_str(v) for v in value)


def _is_regular_file(path: Path) -> bool:
    try:
        return stat.S_ISREG(os.lstat(path).st_mode)
    except OSError:
        return False


def _validate_markets(markets: Any) -> bool:
    if markets == '*':
        return True
    if not isinstance(markets, list) or not markets:
        return False
    return all(isinstance(c, str) and c in ISO_3166_ALPHA2 for c in markets) and len(set(markets)) == len(markets)


def _validate_meta(dir_name: str, meta: Any) -> dict[str, Any]:
    if not isinstance(meta, dict):
        raise ValueError(f'SKILL_PACK_META_INVALID:{dir_name}')
    meta_keys = set(meta.keys())
    missing = _REQUIRED_META_KEYS - meta_keys
    if missing:
        raise ValueError(f'SKILL_PACK_META_MISSING_KEYS:{dir_name}:{sorted(missing)}')
    unknown = meta_keys - (_REQUIRED_META_KEYS | _OPTIONAL_META_KEYS)
    if unknown:
        raise ValueError(f'SKILL_PACK_META_UNKNOWN_KEYS:{dir_name}:{sorted(unknown)}')

    slug = meta['slug']
    if not isinstance(slug, str) or slug != dir_name or not SKILL_ID_RE.fullmatch(slug):
        raise ValueError(f'SKILL_PACK_SLUG_INVALID:{dir_name}')
    if slug in RESERVED_SLASH_DIRECTIVES:
        raise ValueError(f'SKILL_PACK_SLUG_RESERVED:{slug}')
    pinned_ver, cap_ver = meta['pinned_version'], meta['capability_standard_version']
    if not _non_empty_str(pinned_ver) or not _non_empty_str(cap_ver):
        raise ValueError(f'SKILL_PACK_VERSION_INVALID:{slug}')
    if len(f'skill:{slug}@{pinned_ver}') > 80:
        raise ValueError(f'SKILL_PACK_REF_TOO_LONG:{slug}')

    checks = (
        (meta['asset_kind'] == 'skill', 'ASSET_KIND_INVALID'),
        (meta['engine_interface_version'] == ENGINE_INTERFACE_VERSION, 'ENGINE_INTERFACE_INVALID'),
        (meta['permission_tier'] == 'read_only', 'PERMISSION_INVALID'),
        (meta['automation_slot'] is False, 'AUTOMATION_FORBIDDEN'),
        (type(meta['unit_price_credits']) is int and meta['unit_price_credits'] == 0, 'PRICE_INVALID'),
        (meta['billing_mode'] == 'included_with_workspace', 'BILLING_MODE_INVALID'),
        (meta['min_plan_tier'] in ALLOWED_MIN_PLAN_TIERS, 'MIN_PLAN_TIER_INVALID'),
        (meta['static_supply_state'] in ALLOWED_SUPPLY_STATES, 'SUPPLY_STATE_INVALID'),
        (type(meta['biz_domain_id']) is int and meta['biz_domain_id'] in _BIZ_DOMAIN_INFO, 'DOMAIN_INVALID'),
        (_is_str_list(meta['channels']) and all(c in ALLOWED_CHANNELS for c in meta['channels']), 'CHANNELS_INVALID'),
        (_validate_markets(meta['markets']), 'MARKETS_INVALID'),
        ('skill_layer' not in meta or (isinstance(meta['skill_layer'], str) and meta['skill_layer'] in ALLOWED_SKILL_LAYERS), 'SKILL_LAYER_INVALID'),
        ('category' not in meta or (isinstance(meta['category'], str) and meta['category'] in ALLOWED_SKILL_CATEGORIES), 'CATEGORY_INVALID'),
    )
    for ok, err_code in checks:
        if not ok:
            raise ValueError(f'SKILL_PACK_{err_code}:{slug}')

    graph = meta['graph']
    if not isinstance(graph, dict) or not all(_non_empty_str(graph.get(k)) for k in _REQUIRED_GRAPH_KEYS):
        raise ValueError(f'SKILL_PACK_GRAPH_INVALID:{slug}')

    delivery = meta['delivery']
    if not isinstance(delivery, dict):
        raise ValueError(f'SKILL_PACK_DELIVERY_INVALID:{slug}')
    seat_id = delivery.get('seat_id')
    if not isinstance(seat_id, str) or not SEAT_ID_RE.fullmatch(seat_id):
        raise ValueError(f'SKILL_PACK_SEAT_INVALID:{slug}')
    slots = delivery.get('duty_slot_ids')
    if not isinstance(slots, list) or not all(_non_empty_str(v) for v in slots):
        raise ValueError(f'SKILL_PACK_DUTY_SLOTS_INVALID:{slug}')
    half_life = delivery.get('half_life_days')
    if not _non_empty_str(delivery.get('knowledge_evidence_tier')) or type(half_life) is not int or half_life <= 0:
        raise ValueError(f'SKILL_PACK_DELIVERY_META_INVALID:{slug}')

    trace = meta['_internal_trace_meta']
    if not isinstance(trace, dict):
        raise ValueError(f'SKILL_PACK_TRACE_INVALID:{slug}')
    store_id, ssl_id, wp_id = trace.get('store_id'), trace.get('ssl_id'), trace.get('wp_id')
    trace_checks = (
        (isinstance(store_id, str) and store_id.startswith('ST-'), 'STORE_ID_INVALID'),
        (isinstance(ssl_id, str) and ssl_id.startswith('SSL-'), 'SSL_ID_INVALID'),
        (isinstance(wp_id, str) and wp_id.startswith('WP-ST-'), 'WP_ID_INVALID'),
        (_is_str_list(trace.get('soul_capability_ids')), 'SOUL_CAPS_INVALID'),
        (isinstance(trace.get('batch', ''), str), 'BATCH_INVALID'),
    )
    for ok, err_code in trace_checks:
        if not ok:
            raise ValueError(f'SKILL_PACK_{err_code}:{slug}')
    for key in _TEXT_META_KEYS:
        if not _non_empty_str(meta[key]):
            raise ValueError(f'SKILL_PACK_FIELD_EMPTY:{slug}:{key}')
    return meta


def _read_pack_files(pack_dir: Path, slug: str) -> tuple[tuple[str, str], ...]:
    if not _is_regular_file(pack_dir / 'SKILL.md'):
        raise ValueError(f'SKILL_PACK_MISSING_SKILL_MD:{slug}')
    collected: list[tuple[str, str]] = []
    for child in sorted(pack_dir.rglob('*'), key=lambda p: p.relative_to(pack_dir).as_posix()):
        if child.is_symlink():
            raise ValueError(f'SKILL_PACK_SYMLINK_FORBIDDEN:{slug}:{child.name}')
        if not child.is_file():
            continue
        rel = child.relative_to(pack_dir).as_posix()
        if rel == 'meta.json':
            continue
        if rel.startswith('/') or '\\' in rel or any(seg in ('', '.', '..') for seg in rel.split('/')):
            raise ValueError(f'SKILL_PACK_UNSAFE_PATH:{slug}:{rel}')
        collected.append((rel, child.read_text(encoding='utf-8')))
    collected.sort(key=lambda item: (0 if item[0] == 'SKILL.md' else 1, item[0]))
    return tuple(collected)


@lru_cache(maxsize=256)
def _read_pack_files_cached(base_dir_str: str, slug: str) -> tuple[tuple[str, str], ...]:
    return _read_pack_files(Path(base_dir_str) / slug, slug)


def _to_registry_entry(meta: dict[str, Any]) -> dict[str, Any]:
    dom_zh, dom_en, dom_code = _BIZ_DOMAIN_INFO[meta['biz_domain_id']]
    graph, delivery, trace = meta['graph'], meta['delivery'], meta['_internal_trace_meta']
    fixture_ref = meta['fixture_ref']
    return {
        'slug': meta['slug'], 'aliases': (), 'asset_kind': 'skill',
        'skill_layer': meta.get('skill_layer', 'atomic'),
        'category': meta.get('category', 'general'),
        'biz_domain_id': meta['biz_domain_id'], 'domain_zh': dom_zh, 'domain_en': dom_en,
        'problem_family': meta['problem_family'], 'interface_l4': meta['interface_l4'],
        'name_zh': meta['name_zh'], 'name_en': meta['name_en'],
        'summary_zh': meta['summary_zh'], 'summary_en': meta['summary_en'],
        **{k: graph[k] for k in _REQUIRED_GRAPH_KEYS},
        'versions': {
            'capability_standard_version': meta['capability_standard_version'],
            'solution_release_version': meta['pinned_version'],
            'engine_interface_version': meta['engine_interface_version'],
        },
        'channels': tuple(meta['channels']),
        'markets': '*' if meta['markets'] == '*' else list(meta['markets']),
        'required_connectors': (), 'dependencies': {'all': [], 'one': [], 'optional': []},
        'static_supply_state': meta['static_supply_state'],
        'permission_tier': 'read_only', 'automation_slot': False,
        'billing_mode': 'included_with_workspace', 'unit_price_credits': 0,
        'min_plan_tier': meta['min_plan_tier'],
        'unit_label_zh': '随工作区声明式挂载（不单独按次扣费）',
        'unit_label_en': 'Included with declarative workspace mount',
        'builtin_sage_pack': False, 'fixture_ref': fixture_ref,
        'benchmarks': _benchmarks(fixture_ref, meta['clause_prefix']),
        'not_done_zh': meta['not_done_zh'], 'not_done_en': meta['not_done_en'],
        '_internal_trace_meta': {
            'store_id': trace['store_id'], 'ssl_id': trace['ssl_id'], 'wp_id': trace['wp_id'],
            'soul_capability_ids': list(trace['soul_capability_ids']), 'batch': str(trace.get('batch') or '').strip(),
            'store_ticket_code': trace['store_id'], 'domain_code': dom_code,
            'store_slice_code': trace['ssl_id'], 'capability_slice_code': trace['ssl_id'],
            'store_workpackage_code': trace['wp_id'], 'work_package_code': trace['wp_id'],
            'kb_tier_code': delivery['knowledge_evidence_tier'],
            'seat_id': delivery['seat_id'], 'duty_slot_ids': list(delivery['duty_slot_ids']),
            'half_life_days': delivery['half_life_days'],
            'permission_tier': 'read_only', 'automation_slot': False,
        },
    }


def _scan_pack_index(base_dir: Path) -> dict[str, dict[str, Any]]:
    if not base_dir.is_dir() or base_dir.is_symlink():
        return {}
    index: dict[str, dict[str, Any]] = {}
    for pack_dir in sorted(base_dir.iterdir(), key=lambda p: p.name):
        if pack_dir.name.startswith('.'):
            continue
        if pack_dir.is_symlink() or not pack_dir.is_dir():
            raise ValueError(f'SKILL_PACK_DIR_INVALID:{pack_dir.name}')
        meta_path = pack_dir / 'meta.json'
        if not _is_regular_file(meta_path):
            raise ValueError(f'SKILL_PACK_MISSING_META:{pack_dir.name}')
        meta = _validate_meta(pack_dir.name, json.loads(meta_path.read_text(encoding='utf-8')))
        slug = meta['slug']
        if slug in index:
            raise ValueError(f'SKILL_PACK_DUPLICATE_SLUG:{slug}')
        if not _is_regular_file(pack_dir / 'SKILL.md'):
            raise ValueError(f'SKILL_PACK_MISSING_SKILL_MD:{slug}')
        index[slug] = {'meta': meta, 'entry': _to_registry_entry(meta)}
    return index


@lru_cache(maxsize=1)
def _load_default_pack_index() -> dict[str, dict[str, Any]]:
    return _scan_pack_index(SKILL_PACKS_DIR)


def clear_skill_packs_cache() -> None:
    _load_default_pack_index.cache_clear()
    get_skill_wire_seat_map.cache_clear()
    get_skill_pack_roster_internal.cache_clear()
    _read_pack_files_cached.cache_clear()


def load_skill_pack_entries(packs_dir: Path | None = None) -> tuple[dict[str, Any], ...]:
    index = _load_default_pack_index() if packs_dir is None else _scan_pack_index(packs_dir)
    return tuple(rec['entry'] for rec in index.values())


@lru_cache(maxsize=1)
def get_skill_wire_seat_map() -> dict[str, str]:
    return {slug: rec['meta']['delivery']['seat_id'] for slug, rec in _load_default_pack_index().items()}


@lru_cache(maxsize=1)
def get_skill_pack_roster_internal() -> dict[str, dict[str, Any]]:
    roster: dict[str, dict[str, Any]] = {}
    for slug, rec in _load_default_pack_index().items():
        m, d, t = rec['meta'], rec['meta']['delivery'], rec['meta']['_internal_trace_meta']
        roster[slug] = {
            'slug': slug, 'version': m['pinned_version'], 'asset_kind': 'skill',
            'skill_layer': m.get('skill_layer', 'atomic'), 'category': m.get('category', 'general'),
            'sanbao_bucket': m['sanbao_bucket'], 'engine_interface_version': m['engine_interface_version'],
            'permission_tier': m['permission_tier'], 'automation_slot': m['automation_slot'],
            'min_plan_tier': m['min_plan_tier'], 'name_zh': m['name_zh'],
            'seat_id': d['seat_id'], 'duty_slot_ids': tuple(d['duty_slot_ids']),
            'knowledge_evidence_tier': d['knowledge_evidence_tier'], 'half_life_days': d['half_life_days'],
            'store_id': t['store_id'], 'ssl_id': t['ssl_id'], 'wp_id': t['wp_id'],
            'soul_capability_ids': tuple(t['soul_capability_ids']), 'batch': str(t.get('batch') or '').strip(),
            'required_calculators': tuple(d.get('required_calculators') or ()),
        }
    return roster


def build_data_driven_skill_bundle(slug: str, pinned_version: str) -> dict[str, Any] | None:
    """Return Sage.app-compatible atomic_skill_bundle payload (5 keys; zero sagepackBundle/trust keys)."""
    rec = _load_default_pack_index().get(slug)
    if rec is None:
        return None
    m = rec['meta']
    ver = pinned_version.strip() if isinstance(pinned_version, str) and pinned_version.strip() else m['pinned_version']
    files = _read_pack_files_cached(str(SKILL_PACKS_DIR), slug)
    return {
        'slug': slug, 'asset_kind': 'skill', 'pinned_version': ver, 'name': m['name_zh'],
        'files': [{'path': path, 'content': content} for path, content in files],
    }
