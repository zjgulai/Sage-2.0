"""Declarative 6-stage workflow pack execution runner (`StoreQuote` -> `StoreRun`)."""
from __future__ import annotations

from decimal import Decimal
import hashlib, json, uuid  # noqa: E401
from pathlib import Path
from typing import Any
from django.utils import timezone
from jsonschema import Draft202012Validator, ValidationError

from . import store_sdp01_adapter, store_wf_calculators as calc, store_wf_tabular as tabular
from .models import StoreDeliverable, StoreFile
from .store_sdp01_bundle_deliverables import sanitize_seller_deliverable_text
from .store_v2_serializers import D04_05_SELLER_SANITIZATION_RULES, scan_seller_payload_leaks
from .store_v2_workflow_packs import get_workflow_pack_spec

SKILL_PACKS_DIR = Path(__file__).resolve().parent / 'skill_packs'
_WEB_RUN_BASE = 'https://sagegogo.com/store/run/?workflow='
_DELIV_CT = {'workbook': 'application/x-xlsx', 'report': 'text/markdown; charset=utf-8', 'result_json': 'application/json; charset=utf-8', 'ui_blocks': 'application/json; charset=utf-8'}
_KPI_COLS = (
    ('交易日口径应入账', 'expected_txn_basis_total'), ('结算日口径应入账', 'expected_settle_basis_total'), ('汇兑时差', 'fx_timing_diff_total'),
    ('财务账面实入账', 'actual_booked_total'), ('对账净差异', 'net_variance_total'), ('调账闭合尾差', 'reconciliation_closure_delta'),
    ('分摊前毛利', 'gross_profit_total'), ('分摊公共费用', 'allocated_pool_expense_total'), ('分摊后经营利润', 'operating_profit_total'),
    ('经营利润率(%)', 'operating_margin_pct'), ('保本ROAS', 'breakeven_roas'), ('瀑布闭合尾差', 'waterfall_closure_delta'),
)


def _resolve_wf_file(account: Any, raw_id: Any, *, user: Any = None, key: Any = None) -> StoreFile:
    from .store_runs import StoreError
    try:
        fid = uuid.UUID(str(raw_id))
    except ValueError:
        raise StoreError('INPUT_INVALID', 422, '表格文件编号格式无效，请重新上传。') from None
    row = StoreFile.objects.select_related('run').filter(pk=fid, account=account, purpose='wf_table', deleted_at__isnull=True).first()
    owner_ok = row is not None and (row.key_id == key.pk if key is not None else (user is None or row.uploaded_by_id == user.pk))
    if not owner_ok or not (row.run is None or row.run.state == 'failed') or row.expires_at <= timezone.now():
        raise StoreError('INPUT_INVALID', 422, '表格文件已过期或不可用，请重新上传。')
    return row


def _bind_file_ref(sf: StoreFile) -> dict[str, str]:
    return {'file_id': str(sf.pk), 'format': 'xlsx' if sf.content_type == 'application/x-xlsx' else 'csv', 'filename': sf.filename}


def normalize_workflow_pack_quote_input(account: Any, slug: str, *, file_ids: list[str], extra: dict[str, Any] | None, user: Any = None, key: Any = None) -> tuple[dict[str, Any], list[Any], int, str]:
    from .store_runs import StoreError
    if (spec := get_workflow_pack_spec(slug)) is None:
        raise StoreError('WORKFLOW_NOT_FOUND', 404, '未找到对应的声明式工作流包。')
    inputs = (extra.get('inputs') if isinstance(extra, dict) and isinstance(extra.get('inputs'), dict) else (extra if isinstance(extra, dict) else {}))
    slots = [str(u['slot']) for u in (spec['workflow_ir']['stages']['input_gate'].get('tabular_uploads') or ()) if isinstance(u, dict) and u.get('slot')]
    quote_in = {k: v for k, v in inputs.items() if k not in set(slots) and v is not None}
    preview, resolved, rem = dict(quote_in), {}, [str(f) for f in (file_ids or ()) if str(f).strip()]
    for slot in slots:
        val = inputs.get(slot)
        if isinstance(val, dict) and val.get('file_id'):
            sf = _resolve_wf_file(account, val['file_id'], user=user, key=key)
            ref = _bind_file_ref(sf)
            resolved[str(sf.pk)], quote_in[slot], preview[slot] = sf, ref, {**ref, 'columns': [], 'rows': []}
            if str(sf.pk) in rem:
                rem.remove(str(sf.pk))
        elif isinstance(val, dict) and ('columns' in val or 'rows' in val):
            quote_in[slot] = preview[slot] = val
        elif rem:
            sf = _resolve_wf_file(account, rem.pop(0), user=user, key=key)
            ref = _bind_file_ref(sf)
            resolved[str(sf.pk)], quote_in[slot], preview[slot] = sf, ref, {**ref, 'columns': [], 'rows': []}
    try:
        Draft202012Validator(spec['input_schema']).validate(preview)
    except ValidationError as exc:
        raise StoreError('INPUT_INVALID', 422, f'工作流输入校验失败：{exc.message}') from None
    return quote_in, list(resolved.values()), 1, ''


def workflow_pack_quote_summary(quote: Any, lang: str = 'zh') -> str:
    price, ph = quote.unit_price, ((' · 占位价' if lang != 'en' else ' · placeholder price') if quote.price_placeholder else '')
    if quote.beta:
        return (f'预计消耗 0 credit（内测期间不收费，原价 {price} credits / 次{ph}）' if lang != 'en' else f'Estimated 0 credits (free during beta; list price {price} credits / run{ph})')
    return (f'预计消耗 {quote.max_credits} credits（{price} credits / 次；缺必填列时触发零扣费拒答保护{ph}）' if lang != 'en' else f'Estimated {quote.max_credits} credits ({price} credits / run; 0 credit if required columns are missing{ph})')


def _sanitize_tree(value: Any) -> Any:
    if isinstance(value, dict):
        return {k: _sanitize_tree(v) for k, v in value.items()}
    if isinstance(value, list):
        return [_sanitize_tree(v) for v in value]
    return sanitize_seller_deliverable_text(store_sdp01_adapter.strip_html_and_bidi(value)) if isinstance(value, str) else value


def _load_rubric_titles(slugs: list[str]) -> list[str]:
    titles: list[str] = []
    for r_slug in slugs:
        if (fp := SKILL_PACKS_DIR / str(r_slug) / 'meta.json').is_file():
            try:
                if (name := str(json.loads(fp.read_text(encoding='utf-8')).get('name_zh') or '').strip()):
                    titles.append(sanitize_seller_deliverable_text(name))
            except (OSError, ValueError):
                pass
    return titles


def _assert_cleanroom_24(payload: Any) -> None:
    if scan_seller_payload_leaks(payload):
        raise ValueError('WF_PACK_CLEANROOM_LEAK_BLOCKED')
    raw = json.dumps(payload, ensure_ascii=False)
    for rid, rx in D04_05_SELLER_SANITIZATION_RULES:
        if rx.search(raw):
            raise ValueError(f'WF_PACK_D04_05_BLOCKED:{rid}')


def _build_actions(classified: dict[str, Any], pnl: dict[str, Any]) -> list[dict[str, str]]:
    return ([{'priority': 'P0' if b['materiality_grade_zh'].startswith('高') else ('P1' if b['materiality_grade_zh'].startswith('中') else 'P2'),
              'owner_role_zh': '跨境财务对账专员', 'expected_impact_base': b['adjustment_base'],
              'summary_zh': f"核查批次 {b['batch_id']}（{b['marketplace']}）{b['variance_type_zh']}，建议人工复核调账 {b['adjustment_base']}。"}
             for b in classified['batch_variances'] if calc._dec(b['variance_base']) != 0]
            + [{'priority': 'P1', 'owner_role_zh': '站点经营负责人', 'expected_impact_base': r['operating_profit_base'],
                'summary_zh': f"复核 {r['sku_code']} 在 {r['marketplace']} 的分摊后亏损（经营利润 {r['operating_profit_base']}）。"}
               for r in pnl['sku_channel_pnl'] if r['health_tag_zh'] == '亏损待治理'])[:12]


def _build_report_md(slug: str, name_zh: str, res: dict[str, Any]) -> str:
    ev, det = res['evidence_passport'], res.get('deterministic_outputs')
    lines = [f'# {name_zh}', '', f"- 裁决结论：{res['verdict']} · {res['headline_zh']}", f"- 核算周期：{ev['period_window']} · 样本概况：{ev['sample_size_summary']}"]
    if det is None:
        lines.extend(['- 计费保护：已触发零扣费拒答保护，本次 0 credit，预占额度全额释放。', f"- 缺失必填字段：{', '.join(res['missing_fields'])}"])
    else:
        k = det['kpis']
        lines.extend(['', '## 核心对账与损益指标', f"- 交易日/账面实入账：{k['expected_txn_basis_total']} / {k['actual_booked_total']} {k['base_currency']}",
                      f"- 对账净差异额：{k['net_variance_total']} {k['base_currency']}（闭合尾差 {k['reconciliation_closure_delta']}）",
                      f"- 分摊前毛利 / 经营利润：{k['gross_profit_total']} / {k['operating_profit_total']} {k['base_currency']}",
                      f"- 经营利润率 / 保本 ROAS：{k['operating_margin_pct']}% / {k['breakeven_roas']}x"])
    lines.extend(['', '## 证据护照与只读边界', f"- 核算方法：{ev['methodology_zh']}", f"- 边界声明：{ev['abstention_boundaries_zh']}",
                  f"- 输入快照校验：{ev['input_snapshot_sha256']}", f"- 在线运行入口：{_WEB_RUN_BASE}{slug}", ''])
    return sanitize_seller_deliverable_text('\n'.join(lines))


def _build_workbook(res: dict[str, Any]) -> bytes:
    det = res.get('deterministic_outputs')
    if det is None:
        return tabular.build_xlsx_workbook([('缺字段零扣费说明', ['项目', '说明'], [['裁决', res['verdict']], ['说明', res['headline_zh']], ['缺失字段', ', '.join(res['missing_fields'])]])])
    k = det['kpis']
    sheets: list[tuple[str, list[str], list[list[Any]]]] = [
        ('对账汇总', ['指标', '数值'], [['基础币种', k['base_currency']], *([lbl, Decimal(k[key])] for lbl, key in _KPI_COLS)]),
        ('批次差异调账', ['批次号', '站点', '币种', '应入账', '实入账', '差异额', '调账额', '差异归因', '评级'], [
            [r['batch_id'], r['marketplace'], r['currency'], Decimal(r['expected_base']), Decimal(r['booked_base']),
             Decimal(r['variance_base']), Decimal(r['adjustment_base']), r['variance_type_zh'], r['materiality_grade_zh']] for r in det['batch_variances']]),
        ('SKU站点损益', ['商品编码', '站点', '净结算收入', '分摊前毛利', '分摊公共费用', '经营利润', '经营利润率(%)', '盈利状态'], [
            [r['sku_code'], r['marketplace'], Decimal(r['net_revenue_base']), Decimal(r['gross_profit_base']),
             Decimal(r['allocated_expense_base']), Decimal(r['operating_profit_base']), Decimal(r['operating_margin_pct']), r['health_tag_zh']] for r in det['sku_channel_pnl']]),
    ]
    if det['cost_pool_allocations']:
        sheets.append(('费用池分摊', ['费用池', '名称', '动因', '池总额', '分摊合计', '尾差吸收单元', '尾差调整', '残差'], [
            [p['pool_id'], p['pool_name_zh'], p['driver_name'], Decimal(p['pool_total_base']), Decimal(p['sum_cells_base']),
             p['penny_plug_cell_id'], Decimal(p['penny_plug_delta_base']), Decimal(p['post_plug_residual_base'])] for p in det['cost_pool_allocations']]))
    return tabular.build_xlsx_workbook(sheets)


def execute_workflow_pack_payload(spec: dict[str, Any], hydrated_inputs: dict[str, Any]) -> dict[str, Any]:
    slug, meta, wf_ir = spec['slug'], spec['meta'], spec['workflow_ir']
    upload_specs = wf_ir['stages']['input_gate'].get('tabular_uploads') or []
    tables = {u['slot']: hydrated_inputs[u['slot']] for u in upload_specs if isinstance(hydrated_inputs.get(u['slot']), dict)}
    missing = list(dict.fromkeys([*calc.check_required_columns(tables, upload_specs),
                                  *(f"{u['slot']}.rows" for u in upload_specs if u.get('required') and u['slot'] in tables and not (tables[u['slot']].get('rows') or []))]))
    snap_sha, period = calc.compute_input_hash(hydrated_inputs), str(hydrated_inputs.get('settlement_period') or '2026-12')
    out_ver = spec['output_schema']['properties']['schema_version']['const']
    filenames = {'workbook': f'{slug}-{period}.xlsx', 'report': f'{slug}-{period}.md', 'result_json': f'{slug}-{period}.json', 'ui_blocks': f'{slug}-{period}-view.json'}
    dl_files = {f'{k}_filename': filenames[k] for k in ('workbook', 'report', 'result_json')}
    rubrics = _load_rubric_titles(wf_ir['stages']['expert_reasoning'].get('attached_skill_rubrics') or [])
    r_note = f"；复核参考：{', '.join(rubrics)}" if rubrics else ''
    if missing:
        abst = calc.indeterminate_missing_input(missing, payload_ref=hydrated_inputs)
        result_json = _sanitize_tree({
            'schema_version': out_ver, 'verdict': abst['verdict'], 'headline_zh': '必填对账字段缺失，已触发零扣费拒答保护并全额释放预占额度',
            'status_tone': 'neutral', 'severity_grade': 'ABSTAINED', 'missing_fields': missing,
            'settlement_accounting': {'run_stop_state': 'completed_abstained', 'quota_settlement_state': 'released_zero_credit', 'billable': False}, 'deterministic_outputs': None,
            'evidence_passport': {'sample_size_summary': f'缺少 {len(missing)} 项必填表结构输入', 'period_window': period, 'methodology_zh': f'输入门禁检测必填列完整性，缺列即触发只读零扣费拒答{r_note}。',
                                  'data_completeness_zh': f'缺失字段：{", ".join(missing[:8])}', 'abstention_boundaries_zh': '禁止在必填对账字段缺失时补猜数值或强行平账，所有输出仅作只读核验。', 'input_snapshot_sha256': snap_sha},
            'download_files': dl_files,
        })
        sample_count, billable_count, res_state, stop_7x7, settle_7x7 = 0, 0, 'abstained', 'aborted_quality_gate', 'released_zero_credit'
    else:
        clean = _sanitize_tree(hydrated_inputs)
        o_rows, s_rows, p_rows = clean['orders_table']['rows'], clean['settlement_table']['rows'], (clean.get('cost_pool_table') or {}).get('rows') or []
        b_cur, fx_b = str(clean.get('base_currency') or 'USD'), str(clean.get('fx_basis') or 'trade_date_weighted')
        reconciled = calc.reconcile_dual_basis_revenue(o_rows, s_rows, base_currency=b_cur, fx_basis=fx_b)
        classified = calc.classify_revenue_variances(reconciled, materiality_threshold=calc._dec(clean.get('variance_materiality_threshold'), '0.0050'))
        pnl = calc.build_pnl_margin_waterfall(o_rows, s_rows, cost_pool_rows=p_rows, sku_channel_drivers=clean.get('sku_channel_drivers'), base_currency=b_cur, fx_basis=fx_b)
        verdict = classified['verdict']
        headline = ('月度多平台结算双口径对账与损益瀑布已闭合通过，尾差为零' if verdict == 'RECONCILED_PASS'
                    else f"检出 {len(reconciled['batches'])} 个结算批次存在待复核差异（净差异 {reconciled['totals']['net_variance_total']} {b_cur}），已生成零尾差调账清单")
        result_json = _sanitize_tree({
            'schema_version': out_ver, 'verdict': verdict, 'headline_zh': headline, 'status_tone': 'positive' if verdict == 'RECONCILED_PASS' else 'warning',
            'severity_grade': classified['severity_grade'], 'missing_fields': [],
            'settlement_accounting': {'run_stop_state': 'completed', 'quota_settlement_state': 'captured', 'billable': True},
            'deterministic_outputs': {'kpis': {'base_currency': b_cur, **reconciled['totals'], **pnl['totals']}, 'dual_basis_pairs': reconciled['dual_basis_pairs'],
                                      'waterfall_steps': pnl['waterfall_steps'], 'batch_variances': classified['batch_variances'], 'sku_channel_pnl': pnl['sku_channel_pnl'],
                                      'cost_pool_allocations': pnl['cost_pool_allocations'], 'action_items': _build_actions(classified, pnl)},
            'evidence_passport': {'sample_size_summary': f'订单 {len(o_rows)} 条 · 结算批次 {len(s_rows)} 条 · 费用池 {len(p_rows)} 项', 'period_window': period,
                                  'methodology_zh': f'全链路采用纯十进制确定性算子执行双口径收入对账与最大单元尾差吸收分摊{r_note}。', 'data_completeness_zh': '订单表与结算表全部必填字段齐套，已完成零尾差闭合校验。',
                                  'abstention_boundaries_zh': '仅提供只读经营对账与分摊诊断，不自动过账至外部财务或店铺系统。', 'input_snapshot_sha256': snap_sha},
            'download_files': dl_files,
        })
        sample_count, billable_count, res_state, stop_7x7, settle_7x7 = len(o_rows) + len(s_rows), 1, 'succeeded', 'completed_ok', 'settled_full'
    _assert_cleanroom_24(result_json)
    Draft202012Validator(spec['output_schema']).validate(result_json)
    ui_blocks = {**spec['view_template'], 'data': result_json}
    return {'result_json': result_json, 'ui_blocks': ui_blocks, 'report_md': _build_report_md(slug, meta['name_zh'], result_json),
            'workbook_bytes': _build_workbook(result_json), 'filenames': filenames, 'valid_sample_count': sample_count,
            'billable_count': billable_count, 'result_state': res_state, 'run_stop_state': stop_7x7, 'quota_settlement_state': settle_7x7}


def _hydrate_run_inputs(run: Any, spec: dict[str, Any]) -> dict[str, Any]:
    from . import store_runs
    hydrated = dict(run.engine.get('input')) if isinstance(run.engine, dict) and isinstance(run.engine.get('input'), dict) else {}
    for u in (spec['workflow_ir']['stages']['input_gate'].get('tabular_uploads') or ()):
        slot, val = u['slot'], hydrated.get(u['slot'])
        if isinstance(val, dict) and val.get('file_id') and 'rows' not in val:
            sf = StoreFile.objects.filter(pk=val['file_id'], account=run.account, purpose='wf_table', deleted_at__isnull=True).first()
            blob = store_runs.read_file(sf.storage_name) if sf is not None else None
            if sf is None or blob is None:
                hydrated.pop(slot, None)
                continue
            _, cols, rows = tabular.sniff_and_validate_tabular_upload(sf.filename, blob, max_rows=int(u.get('max_rows') or tabular.MAX_ROWS))
            hydrated[slot] = {**val, 'columns': cols, 'rows': rows}
    return hydrated


def submit_workflow_pack_run(run: Any) -> Any:
    from . import store_runs
    if (spec := get_workflow_pack_spec(run.workflow_id)) is None:
        return store_runs.finalize(run.pk, 'failed', failure='ENGINE_UNAVAILABLE')
    try:
        payload = execute_workflow_pack_payload(spec, _hydrate_run_inputs(run, spec))
    except (tabular.TabularParseError, ValidationError, ValueError):
        return store_runs.finalize(run.pk, 'failed', failure='INPUT_REJECTED')
    blobs = {'workbook': payload['workbook_bytes'], 'report': payload['report_md'].encode('utf-8'),
             'result_json': json.dumps(payload['result_json'], ensure_ascii=False, indent=2).encode('utf-8'),
             'ui_blocks': json.dumps(payload['ui_blocks'], ensure_ascii=False, indent=2).encode('utf-8')}
    for kind, raw in blobs.items():
        storage_name = f'{run.account.pk.hex}/{run.pk.hex}-{kind}'
        store_runs._write(storage_name, raw)
        StoreDeliverable.objects.update_or_create(run=run, kind=kind, defaults={'filename': payload['filenames'][kind], 'content_type': _DELIV_CT[kind],
                                                                                'size': len(raw), 'sha256': hashlib.sha256(raw).hexdigest(), 'storage_name': storage_name})
    run.job_id, run.submitted_at = run.job_id or f'wfpack-{run.number}', run.submitted_at or timezone.now()
    run.engine = {**(run.engine if isinstance(run.engine, dict) else {}), 'valid_sample_count': payload['valid_sample_count'],
                  'billable_count': payload['billable_count'], 'result_state': payload['result_state'],
                  'run_stop_state': payload['run_stop_state'], 'quota_settlement_state': payload['quota_settlement_state'], 'deliverable_view': payload['ui_blocks']}
    run.save(update_fields=['job_id', 'submitted_at', 'engine', 'updated_at'])
    return store_runs.finalize(run.pk, 'done', failure='' if payload['billable_count'] > 0 else 'INDETERMINATE_MISSING_INPUT')


def sync_workflow_pack_run(run: Any) -> Any:
    from . import store_runs
    if run.cancel_requested:
        return store_runs.finalize(run.pk, 'cancelled')
    engine = run.engine if isinstance(run.engine, dict) else {}
    return submit_workflow_pack_run(run) if 'result_state' not in engine else store_runs.finalize(
        run.pk, 'done', failure='' if int(engine.get('billable_count') or 0) > 0 else 'INDETERMINATE_MISSING_INPUT')
