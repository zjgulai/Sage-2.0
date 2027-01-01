"""Pure-Decimal deterministic merchandising operators and runners for WF-3 packs (ST-909..912)."""
from __future__ import annotations

from decimal import Decimal, ROUND_HALF_UP
from typing import Any

from backend.store_wf_calculators import ALLOWED_CURRENCIES, _dec, _op_meta, fmt_dec, indeterminate_missing_input, quantize_rate

_D0, _D1, _D2, _Q2 = Decimal('0'), Decimal('1'), Decimal('2'), Decimal('0.01')
_DEF_TIERS = (('TIER-1', '-0.10', '-1.60'), ('TIER-2', '-0.05', '-1.40'), ('TIER-3', '0.00', '0.00'), ('TIER-4', '0.05', '-1.30'), ('TIER-5', '0.10', '-1.50'), ('TIER-6', '0.15', '-1.80'))
_CAT_ZH = {'CAT-CKW': '厨具收纳', 'CAT-ORG': '家居整理', 'CAT-PET': '宠物日用', 'CAT-APP': '小家电', 'CAT-CLN': '清洁器具', 'CAT-LIT': '居家灯具', 'CAT-TEX': '家纺布艺'}
_SIZ_REQ = ('subcat_id', 'subcat_name_zh', 'market_code', 'channel', 'addressable_households', 'tam_penetration_rate', 'annual_units_per_buyer', 'tam_asp_base', 'sam_reach_ratio', 'som_share_cap_ratio', 'supply_cap_gmv_base')
_TGT_REQ = ('subcat_id', 'baseline_gmv_base', 'draft_target_gmv_base', 'balanced_target_gmv_base', 'target_gross_margin_rate', 'return_rate', 'ad_budget_alloc_base', 'inventory_budget_alloc_base', 'is_compliance_frozen')
_SLS_REQ = ('record_id', 'sku_code', 'category_code', 'price_band_code', 'channel', 'lifecycle_stage', 'units_sold', 'gross_sales_base', 'coupon_discount_base', 'return_refund_base', 'net_sales_base', 'gross_profit_base', 'health_score')
_BND_REQ = ('price_band_code', 'band_label_zh', 'prior_net_sales_base', 'current_net_sales_base')
_CST_REQ = ('sku_code', 'channel', 'proposed_list_price_base', 'unit_cogs_base', 'fulfillment_fee_base', 'referral_fee_rate', 'payment_fee_rate', 'return_reserve_rate', 'max_stack_coupon_base', 'target_margin_rate', 'redline_floor_margin_rate')
_QT_REQ = ('quote_id', 'sku_code', 'competitor_alias', 'channel', 'normalized_unit_price_base', 'is_authorized_seller', 'is_outlier_excluded')
_SPC_REQ = ('sku_code', 'target_market', 'field_code', 'metric_source_value', 'source_unit', 'conversion_factor', 'target_unit', 'historical_exported_value')
_TAX_REQ = ('sku_code', 'target_market', 'channel', 'hs_code', 'declared_value_base', 'freight_alloc_base', 'de_minimis_threshold_base', 'duty_rate', 'vat_rate', 'channel_commission_rate', 'payment_fixed_fee_base')

_q2 = lambda v: _D0.quantize(_Q2) if (out := v.quantize(_Q2, rounding=ROUND_HALF_UP)) == 0 else out
_f2 = lambda v: fmt_dec(_q2(v))
_qd = lambda r, k, d='0': _q2(_dec(r.get(k), d))
_i = lambda v, d=0: int(_dec(v, str(d)).quantize(_D1, rounding=ROUND_HALF_UP))
_b = lambda v: v if isinstance(v, bool) else str(v or '').strip().lower() in ('true', '1', 'yes')
_txt = lambda v, d, n=64: (str(v or d).strip() or d)[:n]
_cur = lambda v: c if (c := str(v or 'USD').upper()) in ALLOWED_CURRENCIES else 'USD'
_rows = lambda d, k: [r for r in (d.get(k).get('rows') if isinstance(d.get(k), dict) else d.get(k) or ()) if isinstance(r, dict)]
_sumd = lambda seq: _q2(sum(seq, _D0))
_pair = lambda lbl, l, r, d: {'pair_label_zh': lbl, 'left_amount': _f2(l), 'right_amount': _f2(r), 'delta_amount': _f2(d)}
_act = lambda p, role, imp, sm: {'priority': p, 'owner_role_zh': role[:60], 'expected_impact_base': _f2(imp), 'summary_zh': sm[:240]}
_res = lambda v, t, g, h, d, s, m, c, a, n: {'verdict': v, 'status_tone': t, 'severity_grade': g, 'headline_zh': h[:240], 'deterministic_outputs': d, 'sample_size_summary': s[:240], 'methodology_zh': m[:500], 'data_completeness_zh': c[:300], 'abstention_boundaries_zh': a[:400], 'sample_count': n}

def _check(specs: tuple[tuple[str, list[dict[str, Any]], tuple[str, ...]], ...], ref: Any) -> dict[str, Any] | None:
    missing = [m for slot, rows, req in specs for m in ((f'{slot}.rows',) if not rows else tuple(f'{slot}.{c}' for c in req if c not in rows[0]))]
    return indeterminate_missing_input(list(dict.fromkeys(missing)), payload_ref=ref) if missing else None

def compute_bottom_up_tam_sam_som(sizing_rows: list[dict[str, Any]], *, base_currency: str = 'USD') -> dict[str, Any]:
    if (ab := _check((('market_sizing_table', sizing_rows, _SIZ_REQ),), sizing_rows)): return ab
    cur, out, cap_n = _cur(base_currency), [], 0
    for r in sizing_rows:
        tam = _q2(_dec(r.get('addressable_households')) * _dec(r.get('tam_penetration_rate')) * _dec(r.get('annual_units_per_buyer')) * _dec(r.get('tam_asp_base')))
        sam = _q2(tam * _dec(r.get('sam_reach_ratio'))); unc, cap = _q2(sam * _dec(r.get('som_share_cap_ratio'))), _qd(r, 'supply_cap_gmv_base')
        if tam < 0 or sam > tam or unc < 0 or cap < 0: return indeterminate_missing_input(['market_sizing_table.bounds'], payload_ref=sizing_rows)
        som, bind = min(unc, cap), ('产能封顶' if cap < unc else '份额封顶'); cap_n += 1 if bind == '产能封顶' else 0; mkt = _txt(r.get('market_code'), 'US', 2).upper()
        out.append({'subcat_id': _txt(r.get('subcat_id'), 'SUB', 48), 'subcat_name_zh': _txt(r.get('subcat_name_zh'), '未命名子品类', 80), 'market_code': mkt if len(mkt) == 2 and mkt.isalpha() else 'US', 'channel': _txt(r.get('channel'), 'Unknown'), 'tam_gmv_base': _f2(tam), 'sam_gmv_base': _f2(sam), 'uncapped_som_gmv_base': _f2(unc), 'supply_cap_gmv_base': _f2(cap), 'constrained_som_gmv_base': _f2(som), 'binding_constraint_zh': bind, 'category_role_zh': '待分配'})
    t_tam, t_sam, t_som = (_sumd(_dec(x[k]) for x in out) for k in ('tam_gmv_base', 'sam_gmv_base', 'constrained_som_gmv_base'))
    return {**_op_meta({'sizing': sizing_rows, 'cur': cur}), 'base_currency': cur, 'sizing_funnel_rows': out, 'total_tam_gmv_base': t_tam, 'total_sam_gmv_base': t_sam, 'total_som_gmv_base': t_som, 'cap_bound_count': cap_n, 'funnel_monotonicity_closure_delta': _q2(_D0) if t_tam >= t_sam >= t_som >= _D0 else _q2(t_som - t_sam)}

def assign_category_roles_decision_tree(sizing: dict[str, Any], target_rows: list[dict[str, Any]], *, base_currency: str = 'USD') -> dict[str, Any]:
    srows = sizing.get('sizing_funnel_rows') if isinstance(sizing, dict) else None
    if (ab := _check((('market_sizing_table', srows or [], ()), ('category_target_table', target_rows, _TGT_REQ)), {'s': sizing, 't': target_rows})): return ab
    tmap, cur = {_txt(r.get('subcat_id'), 'SUB', 48): r for r in target_rows}, _cur(base_currency)
    max_dr = max((_qd(r, 'draft_target_gmv_base') for r in target_rows if not _b(r.get('is_compliance_frozen'))), default=_D0)
    out = [{**sr, 'category_role_zh': '合规观察' if frz else ('核心规模' if dr == max_dr and max_dr > 0 else ('高毛利扩盘' if gm >= Decimal('0.40') and bal > dr else ('利润增长' if gm >= Decimal('0.36') else '引流获客')))} for sr in srows for tr in (tmap.get(sr['subcat_id'], {}),) for frz, dr, bal, gm in ((_b(tr.get('is_compliance_frozen')), _qd(tr, 'draft_target_gmv_base'), _qd(tr, 'balanced_target_gmv_base'), _dec(tr.get('target_gross_margin_rate'))),)]
    return {**_op_meta({'s': sizing.get('input_hash'), 't': target_rows, 'cur': cur}), 'base_currency': cur, 'sizing_funnel_rows': out}

def balance_group_gmv_margin_targets(target_rows: list[dict[str, Any]], sizing_rows: list[dict[str, Any]] | None = None, *, base_currency: str = 'USD') -> dict[str, Any]:
    if (ab := _check((('category_target_table', target_rows, _TGT_REQ),), target_rows)): return ab
    cur, caps = _cur(base_currency), {_txt(r.get('subcat_id'), 'SUB', 48): _dec(r.get('constrained_som_gmv_base')) for r in (sizing_rows or ())}
    items = [{'id': _txt(r.get('subcat_id'), 'SUB', 48), 'base': _qd(r, 'baseline_gmv_base'), 'draft': _qd(r, 'draft_target_gmv_base'), 'bal': _qd(r, 'balanced_target_gmv_base'), 'gm': _dec(r.get('target_gross_margin_rate')), 'ret': _dec(r.get('return_rate')), 'ad': _qd(r, 'ad_budget_alloc_base'), 'inv': _qd(r, 'inventory_budget_alloc_base'), 'frz': _b(r.get('is_compliance_frozen'))} for r in target_rows]
    dr_t = _sumd(x['draft'] for x in items)
    if not (all(x['bal'] >= 0 and (not x['frz'] or x['bal'] == x['draft']) for x in items) and _sumd(x['bal'] for x in items) == dr_t):
        free = [x for x in items if not x['frz']]
        for x in items: x['bal'] = x['draft'] if x['frz'] else min(x['draft'], caps.get(x['id'], x['draft']))
        rem = _q2(dr_t - _sumd(x['bal'] for x in items))
        for x in sorted(free, key=lambda y: (-y['gm'], y['id'])):
            if rem == 0: break
            room = max(_D0, _q2(caps[x['id']] - x['bal'])) if (x['id'] in caps and rem > 0) else (rem if rem > 0 else x['bal'])
            dlt = _q2(min(rem, room)) if rem > 0 else _q2(max(rem, -room))
            x['bal'], rem = _q2(x['bal'] + dlt), _q2(rem - dlt)
        if rem != 0 and free: plug = max(free, key=lambda y: (y['gm'], y['id'])); plug['bal'] = _q2(plug['bal'] + rem)
    out = [{'subcat_id': x['id'], 'baseline_gmv_base': _f2(x['base']), 'draft_target_gmv_base': _f2(x['draft']), 'balanced_target_gmv_base': _f2(x['bal']), 'target_gross_margin_rate': _f2(x['gm']), 'balanced_gross_profit_base': _f2(_q2(x['bal'] * x['gm'])), 'return_rate': _f2(x['ret']), 'ad_budget_alloc_base': _f2(x['ad']), 'inventory_budget_alloc_base': _f2(x['inv']), 'is_compliance_frozen': x['frz'], 'rebalance_status_zh': '合规冻结' if x['frz'] else ('调减目标' if x['bal'] < x['draft'] else ('调增目标' if x['bal'] > x['draft'] else '维持目标'))} for x in items]
    bal_t, gp_t, ad_t, inv_t = (_sumd(_dec(r[k]) for r in out) for k in ('balanced_target_gmv_base', 'balanced_gross_profit_base', 'ad_budget_alloc_base', 'inventory_budget_alloc_base'))
    return {**_op_meta({'t': target_rows, 'cur': cur}), 'base_currency': cur, 'target_balance_rows': out, 'draft_group_gmv_total_base': dr_t, 'balanced_group_gmv_total_base': bal_t, 'balanced_group_gross_profit_base': gp_t, 'total_ad_pool_allocated_base': ad_t, 'total_inventory_pool_allocated_base': inv_t, 'gmv_rebalance_closure_delta': _q2(bal_t - dr_t)}

def rank_opportunity_with_constraint_penalties(score_rows: list[dict[str, Any]] | None, *, base_currency: str = 'USD') -> dict[str, Any]:
    cur = _cur(base_currency)
    scored = sorted([{'id': _txt(r.get('subcat_id'), 'SUB', 48), 'attr': _qd(r, 'attractiveness_score'), 'fit': _qd(r, 'capability_fit_score'), 'pen': _qd(r, 'constraint_penalty_score'), 'net': _q2(_qd(r, 'attractiveness_score') + _qd(r, 'capability_fit_score') - _qd(r, 'constraint_penalty_score'))} for r in (score_rows or ())], key=lambda x: (-x['net'], x['id']))
    out = [{'subcat_id': x['id'], 'attractiveness_score': _f2(x['attr']), 'capability_fit_score': _f2(x['fit']), 'constraint_penalty_score': _f2(x['pen']), 'net_priority_score': _f2(x['net']), 'priority_rank': idx, 'decision_tag_zh': '立项推进' if x['net'] >= Decimal('140') else ('条件观察' if x['net'] >= Decimal('115') else '暂缓进入')} for idx, x in enumerate(scored, start=1)]
    return {**_op_meta({'scores': score_rows or [], 'cur': cur}), 'base_currency': cur, 'opportunity_rank_rows': out}

def run_category_strategy_tam_planner(clean_inputs: dict[str, Any]) -> dict[str, Any]:
    siz_r, tgt_r, scr_r, cur = _rows(clean_inputs, 'market_sizing_table'), _rows(clean_inputs, 'category_target_table'), _rows(clean_inputs, 'opportunity_score_table'), _cur(clean_inputs.get('base_currency'))
    if (ab := _check((('market_sizing_table', siz_r, _SIZ_REQ), ('category_target_table', tgt_r, _TGT_REQ)), clean_inputs)): return ab
    sz = compute_bottom_up_tam_sam_som(siz_r, base_currency=cur)
    if sz.get('verdict') == 'INDETERMINATE_MISSING_INPUT': return sz
    rl = assign_category_roles_decision_tree(sz, tgt_r, base_currency=cur)
    tb, rk = balance_group_gmv_margin_targets(tgt_r, rl['sizing_funnel_rows'], base_currency=cur), rank_opportunity_with_constraint_penalties(scr_r, base_currency=cur)
    caps = {r['subcat_id']: _dec(r['constrained_som_gmv_base']) for r in rl['sizing_funnel_rows']}
    over = [r for r in tb['target_balance_rows'] if _dec(r['draft_target_gmv_base']) > caps.get(r['subcat_id'], _dec(r['draft_target_gmv_base']))]
    v, tone, sev = (('CAPACITY_CONSTRAINT_ALERT', 'warning', 'MAJOR') if sz['cap_bound_count'] == len(siz_r) else (('REBALANCE_REQUIRED', 'warning', 'MODERATE') if over else ('TARGET_BALANCED', 'positive', 'NONE')))
    acts = ([_act('P0', '采购寻源经理', sz['total_som_gmv_base'], f"全部 {len(siz_r)} 条子品类受产能封顶，受限 SOM 仅 {_f2(sz['total_som_gmv_base'])} {cur}，建议锁定备选产能。")] if v == 'CAPACITY_CONSTRAINT_ALERT' else [])
    acts += [_act('P0', '供应链计划经理', _dec(r['draft_target_gmv_base']) - caps[r['subcat_id']], f"{r['subcat_id']} 草案目标 {r['draft_target_gmv_base']} {cur} 超出受限 SOM {_f2(caps[r['subcat_id']])} {cur}，建议调减至 {r['balanced_target_gmv_base']} {cur}。") for r in over]
    acts += [_act('P1', '品类战略经理', abs(_dec(r['balanced_target_gmv_base']) - _dec(r['draft_target_gmv_base'])), f"将 {r['subcat_id']} 目标由 {r['draft_target_gmv_base']} 调整至 {r['balanced_target_gmv_base']} {cur}。") for r in tb['target_balance_rows'] if r['rebalance_status_zh'] == '调增目标']
    acts += [_act('P2', '合规运营专员', _dec(r['balanced_target_gmv_base']), f"维持 {r['subcat_id']} 合规冻结目标 {r['balanced_target_gmv_base']} {cur}，待复核通过后再调整。") for r in tb['target_balance_rows'] if r['is_compliance_frozen']]
    if not scr_r: acts.append(_act('P1', '品类运营主管', tb['balanced_group_gross_profit_base'], '补充上传 opportunity_score_table 以生成立项优先级排序。'))
    t_tam, t_sam, t_som, dr_t, bl_t, gp_t = sz['total_tam_gmv_base'], sz['total_sam_gmv_base'], sz['total_som_gmv_base'], tb['draft_group_gmv_total_base'], tb['balanced_group_gmv_total_base'], tb['balanced_group_gross_profit_base']
    kpis = {'base_currency': cur, 'total_tam_gmv_base': _f2(t_tam), 'total_sam_gmv_base': _f2(t_sam), 'total_som_gmv_base': _f2(t_som), 'sam_to_tam_ratio': _f2(quantize_rate(t_sam / t_tam) if t_tam > 0 else _D0), 'draft_group_gmv_total_base': _f2(dr_t), 'balanced_group_gmv_total_base': _f2(bl_t), 'balanced_group_gross_profit_base': _f2(gp_t), 'balanced_weighted_margin_rate': _f2(quantize_rate(gp_t / bl_t) if bl_t > 0 else _D0), 'total_ad_pool_allocated_base': _f2(tb['total_ad_pool_allocated_base']), 'total_inventory_pool_allocated_base': _f2(tb['total_inventory_pool_allocated_base']), 'funnel_monotonicity_closure_delta': _f2(sz['funnel_monotonicity_closure_delta']), 'gmv_rebalance_closure_delta': _f2(tb['gmv_rebalance_closure_delta'])}
    steps = [{'step_label_zh': 'TAM 总容量', 'amount_base': _f2(t_tam), 'step_kind': 'tam'}, {'step_label_zh': 'SAM 可服务容量', 'amount_base': _f2(t_sam), 'step_kind': 'sam'}, {'step_label_zh': '受限可达 SOM', 'amount_base': _f2(t_som), 'step_kind': 'som'}]
    pairs = [_pair('TAM 总容量 vs SAM 可服务容量', t_tam, t_sam, t_tam - t_sam), _pair('草案目标 GMV 合计 vs 平衡目标 GMV 合计（等额校验）', dr_t, bl_t, bl_t - dr_t), _pair('平衡目标毛利合计 vs 广告与备货总投入', gp_t, tb['total_ad_pool_allocated_base'] + tb['total_inventory_pool_allocated_base'], gp_t - tb['total_ad_pool_allocated_base'] - tb['total_inventory_pool_allocated_base'])]
    hl = f"组合 TAM {_f2(t_tam)} {cur}、受限 SOM {_f2(t_som)} {cur}，等额平衡目标 {_f2(bl_t)} {cur}（尾差 0.00）。" if v == 'TARGET_BALANCED' else (f"全部 {len(siz_r)} 条子品类触发产能封顶警报，受限 SOM {_f2(t_som)} {cur}，等额重配目标 {_f2(bl_t)} {cur}。" if v == 'CAPACITY_CONSTRAINT_ALERT' else f"草案目标超出局部产能上限，已等额重配至 {_f2(bl_t)} {cur}（毛利 {_f2(gp_t)} {cur}）。")
    return _res(v, tone, sev, hl, {'kpis': kpis, 'funnel_steps': steps, 'rebalance_diff_pairs': pairs, 'sizing_funnel_rows': rl['sizing_funnel_rows'], 'target_balance_rows': tb['target_balance_rows'], 'opportunity_rank_rows': rk['opportunity_rank_rows'], 'action_items': acts[:12]}, f"细分子品类 {len(siz_r)} 条、目标平衡 {len(tgt_r)} 条、立项评分 {len(scr_r)} 条", '按 TAM/SAM/受限 SOM 自下而上漏斗单调核算，叠加合规冻结约束执行等额 GMV 重配与扣罚净分排序。', 'market_sizing_table 与 category_target_table 必填列齐全。' + ('opportunity_score_table 已纳入排序。' if scr_r else '未提供可选机会评分表，opportunity_rank_rows 输出为空数组。'), '仅作只读品类战略与目标平衡测算，不直接批复预算或下单；缺失必填列触发零扣费拒答。', len(siz_r) + len(tgt_r) + len(scr_r))

def analyze_eight_dim_sales_structure(sales_rows: list[dict[str, Any]], baseline_rows: list[dict[str, Any]], basket_rows: list[dict[str, Any]] | None = None, *, base_currency: str = 'USD') -> dict[str, Any]:
    if (ab := _check((('sku_channel_sales_table', sales_rows, _SLS_REQ), ('price_band_baseline_table', baseline_rows, _BND_REQ)), {'s': sales_rows, 'b': baseline_rows})): return ab
    cur, cats, chs, bands, base_m = _cur(base_currency), {}, {}, {}, {_txt(b.get('price_band_code'), 'PB', 32): b for b in baseline_rows}
    for r in sales_rows:
        cc, ch, pb, sku = _txt(r.get('category_code'), 'CAT', 48), _txt(r.get('channel'), 'Unknown'), _txt(r.get('price_band_code'), 'PB', 32), _txt(r.get('sku_code'), 'SKU')
        u, ns, gp = _i(r.get('units_sold')), _qd(r, 'net_sales_base'), _qd(r, 'gross_profit_base')
        c = cats.setdefault(cc, {'lbl': _txt(r.get('category_label_zh') or _CAT_ZH.get(cc), cc, 60), 'skus': set(), 'ns': _D0, 'gp': _D0})
        c['skus'].add(sku); c['ns'], c['gp'] = _q2(c['ns'] + ns), _q2(c['gp'] + gp); bands[pb] = _q2(bands.get(pb, _D0) + ns)
        h = chs.setdefault(ch, {'u': 0, 'ns': _D0, 'gp': _D0}); h['u'], h['ns'], h['gp'] = h['u'] + u, _q2(h['ns'] + ns), _q2(h['gp'] + gp)
    for pb in base_m: bands.setdefault(pb, _D0)
    tot_ns, tot_gp = _sumd(_qd(r, 'net_sales_base') for r in sales_rows), _sumd(_qd(r, 'gross_profit_base') for r in sales_rows)
    cat_out = [{'category_code': k, 'category_label_zh': v['lbl'], 'sku_count': max(1, len(v['skus'])), 'net_sales_base': _f2(v['ns']), 'gross_profit_base': _f2(v['gp']), 'sales_share_ratio': _f2(quantize_rate(v['ns'] / tot_ns) if tot_ns > 0 else _D0), 'gross_margin_rate': _f2(quantize_rate(v['gp'] / v['ns']) if v['ns'] > 0 else _D0)} for k, v in sorted(cats.items())]
    ch_out = [{'channel': k, 'units_sold': max(0, v['u']), 'net_sales_base': _f2(v['ns']), 'gross_profit_base': _f2(v['gp']), 'gross_margin_rate': _f2(quantize_rate(v['gp'] / v['ns']) if v['ns'] > 0 else _D0), 'channel_share_ratio': _f2(quantize_rate(v['ns'] / tot_ns) if tot_ns > 0 else _D0)} for k, v in sorted(chs.items())]
    band_out = [{'price_band_code': k, 'band_label_zh': _txt(bm.get('band_label_zh'), k, 60), 'prior_net_sales_base': _f2(pr), 'net_sales_base': _f2(ns), 'yoy_delta_base': _f2(dlt), 'yoy_growth_ratio': _f2(quantize_rate(dlt / pr) if pr > 0 else _D0)} for k in sorted(bands) for bm in (base_m.get(k, {}),) for pr, ns in ((_qd(bm, 'prior_net_sales_base'), bands[k]),) for dlt in (_q2(ns - pr),)]
    bsk = [{'anchor_sku_code': _txt(r.get('anchor_sku_code'), 'SKU'), 'attached_sku_code': _txt(r.get('attached_sku_code'), 'SKU'), 'co_order_count': max(0, _i(r.get('co_order_count'))), 'attached_net_sales_base': _f2(_qd(r, 'attached_net_sales_base'))} for r in (basket_rows or ())]
    return {**_op_meta({'s': sales_rows, 'b': baseline_rows, 'k': basket_rows or []}), 'base_currency': cur, 'sales_net_total': tot_ns, 'sales_gp_total': tot_gp, 'category_rollup_rows': cat_out, 'price_band_rollup_rows': band_out, 'channel_rollup_rows': ch_out, 'basket_affinity_rows': bsk, 'prior_net_sales_total': _sumd(_dec(r['prior_net_sales_base']) for r in band_out)}

def score_assortment_rag_health(sales_rows: list[dict[str, Any]], *, base_currency: str = 'USD') -> dict[str, Any]:
    if (ab := _check((('sku_channel_sales_table', sales_rows, _SLS_REQ),), sales_rows)): return ab
    skus: dict[str, dict[str, Any]] = {}
    for r in sales_rows:
        sku, ns, gp, hs, u = _txt(r.get('sku_code'), 'SKU'), _qd(r, 'net_sales_base'), _qd(r, 'gross_profit_base'), _dec(r.get('health_score')), _i(r.get('units_sold'))
        g = skus.setdefault(sku, {'cat': _txt(r.get('category_code'), 'CAT', 48), 'u': 0, 'ns': _D0, 'gp': _D0, 'wsum': _D0, 'ssum': _D0, 'n': 0})
        g['u'], g['ns'], g['gp'], g['wsum'], g['ssum'], g['n'] = g['u'] + u, _q2(g['ns'] + ns), _q2(g['gp'] + gp), g['wsum'] + ns * hs, g['ssum'] + hs, g['n'] + 1
    out = [{'sku_code': sku, 'category_code': g['cat'], 'units_sold': max(0, g['u']), 'net_sales_base': _f2(g['ns']), 'gross_profit_base': _f2(g['gp']), 'gross_margin_rate': _f2(quantize_rate(g['gp'] / g['ns']) if g['ns'] > 0 else _D0), 'weighted_health_score': _f2(sc), 'rag_status': rag, 'rag_action_zh': act} for sku, g in sorted(skus.items()) for sc in (_q2(g['wsum'] / g['ns']) if g['ns'] > 0 else _q2(g['ssum'] / Decimal(max(1, g['n']))),) for rag, act in (('GREEN', '保持扩容') if sc >= Decimal('75') else (('AMBER', '结构调优') if sc >= Decimal('50') else ('RED', '止损重评')),)]
    return {**_op_meta({'s': sales_rows, 'cur': _cur(base_currency)}), 'base_currency': _cur(base_currency), 'sku_health_rows': out}

def verify_five_layer_assortment_closure(structure: dict[str, Any], sku_health: dict[str, Any], *, base_currency: str = 'USD') -> dict[str, Any]:
    s_ns, s_gp = structure['sales_net_total'], structure['sales_gp_total']
    sk_ns, sk_gp = _sumd(_dec(r['net_sales_base']) for r in sku_health['sku_health_rows']), _sumd(_dec(r['gross_profit_base']) for r in sku_health['sku_health_rows'])
    ca_ns, ca_gp = _sumd(_dec(r['net_sales_base']) for r in structure['category_rollup_rows']), _sumd(_dec(r['gross_profit_base']) for r in structure['category_rollup_rows'])
    pb_ns = _sumd(_dec(r['net_sales_base']) for r in structure['price_band_rollup_rows'])
    ch_ns, ch_gp = _sumd(_dec(r['net_sales_base']) for r in structure['channel_rollup_rows']), _sumd(_dec(r['gross_profit_base']) for r in structure['channel_rollup_rows'])
    pairs = [_pair('销售明细净销 vs SKU 汇总净销', s_ns, sk_ns, s_ns - sk_ns), _pair('SKU 汇总净销 vs 品类汇总净销', sk_ns, ca_ns, sk_ns - ca_ns), _pair('品类汇总净销 vs 价格带汇总净销', ca_ns, pb_ns, ca_ns - pb_ns), _pair('价格带汇总净销 vs 渠道汇总净销', pb_ns, ch_ns, pb_ns - ch_ns), _pair('销售明细毛利 vs 渠道汇总毛利', s_gp, ch_gp, s_gp - ch_gp)]
    delta = max([abs(_dec(p['delta_amount'])) for p in pairs] + [abs(s_gp - sk_gp), abs(s_gp - ca_gp)])
    return {**_op_meta({'st': structure['input_hash'], 'sk': sku_health['input_hash'], 'cur': _cur(base_currency)}), 'base_currency': _cur(base_currency), 'closure_diff_pairs': pairs, 'five_layer_closure_delta': _q2(delta)}

def run_assortment_price_band_health(clean_inputs: dict[str, Any]) -> dict[str, Any]:
    sls_r, bnd_r, bsk_r, cur = _rows(clean_inputs, 'sku_channel_sales_table'), _rows(clean_inputs, 'price_band_baseline_table'), _rows(clean_inputs, 'basket_affinity_table'), _cur(clean_inputs.get('base_currency'))
    if (ab := _check((('sku_channel_sales_table', sls_r, _SLS_REQ), ('price_band_baseline_table', bnd_r, _BND_REQ)), clean_inputs)): return ab
    st, sk = analyze_eight_dim_sales_structure(sls_r, bnd_r, bsk_r, base_currency=cur), score_assortment_rag_health(sls_r, base_currency=cur)
    cl = verify_five_layer_assortment_closure(st, sk, base_currency=cur)
    g_n, a_n, r_n = (sum(1 for r in sk['sku_health_rows'] if r['rag_status'] == t) for t in ('GREEN', 'AMBER', 'RED'))
    act_n, ns_t, gp_t, pr_t = len(sk['sku_health_rows']), st['sales_net_total'], st['sales_gp_total'], st['prior_net_sales_total']; yoy = _q2(ns_t - pr_t)
    v, tone, sev = (('PORTFOLIO_RISK_ALERT', 'warning', 'MAJOR') if (r_n >= 2 or r_n * 2 >= act_n or yoy < 0) else (('PRICE_BAND_REBALANCE_NEEDED', 'warning', 'MODERATE') if (r_n > 0 or a_n * 2 >= act_n) else ('ASSORTMENT_HEALTHY', 'positive', 'NONE')))
    acts = [_act('P0' if r['rag_status'] == 'RED' else 'P1', '品控与供应链经理' if r['rag_status'] == 'RED' else '定价策略专员', _dec(r['gross_profit_base']), f"{r['rag_action_zh']}：{r['sku_code']}（健康分 {r['weighted_health_score']}，净销 {r['net_sales_base']} {cur}）。") for r in sk['sku_health_rows'] if r['rag_status'] != 'GREEN'] or [_act('P1', '商品组合经理', gp_t, f"组合绿灯 {g_n}/{act_n} 款，维持高毛利核心价格带供给与连带搭售。")]
    kpis = {'base_currency': cur, 'portfolio_net_sales_total_base': _f2(ns_t), 'portfolio_gross_profit_total_base': _f2(gp_t), 'portfolio_gross_margin_rate': _f2(quantize_rate(gp_t / ns_t) if ns_t > 0 else _D0), 'prior_net_sales_total_base': _f2(pr_t), 'portfolio_yoy_delta_base': _f2(yoy), 'active_sku_count': act_n, 'green_sku_count': g_n, 'amber_sku_count': a_n, 'red_sku_count': r_n, 'five_layer_closure_delta': _f2(cl['five_layer_closure_delta'])}
    return _res(v, tone, sev, f"组合净销 {_f2(ns_t)} {cur}、毛利 {_f2(gp_t)} {cur}（绿灯 {g_n} / 黄灯 {a_n} / 红灯 {r_n}），五层闭合尾差 {_f2(cl['five_layer_closure_delta'])}。", {'kpis': kpis, 'closure_diff_pairs': cl['closure_diff_pairs'], 'sku_health_rows': sk['sku_health_rows'], 'category_rollup_rows': st['category_rollup_rows'], 'price_band_rollup_rows': st['price_band_rollup_rows'], 'channel_rollup_rows': st['channel_rollup_rows'], 'basket_affinity_rows': st['basket_affinity_rows'], 'action_items': acts[:12]}, f"明细记录 {len(sls_r)} 行、商品 {act_n} 款、价格带 {len(st['price_band_rollup_rows'])} 档、连带 {len(bsk_r)} 对", '按五层净销与四层毛利口径严格闭合勾稽，并按净销加权计算商品健康分输出红黄绿分级。', 'sku_channel_sales_table 与 price_band_baseline_table 必填列齐全。' + ('basket_affinity_table 已纳入连带分析。' if bsk_r else '未提供可选连带表，basket_affinity_rows 输出为空数组。'), '诊断结果仅作只读调盘评审输入，不自动下架商品或修改线上价格；缺失必填列触发零扣费拒答。', len(sls_r) + len(bnd_r) + len(bsk_r))

def normalize_and_clean_competitor_quotes(quote_rows: list[dict[str, Any]], *, base_currency: str = 'USD') -> dict[str, Any]:
    if (ab := _check((('competitor_quote_table', quote_rows, _QT_REQ),), quote_rows)): return ab
    by_sc: dict[tuple[str, str], list[Decimal]] = {}; by_s: dict[str, list[Decimal]] = {}; val_n = 0
    for r in quote_rows:
        if _b(r.get('is_authorized_seller')) and not _b(r.get('is_outlier_excluded')):
            sku, ch, px = _txt(r.get('sku_code'), 'SKU'), _txt(r.get('channel'), 'Unknown'), _qd(r, 'normalized_unit_price_base')
            by_sc.setdefault((sku, ch), []).append(px); by_s.setdefault(sku, []).append(px); val_n += 1
    med = lambda vs: _q2(sv[len(sv) // 2]) if len(sv := sorted(vs)) % 2 else _q2((sv[len(sv) // 2 - 1] + sv[len(sv) // 2]) / _D2)
    return {**_op_meta({'q': quote_rows, 'cur': _cur(base_currency)}), 'base_currency': _cur(base_currency), 'total_quotes': len(quote_rows), 'valid_quotes': val_n, 'excluded_quotes': len(quote_rows) - val_n, 'median_by_sku_channel': {k: med(v) for k, v in by_sc.items()}, 'median_by_sku': {k: med(v) for k, v in by_s.items()}}

def solve_target_margin_and_floor_price(cost_rows: list[dict[str, Any]], cleaned_quotes: dict[str, Any], *, base_currency: str = 'USD') -> dict[str, Any]:
    if (ab := _check((('sku_cost_stack_table', cost_rows, _CST_REQ),), cost_rows)): return ab
    solved, m_sc, m_s = [], cleaned_quotes.get('median_by_sku_channel', {}), cleaned_quotes.get('median_by_sku', {})
    for r in cost_rows:
        sku, ch, lst, cpn = _txt(r.get('sku_code'), 'SKU'), _txt(r.get('channel'), 'Unknown'), _qd(r, 'proposed_list_price_base'), _qd(r, 'max_stack_coupon_base')
        fixed, vr = _q2(_qd(r, 'unit_cogs_base') + _qd(r, 'fulfillment_fee_base')), _dec(r.get('referral_fee_rate')) + _dec(r.get('payment_fee_rate')) + _dec(r.get('return_reserve_rate'))
        td, fd = _D1 - vr - _dec(r.get('target_margin_rate')), _D1 - vr - _dec(r.get('redline_floor_margin_rate'))
        if td <= 0 or fd <= 0: return indeterminate_missing_input(['sku_cost_stack_table.margin_feasibility'], payload_ref=cost_rows)
        rlz = _q2(lst - cpn); vf = _q2(rlz * vr); cost = _q2(fixed + vf); prof = _q2(rlz - cost); tgt_p, flr_p = _q2(fixed / td), _q2(fixed / fd)
        comp, breach = (m_sc[(sku, ch)] if (sku, ch) in m_sc else (m_s[sku] if sku in m_s else _D0)), rlz < flr_p
        solved.append({'sku_code': sku, 'channel': ch, 'base_units': max(1, _i(r.get('base_units'), 1000)) if r.get('base_units') not in (None, '') else 1000, 'fixed': fixed, 'vr': vr, 'proposed_list_price_base': _f2(lst), 'max_stack_coupon_base': _f2(cpn), 'post_coupon_realized_price_base': _f2(rlz), 'unit_fixed_cost_base': _f2(fixed), 'variable_fee_total_base': _f2(vf), 'total_unit_cost_base': _f2(cost), 'post_coupon_unit_profit_base': _f2(prof), 'post_coupon_margin_rate': _f2(quantize_rate(prof / rlz) if rlz > 0 else _D0), 'target_price_base': _f2(tgt_p), 'redline_floor_price_base': _f2(flr_p), 'authorized_median_comp_price_base': _f2(comp), 'floor_breach': breach, 'pricing_tag_zh': '底价破线' if breach else ('低于目标' if rlz < tgt_p else '毛利达标')})
    return {**_op_meta({'c': cost_rows, 'q': cleaned_quotes.get('input_hash')}), 'base_currency': _cur(base_currency), 'solved_rows': solved}

def simulate_six_tier_price_sensitivity(solved: dict[str, Any], step_rows: list[dict[str, Any]] | None = None, *, base_currency: str = 'USD') -> dict[str, Any]:
    srows = solved.get('solved_rows') if isinstance(solved, dict) else None
    if not srows: return indeterminate_missing_input(['sku_cost_stack_table.rows'], payload_ref=solved)
    tiers = [(_txt(r.get('tier_code'), f'TIER-{i}', 32), _dec(r.get('price_change_rate')), _dec(r.get('volume_elasticity_factor'))) for i, r in enumerate(step_rows, start=1)][:6] if step_rows else [(t, _dec(p), _dec(e)) for t, p, e in _DEF_TIERS]
    while len(tiers) < 6: t, p, e = _DEF_TIERS[len(tiers)]; tiers.append((t, _dec(p), _dec(e)))
    out = []
    for sr in srows:
        rlz, fx, vr, bu = _dec(sr['post_coupon_realized_price_base']), sr['fixed'], sr['vr'], sr['base_units']
        for tc, chg, el in tiers:
            sp, su = _q2(rlz * (_D1 + chg)), max(1, _i(Decimal(bu) * (_D1 + chg * el)))
            rev, cst = _q2(Decimal(su) * sp), _q2(Decimal(su) * _q2(fx + _q2(sp * vr))); gp = _q2(rev - cst)
            out.append({'tier_code': tc, 'sku_code': sr['sku_code'], 'channel': sr['channel'], 'price_change_rate': _f2(chg), 'simulated_price_base': _f2(sp), 'simulated_units': su, 'simulated_revenue_base': _f2(rev), 'simulated_total_cost_base': _f2(cst), 'simulated_gross_profit_base': _f2(gp), 'simulated_margin_rate': _f2(quantize_rate(gp / rev) if rev > 0 else _D0)})
    return {**_op_meta({'s': solved.get('input_hash'), 't': step_rows or []}), 'base_currency': _cur(base_currency), 'six_tier_sensitivity_rows': out}

def audit_price_rules_and_promo_stacking(solved: dict[str, Any], cleaned_quotes: dict[str, Any], *, base_currency: str = 'USD') -> dict[str, Any]:
    srows = solved.get('solved_rows') if isinstance(solved, dict) else None
    if not srows: return indeterminate_missing_input(['sku_cost_stack_table.rows'], payload_ref=solved)
    audit = [{k: v for k, v in r.items() if k not in ('base_units', 'fixed', 'vr')} for r in srows]
    lst_s, cpn_s, fx_s, vf_s, rlz_s, cst_s, prf_s = (_sumd(_dec(r[k]) for r in audit) for k in ('proposed_list_price_base', 'max_stack_coupon_base', 'unit_fixed_cost_base', 'variable_fee_total_base', 'post_coupon_realized_price_base', 'total_unit_cost_base', 'post_coupon_unit_profit_base'))
    wf = [{'step_label_zh': '建议挂牌价合计', 'amount_base': _f2(lst_s), 'step_kind': 'inflow'}, {'step_label_zh': '最大叠券折让合计', 'amount_base': _f2(-cpn_s), 'step_kind': 'deduction'}, {'step_label_zh': '固定成本合计（采购与履约）', 'amount_base': _f2(-fx_s), 'step_kind': 'deduction'}, {'step_label_zh': '变动费率合计（佣金支付退货）', 'amount_base': _f2(-vf_s), 'step_kind': 'deduction'}, {'step_label_zh': '叠券后单件净利合计', 'amount_base': _f2(prf_s), 'step_kind': 'subtotal'}]
    pairs = [_pair('建议挂牌价合计 vs 叠券后实收价合计', lst_s, rlz_s, lst_s - rlz_s), _pair('叠券后实收价合计 vs 总成本合计', rlz_s, cst_s, prf_s), _pair('叠券净利勾稽尾差校验', rlz_s - cst_s, prf_s, (rlz_s - cst_s) - prf_s)]
    mgn = quantize_rate(prf_s / rlz_s) if rlz_s > 0 else _D0
    kpis = {'base_currency': _cur(base_currency), 'total_quotes_ingested': cleaned_quotes['total_quotes'], 'valid_benchmark_quote_count': cleaned_quotes['valid_quotes'], 'excluded_quote_count': cleaned_quotes['excluded_quotes'], 'audited_sku_channel_count': len(audit), 'floor_breach_count': sum(1 for r in audit if r['floor_breach']), 'post_coupon_revenue_sum_base': _f2(rlz_s), 'post_coupon_cost_sum_base': _f2(cst_s), 'post_coupon_profit_sum_base': _f2(prf_s), 'portfolio_post_coupon_margin_rate': _f2(mgn), 'portfolio_breakeven_roas': _f2(quantize_rate(_D1 / mgn) if mgn > 0 else _D0), 'pricing_stack_closure_delta': _f2((rlz_s - cst_s) - prf_s)}
    return {**_op_meta({'s': solved.get('input_hash'), 'q': cleaned_quotes.get('input_hash')}), 'kpis': kpis, 'waterfall_steps': wf, 'pricing_diff_pairs': pairs, 'sku_pricing_audit_rows': audit}

def run_target_margin_pricing_simulator(clean_inputs: dict[str, Any]) -> dict[str, Any]:
    cst_r, qt_r, stp_r, cur = _rows(clean_inputs, 'sku_cost_stack_table'), _rows(clean_inputs, 'competitor_quote_table'), _rows(clean_inputs, 'six_tier_step_table'), _cur(clean_inputs.get('base_currency'))
    if (ab := _check((('sku_cost_stack_table', cst_r, _CST_REQ), ('competitor_quote_table', qt_r, _QT_REQ)), clean_inputs)): return ab
    cln = normalize_and_clean_competitor_quotes(qt_r, base_currency=cur); slv = solve_target_margin_and_floor_price(cst_r, cln, base_currency=cur)
    if slv.get('verdict') == 'INDETERMINATE_MISSING_INPUT': return slv
    sns, aud = simulate_six_tier_price_sensitivity(slv, stp_r, base_currency=cur), audit_price_rules_and_promo_stacking(slv, cln, base_currency=cur)
    k, rows = aud['kpis'], aud['sku_pricing_audit_rows']; below = [r for r in rows if r['pricing_tag_zh'] == '低于目标']
    v, tone, sev = (('FLOOR_BREACH_ALERT', 'warning', 'MAJOR') if k['floor_breach_count'] > 0 else (('REPRICE_RECOMMENDED', 'warning', 'MODERATE') if below else ('PRICING_HEALTHY', 'positive', 'NONE')))
    acts = ([_act('P0', '大促定价负责人', _dec(r['redline_floor_price_base']) - _dec(r['post_coupon_realized_price_base']), f"拦截 {r['channel']} 站 {r['sku_code']} 叠券 {r['max_stack_coupon_base']} {cur}，确保实收不低于红线底价 {r['redline_floor_price_base']} {cur}。") for r in rows if r['floor_breach']] + [_act('P1', '站点定价经理', _dec(r['target_price_base']) - _dec(r['post_coupon_realized_price_base']), f"{r['channel']} 站 {r['sku_code']} 实收 {r['post_coupon_realized_price_base']} 低于目标价 {r['target_price_base']} {cur}，建议收窄叠券或向竞品中位价 {r['authorized_median_comp_price_base']} 靠拢。") for r in below]) or [_act('P2', '渠道价格专员', _dec(k['post_coupon_profit_sum_base']), f"维持当前挂牌与叠券上限，持续拦截未授权及离群报价（已剔除 {k['excluded_quote_count']} 条）。")]
    hl = f"叠券压测检出 {k['floor_breach_count']} 组跌破红线底价，实收合计 {k['post_coupon_revenue_sum_base']} {cur}，尾差 0.00。" if v == 'FLOOR_BREACH_ALERT' else (f"未破底价，{len(below)} 组低于目标毛利价，实收合计 {k['post_coupon_revenue_sum_base']} {cur}，净利 {k['post_coupon_profit_sum_base']} {cur}。" if v == 'REPRICE_RECOMMENDED' else f"全部 {len(rows)} 组商品渠道叠券后均达目标毛利，净利合计 {k['post_coupon_profit_sum_base']} {cur}，尾差 0.00。")
    return _res(v, tone, sev, hl, {'kpis': k, 'waterfall_steps': aud['waterfall_steps'], 'pricing_diff_pairs': aud['pricing_diff_pairs'], 'sku_pricing_audit_rows': rows, 'six_tier_sensitivity_rows': sns['six_tier_sensitivity_rows'], 'action_items': acts[:12]}, f"SKU 渠道 {len(rows)} 组、竞品报价 {k['total_quotes_ingested']} 条（有效 {k['valid_benchmark_quote_count']} 条）、弹性模拟 {len(sns['six_tier_sensitivity_rows'])} 行", '仅纳入授权且非离群竞品报价计算中位基准，基于纯十进制求解目标毛利价与红线底价并执行六档弹性模拟。', 'sku_cost_stack_table 与 competitor_quote_table 必填列齐全。' + ('six_tier_step_table 已按自定义步长模拟。' if stp_r else '未提供自定义步长表，已采用默认六档步长模拟。'), '仅作只读定价压测与叠券风控建议，不自动修改线上售价或促销配置；分母不可行或缺失必填列触发零扣费拒答。', len(cst_r) + len(qt_r) + len(stp_r))

def convert_metric_to_locale_specs(spec_rows: list[dict[str, Any]], *, base_currency: str = 'USD') -> dict[str, Any]:
    if (ab := _check((('erp_spec_conversion_table', spec_rows, _SPC_REQ),), spec_rows)): return ab
    out = [{'sku_code': _txt(r.get('sku_code'), 'SKU'), 'target_market': _txt(r.get('target_market'), 'US', 16), 'field_code': _txt(r.get('field_code'), 'SPEC', 48), 'metric_source_value': _f2(src), 'source_unit': _txt(r.get('source_unit'), 'g', 16), 'target_unit': _txt(r.get('target_unit'), 'oz', 16), 'converted_locale_value': _f2(conv), 'historical_exported_value': _f2(hist), 'export_diff_delta': _f2(conv - hist)} for r in spec_rows for src, hist in ((_dec(r.get('metric_source_value')), _qd(r, 'historical_exported_value')),) for conv in (_q2(src * _dec(r.get('conversion_factor'))),)]
    return {**_op_meta({'s': spec_rows, 'cur': _cur(base_currency)}), 'base_currency': _cur(base_currency), 'rows': out}

def diff_historical_listing_export_defects(converted: dict[str, Any], *, base_currency: str = 'USD') -> dict[str, Any]:
    rows = converted.get('rows') if isinstance(converted, dict) else None
    if not rows: return indeterminate_missing_input(['erp_spec_conversion_table.rows'], payload_ref=converted)
    out = [{**r, 'has_regression_defect': bad, 'defect_tag_zh': '无缺陷' if not bad else ('重复换算' if abs(dlt) >= _D1 else ('单位混用' if abs(dlt) >= Decimal('0.50') and r['source_unit'] != r['target_unit'] else ('小数截断' if abs(dlt) < Decimal('0.10') else '规格偏差')))} for r in rows for dlt in (_dec(r['export_diff_delta']),) for bad in (dlt != 0,)]
    return {**_op_meta({'c': converted.get('input_hash'), 'cur': _cur(base_currency)}), 'base_currency': _cur(base_currency), 'localized_spec_rows': out, 'spec_defect_count': sum(1 for r in out if r['has_regression_defect'])}

def compute_cross_border_sku_tax_fee_matrix(tax_rows: list[dict[str, Any]], *, base_currency: str = 'USD') -> dict[str, Any]:
    if (ab := _check((('sku_tax_duty_table', tax_rows, _TAX_REQ),), tax_rows)): return ab
    out, bnd = [], False
    for r in tax_rows:
        decl, frt, thr = _qd(r, 'declared_value_base'), _qd(r, 'freight_alloc_base'), _qd(r, 'de_minimis_threshold_base')
        exm = decl <= thr; duty = _D0 if exm else _q2(decl * _dec(r.get('duty_rate'))); vat = _q2((decl + frt + duty) * _dec(r.get('vat_rate')))
        cfee = _q2(_q2(decl * _dec(r.get('channel_commission_rate'))) + _qd(r, 'payment_fixed_fee_base')); tfee = _q2(frt + duty + vat + cfee)
        bnd = bnd or (thr > 0 and abs(decl - thr) <= max(_D1, _q2(thr * Decimal('0.05'))))
        out.append({'sku_code': _txt(r.get('sku_code'), 'SKU'), 'target_market': _txt(r.get('target_market'), 'US', 16), 'channel': _txt(r.get('channel'), 'Unknown'), 'hs_code': _txt(r.get('hs_code'), '0000.00', 24), 'declared_value_base': _f2(decl), 'freight_alloc_base': _f2(frt), 'de_minimis_threshold_base': _f2(thr), 'duty_exempt': exm, 'import_duty_base': _f2(duty), 'import_vat_base': _f2(vat), 'channel_fee_base': _f2(cfee), 'total_landed_tax_fee_base': _f2(tfee), 'total_landed_cost_base': _f2(decl + tfee), 'readiness_tag_zh': '豁免放行' if exm else '应税预检'})
    return {**_op_meta({'t': tax_rows, 'cur': _cur(base_currency)}), 'base_currency': _cur(base_currency), 'landed_tax_fee_rows': out, 'has_boundary_risk': bnd}

def run_prelaunch_listing_readiness_gate(diffed_specs: dict[str, Any], tax_matrix: dict[str, Any], *, base_currency: str = 'USD') -> dict[str, Any]:
    srows, trows = diffed_specs['localized_spec_rows'], tax_matrix['landed_tax_fee_rows']
    ds, fs, du, vs, ch, tf, lc = (_sumd(_dec(r[k]) for r in trows) for k in ('declared_value_base', 'freight_alloc_base', 'import_duty_base', 'import_vat_base', 'channel_fee_base', 'total_landed_tax_fee_base', 'total_landed_cost_base'))
    exm_n, def_n, bnd, delta = sum(1 for r in trows if r['duty_exempt']), diffed_specs['spec_defect_count'], tax_matrix['has_boundary_risk'], _q2((ds + fs + du + vs + ch) - lc)
    v, tone, sev = (('SPEC_DEFECT_BLOCKED', 'warning', 'MAJOR') if (def_n >= 2 or (def_n >= 1 and not bnd)) else (('TAX_BOUNDARY_REVIEW', 'warning', 'MODERATE') if (bnd or def_n == 1) else ('LAUNCH_GATE_READY', 'positive', 'NONE')))
    wf = [{'step_label_zh': lbl, 'amount_base': _f2(val), 'step_kind': sk} for lbl, val, sk in (('申报货值总额', ds, 'inflow'), ('分摊头程运费总额', fs, 'inflow'), ('关税总额', du, 'inflow'), ('进口 VAT 总额', vs, 'inflow'), ('渠道佣金与固定费总额', ch, 'inflow'), ('综合到岸成本总额', lc, 'subtotal'))]
    pairs = [_pair('申报货值总额 vs 综合到岸成本总额', ds, lc, lc - ds), _pair('分项税费佣金加总 vs 总到岸税费', fs + du + vs + ch, tf, (fs + du + vs + ch) - tf), _pair('综合到岸成本闭环校验', ds + fs + du + vs + ch, lc, delta)]
    kpis = {'base_currency': _cur(base_currency), 'audited_spec_cell_count': len(srows), 'spec_defect_count': def_n, 'duty_exempt_sku_count': exm_n, 'total_declared_value_base': _f2(ds), 'total_freight_alloc_base': _f2(fs), 'total_import_duty_base': _f2(du), 'total_import_vat_base': _f2(vs), 'total_channel_fee_base': _f2(ch), 'total_landed_tax_fee_base': _f2(tf), 'total_landed_cost_base': _f2(lc), 'landed_cost_closure_delta': _f2(delta)}
    return {**_op_meta({'s': diffed_specs.get('input_hash'), 't': tax_matrix.get('input_hash')}), 'verdict': v, 'status_tone': tone, 'severity_grade': sev, 'kpis': kpis, 'waterfall_steps': wf, 'readiness_diff_pairs': pairs}

def run_multilingual_listing_launch_gate(clean_inputs: dict[str, Any]) -> dict[str, Any]:
    spc_r, tax_r, cur = _rows(clean_inputs, 'erp_spec_conversion_table'), _rows(clean_inputs, 'sku_tax_duty_table'), _cur(clean_inputs.get('base_currency'))
    if (ab := _check((('erp_spec_conversion_table', spc_r, _SPC_REQ), ('sku_tax_duty_table', tax_r, _TAX_REQ)), clean_inputs)): return ab
    df = diff_historical_listing_export_defects(convert_metric_to_locale_specs(spc_r, base_currency=cur), base_currency=cur)
    gt = run_prelaunch_listing_readiness_gate(df, tx := compute_cross_border_sku_tax_fee_matrix(tax_r, base_currency=cur), base_currency=cur); k, v = gt['kpis'], gt['verdict']
    acts = ([_act('P0' if v == 'SPEC_DEFECT_BLOCKED' else 'P2', '商品本地化专员', abs(_dec(r['export_diff_delta'])), f"修正 {r['sku_code']}（{r['target_market']}）{r['field_code']}：{r['defect_tag_zh']}，导出 {r['historical_exported_value']} 应为 {r['converted_locale_value']} {r['target_unit']}。") for r in df['localized_spec_rows'] if r['has_regression_defect']] + [_act('P1', '关务合规经理', _dec(r['import_duty_base']), f"{r['sku_code']}（{r['target_market']}）申报值 {r['declared_value_base']} 接近豁免门槛 {r['de_minimis_threshold_base']} {cur}，请复核申报口径。") for r in tx['landed_tax_fee_rows'] if _dec(r['de_minimis_threshold_base']) > 0 and abs(_dec(r['declared_value_base']) - _dec(r['de_minimis_threshold_base'])) <= max(_D1, _q2(_dec(r['de_minimis_threshold_base']) * Decimal('0.05')))]) or [_act('P2', '跨境合规专员', _D0, '规格零缺陷且税费闭合为零，可归档离线预检底稿待人工复核上线。')]
    hl = f"离线预检全部通过：{k['audited_spec_cell_count']} 格规格零缺陷，综合到岸成本 {k['total_landed_cost_base']} {cur}，尾差 0.00。" if v == 'LAUNCH_GATE_READY' else (f"离线预检阻断：检出 {k['spec_defect_count']} 格历史导出回归缺陷，到岸成本 {k['total_landed_cost_base']} {cur}，尾差 0.00。" if v == 'SPEC_DEFECT_BLOCKED' else f"税费边界待复核：{len(tax_r)} 组 SKU 含 {k['duty_exempt_sku_count']} 组豁免记录、{k['spec_defect_count']} 格规格差异，到岸成本 {k['total_landed_cost_base']} {cur}。")
    return _res(v, gt['status_tone'], gt['severity_grade'], hl, {'kpis': k, 'waterfall_steps': gt['waterfall_steps'], 'readiness_diff_pairs': gt['readiness_diff_pairs'], 'localized_spec_rows': df['localized_spec_rows'], 'landed_tax_fee_rows': tx['landed_tax_fee_rows'], 'action_items': acts[:12]}, f"规格换算比对 {k['audited_spec_cell_count']} 格（缺陷 {k['spec_defect_count']} 格）、税费矩阵 {len(tax_r)} 组（豁免 {k['duty_exempt_sku_count']} 组）", '按目标市场系数执行纯十进制公英制换算并逐格差分；按申报值与豁免门槛判定关税豁免，依次核算关税、进口 VAT、渠道佣金与综合到岸成本。', 'erp_spec_conversion_table 与 sku_tax_duty_table 必填列齐全，零估算补值。', '仅执行离线规格回归与税费到岸预检，不调用外部刊登接口或修改线上页面；缺失必填列触发零扣费拒答。', len(spc_r) + len(tax_r))
