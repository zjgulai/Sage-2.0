import {
  generateUuidV4,
  refreshAuthSession,
  readCookieToken,
  storeFetchJson,
  StoreApiError,
  type IdempotentCacheEntry,
  type IdempotentMutationOutcome,
  type StoreRequestOptions,
} from './api-client.ts';
import { useSessionAccountStore } from '../stores/useSessionAccountStore.ts';

export interface StoreMultipartOptions {
  readonly method?: 'POST';
  readonly headers?: Readonly<Record<string, string>>;
  readonly includeAccountHeader?: boolean;
  readonly timeoutMs?: number;
  readonly fetchImpl?: typeof fetch;
}

function extractErrorCode(
  parsedBody: unknown,
  status: number,
): { code: string; message: string } {
  if (typeof parsedBody === 'object' && parsedBody !== null) {
    const record = parsedBody as Record<string, unknown>;
    if (typeof record.error === 'string') {
      return {
        code: record.error,
        message:
          typeof record.message === 'string' ? record.message : record.error,
      };
    }
    if (typeof record.error === 'object' && record.error !== null) {
      const errObj = record.error as Record<string, unknown>;
      const code =
        typeof errObj.code === 'string' ? errObj.code : `HTTP_${status}`;
      const message =
        typeof errObj.message === 'string' ? errObj.message : code;
      return { code, message };
    }
  }
  return { code: `HTTP_${status}`, message: `Request failed with status ${status}` };
}

async function resolveCsrfToken(
  fetchImpl: typeof fetch,
): Promise<string | null> {
  const fromCookie = readCookieToken('csrftoken');
  if (fromCookie) {
    return fromCookie;
  }
  const existing = useSessionAccountStore.getState().csrfToken;
  if (existing) {
    return existing;
  }
  const refreshed = await refreshAuthSession(fetchImpl);
  return refreshed?.csrf_token ?? readCookieToken('csrftoken');
}

/**
 * Multipart upload helper. Mirrors storeFetchJson security semantics
 * (same-origin credentials + CSRF token + X-Billing-Account) without setting
 * a JSON Content-Type header so the browser can attach the multipart boundary.
 */
export async function storeFetchMultipart<T>(
  url: string,
  form: FormData,
  options: StoreMultipartOptions = {},
): Promise<T> {
  const fetchFn = options.fetchImpl ?? fetch;
  const headers: Record<string, string> = {
    Accept: 'application/json',
    ...(options.headers ?? {}),
  };

  const csrf = await resolveCsrfToken(fetchFn);
  if (csrf) {
    headers['X-CSRFToken'] = csrf;
  }

  if (options.includeAccountHeader !== false) {
    const activeAccountId = useSessionAccountStore.getState().activeAccountId;
    if (activeAccountId) {
      headers['X-Billing-Account'] = activeAccountId;
    }
  }

  const response = await fetchFn(url, {
    method: options.method ?? 'POST',
    credentials: 'same-origin',
    cache: 'no-store',
    headers,
    body: form,
    signal: AbortSignal.timeout(options.timeoutMs ?? 30_000),
  });

  const text = await response.text();
  let parsed: unknown = null;
  if (text) {
    try {
      parsed = JSON.parse(text) as unknown;
    } catch {
      throw new StoreApiError({
        status: response.status,
        code: 'NON_JSON_RESPONSE',
        message: 'Server returned a non-JSON payload.',
      });
    }
  }

  if (!response.ok) {
    const { code, message } = extractErrorCode(parsed, response.status);
    throw new StoreApiError({
      status: response.status,
      code,
      message,
      raw: parsed,
    });
  }

  return parsed as T;
}

export interface StoreErrorInfo {
  readonly status: number | null;
  readonly code: string;
  readonly message: string;
  readonly text: string;
}

export function describeStoreError(err: unknown): StoreErrorInfo {
  if (err instanceof StoreApiError) {
    return {
      status: err.status,
      code: err.code,
      message: err.message,
      text: `${err.code} (HTTP ${err.status}): ${err.message}`,
    };
  }
  if (err instanceof Error) {
    return {
      status: null,
      code: err.name || 'ERROR',
      message: err.message,
      text: err.message,
    };
  }
  return { status: null, code: 'UNKNOWN_ERROR', message: 'Unknown error', text: 'Unknown error' };
}

export function formatStoreError(err: unknown): string {
  return describeStoreError(err).text;
}

/**
 * A run deliverable download must be a server-signed backend link
 * `/api/store/downloads/<number>/<name>?exp=<ts>&sig=<hex>` that has not expired.
 */
export function isSignedDownloadLinkUsable(
  url: string | null | undefined,
  nowSeconds: number = Math.floor(Date.now() / 1000),
): boolean {
  if (!url) {
    return false;
  }
  try {
    const parsed = new URL(url, 'https://sagegogo.com');
    if (!parsed.pathname.startsWith('/api/store/downloads/')) {
      return false;
    }
    const parts = parsed.pathname.split('/').filter(Boolean);
    if (parts.length !== 5 || parts[3] === undefined || parts[4] === undefined) {
      return false;
    }
    const keys = Array.from(parsed.searchParams.keys());
    if (keys.some((k) => k !== 'exp' && k !== 'sig')) {
      return false;
    }
    const exp = parsed.searchParams.get('exp');
    const sig = parsed.searchParams.get('sig');
    if (!exp || !/^[0-9]{1,12}$/.test(exp) || !sig || sig.length < 16) {
      return false;
    }
    return Number(exp) > nowSeconds;
  } catch {
    return false;
  }
}


function isAmbiguousTransportFailure(err: unknown): boolean {
  if (err instanceof StoreApiError) {
    return (
      err.status === 502 ||
      err.status === 503 ||
      err.status === 504 ||
      err.code === 'NON_JSON_RESPONSE'
    );
  }
  if (err instanceof Error) {
    return (
      err.name === 'TimeoutError' ||
      err.name === 'AbortError' ||
      err.name === 'TypeError'
    );
  }
  return true;
}

/**
 * Weak-network idempotency guard for endpoints whose strict backend payload
 * whitelist rejects unknown JSON body keys. The stable clientRequestId travels
 * only in Idempotency-Key / X-Client-Request-Id headers.
 */
export class HeaderOnlyMutationGuard<TResult = unknown> {
  private readonly cache = new Map<string, IdempotentCacheEntry<TResult>>();
  private readonly makeId: () => string;

  constructor(makeId: () => string = generateUuidV4) {
    this.makeId = makeId;
  }

  getEntry(intentKey: string): IdempotentCacheEntry<TResult> | undefined {
    return this.cache.get(intentKey);
  }

  prepareIntent(
    intentKey: string,
    payload: Record<string, unknown>,
  ): IdempotentCacheEntry<TResult> {
    const existing = this.cache.get(intentKey);
    const serialized = JSON.stringify(payload);
    if (existing) {
      if (
        existing.phase === 'UNKNOWN_PENDING_VERIFY' ||
        existing.phase === 'IN_FLIGHT'
      ) {
        return existing;
      }
      if (
        (existing.phase === 'CONFIRMED' || existing.phase === 'IDLE') &&
        existing.serializedPayload === serialized
      ) {
        return existing;
      }
    }
    const entry: IdempotentCacheEntry<TResult> = {
      intentKey,
      clientRequestId: this.makeId(),
      serializedPayload: serialized,
      phase: 'IDLE',
    };
    this.cache.set(intentKey, entry);
    return entry;
  }

  async submit(
    intentKey: string,
    url: string,
    payload: Record<string, unknown>,
    options: Omit<StoreRequestOptions, 'method' | 'body' | 'clientRequestId'> = {},
  ): Promise<IdempotentMutationOutcome<TResult>> {
    const entry = this.prepareIntent(intentKey, payload);
    if (entry.phase === 'CONFIRMED' && entry.result !== undefined) {
      return {
        outcome: 'CONFIRMED',
        clientRequestId: entry.clientRequestId,
        data: entry.result,
      };
    }
    if (entry.phase === 'UNKNOWN_PENDING_VERIFY') {
      return {
        outcome: 'UNKNOWN_PENDING_VERIFY',
        clientRequestId: entry.clientRequestId,
        reason: 'LOCKED_AWAITING_RECEIPT_VERIFICATION',
      };
    }
    entry.phase = 'IN_FLIGHT';
    try {
      const result = await storeFetchJson<TResult>(url, {
        ...options,
        method: 'POST',
        body: payload,
        clientRequestId: entry.clientRequestId,
      });
      entry.phase = 'CONFIRMED';
      entry.result = result;
      return {
        outcome: 'CONFIRMED',
        clientRequestId: entry.clientRequestId,
        data: result,
      };
    } catch (err) {
      if (isAmbiguousTransportFailure(err)) {
        entry.phase = 'UNKNOWN_PENDING_VERIFY';
        return {
          outcome: 'UNKNOWN_PENDING_VERIFY',
          clientRequestId: entry.clientRequestId,
          reason: err instanceof Error ? err.message : 'NETWORK_TIMEOUT_OR_DROP',
        };
      }
      const apiErr =
        err instanceof StoreApiError
          ? err
          : new StoreApiError({
              status: 400,
              code: 'CLIENT_REQUEST_REJECTED',
              message: err instanceof Error ? err.message : 'Request rejected',
            });
      entry.phase = 'REJECTED';
      entry.error = apiErr;
      return {
        outcome: 'REJECTED',
        clientRequestId: entry.clientRequestId,
        error: apiErr,
      };
    }
  }

  async verifyOrReplayAfterNotFound(
    intentKey: string,
    verifyUrlBuilder: (clientRequestId: string) => string,
    submitUrl: string,
    options: Omit<StoreRequestOptions, 'method' | 'body' | 'clientRequestId'> = {},
  ): Promise<IdempotentMutationOutcome<TResult>> {
    const entry = this.cache.get(intentKey);
    if (!entry) {
      throw new Error(`No pending mutation tracked for intent "${intentKey}"`);
    }
    try {
      const verified = await storeFetchJson<TResult>(
        verifyUrlBuilder(entry.clientRequestId),
        { ...options, method: 'GET' },
      );
      entry.phase = 'CONFIRMED';
      entry.result = verified;
      return {
        outcome: 'CONFIRMED',
        clientRequestId: entry.clientRequestId,
        data: verified,
      };
    } catch (err) {
      if (err instanceof StoreApiError && err.status === 404) {
        entry.phase = 'IDLE';
        const originalPayload = JSON.parse(entry.serializedPayload) as Record<
          string,
          unknown
        >;
        return this.submit(intentKey, submitUrl, originalPayload, options);
      }
      entry.phase = 'UNKNOWN_PENDING_VERIFY';
      return {
        outcome: 'UNKNOWN_PENDING_VERIFY',
        clientRequestId: entry.clientRequestId,
        reason: 'RECEIPT_VERIFICATION_STILL_UNREACHABLE',
      };
    }
  }

  resetIntent(intentKey: string): void {
    this.cache.delete(intentKey);
  }
}
