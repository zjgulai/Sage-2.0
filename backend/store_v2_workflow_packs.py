"""Data-driven read-only workflow pack loader (`backend/workflow_packs/<slug>/`)."""
from __future__ import annotations

from functools import lru_cache
import hashlib, json, os, re, stat  # noqa: E401
from pathlib import Path
from typing import Any
from jsonschema import Draft202012Validator

from .sdp01_supply_packs import _benchmarks
from .store_catalog import APPEAL
from .store_operating_scope import ISO_3166_ALPHA2_MARKETS as ISO_3166_ALPHA2
from .store_v2_serializers import D04_05_SELLER_SANITIZATION_RULES, scan_seller_payload_leaks, strip_internal_fields
from .store_v2_skill_packs import _BIZ_DOMAIN_INFO

WORKFLOW_PACKS_DIR = Path(__file__).resolve().parent / 'workflow_packs'
WORKFLOW_SLUG_RE = re.compile(r'^[a-z0-9][a-z0-9-]{1,39}$')
AGT_EXEC_SEAT_RE = re.compile(r'^AGT-0(0[1-9]|[1-4][0-9]|50)$')
LOCKED_CALCULATORS = frozenset({'gross_margin_breakeven_roas', 'first_leg_dimensional_freight', 'listing_compliance_threshold', 'tiered_1688_procurement_quote'})
ALLOWED_VIEW_BLOCKS = frozenset({'verdict_banner', 'kpi_strip', 'data_table', 'chart_spec', 'action_board', 'diff_panel', 'evidence_passport', 'file_downloads'})
SIBLING_FILES = ('workflow_ir.json', 'input.schema.json', 'output.schema.json', 'view_template.json')
REQUIRED_PACK_FILES = frozenset(('meta.json', *SIBLING_FILES))
_HEX64_RE = re.compile(r'^[0-9a-f]{64}$')
_NOT_DONE_ZH = '仅提供基于确定性核算与只读规则校验的结构化分析交付，不自动写入财务账本、ERP 或外部店铺系统。'
_NOT_DONE_EN = 'Provides deterministic read-only analytical deliverables only; never writes to external ledgers, ERP, or storefront systems.'


def _non_empty(val: Any) -> bool:
    return isinstance(val, str) and bool(val.strip())

def _is_str_list(val: Any, *, allow_empty: bool = False) -> bool:
    return isinstance(val, list) and (allow_empty or bool(val)) and all(_non_empty(v) for v in val)

def _is_regular_file(path: Path) -> bool:
    try:
        return stat.S_ISREG(os.lstat(path).st_mode)
    except OSError:
        return False

def _validate_markets(markets: Any) -> bool:
    return markets == '*' or (isinstance(markets, list) and bool(markets) and len(set(markets)) == len(markets)
                              and all(isinstance(c, str) and (c == '*' or c in ISO_3166_ALPHA2) for c in markets))


def _scan_d04_05_24(value: Any, path: str = '$') -> list[tuple[str, str]]:
    hits: list[tuple[str, str]] = []
    if isinstance(value, dict):
        for k, v in value.items():
            ks, kp = str(k), f'{path}.{k}'
            hits.extend((rid, kp) for rid, rx in D04_05_SELLER_SANITIZATION_RULES if rx.search(ks))
            hits.extend(_scan_d04_05_24(v, kp))
    elif isinstance(value, (list, tuple)):
        for i, item in enumerate(value):
            hits.extend(_scan_d04_05_24(item, f'{path}[{i}]'))
    elif isinstance(value, str):
        hits.extend((rid, path) for rid, rx in D04_05_SELLER_SANITIZATION_RULES if rx.search(value))
    return hits


def _validate_meta(dir_name: str, meta: Any) -> dict[str, Any]:
    if not isinstance(meta, dict):
        raise ValueError(f'WF_PACK_META_INVALID:{dir_name}')
    slug = meta.get('slug')
    if not isinstance(slug, str) or slug != dir_name or not WORKFLOW_SLUG_RE.fullmatch(slug):
        raise ValueError(f'WF_PACK_SLUG_INVALID:{dir_name}')
    d, t, hashes = meta.get('delivery'), meta.get('_internal_trace_meta'), meta.get('file_sha256')
    if not (isinstance(d, dict) and isinstance(t, dict) and isinstance(hashes, dict)):
        raise ValueError(f'WF_PACK_SECTIONS_INVALID:{slug}')
    seat_id, rev_seat, req_calcs = d.get('seat_id'), d.get('reviewer_seat_id'), d.get('required_calculators') or []
    checks = (
        (meta.get('schema_version') == 'workflow_pack.v1' and _non_empty(meta.get('pinned_version')) and _non_empty(meta.get('capability_standard_version')), 'VERSION_INVALID'),
        (meta.get('asset_kind') == 'workflow' and meta.get('engine_interface_version') == 'mcp-v1' and meta.get('sanbao_bucket') == '工作流', 'KIND_OR_IFACE_INVALID'),
        (meta.get('permission_tier') == 'read_only' and meta.get('automation_slot') is False, 'PERMISSION_INVALID'),
        (type(meta.get('unit_price_credits')) is int and meta['unit_price_credits'] > 0 and meta.get('price_placeholder') is False, 'PRICE_INVALID'),
        (meta.get('billing_mode') in ('per_run_credits', 'per_outcome_unit') and type(meta.get('biz_domain_id')) is int and meta['biz_domain_id'] in _BIZ_DOMAIN_INFO, 'BILLING_OR_DOMAIN_INVALID'),
        (_is_str_list(meta.get('channels')) and _validate_markets(meta.get('markets')), 'SCOPE_INVALID'),
        (all(_non_empty(meta.get(k)) for k in ('name_zh', 'name_en', 'summary_zh', 'summary_en', 'problem_family')), 'TEXT_EMPTY'),
        (d.get('delivery_mode') == 'remote_managed_run' and d.get('signature_alg') == 'none_remote_ref' and d.get('requires_host_restart') is False, 'DELIVERY_MODE_INVALID'),
        ('artifact_sha256' not in d, 'ARTIFACT_SHA256_FORBIDDEN'),
        (isinstance(seat_id, str) and bool(AGT_EXEC_SEAT_RE.fullmatch(seat_id)), 'SEAT_ID_INVALID'),
        (rev_seat is None or (isinstance(rev_seat, str) and bool(AGT_EXEC_SEAT_RE.fullmatch(rev_seat)) and rev_seat != seat_id), 'REVIEWER_SEAT_INVALID'),
        (_is_str_list(d.get('duty_slot_ids', []), allow_empty=True) and _non_empty(d.get('knowledge_evidence_tier')) and type(d.get('half_life_days')) is int and d['half_life_days'] > 0, 'KB_META_INVALID'),
        (isinstance(req_calcs, list) and all(isinstance(c, str) for c in req_calcs) and set(req_calcs) <= LOCKED_CALCULATORS, 'CALCULATORS_INVALID'),
        (isinstance(t.get('store_id'), str) and t['store_id'].startswith('ST-') and isinstance(t.get('ssl_id'), str) and t['ssl_id'].startswith('SSL-')
         and isinstance(t.get('wp_id'), str) and t['wp_id'].startswith('WP-ST-') and _is_str_list(t.get('soul_capability_ids')), 'TRACE_INVALID'),
        (set(hashes.keys()) == set(SIBLING_FILES) and all(isinstance(hashes[k], str) and _HEX64_RE.fullmatch(hashes[k]) for k in SIBLING_FILES), 'FILE_SHA256_INVALID'),
    )
    for ok, code in checks:
        if not ok:
            raise ValueError(f'WF_PACK_{code}:{slug}')
    return meta


def _to_registry_entry(meta: dict[str, Any]) -> dict[str, Any]:
    dom_zh, dom_en, dom_code = _BIZ_DOMAIN_INFO[meta['biz_domain_id']]
    d, t, raw_m = meta['delivery'], meta['_internal_trace_meta'], meta['markets']
    markets = '*' if raw_m == '*' else ([m for m in raw_m if m != '*'] or '*')
    return {
        'slug': meta['slug'], 'aliases': (), 'asset_kind': 'workflow', 'biz_domain_id': meta['biz_domain_id'],
        'domain_zh': dom_zh, 'domain_en': dom_en, 'problem_family': meta['problem_family'], 'interface_l4': 'web_and_mcp',
        'name_zh': meta['name_zh'], 'name_en': meta['name_en'], 'summary_zh': meta['summary_zh'], 'summary_en': meta['summary_en'],
        'l2_zh': str(t.get('source_l2_name') or meta['problem_family']).strip(), 'l2_en': f'{dom_en} Workflow',
        'l3_zh': meta['problem_family'], 'l3_en': meta['name_en'], 'l4_zh': meta['name_zh'], 'l4_en': meta['name_en'],
        'versions': {'capability_standard_version': meta['capability_standard_version'], 'solution_release_version': meta['pinned_version'], 'engine_interface_version': 'mcp-v1'},
        'channels': tuple(meta['channels']), 'markets': markets, 'required_connectors': (),
        'dependencies': {'all': [], 'one': [], 'optional': []}, 'static_supply_state': 'preparing',
        'permission_tier': 'read_only', 'automation_slot': False, 'unit_price_credits': meta['unit_price_credits'],
        'price_placeholder': False, 'billing_mode': 'per_outcome_unit', 'unit_label_zh': '每次', 'unit_label_en': 'per run',
        'builtin_sage_pack': False, 'fixture_ref': 'SYN0000101', 'benchmarks': _benchmarks('SYN0000101', 'WF-PACK'),
        'not_done_zh': _NOT_DONE_ZH, 'not_done_en': _NOT_DONE_EN,
        '_internal_trace_meta': {
            'store_id': t['store_id'], 'ssl_id': t['ssl_id'], 'wp_id': t['wp_id'], 'soul_capability_ids': list(t['soul_capability_ids']),
            'batch': str(t.get('batch') or '').strip(), 'store_ticket_code': t['store_id'], 'domain_code': dom_code,
            'store_slice_code': t['ssl_id'], 'capability_slice_code': t['ssl_id'], 'store_workpackage_code': t['wp_id'],
            'work_package_code': t['wp_id'], 'seat_id': d['seat_id'], 'reviewer_seat_id': d.get('reviewer_seat_id'),
            'duty_slot_ids': list(d.get('duty_slot_ids') or ()), 'kb_tier_code': d['knowledge_evidence_tier'],
            'half_life_days': d['half_life_days'], 'required_calculators': list(d.get('required_calculators') or ()),
            'permission_tier': 'read_only', 'automation_slot': False,
        },
    }


def _scan_dir(base_dir: Path) -> dict[str, dict[str, Any]]:
    if not base_dir.exists():
        return {}
    if base_dir.is_symlink() or not base_dir.is_dir():
        raise ValueError(f'WF_PACK_ROOT_INVALID:{base_dir.name}')
    index: dict[str, dict[str, Any]] = {}
    for pack_dir in sorted(base_dir.iterdir(), key=lambda p: p.name):
        if pack_dir.name.startswith('.'):
            continue
        st = os.lstat(pack_dir)
        if stat.S_ISLNK(st.st_mode) or not stat.S_ISDIR(st.st_mode):
            raise ValueError(f'WF_PACK_DIR_INVALID:{pack_dir.name}')
        names: set[str] = set()
        for child in pack_dir.iterdir():
            cst = os.lstat(child)
            if stat.S_ISLNK(cst.st_mode):
                raise ValueError(f'WF_PACK_SYMLINK_FORBIDDEN:{pack_dir.name}:{child.name}')
            if not stat.S_ISREG(cst.st_mode) or child.name not in REQUIRED_PACK_FILES:
                raise ValueError(f'WF_PACK_EXTRA_ENTRY_FORBIDDEN:{pack_dir.name}:{child.name}')
            names.add(child.name)
        if names != REQUIRED_PACK_FILES:
            raise ValueError(f'WF_PACK_MISSING_FILES:{pack_dir.name}:{sorted(REQUIRED_PACK_FILES - names)}')
        meta = _validate_meta(pack_dir.name, json.loads((pack_dir / 'meta.json').read_text(encoding='utf-8')))
        entry = _to_registry_entry(meta)
        stripped = strip_internal_fields(entry)
        if (leaks := _scan_d04_05_24(stripped) or scan_seller_payload_leaks(stripped)):
            raise ValueError(f'WF_PACK_D04_05_LEAK:{meta["slug"]}:{leaks[0][0]}')
        index[meta['slug']] = {'meta': meta, 'entry': entry}
    return index


@lru_cache(maxsize=1)
def _scan_workflow_pack_index() -> dict[str, dict[str, Any]]:
    return _scan_dir(WORKFLOW_PACKS_DIR)


def _verify_spec(base_dir: Path, slug: str, meta: dict[str, Any]) -> dict[str, Any]:
    pack_dir, docs = base_dir / slug, {}
    for fname in SIBLING_FILES:
        fp = pack_dir / fname
        if not _is_regular_file(fp):
            raise ValueError(f'WF_PACK_FILE_INVALID:{slug}:{fname}')
        raw = fp.read_bytes()
        if hashlib.sha256(raw).hexdigest() != meta['file_sha256'][fname]:
            raise ValueError(f'WF_PACK_SHA256_MISMATCH:{slug}:{fname}')
        docs[fname] = json.loads(raw.decode('utf-8'))
    wf_ir, in_s, out_s, vt = (docs[k] for k in SIBLING_FILES)
    if not isinstance(wf_ir, dict) or wf_ir.get('schema_version') != 'workflow_ir.v1' or wf_ir.get('slug') != slug:
        raise ValueError(f'WF_PACK_IR_INVALID:{slug}')
    Draft202012Validator.check_schema(in_s)
    Draft202012Validator.check_schema(out_s)
    if (not isinstance(vt, dict) or vt.get('schema_version') != 'sage.deliverable_view.v1' or vt.get('external_write_authorized') is not False
            or not isinstance(vt.get('blocks'), list) or not vt['blocks'] or any(not isinstance(b, dict) or b.get('block_type') not in ALLOWED_VIEW_BLOCKS for b in vt['blocks'])):
        raise ValueError(f'WF_PACK_VIEW_TEMPLATE_INVALID:{slug}')
    for fname, doc in (('input.schema.json', in_s), ('output.schema.json', out_s), ('view_template.json', vt)):
        if (hits := _scan_d04_05_24(doc)):
            raise ValueError(f'WF_PACK_D04_05_LEAK:{slug}:{fname}:{hits[0][0]}')
    return {'slug': slug, 'meta': meta, 'workflow_ir': wf_ir, 'input_schema': in_s, 'output_schema': out_s, 'view_template': vt}


@lru_cache(maxsize=64)
def _load_default_spec(slug: str) -> dict[str, Any] | None:
    rec = _scan_workflow_pack_index().get(slug)
    return None if rec is None else _verify_spec(WORKFLOW_PACKS_DIR, slug, rec['meta'])


def clear_workflow_packs_cache() -> None:
    for fn in (_scan_workflow_pack_index, _load_default_spec, get_workflow_wire_seat_map, get_workflow_pack_roster_internal):
        fn.cache_clear()


def load_workflow_pack_entries(packs_dir: Path | None = None) -> tuple[dict[str, Any], ...]:
    return tuple(rec['entry'] for rec in (_scan_workflow_pack_index() if packs_dir is None else _scan_dir(packs_dir)).values())

def get_workflow_pack_slugs() -> tuple[str, ...]:
    return tuple(_scan_workflow_pack_index().keys())

def is_workflow_pack_slug(slug: str) -> bool:
    return isinstance(slug, str) and slug in _scan_workflow_pack_index()

def get_workflow_pack_spec(slug: str, packs_dir: Path | None = None) -> dict[str, Any] | None:
    if not isinstance(slug, str) or not WORKFLOW_SLUG_RE.fullmatch(slug):
        return None
    if packs_dir is None:
        return _load_default_spec(slug)
    return None if (rec := _scan_dir(packs_dir).get(slug)) is None else _verify_spec(packs_dir, slug, rec['meta'])

def get_workflow_pack_input_schema(slug: str) -> dict[str, Any] | None:
    return None if (spec := get_workflow_pack_spec(slug)) is None else spec['input_schema']

def get_workflow_pack_price(slug: str) -> tuple[int, bool] | None:
    return None if (rec := _scan_workflow_pack_index().get(slug)) is None else (int(rec['meta']['unit_price_credits']), bool(rec['meta']['price_placeholder']))


def get_workflow_pack_describe(slug: str, lang: str = 'zh') -> dict[str, Any] | None:
    rec = _scan_workflow_pack_index().get(slug)
    if rec is None or (spec := get_workflow_pack_spec(slug)) is None:
        return None
    m, e, is_en = rec['meta'], rec['entry'], lang == 'en'
    inputs = [f'{k}: {v.get("description") or k}' for k, v in (spec['input_schema'].get('properties') or {}).items() if isinstance(v, dict)]
    deliv = ('Multi-sheet workbook (.xlsx), Markdown diagnostic report, structured JSON, and read-only view' if is_en
             else '四件套交付：零尾差核算底稿（.xlsx）、诊断报告（Markdown）、结构化结果 JSON 与只读交付视图')
    return {
        'scene': e['domain_en'] if is_en else e['domain_zh'], 'summary': m['summary_en'] if is_en else m['summary_zh'],
        'unit': 'One complete run' if is_en else '每次完整运行', 'price': f"{m['unit_price_credits']} credits / {'run' if is_en else '次'}",
        'counts_as': 'One verified analytical delivery with full required columns' if is_en else '一次字段齐套且通过确定性核算核验的完整交付',
        'not_charged': 'Missing required columns or empty valid rows trigger zero-credit abstention with full hold release.' if is_en else '上传表格缺必填列或有效数据行为空时触发零扣费拒答保护并全额释放预占额度。',
        'appeal': APPEAL[1 if is_en else 0], 'inputs': inputs, 'deliverable': deliv, 'deliverables': deliv, 'not_done': e['not_done_en'] if is_en else e['not_done_zh'],
    }


@lru_cache(maxsize=1)
def get_workflow_wire_seat_map() -> dict[str, str]:
    return {slug: rec['meta']['delivery']['seat_id'] for slug, rec in _scan_workflow_pack_index().items()}


@lru_cache(maxsize=1)
def get_workflow_pack_roster_internal() -> dict[str, dict[str, Any]]:
    return {slug: {
        'slug': slug, 'version': m['pinned_version'], 'asset_kind': 'workflow', 'sanbao_bucket': m['sanbao_bucket'],
        'engine_interface_version': m['engine_interface_version'], 'permission_tier': m['permission_tier'], 'automation_slot': m['automation_slot'],
        'unit_price_credits': m['unit_price_credits'], 'price_placeholder': m['price_placeholder'], 'billing_mode': m['billing_mode'],
        'name_zh': m['name_zh'], 'seat_id': m['delivery']['seat_id'], 'reviewer_seat_id': m['delivery'].get('reviewer_seat_id'),
        'duty_slot_ids': tuple(m['delivery'].get('duty_slot_ids') or ()), 'knowledge_evidence_tier': m['delivery']['knowledge_evidence_tier'],
        'half_life_days': m['delivery']['half_life_days'], 'required_calculators': tuple(m['delivery'].get('required_calculators') or ()),
        'store_id': m['_internal_trace_meta']['store_id'], 'ssl_id': m['_internal_trace_meta']['ssl_id'], 'wp_id': m['_internal_trace_meta']['wp_id'],
        'soul_capability_ids': tuple(m['_internal_trace_meta']['soul_capability_ids']), 'batch': str(m['_internal_trace_meta'].get('batch') or '').strip(),
    } for slug, rec in _scan_workflow_pack_index().items() for m in (rec['meta'],)}
