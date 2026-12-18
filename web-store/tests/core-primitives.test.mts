import assert from 'node:assert/strict';
import test from 'node:test';

import { switchLocaleHref } from '../src/lib/i18n.ts';
import { formatCreditsText } from '../src/lib/formatters.ts';
import {
  detectSensitiveTokens,
  redactSensitiveText,
} from '../src/lib/sanitization.ts';
import {
  canonicalSixDimScopeJson,
  SixDimScopeValidationError,
  validateSixDimScope,
} from '../src/lib/scope-validator.ts';
import {
  IdempotentMutationGuard,
  storeFetchJson,
} from '../src/lib/api-client.ts';
import {
  registerAccountScopedReset,
  useSessionAccountStore,
} from '../src/stores/useSessionAccountStore.ts';

test('bilingual route switcher preserves subpath, query string, and hash symmetrically', () => {
  assert.equal(switchLocaleHref('/', 'en'), '/en/');
  assert.equal(switchLocaleHref('/en/', 'zh'), '/');
  assert.equal(
    switchLocaleHref('/device/', 'en', '?code=BCDF-2345', '#step-2'),
    '/en/device/?code=BCDF-2345#step-2',
  );
  assert.equal(
    switchLocaleHref('/en/device/', 'zh', '?code=BCDF-2345', '#step-2'),
    '/device/?code=BCDF-2345#step-2',
  );
  assert.equal(
    switchLocaleHref('/store/console/keys/', 'en'),
    '/en/console/keys/',
  );
});

test('formatCreditsText strictly follows lowercase 0 credit / N credits convention', () => {
  assert.equal(formatCreditsText(0), '0 credit');
  assert.equal(formatCreditsText(10), '10 credits');
  assert.equal(formatCreditsText(2400), '2,400 credits');
});

test('real-time sanitization detects and redacts ASIN, secret key, email, and phone', () => {
  const sample =
    'Check B08N5WRWNW with key sk-proj-1234567890abcdef and mail seller@example.com or +8613800138000';
  const hits = detectSensitiveTokens({ expectedOutcome: sample });
  assert.equal(hits.length, 4);
  const redacted = redactSensitiveText(sample);
  assert.ok(!redacted.includes('B08N5WRWNW'));
  assert.ok(!redacted.includes('sk-proj-'));
  assert.ok(!redacted.includes('seller@example.com'));
  assert.ok(redacted.includes('[REDACTED_ASIN]'));
  assert.ok(redacted.includes('[REDACTED_KEY]'));
  assert.ok(redacted.includes('[REDACTED_EMAIL]'));
  assert.ok(redacted.includes('[REDACTED_PHONE]'));
});

test('6-dimension scope validator normalizes deterministically and rejects real ASINs', () => {
  const scopeA = validateSixDimScope(
    {
      schema_version: '1.0',
      brand: ['zeta_syn', 'aurora_syn'],
      market: ['US', 'DE'],
      channel: ['shopify', 'amazon'],
      product: [' SYN0000102 ', 'SYN0000101'],
      period: { mode: 'rolling_days', days: 90 },
      campaign: '*',
    },
    { forbidRealAsin: true },
  );
  const scopeB = validateSixDimScope(
    {
      schema_version: '1.0',
      brand: ['aurora_syn', 'zeta_syn'],
      market: ['DE', 'US'],
      channel: ['amazon', 'shopify'],
      product: ['SYN0000101', 'SYN0000102'],
      period: { mode: 'rolling_days', days: 90 },
      campaign: '*',
    },
    { forbidRealAsin: true },
  );
  assert.equal(canonicalSixDimScopeJson(scopeA), canonicalSixDimScopeJson(scopeB));

  assert.throws(
    () =>
      validateSixDimScope(
        {
          schema_version: '1.0',
          brand: '*',
          market: '*',
          channel: '*',
          product: ['B08N5WRWNW'],
          period: { mode: 'unbounded' },
          campaign: 'none',
        },
        { forbidRealAsin: true },
      ),
    (err) =>
      err instanceof SixDimScopeValidationError &&
      err.reasonCode === 'REAL_ASIN_FORBIDDEN',
  );
});

test('IdempotentMutationGuard freezes clientRequestId on timeout/504 and replays safely after 404 verify', async () => {
  useSessionAccountStore.getState().applySessionPayload({
    authenticated: true,
    csrf_token: 'csrf-syn-token',
    active_account_id: '00000000-0000-4000-8000-000000000101',
  });

  let idSeq = 0;
  const guard = new IdempotentMutationGuard<{ receipt_id: string }>(() => {
    idSeq += 1;
    return `00000000-0000-4000-8000-00000000000${idSeq}`;
  });

  let callCount = 0;
  const recordedIds: string[] = [];

  const timeoutFetch: typeof fetch = async (_input, init) => {
    callCount += 1;
    const headers = init?.headers as Record<string, string>;
    recordedIds.push(headers['X-Client-Request-Id'] ?? '');
    const err = new Error('Simulated timeout');
    err.name = 'TimeoutError';
    throw err;
  };

  const first = await guard.submit(
    'gap-submit',
    '/api/store/v1/gaps/feedback',
    { title: 'Synthetic need' },
    { fetchImpl: timeoutFetch },
  );
  assert.equal(first.outcome, 'UNKNOWN_PENDING_VERIFY');
  assert.equal(first.clientRequestId, '00000000-0000-4000-8000-000000000001');
  assert.equal(callCount, 1);

  // Blind duplicate submit while in UNKNOWN_PENDING_VERIFY is locked without firing network or rotating ID!
  const second = await guard.submit(
    'gap-submit',
    '/api/store/v1/gaps/feedback',
    { title: 'Synthetic need' },
    { fetchImpl: timeoutFetch },
  );
  assert.equal(second.outcome, 'UNKNOWN_PENDING_VERIFY');
  assert.equal(second.clientRequestId, first.clientRequestId);
  assert.equal(callCount, 1);

  // Verify returns 404 -> safe replay uses the EXACT SAME clientRequestId!
  const verifyThenSuccessFetch: typeof fetch = async (input, init) => {
    const url = String(input);
    if (init?.method === 'GET' && url.includes(first.clientRequestId)) {
      return new Response(JSON.stringify({ error: 'GAP_RECEIPT_NOT_FOUND' }), {
        status: 404,
      });
    }
    const headers = init?.headers as Record<string, string>;
    recordedIds.push(headers['X-Client-Request-Id'] ?? '');
    return new Response(JSON.stringify({ receipt_id: 'GFB-20261218-TEST' }), {
      status: 201,
    });
  };

  const recovered = await guard.verifyOrReplayAfterNotFound(
    'gap-submit',
    (id) => `/api/store/v1/gaps/feedback/${id}`,
    '/api/store/v1/gaps/feedback',
    { fetchImpl: verifyThenSuccessFetch },
  );
  assert.equal(recovered.outcome, 'CONFIRMED');
  assert.equal(recovered.clientRequestId, first.clientRequestId);
  assert.deepEqual(recordedIds, [first.clientRequestId, first.clientRequestId]);
});

test('409 ACCOUNT_CHANGED flushes all registered account-scoped store slices', async () => {
  let resetTriggered = 0;
  const unregister = registerAccountScopedReset(() => {
    resetTriggered += 1;
  });

  const conflictFetch: typeof fetch = async (input) => {
    if (String(input) === '/api/auth/session') {
      return new Response(
        JSON.stringify({
          authenticated: true,
          csrf_token: 'csrf-2',
          active_account_id: '00000000-0000-4000-8000-000000000102',
        }),
        { status: 200 },
      );
    }
    return new Response(
      JSON.stringify({ error: { code: 'ACCOUNT_CHANGED', message: 'Switched' } }),
      { status: 409 },
    );
  };

  await assert.rejects(() =>
    storeFetchJson('/api/store/runs', { fetchImpl: conflictFetch }),
  );
  assert.ok(resetTriggered >= 1);
  assert.equal(useSessionAccountStore.getState().accountChangedAlert, true);
  unregister();
});
