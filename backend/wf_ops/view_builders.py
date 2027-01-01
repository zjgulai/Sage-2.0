"""Deliverable view guards, multi-sheet XLSX builder, and Markdown report builder."""
from __future__ import annotations

from decimal import Decimal, InvalidOperation
import re
from typing import Any

from .. import store_wf_tabular as tabular
from ..store_sdp01_bundle_deliverables import sanitize_seller_deliverable_text

ALLOWED_VIEW_BLOCKS = frozenset({'verdict_banner', 'kpi_strip', 'data_table', 'chart_spec', 'action_board', 'diff_panel', 'evidence_passport', 'file_downloads'})
ALLOWED_CHART_TYPES, _DECIMAL_KINDS = frozenset({'bar', 'waterfall', 'line', 'quadrant'}), frozenset({'currency_decimal', 'percent_decimal', 'ratio_decimal'})
_ARRAY_IDX_RE = re.compile(r'^(?:0|[1-9][0-9]*)$')
_GUARD3_XSS_RE = re.compile(r'(?:<\s*/?\s*(?:script|iframe|svg|img)\b|dangerouslySetInnerHTML|innerHTML|javascript:|(?:linear|radial|conic)-gradient\s*\(|[\u200b-\u200f\u202a-\u202e\u2066-\u2069\ufeff])', re.IGNORECASE)
_GUARD3_URL_RE, _WEB_RUN_BASE, _ST901_SLUG = re.compile(r'https?://', re.IGNORECASE), 'https://sagegogo.com/store/run/?workflow=', 'monthly-settlement-reconciliation'
_BANNER_REQ, _BANNER_OPT = ('verdict_pointer', 'headline_pointer'), ('status_tone_pointer', 'severity_pointer')
_PASSPORT_PTRS = ('sample_size_pointer', 'period_window_pointer', 'methodology_pointer', 'data_completeness_pointer', 'abstention_boundaries_pointer', 'content_digest_pointer')
_CONTAINER_SPECS: dict[str, tuple[str, tuple[str, ...], tuple[str, ...]]] = {
    'chart_spec': ('series_pointer', ('x_field_pointer', 'y_field_pointer'), ('kind_field_pointer',)),
    'action_board': ('actions_pointer', ('priority_field_pointer', 'summary_field_pointer', 'owner_role_field_pointer'), ('impact_field_pointer',)),
    'diff_panel': ('pairs_pointer', ('label_field_pointer', 'left_value_pointer', 'right_value_pointer', 'delta_value_pointer'), ()),
}
_ST901_KPI_COLS = (('交易日口径应入账', 'expected_txn_basis_total'), ('结算日口径应入账', 'expected_settle_basis_total'), ('汇兑时差', 'fx_timing_diff_total'),
                   ('财务账面实入账', 'actual_booked_total'), ('对账净差异', 'net_variance_total'), ('调账闭合尾差', 'reconciliation_closure_delta'),
                   ('分摊前毛利', 'gross_profit_total'), ('分摊公共费用', 'allocated_pool_expense_total'), ('分摊后经营利润', 'operating_profit_total'),
                   ('经营利润率(%)', 'operating_margin_pct'), ('保本ROAS', 'breakeven_roas'), ('瀑布闭合尾差', 'waterfall_closure_delta'))


def resolve_json_pointer(doc: Any, pointer: str) -> tuple[bool, Any]:
    if not isinstance(pointer, str) or (pointer and not pointer.startswith('/')):
        return False, None
    cur: Any = doc
    for raw_tok in (pointer[1:].split('/') if pointer else ()):
        tok = raw_tok.replace('~1', '/').replace('~0', '~')
        if isinstance(cur, dict) and tok in cur:
            cur = cur[tok]
        elif isinstance(cur, list) and _ARRAY_IDX_RE.fullmatch(tok) and int(tok) < len(cur):
            cur = cur[int(tok)]
        else:
            return False, None
    return True, cur


def _scan_guard3(node: Any, path: str, *, forbid_urls: bool, errors: list[str]) -> None:
    if isinstance(node, dict):
        for k, v in node.items():
            _scan_guard3(str(k), f'{path}/{k}', forbid_urls=forbid_urls, errors=errors)
            _scan_guard3(v, f'{path}/{k}', forbid_urls=forbid_urls, errors=errors)
    elif isinstance(node, list):
        for i, item in enumerate(node):
            _scan_guard3(item, f'{path}/{i}', forbid_urls=forbid_urls, errors=errors)
    elif isinstance(node, str):
        if _GUARD3_XSS_RE.search(node):
            errors.append(f'GUARD3_FORBIDDEN_TOKEN:{path or "/"}')
        if forbid_urls and _GUARD3_URL_RE.search(node):
            errors.append(f'GUARD3_EXTERNAL_URL_FORBIDDEN:{path or "/"}')


def _iter_root_ptrs(blk: dict[str, Any], bctx: str) -> list[tuple[str, Any, str]]:
    bt = blk.get('block_type')
    if bt == 'verdict_banner':
        return [(f'{bctx}.{k}', blk.get(k), '') for k in _BANNER_REQ + tuple(k for k in _BANNER_OPT if blk.get(k) is not None)]
    if bt == 'kpi_strip':
        return [(f'{bctx}.items[{j}].{k}', it.get(k), mode)
                for j, it in enumerate(blk.get('items') or ()) if isinstance(it, dict)
                for k, mode in (('value_pointer', 'decimal' if it.get('format_kind') in _DECIMAL_KINDS else ''),
                                ('currency_pointer', ''), ('delta_pointer', 'no_float'))
                if k == 'value_pointer' or it.get(k) is not None]
    if bt == 'chart_spec' and blk.get('currency_pointer') is not None:
        return [(f'{bctx}.currency_pointer', blk.get('currency_pointer'), '')]
    if bt == 'evidence_passport':
        return [(f'{bctx}.{k}', blk.get(k), '') for k in _PASSPORT_PTRS]
    if bt == 'file_downloads':
        return [(f'{bctx}.artifacts[{j}].filename_pointer', a.get('filename_pointer'), '') for j, a in enumerate(blk.get('artifacts') or ()) if isinstance(a, dict)]
    return []


def _rel_specs(blk: dict[str, Any]) -> tuple[str, list[tuple[str, Any, str]]] | None:
    bt = blk.get('block_type')
    if bt == 'data_table':
        return 'rows_pointer', [(f'columns[{j}].{c.get("col_key")}', c.get('cell_pointer'), 'decimal' if c.get('value_kind') in _DECIMAL_KINDS else '')
                                for j, c in enumerate(blk.get('columns') or ()) if isinstance(c, dict)]
    if bt in _CONTAINER_SPECS:
        arr_k, rel_req, rel_opt = _CONTAINER_SPECS[bt]
        mode_for = lambda k: 'decimal' if (bt == 'diff_panel' and k != 'label_field_pointer') else ('no_float' if k in ('y_field_pointer', 'impact_field_pointer') else '')
        return arr_k, [(k, blk.get(k), mode_for(k)) for k in rel_req + tuple(k for k in rel_opt if blk.get(k) is not None)]
    return None


def _check_rt_ptr(doc: Any, ptr: Any, ctx: str, errors: list[str], mode: str = '') -> tuple[bool, Any]:
    ok, val = resolve_json_pointer(doc, ptr) if isinstance(ptr, str) else (False, None)
    if not ok:
        errors.append(f'{ctx}:UNRESOLVED_POINTER:{ptr!r}')
    elif isinstance(val, float) and mode in ('decimal', 'no_float'):
        errors.append(f'{ctx}:FLOAT_PRECISION_FORBIDDEN')
    elif mode == 'decimal' and not isinstance(val, str):
        errors.append(f'{ctx}:EXPECTED_DECIMAL_STR')
    return ok, val


def _validate_view_and_data(vt: dict[str, Any], result_json: dict[str, Any]) -> list[str]:
    if not isinstance(vt, dict) or vt.get('schema_version') != 'sage.deliverable_view.v1':
        return ['INVALID_VIEW_SCHEMA_VERSION']
    blocks = vt.get('blocks')
    if not isinstance(blocks, list) or not blocks:
        return ['EMPTY_VIEW_BLOCKS']
    errors: list[str] = []
    notices = vt.get('constitutional_notices')
    checks = ((vt.get('action_ceiling') not in ('WR-L0', 'WR-L1'), 'GUARD4_ACTION_CEILING'), (vt.get('external_write_authorized') is not False, 'GUARD4_EXTERNAL_WRITE'),
              (vt.get('auto_create_matter_allowed') is not False, 'GUARD5_AUTO_CREATE_MATTER'), (not isinstance(notices, dict) or notices.get('matter_outcome_non_equivalence') is not True, 'GUARD5_NON_EQUIVALENCE'))
    errors.extend(code for cond, code in checks if cond)
    _scan_guard3(vt, '', forbid_urls=True, errors=errors)
    _scan_guard3(result_json, '', forbid_urls=False, errors=errors)
    has_passport = False
    for idx, blk in enumerate(blocks):
        bt = blk.get('block_type') if isinstance(blk, dict) else None
        if bt not in ALLOWED_VIEW_BLOCKS:
            errors.append(f'blocks[{idx}]:UNKNOWN_BLOCK_TYPE')
            continue
        if bt == 'chart_spec' and (blk.get('chart_type') not in ALLOWED_CHART_TYPES or blk.get('allow_gradients') is not False):
            errors.append(f'blocks[{idx}]:INVALID_CHART_SPEC')
        elif bt == 'action_board' and (blk.get('action_mode') != 'read_only_advisory' or blk.get('external_write_buttons_allowed') is not False):
            errors.append(f'blocks[{idx}]:GUARD4_ACTION_BOARD')
        elif bt == 'evidence_passport':
            has_passport = True
            if blk.get('dismissible') is not False:
                errors.append(f'blocks[{idx}]:EVIDENCE_PASSPORT_DISMISSIBLE')
    if not has_passport:
        errors.append('MISSING_EVIDENCE_PASSPORT')
    if errors:
        return errors
    fb = vt.get('indeterminate_fallback') if isinstance(vt.get('indeterminate_fallback'), dict) else {}
    ok_v, verdict = _check_rt_ptr(result_json, fb.get('when_verdict_pointer', '/verdict'), 'indeterminate_fallback.verdict', errors)
    if not ok_v:
        return errors
    if verdict == 'INDETERMINATE_MISSING_INPUT':
        ok_m, mf = _check_rt_ptr(result_json, fb.get('missing_fields_pointer', '/missing_fields'), 'indeterminate_fallback.missing_fields', errors)
        errors.extend(c for cond, c in ((ok_m and (not isinstance(mf, list) or not mf), 'INDETERMINATE_MISSING_FIELDS_EMPTY'), (result_json.get('deterministic_outputs') is not None, 'ABSTAIN_DETERMINISTIC_OUTPUTS_NOT_NULL')) if cond)
        [_check_rt_ptr(result_json, ptr, ctx, errors) for idx, blk in enumerate(blocks) if blk.get('block_type') in ('verdict_banner', 'evidence_passport') for ctx, ptr, _ in _iter_root_ptrs(blk, f'blocks[{idx}]')]
        return errors
    for idx, blk in enumerate(blocks):
        bctx = f'blocks[{idx}]({blk["block_type"]})'
        [_check_rt_ptr(result_json, ptr, ctx, errors, mode) for ctx, ptr, mode in _iter_root_ptrs(blk, bctx)]
        if rel := _rel_specs(blk):
            arr_k, rel_fields = rel
            ok, rows = _check_rt_ptr(result_json, blk.get(arr_k), f'{bctx}.{arr_k}', errors)
            [_check_rt_ptr(row, rptr, f'{bctx}[{r_i}].{fctx}', errors, mode) for r_i, row in enumerate(rows if ok and isinstance(rows, list) else ()) for fctx, rptr, mode in rel_fields]
    return errors


def build_ui_blocks(spec: dict[str, Any], result_json: dict[str, Any]) -> dict[str, Any]:
    vt = spec['view_template']
    if errs := _validate_view_and_data(vt, result_json):
        raise ValueError(f'WF_VIEW_GUARD_FAILED:{spec["slug"]}:{errs[0]}')
    return {**vt, 'data': result_json}


def _cast_cell(val: Any, kind: str) -> Any:
    if val is None or val == '':
        return ''
    if kind in _DECIMAL_KINDS:
        try:
            return val if isinstance(val, Decimal) else (Decimal(str(val).strip()) if not isinstance(val, (bool, float)) else str(val))
        except InvalidOperation:
            return str(val)
    if kind == 'integer' and not isinstance(val, (bool, float)):
        try:
            return int(val)
        except (ValueError, TypeError):
            return str(val)
    return val


def _dedup_sheet_name(raw_title: str, used: set[str], idx: int) -> str:
    base = (str(raw_title or f'Sheet{idx}').strip() or f'Sheet{idx}')[:31]
    for cand in (base, *(f'{base[:24]}_{n}' for n in range(2, 100))):
        if cand not in used and cand[:28] not in used:
            used.update((cand, cand[:28]))
            return cand
    return f'Sheet_{idx}'


def _build_st901_workbook(det: dict[str, Any]) -> bytes:
    k = det['kpis']
    sheets: list[tuple[str, list[str], list[list[Any]]]] = [
        ('对账汇总', ['指标', '数值'], [['基础币种', k['base_currency']], *([lbl, Decimal(k[key])] for lbl, key in _ST901_KPI_COLS)]),
        ('批次差异调账', ['批次号', '站点', '币种', '应入账', '实入账', '差异额', '调账额', '差异归因', '评级'], [
            [r['batch_id'], r['marketplace'], r['currency'], Decimal(r['expected_base']), Decimal(r['booked_base']),
             Decimal(r['variance_base']), Decimal(r['adjustment_base']), r['variance_type_zh'], r['materiality_grade_zh']] for r in det['batch_variances']]),
        ('SKU站点损益', ['商品编码', '站点', '净结算收入', '分摊前毛利', '分摊公共费用', '经营利润', '经营利润率(%)', '盈利状态'], [
            [r['sku_code'], r['marketplace'], Decimal(r['net_revenue_base']), Decimal(r['gross_profit_base']),
             Decimal(r['allocated_expense_base']), Decimal(r['operating_profit_base']), Decimal(r['operating_margin_pct']), r['health_tag_zh']] for r in det['sku_channel_pnl']]),
    ]
    if det['cost_pool_allocations']:
        sheets.append(('费用池分摊', ['费用池', '名称', '动因', '池总额', '分摊合计', '尾差吸收单元', '尾差调整', '残差'], [
            [p['pool_id'], p['pool_name_zh'], p['driver_name'], Decimal(p['pool_total_base']), Decimal(p['sum_cells_base']),
             p['penny_plug_cell_id'], Decimal(p['penny_plug_delta_base']), Decimal(p['post_plug_residual_base'])] for p in det['cost_pool_allocations']]))
    return tabular.build_xlsx_workbook(sheets)


def build_pack_workbook(spec: dict[str, Any], result_json: dict[str, Any]) -> bytes:
    det = result_json.get('deterministic_outputs')
    if det is None:
        return tabular.build_xlsx_workbook([('缺字段零扣费说明', ['项目', '说明'], [
            ['裁决', result_json['verdict']], ['说明', result_json['headline_zh']], ['缺失字段', ', '.join(result_json['missing_fields'])]])])
    if spec['slug'] == _ST901_SLUG:
        return _build_st901_workbook(det)
    blocks, used_names = spec['view_template']['blocks'], set()
    kpi_rows = [['基础币种', str(det['kpis']['base_currency'])]] if isinstance(det.get('kpis'), dict) and det['kpis'].get('base_currency') else []
    kpi_rows.extend([str(it.get('label_zh') or it.get('key') or ''), _cast_cell(val, str(it.get('format_kind') or ''))]
                    for b in blocks if b.get('block_type') == 'kpi_strip' for it in (b.get('items') or ())
                    for ok, val in (resolve_json_pointer(result_json, it.get('value_pointer', '')),) if ok)
    out_sheets = [(_dedup_sheet_name('核心指标汇总', used_names, 1), ['指标', '数值'], kpi_rows or [['裁决', result_json['verdict']]])]
    for idx, blk in enumerate((b for b in blocks if b.get('block_type') == 'data_table'), start=2):
        cols = blk.get('columns') or []
        ok, raw_rows = resolve_json_pointer(result_json, blk.get('rows_pointer', ''))
        rows = [[_cast_cell(resolve_json_pointer(r, str(c.get('cell_pointer') or ''))[1], str(c.get('value_kind') or '')) for c in cols]
                for r in (raw_rows if ok and isinstance(raw_rows, list) else ())]
        out_sheets.append((_dedup_sheet_name(str(blk.get('title_zh') or f'Table{idx}'), used_names, idx),
                           [str(c.get('header_zh') or c.get('col_key') or '') for c in cols], rows))
    return tabular.build_xlsx_workbook(out_sheets)


def build_pack_report_md(slug: str, name_zh: str, spec: dict[str, Any], result_json: dict[str, Any]) -> str:
    ev, det = result_json['evidence_passport'], result_json.get('deterministic_outputs')
    lines = [f'# {name_zh}', '', f'- 裁决结论：{result_json["verdict"]} · {result_json["headline_zh"]}', f'- 核算周期：{ev["period_window"]} · 样本概况：{ev["sample_size_summary"]}']
    if det is None:
        lines.extend(['- 计费保护：已触发零扣费拒答保护，本次 0 credit，预占额度全额释放。', f'- 缺失必填字段：{", ".join(result_json["missing_fields"])}'])
    elif slug == _ST901_SLUG:
        k = det['kpis']
        lines.extend(['', '## 核心对账与损益指标',
                      f'- 交易日/账面实入账：{k["expected_txn_basis_total"]} / {k["actual_booked_total"]} {k["base_currency"]}',
                      f'- 对账净差异额：{k["net_variance_total"]} {k["base_currency"]}（闭合尾差 {k["reconciliation_closure_delta"]}）',
                      f'- 分摊前毛利 / 经营利润：{k["gross_profit_total"]} / {k["operating_profit_total"]} {k["base_currency"]}',
                      f'- 经营利润率 / 保本 ROAS：{k["operating_margin_pct"]}% / {k["breakeven_roas"]}x'])
    else:
        lines.append('\n## 核心指标汇总')
        for blk in (b for b in spec['view_template']['blocks'] if b.get('block_type') == 'kpi_strip'):
            for it in (blk.get('items') or ()):
                ok, val = resolve_json_pointer(result_json, it.get('value_pointer', ''))
                if ok:
                    ok_c, cv = resolve_json_pointer(result_json, it['currency_pointer']) if it.get('currency_pointer') else (False, '')
                    lines.append(f'- {it.get("label_zh") or ""}：{val}{"%" if it.get("format_kind") == "percent_decimal" else (f" {cv}" if ok_c and cv else "")}')
    lines.extend(['', '## 证据护照与只读边界', f'- 核算方法：{ev["methodology_zh"]}', f'- 边界声明：{ev["abstention_boundaries_zh"]}',
                  f'- 输入快照校验：{ev["input_snapshot_sha256"]}', f'- 在线运行入口：{_WEB_RUN_BASE}{slug}', ''])
    return sanitize_seller_deliverable_text('\n'.join(lines))
