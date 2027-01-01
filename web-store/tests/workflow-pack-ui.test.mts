import assert from 'node:assert/strict';
import { existsSync, readFileSync } from 'node:fs';
import { registerHooks } from 'node:module';
import path from 'node:path';
import test from 'node:test';
import { fileURLToPath, pathToFileURL } from 'node:url';
import React from 'react';
import { renderToStaticMarkup } from 'react-dom/server';
import ts from 'typescript';

import { MAX_WF_TABLE_UPLOAD_BYTES, validateUploadFileSize } from '../src/lib/runtime-console-engine.ts';
import { buildQuoteRequestPayload, mapRunDict } from '../src/lib/store-run-mappers.ts';
import { parseDeliverableViewV1, parseWorkflowInputSchema } from '../src/lib/workflow-schema-types.ts';

const TEST_DIR = path.dirname(fileURLToPath(import.meta.url));
const WEB_STORE_ROOT = path.resolve(TEST_DIR, '..');
const SRC_DIR = path.join(WEB_STORE_ROOT, 'src');
const CANARY_DIR = path.resolve(WEB_STORE_ROOT, '..', 'backend', 'workflow_packs', 'monthly-settlement-reconciliation');

function resolveTsPath(base: string): string | null {
  for (const ext of ['', '.ts', '.tsx', '/index.ts', '/index.tsx']) {
    const candidate = `${base}${ext}`;
    if (existsSync(candidate) && !candidate.endsWith(path.sep)) return candidate;
  }
  return null;
}

registerHooks({
  resolve(specifier, context, nextResolve) {
    if (specifier === 'next/link') {
      return { url: 'data:text/javascript,export default function Link(){return null;}', shortCircuit: true };
    }
    if (specifier.startsWith('@/')) {
      const hit = resolveTsPath(path.join(SRC_DIR, specifier.slice(2)));
      if (hit) return { url: pathToFileURL(hit).href, shortCircuit: true };
    }
    if ((specifier.startsWith('./') || specifier.startsWith('../')) && context.parentURL?.startsWith('file://') && !path.extname(specifier)) {
      const hit = resolveTsPath(path.resolve(path.dirname(fileURLToPath(context.parentURL)), specifier));
      if (hit) return { url: pathToFileURL(hit).href, shortCircuit: true };
    }
    return nextResolve(specifier, context);
  },
  load(url, context, nextLoad) {
    if (url.startsWith('file://') && url.endsWith('.tsx')) {
      const src = readFileSync(fileURLToPath(url), 'utf8');
      const { outputText } = ts.transpileModule(src, {
        compilerOptions: { jsx: ts.JsxEmit.ReactJSX, module: ts.ModuleKind.ESNext, target: ts.ScriptTarget.ES2022 },
      });
      return { format: 'module', source: outputText, shortCircuit: true };
    }
    return nextLoad(url, context);
  },
});

const { DynamicWorkflowForm, buildCsvTemplateContent, buildInitialDynamicFormValues } = await import(
  '../src/components/run/DynamicWorkflowForm.tsx'
);
const { DeliverableViewRouter } = await import('../src/components/run/DeliverableViewRouter.tsx');

const CANARY_INPUT_SCHEMA_RAW = JSON.parse(readFileSync(path.join(CANARY_DIR, 'input.schema.json'), 'utf8')) as unknown;
const CANARY_VIEW_TEMPLATE_RAW = JSON.parse(readFileSync(path.join(CANARY_DIR, 'view_template.json'), 'utf8')) as Record<string, unknown>;

const FORBIDDEN_GRADIENT_TOKENS = [
  ['linear', 'gradient'].join('-'),
  ['radial', 'gradient'].join('-'),
  ['conic', 'gradient'].join('-'),
  ['<linear', 'Gradient'].join(''),
  ['<radial', 'Gradient'].join(''),
  ['bg', 'gradient', 'to-'].join('-'),
];

function makeHealthyData(): Record<string, unknown> {
  return {
    verdict: 'RECONCILED_PASS',
    headline_zh: '本期多平台结算对账已闭合，调账后尾差 0.00。',
    status_tone: 'positive',
    severity_grade: 'NONE',
    deterministic_outputs: {
      kpis: {
        base_currency: 'USD',
        expected_txn_basis_total: '12500.00',
        actual_booked_total: '12450.00',
        net_variance_total: '50.00',
        total_adjustment_amount: '50.00',
        reconciliation_closure_delta: '0.00',
        gross_profit_total: '6200.00',
        operating_profit_total: '4100.00',
        operating_margin_pct: '32.80',
        breakeven_roas: '2.02',
      },
      dual_basis_pairs: [{ pair_label_zh: '交易日 vs 账面入账', left_amount: '12500.00', right_amount: '12450.00', delta_amount: '50.00' }],
      waterfall_steps: [
        { step_label_zh: '净收入', amount_base: '12500.00', step_kind: 'subtotal' },
        { step_label_zh: '销售成本', amount_base: '-6300.00', step_kind: 'deduction' },
        { step_label_zh: '公共费用池', amount_base: '-2100.00', step_kind: 'deduction' },
        { step_label_zh: '经营利润', amount_base: '4100.00', step_kind: 'total' },
      ],
      batch_variances: [{ batch_id: 'BATCH-01', marketplace: 'US', currency: 'USD', expected_base: '12500.00', booked_base: '12450.00', variance_base: '50.00', adjustment_base: '50.00', variance_type_zh: '汇兑时差', materiality_grade_zh: '低' }],
      sku_channel_pnl: [{ sku_code: 'SKU-001', marketplace: 'US', net_revenue_base: '12500.00', gross_profit_base: '6200.00', allocated_expense_base: '2100.00', operating_profit_base: '4100.00', operating_margin_pct: '32.80', health_tag_zh: '健康' }],
      action_items: [{ priority: 'P1', summary_zh: '人工复核 BATCH-01 汇兑时差并做月末调账。', owner_role_zh: '财务核算负责人', expected_impact_base: '50.00' }],
    },
    evidence_passport: {
      sample_size_summary: '2 笔订单 / 1 个结算批次',
      period_window: '2026-12',
      methodology_zh: '确定性十进制双口径对账与成本池分摊',
      data_completeness_zh: '必填字段 100% 齐备',
      abstention_boundaries_zh: '缺失必填列时零扣费拒答',
      input_snapshot_sha256: 'a'.repeat(64),
    },
    download_files: {
      workbook_filename: 'reconciliation-2026-12.xlsx',
      report_filename: 'reconciliation-2026-12.md',
      result_json_filename: 'reconciliation-2026-12.json',
    },
  };
}

test('(a) Canary #1 input.schema.json parsing, CSV template, initial values, 10MB guard & DynamicWorkflowForm render', () => {
  const schema = parseWorkflowInputSchema(CANARY_INPUT_SCHEMA_RAW);
  assert.ok(schema, 'Canary #1 input.schema.json must parse');
  const defaults = buildInitialDynamicFormValues(schema);
  assert.equal(defaults.base_currency, 'USD');
  assert.equal(defaults.settlement_period, '2026-12');
  assert.equal(defaults.fx_basis, 'trade_date_weighted');
  assert.equal(defaults.variance_materiality_threshold, '0.0050');

  const csv = buildCsvTemplateContent(['order_id', 'batch_id', 'gross_sales']);
  assert.equal(csv, '\ufefforder_id,batch_id,gross_sales\n');

  assert.equal(validateUploadFileSize(MAX_WF_TABLE_UPLOAD_BYTES, 'wf_table').valid, true);
  const oversize = validateUploadFileSize(MAX_WF_TABLE_UPLOAD_BYTES + 1, 'wf_table');
  assert.equal(oversize.valid, false);
  if (!oversize.valid) assert.equal(oversize.code, 'FILE_TOO_LARGE_10MB');

  const quotePayload = buildQuoteRequestPayload({
    workflowSlug: 'monthly-settlement-reconciliation',
    fileIds: ['f-1'],
    workflowInputs: { base_currency: 'USD', orders_table: { file_id: 'f-1', format: 'csv', filename: 'orders.csv' } },
  });
  assert.deepEqual(quotePayload.inputs, { base_currency: 'USD', orders_table: { file_id: 'f-1', format: 'csv', filename: 'orders.csv' } });

  const html = renderToStaticMarkup(
    React.createElement(DynamicWorkflowForm, {
      locale: 'zh',
      schema,
      values: defaults,
      uploads: { orders_table: { fileId: 'f-1', filename: 'orders.csv', format: 'csv', summary: 'orders.csv (0.12 MB)' } },
      slotErrors: { settlement_table: '单张结构化表格文件不得超过 10 MB' },
      onChange: () => {},
      onUploadTableSlot: () => {},
    }),
  );
  assert.ok(html.includes('data-dynamic-workflow-form="true"'));
  assert.ok(html.includes('下载标准空模板 CSV'));
  assert.ok(html.includes('accept=".csv,.xlsx"'));
  assert.ok(html.includes('order_id'));
  assert.ok(html.includes('orders.csv (0.12 MB)'));
  assert.ok(html.includes('必填表'));
  assert.ok(html.includes('可选表'));
});

test('(b) DeliverableViewRouter renders all 8 block types + bar/waterfall/line/quadrant charts with 0 gradients & 0 action write buttons', () => {
  const extraCharts = (['bar', 'line', 'quadrant'] as const).map((ct) => ({
    block_id: `chart_${ct}`,
    block_type: 'chart_spec',
    title_zh: `测试图 ${ct}`,
    chart_type: ct,
    series_pointer: '/chart_pts',
    x_field_pointer: ct === 'quadrant' ? '/x' : '/label',
    y_field_pointer: '/y',
    label_field_pointer: '/label',
    provenance_kind: 'deterministic_op',
  }));
  const rawView = {
    ...CANARY_VIEW_TEMPLATE_RAW,
    blocks: [...(CANARY_VIEW_TEMPLATE_RAW.blocks as unknown[]), ...extraCharts],
    data: { ...makeHealthyData(), chart_pts: [{ label: 'A', x: 10, y: 120 }, { label: 'B', x: 25, y: 240 }] },
  };
  const mappedRun = mapRunDict({ run_id: 'R-WF-1', workflow: 'monthly-settlement-reconciliation', state: 'delivered', deliverable_view: rawView });
  assert.ok(mappedRun?.deliverableView, 'mapRunDict must populate deliverableView');

  const html = renderToStaticMarkup(
    React.createElement(DeliverableViewRouter, {
      locale: 'zh',
      view: mappedRun.deliverableView,
      deliverables: [{ id: 'workbook', kind: 'workbook', filename: 'reconciliation-2026-12.xlsx', format: 'XLSX', sizeLabel: '24 KB', contentType: 'application/vnd.openxmlformats-officedocument.spreadsheetml.sheet', url: 'https://sagegogo.com/api/store/files/reconciliation-2026-12.xlsx?sig=ok', summaryZh: '', summaryEn: '' }],
    }),
  );
  for (const bt of ['verdict_banner', 'kpi_strip', 'diff_panel', 'chart_spec', 'data_table', 'action_board', 'evidence_passport', 'file_downloads']) {
    assert.ok(html.includes(`data-block-type="${bt}"`), `Missing rendered block_type ${bt}`);
  }
  for (const ct of ['bar', 'waterfall', 'line', 'quadrant']) {
    assert.ok(html.includes(`data-chart-type="${ct}"`), `Missing chart_type ${ct}`);
  }
  for (const forbidden of FORBIDDEN_GRADIENT_TOKENS) {
    assert.equal(html.includes(forbidden), false, `Gradient token leaked: ${forbidden}`);
  }
  const actionSection = html.slice(html.indexOf('data-block-type="action_board"'), html.indexOf('data-block-type="evidence_passport"'));
  assert.equal(actionSection.includes('<button'), false, 'action_board must contain zero buttons');
});

test('(c) Unknown block_type degrades safely to unknown_fallback without throwing', () => {
  const view = parseDeliverableViewV1({
    ...CANARY_VIEW_TEMPLATE_RAW,
    blocks: [{ block_id: 'future_1', block_type: 'future_3d_widget', title_zh: '未来区块' }],
    data: makeHealthyData(),
  });
  assert.ok(view);
  assert.equal(view.blocks[0]?.block_type, 'unknown_fallback');
  const html = renderToStaticMarkup(React.createElement(DeliverableViewRouter, { locale: 'zh', view, deliverables: [] }));
  assert.ok(html.includes('data-block-type="unknown_fallback"'));
  assert.ok(html.includes('future_3d_widget'));
});

test('(d) INDETERMINATE_MISSING_INPUT suppresses derived numeric blocks and shows missing fields + zero-credit banner', () => {
  const view = parseDeliverableViewV1({
    ...CANARY_VIEW_TEMPLATE_RAW,
    data: {
      ...makeHealthyData(),
      verdict: 'INDETERMINATE_MISSING_INPUT',
      headline_zh: '缺少结算表必填字段，已零扣费中止。',
      missing_fields: ['settlement_table.ledger_booked_base', 'orders_table.platform_fee'],
    },
  });
  assert.ok(view);
  const html = renderToStaticMarkup(React.createElement(DeliverableViewRouter, { locale: 'zh', view, deliverables: [] }));
  assert.ok(html.includes('data-indeterminate-banner="true"'));
  assert.ok(html.includes('0 credit'));
  assert.ok(html.includes('settlement_table.ledger_booked_base'));
  assert.ok(html.includes('data-block-type="verdict_banner"'));
  assert.ok(html.includes('data-block-type="evidence_passport"'));
  for (const suppressed of ['kpi_strip', 'diff_panel', 'chart_spec', 'data_table', 'action_board']) {
    assert.equal(html.includes(`data-block-type="${suppressed}"`), false, `Must suppress ${suppressed}`);
  }
});

test('(e) XSS <script>alert(1)</script> payload is escaped as inert text with zero <script> tag in output', () => {
  const payload = '<script>alert(1)</script>';
  const data = makeHealthyData();
  data.headline_zh = payload;
  const det = data.deterministic_outputs as Record<string, unknown>;
  det.action_items = [{ priority: 'P0', summary_zh: payload, owner_role_zh: payload, expected_impact_base: '10.00' }];
  const view = parseDeliverableViewV1({ ...CANARY_VIEW_TEMPLATE_RAW, data });
  assert.ok(view);
  const html = renderToStaticMarkup(React.createElement(DeliverableViewRouter, { locale: 'zh', view, deliverables: [] }));
  assert.equal(html.includes('<script>'), false, 'Raw <script> tag must never appear');
  assert.ok(html.includes('&lt;script&gt;alert(1)&lt;/script&gt;'), 'Escaped XSS text must appear inertly');
});
