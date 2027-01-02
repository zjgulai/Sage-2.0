"""Declarative 6-stage workflow pack execution runner (`StoreQuote` -> `StoreRun`)."""
from __future__ import annotations

import hashlib, json, logging, uuid  # noqa: E401
from pathlib import Path
from typing import Any
from django.utils import timezone
from jsonschema import Draft202012Validator, ValidationError

from . import store_sdp01_adapter, store_sdp01_workflow_bridge as sdp01_wf_bridge, store_wf_calculators as calc, store_wf_tabular as tabular
from .models import StoreDeliverable, StoreFile
from .store_sdp01_bundle_deliverables import sanitize_seller_deliverable_text
from .store_v2_serializers import D04_05_SELLER_SANITIZATION_RULES, scan_seller_payload_leaks
from .store_v2_workflow_packs import get_workflow_pack_spec
from .wf_ops import WF_OPERATOR_REGISTRY, WF_PACK_RUNNERS
from .wf_ops.view_builders import build_pack_report_md, build_pack_workbook, build_ui_blocks

logger = logging.getLogger('sage')
SKILL_PACKS_DIR = Path(__file__).resolve().parent / 'skill_packs'
_ST901_SLUG = 'monthly-settlement-reconciliation'
_PERIOD_KEYS = (
    'settlement_period', 'reconciliation_period', 'analysis_period', 'filing_period',
    'planning_period', 'planning_week', 'snapshot_period', 'dispatch_period',
    'audit_period', 'inspection_period', 'negotiation_period', 'review_period',
    'simulation_window', 'sourcing_period',
)
_DELIV_CT = {'workbook': 'application/x-xlsx', 'report': 'text/markdown; charset=utf-8', 'result_json': 'application/json; charset=utf-8', 'ui_blocks': 'application/json; charset=utf-8'}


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
    if quote.max_credits == 0 and not quote.beta:
        return ('内置标准示例试跑（消耗 0 credits，不占用账户余额）' if lang != 'en' else 'Built-in standard sample trial (0 credits; no account balance charged)')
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


def _resolve_period(inputs: dict[str, Any]) -> str:
    for key in _PERIOD_KEYS:
        if (val := str(inputs.get(key) or '').strip()):
            return val
    return '2026-12'


def _build_st901_actions(classified: dict[str, Any], pnl: dict[str, Any]) -> list[dict[str, str]]:
    return ([{'priority': 'P0' if b['materiality_grade_zh'].startswith('高') else ('P1' if b['materiality_grade_zh'].startswith('中') else 'P2'),
              'owner_role_zh': '跨境财务对账专员', 'expected_impact_base': b['adjustment_base'],
              'summary_zh': f"核查批次 {b['batch_id']}（{b['marketplace']}）{b['variance_type_zh']}，建议人工复核调账 {b['adjustment_base']}。"}
             for b in classified['batch_variances'] if calc._dec(b['variance_base']) != 0]
            + [{'priority': 'P1', 'owner_role_zh': '站点经营负责人', 'expected_impact_base': r['operating_profit_base'],
                'summary_zh': f"复核 {r['sku_code']} 在 {r['marketplace']} 的分摊后亏损（经营利润 {r['operating_profit_base']}）。"}
               for r in pnl['sku_channel_pnl'] if r['health_tag_zh'] == '亏损待治理'])[:12]


def _build_abstention(out_ver: str, missing: list[str], period: str, r_note: str, snap_sha: str, dl_files: dict[str, str], payload_ref: Any) -> tuple[dict[str, Any], int]:
    abst = calc.indeterminate_missing_input(missing, payload_ref=payload_ref)
    result_json = _sanitize_tree({
        'schema_version': out_ver, 'verdict': abst['verdict'], 'headline_zh': '必填字段缺失或输入不可行，已触发零扣费拒答保护并全额释放预占额度',
        'status_tone': 'neutral', 'severity_grade': 'ABSTAINED', 'missing_fields': missing, 'deterministic_outputs': None,
        'settlement_accounting': {'run_stop_state': 'completed_abstained', 'quota_settlement_state': 'released_zero_credit', 'billable': False},
        'evidence_passport': {'sample_size_summary': f'缺少 {len(missing)} 项必填表结构输入', 'period_window': period, 'methodology_zh': f'输入门禁检测必填列完整性，缺列即触发只读零扣费拒答{r_note}。',
                              'data_completeness_zh': f'缺失字段：{", ".join(missing[:8])}', 'abstention_boundaries_zh': '禁止在必填字段缺失时补猜数值或强行平账，所有输出仅作只读核验。', 'input_snapshot_sha256': snap_sha},
        'download_files': dl_files,
    })
    return result_json, 0


def _run_st901_canary(clean: dict[str, Any], out_ver: str, period: str, r_note: str, snap_sha: str, dl_files: dict[str, str]) -> tuple[dict[str, Any], int]:
    o_rows, s_rows, p_rows = clean['orders_table']['rows'], clean['settlement_table']['rows'], (clean.get('cost_pool_table') or {}).get('rows') or []
    b_cur, fx_b = str(clean.get('base_currency') or 'USD'), str(clean.get('fx_basis') or 'trade_date_weighted')
    reconciled = calc.reconcile_dual_basis_revenue(o_rows, s_rows, base_currency=b_cur, fx_basis=fx_b)
    classified = calc.classify_revenue_variances(reconciled, materiality_threshold=calc._dec(clean.get('variance_materiality_threshold'), '0.0050'))
    pnl = calc.build_pnl_margin_waterfall(o_rows, s_rows, cost_pool_rows=p_rows, sku_channel_drivers=clean.get('sku_channel_drivers'), base_currency=b_cur, fx_basis=fx_b)
    verdict = classified['verdict']
    headline = ('月度多平台结算双口径对账与损益瀑布已闭合通过，尾差为零' if verdict == 'RECONCILED_PASS'
                else f"检出 {len(reconciled['batches'])} 个结算批次存在待复核差异（净差异 {reconciled['totals']['net_variance_total']} {b_cur}），已生成零尾差调账清单")
    result_json = _sanitize_tree({
        'schema_version': out_ver, 'verdict': verdict, 'headline_zh': headline,
        'status_tone': 'positive' if verdict == 'RECONCILED_PASS' else 'warning', 'severity_grade': classified['severity_grade'], 'missing_fields': [],
        'settlement_accounting': {'run_stop_state': 'completed', 'quota_settlement_state': 'captured', 'billable': True},
        'deterministic_outputs': {'kpis': {'base_currency': b_cur, **reconciled['totals'], **pnl['totals']}, 'dual_basis_pairs': reconciled['dual_basis_pairs'],
                                  'waterfall_steps': pnl['waterfall_steps'], 'batch_variances': classified['batch_variances'],
                                  'sku_channel_pnl': pnl['sku_channel_pnl'], 'cost_pool_allocations': pnl['cost_pool_allocations'],
                                  'action_items': _build_st901_actions(classified, pnl)},
        'evidence_passport': {'sample_size_summary': f'订单 {len(o_rows)} 条 · 结算批次 {len(s_rows)} 条 · 费用池 {len(p_rows)} 项', 'period_window': period,
                              'methodology_zh': f'全链路采用纯十进制确定性算子执行双口径收入对账与最大单元尾差吸收分摊{r_note}。',
                              'data_completeness_zh': '订单表与结算表全部必填字段齐套，已完成零尾差闭合校验。',
                              'abstention_boundaries_zh': '仅提供只读经营对账与分摊诊断，不自动过账至外部财务或店铺系统。', 'input_snapshot_sha256': snap_sha},
        'download_files': dl_files,
    })
    return result_json, len(o_rows) + len(s_rows)


def execute_workflow_pack_payload(spec: dict[str, Any], hydrated_inputs: dict[str, Any], *, sample_trial: bool = False, run: Any = None, benchmark_client: Any = None) -> dict[str, Any]:
    if sample_trial or (isinstance(hydrated_inputs, dict) and '_sage_sample_trial' in hydrated_inputs):
        from . import store_wf_samples
        hydrated_inputs = store_wf_samples.strip_sample_meta(hydrated_inputs)
    slug, meta, wf_ir = spec['slug'], spec['meta'], spec['workflow_ir']
    for op_name in (wf_ir['stages']['deterministic_compute'].get('internal_python_ops') or ()):
        if op_name not in WF_OPERATOR_REGISTRY:
            raise ValueError(f'WF_PACK_UNKNOWN_OPERATOR:{slug}:{op_name}')
    upload_specs = wf_ir['stages']['input_gate'].get('tabular_uploads') or []
    tables = {u['slot']: hydrated_inputs[u['slot']] for u in upload_specs if isinstance(hydrated_inputs.get(u['slot']), dict)}
    col_missing = calc.check_required_columns(tables, upload_specs)
    row_missing = [f"{u['slot']}.rows" for u in upload_specs if u.get('required') and u['slot'] in tables
                   and not any(m.startswith(f"{u['slot']}.") for m in col_missing) and not (tables[u['slot']].get('rows') or [])]
    missing = sorted(dict.fromkeys([*col_missing, *row_missing]))
    snap_sha, period = calc.compute_input_hash(hydrated_inputs), _resolve_period(hydrated_inputs)
    out_ver = spec['output_schema']['properties']['schema_version']['const']
    filenames = {'workbook': f'{slug}-{period}.xlsx', 'report': f'{slug}-{period}.md', 'result_json': f'{slug}-{period}.json', 'ui_blocks': f'{slug}-{period}-view.json'}
    dl_files = {f'{k}_filename': filenames[k] for k in ('workbook', 'report', 'result_json')}
    rubrics = _load_rubric_titles(wf_ir['stages']['expert_reasoning'].get('attached_skill_rubrics') or [])
    r_note = f"；复核参考：{', '.join(rubrics)}" if rubrics else ''
    if missing:
        result_json, sample_count = _build_abstention(out_ver, missing, period, r_note, snap_sha, dl_files, hydrated_inputs)
    elif slug == _ST901_SLUG:
        result_json, sample_count = _run_st901_canary(_sanitize_tree(hydrated_inputs), out_ver, period, r_note, snap_sha, dl_files)
    else:
        if (runner := WF_PACK_RUNNERS.get(slug)) is None:
            raise ValueError(f'WF_PACK_RUNNER_MISSING:{slug}')
        out = runner(_sanitize_tree(hydrated_inputs))
        if out.get('verdict') == 'INDETERMINATE_MISSING_INPUT':
            result_json, sample_count = _build_abstention(out_ver, sorted(dict.fromkeys(out.get('missing_columns') or ['input'])), period, r_note, snap_sha, dl_files, hydrated_inputs)
        else:
            meth = str(out['methodology_zh']).rstrip('。')
            result_json = _sanitize_tree({
                'schema_version': out_ver, 'verdict': out['verdict'], 'headline_zh': out['headline_zh'], 'status_tone': out['status_tone'],
                'severity_grade': out['severity_grade'], 'missing_fields': [], 'deterministic_outputs': out['deterministic_outputs'],
                'settlement_accounting': {'run_stop_state': 'completed', 'quota_settlement_state': 'captured', 'billable': True},
                'evidence_passport': {'sample_size_summary': out['sample_size_summary'], 'period_window': period, 'methodology_zh': f'{meth}{r_note}。',
                                      'data_completeness_zh': out['data_completeness_zh'], 'abstention_boundaries_zh': out['abstention_boundaries_zh'], 'input_snapshot_sha256': snap_sha},
                'download_files': dl_files,
            })
            sample_count = int(out.get('sample_count') or 0)
    if sample_trial and result_json.get('verdict') != 'INDETERMINATE_MISSING_INPUT':
        result_json['settlement_accounting'] = {'run_stop_state': 'completed', 'quota_settlement_state': 'released_zero_credit', 'billable': False}
    benchmark_trace = sdp01_wf_bridge.apply_supplementary_benchmark(slug, spec, hydrated_inputs, result_json, run=run, client=benchmark_client, sample_trial=sample_trial)
    _assert_cleanroom_24(result_json)
    Draft202012Validator(spec['output_schema']).validate(result_json)
    abstained = result_json['verdict'] == 'INDETERMINATE_MISSING_INPUT'
    q_state = 'released_zero_credit' if (abstained or sample_trial) else 'settled_full'
    return {'result_json': result_json, 'ui_blocks': build_ui_blocks(spec, result_json), 'report_md': build_pack_report_md(slug, meta['name_zh'], spec, result_json),
            'workbook_bytes': build_pack_workbook(spec, result_json), 'filenames': filenames, 'valid_sample_count': 0 if abstained else sample_count,
            'billable_count': 0 if abstained else 1, 'result_state': 'abstained' if abstained else 'succeeded',
            'run_stop_state': 'aborted_quality_gate' if abstained else 'completed_ok', 'quota_settlement_state': q_state,
            'public_benchmark_trace': benchmark_trace}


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
    if timezone.now() - (run.submitted_at or run.created_at) > store_runs.RUN_DEADLINE:
        return store_runs.finalize(run.pk, 'failed', failure='RUN_TIMEOUT')
    raw_in = run.engine.get('input') if isinstance(run.engine, dict) and isinstance(run.engine.get('input'), dict) else {}
    sample_trial = False
    if raw_in.get('_sage_sample_trial'):
        from . import store_wf_samples
        sample_trial = store_wf_samples.is_verified_sample_input(run.workflow_id, raw_in, run.quote.file_ids if run.quote_id else ())
    try:
        payload = execute_workflow_pack_payload(spec, _hydrate_run_inputs(run, spec), sample_trial=sample_trial, run=run)
        blobs = {'workbook': payload['workbook_bytes'], 'report': payload['report_md'].encode('utf-8'),
                 'result_json': json.dumps(payload['result_json'], ensure_ascii=False, indent=2).encode('utf-8'),
                 'ui_blocks': json.dumps(payload['ui_blocks'], ensure_ascii=False, indent=2).encode('utf-8')}
        for kind, raw in blobs.items():
            storage_name = f'{run.account.pk.hex}/{run.pk.hex}-{kind}'
            store_runs._write(storage_name, raw)
            StoreDeliverable.objects.update_or_create(run=run, kind=kind, defaults={'filename': payload['filenames'][kind], 'content_type': _DELIV_CT[kind],
                                                                                    'size': len(raw), 'sha256': hashlib.sha256(raw).hexdigest(), 'storage_name': storage_name})
        run.job_id, run.submitted_at = run.job_id or f'wfpack-{run.number}', run.submitted_at or timezone.now()
        eng = {**(run.engine if isinstance(run.engine, dict) else {}), 'valid_sample_count': payload['valid_sample_count'],
               'billable_count': payload['billable_count'], 'result_state': payload['result_state'],
               'run_stop_state': payload['run_stop_state'], 'quota_settlement_state': payload['quota_settlement_state'], 'deliverable_view': payload['ui_blocks']}
        if payload.get('public_benchmark_trace'):
            eng['sdp01_public_benchmark'] = payload['public_benchmark_trace']
        run.engine = eng
        run.save(update_fields=['job_id', 'submitted_at', 'engine', 'updated_at'])
    except (tabular.TabularParseError, ValidationError, ValueError):
        return store_runs.finalize(run.pk, 'failed', failure='INPUT_REJECTED')
    except Exception:
        logger.exception('workflow_pack_runner_failed run=%s workflow=%s', run.number, run.workflow_id)
        return store_runs.finalize(run.pk, 'failed', failure='ENGINE_FAILED')
    return store_runs.finalize(run.pk, 'done', failure='' if payload['billable_count'] > 0 else 'INDETERMINATE_MISSING_INPUT')


def sync_workflow_pack_run(run: Any) -> Any:
    from . import store_runs
    if run.cancel_requested:
        return store_runs.finalize(run.pk, 'cancelled')
    if timezone.now() - (run.submitted_at or run.created_at) > store_runs.RUN_DEADLINE:
        return store_runs.finalize(run.pk, 'failed', failure='RUN_TIMEOUT')
    engine = run.engine if isinstance(run.engine, dict) else {}
    return submit_workflow_pack_run(run) if 'result_state' not in engine else store_runs.finalize(
        run.pk, 'done', failure='' if int(engine.get('billable_count') or 0) > 0 else 'INDETERMINATE_MISSING_INPUT')
