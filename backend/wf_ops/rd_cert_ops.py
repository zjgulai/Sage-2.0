"""Pure-Decimal PRD acceptance, search ranking drift, listing claim compliance, and customs HS duty operators."""
from __future__ import annotations

from datetime import date, datetime
from decimal import Decimal, ROUND_HALF_UP
from typing import Any

from ..store_wf_calculators import ALLOWED_CURRENCIES, _dec, _op_meta, fmt_dec, indeterminate_missing_input

_D0, _D1, _D85, _D100 = Decimal('0'), Decimal('1'), Decimal('85.00'), Decimal('100')
_Q2, _Q4 = Decimal('0.01'), Decimal('0.0001')
_D005, _D010, _D020, _D035, _D050 = Decimal('0.0500'), Decimal('0.1000'), Decimal('0.2000'), Decimal('0.3500'), Decimal('0.5000')
_PRD_REQ = ('item_id', 'sku_code', 'market', 'total_must_criteria', 'passed_must_criteria', 'criteria_weight', 'readiness_score_pct')
_MIL_REQ = ('milestone_id', 'sku_code', 'stage_name', 'planned_duration_days', 'baseline_day', 'forecast_day', 'daily_planned_units', 'unit_contribution_margin_base')
_BIN_REQ = ('bin_id', 'feature_name', 'expected_share', 'actual_share')
_SLOT_REQ = ('slot_id', 'slot_name', 'impressions', 'ctr_t0', 'cvr_t0', 'aov_t0_base', 'ctr_t1', 'cvr_t1', 'aov_t1_base', 'gross_margin_rate')
_CLM_REQ = ('claim_id', 'sku_code', 'market', 'claim_category', 'evidence_attached', 'launch_date', 'cert_expiry_date', 'min_buffer_days')
_POL_REQ = ('rule_id', 'sku_code', 'market', 'regulation_code', 'sku_monthly_gmv_base', 'takedown_prob_rate', 'penalty_cap_base', 'policy_breach_flag')
_DECL_REQ = ('decl_id', 'sku_code', 'destination_market', 'hs_code', 'fob_value_base', 'non_originating_bom_base', 'fta_min_rvc_rate', 'intl_freight_base', 'insurance_base', 'mfn_duty_rate', 'additional_tariff_rate', 'fta_pref_discount_rate')
_PERM_REQ = ('permit_line_id', 'sku_code', 'hs_code', 'required_hs_permits', 'verified_mandatory_permits', 'shipment_value_base', 'demurrage_rate_per_day', 'expected_hold_days')

_q2 = lambda v: _D0.quantize(_Q2) if (r := v.quantize(_Q2, rounding=ROUND_HALF_UP)) == 0 else r
_q4 = lambda v: _D0.quantize(_Q4) if (r := v.quantize(_Q4, rounding=ROUND_HALF_UP)) == 0 else r
_f2, _f4, _qd = (lambda v: fmt_dec(_q2(v))), (lambda v: fmt_dec(_q4(v))), (lambda r, k, d='0': _q2(_dec(r.get(k), d)))
_i, _b = (lambda v, d=0: int(_dec(v, str(d)).to_integral_value(rounding=ROUND_HALF_UP))), (lambda v: v if isinstance(v, bool) else str(v or '').strip().lower() in ('true', '1', 'yes'))
_txt, _cur = (lambda v, d, n=64: (str(v or d).strip() or d)[:n]), (lambda v: c if (c := str(v or 'USD').upper()) in ALLOWED_CURRENCIES else 'USD')
_rows = lambda d, k: [r for r in (d.get(k).get('rows') if isinstance(d.get(k), dict) else d.get(k) or ()) if isinstance(r, dict)]
_pair = lambda lbl, l, r, d: {'pair_label_zh': lbl, 'left_amount': _f2(l), 'right_amount': _f2(r), 'delta_amount': _f2(d)}
_pair4 = lambda lbl, l, r, d: {'pair_label_zh': lbl, 'left_amount': _f4(l), 'right_amount': _f4(r), 'delta_amount': _f4(d)}
_act = lambda p, role, imp, sm: {'priority': p, 'owner_role_zh': role[:60], 'expected_impact_base': _f2(abs(imp)), 'summary_zh': sm[:240]}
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

def _iso_date(val: Any) -> tuple[str, date] | None:
    if isinstance(val, datetime): d = val.date(); return (d.isoformat(), d) if d.year >= 2000 else None
    if isinstance(val, date): return (val.isoformat(), val) if val.year >= 2000 else None
    s = str(val or '').strip()[:10]
    if len(s) != 10 or not s.startswith('20'): return None
    try: d = date.fromisoformat(s); return (d.isoformat(), d)
    except ValueError: return None

def score_prd_acceptance_gate_pass_rate(prd_rows: list[dict[str, Any]], *, base_currency: str = 'USD') -> dict[str, Any]:
    if (ab := _chk((('prd_acceptance_table', prd_rows, _PRD_REQ),), prd_rows)): return ab
    cur, out, pas_n, tot_m_all, pas_m_all, wt_t, w_pts_t = _cur(base_currency), [], 0, 0, 0, _D0, _D0
    for r in prd_rows:
        tot_m, pas_m, wt, rdy = _i(r.get('total_must_criteria')), _i(r.get('passed_must_criteria')), _qd(r, 'criteria_weight'), _qd(r, 'readiness_score_pct')
        if tot_m < 1 or not (0 <= pas_m <= tot_m) or wt <= _D0 or not (_D0 <= rdy <= _D100):
            return indeterminate_missing_input(['prd_acceptance_table.bounds'], payload_ref=r)
        mpr, w_pts, ok = _q4(Decimal(pas_m) / Decimal(tot_m)), _q2(wt * rdy), (pas_m >= tot_m and rdy >= _D85)
        pas_n, tot_m_all, pas_m_all, wt_t, w_pts_t = pas_n + (1 if ok else 0), tot_m_all + tot_m, pas_m_all + pas_m, _q2(wt_t + wt), _q2(w_pts_t + w_pts)
        out.append({'item_id': _txt(r.get('item_id'), 'PRD-01', 64), 'sku_code': _txt(r.get('sku_code'), 'SKU-01', 64), 'market': _txt(r.get('market'), 'US', 16), 'total_must_criteria': tot_m, 'passed_must_criteria': pas_m, 'criteria_weight': _f2(wt), 'readiness_score_pct': _f2(rdy), 'mandatory_pass_rate': _f4(mpr), 'weighted_readiness_points': _f2(w_pts), 'acceptance_gate_passed': ok, 'gate_status': 'PASS' if ok else 'BLOCK', 'gate_status_zh': '放行通过' if ok else '门禁阻断'})
    return {**_op_meta({'prd': prd_rows, 'cur': cur}), 'base_currency': cur, 'prd_acceptance_rows': out, 'evaluated_prd_count': len(out), 'passed_prd_count': pas_n, 'blocked_prd_count': len(out) - pas_n, 'total_must_criteria_count': tot_m_all, 'total_passed_must_criteria_count': pas_m_all, 'overall_mandatory_pass_rate': _q4(Decimal(pas_m_all) / Decimal(tot_m_all)), 'weighted_readiness_score': _q2(w_pts_t / wt_t)}

def compute_milestone_schedule_slippage_ratio(milestone_rows: list[dict[str, Any]], *, base_currency: str = 'USD') -> dict[str, Any]:
    if (ab := _chk((('milestone_schedule_table', milestone_rows, _MIL_REQ),), milestone_rows)): return ab
    cur, out, delay_t, crit_n = _cur(base_currency), [], 0, 0
    for r in milestone_rows:
        dur, b_day, f_day, units, ucm = _i(r.get('planned_duration_days')), _i(r.get('baseline_day')), _i(r.get('forecast_day')), _i(r.get('daily_planned_units')), _qd(r, 'unit_contribution_margin_base')
        if dur < 1 or min(b_day, f_day, units) < 0 or ucm < _D0: return indeterminate_missing_input(['milestone_schedule_table.bounds'], payload_ref=r)
        slip = f_day - b_day; eff = max(0, slip); ratio = _q4(Decimal(eff) / Decimal(dur))
        tier = 'CRITICAL_DELAY' if ratio >= _D020 else ('WATCH' if eff > 0 else 'ON_TRACK')
        delay_t, crit_n = delay_t + eff, crit_n + (1 if tier == 'CRITICAL_DELAY' else 0)
        out.append({'milestone_id': _txt(r.get('milestone_id'), 'MIL-01', 64), 'sku_code': _txt(r.get('sku_code'), 'SKU-01', 64), 'stage_name': _txt(r.get('stage_name'), 'DVT', 64), 'planned_duration_days': dur, 'baseline_day': b_day, 'forecast_day': f_day, 'slip_days': slip, 'effective_delay_days': eff, 'slippage_ratio': _f4(ratio), 'daily_planned_units': units, 'unit_contribution_margin_base': _f2(ucm), 'schedule_risk_tier': tier, 'schedule_risk_label_zh': '严重延期' if tier == 'CRITICAL_DELAY' else ('轻度预警' if tier == 'WATCH' else '按期可控')})
    return {**_op_meta({'mil': milestone_rows, 'cur': cur}), 'base_currency': cur, 'milestone_base_rows': out, 'total_effective_delay_days': delay_t, 'critical_delay_milestone_count': crit_n}

def quantify_launch_delay_margin_at_risk(slip_or_rows: dict[str, Any] | list[dict[str, Any]], *, base_currency: str = 'USD') -> dict[str, Any]:
    if isinstance(slip_or_rows, list): slip_or_rows = compute_milestone_schedule_slippage_ratio(slip_or_rows, base_currency=base_currency)
    rows = slip_or_rows.get('milestone_base_rows') if isinstance(slip_or_rows, dict) else None
    if _abstain(slip_or_rows) or not rows: return slip_or_rows if _abstain(slip_or_rows) else indeterminate_missing_input(['milestone_schedule_table.rows'], payload_ref=slip_or_rows)
    cur, out, risk_t, plan_t = _cur(base_currency or slip_or_rows.get('base_currency')), [], _D0, _D0
    for r in rows:
        ucm = _dec(r['unit_contribution_margin_base'])
        risk_m, plan_m = _q2(Decimal(r['effective_delay_days']) * Decimal(r['daily_planned_units']) * ucm), _q2(Decimal(r['planned_duration_days']) * Decimal(r['daily_planned_units']) * ucm)
        risk_t, plan_t = _q2(risk_t + risk_m), _q2(plan_t + plan_m)
        out.append({'milestone_id': r['milestone_id'], 'sku_code': r['sku_code'], 'stage_name': r['stage_name'], 'planned_duration_days': r['planned_duration_days'], 'baseline_day': r['baseline_day'], 'forecast_day': r['forecast_day'], 'slip_days': r['slip_days'], 'effective_delay_days': r['effective_delay_days'], 'slippage_ratio': r['slippage_ratio'], 'daily_planned_units': r['daily_planned_units'], 'unit_contribution_margin_base': r['unit_contribution_margin_base'], 'delay_margin_at_risk_base': _f2(risk_m), 'schedule_risk_tier': r['schedule_risk_tier'], 'schedule_risk_label_zh': r['schedule_risk_label_zh']})
    delta = _q2(sum((_dec(x['delay_margin_at_risk_base']) for x in out), _D0) - risk_t)
    return {**_op_meta({'sl': slip_or_rows.get('input_hash'), 'cur': cur}), 'base_currency': cur, 'milestone_slippage_rows': out, 'total_effective_delay_days': slip_or_rows['total_effective_delay_days'], 'critical_delay_milestone_count': slip_or_rows['critical_delay_milestone_count'], 'total_planned_margin_base': plan_t, 'total_delay_margin_at_risk_base': risk_t, 'prd_gate_closure_delta': _f2(delta)}

def run_product_prd_acceptance_gate(clean_inputs: dict[str, Any]) -> dict[str, Any]:
    p_r, m_r, cur = _rows(clean_inputs, 'prd_acceptance_table'), _rows(clean_inputs, 'milestone_schedule_table'), _cur(clean_inputs.get('base_currency'))
    if (ab := _chk((('prd_acceptance_table', clean_inputs.get('prd_acceptance_table'), _PRD_REQ), ('milestone_schedule_table', clean_inputs.get('milestone_schedule_table'), _MIL_REQ)), clean_inputs)): return ab
    if _abstain(prd := score_prd_acceptance_gate_pass_rate(p_r, base_currency=cur)) or _abstain(slp := compute_milestone_schedule_slippage_ratio(m_r, base_currency=cur)): return prd if _abstain(prd) else slp
    mrk = quantify_launch_delay_margin_at_risk(slp, base_currency=cur)
    blk_n, crit_n, d_days, wrs, risk_t = prd['blocked_prd_count'], mrk['critical_delay_milestone_count'], mrk['total_effective_delay_days'], prd['weighted_readiness_score'], mrk['total_delay_margin_at_risk_base']
    v, t, g = (('LAUNCH_GATE_BLOCKED', 'warning', 'MAJOR') if (blk_n > 0 or crit_n > 0 or wrs < _D85) else (('CONDITIONAL_PILOT_WATCH', 'warning', 'MINOR') if d_days > 0 else ('LAUNCH_GATE_READY', 'positive', 'NONE')))
    kpis = {'base_currency': cur, 'evaluated_prd_count': prd['evaluated_prd_count'], 'passed_prd_count': prd['passed_prd_count'], 'blocked_prd_count': blk_n, 'total_must_criteria_count': prd['total_must_criteria_count'], 'total_passed_must_criteria_count': prd['total_passed_must_criteria_count'], 'overall_mandatory_pass_rate': _f4(prd['overall_mandatory_pass_rate']), 'weighted_readiness_score': _f2(wrs), 'total_effective_delay_days': d_days, 'critical_delay_milestone_count': crit_n, 'total_delay_margin_at_risk_base': _f2(risk_t), 'prd_gate_closure_delta': mrk['prd_gate_closure_delta']}
    pairs = [_pair('规划周期预期毛利基准 vs 延期毛利风险敞口', mrk['total_planned_margin_base'], risk_t, _q2(mrk['total_planned_margin_base'] - risk_t)), _pair('加权验收就绪分 vs 上市放行基准线(85.00)', wrs, _D85, _q2(wrs - _D85))]
    acts = ([_act('P0', '产品研发负责人', risk_t, f"PRD 条目 {r['item_id']}（{r['sku_code']}）未达放行门禁（必备通过率 {r['mandatory_pass_rate']} / 就绪分 {r['readiness_score_pct']}），须补齐验收依据后再审。") for r in prd['prd_acceptance_rows'] if not r['acceptance_gate_passed']] + [_act('P0' if r['schedule_risk_tier'] == 'CRITICAL_DELAY' else 'P1', '研发项目主管', _dec(r['delay_margin_at_risk_base']), f"压缩 {r['stage_name']}（{r['milestone_id']}）{r['effective_delay_days']} 天延期以降低 {r['delay_margin_at_risk_base']} {cur} 延期毛利敞口，由项目团队人工确认。") for r in mrk['milestone_slippage_rows'] if r['effective_delay_days'] > 0])[:12] or [_act('P2', '研发项目主管', _D0, '全部 PRD 必备验收与打样里程碑均按期达标，可按既定节奏推进上市前人工复核。')]
    hl = f"上市验收门禁阻断：{blk_n} 项 PRD 未达标、{crit_n} 个里程碑严重延期，加权就绪分 {_f2(wrs)}，延期毛利风险 {_f2(risk_t)} {cur}。" if v == 'LAUNCH_GATE_BLOCKED' else (f"新品 PRD 必备验收全部通过（加权就绪分 {_f2(wrs)}），里程碑累计延期 {d_days} 天（延期毛利风险 {_f2(risk_t)} {cur}），闭合尾差 0.00。" if v == 'CONDITIONAL_PILOT_WATCH' else f"新品上市前研发验收门禁放行：{prd['passed_prd_count']} 项 PRD 达标（加权就绪分 {_f2(wrs)}），全部里程碑零延期。")
    return _res(v, t, g, hl, {'kpis': kpis, 'prd_gate_diff_pairs': pairs, 'prd_acceptance_rows': prd['prd_acceptance_rows'], 'milestone_slippage_rows': mrk['milestone_slippage_rows'], 'action_items': acts}, f"核验 PRD 验收项 {len(p_r)} 条（通过 {prd['passed_prd_count']} 条），追踪打样与试产里程碑 {len(m_r)} 个", '基于十进制四舍五入精确计算 PRD 必备验收项通过率、加权就绪评分、里程碑延期率及延期毛利风险敞口，并执行放行/阻断门禁判定。', 'prd_acceptance_table 与 milestone_schedule_table 必填列完整，门禁核算闭合尾差 0.00。', '本报告为纯只读新品研发需求与上市验收门禁核验（不含执行产品验收测试与提交产品发布审批），不自动触发研发测试流程亦不提交外部发布审批。', len(p_r) + len(m_r))

def compute_feature_psi_and_ks_drift(bin_rows: list[dict[str, Any]], *, base_currency: str = 'USD') -> dict[str, Any]:
    if (ab := _chk((('feature_drift_bin_table', bin_rows, _BIN_REQ),), bin_rows)): return ab
    out, cum_e, cum_a, psi_t, max_ks = [], _D0, _D0, _D0, _D0
    for r in bin_rows:
        exp, act = _q4(_dec(r.get('expected_share'))), _q4(_dec(r.get('actual_share')))
        if not (_D0 <= exp <= _D1 and _D0 <= act <= _D1): return indeterminate_missing_input(['feature_drift_bin_table.bounds'], payload_ref=r)
        e_ln, a_ln = (exp if exp > _D0 else _Q4), (act if act > _D0 else _Q4)
        b_psi = _q4((act - exp) * (a_ln / e_ln).ln())
        cum_e, cum_a = _q4(cum_e + exp), _q4(cum_a + act); ks = _q4(abs(cum_a - cum_e))
        psi_t, max_ks = _q4(psi_t + b_psi), max(max_ks, ks); flg = b_psi >= _D005 or ks >= _D010
        out.append({'bin_id': _txt(r.get('bin_id'), 'BIN-01', 64), 'feature_name': _txt(r.get('feature_name'), 'feature', 64), 'expected_share': _f4(exp), 'actual_share': _f4(act), 'bin_psi': _f4(b_psi), 'cum_ks_gap': _f4(ks), 'bin_drift_flag': flg, 'bin_status_zh': '漂移异常' if flg else '分布稳定'})
    return {**_op_meta({'bin': bin_rows}), 'feature_drift_rows': out, 'drift_bin_count': len(out), 'total_feature_psi': psi_t, 'max_ks_drift_gap': max_ks}

def decompose_slot_ctr_cvr_ranking_delta(slot_rows: list[dict[str, Any]], *, base_currency: str = 'USD') -> dict[str, Any]:
    if (ab := _chk((('ranking_slot_perf_table', slot_rows, _SLOT_REQ),), slot_rows)): return ab
    cur, out, g0_t, g1_t, dg_t, dm_t, imp_t = _cur(base_currency), [], _D0, _D0, _D0, _D0, 0
    for r in slot_rows:
        imp = _i(r.get('impressions'))
        c0, v0, a0, c1, v1, a1, gm = _q4(_dec(r.get('ctr_t0'))), _q4(_dec(r.get('cvr_t0'))), _qd(r, 'aov_t0_base'), _q4(_dec(r.get('ctr_t1'))), _q4(_dec(r.get('cvr_t1'))), _qd(r, 'aov_t1_base'), _qd(r, 'gross_margin_rate')
        if imp < 1 or min(a0, a1) < _D0 or not all(_D0 <= x <= _D1 for x in (c0, v0, c1, v1, gm)):
            return indeterminate_missing_input(['ranking_slot_perf_table.bounds'], payload_ref=r)
        g0, g1 = _q2(Decimal(imp) * c0 * v0 * a0), _q2(Decimal(imp) * c1 * v1 * a1); dg, dm = _q2(g1 - g0), _q2((g1 - g0) * gm)
        imp_t, g0_t, g1_t, dg_t, dm_t = imp_t + imp, _q2(g0_t + g0), _q2(g1_t + g1), _q2(dg_t + dg), _q2(dm_t + dm)
        out.append({'slot_id': _txt(r.get('slot_id'), 'SLOT-01', 64), 'slot_name': _txt(r.get('slot_name'), 'Search Slot', 64), 'impressions': imp, 'ctr_t0': _f4(c0), 'cvr_t0': _f4(v0), 'aov_t0_base': _f2(a0), 'ctr_t1': _f4(c1), 'cvr_t1': _f4(v1), 'aov_t1_base': _f2(a1), 'gross_margin_rate': _f2(gm), 'gmv_t0_base': _f2(g0), 'gmv_t1_base': _f2(g1), 'gmv_delta_base': _f2(dg), 'margin_delta_base': _f2(dm), 'slot_status_zh': '正向增益' if dg > _D0 else ('持平观察' if dg == _D0 else '转化回撤')})
    return {**_op_meta({'slot': slot_rows, 'cur': cur}), 'base_currency': cur, 'ranking_slot_rows': out, 'evaluated_slot_count': len(out), 'total_impressions': imp_t, 'total_gmv_t0_base': g0_t, 'total_gmv_t1_base': g1_t, 'total_gmv_delta_base': dg_t, 'total_margin_delta_base': dm_t, 'ranking_audit_closure_delta': _f2((g1_t - g0_t) - dg_t)}

def quantify_exposure_concentration_gini(slot_or_rows: dict[str, Any] | list[dict[str, Any]], *, base_currency: str = 'USD') -> dict[str, Any]:
    if isinstance(slot_or_rows, list): slot_or_rows = decompose_slot_ctr_cvr_ranking_delta(slot_or_rows, base_currency=base_currency)
    rows = slot_or_rows.get('ranking_slot_rows') if isinstance(slot_or_rows, dict) else None
    if _abstain(slot_or_rows) or not rows: return slot_or_rows if _abstain(slot_or_rows) else indeterminate_missing_input(['ranking_slot_perf_table.rows'], payload_ref=slot_or_rows)
    xs = sorted(int(r['impressions']) for r in rows); n, tot = len(xs), sum(xs)
    if tot <= 0: return indeterminate_missing_input(['ranking_slot_perf_table.bounds'], payload_ref=slot_or_rows)
    gini = _q4(_D0) if n <= 1 else _q4(Decimal(sum((2 * idx - n - 1) * x for idx, x in enumerate(xs, 1))) / Decimal(n * tot))
    return {**_op_meta({'gini': xs}), 'exposure_gini': gini, 'total_impressions': tot, 'evaluated_slot_count': n}

def run_search_ranking_drift_bias_audit(clean_inputs: dict[str, Any]) -> dict[str, Any]:
    b_r, s_r, cur = _rows(clean_inputs, 'feature_drift_bin_table'), _rows(clean_inputs, 'ranking_slot_perf_table'), _cur(clean_inputs.get('base_currency'))
    if (ab := _chk((('feature_drift_bin_table', clean_inputs.get('feature_drift_bin_table'), _BIN_REQ), ('ranking_slot_perf_table', clean_inputs.get('ranking_slot_perf_table'), _SLOT_REQ)), clean_inputs)): return ab
    if _abstain(dr := compute_feature_psi_and_ks_drift(b_r, base_currency=cur)) or _abstain(sl := decompose_slot_ctr_cvr_ranking_delta(s_r, base_currency=cur)): return dr if _abstain(dr) else sl
    gn = quantify_exposure_concentration_gini(sl, base_currency=cur)
    psi, ks, gini, dg_t, dm_t = dr['total_feature_psi'], dr['max_ks_drift_gap'], gn['exposure_gini'], sl['total_gmv_delta_base'], sl['total_margin_delta_base']
    neg_slots = [r for r in sl['ranking_slot_rows'] if _dec(r['gmv_delta_base']) < _D0]
    v, t, g = (('SEVERE_DRIFT_ROLLBACK_ADVISORY', 'warning', 'MAJOR') if (psi >= _D020 or ks >= _D020 or gini >= _D050 or dg_t < _D0) else (('DRIFT_OR_BIAS_WATCH', 'warning', 'MODERATE') if (psi >= _D010 or ks >= _D010 or gini >= _D035 or neg_slots) else ('RANKING_STABLE_HEALTHY', 'positive', 'NONE')))
    kpis = {'base_currency': cur, 'drift_bin_count': dr['drift_bin_count'], 'evaluated_slot_count': sl['evaluated_slot_count'], 'total_impressions': sl['total_impressions'], 'total_feature_psi': _f4(psi), 'max_ks_drift_gap': _f4(ks), 'exposure_gini': _f4(gini), 'total_gmv_t0_base': _f2(sl['total_gmv_t0_base']), 'total_gmv_t1_base': _f2(sl['total_gmv_t1_base']), 'total_gmv_delta_base': _f2(dg_t), 'total_margin_delta_base': _f2(dm_t), 'ranking_audit_closure_delta': sl['ranking_audit_closure_delta']}
    pairs = [_pair('实验期总 GMV(T1) vs 基线期总 GMV(T0)', sl['total_gmv_t1_base'], sl['total_gmv_t0_base'], dg_t), _pair4('特征漂移 PSI vs 警戒红线(0.2000)', psi, _D020, _q4(psi - _D020))]
    acts = ([_act('P0', '搜索推荐算法负责人', abs(dm_t), f"特征分箱 {r['bin_id']}（{r['feature_name']}）出现显著漂移（PSI {r['bin_psi']} / KS {r['cum_ks_gap']}），建议线下复核特征分布与排序基线。") for r in dr['feature_drift_rows'] if r['bin_drift_flag']] + [_act('P0', '算法运营分析师', abs(_dec(r['margin_delta_base'])), f"流量位 {r['slot_name']}（{r['slot_id']}）GMV 回撤 {r['gmv_delta_base']} {cur}，请人工复核排序召回与曝光倾斜。") for r in neg_slots])[:12] or [_act('P1', '算法运营分析师', dm_t, '流量位整体呈正向转化提升且无头部垄断，建议继续按周执行只读漂移巡检。')]
    hl = f"严重排序漂移与转化回撤预警：PSI {_f4(psi)}、曝光基尼 {_f4(gini)}，GMV 净变化 {_f2(dg_t)} {cur}、毛利净变化 {_f2(dm_t)} {cur}，闭合尾差 0.00。" if v == 'SEVERE_DRIFT_ROLLBACK_ADVISORY' else f"特征分布评估完成（PSI {_f4(psi)}、曝光基尼 {_f4(gini)}），{sl['evaluated_slot_count']} 个流量位排序 GMV 净变化 {_f2(dg_t)} {cur}、毛利净变化 {_f2(dm_t)} {cur}，闭合尾差 0.00。"
    return _res(v, t, g, hl, {'kpis': kpis, 'ranking_audit_diff_pairs': pairs, 'feature_drift_rows': dr['feature_drift_rows'], 'ranking_slot_rows': sl['ranking_slot_rows'], 'action_items': acts}, f"核验特征分箱 {len(b_r)} 组、搜索推荐流量位 {len(s_r)} 个（总曝光 {sl['total_impressions']} 次）", '基于十进制对数与四舍五入精确计算特征分箱 PSI 与累计 KS 最大偏差，拆解流量位 CTR×CVR×AOV 变动 GMV 及毛利增量，并核算曝光基尼系数。', 'feature_drift_bin_table 与 ranking_slot_perf_table 必填列完整，排序审计闭合尾差 0.00。', '本报告为纯只读站内搜索与推荐排序漂移审计（不含配置推荐策略参数），不自动写入推荐策略权重、不操作线上流量分桶亦不触发自动回滚。', len(b_r) + len(s_r))

def classify_prelaunch_cert_expiry_buffer(claim_rows: list[dict[str, Any]], *, base_currency: str = 'USD') -> dict[str, Any]:
    if (ab := _chk((('claim_evidence_table', claim_rows, _CLM_REQ),), claim_rows)): return ab
    out = []
    for r in claim_rows:
        ld, ed, min_b, ev = _iso_date(r.get('launch_date')), _iso_date(r.get('cert_expiry_date')), _i(r.get('min_buffer_days')), _b(r.get('evidence_attached'))
        if ld is None or ed is None or min_b < 0: return indeterminate_missing_input(['claim_evidence_table.bounds'], payload_ref=r)
        rem = (ed[1] - ld[1]).days; buf_ok = rem >= min_b; ok = ev and buf_ok
        out.append({'claim_id': _txt(r.get('claim_id'), 'CLM-01', 64), 'sku_code': _txt(r.get('sku_code'), 'SKU-01', 64), 'market': _txt(r.get('market'), 'US', 16), 'claim_category': _txt(r.get('claim_category'), 'GENERAL', 64), 'evidence_attached': ev, 'launch_date': ld[0], 'cert_expiry_date': ed[0], 'min_buffer_days': min_b, 'remaining_buffer_days': rem, 'cert_buffer_passed': buf_ok, 'claim_gate_status': 'PASS' if ok else 'BLOCK', 'claim_gate_label_zh': '依据有效放行' if ok else '缺证或临期阻断'})
    return {**_op_meta({'clm': claim_rows}), 'claim_audit_rows': out}

def audit_claim_evidence_coverage_ratio(buffered_or_rows: dict[str, Any] | list[dict[str, Any]], *, base_currency: str = 'USD') -> dict[str, Any]:
    if isinstance(buffered_or_rows, list): buffered_or_rows = classify_prelaunch_cert_expiry_buffer(buffered_or_rows, base_currency=base_currency)
    rows = buffered_or_rows.get('claim_audit_rows') if isinstance(buffered_or_rows, dict) else None
    if _abstain(buffered_or_rows) or not rows: return buffered_or_rows if _abstain(buffered_or_rows) else indeterminate_missing_input(['claim_evidence_table.rows'], payload_ref=buffered_or_rows)
    tot, val = len(rows), sum(1 for r in rows if r['claim_gate_status'] == 'PASS')
    return {**_op_meta({'cov': buffered_or_rows.get('input_hash')}), 'claim_audit_rows': rows, 'total_regulated_claim_count': tot, 'valid_substantiated_claim_count': val, 'blocked_claim_count': tot - val, 'claim_evidence_coverage_rate': _q4(Decimal(val) / Decimal(tot))}

def score_restricted_policy_risk_exposure(policy_rows: list[dict[str, Any]], *, base_currency: str = 'USD') -> dict[str, Any]:
    if (ab := _chk((('restricted_policy_table', policy_rows, _POL_REQ),), policy_rows)): return ab
    cur, out, br_n, gmv_t, td_t, sp_t, tr_t = _cur(base_currency), [], 0, _D0, _D0, _D0, _D0
    for r in policy_rows:
        gmv, prob, pen, br = _qd(r, 'sku_monthly_gmv_base'), _q4(_dec(r.get('takedown_prob_rate'))), _qd(r, 'penalty_cap_base'), _b(r.get('policy_breach_flag'))
        if gmv < _D0 or not (_D0 <= prob <= _D1) or pen < _D0: return indeterminate_missing_input(['restricted_policy_table.bounds'], payload_ref=r)
        td, sp = (_q2(gmv * prob), pen) if br else (_q2(_D0), _q2(_D0)); tr = _q2(td + sp)
        br_n, gmv_t, td_t, sp_t, tr_t = br_n + (1 if br else 0), _q2(gmv_t + gmv), _q2(td_t + td), _q2(sp_t + sp), _q2(tr_t + tr)
        out.append({'rule_id': _txt(r.get('rule_id'), 'RUL-01', 64), 'sku_code': _txt(r.get('sku_code'), 'SKU-01', 64), 'market': _txt(r.get('market'), 'US', 16), 'regulation_code': _txt(r.get('regulation_code'), 'REG-01', 48), 'sku_monthly_gmv_base': _f2(gmv), 'takedown_prob_rate': _f4(prob), 'penalty_cap_base': _f2(pen), 'policy_breach_flag': br, 'takedown_gmv_exposure_base': _f2(td), 'statutory_penalty_exposure_base': _f2(sp), 'total_rule_risk_exposure_base': _f2(tr), 'policy_status_zh': '命中禁限售阻断' if br else '规则校验通过'})
    return {**_op_meta({'pol': policy_rows, 'cur': cur}), 'base_currency': cur, 'policy_risk_rows': out, 'evaluated_policy_rule_count': len(out), 'policy_breach_count': br_n, 'total_monthly_gmv_base': gmv_t, 'total_takedown_gmv_exposure_base': td_t, 'total_statutory_penalty_exposure_base': sp_t, 'total_compliance_risk_exposure_base': tr_t, 'compliance_gate_closure_delta': _f2((td_t + sp_t) - tr_t)}

def run_listing_claim_compliance_gate(clean_inputs: dict[str, Any]) -> dict[str, Any]:
    c_r, p_r, cur = _rows(clean_inputs, 'claim_evidence_table'), _rows(clean_inputs, 'restricted_policy_table'), _cur(clean_inputs.get('base_currency'))
    if (ab := _chk((('claim_evidence_table', clean_inputs.get('claim_evidence_table'), _CLM_REQ), ('restricted_policy_table', clean_inputs.get('restricted_policy_table'), _POL_REQ)), clean_inputs)): return ab
    if _abstain(buf := classify_prelaunch_cert_expiry_buffer(c_r, base_currency=cur)) or _abstain(pol := score_restricted_policy_risk_exposure(p_r, base_currency=cur)): return buf if _abstain(buf) else pol
    cov = audit_claim_evidence_coverage_ratio(buf, base_currency=cur)
    br_n, blk_n, td_t, sp_t, tr_t = pol['policy_breach_count'], cov['blocked_claim_count'], pol['total_takedown_gmv_exposure_base'], pol['total_statutory_penalty_exposure_base'], pol['total_compliance_risk_exposure_base']
    v, t, g = (('RESTRICTED_POLICY_LAUNCH_BLOCKED', 'warning', 'MAJOR') if br_n > 0 else (('CLAIM_EVIDENCE_REMEDIATION_NEEDED', 'warning', 'MODERATE') if blk_n > 0 else ('LISTING_COMPLIANCE_CLEARED', 'positive', 'NONE')))
    kpis = {'base_currency': cur, 'total_regulated_claim_count': cov['total_regulated_claim_count'], 'valid_substantiated_claim_count': cov['valid_substantiated_claim_count'], 'blocked_claim_count': blk_n, 'claim_evidence_coverage_rate': _f4(cov['claim_evidence_coverage_rate']), 'evaluated_policy_rule_count': pol['evaluated_policy_rule_count'], 'policy_breach_count': br_n, 'total_takedown_gmv_exposure_base': _f2(td_t), 'total_statutory_penalty_exposure_base': _f2(sp_t), 'total_compliance_risk_exposure_base': _f2(tr_t), 'compliance_gate_closure_delta': pol['compliance_gate_closure_delta']}
    pairs = [_pair('受审 SKU 月度 GMV 总额 vs 下架 GMV 风险敞口', pol['total_monthly_gmv_base'], td_t, _q2(pol['total_monthly_gmv_base'] - td_t)), _pair('合规风险总敞口 vs 潜在法定罚金上限', tr_t, sp_t, _q2(tr_t - sp_t))]
    acts = ([_act('P0', '产品合规专员', _dec(r['total_rule_risk_exposure_base']), f"补齐 {r['sku_code']} 的 {r['regulation_code']} 合规检测证书后再重新执行上市前只读门禁核验。") for r in pol['policy_risk_rows'] if r['policy_breach_flag']] + [_act('P1', '商品文案合规专员', _D0, f"宣称项 {r['claim_id']}（{r['sku_code']}，剩余缓冲 {r['remaining_buffer_days']} 天）缺证或临期，须更新报告或下调宣称口径。") for r in cov['claim_audit_rows'] if r['claim_gate_status'] == 'BLOCK'])[:12] or [_act('P2', '产品合规专员', _D0, '全部卖点宣称依据有效且禁限售规则均已通过，保留底稿备查。')]
    hl = f"禁限售合规上市阻断：{blk_n} 项宣称缺证/临期、{br_n} 条法规命中阻断（总风险敞口 {_f2(tr_t)} {cur}），闭合尾差 0.00。" if v == 'RESTRICTED_POLICY_LAUNCH_BLOCKED' else (f"宣称依据待整改：{blk_n} 项宣称缺证或证书临期（覆盖率 {_f4(cov['claim_evidence_coverage_rate'])}），禁限售规则零命中。" if v == 'CLAIM_EVIDENCE_REMEDIATION_NEEDED' else f"商品宣称依据与禁限售门禁全量放行：{cov['valid_substantiated_claim_count']} 项宣称有效、{pol['evaluated_policy_rule_count']} 条规则全部通过。")
    return _res(v, t, g, hl, {'kpis': kpis, 'compliance_risk_diff_pairs': pairs, 'claim_audit_rows': cov['claim_audit_rows'], 'policy_risk_rows': pol['policy_risk_rows'], 'action_items': acts}, f"核验卖点宣称 {len(c_r)} 项（有效放行 {cov['valid_substantiated_claim_count']} 项），评估禁限售合规规则 {len(p_r)} 条（命中阻断 {br_n} 条）", '按上市日期与检测报告到期日差值核验有效期缓冲天数与宣称依据覆盖率，按禁限售命中规则精确核算下架 GMV 风险与法定罚金敞口。', 'claim_evidence_table 与 restricted_policy_table 必填列完整，合规门禁闭合尾差 0.00。', '本报告为纯只读上市前商品卖点宣称与禁限售合规门禁（无外部写操作），不自动修改站点 Listing 文案亦不执行上下架操作。', len(c_r) + len(p_r))

def evaluate_origin_rvc_threshold_pass(decl_rows: list[dict[str, Any]], *, base_currency: str = 'USD') -> dict[str, Any]:
    if (ab := _chk((('customs_declaration_table', decl_rows, _DECL_REQ),), decl_rows)): return ab
    cur, out, elig_n = _cur(base_currency), [], 0
    for r in decl_rows:
        fob, non_o, min_rvc = _qd(r, 'fob_value_base'), _qd(r, 'non_originating_bom_base'), _q4(_dec(r.get('fta_min_rvc_rate')))
        frt, ins, mfn_r, add_r, fta_d = _qd(r, 'intl_freight_base'), _qd(r, 'insurance_base'), _q4(_dec(r.get('mfn_duty_rate'))), _q4(_dec(r.get('additional_tariff_rate'))), _q4(_dec(r.get('fta_pref_discount_rate')))
        if fob <= _D0 or not (_D0 <= non_o <= fob) or min(frt, ins) < _D0 or not all(_D0 <= x <= _D1 for x in (min_rvc, mfn_r, add_r, fta_d)):
            return indeterminate_missing_input(['customs_declaration_table.bounds'], payload_ref=r)
        rvc = _q4((fob - non_o) / fob); elig = rvc >= min_rvc; elig_n += 1 if elig else 0
        out.append({'decl_id': _txt(r.get('decl_id'), 'DECL-01', 64), 'sku_code': _txt(r.get('sku_code'), 'SKU-01', 64), 'destination_market': _txt(r.get('destination_market'), 'US', 16), 'hs_code': _txt(r.get('hs_code'), '0000.00', 24), 'fob_value_base': fob, 'intl_freight_base': frt, 'insurance_base': ins, 'mfn_duty_rate': mfn_r, 'additional_tariff_rate': add_r, 'fta_pref_discount_rate': fta_d, 'rvc_rate': rvc, 'fta_min_rvc_rate': min_rvc, 'fta_origin_eligible': elig})
    return {**_op_meta({'rvc': decl_rows, 'cur': cur}), 'base_currency': cur, 'rvc_rows': out, 'fta_eligible_line_count': elig_n}

def compute_customs_dutiable_cif_and_tariff_stack(rvc_or_rows: dict[str, Any] | list[dict[str, Any]], *, base_currency: str = 'USD') -> dict[str, Any]:
    if isinstance(rvc_or_rows, list): rvc_or_rows = evaluate_origin_rvc_threshold_pass(rvc_or_rows, base_currency=base_currency)
    rows = rvc_or_rows.get('rvc_rows') if isinstance(rvc_or_rows, dict) else None
    if _abstain(rvc_or_rows) or not rows: return rvc_or_rows if _abstain(rvc_or_rows) else indeterminate_missing_input(['customs_declaration_table.rows'], payload_ref=rvc_or_rows)
    cur, out, pot_sav, cif_t, mfn_t, add_t, fta_t, net_t, lnd_t = _cur(base_currency or rvc_or_rows.get('base_currency')), [], {}, _D0, _D0, _D0, _D0, _D0, _D0
    for r in rows:
        fob, frt, ins, mfn_r, add_r, fta_d, elig = r['fob_value_base'], r['intl_freight_base'], r['insurance_base'], r['mfn_duty_rate'], r['additional_tariff_rate'], r['fta_pref_discount_rate'], r['fta_origin_eligible']
        cif = _q2(fob + frt + ins); mfn_d, add_d = _q2(cif * mfn_r), _q2(cif * add_r); pot = min(_q2(mfn_d + add_d), _q2(cif * fta_d))
        fta_s = pot if elig else _q2(_D0); eff_r = _q4(max(_D0, mfn_r + add_r - (fta_d if elig else _D0))); net_d = _q2(mfn_d + add_d - fta_s); lnd = _q2(cif + net_d)
        if not elig and pot > _D0: pot_sav[r['decl_id']] = pot
        cif_t, mfn_t, add_t, fta_t, net_t, lnd_t = _q2(cif_t + cif), _q2(mfn_t + mfn_d), _q2(add_t + add_d), _q2(fta_t + fta_s), _q2(net_t + net_d), _q2(lnd_t + lnd)
        out.append({'decl_id': r['decl_id'], 'sku_code': r['sku_code'], 'destination_market': r['destination_market'], 'hs_code': r['hs_code'], 'fob_value_base': _f2(fob), 'cif_value_base': _f2(cif), 'rvc_rate': _f4(r['rvc_rate']), 'fta_min_rvc_rate': _f4(r['fta_min_rvc_rate']), 'fta_origin_eligible': elig, 'effective_tariff_rate': _f4(eff_r), 'mfn_duty_base': _f2(mfn_d), 'additional_tariff_base': _f2(add_d), 'fta_tariff_savings_base': _f2(fta_s), 'net_total_duty_base': _f2(net_d), 'landed_duty_inclusive_base': _f2(lnd), 'origin_status_zh': '符合自贸原产地优惠' if elig else '未达 RVC 门槛按标准税率'})
    return {**_op_meta({'cif': rvc_or_rows.get('input_hash'), 'cur': cur}), 'base_currency': cur, 'customs_duty_rows': out, 'potential_fta_savings': pot_sav, 'declaration_line_count': len(out), 'fta_eligible_line_count': rvc_or_rows['fta_eligible_line_count'], 'total_cif_value_base': cif_t, 'total_mfn_duty_base': mfn_t, 'total_additional_tariff_base': add_t, 'total_fta_tariff_savings_base': fta_t, 'total_net_duty_base': net_t, 'total_landed_duty_inclusive_base': lnd_t, 'customs_duty_closure_delta': _f2((cif_t + mfn_t + add_t - fta_t) - lnd_t)}

def audit_restricted_hs_doc_completeness(permit_rows: list[dict[str, Any]], *, base_currency: str = 'USD') -> dict[str, Any]:
    if (ab := _chk((('hs_permit_compliance_table', permit_rows, _PERM_REQ),), permit_rows)): return ab
    cur, out, pas_n, req_t, ver_t, hld_t = _cur(base_currency), [], 0, 0, 0, _D0
    for r in permit_rows:
        req_p, ver_p, sval, dr, hd = _i(r.get('required_hs_permits')), _i(r.get('verified_mandatory_permits')), _qd(r, 'shipment_value_base'), _q4(_dec(r.get('demurrage_rate_per_day'))), _i(r.get('expected_hold_days'))
        if req_p < 1 or not (0 <= ver_p <= req_p) or sval < _D0 or not (_D0 <= dr <= _D1) or hd < 0:
            return indeterminate_missing_input(['hs_permit_compliance_table.bounds'], payload_ref=r)
        comp, ok = _q4(Decimal(ver_p) / Decimal(req_p)), ver_p >= req_p; hr = _q2(_D0) if ok else _q2(sval * dr * Decimal(hd))
        pas_n, req_t, ver_t, hld_t = pas_n + (1 if ok else 0), req_t + req_p, ver_t + ver_p, _q2(hld_t + hr)
        out.append({'permit_line_id': _txt(r.get('permit_line_id'), 'PERM-01', 64), 'sku_code': _txt(r.get('sku_code'), 'SKU-01', 64), 'hs_code': _txt(r.get('hs_code'), '0000.00', 24), 'required_hs_permits': req_p, 'verified_mandatory_permits': ver_p, 'doc_completeness_rate': _f4(comp), 'permit_gate_passed': ok, 'customs_hold_risk_base': _f2(hr), 'permit_status_zh': '证件齐套可申报' if ok else '缺证滞港阻断'})
    return {**_op_meta({'perm': permit_rows, 'cur': cur}), 'base_currency': cur, 'hs_permit_rows': out, 'permit_passed_line_count': pas_n, 'overall_permit_pass_rate': _q4(Decimal(ver_t) / Decimal(req_t)), 'total_customs_hold_risk_base': hld_t}

def run_customs_hs_origin_duty_gate(clean_inputs: dict[str, Any]) -> dict[str, Any]:
    d_r, p_r, cur = _rows(clean_inputs, 'customs_declaration_table'), _rows(clean_inputs, 'hs_permit_compliance_table'), _cur(clean_inputs.get('base_currency'))
    if (ab := _chk((('customs_declaration_table', clean_inputs.get('customs_declaration_table'), _DECL_REQ), ('hs_permit_compliance_table', clean_inputs.get('hs_permit_compliance_table'), _PERM_REQ)), clean_inputs)): return ab
    if _abstain(rvc := evaluate_origin_rvc_threshold_pass(d_r, base_currency=cur)) or _abstain(prm := audit_restricted_hs_doc_completeness(p_r, base_currency=cur)): return rvc if _abstain(rvc) else prm
    cif = compute_customs_dutiable_cif_and_tariff_stack(rvc, base_currency=cur)
    pas_p, fta_n, net_t, fta_t, lnd_t, hld_t = prm['permit_passed_line_count'], cif['fta_eligible_line_count'], cif['total_net_duty_base'], cif['total_fta_tariff_savings_base'], cif['total_landed_duty_inclusive_base'], prm['total_customs_hold_risk_base']
    v, t, g = (('PERMIT_GAP_HOLD_RISK_BLOCKED', 'warning', 'MAJOR') if pas_p < len(p_r) else (('TARIFF_OPTIMIZATION_ADVISORY', 'warning', 'MINOR') if fta_n < len(d_r) else ('CUSTOMS_CLEARANCE_READY', 'positive', 'NONE')))
    kpis = {'base_currency': cur, 'declaration_line_count': cif['declaration_line_count'], 'fta_eligible_line_count': fta_n, 'permit_passed_line_count': pas_p, 'total_cif_value_base': _f2(cif['total_cif_value_base']), 'total_mfn_duty_base': _f2(cif['total_mfn_duty_base']), 'total_additional_tariff_base': _f2(cif['total_additional_tariff_base']), 'total_fta_tariff_savings_base': _f2(fta_t), 'total_net_duty_base': _f2(net_t), 'total_landed_duty_inclusive_base': _f2(lnd_t), 'overall_permit_pass_rate': _f4(prm['overall_permit_pass_rate']), 'total_customs_hold_risk_base': _f2(hld_t), 'customs_duty_closure_delta': cif['customs_duty_closure_delta']}
    gross_d = _q2(cif['total_mfn_duty_base'] + cif['total_additional_tariff_base'])
    pairs = [_pair('最惠国与附加关税毛税额 vs 自贸原产地减免额', gross_d, fta_t, net_t), _pair('完税后总落地货值 vs CIF 完税申报总额', lnd_t, cif['total_cif_value_base'], net_t)]
    pot = cif['potential_fta_savings']
    acts = ([_act('P0', '跨境关务合规主管', _dec(r['customs_hold_risk_base']), f"证件项 {r['permit_line_id']}（{r['sku_code']}，HS {r['hs_code']}）缺少强制监管证件，须补齐证件以避免 {r['customs_hold_risk_base']} {cur} 滞港查验风险。") for r in prm['hs_permit_rows'] if not r['permit_gate_passed']] + [_act('P1', '跨境关务专员', pot.get(r['decl_id'], _D0), f"优化 {r['sku_code']} 非原产料件占比以跨越 {r['fta_min_rvc_rate']} RVC 门槛，预计可释放 {_f2(pot.get(r['decl_id'], _D0))} {cur} 优惠减免。") for r in cif['customs_duty_rows'] if not r['fta_origin_eligible']])[:12] or [_act('P2', '跨境关务专员', _D0, '全部申报项原产地 RVC 与 HS 强制监管证件均齐套达标，可交由报关行人工核验放行。')]
    hl = f"监管证件缺失滞港阻断：{len(p_r) - pas_p} 项缺证（滞港风险 {_f2(hld_t)} {cur}），批次净应缴关税 {_f2(net_t)} {cur}，闭合尾差 0.00。" if v == 'PERMIT_GAP_HOLD_RISK_BLOCKED' else (f"监管证件全部齐套，{fta_n}/{len(d_r)} 项符合 FTA 原产地减免 {_f2(fta_t)} {cur}，批次净应缴关税 {_f2(net_t)} {cur}，闭合尾差 0.00。" if v == 'TARIFF_OPTIMIZATION_ADVISORY' else f"关务归类与监管证件全量放行：{fta_n} 项均享 FTA 优惠减免 {_f2(fta_t)} {cur}，完税总落地货值 {_f2(lnd_t)} {cur}。")
    return _res(v, t, g, hl, {'kpis': kpis, 'customs_duty_diff_pairs': pairs, 'customs_duty_rows': cif['customs_duty_rows'], 'hs_permit_rows': prm['hs_permit_rows'], 'action_items': acts}, f"核验报关归类项 {len(d_r)} 条（符合 FTA 原产地 {fta_n} 条），监管证件齐套 {pas_p}/{len(p_r)} 条", '基于十进制四舍五入精确核算 CIF 完税价格、区域价值成分 RVC 比例、MFN 与附加关税叠加净税额，并测算缺证滞港查验风险。', 'customs_declaration_table 与 hs_permit_compliance_table 必填列完整，关税完税核算闭合尾差 0.00。', '本报告为纯只读跨境关务 HS 编码归类、原产地与完税申报门禁（无外部写操作），不自动向海关申报系统推单亦不修改清关发票。', len(d_r) + len(p_r))

__all__ = ['compute_milestone_schedule_slippage_ratio', 'score_prd_acceptance_gate_pass_rate', 'quantify_launch_delay_margin_at_risk', 'run_product_prd_acceptance_gate', 'compute_feature_psi_and_ks_drift', 'decompose_slot_ctr_cvr_ranking_delta', 'quantify_exposure_concentration_gini', 'run_search_ranking_drift_bias_audit', 'audit_claim_evidence_coverage_ratio', 'score_restricted_policy_risk_exposure', 'classify_prelaunch_cert_expiry_buffer', 'run_listing_claim_compliance_gate', 'compute_customs_dutiable_cif_and_tariff_stack', 'evaluate_origin_rvc_threshold_pass', 'audit_restricted_hs_doc_completeness', 'run_customs_hs_origin_duty_gate']
