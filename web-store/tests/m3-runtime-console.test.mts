import assert from 'node:assert/strict';
import { readFileSync } from 'node:fs';
import test from 'node:test';

import {
  DEMO_API_KEYS,
  DEMO_USAGE_BREAKDOWN,
  MCP_INTEGRATION_ENDPOINTS,
  MCP_STANDARD_ERROR_CODES,
  MCP_TOOLS_CATALOG,
  SYNTHETIC_REMOTE_RUNS,
  SYNTHETIC_TRIAL_SAMPLES,
} from '../src/lib/runtime-console-data.ts';
import {
  canActorAcceptBoundMatter,
  canExportOrCopyDraft,
  CANONICAL_ENTERPRISE_DISPLAY_ZH,
  evaluateStopAndReleaseState,
  guardDraftClipboardAction,
  inspectStorageForPlaintextApiKey,
  MAX_INPUT_UPLOAD_BYTES,
  resolveConsoleBalanceView,
  validateDeviceKeyConfig,
  validateMatterBindRef,
  validateUploadFileSize,
} from '../src/lib/runtime-console-engine.ts';
import { mapQuoteEnvelope } from '../src/lib/store-run-mappers.ts';
import {
  buildDeviceAuthLoginHref,
  DEVICE_CONSOLE_MESSAGES,
} from '../src/locales/device-console.messages.ts';
import { TRIAL_REMOTE_MESSAGES } from '../src/locales/trial-remote.messages.ts';
import {
  resetRuntimeConsoleStoreForTest,
  useRuntimeConsoleStore,
} from '../src/stores/useRuntimeConsoleStore.ts';
import { useSessionAccountStore } from '../src/stores/useSessionAccountStore.ts';

const FORBIDDEN_TYPO = '众' + '智之门';

test('1. Quote confirmation and matter binding enter UNKNOWN_PENDING_VERIFY under weak-network timeouts and lock blind duplicate re-submission', async () => {
  let seq = 0;
  resetRuntimeConsoleStoreForTest(() => `req-fixed-000${++seq}`);

  let quotePostCalls = 0;
  const timeoutFetch: typeof fetch = async (_input, init) => {
    if ((init?.method ?? 'GET') === 'POST') {
      quotePostCalls += 1;
    }
    const err = new Error('Simulated weak-network gateway timeout');
    err.name = 'TimeoutError';
    throw err;
  };

  // 1a. Quote confirmation weak-network timeout -> UNKNOWN_PENDING_VERIFY + locks second POST
  const firstQuoteAttempt = await useRuntimeConsoleStore
    .getState()
    .confirmQuoteIdempotent('Q20261218A1', { fetchImpl: timeoutFetch });
  assert.equal(firstQuoteAttempt.outcome, 'UNKNOWN_PENDING_VERIFY');
  assert.equal(
    useRuntimeConsoleStore.getState().quoteConfirmPhase,
    'UNKNOWN_PENDING_VERIFY',
  );
  assert.equal(quotePostCalls, 1);

  const lockedSecondAttempt = await useRuntimeConsoleStore
    .getState()
    .confirmQuoteIdempotent('Q20261218A1', { fetchImpl: timeoutFetch });
  assert.equal(lockedSecondAttempt.outcome, 'UNKNOWN_PENDING_VERIFY');
  assert.equal(
    lockedSecondAttempt.clientRequestId,
    firstQuoteAttempt.clientRequestId,
  );
  assert.equal(
    quotePostCalls,
    1,
    'Duplicate quote confirm POST must be blocked while in UNKNOWN_PENDING_VERIFY',
  );

  // Verify receipt succeeds -> transitions cleanly to CONFIRMED with identical clientRequestId
  const verifyFetchOk: typeof fetch = async () =>
    new Response(
      JSON.stringify({
        quote: { quote_id: 'Q20261218A1', decision: 'confirmed', run_id: 'R2026121802' },
      }),
      { status: 200, headers: { 'Content-Type': 'application/json' } },
    );
  const verifiedQuote = await useRuntimeConsoleStore
    .getState()
    .verifyPendingQuoteConfirm('Q20261218A1', { fetchImpl: verifyFetchOk });
  assert.equal(verifiedQuote.outcome, 'CONFIRMED');
  assert.equal(verifiedQuote.clientRequestId, firstQuoteAttempt.clientRequestId);
  assert.equal(useRuntimeConsoleStore.getState().quoteConfirmPhase, 'CONFIRMED');

  // 1b. Post-delivery bind-matter weak-network timeout -> UNKNOWN_PENDING_VERIFY + locks re-submit
  let bindPostCalls = 0;
  const bindTimeoutFetch: typeof fetch = async (_input, init) => {
    if ((init?.method ?? 'GET') === 'POST') {
      bindPostCalls += 1;
    }
    return new Response(JSON.stringify({ error: 'GATEWAY_TIMEOUT' }), {
      status: 504,
      headers: { 'Content-Type': 'application/json' },
    });
  };

  const firstBind = await useRuntimeConsoleStore
    .getState()
    .bindRunToMatterIdempotent('R2026121801', 'M-204', {
      fetchImpl: bindTimeoutFetch,
    });
  assert.equal(firstBind.ok, false);
  assert.equal(firstBind.phase, 'UNKNOWN_PENDING_VERIFY');
  assert.equal(firstBind.normalizedMatterRef, '#M-204');
  assert.equal(bindPostCalls, 1);

  const secondBind = await useRuntimeConsoleStore
    .getState()
    .bindRunToMatterIdempotent('R2026121801', 'M-204', {
      fetchImpl: bindTimeoutFetch,
    });
  assert.equal(secondBind.phase, 'UNKNOWN_PENDING_VERIFY');
  assert.equal(
    bindPostCalls,
    1,
    'Duplicate bind-matter POST must be blocked while in UNKNOWN_PENDING_VERIFY',
  );
});

test('2. bind-matter format validation allows M-204 / #M-204, blocks free text and ASINs, and enforces zero re-run / independent recipient acceptance', async () => {
  resetRuntimeConsoleStoreForTest();

  // Allows M-204 and #M-204
  const validBare = validateMatterBindRef('M-204');
  assert.equal(validBare.valid, true);
  if (validBare.valid) {
    assert.equal(validBare.normalizedMatterRef, '#M-204');
  }

  const validHash = validateMatterBindRef('  #m-20489 ');
  assert.equal(validHash.valid, true);
  if (validHash.valid) {
    assert.equal(validHash.normalizedMatterRef, '#M-20489');
  }

  // Blocks Amazon ASINs (e.g. B09X123456) and free-form long text without firing HTTP calls
  let networkHit = 0;
  const spyFetch: typeof fetch = async () => {
    networkHit += 1;
    return new Response('{}', { status: 200 });
  };

  const asinRejected = await useRuntimeConsoleStore
    .getState()
    .bindRunToMatterIdempotent('R2026121801', 'B09X123456', {
      fetchImpl: spyFetch,
    });
  assert.equal(asinRejected.ok, false);
  assert.equal(asinRejected.errorCode, 'MATTER_REF_CONTAINS_ASIN_OR_PII');

  const freeTextRejected = await useRuntimeConsoleStore
    .getState()
    .bindRunToMatterIdempotent(
      'R2026121801',
      '请把本次审核产物直接挂载到北美新品主图上架事项并顺便附带私有描述正文',
      { fetchImpl: spyFetch },
    );
  assert.equal(freeTextRejected.ok, false);
  assert.equal(freeTextRejected.errorCode, 'INVALID_MATTER_REF');
  assert.equal(networkHit, 0);

  // Confirmed matter binding enforces zero re-run, 0 extra credit, and blocks creator self-acceptance
  const okFetch: typeof fetch = async () =>
    new Response(JSON.stringify({ ok: true }), {
      status: 200,
      headers: { 'Content-Type': 'application/json' },
    });
  const bound = await useRuntimeConsoleStore
    .getState()
    .bindRunToMatterIdempotent('R2026121801', 'M-204', {
      fetchImpl: okFetch,
      startedByUserId: 'usr-creator-01',
    });
  assert.equal(bound.ok, true);
  const record = useRuntimeConsoleStore.getState().latestMatterBinding;
  assert.ok(record);
  assert.equal(record.matter_ref, '#M-204');
  assert.equal(record.re_executed, false);
  assert.equal(record.additional_credits_charged, 0);
  assert.equal(record.requires_independent_recipient_acceptance, true);

  assert.equal(
    canActorAcceptBoundMatter('usr-creator-01', 'usr-creator-01').allowed,
    false,
  );
  assert.equal(
    canActorAcceptBoundMatter('usr-creator-01', 'usr-reviewer-02').allowed,
    true,
  );
});

interface CapturedRequest {
  readonly url: string;
  readonly method: string;
  readonly headers: Readonly<Record<string, string>>;
  readonly body: unknown;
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
    calls.push({ url, method, headers, body: parsedBody });
    return handler(url, init ?? {});
  };
}

test('3. Device auth consumes real GET lookup/account APIs, sends validity_days, and surfaces StoreApiError', async () => {
  resetRuntimeConsoleStoreForTest();
  useSessionAccountStore.getState().applySessionPayload({
    authenticated: true,
    csrf_token: 'test-csrf-token',
    active_account_id: 'acct-ent-zhongmiao-owner',
    accounts: [
      {
        id: 'acct-ent-zhongmiao-owner',
        name: '众妙之门 · 企业',
        kind: 'business',
        role: 'owner',
      },
      {
        id: 'acct-ent-zhongmiao-member',
        name: '众妙之门 · 企业',
        kind: 'business',
        role: 'member',
      },
      {
        id: 'acct-personal-01',
        name: '个人工作区',
        kind: 'personal',
        role: 'owner',
      },
    ],
  });

  // 3a. Non-2xx lookup (410 DEVICE_CODE_EXPIRED) blocks and never advances locally
  const expiredCalls: CapturedRequest[] = [];
  const expiredFetch = captureFetch(expiredCalls, () =>
    jsonResponse({ error: 'DEVICE_CODE_EXPIRED', message: '设备码已过期。' }, 410),
  );
  const expiredRes = await useRuntimeConsoleStore
    .getState()
    .submitVerifyDeviceCode('ZZZZ-0000', { fetchImpl: expiredFetch });
  assert.equal(expiredRes.ok, false);
  assert.equal(useRuntimeConsoleStore.getState().deviceStep, 'expired');
  assert.match(
    useRuntimeConsoleStore.getState().deviceErrorText ?? '',
    /DEVICE_CODE_EXPIRED/,
  );
  assert.equal(expiredCalls[0]?.method, 'GET');
  assert.equal(expiredCalls[0]?.url, '/api/store/device?code=ZZZZ-0000');

  // 3b. Verify 8-char code via GET /api/store/device?code= and store real accounts
  resetRuntimeConsoleStoreForTest();
  let lookupCalls: CapturedRequest[] = [];
  const lookupFetch = captureFetch(lookupCalls, () =>
    jsonResponse({
      user_code: 'HKQT-7342',
      client_name: 'Codex Desktop',
      expires_at: '2026-12-24T12:00:00Z',
      accounts: [
        {
          id: 'acct-ent-zhongmiao-member',
          name: '众妙之门 · 企业',
          kind: 'business',
          role: 'member',
          balance: '100',
        },
        {
          id: 'acct-ent-zhongmiao-owner',
          name: '众妙之门 · 企业',
          kind: 'business',
          role: 'owner',
          balance: '1200',
        },
        {
          id: 'acct-personal-01',
          name: '个人工作区',
          kind: 'personal',
          role: 'owner',
          balance: '50',
        },
      ],
    }),
  );
  const verifyRes = await useRuntimeConsoleStore
    .getState()
    .submitVerifyDeviceCode('hkqt7342', { fetchImpl: lookupFetch });
  assert.equal(verifyRes.ok, true);
  assert.equal(lookupCalls[0]?.method, 'GET');
  assert.equal(lookupCalls[0]?.url, '/api/store/device?code=HKQT-7342');
  assert.equal(useRuntimeConsoleStore.getState().deviceUserCode, 'HKQT-7342');
  assert.equal(useRuntimeConsoleStore.getState().deviceStep, 'select_account');
  assert.equal(useRuntimeConsoleStore.getState().deviceAccounts.length, 3);
  assert.equal(useRuntimeConsoleStore.getState().deviceClientName, 'Codex Desktop');

  // 3c. Selecting non-owner enterprise member uses GET /device/account and surfaces 403 OWNER_REQUIRED
  const memberCalls: CapturedRequest[] = [];
  const memberFetch = captureFetch(memberCalls, () =>
    jsonResponse(
      { error: 'OWNER_REQUIRED', message: '仅账户所有者可签发外部 Key。' },
      403,
    ),
  );
  const nonOwnerRes = await useRuntimeConsoleStore
    .getState()
    .selectDeviceAccount('acct-ent-zhongmiao-member', {
      fetchImpl: memberFetch,
    });
  assert.equal(nonOwnerRes.allowed, false);
  assert.equal(nonOwnerRes.errorCode, 'OWNER_REQUIRED');
  assert.equal(memberCalls[0]?.method, 'GET');
  assert.equal(
    memberCalls[0]?.url,
    '/api/store/device/account?code=HKQT-7342&account_id=acct-ent-zhongmiao-member',
  );
  assert.equal(
    useRuntimeConsoleStore.getState().deviceStep,
    'blocked_non_owner',
  );
  assert.equal(useRuntimeConsoleStore.getState().deviceErrorStatus, 403);

  // 3d. Selecting enterprise owner unlocks configure_key with real server scope
  const ownerCalls: CapturedRequest[] = [];
  const ownerFetch = captureFetch(ownerCalls, () =>
    jsonResponse({
      keys: [],
      count: 1,
      limit: 20,
      at_limit: false,
      budget: { monthly_budget: 2000, month_used: '0', remaining: '2000' },
      workflows: [
        {
          slug: 'content-review',
          name_zh: '工业级内容审核',
          name_en: 'Industrial Content Review',
          status: 'listed',
        },
      ],
    }),
  );
  const ownerRes = await useRuntimeConsoleStore
    .getState()
    .selectDeviceAccount('acct-ent-zhongmiao-owner', { fetchImpl: ownerFetch });
  assert.equal(ownerRes.allowed, true);
  assert.equal(ownerRes.nextStep, 'configure_key');
  assert.equal(useRuntimeConsoleStore.getState().deviceStep, 'configure_key');
  assert.equal(
    useRuntimeConsoleStore.getState().deviceAccountWorkflows[0]?.slug,
    'content-review',
  );
  const guardrail = useRuntimeConsoleStore.getState().deviceGuardrail;
  assert.equal(guardrail.actionCeilingTier, 'L0_L1_READ_ONLY_AND_REVIEW');
  assert.equal(guardrail.grantsExternalStoreWrite, false);
  assert.equal(guardrail.subjectToEnterpriseInstantRevocation, true);

  // Budget inversion (per_run_cap > monthly_budget) must reject submission
  const inverted = validateDeviceKeyConfig({
    keyName: 'Inverted Cap Key',
    perRunCap: 3000,
    monthlyBudget: 1000,
    ttlDays: 90,
    selectedWorkflows: ['content-review'],
    existingActiveKeyCount: 2,
  });
  assert.equal(inverted.valid, false);
  if (!inverted.valid) {
    assert.equal(inverted.code, 'PER_RUN_CAP_EXCEEDS_MONTHLY_BUDGET');
  }

  // 3e. Confirm sends validity_days (never ttl_days) and only advances on 2xx
  useRuntimeConsoleStore.getState().updateDeviceKeyDraft({
    keyName: 'Ephemeral Test Key',
    perRunCap: 150,
    monthlyBudget: 2000,
    ttlDays: 180,
    selectedWorkflows: ['content-review'],
    replaceKeyId: null,
  });
  const confirmFailCalls: CapturedRequest[] = [];
  const confirmFailFetch = captureFetch(confirmFailCalls, () =>
    jsonResponse(
      { error: 'INVALID_REQUEST', message: '请求字段不合法。' },
      422,
    ),
  );
  const confirmFail = await useRuntimeConsoleStore
    .getState()
    .submitConfirmDeviceAuth({ fetchImpl: confirmFailFetch });
  assert.equal(confirmFail.ok, false);
  assert.equal(useRuntimeConsoleStore.getState().deviceStep, 'configure_key');
  assert.match(
    useRuntimeConsoleStore.getState().deviceErrorText ?? '',
    /INVALID_REQUEST/,
  );
  assert.equal(confirmFailCalls[0]?.method, 'POST');
  assert.equal(confirmFailCalls[0]?.url, '/api/store/device/confirm');
  const failBody = confirmFailCalls[0]?.body as Record<string, unknown>;
  assert.equal(failBody.validity_days, 180);
  assert.equal('ttl_days' in failBody, false);
  assert.equal(confirmFailCalls[0]?.headers['X-CSRFToken'], 'test-csrf-token');
  assert.equal(
    confirmFailCalls[0]?.headers['X-Billing-Account'],
    'acct-ent-zhongmiao-owner',
  );

  const confirmOkCalls: CapturedRequest[] = [];
  const confirmOkFetch = captureFetch(confirmOkCalls, () =>
    jsonResponse({
      item: {
        id: 'key-1',
        name: 'Ephemeral Test Key',
        display: 'sk-sage-abcd…1234',
        prefix: 'sk-sage-abcd',
        last4: '1234',
        status: 'active',
        workflows: ['content-review'],
        monthly_budget: 2000,
        per_run_cap: 150,
        month_used: '0',
        reserved: '0',
        validity_days: 180,
      },
      account: {
        id: 'acct-ent-zhongmiao-owner',
        name: '众妙之门 · 企业',
        kind: 'business',
      },
      replaced: null,
    }),
  );
  const approved = await useRuntimeConsoleStore
    .getState()
    .submitConfirmDeviceAuth({ fetchImpl: confirmOkFetch });
  assert.equal(approved.ok, true);
  assert.equal(useRuntimeConsoleStore.getState().deviceStep, 'approved');
  assert.equal(
    useRuntimeConsoleStore.getState().deviceConfirmSummary?.item?.id,
    'key-1',
  );
  const okBody = confirmOkCalls[0]?.body as Record<string, unknown>;
  assert.deepEqual(Object.keys(okBody).sort(), [
    'account_id',
    'code',
    'monthly_budget',
    'name',
    'per_run_cap',
    'replace_key_id',
    'validity_days',
    'workflows',
  ]);

  // 3f. Deny runs POST /api/store/device/deny and only advances on 2xx
  useRuntimeConsoleStore.getState().resetDeviceFlow();
  useRuntimeConsoleStore.getState().setDeviceUserCode('HKQT-7342');
  const denyFailCalls: CapturedRequest[] = [];
  const denyFailFetch = captureFetch(denyFailCalls, () =>
    jsonResponse({ error: 'RATE_LIMITED', message: '请求过于频繁。' }, 429),
  );
  const denyFail = await useRuntimeConsoleStore
    .getState()
    .submitDenyDeviceAuth({ fetchImpl: denyFailFetch });
  assert.equal(denyFail.ok, false);
  assert.equal(useRuntimeConsoleStore.getState().deviceStep, 'verify_code');
  assert.equal(denyFailCalls[0]?.url, '/api/store/device/deny');
  assert.equal(denyFailCalls[0]?.method, 'POST');

  const denyOkFetch = captureFetch([], () => jsonResponse({ state: 'denied' }));
  const denyOk = await useRuntimeConsoleStore
    .getState()
    .submitDenyDeviceAuth({ fetchImpl: denyOkFetch });
  assert.equal(denyOk.ok, true);
  assert.equal(useRuntimeConsoleStore.getState().deviceStep, 'denied');

  // 21 MB upload limit check
  assert.equal(
    validateUploadFileSize(MAX_INPUT_UPLOAD_BYTES, 'input').valid,
    true,
  );
  const oversize = validateUploadFileSize(
    MAX_INPUT_UPLOAD_BYTES + 1,
    'input',
  );
  assert.equal(oversize.valid, false);
  if (!oversize.valid) {
    assert.equal(oversize.code, 'FILE_TOO_LARGE_21MB');
  }

  // One-time plaintext sk-sage-... key comes only from server 201 and stays memory-only
  const mockLocal = new Map<string, string>();
  const mockSession = new Map<string, string>();
  const wrapStorage = (m: Map<string, string>) => ({
    get length() {
      return m.size;
    },
    key: (i: number) => Array.from(m.keys())[i] ?? null,
    getItem: (k: string) => m.get(k) ?? null,
  });

  const createInput = {
    keyName: 'Ephemeral Test Key',
    perRunCap: 100,
    monthlyBudget: 1000,
    ttlDays: 180,
    selectedWorkflows: ['content-review'],
    existingActiveKeyCount: 2,
  };
  useRuntimeConsoleStore.getState().openCreateKeyDrawer();
  const createFailFetch = captureFetch([], () =>
    jsonResponse({ error: 'INVALID_REQUEST', message: 'bad payload' }, 422),
  );
  const failedCreate = await useRuntimeConsoleStore
    .getState()
    .createConsoleApiKey(createInput, { fetchImpl: createFailFetch });
  assert.equal(failedCreate.ok, false);
  assert.equal(failedCreate.oneTimeSecret, null);
  assert.equal(useRuntimeConsoleStore.getState().ephemeralPlaintextKey, null);
  assert.match(
    useRuntimeConsoleStore.getState().createKeyError ?? '',
    /INVALID_REQUEST/,
  );

  const createCalls: CapturedRequest[] = [];
  const serverKey =
    'sk-sage-abcd-' + '0123456789abcdefghijkmnpqrstuvwxyz';
  const createOkFetch = captureFetch(createCalls, () =>
    jsonResponse(
      {
        key: serverKey,
        item: {
          id: 'key-2',
          name: 'Ephemeral Test Key',
          display: 'sk-sage-abcd…wxyz',
          prefix: 'sk-sage-abcd',
          last4: 'wxyz',
          status: 'active',
          workflows: ['content-review'],
          monthly_budget: 1000,
          per_run_cap: 100,
          month_used: '0',
          reserved: '0',
          validity_days: 180,
        },
      },
      201,
    ),
  );
  const created = await useRuntimeConsoleStore
    .getState()
    .createConsoleApiKey(createInput, { fetchImpl: createOkFetch });
  assert.equal(created.ok, true);
  assert.equal(created.oneTimeSecret, serverKey);
  assert.equal(
    useRuntimeConsoleStore.getState().ephemeralPlaintextKey,
    serverKey,
  );
  const createBody = createCalls[0]?.body as Record<string, unknown>;
  assert.equal(createBody.validity_days, 180);
  assert.equal('ttl_days' in createBody, false);
  assert.equal(createCalls[0]?.url, '/api/store/keys');
  assert.equal(createCalls[0]?.method, 'POST');
  assert.equal(
    inspectStorageForPlaintextApiKey([
      wrapStorage(mockLocal),
      wrapStorage(mockSession),
    ]),
    0,
  );

  useRuntimeConsoleStore.getState().closeCreateKeyDrawer();
  assert.equal(useRuntimeConsoleStore.getState().ephemeralPlaintextKey, null);
});

test('4. Console guest/empty state renders zero fake balances, zero entity-name typo, honest two-fact stop/release audit, and outbound draft gate', async () => {
  // 4a. Unauthenticated / empty console never fabricates numeric balances
  const guestBalances = resolveConsoleBalanceView({
    authenticated: false,
    liveFunding: { available: 9999, reserved: 200 },
  });
  assert.equal(guestBalances.state, 'unauthenticated_guest');
  assert.equal(guestBalances.showNumericBalances, false);
  assert.equal(guestBalances.availableCredits, null);
  assert.equal(guestBalances.reservedCredits, null);
  assert.equal(guestBalances.monthChargedCredits, null);

  const emptyAuthBalances = resolveConsoleBalanceView({
    authenticated: true,
    liveFunding: null,
  });
  assert.equal(emptyAuthBalances.state, 'empty_unverified');
  assert.equal(emptyAuthBalances.showNumericBalances, false);
  assert.equal(emptyAuthBalances.availableCredits, null);
  assert.equal(
    emptyAuthBalances.entityBadgeZh,
    CANONICAL_ENTERPRISE_DISPLAY_ZH,
  );

  // 4b. Canonical enterprise name is strictly 众妙之门 · 企业 with 0 typo across all fixtures & locales
  assert.equal(CANONICAL_ENTERPRISE_DISPLAY_ZH, '众妙之门 · 企业');
  const serializedCorpus = JSON.stringify({
    DEVICE_CONSOLE_MESSAGES,
    TRIAL_REMOTE_MESSAGES,
    SYNTHETIC_TRIAL_SAMPLES,
    SYNTHETIC_REMOTE_RUNS,
    DEMO_USAGE_BREAKDOWN,
    DEMO_API_KEYS,
    MCP_INTEGRATION_ENDPOINTS,
    MCP_TOOLS_CATALOG,
    MCP_STANDARD_ERROR_CODES,
  });
  assert.equal(
    serializedCorpus.includes(FORBIDDEN_TYPO),
    false,
    'Forbidden enterprise name typo must be 0 across all data and messages',
  );
  assert.equal(serializedCorpus.includes('众妙之门 · 企业'), true);

  // 4c. Negative assertion: stopped + reconciliation_pending MUST be amber warning and NEVER claim refunded
  const stopPending = evaluateStopAndReleaseState({
    execution_stop_state: 'stopped',
    reservation_release_state: 'reconciliation_pending',
    reserved_credits: 200,
    settled_credits: 0,
    released_credits: 0,
  });
  assert.equal(stopPending.bannerTone, 'warning');
  assert.equal(stopPending.creditsRefundedConfirmed, false);
  assert.equal(stopPending.headlineZh, '任务已停止 · 预留额度待账本对账确认');
  assert.equal(stopPending.headlineZh.includes('已退回'), false);
  assert.equal(stopPending.releaseLabelZh.includes('已退回'), false);

  // 4d. Negative assertion: Outbound draft in drafting / lvh_reviewing blocks copy & clipboard write
  let clipboardWrites = 0;
  const blockedDraftRes = await guardDraftClipboardAction(
    {
      id: 'drf-locked',
      titleZh: '待复核草稿',
      titleEn: 'Pending Draft',
      contentZh: '草稿正文',
      contentEn: 'Draft body',
      state: 'lvh_reviewing',
    },
    'zh',
    () => {
      clipboardWrites += 1;
    },
  );
  assert.equal(canExportOrCopyDraft('drafting'), false);
  assert.equal(canExportOrCopyDraft('lvh_reviewing'), false);
  assert.equal(blockedDraftRes.copied, false);
  assert.equal(blockedDraftRes.blockedReason, 'DRAFT_REVIEW_NOT_READY');
  assert.equal(clipboardWrites, 0);
});

test('5. Quote detail restores nested run_id/processed/decision and tracks run state', async () => {
  resetRuntimeConsoleStoreForTest();
  useSessionAccountStore.getState().applySessionPayload({
    authenticated: true,
    csrf_token: ['csrf', 'quote', 'restore'].join('-'),
    active_account_id: 'acct-quote-restore-1',
    accounts: [
      {
        id: 'acct-quote-restore-1',
        name: '报价恢复测试账户',
        kind: 'personal',
        role: 'owner',
      },
    ],
  });
  const quoteDetail = mapQuoteEnvelope(
    {
      quote: {
        quote_id: 'Q2026122301',
        workflow: 'sentiment',
        units: 1,
        unit_price: 0,
        trial_units: 1,
        paid_units: 0,
        max_credits: 0,
        needs_confirm: false,
        decision: 'confirmed',
        processed: true,
        expired: false,
        expires_at: '2099-01-01T00:00:00Z',
        summary: '预计消耗 0 credits',
        run_id: 'R2026122301',
        can_decide: false,
      },
      role: 'owner',
    },
    'sentiment',
  );
  assert.ok(quoteDetail);
  assert.equal(quoteDetail.runNumber, 'R2026122301');
  assert.equal(quoteDetail.processed, true);
  assert.equal(quoteDetail.decision, 'confirmed');

  // Restoring a processed quote must derive CONFIRMED so confirm/reject are not re-offered
  useRuntimeConsoleStore.getState().applyLoadedQuote(quoteDetail);
  assert.equal(
    useRuntimeConsoleStore.getState().quoteConfirmPhase,
    'CONFIRMED',
  );
  assert.equal(
    useRuntimeConsoleStore.getState().activeQuote.runNumber,
    'R2026122301',
  );

  const rejected = mapQuoteEnvelope(
    {
      quote: {
        quote_id: 'Q2026122302',
        workflow: 'content-review',
        decision: 'rejected',
        processed: true,
        run_id: null,
      },
      role: 'owner',
    },
    'content-review',
  );
  assert.ok(rejected);
  assert.equal(rejected.runNumber, null);
  useRuntimeConsoleStore.getState().applyLoadedQuote(rejected);
  assert.equal(
    useRuntimeConsoleStore.getState().quoteConfirmPhase,
    'REJECTED',
  );

  const openQuote = mapQuoteEnvelope(
    {
      quote: {
        quote_id: 'Q2026122303',
        workflow: 'content-review',
        decision: null,
        processed: false,
        needs_confirm: true,
        run_id: null,
      },
    },
    'content-review',
  );
  assert.ok(openQuote);
  useRuntimeConsoleStore.getState().applyLoadedQuote(openQuote);
  assert.equal(useRuntimeConsoleStore.getState().quoteConfirmPhase, 'IDLE');

  // loadRunDetail upserts the run so ?code= restoration resolves currentRun
  const detailCalls: CapturedRequest[] = [];
  const detailFetch = captureFetch(detailCalls, () =>
    jsonResponse({
      run: {
        run_id: 'R2026122301',
        workflow: 'sentiment',
        state: 'running',
        units: 1,
        reserved: '0',
        charged: '0',
        refunded: '0',
        can_cancel: true,
        can_accept: false,
        can_appeal: false,
      },
    }),
  );
  const loaded = await useRuntimeConsoleStore
    .getState()
    .loadRunDetail('R2026122301', { fetchImpl: detailFetch });
  assert.ok(loaded);
  assert.equal(detailCalls[0]?.method, 'GET');
  assert.equal(detailCalls[0]?.url, '/api/store/runs/R2026122301');
  assert.equal(
    useRuntimeConsoleStore
      .getState()
      .runs.find((r) => r.runNumber === 'R2026122301')?.state,
    'running',
  );
});

test('6. Device auth unauthenticated login CTA preserves bilingual user_code return target and obeys source guardrails', () => {
  const zhWithCode = buildDeviceAuthLoginHref('zh', 'HKQT-7342');
  assert.equal(
    zhWithCode,
    '/pages/auth.html?return=%2Fstore%2Fdevice%2F%3Fuser_code%3DHKQT-7342',
  );
  const zhUrl = new URL(zhWithCode, 'https://sagegogo.com');
  assert.equal(zhUrl.pathname, '/pages/auth.html');
  assert.equal(
    zhUrl.searchParams.get('return'),
    '/store/device/?user_code=HKQT-7342',
  );

  const enWithTrimmedCode = buildDeviceAuthLoginHref('en', '  HKQT-7342  ');
  assert.equal(
    enWithTrimmedCode,
    '/pages/auth-en.html?return=%2Fstore%2Fen%2Fdevice%2F%3Fuser_code%3DHKQT-7342',
  );
  const enUrl = new URL(enWithTrimmedCode, 'https://sagegogo.com');
  assert.equal(enUrl.pathname, '/pages/auth-en.html');
  assert.equal(
    enUrl.searchParams.get('return'),
    '/store/en/device/?user_code=HKQT-7342',
  );

  assert.equal(
    buildDeviceAuthLoginHref('zh', '   '),
    '/pages/auth.html?return=%2Fstore%2Fdevice%2F',
  );
  assert.equal(
    buildDeviceAuthLoginHref('en', ''),
    '/pages/auth-en.html?return=%2Fstore%2Fen%2Fdevice%2F',
  );

  const encodedSpecial = buildDeviceAuthLoginHref('zh', 'HKQT 7342&x=1');
  const specialReturn = new URL(encodedSpecial, 'https://sagegogo.com').searchParams.get(
    'return',
  );
  assert.ok(specialReturn);
  const nestedReturnUrl = new URL(specialReturn, 'https://sagegogo.com');
  assert.equal(nestedReturnUrl.pathname, '/store/device/');
  assert.equal(nestedReturnUrl.searchParams.get('user_code'), 'HKQT 7342&x=1');
  assert.equal(nestedReturnUrl.searchParams.get('x'), null);

  assert.equal(
    DEVICE_CONSOLE_MESSAGES.zh.device.verifyStep.signInToAuthorizeBtn,
    '登录后完成设备授权',
  );
  assert.equal(
    DEVICE_CONSOLE_MESSAGES.zh.device.verifyStep.signInRequiredHint,
    '当前尚未登录 Sage 账号。点击下方按钮完成登录后将自动返回本页并保留当前设备码。',
  );
  assert.equal(
    DEVICE_CONSOLE_MESSAGES.en.device.verifyStep.signInToAuthorizeBtn,
    'Sign in to authorize device',
  );
  assert.equal(
    DEVICE_CONSOLE_MESSAGES.en.device.verifyStep.signInRequiredHint,
    'Sign in to your Sage account first. You will be returned here automatically with your device code preserved.',
  );

  const deviceViewSrc = readFileSync(
    new URL('../src/components/device/DeviceAuthView.tsx', import.meta.url),
    'utf8',
  );
  const lineCount = deviceViewSrc.split('\n').length;
  assert.ok(
    lineCount < 850,
    `DeviceAuthView.tsx must remain < 850 lines (got ${lineCount})`,
  );
  assert.ok(
    lineCount < 750,
    `DeviceAuthView.tsx must remain < 750 lines (got ${lineCount})`,
  );
  assert.equal(deviceViewSrc.includes('useSessionAccountStore'), true);
  assert.equal(deviceViewSrc.includes('buildDeviceAuthLoginHref'), true);
  assert.equal(deviceViewSrc.includes('signInRequiredHint'), true);
  assert.equal(deviceViewSrc.includes('signInToAuthorizeBtn'), true);
  assert.equal(
    /linear-gradient|radial-gradient|conic-gradient|bg-gradient-to-/.test(
      deviceViewSrc,
    ),
    false,
  );
});
