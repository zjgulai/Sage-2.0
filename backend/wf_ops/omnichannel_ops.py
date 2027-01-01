"""Pure-Decimal omnichannel expansion, B2B KA rebate, creator ROI, and integrated campaign operators."""
from __future__ import annotations

from decimal import Decimal, ROUND_HALF_UP
from typing import Any

from ..store_wf_calculators import ALLOWED_CURRENCIES, _dec, _op_meta, fmt_dec, indeterminate_missing_input

_D0, _D1, _D2, _D3, _D100, _D365, _Q2, _Q4 = Decimal('0'), Decimal('1'), Decimal('2'), Decimal('3'), Decimal('100'), Decimal('365'), Decimal('0.01'), Decimal('0.0001')
_OMNI_CURS = ALLOWED_CURRENCIES | {'SGD'}
_CH_REQ = ('channel_code', 'market_code', 'projected_monthly_gmv_base', 'cogs_rate', 'commission_rate', 'fulfillment_rate', 'ad_spend_rate', 'cannibalization_rate', 'existing_channel_cm_rate', 'fixed_monthly_opex_base', 'one_time_launch_capex_base')
_GRD_REQ = ('channel_code', 'min_incremental_ebitda_base', 'max_payback_months', 'compliance_ready')
_KA_REQ = ('quote_line_id', 'ka_account_code', 'sku_code', 'order_units', 'list_wholesale_unit_base', 'unit_cogs_base', 'tier_rebate_rate', 'mdf_coop_rate', 'chargeback_allowance_rate', 'payment_term_days', 'annual_wacc_rate', 'min_pocket_margin_pct')
_CRD_REQ = ('ka_account_code', 'credit_limit_base', 'existing_ar_base', 'credit_insured')
_VET_REQ = ('creator_handle', 'platform', 'audience_fit_score', 'real_engagement_rate_pct', 'suspicious_follower_pct', 'min_fit_score', 'max_suspicious_pct')
_ECO_REQ = ('creator_handle', 'samples_sent_units', 'sample_unit_cost_base', 'post_completion_rate', 'flat_fee_base', 'commission_rate', 'product_cm_rate', 'expected_attributed_gmv_base')
_CMP_REQ = ('channel_id', 'campaign_wave', 'allocated_budget_base', 'direct_incremental_gmv_base', 'halo_lift_gmv_base', 'blended_cm_rate')
_CLM_REQ = ('asset_id', 'channel_id', 'market_code', 'core_claim_aligned', 'substantiation_attached')

_q2, _q4 = (lambda v: _D0.quantize(_Q2) if (r := v.quantize(_Q2, rounding=ROUND_HALF_UP)) == 0 else r), (lambda v: _D0.quantize(_Q4) if (r := v.quantize(_Q4, rounding=ROUND_HALF_UP)) == 0 else r)
_f2, _f4, _qd = (lambda v: fmt_dec(_q2(v))), (lambda v: fmt_dec(_q4(v))), (lambda r, k, d='0': _q2(_dec(r.get(k), d)))
_i, _b = (lambda v, d=0: int(_dec(v, str(d)).to_integral_value(rounding=ROUND_HALF_UP))), (lambda v: v if isinstance(v, bool) else str(v or '').strip().lower() in ('true', '1', 'yes'))
_txt, _cur = (lambda v, d, n=64: (str(v or d).strip() or d)[:n]), (lambda v, allow=ALLOWED_CURRENCIES: c if (c := str(v or 'USD').upper()) in allow else 'USD')
_rows, _pct = (lambda d, k: [r for r in (d.get(k).get('rows') if isinstance(d.get(k), dict) else d.get(k) or ()) if isinstance(r, dict)]), (lambda num, den, scale=_D100: _q2(Decimal(num) * scale / Decimal(den)) if Decimal(den) != 0 else _q2(_D0))
_pair, _act = (lambda lbl, l, r, d: {'pair_label_zh': lbl, 'left_amount': _f2(l), 'right_amount': _f2(r), 'delta_amount': _f2(d)}), (lambda p, role, imp, sm: {'priority': p, 'owner_role_zh': _txt(role, '全渠道经营主管', 60), 'expected_impact_base': _f2(abs(imp)), 'summary_zh': _txt(sm, '请人工复核经营核算底稿。', 240)})
_abstain = lambda x: isinstance(x, dict) and x.get('verdict') == 'INDETERMINATE_MISSING_INPUT'
_res = lambda v, t, g, h, d, s, m, c, a, n: {'verdict': v, 'status_tone': t, 'severity_grade': g, 'headline_zh': _txt(h, v, 240), 'deterministic_outputs': d, 'sample_size_summary': _txt(s, f'样本 {n} 行', 240), 'methodology_zh': _txt(m, '纯十进制确定性核算。', 500), 'data_completeness_zh': _txt(c, '必填字段完整。', 300), 'abstention_boundaries_zh': _txt(a, '仅作只读核验建议。', 400), 'sample_count': n}

def _chk(specs: tuple[tuple[str, Any, tuple[str, ...]], ...], ref: Any) -> dict[str, Any] | None:
    missing: list[str] = []
    for slot, raw, req in specs:
        rows = [r for r in (raw.get('rows') if isinstance(raw, dict) else raw or ()) if isinstance(r, dict)]
        if not rows: missing.append(f'{slot}.rows'); continue
        cols = ({str(c).strip() for c in raw.get('columns') or () if str(c).strip()} if isinstance(raw, dict) and isinstance(raw.get('columns'), list) else set()) | {str(k).strip() for k in rows[0]}
        missing.extend(f'{slot}.{c}' for c in req if c not in cols or any(c not in r for r in rows))
    return indeterminate_missing_input(list(dict.fromkeys(missing)), payload_ref=ref) if missing else None

def model_marketplace_commission_fulfillment_take_rate(channel_rows: list[dict[str, Any]], *, base_currency: str = 'USD') -> dict[str, Any]:
    if (ab := _chk((('channel_unit_pnl_table', channel_rows, _CH_REQ),), channel_rows)): return ab
    cur, out, gmv_t, cm_t, capex_t = _cur(base_currency, _OMNI_CURS), [], _D0, _D0, _D0
    for r in channel_rows:
        gmv, cogs, comm, fulf, ads, cann, ecm = _qd(r, 'projected_monthly_gmv_base'), _dec(r.get('cogs_rate')), _dec(r.get('commission_rate')), _dec(r.get('fulfillment_rate')), _dec(r.get('ad_spend_rate')), _dec(r.get('cannibalization_rate')), _dec(r.get('existing_channel_cm_rate'))
        opex, capex = _qd(r, 'fixed_monthly_opex_base'), _qd(r, 'one_time_launch_capex_base')
        if gmv <= 0 or min(opex, capex) < 0 or any(not (_D0 <= x <= _D1) for x in (cogs, comm, fulf, ads, cann, ecm)): return indeterminate_missing_input(['channel_unit_pnl_table.bounds'], payload_ref=r)
        take = comm + fulf + ads; cm = _q2(gmv * (_D1 - cogs - take)); gmv_t, cm_t, capex_t = _q2(gmv_t + gmv), _q2(cm_t + cm), _q2(capex_t + capex)
        out.append({'channel_code': _txt(r.get('channel_code'), 'CH-01', 48), 'market_code': _txt(r.get('market_code'), 'US', 16), 'gmv': gmv, 'take_rate_pct': _q2(take * _D100), 'cm': cm, 'cann': cann, 'ecm': ecm, 'opex': opex, 'capex': capex})
    return {**_op_meta({'ch': channel_rows, 'cur': cur}), 'base_currency': cur, 'channel_models': out, 'total_projected_monthly_gmv_base': gmv_t, 'total_channel_cm_base': cm_t, 'total_launch_capex_base': capex_t}

def simulate_channel_cannibalization_and_incremental_ebitda(channel_model: dict[str, Any], *, base_currency: str = 'USD') -> dict[str, Any]:
    if isinstance(channel_model, list): channel_model = model_marketplace_commission_fulfillment_take_rate(channel_model, base_currency=base_currency)
    crows = channel_model.get('channel_models') if isinstance(channel_model, dict) else None
    if _abstain(channel_model) or not crows: return channel_model if _abstain(channel_model) else indeterminate_missing_input(['channel_unit_pnl_table.rows'], payload_ref=channel_model)
    cur, out, drag_t, opex_t, eb_t = _cur(base_currency or channel_model.get('base_currency'), _OMNI_CURS), [], _D0, _D0, _D0
    for c in crows:
        drag = _q2(c['gmv'] * c['cann'] * c['ecm']); inc = _q2(c['cm'] - drag - c['opex'])
        drag_t, opex_t, eb_t = _q2(drag_t + drag), _q2(opex_t + c['opex']), _q2(eb_t + inc)
        out.append({**c, 'drag': drag, 'inc_ebitda': inc})
    cm_t = channel_model['total_channel_cm_base']
    wf = [{'step_label_zh': '渠道贡献毛利总额', 'amount_base': _f2(cm_t), 'step_kind': 'inflow'}, {'step_label_zh': '存量渠道蚕食拖累', 'amount_base': _f2(-drag_t), 'step_kind': 'deduction'}, {'step_label_zh': '月度固定运营费用', 'amount_base': _f2(-opex_t), 'step_kind': 'deduction'}, {'step_label_zh': '增量月度 EBITDA', 'amount_base': _f2(eb_t), 'step_kind': 'subtotal'}]
    return {**_op_meta({'m': channel_model.get('input_hash'), 'cur': cur}), **channel_model, 'base_currency': cur, 'simulated_channels': out, 'waterfall_steps': wf, 'total_cannibalization_drag_base': drag_t, 'total_fixed_opex_base': opex_t, 'total_incremental_ebitda_base': eb_t, 'expansion_pnl_closure_delta': _f2((cm_t - drag_t - opex_t) - eb_t)}

def rank_new_channel_entry_payback_horizon(simulated: dict[str, Any], guardrail_rows: list[dict[str, Any]], *, base_currency: str = 'USD') -> dict[str, Any]:
    srows = simulated.get('simulated_channels') if isinstance(simulated, dict) else None
    if _abstain(simulated) or (ab := _chk((('channel_unit_pnl_table', srows or [], ()), ('entry_guardrail_table', guardrail_rows, _GRD_REQ)), {'s': simulated, 'g': guardrail_rows})): return simulated if _abstain(simulated) else ab
    cur, gmap, rows, app_n = _cur(base_currency or simulated.get('base_currency'), _OMNI_CURS), {_txt(r.get('channel_code'), '', 48): r for r in guardrail_rows}, [], 0
    for c in srows:
        if (gr := gmap.get(c['channel_code'])) is None: return indeterminate_missing_input([f"entry_guardrail_table.{c['channel_code']}"], payload_ref=c)
        min_eb, max_pb, comp = _qd(gr, 'min_incremental_ebitda_base'), _qd(gr, 'max_payback_months'), _b(gr.get('compliance_ready'))
        if max_pb <= 0: return indeterminate_missing_input(['entry_guardrail_table.max_payback_months'], payload_ref=gr)
        inc, cpx = c['inc_ebitda'], c['capex']
        pb = _q2(_D0) if (cpx == 0 and inc > 0) else (_q2(cpx / inc) if inc > 0 else Decimal('999.00'))
        ok = comp and inc > 0 and inc >= min_eb and pb <= max_pb; app_n += 1 if ok else 0
        dec_zh = '建议准入' if ok else ('合规未就绪拦截' if not comp else ('增量亏损暂缓' if inc <= 0 else ('EBITDA未达标' if inc < min_eb else '回本周期超限')))
        rows.append({'channel_code': c['channel_code'], 'market_code': c['market_code'], 'projected_monthly_gmv_base': _f2(c['gmv']), 'take_rate_pct': _f2(c['take_rate_pct']), 'channel_contribution_margin_base': _f2(c['cm']), 'cannibalization_margin_drag_base': _f2(c['drag']), 'fixed_monthly_opex_base': _f2(c['opex']), 'incremental_monthly_ebitda_base': _f2(inc), 'one_time_launch_capex_base': _f2(cpx), 'payback_months': _f2(pb), 'min_incremental_ebitda_base': _f2(min_eb), 'max_payback_months': _f2(max_pb), 'compliance_ready': comp, 'entry_gate_passed': ok, 'entry_decision_zh': dec_zh})
    rows.sort(key=lambda x: (not x['entry_gate_passed'], _dec(x['payback_months']), -_dec(x['incremental_monthly_ebitda_base']), x['channel_code']))
    tot_cm, tot_eb, tot_cpx = simulated['total_channel_cm_base'], simulated['total_incremental_ebitda_base'], simulated['total_launch_capex_base']
    v, t, g = (('EXPANSION_HOLD_NEGATIVE_EBITDA', 'warning', 'MAJOR') if (tot_eb <= 0 or app_n == 0) else (('EXPANSION_MIXED_GATED', 'warning', 'MODERATE') if app_n < len(rows) else ('EXPANSION_GO_SELECTIVE', 'positive', 'NONE')))
    kpis = {'base_currency': cur, 'evaluated_channel_count': len(rows), 'approved_entry_channel_count': app_n, 'total_projected_monthly_gmv_base': _f2(simulated['total_projected_monthly_gmv_base']), 'total_channel_cm_base': _f2(tot_cm), 'total_cannibalization_drag_base': _f2(simulated['total_cannibalization_drag_base']), 'total_fixed_opex_base': _f2(simulated['total_fixed_opex_base']), 'total_incremental_ebitda_base': _f2(tot_eb), 'total_launch_capex_base': _f2(tot_cpx), 'expansion_pnl_closure_delta': simulated['expansion_pnl_closure_delta']}
    pairs = [_pair('渠道贡献毛利总额 vs 增量月度 EBITDA', tot_cm, tot_eb, _q2(tot_cm - tot_eb)), _pair('一次性开站 CapEx vs 增量月度 EBITDA', tot_cpx, tot_eb, _q2(tot_cpx - tot_eb))]
    return {**_op_meta({'s': simulated.get('input_hash'), 'g': guardrail_rows, 'cur': cur}), 'base_currency': cur, 'verdict': v, 'status_tone': t, 'severity_grade': g, 'kpis': kpis, 'expansion_diff_pairs': pairs, 'channel_pnl_rows': rows}

def run_omnichannel_expansion_pnl_model(clean_inputs: dict[str, Any]) -> dict[str, Any]:
    ch_r, gr_r, cur = _rows(clean_inputs, 'channel_unit_pnl_table'), _rows(clean_inputs, 'entry_guardrail_table'), _cur(clean_inputs.get('base_currency'), _OMNI_CURS)
    if (ab := _chk((('channel_unit_pnl_table', clean_inputs.get('channel_unit_pnl_table'), _CH_REQ), ('entry_guardrail_table', clean_inputs.get('entry_guardrail_table'), _GRD_REQ)), clean_inputs)): return ab
    if _abstain(md := model_marketplace_commission_fulfillment_take_rate(ch_r, base_currency=cur)) or _abstain(sm := simulate_channel_cannibalization_and_incremental_ebitda(md, base_currency=cur)): return md if _abstain(md) else sm
    if _abstain(rk := rank_new_channel_entry_payback_horizon(sm, gr_r, base_currency=cur)): return rk
    k, v = rk['kpis'], rk['verdict']
    acts = ([_act('P0' if _dec(r['incremental_monthly_ebitda_base']) <= 0 else 'P1', '全渠道拓展负责人', _dec(r['incremental_monthly_ebitda_base']), f"暂缓或重构 {r['channel_code']}（{r['market_code']}：{r['entry_decision_zh']}，月增量 EBITDA {r['incremental_monthly_ebitda_base']} {cur}，回本 {r['payback_months']} 月）。") for r in rk['channel_pnl_rows'] if not r['entry_gate_passed']] + [_act('P1', '新平台经营分析师', _dec(r['incremental_monthly_ebitda_base']), f"优先推进 {r['channel_code']}（{r['market_code']}）立项测算，综合费率 {r['take_rate_pct']}%，回本周期 {r['payback_months']} 月。") for r in rk['channel_pnl_rows'] if r['entry_gate_passed']])[:12]
    hl = f"全渠道新平台扩张测算完成：{k['approved_entry_channel_count']}/{k['evaluated_channel_count']} 个渠道通过准入门禁，月增量 EBITDA {k['total_incremental_ebitda_base']} {cur}，尾差 0.00。"
    return _res(v, rk['status_tone'], rk['severity_grade'], hl, {'kpis': k, 'waterfall_steps': sm['waterfall_steps'], 'expansion_diff_pairs': rk['expansion_diff_pairs'], 'channel_pnl_rows': rk['channel_pnl_rows'], 'action_items': acts}, f"候选平台 {len(ch_r)} 个、准入门禁 {len(gr_r)} 组", '统一核算平台佣金、履约与广告综合费率及渠道贡献毛利，扣减存量渠道蚕食拖累与月度固定运营费，校验回本周期与合规门禁。', 'channel_unit_pnl_table 与 entry_guardrail_table 必填列齐全，盈利模型瀑布闭合通过。', '仅作只读新平台盈利测算与准入门禁底稿，不自动发起开站签约、预算划拨或外部写入；缺必填列触发零扣费拒答。', len(ch_r) + len(gr_r))

def compute_ka_wholesale_tiered_rebate_pocket_margin(quote_rows: list[dict[str, Any]], *, base_currency: str = 'USD') -> dict[str, Any]:
    if (ab := _chk((('ka_quote_tier_table', quote_rows, _KA_REQ),), quote_rows)): return ab
    cur, out, g_t, reb_t, mdf_t, cogs_t = _cur(base_currency), [], _D0, _D0, _D0, _D0
    for r in quote_rows:
        u, lp, uc, days, min_pm = _i(r.get('order_units')), _qd(r, 'list_wholesale_unit_base'), _qd(r, 'unit_cogs_base'), _i(r.get('payment_term_days')), _qd(r, 'min_pocket_margin_pct')
        rr, mr, cbr, wacc = _dec(r.get('tier_rebate_rate')), _dec(r.get('mdf_coop_rate')), _dec(r.get('chargeback_allowance_rate')), _dec(r.get('annual_wacc_rate'))
        if u <= 0 or lp <= 0 or uc < 0 or days < 0 or not (_D0 <= min_pm <= _D100) or any(not (_D0 <= x <= _D1) for x in (rr, mr, cbr, wacc)): return indeterminate_missing_input(['ka_quote_tier_table.bounds'], payload_ref=r)
        gr = _q2(Decimal(u) * lp); reb = _q2(gr * rr); mdf = _q2(gr * (mr + cbr)); cogs = _q2(Decimal(u) * uc)
        g_t, reb_t, mdf_t, cogs_t = _q2(g_t + gr), _q2(reb_t + reb), _q2(mdf_t + mdf), _q2(cogs_t + cogs)
        out.append({'quote_line_id': _txt(r.get('quote_line_id'), 'QL-01', 48), 'ka_account_code': _txt(r.get('ka_account_code'), 'KA-01', 48), 'sku_code': _txt(r.get('sku_code'), 'SKU-01', 64), 'order_units': u, 'list_u': lp, 'gross': gr, 'rebate': reb, 'mdf_cb': mdf, 'cogs': cogs, 'days': days, 'wacc': wacc, 'min_pm': min_pm})
    return {**_op_meta({'q': quote_rows, 'cur': cur}), 'base_currency': cur, 'quote_lines': out, 'total_gross_invoice_base': g_t, 'total_rebate_deduction_base': reb_t, 'total_mdf_cb_deduction_base': mdf_t, 'total_cogs_base': cogs_t}

def discount_net30_60_90_ar_carrying_cost(pocket_res: dict[str, Any], credit_rows: list[dict[str, Any]], *, base_currency: str = 'USD') -> dict[str, Any]:
    qlines = pocket_res.get('quote_lines') if isinstance(pocket_res, dict) else None
    if _abstain(pocket_res) or (ab := _chk((('ka_quote_tier_table', qlines or [], ()), ('ka_credit_guardrail_table', credit_rows, _CRD_REQ)), {'p': pocket_res, 'c': credit_rows})): return pocket_res if _abstain(pocket_res) else ab
    cur, ar_t, net_rev_t, pm_t, lines, acc_exp = _cur(base_currency or pocket_res.get('base_currency')), _D0, _D0, _D0, [], {}
    for q in qlines:
        ar_c = _q2(q['gross'] * q['wacc'] * Decimal(q['days']) / _D365); net_r = _q2(q['gross'] - q['rebate'] - q['mdf_cb'] - ar_c); pm = _q2(net_r - q['cogs'])
        ar_t, net_rev_t, pm_t = _q2(ar_t + ar_c), _q2(net_rev_t + net_r), _q2(pm_t + pm)
        acc_exp[q['ka_account_code']] = _q2(acc_exp.get(q['ka_account_code'], _D0) + q['gross'])
        lines.append({**q, 'ar_cost': ar_c, 'net_rev': net_r, 'pm': pm, 'pm_pct': _pct(pm, net_r) if net_r > 0 else _q2(_D0)})
    cmap, cr_out, cr_pass = {}, [], 0
    for c in credit_rows:
        acc, lim, ex, ins = _txt(c.get('ka_account_code'), 'KA-01', 48), _qd(c, 'credit_limit_base'), _qd(c, 'existing_ar_base'), _b(c.get('credit_insured'))
        if lim < 0 or ex < 0: return indeterminate_missing_input(['ka_credit_guardrail_table.bounds'], payload_ref=c)
        hd = _q2(lim - ex); exp = acc_exp.get(acc, _D0); ok = ins and hd > 0 and hd >= exp; cr_pass += 1 if ok else 0
        st = '授信达标' if ok else ('未投保信用险拦截' if not ins else '授信剩余额度不足')
        row = {'ka_account_code': acc, 'credit_limit_base': _f2(lim), 'existing_ar_base': _f2(ex), 'credit_headroom_base': _f2(hd), 'credit_insured': ins, 'credit_gate_passed': ok, 'credit_status_zh': st}
        cmap[acc] = row; cr_out.append(row)
    if (miss := [q['ka_account_code'] for q in qlines if q['ka_account_code'] not in cmap]): return indeterminate_missing_input([f'ka_credit_guardrail_table.{miss[0]}'], payload_ref=miss)
    return {**_op_meta({'p': pocket_res.get('input_hash'), 'c': credit_rows, 'cur': cur}), **pocket_res, 'base_currency': cur, 'ar_lines': lines, 'ka_credit_rows': cr_out, 'credit_gate_pass_count': cr_pass, 'total_ar_carrying_cost_base': ar_t, 'total_net_pocket_revenue_base': net_rev_t, 'total_pocket_margin_base': pm_t}

def audit_mdf_chargeback_and_price_floor_guardrails(ar_res: dict[str, Any], *, base_currency: str = 'USD') -> dict[str, Any]:
    alines, crows = (ar_res.get('ar_lines') if isinstance(ar_res, dict) else None), (ar_res.get('ka_credit_rows') if isinstance(ar_res, dict) else None)
    if _abstain(ar_res) or not alines or not crows: return ar_res if _abstain(ar_res) else indeterminate_missing_input(['ka_quote_tier_table.rows'], payload_ref=ar_res)
    cur, out, fl_pass = _cur(base_currency or ar_res.get('base_currency')), [], 0
    for q in alines:
        ok = q['net_rev'] > 0 and q['pm_pct'] >= q['min_pm']; fl_pass += 1 if ok else 0
        out.append({'quote_line_id': q['quote_line_id'], 'ka_account_code': q['ka_account_code'], 'sku_code': q['sku_code'], 'order_units': q['order_units'], 'list_wholesale_unit_base': _f2(q['list_u']), 'gross_invoice_base': _f2(q['gross']), 'rebate_deduction_base': _f2(q['rebate']), 'mdf_and_cb_deduction_base': _f2(q['mdf_cb']), 'ar_carrying_cost_base': _f2(q['ar_cost']), 'net_pocket_revenue_base': _f2(q['net_rev']), 'total_cogs_base': _f2(q['cogs']), 'pocket_margin_base': _f2(q['pm']), 'pocket_margin_pct': _f2(q['pm_pct']), 'min_pocket_margin_pct': _f2(q['min_pm']), 'payment_term_days': q['days'], 'price_floor_passed': ok, 'floor_status_zh': '底价达标' if ok else '跌破毛利底线'})
    g_t, reb_t, mdf_t, ar_t, net_t, cogs_t, pm_t, cr_pass = ar_res['total_gross_invoice_base'], ar_res['total_rebate_deduction_base'], ar_res['total_mdf_cb_deduction_base'], ar_res['total_ar_carrying_cost_base'], ar_res['total_net_pocket_revenue_base'], ar_res['total_cogs_base'], ar_res['total_pocket_margin_base'], ar_res['credit_gate_pass_count']
    wf = [{'step_label_zh': '批发毛开票总额', 'amount_base': _f2(g_t), 'step_kind': 'inflow'}, {'step_label_zh': '阶梯返利扣减', 'amount_base': _f2(-reb_t), 'step_kind': 'deduction'}, {'step_label_zh': 'MDF与扣款预提', 'amount_base': _f2(-mdf_t), 'step_kind': 'deduction'}, {'step_label_zh': '账期资金占用成本', 'amount_base': _f2(-ar_t), 'step_kind': 'deduction'}, {'step_label_zh': '大货销售成本', 'amount_base': _f2(-cogs_t), 'step_kind': 'deduction'}, {'step_label_zh': '净口袋毛利总额', 'amount_base': _f2(pm_t), 'step_kind': 'subtotal'}]
    fl_fail, cr_fail = fl_pass < len(out), cr_pass < len(crows)
    v, t, g = (('KA_QUOTE_BLOCKED_MARGIN_AND_CREDIT', 'warning', 'MAJOR') if ((fl_fail and cr_fail) or pm_t <= 0 or fl_pass == 0 or cr_pass == 0) else (('KA_QUOTE_PARTIAL_BREACH', 'warning', 'MODERATE') if (fl_fail or cr_fail) else ('KA_QUOTE_ALL_GATES_PASS', 'positive', 'NONE')))
    kpis = {'base_currency': cur, 'quote_line_count': len(out), 'price_floor_pass_count': fl_pass, 'credit_gate_pass_count': cr_pass, 'total_gross_invoice_base': _f2(g_t), 'total_rebate_deduction_base': _f2(reb_t), 'total_mdf_cb_deduction_base': _f2(mdf_t), 'total_ar_carrying_cost_base': _f2(ar_t), 'total_net_pocket_revenue_base': _f2(net_t), 'total_cogs_base': _f2(cogs_t), 'total_pocket_margin_base': _f2(pm_t), 'blended_pocket_margin_pct': _f2(_pct(pm_t, net_t) if net_t > 0 else _D0), 'ka_pocket_margin_closure_delta': _f2((g_t - reb_t - mdf_t - ar_t - cogs_t) - pm_t)}
    pairs = [_pair('批发毛开票总额 vs 口袋净收入总额', g_t, net_t, _q2(g_t - net_t)), _pair('口袋净收入总额 vs 净口袋毛利总额', net_t, pm_t, _q2(net_t - pm_t))]
    return {**_op_meta({'ar': ar_res.get('input_hash'), 'cur': cur}), 'base_currency': cur, 'verdict': v, 'status_tone': t, 'severity_grade': g, 'kpis': kpis, 'waterfall_steps': wf, 'quote_diff_pairs': pairs, 'ka_pocket_margin_rows': out, 'ka_credit_rows': crows}

def run_b2b_ka_retail_rebate_quote_desk(clean_inputs: dict[str, Any]) -> dict[str, Any]:
    q_r, c_r, cur = _rows(clean_inputs, 'ka_quote_tier_table'), _rows(clean_inputs, 'ka_credit_guardrail_table'), _cur(clean_inputs.get('base_currency'))
    if (ab := _chk((('ka_quote_tier_table', clean_inputs.get('ka_quote_tier_table'), _KA_REQ), ('ka_credit_guardrail_table', clean_inputs.get('ka_credit_guardrail_table'), _CRD_REQ)), clean_inputs)): return ab
    if _abstain(pk := compute_ka_wholesale_tiered_rebate_pocket_margin(q_r, base_currency=cur)) or _abstain(ar := discount_net30_60_90_ar_carrying_cost(pk, c_r, base_currency=cur)): return pk if _abstain(pk) else ar
    au = audit_mdf_chargeback_and_price_floor_guardrails(ar, base_currency=cur); k, v = au['kpis'], au['verdict']
    acts = ([_act('P0', '大客户报价审批主管', _dec(r['gross_invoice_base']), f"拦截报价行 {r['quote_line_id']}（{r['ka_account_code']}/{r['sku_code']}）：口袋毛利率 {r['pocket_margin_pct']}% 低于底线 {r['min_pocket_margin_pct']}%。") for r in au['ka_pocket_margin_rows'] if not r['price_floor_passed']] + [_act('P0', '信用与应收风控主管', _dec(r['credit_limit_base']), f"冻结客户 {r['ka_account_code']} 放货审批（{r['credit_status_zh']}，剩余可用额度 {r['credit_headroom_base']} {cur}）。") for r in au['ka_credit_rows'] if not r['credit_gate_passed']])[:12] or [_act('P2', '大客户商务经理', _dec(k['total_pocket_margin_base']), f"全部 {k['quote_line_count']} 条报价与 {k['credit_gate_pass_count']} 家客户授信门禁达标，综合口袋毛利率 {k['blended_pocket_margin_pct']}%。")]
    hl = f"大 B 商超 KA 报价核算完成：底价通过 {k['price_floor_pass_count']}/{k['quote_line_count']} 行，授信通过 {k['credit_gate_pass_count']}/{len(c_r)} 家，净口袋毛利 {k['total_pocket_margin_base']} {cur}。"
    return _res(v, au['status_tone'], au['severity_grade'], hl, {'kpis': k, 'waterfall_steps': au['waterfall_steps'], 'quote_diff_pairs': au['quote_diff_pairs'], 'ka_pocket_margin_rows': au['ka_pocket_margin_rows'], 'ka_credit_rows': au['ka_credit_rows'], 'action_items': acts}, f"KA 报价行 {len(q_r)} 条、客户授信记录 {len(c_r)} 家", '逐行扣除阶梯返利、MDF 联营、扣款预提与 Net30/60/90 账期资金占用成本核算净口袋毛利率，并同步校验客户剩余授信与信用险门禁。', 'ka_quote_tier_table 与 ka_credit_guardrail_table 必填列齐全，口袋毛利瀑布闭合通过。', '仅作只读阶梯报价核算与底价授信守门底稿，不自动对外发函报价、签约放货或修改授信配置；缺必填列触发零扣费拒答。', len(q_r) + len(c_r))

def score_creator_audience_fit_and_engagement_authenticity(vetting_rows: list[dict[str, Any]], *, base_currency: str = 'USD') -> dict[str, Any]:
    if (ab := _chk((('creator_vetting_table', vetting_rows, _VET_REQ),), vetting_rows)): return ab
    cur, out, auth_n = _cur(base_currency), [], 0
    for r in vetting_rows:
        fit, eng, sus, mfit, msus = _qd(r, 'audience_fit_score'), _qd(r, 'real_engagement_rate_pct'), _qd(r, 'suspicious_follower_pct'), _qd(r, 'min_fit_score'), _qd(r, 'max_suspicious_pct')
        if any(not (_D0 <= x <= _D100) for x in (fit, eng, sus, mfit, msus)): return indeterminate_missing_input(['creator_vetting_table.bounds'], payload_ref=r)
        ok = fit >= mfit and sus <= msus; auth_n += 1 if ok else 0
        st = '真实性通过' if ok else ('异常粉超红线' if sus > msus else '受众匹配未达标')
        out.append({'creator_handle': _txt(r.get('creator_handle'), '@creator', 64), 'platform': _txt(r.get('platform'), 'TikTok', 48), 'audience_fit_score': _f2(fit), 'real_engagement_rate_pct': _f2(eng), 'suspicious_follower_pct': _f2(sus), 'min_fit_score': _f2(mfit), 'max_suspicious_pct': _f2(msus), 'authenticity_gate_passed': ok, 'vetting_status_zh': st})
    return {**_op_meta({'v': vetting_rows, 'cur': cur}), 'base_currency': cur, 'creator_vetting_rows': out, 'vetted_creator_count': len(out), 'authentic_creator_count': auth_n}

def compute_seeding_flatfee_commission_breakeven_gmv(econ_rows: list[dict[str, Any]], *, base_currency: str = 'USD') -> dict[str, Any]:
    if (ab := _chk((('creator_economics_table', econ_rows, _ECO_REQ),), econ_rows)): return ab
    cur, out, sd_t, unp_t, ff_t, cm_t, gmv_t, con_t, net_t = _cur(base_currency), [], _D0, _D0, _D0, _D0, _D0, _D0, _D0
    for r in econ_rows:
        u, uc, ff, gmv = _i(r.get('samples_sent_units')), _qd(r, 'sample_unit_cost_base'), _qd(r, 'flat_fee_base'), _qd(r, 'expected_attributed_gmv_base')
        pcr, cr, cmr = _dec(r.get('post_completion_rate')), _dec(r.get('commission_rate')), _dec(r.get('product_cm_rate'))
        if u < 0 or min(uc, ff, gmv) < 0 or not (_D0 <= pcr <= _D1 and _D0 <= cr <= _D1 and _D0 < cmr <= _D1): return indeterminate_missing_input(['creator_economics_table.bounds'], payload_ref=r)
        sd = _q2(Decimal(u) * uc); unp = _q2(sd * (_D1 - pcr)); comm = _q2(gmv * cr); tot_c = _q2(sd + ff + comm)
        be = _q2((sd + ff) / (cmr - cr)) if cmr > cr else _q2(_D0)
        contrib = _q2(gmv * cmr); net_p = _q2(contrib - tot_c); iroas = _q2(gmv / tot_c) if tot_c > 0 else _q2(_D0)
        sd_t, unp_t, ff_t, cm_t, gmv_t, con_t, net_t = _q2(sd_t + sd), _q2(unp_t + unp), _q2(ff_t + ff), _q2(cm_t + comm), _q2(gmv_t + gmv), _q2(con_t + contrib), _q2(net_t + net_p)
        out.append({'creator_handle': _txt(r.get('creator_handle'), '@creator', 64), 'samples_sent_units': u, 'sample_unit_cost_base': _f2(uc), 'post_completion_rate': _f4(pcr), 'flat_fee_base': _f2(ff), 'commission_rate': _f4(cr), 'product_cm_rate': _f4(cmr), 'expected_attributed_gmv_base': _f2(gmv), 'seeding_cost_base': _f2(sd), 'unposted_seeding_loss_base': _f2(unp), 'expected_commission_cost_base': _f2(comm), 'total_creator_cost_base': _f2(tot_c), 'breakeven_gmv_base': _f2(be), 'expected_gross_contribution_base': _f2(contrib), 'expected_net_profit_base': _f2(net_p), 'expected_net_iroas': _f2(iroas)})
    tot_c_all = _q2(sd_t + ff_t + cm_t)
    return {**_op_meta({'e': econ_rows, 'cur': cur}), 'base_currency': cur, 'econ_rows': out, 'total_seeding_cost_base': sd_t, 'total_unposted_seeding_loss_base': unp_t, 'total_flat_fee_base': ff_t, 'total_commission_cost_base': cm_t, 'total_creator_cost_base': tot_c_all, 'total_expected_gmv_base': gmv_t, 'total_expected_contribution_base': con_t, 'total_expected_net_profit_base': net_t, 'portfolio_net_iroas': _q2(gmv_t / tot_c_all) if tot_c_all > 0 else _q2(_D0), 'creator_roi_closure_delta': _f2((con_t - tot_c_all) - net_t)}

def tier_creator_portfolio_expected_net_iroas(vetting_res: dict[str, Any], econ_res: dict[str, Any], *, base_currency: str = 'USD') -> dict[str, Any]:
    vrows, erows = (vetting_res.get('creator_vetting_rows') if isinstance(vetting_res, dict) else None), (econ_res.get('econ_rows') if isinstance(econ_res, dict) else None)
    if _abstain(vetting_res) or _abstain(econ_res) or not vrows or not erows: return (vetting_res if _abstain(vetting_res) else econ_res) if (_abstain(vetting_res) or _abstain(econ_res)) else indeterminate_missing_input(['creator_vetting_table.rows' if not vrows else 'creator_economics_table.rows'], payload_ref={'v': vetting_res, 'e': econ_res})
    cur, vmap, out, pause_n = _cur(base_currency or vetting_res.get('base_currency')), {r['creator_handle']: r for r in vrows}, [], 0
    for er in erows:
        if (vr := vmap.get(er['creator_handle'])) is None: return indeterminate_missing_input([f"creator_vetting_table.{er['creator_handle']}"], payload_ref=er)
        net_p, iroas, cmr, cr = _dec(er['expected_net_profit_base']), _dec(er['expected_net_iroas']), _dec(er['product_cm_rate']), _dec(er['commission_rate'])
        if (not vr['authenticity_gate_passed']) or net_p < 0 or cmr <= cr: tier, lbl, pause_n = 'TIER_C_PAUSE', '暂停复核', pause_n + 1
        elif iroas >= _D3 and net_p > 0: tier, lbl = 'TIER_S_SCALE', '核心放量'
        else: tier, lbl = 'TIER_A_KEEP', '稳健保留'
        out.append({**er, 'portfolio_tier': tier, 'tier_label_zh': lbl})
    sd_t, unp_t, tot_c, con_t, net_t = econ_res['total_seeding_cost_base'], econ_res['total_unposted_seeding_loss_base'], econ_res['total_creator_cost_base'], econ_res['total_expected_contribution_base'], econ_res['total_expected_net_profit_base']
    v, t, g = (('HIGH_SEEDING_LOSS_PAUSE_REVIEW', 'warning', 'MAJOR') if (net_t <= 0 or pause_n == len(out) or (sd_t > 0 and unp_t * _D2 > sd_t)) else (('MIXED_TIER_SEEDING_OPTIMIZE', 'warning', 'MODERATE') if (pause_n > 0 or vetting_res['authentic_creator_count'] < vetting_res['vetted_creator_count']) else ('CREATOR_PORTFOLIO_SCALE_READY', 'positive', 'NONE')))
    kpis = {'base_currency': cur, 'vetted_creator_count': vetting_res['vetted_creator_count'], 'authentic_creator_count': vetting_res['authentic_creator_count'], 'total_seeding_cost_base': _f2(sd_t), 'total_unposted_seeding_loss_base': _f2(unp_t), 'total_flat_fee_base': _f2(econ_res['total_flat_fee_base']), 'total_commission_cost_base': _f2(econ_res['total_commission_cost_base']), 'total_creator_cost_base': _f2(tot_c), 'total_expected_gmv_base': _f2(econ_res['total_expected_gmv_base']), 'total_expected_contribution_base': _f2(con_t), 'total_expected_net_profit_base': _f2(net_t), 'portfolio_net_iroas': _f2(econ_res['portfolio_net_iroas']), 'creator_roi_closure_delta': econ_res['creator_roi_closure_delta']}
    pairs = [_pair('预期毛利贡献总额 vs 达人综合投入总成本', con_t, tot_c, net_t), _pair('寄样总成本 vs 未发帖寄样损耗', sd_t, unp_t, _q2(sd_t - unp_t))]
    return {**_op_meta({'v': vetting_res.get('input_hash'), 'e': econ_res.get('input_hash'), 'cur': cur}), 'base_currency': cur, 'verdict': v, 'status_tone': t, 'severity_grade': g, 'kpis': kpis, 'creator_economics_diff_pairs': pairs, 'creator_vetting_rows': vrows, 'creator_roi_rows': out}

def run_creator_affiliate_roi_commission(clean_inputs: dict[str, Any]) -> dict[str, Any]:
    v_r, e_r, cur = _rows(clean_inputs, 'creator_vetting_table'), _rows(clean_inputs, 'creator_economics_table'), _cur(clean_inputs.get('base_currency'))
    if (ab := _chk((('creator_vetting_table', clean_inputs.get('creator_vetting_table'), _VET_REQ), ('creator_economics_table', clean_inputs.get('creator_economics_table'), _ECO_REQ)), clean_inputs)): return ab
    if _abstain(vt := score_creator_audience_fit_and_engagement_authenticity(v_r, base_currency=cur)) or _abstain(ec := compute_seeding_flatfee_commission_breakeven_gmv(e_r, base_currency=cur)): return vt if _abstain(vt) else ec
    if _abstain(tr := tier_creator_portfolio_expected_net_iroas(vt, ec, base_currency=cur)): return tr
    k, v = tr['kpis'], tr['verdict']
    acts = ([_act('P0', '达人投放风控专员', _dec(r['total_creator_cost_base']), f"暂停复核达人 {r['creator_handle']}（{r['tier_label_zh']}）：预期净利 {r['expected_net_profit_base']} {cur}，未发帖损耗 {r['unposted_seeding_loss_base']} {cur}。") for r in tr['creator_roi_rows'] if r['portfolio_tier'] == 'TIER_C_PAUSE'] + [_act('P1', '联盟营销经理', _dec(r['expected_net_profit_base']), f"优先扩量达人 {r['creator_handle']}（保本 GMV {r['breakeven_gmv_base']} {cur}，净 iROAS {r['expected_net_iroas']} 倍）。") for r in tr['creator_roi_rows'] if r['portfolio_tier'] == 'TIER_S_SCALE'])[:12] or [_act('P2', '联盟营销专员', _dec(k['total_expected_net_profit_base']), f"维持 {k['authentic_creator_count']} 位真实达人合作排期，组合净 iROAS {k['portfolio_net_iroas']} 倍。")]
    hl = f"海外达人筛选与佣金测算完成：真实性通过 {k['authentic_creator_count']}/{k['vetted_creator_count']} 人，预期净利 {k['total_expected_net_profit_base']} {cur}（组合净 iROAS {k['portfolio_net_iroas']} 倍）。"
    return _res(v, tr['status_tone'], tr['severity_grade'], hl, {'kpis': k, 'creator_economics_diff_pairs': tr['creator_economics_diff_pairs'], 'creator_vetting_rows': tr['creator_vetting_rows'], 'creator_roi_rows': tr['creator_roi_rows'], 'action_items': acts}, f"核验达人 {len(v_r)} 位、经济测算 {len(e_r)} 组", '核验受众匹配分与疑似异常粉红线，精确核算寄样成本、未发帖损耗、固定坑位费与联盟佣金保本 GMV 并输出净 iROAS 分层。', 'creator_vetting_table 与 creator_economics_table 必填列齐全，成本收益闭合通过。', '仅作只读达人筛选与佣金保本测算底稿，不自动发起邀约、寄样出库或佣金付款；缺必填列触发零扣费拒答。', len(v_r) + len(e_r))

def allocate_brand_and_content_channel_budget_mix(budget_rows: list[dict[str, Any]], *, base_currency: str = 'USD') -> dict[str, Any]:
    if (ab := _chk((('campaign_channel_budget_table', budget_rows, _CMP_REQ),), budget_rows)): return ab
    cur, items, bud_t = _cur(base_currency), [], _D0
    for r in budget_rows:
        bud, dgmv, hgmv, cmr = _qd(r, 'allocated_budget_base'), _qd(r, 'direct_incremental_gmv_base'), _qd(r, 'halo_lift_gmv_base'), _dec(r.get('blended_cm_rate'))
        if min(bud, dgmv, hgmv) < 0 or not (_D0 < cmr <= _D1): return indeterminate_missing_input(['campaign_channel_budget_table.bounds'], payload_ref=r)
        bud_t = _q2(bud_t + bud); items.append({'channel_id': _txt(r.get('channel_id'), 'CH-01', 64), 'campaign_wave': _txt(r.get('campaign_wave'), 'W1', 48), 'bud': bud, 'dgmv': dgmv, 'hgmv': hgmv, 'cmr': cmr})
    if bud_t <= 0: return indeterminate_missing_input(['campaign_channel_budget_table.allocated_budget_base'], payload_ref=budget_rows)
    for it in items: it['share_pct'] = _pct(it['bud'], bud_t)
    return {**_op_meta({'b': budget_rows, 'cur': cur}), 'base_currency': cur, 'allocated_channels': items, 'total_allocated_budget_base': bud_t}

def decompose_halo_lift_and_incremental_contribution(allocated: dict[str, Any] | list[dict[str, Any]], *, base_currency: str = 'USD') -> dict[str, Any]:
    if isinstance(allocated, list): allocated = allocate_brand_and_content_channel_budget_mix(allocated, base_currency=base_currency)
    items = allocated.get('allocated_channels') if isinstance(allocated, dict) else None
    if _abstain(allocated) or not items: return allocated if _abstain(allocated) else indeterminate_missing_input(['campaign_channel_budget_table.rows'], payload_ref=allocated)
    cur, out, d_t, h_t, inc_t, con_t, net_t, dcon_t, neg_n = _cur(base_currency or allocated.get('base_currency')), [], _D0, _D0, _D0, _D0, _D0, _D0, 0
    for it in items:
        igmv = _q2(it['dgmv'] + it['hgmv']); con = _q2(igmv * it['cmr']); dcon = _q2(it['dgmv'] * it['cmr']); net = _q2(con - it['bud'])
        iroas = _q2(igmv / it['bud']) if it['bud'] > 0 else _q2(_D0); proi = _q2(net / it['bud']) if it['bud'] > 0 else _q2(_D0)
        tag = '高效增利' if (net > 0 and iroas >= _D3) else ('正向保本' if net >= 0 else '负向待调仓'); neg_n += 1 if net < 0 else 0
        d_t, h_t, inc_t, con_t, net_t, dcon_t = _q2(d_t + it['dgmv']), _q2(h_t + it['hgmv']), _q2(inc_t + igmv), _q2(con_t + con), _q2(net_t + net), _q2(dcon_t + dcon)
        out.append({'channel_id': it['channel_id'], 'campaign_wave': it['campaign_wave'], 'allocated_budget_base': _f2(it['bud']), 'direct_incremental_gmv_base': _f2(it['dgmv']), 'halo_lift_gmv_base': _f2(it['hgmv']), 'blended_cm_rate': _f4(it['cmr']), 'total_incremental_gmv_base': _f2(igmv), 'incremental_contribution_base': _f2(con), 'net_campaign_profit_base': _f2(net), 'channel_iroas': _f2(iroas), 'channel_profit_roi': _f2(proi), 'budget_share_pct': _f2(it['share_pct']), 'efficiency_tag_zh': tag})
    bud_t, hcon_t = allocated['total_allocated_budget_base'], _q2(con_t - dcon_t)
    wf = [{'step_label_zh': '直接增量毛利贡献', 'amount_base': _f2(dcon_t), 'step_kind': 'inflow'}, {'step_label_zh': '光环拉动毛利贡献', 'amount_base': _f2(hcon_t), 'step_kind': 'inflow'}, {'step_label_zh': '全渠道传播总预算', 'amount_base': _f2(-bud_t), 'step_kind': 'deduction'}, {'step_label_zh': '整合传播净增量利润', 'amount_base': _f2(net_t), 'step_kind': 'subtotal'}]
    return {**_op_meta({'a': allocated.get('input_hash'), 'cur': cur}), **allocated, 'base_currency': cur, 'campaign_channel_rows': out, 'waterfall_steps': wf, 'total_direct_gmv_base': d_t, 'total_halo_lift_gmv_base': h_t, 'total_incremental_gmv_base': inc_t, 'total_incremental_contribution_base': con_t, 'total_net_campaign_profit_base': net_t, 'blended_campaign_iroas': _q2(inc_t / bud_t), 'negative_channel_count': neg_n, 'campaign_halo_closure_delta': _f2((con_t - bud_t) - net_t)}

def verify_cross_channel_messaging_claim_consistency(claim_rows: list[dict[str, Any]], *, base_currency: str = 'USD') -> dict[str, Any]:
    if (ab := _chk((('claim_consistency_table', claim_rows, _CLM_REQ),), claim_rows)): return ab
    cur, out, pass_n = _cur(base_currency), [], 0
    for r in claim_rows:
        aln, sub = _b(r.get('core_claim_aligned')), _b(r.get('substantiation_attached')); ok = aln and sub; pass_n += 1 if ok else 0
        st = '核验通过' if ok else ('口径与实证双缺' if (not aln and not sub) else ('需对齐核心卖点' if not aln else '需补齐实证附件'))
        out.append({'asset_id': _txt(r.get('asset_id'), 'AST-001', 48), 'channel_id': _txt(r.get('channel_id'), 'CH-01', 64), 'market_code': _txt(r.get('market_code'), 'US', 8), 'core_claim_aligned': aln, 'substantiation_attached': sub, 'claim_gate_passed': ok, 'alignment_label_zh': '口径一致' if aln else '口径偏离', 'substantiation_label_zh': '实证完备' if sub else '缺失实证', 'audit_status_zh': st})
    return {**_op_meta({'c': claim_rows, 'cur': cur}), 'base_currency': cur, 'claim_audit_rows': out, 'audited_claim_count': len(out), 'claim_consistency_pass_count': pass_n, 'claim_consistency_pass_rate_pct': _pct(pass_n, len(out))}

def run_integrated_campaign_budget_iroas(clean_inputs: dict[str, Any]) -> dict[str, Any]:
    b_r, c_r, cur = _rows(clean_inputs, 'campaign_channel_budget_table'), _rows(clean_inputs, 'claim_consistency_table'), _cur(clean_inputs.get('base_currency'))
    if (ab := _chk((('campaign_channel_budget_table', clean_inputs.get('campaign_channel_budget_table'), _CMP_REQ), ('claim_consistency_table', clean_inputs.get('claim_consistency_table'), _CLM_REQ)), clean_inputs)): return ab
    if _abstain(al := allocate_brand_and_content_channel_budget_mix(b_r, base_currency=cur)) or _abstain(hl := decompose_halo_lift_and_incremental_contribution(al, base_currency=cur)): return al if _abstain(al) else hl
    cl = verify_cross_channel_messaging_claim_consistency(c_r, base_currency=cur)
    net_t, bud_t, con_t, pass_n, aud_n = hl['total_net_campaign_profit_base'], hl['total_allocated_budget_base'], hl['total_incremental_contribution_base'], cl['claim_consistency_pass_count'], cl['audited_claim_count']
    v, t, g = (('NEGATIVE_CAMPAIGN_ROI_REALLOCATE', 'warning', 'MAJOR') if net_t <= 0 else (('MIXED_CHANNEL_HALO_CLAIM_GAPS', 'warning', 'MODERATE') if (pass_n < aud_n or hl['negative_channel_count'] > 0) else ('CAMPAIGN_HALO_PROFITABLE_ALIGNED', 'positive', 'NONE')))
    kpis = {'base_currency': cur, 'channel_count': len(b_r), 'total_allocated_budget_base': _f2(bud_t), 'total_direct_gmv_base': _f2(hl['total_direct_gmv_base']), 'total_halo_lift_gmv_base': _f2(hl['total_halo_lift_gmv_base']), 'total_incremental_gmv_base': _f2(hl['total_incremental_gmv_base']), 'total_incremental_contribution_base': _f2(con_t), 'total_net_campaign_profit_base': _f2(net_t), 'blended_campaign_iroas': _f2(hl['blended_campaign_iroas']), 'audited_claim_count': aud_n, 'claim_consistency_pass_count': pass_n, 'claim_consistency_pass_rate_pct': _f2(cl['claim_consistency_pass_rate_pct']), 'campaign_halo_closure_delta': hl['campaign_halo_closure_delta']}
    pairs = [_pair('直接增量 GMV vs 光环拉动 GMV', hl['total_direct_gmv_base'], hl['total_halo_lift_gmv_base'], _q2(hl['total_direct_gmv_base'] - hl['total_halo_lift_gmv_base'])), _pair('增量毛利贡献总额 vs 全渠道传播总预算', con_t, bud_t, net_t)]
    acts = ([_act('P0', '品牌传播合规专员', bud_t, f"整改传播素材 {r['asset_id']}（{r['channel_id']}/{r['market_code']}：{r['audit_status_zh']}），补齐实证并对齐核心卖点。") for r in cl['claim_audit_rows'] if not r['claim_gate_passed']] + [_act('P1', '整合营销负责人', _dec(r['net_campaign_profit_base']), f"重估渠道 {r['channel_id']}（{r['campaign_wave']}）预算配比，当前净增量利润 {r['net_campaign_profit_base']} {cur}，iROAS {r['channel_iroas']} 倍。") for r in hl['campaign_channel_rows'] if _dec(r['net_campaign_profit_base']) < 0])[:12] or [_act('P2', '整合营销负责人', net_t, f"全部 {aud_n} 份素材口径合规，全渠道净增量利润 {kpis['total_net_campaign_profit_base']} {cur}，混合 iROAS {kpis['blended_campaign_iroas']} 倍。")]
    h_zh = f"全渠道传播复盘完成：混合 iROAS {kpis['blended_campaign_iroas']} 倍，净增量利润 {kpis['total_net_campaign_profit_base']} {cur}，口径通过 {pass_n}/{aud_n} 份，尾差 0.00。"
    return _res(v, t, g, h_zh, {'kpis': kpis, 'waterfall_steps': hl['waterfall_steps'], 'campaign_diff_pairs': pairs, 'campaign_channel_rows': hl['campaign_channel_rows'], 'claim_audit_rows': cl['claim_audit_rows'], 'action_items': acts}, f"复盘渠道 {len(b_r)} 个、核验传播素材 {aud_n} 份", '按渠道核算传播预算占比、直接增量与光环拉动 GMV 及增量毛利贡献瀑布，同步核验跨渠道核心卖点一致与实证附件完备率。', 'campaign_channel_budget_table 与 claim_consistency_table 必填列齐全，光环复盘瀑布闭合通过。', '仅作只读全渠道品牌传播预算复盘与口径核验底稿，不自动修改投放预算或发布对外稿件；缺必填列触发零扣费拒答。', len(b_r) + len(c_r))

__all__ = ['model_marketplace_commission_fulfillment_take_rate', 'simulate_channel_cannibalization_and_incremental_ebitda', 'rank_new_channel_entry_payback_horizon', 'run_omnichannel_expansion_pnl_model', 'compute_ka_wholesale_tiered_rebate_pocket_margin', 'discount_net30_60_90_ar_carrying_cost', 'audit_mdf_chargeback_and_price_floor_guardrails', 'run_b2b_ka_retail_rebate_quote_desk', 'score_creator_audience_fit_and_engagement_authenticity', 'compute_seeding_flatfee_commission_breakeven_gmv', 'tier_creator_portfolio_expected_net_iroas', 'run_creator_affiliate_roi_commission', 'allocate_brand_and_content_channel_budget_mix', 'decompose_halo_lift_and_incremental_contribution', 'verify_cross_channel_messaging_claim_consistency', 'run_integrated_campaign_budget_iroas']
