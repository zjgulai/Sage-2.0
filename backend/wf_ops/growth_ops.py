"""Pure-Decimal growth operators for RFM CLV, churn winback lift, reverse RMA cost, and geo-holdout iROAS."""
from __future__ import annotations

from decimal import Decimal, ROUND_FLOOR, ROUND_HALF_UP
from typing import Any

from backend.store_wf_calculators import ALLOWED_CURRENCIES, _dec, _op_meta, fmt_dec, indeterminate_missing_input, quantize_rate

_D0, _D1, _D100, _Q2, _Q4 = Decimal('0'), Decimal('1'), Decimal('100'), Decimal('0.01'), Decimal('0.0001')
_TIER_RANK = {'TIER-DORMANT': 1, 'TIER-STANDARD': 2, 'TIER-SILVER': 3, 'TIER-GOLD': 4, 'TIER-PLATINUM': 5}
_SUPP_COLS = ('suppressed_blacklist', 'suppressed_open_ticket', 'suppressed_recent_order', 'suppressed_invalid_contact')
_ROUTE_ADVICE = {'RESTOCK_REVIEW_ONLY': '建议复核原品级备售', 'REFURB_RELIST_REVIEW': '建议整备翻新重售评估', 'LIQUIDATION_LOT': '建议批量尾货折价处置', 'RECYCLE_DESTROY': '建议合规环保报废核销', 'CARRIER_CLAIM_HOLD': '建议暂扣核查并向承运商索赔'}
_RFM_REQ, _STITCH_REQ = ('customer_id', 'primary_channel', 't1_tier', 't2_tier', 'recency_days', 'valid_orders_365d', 'net_gmv_365d_base', 'returns_deduction_base', 'benefit_cost_base', 'retention_clv_pred_base'), ('source_channel', 'raw_event_records', 'deduped_event_records', 'matched_customers', 'conflict_records')
_POOL_REQ, _EXP_REQ = ('stratum_code', 'lifecycle_stage', 'total_pool_members', *_SUPP_COLS, 'treatment_assigned_members', 'control_assigned_members'), ('stratum_code', 'treatment_members', 'treatment_converters', 'treatment_gross_profit_base', 'control_members', 'control_converters', 'control_gross_profit_base', 'outreach_touch_cost_base', 'coupon_subsidy_cost_base')
_RMA_REQ, _COST_REQ = ('rma_id', 'sku_code', 'channel', 'return_reason', 'authorized_units', 'qc_received_units', 'unauthorized_units', 'unit_retail_value_base', 'expected_grade', 'actual_qc_grade', 'missing_accessory_deduction_base', 'disposition_route'), ('rma_id', 'gross_return_value_base', 'salvage_gross_recovery_base', 'reverse_freight_cost_base', 'qc_handling_cost_base', 'grade_depreciation_loss_base', 'refurbishment_cost_base')
_CH_REQ, _GEO_REQ = ('channel', 'market_code', 'stage_phase', 'prior_budget_base', 'allocated_active_budget_base', 'channel_cap_base', 'cpa_tolerance_multiplier', 'target_cpa_base', 'inventory_cover_days'), ('pair_id', 'market_code', 'channel', 'treat_pre_rev_base', 'treat_post_rev_base', 'ctrl_pre_rev_base', 'ctrl_post_rev_base', 'incremental_ad_spend_base', 'platform_attributed_rev_base', 'is_contaminated_excluded')

_q2, _q4 = (lambda v: _D0.quantize(_Q2) if (r := v.quantize(_Q2, rounding=ROUND_HALF_UP)) == 0 else r), (lambda v: _D0.quantize(_Q4) if (r := v.quantize(_Q4, rounding=ROUND_HALF_UP)) == 0 else r)
_f2, _f4, _qd = (lambda v: fmt_dec(_q2(v))), (lambda v: fmt_dec(_q4(v))), (lambda r, k, d='0': _q2(_dec(r.get(k), d)))
_i, _b = (lambda v: int(_dec(v).to_integral_value(rounding=ROUND_HALF_UP))), (lambda v: v if isinstance(v, bool) else str(v or '').strip().lower() in ('true', '1', 'yes'))
_cur, _txt = (lambda v: c if (c := str(v or 'USD').upper()) in ALLOWED_CURRENCIES else 'USD'), (lambda v, d, n=64: (str(v or d).strip() or d)[:n])
_rows, _pair = (lambda d, k: [r for r in (d.get(k).get('rows') if isinstance(d.get(k), dict) else d.get(k) or ()) if isinstance(r, dict)]), (lambda lbl, l, r, d: {'pair_label_zh': lbl, 'left_amount': _f2(l), 'right_amount': _f2(r), 'delta_amount': _f2(d)})
_act, _abstain = (lambda p, s, role, imp: {'priority': p, 'summary_zh': _txt(s, '核查异常并人工复核。', 240), 'owner_role_zh': _txt(role, '运营负责人', 60), 'expected_impact_base': _f2(abs(imp))}), (lambda x: isinstance(x, dict) and x.get('verdict') == 'INDETERMINATE_MISSING_INPUT')
_res = lambda v, t, g, h, d, s, m, c, a, n: {'verdict': v, 'status_tone': t, 'severity_grade': g, 'headline_zh': _txt(h, v, 240), 'deterministic_outputs': d, 'sample_size_summary': _txt(s, f'样本 {n} 行', 240), 'methodology_zh': _txt(m, '纯十进制确定性核算。', 500), 'data_completeness_zh': _txt(c, '必填字段完整。', 300), 'abstention_boundaries_zh': _txt(a, '仅作只读核验建议。', 400), 'sample_count': n}

def _check_tbl(d: dict[str, Any], specs: tuple[tuple[str, tuple[str, ...]], ...]) -> dict[str, Any] | None:
    missing: list[str] = []
    for slot, req in specs:
        raw, rows = d.get(slot), _rows(d, slot)
        if not rows: missing.append(f'{slot}.rows'); continue
        cols = ({str(c).strip() for c in raw.get('columns') or () if str(c).strip()} if isinstance(raw, dict) and isinstance(raw.get('columns'), list) else set()) | {str(k).strip() for k in rows[0]}
        missing.extend(f'{slot}.{c}' for c in req if c not in cols)
    return indeterminate_missing_input(list(dict.fromkeys(missing)), payload_ref=d) if missing else None

def stitch_omnichannel_customer_events(stitch_rows: list[dict[str, Any]], *, base_currency: str = 'USD') -> dict[str, Any]:
    if not stitch_rows: return indeterminate_missing_input(['id_stitching_summary_table.rows'], payload_ref=stitch_rows)
    cur, out, raw_t, ded_t, conf_t = _cur(base_currency), [], 0, 0, 0
    for r in stitch_rows:
        rn, dn, mn, cn = max(0, _i(r.get('raw_event_records'))), max(0, _i(r.get('deduped_event_records'))), max(0, _i(r.get('matched_customers'))), max(0, _i(r.get('conflict_records')))
        raw_t, ded_t, conf_t = raw_t + rn, ded_t + dn, conf_t + cn; out.append({'source_channel': _txt(r.get('source_channel'), 'Unknown', 80), 'raw_event_records': rn, 'deduped_event_records': dn, 'matched_customers': mn, 'conflict_records': cn, 'dedup_retention_rate': _f4(Decimal(dn) / Decimal(rn) if rn > 0 else _D0)})
    return {**_op_meta({'stitch': stitch_rows, 'cur': cur}), 'base_currency': cur, 'stitching_summary_rows': out, 'stitched_raw_events': raw_t, 'stitched_deduped_events': ded_t, 'stitching_conflict_records': conf_t}

def score_rfm_tiers_with_boundary_rules(snapshot_rows: list[dict[str, Any]], *, base_currency: str = 'USD') -> dict[str, Any]:
    if not snapshot_rows: return indeterminate_missing_input(['customer_rfm_snapshot_table.rows'], payload_ref=snapshot_rows)
    cur, scored, gmv_t, ret_t, ben_t, pred_t = _cur(base_currency), [], _D0, _D0, _D0, _D0
    for r in snapshot_rows:
        t1, t2 = _txt(r.get('t1_tier'), 'TIER-STANDARD', 32), _txt(r.get('t2_tier'), 'TIER-STANDARD', 32)
        gmv, ret, ben, pred = _qd(r, 'net_gmv_365d_base'), _qd(r, 'returns_deduction_base'), _qd(r, 'benefit_cost_base'), _qd(r, 'retention_clv_pred_base')
        hist = _q2(gmv - ret - ben); gmv_t, ret_t, ben_t, pred_t = _q2(gmv_t + gmv), _q2(ret_t + ret), _q2(ben_t + ben), _q2(pred_t + pred)
        scored.append({'customer_id': _txt(r.get('customer_id'), 'MEM', 64), 't1_tier': t1, 't2_tier': t2, 'r1': _TIER_RANK.get(t1, 0), 'r2': _TIER_RANK.get(t2, 0), 'net_gmv': gmv, 'returns': ret, 'benefit': ben, 'hist': hist, 'pred': pred, 'total': _q2(hist + pred)})
    return {**_op_meta({'snaps': snapshot_rows, 'cur': cur}), 'base_currency': cur, 'members': scored, 'co_reg': len(scored), 'gmv_total': gmv_t, 'returns_total': ret_t, 'benefit_total': ben_t, 'hist_total': _q2(gmv_t - ret_t - ben_t), 'pred_total': pred_t}

def compute_tier_migration_and_attribution(scored: dict[str, Any], *, base_currency: str = 'USD') -> dict[str, Any]:
    if not (members := scored.get('members') if isinstance(scored, dict) else None): return indeterminate_missing_input(['customer_rfm_snapshot_table.rows'], payload_ref=scored)
    cur, co_reg, buckets, cnts = _cur(base_currency or scored.get('base_currency')), len(members), {}, {'UPGRADE': 0, 'RETENTION': 0, 'DOWNGRADE': 0}
    for m in members:
        dr = 'UPGRADE' if m['r2'] > m['r1'] else ('DOWNGRADE' if m['r2'] < m['r1'] else 'RETENTION')
        key = (m['t1_tier'], m['t2_tier'], m['r1'], m['r2'], dr); buckets[key], cnts[dr] = buckets.get(key, 0) + 1, cnts[dr] + 1
    rows = [{'t1_tier': k[0], 't2_tier': k[1], 'customer_count': c, 'migration_direction': k[4], 'share_of_members': _f4(Decimal(c) / Decimal(co_reg))} for k, c in sorted(buckets.items(), key=lambda x: (-x[0][2], -x[0][3], x[0][0], x[0][1]))]
    up, ret, down = cnts['UPGRADE'], cnts['RETENTION'], cnts['DOWNGRADE']
    return {**_op_meta({'scored': scored.get('input_hash'), 'cur': cur}), 'base_currency': cur, 'tier_migration_rows': rows, 'upgraded_member_count': up, 'retained_member_count': ret, 'downgraded_member_count': down, 'net_upgrade_rate': quantize_rate(Decimal(up - down) / Decimal(co_reg)), 'migration_conservation_delta': _q2(Decimal(up + ret + down - co_reg))}

def calculate_retention_linked_member_clv(scored: dict[str, Any], *, base_currency: str = 'USD') -> dict[str, Any]:
    if not (members := scored.get('members') if isinstance(scored, dict) else None): return indeterminate_missing_input(['customer_rfm_snapshot_table.rows'], payload_ref=scored)
    cur, co_reg, grp = _cur(base_currency or scored.get('base_currency')), len(members), {}
    for m in members:
        b = grp.setdefault(m['t2_tier'], {'rank': m['r2'], 'cnt': 0, 'hist': _D0, 'pred': _D0})
        b['cnt'], b['hist'], b['pred'] = b['cnt'] + 1, _q2(b['hist'] + m['hist']), _q2(b['pred'] + m['pred'])
    hist_t, pred_t, gmv_t = scored['hist_total'], scored['pred_total'], scored['gmv_total']
    port_t, ded_t, rows, roll_t = _q2(hist_t + pred_t), _q2(scored['returns_total'] + scored['benefit_total']), [], _D0
    for tier, b in sorted(grp.items(), key=lambda x: (-x[1]['rank'], x[0])):
        tot = _q2(b['hist'] + b['pred']); roll_t = _q2(roll_t + tot)
        rows.append({'t2_tier': tier, 'member_count': b['cnt'], 'historical_net_contrib_base': _f2(b['hist']), 'predicted_retention_clv_base': _f2(b['pred']), 'total_member_clv_base': _f2(tot), 'avg_clv_per_member_base': _f2(tot / Decimal(b['cnt'])), 'clv_share_ratio': _f4(tot / port_t if port_t != 0 else _D0)})
    pairs = [_pair('365天净 GMV 总额 vs 退货及权益扣减总额', gmv_t, ded_t, hist_t), _pair('预测留存 CLV 总额 vs 历史净贡献总额', pred_t, hist_t, _q2(pred_t - hist_t)), _pair('组合总 CLV（快照汇总） vs T2 层级汇总核对', port_t, roll_t, _q2(port_t - roll_t))]
    return {**_op_meta({'scored': scored.get('input_hash'), 'cur': cur}), 'base_currency': cur, 'tier_clv_rollup_rows': rows, 'clv_diff_pairs': pairs, 'historical_net_contrib_total_base': hist_t, 'predicted_retention_clv_total_base': pred_t, 'portfolio_total_clv_base': port_t, 'avg_member_total_clv_base': _q2(port_t / Decimal(co_reg)), 'breakeven_roas': quantize_rate(gmv_t / hist_t) if hist_t > 0 else _q2(_D0), 'clv_closure_delta': _q2((hist_t + pred_t) - roll_t)}

def run_omnichannel_rfm_clv_segmentation(clean_inputs: dict[str, Any]) -> dict[str, Any]:
    if (ab := _check_tbl(clean_inputs, (('customer_rfm_snapshot_table', _RFM_REQ), ('id_stitching_summary_table', _STITCH_REQ)))): return ab
    cur, snaps, stitch = _cur(clean_inputs.get('base_currency')), _rows(clean_inputs, 'customer_rfm_snapshot_table'), _rows(clean_inputs, 'id_stitching_summary_table')
    st, sc = stitch_omnichannel_customer_events(stitch, base_currency=cur), score_rfm_tiers_with_boundary_rules(snaps, base_currency=cur)
    mg, cl = compute_tier_migration_and_attribution(sc, base_currency=cur), calculate_retention_linked_member_clv(sc, base_currency=cur)
    ded_r = (sc['returns_total'] + sc['benefit_total']) / sc['gmv_total'] if sc['gmv_total'] > 0 else _D0
    if mg['downgraded_member_count'] > mg['upgraded_member_count']:
        v, t, g, hl = 'DOWNGRADE_MIGRATION_ALERT', 'warning', 'MAJOR', f"共登记会员 {sc['co_reg']} 人检出净降级趋势（升级 {mg['upgraded_member_count']} / 降级 {mg['downgraded_member_count']}），伴随 {st['stitching_conflict_records']} 笔拼接冲突，需重点排查。"
        acts = [_act('P0', f"复核 {mg['downgraded_member_count']} 名降级会员的退货与流失动因并排查高价值客群断档。", 'CRM 运营负责人', cl['predicted_retention_clv_total_base']), _act('P1', f"优先清理 {st['stitching_conflict_records']} 笔跨渠道 ID 拼接冲突，避免假降级误判。", '数据工程主管', sc['returns_total'])]
    elif ded_r >= Decimal('0.20'):
        v, t, g, hl = 'PROMO_TRANSIENT_REVIEW', 'warning', 'MODERATE', f"净升级率 {_f2(mg['net_upgrade_rate'])} 但退货及权益扣减占比偏高（{_f2(ded_r * _D100)}%），疑似大促脉冲跃迁需二次复核。"
        acts = [_act('P1', '对大促期间高退货与高权益补贴跃迁会员执行剔除脉冲单后的二次边界复核。', '商业分析与定价主管', sc['returns_total']), _act('P2', f"跟踪 {mg['upgraded_member_count']} 名跃迁会员在活动后 60 天内的无补贴自然复购率。", '客户留存分析师', sc['benefit_total'])]
    else:
        v, t, g, hl = 'PORTFOLIO_UPGRADE_HEALTHY', 'positive', 'NONE', f"共登记会员 {sc['co_reg']} 人健康净升级（升级 {mg['upgraded_member_count']} / 降级 {mg['downgraded_member_count']}），组合总 CLV {_f2(cl['portfolio_total_clv_base'])} {cur}，闭合尾差 0.00。"
        acts = [_act('P1', f"巩固高价值 T2 客群留存权益，跟踪 {mg['downgraded_member_count']} 名降级会员的回流表现。", '客户留存分析师', cl['predicted_retention_clv_total_base']), _act('P2', f"核查 {st['stitching_conflict_records']} 笔待解决跨渠道 ID 冲突记录以持续提升拼接纯净度。", '数据工程主管', sc['returns_total'])]
    kpis = {'base_currency': cur, 'co_registered_member_count': sc['co_reg'], 'upgraded_member_count': mg['upgraded_member_count'], 'retained_member_count': mg['retained_member_count'], 'downgraded_member_count': mg['downgraded_member_count'], 'stitched_raw_events': st['stitched_raw_events'], 'stitched_deduped_events': st['stitched_deduped_events'], 'stitching_conflict_records': st['stitching_conflict_records'], 'historical_net_contrib_total_base': _f2(cl['historical_net_contrib_total_base']), 'predicted_retention_clv_total_base': _f2(cl['predicted_retention_clv_total_base']), 'portfolio_total_clv_base': _f2(cl['portfolio_total_clv_base']), 'avg_member_total_clv_base': _f2(cl['avg_member_total_clv_base']), 'net_upgrade_rate': _f2(mg['net_upgrade_rate']), 'breakeven_roas': _f2(cl['breakeven_roas']), 'migration_conservation_delta': _f2(mg['migration_conservation_delta']), 'clv_closure_delta': _f2(cl['clv_closure_delta'])}
    return _res(v, t, g, hl, {'kpis': kpis, 'tier_migration_rows': mg['tier_migration_rows'], 'tier_clv_rollup_rows': cl['tier_clv_rollup_rows'], 'stitching_summary_rows': st['stitching_summary_rows'], 'clv_diff_pairs': cl['clv_diff_pairs'], 'action_items': acts}, f"共登记会员 {sc['co_reg']} 人、跨 {len(stitch)} 个来源渠道、原始事件 {st['stitched_raw_events']} 条", '基于纯十进制 ROUND_HALF_UP 核验跨渠道 ID 去重率、T1/T2 边际守恒迁移矩阵及历史净贡献加预测留存 CLV 汇总。', 'customer_rfm_snapshot_table 与 id_stitching_summary_table 必填列齐全，迁移守恒与 CLV 闭合通过。', '仅作只读客群价值分层与迁移诊断，不自动回写外部 CRM 标签或发放营销权益。', len(snaps) + len(stitch))

def engineer_lifecycle_churn_features(pool_rows: list[dict[str, Any]], exp_rows: list[dict[str, Any]], *, base_currency: str = 'USD') -> dict[str, Any]:
    if not pool_rows or not exp_rows: return indeterminate_missing_input(['churn_screening_pool_table.rows' if not pool_rows else 'winback_experiment_strata_table.rows'], payload_ref={'pool': pool_rows, 'exp': exp_rows})
    if len(pool_rows) != len(exp_rows): return indeterminate_missing_input(['winback_experiment_strata_table.stratum_alignment'], payload_ref={'pool': len(pool_rows), 'exp': len(exp_rows)})
    cur, emap, joined = _cur(base_currency), {_txt(e.get('stratum_code'), '', 64): e for e in exp_rows}, []
    for p in pool_rows:
        if (code := _txt(p.get('stratum_code'), '', 64)) not in emap: return indeterminate_missing_input([f'winback_experiment_strata_table.{code}'], payload_ref=p)
        joined.append({'pool': p, 'exp': emap[code], 'code': code, 'stage': _txt(p.get('lifecycle_stage'), 'UNKNOWN', 64)})
    return {**_op_meta({'pool': pool_rows, 'exp': exp_rows, 'cur': cur}), 'base_currency': cur, 'strata': joined}

def score_churn_risk_and_scrub_contactable(features: dict[str, Any], *, base_currency: str = 'USD') -> dict[str, Any]:
    if not (strata := features.get('strata') if isinstance(features, dict) else None): return indeterminate_missing_input(['churn_screening_pool_table.rows'], payload_ref=features)
    cur, scrubbed, pool_t, supp_t, tm_t, cm_t = _cur(base_currency or features.get('base_currency')), [], 0, 0, 0, 0
    for it in strata:
        p, e = it['pool'], it['exp']; pm, supp = _i(p.get('total_pool_members')), sum(_i(p.get(k)) for k in _SUPP_COLS)
        ta, ca, tm, cm = _i(p.get('treatment_assigned_members')), _i(p.get('control_assigned_members')), _i(e.get('treatment_members')), _i(e.get('control_members'))
        if (cont := pm - supp) < 0 or cont != ta + ca or tm <= 0 or cm <= 0 or tm != ta or cm != ca: return indeterminate_missing_input(['churn_screening_pool_table.sample_conservation'], payload_ref=it)
        pool_t, supp_t, tm_t, cm_t = pool_t + pm, supp_t + supp, tm_t + tm, cm_t + cm; scrubbed.append({**it, 'pm': pm, 'supp': supp, 'cont': cont, 'tm': tm, 'cm': cm})
    cont_t = pool_t - supp_t
    return {**_op_meta({'feat': features.get('input_hash'), 'cur': cur}), 'base_currency': cur, 'strata': scrubbed, 'pool_t': pool_t, 'supp_t': supp_t, 'cont_t': cont_t, 'tm_t': tm_t, 'cm_t': cm_t, 'sample_conservation_delta': _q2(Decimal(cont_t - (tm_t + cm_t)))}

def evaluate_stratified_winback_incrementality(scrubbed: dict[str, Any], *, base_currency: str = 'USD') -> dict[str, Any]:
    if not (strata := scrubbed.get('strata') if isinstance(scrubbed, dict) else None): return indeterminate_missing_input(['churn_screening_pool_table.rows'], payload_ref=scrubbed)
    cur, rows, tgp_t, sc_t, inc_t, cost_t = _cur(base_currency or scrubbed.get('base_currency')), [], _D0, _D0, _D0, _D0
    for it in strata:
        e, tm, cm = it['exp'], it['tm'], it['cm']
        tc, cc = max(0, _i(e.get('treatment_converters'))), max(0, _i(e.get('control_converters')))
        tgp, cgp, out_c, cpn_c = _qd(e, 'treatment_gross_profit_base'), _qd(e, 'control_gross_profit_base'), _qd(e, 'outreach_touch_cost_base'), _qd(e, 'coupon_subsidy_cost_base')
        sc_gp = _q2(cgp * Decimal(tm) / Decimal(cm)); inc_gp, cost = _q2(tgp - sc_gp), _q2(out_c + cpn_c); net_p = _q2(inc_gp - cost)
        roi = quantize_rate(net_p / cost) if cost > 0 else _q2(_D0); tag = '负增量止损' if net_p < 0 else ('高净增量' if roi >= Decimal('0.50') else '边际微利')
        tgp_t, sc_t, inc_t, cost_t = _q2(tgp_t + tgp), _q2(sc_t + sc_gp), _q2(inc_t + inc_gp), _q2(cost_t + cost)
        rows.append({'stratum_code': it['code'], 'lifecycle_stage': it['stage'], 'total_pool_members': it['pm'], 'suppressed_total_members': it['supp'], 'contactable_members': it['cont'], 'treatment_members': tm, 'control_members': cm, 'treatment_converters': tc, 'control_converters': cc, 'treatment_cvr': _f4(Decimal(tc) / Decimal(tm)), 'control_cvr': _f4(Decimal(cc) / Decimal(cm)), 'treatment_gross_profit_base': _f2(tgp), 'scaled_control_baseline_gp_base': _f2(sc_gp), 'incremental_gross_profit_base': _f2(inc_gp), 'outreach_touch_cost_base': _f2(out_c), 'coupon_subsidy_cost_base': _f2(cpn_c), 'total_winback_cost_base': _f2(cost), 'net_incremental_profit_base': _f2(net_p), 'stratum_winback_roi': _f2(roi), 'uplift_tag_zh': tag})
    if cost_t <= 0: return indeterminate_missing_input(['winback_experiment_strata_table.total_winback_cost_base'], payload_ref=scrubbed)
    net_t = _q2(inc_t - cost_t)
    return {**_op_meta({'scrub': scrubbed.get('input_hash'), 'cur': cur}), 'base_currency': cur, 'strata_lift_rows': rows, 'tgp_t': tgp_t, 'sc_t': sc_t, 'inc_t': inc_t, 'cost_t': cost_t, 'net_t': net_t, 'roi': quantize_rate(net_t / cost_t), 'breakeven_roas': quantize_rate(cost_t / inc_t) if inc_t > 0 else _q2(_D0), 'winback_roi_closure_delta': _q2((inc_t - cost_t) - net_t), **{k: scrubbed[k] for k in ('pool_t', 'supp_t', 'cont_t', 'tm_t', 'cm_t', 'sample_conservation_delta')}}

def audit_experiment_data_closure(evaluated: dict[str, Any], *, base_currency: str = 'USD') -> dict[str, Any]:
    if _abstain(evaluated) or not evaluated.get('strata_lift_rows'): return evaluated if _abstain(evaluated) else indeterminate_missing_input(['winback_experiment_strata_table.rows'], payload_ref=evaluated)
    cur, net_t, roi, rows = _cur(base_currency or evaluated.get('base_currency')), evaluated['net_t'], evaluated['roi'], evaluated['strata_lift_rows']
    wf = [{'step_label_zh': '实验组观察窗总毛利', 'amount_base': _f2(evaluated['tgp_t']), 'step_kind': 'inflow'}, {'step_label_zh': '扣减：等比例缩放对照组自然复购基线', 'amount_base': _f2(-evaluated['sc_t']), 'step_kind': 'deduction'}, {'step_label_zh': '扣减：历史触达与优惠券补贴总成本', 'amount_base': _f2(-evaluated['cost_t']), 'step_kind': 'deduction'}, {'step_label_zh': '净增量利润', 'amount_base': _f2(net_t), 'step_kind': 'subtotal'}]
    pairs = [_pair('实验组总毛利 vs 缩放对照组基线毛利', evaluated['tgp_t'], evaluated['sc_t'], evaluated['inc_t']), _pair('增量毛利总额 vs 历史召回总成本', evaluated['inc_t'], evaluated['cost_t'], net_t), _pair('合规筛洗后可评估样本 vs 实验与对照分配总和', Decimal(evaluated['cont_t']), Decimal(evaluated['tm_t'] + evaluated['cm_t']), evaluated['sample_conservation_delta'])]
    v, t, g = (('NEGATIVE_ROI_STOP', 'warning', 'MAJOR') if net_t < 0 else (('MARGINAL_ROI_REVIEW', 'warning', 'MODERATE') if (roi < Decimal('0.50') or any(_dec(r['net_incremental_profit_base']) < 0 for r in rows)) else ('WINBACK_LIFT_POSITIVE', 'positive', 'NONE')))
    return {**_op_meta({'eval': evaluated.get('input_hash'), 'cur': cur}), 'verdict': v, 'status_tone': t, 'severity_grade': g, 'waterfall_steps': wf, 'conservation_diff_pairs': pairs}

def run_customer_churn_winback_lift(clean_inputs: dict[str, Any]) -> dict[str, Any]:
    if (ab := _check_tbl(clean_inputs, (('churn_screening_pool_table', _POOL_REQ), ('winback_experiment_strata_table', _EXP_REQ)))): return ab
    cur, pool, exp = _cur(clean_inputs.get('base_currency')), _rows(clean_inputs, 'churn_screening_pool_table'), _rows(clean_inputs, 'winback_experiment_strata_table')
    if _abstain(sc := score_churn_risk_and_scrub_contactable(engineer_lifecycle_churn_features(pool, exp, base_currency=cur), base_currency=cur)): return sc
    if _abstain(au := audit_experiment_data_closure(ev := evaluate_stratified_winback_incrementality(sc, base_currency=cur), base_currency=cur)): return au
    v, rows, neg = au['verdict'], ev['strata_lift_rows'], [r for r in ev['strata_lift_rows'] if _dec(r['net_incremental_profit_base']) < 0]
    hl = (f"随机对照缩放基线核算完成：{len(rows)} 个分层全部录得正向净增量利润 {_f2(ev['net_t'])} {cur}，净 ROI {_f2(ev['roi'])} 倍。" if v == 'WINBACK_LIFT_POSITIVE' else (f"整体净增量利润 {_f2(ev['net_t'])} {cur}（ROI {_f2(ev['roi'])} 倍），高折让补贴已蚕食自然复购毛利，建议止损冻结同类方案。" if v == 'NEGATIVE_ROI_STOP' else f"整体净增量微利 {_f2(ev['net_t'])} {cur}（ROI {_f2(ev['roi'])} 倍），检出 {len(neg)} 个负增量分层，需复核补贴效率。"))
    acts = ([_act('P0', '建议冻结同类高折让补贴历史模板，避免自然复购蚕食毛利。', '商业财务评审负责人', ev['net_t']), _act('P1', '核查旺季自然复购基线抬升因素并分离真实增量毛利。', '因果推断分析师', ev['inc_t'])] if v == 'NEGATIVE_ROI_STOP' else [_act('P0' if _dec(r['net_incremental_profit_base']) < 0 else 'P1', f"复核分层 {r['stratum_code']}（{r['uplift_tag_zh']}）净增量利润 {r['net_incremental_profit_base']} {cur} 与券补贴成本 {r['coupon_subsidy_cost_base']} {cur}。", 'CRM 数据分析师', _dec(r['net_incremental_profit_base'])) for r in (neg or rows[:2])])[:12]
    kpis = {'base_currency': cur, 'total_pool_members': ev['pool_t'], 'total_suppressed_members': ev['supp_t'], 'total_contactable_members': ev['cont_t'], 'total_treatment_members': ev['tm_t'], 'total_control_members': ev['cm_t'], 'treatment_gross_profit_total_base': _f2(ev['tgp_t']), 'scaled_control_baseline_total_base': _f2(ev['sc_t']), 'incremental_gross_profit_total_base': _f2(ev['inc_t']), 'total_campaign_cost_base': _f2(ev['cost_t']), 'net_winback_profit_total_base': _f2(ev['net_t']), 'incremental_winback_roi': _f2(ev['roi']), 'breakeven_roas': _f2(ev['breakeven_roas']), 'sample_conservation_delta': _f2(ev['sample_conservation_delta']), 'winback_roi_closure_delta': _f2(ev['winback_roi_closure_delta'])}
    return _res(v, au['status_tone'], au['severity_grade'], hl, {'kpis': kpis, 'waterfall_steps': au['waterfall_steps'], 'conservation_diff_pairs': au['conservation_diff_pairs'], 'strata_lift_rows': rows, 'action_items': acts}, f"初始流失池 {ev['pool_t']} 人、合规剔除 {ev['supp_t']} 人、实验 {ev['tm_t']} 人 vs 对照 {ev['cm_t']} 人（{len(rows)} 个分层）", '按分层筛洗四类免打扰样本并执行不等样本量对照组毛利等比例缩放，扣减触达与券补贴得出净增量利润与 ROI。', 'churn_screening_pool_table 与 winback_experiment_strata_table 必填列齐全，人数守恒与 ROI 闭合通过。', '本次评估为只读因果归因诊断，不向外部 CRM 写入任何触达、券发或停用指令。', len(pool) + len(exp))

def verify_reverse_waybill_and_rma_crossmatch(qc_rows: list[dict[str, Any]], cost_rows: list[dict[str, Any]], *, base_currency: str = 'USD') -> dict[str, Any]:
    if not qc_rows or not cost_rows: return indeterminate_missing_input(['rma_qc_reconciliation_table.rows' if not qc_rows else 'reverse_cost_ledger_table.rows'], payload_ref={'qc': qc_rows, 'cost': cost_rows})
    cmap = {_txt(c.get('rma_id'), '', 64): c for c in cost_rows}
    if any(_txt(q.get('rma_id'), '', 64) not in cmap or _i(q.get('unauthorized_units')) < 0 for q in qc_rows): return indeterminate_missing_input(['reverse_cost_ledger_table.rma_crossmatch'], payload_ref={'qc': len(qc_rows), 'cost': len(cost_rows)})
    return {**_op_meta({'qc': qc_rows, 'cost': cost_rows, 'cur': (cur := _cur(base_currency))}), 'base_currency': cur, 'qc_rows': qc_rows, 'cost_rows': cost_rows}

def reconcile_rma_vs_qc_four_dimensions(matched: dict[str, Any], *, base_currency: str = 'USD') -> dict[str, Any]:
    if not (qc_rows := matched.get('qc_rows') if isinstance(matched, dict) else None): return indeterminate_missing_input(['rma_qc_reconciliation_table.rows'], payload_ref=matched)
    cur, out, auth_t, rec_t, unauth_t, disc_n = _cur(base_currency or matched.get('base_currency')), [], 0, 0, 0, 0
    for q in qc_rows:
        auth, rec, unauth, miss_acc = _i(q.get('authorized_units')), _i(q.get('qc_received_units')), _i(q.get('unauthorized_units')), _qd(q, 'missing_accessory_deduction_base')
        exp_g, act_g, delta = _txt(q.get('expected_grade'), 'GRADE-A', 24), _txt(q.get('actual_qc_grade'), 'GRADE-A', 24), rec - auth
        has_4d = delta != 0 or unauth > 0 or exp_g != act_g or miss_acc > 0; auth_t, rec_t, unauth_t, disc_n = auth_t + auth, rec_t + rec, unauth_t + unauth, disc_n + (1 if has_4d else 0)
        out.append({'rma_id': _txt(q.get('rma_id'), 'RMA', 48), 'sku_code': _txt(q.get('sku_code'), 'SKU', 48), 'channel': _txt(q.get('channel'), 'Unknown', 48), 'return_reason': _txt(q.get('return_reason'), 'OTHER', 48), 'authorized_units': auth, 'qc_received_units': rec, 'net_qty_delta_units': delta, 'unauthorized_units': unauth, 'expected_grade': exp_g, 'actual_qc_grade': act_g, 'missing_accessory_deduction_base': _f2(miss_acc), 'disposition_route': _txt(q.get('disposition_route'), 'RESTOCK_REVIEW_ONLY', 40), 'has_4d_discrepancy': has_4d, 'review_tag_zh': '未授权预警' if unauth > 0 else ('四维有差异' if has_4d else '一致通过')})
    return {**_op_meta({'match': matched.get('input_hash'), 'cur': cur}), 'base_currency': cur, 'cost_rows': matched['cost_rows'], 'rma_variance_rows': out, 'total_authorized_units': auth_t, 'total_qc_received_units': rec_t, 'total_unauthorized_units': unauth_t, 'discrepancy_rma_count': disc_n}

def match_return_disposition_rules(reconciled: dict[str, Any], *, base_currency: str = 'USD') -> dict[str, Any]:
    if not (vrows := reconciled.get('rma_variance_rows') if isinstance(reconciled, dict) else None): return indeterminate_missing_input(['rma_qc_reconciliation_table.rows'], payload_ref=reconciled)
    return {**_op_meta({'rec': reconciled.get('input_hash'), 'cur': _cur(base_currency)}), **reconciled, 'route_advice_map': {r['rma_id']: _ROUTE_ADVICE.get(r['disposition_route'], '建议人工复核处置路径') for r in vrows}}

def attribute_reverse_fulfillment_costs(routed: dict[str, Any], *, base_currency: str = 'USD') -> dict[str, Any]:
    if not (crows := routed.get('cost_rows') if isinstance(routed, dict) else None): return indeterminate_missing_input(['reverse_cost_ledger_table.rows'], payload_ref=routed)
    cur, amap, out, gross_t, salv_t, frt_t, hdl_t, ref_t, depr_t = _cur(base_currency or routed.get('base_currency')), routed.get('route_advice_map') or {}, [], _D0, _D0, _D0, _D0, _D0, _D0
    for c in crows:
        rid, gross, salv = _txt(c.get('rma_id'), 'RMA', 48), _qd(c, 'gross_return_value_base'), _qd(c, 'salvage_gross_recovery_base')
        frt, hdl, ref, depr = _qd(c, 'reverse_freight_cost_base'), _qd(c, 'qc_handling_cost_base'), _qd(c, 'refurbishment_cost_base'), _qd(c, 'grade_depreciation_loss_base')
        d_ex, net_s = _q2(frt + hdl + ref), _q2(salv - (frt + hdl + ref))
        gross_t, salv_t, frt_t, hdl_t, ref_t, depr_t = _q2(gross_t + gross), _q2(salv_t + salv), _q2(frt_t + frt), _q2(hdl_t + hdl), _q2(ref_t + ref), _q2(depr_t + depr)
        out.append({'rma_id': rid, 'gross_return_value_base': _f2(gross), 'salvage_gross_recovery_base': _f2(salv), 'reverse_freight_cost_base': _f2(frt), 'qc_handling_cost_base': _f2(hdl), 'refurbishment_cost_base': _f2(ref), 'grade_depreciation_loss_base': _f2(depr), 'direct_reverse_expense_base': _f2(d_ex), 'total_four_component_cost_base': _f2(d_ex + depr), 'net_salvage_realization_base': _f2(net_s), 'unrecovered_net_loss_base': _f2(gross - net_s), 'route_advice_zh': amap.get(rid, '建议人工复核处置路径')})
    dir_t, four_t, net_s_t = _q2(frt_t + hdl_t + ref_t), _q2(frt_t + hdl_t + ref_t + depr_t), _q2(salv_t - (frt_t + hdl_t + ref_t))
    wf = [{'step_label_zh': '毛残值回收总额', 'amount_base': _f2(salv_t), 'step_kind': 'inflow'}, {'step_label_zh': '逆向退货运费', 'amount_base': _f2(-frt_t), 'step_kind': 'deduction'}, {'step_label_zh': '质检清点操作费', 'amount_base': _f2(-hdl_t), 'step_kind': 'deduction'}, {'step_label_zh': '整备翻新费用', 'amount_base': _f2(-ref_t), 'step_kind': 'deduction'}, {'step_label_zh': '净残值变现总额', 'amount_base': _f2(net_s_t), 'step_kind': 'subtotal'}]
    pairs = [_pair('退货原值总额 vs 净残值变现额', gross_t, net_s_t, _q2(gross_t - net_s_t)), _pair('毛残值回收额 vs 直接逆向履约费', salv_t, dir_t, net_s_t), _pair('四项逆向总成本 vs 直接费用加等级折价', four_t, _q2(dir_t + depr_t), _q2(four_t - (dir_t + depr_t)))]
    return {**_op_meta({'routed': routed.get('input_hash'), 'cur': cur}), 'base_currency': cur, 'disposition_cost_rows': out, 'waterfall_steps': wf, 'cost_diff_pairs': pairs, 'gross_return_value_total_base': gross_t, 'salvage_gross_recovery_total_base': salv_t, 'direct_reverse_expense_total_base': dir_t, 'grade_depreciation_total_base': depr_t, 'four_component_cost_total_base': four_t, 'net_salvage_realization_total_base': net_s_t, 'unrecovered_net_loss_total_base': _q2(gross_t - net_s_t), 'salvage_recovery_rate_pct': quantize_rate(net_s_t * _D100 / gross_t) if gross_t > 0 else _q2(_D0), 'rma_cost_closure_delta': _q2((salv_t - dir_t) - net_s_t)}

def run_reverse_rma_disposition_cost(clean_inputs: dict[str, Any]) -> dict[str, Any]:
    if (ab := _check_tbl(clean_inputs, (('rma_qc_reconciliation_table', _RMA_REQ), ('reverse_cost_ledger_table', _COST_REQ)))): return ab
    cur, qc, cost = _cur(clean_inputs.get('base_currency')), _rows(clean_inputs, 'rma_qc_reconciliation_table'), _rows(clean_inputs, 'reverse_cost_ledger_table')
    if _abstain(matched := verify_reverse_waybill_and_rma_crossmatch(qc, cost, base_currency=cur)): return matched
    routed = match_return_disposition_rules(reconcile_rma_vs_qc_four_dimensions(matched, base_currency=cur), base_currency=cur)
    attr, unauth_t, disc_n, vrows = attribute_reverse_fulfillment_costs(routed, base_currency=cur), routed['total_unauthorized_units'], routed['discrepancy_rma_count'], routed['rma_variance_rows']
    v, t, g = (('UNAUTHORIZED_ALERT', 'warning', 'MAJOR') if unauth_t > 0 else (('DISCREPANCY_DETECTED', 'warning', 'MODERATE') if disc_n > 0 else ('RMA_CLEAN_RECONCILED', 'positive', 'NONE')))
    hl = (f"检出 {unauth_t} 件未授权收货退件及 {disc_n} 张差异 RMA 单，四项逆向总成本 {_f2(attr['four_component_cost_total_base'])} {cur}，请隔离核查。" if v == 'UNAUTHORIZED_ALERT' else (f"共核验 {len(vrows)} 张 RMA 单，检出 {disc_n} 张四维差异（少收/降级/缺件），净残值变现率 {_f2(attr['salvage_recovery_rate_pct'])}%。" if v == 'DISCREPANCY_DETECTED' else f"全部 {len(vrows)} 张 RMA 单四维零差异闭合，净残值变现 {_f2(attr['net_salvage_realization_total_base'])} {cur}（回收率 {_f2(attr['salvage_recovery_rate_pct'])}%）。"))
    acts = ([_act('P0', f"隔离 {unauth_t} 件未授权收货退件并人工核实逆向面单与售后授权单据。", '退货仓库主管', attr['unrecovered_net_loss_total_base']), _act('P1', '排查超授权与已取消退件的重复寄回模式，降低逆向运费流失。', '售后风控专员', attr['direct_reverse_expense_total_base'])] if v == 'UNAUTHORIZED_ALERT' else [_act('P1', f"核查 {r['rma_id']}（{r['review_tag_zh']}），净数量差 {r['net_qty_delta_units']} 件、缺件扣款 {r['missing_accessory_deduction_base']} {cur}。", '退货质检主管', _dec(r['missing_accessory_deduction_base']) or attr['four_component_cost_total_base']) for r in vrows if r['has_4d_discrepancy']][:6] or [_act('P2', f"按原品级及整备规则归档 {len(vrows)} 张零差异 RMA 核算底稿。", '逆向履约专员', attr['net_salvage_realization_total_base'])])[:12]
    kpis = {'base_currency': cur, 'total_authorized_units': routed['total_authorized_units'], 'total_qc_received_units': routed['total_qc_received_units'], 'total_unauthorized_units': unauth_t, 'discrepancy_rma_count': disc_n, 'gross_return_value_total_base': _f2(attr['gross_return_value_total_base']), 'salvage_gross_recovery_total_base': _f2(attr['salvage_gross_recovery_total_base']), 'direct_reverse_expense_total_base': _f2(attr['direct_reverse_expense_total_base']), 'grade_depreciation_total_base': _f2(attr['grade_depreciation_total_base']), 'four_component_cost_total_base': _f2(attr['four_component_cost_total_base']), 'net_salvage_realization_total_base': _f2(attr['net_salvage_realization_total_base']), 'unrecovered_net_loss_total_base': _f2(attr['unrecovered_net_loss_total_base']), 'salvage_recovery_rate_pct': _f2(attr['salvage_recovery_rate_pct']), 'rma_cost_closure_delta': _f2(attr['rma_cost_closure_delta'])}
    return _res(v, t, g, hl, {'kpis': kpis, 'waterfall_steps': attr['waterfall_steps'], 'cost_diff_pairs': attr['cost_diff_pairs'], 'rma_variance_rows': vrows, 'disposition_cost_rows': attr['disposition_cost_rows'], 'action_items': acts}, f"RMA 质检单 {len(qc)} 张、成本台账 {len(cost)} 行、授权 {routed['total_authorized_units']} 件 / 实收 {routed['total_qc_received_units']} 件", '执行 RMA 与质检数量、未授权件、等级及缺件四维核验，并归集运费、质检、整备与等级折价四项逆向成本。', 'rma_qc_reconciliation_table 与 reverse_cost_ledger_table 必填列齐全，净残值瀑布闭合通过。', '仅作只读逆向退货核验与控损建议，不自动发起承运商索赔、退款扣减或库存入库。', len(qc) + len(cost))

def allocate_multichannel_ad_budget(ch_rows: list[dict[str, Any]], *, total_pool: Any, reserve: Any, base_currency: str = 'USD') -> dict[str, Any]:
    if not ch_rows or total_pool in (None, '') or reserve in (None, ''): return indeterminate_missing_input(['channel_budget_pool_table.rows' if not ch_rows else 'total_budget_pool_base'], payload_ref=ch_rows)
    cur, pool, res, act_t, items = _cur(base_currency), _q2(_dec(total_pool)), _q2(_dec(reserve)), _D0, []
    for r in ch_rows:
        al, cap = _qd(r, 'allocated_active_budget_base'), _qd(r, 'channel_cap_base')
        if al < 0 or al > cap: return indeterminate_missing_input(['channel_budget_pool_table.channel_cap_base'], payload_ref=r)
        act_t = _q2(act_t + al); items.append({'row': r, 'alloc': al, 'cap': cap, 'prior': _qd(r, 'prior_budget_base')})
    if _q2(act_t + res) != pool: return indeterminate_missing_input(['total_budget_pool_base'], payload_ref={'active': str(act_t), 'reserve': str(res), 'pool': str(pool)})
    return {**_op_meta({'ch': ch_rows, 'pool': str(pool), 'res': str(res), 'cur': cur}), 'base_currency': cur, 'items': items, 'pool': pool, 'reserve': res, 'active_total': act_t, 'budget_pool_closure_delta': _q2((act_t + res) - pool)}

def backsolve_three_stage_cpa_and_kpi_funnel(allocated: dict[str, Any], *, base_currency: str = 'USD') -> dict[str, Any]:
    if not (items := allocated.get('items') if isinstance(allocated, dict) else None): return indeterminate_missing_input(['channel_budget_pool_table.rows'], payload_ref=allocated)
    cur, rows = _cur(base_currency or allocated.get('base_currency')), []
    for it in items:
        r, t_cpa, mult = it['row'], _qd(it['row'], 'target_cpa_base'), _qd(it['row'], 'cpa_tolerance_multiplier')
        if (eff := _q2(t_cpa * mult)) <= 0: return indeterminate_missing_input(['channel_budget_pool_table.effective_stage_cpa_base'], payload_ref=r)
        cov = _qd(r, 'inventory_cover_days')
        rows.append({'channel': _txt(r.get('channel'), 'Unknown', 64), 'market_code': _txt(r.get('market_code'), 'US', 16), 'stage_phase': _txt(r.get('stage_phase'), 'PEAK', 24), 'prior_budget_base': _f2(it['prior']), 'allocated_active_budget_base': _f2(it['alloc']), 'channel_cap_base': _f2(it['cap']), 'target_cpa_base': _f2(t_cpa), 'cpa_tolerance_multiplier': _f2(mult), 'effective_stage_cpa_base': _f2(eff), 'projected_paid_orders': max(0, int((it['alloc'] / eff).to_integral_value(rounding=ROUND_FLOOR))), 'inventory_cover_days': _f2(cov), 'guardrail_tag_zh': '低库存预警' if cov < Decimal('21.00') else '护栏通过'})
    return {**_op_meta({'alloc': allocated.get('input_hash'), 'cur': cur}), **allocated, 'channel_allocation_rows': rows}

def evaluate_geo_holdout_did_iroas(geo_rows: list[dict[str, Any]], *, base_currency: str = 'USD') -> dict[str, Any]:
    if not geo_rows: return indeterminate_missing_input(['geo_holdout_pairs_table.rows'], payload_ref=geo_rows)
    valid, excl = [p for p in geo_rows if not _b(p.get('is_contaminated_excluded'))], sum(1 for p in geo_rows if _b(p.get('is_contaminated_excluded')))
    if not valid: return indeterminate_missing_input(['geo_holdout_pairs_table.valid_pairs'], payload_ref=geo_rows)
    cur, out, wf_ded, plat_t, did_t, sp_t = _cur(base_currency), [], [], _D0, _D0, _D0
    for p in valid:
        if (sp := _qd(p, 'incremental_ad_spend_base')) <= 0: return indeterminate_missing_input(['geo_holdout_pairs_table.incremental_ad_spend_base'], payload_ref=p)
        td, cd = _q2(_qd(p, 'treat_post_rev_base') - _qd(p, 'treat_pre_rev_base')), _q2(_qd(p, 'ctrl_post_rev_base') - _qd(p, 'ctrl_pre_rev_base')); did, plat = _q2(td - cd), _qd(p, 'platform_attributed_rev_base')
        iroas, gap = quantize_rate(did / sp), _q2(plat - did); gr = (gap / plat) if plat > 0 else _D0
        tag = '归因虚高' if (gr >= Decimal('0.20') or iroas < Decimal('2.50')) else ('增量待观察' if (gr >= Decimal('0.18') or iroas < Decimal('2.80')) else '增量有效')
        pid = _txt(p.get('pair_id'), 'GEO-PAIR', 48); plat_t, did_t, sp_t = _q2(plat_t + plat), _q2(did_t + did), _q2(sp_t + sp)
        wf_ded.append({'step_label_zh': f'{pid} 归因虚高扣减', 'amount_base': _f2(-gap), 'step_kind': 'deduction'})
        out.append({'pair_id': pid, 'market_code': _txt(p.get('market_code'), 'US', 16), 'channel': _txt(p.get('channel'), 'Unknown', 64), 'treat_delta_rev_base': _f2(td), 'ctrl_delta_rev_base': _f2(cd), 'did_incremental_rev_base': _f2(did), 'incremental_ad_spend_base': _f2(sp), 'pair_iroas': _f2(iroas), 'platform_attributed_rev_base': _f2(plat), 'attribution_inflation_gap_base': _f2(gap), 'lift_tag_zh': tag})
    gap_t, wf = _q2(plat_t - did_t), [{'step_label_zh': '平台归因收入总额', 'amount_base': _f2(plat_t), 'step_kind': 'inflow'}, *wf_ded, {'step_label_zh': 'DiD 真实增量收入总额', 'amount_base': _f2(did_t), 'step_kind': 'subtotal'}]
    return {**_op_meta({'geo': geo_rows, 'cur': cur}), 'base_currency': cur, 'geo_lift_pair_rows': out, 'waterfall_steps': wf, 'valid_geo_pair_count': len(out), 'excluded_contaminated_pair_count': excl, 'platform_attributed_rev_total_base': plat_t, 'did_incremental_rev_total_base': did_t, 'attribution_gap_total_base': gap_t, 'geo_test_spend_total_base': sp_t, 'blended_geo_iroas': quantize_rate(did_t / sp_t), 'geo_iroas_closure_delta': _q2((plat_t - gap_t) - did_t)}

def audit_ad_compliance_and_inventory_guardrails(funnel: dict[str, Any], geo_eval: dict[str, Any], *, base_currency: str = 'USD') -> dict[str, Any]:
    if _abstain(funnel) or _abstain(geo_eval): return funnel if _abstain(funnel) else geo_eval
    cur, excl, low_inv = _cur(base_currency or funnel.get('base_currency')), geo_eval['excluded_contaminated_pair_count'], [r for r in funnel['channel_allocation_rows'] if r['guardrail_tag_zh'] != '护栏通过']
    gap_r = (geo_eval['attribution_gap_total_base'] / geo_eval['platform_attributed_rev_total_base']) if geo_eval['platform_attributed_rev_total_base'] > 0 else _D0
    v, t, g = (('CONTAMINATED_PAIR_EXCLUDED', 'warning', 'MINOR') if excl > 0 else (('INFLATION_GAP_WARNING', 'warning', 'MODERATE') if (gap_r >= Decimal('0.20') or low_inv or geo_eval['blended_geo_iroas'] < Decimal('2.50')) else ('GEO_LIFT_VALIDATED', 'positive', 'NONE')))
    pairs = [_pair('预算总池 vs 活跃分配加机动预备', funnel['pool'], _q2(funnel['active_total'] + funnel['reserve']), funnel['budget_pool_closure_delta']), _pair('平台归因收入总额 vs DiD 真实增量收入', geo_eval['platform_attributed_rev_total_base'], geo_eval['did_incremental_rev_total_base'], geo_eval['attribution_gap_total_base']), _pair('活跃分配预算 vs 区域实验花费', funnel['active_total'], geo_eval['geo_test_spend_total_base'], _q2(funnel['active_total'] - geo_eval['geo_test_spend_total_base']))]
    return {**_op_meta({'f': funnel.get('input_hash'), 'g': geo_eval.get('input_hash'), 'cur': cur}), 'verdict': v, 'status_tone': t, 'severity_grade': g, 'budget_geo_diff_pairs': pairs, 'low_inv': low_inv, 'gap_r': gap_r}

def run_multichannel_ad_budget_iroas(clean_inputs: dict[str, Any]) -> dict[str, Any]:
    if (ab := _check_tbl(clean_inputs, (('channel_budget_pool_table', _CH_REQ), ('geo_holdout_pairs_table', _GEO_REQ)))): return ab
    cur, ch, geo = _cur(clean_inputs.get('base_currency')), _rows(clean_inputs, 'channel_budget_pool_table'), _rows(clean_inputs, 'geo_holdout_pairs_table')
    if _abstain(alloc := allocate_multichannel_ad_budget(ch, total_pool=clean_inputs.get('total_budget_pool_base'), reserve=clean_inputs.get('contingency_reserve_budget_base'), base_currency=cur)): return alloc
    fun, gev = backsolve_three_stage_cpa_and_kpi_funnel(alloc, base_currency=cur), evaluate_geo_holdout_did_iroas(geo, base_currency=cur)
    if _abstain(fun) or _abstain(gev): return fun if _abstain(fun) else gev
    au = audit_ad_compliance_and_inventory_guardrails(fun, gev, base_currency=cur)
    v, excl, low_inv = au['verdict'], gev['excluded_contaminated_pair_count'], au['low_inv']
    hl = (f"已剔除 {excl} 组受外部串扰的区域留白配对，仅用 {gev['valid_geo_pair_count']} 组有效配对核算综合 DiD iROAS {_f2(gev['blended_geo_iroas'])} 倍。" if v == 'CONTAMINATED_PAIR_EXCLUDED' else (f"检出平台归因虚高缺口 {_f2(gev['attribution_gap_total_base'])} {cur}（占比 {_f2(au['gap_r'] * _D100)}%）及 {len(low_inv)} 条低库存预警，综合 iROAS {_f2(gev['blended_geo_iroas'])} 倍。" if v == 'INFLATION_GAP_WARNING' else f"预算总池 {_f2(alloc['pool'])} {cur} 守恒分配，{gev['valid_geo_pair_count']} 组区域配对无污染，综合 DiD iROAS {_f2(gev['blended_geo_iroas'])} 倍达标。"))
    acts = ([_act('P1', f"已隔离剔除 {excl} 组污染区域配对，下周期请重选独立对照区域复测增量。", '实验分析主管', gev['attribution_gap_total_base']), _act('P2', '维持有效配对渠道的阶段有效 CPA 与库存护栏。', '增长投放经理', gev['did_incremental_rev_total_base'])] if v == 'CONTAMINATED_PAIR_EXCLUDED' else ([_act('P0', f"复核 {low_inv[0]['channel']} 低库存覆盖天数（{low_inv[0]['inventory_cover_days']} 天），避免广告扩投引发断货。", '供应链计划主管', _dec(low_inv[0]['allocated_active_budget_base']))] if low_inv else []) + [_act('P1', f"对照平台归因与 DiD 虚高缺口 {_f2(gev['attribution_gap_total_base'])} {cur} 校准渠道预算上限。", '营销分析师', gev['attribution_gap_total_base'])])[:12]
    kpis = {'base_currency': cur, 'total_budget_pool_base': _f2(alloc['pool']), 'contingency_reserve_budget_base': _f2(alloc['reserve']), 'active_allocated_budget_total_base': _f2(alloc['active_total']), 'valid_geo_pair_count': gev['valid_geo_pair_count'], 'excluded_contaminated_pair_count': excl, 'platform_attributed_rev_total_base': _f2(gev['platform_attributed_rev_total_base']), 'did_incremental_rev_total_base': _f2(gev['did_incremental_rev_total_base']), 'attribution_gap_total_base': _f2(gev['attribution_gap_total_base']), 'geo_test_spend_total_base': _f2(gev['geo_test_spend_total_base']), 'blended_geo_iroas': _f2(gev['blended_geo_iroas']), 'budget_pool_closure_delta': _f2(alloc['budget_pool_closure_delta']), 'geo_iroas_closure_delta': _f2(gev['geo_iroas_closure_delta'])}
    return _res(v, au['status_tone'], au['severity_grade'], hl, {'kpis': kpis, 'waterfall_steps': gev['waterfall_steps'], 'budget_geo_diff_pairs': au['budget_geo_diff_pairs'], 'channel_allocation_rows': fun['channel_allocation_rows'], 'geo_lift_pair_rows': gev['geo_lift_pair_rows'], 'action_items': acts}, f"渠道预算分配 {len(ch)} 行、区域留白配对 {len(geo)} 组（有效 {gev['valid_geo_pair_count']} / 剔除污染 {excl}）", '执行预算池与机动预备金守恒校验、三阶段有效 CPA 反推，并仅对无污染区域配对执行 DiD 双差分增量与归因虚高核算。', 'channel_budget_pool_table 与 geo_holdout_pairs_table 必填列齐全，预算与增量瀑布闭合通过。', '仅作只读预算分配与增量归因诊断，不向广告平台自动改价、调预算或关停计划。', len(ch) + len(geo))
