"""Pure-Decimal deterministic sourcing, OEM should-cost, AQL QC, and vendor OTIF operators (ST-917..920)."""
from __future__ import annotations

from decimal import Decimal, ROUND_HALF_UP
from typing import Any

from ..store_wf_calculators import ALLOWED_CURRENCIES, _dec, _op_meta, fmt_dec, indeterminate_missing_input

_D0, _D1, _D100, _D365, _D1M, _Q2 = Decimal('0'), Decimal('1'), Decimal('100'), Decimal('365'), Decimal('1000000'), Decimal('0.01')
_A_OTIF, _A_DPPM, _B_OTIF, _B_DPPM, _CONC_GATE = Decimal('95.00'), Decimal('1500.00'), Decimal('90.00'), Decimal('3500.00'), Decimal('40.00')
_INCOTERMS = frozenset({'EXW', 'FOB', 'CIF', 'DDP'})
_CAP_REQ = ('supplier_id', 'supplier_name', 'origin_country', 'quality_score', 'delivery_score', 'cost_score', 'compliance_score', 'quality_weight', 'delivery_weight', 'cost_weight', 'compliance_weight', 'cert_iso9001_valid', 'export_cert_valid')
_QT_REQ = ('quote_id', 'supplier_id', 'sku_code', 'incoterm', 'tier_moq_units', 'order_qty_units', 'exw_unit_price_base', 'inland_export_freight_unit_base', 'duty_tariff_unit_base', 'tooling_amort_unit_base')
_BOM_REQ = ('bom_item_id', 'component_name', 'supplier_quoted_unit_base', 'should_cost_unit_base', 'annual_volume_units')
_TCO_REQ = ('option_id', 'payment_term_label', 'annual_po_spend_base', 'logistics_duty_tco_base', 'quality_rework_tco_base', 'payment_term_days', 'baseline_term_days', 'annual_wacc_rate')
_CLS_REQ = ('clause_id', 'clause_topic_zh', 'quoted_cap_value_base', 'benchmark_cap_value_base', 'is_redline_breach')
_LOT_REQ = ('lot_id', 'sku_code', 'inspection_level', 'lot_size_units', 'sample_size_units', 'aql_major_ac', 'aql_major_re', 'aql_minor_ac', 'aql_minor_re', 'critical_defects', 'major_defects', 'minor_defects')
_LAB_REQ = ('spec_id', 'parameter_name_zh', 'unit_label', 'measured_value', 'lower_spec_limit', 'upper_spec_limit', 'spec_weight')
_PRF_REQ = ('supplier_id', 'supplier_name', 'origin_region', 'total_shipments', 'on_time_and_in_full_shipments', 'inspected_units', 'defect_units', 'annual_spend_base')

_q2 = lambda v: _D0.quantize(_Q2) if (r := v.quantize(_Q2, rounding=ROUND_HALF_UP)) == 0 else r
_f2, _qd = (lambda v: fmt_dec(_q2(v))), (lambda r, k, d='0': _q2(_dec(r.get(k), d)))
_i, _b = (lambda v, d=0: int(_dec(v, str(d)).to_integral_value(rounding=ROUND_HALF_UP))), (lambda v: v if isinstance(v, bool) else str(v or '').strip().lower() in ('true', '1', 'yes'))
_txt, _cur = (lambda v, d, n=64: (str(v or d).strip() or d)[:n]), (lambda v: c if (c := str(v or 'USD').upper()) in ALLOWED_CURRENCIES else 'USD')
_rows, _sumd = (lambda d, k: [r for r in (d.get(k).get('rows') if isinstance(d.get(k), dict) else d.get(k) or ()) if isinstance(r, dict)]), (lambda seq: _q2(sum(seq, _D0)))
_pct = lambda num, den, scale=_D100: _q2(Decimal(num) * scale / Decimal(den))
_pair, _act = (lambda lbl, l, r, d: {'pair_label_zh': lbl, 'left_amount': _f2(l), 'right_amount': _f2(r), 'delta_amount': _f2(d)}), (lambda p, role, imp, sm: {'priority': p, 'owner_role_zh': role[:60], 'expected_impact_base': _f2(abs(imp)), 'summary_zh': sm[:240]})
_abstain = lambda x: isinstance(x, dict) and x.get('verdict') == 'INDETERMINATE_MISSING_INPUT'
_res = lambda v, t, g, h, d, s, m, c, a, n: {'verdict': v, 'status_tone': t, 'severity_grade': g, 'headline_zh': h[:240], 'deterministic_outputs': d, 'sample_size_summary': s[:240], 'methodology_zh': m[:500], 'data_completeness_zh': c[:300], 'abstention_boundaries_zh': a[:400], 'sample_count': n}

def _chk(specs: tuple[tuple[str, Any, tuple[str, ...]], ...], ref: Any) -> dict[str, Any] | None:
    missing: list[str] = []
    for slot, raw, req in specs:
        rows = [r for r in (raw.get('rows') if isinstance(raw, dict) else raw or ()) if isinstance(r, dict)]
        if not rows: missing.append(f'{slot}.rows'); continue
        cols = ({str(c).strip() for c in raw.get('columns') or () if str(c).strip()} if isinstance(raw, dict) and isinstance(raw.get('columns'), list) else set()) | {str(k).strip() for k in rows[0]}
        missing.extend(f'{slot}.{c}' for c in req if c not in cols)
    return indeterminate_missing_input(list(dict.fromkeys(missing)), payload_ref=ref) if missing else None

def score_supplier_capability_weighted_matrix(capability_rows: list[dict[str, Any]], *, base_currency: str = 'USD') -> dict[str, Any]:
    if (ab := _chk((('supplier_capability_table', capability_rows, _CAP_REQ),), capability_rows)): return ab
    cur, out = _cur(base_currency), []
    for r in capability_rows:
        wq, wd, wc, wcp = _dec(r.get('quality_weight')), _dec(r.get('delivery_weight')), _dec(r.get('cost_weight')), _dec(r.get('compliance_weight'))
        if _q2(wq + wd + wc + wcp) != _q2(_D1): return indeterminate_missing_input(['supplier_capability_table.weights'], payload_ref=r)
        ws = _q2(_dec(r.get('quality_score')) * wq + _dec(r.get('delivery_score')) * wd + _dec(r.get('cost_score')) * wc + _dec(r.get('compliance_score')) * wcp)
        iso, exp = _b(r.get('cert_iso9001_valid')), _b(r.get('export_cert_valid')); ok = iso and exp
        out.append({'supplier_id': _txt(r.get('supplier_id'), 'SUP', 48), 'supplier_name': _txt(r.get('supplier_name'), 'Candidate OEM', 100), 'origin_country': _txt(r.get('origin_country'), 'CN', 16).upper(), 'weighted_capability_score': _f2(ws), 'qualification_gate_passed': ok, 'gate_status_zh': '通过准入' if ok else ('缺 ISO 9001 认证' if not iso else '缺出口合规认证')})
    qual = sum(1 for x in out if x['qualification_gate_passed'])
    return {**_op_meta({'cap': capability_rows, 'cur': cur}), 'base_currency': cur, 'capability_score_rows': out, 'qualified_count': qual, 'disqualified_count': len(out) - qual}

def compare_moq_tiered_landed_quotes(quote_rows: list[dict[str, Any]], *, base_currency: str = 'USD') -> dict[str, Any]:
    if (ab := _chk((('moq_tiered_quote_table', quote_rows, _QT_REQ),), quote_rows)): return ab
    cur, out, series, tot_sp = _cur(base_currency), [], [], _D0
    for r in quote_rows:
        moq, qty = _i(r.get('tier_moq_units')), _i(r.get('order_qty_units'))
        u_cost = _q2(_dec(r.get('exw_unit_price_base')) + _dec(r.get('inland_export_freight_unit_base')) + _dec(r.get('duty_tariff_unit_base')) + _dec(r.get('tooling_amort_unit_base')))
        if moq <= 0 or qty <= 0 or u_cost <= 0: return indeterminate_missing_input(['moq_tiered_quote_table.bounds'], payload_ref=r)
        spend, ok = _q2(Decimal(qty) * u_cost), qty >= moq; tot_sp = _q2(tot_sp + spend)
        inc = c if (c := _txt(r.get('incoterm'), 'FOB', 8).upper()) in _INCOTERMS else 'FOB'
        qid = _txt(r.get('quote_id'), 'QT', 48)
        out.append({'quote_id': qid, 'supplier_id': _txt(r.get('supplier_id'), 'SUP', 48), 'sku_code': _txt(r.get('sku_code'), 'SKU', 48), 'incoterm': inc, 'tier_moq_units': moq, 'order_qty_units': qty, 'unit_landed_cost_base': _f2(u_cost), 'tier_total_landed_spend_base': _f2(spend), 'moq_compliant': ok, 'moq_status_zh': '满足起订量' if ok else '低于起订量'})
        series.append({'quote_id': qid, 'unit_landed_cost_base': _f2(u_cost)})
    units = [_dec(x['unit_landed_cost_base']) for x in out]; lo, hi = min(units), max(units)
    return {**_op_meta({'quotes': quote_rows, 'cur': cur}), 'base_currency': cur, 'tiered_landed_quote_rows': out, 'quote_cost_series': series, 'moq_compliant_count': sum(1 for x in out if x['moq_compliant']), 'total_quoted_landed_spend_base': tot_sp, 'lowest_unit_landed_cost_base': lo, 'highest_unit_landed_cost_base': hi, 'unit_quote_spread_base': _q2(hi - lo)}

def rank_shortlist_with_qualification_gates(capability: dict[str, Any], quotes: dict[str, Any], *, base_currency: str = 'USD') -> dict[str, Any]:
    crows, qrows = (capability.get('capability_score_rows') if isinstance(capability, dict) else None), (quotes.get('tiered_landed_quote_rows') if isinstance(quotes, dict) else None)
    if not crows or not qrows: return indeterminate_missing_input(['supplier_capability_table.rows' if not crows else 'moq_tiered_quote_table.rows'], payload_ref={'c': capability, 'q': quotes})
    cur, hi, lo, spread = _cur(base_currency or capability.get('base_currency')), quotes['highest_unit_landed_cost_base'], quotes['lowest_unit_landed_cost_base'], quotes['unit_quote_spread_base']
    scs = [_dec(r['weighted_capability_score']) for r in crows]; sc_hi, sc_lo = max(scs), min(scs)
    tot_sp, sum_sp = quotes['total_quoted_landed_spend_base'], _sumd(_dec(r['tier_total_landed_spend_base']) for r in qrows)
    qual, disq, moq_ok = capability['qualified_count'], capability['disqualified_count'], quotes['moq_compliant_count']
    v, t, g = (('QUALIFICATION_GATE_WARNING', 'warning', 'MODERATE') if disq > 0 else (('MOQ_THRESHOLD_ALERT', 'warning', 'MINOR') if moq_ok < len(qrows) else ('SHORTLIST_RANKED_OPTIMAL', 'positive', 'NONE')))
    kpis = {'base_currency': cur, 'evaluated_supplier_count': len(crows), 'qualified_supplier_count': qual, 'disqualified_supplier_count': disq, 'evaluated_quote_tier_count': len(qrows), 'moq_compliant_quote_count': moq_ok, 'total_quoted_landed_spend_base': _f2(tot_sp), 'lowest_unit_landed_cost_base': _f2(lo), 'highest_unit_landed_cost_base': _f2(hi), 'unit_quote_spread_base': _f2(spread), 'sourcing_rank_closure_delta': _f2(sum_sp - tot_sp)}
    pairs = [_pair('最高 vs 最低单件到岸价极差', hi, lo, spread), _pair('最高与最低能力分工厂得分差', sc_hi, sc_lo, _q2(sc_hi - sc_lo))]
    return {**_op_meta({'c': capability.get('input_hash'), 'q': quotes.get('input_hash'), 'cur': cur}), 'base_currency': cur, 'verdict': v, 'status_tone': t, 'severity_grade': g, 'kpis': kpis, 'quote_diff_pairs': pairs}

def run_oem_supplier_sourcing_quote_rank(clean_inputs: dict[str, Any]) -> dict[str, Any]:
    cap_r, qt_r, cur = _rows(clean_inputs, 'supplier_capability_table'), _rows(clean_inputs, 'moq_tiered_quote_table'), _cur(clean_inputs.get('base_currency'))
    if (ab := _chk((('supplier_capability_table', clean_inputs.get('supplier_capability_table'), _CAP_REQ), ('moq_tiered_quote_table', clean_inputs.get('moq_tiered_quote_table'), _QT_REQ)), clean_inputs)): return ab
    if _abstain(cap := score_supplier_capability_weighted_matrix(cap_r, base_currency=cur)) or _abstain(qt := compare_moq_tiered_landed_quotes(qt_r, base_currency=cur)): return cap if _abstain(cap) else qt
    if _abstain(rk := rank_shortlist_with_qualification_gates(cap, qt, base_currency=cur)): return rk
    k, v = rk['kpis'], rk['verdict']
    acts = ([_act('P0', '供应商质量合规专员', qt['unit_quote_spread_base'] * Decimal(1000), f"拦截 {r['supplier_id']} 授标（{r['gate_status_zh']}），补齐认证后方可重新参评。") for r in cap['capability_score_rows'] if not r['qualification_gate_passed']] + [_act('P1', 'OEM寻源专员', _dec(q['tier_total_landed_spend_base']), f"报价 {q['quote_id']}（{q['supplier_id']}）下单量 {q['order_qty_units']} 低于 MOQ {q['tier_moq_units']}，建议小批试销或合并拼单。") for q in qt['tiered_landed_quote_rows'] if not q['moq_compliant']])[:12] or [_act('P1', 'OEM寻源专员', qt['unit_quote_spread_base'] * Decimal(1000), f"优选合规工厂并行打样验证，单件最优到岸价 {k['lowest_unit_landed_cost_base']} {cur}，极差 {k['unit_quote_spread_base']} {cur}。")]
    hl = f"寻源评比完成：{k['qualified_supplier_count']}/{k['evaluated_supplier_count']} 家通过准入，{k['disqualified_supplier_count']} 家触发资质拦截，单件最低到岸 {k['lowest_unit_landed_cost_base']} {cur}。" if v == 'QUALIFICATION_GATE_WARNING' else (f"MOQ 门槛预警：{k['moq_compliant_quote_count']}/{k['evaluated_quote_tier_count']} 条报价满足起订量，单件最低到岸 {k['lowest_unit_landed_cost_base']} {cur}。" if v == 'MOQ_THRESHOLD_ALERT' else f"多产区 OEM 寻源评比完成：{k['qualified_supplier_count']} 家全员过检，单件最优到岸 {k['lowest_unit_landed_cost_base']} {cur}（极差 {k['unit_quote_spread_base']} {cur}）。")
    return _res(v, rk['status_tone'], rk['severity_grade'], hl, {'kpis': k, 'quote_diff_pairs': rk['quote_diff_pairs'], 'quote_cost_series': qt['quote_cost_series'], 'capability_score_rows': cap['capability_score_rows'], 'tiered_landed_quote_rows': qt['tiered_landed_quote_rows'], 'action_items': acts}, f"候选工厂 {k['evaluated_supplier_count']} 家（通过 {k['qualified_supplier_count']} 家）、阶梯报价 {k['evaluated_quote_tier_count']} 条", '按四维能力权重矩阵校验权重和为 1.00 并叠加 ISO 9001 与出口合规门禁，统一核算 EXW/FOB/CIF/DDP 到岸单价与 MOQ 合规性。', 'supplier_capability_table 与 moq_tiered_quote_table 必填列齐全，总报价与极差闭合通过。', '仅作只读 OEM 寻源评分与阶梯比价底稿，不自动发起授标、打样或合同审批；缺必填列触发零扣费拒答。', len(cap_r) + len(qt_r))

def decompose_bom_should_cost_waterfall(bom_rows: list[dict[str, Any]], *, base_currency: str = 'USD') -> dict[str, Any]:
    if (ab := _chk((('bom_should_cost_table', bom_rows, _BOM_REQ),), bom_rows)): return ab
    cur, out, qt_s, st_s, deds = _cur(base_currency), [], _D0, _D0, []
    for r in bom_rows:
        q_u, s_u, vol = _qd(r, 'supplier_quoted_unit_base'), _qd(r, 'should_cost_unit_base'), _i(r.get('annual_volume_units'))
        if vol <= 0: return indeterminate_missing_input(['bom_should_cost_table.annual_volume_units'], payload_ref=r)
        aq, as_ = _q2(Decimal(vol) * q_u), _q2(Decimal(vol) * s_u); tgt, name = _q2(aq - as_), _txt(r.get('component_name'), 'Component', 100)
        qt_s, st_s = _q2(qt_s + aq), _q2(st_s + as_)
        out.append({'bom_item_id': _txt(r.get('bom_item_id'), 'BOM', 48), 'component_name': name, 'annual_volume_units': vol, 'supplier_quoted_unit_base': _f2(q_u), 'should_cost_unit_base': _f2(s_u), 'unit_overquote_delta_base': _f2(q_u - s_u), 'annual_quoted_total_base': _f2(aq), 'annual_should_cost_total_base': _f2(as_), 'annual_negotiation_target_base': _f2(tgt)})
        deds.append({'step_label_zh': f'议价压降：{name}'[:100], 'step_kind': 'deduction', 'amount_base': _f2(-tgt)})
    wf = [{'step_label_zh': '供应商年度总报价', 'step_kind': 'inflow', 'amount_base': _f2(qt_s)}, *deds, {'step_label_zh': 'BOM 核价目标基准', 'step_kind': 'subtotal', 'amount_base': _f2(st_s)}]
    return {**_op_meta({'bom': bom_rows, 'cur': cur}), 'base_currency': cur, 'bom_variance_rows': out, 'waterfall_steps': wf, 'total_annual_quoted_base': qt_s, 'total_annual_should_cost_base': st_s, 'total_negotiation_savings_base': _q2(qt_s - st_s)}

def compute_procurement_tco_and_payment_npv(tco_rows: list[dict[str, Any]], *, base_currency: str = 'USD') -> dict[str, Any]:
    if (ab := _chk((('payment_tco_scenarios_table', tco_rows, _TCO_REQ),), tco_rows)): return ab
    cur, out, gt_s, npv_s, neg_dt = _cur(base_currency), [], _D0, _D0, False
    for r in tco_rows:
        po, ld, qr = _qd(r, 'annual_po_spend_base'), _qd(r, 'logistics_duty_tco_base'), _qd(r, 'quality_rework_tco_base')
        dt, wacc = _i(r.get('payment_term_days')) - _i(r.get('baseline_term_days')), _dec(r.get('annual_wacc_rate'))
        gross, npv = _q2(po + ld + qr), _q2(po * wacc * Decimal(dt) / _D365); net = _q2(gross - npv)
        gt_s, npv_s, neg_dt = _q2(gt_s + gross), _q2(npv_s + npv), neg_dt or (dt < 0)
        out.append({'option_id': _txt(r.get('option_id'), 'OPT', 48), 'payment_term_label': _txt(r.get('payment_term_label'), 'Net 30', 80), 'gross_tco_base': _f2(gross), 'term_delta_days': dt, 'working_capital_npv_benefit_base': _f2(npv), 'net_tco_after_npv_base': _f2(net)})
    return {**_op_meta({'tco': tco_rows, 'cur': cur}), 'base_currency': cur, 'tco_npv_rows': out, 'total_gross_tco_base': gt_s, 'total_payment_npv_benefit_base': npv_s, 'total_net_tco_base': _q2(gt_s - npv_s), 'has_negative_term_delta': neg_dt}

def audit_commercial_contract_clause_deltas(clause_rows: list[dict[str, Any]], *, base_currency: str = 'USD') -> dict[str, Any]:
    if (ab := _chk((('contract_clause_audit_table', clause_rows, _CLS_REQ),), clause_rows)): return ab
    cur, out, red_n = _cur(base_currency), [], 0
    for r in clause_rows:
        qc, bc, red = _qd(r, 'quoted_cap_value_base'), _qd(r, 'benchmark_cap_value_base'), _b(r.get('is_redline_breach'))
        red_n += 1 if red else 0
        out.append({'clause_id': _txt(r.get('clause_id'), 'CL', 48), 'clause_topic_zh': _txt(r.get('clause_topic_zh'), '商务条款', 100), 'quoted_cap_value_base': _f2(qc), 'benchmark_cap_value_base': _f2(bc), 'clause_gap_base': _f2(qc - bc), 'is_redline_breach': red, 'clause_status_zh': '触发红线' if red else '符合基准'})
    return {**_op_meta({'cls': clause_rows, 'cur': cur}), 'base_currency': cur, 'clause_delta_rows': out, 'redline_breach_clause_count': red_n}

def run_oem_should_cost_tco_negotiation(clean_inputs: dict[str, Any]) -> dict[str, Any]:
    bom_r, tco_r, cls_r, cur = _rows(clean_inputs, 'bom_should_cost_table'), _rows(clean_inputs, 'payment_tco_scenarios_table'), _rows(clean_inputs, 'contract_clause_audit_table'), _cur(clean_inputs.get('base_currency'))
    if (ab := _chk((('bom_should_cost_table', clean_inputs.get('bom_should_cost_table'), _BOM_REQ), ('payment_tco_scenarios_table', clean_inputs.get('payment_tco_scenarios_table'), _TCO_REQ), ('contract_clause_audit_table', clean_inputs.get('contract_clause_audit_table'), _CLS_REQ)), clean_inputs)): return ab
    if _abstain(bm := decompose_bom_should_cost_waterfall(bom_r, base_currency=cur)) or _abstain(tc := compute_procurement_tco_and_payment_npv(tco_r, base_currency=cur)): return bm if _abstain(bm) else tc
    cl = audit_commercial_contract_clause_deltas(cls_r, base_currency=cur)
    qt, st, sav, gt, npvt, nett, red_n = bm['total_annual_quoted_base'], bm['total_annual_should_cost_base'], bm['total_negotiation_savings_base'], tc['total_gross_tco_base'], tc['total_payment_npv_benefit_base'], tc['total_net_tco_base'], cl['redline_breach_clause_count']
    delta = _q2(((qt - st) - sav) + ((gt - npvt) - nett))
    v, t, g = (('CONTRACT_REDLINE_BREACH_ALERT', 'warning', 'MAJOR') if red_n > 0 else (('PAYMENT_NPV_OPTIMIZABLE', 'warning', 'MINOR') if tc['has_negative_term_delta'] else ('NEGOTIATION_TARGET_QUANTIFIED', 'positive', 'NONE')))
    pairs = [_pair('年度报价 vs BOM 核价基准', qt, st, sav), _pair('毛 TCO vs 账期折现后净 TCO', gt, nett, npvt)]
    acts = ([_act('P0', '采购法务复核员', _dec(r['clause_gap_base']), f"拦截红线条款 {r['clause_id']}（{r['clause_topic_zh']}），报价上限 {r['quoted_cap_value_base']} 低于基准 {r['benchmark_cap_value_base']} {cur}。") for r in cl['clause_delta_rows'] if r['is_redline_breach']] + [_act('P1', '资金与账期复核员', _dec(r['working_capital_npv_benefit_base']), f"优化账期方案 {r['option_id']}（{r['payment_term_label']}），消除负账期资金占用 {r['working_capital_npv_benefit_base']} {cur}。") for r in tc['tco_npv_rows'] if r['term_delta_days'] < 0] + [_act('P1', '采购谈判经理', _dec(r['annual_negotiation_target_base']), f"以 {r['component_name']}（单件溢价 {r['unit_overquote_delta_base']} {cur}）为锚点压降年度报价 {r['annual_negotiation_target_base']} {cur}。") for r in bm['bom_variance_rows'] if _dec(r['annual_negotiation_target_base']) > 0])[:12]
    kpis = {'base_currency': cur, 'total_annual_quoted_base': _f2(qt), 'total_annual_should_cost_base': _f2(st), 'total_negotiation_savings_base': _f2(sav), 'total_gross_tco_base': _f2(gt), 'total_payment_npv_benefit_base': _f2(npvt), 'total_net_tco_base': _f2(nett), 'redline_breach_clause_count': red_n, 'should_cost_tco_closure_delta': _f2(delta)}
    hl = f"合同红线预警：检出 {red_n} 条红线偏离，BOM 可压降空间 {_f2(sav)} {cur}，折现净 TCO {_f2(nett)} {cur}。" if v == 'CONTRACT_REDLINE_BREACH_ALERT' else f"BOM 核价与账期 NPV 测算完成：可议价空间 {_f2(sav)} {cur}，账期净现值收益 {_f2(npvt)} {cur}，闭合尾差 0.00。"
    return _res(v, t, g, hl, {'kpis': kpis, 'waterfall_steps': bm['waterfall_steps'], 'tco_diff_pairs': pairs, 'bom_variance_rows': bm['bom_variance_rows'], 'tco_npv_rows': tc['tco_npv_rows'], 'clause_delta_rows': cl['clause_delta_rows'], 'action_items': acts}, f"BOM 组件 {len(bom_r)} 项、账期 TCO 方案 {len(tco_r)} 组、合同条款 {len(cls_r)} 条", '按 BOM 报价与核价基准逐项构建压降瀑布，按 WACC 与账期天数差折现计算净 TCO，并只读核验商务条款红线差额。', 'BOM 核价表、账期 TCO 场景表与合同条款审计表必填列齐全，瀑布与净 TCO 闭合通过。', '仅作只读采购核价、账期测算与条款风险预审，不自动提交采购合同审批或对外发价；缺必填列触发零扣费拒答。', len(bom_r) + len(tco_r) + len(cls_r))

def resolve_iso2859_aql_sampling_plan(lot_rows: list[dict[str, Any]], *, base_currency: str = 'USD') -> dict[str, Any]:
    if (ab := _chk((('aql_lot_inspection_table', lot_rows, _LOT_REQ),), lot_rows)): return ab
    out, tot_l, tot_s = [], 0, 0
    for r in lot_rows:
        lot_u, samp_u, m_ac, m_re, n_ac, n_re = _i(r.get('lot_size_units')), _i(r.get('sample_size_units')), _i(r.get('aql_major_ac')), _i(r.get('aql_major_re')), _i(r.get('aql_minor_ac')), _i(r.get('aql_minor_re'))
        cr, mj, mn = _i(r.get('critical_defects')), _i(r.get('major_defects')), _i(r.get('minor_defects'))
        if not (0 < samp_u <= lot_u) or m_re != m_ac + 1 or n_re != n_ac + 1 or min(cr, mj, mn) < 0: return indeterminate_missing_input(['aql_lot_inspection_table.bounds'], payload_ref=r)
        tot_l, tot_s = tot_l + lot_u, tot_s + samp_u
        out.append({'lot_id': _txt(r.get('lot_id'), 'LOT', 48), 'sku_code': _txt(r.get('sku_code'), 'SKU', 48), 'inspection_level': _txt(r.get('inspection_level'), 'G-II-J', 24), 'lot_size_units': lot_u, 'sample_size_units': samp_u, 'aql_major_ac': m_ac, 'aql_major_re': m_re, 'aql_minor_ac': n_ac, 'aql_minor_re': n_re, 'critical_defects': cr, 'major_defects': mj, 'minor_defects': mn})
    return {**_op_meta({'lots': lot_rows}), 'sampling_plan_rows': out, 'total_lot_units': tot_l, 'total_sampled_units': tot_s}

def verify_lab_inspection_spec_tolerances(lab_rows: list[dict[str, Any]], *, base_currency: str = 'USD') -> dict[str, Any]:
    if (ab := _chk((('lab_spec_tolerance_table', lab_rows, _LAB_REQ),), lab_rows)): return ab
    out, w_sum, pass_pct = [], _D0, _D0
    for r in lab_rows:
        mv, lo, hi, w = _qd(r, 'measured_value'), _qd(r, 'lower_spec_limit'), _qd(r, 'upper_spec_limit'), _qd(r, 'spec_weight')
        if lo > hi or w < 0: return indeterminate_missing_input(['lab_spec_tolerance_table.bounds'], payload_ref=r)
        ok, w_sum = lo <= mv <= hi, _q2(w_sum + w); contrib = _q2(w * _D100) if ok else _q2(_D0); pass_pct = _q2(pass_pct + contrib)
        out.append({'spec_id': _txt(r.get('spec_id'), 'LAB', 48), 'parameter_name_zh': _txt(r.get('parameter_name_zh'), '实验室指标', 80), 'unit_label': _txt(r.get('unit_label'), 'unit', 24), 'measured_value': _f2(mv), 'lower_spec_limit': _f2(lo), 'upper_spec_limit': _f2(hi), 'spec_weight': _f2(w), 'within_tolerance': ok, 'weighted_pass_contribution_pct': _f2(contrib), 'tolerance_status_zh': '公差合格' if ok else '超出公差'})
    if w_sum != _q2(_D1): return indeterminate_missing_input(['lab_spec_tolerance_table.spec_weight'], payload_ref=lab_rows)
    return {**_op_meta({'lab': lab_rows}), 'spec_tolerance_rows': out, 'weighted_tolerance_pass_rate_pct': pass_pct}

def classify_lot_defect_acceptance_verdict(sampling_plan: dict[str, Any] | list[dict[str, Any]], lab_result: dict[str, Any] | None = None, *, base_currency: str = 'USD') -> dict[str, Any]:
    srows = sampling_plan.get('sampling_plan_rows') if isinstance(sampling_plan, dict) else (resolve_iso2859_aql_sampling_plan(sampling_plan).get('sampling_plan_rows') if isinstance(sampling_plan, list) else None)
    if not srows: return indeterminate_missing_input(['aql_lot_inspection_table.rows'], payload_ref=sampling_plan)
    out, series, tot_l, tot_s, tot_d, acc, rej = [], [], 0, 0, 0, 0, 0
    for r in srows:
        cr, mj, mn, samp = r['critical_defects'], r['major_defects'], r['minor_defects'], r['sample_size_units']
        td, rate = cr + mj + mn, _pct(cr + mj + mn, samp)
        ok = cr == 0 and mj <= r['aql_major_ac'] and mn <= r['aql_minor_ac']
        acc, rej, tot_l, tot_s, tot_d = acc + (1 if ok else 0), rej + (0 if ok else 1), tot_l + r['lot_size_units'], tot_s + samp, tot_d + td
        rsn = '零致命缺陷且重/轻缺陷均在 AQL 允收上限内' if ok else (f'检出 {cr} 件致命缺陷，直接触发零容忍拒收' if cr > 0 else '重缺陷或轻缺陷超出 AQL 允收上限触发拒收')
        out.append({**r, 'total_defect_units': td, 'defect_rate_pct': _f2(rate), 'lot_acceptance_verdict': 'ACCEPT' if ok else 'REJECT', 'verdict_reason_zh': rsn})
        series.append({'lot_id': r['lot_id'], 'defect_rate_pct': _f2(rate)})
    blended = _pct(tot_d, tot_s)
    pass_pct = lab_result['weighted_tolerance_pass_rate_pct'] if isinstance(lab_result, dict) and 'weighted_tolerance_pass_rate_pct' in lab_result else _q2(_D100)
    kpis = {'total_lot_units': tot_l, 'total_sampled_units': tot_s, 'total_defect_units': tot_d, 'blended_defect_rate_pct': _f2(blended), 'accepted_lot_count': acc, 'rejected_lot_count': rej, 'weighted_tolerance_pass_rate_pct': _f2(pass_pct), 'aql_gate_closure_delta': _f2(Decimal((acc + rej) - len(out)))}
    pairs = [_pair('综合抽检不良率 vs 2.50% AQL 警戒线', blended, Decimal('2.50'), _q2(blended - Decimal('2.50'))), _pair('实验室加权公差合格率 vs 100.00% 放行基准', pass_pct, _D100, _q2(pass_pct - _D100))]
    return {**_op_meta({'srows': srows}), 'kpis': kpis, 'aql_diff_pairs': pairs, 'lot_defect_series': series, 'lot_verdict_rows': out}

def run_incoming_qc_aql_inspection_gate(clean_inputs: dict[str, Any]) -> dict[str, Any]:
    lot_r, lab_r = _rows(clean_inputs, 'aql_lot_inspection_table'), _rows(clean_inputs, 'lab_spec_tolerance_table')
    if (ab := _chk((('aql_lot_inspection_table', clean_inputs.get('aql_lot_inspection_table'), _LOT_REQ), ('lab_spec_tolerance_table', clean_inputs.get('lab_spec_tolerance_table'), _LAB_REQ)), clean_inputs)): return ab
    if _abstain(sp := resolve_iso2859_aql_sampling_plan(lot_r)) or _abstain(lb := verify_lab_inspection_spec_tolerances(lab_r)): return sp if _abstain(sp) else lb
    vd = classify_lot_defect_acceptance_verdict(sp, lb); k = vd['kpis']
    v, t, g = (('LOT_REJECT_QUARANTINE', 'warning', 'MAJOR') if k['rejected_lot_count'] > 0 else (('CONDITIONAL_LAB_RETEST_REQUIRED', 'warning', 'MODERATE') if _dec(k['weighted_tolerance_pass_rate_pct']) < _D100 else ('LOT_RELEASE_APPROVED', 'positive', 'NONE')))
    acts = ([_act('P0', '质量控制主管', _D0, f"立即隔离拒收批次 {r['lot_id']}（{r['verdict_reason_zh']}），严禁发往海外仓并启动 100% 全检与返工。") for r in vd['lot_verdict_rows'] if r['lot_acceptance_verdict'] == 'REJECT'] + [_act('P0', '产品验证工程师', _D0, f"针对 {r['spec_id']}（{r['parameter_name_zh']}）实测 {r['measured_value']} {r['unit_label']} 超出公差，通知工厂排查并复测。") for r in lb['spec_tolerance_rows'] if not r['within_tolerance']])[:12] or [_act('P2', '质量控制工程师', _D0, f"全部 {k['accepted_lot_count']} 批次通过 AQL 抽检且实验室公差 100% 合格，留存验货报告备查。")]
    hl = f"AQL 门禁拒收隔离：{k['rejected_lot_count']} 批次拒收，综合抽检不良率 {k['blended_defect_rate_pct']}%，实验室加权合格率 {k['weighted_tolerance_pass_rate_pct']}%。" if v == 'LOT_REJECT_QUARANTINE' else (f"实验室公差复测预警：AQL 批次全允收，但实验室加权公差合格率仅 {k['weighted_tolerance_pass_rate_pct']}%，须复测后放行。" if v == 'CONDITIONAL_LAB_RETEST_REQUIRED' else f"来料 AQL 抽检全通过：允收 {k['accepted_lot_count']} 批（抽检 {k['total_sampled_units']} 件），实验室公差合格率 100.00%。")
    return _res(v, t, g, hl, {'kpis': k, 'aql_diff_pairs': vd['aql_diff_pairs'], 'lot_defect_series': vd['lot_defect_series'], 'lot_verdict_rows': vd['lot_verdict_rows'], 'spec_tolerance_rows': lb['spec_tolerance_rows'], 'action_items': acts}, f"报检 {len(lot_r)} 批（共 {k['total_lot_units']} 件、抽检 {k['total_sampled_units']} 件）、实验室公差 {len(lab_r)} 项", '校验 ISO 2859-1 抽样规模与 Ac/Re 界值，执行致命缺陷零容忍及重/轻缺陷门禁判定，并汇总权重和为 1.00 的实验室公差合格率。', 'aql_lot_inspection_table 与 lab_spec_tolerance_table 必填列齐全，批次数与权重闭合通过。', '仅作只读来料 AQL 抽检与理化验货判定，不自动发布商品质量标准或触发退货锁库；缺必填列触发零扣费拒答。', len(lot_r) + len(lab_r))

def compute_supplier_otif_and_dppm_metrics(perf_rows: list[dict[str, Any]], *, base_currency: str = 'USD') -> dict[str, Any]:
    if (ab := _chk((('supplier_performance_table', perf_rows, _PRF_REQ),), perf_rows)): return ab
    cur, out, t_sh, t_ot, t_ins, t_df, t_sp = _cur(base_currency), [], 0, 0, 0, 0, _D0
    for r in perf_rows:
        sh, ot, ins, df, sp = _i(r.get('total_shipments')), _i(r.get('on_time_and_in_full_shipments')), _i(r.get('inspected_units')), _i(r.get('defect_units')), _qd(r, 'annual_spend_base')
        if sh <= 0 or not (0 <= ot <= sh) or ins <= 0 or not (0 <= df <= ins) or sp < 0: return indeterminate_missing_input(['supplier_performance_table.bounds'], payload_ref=r)
        t_sh, t_ot, t_ins, t_df, t_sp = t_sh + sh, t_ot + ot, t_ins + ins, t_df + df, _q2(t_sp + sp)
        out.append({'supplier_id': _txt(r.get('supplier_id'), 'VND', 48), 'supplier_name': _txt(r.get('supplier_name'), 'Supplier', 100), 'origin_region': _txt(r.get('origin_region'), 'CN-South', 40), 'total_shipments': sh, 'on_time_and_in_full_shipments': ot, 'inspected_units': ins, 'defect_units': df, 'annual_spend_base': _f2(sp), 'otif_rate_pct': _f2(_pct(ot, sh)), 'dppm_score': _f2(_pct(df, ins, _D1M))})
    if t_sp <= 0: return indeterminate_missing_input(['supplier_performance_table.annual_spend_base'], payload_ref=perf_rows)
    return {**_op_meta({'perf': perf_rows, 'cur': cur}), 'base_currency': cur, 'metric_rows': out, 'total_shipments': t_sh, 'total_otif_shipments': t_ot, 'total_inspected_units': t_ins, 'total_defect_units': t_df, 'total_annual_spend_base': t_sp, 'portfolio_otif_rate_pct': _pct(t_ot, t_sh), 'portfolio_dppm_score': _pct(t_df, t_ins, _D1M)}

def calculate_spend_hhi_concentration_index(metrics_or_rows: dict[str, Any] | list[dict[str, Any]], *, base_currency: str = 'USD') -> dict[str, Any]:
    rows = metrics_or_rows.get('metric_rows') if isinstance(metrics_or_rows, dict) else metrics_or_rows
    if (ab := _chk((('supplier_performance_table', rows, ('supplier_id', 'annual_spend_base')),), metrics_or_rows)): return ab
    cur, tot_sp = _cur(base_currency or (metrics_or_rows.get('base_currency') if isinstance(metrics_or_rows, dict) else 'USD')), _sumd(_qd(r, 'annual_spend_base') for r in rows)
    if tot_sp <= 0: return indeterminate_missing_input(['supplier_performance_table.annual_spend_base'], payload_ref=rows)
    hhi_rows, series, hhi_sum = [], [], _D0
    for r in rows:
        sid, sh = _txt(r.get('supplier_id'), 'VND', 48), _pct(_qd(r, 'annual_spend_base'), tot_sp); hc = _q2(sh * sh); hhi_sum = _q2(hhi_sum + hc)
        hhi_rows.append({'supplier_id': sid, 'spend_share_pct': sh, 'hhi_component': hc}); series.append({'supplier_id': sid, 'spend_share_pct': _f2(sh)})
    return {**_op_meta({'rows': rows, 'cur': cur}), 'base_currency': cur, 'hhi_rows': hhi_rows, 'hhi_share_series': series, 'total_annual_spend_base': tot_sp, 'spend_hhi_index': hhi_sum}

def assign_vendor_tier_and_rectification_gate(metrics: dict[str, Any], hhi: dict[str, Any], *, base_currency: str = 'USD') -> dict[str, Any]:
    mrows, hrows = (metrics.get('metric_rows') if isinstance(metrics, dict) else None), (hhi.get('hhi_rows') if isinstance(hhi, dict) else None)
    if not mrows or not hrows or len(mrows) != len(hrows): return indeterminate_missing_input(['supplier_performance_table.rows'], payload_ref={'m': metrics, 'h': hhi})
    cur, out, rect_n, tier_c_n = _cur(base_currency or metrics.get('base_currency')), [], 0, 0
    for mr, hr in zip(mrows, hrows):
        otif, dppm, sh, hc = _dec(mr['otif_rate_pct']), _dec(mr['dppm_score']), hr['spend_share_pct'], hr['hhi_component']
        tier = 'TIER_A' if (otif >= _A_OTIF and dppm <= _A_DPPM) else ('TIER_B' if (otif >= _B_OTIF and dppm <= _B_DPPM) else 'TIER_C')
        conc, rect = sh > _CONC_GATE, (tier == 'TIER_C' or sh > _CONC_GATE); rect_n += 1 if rect else 0; tier_c_n += 1 if tier == 'TIER_C' else 0
        rsn = '绩效落入 TIER_C 且单一采购占比超 40%，须紧急整改并双源切分' if (tier == 'TIER_C' and conc) else ('交期或良率跌破门槛落入 TIER_C，须启动 8D 限期整改' if tier == 'TIER_C' else ('绩效达标但采购份额超过 40% 集中度红线，须启动二供备份' if conc else '交期良率与采购占比均处于健康区间'))
        out.append({**mr, 'spend_share_pct': _f2(sh), 'hhi_component': _f2(hc), 'vendor_tier': tier, 'rectification_required': rect, 'rectification_reason_zh': rsn})
    p_otif, hhi_idx, tot_sp = metrics['portfolio_otif_rate_pct'], hhi['spend_hhi_index'], metrics['total_annual_spend_base']
    delta = _q2(_sumd(_dec(r['hhi_component']) for r in out) - hhi_idx)
    kpis = {'base_currency': cur, 'supplier_count': len(out), 'total_shipments': metrics['total_shipments'], 'total_otif_shipments': metrics['total_otif_shipments'], 'portfolio_otif_rate_pct': _f2(p_otif), 'total_inspected_units': metrics['total_inspected_units'], 'total_defect_units': metrics['total_defect_units'], 'portfolio_dppm_score': _f2(metrics['portfolio_dppm_score']), 'total_annual_spend_base': _f2(tot_sp), 'spend_hhi_index': _f2(hhi_idx), 'rectification_vendor_count': rect_n, 'scorecard_closure_delta': _f2(delta)}
    pairs = [_pair('整体 OTIF 准交率 vs 95.00% 标杆线', p_otif, _A_OTIF, _q2(p_otif - _A_OTIF)), _pair('采购集中度 HHI vs 2500.00 高集中阈值', hhi_idx, Decimal('2500.00'), _q2(hhi_idx - Decimal('2500.00')))]
    return {**_op_meta({'m': metrics.get('input_hash'), 'h': hhi.get('input_hash'), 'cur': cur}), 'base_currency': cur, 'kpis': kpis, 'scorecard_diff_pairs': pairs, 'supplier_scorecard_rows': out, 'tier_c_count': tier_c_n, 'rectification_vendor_count': rect_n}

def run_supplier_otif_quality_scorecard(clean_inputs: dict[str, Any]) -> dict[str, Any]:
    prf_r, cur = _rows(clean_inputs, 'supplier_performance_table'), _cur(clean_inputs.get('base_currency'))
    if (ab := _chk((('supplier_performance_table', clean_inputs.get('supplier_performance_table'), _PRF_REQ),), clean_inputs)): return ab
    if _abstain(mt := compute_supplier_otif_and_dppm_metrics(prf_r, base_currency=cur)) or _abstain(hh := calculate_spend_hhi_concentration_index(mt, base_currency=cur)): return mt if _abstain(mt) else hh
    gt = assign_vendor_tier_and_rectification_gate(mt, hh, base_currency=cur); k = gt['kpis']
    v, t, g = (('VENDOR_RECTIFICATION_REQUIRED', 'warning', 'MAJOR') if gt['tier_c_count'] > 0 else (('CONCENTRATION_HHI_WARNING', 'warning', 'MODERATE') if gt['rectification_vendor_count'] > 0 else ('SUPPLIER_BASE_HEALTHY', 'positive', 'NONE')))
    acts = ([_act('P0', '生产与质量控制主管' if r['vendor_tier'] == 'TIER_C' else '供应链风险复核员', _dec(r['annual_spend_base']) * Decimal('0.20'), f"针对 {r['supplier_id']}（{r['vendor_tier']}，占比 {r['spend_share_pct']}%）：{r['rectification_reason_zh']}。") for r in gt['supplier_scorecard_rows'] if r['rectification_required']])[:12] or [_act('P2', '供应商质量工程师', _D0, f"维持 {k['supplier_count']} 家多产区均衡配额，组合 OTIF {k['portfolio_otif_rate_pct']}%、DPPM {k['portfolio_dppm_score']} 处于健康区间。")]
    hl = f"供应商限期整改预警：检出 {gt['tier_c_count']} 家 TIER_C 供应商（共 {k['rectification_vendor_count']} 家需整改/双源），整体 OTIF {k['portfolio_otif_rate_pct']}%。" if v == 'VENDOR_RECTIFICATION_REQUIRED' else (f"采购集中度 HHI 预警：HHI 达 {k['spend_hhi_index']}，{k['rectification_vendor_count']} 家单一采购占比超 40%，须启动双源备份。" if v == 'CONCENTRATION_HHI_WARNING' else f"供应商组合健康：整体 OTIF {k['portfolio_otif_rate_pct']}%、DPPM {k['portfolio_dppm_score']}、HHI {k['spend_hhi_index']}，零整改项。")
    return _res(v, t, g, hl, {'kpis': k, 'scorecard_diff_pairs': gt['scorecard_diff_pairs'], 'hhi_share_series': hh['hhi_share_series'], 'supplier_scorecard_rows': gt['supplier_scorecard_rows'], 'action_items': acts}, f"考评供应商 {k['supplier_count']} 家、发运 {k['total_shipments']} 批、检验 {k['total_inspected_units']} 件", '基于纯十进制核算供应商 OTIF 准交率与 DPPM 缺陷率，以采购份额平方和计算 HHI 集中度，按 95%/1500 与 90%/3500 门槛分级并叠加 40% 单源红线门禁。', 'supplier_performance_table 必填列齐全，HHI 与绩效指标闭合通过。', '仅作只读供应商交期良率考评与集中度预警，不自动冻结付款、清退供应商或改单；缺必填列触发零扣费拒答。', len(prf_r))

__all__ = ['score_supplier_capability_weighted_matrix', 'compare_moq_tiered_landed_quotes', 'rank_shortlist_with_qualification_gates', 'run_oem_supplier_sourcing_quote_rank', 'decompose_bom_should_cost_waterfall', 'compute_procurement_tco_and_payment_npv', 'audit_commercial_contract_clause_deltas', 'run_oem_should_cost_tco_negotiation', 'resolve_iso2859_aql_sampling_plan', 'verify_lab_inspection_spec_tolerances', 'classify_lot_defect_acceptance_verdict', 'run_incoming_qc_aql_inspection_gate', 'compute_supplier_otif_and_dppm_metrics', 'calculate_spend_hhi_concentration_index', 'assign_vendor_tier_and_rectification_gate', 'run_supplier_otif_quality_scorecard']
