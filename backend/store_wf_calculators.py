"""Pure-Decimal deterministic calculators for declarative workflow packs (zero binary float)."""
from __future__ import annotations

from decimal import Decimal, InvalidOperation, ROUND_HALF_UP
import hashlib, json, re  # noqa: E401
from typing import Any

FORMULA_VERSION, PROVENANCE_KIND = '1.0.0', 'deterministic_op'
ZERO_MINOR_CURRENCIES, ALLOWED_CURRENCIES = frozenset({'JPY', 'KRW', 'VND'}), frozenset({'USD', 'EUR', 'GBP', 'JPY'})
ALLOWED_DRIVERS = frozenset({'units', 'net_revenue', 'order_lines', 'cubic_volume'})
_DIGITS_RE, _GRADE_RANK = re.compile(r'(\d+)'), {'NONE': 0, 'MINOR': 1, 'MODERATE': 2, 'MAJOR': 3}
_D0, _D1, _D100 = Decimal('0'), Decimal('1'), Decimal('100')


def _dec(value: Any, default: str = '0') -> Decimal:
    if isinstance(value, Decimal): return value
    if isinstance(value, bool) or value is None: return Decimal(default)
    if isinstance(value, int): return Decimal(value)
    text = str(value).strip().replace(',', '')
    try:
        return Decimal(text) if text else Decimal(default)
    except InvalidOperation:
        return Decimal(default)


def quantize_money(value: Decimal, currency: str = 'USD') -> Decimal:
    exp = _D1 if str(currency or 'USD').upper() in ZERO_MINOR_CURRENCIES else Decimal('0.01')
    out = value.quantize(exp, rounding=ROUND_HALF_UP)
    return _D0.quantize(exp) if out == 0 else out


def quantize_rate(value: Decimal) -> Decimal:
    out = value.quantize(Decimal('0.01'), rounding=ROUND_HALF_UP)
    return Decimal('0.00') if out == 0 else out


def fmt_dec(value: Decimal) -> str:
    return format(_D0.quantize(value) if value == 0 else value, 'f')


def compute_input_hash(payload: Any) -> str:
    return hashlib.sha256(json.dumps(payload, sort_keys=True, separators=(',', ':'), ensure_ascii=False, default=str).encode('utf-8')).hexdigest()


def _op_meta(payload: Any) -> dict[str, str]:
    return {'provenance_kind': PROVENANCE_KIND, 'formula_version': FORMULA_VERSION, 'input_hash': compute_input_hash(payload)}


def _order_net(row: dict[str, Any]) -> Decimal:
    return _dec(row.get('gross_sales')) - _dec(row.get('marketplace_tax_withheld')) - _dec(row.get('platform_fee')) - _dec(row.get('refund_amount'))


def check_required_columns(tables_by_slot: dict[str, dict[str, Any]], upload_specs: list[dict[str, Any]]) -> list[str]:
    missing: list[str] = []
    for spec in upload_specs:
        if not (slot := str(spec.get('slot') or '').strip()):
            continue
        tbl, req_cols = tables_by_slot.get(slot), tuple(str(c) for c in (spec.get('required_columns') or ()))
        if not isinstance(tbl, dict):
            if spec.get('required'): missing.extend([f'{slot}.{c}' for c in req_cols] or [slot])
            continue
        raw_cols, raw_rows = tbl.get('columns'), tbl.get('rows')
        cols = {str(c).strip() for c in raw_cols if str(c).strip()} if isinstance(raw_cols, list) else set()
        if not cols and isinstance(raw_rows, list) and raw_rows and isinstance(raw_rows[0], dict):
            cols = {str(k).strip() for k in raw_rows[0]}
        if not spec.get('required') and not cols and not (isinstance(raw_rows, list) and raw_rows): continue
        missing.extend(f'{slot}.{col}' for col in req_cols if col not in cols)
    return list(dict.fromkeys(missing))


def get_registered_operator(name: str) -> Any:
    from .wf_ops import WF_OPERATOR_REGISTRY; return WF_OPERATOR_REGISTRY.get(name)


def indeterminate_missing_input(missing_columns: list[str], *, payload_ref: Any = None) -> dict[str, Any]:
    return {'verdict': 'INDETERMINATE_MISSING_INPUT', 'missing_columns': list(missing_columns), 'billable_count': 0, **_op_meta(payload_ref if payload_ref is not None else missing_columns)}


def reconcile_dual_basis_revenue(orders_rows: list[dict[str, Any]], settlement_rows: list[dict[str, Any]], *,
                                 base_currency: str = 'USD', fx_basis: str = 'trade_date_weighted') -> dict[str, Any]:
    cur = base_currency if base_currency in ALLOWED_CURRENCIES else 'USD'
    orders_by_batch, meta_by_batch = {}, {}
    for row in orders_rows:
        if (bid := str(row.get('batch_id') or '').strip()):
            orders_by_batch[bid] = orders_by_batch.get(bid, _D0) + _order_net(row)
            meta_by_batch.setdefault(bid, (str(row.get('marketplace') or 'Unknown').strip() or 'Unknown', str(row.get('currency') or cur).upper()))
    batches, seen = [], set()
    for row in settlement_rows:
        if not (bid := str(row.get('batch_id') or '').strip()):
            continue
        seen.add(bid)
        mp, rc = str(row.get('marketplace') or meta_by_batch.get(bid, ('Unknown', cur))[0]).strip() or 'Unknown', str(row.get('currency') or cur).upper()
        s_net = _dec(row.get('settled_net_foreign'))
        o_net = orders_by_batch.get(bid, s_net)
        txn_b, set_b = quantize_money(o_net * _dec(row.get('trade_date_fx_rate'), '1'), cur), quantize_money(s_net * _dec(row.get('settlement_date_fx_rate'), '1'), cur)
        booked_b, exp_b = quantize_money(_dec(row.get('ledger_booked_base')), cur), (txn_b if fx_basis == 'trade_date_weighted' else set_b)
        var_b = quantize_money(exp_b - booked_b, cur)
        batches.append({'batch_id': bid, 'marketplace': mp, 'currency': rc if rc in ALLOWED_CURRENCIES else cur, 'orders_net_foreign': o_net,
                        'settled_net_foreign': s_net, 'txn_basis_base': txn_b, 'settle_basis_base': set_b, 'expected_base': exp_b,
                        'booked_base': booked_b, 'variance_base': var_b, 'adjustment_base': var_b, 'in_settlement': True})
    for bid, o_net in sorted(orders_by_batch.items()):
        if bid not in seen:
            mp, rc = meta_by_batch[bid]
            exp_b, zero = quantize_money(o_net, cur), quantize_money(_D0, cur)
            batches.append({'batch_id': bid, 'marketplace': mp, 'currency': rc if rc in ALLOWED_CURRENCIES else cur, 'orders_net_foreign': o_net,
                            'settled_net_foreign': _D0, 'txn_basis_base': exp_b, 'settle_basis_base': zero, 'expected_base': exp_b,
                            'booked_base': zero, 'variance_base': exp_b, 'adjustment_base': exp_b, 'in_settlement': False})
    exp_txn, exp_set = quantize_money(sum((b['txn_basis_base'] for b in batches), _D0), cur), quantize_money(sum((b['settle_basis_base'] for b in batches), _D0), cur)
    fx_diff, booked = quantize_money(exp_txn - exp_set, cur), quantize_money(sum((b['booked_base'] for b in batches), _D0), cur)
    primary = exp_txn if fx_basis == 'trade_date_weighted' else exp_set
    net_var, adj_tot = quantize_money(primary - booked, cur), quantize_money(sum((b['adjustment_base'] for b in batches), _D0), cur)
    closure = quantize_money((booked + adj_tot) - primary, cur)
    return {
        **_op_meta({'orders': orders_rows, 'settlement': settlement_rows, 'cur': cur, 'fx': fx_basis}), 'base_currency': cur, 'batches': batches,
        'dual_basis_pairs': [
            {'pair_label_zh': '交易日口径应入账 vs 结算日口径应入账（汇兑时差）', 'left_amount': fmt_dec(exp_txn), 'right_amount': fmt_dec(exp_set), 'delta_amount': fmt_dec(fx_diff)},
            {'pair_label_zh': '选定主口径应入账 vs 财务账面实入账（账面净差）', 'left_amount': fmt_dec(primary), 'right_amount': fmt_dec(booked), 'delta_amount': fmt_dec(net_var)},
            {'pair_label_zh': '调账后入账总额 vs 选定主口径应入账（闭合尾差）', 'left_amount': fmt_dec(quantize_money(booked + adj_tot, cur)), 'right_amount': fmt_dec(primary), 'delta_amount': fmt_dec(closure)},
        ],
        'totals': {'expected_txn_basis_total': fmt_dec(exp_txn), 'expected_settle_basis_total': fmt_dec(exp_set), 'fx_timing_diff_total': fmt_dec(fx_diff),
                   'actual_booked_total': fmt_dec(booked), 'net_variance_total': fmt_dec(net_var),
                   'total_adjustment_amount': fmt_dec(adj_tot), 'reconciliation_closure_delta': fmt_dec(closure)},
    }


def classify_revenue_variances(reconciled: dict[str, Any], *, materiality_threshold: Decimal = Decimal('0.0050')) -> dict[str, Any]:
    thresh, rows, max_grade = (materiality_threshold if materiality_threshold > 0 else Decimal('0.0050')), [], 'NONE'
    for b in reconciled['batches']:
        var_a, exp_a = b['variance_base'], b['expected_base']
        vtype = ('零差异闭合' if var_a == 0 else '在途未结算时间差' if (not b['in_settlement'] or (b['settled_net_foreign'] == 0 and b['booked_base'] == 0))
                 else '平台隐性扣费或退款差异' if b['orders_net_foreign'] != b['settled_net_foreign']
                 else '汇率时点折算差' if (b['txn_basis_base'] != b['settle_basis_base'] and (b['booked_base'] in (b['settle_basis_base'], b['txn_basis_base']) or abs(var_a) == abs(b['txn_basis_base'] - b['settle_basis_base'])))
                 else '财务入账漏记或错记差异')
        ratio = (abs(var_a) / abs(exp_a)) if exp_a != 0 else (_D1 if var_a != 0 else _D0)
        grade, g_zh = (('NONE', '无差异') if var_a == 0 else ('MINOR', '低（阈值内）') if ratio < thresh
                       else ('MODERATE', '中（需复核）') if ratio < thresh * Decimal('3') else ('MAJOR', '高（重大差异）'))
        max_grade = grade if _GRADE_RANK[grade] > _GRADE_RANK[max_grade] else max_grade
        rows.append({'batch_id': b['batch_id'], 'marketplace': b['marketplace'], 'currency': b['currency'], 'expected_base': fmt_dec(exp_a),
                     'booked_base': fmt_dec(b['booked_base']), 'variance_base': fmt_dec(var_a), 'adjustment_base': fmt_dec(b['adjustment_base']),
                     'variance_type_zh': vtype, 'materiality_grade_zh': g_zh})
    return {**_op_meta({'reconciled_hash': reconciled['input_hash'], 'threshold': str(thresh)}),
            'batch_variances': rows, 'severity_grade': max_grade, 'verdict': 'RECONCILED_PASS' if max_grade in ('NONE', 'MINOR') else 'VARIANCE_ACTION_REQUIRED'}


def _norm_pool_id(raw_id: Any, index: int, used: set[str]) -> str:
    num = int(m.group(1)) if (m := _DIGITS_RE.search(str(raw_id or ''))) else index
    for step in range(100):
        if (cand := f'POOL_{(num + step) % 100:02d}') not in used:
            used.add(cand); return cand
    return f'POOL_{index % 100:02d}'


def build_pnl_margin_waterfall(orders_rows: list[dict[str, Any]], settlement_rows: list[dict[str, Any]], *,
                               cost_pool_rows: list[dict[str, Any]] | None = None, sku_channel_drivers: list[dict[str, Any]] | None = None,
                               base_currency: str = 'USD', fx_basis: str = 'trade_date_weighted') -> dict[str, Any]:
    cur = base_currency if base_currency in ALLOWED_CURRENCIES else 'USD'
    fx_key = 'trade_date_fx_rate' if fx_basis == 'trade_date_weighted' else 'settlement_date_fx_rate'
    fx_map = {str(r.get('batch_id') or '').strip(): _dec(r.get(fx_key), '1') for r in settlement_rows if str(r.get('batch_id') or '').strip()}
    z_m, cells = quantize_money(_D0, cur), {}
    new_cell = lambda s, m: {'cell_id': f'{s}__{m}', 'sku_code': s, 'marketplace': m, 'net_rev_raw': _D0, 'units': 0, 'order_lines': 0, 'cubic_volume': _D0, 'cogs_base': z_m, 'allocated_expense_base': z_m}
    for row in orders_rows:
        sku, mp = str(row.get('sku_code') or 'SKU-001').strip() or 'SKU-001', str(row.get('marketplace') or 'Unknown').strip() or 'Unknown'
        c = cells.setdefault((sku, mp), new_cell(sku, mp))
        c['net_rev_raw'] += _order_net(row) * fx_map.get(str(row.get('batch_id') or '').strip(), _D1)
        c['units'], c['order_lines'], c['cubic_volume'] = c['units'] + 1, c['order_lines'] + 1, c['cubic_volume'] + _D1
    for drv in (sku_channel_drivers or ()):
        if isinstance(drv, dict) and all(key := (str(drv.get('sku_code') or '').strip(), str(drv.get('marketplace') or '').strip())):
            c = cells.setdefault(key, new_cell(*key))
            c['cell_id'], c['units'], c['order_lines'] = str(drv.get('cell_id') or c['cell_id']).strip(), int(_dec(drv.get('units'))), int(_dec(drv.get('order_lines')))
            c['cubic_volume'], c['cogs_base'] = _dec(drv.get('cubic_volume')), quantize_money(_dec(drv.get('cogs_base')), cur)
    cell_list = sorted(cells.values(), key=lambda c: c['cell_id'])
    for c in cell_list:
        c['net_revenue_base'] = quantize_money(c['net_rev_raw'], cur)
        c['gross_profit_base'] = quantize_money(c['net_revenue_base'] - c['cogs_base'], cur)
    pools, used_pids = [], set()
    for idx, pool in enumerate(cost_pool_rows or (), start=1):
        if not cell_list:
            continue
        pid, drv = _norm_pool_id(pool.get('pool_id'), idx, used_pids), str(pool.get('allocation_driver') or 'net_revenue').strip()
        drv, p_tot = (drv if drv in ALLOWED_DRIVERS else 'net_revenue'), quantize_money(_dec(pool.get('pool_amount_base')), cur)
        w_map = {c['cell_id']: max(Decimal(c['units']) if drv == 'units' else Decimal(c['order_lines']) if drv == 'order_lines'
                                   else c['cubic_volume'] if drv == 'cubic_volume' else c['net_revenue_base'], _D0) for c in cell_list}
        tot_w = sum(w_map.values(), _D0)
        if tot_w <= 0:
            w_map, tot_w = {c['cell_id']: _D1 for c in cell_list}, Decimal(len(cell_list))
        alloc = {c['cell_id']: quantize_money(p_tot * w_map[c['cell_id']] / tot_w, cur) for c in cell_list}
        plug_cid = max(cell_list, key=lambda c: (w_map[c['cell_id']], c['cell_id']))['cell_id']
        plug_d = quantize_money(p_tot - sum(alloc.values(), _D0), cur)
        alloc[plug_cid] = quantize_money(alloc[plug_cid] + plug_d, cur)
        sum_c = quantize_money(sum(alloc.values(), _D0), cur)
        for c in cell_list:
            c['allocated_expense_base'] = quantize_money(c['allocated_expense_base'] + alloc[c['cell_id']], cur)
        pools.append({'pool_id': pid, 'pool_name_zh': (str(pool.get('pool_name') or pid).strip() or pid)[:100], 'driver_name': drv,
                      'pool_total_base': fmt_dec(p_tot), 'sum_cells_base': fmt_dec(sum_c), 'penny_plug_cell_id': plug_cid,
                      'penny_plug_delta_base': fmt_dec(plug_d), 'post_plug_residual_base': fmt_dec(quantize_money(p_tot - sum_c, cur))})
    sku_pnl = []
    for c in cell_list:
        op = quantize_money(c['gross_profit_base'] - c['allocated_expense_base'], cur)
        mgn = quantize_rate((op / c['net_revenue_base']) * _D100) if c['net_revenue_base'] > 0 else Decimal('0.00')
        c['operating_profit_base'] = op
        sku_pnl.append({'cell_id': c['cell_id'], 'sku_code': c['sku_code'], 'marketplace': c['marketplace'], 'net_revenue_base': fmt_dec(c['net_revenue_base']),
                        'gross_profit_base': fmt_dec(c['gross_profit_base']), 'allocated_expense_base': fmt_dec(c['allocated_expense_base']),
                        'operating_profit_base': fmt_dec(op), 'operating_margin_pct': fmt_dec(mgn),
                        'health_tag_zh': '盈利健康' if mgn >= Decimal('15.00') else ('薄利预警' if op >= 0 else '亏损待治理')})
    t_rev, t_cogs = quantize_money(sum((c['net_revenue_base'] for c in cell_list), _D0), cur), quantize_money(sum((c['cogs_base'] for c in cell_list), _D0), cur)
    t_gp, t_alloc, t_op = quantize_money(sum((c['gross_profit_base'] for c in cell_list), _D0), cur), quantize_money(sum((c['allocated_expense_base'] for c in cell_list), _D0), cur), quantize_money(sum((c['operating_profit_base'] for c in cell_list), _D0), cur)
    ded = ([{'step_label_zh': f"分摊·{p['pool_name_zh']}", 'amount_base': fmt_dec(quantize_money(-_dec(p['pool_total_base']), cur)), 'step_kind': 'deduction'} for p in pools]
           if pools else [{'step_label_zh': '公共费用池分摊', 'amount_base': fmt_dec(quantize_money(-t_alloc, cur)), 'step_kind': 'deduction'}])
    return {
        **_op_meta({'orders': orders_rows, 'pools': cost_pool_rows, 'drivers': sku_channel_drivers, 'cur': cur}),
        'sku_channel_pnl': sku_pnl, 'cost_pool_allocations': pools,
        'waterfall_steps': [{'step_label_zh': '净结算收入', 'amount_base': fmt_dec(t_rev), 'step_kind': 'inflow'},
                            {'step_label_zh': '商品销售成本', 'amount_base': fmt_dec(quantize_money(-t_cogs, cur)), 'step_kind': 'deduction'},
                            {'step_label_zh': '分摊前销售毛利', 'amount_base': fmt_dec(t_gp), 'step_kind': 'subtotal'}, *ded,
                            {'step_label_zh': '分摊后经营利润', 'amount_base': fmt_dec(t_op), 'step_kind': 'subtotal'}],
        'totals': {'gross_profit_total': fmt_dec(t_gp), 'allocated_pool_expense_total': fmt_dec(t_alloc), 'operating_profit_total': fmt_dec(t_op),
                   'operating_margin_pct': fmt_dec(quantize_rate((t_op / t_rev) * _D100) if t_rev > 0 else Decimal('0.00')),
                   'breakeven_roas': fmt_dec(quantize_rate(t_rev / t_gp) if t_gp > 0 and t_rev > 0 else Decimal('0.00')),
                   'waterfall_closure_delta': fmt_dec(quantize_money((t_gp - t_alloc) - t_op, cur))},
    }


def safety_stock_reorder_point(avg_daily_demand: Any, demand_std_dev: Any, lead_time_days: Any, *,
                               lead_time_std_dev: Any = '0', service_level_z: Any = '1.65', current_on_hand: Any = '0', in_transit: Any = '0') -> dict[str, Any]:
    d_avg, d_std, lt, lt_std = max(_dec(avg_daily_demand), _D0), max(_dec(demand_std_dev), _D0), max(_dec(lead_time_days), _D0), max(_dec(lead_time_std_dev), _D0)
    z, inv = max(_dec(service_level_z, '1.65'), _D0), _dec(current_on_hand) + _dec(in_transit)
    var = lt * (d_std ** 2) + (d_avg ** 2) * (lt_std ** 2)
    ss = quantize_rate(z * (var.sqrt() if var > 0 else _D0))
    rop = quantize_rate(d_avg * lt + ss)
    return {**_op_meta({'d_avg': str(d_avg), 'd_std': str(d_std), 'lt': str(lt), 'lt_std': str(lt_std), 'z': str(z), 'inv': str(inv)}),
            'safety_stock': fmt_dec(ss), 'reorder_point': fmt_dec(rop), 'inventory_position': fmt_dec(quantize_rate(inv)),
            'recommended_order_qty': fmt_dec(quantize_rate(max(_D0, rop - inv))), 'needs_reorder': inv <= rop}


def cashflow_13week_stress_test(opening_cash_base: Any, weekly_rows: list[dict[str, Any]], *, min_buffer_base: Any = '0',
                                inflow_haircut_pct: Any = '0', outflow_surge_pct: Any = '0', currency: str = 'USD') -> dict[str, Any]:
    cur = currency if currency in ALLOWED_CURRENCIES else 'USD'
    bal, buf = quantize_money(_dec(opening_cash_base), cur), quantize_money(_dec(min_buffer_base), cur)
    in_m, out_m = _D1 - _dec(inflow_haircut_pct) / _D100, _D1 + _dec(outflow_surge_pct) / _D100
    sched, breaches, min_b, min_w, max_s = [], [], bal, 0, quantize_money(_D0, cur)
    for idx, row in enumerate(weekly_rows[:13], start=1):
        wk, inf, outf = int(_dec(row.get('week'), str(idx))), quantize_money(_dec(row.get('inflow_base')) * in_m, cur), quantize_money(_dec(row.get('outflow_base')) * out_m, cur)
        bal = quantize_money(bal + inf - outf, cur)
        short = quantize_money(max(_D0, buf - bal), cur)
        if bal < min_b or min_w == 0:
            min_b, min_w = bal, wk
        if short > 0:
            breaches.append(wk)
            max_s = max(max_s, short)
        sched.append({'week': wk, 'stressed_inflow_base': fmt_dec(inf), 'stressed_outflow_base': fmt_dec(outf), 'closing_cash_base': fmt_dec(bal), 'buffer_breached': short > 0})
    return {**_op_meta({'open': str(opening_cash_base), 'rows': weekly_rows[:13], 'buf': str(buf), 'in': str(inflow_haircut_pct), 'out': str(outflow_surge_pct)}),
            'base_currency': cur, 'min_closing_cash_base': fmt_dec(min_b), 'min_cash_week': min_w, 'breach_weeks': breaches,
            'max_shortfall_base': fmt_dec(max_s), 'buffer_status': 'BREACHED' if breaches else 'SAFE', 'weekly_schedule': sched}
