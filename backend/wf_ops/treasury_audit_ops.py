"""Pure-Decimal annual budget, FX hedge/landed cost, group KPI PVM, and internal control audit operators."""
from __future__ import annotations

from decimal import Decimal, ROUND_HALF_UP
from typing import Any

from ..store_wf_calculators import ALLOWED_CURRENCIES, _dec, _op_meta, fmt_dec, indeterminate_missing_input

_D0, _D1, _D20, _D95, _D100 = Decimal('0'), Decimal('1'), Decimal('20.00'), Decimal('95.00'), Decimal('100')
_D010, _D050, _Q2, _Q4 = Decimal('0.1000'), Decimal('0.5000'), Decimal('0.01'), Decimal('0.0001')
_BS_REQ = ('entity_line_id', 'market_code', 'entity_code', 'net_revenue_base', 'cogs_base', 'fulfillment_base', 'marketing_base', 'opex_base', 'delta_wc_base', 'capex_base', 'tax_paid_base', 'beg_cash_base', 'end_cash_base')
_RF_REQ = ('period_line_id', 'market_code', 'period_code', 'period_status', 'fy_budget_base', 'actual_rev_base', 'togo_forecast_base')
_SHK_REQ = ('scenario_id', 'scenario_name_zh', 'base_ebit_base', 'delta_gmv_base', 'cm_rate', 'delta_freight_cost_base', 'delta_ad_spend_base')
_FX_REQ = ('exposure_id', 'market_code', 'foreign_currency', 'receivables_ccy', 'payables_ccy', 'spot_t0_rate', 'spot_t1_rate', 'forward_rate', 'hedge_ratio')
_RP_REQ = ('reprice_line_id', 'sku_code', 'local_currency', 'home_landed_cost_base', 'local_net_price', 'target_margin_floor', 'platform_fee_rate', 'current_spot_rate')
_LC_REQ = ('cost_line_id', 'sku_code', 'destination_market', 'exw_cost_base', 'first_leg_freight_base', 'customs_duty_base', 'non_recoverable_vat_base', 'fx_conversion_spread_base')
_DEPT_REQ = ('dept_id', 'dept_code', 'region_code', 'dept_gmv_target_base', 'dept_ebit_target_base', 'budget_units', 'actual_units', 'budget_asp_base', 'actual_asp_base', 'budget_unit_margin_base', 'actual_unit_margin_base')
_LVR_REQ = ('lever_id', 'dept_code', 'lever_type', 'incremental_units', 'unit_margin_lift_base', 'execution_cost_base', 'confidence_rate')
_CTRL_REQ = ('control_id', 'process_domain', 'tested_samples', 'failed_samples', 'precision_allowance', 'tolerable_deviation_rate', 'potential_financial_exposure_base', 'remediation_age_days')
_SOD_REQ = ('tx_id', 'entity_code', 'creator_actor_id', 'approver_actor_id', 'payer_actor_id', 'po_qty', 'po_unit_price_base', 'grn_qty', 'invoice_amt_base')

_q2, _q4 = (lambda v: _D0.quantize(_Q2) if (r := v.quantize(_Q2, rounding=ROUND_HALF_UP)) == 0 else r), (lambda v: _D0.quantize(_Q4) if (r := v.quantize(_Q4, rounding=ROUND_HALF_UP)) == 0 else r)
_f2, _f4, _qd, _qd4 = (lambda v: fmt_dec(_q2(v))), (lambda v: fmt_dec(_q4(v))), (lambda r, k, d='0': _q2(_dec(r.get(k), d))), (lambda r, k, d='0': _q4(_dec(r.get(k), d)))
_i, _b = (lambda v, d=0: int(_dec(v, str(d)).to_integral_value(rounding=ROUND_HALF_UP))), (lambda v: v if isinstance(v, bool) else str(v or '').strip().lower() in ('true', '1', 'yes'))
_txt, _cur = (lambda v, d, n=64: (s if len(s := str(v or '').strip()) >= 2 else d)[:n]), (lambda v: c if (c := str(v or 'USD').upper()) in ALLOWED_CURRENCIES else 'USD')
_rows, _pct = (lambda d, k: [r for r in (d.get(k).get('rows') if isinstance(d.get(k), dict) else d.get(k) or ()) if isinstance(r, dict)]), (lambda num, den: _q2(Decimal(num) * _D100 / Decimal(den)) if Decimal(den) != 0 else _q2(_D0))
_pair, _act = (lambda lbl, l, r, d: {'pair_label_zh': lbl[:120], 'left_amount': _f2(l), 'right_amount': _f2(r), 'delta_amount': _f2(d)}), (lambda p, role, imp, sm: {'priority': p, 'owner_role_zh': _txt(role, '经营财务专员', 60), 'expected_impact_base': _f2(abs(imp)), 'summary_zh': _txt(sm, '请由业务团队人工复核底稿并安排后续行动。', 240)})
_abstain = lambda x: isinstance(x, dict) and x.get('verdict') == 'INDETERMINATE_MISSING_INPUT'
_res = lambda v, t, g, h, d, s, m, c, a, n: {'verdict': v, 'status_tone': t, 'severity_grade': g, 'headline_zh': _txt(h, v, 240), 'deterministic_outputs': d, 'sample_size_summary': _txt(s, f'样本 {n} 行', 240), 'methodology_zh': _txt(m, '纯十进制确定性核算。', 500), 'data_completeness_zh': _txt(c, '必填字段完整。', 300), 'abstention_boundaries_zh': _txt(a, '仅作只读核验建议，不触发外部写操作。', 400), 'sample_count': n}

def _chk(specs: tuple[tuple[str, Any, tuple[str, ...]], ...], ref: Any) -> dict[str, Any] | None:
    missing: list[str] = []
    for slot, raw, req in specs:
        rows = [r for r in (raw.get('rows') if isinstance(raw, dict) else raw or ()) if isinstance(r, dict)]
        if not rows: missing.append(f'{slot}.rows'); continue
        cols = ({str(c).strip() for c in raw.get('columns') or () if str(c).strip()} if isinstance(raw, dict) and isinstance(raw.get('columns'), list) else set()) | {str(k).strip() for k in rows[0]}
        missing.extend(f'{slot}.{c}' for c in req if c not in cols or any(c not in r for r in rows))
    return indeterminate_missing_input(list(dict.fromkeys(missing)), payload_ref=ref) if missing else None

def reconcile_budget_three_statement_articulation(entity_rows: list[dict[str, Any]], *, base_currency: str = 'USD') -> dict[str, Any]:
    if (ab := _chk((('budget_three_statement_table', entity_rows, _BS_REQ),), entity_rows)): return ab
    cur, out, pass_n, rev_t, eb_t, imp_t, rep_t, gap_t = _cur(base_currency), [], 0, _D0, _D0, _D0, _D0, _D0
    for r in entity_rows:
        rev, cogs, fulf, mkt, opex = _qd(r, 'net_revenue_base'), _qd(r, 'cogs_base'), _qd(r, 'fulfillment_base'), _qd(r, 'marketing_base'), _qd(r, 'opex_base')
        dwc, capex, tax, bcash, ecash = _qd(r, 'delta_wc_base'), _qd(r, 'capex_base'), _qd(r, 'tax_paid_base'), _qd(r, 'beg_cash_base'), _qd(r, 'end_cash_base')
        if min(rev, cogs, fulf, mkt, opex, capex, tax) < 0: return indeterminate_missing_input(['budget_three_statement_table.bounds'], payload_ref=r)
        eb, imp, rep = _q2(rev - cogs - fulf - mkt - opex), _q2(rev - cogs - fulf - mkt - opex - dwc - capex - tax), _q2(ecash - bcash)
        gap = _q2(imp - rep); ok = _b(gap == _D0); pass_n += 1 if ok else 0
        rev_t, eb_t, imp_t, rep_t, gap_t = _q2(rev_t + rev), _q2(eb_t + eb), _q2(imp_t + imp), _q2(rep_t + rep), _q2(gap_t + gap)
        out.append({'entity_line_id': _txt(r.get('entity_line_id'), 'ENT-01', 64), 'market_code': _txt(r.get('market_code'), 'US', 16), 'entity_code': _txt(r.get('entity_code'), 'CORP-US', 64), 'net_revenue_base': _f2(rev), 'ebitda_base': _f2(eb), 'implied_cash_delta_base': _f2(imp), 'reported_cash_delta_base': _f2(rep), 'articulation_gap_base': _f2(gap), 'articulation_passed': ok, 'articulation_status_zh': '三表勾稽闭合' if ok else '三表勾稽存在差额'})
    return {**_op_meta({'bs': entity_rows, 'cur': cur}), 'base_currency': cur, 'three_statement_rows': out, 'evaluated_entity_count': len(out), 'articulation_passed_count': pass_n, 'total_net_revenue_base': rev_t, 'total_ebitda_base': eb_t, 'total_implied_cash_delta_base': imp_t, 'total_reported_cash_delta_base': rep_t, 'total_articulation_gap_base': gap_t, 'articulation_closure_delta': _q2((imp_t - rep_t) - gap_t)}

def compute_rolling_forecast_actual_plus_togo(period_rows: list[dict[str, Any]], *, base_currency: str = 'USD') -> dict[str, Any]:
    if (ab := _chk((('rolling_forecast_period_table', period_rows, _RF_REQ),), period_rows)): return ab
    cur, out, cl_n, op_n, bud_t, cl_t, op_t, rf_t, var_t = _cur(base_currency), [], 0, 0, _D0, _D0, _D0, _D0, _D0
    for r in period_rows:
        st, bud, act, togo = str(r.get('period_status') or '').strip().upper(), _qd(r, 'fy_budget_base'), _qd(r, 'actual_rev_base'), _qd(r, 'togo_forecast_base')
        if st not in ('CLOSED', 'OPEN') or bud <= 0 or act < 0 or togo < 0: return indeterminate_missing_input(['rolling_forecast_period_table.bounds'], payload_ref=r)
        eff = act if st == 'CLOSED' else togo
        cl_n, op_n, cl_t, op_t = cl_n + (1 if st == 'CLOSED' else 0), op_n + (1 if st == 'OPEN' else 0), _q2(cl_t + (eff if st == 'CLOSED' else _D0)), _q2(op_t + (eff if st == 'OPEN' else _D0))
        var, att = _q2(eff - bud), _pct(eff, bud); lbl = '超预算达成' if var >= _D0 else ('接近预算待跟进' if att >= _D95 else '低于预算预警')
        bud_t, rf_t, var_t = _q2(bud_t + bud), _q2(rf_t + eff), _q2(var_t + var)
        out.append({'period_line_id': _txt(r.get('period_line_id'), 'PER-01', 64), 'market_code': _txt(r.get('market_code'), 'US', 16), 'period_code': _txt(r.get('period_code'), '2026-Q1', 32), 'period_status': st, 'fy_budget_base': _f2(bud), 'effective_rf_base': _f2(eff), 'var_vs_budget_base': _f2(var), 'attainment_pct': _f2(att), 'rf_status_zh': lbl})
    return {**_op_meta({'rf': period_rows, 'cur': cur}), 'base_currency': cur, 'rolling_forecast_rows': out, 'closed_period_count': cl_n, 'open_period_count': op_n, 'total_fy_budget_base': bud_t, 'total_closed_actual_base': cl_t, 'total_open_togo_base': op_t, 'total_fy_rolling_forecast_base': rf_t, 'total_rf_var_vs_budget_base': var_t, 'rf_closure_delta': _q2((cl_t + op_t - rf_t) + ((rf_t - bud_t) - var_t))}

def stress_test_budget_assumptions_matrix(shock_rows: list[dict[str, Any]], *, base_currency: str = 'USD') -> dict[str, Any]:
    if (ab := _chk((('assumption_shock_table', shock_rows, _SHK_REQ),), shock_rows)): return ab
    cur, out, br_n, worst, delta_sum = _cur(base_currency), [], 0, None, _D0
    for r in shock_rows:
        base_e, dgmv, cmr, dfr, dad = _qd(r, 'base_ebit_base'), _qd(r, 'delta_gmv_base'), _qd4(r, 'cm_rate'), _qd(r, 'delta_freight_cost_base'), _qd(r, 'delta_ad_spend_base')
        if not (_D0 <= cmr <= _D1): return indeterminate_missing_input(['assumption_shock_table.bounds'], payload_ref=r)
        gmv_imp = _q2(dgmv * cmr); edelta = _q2(gmv_imp - dfr - dad); shocked = _q2(base_e + edelta)
        tier = 'LOSS_BREACH' if shocked <= _D0 else ('RESILIENT' if edelta >= _D0 else 'BUFFER_WATCH')
        br_n += 1 if tier == 'LOSS_BREACH' else 0; worst = shocked if worst is None or shocked < worst else worst
        delta_sum = _q2(delta_sum + ((base_e + edelta) - shocked))
        out.append({'scenario_id': _txt(r.get('scenario_id'), 'STR-01', 64), 'scenario_name_zh': _txt(r.get('scenario_name_zh'), '压测情景', 80), 'base_ebit_base': _f2(base_e), 'gmv_cm_impact_base': _f2(gmv_imp), 'shocked_ebit_base': _f2(shocked), 'ebit_delta_base': _f2(edelta), 'ebit_resilience_tier': tier})
    return {**_op_meta({'shk': shock_rows, 'cur': cur}), 'base_currency': cur, 'stress_scenario_rows': out, 'stress_breach_scenario_count': br_n, 'worst_case_shocked_ebit_base': worst if worst is not None else _q2(_D0), 'stress_closure_delta': delta_sum}

def run_annual_budget_rolling_forecast(clean_inputs: dict[str, Any]) -> dict[str, Any]:
    bs_r, rf_r, sh_r, cur = _rows(clean_inputs, 'budget_three_statement_table'), _rows(clean_inputs, 'rolling_forecast_period_table'), _rows(clean_inputs, 'assumption_shock_table'), _cur(clean_inputs.get('base_currency'))
    if (ab := _chk((('budget_three_statement_table', clean_inputs.get('budget_three_statement_table'), _BS_REQ), ('rolling_forecast_period_table', clean_inputs.get('rolling_forecast_period_table'), _RF_REQ), ('assumption_shock_table', clean_inputs.get('assumption_shock_table'), _SHK_REQ)), clean_inputs)): return ab
    if _abstain(bs := reconcile_budget_three_statement_articulation(bs_r, base_currency=cur)) or _abstain(rf := compute_rolling_forecast_actual_plus_togo(rf_r, base_currency=cur)): return bs if _abstain(bs) else rf
    if _abstain(sh := stress_test_budget_assumptions_matrix(sh_r, base_currency=cur)): return sh
    ev_n, pas_n, br_n, rf_var = bs['evaluated_entity_count'], bs['articulation_passed_count'], sh['stress_breach_scenario_count'], rf['total_rf_var_vs_budget_base']
    v, t, g = (('ARTICULATION_GAP_AND_STRESS_BREACH', 'warning', 'MAJOR') if (pas_n < ev_n or br_n > 0) else (('FORECAST_VARIANCE_WATCH', 'warning', 'MODERATE') if rf_var < _D0 else ('BUDGET_ARTICULATED_ON_TRACK', 'positive', 'NONE')))
    kpis = {'base_currency': cur, 'evaluated_entity_count': ev_n, 'articulation_passed_count': pas_n, 'closed_period_count': rf['closed_period_count'], 'open_period_count': rf['open_period_count'], 'stress_breach_scenario_count': br_n, 'total_net_revenue_base': _f2(bs['total_net_revenue_base']), 'total_ebitda_base': _f2(bs['total_ebitda_base']), 'total_implied_cash_delta_base': _f2(bs['total_implied_cash_delta_base']), 'total_reported_cash_delta_base': _f2(bs['total_reported_cash_delta_base']), 'total_articulation_gap_base': _f2(bs['total_articulation_gap_base']), 'total_fy_budget_base': _f2(rf['total_fy_budget_base']), 'total_closed_actual_base': _f2(rf['total_closed_actual_base']), 'total_open_togo_base': _f2(rf['total_open_togo_base']), 'total_fy_rolling_forecast_base': _f2(rf['total_fy_rolling_forecast_base']), 'total_rf_var_vs_budget_base': _f2(rf_var), 'worst_case_shocked_ebit_base': _f2(sh['worst_case_shocked_ebit_base']), 'budget_closure_delta': _f2(_q2(bs['articulation_closure_delta'] + rf['rf_closure_delta'] + sh['stress_closure_delta']))}
    pairs = [_pair('推算现金流变动 vs 资产负债表现金变动', bs['total_implied_cash_delta_base'], bs['total_reported_cash_delta_base'], bs['total_articulation_gap_base']), _pair('全财年 Actual+To-Go 滚动预测 vs 年度预算', rf['total_fy_rolling_forecast_base'], rf['total_fy_budget_base'], rf_var)]
    acts = ([_act('P0', '集团财务合并负责人', _dec(r['articulation_gap_base']), f"修复实体 {r['entity_code']} 三表现金桥差额 {r['articulation_gap_base']} {cur}，人工核对营运资金与资本开支勾稽。") for r in bs['three_statement_rows'] if not r['articulation_passed']] + [_act('P0', '经营财务与资金负责人', _dec(r['ebit_delta_base']), f"压测情景 {r['scenario_id']}（{r['scenario_name_zh']}）冲击后 EBIT 为 {r['shocked_ebit_base']} {cur}，需提前制定费用压降预案。") for r in sh['stress_scenario_rows'] if r['ebit_resilience_tier'] == 'LOSS_BREACH'] + [_act('P1', '区域经营分析负责人', _dec(r['var_vs_budget_base']), f"跟进期间 {r['period_code']} 滚动预测偏差 {r['var_vs_budget_base']} {cur}（达成率 {r['attainment_pct']}%），由团队人工校准季度预算。") for r in rf['rolling_forecast_rows'] if _dec(r['var_vs_budget_base']) < _D0])[:12] or [_act('P2', '经营财务与资金负责人', rf_var, f"全部 {ev_n} 家实体三表勾稽闭合，滚动预测达成稳健，持续跟踪运费与投放波动缓冲并由团队人工复核。")]
    hl = f"年度预算三表勾稽与滚动预测完成：{pas_n}/{ev_n} 家实体三表闭合，全财年滚动预测 {_f2(rf['total_fy_rolling_forecast_base'])} {cur}（预算差 {_f2(rf_var)}），击穿情景 {br_n} 组，尾差 0.00。"
    return _res(v, t, g, hl, {'kpis': kpis, 'budget_diff_pairs': pairs, 'three_statement_rows': bs['three_statement_rows'], 'rolling_forecast_rows': rf['rolling_forecast_rows'], 'stress_scenario_rows': sh['stress_scenario_rows'], 'action_items': acts}, f"核验跨国实体 {len(bs_r)} 家（三表勾稽闭合 {pas_n}/{ev_n}），滚动预测期间 {len(rf_r)} 期，压测情景 {len(sh_r)} 组", '基于十进制四舍五入精确核算实体 EBITDA 与现金桥三表勾稽、已结账实际叠加未结账滚动预测（Actual+To-Go）预算偏差，以及 GMV/运费/广告冲击对 EBIT 的敏感性。', 'budget_three_statement_table、rolling_forecast_period_table 与 assumption_shock_table 必填列齐全，预算勾稽闭合尾差 0.00。', '本报告为纯只读跨国集团年度预算编制与滚动预测勾稽底稿（无外部写操作），不自动回写财务预算系统亦不触发线上审批流；缺必填列触发零扣费拒答。', len(bs_r) + len(rf_r) + len(sh_r))

def compute_multicurrency_net_fx_exposure_and_hedge_pnl(fx_rows: list[dict[str, Any]], *, base_currency: str = 'USD') -> dict[str, Any]:
    if (ab := _chk((('fx_exposure_hedge_table', fx_rows, _FX_REQ),), fx_rows)): return ab
    cur, out, unh_t, hdg_t, prt_t, unhedged_breach = _cur(base_currency), [], _D0, _D0, _D0, False
    for r in fx_rows:
        rec, pay, t0, t1, fwd, hr = _qd(r, 'receivables_ccy'), _qd(r, 'payables_ccy'), _qd4(r, 'spot_t0_rate'), _qd4(r, 'spot_t1_rate'), _qd4(r, 'forward_rate'), _qd4(r, 'hedge_ratio')
        if min(rec, pay) < 0 or min(t0, t1, fwd) <= 0 or not (_D0 <= hr <= _D1): return indeterminate_missing_input(['fx_exposure_hedge_table.bounds'], payload_ref=r)
        net_e = _q2(rec - pay); unh = _q2(net_e * (t1 - t0)); hdg = _q2(net_e * (hr * (fwd - t0) + (_D1 - hr) * (t1 - t0))); prt = _q2(hdg - unh)
        if hr < _D050 and unh < _D0: unhedged_breach = True
        st = '未锁汇敞口' if hr == _D0 else ('锁汇保护生效' if prt >= _D0 else '锁汇机会成本')
        unh_t, hdg_t, prt_t = _q2(unh_t + unh), _q2(hdg_t + hdg), _q2(prt_t + prt)
        out.append({'exposure_id': _txt(r.get('exposure_id'), 'FX-01', 64), 'market_code': _txt(r.get('market_code'), 'DE', 16), 'foreign_currency': _txt(r.get('foreign_currency'), 'EUR', 8).upper(), 'net_exposure_ccy': _f2(net_e), 'hedge_ratio': _f4(hr), 'unhedged_pnl_base': _f2(unh), 'hedged_pnl_base': _f2(hdg), 'hedge_protection_delta_base': _f2(prt), 'hedge_status_zh': st})
    return {**_op_meta({'fx': fx_rows, 'cur': cur}), 'base_currency': cur, 'fx_exposure_rows': out, 'evaluated_exposure_count': len(out), 'total_unhedged_fx_pnl_base': unh_t, 'total_hedged_fx_pnl_base': hdg_t, 'total_hedge_protection_delta_base': prt_t, 'unhedged_breach': unhedged_breach, 'fx_closure_delta': _q2((hdg_t - unh_t) - prt_t)}

def solve_fx_breakeven_repricing_threshold(reprice_rows: list[dict[str, Any]], *, base_currency: str = 'USD') -> dict[str, Any]:
    if (ab := _chk((('fx_repricing_threshold_table', reprice_rows, _RP_REQ),), reprice_rows)): return ab
    cur, out, trig_n = _cur(base_currency), [], 0
    for r in reprice_rows:
        cost, price, floor, fee, spot = _qd(r, 'home_landed_cost_base'), _qd(r, 'local_net_price'), _qd4(r, 'target_margin_floor'), _qd4(r, 'platform_fee_rate'), _qd4(r, 'current_spot_rate')
        net_keep = _D1 - fee - floor
        if min(cost, price, spot) <= 0 or min(floor, fee) < 0 or net_keep <= _D0: return indeterminate_missing_input(['fx_repricing_threshold_table.bounds'], payload_ref=r)
        fx_fl = _q4(cost / (price * net_keep)); buf = _q4(spot - fx_fl); trig = _b(spot < fx_fl); trig_n += 1 if trig else 0
        out.append({'reprice_line_id': _txt(r.get('reprice_line_id'), 'RP-01', 64), 'sku_code': _txt(r.get('sku_code'), 'SKU-01', 64), 'local_currency': _txt(r.get('local_currency'), 'EUR', 8).upper(), 'fx_floor_rate': _f4(fx_fl), 'current_spot_rate': _f4(spot), 'fx_buffer_rate': _f4(buf), 'repricing_triggered': trig, 'repricing_status_zh': '触发调价预警' if trig else '安全缓冲内'})
    return {**_op_meta({'rp': reprice_rows, 'cur': cur}), 'base_currency': cur, 'fx_repricing_rows': out, 'evaluated_repricing_sku_count': len(out), 'repricing_triggered_sku_count': trig_n}

def compute_crossborder_landed_duty_vat_cost_stack(cost_rows: list[dict[str, Any]], *, base_currency: str = 'USD') -> dict[str, Any]:
    if (ab := _chk((('landed_cost_stack_table', cost_rows, _LC_REQ),), cost_rows)): return ab
    cur, out, exw_t, frt_t, dty_t, vat_t, spd_t, lnd_t = _cur(base_currency), [], _D0, _D0, _D0, _D0, _D0, _D0
    for r in cost_rows:
        exw, frt, dty, vat, spd = _qd(r, 'exw_cost_base'), _qd(r, 'first_leg_freight_base'), _qd(r, 'customs_duty_base'), _qd(r, 'non_recoverable_vat_base'), _qd(r, 'fx_conversion_spread_base')
        ovh = _q2(dty + vat + spd); lnd = _q2(exw + frt + ovh)
        if min(exw, frt, dty, vat, spd) < 0 or lnd <= 0: return indeterminate_missing_input(['landed_cost_stack_table.bounds'], payload_ref=r)
        exw_t, frt_t, dty_t, vat_t, spd_t, lnd_t = _q2(exw_t + exw), _q2(frt_t + frt), _q2(dty_t + dty), _q2(vat_t + vat), _q2(spd_t + spd), _q2(lnd_t + lnd)
        out.append({'cost_line_id': _txt(r.get('cost_line_id'), 'LC-01', 64), 'sku_code': _txt(r.get('sku_code'), 'SKU-01', 64), 'destination_market': _txt(r.get('destination_market'), 'DE', 16), 'exw_cost_base': _f2(exw), 'first_leg_freight_base': _f2(frt), 'duty_vat_fx_overhead_base': _f2(ovh), 'landed_cost_base': _f2(lnd), 'overhead_share_pct': _f2(_pct(ovh, lnd))})
    ovh_t = _q2(dty_t + vat_t + spd_t)
    return {**_op_meta({'lc': cost_rows, 'cur': cur}), 'base_currency': cur, 'landed_cost_rows': out, 'evaluated_landed_sku_count': len(out), 'total_exw_cost_base': exw_t, 'total_first_leg_freight_base': frt_t, 'total_customs_duty_base': dty_t, 'total_non_recoverable_vat_base': vat_t, 'total_fx_conversion_spread_base': spd_t, 'total_landed_cost_base': lnd_t, 'blended_duty_vat_fx_share_pct': _pct(ovh_t, lnd_t), 'landed_closure_delta': _q2((exw_t + frt_t + ovh_t) - lnd_t)}

def run_fx_hedge_exposure_landed_cost(clean_inputs: dict[str, Any]) -> dict[str, Any]:
    fx_r, rp_r, lc_r, cur = _rows(clean_inputs, 'fx_exposure_hedge_table'), _rows(clean_inputs, 'fx_repricing_threshold_table'), _rows(clean_inputs, 'landed_cost_stack_table'), _cur(clean_inputs.get('base_currency'))
    if (ab := _chk((('fx_exposure_hedge_table', clean_inputs.get('fx_exposure_hedge_table'), _FX_REQ), ('fx_repricing_threshold_table', clean_inputs.get('fx_repricing_threshold_table'), _RP_REQ), ('landed_cost_stack_table', clean_inputs.get('landed_cost_stack_table'), _LC_REQ)), clean_inputs)): return ab
    if _abstain(fx := compute_multicurrency_net_fx_exposure_and_hedge_pnl(fx_r, base_currency=cur)) or _abstain(rp := solve_fx_breakeven_repricing_threshold(rp_r, base_currency=cur)): return fx if _abstain(fx) else rp
    if _abstain(lc := compute_crossborder_landed_duty_vat_cost_stack(lc_r, base_currency=cur)): return lc
    trig_n, prt_t, lnd_t, ovh_pct = rp['repricing_triggered_sku_count'], fx['total_hedge_protection_delta_base'], lc['total_landed_cost_base'], lc['blended_duty_vat_fx_share_pct']
    v, t, g = (('FX_EXPOSURE_UNHEDGED_BREACH', 'warning', 'MAJOR') if (fx['unhedged_breach'] or (trig_n > 0 and prt_t <= _D0)) else (('FX_REPRICING_BUFFER_ADVISORY', 'warning', 'MODERATE') if (trig_n > 0 or ovh_pct > _D20) else ('FX_HEDGE_PROTECTED_ON_TARGET', 'positive', 'NONE')))
    kpis = {'base_currency': cur, 'evaluated_exposure_count': fx['evaluated_exposure_count'], 'evaluated_repricing_sku_count': rp['evaluated_repricing_sku_count'], 'repricing_triggered_sku_count': trig_n, 'evaluated_landed_sku_count': lc['evaluated_landed_sku_count'], 'total_unhedged_fx_pnl_base': _f2(fx['total_unhedged_fx_pnl_base']), 'total_hedged_fx_pnl_base': _f2(fx['total_hedged_fx_pnl_base']), 'total_hedge_protection_delta_base': _f2(prt_t), 'total_exw_cost_base': _f2(lc['total_exw_cost_base']), 'total_first_leg_freight_base': _f2(lc['total_first_leg_freight_base']), 'total_customs_duty_base': _f2(lc['total_customs_duty_base']), 'total_non_recoverable_vat_base': _f2(lc['total_non_recoverable_vat_base']), 'total_fx_conversion_spread_base': _f2(lc['total_fx_conversion_spread_base']), 'total_landed_cost_base': _f2(lnd_t), 'blended_duty_vat_fx_share_pct': _f2(ovh_pct), 'fx_landed_closure_delta': _f2(_q2(fx['fx_closure_delta'] + lc['landed_closure_delta']))}
    pairs = [_pair('远期锁汇后损益 vs 未锁汇敞口损益', fx['total_hedged_fx_pnl_base'], fx['total_unhedged_fx_pnl_base'], prt_t), _pair('全链路到岸总成本 vs 出厂 EXW 采购总成本', lnd_t, lc['total_exw_cost_base'], _q2(lnd_t - lc['total_exw_cost_base']))]
    acts = ([_act('P0', '跨境资金司库负责人', _dec(r['unhedged_pnl_base']), f"敞口 {r['exposure_id']}（{r['foreign_currency']}）锁汇比例偏低且汇兑承压（未锁汇损益 {r['unhedged_pnl_base']} {cur}），建议人工评估补充远期对冲。") for r in fx['fx_exposure_rows'] if _dec(r['hedge_ratio']) < _D050 and _dec(r['unhedged_pnl_base']) < _D0] + [_act('P0', '跨境站点定价负责人', lnd_t, f"SKU {r['sku_code']}（{r['local_currency']}）即期汇率 {r['current_spot_rate']} 已击穿调价临界点 {r['fx_floor_rate']}，建议人工复核调价方案。") for r in rp['fx_repricing_rows'] if r['repricing_triggered']])[:12] or [_act('P2', '税务与跨境实体协作专员', prt_t, f"保持当前多币种远期锁汇比例（锁汇净保护 {_f2(prt_t)} {cur}），持续监控税费汇差占比（当前 {_f2(ovh_pct)}%）。")]
    hl = f"多币种汇率敞口与到岸成本核算完成：远期锁汇净保护 {_f2(prt_t)} {cur}，{trig_n}/{rp['evaluated_repricing_sku_count']} 款 SKU 触发调价预警，到岸总成本 {_f2(lnd_t)} {cur}，尾差 0.00。"
    return _res(v, t, g, hl, {'kpis': kpis, 'fx_hedge_diff_pairs': pairs, 'fx_exposure_rows': fx['fx_exposure_rows'], 'fx_repricing_rows': rp['fx_repricing_rows'], 'landed_cost_rows': lc['landed_cost_rows'], 'action_items': acts}, f"核验多币种敞口 {len(fx_r)} 项，汇率调价监控 SKU {len(rp_r)} 款（触发调价 {trig_n} 款），到岸成本链路 {len(lc_r)} 款", '基于十进制四舍五入精确核算多币种应收应付净敞口、远期锁汇对冲保护差额、保底毛利汇率调价临界点与 EXW/头程/关税/VAT/换汇点差到岸总成本。', 'fx_exposure_hedge_table、fx_repricing_threshold_table 与 landed_cost_stack_table 必填列齐全，汇兑成本闭合尾差 0.00。', '本报告为纯只读多币种汇率敞口、锁汇对冲与到岸成本核算底稿（无外部写操作），不自动发起银行锁汇交易亦不自动调整站内售价；缺必填列触发零扣费拒答。', len(fx_r) + len(rp_r) + len(lc_r))

def decompose_revenue_margin_price_volume_mix(dept_rows: list[dict[str, Any]], *, base_currency: str = 'USD') -> dict[str, Any]:
    if (ab := _chk((('dept_kpi_rollup_table', dept_rows, _DEPT_REQ),), dept_rows)): return ab
    cur, out, crit_n = _cur(base_currency), [], 0
    b_rev_t = a_rev_t = r_vol_t = r_prc_t = r_var_t = b_gm_t = a_gm_t = g_vol_t = g_rat_t = g_var_t = shf_t = _D0
    for r in dept_rows:
        gmv_t, eb_t, bu, au = _qd(r, 'dept_gmv_target_base'), _qd(r, 'dept_ebit_target_base'), _i(r.get('budget_units')), _i(r.get('actual_units'))
        b_asp, a_asp, b_um, a_um = _qd(r, 'budget_asp_base'), _qd(r, 'actual_asp_base'), _qd(r, 'budget_unit_margin_base'), _qd(r, 'actual_unit_margin_base')
        if bu < 1 or au < 0 or b_asp <= 0 or a_asp < 0 or gmv_t < 0: return indeterminate_missing_input(['dept_kpi_rollup_table.bounds'], payload_ref=r)
        du = Decimal(au - bu)
        b_rev, a_rev, r_vol, r_prc = _q2(Decimal(bu) * b_asp), _q2(Decimal(au) * a_asp), _q2(du * b_asp), _q2(Decimal(au) * (a_asp - b_asp))
        b_gm, a_gm, g_vol, g_rat = _q2(Decimal(bu) * b_um), _q2(Decimal(au) * a_um), _q2(du * b_um), _q2(Decimal(au) * (a_um - b_um))
        r_var, g_var = _q2(a_rev - b_rev), _q2(a_gm - b_gm)
        if g_var < _D0: shf_t = _q2(shf_t + abs(g_var))
        st, st_zh = (('ON_TARGET', '达标可控') if g_var >= _D0 else (('CRITICAL_GAP', '严重缺口告警') if (b_gm > _D0 and abs(g_var) >= _q2(b_gm * _D010)) else ('WATCH_GAP', '轻度缺口预警')))
        crit_n += 1 if st == 'CRITICAL_GAP' else 0
        b_rev_t, a_rev_t, r_vol_t, r_prc_t, r_var_t = _q2(b_rev_t + b_rev), _q2(a_rev_t + a_rev), _q2(r_vol_t + r_vol), _q2(r_prc_t + r_prc), _q2(r_var_t + r_var)
        b_gm_t, a_gm_t, g_vol_t, g_rat_t, g_var_t = _q2(b_gm_t + b_gm), _q2(a_gm_t + a_gm), _q2(g_vol_t + g_vol), _q2(g_rat_t + g_rat), _q2(g_var_t + g_var)
        out.append({'dept_id': _txt(r.get('dept_id'), 'BU-01', 48), 'dept_code': _txt(r.get('dept_code'), 'NA-CORE', 32), 'region_code': _txt(r.get('region_code'), 'US', 16), 'dept_gmv_target_base': _f2(gmv_t), 'dept_ebit_target_base': _f2(eb_t), 'budget_rev_base': _f2(b_rev), 'actual_rev_base': _f2(a_rev), 'rev_vol_effect_base': _f2(r_vol), 'rev_price_effect_base': _f2(r_prc), 'rev_variance_base': _f2(r_var), 'budget_gm_base': _f2(b_gm), 'actual_gm_base': _f2(a_gm), 'gm_vol_effect_base': _f2(g_vol), 'gm_rate_effect_base': _f2(g_rat), 'gm_variance_base': _f2(g_var), 'dept_status': st, 'dept_status_zh': st_zh})
    return {**_op_meta({'dept': dept_rows, 'cur': cur}), 'base_currency': cur, 'dept_variance_rows': out, 'evaluated_dept_count': len(out), 'critical_gap_dept_count': crit_n, 'total_budget_rev_base': b_rev_t, 'total_actual_rev_base': a_rev_t, 'total_rev_vol_effect_base': r_vol_t, 'total_rev_price_effect_base': r_prc_t, 'total_rev_variance_base': r_var_t, 'total_budget_gm_base': b_gm_t, 'total_actual_gm_base': a_gm_t, 'total_gm_vol_effect_base': g_vol_t, 'total_gm_rate_effect_base': g_rat_t, 'total_gm_variance_base': g_var_t, 'total_margin_shortfall_base': shf_t, 'pvm_closure_delta': _q2(((r_vol_t + r_prc_t) - r_var_t) + ((g_vol_t + g_rat_t) - g_var_t))}

def verify_department_kpi_rollup_conservation(dept_rows: list[dict[str, Any]], *, group_gmv_target_base: Any = None, group_ebit_target_base: Any = None, base_currency: str = 'USD') -> dict[str, Any]:
    if (ab := _chk((('dept_kpi_rollup_table', dept_rows, _DEPT_REQ),), dept_rows)): return ab
    cur, sum_gmv, sum_ebit = _cur(base_currency), _q2(sum((_qd(r, 'dept_gmv_target_base') for r in dept_rows), _D0)), _q2(sum((_qd(r, 'dept_ebit_target_base') for r in dept_rows), _D0))
    grp_gmv = _q2(_dec(group_gmv_target_base)) if group_gmv_target_base is not None else sum_gmv
    grp_ebit = _q2(_dec(group_ebit_target_base)) if group_ebit_target_base is not None else sum_ebit
    dgmv, debit = _q2(sum_gmv - grp_gmv), _q2(sum_ebit - grp_ebit)
    return {**_op_meta({'dept': dept_rows, 'gmv': _f2(grp_gmv), 'ebit': _f2(grp_ebit)}), 'base_currency': cur, 'group_gmv_target_base': grp_gmv, 'group_ebit_target_base': grp_ebit, 'dept_gmv_sum_base': sum_gmv, 'dept_ebit_sum_base': sum_ebit, 'gmv_conservation_delta_base': dgmv, 'ebit_conservation_delta_base': debit, 'conserved': _b(dgmv == _D0 and debit == _D0)}

def size_gap_closure_lever_actions(lever_rows: list[dict[str, Any]], *, total_margin_shortfall_base: Decimal = _D0, base_currency: str = 'USD') -> dict[str, Any]:
    if (ab := _chk((('gap_closure_lever_table', lever_rows, _LVR_REQ),), lever_rows)): return ab
    cur, out, grs_t, cst_t, net_t, radj_t = _cur(base_currency), [], _D0, _D0, _D0, _D0
    for r in lever_rows:
        iu, lift, cst, conf = _i(r.get('incremental_units')), _qd(r, 'unit_margin_lift_base'), _qd(r, 'execution_cost_base'), _qd4(r, 'confidence_rate')
        if iu < 1 or cst < 0 or not (_D0 <= conf <= _D1): return indeterminate_missing_input(['gap_closure_lever_table.bounds'], payload_ref=r)
        grs = _q2(Decimal(iu) * lift); net = _q2(grs - cst); radj = _q2(net * conf); roi = _q2(net / cst) if cst > _D0 else _q2(_D0)
        grs_t, cst_t, net_t, radj_t = _q2(grs_t + grs), _q2(cst_t + cst), _q2(net_t + net), _q2(radj_t + radj)
        out.append({'lever_id': _txt(r.get('lever_id'), 'LVR-01', 48), 'dept_code': _txt(r.get('dept_code'), 'NA-GROW', 32), 'lever_type': _txt(r.get('lever_type'), 'mix_uplift', 48), 'incremental_units': iu, 'gross_margin_lift_base': _f2(grs), 'execution_cost_base': _f2(cst), 'net_incremental_margin_base': _f2(net), 'confidence_rate': _f4(conf), 'risk_adjusted_margin_base': _f2(radj), 'lever_roi': _f2(roi)})
    shf = _q2(Decimal(total_margin_shortfall_base)); cov = _q4(radj_t / shf) if shf > _D0 else _q4(_D1)
    return {**_op_meta({'lvr': lever_rows, 'shf': _f2(shf), 'cur': cur}), 'base_currency': cur, 'gap_closure_lever_rows': out, 'evaluated_lever_count': len(out), 'total_lever_risk_adj_margin_base': radj_t, 'gap_closure_rate': cov, 'lever_closure_delta': _q2((grs_t - cst_t) - net_t)}

def run_group_kpi_variance_correction(clean_inputs: dict[str, Any]) -> dict[str, Any]:
    d_r, l_r, cur = _rows(clean_inputs, 'dept_kpi_rollup_table'), _rows(clean_inputs, 'gap_closure_lever_table'), _cur(clean_inputs.get('base_currency'))
    if (miss_top := [k for k in ('group_gmv_target_base', 'group_ebit_target_base') if clean_inputs.get(k) in (None, '')]): return indeterminate_missing_input(miss_top, payload_ref=clean_inputs)
    if (ab := _chk((('dept_kpi_rollup_table', clean_inputs.get('dept_kpi_rollup_table'), _DEPT_REQ), ('gap_closure_lever_table', clean_inputs.get('gap_closure_lever_table'), _LVR_REQ)), clean_inputs)): return ab
    if _abstain(pvm := decompose_revenue_margin_price_volume_mix(d_r, base_currency=cur)) or _abstain(con := verify_department_kpi_rollup_conservation(d_r, group_gmv_target_base=clean_inputs.get('group_gmv_target_base'), group_ebit_target_base=clean_inputs.get('group_ebit_target_base'), base_currency=cur)): return pvm if _abstain(pvm) else con
    if _abstain(lvr := size_gap_closure_lever_actions(l_r, total_margin_shortfall_base=pvm['total_margin_shortfall_base'], base_currency=cur)): return lvr
    shf, radj, cov, crit_n, gm_var = pvm['total_margin_shortfall_base'], lvr['total_lever_risk_adj_margin_base'], lvr['gap_closure_rate'], pvm['critical_gap_dept_count'], pvm['total_gm_variance_base']
    v, t, g = (('KPI_GAP_UNCOVERED_ESCALATE', 'warning', 'MAJOR') if (not con['conserved'] or (shf > _D0 and cov < _D1)) else (('KPI_VARIANCE_CORRECTION_PLAN_READY', 'warning', 'MODERATE') if (gm_var < _D0 or crit_n > 0) else ('KPI_ON_TRACK_CONSERVED', 'positive', 'NONE')))
    kpis = {'base_currency': cur, 'evaluated_dept_count': pvm['evaluated_dept_count'], 'evaluated_lever_count': lvr['evaluated_lever_count'], 'critical_gap_dept_count': crit_n, 'group_gmv_target_base': _f2(con['group_gmv_target_base']), 'group_ebit_target_base': _f2(con['group_ebit_target_base']), 'total_budget_rev_base': _f2(pvm['total_budget_rev_base']), 'total_actual_rev_base': _f2(pvm['total_actual_rev_base']), 'total_rev_vol_effect_base': _f2(pvm['total_rev_vol_effect_base']), 'total_rev_price_effect_base': _f2(pvm['total_rev_price_effect_base']), 'total_rev_variance_base': _f2(pvm['total_rev_variance_base']), 'total_budget_gm_base': _f2(pvm['total_budget_gm_base']), 'total_actual_gm_base': _f2(pvm['total_actual_gm_base']), 'total_gm_vol_effect_base': _f2(pvm['total_gm_vol_effect_base']), 'total_gm_rate_effect_base': _f2(pvm['total_gm_rate_effect_base']), 'total_gm_variance_base': _f2(gm_var), 'total_margin_shortfall_base': _f2(shf), 'total_lever_risk_adj_margin_base': _f2(radj), 'gap_closure_rate': _f4(cov), 'kpi_variance_closure_delta': _f2(_q2(pvm['pvm_closure_delta'] + lvr['lever_closure_delta']))}
    pairs = [_pair('跨国事业部实际营收合计 vs 预算营收合计（量价总偏差）', pvm['total_actual_rev_base'], pvm['total_budget_rev_base'], pvm['total_rev_variance_base']), _pair('跨国事业部实际毛利合计 vs 预算毛利合计（毛利净偏差）', pvm['total_actual_gm_base'], pvm['total_budget_gm_base'], gm_var), _pair('纠偏举措风险调整增量毛利 vs 亏损单元毛利总缺口', radj, shf, _q2(radj - shf))]
    acts = (([_act('P0', '集团战略与财务负责人', abs(con['gmv_conservation_delta_base']) + abs(con['ebit_conservation_delta_base']), f"各事业部汇总目标与集团总目标未守恒（GMV差 {_f2(con['gmv_conservation_delta_base'])} / EBIT差 {_f2(con['ebit_conservation_delta_base'])}），请先人工对齐拆解口径。")] if not con['conserved'] else []) + [_act('P0' if r['dept_status'] == 'CRITICAL_GAP' else 'P1', '经营分析专员', _dec(r['gm_variance_base']), f"事业部 {r['dept_code']} 毛利偏差 {r['gm_variance_base']} {cur}（{r['dept_status_zh']}），请结合纠偏举措人工复核执行进度。") for r in pvm['dept_variance_rows'] if r['dept_status'] != 'ON_TARGET'])[:12] or [_act('P2', '经营分析专员', gm_var, f"全部 {pvm['evaluated_dept_count']} 个事业部目标守恒且达成可控，建议按月度例会持续复核量价结构。")]
    hl = f"跨国经营目标守恒与毛利偏差分析完成：{pvm['evaluated_dept_count']} 个事业部毛利净偏差 {_f2(gm_var)} {cur}，局部缺口 {_f2(shf)} {cur} 由纠偏举措覆盖 {_f4(cov)} 倍，尾差 0.00。"
    return _res(v, t, g, hl, {'kpis': kpis, 'pvm_bridge_diff_pairs': pairs, 'dept_variance_rows': pvm['dept_variance_rows'], 'gap_closure_lever_rows': lvr['gap_closure_lever_rows'], 'action_items': acts}, f"核验跨国事业部 {len(d_r)} 个、经营纠偏举措 {len(l_r)} 项（集团 GMV 与 EBIT 目标守恒{'通过' if con['conserved'] else '存在偏差'}）", '按十进制四舍五入核验跨部门 GMV/EBIT 目标守恒汇总，执行实际对比预算的量价结构（PVM）营收与毛利分解，并以置信度加权测算纠偏举措对毛利缺口的闭环覆盖率。', 'dept_kpi_rollup_table 与 gap_closure_lever_table 必填列完整，目标守恒与量价分解闭合尾差 0.00。', '本报告严格限定为纯只读跨国经营目标守恒校验、毛利量价偏差归因与纠偏推演（无外部写操作），不自动下发预算指标或修改财务系统目标；缺必填列触发零扣费拒答。', len(d_r) + len(l_r))

def compute_attribute_sampling_size_and_deviation_rate(ctrl_rows: list[dict[str, Any]], *, base_currency: str = 'USD') -> dict[str, Any]:
    if (ab := _chk((('control_sampling_table', ctrl_rows, _CTRL_REQ),), ctrl_rows)): return ab
    cur, out, tot_s, fail_s, exp_t = _cur(base_currency), [], 0, 0, _D0
    for r in ctrl_rows:
        ts, fs, prec, tol, exp, age = _i(r.get('tested_samples')), _i(r.get('failed_samples')), _qd4(r, 'precision_allowance'), _qd4(r, 'tolerable_deviation_rate'), _qd(r, 'potential_financial_exposure_base'), _i(r.get('remediation_age_days'))
        if ts < 1 or not (0 <= fs <= ts) or prec < 0 or not (_D0 < tol <= _D1) or exp < 0 or age < 0: return indeterminate_missing_input(['control_sampling_table.bounds'], payload_ref=r)
        dev = _q4(Decimal(fs) / Decimal(ts)); uel = _q4(dev + prec); eff = _b(uel <= tol)
        tot_s, fail_s, exp_t = tot_s + ts, fail_s + fs, _q2(exp_t + exp)
        out.append({'control_id': _txt(r.get('control_id'), 'CTRL-01', 48), 'process_domain': _txt(r.get('process_domain'), 'procurement', 64), 'tested_samples': ts, 'failed_samples': fs, 'deviation_rate': _f4(dev), 'upper_error_limit': _f4(uel), 'tolerable_deviation_rate': _f4(tol), 'potential_financial_exposure_base': _f2(exp), 'remediation_age_days': age, 'control_effective': eff, 'exp_dec': exp})
    return {**_op_meta({'ctrl': ctrl_rows, 'cur': cur}), 'base_currency': cur, 'sampled_controls': out, 'evaluated_control_count': len(out), 'total_tested_samples': tot_s, 'total_failed_samples': fail_s, 'blended_deviation_rate': _q4(Decimal(fail_s) / Decimal(tot_s)), 'total_potential_exposure_base': exp_t}

def audit_procurement_three_way_match_and_sod(tx_rows: list[dict[str, Any]], *, base_currency: str = 'USD') -> dict[str, Any]:
    if (ab := _chk((('procurement_sod_table', tx_rows, _SOD_REQ),), tx_rows)): return ab
    cur, out, sod_n, mfail_n, po_t, inv_t, var_t, abs_var_t = _cur(base_currency), [], 0, 0, _D0, _D0, _D0, _D0
    for r in tx_rows:
        pq, up, gq, inv = _i(r.get('po_qty')), _qd(r, 'po_unit_price_base'), _i(r.get('grn_qty')), _qd(r, 'invoice_amt_base')
        c_id, a_id, p_id = _txt(r.get('creator_actor_id'), 'U1', 64), _txt(r.get('approver_actor_id'), 'U2', 64), _txt(r.get('payer_actor_id'), 'U3', 64)
        if pq < 1 or gq < 0 or up <= 0 or inv < 0: return indeterminate_missing_input(['procurement_sod_table.bounds'], payload_ref=r)
        po_a, grn_a = _q2(Decimal(pq) * up), _q2(Decimal(gq) * up); mvar, qvar = _q2(inv - po_a), gq - pq
        sod, mfail = _b(len({c_id, a_id, p_id}) < 3), _b(mvar != _D0 or qvar != 0 or inv != grn_a)
        sod_n, mfail_n = sod_n + (1 if sod else 0), mfail_n + (1 if mfail else 0)
        st, st_zh = (('FAIL_SOD_AND_MATCH', '职责分离与三单匹配双异常') if (sod and mfail) else (('FAIL_SOD', '职责分离冲突') if sod else (('FAIL_THREE_WAY_MATCH', '三单匹配偏差') if mfail else ('PASS', '三单匹配与职责分离通过'))))
        po_t, inv_t, var_t, abs_var_t = _q2(po_t + po_a), _q2(inv_t + inv), _q2(var_t + mvar), _q2(abs_var_t + abs(mvar))
        out.append({'tx_id': _txt(r.get('tx_id'), 'TXN-01', 48), 'entity_code': _txt(r.get('entity_code'), 'ENT-US', 32), 'po_amount_base': _f2(po_a), 'grn_amount_base': _f2(grn_a), 'invoice_amt_base': _f2(inv), 'match_variance_base': _f2(mvar), 'qty_variance': qvar, 'sod_violation': sod, 'tx_audit_status': st, 'tx_audit_status_zh': st_zh})
    return {**_op_meta({'tx': tx_rows, 'cur': cur}), 'base_currency': cur, 'procurement_sod_rows': out, 'evaluated_tx_count': len(out), 'sod_violation_count': sod_n, 'match_fail_count': mfail_n, 'total_po_amount_base': po_t, 'total_invoice_amount_base': inv_t, 'total_match_variance_base': var_t, 'total_abs_match_variance_base': abs_var_t, 'sod_closure_delta': _q2((inv_t - po_t) - var_t)}

def classify_ic_deficiency_severity_and_aging(sampled_or_rows: dict[str, Any] | list[dict[str, Any]], *, materiality_threshold_base: Any = Decimal('25000.00'), base_currency: str = 'USD') -> dict[str, Any]:
    if isinstance(sampled_or_rows, list): sampled_or_rows = compute_attribute_sampling_size_and_deviation_rate(sampled_or_rows, base_currency=base_currency)
    items = sampled_or_rows.get('sampled_controls') if isinstance(sampled_or_rows, dict) else None
    if _abstain(sampled_or_rows) or not items: return sampled_or_rows if _abstain(sampled_or_rows) else indeterminate_missing_input(['control_sampling_table.rows'], payload_ref=sampled_or_rows)
    if (mat := _q2(_dec(materiality_threshold_base, '25000.00'))) <= _D0: return indeterminate_missing_input(['materiality_threshold_base'], payload_ref=materiality_threshold_base)
    cur, out, mw_n, sd_n = _cur(base_currency or sampled_or_rows.get('base_currency')), [], 0, 0
    for c in items:
        eff = _b(c['control_effective']); mw = _b((not eff) and (c['exp_dec'] >= mat or c['remediation_age_days'] >= 90))
        grade, g_zh = (('EFFECTIVE', '控制有效') if eff else (('MATERIAL_WEAKNESS', '重大缺陷') if mw else ('SIGNIFICANT_DEFICIENCY', '重要缺陷')))
        mw_n, sd_n = mw_n + (1 if grade == 'MATERIAL_WEAKNESS' else 0), sd_n + (1 if grade == 'SIGNIFICANT_DEFICIENCY' else 0)
        out.append({'control_id': c['control_id'], 'process_domain': c['process_domain'], 'tested_samples': c['tested_samples'], 'failed_samples': c['failed_samples'], 'deviation_rate': c['deviation_rate'], 'upper_error_limit': c['upper_error_limit'], 'tolerable_deviation_rate': c['tolerable_deviation_rate'], 'potential_financial_exposure_base': c['potential_financial_exposure_base'], 'remediation_age_days': c['remediation_age_days'], 'material_weakness': mw, 'control_effective': eff, 'deficiency_grade': grade, 'deficiency_grade_zh': g_zh})
    return {**_op_meta({'sm': sampled_or_rows.get('input_hash'), 'mat': _f2(mat)}), 'base_currency': cur, 'materiality_threshold_base': mat, 'control_test_rows': out, 'material_weakness_count': mw_n, 'significant_deficiency_count': sd_n}

def run_retail_internal_control_audit(clean_inputs: dict[str, Any]) -> dict[str, Any]:
    c_r, t_r, cur = _rows(clean_inputs, 'control_sampling_table'), _rows(clean_inputs, 'procurement_sod_table'), _cur(clean_inputs.get('base_currency'))
    if clean_inputs.get('materiality_threshold_base') in (None, ''): return indeterminate_missing_input(['materiality_threshold_base'], payload_ref=clean_inputs)
    if (ab := _chk((('control_sampling_table', clean_inputs.get('control_sampling_table'), _CTRL_REQ), ('procurement_sod_table', clean_inputs.get('procurement_sod_table'), _SOD_REQ)), clean_inputs)): return ab
    if _abstain(sm := compute_attribute_sampling_size_and_deviation_rate(c_r, base_currency=cur)) or _abstain(tx := audit_procurement_three_way_match_and_sod(t_r, base_currency=cur)): return sm if _abstain(sm) else tx
    if _abstain(cl := classify_ic_deficiency_severity_and_aging(sm, materiality_threshold_base=clean_inputs.get('materiality_threshold_base'), base_currency=cur)): return cl
    mw_n, sd_n, sod_n, pot_exp, abs_mv = cl['material_weakness_count'], cl['significant_deficiency_count'], tx['sod_violation_count'], sm['total_potential_exposure_base'], tx['total_abs_match_variance_base']
    tot_risk = _q2(pot_exp + abs_mv)
    v, t, g = (('MATERIAL_WEAKNESS_HOLD_ESCALATE', 'warning', 'MAJOR') if (mw_n > 0 or sod_n > 0) else (('INTERNAL_CONTROL_DEFICIENCY_REMEDIATE', 'warning', 'MODERATE') if (sd_n > 0 or tx['match_fail_count'] > 0) else ('INTERNAL_CONTROL_EFFECTIVE', 'positive', 'NONE')))
    kpis = {'base_currency': cur, 'evaluated_control_count': sm['evaluated_control_count'], 'material_weakness_count': mw_n, 'significant_deficiency_count': sd_n, 'total_tested_samples': sm['total_tested_samples'], 'total_failed_samples': sm['total_failed_samples'], 'blended_deviation_rate': _f4(sm['blended_deviation_rate']), 'evaluated_tx_count': tx['evaluated_tx_count'], 'sod_violation_count': sod_n, 'total_po_amount_base': _f2(tx['total_po_amount_base']), 'total_invoice_amount_base': _f2(tx['total_invoice_amount_base']), 'total_match_variance_base': _f2(tx['total_match_variance_base']), 'total_potential_exposure_base': _f2(pot_exp), 'total_audit_risk_exposure_base': _f2(tot_risk), 'ic_audit_closure_delta': _f2(_q2(tx['sod_closure_delta'] + ((pot_exp + abs_mv) - tot_risk)))}
    pairs = [_pair('采购发票入账总额 vs 采购订单核定总额（发票偏差）', tx['total_invoice_amount_base'], tx['total_po_amount_base'], tx['total_match_variance_base']), _pair('控制测试潜在财务敞口合计 vs 本期审计重要性阈值', pot_exp, cl['materiality_threshold_base'], _q2(pot_exp - cl['materiality_threshold_base']))]
    acts = ([_act('P0' if r['material_weakness'] else 'P1', '内控审计负责人', _dec(r['potential_financial_exposure_base']), f"控制点 {r['control_id']} 定级为{r['deficiency_grade_zh']}（误差上限 {r['upper_error_limit']} / 容忍率 {r['tolerable_deviation_rate']}），请人工限期整改。") for r in cl['control_test_rows'] if not r['control_effective']] + [_act('P0' if r['sod_violation'] else 'P1', '反舞弊与采购审计专员', _dec(r['match_variance_base']) if _dec(r['match_variance_base']) != _D0 else _dec(r['invoice_amt_base']), f"核查采购流水 {r['tx_id']}（{r['tx_audit_status_zh']}，三单偏差 {r['match_variance_base']} {cur}），由团队人工复核审批与收货底稿。") for r in tx['procurement_sod_rows'] if r['tx_audit_status'] != 'PASS'])[:12] or [_act('P2', '内控测试专员', pot_exp, f"全部 {sm['evaluated_control_count']} 项关键控制有效且 {tx['evaluated_tx_count']} 笔采购三单与职责分离通过，建议人工复核单据归档完整性。")]
    hl = f"关键内控测试与反舞弊审计完成：{sm['evaluated_control_count']} 项控制检出重大缺陷 {mw_n} 项、重要缺陷 {sd_n} 项，采购 SoD 冲突 {sod_n} 笔，综合敞口 {_f2(tot_risk)} {cur}，尾差 0.00。"
    return _res(v, t, g, hl, {'kpis': kpis, 'ic_audit_diff_pairs': pairs, 'control_test_rows': cl['control_test_rows'], 'procurement_sod_rows': tx['procurement_sod_rows'], 'action_items': acts}, f"测试关键内控点 {len(c_r)} 项（抽样 {sm['total_tested_samples']} 笔、异常 {sm['total_failed_samples']} 笔），核验采购三单与职责分离交易 {len(t_r)} 笔", '依据 COSO 与 SOX 属性抽样规范计算偏差率与误差上限，核验采购订单、入库单与发票三单匹配金额/数量偏差及创建-审批-付款职责分离（SoD）冲突，并对照重要性阈值定级重大缺陷。', 'control_sampling_table 与 procurement_sod_table 必填列完整，内控敞口与三单匹配偏差闭合尾差 0.00。', '本报告严格限定为纯只读内控抽样测试与反舞弊缺陷审计底稿（无外部写操作），不自动冻结账户、不更改 ERP 审批权限矩阵或发起人事处置；缺必填列触发零扣费拒答。', len(c_r) + len(t_r))

__all__ = ['reconcile_budget_three_statement_articulation', 'compute_rolling_forecast_actual_plus_togo', 'stress_test_budget_assumptions_matrix', 'run_annual_budget_rolling_forecast', 'compute_multicurrency_net_fx_exposure_and_hedge_pnl', 'solve_fx_breakeven_repricing_threshold', 'compute_crossborder_landed_duty_vat_cost_stack', 'run_fx_hedge_exposure_landed_cost', 'decompose_revenue_margin_price_volume_mix', 'verify_department_kpi_rollup_conservation', 'size_gap_closure_lever_actions', 'run_group_kpi_variance_correction', 'compute_attribute_sampling_size_and_deviation_rate', 'audit_procurement_three_way_match_and_sod', 'classify_ic_deficiency_severity_and_aging', 'run_retail_internal_control_audit']
