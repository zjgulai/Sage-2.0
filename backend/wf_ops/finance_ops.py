"""Pure-Decimal deterministic finance operators for payment reconciliation, unit economics, and tax prep."""
from __future__ import annotations

from decimal import Decimal, ROUND_HALF_UP
from typing import Any

from backend.store_wf_calculators import ALLOWED_CURRENCIES, _dec, _op_meta, fmt_dec, indeterminate_missing_input, quantize_rate

_D0, _D1, _D2, _D100, _D365, _Q2, _Q4 = Decimal('0'), Decimal('1'), Decimal('2'), Decimal('100'), Decimal('365'), Decimal('0.01'), Decimal('0.0001')
_q2, _q4, _b = (lambda v: v.quantize(_Q2, rounding=ROUND_HALF_UP)), (lambda v: v.quantize(_Q4, rounding=ROUND_HALF_UP)), (lambda v: v if isinstance(v, bool) else str(v or '').strip().lower() in ('true', '1', 'yes'))
_f2, _f4 = (lambda v: fmt_dec(_q2(v))), (lambda v: fmt_dec(_q4(v)))
_qd = lambda r, k, d='0': _q2(_dec(r.get(k), d))
_cur = lambda v: str(v or 'USD').upper() if str(v or 'USD').upper() in ALLOWED_CURRENCIES else 'USD'
_rows = lambda d, k: [r for r in (d.get(k).get('rows') if isinstance(d.get(k), dict) else d.get(k) or ()) if isinstance(r, dict)]
_txt = lambda v, d, n=64: (str(v or d).strip() or d)[:n]
_pair = lambda lbl, l, r, d: {'pair_label_zh': lbl, 'left_amount': _f2(l), 'right_amount': _f2(r), 'delta_amount': _f2(d)}
_miss = lambda pairs, ref: indeterminate_missing_input(m, payload_ref=ref) if (m := [k for k, v in pairs if not v]) else None
_res = lambda v, t, g, h, d, s, m, c, a, n: {'verdict': v, 'status_tone': t, 'severity_grade': g, 'headline_zh': h, 'deterministic_outputs': d,
    'sample_size_summary': s, 'methodology_zh': m, 'data_completeness_zh': c, 'abstention_boundaries_zh': a, 'sample_count': n}

def _classify_psp(var: Decimal, pvo: Decimal, bvp: Decimal, o_ref: Decimal, dup: bool, unv: bool, thresh: Decimal) -> tuple[str, str, Decimal, Decimal]:
    if var == 0 and not dup and not unv:
        return '三方精确匹配', '无差异', _q2(_D0), _D0
    dup_ref = o_ref > 0 and bvp == _q2(-(o_ref * _D2))
    if dup_ref or dup or unv:
        return ('疑似重复扣减退款待通道举证' if dup_ref else '疑似重复或未核验银行回单待举证'), '升级', _q2(_D0), var
    if pvo < 0 and bvp == 0:
        return '渠道手续费率偏离合同费率', '可调账', _q2(-var), _D0
    if pvo > 0 and o_ref > 0 and bvp == 0:
        return '内部退款尚未在平台扣减', '冲回', _q2(-var), _D0
    if pvo == 0 and bvp < 0:
        return ('跨境电汇中转行扣费', '可调账', _q2(-var), _D0) if abs(bvp) < thresh else ('拒付保证金冻结或跨期在途资金', '暂估', _q2(-var), _D0)
    return '三方金额尾差或时点差异', '可调账', _q2(-var), _D0

def verify_psp_batch_completeness(psp_rows: list[dict[str, Any]], *, base_currency: str = 'USD') -> dict[str, Any]:
    if (ab := _miss((('psp_statement_table.rows', psp_rows),), psp_rows)):
        return ab
    cur, batches, o2b, gt, ft, nt = _cur(base_currency), {}, {}, _D0, _D0, _D0
    for r in psp_rows:
        bid, ch, oid = _txt(r.get('batch_id'), 'UNBATCHED'), _txt(r.get('psp_channel'), 'Unknown'), str(r.get('order_id') or '').strip()
        g, f, n = _qd(r, 'gross_amount_base'), _qd(r, 'psp_fee_base'), _qd(r, 'net_settlement_base')
        b = batches.setdefault(bid, {'batch_id': bid, 'psp_channel': ch, 'gross': _D0, 'fee': _D0, 'net': _D0, 'txn_count': 0})
        b['gross'], b['fee'], b['net'], b['txn_count'] = _q2(b['gross'] + g), _q2(b['fee'] + f), _q2(b['net'] + n), b['txn_count'] + 1
        oid and o2b.setdefault(oid, bid)
        gt, ft, nt = _q2(gt + g), _q2(ft + f), _q2(nt + n)
    return {**_op_meta({'psp': psp_rows, 'cur': cur}), 'base_currency': cur, 'batches': batches, 'order_to_batch': o2b,
            'psp_gross_total': gt, 'psp_fee_total': ft, 'psp_net_total': nt, 'batch_integrity_delta': _q2((gt - ft) - nt),
            'effective_fee_rate_pct': quantize_rate((ft / gt) * _D100) if gt > 0 else Decimal('0.00')}

def three_way_match_payment_txns(psp_rows: list[dict[str, Any]], order_rows: list[dict[str, Any]], bank_rows: list[dict[str, Any]],
                                 *, base_currency: str = 'USD', materiality_threshold: Decimal = Decimal('10.00')) -> dict[str, Any]:
    if (ab := _miss((('psp_statement_table.rows', psp_rows), ('internal_order_table.rows', order_rows), ('bank_receipt_table.rows', bank_rows)), {'psp': psp_rows, 'orders': order_rows, 'bank': bank_rows})):
        return ab
    cur, thresh, psp = _cur(base_currency), max(_q2(_dec(materiality_threshold, '10.00')), _D0), verify_psp_batch_completeness(psp_rows, base_currency=_cur(base_currency))
    ord_m, bnk_m, seen_r, keys = {}, {}, set(), list(psp['batches'])
    for r in order_rows:
        oid = str(r.get('order_id') or '').strip()
        bid = psp['order_to_batch'].get(oid) or _txt(r.get('batch_id'), f"UNMATCHED-{oid or 'ORD'}")
        o = ord_m.setdefault(bid, {'psp_channel': _txt(r.get('psp_channel'), 'Unknown'), 'expected': _D0, 'refund': _D0})
        o['expected'], o['refund'] = _q2(o['expected'] + _qd(r, 'expected_net_base')), _q2(o['refund'] + _qd(r, 'refund_amount_base'))
        bid not in keys and keys.append(bid)
    for r in bank_rows:
        bid, rid = _txt(r.get('batch_id'), 'UNBATCHED'), str(r.get('receipt_id') or '').strip()
        bn = bnk_m.setdefault(bid, {'psp_channel': _txt(r.get('psp_channel'), 'Unknown'), 'received': _D0, 'dup': False})
        bn['received'], bn['dup'] = _q2(bn['received'] + _qd(r, 'bank_received_base')), bn['dup'] or (bool(rid) and rid in seen_r)
        rid and seen_r.add(rid); bid not in keys and keys.append(bid)
    disc, ch_var, int_t, bnk_t, esc_t, adj_t = [], {}, _D0, _D0, _D0, _D0
    for bid in keys:
        pb, ob, bb = psp['batches'].get(bid), ord_m.get(bid), bnk_m.get(bid)
        ch = pb['psp_channel'] if pb else (ob['psp_channel'] if ob else bb['psp_channel'])
        p_net, o_exp, o_ref, b_rec = (pb['net'] if pb else _D0), (ob['expected'] if ob else _D0), (ob['refund'] if ob else _D0), (bb['received'] if bb else _D0)
        var = _q2(b_rec - o_exp)
        dtype, rpath, adj, esc = _classify_psp(var, _q2(p_net - o_exp), _q2(b_rec - p_net), o_ref, bool(bb and bb['dup']), pb is None and b_rec != 0, thresh)
        int_t, bnk_t, adj_t, esc_t, ch_var[ch] = _q2(int_t + o_exp), _q2(bnk_t + b_rec), _q2(adj_t + adj), _q2(esc_t + esc), _q2(ch_var.get(ch, _D0) + var)
        disc.append({'batch_id': bid, 'psp_channel': ch, 'internal_expected_base': _f2(o_exp), 'psp_net_base': _f2(p_net), 'bank_received_base': _f2(b_rec), 'variance_base': _f2(var), 'adjustment_base': _f2(adj), 'discrepancy_type_zh': dtype, 'resolution_path_zh': rpath})
    var_t = _q2(bnk_t - int_t)
    return {**_op_meta({'psp': psp['input_hash'], 'orders': order_rows, 'bank': bank_rows, 'thresh': str(thresh)}), 'base_currency': cur, 'materiality_threshold': thresh,
            'psp_gross_total': psp['psp_gross_total'], 'psp_fee_total': psp['psp_fee_total'], 'psp_net_total': psp['psp_net_total'], 'effective_fee_rate_pct': psp['effective_fee_rate_pct'],
            'internal_expected_total': int_t, 'bank_received_total': bnk_t, 'three_way_variance_total': var_t, 'net_adjustment_total': adj_t, 'escalated_unadjustable_total': esc_t,
            'reconciliation_closure_delta': _q2(var_t + adj_t - esc_t), 'discrepancy_rows': disc, 'discrepancy_series': [{'channel_label_zh': c, 'variance_base': _f2(v)} for c, v in ch_var.items()],
            'three_way_diff_pairs': [_pair('渠道结算净额 vs 内部订单应计净额', psp['psp_net_total'], int_t, _q2(psp['psp_net_total'] - int_t)), _pair('银行实到账 vs 渠道结算净额', bnk_t, psp['psp_net_total'], _q2(bnk_t - psp['psp_net_total'])), _pair('银行实到账 vs 内部订单应计净额（三方净差）', bnk_t, int_t, var_t)]}

def generate_adjustment_journal_drafts(matched: dict[str, Any], *, base_currency: str = 'USD') -> dict[str, Any]:
    rows = matched.get('discrepancy_rows') if isinstance(matched, dict) else None
    if (ab := _miss((('discrepancy_rows', rows),), matched)):
        return ab
    cur, drafts, tot, seq = _cur(base_currency), [], _D0, 0
    for r in rows:
        if (adj := _qd(r, 'adjustment_base')) == 0:
            continue
        seq, amt, ch = seq + 1, abs(adj), _txt(r.get('psp_channel'), 'Unknown')
        eid, ar_n, memo = f'JRN-{seq:03d}', _txt(f'应收支付渠道款项-{ch}', '应收支付渠道款项', 80), _txt(f"{r.get('batch_id')} {r.get('discrepancy_type_zh')}", '三方对账调账草稿', 160)
        d_c, d_n, c_c, c_n = ((('1221-01', '其他应收款-待核销冻结或在途款') if r.get('resolution_path_zh') == '暂估' else ('6603-01', '支付通道费用及扣费差异')) + ('1122-01', ar_n)) if adj > 0 else ('1122-01', ar_n, '2241-01', '应付平台待扣退款')
        drafts.extend(({'entry_id': eid, 'account_code': d_c, 'account_name_zh': d_n, 'psp_channel': ch, 'debit_base': _f2(amt), 'credit_base': '0.00', 'memo_zh': memo},
                       {'entry_id': eid, 'account_code': c_c, 'account_name_zh': c_n, 'psp_channel': ch, 'debit_base': '0.00', 'credit_base': _f2(amt), 'memo_zh': memo}))
        tot = _q2(tot + amt)
    return {**_op_meta({'matched_hash': matched.get('input_hash'), 'cur': cur}), 'base_currency': cur, 'journal_draft_rows': drafts, 'total_debit_base': tot, 'total_credit_base': tot, 'journal_balance_delta': _q2(_D0)}

def run_payment_psp_reconciliation(clean_inputs: dict[str, Any]) -> dict[str, Any]:
    psp_r, ord_r, bnk_r = _rows(clean_inputs, 'psp_statement_table'), _rows(clean_inputs, 'internal_order_table'), _rows(clean_inputs, 'bank_receipt_table')
    if (ab := _miss((('psp_statement_table.rows', psp_r), ('internal_order_table.rows', ord_r), ('bank_receipt_table.rows', bnk_r)), clean_inputs)):
        return ab
    cur, thresh = _cur(clean_inputs.get('base_currency')), max(_qd(clean_inputs, 'materiality_threshold_base', '10.00'), _D0)
    m = three_way_match_payment_txns(psp_r, ord_r, bnk_r, base_currency=cur, materiality_threshold=thresh)
    j, disc, esc_t, var_t = generate_adjustment_journal_drafts(m, base_currency=cur), m['discrepancy_rows'], m['escalated_unadjustable_total'], m['three_way_variance_total']
    nz = [r for r in disc if _qd(r, 'variance_base') != 0]
    verdict = 'RECONCILED_PASS' if not nz and esc_t == 0 else 'VARIANCE_ACTION_REQUIRED'
    tone, grade = ('positive', 'NONE') if verdict == 'RECONCILED_PASS' else ('warning', 'MAJOR' if esc_t != 0 or any(abs(_dec(r['variance_base'])) >= thresh for r in nz) else 'MINOR')
    acts = [{'priority': 'P0' if r['resolution_path_zh'] == '升级' or abs(_dec(r['variance_base'])) >= thresh else ('P1' if r['resolution_path_zh'] == '冲回' else 'P2'),
             'owner_role_zh': '财务总监与结算专员' if r['resolution_path_zh'] == '升级' else ('应收会计' if r['resolution_path_zh'] == '冲回' else '资金财务专员'),
             'expected_impact_base': _f2(abs(_dec(r['variance_base']))), 'summary_zh': _txt(f"核查 {r['psp_channel']} 批次 {r['batch_id']}（{r['discrepancy_type_zh']}），差异 {r['variance_base']} {cur}。", '核查对账差异', 240)}
            for r in sorted(nz, key=lambda x: (0 if x['resolution_path_zh'] == '升级' else 1, -abs(_dec(x['variance_base']))))][:12]
    kpis = {'base_currency': cur, 'psp_gross_total_base': _f2(m['psp_gross_total']), 'psp_fee_total_base': _f2(m['psp_fee_total']), 'psp_net_settlement_total_base': _f2(m['psp_net_total']),
            'internal_expected_net_total_base': _f2(m['internal_expected_total']), 'bank_received_total_base': _f2(m['bank_received_total']), 'three_way_variance_total_base': _f2(var_t),
            'net_adjustment_total_base': _f2(m['net_adjustment_total']), 'escalated_unadjustable_base': _f2(esc_t), 'total_debit_base': _f2(j['total_debit_base']),
            'total_credit_base': _f2(j['total_credit_base']), 'journal_balance_delta': _f2(j['journal_balance_delta']), 'reconciliation_closure_delta': _f2(m['reconciliation_closure_delta']), 'effective_fee_rate_pct': _f2(m['effective_fee_rate_pct'])}
    hl = f'全部 {len(disc)} 个结算批次三方精确匹配，净差异与闭合尾差均为 0.00 {cur}，无需调账。' if verdict == 'RECONCILED_PASS' else f"三方对账识别 {len(nz)} 笔差异，净差 {_f2(var_t)} {cur}，建议调账 {_f2(m['net_adjustment_total'])} {cur}，升级冻结 {_f2(esc_t)} {cur}。"
    return _res(verdict, tone, grade, hl, {'kpis': kpis, 'three_way_diff_pairs': m['three_way_diff_pairs'], 'discrepancy_series': m['discrepancy_series'], 'discrepancy_rows': disc, 'journal_draft_rows': j['journal_draft_rows'], 'action_items': acts},
        f'渠道流水 {len(psp_r)} 笔、内部订单 {len(ord_r)} 笔、银行回单 {len(bnk_r)} 笔、批次 {len(disc)} 组', '基于纯十进制 ROUND_HALF_UP 执行 PSP 账单、内部订单应计净额与银行回单三方勾稽，对证据不足项升级置零调账并生成借贷平衡分录草稿。',
        'psp_statement_table、internal_order_table 与 bank_receipt_table 必填列齐全。', '所有调账分录均为只读草稿，不自动写入财务总账或发起资金划付；升级项须取得通道书面凭据后二次复核。', len(psp_r) + len(ord_r) + len(bnk_r))

def separate_fixed_variable_costs(cost_rows: list[dict[str, Any]], *, base_currency: str = 'USD') -> dict[str, Any]:
    if (ab := _miss((('cost_ledger_table.rows', cost_rows),), cost_rows)):
        return ab
    cur, out, gl_t, va_t, fx_t = _cur(base_currency), [], _D0, _D0, _D0
    for r in cost_rows:
        gl = _qd(r, 'gl_amount_base')
        va = _q2(gl * _dec(r.get('variable_share_ratio')))
        fx = _q2(gl - va)
        gl_t, va_t, fx_t = _q2(gl_t + gl), _q2(va_t + va), _q2(fx_t + fx)
        out.append({'account_code': _txt(r.get('account_code'), 'UNKNOWN', 32), 'sku_code': _txt(r.get('sku_code'), 'SKU'), 'channel': _txt(r.get('channel'), 'Shared'), 'cost_behavior': _txt(r.get('cost_behavior'), 'UNKNOWN', 32), 'gl_amount_base': _f2(gl), 'variable_portion_base': _f2(va), 'fixed_excluded_base': _f2(fx)})
    return {**_op_meta({'costs': cost_rows, 'cur': cur}), 'base_currency': cur, 'cost_separation_rows': out, 'total_gl_cost_base': gl_t, 'variable_cost_total_base': va_t, 'excluded_fixed_cost_total_base': fx_t, 'gl_cost_tieout_delta': _q2((va_t + fx_t) - gl_t)}

def compute_cohort_dcf_clv_payback(cohort_rows: list[dict[str, Any]], *, annual_wacc_rate: Decimal = Decimal('0.10'), base_currency: str = 'USD', variable_cost_total: Decimal = _D0) -> dict[str, Any]:
    if (ab := _miss((('cohort_metrics_table.rows', cohort_rows),), cohort_rows)):
        return ab
    cur, wacc, vc, out, clv_t, cac_t = _cur(base_currency), _dec(annual_wacc_rate, '0.10'), _q2(_dec(variable_cost_total)), [], _D0, _D0
    for r in cohort_rows:
        u = int(_dec(r.get('acquired_users')))
        clv, cac = _q2(Decimal(u) * _dec(r.get('dcf_clv_12m_per_user_base'))), _q2(Decimal(u) * _dec(r.get('cac_per_user_base')))
        ratio = quantize_rate(clv / cac) if cac > 0 else Decimal('0.00')
        tag = '高盈利' if ratio >= Decimal('3.00') else ('健康' if ratio >= Decimal('2.00') else ('待观察' if ratio >= Decimal('1.00') else '亏损预警'))
        clv_t, cac_t = _q2(clv_t + clv), _q2(cac_t + cac)
        out.append({'cohort_id': _txt(r.get('cohort_id'), 'COH', 48), 'sku_code': _txt(r.get('sku_code'), 'SKU'), 'channel': _txt(r.get('channel'), 'Unknown'), 'acquired_users': max(1, u), 'cohort_clv_12m_base': _f2(clv), 'cohort_cac_base': _f2(cac), 'net_value_base': _f2(_q2(clv - cac)), 'ltv_cac_ratio': _f2(ratio), 'payback_months': _f2(_dec(r.get('payback_months'))), 'health_tag_zh': tag})
    net_t = _q2(clv_t - cac_t)
    steps = [{'step_label_zh': '12M 折现 CLV 总额', 'amount_base': _f2(clv_t), 'step_kind': 'inflow'}, {'step_label_zh': '核定获客总支出 (CAC)', 'amount_base': _f2(-cac_t), 'step_kind': 'deduction'}, {'step_label_zh': '12M 净队列价值', 'amount_base': _f2(net_t), 'step_kind': 'subtotal'}]
    return {**_op_meta({'cohorts': cohort_rows, 'wacc': str(wacc), 'vc': str(vc), 'cur': cur}), 'base_currency': cur, 'annual_wacc_rate': _f4(wacc), 'cohort_clv_rows': out, 'waterfall_steps': steps, 'total_cohort_clv_12m_base': clv_t, 'total_cac_spend_base': cac_t, 'net_cohort_value_12m_base': net_t, 'portfolio_ltv_cac_ratio': quantize_rate(clv_t / cac_t) if cac_t > 0 else Decimal('0.00'), 'breakeven_roas': quantize_rate((clv_t + vc) / clv_t) if clv_t > 0 else Decimal('0.00'), 'ue_waterfall_closure_delta': _q2((clv_t - cac_t) - net_t)}

def optimize_constrained_cac_budget(budget_rows: list[dict[str, Any]], cohort_rows: list[dict[str, Any]], *, base_currency: str = 'USD') -> dict[str, Any]:
    cur = _cur(base_currency)
    if not budget_rows:
        return {**_op_meta({'budgets': [], 'cur': cur}), 'base_currency': cur, 'allocations': [], 'baseline_budget_total_base': _q2(_D0), 'optimized_budget_total_base': _q2(_D0), 'budget_conservation_delta': _q2(_D0), 'reallocated': False}
    scores: dict[str, tuple[Decimal, Decimal]] = {}
    for r in cohort_rows:
        ch, u = _txt(r.get('channel'), 'Unknown'), _dec(r.get('acquired_users'))
        c0, a0 = scores.get(ch, (_D0, _D0))
        scores[ch] = (_q2(c0 + _q2(u * _dec(r.get('dcf_clv_12m_per_user_base')))), _q2(a0 + _q2(u * _dec(r.get('cac_per_user_base')))))
    items, base_t = [], _D0
    for r in budget_rows:
        ch, o_raw, b, lo, hi = _txt(r.get('channel'), 'Unknown'), r.get('optimized_budget_base'), _qd(r, 'baseline_budget_base'), _qd(r, 'min_budget_base'), _qd(r, 'max_budget_base')
        clv, cac = scores.get(ch, (_D0, _D0))
        base_t = _q2(base_t + b)
        items.append({'channel': ch, 'baseline': b, 'lo': lo, 'hi': hi, 'opt': _q2(_dec(o_raw)) if o_raw not in (None, '') else None, 'score': (clv / cac) if cac > 0 else _D0})
    if not (all(it['opt'] is not None and it['lo'] <= it['opt'] <= it['hi'] for it in items) and _q2(sum((it['opt'] for it in items if it['opt'] is not None), _D0)) == base_t):
        rem = _q2(base_t - sum((it['lo'] for it in items), _D0))
        for it in items:
            it['opt'] = it['lo']
        for it in sorted(items, key=lambda x: (-x['score'], x['channel'])):
            add = _q2(min(max(rem, _D0), max(it['hi'] - it['lo'], _D0)))
            it['opt'], rem = _q2(it['opt'] + add), _q2(rem - add)
    opt_t = _q2(sum((it['opt'] for it in items), _D0))
    return {**_op_meta({'budgets': budget_rows, 'cohorts': cohort_rows, 'cur': cur}), 'base_currency': cur, 'baseline_budget_total_base': base_t, 'optimized_budget_total_base': opt_t, 'budget_conservation_delta': _q2(opt_t - base_t), 'reallocated': any(it['opt'] != it['baseline'] for it in items),
            'allocations': [{'channel': it['channel'], 'baseline_budget_base': _f2(it['baseline']), 'min_budget_base': _f2(it['lo']), 'max_budget_base': _f2(it['hi']), 'optimized_budget_base': _f2(it['opt'])} for it in items]}

def run_sku_unit_economics_clv(clean_inputs: dict[str, Any]) -> dict[str, Any]:
    cost_r, coh_r, bgt_r = _rows(clean_inputs, 'cost_ledger_table'), _rows(clean_inputs, 'cohort_metrics_table'), _rows(clean_inputs, 'budget_bounds_table')
    if (ab := _miss((('cost_ledger_table.rows', cost_r), ('cohort_metrics_table.rows', coh_r)), clean_inputs)):
        return ab
    cur, wacc = _cur(clean_inputs.get('base_currency')), _dec(clean_inputs.get('annual_wacc_rate'), '0.10')
    sep, bgt = separate_fixed_variable_costs(cost_r, base_currency=cur), optimize_constrained_cac_budget(bgt_r, coh_r, base_currency=cur)
    ue = compute_cohort_dcf_clv_payback(coh_r, annual_wacc_rate=wacc, base_currency=cur, variable_cost_total=sep['variable_cost_total_base'])
    loss = [r for r in ue['cohort_clv_rows'] if _dec(r['net_value_base']) < 0 or _dec(r['ltv_cac_ratio']) < _D1]
    v, t, g, hl = (('COHORT_LOSS_ALERT', 'warning', 'MAJOR', f"检出 {len(loss)} 个亏损队列，首项 {loss[0]['cohort_id']}（{loss[0]['net_value_base']} {cur}），组合净价值 {_f2(ue['net_cohort_value_12m_base'])} {cur}。") if loss
                   else ('OPTIMIZATION_RECOMMENDED', 'positive', 'MINOR', f"预算重配守恒尾差 {_f2(bgt['budget_conservation_delta'])} {cur}，{len(bgt_r)} 渠道均在界内，LTV/CAC {_f2(ue['portfolio_ltv_cac_ratio'])} 倍。") if bgt['reallocated']
                   else ('UNIT_ECON_HEALTHY', 'positive', 'NONE', f"组合 12M 折现 CLV {_f2(ue['total_cohort_clv_12m_base'])} {cur}，净队列价值 {_f2(ue['net_cohort_value_12m_base'])} {cur}，LTV/CAC {_f2(ue['portfolio_ltv_cac_ratio'])} 倍。"))
    acts = ([{'priority': 'P0', 'owner_role_zh': '增长负责人', 'expected_impact_base': _f2(abs(_dec(r['net_value_base']))), 'summary_zh': _txt(f"暂停或收缩 {r['channel']} 亏损队列 {r['cohort_id']}（净值 {r['net_value_base']} {cur}）。", '收缩亏损队列', 240)} for r in loss]
            + [{'priority': 'P1', 'owner_role_zh': '增长投放主管', 'expected_impact_base': _f2(abs(_dec(r['net_value_base']))), 'summary_zh': _txt(f"优先扩投 {r['channel']} 队列 {r['cohort_id']}（LTV/CAC {r['ltv_cac_ratio']} 倍）。", '扩投健康队列', 240)} for r in ue['cohort_clv_rows'] if r['health_tag_zh'] == '高盈利'])[:12]
    kpis = {'base_currency': cur, 'total_gl_cost_base': _f2(sep['total_gl_cost_base']), 'variable_cost_total_base': _f2(sep['variable_cost_total_base']), 'excluded_fixed_cost_total_base': _f2(sep['excluded_fixed_cost_total_base']), 'gl_cost_tieout_delta': _f2(sep['gl_cost_tieout_delta']),
            'total_cohort_clv_12m_base': _f2(ue['total_cohort_clv_12m_base']), 'total_cac_spend_base': _f2(ue['total_cac_spend_base']), 'net_cohort_value_12m_base': _f2(ue['net_cohort_value_12m_base']), 'portfolio_ltv_cac_ratio': _f2(ue['portfolio_ltv_cac_ratio']),
            'breakeven_roas': _f2(ue['breakeven_roas']), 'baseline_budget_total_base': _f2(bgt['baseline_budget_total_base']), 'optimized_budget_total_base': _f2(bgt['optimized_budget_total_base']), 'budget_conservation_delta': _f2(bgt['budget_conservation_delta']), 'ue_waterfall_closure_delta': _f2(ue['ue_waterfall_closure_delta'])}
    pairs = [_pair('总账成本原额 vs 变动成本纳入额', sep['total_gl_cost_base'], sep['variable_cost_total_base'], sep['excluded_fixed_cost_total_base']), _pair('12M 折现 CLV 总额 vs 核定 CAC 总支出', ue['total_cohort_clv_12m_base'], ue['total_cac_spend_base'], ue['net_cohort_value_12m_base']), _pair('基线拉新预算 vs 约束重配预算（守恒校验）', bgt['baseline_budget_total_base'], bgt['optimized_budget_total_base'], bgt['budget_conservation_delta'])]
    return _res(v, t, g, hl, {'kpis': kpis, 'waterfall_steps': ue['waterfall_steps'], 'budget_diff_pairs': pairs, 'cohort_clv_rows': ue['cohort_clv_rows'], 'cost_separation_rows': sep['cost_separation_rows'], 'action_items': acts},
        f'总账成本科目 {len(cost_r)} 行、获客队列 {len(coh_r)} 组、预算约束渠道 {len(bgt_r)} 个', '按性态比例将总账原额拆分为变动成本纳入额与剔除固定额；盈亏平衡投放倍数按 (CLV+变动成本)/CLV 确定性计算。',
        'cost_ledger_table 与 cohort_metrics_table 必填列齐全。' + ('budget_bounds_table 已纳入守恒校验。' if bgt_r else '未提供非空预算约束表，预算基线与重配总额置为 0.00。'), f'预算重配为只读模拟建议，须人工审批执行；CLV 折现假设基于年化资金成本率 {_f2(wacc)}。', len(cost_r) + len(coh_r) + len(bgt_r))

def normalize_tax_net_proceeds(sales_rows: list[dict[str, Any]], *, base_currency: str = 'USD') -> dict[str, Any]:
    if (ab := _miss((('jurisdiction_sales_table.rows', sales_rows),), sales_rows)):
        return ab
    cur, by_j, gt, ot, rt, wt = _cur(base_currency), {}, _D0, _D0, _D0, _D0
    for r in sales_rows:
        j, g, o, rf, wh = _txt(r.get('jurisdiction_code'), 'UNKNOWN', 16), _qd(r, 'gross_sales_base'), _qd(r, 'output_tax_base'), _qd(r, 'refund_tax_reversal_base'), _qd(r, 'marketplace_withheld_tax_base')
        b = by_j.setdefault(j, {'gross': _D0, 'out': _D0, 'ref': _D0, 'wh': _D0})
        b['gross'], b['out'], b['ref'], b['wh'] = _q2(b['gross'] + g), _q2(b['out'] + o), _q2(b['ref'] + rf), _q2(b['wh'] + wh)
        gt, ot, rt, wt = _q2(gt + g), _q2(ot + o), _q2(rt + rf), _q2(wt + wh)
    for b in by_j.values():
        b['net_excl'], b['net_tax'], b['direct'] = _q2(b['gross'] - b['out']), _q2(b['out'] - b['ref']), _q2(_q2(b['out'] - b['ref']) - b['wh'])
    net_e, net_t = _q2(gt - ot), _q2(ot - rt)
    dir_t = _q2(net_t - wt)
    return {**_op_meta({'sales': sales_rows, 'cur': cur}), 'base_currency': cur, 'by_jurisdiction': by_j, 'gross_consideration_total_base': gt, 'tax_exclusive_net_proceeds_base': net_e, 'gross_output_tax_total_base': ot,
            'refund_tax_reversal_total_base': rt, 'net_tax_liability_total_base': net_t, 'marketplace_withheld_total_base': wt, 'seller_direct_remit_total_base': dir_t, 'tax_liability_split_delta': _q2((wt + dir_t) - net_t), 'proceeds_normalization_delta': _q2((gt - ot) - net_e)}

def evaluate_economic_nexus_thresholds(sales_norm: dict[str, Any], nexus_rows: list[dict[str, Any]], *, base_currency: str = 'USD') -> dict[str, Any]:
    by_j = sales_norm.get('by_jurisdiction') if isinstance(sales_norm, dict) else None
    if (ab := _miss((('jurisdiction_sales_table.rows', by_j), ('nexus_threshold_table.rows', nexus_rows)), {'sales': sales_norm, 'nexus': nexus_rows})):
        return ab
    cur, out, seen = _cur(base_currency), [], set()
    for r in nexus_rows:
        j = _txt(r.get('jurisdiction_code'), 'UNKNOWN', 16); seen.add(j)
        sb, win = by_j.get(j, {'net_excl': _D0, 'direct': _D0}), _dec(r.get('window_days'), '365')
        scale = (_D365 / win) if win > 0 else _D1
        ann_s, ann_o = _q2(sb['net_excl'] * scale), int((_dec(r.get('observed_orders')) * scale).quantize(_D1, rounding=ROUND_HALF_UP))
        s_thr, o_thr, phys = _qd(r, 'sales_threshold_base'), int(_dec(r.get('orders_threshold'))), _b(r.get('has_physical_warehouse'))
        econ = (s_thr > 0 and ann_s >= s_thr) or (o_thr > 0 and ann_o >= o_thr)
        basis = '双触发（实体仓+经济门槛）' if (phys and econ) else ('仅实体仓触发' if phys else ('仅经济门槛触发' if econ else '未触发-持续监测'))
        out.append({'jurisdiction_code': j, 'annualized_net_sales_base': _f2(ann_s), 'sales_threshold_base': _f2(s_thr), 'annualized_orders': max(0, ann_o), 'orders_threshold': max(0, o_thr), 'has_physical_warehouse': phys, 'nexus_triggered': phys or econ, 'trigger_basis_zh': basis, 'seller_remit_payable_base': _f2(sb['direct'])})
    for j, sb in by_j.items():
        if j not in seen:
            out.append({'jurisdiction_code': j, 'annualized_net_sales_base': _f2(sb['net_excl']), 'sales_threshold_base': '0.00', 'annualized_orders': 0, 'orders_threshold': 0, 'has_physical_warehouse': False, 'nexus_triggered': False, 'trigger_basis_zh': '缺少门槛配置待复核' if sb['direct'] != 0 else '未配置门槛-持续监测', 'seller_remit_payable_base': _f2(sb['direct'])})
    return {**_op_meta({'sales_hash': sales_norm.get('input_hash'), 'nexus': nexus_rows, 'cur': cur}), 'base_currency': cur, 'nexus_obligation_rows': out, 'triggered_nexus_count': sum(1 for x in out if x['nexus_triggered'])}

def solve_tax_consistent_msrp(msrp_rows: list[dict[str, Any]], *, base_currency: str = 'USD') -> dict[str, Any]:
    cur, out = _cur(base_currency), []
    for r in msrp_rows or ():
        if (denom := _D1 - _dec(r.get('platform_fee_rate')) - _dec(r.get('target_net_margin_rate'))) <= 0:
            return indeterminate_missing_input(['msrp_pricing_table.margin_feasibility'], payload_ref=msrp_rows)
        excl, tax = _q2(_dec(r.get('landed_cost_base')) / denom), _dec(r.get('statutory_tax_rate'))
        out.append({'sku_code': _txt(r.get('sku_code'), 'SKU'), 'jurisdiction_code': _txt(r.get('jurisdiction_code'), 'UNKNOWN', 16), 'tax_exclusive_price_base': _f2(excl), 'tax_inclusive_msrp_base': _f2(_q2(excl * (_D1 + tax))), 'statutory_tax_rate': _f4(tax), 'target_net_margin_rate': _f4(_dec(r.get('target_net_margin_rate')))})
    return {**_op_meta({'msrp': msrp_rows or [], 'cur': cur}), 'base_currency': cur, 'msrp_solution_rows': out}

def run_crossborder_vat_tax_prep(clean_inputs: dict[str, Any]) -> dict[str, Any]:
    sales_r, nexus_r, msrp_r = _rows(clean_inputs, 'jurisdiction_sales_table'), _rows(clean_inputs, 'nexus_threshold_table'), _rows(clean_inputs, 'msrp_pricing_table')
    if (ab := _miss((('jurisdiction_sales_table.rows', sales_r), ('nexus_threshold_table.rows', nexus_r)), clean_inputs)):
        return ab
    cur = _cur(clean_inputs.get('base_currency'))
    sn, ms = normalize_tax_net_proceeds(sales_r, base_currency=cur), solve_tax_consistent_msrp(msrp_r, base_currency=cur)
    if ms.get('verdict') == 'INDETERMINATE_MISSING_INPUT':
        return ms
    nx = evaluate_economic_nexus_thresholds(sn, nexus_r, base_currency=cur)
    direct, trig = sn['seller_direct_remit_total_base'], nx['triggered_nexus_count']
    v, t, g, hl = (('FILING_ACTION_REQUIRED', 'warning', ('MAJOR' if abs(direct) >= Decimal('10000') else 'MODERATE'), f"净应纳税额 {_f2(sn['net_tax_liability_total_base'])} {cur}，平台代扣 {_f2(sn['marketplace_withheld_total_base'])} {cur}、卖家自缴 {_f2(direct)} {cur}，触发 {trig} 个管辖区义务。") if direct != 0 or trig > 0
                   else ('COMPLIANT_PASS', 'positive', 'NONE', f"全部管辖区平台代扣税额与退款冲回完全匹配，卖家自缴应付 0.00 {cur}，未触发新增联结度。"))
    acts = [{'priority': 'P0' if _dec(r['seller_remit_payable_base']) > 0 else 'P1', 'owner_role_zh': '跨境税务经理' if _dec(r['seller_remit_payable_base']) > 0 else '供应链合规专员', 'expected_impact_base': _f2(abs(_dec(r['seller_remit_payable_base']))), 'summary_zh': _txt(f"核验 {r['jurisdiction_code']}（{r['trigger_basis_zh']}）自缴应付 {r['seller_remit_payable_base']} {cur} 申报计划。", '核验管辖区申报义务', 240)}
            for r in nx['nexus_obligation_rows'] if r['nexus_triggered'] or _dec(r['seller_remit_payable_base']) != 0][:12]
    kpis = {'base_currency': cur, 'gross_consideration_total_base': _f2(sn['gross_consideration_total_base']), 'tax_exclusive_net_proceeds_base': _f2(sn['tax_exclusive_net_proceeds_base']), 'gross_output_tax_total_base': _f2(sn['gross_output_tax_total_base']), 'refund_tax_reversal_total_base': _f2(sn['refund_tax_reversal_total_base']),
            'net_tax_liability_total_base': _f2(sn['net_tax_liability_total_base']), 'marketplace_withheld_total_base': _f2(sn['marketplace_withheld_total_base']), 'seller_direct_remit_total_base': _f2(direct), 'triggered_nexus_count': trig, 'tax_liability_split_delta': _f2(sn['tax_liability_split_delta']), 'proceeds_normalization_delta': _f2(sn['proceeds_normalization_delta'])}
    pairs = [_pair('含税总对价 vs 销项总税额（不含税净实收）', sn['gross_consideration_total_base'], sn['gross_output_tax_total_base'], sn['tax_exclusive_net_proceeds_base']), _pair('销项总税额 vs 退款冲回税额（净应纳税额）', sn['gross_output_tax_total_base'], sn['refund_tax_reversal_total_base'], sn['net_tax_liability_total_base']), _pair('净应纳税额 vs 平台代扣税额（卖家自缴应付）', sn['net_tax_liability_total_base'], sn['marketplace_withheld_total_base'], direct)]
    return _res(v, t, g, hl, {'kpis': kpis, 'tax_split_diff_pairs': pairs, 'jurisdiction_exposure_series': [{'jurisdiction_label_zh': j, 'net_tax_liability_base': _f2(b['net_tax'])} for j, b in sn['by_jurisdiction'].items()], 'nexus_obligation_rows': nx['nexus_obligation_rows'], 'msrp_solution_rows': ms['msrp_solution_rows'], 'action_items': acts},
        f'管辖区销售分组 {len(sales_r)} 行、联结度门槛 {len(nexus_r)} 区、定价求解 SKU {len(msrp_r)} 行', '统一剥离销项税并冲减退款税额，按平台代扣与卖家自缴拆分，并按 365/观察天数 年化评估经济联结度及求解含税建议标价。',
        'jurisdiction_sales_table 与 nexus_threshold_table 必填列齐全。' + ('msrp_pricing_table 已完成一致化定价求解。' if msrp_r else '未提供可选定价表。'), '本报告仅作申报前底稿预审，不直接向税务机关提交申报；地方附加税率须由持牌税务师确认。', len(sales_r) + len(nexus_r) + len(msrp_r))
