"""WF-8 treasury/audit & CS/governance deliverable view guardrails, multi-sheet XLSX builder, and bundle assembler."""
from __future__ import annotations

from typing import Any

from .. import store_wf_tabular as tabular
from . import view_builders as vb

WF8_TREASURY_CS_SLUGS: tuple[str, ...] = (
    'annual-budget-rolling-forecast',
    'fx-hedge-exposure-landed-cost',
    'group-kpi-variance-correction',
    'retail-internal-control-audit',
    'presale-advisory-routing-guard',
    'multilingual-complaint-sla-audit',
    'pr-media-sentiment-fact-audit',
    'retail-data-quality-lineage-gate',
)
_WF8_SLUG_SET = frozenset(WF8_TREASURY_CS_SLUGS)
_INDET_TOKEN = 'INDETERMINATE_MISSING_INPUT'


def _b(value: Any) -> bool:
    if isinstance(value, bool):
        return value
    return str(value or '').strip().lower() in ('true', '1', 'yes')


def validate_treasury_cs_view_guards(vt: dict[str, Any], result_json: dict[str, Any]) -> list[str]:
    """Enforce `sage.deliverable_view.v1`, closed 8-block set, and GUARD-1..5 checks."""
    errors = vb._validate_view_and_data(vt, result_json)
    if not isinstance(vt, dict) or not isinstance(vt.get('blocks'), list):
        return errors
    if vt.get('schema_version') != 'sage.deliverable_view.v1':
        errors.append('GUARD1_INVALID_VIEW_SCHEMA')
    slug = vt.get('workflow_slug')
    if slug is not None and str(slug) not in _WF8_SLUG_SET:
        errors.append(f'GUARD1_NON_WF8_SLUG:{slug}')
    notices = vt.get('constitutional_notices') if isinstance(vt.get('constitutional_notices'), dict) else {}
    if notices.get('deterministic_arithmetic_only') is not True:
        errors.append('GUARD1_DETERMINISTIC_NOTICE_REQUIRED')
    if notices.get('matter_outcome_non_equivalence') is not True:
        errors.append('GUARD5_NON_EQUIVALENCE')
    if not str(notices.get('non_equivalence_banner_zh') or '').strip():
        errors.append('GUARD5_BANNER_REQUIRED')
    if notices.get('indeterminate_verdict_token') != _INDET_TOKEN:
        errors.append('GUARD5_INDETERMINATE_TOKEN_MISMATCH')
    if vt.get('external_write_authorized') is not False:
        errors.append('GUARD4_EXTERNAL_WRITE')
    if vt.get('auto_create_matter_allowed') is not False:
        errors.append('GUARD5_AUTO_CREATE_MATTER')
    has_passport = False
    for idx, blk in enumerate(vt['blocks']):
        bt = blk.get('block_type') if isinstance(blk, dict) else None
        if bt not in vb.ALLOWED_VIEW_BLOCKS:
            errors.append(f'GUARD1_UNKNOWN_BLOCK:{idx}')
            continue
        if bt == 'evidence_passport':
            has_passport = True
            if blk.get('dismissible') is not False:
                errors.append(f'GUARD5_PASSPORT_DISMISSIBLE:{idx}')
        elif bt in ('chart_spec', 'diff_panel') and blk.get('provenance_kind') not in (None, 'deterministic_op'):
            errors.append(f'GUARD2_NON_DETERMINISTIC_PROVENANCE:{idx}')
    if not has_passport:
        errors.append('GUARD5_MISSING_EVIDENCE_PASSPORT')
    return list(dict.fromkeys(errors))


def build_treasury_cs_ui_blocks(spec: dict[str, Any], result_json: dict[str, Any]) -> dict[str, Any]:
    """Validate and bind runtime result JSON to a WF-8 deliverable view template."""
    vt = spec['view_template']
    if errs := validate_treasury_cs_view_guards(vt, result_json):
        raise ValueError(f'WF8_VIEW_GUARD_FAILED:{spec["slug"]}:{errs[0]}')
    return {**vt, 'data': result_json}


def _typed_cell(val: Any, kind: str) -> Any:
    if isinstance(val, bool) or kind == 'boolean':
        return '是' if _b(val) else '否'
    return vb._cast_cell(val, kind)


def _append_diff_and_action_rows(blocks: list[dict[str, Any]], result_json: dict[str, Any]) -> list[list[Any]]:
    rows: list[list[Any]] = []
    for blk in blocks:
        bt = blk.get('block_type')
        if bt == 'diff_panel':
            ok, pairs = vb.resolve_json_pointer(result_json, str(blk.get('pairs_pointer') or ''))
            for p in (pairs if ok and isinstance(pairs, list) else ()):
                lbl = vb.resolve_json_pointer(p, str(blk.get('label_field_pointer') or ''))[1]
                lv = vb.resolve_json_pointer(p, str(blk.get('left_value_pointer') or ''))[1]
                rv = vb.resolve_json_pointer(p, str(blk.get('right_value_pointer') or ''))[1]
                dv = vb.resolve_json_pointer(p, str(blk.get('delta_value_pointer') or ''))[1]
                rows.append(['差异对账', lbl, _typed_cell(lv, 'currency_decimal'), _typed_cell(rv, 'currency_decimal'), _typed_cell(dv, 'currency_decimal'), ''])
        elif bt == 'action_board':
            ok, acts = vb.resolve_json_pointer(result_json, str(blk.get('actions_pointer') or ''))
            for a in (acts if ok and isinstance(acts, list) else ()):
                prio = vb.resolve_json_pointer(a, str(blk.get('priority_field_pointer') or ''))[1]
                role = vb.resolve_json_pointer(a, str(blk.get('owner_role_field_pointer') or ''))[1]
                imp_ptr = blk.get('impact_field_pointer')
                imp = vb.resolve_json_pointer(a, str(imp_ptr))[1] if imp_ptr else ''
                summ = vb.resolve_json_pointer(a, str(blk.get('summary_field_pointer') or ''))[1]
                rows.append(['行动建议', prio, role, _typed_cell(imp, 'currency_decimal') if imp != '' else '', '', summ])
    return rows


def build_treasury_cs_workbook(spec: dict[str, Any], result_json: dict[str, Any]) -> bytes:
    """Build a multi-sheet `.xlsx` with KPIs, every data table, and diff/action reconciliation."""
    det = result_json.get('deterministic_outputs')
    if det is None:
        return tabular.build_xlsx_workbook([('缺字段零扣费说明', ['项目', '说明'], [
            ['裁决', result_json.get('verdict', _INDET_TOKEN)],
            ['说明', result_json.get('headline_zh', '')],
            ['缺失字段', ', '.join(result_json.get('missing_fields') or ())],
            ['计费保护', '零扣费释放额度（0 credit）'],
        ])])
    blocks, used_names = spec['view_template']['blocks'], set()
    kpi_rows: list[list[Any]] = []
    seen_ptrs: set[str] = set()
    kpis = det.get('kpis') if isinstance(det.get('kpis'), dict) else {}
    if kpis.get('base_currency'):
        kpi_rows.append(['基础币种', str(kpis['base_currency'])])
        seen_ptrs.add('/deterministic_outputs/kpis/base_currency')
    for blk in (b for b in blocks if b.get('block_type') == 'kpi_strip'):
        for it in (blk.get('items') or ()):
            ptr = str(it.get('value_pointer') or '')
            ok, val = vb.resolve_json_pointer(result_json, ptr)
            if ok:
                seen_ptrs.add(ptr)
                kpi_rows.append([str(it.get('label_zh') or it.get('key') or ''), _typed_cell(val, str(it.get('format_kind') or ''))])
    for key, val in kpis.items():
        ptr = f'/deterministic_outputs/kpis/{key}'
        if ptr not in seen_ptrs and not isinstance(val, (dict, list)):
            kind = 'integer' if isinstance(val, int) and not isinstance(val, bool) else ('currency_decimal' if isinstance(val, str) else 'text')
            kpi_rows.append([str(key), _typed_cell(val, kind)])
    sheets: list[tuple[str, list[str], list[list[Any]]]] = [
        (vb._dedup_sheet_name('核心指标汇总', used_names, 1), ['指标', '数值'], kpi_rows or [['裁决', str(result_json.get('verdict') or '')]])
    ]
    for idx, blk in enumerate((b for b in blocks if b.get('block_type') == 'data_table'), start=2):
        cols = blk.get('columns') or []
        ok, raw_rows = vb.resolve_json_pointer(result_json, str(blk.get('rows_pointer') or ''))
        rows = [[_typed_cell(vb.resolve_json_pointer(r, str(c.get('cell_pointer') or ''))[1], str(c.get('value_kind') or '')) for c in cols]
                for r in (raw_rows if ok and isinstance(raw_rows, list) else ())]
        sheets.append((vb._dedup_sheet_name(str(blk.get('title_zh') or f'Table{idx}'), used_names, idx),
                       [str(c.get('header_zh') or c.get('col_key') or '') for c in cols], rows))
    diff_rows = _append_diff_and_action_rows(blocks, result_json)
    sheets.append((vb._dedup_sheet_name('差异对账与行动建议', used_names, len(sheets) + 1),
                   ['类型', '项目 / 优先级', '左口径 / 责任岗', '右口径 / 预期影响', '差异额', '行动摘要'],
                   diff_rows or [['提示', '无待办差异', '', '', '', '全部闭合校验通过，无新增行动建议。']]))
    return tabular.build_xlsx_workbook(sheets)


def assemble_treasury_cs_deliverables(slug: str, name_zh: str, spec: dict[str, Any], result_json: dict[str, Any]) -> dict[str, Any]:
    """Assemble validated UI blocks, multi-sheet XLSX bytes, and sanitized Markdown report."""
    return {
        'ui_blocks': build_treasury_cs_ui_blocks(spec, result_json),
        'workbook_bytes': build_treasury_cs_workbook(spec, result_json),
        'report_md': vb.build_pack_report_md(slug, name_zh, spec, result_json),
    }


__all__ = [
    'WF8_TREASURY_CS_SLUGS',
    'validate_treasury_cs_view_guards',
    'build_treasury_cs_ui_blocks',
    'build_treasury_cs_workbook',
    'assemble_treasury_cs_deliverables',
]
