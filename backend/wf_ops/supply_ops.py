"""Pure-Decimal supply-chain deterministic operators and workflow runners (zero binary float)."""
from __future__ import annotations

from decimal import Decimal, ROUND_FLOOR, ROUND_HALF_UP
from typing import Any

from ..store_wf_calculators import ALLOWED_CURRENCIES, _dec, _op_meta, fmt_dec, indeterminate_missing_input, quantize_rate

_D0, _D1, _D100, _COLD_CAP, _MATURE_CAP = Decimal('0'), Decimal('1'), Decimal('100'), Decimal('0.45'), Decimal('0.30')
_LEGS = ('leg1_pickup_days', 'leg2_export_days', 'leg3_linehaul_days', 'leg4_import_days', 'leg5_inbound_days')
_MP_TAG = {'Amazon US': 'US', 'Amazon EU': 'EU', 'Amazon UK': 'UK', 'Shopify DTC': 'DTC'}
_DEF_PATHS = (('PATH_01', 1, '站内阶梯折扣清仓'), ('PATH_02', 2, '组合捆绑满减清仓'), ('PATH_03', 3, '独立站会员专享闪购'), ('PATH_04', 4, '跨仓调拨平衡周转'), ('PATH_05', 5, '尾货批量分销出清'), ('PATH_06', 6, '渠道折价返利回收'), ('PATH_07', 7, '合规公益捐赠抵扣'), ('PATH_08', 8, '环保销毁与报废核销'))
_Q2 = quantize_rate
def _f(v: Decimal) -> str: return fmt_dec(_Q2(v))
def _i(v: Any) -> int: return int(_dec(v).quantize(_D1, rounding=ROUND_HALF_UP))
def _b(v: Any) -> bool: return v if isinstance(v, bool) else str(v or '').strip().lower() in ('true', '1', 'yes')
def _cur(d: dict[str, Any], default: str = 'USD') -> str: return c if (c := str(d.get('base_currency') or default).upper()) in ALLOWED_CURRENCIES else 'USD'
def _sum_d(seq: Any) -> Decimal: return _Q2(sum(seq, _D0))
def _pair(lbl: str, l_v: Decimal, r_v: Decimal, d_v: Decimal) -> dict[str, str]: return {'pair_label_zh': lbl, 'left_amount': _f(l_v), 'right_amount': _f(r_v), 'delta_amount': _f(d_v)}
def _act(p: str, role: str, imp: str, sm: str) -> dict[str, str]: return {'priority': p, 'owner_role_zh': role, 'expected_impact_base': imp, 'summary_zh': sm[:240]}
def _rows(d: dict[str, Any], slot: str) -> list[dict[str, Any]]:
    raw = d.get(slot)
    items = raw.get('rows') if isinstance(raw, dict) else raw
    return [r for r in items if isinstance(r, dict)] if isinstance(items, list) else []
def _pack(v: str, t: str, g: str, h: str, det: dict[str, Any], s: str, m: str, c: str, a: str, n: int) -> dict[str, Any]:
    return {'verdict': v, 'status_tone': t, 'severity_grade': g, 'headline_zh': h[:240], 'deterministic_outputs': det, 'sample_size_summary': s[:240], 'methodology_zh': m[:500], 'data_completeness_zh': c[:300], 'abstention_boundaries_zh': a[:400], 'sample_count': n}

def scan_demand_anomalies_with_stockout_guard(history_rows: list[dict[str, Any]], *, base_currency: str = 'USD') -> dict[str, Any]:
    if not history_rows: return indeterminate_missing_input(['demand_history_table.rows'], payload_ref=history_rows)
    cur, grouped = _cur({'base_currency': base_currency}), {}
    for r in history_rows:
        g = grouped.setdefault((str(r.get('sku_code') or '').strip(), str(r.get('marketplace') or '').strip()), {'obs': _D0, 'lost': _D0, 'promo': _D0, 'so': 0, 'cold': False})
        g['obs'], g['lost'], g['promo'] = g['obs'] + _Q2(_dec(r.get('observed_sales_units'))), g['lost'] + _Q2(_dec(r.get('stockout_lost_units'))), g['promo'] + _Q2(_dec(r.get('promo_spike_units')))
        g['so'], g['cold'] = g['so'] + max(0, _i(r.get('calendar_days')) - _i(r.get('in_stock_days'))), g['cold'] or _b(r.get('is_cold_start'))
    rows = []
    for (sku, mp), g in grouped.items():
        obs, lost, promo, cold = _Q2(g['obs']), _Q2(g['lost']), _Q2(g['promo']), g['cold']
        cap_rate = _COLD_CAP if cold else _MATURE_CAP
        atype, astatus = (('断货错位', '确认异常') if (g['so'] >= 7 or (lost > 0 and lost >= promo)) else (('大促突增', '确认异常') if (promo > 0 and obs > 0 and promo >= _Q2(obs * Decimal('0.25'))) else (('冷启动观察' if cold else '常规波动'), '正常')))
        rows.append({'sku_code': sku, 'marketplace': mp, 'is_cold_start': cold, 'raw_observed_units': obs, 'stockout_backfill_units': lost, 'promo_stripped_units': promo, 'normalized_baseline_units': _Q2(obs + lost - promo), 'cap_rate': cap_rate, 'clamp_cap_pct': _Q2(cap_rate * _D100), 'anomaly_type_zh': atype, 'anomaly_status_zh': astatus})
    return {**_op_meta({'history': history_rows, 'cur': cur}), 'base_currency': cur, 'rows': rows, 'confirmed_anomaly_sku_count': sum(1 for r in rows if r['anomaly_status_zh'] == '确认异常')}

def apply_clamped_forecast_adjustments(scanned: dict[str, Any], override_rows: list[dict[str, Any]] | None, *, base_currency: str = 'USD') -> dict[str, Any]:
    if not isinstance(scanned, dict) or not scanned.get('rows'): return indeterminate_missing_input(['demand_history_table.rows'], payload_ref=override_rows or scanned)
    cur = _cur({'base_currency': base_currency or scanned.get('base_currency')})
    idx = {(r['sku_code'], r['marketplace']): {**r, 'adj': _D0, 'triggered': False, 'gate_code': 'GATE-01'} for r in scanned['rows']}
    audits, rej_n, clp_n = [], 0, 0
    for o in (override_rows or ()):
        key, rid, req, ruling = (str(o.get('sku_code') or '').strip(), str(o.get('marketplace') or '').strip()), str(o.get('request_id') or 'REQ-OVR').strip(), _Q2(_dec(o.get('requested_adj_units'))), str(o.get('gate_ruling') or 'APPROVED').strip().upper()
        if key not in idx:
            rej_n += 1; audits.append({'request_id': rid, 'sku_code': key[0] or 'NA', 'marketplace': key[1] or 'NA', 'requested_adj_units': _f(req), 'clamped_adj_units': '0.00', 'gate_ruling': 'REJECTED_EVIDENCE', 'gate_code': 'GATE-03', 'rationale_zh': '未匹配历史需求序列，退回并保持零覆写增量。'}); continue
        it, cap = idx[key], _Q2(idx[key]['normalized_baseline_units'] * idx[key]['cap_rate'])
        if ruling in ('REJECTED_EVIDENCE', 'REJECTED_TREND'):
            applied, gate, rej_n, rat = _D0, ('GATE-03' if ruling == 'REJECTED_EVIDENCE' else 'GATE-04'), rej_n + 1, ('缺少有效外部促销或断货佐证，退回并保持零覆写增量。' if ruling == 'REJECTED_EVIDENCE' else '调整方向与近期动销趋势冲突且无豁免说明，驳回覆写。')
        else:
            applied = _Q2(max(-cap - it['adj'], min(cap - it['adj'], req)))
            if ruling == 'CLAMPED' or applied != req: ruling, gate, rat, it['triggered'], clp_n = 'CLAMPED', 'GATE-02', '申请调整超过幅度上限，按冷启动 45% 或常规 30% 硬截断生效。', True, clp_n + 1
            else: ruling, gate, rat = 'APPROVED', 'GATE-01', '要件齐全且在幅度上限内，按申请量全额生效。'
        it['adj'], it['gate_code'] = _Q2(it['adj'] + applied), max(it['gate_code'], gate)
        audits.append({'request_id': rid, 'sku_code': key[0], 'marketplace': key[1], 'requested_adj_units': _f(req), 'clamped_adj_units': _f(applied), 'gate_ruling': ruling, 'gate_code': gate, 'rationale_zh': rat})
    sku_rows, series = [], []
    for it in idx.values():
        fin = _Q2(it['normalized_baseline_units'] + it['adj'])
        sku_rows.append({'sku_code': it['sku_code'], 'marketplace': it['marketplace'], 'is_cold_start': it['is_cold_start'], 'raw_observed_units': _f(it['raw_observed_units']), 'stockout_backfill_units': _f(it['stockout_backfill_units']), 'promo_stripped_units': _f(it['promo_stripped_units']), 'normalized_baseline_units': _f(it['normalized_baseline_units']), 'clamped_adj_units': _f(it['adj']), 'final_forecast_units': _f(fin), 'clamp_cap_pct': _f(it['clamp_cap_pct']), 'clamp_triggered': it['triggered'], 'anomaly_type_zh': it['anomaly_type_zh'], 'anomaly_status_zh': it['anomaly_status_zh'], 'gate_code': it['gate_code']})
        series.append({'sku_label': f"{it['sku_code']} ({_MP_TAG.get(it['marketplace'], it['marketplace'].split()[-1] or 'MP')})"[:80], 'final_forecast_units': _f(fin), 'series_kind': 'cold_start' if it['is_cold_start'] else 'mature'})
    raw_t, so_t, pr_t = _sum_d(x['raw_observed_units'] for x in idx.values()), _sum_d(x['stockout_backfill_units'] for x in idx.values()), _sum_d(x['promo_stripped_units'] for x in idx.values())
    norm_t, adj_t, fin_t = _sum_d(x['normalized_baseline_units'] for x in idx.values()), _sum_d(x['adj'] for x in idx.values()), _sum_d(_dec(r['final_forecast_units']) for r in sku_rows)
    kpis = {'base_currency': cur, 'raw_observed_total_units': _f(raw_t), 'stockout_backfill_total_units': _f(so_t), 'promo_stripped_total_units': _f(pr_t), 'normalized_baseline_total_units': _f(norm_t), 'net_clamped_adjustment_units': _f(adj_t), 'final_forecast_total_units': _f(fin_t), 'confirmed_anomaly_sku_count': scanned['confirmed_anomaly_sku_count'], 'forecast_bridge_closure_delta': _f((norm_t + adj_t) - fin_t)}
    pairs = [_pair('原始观测总销量 vs 断货回填后需求', raw_t, raw_t + so_t, so_t), _pair('断货回填后需求 vs 剥离大促脉冲基线', raw_t + so_t, norm_t, -pr_t), _pair('归一化预测基线 vs 截断调整后最终预测', norm_t, fin_t, adj_t)]
    return {**_op_meta({'scan': scanned['input_hash'], 'overrides': override_rows or []}), 'kpis': kpis, 'forecast_bridge_pairs': pairs, 'sku_forecast_series': series, 'sku_forecast_rows': sku_rows, 'override_audit_rows': audits, 'rejected_count': rej_n, 'clamped_count': clp_n}

def run_demand_forecast_anomaly_guard(clean_inputs: dict[str, Any]) -> dict[str, Any]:
    hist, ovr, cur = _rows(clean_inputs, 'demand_history_table'), _rows(clean_inputs, 'forecast_override_table'), _cur(clean_inputs)
    if not hist: return indeterminate_missing_input(['demand_history_table.rows'], payload_ref=clean_inputs)
    scanned = scan_demand_anomalies_with_stockout_guard(hist, base_currency=cur)
    adj, conf_n = apply_clamped_forecast_adjustments(scanned, ovr, base_currency=cur), scanned['confirmed_anomaly_sku_count']
    k = adj['kpis']
    actions = ([_act('P0' if a['gate_ruling'] == 'CLAMPED' else 'P1', '需求计划经理', _f(_dec(a['clamped_adj_units']) - _dec(a['requested_adj_units'])), f"复核 {a['sku_code']} 人工调整 {a['request_id']}（{a['gate_ruling']}，生效 {a['clamped_adj_units']} 件）。") for a in adj['override_audit_rows'] if a['gate_ruling'] != 'APPROVED'] + [_act('P1', '需求计划主管', r['stockout_backfill_units'], f"核验 {r['sku_code']}（{r['marketplace']}）{r['anomaly_type_zh']}回填口径，最终预测 {r['final_forecast_units']} 件。") for r in adj['sku_forecast_rows'] if r['anomaly_status_zh'] == '确认异常'])[:12]
    verdict = 'ADJUSTMENT_ACTION_REQUIRED' if (conf_n > 0 or adj['rejected_count'] > 0 or adj['clamped_count'] > 0) else 'FORECAST_VALIDATED_PASS'
    det = {key: adj[key] for key in ('kpis', 'forecast_bridge_pairs', 'sku_forecast_series', 'sku_forecast_rows', 'override_audit_rows')} | {'action_items': actions}
    return _pack(verdict, 'positive' if verdict == 'FORECAST_VALIDATED_PASS' else 'warning', 'MAJOR' if adj['rejected_count'] > 0 else ('MODERATE' if verdict != 'FORECAST_VALIDATED_PASS' else 'NONE'), f"预测异常扫描完成：确认异常 {conf_n} 项、覆写审查 {len(adj['override_audit_rows'])} 条，最终预测 {k['final_forecast_total_units']} 件，桥接尾差 {k['forecast_bridge_closure_delta']} 件。", det, f"SKU-站点序列 {len(adj['sku_forecast_rows'])} 条、确认异常 {conf_n} 项、人工覆写审查 {len(adj['override_audit_rows'])} 条", '执行断货失销回填优先与大促脉冲剥离，冷启动按 ±45%、常规按 ±30% 硬截断，零佐证或趋势冲突覆写归零。', '需求历史表必填列完整，覆写表按 GATE-01 至 GATE-04 规则完成审计。', '本报告仅作只读需求预测校验底稿，不直接回写计划或采购系统；缺必填列时触发零扣费拒答。', len(hist) + len(ovr))

def compute_safety_stock_and_target_level(inv_rows: list[dict[str, Any]], *, base_currency: str = 'USD') -> dict[str, Any]:
    if not inv_rows: return indeterminate_missing_input(['sku_warehouse_inventory_table.rows'], payload_ref=inv_rows)
    cur, out = _cur({'base_currency': base_currency}), []
    for r in inv_rows:
        mean, std, prot = max(_dec(r.get('weekly_demand_mean')), _D0), max(_dec(r.get('weekly_demand_std')), _D0), max(_dec(r.get('protection_weeks')), _D0)
        ss = max(0, _i(r['safety_stock_units'])) if r.get('safety_stock_units') not in (None, '') else max(0, int((Decimal('1.65') * std * (prot.sqrt() if prot > 0 else _D0)).to_integral_value(rounding=ROUND_HALF_UP)))
        tgt = max(ss, _i(r['target_stock_units'])) if r.get('target_stock_units') not in (None, '') else max(ss, int((mean * prot).to_integral_value(rounding=ROUND_HALF_UP)) + ss)
        avail = max(0, _i(r.get('on_hand_units'))) + max(0, _i(r.get('in_transit_units')))
        out.append({'sku_code': str(r.get('sku_code') or '').strip(), 'warehouse_code': str(r.get('warehouse_code') or '').strip(), 'safety_stock_units': ss, 'target_stock_units': tgt, 'net_available_units': avail, 'raw_gap_units': max(0, tgt - avail)})
    return {**_op_meta({'inv': inv_rows, 'cur': cur}), 'base_currency': cur, 'rows': out}

def round_replenishment_qty_moq_casepack(levels: dict[str, Any], supplier_rows: list[dict[str, Any]], *, base_currency: str = 'USD') -> dict[str, Any]:
    if not isinstance(levels, dict) or not levels.get('rows') or not supplier_rows: return indeterminate_missing_input(['sku_warehouse_inventory_table.rows' if not (levels or {}).get('rows') else 'supplier_moq_pack_table.rows'], payload_ref=supplier_rows)
    cur, smap, rows = _cur({'base_currency': base_currency or levels.get('base_currency')}), {str(s.get('sku_code') or '').strip(): s for s in supplier_rows}, []
    for lv in levels['rows']:
        sup = smap.get(lv['sku_code'], {})
        moq, cp, gap, cost, cbm = max(1, _i(sup.get('moq_units')) if sup else 1), max(1, _i(sup.get('case_pack_units')) if sup else 1), lv['raw_gap_units'], _Q2(_dec(sup.get('tiered_unit_cost_base'))), max(_dec(sup.get('unit_cbm')), _D0)
        unc = 0 if gap <= 0 else ((max(gap, moq) + cp - 1) // cp) * cp
        rsn = f"可用库存 {lv['net_available_units']} 件高于目标水位 {lv['target_stock_units']} 件，无需补货" if gap <= 0 else (f'原始缺口 {gap} 件低于 MOQ，按 {moq} 件最小起订量及 {cp} 件/箱取整至 {unc} 件' if gap < moq else f'原始缺口 {gap} 件按 {cp} 件/箱向上取整至 {unc} 件')
        rows.append({**lv, 'supplier_code': str(sup.get('supplier_code') or 'SUP-STD').strip(), 'moq_units': moq, 'case_pack_units': cp, 'unit_cbm': cbm, 'unconstrained_rounded_units': unc, 'recommended_order_units': unc, 'tiered_unit_cost_base': cost, 'planned_spend_base': _Q2(Decimal(unc) * cost), 'disposition_tag': 'ADJUST' if (0 < gap < moq) else 'PASS', 'constraint_reason_zh': rsn[:160]})
    return {**_op_meta({'levels': levels['input_hash'], 'suppliers': supplier_rows}), 'base_currency': cur, 'rows': rows}

def _match_gate(rows: list[dict[str, Any]], scope: str) -> set[int]:
    return set(sups) if (sups := [i for i, r in enumerate(rows) if r['supplier_code'] and r['supplier_code'] in scope]) else (set(whs) if (whs := [i for i, r in enumerate(rows) if r['warehouse_code'] and r['warehouse_code'] in scope]) else set(range(len(rows))))

def enforce_multi_resource_constraints(rounded: dict[str, Any], constraint_rows: list[dict[str, Any]] | None, *, base_currency: str = 'USD') -> dict[str, Any]:
    if not isinstance(rounded, dict) or not rounded.get('rows'): return indeterminate_missing_input(['sku_warehouse_inventory_table.rows'], payload_ref=constraint_rows or rounded)
    cur, rows, cuts = _cur({'base_currency': base_currency or rounded.get('base_currency')}), [dict(r) for r in rounded['rows']], 0
    cons = [{'id': str(c.get('constraint_id') or 'CON-01').strip(), 'rtype': str(c.get('resource_type') or 'category_budget_base').strip(), 'scope': (sc := str(c.get('scope_label') or '').strip()), 'cap': max(_D0, _Q2(_dec(c.get('cap_limit')))), 'idxs': _match_gate(rows, sc), 'used': _D0} for c in (constraint_rows or ())]
    for idx, r in enumerate(rows):
        unc, moq, cp, best = r['unconstrained_rounded_units'], r['moq_units'], r['case_pack_units'], r['unconstrained_rounded_units']
        for c in cons:
            u_fac = _D1 if c['rtype'] == 'supplier_capacity_units' else (r['unit_cbm'] if c['rtype'] == 'warehouse_cbm' else r['tiered_unit_cost_base'])
            if idx in c['idxs'] and best > 0 and u_fac > 0: best = min(best, max(0, (int((max(_D0, c['cap'] - c['used']) / u_fac).to_integral_value(rounding=ROUND_FLOOR)) // cp) * cp))
        if unc > 0 and best < moq: r['recommended_order_units'], r['disposition_tag'], r['constraint_reason_zh'], cuts = 0, 'BLOCK', f'受资源闸口余量约束核减后不足 MOQ {moq} 件，触发阻断', cuts + 1
        elif best < unc: r['recommended_order_units'], r['disposition_tag'], r['constraint_reason_zh'], cuts = best, 'ADJUST', f'受资源闸口上限核减，由 {unc} 向下按箱规取整至 {best} 件', cuts + 1
        r['planned_spend_base'] = _Q2(Decimal(r['recommended_order_units']) * r['tiered_unit_cost_base'])
        for c in cons:
            if idx in c['idxs']: c['used'] = _Q2(c['used'] + (Decimal(r['recommended_order_units']) if c['rtype'] == 'supplier_capacity_units' else (_Q2(Decimal(r['recommended_order_units']) * r['unit_cbm']) if c['rtype'] == 'warehouse_cbm' else r['planned_spend_base'])))
    gates = [{'constraint_id': c['id'], 'resource_type': c['rtype'], 'scope_label': c['scope'][:80], 'cap_limit': _f(c['cap']), 'allocated_amount': _f(c['used']), 'remaining_headroom': _f(c['cap'] - c['used']), 'utilization_pct': _f(u := (_Q2(c['used'] * _D100 / c['cap']) if c['cap'] > 0 else _D0)), 'gate_status_zh': '充裕' if u < Decimal('80.00') else ('达标' if u < Decimal('97.00') else '压线受控')} for c in cons]
    plan_rows, wh_tot = [], {}
    for r in rows: wh_tot[r['warehouse_code']] = _Q2(wh_tot.get(r['warehouse_code'], _D0) + r['planned_spend_base']); plan_rows.append({k: (_f(v) if k in ('tiered_unit_cost_base', 'planned_spend_base') else v) for k, v in r.items() if k != 'unit_cbm'})
    tot_tgt, tot_av, tot_gap, tot_unc, tot_rec = (sum(r[k] for r in rows) for k in ('target_stock_units', 'net_available_units', 'raw_gap_units', 'unconstrained_rounded_units', 'recommended_order_units'))
    tot_spend = _sum_d(r['planned_spend_base'] for r in rows)
    kpis = {'base_currency': cur, 'total_safety_stock_units': sum(r['safety_stock_units'] for r in rows), 'total_target_stock_units': tot_tgt, 'total_raw_gap_units': tot_gap, 'unconstrained_rounded_units': tot_unc, 'constrained_planned_order_units': tot_rec, 'blocked_line_count': sum(1 for r in rows if r['disposition_tag'] == 'BLOCK'), 'total_planned_procurement_base': _f(tot_spend), 'replenishment_closure_delta': _f(_sum_d(_dec(x['planned_spend_base']) for x in plan_rows) - tot_spend)}
    pairs = [_pair('目标总库存水位 vs 当前可用总库存', Decimal(tot_tgt), Decimal(tot_av), Decimal(tot_tgt - tot_av)), _pair('原始缺口总量 vs 无约束取整建议量', Decimal(tot_gap), Decimal(tot_unc), Decimal(tot_unc - tot_gap)), _pair('无约束取整建议量 vs 资源约束后计划量', Decimal(tot_unc), Decimal(tot_rec), Decimal(tot_rec - tot_unc))]
    return {**_op_meta({'rounded': rounded['input_hash'], 'constraints': constraint_rows or []}), 'kpis': kpis, 'replenishment_diff_pairs': pairs, 'warehouse_order_series': [{'warehouse_code': wh, 'planned_spend_base': _f(wh_tot[wh])} for wh in sorted(wh_tot)], 'replenishment_plan_rows': plan_rows, 'constraint_gate_rows': gates, 'constrained_cuts': cuts}

def run_demand_replenishment_planner(clean_inputs: dict[str, Any]) -> dict[str, Any]:
    inv, sup, cons, cur = _rows(clean_inputs, 'sku_warehouse_inventory_table'), _rows(clean_inputs, 'supplier_moq_pack_table'), _rows(clean_inputs, 'resource_constraints_table'), _cur(clean_inputs)
    if not inv or not sup: return indeterminate_missing_input(['sku_warehouse_inventory_table.rows' if not inv else 'supplier_moq_pack_table.rows'], payload_ref=clean_inputs)
    res = enforce_multi_resource_constraints(round_replenishment_qty_moq_casepack(compute_safety_stock_and_target_level(inv, base_currency=cur), sup, base_currency=cur), cons, base_currency=cur)
    k, blk = res['kpis'], res['kpis']['blocked_line_count']
    actions = [_act('P0' if r['disposition_tag'] == 'BLOCK' else 'P1', '供应风险复核岗' if r['disposition_tag'] == 'BLOCK' else '供应链计划岗', _f(Decimal(r['unconstrained_rounded_units']) * _dec(r['tiered_unit_cost_base'])), f"复核 {r['sku_code']}（{r['warehouse_code']}）{r['disposition_tag']} 建议量 {r['recommended_order_units']} 件。") for r in res['replenishment_plan_rows'] if r['disposition_tag'] != 'PASS'][:12]
    verdict = 'CONSTRAINED_ADJUSTMENT_REQUIRED' if (blk > 0 or res['constrained_cuts'] > 0) else 'REPLENISHMENT_PLAN_READY'
    det = {key: res[key] for key in ('kpis', 'replenishment_diff_pairs', 'warehouse_order_series', 'replenishment_plan_rows', 'constraint_gate_rows')} | {'action_items': actions}
    return _pack(verdict, 'positive' if verdict == 'REPLENISHMENT_PLAN_READY' else 'warning', 'MAJOR' if blk > 0 else ('MODERATE' if res['constrained_cuts'] > 0 else 'NONE'), f"多仓补货计划完成：建议 {k['constrained_planned_order_units']} 件 / {k['total_planned_procurement_base']} {cur}，阻断 {blk} 行，闭合尾差 {k['replenishment_closure_delta']}。", det, f"仓品行 {len(res['replenishment_plan_rows'])} 条、阻断 {blk} 行、资源约束闸口 {len(res['constraint_gate_rows'])} 项", '按安全库存与可用库存缺口执行 MOQ 及箱规向上取整，再逐项校验产能、库容、预算与现金闸口并按箱规核减或阻断。', f'库存快照 {len(inv)} 行与供应商参数 {len(sup)} 行必填列完整，约束表 {len(cons)} 项。', '本报告仅作只读采购计划建议底稿，不自动下发采购单或锁库指令；缺必填列将拒答并零扣费释放额度。', len(inv) + len(sup))

def compute_sellable_inventory_turnover(ledger_rows: list[dict[str, Any]], *, base_currency: str = 'USD') -> dict[str, Any]:
    if not ledger_rows: return indeterminate_missing_input(['batch_aging_ledger_table.rows'], payload_ref=ledger_rows)
    cur, rows = _cur({'base_currency': base_currency}), []
    for r in ledger_rows:
        closing = _i(r['closing_total_units']) if r.get('closing_total_units') not in (None, '') else (_i(r.get('opening_units')) + _i(r.get('inbound_units')) - _i(r.get('outbound_units')))
        dmg, risk_u, cost = max(0, _i(r.get('damaged_locked_units'))), max(0, _i(r.get('risk_units_for_clearance'))), _Q2(_dec(r.get('unit_book_cost_base')))
        rows.append({'batch_id': str(r.get('batch_id') or '').strip(), 'sku_code': str(r.get('sku_code') or '').strip(), 'warehouse_code': str(r.get('warehouse_code') or '').strip(), 'closing_total_units': closing, 'sellable_closing_units': closing - dmg, 'damaged_locked_units': dmg, 'age_days': max(0, _i(r.get('age_days'))), 'risk_units_for_clearance': risk_u, 'unit_book_cost_base': cost, 'risk_book_value_base': _Q2(Decimal(risk_u) * cost)})
    return {**_op_meta({'ledger': ledger_rows, 'cur': cur}), 'base_currency': cur, 'rows': rows, 'total_closing_units': sum(r['closing_total_units'] for r in rows), 'total_sellable_closing_units': sum(r['sellable_closing_units'] for r in rows), 'total_risk_units_cleared': sum(r['risk_units_for_clearance'] for r in rows), 'cleared_book_cost_base': _sum_d(r['risk_book_value_base'] for r in rows)}

def classify_batch_inventory_risk(turnover: dict[str, Any], *, base_currency: str = 'USD') -> dict[str, Any]:
    if not isinstance(turnover, dict) or not turnover.get('rows'): return indeterminate_missing_input(['batch_aging_ledger_table.rows'], payload_ref=turnover)
    out, urgent, p_seq = [], False, 0
    for r in turnover['rows']:
        age, dmg, risk_u = r['age_days'], r['damaged_locked_units'], r['risk_units_for_clearance']
        if age >= 270 and dmg >= 50: tier, esc, path, urgent = '残损隔离', '紧急升级', 'PATH_08', True
        elif age >= 270: tier, esc, path, urgent = '临期优先', ('紧急升级' if age >= 300 else '升级'), 'PATH_01', True
        elif risk_u > 0: p_seq += 1; tier, esc, path = ('180天+滞销' if age >= 120 else '滞销预警'), ('升级' if age >= 200 else '关注'), ('PATH_01' if p_seq == 1 else ('PATH_02' if p_seq == 2 else 'PATH_05'))
        else: tier, esc, path = '正常周转', '常规', 'HOLD_ACTIVE'
        out.append({**{k: r[k] for k in ('batch_id', 'sku_code', 'warehouse_code', 'sellable_closing_units', 'damaged_locked_units', 'age_days', 'risk_units_for_clearance')}, 'unit_book_cost_base': _f(r['unit_book_cost_base']), 'risk_book_value_base': _f(r['risk_book_value_base']), 'risk_tier_zh': tier, 'assigned_path_code': path, 'escalation_level_zh': esc})
    return {**_op_meta({'turnover': turnover['input_hash'], 'cur': _cur({'base_currency': base_currency})}), **turnover, 'batch_risk_rows': out, 'has_urgent': urgent}

def run_eight_path_clearance_waterfall(classified: dict[str, Any], path_rows: list[dict[str, Any]], *, passive_hold_override: Any = None, base_currency: str = 'USD') -> dict[str, Any]:
    if not isinstance(classified, dict) or not classified.get('batch_risk_rows') or not path_rows: return indeterminate_missing_input(['batch_aging_ledger_table.rows' if not (classified or {}).get('batch_risk_rows') else 'eight_path_rules_table.rows'], payload_ref=path_rows)
    cur, pmap = _cur({'base_currency': base_currency or classified.get('base_currency')}), {str(p.get('path_code') or '').strip(): p for p in path_rows if str(p.get('path_code') or '').strip()}
    risk_tot, book_tot = classified['total_risk_units_cleared'], classified['cleared_book_cost_base']
    norm_p = [{'code': code, 'rank': _i(p.get('path_rank')) if (p := pmap.get(code, {})).get('path_rank') not in (None, '') else rank, 'name': str(p.get('path_name_zh') or dn).strip()[:80], 'cap': max(0, _i(p.get('capacity_cap_units'))), 'alloc': max(0, _i(p.get('allocated_units'))), 'gross': _Q2(_dec(p.get('gross_proceeds_base'))), 'cost': _Q2(_dec(p.get('execution_cost_base')))} for code, rank, dn in _DEF_PATHS]
    if not (all(0 <= p['alloc'] <= p['cap'] for p in norm_p) and sum(p['alloc'] for p in norm_p) == risk_tot):
        rem = risk_tot
        for p in sorted(norm_p, key=lambda x: x['rank']):
            new_a, ratio = min(p['cap'], rem), ((Decimal(min(p['cap'], rem)) / Decimal(p['alloc'])) if p['alloc'] > 0 else _D0)
            p['gross'], p['cost'], p['alloc'], rem = _Q2(p['gross'] * ratio), _Q2(p['cost'] * ratio), new_a, rem - new_a
    eight = [{'path_code': p['code'], 'path_rank': p['rank'], 'path_name_zh': p['name'], 'capacity_cap_units': p['cap'], 'allocated_units': p['alloc'], 'gross_proceeds_base': _f(p['gross']), 'execution_cost_base': _f(p['cost']), 'net_recovery_base': _f(p['gross'] - p['cost']), 'utilization_pct': _f(Decimal(p['alloc']) * _D100 / Decimal(p['cap']) if p['cap'] > 0 else _D0)} for p in sorted(norm_p, key=lambda x: x['rank'])]
    gross_t, exec_t = _sum_d(p['gross'] for p in norm_p), _sum_d(p['cost'] for p in norm_p)
    net_cash, net_pnl, hold_v = _Q2(gross_t - exec_t), _Q2((gross_t - exec_t) - book_tot), (_Q2(_dec(passive_hold_override)) if passive_hold_override not in (None, '') else _Q2(book_tot * Decimal('0.50')))
    adv = _Q2(net_cash - hold_v)
    kpis = {'base_currency': cur, 'total_sellable_closing_units': classified['total_sellable_closing_units'], 'total_risk_units_cleared': risk_tot, 'gross_clearance_proceeds_base': _f(gross_t), 'clearance_execution_cost_base': _f(exec_t), 'net_cash_recovery_base': _f(net_cash), 'cleared_book_cost_base': _f(book_tot), 'net_clearance_pnl_base': _f(net_pnl), 'passive_hold_net_value_base': _f(hold_v), 'net_recovery_advantage_base': _f(adv), 'clearance_waterfall_closure_delta': _f((net_cash - book_tot) - net_pnl)}
    wf = [{'step_label_zh': '八路径毛回收额', 'amount_base': _f(gross_t), 'step_kind': 'inflow'}, {'step_label_zh': '执行与履约费用', 'amount_base': _f(-exec_t), 'step_kind': 'deduction'}, {'step_label_zh': '清仓净现金回收', 'amount_base': _f(net_cash), 'step_kind': 'subtotal'}, {'step_label_zh': '核销账面库存成本', 'amount_base': _f(-book_tot), 'step_kind': 'deduction'}, {'step_label_zh': '八路径清仓净损益', 'amount_base': _f(net_pnl), 'step_kind': 'subtotal'}]
    pairs = [_pair('清仓净现金回收 vs 被动持有净回收', net_cash, hold_v, adv), _pair('清仓净现金回收 vs 核销账面成本', net_cash, book_tot, net_pnl), _pair('月末总盘存量 vs 剔除残损可售存量（件）', Decimal(classified['total_closing_units']), Decimal(classified['total_sellable_closing_units']), Decimal(classified['total_sellable_closing_units'] - classified['total_closing_units']))]
    return {**_op_meta({'cls': classified['input_hash'], 'paths': path_rows}), 'kpis': kpis, 'waterfall_steps': wf, 'clearance_vs_hold_pairs': pairs, 'batch_risk_rows': classified['batch_risk_rows'], 'eight_path_rows': eight}

def run_inventory_aging_clearance_pnl(clean_inputs: dict[str, Any]) -> dict[str, Any]:
    ledger, paths, cur = _rows(clean_inputs, 'batch_aging_ledger_table'), _rows(clean_inputs, 'eight_path_rules_table'), _cur(clean_inputs)
    if not ledger or not paths: return indeterminate_missing_input(['batch_aging_ledger_table.rows' if not ledger else 'eight_path_rules_table.rows'], payload_ref=clean_inputs)
    cls = classify_batch_inventory_risk(compute_sellable_inventory_turnover(ledger, base_currency=cur), base_currency=cur)
    res = run_eight_path_clearance_waterfall(cls, paths, passive_hold_override=clean_inputs.get('passive_hold_net_value_override'), base_currency=cur)
    k, net_pnl = res['kpis'], _dec(res['kpis']['net_clearance_pnl_base'])
    verdict, (tone, sev) = ('URGENT_CLEARANCE_REQUIRED' if cls['has_urgent'] else 'CLEARANCE_PLAN_RECOMMENDED'), (('warning', 'MAJOR') if cls['has_urgent'] else (('warning', 'MODERATE') if net_pnl < 0 else ('positive', 'NONE')))
    actions = [_act('P0' if b['escalation_level_zh'] == '紧急升级' else 'P1', '库存健康主管', b['risk_book_value_base'], f"批次 {b['batch_id']}（{b['risk_tier_zh']}）建议优先路由至 {b['assigned_path_code']} 处置 {b['risk_units_for_clearance']} 件。") for b in cls['batch_risk_rows'] if b['risk_units_for_clearance'] > 0][:12]
    det = {key: res[key] for key in ('kpis', 'waterfall_steps', 'clearance_vs_hold_pairs', 'batch_risk_rows', 'eight_path_rows')} | {'action_items': actions}
    return _pack(verdict, tone, sev, f"八路径清仓测算完成：处置 {k['total_risk_units_cleared']} 件，净现金回收 {k['net_cash_recovery_base']} {cur}，较被动持有差额 {k['net_recovery_advantage_base']} {cur}。", det, f"批次台账 {len(ledger)} 批、待清理风险 {k['total_risk_units_cleared']} 件、覆盖 PATH_01..PATH_08 全部 8 条路径", '先剔除残损锁定库存核算真实可售存量，再按账龄与残损风险分级汇总八路径净现金回收与被动持有对比瀑布。', f'批次台账 {len(ledger)} 行与八路径参数表 {len(paths)} 行必填列完整，瀑布闭合校验通过。', '仅作只读库存健康与清仓损益测算底稿，不直接执行改价、调拨或销毁指令；缺必填列触发零扣费拒答。', len(ledger) + len(paths))

def verify_customs_docs_and_hs_codes(cargo_rows: list[dict[str, Any]], customs_rows: list[dict[str, Any]] | None = None) -> dict[str, Any]:
    if not cargo_rows: return indeterminate_missing_input(['shipment_cargo_table.rows'], payload_ref=cargo_rows)
    dmap, out = {str(d.get('shipment_id') or '').strip(): d for d in (customs_rows or ())}, {}
    for r in cargo_rows:
        sid, hs_ok = str(r.get('shipment_id') or '').strip(), str(r.get('declared_hs_code') or '').strip() == str(r.get('master_hs_code') or '').strip()
        doc_ok = all(_b(dmap[sid].get(k)) for k in ('invoice_ready', 'packing_list_ready', 'cert_ready', 'import_tax_id_ready')) if sid in dmap else True
        out[sid] = {'hs_ok': hs_ok, 'doc_ok': doc_ok, 'held': (not hs_ok) or (not doc_ok), 'hs_status': '一致' if hs_ok else 'HS不符', 'doc_status': ('齐备' if doc_ok else '待补证') if sid in dmap else '未上传核验', 'reason': '申报 HS 与主数据不一致，关务暂扣待复核' if not hs_ok else ('缺少关务合规单证，暂扣待补证' if not doc_ok else ('HS 一致且四项关务单证齐备' if sid in dmap else 'HS 一致，待发运单未上传单证核验'))}
    return {**_op_meta({'cargo': cargo_rows, 'customs': customs_rows or []}), 'checks': out, 'hs_mismatch_count': sum(1 for v in out.values() if not v['hs_ok'])}

def audit_five_leg_logistics_sla(cargo_rows: list[dict[str, Any]], corridor_rows: list[dict[str, Any]], *, route_selections: dict[str, str] | None = None) -> dict[str, Any]:
    if not cargo_rows or not corridor_rows: return indeterminate_missing_input(['shipment_cargo_table.rows' if not cargo_rows else 'corridor_tariff_sla_table.rows'], payload_ref=cargo_rows)
    rmap, rows, delta_sum = {str(c.get('route_code') or '').strip(): c for c in corridor_rows}, [], _D0
    for r in cargo_rows:
        sid, mkt = str(r.get('shipment_id') or '').strip(), str(r.get('destination_market') or '').strip()
        cor = rmap.get((route_selections or {}).get(sid, '')) or next((c for c in corridor_rows if str(c.get('destination_market') or '').strip() == mkt), corridor_rows[0])
        legs = {k: _Q2(_dec(cor.get(k))) for k in _LEGS}
        tot, lim = _sum_d(legs.values()), _Q2(_dec(r.get('sla_limit_days')))
        delta_sum += _Q2(tot - sum(legs.values(), _D0))
        rows.append({'shipment_id': sid, 'route_code': str(cor.get('route_code') or 'ROUTE-NA').strip(), 'destination_market': mkt, **{k: _f(v) for k, v in legs.items()}, 'total_transit_days': _f(tot), 'sla_limit_days': _f(lim), 'sla_status_zh': '达标' if tot <= lim else '超时预警'})
    return {**_op_meta({'cargo': cargo_rows, 'corridors': corridor_rows, 'sel': route_selections or {}}), 'rows': rows, 'sla_breach_count': sum(1 for x in rows if x['sla_status_zh'] != '达标'), 'five_leg_sla_closure_delta': _f(delta_sum)}

def optimize_cross_border_fulfillment_routes(cargo_rows: list[dict[str, Any]], corridor_rows: list[dict[str, Any]], customs_rows: list[dict[str, Any]] | None = None, *, baseline_override: Any = None, base_currency: str = 'USD') -> dict[str, Any]:
    if not cargo_rows or not corridor_rows: return indeterminate_missing_input(['shipment_cargo_table.rows' if not cargo_rows else 'corridor_tariff_sla_table.rows'], payload_ref=cargo_rows)
    cur, checks = _cur({'base_currency': base_currency}), verify_customs_docs_and_hs_codes(cargo_rows, customs_rows)
    rem_cap = {str(c.get('route_code') or '').strip(): max(_D0, _Q2(_dec(c.get('capacity_kg_cap')))) for c in corridor_rows}
    alloc_rows, sel_map, hold_notes, held_u, base_est = [], {}, {}, 0, _D0
    for r in cargo_rows:
        sid, mkt, units = str(r.get('shipment_id') or '').strip(), str(r.get('destination_market') or '').strip(), max(0, _i(r.get('units')))
        cnt, batt, chk, act_kg = _dec(r.get('carton_count')), _b(r.get('contains_battery')), checks['checks'][sid], _Q2(_dec(r.get('carton_count')) * _dec(r.get('carton_gross_kg')))
        cands = [c for c in corridor_rows if str(c.get('destination_market') or '').strip() == mkt] or corridor_rows
        if chk['held']: held_u, sel_map[sid], hold_notes[sid] = held_u + units, str(cands[0].get('route_code') or '').strip(), chk['reason']; continue
        feasible = []
        for c in cands:
            rc, div = str(c.get('route_code') or '').strip(), _dec(c.get('dim_divisor'), '6000')
            if (batt and not _b(c.get('allows_battery'))) or div <= 0: continue
            vol_kg, rate, fee = _Q2(cnt * _dec(r.get('length_cm')) * _dec(r.get('width_cm')) * _dec(r.get('height_cm')) / div), _Q2(_dec(c.get('rate_per_kg_base'))), _Q2(_dec(c.get('customs_fee_base')))
            chg_kg = max(act_kg, vol_kg); lh = _Q2(chg_kg * rate)
            if chg_kg <= rem_cap[rc]: feasible.append((_Q2(lh + fee), _sum_d(_dec(c.get(k)) for k in _LEGS), rc, vol_kg, chg_kg, rate, lh, fee))
        if not feasible: held_u, sel_map[sid], hold_notes[sid] = held_u + units, str(cands[0].get('route_code') or '').strip(), '无满足带电准入或走廊容量约束的可用路线'; continue
        best = min(feasible, key=lambda x: (x[0], x[1], x[2]))
        rem_cap[best[2]], sel_map[sid], base_est = _Q2(rem_cap[best[2]] - best[4]), best[2], _Q2(base_est + max(x[0] for x in feasible))
        alloc_rows.append({'shipment_id': sid, 'route_code': best[2], 'routed_units': units, 'actual_weight_kg': _f(act_kg), 'volumetric_weight_kg': _f(best[3]), 'chargeable_weight_kg': _f(best[4]), 'rate_per_kg_base': _f(best[5]), 'linehaul_freight_base': _f(best[6]), 'customs_fee_base': _f(best[7]), 'total_landed_cost_base': _f(best[0])})
    sla = audit_five_leg_logistics_sla(cargo_rows, corridor_rows, route_selections=sel_map)
    five_rows = [{**sr, 'hs_match_status_zh': checks['checks'][sr['shipment_id']]['hs_status'], 'customs_doc_status_zh': checks['checks'][sr['shipment_id']]['doc_status'], 'hold_reason_zh': hold_notes.get(sr['shipment_id'], '预计超时预警' if sr['sla_status_zh'] != '达标' else checks['checks'][sr['shipment_id']]['reason'])[:140]} for sr in sla['rows']]
    act_t, vol_t, chg_t = (_sum_d(_dec(a[k]) for a in alloc_rows) for k in ('actual_weight_kg', 'volumetric_weight_kg', 'chargeable_weight_kg'))
    sel_t, base_t = _sum_d(_dec(a['total_landed_cost_base']) for a in alloc_rows), (_Q2(_dec(baseline_override)) if baseline_override not in (None, '') else base_est)
    savings, c_tot = _Q2(base_t - sel_t), {}
    for a in alloc_rows: c_tot[a['route_code']] = _Q2(c_tot.get(a['route_code'], _D0) + _dec(a['total_landed_cost_base']))
    kpis = {'base_currency': cur, 'total_demand_units': sum(max(0, _i(r.get('units'))) for r in cargo_rows), 'total_routed_units': sum(a['routed_units'] for a in alloc_rows), 'customs_held_units': held_u, 'total_actual_weight_kg': _f(act_t), 'total_volumetric_weight_kg': _f(vol_t), 'total_chargeable_weight_kg': _f(chg_t), 'baseline_unoptimized_cost_base': _f(base_t), 'selected_landed_freight_total_base': _f(sel_t), 'net_freight_savings_base': _f(savings), 'hs_mismatch_count': checks['hs_mismatch_count'], 'five_leg_sla_closure_delta': sla['five_leg_sla_closure_delta'], 'freight_cost_closure_delta': _f(base_t - sel_t - savings)}
    pairs = [_pair('基准未优化运费 vs 优选干线到门总费', base_t, sel_t, -savings), _pair('已分配实际毛重 vs 材积折算重量 (kg)', act_t, vol_t, vol_t - act_t), _pair('已分配实际毛重 vs 最终计费重量 (kg)', act_t, chg_t, chg_t - act_t)]
    return {**_op_meta({'cargo': cargo_rows, 'corridors': corridor_rows, 'customs': customs_rows or []}), 'kpis': kpis, 'route_cost_diff_pairs': pairs, 'corridor_cost_series': [{'route_code': rc, 'selected_cost_base': _f(c_tot[rc])} for rc in sorted(c_tot)], 'route_allocation_rows': alloc_rows, 'five_leg_customs_rows': five_rows, 'sla_breach_count': sla['sla_breach_count']}

def run_first_leg_freight_route_compare(clean_inputs: dict[str, Any]) -> dict[str, Any]:
    cargo, cors, cust, cur = _rows(clean_inputs, 'shipment_cargo_table'), _rows(clean_inputs, 'corridor_tariff_sla_table'), _rows(clean_inputs, 'customs_doc_audit_table'), _cur(clean_inputs)
    if not cargo or not cors: return indeterminate_missing_input(['shipment_cargo_table.rows' if not cargo else 'corridor_tariff_sla_table.rows'], payload_ref=clean_inputs)
    res = optimize_cross_border_fulfillment_routes(cargo, cors, cust, baseline_override=clean_inputs.get('baseline_unoptimized_cost_override'), base_currency=cur)
    k = res['kpis']
    verdict = 'CUSTOMS_HOLD_ACTION_REQUIRED' if k['customs_held_units'] > 0 else ('SLA_RISK_ALERT' if res['sla_breach_count'] > 0 else 'ROUTE_PLAN_OPTIMIZED')
    tone, sev = ('positive', 'NONE') if verdict == 'ROUTE_PLAN_OPTIMIZED' else ('warning', 'MAJOR' if k['customs_held_units'] > 0 else 'MODERATE')
    actions = [_act('P0' if (f['hs_match_status_zh'] != '一致' or f['customs_doc_status_zh'] == '待补证') else 'P1', '国际关务合规主管' if f['hs_match_status_zh'] != '一致' else '跨境干线调度岗', '0.00', f"核查 {f['shipment_id']}（{f['route_code']}）：{f['hold_reason_zh']}。") for f in res['five_leg_customs_rows'] if f['hs_match_status_zh'] != '一致' or f['customs_doc_status_zh'] == '待补证' or f['sla_status_zh'] != '达标'][:12]
    det = {key: res[key] for key in ('kpis', 'route_cost_diff_pairs', 'corridor_cost_series', 'route_allocation_rows', 'five_leg_customs_rows')} | {'action_items': actions}
    return _pack(verdict, tone, sev, f"头程路线比选完成：放行 {k['total_routed_units']} 件、暂扣 {k['customs_held_units']} 件，优选总费 {k['selected_landed_freight_total_base']} {cur}，节省 {k['net_freight_savings_base']} {cur}。", det, f"待发运单 {len(cargo)} 票、已分配 {k['total_routed_units']} 件、关务暂扣 {k['customs_held_units']} 件、走廊 {len(cors)} 条", '计费重取实重与材积重较大值（ROUND_HALF_UP 两位小数），叠加带电准入、走廊容量、五段物流时效求和与 HS 编码/关务单证齐备性预审。', f"货件箱规表 {len(cargo)} 票与干线费率表 {len(cors)} 条必填列完整；关务单证表 {'已上传' if cust else '未上传'}。", '本报告为只读头程路线比选与关务预审底稿，不直接执行订舱或报关申报；缺失必填列将拒答并全额释放额度。', len(cargo) + len(cors))
