"""Pure-Decimal overseas 3PL, last-mile carrier, transfer, and shrinkage operators (ST-921..924)."""
from __future__ import annotations

from decimal import Decimal, ROUND_HALF_UP
from typing import Any

from ..store_wf_calculators import ALLOWED_CURRENCIES, _dec, _op_meta, fmt_dec, indeterminate_missing_input

_D0, _D1, _D100, _Q2 = Decimal('0'), Decimal('1'), Decimal('100'), Decimal('0.01')
_Z_REQ = ('zone_cluster_id', 'destination_region', 'assigned_warehouse_node', 'shipping_zone', 'order_count', 'single_node_ship_cost_per_order_base', 'multi_node_ship_cost_per_order_base', 'transit_days_multi_node')
_W_REQ = ('warehouse_node', 'region_hub', 'pallet_slots', 'monthly_storage_rate_per_pallet_base', 'inbound_drayage_fixed_base')
_SLA_REQ = ('carrier_code', 'service_level', 'lane_zone', 'total_parcels', 'on_time_parcels', 'damaged_parcels')
_INV_REQ = ('parcel_id', 'carrier_code', 'shipping_zone', 'actual_weight_lb', 'length_in', 'width_in', 'height_in', 'dim_divisor', 'contract_rate_per_lb_base', 'expected_fuel_surcharge_base', 'expected_residential_surcharge_base', 'billed_total_charge_base')
_ATP_REQ = ('warehouse_node', 'channel_pool', 'sku_code', 'on_hand_units', 'reserved_units', 'inbound_available_units')
_XFR_REQ = ('transfer_id', 'sku_code', 'origin_warehouse', 'target_warehouse', 'transfer_units', 'unit_gross_margin_base', 'transfer_freight_cost_base', 'placement_handling_fee_base')
_SHR_REQ = ('event_id', 'warehouse_node', 'sku_code', 'event_type', 'shipped_or_book_units', 'received_or_counted_units', 'unit_reimbursement_value_base', 'days_since_event', 'claim_window_limit_days', 'already_reimbursed_base')
_RWR_REQ = ('order_ref', 'channel', 'sku_code', 'buyer_cluster_tag', 'refunded_amount_base', 'return_received', 'days_past_return_due', 'return_due_grace_days')

_q2 = lambda v: _D0.quantize(_Q2) if (r := v.quantize(_Q2, rounding=ROUND_HALF_UP)) == 0 else r
_f2, _qd = (lambda v: fmt_dec(_q2(v))), (lambda r, k, d='0': _q2(_dec(r.get(k), d)))
_i, _b = (lambda v, d=0: int(_dec(v, str(d)).to_integral_value(rounding=ROUND_HALF_UP))), (lambda v: v if isinstance(v, bool) else str(v or '').strip().lower() in ('true', '1', 'yes'))
_cur, _txt, _sumd = (lambda v: c if (c := str(v or 'USD').upper()) in ALLOWED_CURRENCIES else 'USD'), (lambda v, d, n=64: (str(v or d).strip() or d)[:n]), (lambda seq: _q2(sum(seq, _D0)))
_rows, _pair = (lambda d, k: [r for r in (d.get(k).get('rows') if isinstance(d.get(k), dict) else d.get(k) or ()) if isinstance(r, dict)]), (lambda lbl, l, r, d: {'pair_label_zh': lbl, 'left_amount': _f2(l), 'right_amount': _f2(r), 'delta_amount': _f2(d)})
_act, _abstain = (lambda p, role, imp, sm: {'priority': p, 'owner_role_zh': _txt(role, '仓储履约主管', 60), 'expected_impact_base': _f2(abs(imp)), 'summary_zh': _txt(sm, '请人工复核履约核算底稿。', 240)}), (lambda x: isinstance(x, dict) and x.get('verdict') == 'INDETERMINATE_MISSING_INPUT')
_res = lambda v, t, g, h, d, s, m, c, a, n: {'verdict': v, 'status_tone': t, 'severity_grade': g, 'headline_zh': _txt(h, v, 240), 'deterministic_outputs': d, 'sample_size_summary': _txt(s, f'样本 {n} 行', 240), 'methodology_zh': _txt(m, '纯十进制确定性核算。', 500), 'data_completeness_zh': _txt(c, '必填字段完整。', 300), 'abstention_boundaries_zh': _txt(a, '仅作只读核验建议。', 400), 'sample_count': n}

def _check(specs: tuple[tuple[str, Any, tuple[str, ...]], ...], ref: Any) -> dict[str, Any] | None:
    missing: list[str] = []
    for slot, rows, req in specs:
        if not isinstance(rows, list) or not rows or not all(isinstance(r, dict) for r in rows): missing.append(f'{slot}.rows'); continue
        missing.extend(f'{slot}.{c}' for c in req if any(c not in r for r in rows))
    return indeterminate_missing_input(list(dict.fromkeys(missing)), payload_ref=ref) if missing else None

def cluster_order_zip_zone_demand(zone_rows: list[dict[str, Any]], *, base_currency: str = 'USD') -> dict[str, Any]:
    if (ab := _check((('zip_zone_demand_table', zone_rows, _Z_REQ),), zone_rows)): return ab
    cur, out, series, tot_o, s_t, m_t, td_w = _cur(base_currency), [], [], 0, _D0, _D0, _D0
    for r in zone_rows:
        oc, su, mu, td = max(0, _i(r.get('order_count'))), _qd(r, 'single_node_ship_cost_per_order_base'), _qd(r, 'multi_node_ship_cost_per_order_base'), _qd(r, 'transit_days_multi_node')
        sz, mz = _q2(Decimal(oc) * su), _q2(Decimal(oc) * mu); sv = _q2(sz - mz)
        cid = _txt(r.get('zone_cluster_id'), 'ZIP-ZONE', 48); tot_o, s_t, m_t, td_w = tot_o + oc, _q2(s_t + sz), _q2(m_t + mz), td_w + Decimal(oc) * td
        series.append({'zone_cluster_id': cid, 'zone_shipping_savings_base': _f2(sv)})
        out.append({'zone_cluster_id': cid, 'destination_region': _txt(r.get('destination_region'), 'Region', 64), 'assigned_warehouse_node': _txt(r.get('assigned_warehouse_node'), 'WH-NODE', 48), 'shipping_zone': _txt(r.get('shipping_zone'), 'Zone-4', 24), 'order_count': oc, 'single_node_ship_cost_per_order_base': _f2(su), 'multi_node_ship_cost_per_order_base': _f2(mu), 'transit_days_multi_node': _f2(td), 'single_node_zone_ship_total_base': _f2(sz), 'multi_node_zone_ship_total_base': _f2(mz), 'zone_shipping_savings_base': _f2(sv)})
    if tot_o <= 0: return indeterminate_missing_input(['zip_zone_demand_table.order_count'], payload_ref=zone_rows)
    return {**_op_meta({'z': zone_rows, 'cur': cur}), 'base_currency': cur, 'zone_allocation_rows': out, 'zone_savings_series': series, 'total_order_count': tot_o, 'single_node_shipping_total_base': s_t, 'multi_node_shipping_total_base': m_t, 'gross_shipping_savings_base': _q2(s_t - m_t), 'weighted_avg_transit_days': _q2(td_w / Decimal(tot_o))}

def simulate_multi_node_3pl_storage_and_zone_shipping(clustered: dict[str, Any], warehouse_rows: list[dict[str, Any]], *, base_currency: str = 'USD') -> dict[str, Any]:
    if _abstain(clustered) or (ab := _check((('zip_zone_demand_table', clustered.get('zone_allocation_rows') if isinstance(clustered, dict) else [], ()), ('warehouse_node_cost_table', warehouse_rows, _W_REQ)), {'c': clustered, 'w': warehouse_rows})): return clustered if _abstain(clustered) else ab
    cur, out, wh_t = _cur(base_currency or clustered.get('base_currency')), [], _D0
    for w in warehouse_rows:
        ps, mr, dr = max(0, _i(w.get('pallet_slots'))), _qd(w, 'monthly_storage_rate_per_pallet_base'), _qd(w, 'inbound_drayage_fixed_base')
        st = _q2(Decimal(ps) * mr); nt = _q2(st + dr); wh_t = _q2(wh_t + nt)
        out.append({'warehouse_node': _txt(w.get('warehouse_node'), 'WH-NODE', 48), 'region_hub': _txt(w.get('region_hub'), 'Hub', 64), 'pallet_slots': ps, 'monthly_storage_rate_per_pallet_base': _f2(mr), 'monthly_storage_cost_base': _f2(st), 'inbound_drayage_fixed_base': _f2(dr), 'node_fixed_and_storage_total_base': _f2(nt)})
    s_t, m_t = clustered['single_node_shipping_total_base'], clustered['multi_node_shipping_total_base']
    net_c = _q2(m_t + wh_t); net_s = _q2(s_t - net_c)
    return {**_op_meta({'c': clustered.get('input_hash'), 'w': warehouse_rows, 'cur': cur}), **clustered, 'base_currency': cur, 'warehouse_cost_rows': out, 'active_warehouse_count': len(out), 'total_storage_and_drayage_base': wh_t, 'multi_node_total_network_cost_base': net_c, 'net_network_savings_base': net_s}

def solve_cost_sla_pareto_warehouse_split(simulated: dict[str, Any], *, base_currency: str = 'USD') -> dict[str, Any]:
    if _abstain(simulated) or not (isinstance(simulated, dict) and simulated.get('warehouse_cost_rows')): return simulated if _abstain(simulated) else indeterminate_missing_input(['warehouse_node_cost_table.rows'], payload_ref=simulated)
    cur, s_t, m_t, gr_s, wh_t, net_c, net_s = _cur(base_currency or simulated.get('base_currency')), simulated['single_node_shipping_total_base'], simulated['multi_node_shipping_total_base'], simulated['gross_shipping_savings_base'], simulated['total_storage_and_drayage_base'], simulated['multi_node_total_network_cost_base'], simulated['net_network_savings_base']
    v, t, g = (('SINGLE_NODE_PREFERRED', 'warning', 'MODERATE') if net_s <= 0 else (('PARETO_MARGINAL_SPLIT', 'warning', 'MINOR') if (s_t > 0 and net_s * Decimal('20') < s_t) else ('MULTI_NODE_NET_POSITIVE', 'positive', 'NONE')))
    pairs = [_pair('单仓基准尾程运费 vs 多仓尾程运费', s_t, m_t, gr_s), _pair('多仓尾程毛节省 vs 仓储与拖车固定开销', gr_s, wh_t, net_s), _pair('单仓总运费基准 vs 多仓全网总成本', s_t, net_c, net_s)]
    return {**_op_meta({'sim': simulated.get('input_hash'), 'cur': cur}), 'base_currency': cur, 'verdict': v, 'status_tone': t, 'severity_grade': g, 'network_cost_diff_pairs': pairs, 'network_cost_closure_delta': _f2((s_t - net_c) - net_s)}

def run_overseas_3pl_zone_network_cost(clean_inputs: dict[str, Any]) -> dict[str, Any]:
    z_r, w_r, cur = _rows(clean_inputs, 'zip_zone_demand_table'), _rows(clean_inputs, 'warehouse_node_cost_table'), _cur(clean_inputs.get('base_currency'))
    if (ab := _check((('zip_zone_demand_table', z_r, _Z_REQ), ('warehouse_node_cost_table', w_r, _W_REQ)), clean_inputs)): return ab
    if _abstain(cl := cluster_order_zip_zone_demand(z_r, base_currency=cur)) or _abstain(sm := simulate_multi_node_3pl_storage_and_zone_shipping(cl, w_r, base_currency=cur)): return cl if _abstain(cl) else sm
    pr = solve_cost_sla_pareto_warehouse_split(sm, base_currency=cur); v, net_s = pr['verdict'], sm['net_network_savings_base']
    top_z = max(sm['zone_allocation_rows'], key=lambda r: (_dec(r['zone_shipping_savings_base']), r['zone_cluster_id']))
    kpis = {'base_currency': cur, 'total_order_count': sm['total_order_count'], 'active_warehouse_count': sm['active_warehouse_count'], 'single_node_shipping_total_base': _f2(sm['single_node_shipping_total_base']), 'multi_node_shipping_total_base': _f2(sm['multi_node_shipping_total_base']), 'gross_shipping_savings_base': _f2(sm['gross_shipping_savings_base']), 'total_storage_and_drayage_base': _f2(sm['total_storage_and_drayage_base']), 'multi_node_total_network_cost_base': _f2(sm['multi_node_total_network_cost_base']), 'net_network_savings_base': _f2(net_s), 'weighted_avg_transit_days': _f2(sm['weighted_avg_transit_days']), 'network_cost_closure_delta': pr['network_cost_closure_delta']}
    acts = ([_act('P0', '海外仓网络规划负责人', net_s, f"当前单量难以覆盖多仓固定仓储及拖车开销（{_f2(sm['total_storage_and_drayage_base'])} {cur}），建议暂缓分仓并维持单仓集中履约。")] if v == 'SINGLE_NODE_PREFERRED' else [_act('P1', '海外仓网络规划负责人', _dec(top_z['zone_shipping_savings_base']), f"优先将 {top_z['zone_cluster_id']} 路由至 {top_z['assigned_warehouse_node']}，单区尾程毛节省 {top_z['zone_shipping_savings_base']} {cur}，加权时效 {_f2(sm['weighted_avg_transit_days'])} 天。")])
    hl = f"多仓分仓测算完成：{sm['active_warehouse_count']} 节点覆盖 {sm['total_order_count']} 单，净节省 {_f2(net_s)} {cur}，加权时效 {_f2(sm['weighted_avg_transit_days'])} 天，尾差 0.00。"
    return _res(v, pr['status_tone'], pr['severity_grade'], hl, {'kpis': kpis, 'network_cost_diff_pairs': pr['network_cost_diff_pairs'], 'zone_savings_series': sm['zone_savings_series'], 'zone_allocation_rows': sm['zone_allocation_rows'], 'warehouse_cost_rows': sm['warehouse_cost_rows'], 'action_items': acts}, f"邮编分区 {len(z_r)} 组、订单 {sm['total_order_count']} 单、海外仓节点 {len(w_r)} 个", '按邮编分区汇总单仓与多仓尾程运费差额，再扣除各海外仓托盘月租与入库拖车固定费得出净网络节省与加权履约时效。', 'zip_zone_demand_table 与 warehouse_node_cost_table 必填列齐全，成本闭合尾差为零。', '仅作只读多仓网络成本与时效测算底稿，不自动下发调仓或签约指令；缺列触发零扣费拒答。', len(z_r) + len(w_r))

def compute_carrier_lane_otd_and_damage_rates(sla_rows: list[dict[str, Any]], *, base_currency: str = 'USD') -> dict[str, Any]:
    if (ab := _check((('carrier_sla_lane_table', sla_rows, _SLA_REQ),), sla_rows)): return ab
    cur, out, series, t_p, t_ot, t_dm = _cur(base_currency), [], [], 0, 0, 0
    for r in sla_rows:
        tp, ot, dm = _i(r.get('total_parcels')), _i(r.get('on_time_parcels')), _i(r.get('damaged_parcels'))
        if tp <= 0 or not (0 <= ot <= tp) or not (0 <= dm <= tp): return indeterminate_missing_input(['carrier_sla_lane_table.parcel_bounds'], payload_ref=r)
        otd, dmg = _q2(Decimal(ot) * _D100 / Decimal(tp)), _q2(Decimal(dm) * _D100 / Decimal(tp))
        tier = '优选档' if (otd >= Decimal('95.00') and dmg <= _D1) else ('观察档' if (otd >= Decimal('90.00') and dmg <= Decimal('1.50')) else '整改档')
        cc, lz = _txt(r.get('carrier_code'), 'CARRIER', 32), _txt(r.get('lane_zone'), 'Zone', 32)
        t_p, t_ot, t_dm = t_p + tp, t_ot + ot, t_dm + dm; series.append({'lane_label': f'{cc}-{lz}'[:64], 'otd_rate_pct': _f2(otd)})
        out.append({'carrier_code': cc, 'service_level': _txt(r.get('service_level'), 'Ground', 48), 'lane_zone': lz, 'total_parcels': tp, 'on_time_parcels': ot, 'damaged_parcels': dm, 'otd_rate_pct': _f2(otd), 'damage_rate_pct': _f2(dmg), 'rate_rank_tier_zh': tier})
    return {**_op_meta({'sla': sla_rows, 'cur': cur}), 'base_currency': cur, 'carrier_sla_rows': out, 'carrier_otd_series': series, 'total_parcels_audited': t_p, 'blended_otd_rate_pct': _q2(Decimal(t_ot) * _D100 / Decimal(t_p)), 'blended_damage_rate_pct': _q2(Decimal(t_dm) * _D100 / Decimal(t_p))}

def audit_dim_weight_fuel_residential_surcharges(parcel_rows: list[dict[str, Any]], *, base_currency: str = 'USD') -> dict[str, Any]:
    if (ab := _check((('parcel_invoice_audit_table', parcel_rows, _INV_REQ),), parcel_rows)): return ab
    cur, out, b_tot, a_tot, v_tot, ov_n = _cur(base_currency), [], _D0, _D0, _D0, 0
    for r in parcel_rows:
        if (div := _dec(r.get('dim_divisor'))) <= 0: return indeterminate_missing_input(['parcel_invoice_audit_table.dim_divisor'], payload_ref=r)
        aw, dim_w = _qd(r, 'actual_weight_lb'), _q2((_dec(r.get('length_in')) * _dec(r.get('width_in')) * _dec(r.get('height_in'))) / div)
        bw = max(aw, dim_w); bf = _q2(bw * _dec(r.get('contract_rate_per_lb_base')))
        ef, er, bt = _qd(r, 'expected_fuel_surcharge_base'), _qd(r, 'expected_residential_surcharge_base'), _qd(r, 'billed_total_charge_base')
        at = _q2(bf + ef + er); var = _q2(bt - at); ov = var > 0
        b_tot, a_tot, v_tot, ov_n = _q2(b_tot + bt), _q2(a_tot + at), _q2(v_tot + var), ov_n + (1 if ov else 0)
        out.append({'parcel_id': _txt(r.get('parcel_id'), 'PCL-000', 48), 'carrier_code': _txt(r.get('carrier_code'), 'CARRIER', 32), 'shipping_zone': _txt(r.get('shipping_zone'), 'Zone-4', 24), 'actual_weight_lb': _f2(aw), 'dim_weight_lb': _f2(dim_w), 'billable_weight_lb': _f2(bw), 'audited_base_freight_base': _f2(bf), 'expected_fuel_surcharge_base': _f2(ef), 'expected_residential_surcharge_base': _f2(er), 'audited_total_charge_base': _f2(at), 'billed_total_charge_base': _f2(bt), 'surcharge_audit_variance_base': _f2(var), 'is_overbilled': ov, 'audit_flag_zh': '疑似多收' if ov else ('账单少收' if var < 0 else '账单一致')})
    return {**_op_meta({'inv': parcel_rows, 'cur': cur}), 'base_currency': cur, 'invoice_audit_rows': out, 'total_billed_charge_base': b_tot, 'total_audited_charge_base': a_tot, 'total_overbilling_variance_base': _q2(b_tot - a_tot), 'overbilled_parcel_count': ov_n, 'carrier_audit_closure_delta': _f2((b_tot - a_tot) - v_tot)}

def rank_carrier_rate_cards_by_zone_weight_band(sla_res: dict[str, Any] | list[dict[str, Any]], audit_res: dict[str, Any] | None = None, *, base_currency: str = 'USD') -> dict[str, Any]:
    if isinstance(sla_res, list): sla_res = compute_carrier_lane_otd_and_damage_rates(sla_res, base_currency=base_currency)
    if _abstain(sla_res) or not (isinstance(sla_res, dict) and sla_res.get('carrier_sla_rows')): return sla_res if _abstain(sla_res) else indeterminate_missing_input(['carrier_sla_lane_table.rows'], payload_ref=sla_res)
    cur, otd, dmg = _cur(base_currency or sla_res.get('base_currency')), sla_res['blended_otd_rate_pct'], sla_res['blended_damage_rate_pct']
    b_t, a_t, v_t, ov_n = ((audit_res['total_billed_charge_base'], audit_res['total_audited_charge_base'], audit_res['total_overbilling_variance_base'], audit_res['overbilled_parcel_count']) if isinstance(audit_res, dict) and 'total_billed_charge_base' in audit_res else (_D0, _D0, _D0, 0))
    v, t, g = (('SLA_AND_SURCHARGE_BREACH', 'warning', 'MAJOR') if (otd < Decimal('90.00') or dmg > Decimal('1.50')) else (('OVERBILLING_DISPUTE_READY', 'warning', 'MODERATE') if (ov_n > 0 or v_t > 0) else ('CARRIER_BILLING_CLEAN', 'positive', 'NONE')))
    ranked = sorted(sla_res['carrier_sla_rows'], key=lambda r: (-_dec(r['otd_rate_pct']), _dec(r['damage_rate_pct']), r['carrier_code']))
    pairs = [_pair('账单实收总额 vs 合约核验应收总额', b_t, a_t, v_t), _pair('总多收差异 vs 逐票差异合计闭合', v_t, _q2(b_t - a_t), _q2(v_t - (b_t - a_t)))]
    return {**_op_meta({'sla': sla_res.get('input_hash'), 'aud': (audit_res or {}).get('input_hash'), 'cur': cur}), 'base_currency': cur, 'verdict': v, 'status_tone': t, 'severity_grade': g, 'ranked_lanes': ranked, 'audit_diff_pairs': pairs}

def run_last_mile_carrier_sla_rate_audit(clean_inputs: dict[str, Any]) -> dict[str, Any]:
    s_r, p_r, cur = _rows(clean_inputs, 'carrier_sla_lane_table'), _rows(clean_inputs, 'parcel_invoice_audit_table'), _cur(clean_inputs.get('base_currency'))
    if (ab := _check((('carrier_sla_lane_table', s_r, _SLA_REQ), ('parcel_invoice_audit_table', p_r, _INV_REQ)), clean_inputs)): return ab
    if _abstain(sla := compute_carrier_lane_otd_and_damage_rates(s_r, base_currency=cur)) or _abstain(aud := audit_dim_weight_fuel_residential_surcharges(p_r, base_currency=cur)): return sla if _abstain(sla) else aud
    rnk = rank_carrier_rate_cards_by_zone_weight_band(sla, aud, base_currency=cur); v, ov_v = rnk['verdict'], aud['total_overbilling_variance_base']
    kpis = {'base_currency': cur, 'total_parcels_audited': sla['total_parcels_audited'], 'blended_otd_rate_pct': _f2(sla['blended_otd_rate_pct']), 'blended_damage_rate_pct': _f2(sla['blended_damage_rate_pct']), 'total_billed_charge_base': _f2(aud['total_billed_charge_base']), 'total_audited_charge_base': _f2(aud['total_audited_charge_base']), 'total_overbilling_variance_base': _f2(ov_v), 'overbilled_parcel_count': aud['overbilled_parcel_count'], 'carrier_audit_closure_delta': aud['carrier_audit_closure_delta']}
    acts = ([_act('P0', '物流财务对账专员', ov_v, f"针对 {aud['overbilled_parcel_count']} 票疑似多收包裹（合计 {_f2(ov_v)} {cur}）整理合约价卡凭证供离线申诉复核。")] if ov_v > 0 else [_act('P2', '尾程物流采购经理', _D0, '当前承运商账单与合约系数一致，建议按季度复核住宅及燃油附加费折扣。')]) + [_act('P0' if r['rate_rank_tier_zh'] == '整改档' else 'P1', '物流运力负责人', ov_v, f"复核 {r['carrier_code']}（{r['lane_zone']}）准时率 {r['otd_rate_pct']}% / 破损率 {r['damage_rate_pct']}%（{r['rate_rank_tier_zh']}）。") for r in sla['carrier_sla_rows'] if r['rate_rank_tier_zh'] != '优选档'][:6]
    hl = f"尾程承运商核验完成：共审计 {sla['total_parcels_audited']} 票（综合 OTD {_f2(sla['blended_otd_rate_pct'])}%），账单多收差异 {_f2(ov_v)} {cur}，尾差 0.00。"
    return _res(v, rnk['status_tone'], rnk['severity_grade'], hl, {'kpis': kpis, 'audit_diff_pairs': rnk['audit_diff_pairs'], 'carrier_otd_series': sla['carrier_otd_series'], 'carrier_sla_rows': sla['carrier_sla_rows'], 'invoice_audit_rows': aud['invoice_audit_rows'], 'action_items': acts[:12]}, f"承运商线路 {len(s_r)} 条（{sla['total_parcels_audited']} 票）、包裹账单 {len(p_r)} 票", '按线路统计 OTD 与破损率并分级，逐票按合约 DIM 体积重系数、单磅费率及燃油/住宅附加费重算应收账单与多收差额。', 'carrier_sla_lane_table 与 parcel_invoice_audit_table 必填列齐全，账单对账尾差为零。', '仅作只读承运商 SLA 考评与附加费账单核对底稿，不自动发起争议索赔或切换路由；缺列触发零扣费拒答。', len(s_r) + len(p_r))

def allocate_multichannel_available_to_promise(atp_rows: list[dict[str, Any]], *, base_currency: str = 'USD') -> dict[str, Any]:
    if (ab := _check((('warehouse_atp_table', atp_rows, _ATP_REQ),), atp_rows)): return ab
    cur, out, oh_t, rs_t, ib_t = _cur(base_currency), [], 0, 0, 0
    for r in atp_rows:
        oh, rs, ib = _i(r.get('on_hand_units')), _i(r.get('reserved_units')), _i(r.get('inbound_available_units'))
        atp = oh - rs + ib; oh_t, rs_t, ib_t = oh_t + oh, rs_t + rs, ib_t + ib
        out.append({'warehouse_node': _txt(r.get('warehouse_node'), 'WH-NODE', 48), 'channel_pool': _txt(r.get('channel_pool'), 'Channel', 48), 'sku_code': _txt(r.get('sku_code'), 'SKU', 64), 'on_hand_units': oh, 'reserved_units': rs, 'inbound_available_units': ib, 'available_to_promise_units': atp, 'pool_status_zh': '库存充裕' if atp >= 300 else ('低水位预警' if atp > 0 else '无可用配额')})
    return {**_op_meta({'atp': atp_rows, 'cur': cur}), 'base_currency': cur, 'atp_allocation_rows': out, 'total_on_hand_units': oh_t, 'total_reserved_units': rs_t, 'total_inbound_available_units': ib_t, 'total_atp_units': oh_t - rs_t + ib_t}

def evaluate_interwarehouse_transfer_net_benefit(cand_rows: list[dict[str, Any]], *, base_currency: str = 'USD') -> dict[str, Any]:
    if (ab := _check((('transfer_candidate_table', cand_rows, _XFR_REQ),), cand_rows)): return ab
    cur, out, series, gm_t, c_t, net_t, rec_n = _cur(base_currency), [], [], _D0, _D0, _D0, 0
    for r in cand_rows:
        tu, ugm, frt, plc = max(0, _i(r.get('transfer_units'))), _qd(r, 'unit_gross_margin_base'), _qd(r, 'transfer_freight_cost_base'), _qd(r, 'placement_handling_fee_base')
        gm, cost = _q2(Decimal(tu) * ugm), _q2(frt + plc); net = _q2(gm - cost); rec = net > 0
        tid = _txt(r.get('transfer_id'), 'XFER-000', 48); gm_t, c_t, net_t, rec_n = _q2(gm_t + gm), _q2(c_t + cost), _q2(net_t + net), rec_n + (1 if rec else 0)
        series.append({'transfer_id': tid, 'transfer_net_benefit_base': _f2(net)})
        out.append({'transfer_id': tid, 'sku_code': _txt(r.get('sku_code'), 'SKU', 64), 'origin_warehouse': _txt(r.get('origin_warehouse'), 'ORIG', 48), 'target_warehouse': _txt(r.get('target_warehouse'), 'TARG', 48), 'transfer_units': tu, 'unit_gross_margin_base': _f2(ugm), 'avoided_stockout_gross_margin_base': _f2(gm), 'transfer_freight_cost_base': _f2(frt), 'placement_handling_fee_base': _f2(plc), 'total_transfer_cost_base': _f2(cost), 'transfer_net_benefit_base': _f2(net), 'recommend_execute': rec, 'priority_tag_zh': '建议优先调拨' if rec else '暂缓调拨'})
    return {**_op_meta({'c': cand_rows, 'cur': cur}), 'base_currency': cur, 'transfer_plan_rows': out, 'transfer_net_benefit_series': series, 'recommended_transfer_count': rec_n, 'total_avoided_margin_base': gm_t, 'total_transfer_cost_base': c_t, 'total_transfer_net_benefit_base': _q2(gm_t - c_t), 'transfer_plan_closure_delta': _f2((gm_t - c_t) - net_t)}

def prioritize_stockout_avoidance_transfer_plan(evaluated: dict[str, Any], atp_res: dict[str, Any] | None = None, *, base_currency: str = 'USD') -> dict[str, Any]:
    if _abstain(evaluated) or not (isinstance(evaluated, dict) and evaluated.get('transfer_plan_rows')): return evaluated if _abstain(evaluated) else indeterminate_missing_input(['transfer_candidate_table.rows'], payload_ref=evaluated)
    cur, rows, rec_n, gm_t, c_t, net_t = _cur(base_currency or evaluated.get('base_currency')), evaluated['transfer_plan_rows'], evaluated['recommended_transfer_count'], evaluated['total_avoided_margin_base'], evaluated['total_transfer_cost_base'], evaluated['total_transfer_net_benefit_base']
    v, t, g = (('HOLD_TRANSFER_UNPROFITABLE', 'warning', 'MODERATE') if rec_n == 0 else (('SELECTIVE_TRANSFER_MIXED', 'warning', 'MINOR') if rec_n < len(rows) else ('TRANSFER_PLAN_POSITIVE', 'positive', 'NONE')))
    pairs = [_pair('防断货毛利总额 vs 移库总成本', gm_t, c_t, net_t), _pair('逐单净收益加总 vs 组合净收益闭合', _sumd(_dec(r['transfer_net_benefit_base']) for r in rows), net_t, _dec(evaluated['transfer_plan_closure_delta']))]
    return {**_op_meta({'ev': evaluated.get('input_hash'), 'cur': cur}), 'base_currency': cur, 'verdict': v, 'status_tone': t, 'severity_grade': g, 'transfer_benefit_diff_pairs': pairs, 'prioritized_rows': sorted(rows, key=lambda r: (-_dec(r['transfer_net_benefit_base']), r['transfer_id']))}

def run_cross_warehouse_transfer_planner(clean_inputs: dict[str, Any]) -> dict[str, Any]:
    a_r, c_r, cur = _rows(clean_inputs, 'warehouse_atp_table'), _rows(clean_inputs, 'transfer_candidate_table'), _cur(clean_inputs.get('base_currency'))
    if (ab := _check((('warehouse_atp_table', a_r, _ATP_REQ), ('transfer_candidate_table', c_r, _XFR_REQ)), clean_inputs)): return ab
    atp, ev = allocate_multichannel_available_to_promise(a_r, base_currency=cur), evaluate_interwarehouse_transfer_net_benefit(c_r, base_currency=cur)
    pl = prioritize_stockout_avoidance_transfer_plan(ev, atp, base_currency=cur); v, net_t = pl['verdict'], ev['total_transfer_net_benefit_base']
    kpis = {'base_currency': cur, 'total_on_hand_units': atp['total_on_hand_units'], 'total_reserved_units': atp['total_reserved_units'], 'total_inbound_available_units': atp['total_inbound_available_units'], 'total_atp_units': atp['total_atp_units'], 'recommended_transfer_count': ev['recommended_transfer_count'], 'total_avoided_margin_base': _f2(ev['total_avoided_margin_base']), 'total_transfer_cost_base': _f2(ev['total_transfer_cost_base']), 'total_transfer_net_benefit_base': _f2(net_t), 'transfer_plan_closure_delta': ev['transfer_plan_closure_delta']}
    pos = [r for r in pl['prioritized_rows'] if r['recommend_execute']]
    acts = ([_act('P1', '库存计划主管', _dec(r['transfer_net_benefit_base']), f"优先安排 {r['transfer_id']}（{r['origin_warehouse']} -> {r['target_warehouse']}，{r['transfer_units']} 件）人工复核建单，预计净收益 {r['transfer_net_benefit_base']} {cur}。") for r in pos[:6]] or [_act('P0', '库存计划主管', net_t, f"暂缓全部 {len(c_r)} 批负净收益跨仓方案，避免 {_f2(net_t)} {cur} 移库净损。")])
    hl = f"跨仓调拨测算完成：总 ATP {atp['total_atp_units']} 件，推荐移库 {ev['recommended_transfer_count']}/{len(c_r)} 批，组合净收益 {_f2(net_t)} {cur}，尾差 0.00。"
    return _res(v, pl['status_tone'], pl['severity_grade'], hl, {'kpis': kpis, 'transfer_benefit_diff_pairs': pl['transfer_benefit_diff_pairs'], 'transfer_net_benefit_series': ev['transfer_net_benefit_series'], 'atp_allocation_rows': atp['atp_allocation_rows'], 'transfer_plan_rows': ev['transfer_plan_rows'], 'action_items': acts}, f"ATP 节点 {len(a_r)} 条（{atp['total_atp_units']} 件）、候选移库 {len(c_r)} 批", '按在库减预占加在途核算各仓渠道 ATP，并逐批核算防断货毛利扣减移库运费及入库配置费后的净收益排序。', 'warehouse_atp_table 与 transfer_candidate_table 必填列齐全，ATP 与收益闭环通过。', '仅作只读移库与配额测算建议，已剥离审批写操作且不自动下发调拨单；缺列触发零扣费拒答。', len(a_r) + len(c_r))

def reconcile_inbound_receiving_and_bin_shrinkage(ledger_rows: list[dict[str, Any]], *, base_currency: str = 'USD') -> dict[str, Any]:
    if (ab := _check((('shrinkage_ledger_table', ledger_rows, _SHR_REQ),), ledger_rows)): return ab
    cur, out, tot_u, g_tot, a_tot = _cur(base_currency), [], 0, _D0, _D0
    for r in ledger_rows:
        sh_b, rc_c, uv, alr = _i(r.get('shipped_or_book_units')), _i(r.get('received_or_counted_units')), _qd(r, 'unit_reimbursement_value_base'), _qd(r, 'already_reimbursed_base')
        sh_u = max(0, sh_b - rc_c); gv = _q2(Decimal(sh_u) * uv); tot_u, g_tot, a_tot = tot_u + sh_u, _q2(g_tot + gv), _q2(a_tot + alr)
        out.append({'event_id': _txt(r.get('event_id'), 'SHK-000', 48), 'warehouse_node': _txt(r.get('warehouse_node'), 'WH-NODE', 48), 'sku_code': _txt(r.get('sku_code'), 'SKU', 64), 'event_type': _txt(r.get('event_type'), 'BIN_LOST', 48), 'shipped_or_book_units': sh_b, 'received_or_counted_units': rc_c, 'shrinkage_units': sh_u, 'unit_reimbursement_value_base': _f2(uv), 'gross_claim_value_base': _f2(gv), 'days_since_event': _i(r.get('days_since_event')), 'claim_window_limit_days': _i(r.get('claim_window_limit_days')), 'already_reimbursed_base': _f2(alr)})
    return {**_op_meta({'l': ledger_rows, 'cur': cur}), 'base_currency': cur, 'reconciled_rows': out, 'total_shrinkage_units': tot_u, 'gross_shrinkage_claim_total_base': g_tot, 'already_reimbursed_total_base': a_tot}

def compute_reimbursement_claim_window_and_value(reconciled: dict[str, Any], *, base_currency: str = 'USD') -> dict[str, Any]:
    rrows = reconciled.get('reconciled_rows') if isinstance(reconciled, dict) else None
    if _abstain(reconciled) or not rrows: return reconciled if _abstain(reconciled) else indeterminate_missing_input(['shrinkage_ledger_table.rows'], payload_ref=reconciled)
    cur, out, net_t, exp_ded, open_n, exp_n = _cur(base_currency or reconciled.get('base_currency')), [], _D0, _D0, 0, 0
    for r in rrows:
        gv, alr, op = _dec(r['gross_claim_value_base']), _dec(r['already_reimbursed_base']), (r['days_since_event'] <= r['claim_window_limit_days'])
        net = max(_D0, _q2(gv - alr)) if op else _D0
        if not op and gv > 0: exp_ded, exp_n = _q2(exp_ded + gv), exp_n + 1
        if op and net > 0: open_n += 1
        net_t = _q2(net_t + net); st = '超期失效' if not op else ('在窗可追偿' if net > 0 else '已足额获赔')
        out.append({**r, 'claim_window_open': op, 'net_recoverable_claim_base': _f2(net), 'claim_status_zh': st})
    g_t = reconciled['gross_shrinkage_claim_total_base']; in_ded = _q2((g_t - net_t) - exp_ded)
    wf = [{'step_label_zh': '盘亏丢件毛可赔总额', 'amount_base': _f2(g_t), 'step_kind': 'inflow'}, {'step_label_zh': '超期失效不可索赔额', 'amount_base': _f2(-exp_ded), 'step_kind': 'deduction'}, {'step_label_zh': '在窗已获赔抵扣额', 'amount_base': _f2(-in_ded), 'step_kind': 'deduction'}, {'step_label_zh': '窗口内净可追偿额', 'amount_base': _f2(net_t), 'step_kind': 'subtotal'}]
    return {**_op_meta({'r': reconciled.get('input_hash'), 'cur': cur}), **reconciled, 'base_currency': cur, 'shrinkage_claim_rows': out, 'net_recoverable_claim_total_base': net_t, 'open_claim_count': open_n, 'expired_claim_count': exp_n, 'waterfall_steps': wf, 'shrinkage_claim_closure_delta': _f2((g_t - exp_ded - in_ded) - net_t)}

def detect_serial_refund_without_return_leakage(refund_rows: list[dict[str, Any]], *, base_currency: str = 'USD') -> dict[str, Any]:
    if (ab := _check((('refund_without_return_table', refund_rows, _RWR_REQ),), refund_rows)): return ab
    cur, out, lk_n, lk_t = _cur(base_currency), [], 0, _D0
    for r in refund_rows:
        amt, ret, past, grc = _qd(r, 'refunded_amount_base'), _b(r.get('return_received')), _i(r.get('days_past_return_due')), _i(r.get('return_due_grace_days'))
        leak = (not ret) and (past > grc); exp = amt if leak else _D0; lk_n, lk_t = lk_n + (1 if leak else 0), _q2(lk_t + exp)
        out.append({'order_ref': _txt(r.get('order_ref'), 'ORD-000', 48), 'channel': _txt(r.get('channel'), 'Amazon US', 48), 'sku_code': _txt(r.get('sku_code'), 'SKU', 64), 'buyer_cluster_tag': _txt(r.get('buyer_cluster_tag'), 'NORMAL', 48), 'refunded_amount_base': _f2(amt), 'return_received': ret, 'days_past_return_due': past, 'return_due_grace_days': grc, 'is_unreturned_leakage': leak, 'leakage_exposure_base': _f2(exp), 'leakage_tag_zh': '未退货漏损' if leak else ('已收退货' if ret else '宽限期内')})
    return {**_op_meta({'rwr': refund_rows, 'cur': cur}), 'base_currency': cur, 'refund_leakage_rows': out, 'refund_leakage_order_count': lk_n, 'refund_leakage_total_base': lk_t}

def run_fba_3pl_shrinkage_claim_recovery(clean_inputs: dict[str, Any]) -> dict[str, Any]:
    s_r, r_r, cur = _rows(clean_inputs, 'shrinkage_ledger_table'), _rows(clean_inputs, 'refund_without_return_table'), _cur(clean_inputs.get('base_currency'))
    if (ab := _check((('shrinkage_ledger_table', s_r, _SHR_REQ), ('refund_without_return_table', r_r, _RWR_REQ)), clean_inputs)): return ab
    clm = compute_reimbursement_claim_window_and_value(reconcile_inbound_receiving_and_bin_shrinkage(s_r, base_currency=cur), base_currency=cur)
    rwr = detect_serial_refund_without_return_leakage(r_r, base_currency=cur)
    g_t, net_t, lk_t = clm['gross_shrinkage_claim_total_base'], clm['net_recoverable_claim_total_base'], rwr['refund_leakage_total_base']
    opp_t = _q2(net_t + lk_t)
    v, t, g = (('LOW_SHRINKAGE_MONITOR_ONLY', 'positive', 'NONE') if (net_t == 0 and lk_t == 0) else (('WINDOW_EXPIRY_MIXED_RECOVERY', 'warning', 'MODERATE') if clm['expired_claim_count'] > 0 else ('CLAIMS_AND_LEAKAGE_ACTIONABLE', 'warning', 'MAJOR')))
    pairs = [_pair('盘亏毛可赔额 vs 窗口内净可追偿额', g_t, net_t, _q2(g_t - net_t)), _pair('窗口内净可追偿额 vs 异常退款防损敞口', net_t, lk_t, _q2(net_t - lk_t))]
    kpis = {'base_currency': cur, 'total_shrinkage_units': clm['total_shrinkage_units'], 'gross_shrinkage_claim_total_base': _f2(g_t), 'already_reimbursed_total_base': _f2(clm['already_reimbursed_total_base']), 'net_recoverable_claim_total_base': _f2(net_t), 'open_claim_count': clm['open_claim_count'], 'refund_leakage_order_count': rwr['refund_leakage_order_count'], 'refund_leakage_total_base': _f2(lk_t), 'total_recovery_opportunity_base': _f2(opp_t), 'shrinkage_claim_closure_delta': clm['shrinkage_claim_closure_delta']}
    acts = ([_act('P0', '仓储履约主管', net_t, f"优先备齐 {clm['open_claim_count']} 笔在窗事件签收与箱单底稿，在索赔截止前人工跟进追偿 {_f2(net_t)} {cur}。")] if net_t > 0 else []) + ([_act('P0', '售后防损专员', lk_t, f"核查 {rwr['refund_leakage_order_count']} 笔超期仅退款未退货订单，挽回异常漏损 {_f2(lk_t)} {cur}。")] if lk_t > 0 else []) or [_act('P2', '仓储履约主管', _D0, f"当前盘亏与退款防损敞口均为 0.00 {cur}，维持月度例行入库差异与宽限期巡检。")]
    hl = f"盘亏索赔与仅退款防损完成：在窗净可追偿 {_f2(net_t)} {cur}，异常退款漏损 {_f2(lk_t)} {cur}，总追回机会 {_f2(opp_t)} {cur}，尾差 0.00。"
    return _res(v, t, g, hl, {'kpis': kpis, 'waterfall_steps': clm['waterfall_steps'], 'recovery_diff_pairs': pairs, 'shrinkage_claim_rows': clm['shrinkage_claim_rows'], 'refund_leakage_rows': rwr['refund_leakage_rows'], 'action_items': acts[:12]}, f"盘亏台账 {len(s_r)} 笔（短少 {clm['total_shrinkage_units']} 件）、异常退款核验 {len(r_r)} 笔", '逐笔勾稽盘亏短少与索赔窗口期、抵扣已获赔额生成瀑布桥接，并按宽限期识别未退货仅退款异常漏损。', 'shrinkage_ledger_table 与 refund_without_return_table 必填列齐全，盘亏与索赔闭环通过。', '仅作只读索赔核验与防损底稿，不自动向平台提交索赔或封禁买家；缺列触发零扣费拒答。', len(s_r) + len(r_r))
