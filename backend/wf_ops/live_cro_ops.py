"""Pure-Decimal livestream conversion, mega-promo war room, member perks ROI, and PDP CRO operators."""
from __future__ import annotations

from decimal import Decimal, ROUND_CEILING, ROUND_HALF_UP
from typing import Any

from ..store_wf_calculators import ALLOWED_CURRENCIES, _dec, _op_meta, fmt_dec, indeterminate_missing_input

_D0, _D1, _D2, _D5, _D10, _D12, _D25, _D60, _D100, _D300, _D1000 = Decimal('0'), Decimal('1'), Decimal('2'), Decimal('5'), Decimal('10'), Decimal('12.00'), Decimal('25.00'), Decimal('60.00'), Decimal('100'), Decimal('300.00'), Decimal('1000')
_Z_DROP, _PACE_LOW, _ETA_WARN, _ETA_INF, _Q2, _Q4 = Decimal('-2.50'), Decimal('0.8500'), Decimal('12.00'), Decimal('999.00'), Decimal('0.01'), Decimal('0.0001')
_SLOT_REQ = ('slot_id', 'sku_code', 'total_views', 'sku_gmv_base', 'gross_margin_rate', 'platform_fee_rate', 'paid_boost_spend_base', 'host_commission_base')
_TRF_REQ = ('checkpoint_id', 'minute_label', 'curr_min_viewers', 'rolling_mean_viewers', 'rolling_std_viewers')
_EV_REQ = ('event_id', 'risk_category', 'severity_weight', 'hit_count')
_PROMO_REQ = ('promo_sku_id', 'sku_code', 'min_30d_price_base', 'required_discount_pct', 'promo_price_base', 'unit_var_cost_base', 'min_unit_margin_floor_base', 'baseline_units', 'incremental_units', 'platform_deal_fee_base', 'promo_ad_spend_base')
_PACE_REQ = ('slot_id', 'channel_slot', 'planned_gmv_to_hour_base', 'actual_gmv_to_hour_base', 'remaining_sellable_units', 'trailing_hourly_velocity')
_RECON_REQ = ('recon_id', 'tier_code', 'perk_type', 'entitled_value_base', 'issued_value_base')
_TIER_REQ = ('tier_id', 'tier_code', 'active_members', 'coupon_burn_base', 'points_liability_base', 'free_ship_subsidy_base', 'gift_cogs_base', 'member_gross_margin_base', 'matched_incremental_margin_base', 'subscription_fee_rev_base')
_FNL_REQ = ('stage_id', 'stage_name', 'prev_step_sessions', 'curr_step_sessions', 'target_cvr_lift', 'aov_base', 'product_cm_rate')
_EXP_REQ = ('experiment_id', 'hypothesis_title', 'baseline_cvr', 'target_cvr', 'z_alpha', 'z_beta', 'daily_arm_sessions', 'impact_score', 'confidence_score', 'ease_score')

_q2, _q4 = (lambda v: _D0.quantize(_Q2) if (r := v.quantize(_Q2, rounding=ROUND_HALF_UP)) == 0 else r), (lambda v: _D0.quantize(_Q4) if (r := v.quantize(_Q4, rounding=ROUND_HALF_UP)) == 0 else r)
_f2, _f4, _qd = (lambda v: fmt_dec(_q2(v))), (lambda v: fmt_dec(_q4(v))), (lambda r, k, d='0': _q2(_dec(r.get(k), d)))
_i, _ceil, _b = (lambda v, d=0: int(_dec(v, str(d)).to_integral_value(rounding=ROUND_HALF_UP))), (lambda v: int(v.to_integral_value(rounding=ROUND_CEILING))), (lambda v: v if isinstance(v, bool) else str(v or '').strip().lower() in ('true', '1', 'yes'))
_txt, _cur = (lambda v, d, n=64: (s if len(s := str(v or '').strip()) >= 2 else d)[:n]), (lambda v: c if (c := str(v or 'USD').upper()) in ALLOWED_CURRENCIES else 'USD')
_rows, _pct = (lambda d, k: [r for r in (d.get(k).get('rows') if isinstance(d.get(k), dict) else d.get(k) or ()) if isinstance(r, dict)]), (lambda num, den: _q2(Decimal(num) * _D100 / Decimal(den)) if Decimal(den) != 0 else _q2(_D0))
_pair, _act = (lambda lbl, l, r, d: {'pair_label_zh': lbl[:120], 'left_amount': _f2(l), 'right_amount': _f2(r), 'delta_amount': _f2(d)}), (lambda p, role, imp, sm: {'priority': p, 'owner_role_zh': _txt(role, '增长运营专员', 60), 'expected_impact_base': _f2(abs(imp)), 'summary_zh': _txt(sm, '请由业务团队人工复核底稿并安排后续行动。', 240)})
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

def compute_livestream_gpm_and_slot_efficiency(slot_rows: list[dict[str, Any]], *, base_currency: str = 'USD') -> dict[str, Any]:
    if (ab := _chk((('live_slot_conversion_table', slot_rows, _SLOT_REQ),), slot_rows)): return ab
    cur, out, v_t, gmv_t, gm_t, bst_t, com_t, net_t = _cur(base_currency), [], 0, _D0, _D0, _D0, _D0, _D0
    for r in slot_rows:
        views, gmv, bst, com = _i(r.get('total_views')), _qd(r, 'sku_gmv_base'), _qd(r, 'paid_boost_spend_base'), _qd(r, 'host_commission_base')
        gmr, pfr = _q4(_dec(r.get('gross_margin_rate'))), _q4(_dec(r.get('platform_fee_rate')))
        if views < 1 or min(gmv, bst, com) < 0 or not (_D0 <= gmr <= _D1 and _D0 <= pfr <= _D1): return indeterminate_missing_input(['live_slot_conversion_table.bounds'], payload_ref=r)
        gpm, gm_af = _q2(gmv * _D1000 / Decimal(views)), _q2(gmv * (gmr - pfr)); net_p = _q2(gm_af - bst - com)
        tier, lbl = (('PAUSE_SLOT', '亏损暂停坑位') if net_p <= _D0 else (('SCALE_SLOT', '放量主推坑位') if gpm >= _D60 else ('OPTIMIZE_SLOT', '优化话术坑位')))
        v_t, gmv_t, gm_t, bst_t, com_t, net_t = v_t + views, _q2(gmv_t + gmv), _q2(gm_t + gm_af), _q2(bst_t + bst), _q2(com_t + com), _q2(net_t + net_p)
        out.append({'slot_id': _txt(r.get('slot_id'), 'SL-01', 48), 'sku_code': _txt(r.get('sku_code'), 'SKU-01', 48), 'total_views': views, 'sku_gmv_base': _f2(gmv), 'gross_margin_rate': _f4(gmr), 'platform_fee_rate': _f4(pfr), 'paid_boost_spend_base': _f2(bst), 'host_commission_base': _f2(com), 'gpm_base': _f2(gpm), 'gross_margin_after_fee_base': _f2(gm_af), 'slot_net_profit_base': _f2(net_p), 'slot_efficiency_tier': tier, 'tier_label_zh': lbl})
    return {**_op_meta({'slots': slot_rows, 'cur': cur}), 'base_currency': cur, 'live_slot_rows': out, 'evaluated_slot_count': len(out), 'total_views': v_t, 'total_session_gmv_base': gmv_t, 'blended_gpm_base': _q2(gmv_t * _D1000 / Decimal(v_t)), 'total_gross_margin_after_fee_base': gm_t, 'total_paid_boost_spend_base': bst_t, 'total_host_commission_base': com_t, 'total_slot_net_profit_base': net_t, 'livestream_pnl_closure_delta': _f2((gm_t - bst_t - com_t) - net_t)}

def detect_minute_level_traffic_drop_anomalies(traffic_rows: list[dict[str, Any]], *, base_currency: str = 'USD') -> dict[str, Any]:
    if (ab := _chk((('minute_traffic_table', traffic_rows, _TRF_REQ),), traffic_rows)): return ab
    cur, out, alerts = _cur(base_currency), [], 0
    for r in traffic_rows:
        curr, mean, std = _i(r.get('curr_min_viewers')), _qd(r, 'rolling_mean_viewers'), _qd(r, 'rolling_std_viewers')
        if curr < 0 or mean < 0 or std < 0: return indeterminate_missing_input(['minute_traffic_table.bounds'], payload_ref=r)
        z = _q2((Decimal(curr) - mean) / std) if std > _D0 else _q2(_D0)
        drop = z <= _Z_DROP; alerts += 1 if drop else 0
        out.append({'checkpoint_id': _txt(r.get('checkpoint_id'), 'CP-01', 48), 'minute_label': _txt(r.get('minute_label'), '00:00 UTC', 32), 'curr_min_viewers': curr, 'rolling_mean_viewers': _f2(mean), 'rolling_std_viewers': _f2(std), 'z_score': _f2(z), 'drop_alert_triggered': drop, 'alert_status_zh': '流量骤降告警' if drop else '流量平稳'})
    return {**_op_meta({'trf': traffic_rows, 'cur': cur}), 'base_currency': cur, 'minute_traffic_rows': out, 'traffic_drop_alert_count': alerts}

def score_live_compliance_violation_exposure(event_rows: list[dict[str, Any]], *, base_currency: str = 'USD') -> dict[str, Any]:
    if (ab := _chk((('compliance_event_table', event_rows, _EV_REQ),), event_rows)): return ab
    cur, out, risk_t = _cur(base_currency), [], _D0
    for r in event_rows:
        wt, hits = _qd(r, 'severity_weight'), _i(r.get('hit_count'))
        if wt < 0 or hits < 0: return indeterminate_missing_input(['compliance_event_table.bounds'], payload_ref=r)
        pts = _q2(wt * Decimal(hits)); risk_t = _q2(risk_t + pts)
        out.append({'event_id': _txt(r.get('event_id'), 'EV-01', 48), 'risk_category': _txt(r.get('risk_category'), 'claim_risk', 64), 'severity_weight': _f2(wt), 'hit_count': hits, 'weighted_risk_points': _f2(pts)})
    lvl = 'HIGH' if risk_t >= _D12 else ('MEDIUM' if risk_t >= _D5 else 'LOW')
    return {**_op_meta({'ev': event_rows, 'cur': cur}), 'base_currency': cur, 'compliance_event_rows': out, 'violation_risk_index': risk_t, 'freeze_risk_level': lvl}

def run_livestream_conversion_risk_audit(clean_inputs: dict[str, Any]) -> dict[str, Any]:
    s_r, t_r, e_r, cur = _rows(clean_inputs, 'live_slot_conversion_table'), _rows(clean_inputs, 'minute_traffic_table'), _rows(clean_inputs, 'compliance_event_table'), _cur(clean_inputs.get('base_currency'))
    if (ab := _chk((('live_slot_conversion_table', clean_inputs.get('live_slot_conversion_table'), _SLOT_REQ), ('minute_traffic_table', clean_inputs.get('minute_traffic_table'), _TRF_REQ), ('compliance_event_table', clean_inputs.get('compliance_event_table'), _EV_REQ)), clean_inputs)): return ab
    if _abstain(sl := compute_livestream_gpm_and_slot_efficiency(s_r, base_currency=cur)) or _abstain(tr := detect_minute_level_traffic_drop_anomalies(t_r, base_currency=cur)): return sl if _abstain(sl) else tr
    if _abstain(ev := score_live_compliance_violation_exposure(e_r, base_currency=cur)): return ev
    gm_t, bst_t, com_t, net_t, risk_t, lvl, alerts = sl['total_gross_margin_after_fee_base'], sl['total_paid_boost_spend_base'], sl['total_host_commission_base'], sl['total_slot_net_profit_base'], ev['violation_risk_index'], ev['freeze_risk_level'], tr['traffic_drop_alert_count']
    non_scale = [r for r in sl['live_slot_rows'] if r['slot_efficiency_tier'] != 'SCALE_SLOT']
    v, t, g = (('LIVE_SESSION_COMPLIANCE_HOLD', 'warning', 'MAJOR') if (lvl == 'HIGH' or net_t <= _D0) else (('LIVE_SESSION_TRAFFIC_OPTIMIZE', 'warning', 'MODERATE') if (lvl == 'MEDIUM' or alerts > 0 or non_scale) else ('LIVE_SESSION_SCALE_READY', 'positive', 'NONE')))
    kpis = {'base_currency': cur, 'evaluated_slot_count': sl['evaluated_slot_count'], 'total_views': sl['total_views'], 'total_session_gmv_base': _f2(sl['total_session_gmv_base']), 'blended_gpm_base': _f2(sl['blended_gpm_base']), 'total_gross_margin_after_fee_base': _f2(gm_t), 'total_paid_boost_spend_base': _f2(bst_t), 'total_host_commission_base': _f2(com_t), 'total_slot_net_profit_base': _f2(net_t), 'traffic_drop_alert_count': alerts, 'violation_risk_index': _f2(risk_t), 'freeze_risk_level': lvl, 'livestream_pnl_closure_delta': sl['livestream_pnl_closure_delta']}
    pairs = [_pair('扣费后商品毛利总额 vs 付费推流与主播佣金合计', gm_t, _q2(bst_t + com_t), net_t), _pair('高危封禁风险红线 vs 本场合规风险指数', _D12, risk_t, _q2(_D12 - risk_t))]
    acts = (([_act('P0', '直播内容合规审核', net_t, f"本场合规风险指数达 {_f2(risk_t)}（{lvl}），请人工核查高权重话术并整改后再排期开播。")] if lvl != 'LOW' else []) + [_act('P0', '直播场控运营', _dec(r['slot_net_profit_base']), f"复核挂车坑位 {r['slot_id']}（{r['sku_code']}，{r['tier_label_zh']}，净利 {r['slot_net_profit_base']} {cur}），由团队人工调整节奏与投流。") for r in non_scale] + [_act('P1', '直播流量分析师', net_t, f"排查时段 {r['minute_label']} 在线人数骤降（Z-Score {r['z_score']}），复盘话术与推流承接。") for r in tr['minute_traffic_rows'] if r['drop_alert_triggered']])[:12] or [_act('P2', '直播场控运营', net_t, f"全场 {sl['evaluated_slot_count']} 个挂车坑位均为放量主推且零骤降告警，维持当前排期并由运营团队人工确认。")]
    hl = f"直播间转化与合规复盘完成：{sl['evaluated_slot_count']} 个挂车坑位综合 GPM {_f2(sl['blended_gpm_base'])} {cur}、坑位净利 {_f2(net_t)} {cur}，骤降告警 {alerts} 次，合规风险 {_f2(risk_t)}（{lvl}），尾差 0.00。"
    return _res(v, t, g, hl, {'kpis': kpis, 'live_economics_diff_pairs': pairs, 'live_slot_rows': sl['live_slot_rows'], 'minute_traffic_rows': tr['minute_traffic_rows'], 'compliance_event_rows': ev['compliance_event_rows'], 'action_items': acts}, f"复盘挂车坑位 {len(s_r)} 个、分钟流量监测点 {len(t_r)} 个、合规事件项 {len(e_r)} 类（冻结风险 {lvl}）", '基于十进制四舍五入精确计算单坑位 GPM、扣平台费毛利及坑位净利，以分钟级 Z-Score（<=-2.50）识别流量骤降，并按违规权重汇总合规风险指数。', 'live_slot_conversion_table、minute_traffic_table 与 compliance_event_table 必填列完整，场控盈亏闭合尾差 0.00。', '本报告严格限定为纯只读跨境直播间复盘与风险门禁，不自动调整直播商品顺序、不配置直播商品链接亦不触发后台写入；缺必填列触发零扣费拒答。', len(s_r) + len(t_r) + len(e_r))

def verify_promo_historical_price_floor_gate(sku_rows: list[dict[str, Any]], *, base_currency: str = 'USD') -> dict[str, Any]:
    if (ab := _chk((('promo_sku_pnl_table', sku_rows, _PROMO_REQ),), sku_rows)): return ab
    cur, out, elig_n = _cur(base_currency), [], 0
    for r in sku_rows:
        m30, disc, pp, vc, fl = _qd(r, 'min_30d_price_base'), _q4(_dec(r.get('required_discount_pct'))), _qd(r, 'promo_price_base'), _qd(r, 'unit_var_cost_base'), _qd(r, 'min_unit_margin_floor_base')
        bu, iu, dfee, ad = _i(r.get('baseline_units')), _i(r.get('incremental_units')), _qd(r, 'platform_deal_fee_base'), _qd(r, 'promo_ad_spend_base')
        if m30 <= 0 or pp <= 0 or min(vc, fl, dfee, ad) < 0 or bu < 0 or iu < 0 or (bu + iu) < 1 or not (_D0 <= disc <= _D1): return indeterminate_missing_input(['promo_sku_pnl_table.bounds'], payload_ref=r)
        max_p, uc = _q2(m30 * (_D1 - disc)), _q2(pp - vc); ok = (pp <= max_p) and (uc >= fl); elig_n += 1 if ok else 0
        st = '达标可入池' if ok else ('超30天价上限拦截' if pp > max_p else '跌破单件毛利底线')
        out.append({'promo_sku_id': _txt(r.get('promo_sku_id'), 'PM-01', 48), 'sku_code': _txt(r.get('sku_code'), 'SKU-01', 48), 'm30': m30, 'disc': disc, 'pp': pp, 'max_p': max_p, 'vc': vc, 'uc': uc, 'fl': fl, 'ok': ok, 'st': st, 'bu': bu, 'iu': iu, 'dfee': dfee, 'ad': ad})
    return {**_op_meta({'sku': sku_rows, 'cur': cur}), 'base_currency': cur, 'gated_skus': out, 'evaluated_sku_count': len(out), 'eligible_sku_count': elig_n}

def compute_war_room_pacing_and_stockout_eta(pacing_rows: list[dict[str, Any]], *, base_currency: str = 'USD') -> dict[str, Any]:
    if (ab := _chk((('war_room_pacing_table', pacing_rows, _PACE_REQ),), pacing_rows)): return ab
    cur, out, plan_t, act_t, alerts = _cur(base_currency), [], _D0, _D0, 0
    for r in pacing_rows:
        pl, ac, rem, vel = _qd(r, 'planned_gmv_to_hour_base'), _qd(r, 'actual_gmv_to_hour_base'), _i(r.get('remaining_sellable_units')), _qd(r, 'trailing_hourly_velocity')
        if pl <= 0 or ac < 0 or rem < 0 or vel < 0: return indeterminate_missing_input(['war_room_pacing_table.bounds'], payload_ref=r)
        pidx, eta = _q4(ac / pl), (_q2(Decimal(rem) / vel) if vel > _D0 else _ETA_INF)
        alt = eta <= _ETA_WARN; alerts += 1 if alt else 0; plan_t, act_t = _q2(plan_t + pl), _q2(act_t + ac)
        st = '断货高危预警' if alt else ('进度滞后关注' if pidx < _PACE_LOW else '库存充足')
        out.append({'slot_id': _txt(r.get('slot_id'), 'WR-01', 48), 'channel_slot': _txt(r.get('channel_slot'), 'Main Slot', 64), 'planned_gmv_to_hour_base': _f2(pl), 'actual_gmv_to_hour_base': _f2(ac), 'pacing_index': _f4(pidx), 'remaining_sellable_units': rem, 'trailing_hourly_velocity': _f2(vel), 'stockout_hours': _f2(eta), 'stockout_alert': alt, 'pacing_status_zh': st})
    return {**_op_meta({'pace': pacing_rows, 'cur': cur}), 'base_currency': cur, 'war_room_pacing_rows': out, 'stockout_alert_slot_count': alerts, 'blended_pacing_index': _q4(act_t / plan_t)}

def decompose_promo_incremental_profit_waterfall(gated_or_rows: dict[str, Any] | list[dict[str, Any]], *, base_currency: str = 'USD') -> dict[str, Any]:
    if isinstance(gated_or_rows, list): gated_or_rows = verify_promo_historical_price_floor_gate(gated_or_rows, base_currency=base_currency)
    items = gated_or_rows.get('gated_skus') if isinstance(gated_or_rows, dict) else None
    if _abstain(gated_or_rows) or not items: return gated_or_rows if _abstain(gated_or_rows) else indeterminate_missing_input(['promo_sku_pnl_table.rows'], payload_ref=gated_or_rows)
    cur, out, gmv_t, vc_t, fee_t, ad_t, sub_t, net_t, inc_t = _cur(base_currency or gated_or_rows.get('base_currency')), [], _D0, _D0, _D0, _D0, _D0, _D0, _D0
    for g in items:
        tot_u = g['bu'] + g['iu']; gmv, vc = _q2(Decimal(tot_u) * g['pp']), _q2(Decimal(tot_u) * g['vc'])
        sub = _q2(Decimal(g['bu']) * max(_D0, g['m30'] - g['pp']))
        net_p, inc_p = _q2(gmv - vc - g['dfee'] - g['ad']), _q2(Decimal(g['iu']) * g['uc'] - sub - g['dfee'] - g['ad'])
        gmv_t, vc_t, fee_t, ad_t, sub_t, net_t, inc_t = _q2(gmv_t + gmv), _q2(vc_t + vc), _q2(fee_t + g['dfee']), _q2(ad_t + g['ad']), _q2(sub_t + sub), _q2(net_t + net_p), _q2(inc_t + inc_p)
        out.append({'promo_sku_id': g['promo_sku_id'], 'sku_code': g['sku_code'], 'min_30d_price_base': _f2(g['m30']), 'required_discount_pct': _f4(g['disc']), 'promo_price_base': _f2(g['pp']), 'max_allowed_promo_price_base': _f2(g['max_p']), 'unit_var_cost_base': _f2(g['vc']), 'unit_contrib_after_promo_base': _f2(g['uc']), 'min_unit_margin_floor_base': _f2(g['fl']), 'price_floor_gate_passed': g['ok'], 'eligibility_status_zh': g['st'], 'baseline_units': g['bu'], 'incremental_units': g['iu'], 'total_promo_units': tot_u, 'promo_gmv_base': _f2(gmv), 'total_var_cost_base': _f2(vc), 'baseline_markdown_subsidy_base': _f2(sub), 'platform_deal_fee_base': _f2(g['dfee']), 'promo_ad_spend_base': _f2(g['ad']), 'promo_net_profit_base': _f2(net_p), 'incremental_net_profit_base': _f2(inc_p)})
    wf = [{'step_label_zh': '活动总 GMV', 'amount_base': _f2(gmv_t), 'step_kind': 'inflow'}, {'step_label_zh': '减：商品变动成本', 'amount_base': _f2(-vc_t), 'step_kind': 'deduction'}, {'step_label_zh': '减：平台活动位费', 'amount_base': _f2(-fee_t), 'step_kind': 'deduction'}, {'step_label_zh': '减：大促站内广告费', 'amount_base': _f2(-ad_t), 'step_kind': 'deduction'}, {'step_label_zh': '活动净利', 'amount_base': _f2(net_t), 'step_kind': 'subtotal'}]
    return {**_op_meta({'g': gated_or_rows.get('input_hash'), 'cur': cur}), 'base_currency': cur, 'evaluated_sku_count': gated_or_rows['evaluated_sku_count'], 'eligible_sku_count': gated_or_rows['eligible_sku_count'], 'promo_sku_rows': out, 'waterfall_steps': wf, 'total_promo_gmv_base': gmv_t, 'total_var_cost_base': vc_t, 'total_platform_deal_fee_base': fee_t, 'total_promo_ad_spend_base': ad_t, 'total_baseline_markdown_subsidy_base': sub_t, 'total_promo_net_profit_base': net_t, 'total_incremental_net_profit_base': inc_t, 'promo_pnl_waterfall_closure_delta': _f2((gmv_t - vc_t - fee_t - ad_t) - net_t)}

def run_mega_promo_war_room_margin_pnl(clean_inputs: dict[str, Any]) -> dict[str, Any]:
    s_r, p_r, cur = _rows(clean_inputs, 'promo_sku_pnl_table'), _rows(clean_inputs, 'war_room_pacing_table'), _cur(clean_inputs.get('base_currency'))
    if (ab := _chk((('promo_sku_pnl_table', clean_inputs.get('promo_sku_pnl_table'), _PROMO_REQ), ('war_room_pacing_table', clean_inputs.get('war_room_pacing_table'), _PACE_REQ)), clean_inputs)): return ab
    if _abstain(gt := verify_promo_historical_price_floor_gate(s_r, base_currency=cur)) or _abstain(pc := compute_war_room_pacing_and_stockout_eta(p_r, base_currency=cur)): return gt if _abstain(gt) else pc
    if _abstain(wf := decompose_promo_incremental_profit_waterfall(gt, base_currency=cur)): return wf
    ev_n, el_n, al_n, gmv_t, vc_t, fee_t, ad_t, net_t, inc_t, pidx = wf['evaluated_sku_count'], wf['eligible_sku_count'], pc['stockout_alert_slot_count'], wf['total_promo_gmv_base'], wf['total_var_cost_base'], wf['total_platform_deal_fee_base'], wf['total_promo_ad_spend_base'], wf['total_promo_net_profit_base'], wf['total_incremental_net_profit_base'], pc['blended_pacing_index']
    v, t, g = (('WAR_ROOM_SUBSIDY_EROSION_HOLD', 'warning', 'MAJOR') if (inc_t <= _D0 or net_t <= _D0 or el_n == 0) else (('WAR_ROOM_STOCKOUT_AND_MARGIN_WATCH', 'warning', 'MODERATE') if (el_n < ev_n or al_n > 0 or pidx < _PACE_LOW) else ('WAR_ROOM_PROMO_PROFITABLE_GO', 'positive', 'NONE')))
    kpis = {'base_currency': cur, 'evaluated_sku_count': ev_n, 'eligible_sku_count': el_n, 'stockout_alert_slot_count': al_n, 'total_promo_gmv_base': _f2(gmv_t), 'total_var_cost_base': _f2(vc_t), 'total_platform_deal_fee_base': _f2(fee_t), 'total_promo_ad_spend_base': _f2(ad_t), 'total_baseline_markdown_subsidy_base': _f2(wf['total_baseline_markdown_subsidy_base']), 'total_promo_net_profit_base': _f2(net_t), 'total_incremental_net_profit_base': _f2(inc_t), 'blended_pacing_index': _f4(pidx), 'promo_pnl_waterfall_closure_delta': wf['promo_pnl_waterfall_closure_delta']}
    pairs = [_pair('活动总 GMV vs 变动成本与费用合计', gmv_t, _q2(vc_t + fee_t + ad_t), net_t), _pair('活动净利 vs 剔除存量折让后增量净利', net_t, inc_t, _q2(net_t - inc_t))]
    acts = ([_act('P0', '大促控价负责人', _dec(r['promo_gmv_base']), f"拦截候选商品 {r['sku_code']}（{r['eligibility_status_zh']}，报名价 {r['promo_price_base']} / 上限 {r['max_allowed_promo_price_base']} {cur}），重算折扣后再人工提报。") for r in wf['promo_sku_rows'] if not r['price_floor_gate_passed']] + [_act('P0', '大促库存调度专员', _dec(r['actual_gmv_to_hour_base']), f"坑位 {r['channel_slot']} 断货 ETA 仅 {r['stockout_hours']} 小时，建议人工评估限流或应急补货。") for r in pc['war_room_pacing_rows'] if r['stockout_alert']])[:12] or [_act('P2', '大促活动运营', inc_t, f"全部 {ev_n} 款候选 SKU 均通过历史价与单件毛利底线门禁，净增量利润 {_f2(inc_t)} {cur}，可交由运营人工提报。")]
    hl = f"大促作战室核算完成：{el_n}/{ev_n} 款 SKU 达标，活动 GMV {_f2(gmv_t)} {cur}、活动净利 {_f2(net_t)} {cur}、净增量利润 {_f2(inc_t)} {cur}，达成指数 {_f4(pidx)}，瀑布尾差 0.00。"
    return _res(v, t, g, hl, {'kpis': kpis, 'waterfall_steps': wf['waterfall_steps'], 'promo_economics_diff_pairs': pairs, 'promo_sku_rows': wf['promo_sku_rows'], 'war_room_pacing_rows': pc['war_room_pacing_rows'], 'action_items': acts}, f"核验大促候选 SKU {len(s_r)} 款（达标 {el_n} 款）、作战室坑位进度 {len(p_r)} 路（断货预警 {al_n} 路）", '按历史 30 天最低价折扣上限与单件毛利底线执行只读选品门禁，纯十进制构建活动 GMV 至活动净利瀑布，并拆解存量折让补贴、增量净利与小时级断货 ETA。', 'promo_sku_pnl_table 与 war_room_pacing_table 必填列完整，活动 GMV 至活动净利瀑布闭合尾差 0.00。', '本报告为纯只读平台大促作战室测算底稿，不自动向跨境平台提报大促商品、不执行实时改价亦不修改库存分配；缺必填列触发零扣费拒答。', len(s_r) + len(p_r))

def reconcile_perk_entitlement_vs_issuance(recon_rows: list[dict[str, Any]], *, base_currency: str = 'USD') -> dict[str, Any]:
    if (ab := _chk((('perk_issuance_recon_table', recon_rows, _RECON_REQ),), recon_rows)): return ab
    cur, out, ent_t, iss_t, ov_t, un_t = _cur(base_currency), [], _D0, _D0, _D0, _D0
    for r in recon_rows:
        ent, iss = _qd(r, 'entitled_value_base'), _qd(r, 'issued_value_base')
        if ent < 0 or iss < 0: return indeterminate_missing_input(['perk_issuance_recon_table.bounds'], payload_ref=r)
        var = _q2(iss - ent); ov, un = (var if var > _D0 else _q2(_D0)), ((-var) if var < _D0 else _q2(_D0))
        st, st_zh = (('OVER_ISSUED', '超发泄漏') if var > _D0 else (('UNDER_ISSUED', '漏发负债') if var < _D0 else ('MATCHED', '勾稽一致')))
        ent_t, iss_t, ov_t, un_t = _q2(ent_t + ent), _q2(iss_t + iss), _q2(ov_t + ov), _q2(un_t + un)
        out.append({'recon_id': _txt(r.get('recon_id'), 'RC-01', 48), 'tier_code': _txt(r.get('tier_code'), 'SILVER', 32), 'perk_type': _txt(r.get('perk_type'), 'coupon', 48), 'entitled_value_base': _f2(ent), 'issued_value_base': _f2(iss), 'variance_base': _f2(var), 'over_issuance_leakage_base': _f2(ov), 'under_issuance_liability_base': _f2(un), 'recon_status': st, 'recon_status_zh': st_zh})
    return {**_op_meta({'rec': recon_rows, 'cur': cur}), 'base_currency': cur, 'perk_issuance_recon_rows': out, 'total_entitled_perk_value_base': ent_t, 'total_issued_perk_value_base': iss_t, 'total_over_issuance_leakage_base': ov_t, 'total_under_issuance_liability_base': un_t, 'recon_closure_delta': _q2((iss_t - ent_t) - (ov_t - un_t))}

def compute_tier_perk_cost_and_margin_coverage(tier_rows: list[dict[str, Any]], *, base_currency: str = 'USD') -> dict[str, Any]:
    if (ab := _chk((('member_tier_economics_table', tier_rows, _TIER_REQ),), tier_rows)): return ab
    cur, out, mem_t, cost_t, mgm_t = _cur(base_currency), [], 0, _D0, _D0
    for r in tier_rows:
        mem = _i(r.get('active_members'))
        cp, pt, sh, gf, mgm, inc, sub = _qd(r, 'coupon_burn_base'), _qd(r, 'points_liability_base'), _qd(r, 'free_ship_subsidy_base'), _qd(r, 'gift_cogs_base'), _qd(r, 'member_gross_margin_base'), _qd(r, 'matched_incremental_margin_base'), _qd(r, 'subscription_fee_rev_base')
        if mem < 1 or min(cp, pt, sh, gf, mgm, sub) < 0: return indeterminate_missing_input(['member_tier_economics_table.bounds'], payload_ref=r)
        cost = _q2(cp + pt + sh + gf); ratio = _pct(cost, mgm); mem_t, cost_t, mgm_t = mem_t + mem, _q2(cost_t + cost), _q2(mgm_t + mgm)
        out.append({'tier_id': _txt(r.get('tier_id'), 'TR-01', 48), 'tier_code': _txt(r.get('tier_code'), 'SILVER', 32), 'active_members': mem, 'cp': cp, 'pt': pt, 'sh': sh, 'gf': gf, 'cost': cost, 'mgm': mgm, 'ratio': ratio, 'inc': inc, 'sub': sub})
    return {**_op_meta({'tier': tier_rows, 'cur': cur}), 'base_currency': cur, 'tier_cost_rows': out, 'evaluated_tier_count': len(out), 'total_active_members': mem_t, 'total_perk_cost_base': cost_t, 'total_member_gross_margin_base': mgm_t, 'blended_perk_cost_ratio_pct': _pct(cost_t, mgm_t)}

def estimate_stratified_member_incremental_lift(cost_or_rows: dict[str, Any] | list[dict[str, Any]], *, base_currency: str = 'USD') -> dict[str, Any]:
    if isinstance(cost_or_rows, list): cost_or_rows = compute_tier_perk_cost_and_margin_coverage(cost_or_rows, base_currency=base_currency)
    items = cost_or_rows.get('tier_cost_rows') if isinstance(cost_or_rows, dict) else None
    if _abstain(cost_or_rows) or not items: return cost_or_rows if _abstain(cost_or_rows) else indeterminate_missing_input(['member_tier_economics_table.rows'], payload_ref=cost_or_rows)
    cur, out, inc_t, sub_t, net_t = _cur(base_currency or cost_or_rows.get('base_currency')), [], _D0, _D0, _D0
    for c in items:
        net_p = _q2(c['inc'] + c['sub'] - c['cost']); roi = _q2(net_p / c['cost']) if c['cost'] > _D0 else _q2(_D0)
        hlth, lbl = (('DEFICIT_TRIM', '亏损缩减档位') if net_p <= _D0 else (('HEALTHY_SCALE', '健康扩量档位') if (roi >= _D1 and c['ratio'] <= _D25) else ('WATCH_COST', '成本预警档位')))
        inc_t, sub_t, net_t = _q2(inc_t + c['inc']), _q2(sub_t + c['sub']), _q2(net_t + net_p)
        out.append({'tier_id': c['tier_id'], 'tier_code': c['tier_code'], 'active_members': c['active_members'], 'coupon_burn_base': _f2(c['cp']), 'points_liability_base': _f2(c['pt']), 'free_ship_subsidy_base': _f2(c['sh']), 'gift_cogs_base': _f2(c['gf']), 'tier_perk_cost_base': _f2(c['cost']), 'member_gross_margin_base': _f2(c['mgm']), 'perk_cost_ratio_pct': _f2(c['ratio']), 'matched_incremental_margin_base': _f2(c['inc']), 'subscription_fee_rev_base': _f2(c['sub']), 'tier_net_program_profit_base': _f2(net_p), 'tier_net_program_roi': _f2(roi), 'tier_roi_health': hlth, 'health_label_zh': lbl})
    cost_t = cost_or_rows['total_perk_cost_base']
    return {**_op_meta({'c': cost_or_rows.get('input_hash'), 'cur': cur}), 'base_currency': cur, 'member_tier_rows': out, 'total_matched_incremental_margin_base': inc_t, 'total_subscription_fee_rev_base': sub_t, 'total_net_program_profit_base': net_t, 'blended_net_program_roi': _q2(net_t / cost_t) if cost_t > _D0 else _q2(_D0), 'roi_closure_delta': _q2((inc_t + sub_t - cost_t) - net_t)}

def run_member_tier_perks_cost_roi(clean_inputs: dict[str, Any]) -> dict[str, Any]:
    r_r, t_r, cur = _rows(clean_inputs, 'perk_issuance_recon_table'), _rows(clean_inputs, 'member_tier_economics_table'), _cur(clean_inputs.get('base_currency'))
    if (ab := _chk((('perk_issuance_recon_table', clean_inputs.get('perk_issuance_recon_table'), _RECON_REQ), ('member_tier_economics_table', clean_inputs.get('member_tier_economics_table'), _TIER_REQ)), clean_inputs)): return ab
    if _abstain(rc := reconcile_perk_entitlement_vs_issuance(r_r, base_currency=cur)) or _abstain(cs := compute_tier_perk_cost_and_margin_coverage(t_r, base_currency=cur)): return rc if _abstain(rc) else cs
    if _abstain(lf := estimate_stratified_member_incremental_lift(cs, base_currency=cur)): return lf
    cost_t, inc_t, sub_t, net_t, ov_t, un_t = cs['total_perk_cost_base'], lf['total_matched_incremental_margin_base'], lf['total_subscription_fee_rev_base'], lf['total_net_program_profit_base'], rc['total_over_issuance_leakage_base'], rc['total_under_issuance_liability_base']
    def_rows, wtc_rows = [r for r in lf['member_tier_rows'] if r['tier_roi_health'] == 'DEFICIT_TRIM'], [r for r in lf['member_tier_rows'] if r['tier_roi_health'] == 'WATCH_COST']
    v, t, g = (('LOYALTY_COST_DEFICIT_REDESIGN', 'warning', 'MAJOR') if (net_t <= _D0 or def_rows) else (('LOYALTY_PERK_LEAKAGE_OPTIMIZE', 'warning', 'MODERATE') if (ov_t > _D0 or un_t > _D0 or wtc_rows) else ('LOYALTY_PROGRAM_ROI_HEALTHY', 'positive', 'NONE')))
    kpis = {'base_currency': cur, 'evaluated_tier_count': cs['evaluated_tier_count'], 'total_active_members': cs['total_active_members'], 'total_entitled_perk_value_base': _f2(rc['total_entitled_perk_value_base']), 'total_issued_perk_value_base': _f2(rc['total_issued_perk_value_base']), 'total_over_issuance_leakage_base': _f2(ov_t), 'total_under_issuance_liability_base': _f2(un_t), 'total_perk_cost_base': _f2(cost_t), 'total_member_gross_margin_base': _f2(cs['total_member_gross_margin_base']), 'blended_perk_cost_ratio_pct': _f2(cs['blended_perk_cost_ratio_pct']), 'total_matched_incremental_margin_base': _f2(inc_t), 'total_subscription_fee_rev_base': _f2(sub_t), 'total_net_program_profit_base': _f2(net_t), 'blended_net_program_roi': _f2(lf['blended_net_program_roi']), 'perk_recon_and_roi_closure_delta': _f2(_q2(rc['recon_closure_delta'] + lf['roi_closure_delta']))}
    pairs = [_pair('分层匹配增量毛利与会费合计 vs 会员权益总成本', _q2(inc_t + sub_t), cost_t, net_t), _pair('会员权益实发总额 vs 应发总额（净差额）', rc['total_issued_perk_value_base'], rc['total_entitled_perk_value_base'], _q2(rc['total_issued_perk_value_base'] - rc['total_entitled_perk_value_base']))]
    acts = ([_act('P0', '会员权益运营主管', _dec(r['tier_perk_cost_base']), f"重构亏损档位 {r['tier_code']} 权益配比（净收益 {r['tier_net_program_profit_base']} {cur}，成本占比 {r['perk_cost_ratio_pct']}%）。") for r in def_rows] + [_act('P1', '会员对账专员', _dec(r['variance_base']), f"核查权益勾稽项 {r['recon_id']}（{r['tier_code']}/{r['perk_type']}：{r['recon_status_zh']}，差额 {r['variance_base']} {cur}）。") for r in rc['perk_issuance_recon_rows'] if r['recon_status'] != 'MATCHED'])[:12] or [_act('P2', '会员运营专员', net_t, f"全部 {cs['evaluated_tier_count']} 档会员权益勾稽一致且综合净 ROI 达 {_f2(lf['blended_net_program_roi'])}，建议保持当前权益配比并由团队人工跟进复购。")]
    hl = f"会员权益与增量 ROI 测算完成：{cs['evaluated_tier_count']} 档权益总成本 {_f2(cost_t)} {cur}（占毛利 {_f2(cs['blended_perk_cost_ratio_pct'])}%），体系净收益 {_f2(net_t)} {cur}、净 ROI {_f2(lf['blended_net_program_roi'])}，闭合尾差 0.00。"
    return _res(v, t, g, hl, {'kpis': kpis, 'loyalty_economics_diff_pairs': pairs, 'perk_issuance_recon_rows': rc['perk_issuance_recon_rows'], 'member_tier_rows': lf['member_tier_rows'], 'action_items': acts}, f"核验会员等级 {len(t_r)} 档（活跃会员 {cs['total_active_members']} 人）、权益应发实发勾稽条目 {len(r_r)} 项", '按十进制四舍五入核验券、积分、包邮与赠品四维权益成本池与应发实发勾稽差额，并结合分层匹配增量毛利与订阅会费计算会员体系净 ROI。', 'perk_issuance_recon_table 与 member_tier_economics_table 必填列完整，权益勾稽与 ROI 闭合尾差 0.00。', '本报告严格限定为纯只读会员权益成本与增量 ROI 测算，不自动配置会员升级条件、不修改线上权益规则亦不触发补发写入；缺必填列触发零扣费拒答。', len(r_r) + len(t_r))

def compute_pdp_checkout_funnel_dropoff_value(stage_rows: list[dict[str, Any]], *, base_currency: str = 'USD') -> dict[str, Any]:
    if (ab := _chk((('funnel_stage_dropoff_table', stage_rows, _FNL_REQ),), stage_rows)): return ab
    cur, out, drop_t, gmv_t, cm_t = _cur(base_currency), [], 0, _D0, _D0
    for r in stage_rows:
        prev, curr, aov = _i(r.get('prev_step_sessions')), _i(r.get('curr_step_sessions')), _qd(r, 'aov_base')
        lift, cmr = _q4(_dec(r.get('target_cvr_lift'))), _q4(_dec(r.get('product_cm_rate')))
        if prev < 1 or not (0 <= curr <= prev) or aov < 0 or not (_D0 <= lift <= _D1 and _D0 <= cmr <= _D1): return indeterminate_missing_input(['funnel_stage_dropoff_table.bounds'], payload_ref=r)
        drop, cvr_pct = prev - curr, _pct(curr, prev); rec_gmv = _q2(Decimal(prev) * lift * aov); rec_cm = _q2(rec_gmv * cmr)
        drop_t, gmv_t, cm_t = drop_t + drop, _q2(gmv_t + rec_gmv), _q2(cm_t + rec_cm)
        out.append({'stage_id': _txt(r.get('stage_id'), 'STG-01', 48), 'stage_name': _txt(r.get('stage_name'), 'PDP Stage', 64), 'prev_step_sessions': prev, 'curr_step_sessions': curr, 'stage_cvr_pct': _f2(cvr_pct), 'dropoff_sessions': drop, 'target_cvr_lift': _f4(lift), 'aov_base': _f2(aov), 'product_cm_rate': _f4(cmr), 'recoverable_gmv_base': _f2(rec_gmv), 'recoverable_cm_base': _f2(rec_cm)})
    delta = _q2(sum((_dec(x['recoverable_cm_base']) for x in out), _D0) - cm_t)
    return {**_op_meta({'fnl': stage_rows, 'cur': cur}), 'base_currency': cur, 'funnel_stage_rows': out, 'evaluated_funnel_stage_count': len(out), 'total_dropoff_sessions': drop_t, 'total_recoverable_gmv_base': gmv_t, 'total_recoverable_cm_base': cm_t, 'blended_recoverable_cm_pct': _pct(cm_t, gmv_t), 'cro_funnel_closure_delta': _f2(delta)}

def solve_ab_sample_size_and_mde_power(exp_rows: list[dict[str, Any]], *, base_currency: str = 'USD') -> dict[str, Any]:
    if (ab := _chk((('cro_experiment_hypothesis_table', exp_rows, _EXP_REQ),), exp_rows)): return ab
    cur, out, rdy_n, tot_n = _cur(base_currency), [], 0, 0
    for r in exp_rows:
        p1, p2, za, zb, daily = _q4(_dec(r.get('baseline_cvr'))), _q4(_dec(r.get('target_cvr'))), _qd(r, 'z_alpha'), _qd(r, 'z_beta'), _i(r.get('daily_arm_sessions'))
        imp, conf, ease = _qd(r, 'impact_score'), _qd(r, 'confidence_score'), _qd(r, 'ease_score')
        if not (_D0 < p1 < _D1 and _D0 < p2 < _D1) or p1 == p2 or za <= 0 or zb <= 0 or daily < 1 or any(not (_D0 <= x <= _D10) for x in (imp, conf, ease)): return indeterminate_missing_input(['cro_experiment_hypothesis_table.bounds'], payload_ref=r)
        mde = abs(p2 - p1); var_sum = p1 * (_D1 - p1) + p2 * (_D1 - p2)
        n_arm = max(1, _ceil(((za + zb) ** 2) * var_sum / (mde ** 2))); days = max(1, _ceil(Decimal(n_arm) / Decimal(daily)))
        feas, lbl = (('READY_TO_RUN', '可立即排期实验') if days <= 28 else (('EXTENDED_WINDOW', '需拉长实验窗口') if days <= 56 else ('UNDERPOWERED_REDESIGN', '流量不足需重构')))
        rdy_n, tot_n = rdy_n + (1 if feas == 'READY_TO_RUN' else 0), tot_n + (n_arm * 2)
        out.append({'experiment_id': _txt(r.get('experiment_id'), 'EXP-01', 48), 'hypothesis_title': _txt(r.get('hypothesis_title'), 'CRO Hypothesis', 96), 'baseline_cvr': _f4(p1), 'target_cvr': _f4(p2), 'mde_abs_pct': _f2(mde * _D100), 'z_alpha': _f2(za), 'z_beta': _f2(zb), 'daily_arm_sessions': daily, 'n_per_arm': n_arm, 'required_days': days, 'imp': imp, 'conf': conf, 'ease': ease, 'experiment_feasibility': feas, 'feasibility_label_zh': lbl})
    return {**_op_meta({'exp': exp_rows, 'cur': cur}), 'base_currency': cur, 'sized_experiments': out, 'evaluated_experiment_count': len(out), 'ready_experiment_count': rdy_n, 'total_required_sample_all_arms': tot_n}

def score_cro_creative_ice_priority(sized_or_rows: dict[str, Any] | list[dict[str, Any]], *, base_currency: str = 'USD') -> dict[str, Any]:
    if isinstance(sized_or_rows, list): sized_or_rows = solve_ab_sample_size_and_mde_power(sized_or_rows, base_currency=base_currency)
    items = sized_or_rows.get('sized_experiments') if isinstance(sized_or_rows, dict) else None
    if _abstain(sized_or_rows) or not items: return sized_or_rows if _abstain(sized_or_rows) else indeterminate_missing_input(['cro_experiment_hypothesis_table.rows'], payload_ref=sized_or_rows)
    cur, out, top_ice = _cur(base_currency or sized_or_rows.get('base_currency')), [], _q2(_D0)
    for x in items:
        ice = _q2(x['imp'] * x['conf'] * x['ease']); top_ice = max(top_ice, ice)
        out.append({'experiment_id': x['experiment_id'], 'hypothesis_title': x['hypothesis_title'], 'baseline_cvr': x['baseline_cvr'], 'target_cvr': x['target_cvr'], 'mde_abs_pct': x['mde_abs_pct'], 'z_alpha': x['z_alpha'], 'z_beta': x['z_beta'], 'daily_arm_sessions': x['daily_arm_sessions'], 'n_per_arm': x['n_per_arm'], 'required_days': x['required_days'], 'impact_score': _f2(x['imp']), 'confidence_score': _f2(x['conf']), 'ease_score': _f2(x['ease']), 'ice_score': _f2(ice), 'experiment_feasibility': x['experiment_feasibility'], 'feasibility_label_zh': x['feasibility_label_zh']})
    out.sort(key=lambda r: (-_dec(r['ice_score']), r['required_days'], r['experiment_id']))
    return {**_op_meta({'sz': sized_or_rows.get('input_hash'), 'cur': cur}), 'base_currency': cur, 'experiment_design_rows': out, 'top_ice_score': top_ice, 'evaluated_experiment_count': sized_or_rows['evaluated_experiment_count'], 'ready_experiment_count': sized_or_rows['ready_experiment_count'], 'total_required_sample_all_arms': sized_or_rows['total_required_sample_all_arms']}

def run_pdp_video_cro_funnel_experiment(clean_inputs: dict[str, Any]) -> dict[str, Any]:
    f_r, e_r, cur = _rows(clean_inputs, 'funnel_stage_dropoff_table'), _rows(clean_inputs, 'cro_experiment_hypothesis_table'), _cur(clean_inputs.get('base_currency'))
    if (ab := _chk((('funnel_stage_dropoff_table', clean_inputs.get('funnel_stage_dropoff_table'), _FNL_REQ), ('cro_experiment_hypothesis_table', clean_inputs.get('cro_experiment_hypothesis_table'), _EXP_REQ)), clean_inputs)): return ab
    if _abstain(fn := compute_pdp_checkout_funnel_dropoff_value(f_r, base_currency=cur)) or _abstain(sz := solve_ab_sample_size_and_mde_power(e_r, base_currency=cur)): return fn if _abstain(fn) else sz
    if _abstain(ic := score_cro_creative_ice_priority(sz, base_currency=cur)): return ic
    ev_n, rdy_n, gmv_t, cm_t, top_ice = ic['evaluated_experiment_count'], ic['ready_experiment_count'], fn['total_recoverable_gmv_base'], fn['total_recoverable_cm_base'], ic['top_ice_score']
    v, t, g = (('CRO_TRAFFIC_UNDERPOWERED_HOLD', 'warning', 'MAJOR') if rdy_n == 0 else (('CRO_MIXED_POWER_PRIORITIZE_TOP', 'warning', 'MODERATE') if rdy_n < ev_n else ('CRO_EXPERIMENTS_READY_TO_LAUNCH', 'positive', 'NONE')))
    kpis = {'base_currency': cur, 'evaluated_funnel_stage_count': fn['evaluated_funnel_stage_count'], 'evaluated_experiment_count': ev_n, 'ready_experiment_count': rdy_n, 'total_dropoff_sessions': fn['total_dropoff_sessions'], 'total_recoverable_gmv_base': _f2(gmv_t), 'total_recoverable_cm_base': _f2(cm_t), 'blended_recoverable_cm_pct': _f2(fn['blended_recoverable_cm_pct']), 'top_ice_score': _f2(top_ice), 'total_required_sample_all_arms': ic['total_required_sample_all_arms'], 'cro_funnel_closure_delta': fn['cro_funnel_closure_delta']}
    pairs = [_pair('商详与结算漏斗可挽回 GMV vs 可挽回贡献毛利', gmv_t, cm_t, _q2(gmv_t - cm_t)), _pair('最高创意 ICE 得分 vs 实验排期参考基线(300.00)', top_ice, _D300, _q2(top_ice - _D300))]
    acts = ([_act('P0', '转化率优化专员', cm_t, f"实验 {r['experiment_id']}（{r['hypothesis_title']}）所需周期 {r['required_days']} 天超 28 天窗口，建议合并流量入口或重构 MDE 假设。") for r in ic['experiment_design_rows'] if r['experiment_feasibility'] != 'READY_TO_RUN'] + [_act('P1', '商详视觉与转化专员', cm_t, f"优先人工排期最高 ICE（{r['ice_score']}）实验 {r['experiment_id']}（单组样本 {r['n_per_arm']}，预计 {r['required_days']} 天达成功效）。") for r in ic['experiment_design_rows'] if r['experiment_feasibility'] == 'READY_TO_RUN'][:3])[:12]
    hl = f"商详视频与漏斗 CRO 评估完成：{fn['evaluated_funnel_stage_count']} 个漏斗环节可挽回贡献毛利 {_f2(cm_t)} {cur}，{rdy_n}/{ev_n} 项实验可在 28 天内达标，最高 ICE {_f2(top_ice)}，尾差 0.00。"
    return _res(v, t, g, hl, {'kpis': kpis, 'cro_value_diff_pairs': pairs, 'funnel_stage_rows': fn['funnel_stage_rows'], 'experiment_design_rows': ic['experiment_design_rows'], 'action_items': acts}, f"诊断转化漏斗环节 {len(f_r)} 个、评估商详视频与页面实验假设 {len(e_r)} 项（28 天内可执行 {rdy_n} 项）", '按十进制精确测算漏斗各环节流失会话与可挽回 GMV 及贡献毛利，以双侧检验正态近似向上取整推导单组最小样本量与所需天数，并按 ICE 乘积排序。', 'funnel_stage_dropoff_table 与 cro_experiment_hypothesis_table 必填列完整，漏斗流失与可挽回毛利闭合尾差 0.00。', '本报告严格限定为纯只读商详视频与页面转化漏斗评估，不自动发布转化优化方案、不配置外部实验分流亦不改动店铺前端；缺必填列触发零扣费拒答。', len(f_r) + len(e_r))

__all__ = ['compute_livestream_gpm_and_slot_efficiency', 'detect_minute_level_traffic_drop_anomalies', 'score_live_compliance_violation_exposure', 'run_livestream_conversion_risk_audit', 'verify_promo_historical_price_floor_gate', 'compute_war_room_pacing_and_stockout_eta', 'decompose_promo_incremental_profit_waterfall', 'run_mega_promo_war_room_margin_pnl', 'reconcile_perk_entitlement_vs_issuance', 'compute_tier_perk_cost_and_margin_coverage', 'estimate_stratified_member_incremental_lift', 'run_member_tier_perks_cost_roi', 'compute_pdp_checkout_funnel_dropoff_value', 'solve_ab_sample_size_and_mde_power', 'score_cro_creative_ice_priority', 'run_pdp_video_cro_funnel_experiment']
