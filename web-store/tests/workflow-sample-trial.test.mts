import assert from 'node:assert/strict';
import { existsSync, readFileSync } from 'node:fs';
import { registerHooks } from 'node:module';
import path from 'node:path';
import test from 'node:test';
import { fileURLToPath, pathToFileURL } from 'node:url';
import React from 'react';
import { renderToStaticMarkup } from 'react-dom/server';
import ts from 'typescript';

import { validateAndPackDynamicWorkflowInputs } from '../src/lib/store-run-mappers.ts';
import { parseDeliverableViewV1, parseWorkflowInputSchema } from '../src/lib/workflow-schema-types.ts';
import {
  buildSyntheticPreviewUrl,
  buildWorkflowXlsxTemplateUrl,
  fetchWorkflowGuestPreview,
  runWorkflowSampleTrial,
} from '../src/lib/workflow-trial-api.ts';
import {
  resetRuntimeConsoleStoreForTest,
  useRuntimeConsoleStore,
} from '../src/stores/useRuntimeConsoleStore.ts';

const TEST_DIR = path.dirname(fileURLToPath(import.meta.url));
const WEB_STORE_ROOT = path.resolve(TEST_DIR, '..');
const SRC_DIR = path.join(WEB_STORE_ROOT, 'src');
const PACKS_ROOT = path.resolve(WEB_STORE_ROOT, '..', 'backend', 'workflow_packs');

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

const { DynamicWorkflowForm, buildInitialDynamicFormValues, isScalarProperty } = await import(
  '../src/components/run/DynamicWorkflowForm.tsx'
);
const { WorkflowSampleTrialBar } = await import('../src/components/run/WorkflowSampleTrialBar.tsx');
const { WebRunUploadStepCard } = await import('../src/components/trial-remote/WebRunUploadAndQuoteSteps.tsx');

function loadPackSchema(slug: string) {
  const raw = JSON.parse(readFileSync(path.join(PACKS_ROOT, slug, 'input.schema.json'), 'utf8')) as unknown;
  const parsed = parseWorkflowInputSchema(raw);
  assert.ok(parsed, `Expected ${slug} input.schema.json to parse`);
  return parsed;
}

const CANARY_VIEW_TEMPLATE = JSON.parse(
  readFileSync(path.join(PACKS_ROOT, 'monthly-settlement-reconciliation', 'view_template.json'), 'utf8'),
) as Record<string, unknown>;

function makeSampleDeliverableViewRaw(): Record<string, unknown> {
  return {
    ...CANARY_VIEW_TEMPLATE,
    data: {
      verdict: 'RECONCILED_PASS',
      headline_zh: '官方标准跨境示例数据已完成 0-Credit 核算。',
      status_tone: 'positive',
      severity_grade: 'NONE',
      deterministic_outputs: {
        kpis: {
          base_currency: 'USD',
          expected_txn_basis_total: '12500.00',
          actual_booked_total: '12500.00',
          net_variance_total: '0.00',
          total_adjustment_amount: '0.00',
          reconciliation_closure_delta: '0.00',
          gross_profit_total: '6200.00',
          operating_profit_total: '4100.00',
          operating_margin_pct: '32.80',
          breakeven_roas: '2.02',
        },
        dual_basis_pairs: [{ pair_label_zh: '交易日 vs 账面入账', left_amount: '12500.00', right_amount: '12500.00', delta_amount: '0.00' }],
        waterfall_steps: [{ step_label_zh: '净收入', amount_base: '12500.00', step_kind: 'subtotal' }],
        batch_variances: [{ batch_id: 'BATCH-01', marketplace: 'US', currency: 'USD', expected_base: '12500.00', booked_base: '12500.00', variance_base: '0.00', adjustment_base: '0.00', variance_type_zh: '一致', materiality_grade_zh: '低' }],
        sku_channel_pnl: [{ sku_code: 'SKU-001', marketplace: 'US', net_revenue_base: '12500.00', gross_profit_base: '6200.00', allocated_expense_base: '2100.00', operating_profit_base: '4100.00', operating_margin_pct: '32.80', health_tag_zh: '健康' }],
        action_items: [{ priority: 'P1', summary_zh: '示例动作建议。', owner_role_zh: '财务负责人', expected_impact_base: '0.00' }],
      },
      evidence_passport: {
        sample_size_summary: '2 笔示例订单',
        period_window: '2026-12',
        methodology_zh: '确定性十进制对账',
        data_completeness_zh: '100% 齐备',
        abstention_boundaries_zh: '缺列零扣费拒答',
        input_snapshot_sha256: 'b'.repeat(64),
      },
      download_files: {
        workbook_filename: 'sample-2026-12.xlsx',
        report_filename: 'sample-2026-12.md',
        result_json_filename: 'sample-2026-12.json',
      },
    },
  };
}

test('DEF-1: $ref #/$defs/DecimalString fields across all 3 affected packs resolve, seed defaults, and render required inputs', () => {
  const cases: readonly { readonly slug: string; readonly fields: readonly string[] }[] = [
    { slug: 'multichannel-ad-budget-iroas', fields: ['total_budget_pool_base', 'contingency_reserve_budget_base'] },
    { slug: 'payment-psp-reconciliation', fields: ['materiality_threshold_base'] },
    { slug: 'sku-unit-economics-clv', fields: ['annual_wacc_rate'] },
  ];
  const decRegex = /^-?(?:0|[1-9]\d*)(?:\.\d{1,6})?$/;

  for (const c of cases) {
    const schema = loadPackSchema(c.slug);
    const defaults = buildInitialDynamicFormValues(schema);
    const html = renderToStaticMarkup(
      React.createElement(DynamicWorkflowForm, {
        locale: 'zh',
        workflowSlug: c.slug,
        schema,
        values: defaults,
        uploads: {},
        onChange: () => {},
        onUploadTableSlot: () => {},
      }),
    );

    for (const field of c.fields) {
      const prop = schema.properties[field];
      assert.ok(prop, `Missing property ${field} on ${c.slug}`);
      assert.equal(isScalarProperty(prop, schema.$defs), true, `${c.slug}.${field} must be detected as scalar`);
      assert.equal(typeof defaults[field], 'string', `${c.slug}.${field} must have string default`);
      assert.match(String(defaults[field]), decRegex, `${c.slug}.${field} default must satisfy DecimalString pattern`);
      assert.ok(html.includes(`id="wf-field-${field}"`), `${c.slug}.${field} input must render in DOM`);
      assert.ok(html.includes('pattern="^-?(?:0|[1-9]\\d*)(?:\\.\\d{1,6})?$"'), `${c.slug}.${field} must preserve $defs pattern`);
    }

    const uploads: Record<string, { fileId: string; filename: string; format: 'xlsx' }> = {};
    for (const reqKey of schema.required) {
      if (schema.properties[reqKey]?.$ref?.endsWith('/TabularUploadSlot')) {
        uploads[reqKey] = { fileId: `file-${reqKey}`, filename: `${reqKey}.xlsx`, format: 'xlsx' };
      }
    }
    const packed = validateAndPackDynamicWorkflowInputs(schema, defaults, uploads, 'zh');
    assert.equal(packed.ok, true, `${c.slug} must pass dynamic input validation once DecimalString defaults are seeded`);
  }

  assert.equal(isScalarProperty({ $ref: '#/$defs/DecimalString' }), true, 'Fallback DecimalString $ref works without $defs');
});

test('.xlsx template download links render next to every tabular upload slot with zh/en URLs', () => {
  assert.equal(
    buildWorkflowXlsxTemplateUrl('monthly-settlement-reconciliation', 'orders_table', 'zh'),
    '/api/store/v1/catalog/monthly-settlement-reconciliation/templates/orders_table.xlsx?lang=zh',
  );
  assert.equal(
    buildWorkflowXlsxTemplateUrl('monthly-settlement-reconciliation', 'orders_table', 'en'),
    '/api/store/v1/catalog/monthly-settlement-reconciliation/templates/orders_table.xlsx?lang=en',
  );

  const schema = loadPackSchema('monthly-settlement-reconciliation');
  const defaults = buildInitialDynamicFormValues(schema);
  const zhHtml = renderToStaticMarkup(
    React.createElement(DynamicWorkflowForm, {
      locale: 'zh',
      workflowSlug: 'monthly-settlement-reconciliation',
      schema,
      values: defaults,
      uploads: {},
      onChange: () => {},
      onUploadTableSlot: () => {},
    }),
  );
  for (const slot of ['orders_table', 'settlement_table', 'cost_pool_table']) {
    assert.ok(zhHtml.includes(`data-xlsx-template-slot="${slot}"`));
    assert.ok(
      zhHtml.includes(`/api/store/v1/catalog/monthly-settlement-reconciliation/templates/${slot}.xlsx?lang=zh`),
    );
  }
  assert.ok(zhHtml.includes('下载标准 .xlsx 模板'));
  assert.ok(zhHtml.includes('下载标准空模板 CSV'));

  const enHtml = renderToStaticMarkup(
    React.createElement(DynamicWorkflowForm, {
      locale: 'en',
      workflowSlug: 'monthly-settlement-reconciliation',
      schema,
      values: defaults,
      uploads: {},
      onChange: () => {},
      onUploadTableSlot: () => {},
    }),
  );
  assert.ok(enHtml.includes('Download .xlsx Template'));
  assert.ok(enHtml.includes('templates/orders_table.xlsx?lang=en'));
});

test('workflow-trial-api: authenticated sample-run & guest synthetic preview honor strict contracts and store applyDeliveredRun', async () => {
  resetRuntimeConsoleStoreForTest();
  const sampleViewRaw = makeSampleDeliverableViewRaw();

  let capturedUrl = '';
  let capturedMethod = '';
  let capturedBody: Record<string, unknown> = {};
  const authFetch: typeof fetch = async (input, init) => {
    capturedUrl = String(input);
    capturedMethod = init?.method ?? 'GET';
    capturedBody = init?.body ? (JSON.parse(String(init.body)) as Record<string, unknown>) : {};
    return new Response(
      JSON.stringify({
        sample_trial: true,
        run: {
          run_id: 'R-SAMPLE-001',
          workflow: 'monthly-settlement-reconciliation',
          state: 'delivered',
          reserved: 0,
          charged: 0,
          deliverables: [
            {
              kind: 'workbook',
              filename: 'sample-2026-12.xlsx',
              size: 16384,
              content_type: 'application/vnd.openxmlformats-officedocument.spreadsheetml.sheet',
              url: '/api/store/downloads/R-SAMPLE-001/workbook?exp=4102444800&sig=abcdef0123456789',
            },
          ],
          deliverable_view: sampleViewRaw,
        },
      }),
      { status: 201, headers: { 'Content-Type': 'application/json' } },
    );
  };

  const authRes = await runWorkflowSampleTrial('monthly-settlement-reconciliation', 'zh', { fetchImpl: authFetch });
  assert.equal(capturedUrl, '/api/store/v1/trials/sample-run');
  assert.equal(capturedMethod, 'POST');
  assert.deepEqual(capturedBody, { workflow: 'monthly-settlement-reconciliation', lang: 'zh' });
  assert.equal(authRes.ok, true);
  if (authRes.ok) {
    assert.equal(authRes.run.runNumber, 'R-SAMPLE-001');
    assert.equal(authRes.run.chargedCredits, 0);
    assert.equal(authRes.run.reservedCredits, 0);
    assert.equal(authRes.run.deliverables.length, 1);
    assert.ok(authRes.run.deliverableView);
    useRuntimeConsoleStore.getState().applyDeliveredRun(authRes.run);
    assert.equal(useRuntimeConsoleStore.getState().activeRunNumber, 'R-SAMPLE-001');
    assert.equal(useRuntimeConsoleStore.getState().runs[0]?.runNumber, 'R-SAMPLE-001');
  }

  let guestUrl = '';
  let guestHeaders: Record<string, string> = {};
  const guestFetch: typeof fetch = async (input, init) => {
    guestUrl = String(input);
    guestHeaders = (init?.headers ?? {}) as Record<string, string>;
    return new Response(
      JSON.stringify({
        synthetic: true,
        slug: 'monthly-settlement-reconciliation',
        deliverable_view: sampleViewRaw,
        sample_trial_endpoint: '/api/store/v1/trials/sample-run',
        preview_cached: true,
        guest_preview_notice: '登录后可一键导出 Excel 底稿。',
      }),
      { status: 200, headers: { 'Content-Type': 'application/json' } },
    );
  };

  assert.equal(
    buildSyntheticPreviewUrl('monthly-settlement-reconciliation', 'zh'),
    '/api/store/v1/trials/synthetic?slug=monthly-settlement-reconciliation&include_preview=1&lang=zh',
  );
  const guestRes = await fetchWorkflowGuestPreview('monthly-settlement-reconciliation', 'zh', { fetchImpl: guestFetch });
  assert.equal(guestUrl, '/api/store/v1/trials/synthetic?slug=monthly-settlement-reconciliation&include_preview=1&lang=zh');
  assert.equal('X-Billing-Account' in guestHeaders, false);
  assert.equal(guestRes.ok, true);
  if (guestRes.ok) {
    assert.equal(new Set(guestRes.view.blocks.map((b) => b.block_type)).size, 8);
    assert.equal(guestRes.sampleTrialEndpoint, '/api/store/v1/trials/sample-run');
    assert.equal(guestRes.guestPreviewNotice, '登录后可一键导出 Excel 底稿。');
  }

  const errFetch: typeof fetch = async () =>
    new Response(JSON.stringify({ error: { code: 'RATE_LIMITED', message: 'Too many sample trials' } }), { status: 429 });
  const errRes = await runWorkflowSampleTrial('monthly-settlement-reconciliation', 'en', { fetchImpl: errFetch });
  assert.equal(errRes.ok, false);
  if (!errRes.ok) {
    assert.equal(errRes.status, 429);
    assert.equal(errRes.errorCode, 'RATE_LIMITED');
  }
});

test('WorkflowSampleTrialBar & WebRunUploadStepCard render authenticated/guest branches with zero gradients', () => {
  const parsedView = parseDeliverableViewV1(makeSampleDeliverableViewRaw());
  assert.ok(parsedView);

  const authHtml = renderToStaticMarkup(
    React.createElement(WorkflowSampleTrialBar, {
      locale: 'zh',
      workflowSlug: 'monthly-settlement-reconciliation',
      authenticated: true,
      authHref: '/pages/auth.html?return=%2Fstore%2Frun%2F',
      onSampleRunDelivered: () => {},
    }),
  );
  assert.ok(authHtml.includes('data-sample-trial-bar="true"'));
  assert.ok(authHtml.includes('data-sample-trial-mode="authenticated"'));
  assert.ok(authHtml.includes('手头暂无报表？一键载入跨境标准示例数据（3 秒体验 · 0 Credits）'));
  assert.equal(authHtml.includes('data-guest-sample-preview="true"'), false);

  const guestPreviewHtml = renderToStaticMarkup(
    React.createElement(WorkflowSampleTrialBar, {
      locale: 'zh',
      workflowSlug: 'monthly-settlement-reconciliation',
      authenticated: false,
      authHref: '/pages/auth.html?return=%2Fstore%2Frun%2F',
      initialGuestPreview: parsedView,
      initialGuestNotice: '登录后可一键导出完整 Excel 工作簿。',
      onSampleRunDelivered: () => {},
    }),
  );
  assert.ok(guestPreviewHtml.includes('data-sample-trial-mode="guest"'));
  assert.ok(guestPreviewHtml.includes('data-guest-sample-preview="true"'));
  assert.ok(guestPreviewHtml.includes('data-guest-export-signin="true"'));
  assert.ok(guestPreviewHtml.includes('登录可导出 Excel'));
  assert.ok(guestPreviewHtml.includes('data-deliverable-view="sage.deliverable_view.v1"'));
  for (const bt of ['verdict_banner', 'kpi_strip', 'diff_panel', 'chart_spec', 'data_table', 'action_board', 'evidence_passport', 'file_downloads']) {
    assert.ok(guestPreviewHtml.includes(`data-block-type="${bt}"`), `Guest preview missing ${bt}`);
  }

  const schema = loadPackSchema('monthly-settlement-reconciliation');
  const stepHtml = renderToStaticMarkup(
    React.createElement(WebRunUploadStepCard, {
      locale: 'zh',
      runnableWorkflows: [],
      selectedWorkflowSlug: 'monthly-settlement-reconciliation',
      onSelectWorkflow: () => {},
      uploadedFileSummary: null,
      uploadError: null,
      onFileInput: () => {},
      onSimulateOversize: () => {},
      contentCategory: '吸奶器',
      onContentCategoryChange: () => {},
      productRef: '',
      onProductRefChange: () => {},
      windowDays: 90,
      onWindowDaysChange: () => {},
      estimatedReviews: null,
      estimateError: null,
      estimatePending: false,
      onEstimateSentiment: () => {},
      quoteError: null,
      quotePending: false,
      onCreateQuote: () => {},
      activeInputSchema: schema,
      dynamicValues: buildInitialDynamicFormValues(schema),
      authenticated: true,
      onSampleRunDelivered: () => {},
    }),
  );
  assert.ok(stepHtml.includes('data-sample-trial-bar="true"'));
  assert.ok(stepHtml.includes('data-xlsx-template-slot="orders_table"'));

  for (const rel of [
    'src/lib/workflow-trial-api.ts',
    'src/components/run/WorkflowSampleTrialBar.tsx',
    'src/components/run/DynamicWorkflowForm.tsx',
    'src/components/trial-remote/WebRunUploadAndQuoteSteps.tsx',
    'src/components/trial-remote/WebRunWizardView.tsx',
  ]) {
    const src = readFileSync(path.join(WEB_STORE_ROOT, rel), 'utf8');
    assert.equal(/gradient/i.test(src), false, `Forbidden gradient token in ${rel}`);
    assert.equal(src.includes('dangerouslySetInnerHTML'), false, `Forbidden dangerouslySetInnerHTML in ${rel}`);
  }
});
