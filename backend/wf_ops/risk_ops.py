"""Pure-Decimal account health POA, brand IP contract, batch safety recall, and anti-fraud operators."""
from __future__ import annotations

from decimal import Decimal, ROUND_HALF_UP
from typing import Any

from ..store_wf_calculators import ALLOWED_CURRENCIES, _dec, _op_meta, fmt_dec, indeterminate_missing_input

_D0, _D1, _D2, _D100, _D95, _D25K = Decimal('0'), Decimal('1'), Decimal('2'), Decimal('100'), Decimal('95.00'), Decimal('25000.00')
_Q2, _Q4, _D025 = Decimal('0.01'), Decimal('0.0001'), Decimal('0.25')
_AH_REQ = ('store_code', 'marketplace', 'total_orders', 'defect_orders', 'late_ship_orders', 'valid_tracking_orders', 'odr_limit_pct', 'lsr_limit_pct', 'vtr_min_pct', 'ahr_score', 'ahr_deactivation_floor')
_PV_REQ = ('violation_id', 'store_code', 'policy_category', 'severity_points', 'at_risk_funds_base', 'required_evidence_items', 'verified_evidence_items')
_RED_REQ = ('clause_id', 'counterparty_code', 'clause_topic', 'counterparty_liability_cap_base', 'standard_liability_cap_base', 'signatory_authorized', 'jurisdiction_acceptable')
_IP_REQ = ('dispute_id', 'sku_code', 'ip_right_type', 'frozen_escrow_base', 'estimated_settlement_base', 'defense_legal_fee_base', 'insurance_recovery_base')
_LOT_REQ = ('lot_id', 'sku_code', 'channel_node', 'produced_units', 'shipped_to_buyer_units', 'warehouse_hold_units', 'unit_cogs_base', 'reverse_logistics_unit_base', 'disposal_unit_base', 'remediation_credit_unit_base')
_INC_REQ = ('incident_id', 'lot_id', 'regulatory_regime', 'reported_incidents', 'injury_or_thermal_flag', 'mandatory_report_threshold')
_ORD_REQ = ('order_ref', 'channel', 'order_amount_base', 'unit_margin_rate', 'avs_mismatch', 'cvv_mismatch', 'bin_ip_country_mismatch', 'velocity_24h_count', 'fraud_prob_rate', 'chargeback_fee_base')
_CUT_REQ = ('cutoff_score', 'blocked_fraud_orders', 'blocked_fraud_gmv_base', 'false_decline_orders', 'false_decline_margin_loss_base', 'escaped_fraud_orders', 'escaped_fraud_loss_base', 'escaped_cb_fees_base')
_SEV_RANK = {'CLASS_III_ADVISORY': 0, 'CLASS_II_MANDATORY': 1, 'CLASS_I_CRITICAL': 2}

_q2 = lambda v: _D0.quantize(_Q2) if (r := v.quantize(_Q2, rounding=ROUND_HALF_UP)) == 0 else r
_q4 = lambda v: _D0.quantize(_Q4) if (r := v.quantize(_Q4, rounding=ROUND_HALF_UP)) == 0 else r
_f2, _f4, _qd = (lambda v: fmt_dec(_q2(v))), (lambda v: fmt_dec(_q4(v))), (lambda r, k, d='0': _q2(_dec(r.get(k), d)))
_i, _b = (lambda v, d=0: int(_dec(v, str(d)).to_integral_value(rounding=ROUND_HALF_UP))), (lambda v: v if isinstance(v, bool) else str(v or '').strip().lower() in ('true', '1', 'yes'))
_txt, _cur = (lambda v, d, n=64: (str(v or d).strip() or d)[:n]), (lambda v: c if (c := str(v or 'USD').upper()) in ALLOWED_CURRENCIES else 'USD')
_rows, _sumd = (lambda d, k: [r for r in (d.get(k).get('rows') if isinstance(d.get(k), dict) else d.get(k) or ()) if isinstance(r, dict)]), (lambda seq: _q2(sum(seq, _D0)))
_pct = lambda num, den: _q2(Decimal(num) * _D100 / Decimal(den))
_pair, _act = (lambda lbl, l, r, d: {'pair_label_zh': lbl, 'left_amount': _f2(l), 'right_amount': _f2(r), 'delta_amount': _f2(d)}), (lambda p, role, imp, sm: {'priority': p, 'owner_role_zh': role[:60], 'expected_impact_base': _f2(abs(imp)), 'summary_zh': sm[:240]})
_abstain = lambda x: isinstance(x, dict) and x.get('verdict') == 'INDETERMINATE_MISSING_INPUT'
_res = lambda v, t, g, h, d, s, m, c, a, n: {'verdict': v, 'status_tone': t, 'severity_grade': g, 'headline_zh': h[:240], 'deterministic_outputs': d, 'sample_size_summary': s[:240], 'methodology_zh': m[:500], 'data_completeness_zh': c[:300], 'abstention_boundaries_zh': a[:400], 'sample_count': n}

def _chk(specs: tuple[tuple[str, Any, tuple[str, ...]], ...], ref: Any) -> dict[str, Any] | None:
    missing: list[str] = []
    for slot, raw, req in specs:
        rows = [r for r in (raw.get('rows') if isinstance(raw, dict) else raw or ()) if isinstance(r, dict)]
        if not rows: missing.append(f'{slot}.rows'); continue
        cols = ({str(c).strip() for c in raw.get('columns') or () if str(c).strip()} if isinstance(raw, dict) and isinstance(raw.get('columns'), list) else set()) | {str(k).strip() for k in rows[0]}
        missing.extend(f'{slot}.{c}' for c in req if c not in cols or any(c not in r for r in rows))
    return indeterminate_missing_input(list(dict.fromkeys(missing)), payload_ref=ref) if missing else None

def compute_odr_lsr_vtr_account_health_buffer(metric_rows: list[dict[str, Any]], *, base_currency: str = 'USD') -> dict[str, Any]:
    if (ab := _chk((('account_metrics_table', metric_rows, _AH_REQ),), metric_rows)): return ab
    cur, out, t_o, t_d, t_l, t_v, risk_n, tight_n = _cur(base_currency), [], 0, 0, 0, 0, 0, 0
    for r in metric_rows:
        tot_o, def_o, late_o, vtr_o = _i(r.get('total_orders')), _i(r.get('defect_orders')), _i(r.get('late_ship_orders')), _i(r.get('valid_tracking_orders'))
        odr_l, lsr_l, vtr_m, ahr, ahr_f = _qd(r, 'odr_limit_pct'), _qd(r, 'lsr_limit_pct'), _qd(r, 'vtr_min_pct'), _i(r.get('ahr_score')), _i(r.get('ahr_deactivation_floor'))
        if tot_o < 1 or not (0 <= def_o <= tot_o and 0 <= late_o <= tot_o and 0 <= vtr_o <= tot_o) or odr_l <= 0 or lsr_l <= 0 or not (_D0 < vtr_m <= _D100) or ahr < 0 or ahr_f < 0:
            return indeterminate_missing_input(['account_metrics_table.bounds'], payload_ref=r)
        odr, lsr, vtr = _pct(def_o, tot_o), _pct(late_o, tot_o), _pct(vtr_o, tot_o)
        ob, lb, vb, abuf = _q2(odr_l - odr), _q2(lsr_l - lsr), _q2(vtr - vtr_m), ahr - ahr_f
        deact = ob < _D0 or lb < _D0 or vb < _D0 or abuf < 0
        tight = (not deact) and (ob < _D025 or lb < _D1 or vb < _D2 or abuf < 50)
        t_o, t_d, t_l, t_v, risk_n, tight_n = t_o + tot_o, t_d + def_o, t_l + late_o, t_v + vtr_o, risk_n + (1 if deact else 0), tight_n + (1 if tight else 0)
        out.append({'store_code': _txt(r.get('store_code'), 'STORE-01', 48), 'marketplace': _txt(r.get('marketplace'), 'US', 48), 'total_orders': tot_o, 'defect_orders': def_o, 'late_ship_orders': late_o, 'valid_tracking_orders': vtr_o, 'odr_pct': _f2(odr), 'lsr_pct': _f2(lsr), 'vtr_pct': _f2(vtr), 'odr_limit_pct': _f2(odr_l), 'lsr_limit_pct': _f2(lsr_l), 'vtr_min_pct': _f2(vtr_m), 'odr_buffer_pct': _f2(ob), 'lsr_buffer_pct': _f2(lb), 'vtr_buffer_pct': _f2(vb), 'ahr_score': ahr, 'ahr_deactivation_floor': ahr_f, 'ahr_buffer_points': abuf, 'deactivation_risk_flag': deact, 'health_tier_zh': '停用高风险' if deact else ('缓冲预警' if tight else '健康达标')})
    return {**_op_meta({'ah': metric_rows, 'cur': cur}), 'base_currency': cur, 'account_health_rows': out, 'evaluated_store_count': len(out), 'deactivation_risk_store_count': risk_n, 'tight_buffer_store_count': tight_n, 'total_orders_evaluated': t_o, 'blended_odr_pct': _pct(t_d, t_o), 'blended_lsr_pct': _pct(t_l, t_o), 'blended_vtr_pct': _pct(t_v, t_o)}

def score_policy_violation_deactivation_risk(violation_rows: list[dict[str, Any]], health_res: dict[str, Any] | None = None, *, base_currency: str = 'USD') -> dict[str, Any]:
    if (ab := _chk((('policy_violation_poa_table', violation_rows, _PV_REQ),), violation_rows)): return ab
    cur, norm, pts_t, funds_t = _cur(base_currency or (health_res.get('base_currency') if isinstance(health_res, dict) else 'USD')), [], 0, _D0
    for r in violation_rows:
        sev, fnd, req_e, ver_e = _i(r.get('severity_points')), _qd(r, 'at_risk_funds_base'), _i(r.get('required_evidence_items')), _i(r.get('verified_evidence_items'))
        if sev < 0 or fnd < 0 or req_e < 1 or not (0 <= ver_e <= req_e): return indeterminate_missing_input(['policy_violation_poa_table.bounds'], payload_ref=r)
        pts_t, funds_t = pts_t + sev, _q2(funds_t + fnd)
        norm.append({'violation_id': _txt(r.get('violation_id'), 'VIO-001', 48), 'store_code': _txt(r.get('store_code'), 'STORE-01', 48), 'policy_category': _txt(r.get('policy_category'), 'POLICY', 64), 'severity_points': sev, 'at_risk_funds_base': _f2(fnd), 'required_evidence_items': req_e, 'verified_evidence_items': ver_e})
    deact_n = health_res['deactivation_risk_store_count'] if isinstance(health_res, dict) and 'deactivation_risk_store_count' in health_res else 0
    return {**_op_meta({'pv': violation_rows, 'cur': cur}), 'base_currency': cur, 'normalized_violation_rows': norm, 'total_violation_points': pts_t, 'total_at_risk_funds_base': funds_t, 'deactivation_risk_store_count': deact_n}

def verify_poa_evidence_completeness_checklist(scored_or_rows: dict[str, Any] | list[dict[str, Any]], *, base_currency: str = 'USD') -> dict[str, Any]:
    if isinstance(scored_or_rows, list): scored_or_rows = score_policy_violation_deactivation_risk(scored_or_rows, base_currency=base_currency)
    rows = scored_or_rows.get('normalized_violation_rows') if isinstance(scored_or_rows, dict) else None
    if _abstain(scored_or_rows) or not rows: return scored_or_rows if _abstain(scored_or_rows) else indeterminate_missing_input(['policy_violation_poa_table.rows'], payload_ref=scored_or_rows)
    cur, out, rdy_n, req_t, ver_t = _cur(base_currency or scored_or_rows.get('base_currency')), [], 0, 0, 0
    for r in rows:
        req_e, ver_e = r['required_evidence_items'], r['verified_evidence_items']; comp, ok = _pct(ver_e, req_e), ver_e >= req_e
        req_t, ver_t, rdy_n = req_t + req_e, ver_t + ver_e, rdy_n + (1 if ok else 0)
        out.append({**r, 'poa_completeness_pct': _f2(comp), 'poa_ready': ok, 'poa_status_zh': '证据齐备可提审' if ok else '待补证据'})
    return {**_op_meta({'poa': rows, 'cur': cur}), 'base_currency': cur, 'violation_poa_rows': out, 'poa_ready_count': rdy_n, 'poa_incomplete_count': len(out) - rdy_n, 'overall_poa_completeness_pct': _pct(ver_t, req_t)}

def run_store_account_health_poa_audit(clean_inputs: dict[str, Any]) -> dict[str, Any]:
    ah_r, pv_r, cur = _rows(clean_inputs, 'account_metrics_table'), _rows(clean_inputs, 'policy_violation_poa_table'), _cur(clean_inputs.get('base_currency'))
    if (ab := _chk((('account_metrics_table', clean_inputs.get('account_metrics_table'), _AH_REQ), ('policy_violation_poa_table', clean_inputs.get('policy_violation_poa_table'), _PV_REQ)), clean_inputs)): return ab
    if _abstain(ah := compute_odr_lsr_vtr_account_health_buffer(ah_r, base_currency=cur)) or _abstain(pv := score_policy_violation_deactivation_risk(pv_r, ah, base_currency=cur)): return ah if _abstain(ah) else pv
    poa = verify_poa_evidence_completeness_checklist(pv, base_currency=cur)
    risk_n, inc_n, funds_t, comp = ah['deactivation_risk_store_count'], poa['poa_incomplete_count'], pv['total_at_risk_funds_base'], poa['overall_poa_completeness_pct']
    v, t, g = (('DEACTIVATION_RISK_POA_URGENT', 'warning', 'MAJOR') if (risk_n > 0 or inc_n > 0) else (('MIXED_BUFFER_POA_READY', 'warning', 'MODERATE') if (ah['tight_buffer_store_count'] > 0 or funds_t > _D0) else ('ALL_STORES_HEALTHY_MONITOR_ONLY', 'positive', 'NONE')))
    delta = _q2(_sumd(_dec(r['at_risk_funds_base']) for r in poa['violation_poa_rows']) - funds_t)
    kpis = {'base_currency': cur, 'evaluated_store_count': ah['evaluated_store_count'], 'deactivation_risk_store_count': risk_n, 'total_orders_evaluated': ah['total_orders_evaluated'], 'blended_odr_pct': _f2(ah['blended_odr_pct']), 'blended_lsr_pct': _f2(ah['blended_lsr_pct']), 'blended_vtr_pct': _f2(ah['blended_vtr_pct']), 'total_violation_points': pv['total_violation_points'], 'total_at_risk_funds_base': _f2(funds_t), 'poa_ready_count': poa['poa_ready_count'], 'poa_incomplete_count': inc_n, 'overall_poa_completeness_pct': _f2(comp), 'account_health_closure_delta': _f2(delta)}
    pairs = [_pair('加权 ODR(%) vs 1.00% 平台红线', ah['blended_odr_pct'], _D1, _q2(ah['blended_odr_pct'] - _D1)), _pair('加权 VTR(%) vs 95.00% 平台底线', ah['blended_vtr_pct'], _D95, _q2(ah['blended_vtr_pct'] - _D95)), _pair('整体申诉证据完备率(%) vs 100.00% 提审基准', comp, _D100, _q2(comp - _D100))]
    acts = ([_act('P0', '账号健康合规主管', funds_t, f"店铺 {r['store_code']}（{r['marketplace']}）触发停用红线（ODR {r['odr_pct']}% / AHR 缓冲 {r['ahr_buffer_points']}），须立即人工排查并准备申诉。") for r in ah['account_health_rows'] if r['deactivation_risk_flag']] + [_act('P0', '平台申诉法务专员', _dec(r['at_risk_funds_base']), f"优先补齐违规单 {r['violation_id']}（{r['policy_category']}）缺失证据（{r['verified_evidence_items']}/{r['required_evidence_items']}），保护资金敞口 {r['at_risk_funds_base']} {cur}。") for r in poa['violation_poa_rows'] if not r['poa_ready']])[:12] or [_act('P2', '账号健康合规专员', _D0, '全部店铺核心指标与申诉证据包均处于健康达标状态，维持每周例行只读巡检。')]
    hl = f"账号停用风险与证据缺口预警：{risk_n} 家店铺越线、{inc_n} 条违规待补证据，风险资金敞口 {_f2(funds_t)} {cur}。" if v == 'DEACTIVATION_RISK_POA_URGENT' else (f"店铺缓冲分化但申诉证据已齐备：加权 ODR {_f2(ah['blended_odr_pct'])}%，POA 完备率 {_f2(comp)}%，建议线下跟进高关注店铺。" if v == 'MIXED_BUFFER_POA_READY' else f"全店铺账号健康达标：{ah['evaluated_store_count']} 家店铺零越线，加权 ODR {_f2(ah['blended_odr_pct'])}%，POA 完备率 {_f2(comp)}%。")
    return _res(v, t, g, hl, {'kpis': kpis, 'health_diff_pairs': pairs, 'account_health_rows': ah['account_health_rows'], 'violation_poa_rows': poa['violation_poa_rows'], 'action_items': acts}, f"店铺 {len(ah_r)} 家（{ah['total_orders_evaluated']} 单）、政策违规单 {len(pv_r)} 条", '采用纯十进制核算各店铺 ODR/LSR/VTR 安全缓冲与 AHR 分值缓冲，汇总违规严重分值与受限资金敞口，并逐单校验 POA 申诉证据完备率。', 'account_metrics_table 与 policy_violation_poa_table 必填列齐全，风险资金敞口闭合尾差为零。', '仅作只读账号健康风险评分与申诉证据清单核验，不自动向平台提交申诉、不修改店铺权限亦不触碰资金账户；缺必填列触发零扣费拒答。', len(ah_r) + len(pv_r))

def diff_contract_redline_liability_caps(clause_rows: list[dict[str, Any]], *, base_currency: str = 'USD') -> dict[str, Any]:
    if (ab := _chk((('contract_redline_table', clause_rows, _RED_REQ),), clause_rows)): return ab
    cur, out, cp_t, std_t, br_n = _cur(base_currency), [], _D0, _D0, 0
    for r in clause_rows:
        cp, std = _qd(r, 'counterparty_liability_cap_base'), _qd(r, 'standard_liability_cap_base')
        if cp < 0 or std < 0: return indeterminate_missing_input(['contract_redline_table.bounds'], payload_ref=r)
        delta, br = _q2(cp - std), cp < std; cp_t, std_t, br_n = _q2(cp_t + cp), _q2(std_t + std), br_n + (1 if br else 0)
        out.append({'clause_id': _txt(r.get('clause_id'), 'CL-001', 48), 'counterparty_code': _txt(r.get('counterparty_code'), 'CP-01', 48), 'clause_topic': _txt(r.get('clause_topic'), '责任上限', 64), 'counterparty_liability_cap_base': _f2(cp), 'standard_liability_cap_base': _f2(std), 'liability_cap_delta_base': _f2(delta), 'signatory_authorized': _b(r.get('signatory_authorized')), 'jurisdiction_acceptable': _b(r.get('jurisdiction_acceptable')), 'clause_redline_breach': br})
    return {**_op_meta({'red': clause_rows, 'cur': cur}), 'base_currency': cur, 'redline_base_rows': out, 'total_counterparty_cap_base': cp_t, 'total_standard_cap_base': std_t, 'total_liability_cap_delta_base': _q2(cp_t - std_t), 'redline_breach_count': br_n}

def verify_signatory_authority_and_jurisdiction_matrix(redlined_or_rows: dict[str, Any] | list[dict[str, Any]], *, base_currency: str = 'USD') -> dict[str, Any]:
    if isinstance(redlined_or_rows, list): redlined_or_rows = diff_contract_redline_liability_caps(redlined_or_rows, base_currency=base_currency)
    rows = redlined_or_rows.get('redline_base_rows') if isinstance(redlined_or_rows, dict) else None
    if _abstain(redlined_or_rows) or not rows: return redlined_or_rows if _abstain(redlined_or_rows) else indeterminate_missing_input(['contract_redline_table.rows'], payload_ref=redlined_or_rows)
    cur, out, fail_n = _cur(base_currency or redlined_or_rows.get('base_currency')), [], 0
    for r in rows:
        av_ok, br = (r['signatory_authorized'] and r['jurisdiction_acceptable']), r['clause_redline_breach']; fail_n += 0 if av_ok else 1
        ver_zh = '红线越界且授权管辖不符' if (br and not av_ok) else ('责任上限低于红线' if br else ('授权或管辖不合规' if not av_ok else '符合企业红线'))
        out.append({**r, 'authority_and_venue_pass': av_ok, 'clause_verdict_zh': ver_zh})
    return {**_op_meta({'sig': rows, 'cur': cur}), 'base_currency': cur, 'contract_redline_rows': out, 'authority_venue_fail_count': fail_n}

def quantify_ip_dispute_exposure_and_escrow_hold(dispute_rows: list[dict[str, Any]], *, base_currency: str = 'USD') -> dict[str, Any]:
    if (ab := _chk((('ip_dispute_exposure_table', dispute_rows, _IP_REQ),), dispute_rows)): return ab
    cur, out, esc_t, est_t, fee_t, grs_t, ins_t, net_t = _cur(base_currency), [], _D0, _D0, _D0, _D0, _D0, _D0
    for r in dispute_rows:
        esc, est, fee, ins = _qd(r, 'frozen_escrow_base'), _qd(r, 'estimated_settlement_base'), _qd(r, 'defense_legal_fee_base'), _qd(r, 'insurance_recovery_base')
        if min(esc, est, fee, ins) < 0: return indeterminate_missing_input(['ip_dispute_exposure_table.bounds'], payload_ref=r)
        grs, net = _q2(esc + est + fee), _q2(esc + est + fee - ins)
        esc_t, est_t, fee_t, grs_t, ins_t, net_t = _q2(esc_t + esc), _q2(est_t + est), _q2(fee_t + fee), _q2(grs_t + grs), _q2(ins_t + ins), _q2(net_t + net)
        out.append({'dispute_id': _txt(r.get('dispute_id'), 'DSP-001', 48), 'sku_code': _txt(r.get('sku_code'), 'SKU-01', 64), 'ip_right_type': _txt(r.get('ip_right_type'), 'TRADEMARK', 48), 'frozen_escrow_base': _f2(esc), 'estimated_settlement_base': _f2(est), 'defense_legal_fee_base': _f2(fee), 'gross_dispute_exposure_base': _f2(grs), 'insurance_recovery_base': _f2(ins), 'net_dispute_exposure_base': _f2(net), 'exposure_tier_zh': '高敞口预警' if net >= _D25K else ('中敞口跟进' if net > _D0 else '低敞口可控')})
    wf = [{'step_label_zh': '托管冻结资金敞口', 'step_kind': 'inflow', 'amount_base': _f2(esc_t)}, {'step_label_zh': '预计和解赔付敞口', 'step_kind': 'inflow', 'amount_base': _f2(est_t)}, {'step_label_zh': '应诉律师及法务费', 'step_kind': 'inflow', 'amount_base': _f2(fee_t)}, {'step_label_zh': '侵权争议毛敞口小计', 'step_kind': 'subtotal', 'amount_base': _f2(grs_t)}, {'step_label_zh': '保险预计追偿抵扣', 'step_kind': 'deduction', 'amount_base': _f2(-ins_t)}, {'step_label_zh': '品牌侵权净敞口总额', 'step_kind': 'subtotal', 'amount_base': _f2(net_t)}]
    return {**_op_meta({'ip': dispute_rows, 'cur': cur}), 'base_currency': cur, 'ip_exposure_rows': out, 'waterfall_steps': wf, 'total_frozen_escrow_base': esc_t, 'total_gross_ip_exposure_base': grs_t, 'total_insurance_recovery_base': ins_t, 'total_net_ip_exposure_base': net_t, 'contract_exposure_closure_delta': _f2((grs_t - ins_t) - net_t)}

def run_brand_ip_contract_dispute_audit(clean_inputs: dict[str, Any]) -> dict[str, Any]:
    rd_r, ip_r, cur = _rows(clean_inputs, 'contract_redline_table'), _rows(clean_inputs, 'ip_dispute_exposure_table'), _cur(clean_inputs.get('base_currency'))
    if (ab := _chk((('contract_redline_table', clean_inputs.get('contract_redline_table'), _RED_REQ), ('ip_dispute_exposure_table', clean_inputs.get('ip_dispute_exposure_table'), _IP_REQ)), clean_inputs)): return ab
    if _abstain(rd := diff_contract_redline_liability_caps(rd_r, base_currency=cur)) or _abstain(ip := quantify_ip_dispute_exposure_and_escrow_hold(ip_r, base_currency=cur)): return rd if _abstain(rd) else ip
    sg = verify_signatory_authority_and_jurisdiction_matrix(rd, base_currency=cur)
    br_n, av_n, grs_t, ins_t, net_t = rd['redline_breach_count'], sg['authority_venue_fail_count'], ip['total_gross_ip_exposure_base'], ip['total_insurance_recovery_base'], ip['total_net_ip_exposure_base']
    v, t, g = (('REDLINE_BREACH_AND_HIGH_IP_EXPOSURE', 'warning', 'MAJOR') if (br_n > 0 or net_t >= _D25K) else (('PARTIAL_VENUE_DEFECT_INSURED_EXPOSURE', 'warning', 'MODERATE') if (av_n > 0 or net_t > _D0) else ('CONTRACTS_CLEAN_LOW_EXPOSURE', 'positive', 'NONE')))
    kpis = {'base_currency': cur, 'audited_clause_count': len(rd_r), 'redline_breach_count': br_n, 'authority_venue_fail_count': av_n, 'total_liability_cap_delta_base': _f2(rd['total_liability_cap_delta_base']), 'total_frozen_escrow_base': _f2(ip['total_frozen_escrow_base']), 'total_gross_ip_exposure_base': _f2(grs_t), 'total_insurance_recovery_base': _f2(ins_t), 'total_net_ip_exposure_base': _f2(net_t), 'contract_exposure_closure_delta': ip['contract_exposure_closure_delta']}
    pairs = [_pair('侵权争议毛敞口 vs 保险抵扣后净敞口', grs_t, net_t, _q2(grs_t - net_t)), _pair('相对方责任上限合计 vs 企业标准上限合计', rd['total_counterparty_cap_base'], rd['total_standard_cap_base'], rd['total_liability_cap_delta_base'])]
    acts = ([_act('P0', '商业法务复核总监', _dec(r['liability_cap_delta_base']), f"条款 {r['clause_id']}（{r['counterparty_code']}）判定为“{r['clause_verdict_zh']}”，须退回相对方修改并补齐授权管辖审批。") for r in sg['contract_redline_rows'] if r['clause_redline_breach'] or not r['authority_and_venue_pass']] + [_act('P1', '品牌知产法务专员', _dec(r['net_dispute_exposure_base']), f"跟进侵权争议 {r['dispute_id']}（{r['sku_code']}，净敞口 {r['net_dispute_exposure_base']} {cur}），核对保险赔付凭证并备齐应诉材料。") for r in ip['ip_exposure_rows'] if _dec(r['net_dispute_exposure_base']) > _D0])[:12] or [_act('P2', '品牌法务合规专员', _D0, '全部合同责任上限与管辖条款均符合标准且品牌侵权净敞口可控，保留底稿备查。')]
    hl = f"合同红线越界与高侵权敞口预警：检出 {br_n} 条红线越界、{av_n} 项授权/管辖不符，侵权净敞口 {_f2(net_t)} {cur}。" if v == 'REDLINE_BREACH_AND_HIGH_IP_EXPOSURE' else f"商业合同与品牌侵权核查完成：毛敞口 {_f2(grs_t)} {cur}、保险抵扣 {_f2(ins_t)} {cur}、净敞口 {_f2(net_t)} {cur}，尾差 0.00。"
    return _res(v, t, g, hl, {'kpis': kpis, 'waterfall_steps': ip['waterfall_steps'], 'exposure_diff_pairs': pairs, 'contract_redline_rows': sg['contract_redline_rows'], 'ip_exposure_rows': ip['ip_exposure_rows'], 'action_items': acts}, f"合同条款 {len(rd_r)} 条、品牌侵权争议 {len(ip_r)} 案", '按纯十进制比对相对方与企业标准责任上限并核验签署授权与管辖法域，逐案加总托管冻结、和解与法务费并抵扣保险追偿生成净敞口瀑布。', 'contract_redline_table 与 ip_dispute_exposure_table 必填列齐全，毛敞口至净敞口瀑布闭合尾差为零。', '仅作只读合同红线预审与品牌侵权敞口测算底稿，不替代执业律师意见亦不自动签发函件、修改合同或支付和解款；缺列触发零扣费拒答。', len(rd_r) + len(ip_r))

def trace_affected_lot_inventory_across_channels(lot_rows: list[dict[str, Any]], *, base_currency: str = 'USD') -> dict[str, Any]:
    if (ab := _chk((('lot_trace_inventory_table', lot_rows, _LOT_REQ),), lot_rows)): return ab
    cur, out, t_p, t_s, t_h, t_u = _cur(base_currency), [], 0, 0, 0, 0
    for r in lot_rows:
        pr, sh, hd = _i(r.get('produced_units')), _i(r.get('shipped_to_buyer_units')), _i(r.get('warehouse_hold_units')); un = pr - sh - hd
        cg, rv, ds, rm = _qd(r, 'unit_cogs_base'), _qd(r, 'reverse_logistics_unit_base'), _qd(r, 'disposal_unit_base'), _qd(r, 'remediation_credit_unit_base')
        if pr < 1 or min(sh, hd, un) < 0 or min(cg, rv, ds, rm) < 0: return indeterminate_missing_input(['lot_trace_inventory_table.bounds'], payload_ref=r)
        t_p, t_s, t_h, t_u = t_p + pr, t_s + sh, t_h + hd, t_u + un
        out.append({'lot_id': _txt(r.get('lot_id'), 'LOT-001', 48), 'sku_code': _txt(r.get('sku_code'), 'SKU-01', 64), 'channel_node': _txt(r.get('channel_node'), 'FBA-US', 64), 'produced_units': pr, 'shipped_to_buyer_units': sh, 'warehouse_hold_units': hd, 'unaccounted_units': un, 'unit_cogs_base': _f2(cg), 'reverse_logistics_unit_base': _f2(rv), 'disposal_unit_base': _f2(ds), 'remediation_credit_unit_base': _f2(rm)})
    return {**_op_meta({'lot': lot_rows, 'cur': cur}), 'base_currency': cur, 'traced_lot_rows': out, 'traced_lot_count': len(out), 'total_produced_units': t_p, 'total_shipped_buyer_units': t_s, 'total_warehouse_hold_units': t_h, 'total_unaccounted_units': t_u}

def score_regulatory_safety_severity_tier(incident_rows: list[dict[str, Any]], *, base_currency: str = 'USD') -> dict[str, Any]:
    if (ab := _chk((('safety_incident_severity_table', incident_rows, _INC_REQ),), incident_rows)): return ab
    out, by_lot, c1, c2, mand_n = [], {}, 0, 0, 0
    for r in incident_rows:
        rep, inj, thr = _i(r.get('reported_incidents')), _b(r.get('injury_or_thermal_flag')), _i(r.get('mandatory_report_threshold'))
        if rep < 0 or thr < 1: return indeterminate_missing_input(['safety_incident_severity_table.bounds'], payload_ref=r)
        tier = 'CLASS_I_CRITICAL' if inj else ('CLASS_II_MANDATORY' if rep >= thr else 'CLASS_III_ADVISORY')
        mand = tier != 'CLASS_III_ADVISORY'; c1 += 1 if tier == 'CLASS_I_CRITICAL' else 0; c2 += 1 if tier == 'CLASS_II_MANDATORY' else 0; mand_n += 1 if mand else 0
        lid = _txt(r.get('lot_id'), 'LOT-001', 48)
        if _SEV_RANK[tier] >= _SEV_RANK.get(by_lot.get(lid, 'CLASS_III_ADVISORY'), 0): by_lot[lid] = tier
        out.append({'incident_id': _txt(r.get('incident_id'), 'INC-001', 48), 'lot_id': lid, 'regulatory_regime': _txt(r.get('regulatory_regime'), 'CPSC', 48), 'reported_incidents': rep, 'injury_or_thermal_flag': inj, 'mandatory_report_threshold': thr, 'mandatory_filing_triggered': mand, 'severity_tier': tier, 'filing_status_zh': '一级强制通报' if tier == 'CLASS_I_CRITICAL' else ('二级达阈通报' if tier == 'CLASS_II_MANDATORY' else '三级持续观察')})
    return {**_op_meta({'inc': incident_rows}), 'incident_severity_rows': out, 'severity_by_lot': by_lot, 'mandatory_filing_incident_count': mand_n, 'class_i_count': c1, 'class_ii_count': c2}

def estimate_recall_reverse_logistics_and_writeoff_cost(traced_or_rows: dict[str, Any] | list[dict[str, Any]], severity_res: dict[str, Any] | None = None, *, base_currency: str = 'USD') -> dict[str, Any]:
    if isinstance(traced_or_rows, list): traced_or_rows = trace_affected_lot_inventory_across_channels(traced_or_rows, base_currency=base_currency)
    rows = traced_or_rows.get('traced_lot_rows') if isinstance(traced_or_rows, dict) else None
    if _abstain(traced_or_rows) or not rows: return traced_or_rows if _abstain(traced_or_rows) else indeterminate_missing_input(['lot_trace_inventory_table.rows'], payload_ref=traced_or_rows)
    cur, by_lot, out, rev_t, wrt_t, dr_t, tot_t = _cur(base_currency or traced_or_rows.get('base_currency')), (severity_res.get('severity_by_lot') if isinstance(severity_res, dict) else {}) or {}, [], _D0, _D0, _D0, _D0
    for r in rows:
        pr, sh, hd = r['produced_units'], r['shipped_to_buyer_units'], r['warehouse_hold_units']
        rev_c, wrt_c, dr_c = _q2(Decimal(sh) * _dec(r['reverse_logistics_unit_base'])), _q2(Decimal(pr) * _dec(r['unit_cogs_base'])), _q2(Decimal(hd + sh) * _dec(r['disposal_unit_base']) + Decimal(sh) * _dec(r['remediation_credit_unit_base']))
        ltot = _q2(rev_c + wrt_c + dr_c); rev_t, wrt_t, dr_t, tot_t = _q2(rev_t + rev_c), _q2(wrt_t + wrt_c), _q2(dr_t + dr_c), _q2(tot_t + ltot)
        tier = by_lot.get(r['lot_id'], 'CLASS_III_ADVISORY')
        out.append({**r, 'reverse_logistics_cost_base': _f2(rev_c), 'inventory_writeoff_cost_base': _f2(wrt_c), 'disposal_and_remediation_cost_base': _f2(dr_c), 'lot_total_recall_cost_base': _f2(ltot), 'lot_disposition_zh': '立即隔离强制召回' if tier == 'CLASS_I_CRITICAL' else ('锁定库存准备通报' if tier == 'CLASS_II_MANDATORY' else '观察抽检留档')})
    return {**_op_meta({'tr': traced_or_rows.get('input_hash'), 'cur': cur}), 'base_currency': cur, 'lot_recall_rows': out, 'total_reverse_logistics_cost_base': rev_t, 'total_inventory_writeoff_base': wrt_t, 'total_disposal_remediation_base': dr_t, 'total_recall_cost_base': tot_t, 'recall_cost_closure_delta': _f2((rev_t + wrt_t + dr_t) - tot_t)}

def run_product_safety_batch_recall_gate(clean_inputs: dict[str, Any]) -> dict[str, Any]:
    lt_r, in_r, cur = _rows(clean_inputs, 'lot_trace_inventory_table'), _rows(clean_inputs, 'safety_incident_severity_table'), _cur(clean_inputs.get('base_currency'))
    if (ab := _chk((('lot_trace_inventory_table', clean_inputs.get('lot_trace_inventory_table'), _LOT_REQ), ('safety_incident_severity_table', clean_inputs.get('safety_incident_severity_table'), _INC_REQ)), clean_inputs)): return ab
    if _abstain(tr := trace_affected_lot_inventory_across_channels(lt_r, base_currency=cur)) or _abstain(sv := score_regulatory_safety_severity_tier(in_r, base_currency=cur)): return tr if _abstain(tr) else sv
    rc = estimate_recall_reverse_logistics_and_writeoff_cost(tr, sv, base_currency=cur)
    tot_c, rev_t, wrt_t, dr_t = rc['total_recall_cost_base'], rc['total_reverse_logistics_cost_base'], rc['total_inventory_writeoff_base'], rc['total_disposal_remediation_base']
    v, t, g = (('CLASS_I_RECALL_CRITICAL_HOLD', 'warning', 'MAJOR') if sv['class_i_count'] > 0 else (('CLASS_II_MANDATORY_FILING_SCOPE', 'warning', 'MODERATE') if (sv['class_ii_count'] > 0 or tr['total_unaccounted_units'] > 0) else ('CLASS_III_ADVISORY_MONITOR_ONLY', 'positive', 'NONE')))
    kpis = {'base_currency': cur, 'traced_lot_count': tr['traced_lot_count'], 'total_produced_units': tr['total_produced_units'], 'total_shipped_buyer_units': tr['total_shipped_buyer_units'], 'total_warehouse_hold_units': tr['total_warehouse_hold_units'], 'total_unaccounted_units': tr['total_unaccounted_units'], 'mandatory_filing_incident_count': sv['mandatory_filing_incident_count'], 'total_reverse_logistics_cost_base': _f2(rev_t), 'total_inventory_writeoff_base': _f2(wrt_t), 'total_disposal_remediation_base': _f2(dr_t), 'total_recall_cost_base': _f2(tot_c), 'recall_cost_closure_delta': rc['recall_cost_closure_delta']}
    pairs = [_pair('库存核销总额 vs 逆向回收与销毁补偿之和', wrt_t, _q2(rev_t + dr_t), _q2(wrt_t - rev_t - dr_t)), _pair('已发往买家件数 vs 仓内隔离暂扣件数', Decimal(tr['total_shipped_buyer_units']), Decimal(tr['total_warehouse_hold_units']), Decimal(tr['total_shipped_buyer_units'] - tr['total_warehouse_hold_units']))]
    acts = ([_act('P0', '产品质量安全总监', tot_c, f"事件 {r['incident_id']}（批次 {r['lot_id']}，{r['regulatory_regime']}）触发{r['filing_status_zh']}，请立即由合规团队线下复核通报并安排仓内暂扣。") for r in sv['incident_severity_rows'] if r['mandatory_filing_triggered']] + [_act('P1', '供应链追溯专员', tot_c, f"批次 {r['lot_id']} 存在 {r['unaccounted_units']} 件去向待核对，补齐全渠道出库签收底稿。") for r in rc['lot_recall_rows'] if r['unaccounted_units'] > 0])[:12] or [_act('P2', '产品安全合规专员', _D0, '涉事批次未触达强制通报阈值且库存流向闭合，继续保留质检台账观察。')]
    hl = f"一级安全召回高危预警：{sv['mandatory_filing_incident_count']} 项事件触发强制通报，追溯 {tr['traced_lot_count']} 批共 {tr['total_produced_units']} 件，预估召回总成本 {_f2(tot_c)} {cur}。" if v == 'CLASS_I_RECALL_CRITICAL_HOLD' else f"安全合规分级与召回测算完成：触发通报 {sv['mandatory_filing_incident_count']} 项、待核对 {tr['total_unaccounted_units']} 件，预估召回总成本 {_f2(tot_c)} {cur}，尾差 0.00。"
    return _res(v, t, g, hl, {'kpis': kpis, 'recall_diff_pairs': pairs, 'lot_recall_rows': rc['lot_recall_rows'], 'incident_severity_rows': sv['incident_severity_rows'], 'action_items': acts}, f"追溯批次 {len(lt_r)} 条（{tr['total_produced_units']} 件）、安全事件 {len(in_r)} 条", '逐批核对生产、已售发件、仓内暂扣与待核对件数，依据热失控/伤害标志及法规阈值判定三级严重度，并纯十进制核算逆向回收、核销与销毁补偿总成本。', 'lot_trace_inventory_table 与 safety_incident_severity_table 必填列齐全，召回成本闭合尾差为零。', '仅作只读商品安全分级与召回成本测算底稿，不自动向监管机构申报、不下架商品亦不冻结仓库库存；缺必填列触发零扣费拒答。', len(lt_r) + len(in_r))

def extract_velocity_and_avs_mismatch_features(order_rows: list[dict[str, Any]], *, base_currency: str = 'USD') -> dict[str, Any]:
    if (ab := _chk((('order_risk_signal_table', order_rows, _ORD_REQ),), order_rows)): return ab
    cur, out, gmv_t = _cur(base_currency), [], _D0
    for r in order_rows:
        amt, mr, pr, cb = _qd(r, 'order_amount_base'), _q4(_dec(r.get('unit_margin_rate'))), _q4(_dec(r.get('fraud_prob_rate'))), _qd(r, 'chargeback_fee_base')
        vel, avs, cvv, geo = _i(r.get('velocity_24h_count')), _b(r.get('avs_mismatch')), _b(r.get('cvv_mismatch')), _b(r.get('bin_ip_country_mismatch'))
        if amt <= 0 or not (_D0 <= mr <= _D1 and _D0 <= pr <= _D1) or vel < 0 or cb < 0: return indeterminate_missing_input(['order_risk_signal_table.bounds'], payload_ref=r)
        score = min(100, (25 if avs else 0) + (25 if cvv else 0) + (20 if geo else 0) + min(30, max(0, vel - 1) * 10)); gmv_t = _q2(gmv_t + amt)
        out.append({'order_ref': _txt(r.get('order_ref'), 'ORD-001', 48), 'channel': _txt(r.get('channel'), 'DTC-US', 48), 'order_amount_base': _f2(amt), 'unit_margin_rate': _f4(mr), 'avs_mismatch': avs, 'cvv_mismatch': cvv, 'bin_ip_country_mismatch': geo, 'velocity_24h_count': vel, 'fraud_prob_rate': _f4(pr), 'chargeback_fee_base': _f2(cb), 'risk_signal_score': score})
    return {**_op_meta({'ord': order_rows, 'cur': cur}), 'base_currency': cur, 'order_feature_rows': out, 'total_order_gmv_base': gmv_t}

def compute_expected_chargeback_loss_vs_false_decline(featured_or_rows: dict[str, Any] | list[dict[str, Any]], *, base_currency: str = 'USD') -> dict[str, Any]:
    if isinstance(featured_or_rows, list): featured_or_rows = extract_velocity_and_avs_mismatch_features(featured_or_rows, base_currency=base_currency)
    rows = featured_or_rows.get('order_feature_rows') if isinstance(featured_or_rows, dict) else None
    if _abstain(featured_or_rows) or not rows: return featured_or_rows if _abstain(featured_or_rows) else indeterminate_missing_input(['order_risk_signal_table.rows'], payload_ref=featured_or_rows)
    cur, out, cb_t, gm_t, net_t, hold_n = _cur(base_currency or featured_or_rows.get('base_currency')), [], _D0, _D0, _D0, 0
    for r in rows:
        amt, mr, pr, cb = _dec(r['order_amount_base']), _dec(r['unit_margin_rate']), _dec(r['fraud_prob_rate']), _dec(r['chargeback_fee_base'])
        exp_cb, exp_gm = _q2(pr * (amt + cb)), _q2((_D1 - pr) * amt * mr); net_v = _q2(exp_gm - exp_cb); hold = net_v < _D0
        cb_t, gm_t, net_t, hold_n = _q2(cb_t + exp_cb), _q2(gm_t + exp_gm), _q2(net_t + net_v), hold_n + (1 if hold else 0)
        out.append({**r, 'expected_chargeback_loss_base': _f2(exp_cb), 'expected_good_margin_base': _f2(exp_gm), 'net_expected_order_value_base': _f2(net_v), 'recommend_hold_advisory': hold, 'hold_advisory_zh': '建议暂缓查验' if hold else '风险可控放行参考'})
    return {**_op_meta({'feat': featured_or_rows.get('input_hash'), 'cur': cur}), 'base_currency': cur, 'order_risk_rows': out, 'evaluated_order_count': len(out), 'advisory_hold_order_count': hold_n, 'total_order_gmv_base': featured_or_rows['total_order_gmv_base'], 'total_expected_cb_loss_base': cb_t, 'total_expected_good_margin_base': gm_t, 'total_net_expected_value_base': net_t}

def solve_profit_optimal_fraud_cutoff_threshold(cutoff_rows: list[dict[str, Any]], *, base_currency: str = 'USD') -> dict[str, Any]:
    if (ab := _chk((('cutoff_threshold_table', cutoff_rows, _CUT_REQ),), cutoff_rows)): return ab
    cur, tmp, best_i, best_key, max_c = _cur(base_currency), [], 0, None, _D0
    for idx, r in enumerate(cutoff_rows):
        cs, bf_o, fd_o, ef_o = _i(r.get('cutoff_score')), _i(r.get('blocked_fraud_orders')), _i(r.get('false_decline_orders')), _i(r.get('escaped_fraud_orders'))
        bf_g, fd_l, ef_l, ef_cb = _qd(r, 'blocked_fraud_gmv_base'), _qd(r, 'false_decline_margin_loss_base'), _qd(r, 'escaped_fraud_loss_base'), _qd(r, 'escaped_cb_fees_base')
        if not (0 <= cs <= 100) or min(bf_o, fd_o, ef_o) < 0 or min(bf_g, fd_l, ef_l, ef_cb) < 0: return indeterminate_missing_input(['cutoff_threshold_table.bounds'], payload_ref=r)
        tot = _q2(fd_l + ef_l + ef_cb); key = (tot, -cs); max_c = max(max_c, tot)
        if best_key is None or key < best_key: best_key, best_i = key, idx
        tmp.append({'cutoff_score': cs, 'cutoff_label_zh': f'阈值 {cs} 分', 'blocked_fraud_orders': bf_o, 'blocked_fraud_gmv_base': _f2(bf_g), 'false_decline_orders': fd_o, 'false_decline_margin_loss_base': _f2(fd_l), 'escaped_fraud_orders': ef_o, 'escaped_fraud_loss_base': _f2(ef_l), 'escaped_cb_fees_base': _f2(ef_cb), 'total_fraud_and_decline_cost_base': _f2(tot)})
    out = [{**x, 'is_optimal_cutoff': (i == best_i), 'frontier_tag_zh': '最优前沿' if i == best_i else '备选阈值'} for i, x in enumerate(tmp)]
    opt = out[best_i]; opt_c = _dec(opt['total_fraud_and_decline_cost_base'])
    opt_delta = _q2((_dec(opt['false_decline_margin_loss_base']) + _dec(opt['escaped_fraud_loss_base']) + _dec(opt['escaped_cb_fees_base'])) - opt_c)
    return {**_op_meta({'cut': cutoff_rows, 'cur': cur}), 'base_currency': cur, 'cutoff_frontier_rows': out, 'optimal_cutoff_score': opt['cutoff_score'], 'optimal_cutoff_total_cost_base': opt_c, 'max_cutoff_total_cost_base': max_c, 'cutoff_closure_delta': opt_delta}

def run_order_chargeback_fraud_risk_gate(clean_inputs: dict[str, Any]) -> dict[str, Any]:
    o_r, c_r, cur = _rows(clean_inputs, 'order_risk_signal_table'), _rows(clean_inputs, 'cutoff_threshold_table'), _cur(clean_inputs.get('base_currency'))
    if (ab := _chk((('order_risk_signal_table', clean_inputs.get('order_risk_signal_table'), _ORD_REQ), ('cutoff_threshold_table', clean_inputs.get('cutoff_threshold_table'), _CUT_REQ)), clean_inputs)): return ab
    if _abstain(ft := extract_velocity_and_avs_mismatch_features(o_r, base_currency=cur)) or _abstain(ct := solve_profit_optimal_fraud_cutoff_threshold(c_r, base_currency=cur)): return ft if _abstain(ft) else ct
    ls = compute_expected_chargeback_loss_vs_false_decline(ft, base_currency=cur)
    hold_n, cb_t, gm_t, net_t, opt_s, opt_c = ls['advisory_hold_order_count'], ls['total_expected_cb_loss_base'], ls['total_expected_good_margin_base'], ls['total_net_expected_value_base'], ct['optimal_cutoff_score'], ct['optimal_cutoff_total_cost_base']
    hi_sig = any(r['risk_signal_score'] >= 40 for r in ls['order_risk_rows'])
    v, t, g = (('HIGH_FRAUD_HOLD_ADVISORY', 'warning', 'MAJOR') if hold_n > 0 else (('MODERATE_CUTOFF_RECALIBRATION', 'warning', 'MODERATE') if (hi_sig or _pct(cb_t, ft['total_order_gmv_base']) > _D1) else ('LOW_FRAUD_BASELINE_MONITOR', 'positive', 'NONE')))
    delta = _q2(((gm_t - cb_t) - net_t) + ct['cutoff_closure_delta'])
    kpis = {'base_currency': cur, 'evaluated_order_count': ls['evaluated_order_count'], 'advisory_hold_order_count': hold_n, 'total_order_gmv_base': _f2(ft['total_order_gmv_base']), 'total_expected_cb_loss_base': _f2(cb_t), 'total_expected_good_margin_base': _f2(gm_t), 'total_net_expected_value_base': _f2(net_t), 'optimal_cutoff_score': opt_s, 'optimal_cutoff_total_cost_base': _f2(opt_c), 'fraud_cutoff_closure_delta': _f2(delta)}
    pairs = [_pair('期望正常订单毛利 vs 期望拒付总损失', gm_t, cb_t, net_t), _pair('最差备选阈值损失 vs 最优阈值综合风控成本', ct['max_cutoff_total_cost_base'], opt_c, _q2(ct['max_cutoff_total_cost_base'] - opt_c))]
    acts = ([_act('P0', '支付风控主管', _dec(r['expected_chargeback_loss_base']), f"订单 {r['order_ref']}（{r['channel']}）风险信号分 {r['risk_signal_score']}、期望净收益 {r['net_expected_order_value_base']} {cur}，建议线下人工暂缓复核。") for r in ls['order_risk_rows'] if r['recommend_hold_advisory']][:10] + [_act('P1', '收单风控分析师', _q2(ct['max_cutoff_total_cost_base'] - opt_c), f"评估将风控拦截线线下校准至 {opt_s} 分档位，综合风控成本可收敛至 {_f2(opt_c)} {cur}。")])[:12]
    hl = f"高风险欺诈暂缓预警：{hold_n}/{ls['evaluated_order_count']} 笔订单期望净收益为负，建议最优阈值 {opt_s} 分（综合成本 {_f2(opt_c)} {cur}）。" if v == 'HIGH_FRAUD_HOLD_ADVISORY' else f"订单反欺诈与阈值前沿求解完成：最优阈值 {opt_s} 分、组合期望净收益 {_f2(net_t)} {cur}，闭合尾差 0.00。"
    return _res(v, t, g, hl, {'kpis': kpis, 'fraud_diff_pairs': pairs, 'order_risk_rows': ls['order_risk_rows'], 'cutoff_frontier_rows': ct['cutoff_frontier_rows'], 'action_items': acts}, f"核验订单 {len(o_r)} 笔（GMV {_f2(ft['total_order_gmv_base'])} {cur}）、候选阈值 {len(c_r)} 档", '提取 AVS/CVV/发卡行与 IP 国家错配及 24 小时频次信号分，逐单测算期望正常毛利与期望拒付损失，并沿候选阈值前沿求解最小综合损失截断分。', 'order_risk_signal_table 与 cutoff_threshold_table 必填列齐全，期望净收益与阈值成本闭合尾差为零。', '仅作只读反欺诈评分与拒付阈值测算底稿，不自动拦截放行订单、不修改支付网关规则亦不触发资金扣款；缺必填列触发零扣费拒答。', len(o_r) + len(c_r))

__all__ = ['compute_odr_lsr_vtr_account_health_buffer', 'score_policy_violation_deactivation_risk', 'verify_poa_evidence_completeness_checklist', 'run_store_account_health_poa_audit', 'diff_contract_redline_liability_caps', 'quantify_ip_dispute_exposure_and_escrow_hold', 'verify_signatory_authority_and_jurisdiction_matrix', 'run_brand_ip_contract_dispute_audit', 'trace_affected_lot_inventory_across_channels', 'score_regulatory_safety_severity_tier', 'estimate_recall_reverse_logistics_and_writeoff_cost', 'run_product_safety_batch_recall_gate', 'extract_velocity_and_avs_mismatch_features', 'compute_expected_chargeback_loss_vs_false_decline', 'solve_profit_optimal_fraud_cutoff_threshold', 'run_order_chargeback_fraud_risk_gate']
