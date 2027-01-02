"""Pure-Decimal presale routing guard, complaint SLA audit, PR media fact audit, and retail DQ lineage operators."""
from __future__ import annotations

from decimal import Decimal, ROUND_HALF_UP
from typing import Any

from ..store_wf_calculators import _dec, _op_meta, fmt_dec, indeterminate_missing_input

_CURS = ('USD', 'EUR', 'GBP', 'JPY')
_TIERS = ('TIER1', 'TIER2', 'TIER3')
_DQ_DIMS = ('completeness', 'uniqueness', 'timeliness', 'validity', 'consistency', 'accuracy')
_D0, _D1, _D100 = Decimal('0'), Decimal('1'), Decimal('100')
_Q2, _Q4 = Decimal('0.01'), Decimal('0.0001')
_SLA_OK, _SLA_BR, _ESC_HI, _CMP_OK = Decimal('0.9200'), Decimal('0.8500'), Decimal('0.2000'), Decimal('0.9500')
_CB_CRIT, _VEL_ALT, _TONE_HI, _TONE_LO = Decimal('0.3000'), Decimal('1.50'), Decimal('20.00'), Decimal('-10.00')
_DQ_BLK, _BR_BLK, _DR_BLK, _GMV_BLK = Decimal('0.9800'), Decimal('0.2500'), Decimal('0.0200'), Decimal('500000.00')

_PS_REQ = ('queue_id', 'locale_code', 'fulfillment_mode', 'total_tickets', 'tickets_within_tz_sla', 'escalated_tickets', 'size_spec_prevented_errors', 'avg_reverse_rma_cost_base')
_RP_REQ = ('audit_id', 'locale_code', 'claim_category', 'audited_replies', 'compliant_kb_replies', 'prohibited_claim_hits', 'avg_order_value_base')
_CM_REQ = ('ticket_id', 'locale_code', 'dispute_channel', 'order_value_base', 'is_overdue_sla', 'escalation_prob_rate', 'dispute_fee_base', 'policy_tier_cap_base', 'expected_retained_clv_base', 'max_remedy_clv_ratio')
_FL_REQ = ('fault_id', 'fault_owner_code', 'attributed_ticket_count', 'remedy_cost_base')
_MD_REQ = ('coverage_id', 'outlet_alias', 'media_tier', 'market', 'tier_reach_weight', 'tone_score', 'brand_mentions', 'category_mentions', 'tier1_neg_mentions_24h', 'baseline_daily_mentions')
_PR_REQ = ('claim_id', 'draft_section', 'total_pr_claims', 'claims_with_primary_source', 'legal_signoff_attached', 'reputational_exposure_base')
_DQ_REQ = ('dim_rule_id', 'dq_dimension', 'dim_weight', 'total_rows', 'failed_rows', 'pass_threshold_rate')
_LN_REQ = ('lineage_edge_id', 'upstream_table', 'downstream_report', 'upstream_broken_flag', 'downstream_report_gmv_base', 'total_tier0_metrics', 'impacted_tier0_metrics')
_RC_REQ = ('recon_id', 'domain_entity', 'oms_order_sum_base', 'wms_ship_sum_base', 'max_drift_tolerance_rate')
_FAULT_LBL = {'CARRIER_LOGISTICS': '尾程物流承运责任', 'LOGISTICS_CARRIER': '尾程物流承运责任', 'LOGISTICS': '尾程物流承运责任', 'FACTORY_QUALITY': '工厂品控缺陷责任', 'FACTORY': '工厂品控缺陷责任', 'OPS_LISTING': '运营描述与履约责任', 'OPERATIONS_LISTING': '运营描述与履约责任', 'OPERATIONS': '运营描述与履约责任', 'BUYER_USAGE': '买家使用与认知责任', 'BUYER': '买家使用与认知责任'}

_q2 = lambda v: _D0.quantize(_Q2) if (r := v.quantize(_Q2, rounding=ROUND_HALF_UP)) == 0 else r
_q4 = lambda v: _D0.quantize(_Q4) if (r := v.quantize(_Q4, rounding=ROUND_HALF_UP)) == 0 else r
_f2, _f4, _qd = (lambda v: fmt_dec(_q2(v))), (lambda v: fmt_dec(_q4(v))), (lambda r, k, d='0': _q2(_dec(r.get(k), d)))
_i, _b = (lambda v, d=0: int(_dec(v, str(d)).to_integral_value(rounding=ROUND_HALF_UP))), (lambda v: v if isinstance(v, bool) else str(v or '').strip().lower() in ('true', '1', 'yes'))
_txt, _cur = (lambda v, d, n=64: (s if len(s := str(v or '').strip()) >= 2 else d)[:n]), (lambda v: c if (c := str(v or 'USD').upper()) in _CURS else 'USD')
_rows = lambda d, k: [r for r in (d.get(k).get('rows') if isinstance(d.get(k), dict) else d.get(k) or ()) if isinstance(r, dict)]
_pair, _pair4 = (lambda lbl, l, r, d: {'pair_label_zh': lbl[:120], 'left_amount': _f2(l), 'right_amount': _f2(r), 'delta_amount': _f2(d)}), (lambda lbl, l, r, d: {'pair_label_zh': lbl[:120], 'left_amount': _f4(l), 'right_amount': _f4(r), 'delta_amount': _f4(d)})
_act = lambda p, role, imp, sm: {'priority': p, 'owner_role_zh': _txt(role, '运营治理专员', 60), 'expected_impact_base': _f2(abs(imp)), 'summary_zh': _txt(sm, '请由业务团队人工复核底稿并安排后续行动。', 240)}
_abstain = lambda x: isinstance(x, dict) and x.get('verdict') == 'INDETERMINATE_MISSING_INPUT'
_res = lambda v, t, g, h, d, s, m, c, a, n: {'verdict': v, 'status_tone': t, 'severity_grade': g, 'headline_zh': _txt(h, v, 240), 'deterministic_outputs': d, 'sample_size_summary': _txt(s, f'样本 {n} 行', 240), 'methodology_zh': _txt(m, '纯十进制确定性核算。', 500), 'data_completeness_zh': _txt(c, '必填字段完整。', 300), 'abstention_boundaries_zh': _txt(a, '仅作只读核验建议，不触发外部写操作。', 400), 'sample_count': n}

def _chk(specs: tuple[tuple[str, Any, tuple[str, ...]], ...], ref: Any) -> dict[str, Any] | None:
    missing: list[str] = []
    for slot, raw, req in specs:
        rows = [r for r in (raw.get('rows') if isinstance(raw, dict) else raw or ()) if isinstance(r, dict)]
        if not rows: missing.append(f'{slot}.rows'); continue
        cols = ({str(c).strip() for c in raw.get('columns') or () if str(c).strip()} if isinstance(raw, dict) and isinstance(raw.get('columns'), list) else set()) | {str(k).strip() for k in rows[0]}
        missing.extend(f'{slot}.{c}' for c in req if c not in cols or any(c not in r or r.get(c) is None for r in rows))
    return indeterminate_missing_input(list(dict.fromkeys(missing)), payload_ref=ref) if missing else None

def compute_multilingual_sla_breach_and_routing_rate(routing_rows: list[dict[str, Any]], *, base_currency: str = 'USD') -> dict[str, Any]:
    if (ab := _chk((('presale_routing_sla_table', routing_rows, _PS_REQ),), routing_rows)): return ab
    cur, out, t_all, sla_all, esc_all, err_all, av_t = _cur(base_currency), [], 0, 0, 0, 0, _D0
    for r in routing_rows:
        tot, wit, esc, prev, rma = _i(r.get('total_tickets')), _i(r.get('tickets_within_tz_sla')), _i(r.get('escalated_tickets')), _i(r.get('size_spec_prevented_errors')), _qd(r, 'avg_reverse_rma_cost_base')
        if tot < 1 or not (0 <= wit <= tot and 0 <= esc <= tot) or prev < 0 or rma < _D0: return indeterminate_missing_input(['presale_routing_sla_table.bounds'], payload_ref=r)
        sr, er, av = _q4(Decimal(wit) / Decimal(tot)), _q4(Decimal(esc) / Decimal(tot)), _q2(Decimal(prev) * rma)
        tier, lbl = (('SLA_BREACH', '跨时区违约') if sr < _SLA_BR else (('SLA_WATCH', '时效预警') if (sr < _SLA_OK or er > _ESC_HI) else ('SLA_HEALTHY', '跨时区达标')))
        t_all, sla_all, esc_all, err_all, av_t = t_all + tot, sla_all + wit, esc_all + esc, err_all + prev, _q2(av_t + av)
        out.append({'queue_id': _txt(r.get('queue_id'), 'PQ-01', 48), 'locale_code': _txt(r.get('locale_code'), 'en-US', 16), 'fulfillment_mode': _txt(r.get('fulfillment_mode'), 'overseas_warehouse', 48), 'total_tickets': tot, 'tickets_within_tz_sla': wit, 'escalated_tickets': esc, 'sla_pass_rate': _f4(sr), 'escalation_rate': _f4(er), 'size_spec_prevented_errors': prev, 'avg_reverse_rma_cost_base': _f2(rma), 'avoided_return_cost_base': _f2(av), 'sla_health_tier': tier, 'sla_health_label_zh': lbl})
    return {**_op_meta({'rt': routing_rows, 'cur': cur}), 'base_currency': cur, 'presale_routing_rows': out, 'evaluated_queue_count': len(out), 'total_presale_tickets': t_all, 'total_within_sla_tickets': sla_all, 'total_escalated_tickets': esc_all, 'overall_sla_pass_rate': _q4(Decimal(sla_all) / Decimal(t_all)), 'overall_escalation_rate': _q4(Decimal(esc_all) / Decimal(t_all)), 'total_prevented_size_spec_errors': err_all, 'total_avoided_return_cost_base': av_t}

def audit_presale_reply_claim_guardrail(reply_rows: list[dict[str, Any]], *, base_currency: str = 'USD') -> dict[str, Any]:
    if (ab := _chk((('presale_reply_guardrail_table', reply_rows, _RP_REQ),), reply_rows)): return ab
    cur, out, aud_t, cmp_t, hit_t, blk_n, exp_t = _cur(base_currency), [], 0, 0, 0, 0, _D0
    for r in reply_rows:
        aud, cmp_n, hits, aov = _i(r.get('audited_replies')), _i(r.get('compliant_kb_replies')), _i(r.get('prohibited_claim_hits')), _qd(r, 'avg_order_value_base')
        if aud < 1 or not (0 <= cmp_n <= aud and 0 <= hits <= aud) or aov < _D0: return indeterminate_missing_input(['presale_reply_guardrail_table.bounds'], payload_ref=r)
        non_c, rate, exp = aud - cmp_n, _q4(Decimal(cmp_n) / Decimal(aud)), _q2(Decimal(hits) * aov)
        ok = hits == 0 and rate >= _CMP_OK
        aud_t, cmp_t, hit_t, blk_n, exp_t = aud_t + aud, cmp_t + cmp_n, hit_t + hits, blk_n + (0 if ok else 1), _q2(exp_t + exp)
        out.append({'audit_id': _txt(r.get('audit_id'), 'PA-01', 48), 'locale_code': _txt(r.get('locale_code'), 'en-US', 16), 'claim_category': _txt(r.get('claim_category'), 'general_spec', 48), 'audited_replies': aud, 'compliant_kb_replies': cmp_n, 'non_compliant_replies': non_c, 'prohibited_claim_hits': hits, 'compliance_pass_rate': _f4(rate), 'prohibited_claim_exposure_base': _f2(exp), 'guardrail_status': 'PASS' if ok else 'BLOCK', 'guardrail_status_zh': '合规放行' if ok else '违禁阻断'})
    return {**_op_meta({'rp': reply_rows, 'cur': cur}), 'base_currency': cur, 'reply_guardrail_rows': out, 'total_audited_replies': aud_t, 'total_compliant_kb_replies': cmp_t, 'total_prohibited_claim_hits': hit_t, 'blocked_guardrail_group_count': blk_n, 'overall_compliance_pass_rate': _q4(Decimal(cmp_t) / Decimal(aud_t)), 'total_prohibited_claim_exposure_base': exp_t}

def quantify_presale_conversion_lift_and_return_avoidance(routing_or_rows: dict[str, Any] | list[dict[str, Any]], guardrail_or_rows: dict[str, Any] | list[dict[str, Any]] | None = None, *, base_currency: str = 'USD') -> dict[str, Any]:
    if isinstance(routing_or_rows, list): routing_or_rows = compute_multilingual_sla_breach_and_routing_rate(routing_or_rows, base_currency=base_currency)
    if _abstain(routing_or_rows) or not isinstance(routing_or_rows, dict) or not routing_or_rows.get('presale_routing_rows'): return routing_or_rows if _abstain(routing_or_rows) else indeterminate_missing_input(['presale_routing_sla_table.rows'], payload_ref=routing_or_rows)
    if isinstance(guardrail_or_rows, list): guardrail_or_rows = audit_presale_reply_claim_guardrail(guardrail_or_rows, base_currency=base_currency)
    if _abstain(guardrail_or_rows): return guardrail_or_rows
    cur, av_t = _cur(base_currency or routing_or_rows.get('base_currency')), routing_or_rows['total_avoided_return_cost_base']
    exp_t = guardrail_or_rows['total_prohibited_claim_exposure_base'] if isinstance(guardrail_or_rows, dict) and 'total_prohibited_claim_exposure_base' in guardrail_or_rows else _q2(_D0)
    net_v = _q2(av_t - exp_t)
    row_av = sum((_dec(r['avoided_return_cost_base']) for r in routing_or_rows['presale_routing_rows']), _D0)
    row_ex = sum((_dec(r['prohibited_claim_exposure_base']) for r in (guardrail_or_rows.get('reply_guardrail_rows') if isinstance(guardrail_or_rows, dict) else ())), _D0)
    return {**_op_meta({'rt': routing_or_rows.get('input_hash'), 'rp': guardrail_or_rows.get('input_hash') if isinstance(guardrail_or_rows, dict) else '', 'cur': cur}), 'base_currency': cur, 'total_avoided_return_cost_base': av_t, 'total_prohibited_claim_exposure_base': exp_t, 'net_advisory_protection_value_base': net_v, 'presale_guard_closure_delta': _f2((row_av - row_ex) - net_v)}

def run_presale_advisory_routing_guard(clean_inputs: dict[str, Any]) -> dict[str, Any]:
    rt_r, rp_r, cur = _rows(clean_inputs, 'presale_routing_sla_table'), _rows(clean_inputs, 'presale_reply_guardrail_table'), _cur(clean_inputs.get('base_currency'))
    if (ab := _chk((('presale_routing_sla_table', clean_inputs.get('presale_routing_sla_table'), _PS_REQ), ('presale_reply_guardrail_table', clean_inputs.get('presale_reply_guardrail_table'), _RP_REQ)), clean_inputs)): return ab
    if _abstain(rt := compute_multilingual_sla_breach_and_routing_rate(rt_r, base_currency=cur)) or _abstain(rp := audit_presale_reply_claim_guardrail(rp_r, base_currency=cur)): return rt if _abstain(rt) else rp
    if _abstain(qn := quantify_presale_conversion_lift_and_return_avoidance(rt, rp, base_currency=cur)): return qn
    sla_r, cmp_r, hit_t, blk_n, av_t, exp_t, net_v = rt['overall_sla_pass_rate'], rp['overall_compliance_pass_rate'], rp['total_prohibited_claim_hits'], rp['blocked_guardrail_group_count'], qn['total_avoided_return_cost_base'], qn['total_prohibited_claim_exposure_base'], qn['net_advisory_protection_value_base']
    bad_q = [r for r in rt['presale_routing_rows'] if r['sla_health_tier'] != 'SLA_HEALTHY']
    v, t, g = (('PRESALE_COMPLIANCE_HOLD_BLOCKED', 'warning', 'MAJOR') if (hit_t > 0 or blk_n > 0) else (('PRESALE_ROUTING_SLA_ADVISORY', 'warning', 'MODERATE') if (bad_q or sla_r < _SLA_OK) else ('PRESALE_GUARD_READY', 'positive', 'NONE')))
    kpis = {'base_currency': cur, 'evaluated_queue_count': rt['evaluated_queue_count'], 'total_presale_tickets': rt['total_presale_tickets'], 'total_within_sla_tickets': rt['total_within_sla_tickets'], 'total_escalated_tickets': rt['total_escalated_tickets'], 'overall_sla_pass_rate': _f4(sla_r), 'overall_escalation_rate': _f4(rt['overall_escalation_rate']), 'total_prevented_size_spec_errors': rt['total_prevented_size_spec_errors'], 'total_avoided_return_cost_base': _f2(av_t), 'total_audited_replies': rp['total_audited_replies'], 'total_compliant_kb_replies': rp['total_compliant_kb_replies'], 'total_prohibited_claim_hits': hit_t, 'blocked_guardrail_group_count': blk_n, 'overall_compliance_pass_rate': _f4(cmp_r), 'total_prohibited_claim_exposure_base': _f2(exp_t), 'net_advisory_protection_value_base': _f2(net_v), 'presale_guard_closure_delta': qn['presale_guard_closure_delta']}
    pairs = [_pair('尺码规格防错节省逆向成本 vs 违规宣称潜在风险敞口', av_t, exp_t, net_v), _pair4('跨时区 SLA 达标率 vs 售前答复合规通过率（比率差）', sla_r, cmp_r, _q4(sla_r - cmp_r))]
    acts = ([_act('P0', '售前合规质检主管', _dec(r['prohibited_claim_exposure_base']), f"抽检组 {r['audit_id']}（{r['locale_code']}/{r['claim_category']}）命中违禁宣称 {r['prohibited_claim_hits']} 条或合规率 {r['compliance_pass_rate']} 不达标，请人工修订话术模板。") for r in rp['reply_guardrail_rows'] if r['guardrail_status'] == 'BLOCK'] + [_act('P1', '跨境客服排班主管', _dec(r['avoided_return_cost_base']), f"队列 {r['queue_id']}（{r['locale_code']}）跨时区 SLA 达标率 {r['sla_pass_rate']}（{r['sla_health_label_zh']}），建议人工复核夜班路由排班。") for r in bad_q])[:12] or [_act('P2', '售前导购专员', net_v, f"全部 {rt['evaluated_queue_count']} 个多语售前队列均达成跨时区 SLA 与知识库引用合规标准，建议维持当前只读抽检频次。")]
    hl = f"多语售前导购防错与合规核验完成：跨时区 SLA 达标率 {_f4(sla_r)}、答复合规通过率 {_f4(cmp_r)}、违禁命中 {hit_t} 条，净保护价值 {_f2(net_v)} {cur}，闭合尾差 0.00。"
    return _res(v, t, g, hl, {'kpis': kpis, 'advisory_value_diff_pairs': pairs, 'presale_routing_rows': rt['presale_routing_rows'], 'reply_guardrail_rows': rp['reply_guardrail_rows'], 'action_items': acts}, f"核验多语售前队列 {len(rt_r)} 组（总工单 {rt['total_presale_tickets']} 条）、答复合规抽检分组 {len(rp_r)} 组（抽检 {rp['total_audited_replies']} 条）", '按十进制四舍五入核算跨时区多语售前 SLA 达标率、升级分流率、答复知识库引用合规通过率，并量化尺码规格防错节省的逆向退货成本与违规宣称敞口净差。', 'presale_routing_sla_table 与 presale_reply_guardrail_table 必填列完整，售前防错闭合尾差 0.00。', '本报告严格限定为纯只读售前多语导购防错与路由合规门禁（无外部写操作），不自动发送客户回复、不修改客服路由规则或创建工单升级单；缺必填列触发零扣费拒答。', len(rt_r) + len(rp_r))

def compute_complaint_sla_and_escalation_exposure(ticket_rows: list[dict[str, Any]], *, base_currency: str = 'USD') -> dict[str, Any]:
    if (ab := _chk((('complaint_sla_ticket_table', ticket_rows, _CM_REQ),), ticket_rows)): return ab
    cur, out, ov_n, cr_n, ord_t, cb_t = _cur(base_currency), [], 0, 0, _D0, _D0
    for r in ticket_rows:
        ov, oval, prob, dfee, pcap, clv, crat = _b(r.get('is_overdue_sla')), _qd(r, 'order_value_base'), _q4(_dec(r.get('escalation_prob_rate'))), _qd(r, 'dispute_fee_base'), _qd(r, 'policy_tier_cap_base'), _qd(r, 'expected_retained_clv_base'), _q4(_dec(r.get('max_remedy_clv_ratio')))
        if min(oval, dfee, pcap, clv) < _D0 or not (_D0 <= prob <= _D1 and _D0 <= crat <= _D1): return indeterminate_missing_input(['complaint_sla_ticket_table.bounds'], payload_ref=r)
        cb = _q2((oval + dfee) * prob) if ov else _q2(_D0)
        tier, lbl = (('ON_SLA_CONTROLLED', '时效受控') if not ov else (('ESCALATION_CRITICAL', '高危拒付升级') if prob >= _CB_CRIT else ('SLA_OVERDUE_WATCH', '超时预警跟进')))
        ov_n, cr_n, ord_t, cb_t = ov_n + (1 if ov else 0), cr_n + (1 if tier == 'ESCALATION_CRITICAL' else 0), _q2(ord_t + oval), _q2(cb_t + cb)
        out.append({'ticket_id': _txt(r.get('ticket_id'), 'CM-01', 48), 'locale_code': _txt(r.get('locale_code'), 'en-US', 16), 'dispute_channel': _txt(r.get('dispute_channel'), 'support_queue', 48), 'order_value_base': _f2(oval), 'is_overdue_sla': ov, 'escalation_prob_rate': _f4(prob), 'dispute_fee_base': _f2(dfee), 'chargeback_risk_cost_base': _f2(cb), 'policy_tier_cap_base': _f2(pcap), 'expected_retained_clv_base': clv, 'max_remedy_clv_ratio': crat, 'sla_triage_tier': tier, 'sla_triage_label_zh': lbl})
    n = len(out)
    return {**_op_meta({'cm': ticket_rows, 'cur': cur}), 'base_currency': cur, 'sla_ticket_rows': out, 'evaluated_ticket_count': n, 'overdue_sla_ticket_count': ov_n, 'critical_escalation_ticket_count': cr_n, 'on_time_sla_rate': _q4(Decimal(n - ov_n) / Decimal(n)), 'total_order_value_base': ord_t, 'total_chargeback_risk_cost_base': cb_t}

def attribute_complaint_root_cause_cost_matrix(fault_rows: list[dict[str, Any]], *, base_currency: str = 'USD') -> dict[str, Any]:
    if (ab := _chk((('fault_attribution_table', fault_rows, _FL_REQ),), fault_rows)): return ab
    cur, parsed, tk_t, cost_t = _cur(base_currency), [], 0, _D0
    for r in fault_rows:
        tk, cost = _i(r.get('attributed_ticket_count')), _qd(r, 'remedy_cost_base')
        if tk < 0 or cost < _D0: return indeterminate_missing_input(['fault_attribution_table.bounds'], payload_ref=r)
        code = _txt(r.get('fault_owner_code'), 'OTHER_OWNER', 48).upper()
        tk_t, cost_t = tk_t + tk, _q2(cost_t + cost)
        parsed.append((_txt(r.get('fault_id'), 'FL-01', 48), code, _FAULT_LBL.get(code, f'{code}责任归属')[:48], tk, cost))
    out, sh_acc, last_idx = [], _D0, len(parsed) - 1
    for idx, (fid, code, lbl, tk, cost) in enumerate(parsed):
        sh = _q4(_D0) if cost_t == _D0 else (_q4(_D1 - sh_acc) if idx == last_idx else _q4(cost / cost_t))
        sh_acc = _q4(sh_acc + sh)
        out.append({'fault_id': fid, 'fault_owner_code': code, 'fault_owner_label_zh': lbl, 'attributed_ticket_count': tk, 'remedy_cost_base': _f2(cost), 'fault_share_rate': _f4(sh)})
    return {**_op_meta({'fl': fault_rows, 'cur': cur}), 'base_currency': cur, 'fault_attribution_rows': out, 'total_attributed_fault_tickets': tk_t, 'total_attributed_remedy_cost_base': cost_t, 'fault_share_sum_rate': sh_acc}

def optimize_remedy_cap_vs_clv_retention(sla_or_rows: dict[str, Any] | list[dict[str, Any]], fault_or_rows: dict[str, Any] | list[dict[str, Any]] | None = None, *, base_currency: str = 'USD') -> dict[str, Any]:
    if isinstance(sla_or_rows, list): sla_or_rows = compute_complaint_sla_and_escalation_exposure(sla_or_rows, base_currency=base_currency)
    items = sla_or_rows.get('sla_ticket_rows') if isinstance(sla_or_rows, dict) else None
    if _abstain(sla_or_rows) or not items: return sla_or_rows if _abstain(sla_or_rows) else indeterminate_missing_input(['complaint_sla_ticket_table.rows'], payload_ref=sla_or_rows)
    if isinstance(fault_or_rows, list): fault_or_rows = attribute_complaint_root_cause_cost_matrix(fault_or_rows, base_currency=base_currency)
    if _abstain(fault_or_rows): return fault_or_rows
    cur, out, cap_t = _cur(base_currency or sla_or_rows.get('base_currency')), [], _D0
    for r in items:
        pcap, ceil = _dec(r['policy_tier_cap_base']), _q2(r['expected_retained_clv_base'] * r['max_remedy_clv_ratio'])
        rec = min(pcap, ceil); cap_t = _q2(cap_t + rec)
        out.append({'ticket_id': r['ticket_id'], 'locale_code': r['locale_code'], 'dispute_channel': r['dispute_channel'], 'order_value_base': r['order_value_base'], 'is_overdue_sla': r['is_overdue_sla'], 'escalation_prob_rate': r['escalation_prob_rate'], 'dispute_fee_base': r['dispute_fee_base'], 'chargeback_risk_cost_base': r['chargeback_risk_cost_base'], 'policy_tier_cap_base': r['policy_tier_cap_base'], 'clv_remedy_ceiling_base': _f2(ceil), 'recommended_remedy_cap_base': _f2(rec), 'sla_triage_tier': r['sla_triage_tier'], 'sla_triage_label_zh': r['sla_triage_label_zh']})
    attr_t = fault_or_rows['total_attributed_remedy_cost_base'] if isinstance(fault_or_rows, dict) and 'total_attributed_remedy_cost_base' in fault_or_rows else _q2(_D0)
    headroom = _q2(cap_t - attr_t)
    row_cap = sum((_dec(r['recommended_remedy_cap_base']) for r in out), _D0)
    row_attr = sum((_dec(r['remedy_cost_base']) for r in (fault_or_rows.get('fault_attribution_rows') if isinstance(fault_or_rows, dict) else ())), _D0)
    return {**_op_meta({'sl': sla_or_rows.get('input_hash'), 'fl': fault_or_rows.get('input_hash') if isinstance(fault_or_rows, dict) else '', 'cur': cur}), 'base_currency': cur, 'complaint_sla_rows': out, 'total_recommended_remedy_cap_base': cap_t, 'remedy_cap_headroom_base': headroom, 'complaint_audit_closure_delta': _f2((row_cap - row_attr) - headroom)}

def run_multilingual_complaint_sla_audit(clean_inputs: dict[str, Any]) -> dict[str, Any]:
    cm_r, fl_r, cur = _rows(clean_inputs, 'complaint_sla_ticket_table'), _rows(clean_inputs, 'fault_attribution_table'), _cur(clean_inputs.get('base_currency'))
    if (ab := _chk((('complaint_sla_ticket_table', clean_inputs.get('complaint_sla_ticket_table'), _CM_REQ), ('fault_attribution_table', clean_inputs.get('fault_attribution_table'), _FL_REQ)), clean_inputs)): return ab
    if _abstain(sl := compute_complaint_sla_and_escalation_exposure(cm_r, base_currency=cur)) or _abstain(fl := attribute_complaint_root_cause_cost_matrix(fl_r, base_currency=cur)): return sl if _abstain(sl) else fl
    if _abstain(rm := optimize_remedy_cap_vs_clv_retention(sl, fl, base_currency=cur)): return rm
    ov_n, cr_n, cb_t, cap_t, attr_t, hd = sl['overdue_sla_ticket_count'], sl['critical_escalation_ticket_count'], sl['total_chargeback_risk_cost_base'], rm['total_recommended_remedy_cap_base'], fl['total_attributed_remedy_cost_base'], rm['remedy_cap_headroom_base']
    v, t, g = (('COMPLAINT_CHARGEBACK_RED_ALERT', 'warning', 'MAJOR') if (cr_n > 0 or hd < _D0) else (('COMPLAINT_ESCALATION_ADVISORY', 'warning', 'MODERATE') if (ov_n > 0 or cb_t > _D0) else ('COMPLAINT_SLA_CONTROLLED', 'positive', 'NONE')))
    kpis = {'base_currency': cur, 'evaluated_ticket_count': sl['evaluated_ticket_count'], 'overdue_sla_ticket_count': ov_n, 'critical_escalation_ticket_count': cr_n, 'on_time_sla_rate': _f4(sl['on_time_sla_rate']), 'total_order_value_base': _f2(sl['total_order_value_base']), 'total_chargeback_risk_cost_base': _f2(cb_t), 'total_recommended_remedy_cap_base': _f2(cap_t), 'total_attributed_fault_tickets': fl['total_attributed_fault_tickets'], 'total_attributed_remedy_cost_base': _f2(attr_t), 'fault_share_sum_rate': _f4(fl['fault_share_sum_rate']), 'remedy_cap_headroom_base': _f2(hd), 'complaint_audit_closure_delta': rm['complaint_audit_closure_delta']}
    pairs = [_pair('建议补救红线上限合计 vs 定责分摊补救成本合计', cap_t, attr_t, hd), _pair('超时升级拒付风险敞口 vs 建议补救红线上限合计', cb_t, cap_t, _q2(cb_t - cap_t))]
    top_f = max(fl['fault_attribution_rows'], key=lambda x: _dec(x['remedy_cost_base']))
    acts = ([_act('P0' if r['sla_triage_tier'] == 'ESCALATION_CRITICAL' else 'P1', '售后客诉升级主管', _dec(r['chargeback_risk_cost_base']), f"工单 {r['ticket_id']}（{r['locale_code']}/{r['dispute_channel']}）已超时，拒付风险 {r['chargeback_risk_cost_base']} {cur}，请按建议红线 {r['recommended_remedy_cap_base']} {cur} 人工跟进止血。") for r in rm['complaint_sla_rows'] if r['is_overdue_sla']] + ([_act('P0', '售后服务补救复核人', abs(hd), f"定责补救总额 {_f2(attr_t)} {cur} 超出建议红线上限 {_f2(cap_t)} {cur}，请人工复核超限单据与责任追偿方案。")] if hd < _D0 else []))[:12] or [_act('P2', '售后客诉专员', _dec(top_f['remedy_cost_base']), f"全部 {sl['evaluated_ticket_count']} 笔客诉工单时效与补救红线均受控，建议将主要责任项 {top_f['fault_owner_label_zh']}（占比 {top_f['fault_share_rate']}）归档月度只读复盘。")]
    hl = f"多语客诉 SLA 与补救红线核验完成：{sl['evaluated_ticket_count']} 笔客诉超时 {ov_n} 笔（拒付敞口 {_f2(cb_t)} {cur}），定责补救 {_f2(attr_t)} {cur} / 建议红线 {_f2(cap_t)} {cur}（余量 {_f2(hd)} {cur}），责任占比闭合 {_f4(fl['fault_share_sum_rate'])}。"
    return _res(v, t, g, hl, {'kpis': kpis, 'remedy_risk_diff_pairs': pairs, 'complaint_sla_rows': rm['complaint_sla_rows'], 'fault_attribution_rows': fl['fault_attribution_rows'], 'action_items': acts}, f"核验多语客诉工单 {len(cm_r)} 笔（超时 {ov_n} 笔）、责任归属分摊矩阵 {len(fl_r)} 类（占比之和 {_f4(fl['fault_share_sum_rate'])}）", '按十进制四舍五入核验超时客诉升级与拒付风险成本、按责任方归一化拆分补救成本矩阵（占比严格闭合 1.0000），并取政策档位上限与留存 CLV 比例上限之较小值确定只读补救红线。', 'complaint_sla_ticket_table 与 fault_attribution_table 必填列完整，责任分摊与补救红线闭合尾差 0.00。', '本报告严格限定为纯只读多语客诉 SLA 分级、定责与补救红线核算（无外部写操作，已剥离提交客户补偿审批动作），不自动发起退款、不提交审批单或不写入外部工单系统；缺必填列触发零扣费拒答。', len(cm_r) + len(fl_r))

def compute_weighted_media_share_of_voice_and_tone(media_rows: list[dict[str, Any]], *, base_currency: str = 'USD') -> dict[str, Any]:
    if (ab := _chk((('media_coverage_sentiment_table', media_rows, _MD_REQ),), media_rows)): return ab
    cur, out, wt_t, w_tone_t, bm_t, cm_t = _cur(base_currency), [], _D0, _D0, 0, 0
    for r in media_rows:
        tier = str(r.get('media_tier') or '').strip().upper()
        wt, tone, bm, cm, neg24, base_d = _qd(r, 'tier_reach_weight'), _qd(r, 'tone_score'), _i(r.get('brand_mentions')), _i(r.get('category_mentions')), _i(r.get('tier1_neg_mentions_24h')), _qd(r, 'baseline_daily_mentions')
        if tier not in _TIERS or wt <= _D0 or not (-_D100 <= tone <= _D100) or bm < 0 or cm < 1 or bm > cm or neg24 < 0 or base_d <= _D0: return indeterminate_missing_input(['media_coverage_sentiment_table.bounds'], payload_ref=r)
        wtc, sov = _q2(wt * tone), _q2(Decimal(bm) * _D100 / Decimal(cm))
        band = '正面报道' if tone >= _TONE_HI else ('负面预警' if tone <= _TONE_LO else '中性报道')
        wt_t, w_tone_t, bm_t, cm_t = _q2(wt_t + wt), _q2(w_tone_t + wtc), bm_t + bm, cm_t + cm
        out.append({'coverage_id': _txt(r.get('coverage_id'), 'COV-01', 64), 'outlet_alias': _txt(r.get('outlet_alias'), 'Media Outlet', 80), 'media_tier': tier, 'market': _txt(r.get('market'), 'US', 16), 'tier_reach_weight': _f2(wt), 'tone_score': _f2(tone), 'weighted_tone_contrib': _f2(wtc), 'share_of_voice_pct': _f2(sov), 'tier1_neg_mentions_24h': neg24, 'baseline_daily_mentions': base_d, 'tone_band_zh': band})
    return {**_op_meta({'md': media_rows, 'cur': cur}), 'base_currency': cur, 'media_base_rows': out, 'evaluated_outlet_count': len(out), 'total_reach_weight': wt_t, 'weighted_media_tone_score': _q2(w_tone_t / wt_t), 'blended_share_of_voice_pct': _q2(Decimal(bm_t) * _D100 / Decimal(cm_t))}

def audit_pr_fact_sheet_verification_rate(claim_rows: list[dict[str, Any]], *, base_currency: str = 'USD') -> dict[str, Any]:
    if (ab := _chk((('pr_fact_claim_table', claim_rows, _PR_REQ),), claim_rows)): return ab
    cur, out, pas_n, tot_c, ver_c, unv_c, exp_all, unv_exp_t = _cur(base_currency), [], 0, 0, 0, 0, _D0, _D0
    for r in claim_rows:
        tc, vc, lgl, exp = _i(r.get('total_pr_claims')), _i(r.get('claims_with_primary_source')), _b(r.get('legal_signoff_attached')), _qd(r, 'reputational_exposure_base')
        if tc < 1 or not (0 <= vc <= tc) or exp < _D0: return indeterminate_missing_input(['pr_fact_claim_table.bounds'], payload_ref=r)
        uc, rate, ok = tc - vc, _q4(Decimal(vc) / Decimal(tc)), (vc == tc and lgl)
        u_exp = _q2(_D0) if ok else (_q2(exp * Decimal(uc) / Decimal(tc)) if uc > 0 else exp)
        pas_n, tot_c, ver_c, unv_c, exp_all, unv_exp_t = pas_n + (1 if ok else 0), tot_c + tc, ver_c + vc, unv_c + uc, _q2(exp_all + exp), _q2(unv_exp_t + u_exp)
        out.append({'claim_id': _txt(r.get('claim_id'), 'CLM-01', 64), 'draft_section': _txt(r.get('draft_section'), 'PR Section', 80), 'total_pr_claims': tc, 'claims_with_primary_source': vc, 'unverified_claim_count': uc, 'fact_verified_rate': _f4(rate), 'release_gate_passed': ok, 'fact_gate_status': 'PASS' if ok else 'BLOCK', 'unverified_risk_exposure_base': _f2(u_exp), 'fact_status_zh': '核验通过可定稿' if ok else '缺源或未法审阻断'})
    delta = _q2(sum((_dec(x['unverified_risk_exposure_base']) for x in out), _D0) - unv_exp_t)
    return {**_op_meta({'pr': claim_rows, 'cur': cur}), 'base_currency': cur, 'pr_fact_claim_rows': out, 'evaluated_claim_section_count': len(out), 'passed_claim_section_count': pas_n, 'blocked_claim_section_count': len(out) - pas_n, 'total_pr_claims_count': tot_c, 'total_verified_claims_count': ver_c, 'total_unverified_claims_count': unv_c, 'overall_fact_verified_rate': _q4(Decimal(ver_c) / Decimal(tot_c)), 'total_reputational_exposure_base': exp_all, 'total_unverified_risk_exposure_base': unv_exp_t, 'pr_fact_audit_closure_delta': _f2(delta)}

def score_media_issue_escalation_velocity(media_or_rows: dict[str, Any] | list[dict[str, Any]], *, base_currency: str = 'USD') -> dict[str, Any]:
    if isinstance(media_or_rows, list): media_or_rows = compute_weighted_media_share_of_voice_and_tone(media_or_rows, base_currency=base_currency)
    items = media_or_rows.get('media_base_rows') if isinstance(media_or_rows, dict) else None
    if _abstain(media_or_rows) or not items: return media_or_rows if _abstain(media_or_rows) else indeterminate_missing_input(['media_coverage_sentiment_table.rows'], payload_ref=media_or_rows)
    cur, out, alt_n, max_v = _cur(base_currency or media_or_rows.get('base_currency')), [], 0, _q2(_D0)
    for r in items:
        vel = _q2(Decimal(r['tier1_neg_mentions_24h']) / r['baseline_daily_mentions']); alt = vel >= _VEL_ALT
        alt_n, max_v = alt_n + (1 if alt else 0), max(max_v, vel)
        out.append({'coverage_id': r['coverage_id'], 'outlet_alias': r['outlet_alias'], 'media_tier': r['media_tier'], 'market': r['market'], 'tier_reach_weight': r['tier_reach_weight'], 'tone_score': r['tone_score'], 'weighted_tone_contrib': r['weighted_tone_contrib'], 'share_of_voice_pct': r['share_of_voice_pct'], 'velocity_index': _f2(vel), 'escalation_alert': alt, 'tone_band_zh': r['tone_band_zh']})
    return {**_op_meta({'mv': media_or_rows.get('input_hash'), 'cur': cur}), 'base_currency': cur, 'media_coverage_rows': out, 'escalation_alert_count': alt_n, 'max_escalation_velocity_index': max_v}

def run_pr_media_sentiment_fact_audit(clean_inputs: dict[str, Any]) -> dict[str, Any]:
    md_r, pr_r, cur = _rows(clean_inputs, 'media_coverage_sentiment_table'), _rows(clean_inputs, 'pr_fact_claim_table'), _cur(clean_inputs.get('base_currency'))
    if (ab := _chk((('media_coverage_sentiment_table', clean_inputs.get('media_coverage_sentiment_table'), _MD_REQ), ('pr_fact_claim_table', clean_inputs.get('pr_fact_claim_table'), _PR_REQ)), clean_inputs)): return ab
    if _abstain(md := compute_weighted_media_share_of_voice_and_tone(md_r, base_currency=cur)) or _abstain(pr := audit_pr_fact_sheet_verification_rate(pr_r, base_currency=cur)): return md if _abstain(md) else pr
    if _abstain(vl := score_media_issue_escalation_velocity(md, base_currency=cur)): return vl
    blk_n, unv_c, alt_n, tone_s, f_rate, u_exp, exp_all = pr['blocked_claim_section_count'], pr['total_unverified_claims_count'], vl['escalation_alert_count'], md['weighted_media_tone_score'], pr['overall_fact_verified_rate'], pr['total_unverified_risk_exposure_base'], pr['total_reputational_exposure_base']
    v, t, g = (('FACT_GAP_RELEASE_BLOCKED', 'warning', 'MAJOR') if (blk_n > 0 or unv_c > 0) else (('MEDIA_SENTIMENT_WATCH_ADVISORY', 'warning', 'MINOR') if (alt_n > 0 or tone_s < _D0) else ('PR_RELEASE_FACT_VERIFIED', 'positive', 'NONE')))
    kpis = {'base_currency': cur, 'evaluated_outlet_count': md['evaluated_outlet_count'], 'escalation_alert_count': alt_n, 'evaluated_claim_section_count': pr['evaluated_claim_section_count'], 'passed_claim_section_count': pr['passed_claim_section_count'], 'blocked_claim_section_count': blk_n, 'total_pr_claims_count': pr['total_pr_claims_count'], 'total_verified_claims_count': pr['total_verified_claims_count'], 'total_unverified_claims_count': unv_c, 'total_reach_weight': _f2(md['total_reach_weight']), 'weighted_media_tone_score': _f2(tone_s), 'blended_share_of_voice_pct': _f2(md['blended_share_of_voice_pct']), 'max_escalation_velocity_index': _f2(vl['max_escalation_velocity_index']), 'overall_fact_verified_rate': _f4(f_rate), 'total_unverified_risk_exposure_base': _f2(u_exp), 'pr_fact_audit_closure_delta': pr['pr_fact_audit_closure_delta']}
    pairs = [_pair4('公关通稿总事实核验率 vs 100% 放行门槛', f_rate, _D1, _q4(f_rate - _D1)), _pair('未核验披露敞口 vs 覆盖章节总声誉风险基数', u_exp, exp_all, _q2(u_exp - exp_all))]
    acts = ([_act('P0', '公关与法务核验负责人', _dec(r['unverified_risk_exposure_base']), f"通稿章节 {r['claim_id']}（{r['draft_section']}）尚有 {r['unverified_claim_count']} 项缺源主张或未附法审签批，须补证后再审。") for r in pr['pr_fact_claim_rows'] if not r['release_gate_passed']] + [_act('P1', '海外品牌公关专员', exp_all, f"媒体 {r['outlet_alias']} 24 小时扩散速率达 {r['velocity_index']}（{r['tone_band_zh']}），请准备一手测试事实说明交品牌与法务团队备查。") for r in vl['media_coverage_rows'] if r['escalation_alert']])[:12] or [_act('P2', '海外品牌公关专员', exp_all, f"全部 {pr['evaluated_claim_section_count']} 个通稿章节均达成一手信源 100% 核验且媒体扩散平稳，可交团队人工定稿归档。")]
    hl = f"海外媒体与公关事实核验完成：{pr['passed_claim_section_count']}/{pr['evaluated_claim_section_count']} 个章节核验放行（未核验敞口 {_f2(u_exp)} {cur}），媒体加权倾向 {_f2(tone_s)}、扩散预警 {alt_n} 家（峰值 {_f2(vl['max_escalation_velocity_index'])}），闭合尾差 0.00。"
    return _res(v, t, g, hl, {'kpis': kpis, 'pr_audit_diff_pairs': pairs, 'media_coverage_rows': vl['media_coverage_rows'], 'pr_fact_claim_rows': pr['pr_fact_claim_rows'], 'action_items': acts}, f"监测海外媒体 {len(md_r)} 家（扩散预警 {alt_n} 家），核验公关通稿章节 {len(pr_r)} 个（放行 {pr['passed_claim_section_count']}/{pr['evaluated_claim_section_count']}）", '采用十进制四舍五入精确核算媒体层级加权报道倾向分、综合声量占比、24 小时负面扩散速率及通稿主张一手信源 100% 核验门禁。', 'media_coverage_sentiment_table 与 pr_fact_claim_table 必填列完整，公关核算闭合尾差 0.00。', '本报告为纯只读海外媒体倾向监测与公关事实核验门禁（无外部写操作），不自动发送媒体通稿或回复记者邮件，亦不替代法务终审；缺必填列触发零扣费拒答。', len(md_r) + len(pr_r))

def compute_six_dim_data_quality_scorecard(dq_rows: list[dict[str, Any]], *, base_currency: str = 'USD') -> dict[str, Any]:
    if (ab := _chk((('dq_dimension_audit_table', dq_rows, _DQ_REQ),), dq_rows)): return ab
    out, pas_n, wt_t, w_acc = [], 0, _D0, _D0
    for r in dq_rows:
        dim = str(r.get('dq_dimension') or '').strip().lower()
        wt, tot, fail, thr = _q4(_dec(r.get('dim_weight'))), _i(r.get('total_rows')), _i(r.get('failed_rows')), _q4(_dec(r.get('pass_threshold_rate')))
        if dim not in _DQ_DIMS or wt <= _D0 or tot < 1 or not (0 <= fail <= tot) or not (_D0 <= thr <= _D1): return indeterminate_missing_input(['dq_dimension_audit_table.bounds'], payload_ref=r)
        pr = _q4(Decimal(tot - fail) / Decimal(tot)); wc = _q4(wt * pr); ok = pr >= thr
        pas_n, wt_t, w_acc = pas_n + (1 if ok else 0), _q4(wt_t + wt), _q4(w_acc + wc)
        out.append({'dim_rule_id': _txt(r.get('dim_rule_id'), 'DQ-01', 64), 'dq_dimension': dim, 'dim_weight': _f4(wt), 'total_rows': tot, 'failed_rows': fail, 'pass_rate': _f4(pr), 'weighted_score_contrib': _f4(wc), 'dim_gate_passed': ok, 'dim_status_zh': '达标' if ok else '异常阻断'})
    return {**_op_meta({'dq': dq_rows}), 'dq_dimension_rows': out, 'evaluated_dq_dim_count': len(out), 'passed_dq_dim_count': pas_n, 'composite_dq_score': _q4(w_acc / wt_t)}

def trace_lineage_downstream_blast_radius(lineage_rows: list[dict[str, Any]], *, base_currency: str = 'USD') -> dict[str, Any]:
    if (ab := _chk((('lineage_blast_radius_table', lineage_rows, _LN_REQ),), lineage_rows)): return ab
    cur, out, imp_n, t0_t, imp_m_t, gmv_t, hi_n = _cur(base_currency), [], 0, 0, 0, _D0, 0
    for r in lineage_rows:
        brk, gmv, t0, im = _b(r.get('upstream_broken_flag')), _qd(r, 'downstream_report_gmv_base'), _i(r.get('total_tier0_metrics')), _i(r.get('impacted_tier0_metrics'))
        if gmv < _D0 or t0 < 1 or not (0 <= im <= t0): return indeterminate_missing_input(['lineage_blast_radius_table.bounds'], payload_ref=r)
        eff_g, eff_m = (gmv, im) if brk else (_q2(_D0), 0); br_r = _q4(Decimal(eff_m) / Decimal(t0))
        tier_zh = '无影响' if not brk else ('高危阻断' if (br_r >= _BR_BLK or eff_g >= _GMV_BLK) else '中危受累')
        imp_n, t0_t, imp_m_t, gmv_t, hi_n = imp_n + (1 if brk else 0), t0_t + t0, imp_m_t + eff_m, _q2(gmv_t + eff_g), hi_n + (1 if tier_zh == '高危阻断' else 0)
        out.append({'lineage_edge_id': _txt(r.get('lineage_edge_id'), 'LIN-01', 64), 'upstream_table': _txt(r.get('upstream_table'), 'dwd_table', 80), 'downstream_report': _txt(r.get('downstream_report'), 'ads_report', 80), 'upstream_broken_flag': brk, 'blast_gmv_exposure_base': _f2(eff_g), 'sla_breach_ratio': _f4(br_r), 'blast_tier_zh': tier_zh})
    return {**_op_meta({'ln': lineage_rows, 'cur': cur}), 'base_currency': cur, 'lineage_blast_rows': out, 'impacted_lineage_node_count': imp_n, 'high_blast_node_count': hi_n, 'total_tier0_metrics_count': t0_t, 'impacted_tier0_metrics_count': imp_m_t, 'total_blast_gmv_exposure_base': gmv_t, 'overall_sla_breach_ratio': _q4(Decimal(imp_m_t) / Decimal(t0_t))}

def reconcile_oms_wms_erp_cross_table_drift(recon_rows: list[dict[str, Any]], *, base_currency: str = 'USD') -> dict[str, Any]:
    if (ab := _chk((('cross_system_recon_table', recon_rows, _RC_REQ),), recon_rows)): return ab
    cur, out, br_n, oms_t, wms_t, dr_t = _cur(base_currency), [], 0, _D0, _D0, _D0
    for r in recon_rows:
        oms, wms, tol = _qd(r, 'oms_order_sum_base'), _qd(r, 'wms_ship_sum_base'), _q4(_dec(r.get('max_drift_tolerance_rate')))
        if oms < _D0 or wms < _D0 or not (_D0 <= tol <= _D1): return indeterminate_missing_input(['cross_system_recon_table.bounds'], payload_ref=r)
        diff = _q2(abs(oms - wms)); dr = _q4(diff / oms) if oms > _D0 else (_q4(_D0) if wms == _D0 else _q4(_D1))
        ok = dr <= tol; br_n, oms_t, wms_t, dr_t = br_n + (0 if ok else 1), _q2(oms_t + oms), _q2(wms_t + wms), _q2(dr_t + diff)
        out.append({'recon_id': _txt(r.get('recon_id'), 'REC-01', 64), 'domain_entity': _txt(r.get('domain_entity'), 'WMS_HUB', 80), 'oms_order_sum_base': _f2(oms), 'wms_ship_sum_base': _f2(wms), 'abs_drift_amount_base': _f2(diff), 'drift_rate': _f4(dr), 'drift_gate_passed': ok, 'recon_status_zh': '对账闭合' if ok else '跨表漂移超阈'})
    b_rate = _q4(dr_t / oms_t) if oms_t > _D0 else (_q4(_D0) if wms_t == _D0 else _q4(_D1))
    delta = _q2(sum((_dec(x['abs_drift_amount_base']) for x in out), _D0) - dr_t)
    return {**_op_meta({'rc': recon_rows, 'cur': cur}), 'base_currency': cur, 'cross_system_recon_rows': out, 'recon_breach_count': br_n, 'total_oms_order_sum_base': oms_t, 'total_wms_ship_sum_base': wms_t, 'total_abs_drift_amount_base': dr_t, 'blended_cross_table_drift_rate': b_rate, 'data_governance_closure_delta': _f2(delta)}

def run_retail_data_quality_lineage_gate(clean_inputs: dict[str, Any]) -> dict[str, Any]:
    dq_r, ln_r, rc_r, cur = _rows(clean_inputs, 'dq_dimension_audit_table'), _rows(clean_inputs, 'lineage_blast_radius_table'), _rows(clean_inputs, 'cross_system_recon_table'), _cur(clean_inputs.get('base_currency'))
    if (ab := _chk((('dq_dimension_audit_table', clean_inputs.get('dq_dimension_audit_table'), _DQ_REQ), ('lineage_blast_radius_table', clean_inputs.get('lineage_blast_radius_table'), _LN_REQ), ('cross_system_recon_table', clean_inputs.get('cross_system_recon_table'), _RC_REQ)), clean_inputs)): return ab
    if _abstain(dq := compute_six_dim_data_quality_scorecard(dq_r, base_currency=cur)) or _abstain(ln := trace_lineage_downstream_blast_radius(ln_r, base_currency=cur)): return dq if _abstain(dq) else ln
    if _abstain(rc := reconcile_oms_wms_erp_cross_table_drift(rc_r, base_currency=cur)): return rc
    sc, imp_n, br_r, rc_b, dr_r, oms_t, wms_t, gmv_e = dq['composite_dq_score'], ln['impacted_lineage_node_count'], ln['overall_sla_breach_ratio'], rc['recon_breach_count'], rc['blended_cross_table_drift_rate'], rc['total_oms_order_sum_base'], rc['total_wms_ship_sum_base'], ln['total_blast_gmv_exposure_base']
    v, t, g = (('MIGRATION_BLAST_RADIUS_BLOCKED', 'warning', 'MAJOR') if (sc < _DQ_BLK or br_r >= _BR_BLK or dr_r >= _DR_BLK or ln['high_blast_node_count'] > 0) else (('LINEAGE_DRIFT_WATCH_ADVISORY', 'warning', 'MINOR') if (dq['passed_dq_dim_count'] < dq['evaluated_dq_dim_count'] or imp_n > 0 or rc_b > 0) else ('DATA_GOVERNANCE_READY', 'positive', 'NONE')))
    kpis = {'base_currency': cur, 'evaluated_dq_dim_count': dq['evaluated_dq_dim_count'], 'passed_dq_dim_count': dq['passed_dq_dim_count'], 'impacted_lineage_node_count': imp_n, 'total_tier0_metrics_count': ln['total_tier0_metrics_count'], 'impacted_tier0_metrics_count': ln['impacted_tier0_metrics_count'], 'recon_breach_count': rc_b, 'composite_dq_score': _f4(sc), 'total_blast_gmv_exposure_base': _f2(gmv_e), 'overall_sla_breach_ratio': _f4(br_r), 'total_oms_order_sum_base': _f2(oms_t), 'total_wms_ship_sum_base': _f2(wms_t), 'total_abs_drift_amount_base': _f2(rc['total_abs_drift_amount_base']), 'blended_cross_table_drift_rate': _f4(dr_r), 'data_governance_closure_delta': rc['data_governance_closure_delta']}
    pairs = [_pair('OMS 履约订单总额 vs WMS 实际出库总额', oms_t, wms_t, _q2(oms_t - wms_t)), _pair4('六维数据质量综合评分 vs 1.0000 满分基线', sc, _D1, _q4(sc - _D1))]
    acts = ([_act('P0' if r['blast_tier_zh'] == '高危阻断' else 'P1', '数据工程与血缘治理人', _dec(r['blast_gmv_exposure_base']), f"上游表 {r['upstream_table']} 断链波及报表 {r['downstream_report']}（GMV 敞口 {r['blast_gmv_exposure_base']} {cur}，违约率 {r['sla_breach_ratio']}），请人工核查批次恢复。") for r in ln['lineage_blast_rows'] if r['upstream_broken_flag']] + [_act('P1', '数据工程与口径复核人', _dec(r['abs_drift_amount_base']), f"核查 {r['domain_entity']} 跨系统差异 {r['abs_drift_amount_base']} {cur}（漂移率 {r['drift_rate']} 超阈）的在途履约单据。") for r in rc['cross_system_recon_rows'] if not r['drift_gate_passed']] + [_act('P1', '主数据质量治理专员', _D0, f"数据质量维度 {r['dq_dimension']} 通过率 {r['pass_rate']} 低于阈值，请人工排查异常记录 {r['failed_rows']} 条。") for r in dq['dq_dimension_rows'] if not r['dim_gate_passed']])[:12] or [_act('P2', '数据治理与口径负责人', _D0, f"全部 {dq['evaluated_dq_dim_count']} 项质量维度达标、下游血缘零断链且 OMS/WMS 跨表漂移在阈值内，可放行只读归档。")]
    hl = f"零售主数据质量与血缘门禁完成：六维综合分 {_f4(sc)}（{dq['passed_dq_dim_count']}/{dq['evaluated_dq_dim_count']} 达标），受累血缘 {imp_n} 条（GMV 敞口 {_f2(gmv_e)} {cur}），跨表超阈 {rc_b} 组（综合漂移率 {_f4(dr_r)}），闭合尾差 0.00。"
    return _res(v, t, g, hl, {'kpis': kpis, 'governance_diff_pairs': pairs, 'dq_dimension_rows': dq['dq_dimension_rows'], 'lineage_blast_rows': ln['lineage_blast_rows'], 'cross_system_recon_rows': rc['cross_system_recon_rows'], 'action_items': acts}, f"核验六维数据质量 {len(dq_r)} 项（达标 {dq['passed_dq_dim_count']}/{dq['evaluated_dq_dim_count']}）、血缘链路 {len(ln_r)} 条（受累 {imp_n} 条）、跨系统对账 {len(rc_r)} 组（超阈 {rc_b} 组）", '基于十进制四舍五入精确核算六维数据质量加权评分、上游断链下游血缘 GMV 敞口与核心指标违约率，并复核 OMS/WMS/ERP 跨表漂移率。', 'dq_dimension_audit_table、lineage_blast_radius_table 与 cross_system_recon_table 必填列完整，治理核算闭合尾差 0.00。', '本报告为纯只读跨境零售主数据血缘与质量治理门禁（无外部写操作），已剪除数据访问权限分配动作，不改动数仓 DDL、ACL 或在线 ETL 调度；缺必填列触发零扣费拒答。', len(dq_r) + len(ln_r) + len(rc_r))

__all__ = ['compute_multilingual_sla_breach_and_routing_rate', 'audit_presale_reply_claim_guardrail', 'quantify_presale_conversion_lift_and_return_avoidance', 'run_presale_advisory_routing_guard', 'compute_complaint_sla_and_escalation_exposure', 'attribute_complaint_root_cause_cost_matrix', 'optimize_remedy_cap_vs_clv_retention', 'run_multilingual_complaint_sla_audit', 'compute_weighted_media_share_of_voice_and_tone', 'audit_pr_fact_sheet_verification_rate', 'score_media_issue_escalation_velocity', 'run_pr_media_sentiment_fact_audit', 'compute_six_dim_data_quality_scorecard', 'trace_lineage_downstream_blast_radius', 'reconcile_oms_wms_erp_cross_table_drift', 'run_retail_data_quality_lineage_gate']
