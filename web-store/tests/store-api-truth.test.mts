import assert from 'node:assert/strict';
import { readFileSync } from 'node:fs';
import test from 'node:test';

import { buildQuoteRequestPayload, mapRunDict } from '../src/lib/store-run-mappers.ts';
import { isSignedDownloadLinkUsable } from '../src/lib/store-http.ts';
import {
  resetRuntimeConsoleStoreForTest,
  useRuntimeConsoleStore,
} from '../src/stores/useRuntimeConsoleStore.ts';
import { useSessionAccountStore } from '../src/stores/useSessionAccountStore.ts';

interface CapturedRequest {
  readonly url: string;
  readonly method: string;
  readonly headers: Readonly<Record<string, string>>;
  readonly body: unknown;
  readonly credentials: RequestCredentials | undefined;
}

function jsonResponse(body: unknown, status = 200): Response {
  return new Response(JSON.stringify(body), {
    status,
    headers: { 'Content-Type': 'application/json' },
  });
}

function captureFetch(
  calls: CapturedRequest[],
  handler: (url: string, init: RequestInit) => Response | Promise<Response>,
): typeof fetch {
  return async (input, init) => {
    const url =
      typeof input === 'string'
        ? input
        : input instanceof URL
          ? input.toString()
          : input.url;
    const method = init?.method ?? 'GET';
    const headers: Record<string, string> = {};
    if (
      init?.headers &&
      !(init.headers instanceof Headers) &&
      !Array.isArray(init.headers)
    ) {
      Object.assign(headers, init.headers as Record<string, string>);
    }
    let parsedBody: unknown = init?.body;
    if (typeof init?.body === 'string') {
      parsedBody = JSON.parse(init.body) as unknown;
    }
    calls.push({
      url,
      method,
      headers,
      body: parsedBody,
      credentials: init?.credentials,
    });
    return handler(url, init ?? {});
  };
}

const CSRF_TOKEN = ['csrf', 'console', 'test'].join('-');

function seedConsoleSession(): void {
  useSessionAccountStore.getState().applySessionPayload({
    authenticated: true,
    csrf_token: CSRF_TOKEN,
    active_account_id: 'acct-console-1',
    accounts: [
      {
        id: 'acct-console-1',
        name: '众妙之门 · 企业',
        kind: 'business',
        role: 'owner',
      },
    ],
  });
}

const KEY_ONE = {
  id: 'key-1',
  name: 'Mac 只读 Key',
  display: 'sk-sage-abcd…wxyz',
  prefix: 'sk-sage-abcd',
  last4: 'wxyz',
  status: 'expiring',
  workflows: ['content-review'],
  monthly_budget: 2000,
  per_run_cap: 150,
  month_used: '120',
  reserved: '30',
  validity_days: 180,
  expires_at: '2099-01-01T00:00:00Z',
  rotation_ends_at: null,
  last_used_at: '2026-12-23T01:00:00Z',
  created_at: '2026-12-01T00:00:00Z',
  source: 'mcp',
  client_name: 'Claude Code',
};

const KEY_ONE_MAPPED = {
  id: 'key-1',
  name: 'Mac 只读 Key',
  display: 'sk-sage-abcd…wxyz',
  prefix: 'sk-sage-abcd',
  last4: 'wxyz',
  status: 'expiring',
  workflows: ['content-review'],
  monthly_budget: 2000,
  per_run_cap: 150,
  month_used: '120',
  reserved: '30',
  validity_days: 180,
  expires_at: '2099-01-01T00:00:00Z',
  rotation_ends_at: null,
};

function consoleEnvelope(): Record<string, unknown> {
  return {
    account: {
      id: 'acct-console-1',
      name: '众妙之门 · 企业',
      kind: 'business',
    },
    role: 'owner',
    can_manage: true,
    can_revoke: true,
    limit: 20,
    count: 1,
    at_limit: false,
    budget: { monthly_budget: 5000, month_used: '120', remaining: '4880' },
    balance: '1000',
    balance_scope: 'account',
    workflows: [
      {
        slug: 'content-review',
        name_zh: '工业级内容审核',
        name_en: 'Industrial Content Review',
        status: 'listed',
      },
    ],
    keys: [KEY_ONE_MAPPED],
  };
}

test('1. Usage ledger and console keys consume real backend envelopes and surface errors', async () => {
  seedConsoleSession();
  resetRuntimeConsoleStoreForTest();

  const usageCalls: CapturedRequest[] = [];
  const usageFetch = captureFetch(usageCalls, () =>
    jsonResponse({
      group: 'workflow',
      scope: 'account',
      items: [
        {
          id: 'content-review',
          name_zh: '工业级内容审核',
          name_en: 'Industrial Content Review',
          runs: 2,
          units: 3,
          charged: '30',
          reserved: '45',
          month_charged: '30',
          refunded: '0',
          list_charge: '45',
        },
      ],
    }),
  );
  await useRuntimeConsoleStore.getState().loadUsage('workflow', {
    fetchImpl: usageFetch,
  });
  assert.equal(usageCalls[0]?.url, '/api/store/usage?group=workflow');
  assert.equal(usageCalls[0]?.method, 'GET');
  const usageState = useRuntimeConsoleStore.getState();
  assert.equal(usageState.usageGroupTab, 'workflow');
  assert.equal(usageState.usageScope, 'account');
  assert.equal(usageState.usageError, null);
  assert.equal(usageState.usageRows.length, 1);
  assert.equal(usageState.usageRows[0]?.labelZh, '工业级内容审核');
  assert.equal(usageState.usageRows[0]?.labelEn, 'Industrial Content Review');
  assert.equal(usageState.usageRows[0]?.runsCount, 2);
  assert.equal(usageState.usageRows[0]?.billableUnits, 3);
  assert.equal(usageState.usageRows[0]?.monthChargedCredits, 30);
  assert.equal(usageState.usageRows[0]?.reservedCredits, 45);
  assert.equal(usageState.usageRows[0]?.refundedCredits, 0);

  const usageErrorFetch = captureFetch([], () =>
    jsonResponse({ error: 'INTERNAL', message: '服务暂不可用' }, 500),
  );
  await useRuntimeConsoleStore.getState().loadUsage('key', {
    fetchImpl: usageErrorFetch,
  });
  assert.deepEqual(useRuntimeConsoleStore.getState().usageRows, []);
  assert.match(
    useRuntimeConsoleStore.getState().usageError ?? '',
    /INTERNAL/,
  );

  const keyCalls: CapturedRequest[] = [];
  const keysFetch = captureFetch(keyCalls, () =>
    jsonResponse(consoleEnvelope()),
  );
  await useRuntimeConsoleStore.getState().loadKeys({ fetchImpl: keysFetch });
  assert.equal(keyCalls[0]?.url, '/api/store/keys');
  assert.equal(keyCalls[0]?.method, 'GET');
  const keysState = useRuntimeConsoleStore.getState();
  assert.equal(keysState.keysError, null);
  assert.equal(keysState.apiKeys.length, 1);
  const key = keysState.apiKeys[0]!;
  assert.equal(key.display, 'sk-sage-abcd…wxyz');
  assert.equal(key.status, 'expiring');
  assert.equal(key.validityDays, 180);
  assert.equal(key.monthlyBudget, 2000);
  assert.equal(key.perRunCap, 150);
  assert.equal(key.monthUsed, 120);
  assert.equal(key.reserved, 30);
  assert.equal(key.expiresAt, '2099-01-01T00:00:00Z');
  assert.equal(keysState.consoleMeta?.role, 'owner');
  assert.equal(keysState.consoleMeta?.limit, 20);
  assert.equal(keysState.consoleMeta?.budget?.monthlyBudget, 5000);
  assert.equal(keysState.consoleMeta?.workflows[0]?.slug, 'content-review');

  const keysErrorFetch = captureFetch([], () =>
    jsonResponse({ error: 'FORBIDDEN', message: '无权限查看密钥' }, 403),
  );
  await useRuntimeConsoleStore.getState().loadKeys({
    fetchImpl: keysErrorFetch,
  });
  assert.deepEqual(useRuntimeConsoleStore.getState().apiKeys, []);
  assert.equal(useRuntimeConsoleStore.getState().consoleMeta, null);
  assert.match(useRuntimeConsoleStore.getState().keysError ?? '', /FORBIDDEN/);
});

test('2. Budget, rotate, revoke and call logs only mutate state after 2xx and expose errors', async () => {
  seedConsoleSession();
  resetRuntimeConsoleStoreForTest();
  await useRuntimeConsoleStore.getState().loadKeys({
    fetchImpl: captureFetch([], () => jsonResponse(consoleEnvelope())),
  });

  // Budget save failure leaves saved notice false and reports StoreApiError
  const budgetFailFetch = captureFetch([], () =>
    jsonResponse({ error: 'FORBIDDEN', message: '仅所有者可修改预算' }, 403),
  );
  const budgetFail = await useRuntimeConsoleStore
    .getState()
    .saveMonthlyBudget(8000, { fetchImpl: budgetFailFetch });
  assert.equal(budgetFail.ok, false);
  assert.equal(useRuntimeConsoleStore.getState().budgetSavedNotice, false);
  assert.match(
    useRuntimeConsoleStore.getState().budgetError ?? '',
    /FORBIDDEN/,
  );
  assert.equal(
    useRuntimeConsoleStore.getState().consoleMeta?.budget?.monthlyBudget,
    5000,
  );

  const budgetCalls: CapturedRequest[] = [];
  const budgetOkFetch = captureFetch(budgetCalls, () =>
    jsonResponse({
      budget: { monthly_budget: 5000, month_used: '120', remaining: '4880' },
    }),
  );
  const budgetOk = await useRuntimeConsoleStore
    .getState()
    .saveMonthlyBudget(5000, { fetchImpl: budgetOkFetch });
  assert.equal(budgetOk.ok, true);
  assert.equal(budgetCalls[0]?.url, '/api/store/budget');
  assert.deepEqual(budgetCalls[0]?.body, { monthly_budget: 5000 });
  assert.equal(budgetCalls[0]?.headers['X-CSRFToken'], CSRF_TOKEN);
  assert.equal(budgetCalls[0]?.headers['X-Billing-Account'], 'acct-console-1');
  assert.equal(useRuntimeConsoleStore.getState().budgetSavedNotice, true);
  assert.equal(useRuntimeConsoleStore.getState().budgetError, null);

  // Rotate failure keeps state and surfaces error
  const rotateFailFetch = captureFetch([], () =>
    jsonResponse({ error: 'KEY_ROTATING', message: '该 Key 正在轮换中' }, 409),
  );
  const rotateFail = await useRuntimeConsoleStore
    .getState()
    .rotateConsoleApiKey('key-1', { fetchImpl: rotateFailFetch });
  assert.equal(rotateFail.ok, false);
  assert.match(
    useRuntimeConsoleStore.getState().keyActionError ?? '',
    /KEY_ROTATING/,
  );
  assert.equal(
    useRuntimeConsoleStore.getState().apiKeys.filter(
      (k) => k.id === 'key-1',
    ).length,
    1,
  );

  // Rotate success consumes server 201 one-time key and marks old key rotating
  const rotatedServerKey = ['sk', 'sage', 'rotated', 'test'].join('-');
  const rotateCalls: CapturedRequest[] = [];
  const rotateOkFetch = captureFetch(rotateCalls, () =>
    jsonResponse(
      {
        key: rotatedServerKey,
        item: {
          ...KEY_ONE_MAPPED,
          id: 'key-2',
          name: 'Mac 只读 Key (rotated)',
          status: 'active',
        },
        old: KEY_ONE_MAPPED,
      },
      201,
    ),
  );
  const rotateOk = await useRuntimeConsoleStore
    .getState()
    .rotateConsoleApiKey('key-1', { fetchImpl: rotateOkFetch });
  assert.equal(rotateOk.ok, true);
  assert.equal(rotateCalls[0]?.url, '/api/store/keys/key-1/rotate');
  assert.equal(rotateCalls[0]?.method, 'POST');
  assert.equal(
    useRuntimeConsoleStore.getState().ephemeralPlaintextKey,
    rotatedServerKey,
  );
  const rotatedKeys = useRuntimeConsoleStore.getState().apiKeys;
  assert.equal(
    rotatedKeys.find((k) => k.id === 'key-2')?.status,
    'active',
  );
  assert.equal(
    rotatedKeys.find((k) => k.id === 'key-1')?.status,
    'rotating',
  );

  // Revoke success only marks server-confirmed key revoked; failure preserves status
  const revokeFailFetch = captureFetch([], () =>
    jsonResponse({ error: 'OWNER_REQUIRED', message: '仅所有者可吊销' }, 403),
  );
  const revokeFail = await useRuntimeConsoleStore
    .getState()
    .revokeConsoleApiKey('key-2', { fetchImpl: revokeFailFetch });
  assert.equal(revokeFail.ok, false);
  assert.equal(
    useRuntimeConsoleStore.getState().apiKeys.find((k) => k.id === 'key-2')
      ?.status,
    'active',
  );

  const revokeCalls: CapturedRequest[] = [];
  const revokeOkFetch = captureFetch(revokeCalls, () =>
    jsonResponse({ id: 'key-2', revoked_at: '2026-12-23T02:00:00Z' }, 200),
  );
  const revokeOk = await useRuntimeConsoleStore
    .getState()
    .revokeConsoleApiKey('key-2', { fetchImpl: revokeOkFetch });
  assert.equal(revokeOk.ok, true);
  assert.equal(revokeCalls[0]?.url, '/api/store/keys/key-2/revoke');
  assert.equal(
    useRuntimeConsoleStore.getState().apiKeys.find((k) => k.id === 'key-2')
      ?.status,
    'revoked',
  );

  // Call logs consume GET /api/store/keys/<id>/calls with pagination and errors
  useRuntimeConsoleStore.getState().setActiveCallLogKeyId('key-1');
  const logsCalls: CapturedRequest[] = [];
  const logsFetch = captureFetch(logsCalls, (url) => {
    if (url.endsWith('offset=0')) {
      return jsonResponse({
        items: [
          {
            created_at: '2026-12-23T01:02:03Z',
            tool: 'content_review',
            run_id: 'R2026122301',
            ip: '203.0.113.5',
            outcome: 'ok',
            credits: '15',
          },
        ],
        next_offset: 5,
      });
    }
    return jsonResponse({
      items: [
        {
          created_at: '2026-12-23T01:03:03Z',
          tool: 'sentiment_estimate',
          run_id: '',
          ip: '203.0.113.5',
          outcome: 'error',
          credits: '0',
        },
      ],
      next_offset: null,
    });
  });
  await useRuntimeConsoleStore
    .getState()
    .loadKeyCallLogs('key-1', 0, { fetchImpl: logsFetch });
  assert.equal(logsCalls[0]?.url, '/api/store/keys/key-1/calls?offset=0');
  assert.equal(useRuntimeConsoleStore.getState().callLogs.length, 1);
  assert.equal(useRuntimeConsoleStore.getState().callLogs[0]?.tool, 'content_review');
  assert.equal(useRuntimeConsoleStore.getState().callLogs[0]?.credits, 15);
  assert.equal(useRuntimeConsoleStore.getState().callLogsNextOffset, 5);
  await useRuntimeConsoleStore
    .getState()
    .loadKeyCallLogs('key-1', 5, { fetchImpl: logsFetch });
  assert.equal(useRuntimeConsoleStore.getState().callLogs.length, 2);
  assert.equal(useRuntimeConsoleStore.getState().callLogsNextOffset, null);

  const logsErrorFetch = captureFetch([], () =>
    jsonResponse({ error: 'FORBIDDEN', message: '无权限' }, 403),
  );
  await useRuntimeConsoleStore
    .getState()
    .loadKeyCallLogs('key-1', 0, { fetchImpl: logsErrorFetch });
  assert.deepEqual(useRuntimeConsoleStore.getState().callLogs, []);
  assert.match(
    useRuntimeConsoleStore.getState().callLogsError ?? '',
    /FORBIDDEN/,
  );
});

test('3. Signed download links, multipart upload, quote whitelist and stop audit use real APIs', async () => {
  seedConsoleSession();
  resetRuntimeConsoleStoreForTest();

  const signedUrl =
    '/api/store/downloads/R2026122301/report?exp=9999999999&sig=0123456789abcdef0123456789abcdef';
  const summaryZh =
    '/api/store/downloads/R2026122301/summary-zh.csv?exp=9999999999&sig=0123456789abcdef0123456789abcdef';
  const summaryEn =
    '/api/store/downloads/R2026122301/summary-en.csv?exp=9999999999&sig=fedcba9876543210fedcba9876543210';
  const signedInputUrl =
    '/api/store/downloads/R2026122301/hero.png?exp=9999999999&sig=0123456789abcdef0123456789abcdef';
  const signedAnnotationUrl =
    '/api/store/downloads/R2026122301/hero-annotated.png?exp=9999999999&sig=fedcba9876543210fedcba9876543210';
  const mappedRun = mapRunDict({
    run_id: 'R2026122301',
    workflow: 'content-review',
    workflow_name_zh: '工业级内容审核',
    workflow_name_en: 'Industrial Content Review',
    state: 'delivered',
    units: 2,
    reserved: '30',
    charged: '15',
    refunded: '0',
    created_at: '2026-12-23T01:00:00Z',
    appeal_deadline: '2099-01-01T00:00:00Z',
    can_cancel: false,
    can_accept: true,
    can_appeal: true,
    accepted_at: null,
    appeal: null,
    summary_csv: { zh: summaryZh, en: summaryEn },
    deliverables: [
      {
        kind: 'report',
        filename: 'report.md',
        size: 2048,
        content_type: 'text/markdown',
        url: signedUrl,
      },
    ],
    unit_rows: [
      {
        position: 1,
        unit_id: 'unit-uuid-1',
        filename: 'hero.png',
        state: 'done',
        input_url: signedInputUrl,
        annotation_url: signedAnnotationUrl,
      },
      { position: 2, unit_id: 'unit-uuid-2' },
    ],
  });
  assert.ok(mappedRun);
  assert.equal(mappedRun.deliverables[0]?.url, signedUrl);
  assert.equal(mappedRun.summaryCsv?.zh, summaryZh);
  assert.equal(mappedRun.summaryCsv?.en, summaryEn);
  assert.deepEqual(mappedRun.unitIds, ['1', '2']);
  assert.equal(mappedRun.unitLinks.length, 2);
  assert.equal(mappedRun.unitLinks[0]?.position, '1');
  assert.equal(mappedRun.unitLinks[0]?.filename, 'hero.png');
  assert.equal(mappedRun.unitLinks[0]?.state, 'done');
  assert.equal(mappedRun.unitLinks[0]?.inputUrl, signedInputUrl);
  assert.equal(mappedRun.unitLinks[0]?.annotationUrl, signedAnnotationUrl);
  assert.equal(mappedRun.unitLinks[1]?.filename, 'UNIT-2');
  assert.equal(mappedRun.unitLinks[1]?.inputUrl, null);
  assert.equal(mappedRun.unitLinks[1]?.annotationUrl, null);
  assert.equal(mappedRun.canAccept, true);
  assert.equal(isSignedDownloadLinkUsable(signedUrl, 1000), true);
  assert.equal(
    isSignedDownloadLinkUsable(
      'https://sagegogo.com/api/store/downloads/R2026122301/report?exp=9999999999&sig=0123456789abcdef0123456789abcdef',
      1000,
    ),
    true,
  );
  assert.equal(
    isSignedDownloadLinkUsable(
      '/api/store/downloads/R2026122301/report?exp=500&sig=0123456789abcdef0123456789abcdef',
      1000,
    ),
    false,
  );
  assert.equal(
    isSignedDownloadLinkUsable(
      '/api/store/downloads/R2026122301/report?exp=9999999999',
      1000,
    ),
    false,
  );
  assert.equal(
    isSignedDownloadLinkUsable(
      '/api/store/downloads/R2026122301/report?exp=9999999999&sig=0123456789abcdef0123456789abcdef&extra=1',
      1000,
    ),
    false,
  );
  assert.equal(
    isSignedDownloadLinkUsable(
      '/api/store/runs/R2026122301/deliverables/dlv-01',
      1000,
    ),
    false,
  );
  assert.equal(isSignedDownloadLinkUsable(null, 1000), false);

  // Multipart upload keeps same-origin credentials + CSRF + account header, no JSON content-type
  const uploadCalls: CapturedRequest[] = [];
  const uploadFetch: typeof fetch = async (input, init) => {
    const url = typeof input === 'string' ? input : input.toString();
    const headers = { ...((init?.headers ?? {}) as Record<string, string>) };
    uploadCalls.push({
      url,
      method: init?.method ?? 'GET',
      headers,
      body: init?.body,
      credentials: init?.credentials,
    });
    return jsonResponse(
      {
        file: {
          id: 'file-uuid-1',
          filename: 'hero.png',
          size: 1500000,
        },
      },
      201,
    );
  };
  const file = new File([new Uint8Array([1, 2, 3, 4])], 'hero.png', {
    type: 'image/png',
  });
  const uploaded = await useRuntimeConsoleStore
    .getState()
    .uploadInputFile(file, 'input', { fetchImpl: uploadFetch });
  assert.equal(uploaded.ok, true);
  assert.equal(uploaded.fileId, 'file-uuid-1');
  assert.match(uploaded.fileSummary ?? '', /hero\.png/);
  assert.equal(uploadCalls[0]?.url, '/api/store/files');
  assert.equal(uploadCalls[0]?.method, 'POST');
  assert.equal(uploadCalls[0]?.credentials, 'same-origin');
  assert.equal(uploadCalls[0]?.headers['X-CSRFToken'], CSRF_TOKEN);
  assert.equal(uploadCalls[0]?.headers['X-Billing-Account'], 'acct-console-1');
  assert.equal('Content-Type' in (uploadCalls[0]?.headers ?? {}), false);
  assert.equal(uploadCalls[0]?.body instanceof FormData, true);

  const uploadFailFetch = captureFetch([], () =>
    jsonResponse({ error: 'INPUT_INVALID', message: '文件过大' }, 413),
  );
  const uploadFailed = await useRuntimeConsoleStore
    .getState()
    .uploadInputFile(file, 'input', { fetchImpl: uploadFailFetch });
  assert.equal(uploadFailed.ok, false);
  assert.equal(uploadFailed.fileId, null);
  assert.match(uploadFailed.errorText ?? '', /INPUT_INVALID/);

  // Quote request only includes whitelisted fields and never sends units
  const quotePayload = buildQuoteRequestPayload({
    workflowSlug: 'content-review',
    category: '吸奶器',
    fileIds: ['file-uuid-1'],
  });
  assert.deepEqual(quotePayload, {
    workflow: 'content-review',
    category: '吸奶器',
    file_ids: ['file-uuid-1'],
  });
  assert.equal('units' in quotePayload, false);

  const quoteCalls: CapturedRequest[] = [];
  const quoteFetch = captureFetch(quoteCalls, () =>
    jsonResponse(
      {
        quote: {
          quote_id: 'Q20261223Z1',
          workflow: 'content-review',
          units: 1,
          unit_price: 15,
          trial_units: 0,
          paid_units: 1,
          max_credits: 15,
          needs_confirm: false,
          decision: null,
          processed: false,
          expires_at: '2099-01-01T00:00:00Z',
          summary: '预计消耗 15 credits',
        },
      },
      201,
    ),
  );
  const quoteRes = await useRuntimeConsoleStore
    .getState()
    .requestQuote(
      {
        workflowSlug: 'content-review',
        category: '吸奶器',
        fileIds: ['file-uuid-1'],
      },
      { fetchImpl: quoteFetch },
    );
  assert.equal(quoteRes.ok, true);
  assert.equal(quoteCalls[0]?.url, '/api/store/quotes');
  assert.equal(quoteCalls[0]?.method, 'POST');
  assert.deepEqual(quoteCalls[0]?.body, {
    workflow: 'content-review',
    category: '吸奶器',
    file_ids: ['file-uuid-1'],
  });
  assert.equal(
    useRuntimeConsoleStore.getState().activeQuote.quoteCode,
    'Q20261223Z1',
  );
  assert.equal(useRuntimeConsoleStore.getState().wizardStep, 2);

  const quoteFailFetch = captureFetch([], () =>
    jsonResponse({ error: 'INVALID_REQUEST', message: '缺少输入' }, 422),
  );
  const quoteFail = await useRuntimeConsoleStore
    .getState()
    .requestQuote({ workflowSlug: 'content-review' }, { fetchImpl: quoteFailFetch });
  assert.equal(quoteFail.ok, false);
  assert.match(quoteFail.errorText ?? '', /INVALID_REQUEST/);

  // Runs list parses real items/counts; stop failure never fabricates stop_requested
  resetRuntimeConsoleStoreForTest();
  const runningRun = {
    run_id: 'R2026122302',
    workflow: 'content-review',
    workflow_name_zh: '工业级内容审核',
    workflow_name_en: 'Industrial Content Review',
    state: 'running',
    units: 2,
    reserved: '200',
    charged: '0',
    refunded: '0',
    created_at: '2026-12-23T01:00:00Z',
    appeal_deadline: '2099-01-01T00:00:00Z',
    can_cancel: true,
    can_accept: false,
    can_appeal: false,
    accepted_at: null,
    appeal: null,
    deliverables: [],
    summary_csv: null,
    unit_rows: [{ position: 1 }, { position: 2 }],
  };
  const runsFetch = captureFetch([], () =>
    jsonResponse({
      items: [runningRun],
      offset: 0,
      next_offset: null,
      counts: { review: 1, appeals_open: 0 },
      scope: 'account',
    }),
  );
  await useRuntimeConsoleStore.getState().loadRuns('all', {
    fetchImpl: runsFetch,
  });
  assert.equal(useRuntimeConsoleStore.getState().runs.length, 1);
  assert.equal(useRuntimeConsoleStore.getState().runs[0]?.runNumber, 'R2026122302');
  assert.equal(useRuntimeConsoleStore.getState().runsCounts?.review, 1);
  assert.equal(useRuntimeConsoleStore.getState().runsScope, 'account');

  const stopMissingAuditFetch = captureFetch([], () =>
    jsonResponse({ run_id: 'R2026122302', run_state: 'running' }),
  );
  const stopMissing = await useRuntimeConsoleStore
    .getState()
    .runStop('R2026122302', { fetchImpl: stopMissingAuditFetch });
  assert.equal(stopMissing.ok, false);
  assert.equal(stopMissing.errorCode, 'STOP_AUDIT_MISSING');
  assert.equal(
    useRuntimeConsoleStore.getState().runs[0]?.state,
    'running',
  );
  assert.equal(useRuntimeConsoleStore.getState().runs[0]?.stopAudit, null);

  const stopCalls: CapturedRequest[] = [];
  const stopOkFetch = captureFetch(stopCalls, () =>
    jsonResponse({
      run_id: 'R2026122302',
      run_state: 'cancelled',
      stop_and_release_audit: {
        execution_stop_state: 'stopped',
        reservation_release_state: 'reconciliation_pending',
        reserved_credits: 200,
        settled_credits: 0,
        released_credits: 0,
      },
    }),
  );
  const stopOk = await useRuntimeConsoleStore
    .getState()
    .runStop('R2026122302', { fetchImpl: stopOkFetch });
  assert.equal(stopOk.ok, true);
  assert.equal(
    stopCalls[0]?.url,
    '/api/store/v1/runs/R2026122302/stop',
  );
  const stoppedRun = useRuntimeConsoleStore.getState().runs[0]!;
  assert.equal(stoppedRun.state, 'cancelled');
  assert.equal(stoppedRun.canCancel, false);
  assert.equal(stoppedRun.stopAudit?.execution_stop_state, 'stopped');
  assert.equal(
    stoppedRun.stopAudit?.reservation_release_state,
    'reconciliation_pending',
  );

  // Accept failure leaves run untouched; 2xx upserts the server run
  const acceptFailFetch = captureFetch([], () =>
    jsonResponse({ error: 'APPEAL_EXISTS', message: '已发起申诉' }, 409),
  );
  const acceptFail = await useRuntimeConsoleStore
    .getState()
    .acceptRun('R2026122302', { fetchImpl: acceptFailFetch });
  assert.equal(acceptFail.ok, false);
  assert.equal(
    useRuntimeConsoleStore.getState().runs[0]?.acceptedAt,
    null,
  );
  const acceptOkFetch = captureFetch([], () =>
    jsonResponse({
      run: {
        ...runningRun,
        state: 'delivered',
        can_cancel: false,
        can_accept: false,
        accepted_at: '2026-12-23T03:00:00Z',
      },
    }),
  );
  const acceptOk = await useRuntimeConsoleStore
    .getState()
    .acceptRun('R2026122302', { fetchImpl: acceptOkFetch });
  assert.equal(acceptOk.ok, true);
  assert.equal(
    useRuntimeConsoleStore.getState().runs[0]?.acceptedAt,
    '2026-12-23T03:00:00Z',
  );
});

test('4. Fake seeded run/plan/key markers are absent from production components and fixtures', () => {
  const read = (rel: string): string =>
    readFileSync(new URL(rel, import.meta.url), 'utf8');
  const wizard = read('../src/components/trial-remote/WebRunWizardView.tsx');
  assert.equal(wizard.includes('Q20261218A1'), false);
  assert.equal(wizard.includes('R2026121802'), false);
  assert.equal(wizard.includes('SYN0000101-hero-front.png'), false);
  assert.equal(wizard.includes('units: 4'), false);
  assert.equal(wizard.includes('setUploadedFileSummary('), true);
  assert.equal(wizard.includes('uploadInputFile(file'), true);

  const deviceView = read('../src/components/device/DeviceAuthView.tsx');
  assert.equal(deviceView.includes('DEVICE_CANDIDATE_ACCOUNTS'), false);
  assert.equal(deviceView.includes('acct-personal-01'), false);

  const deviceActions = read('../src/stores/runtimeConsoleDeviceActions.ts');
  const consoleActions = read('../src/stores/runtimeConsoleConsoleActions.ts');
  assert.equal(deviceActions.includes('ttl_days'), false);
  assert.equal(consoleActions.includes('ttl_days'), false);
  assert.equal(consoleActions.includes('generateUuidV4'), false);
  assert.equal(consoleActions.includes('/api/store/keys/'), true);
  assert.equal(deviceActions.includes('/api/store/device/account?code='), true);

  const fixture = read('../src/lib/runtime-console-data.ts');
  assert.equal(fixture.includes('deliverables/dlv-'), false);
  assert.equal(fixture.includes('downloadHref'), false);

  const governanceStore = read('../src/stores/useGovernanceCenterStore.ts');
  assert.equal(governanceStore.includes('EX-20261218-'), false);
  assert.equal(governanceStore.includes('AP-20261218-'), false);
  assert.equal(governanceStore.includes('9a0364b9'), false);
  assert.equal(governanceStore.includes('target_version'), false);
  const exitActions = read('../src/stores/governanceExitActions.ts');
  assert.equal(exitActions.includes('EX-20261218-'), false);
  assert.equal(exitActions.includes('actions_matrix'), true);
  assert.equal(exitActions.includes('selected_steps'), false);

  const versionActions = read('../src/stores/governanceVersionActions.ts');
  assert.equal(
    versionActions.includes("'/api/store/v1/governance/versions'"),
    true,
  );
  assert.equal(versionActions.includes('?lang='), false);
  assert.equal(
    versionActions.includes("route.startsWith('/store/')"),
    true,
  );
  const versionView = read('../src/components/governance/VersionUpdateView.tsx');
  assert.equal(
    versionView.includes('localizeHref(versionUpgradeRoute, locale)'),
    true,
  );
  assert.equal(wizard.includes('applyLoadedQuote(mapped)'), true);
  assert.equal(wizard.includes('loadRunDetail(mapped.runNumber)'), true);
  const remoteView = read('../src/components/trial-remote/RemoteDispatchView.tsx');
  assert.equal(remoteView.includes('if (!authenticated) return;'), true);
});
