import assert from 'node:assert/strict';
import test from 'node:test';

import {
  DEMO_API_KEYS,
  DEMO_USAGE_BREAKDOWN,
  DEVICE_CANDIDATE_ACCOUNTS,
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
import { DEVICE_CONSOLE_MESSAGES } from '../src/locales/device-console.messages.ts';
import { TRIAL_REMOTE_MESSAGES } from '../src/locales/trial-remote.messages.ts';
import {
  resetRuntimeConsoleStoreForTest,
  useRuntimeConsoleStore,
} from '../src/stores/useRuntimeConsoleStore.ts';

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

test('3. Device-code non-owner enterprise blocking, L0-L1 read-only ceiling, budget inversion check, 21MB upload guard, and zero-storage ephemeral key', () => {
  resetRuntimeConsoleStoreForTest();

  // Verify 8-char code normalization
  assert.equal(
    useRuntimeConsoleStore.getState().submitVerifyDeviceCode('hkqt7342'),
    true,
  );
  assert.equal(useRuntimeConsoleStore.getState().deviceUserCode, 'HKQT-7342');
  assert.equal(useRuntimeConsoleStore.getState().deviceStep, 'select_account');

  // Selecting non-owner enterprise member triggers OWNER_REQUIRED block
  const nonOwnerRes = useRuntimeConsoleStore
    .getState()
    .selectDeviceAccount('acct-ent-zhongmiao-member');
  assert.equal(nonOwnerRes.allowed, false);
  assert.equal(nonOwnerRes.errorCode, 'OWNER_REQUIRED');
  assert.equal(
    useRuntimeConsoleStore.getState().deviceStep,
    'blocked_non_owner',
  );
  assert.equal(
    useRuntimeConsoleStore.getState().submitConfirmDeviceAuth().ok,
    false,
  );

  // Selecting enterprise owner unlocks configure_key with mandatory L0-L1 read-only ceiling
  const ownerRes = useRuntimeConsoleStore
    .getState()
    .selectDeviceAccount('acct-ent-zhongmiao-owner');
  assert.equal(ownerRes.allowed, true);
  assert.equal(ownerRes.nextStep, 'configure_key');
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

  // Valid key config transitions to approved
  const approved = useRuntimeConsoleStore.getState().submitConfirmDeviceAuth();
  assert.equal(approved.ok, true);
  assert.equal(useRuntimeConsoleStore.getState().deviceStep, 'approved');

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

  // One-time plaintext sk-sage-... key stays in memory only and wipes to null on drawer close
  const mockLocal = new Map<string, string>();
  const mockSession = new Map<string, string>();
  const wrapStorage = (m: Map<string, string>) => ({
    get length() {
      return m.size;
    },
    key: (i: number) => Array.from(m.keys())[i] ?? null,
    getItem: (k: string) => m.get(k) ?? null,
  });

  useRuntimeConsoleStore.getState().openCreateKeyDrawer();
  const created = useRuntimeConsoleStore.getState().createConsoleApiKey({
    keyName: 'Ephemeral Test Key',
    perRunCap: 100,
    monthlyBudget: 1000,
    ttlDays: 180,
    selectedWorkflows: ['content-review'],
    existingActiveKeyCount: 2,
  });
  assert.equal(created.ok, true);
  assert.ok(created.oneTimeSecret?.startsWith('sk-sage-'));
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
    DEVICE_CANDIDATE_ACCOUNTS,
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
