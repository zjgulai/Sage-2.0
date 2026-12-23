import {
  type SessionSnapshotPayload,
  useSessionAccountStore,
} from '../stores/useSessionAccountStore.ts';

export type MutationPhase =
  | 'IDLE'
  | 'IN_FLIGHT'
  | 'UNKNOWN_PENDING_VERIFY'
  | 'CONFIRMED'
  | 'REJECTED';

export interface ApiErrorDetail {
  readonly status: number;
  readonly code: string;
  readonly message: string;
  readonly raw?: unknown;
}

export class StoreApiError extends Error {
  readonly status: number;
  readonly code: string;
  readonly raw?: unknown;

  constructor(detail: ApiErrorDetail) {
    super(detail.message);
    this.name = 'StoreApiError';
    this.status = detail.status;
    this.code = detail.code;
    this.raw = detail.raw;
  }
}

export function generateUuidV4(): string {
  if (typeof globalThis.crypto !== 'undefined' && 'randomUUID' in globalThis.crypto) {
    return globalThis.crypto.randomUUID();
  }
  const bytes = new Uint8Array(16);
  for (let i = 0; i < 16; i += 1) {
    bytes[i] = Math.floor(Math.random() * 256);
  }
  bytes[6] = ((bytes[6] ?? 0) & 0x0f) | 0x40;
  bytes[8] = ((bytes[8] ?? 0) & 0x3f) | 0x80;
  const hex = Array.from(bytes, (b) => b.toString(16).padStart(2, '0')).join('');
  return `${hex.slice(0, 8)}-${hex.slice(8, 12)}-${hex.slice(12, 16)}-${hex.slice(16, 20)}-${hex.slice(20)}`;
}

export function readCookieToken(cookieName = 'csrftoken'): string | null {
  if (typeof document === 'undefined' || !document.cookie) {
    return null;
  }
  const prefix = `${encodeURIComponent(cookieName)}=`;
  const parts = document.cookie.split(';');
  for (const rawPart of parts) {
    const part = rawPart.trim();
    if (part.startsWith(prefix)) {
      return decodeURIComponent(part.slice(prefix.length));
    }
  }
  return null;
}

export async function refreshAuthSession(
  fetchImpl: typeof fetch = fetch,
): Promise<SessionSnapshotPayload | null> {
  try {
    const response = await fetchImpl('/api/auth/session', {
      method: 'GET',
      credentials: 'same-origin',
      cache: 'no-store',
      headers: {
        Accept: 'application/json',
      },
    });
    if (!response.ok) {
      return null;
    }
    const payload = (await response.json()) as SessionSnapshotPayload;
    useSessionAccountStore.getState().applySessionPayload(payload);
    return payload;
  } catch {
    return null;
  }
}

function resolveCsrfToken(): string | null {
  const fromCookie = readCookieToken('csrftoken');
  if (fromCookie) {
    return fromCookie;
  }
  return useSessionAccountStore.getState().csrfToken;
}

function extractErrorCode(parsedBody: unknown, status: number): { code: string; message: string } {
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

export interface StoreRequestOptions {
  readonly method?: 'GET' | 'POST' | 'PUT' | 'PATCH' | 'DELETE';
  readonly body?: unknown;
  readonly headers?: Readonly<Record<string, string>>;
  readonly includeAccountHeader?: boolean;
  readonly timeoutMs?: number;
  readonly clientRequestId?: string;
  readonly fetchImpl?: typeof fetch;
}

export async function storeFetchJson<T>(
  url: string,
  options: StoreRequestOptions = {},
): Promise<T> {
  const method = options.method ?? 'GET';
  const isMutating = method !== 'GET';
  const fetchFn = options.fetchImpl ?? fetch;
  const timeoutMs = options.timeoutMs ?? 10_000;

  const headers: Record<string, string> = {
    Accept: 'application/json',
    ...(options.headers ?? {}),
  };

  if (options.body !== undefined) {
    headers['Content-Type'] = 'application/json';
  }

  if (isMutating) {
    let csrf = resolveCsrfToken();
    if (!csrf) {
      const refreshed = await refreshAuthSession(fetchFn);
      csrf = refreshed?.csrf_token ?? resolveCsrfToken();
    }
    if (csrf) {
      headers['X-CSRFToken'] = csrf;
    }
  }

  if (options.includeAccountHeader !== false) {
    const activeAccountId = useSessionAccountStore.getState().activeAccountId;
    if (activeAccountId) {
      headers['X-Billing-Account'] = activeAccountId;
    }
  }

  if (options.clientRequestId) {
    headers['Idempotency-Key'] = options.clientRequestId;
    headers['X-Client-Request-Id'] = options.clientRequestId;
  }

  const response = await fetchFn(url, {
    method,
    credentials: 'same-origin',
    cache: 'no-store',
    headers,
    ...(options.body !== undefined ? { body: JSON.stringify(options.body) } : {}),
    signal: AbortSignal.timeout(timeoutMs),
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
    if (response.status === 409 && code === 'ACCOUNT_CHANGED') {
      useSessionAccountStore.getState().markAccountChangedAndReset();
      void refreshAuthSession(fetchFn);
    }
    throw new StoreApiError({
      status: response.status,
      code,
      message,
      raw: parsed,
    });
  }

  return parsed as T;
}

export interface IdempotentCacheEntry<TResult> {
  readonly intentKey: string;
  readonly clientRequestId: string;
  readonly serializedPayload: string;
  phase: MutationPhase;
  result?: TResult;
  error?: StoreApiError;
}

export type IdempotentMutationOutcome<TResult> =
  | {
      readonly outcome: 'CONFIRMED';
      readonly clientRequestId: string;
      readonly data: TResult;
    }
  | {
      readonly outcome: 'UNKNOWN_PENDING_VERIFY';
      readonly clientRequestId: string;
      readonly reason: string;
    }
  | {
      readonly outcome: 'REJECTED';
      readonly clientRequestId: string;
      readonly error: StoreApiError;
    };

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
 * Stateful idempotency guard that freezes client_request_id across weak-network
 * timeouts (UNKNOWN_PENDING_VERIFY) so users never submit duplicate write tickets.
 */
export class IdempotentMutationGuard<TResult = unknown> {
  private readonly cache = new Map<string, IdempotentCacheEntry<TResult>>();
  private readonly makeId: () => string;

  constructor(makeId: () => string = generateUuidV4) {
    this.makeId = makeId;
  }

  getEntry(intentKey: string): IdempotentCacheEntry<TResult> | undefined {
    return this.cache.get(intentKey);
  }

  prepareIntent(intentKey: string, payload: Record<string, unknown>): IdempotentCacheEntry<TResult> {
    const existing = this.cache.get(intentKey);
    const serialized = JSON.stringify(payload);

    if (existing) {
      if (existing.phase === 'UNKNOWN_PENDING_VERIFY' || existing.phase === 'IN_FLIGHT') {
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
      const bodyWithId = {
        ...payload,
        client_request_id: entry.clientRequestId,
      };
      const result = await storeFetchJson<TResult>(url, {
        ...options,
        method: 'POST',
        body: bodyWithId,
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

  /**
   * Replays a previously attempted mutation with the exact same clientRequestId
   * and payload (e.g. server-side idempotency via client_request_id), without
   * issuing an unsupported GET probe.
   */
  async replayPending(
    intentKey: string,
    url: string,
    options: Omit<StoreRequestOptions, 'method' | 'body' | 'clientRequestId'> = {},
  ): Promise<IdempotentMutationOutcome<TResult>> {
    const entry = this.cache.get(intentKey);
    if (!entry) {
      throw new Error(`No pending mutation tracked for intent "${intentKey}"`);
    }
    if (entry.phase === 'CONFIRMED' && entry.result !== undefined) {
      return {
        outcome: 'CONFIRMED',
        clientRequestId: entry.clientRequestId,
        data: entry.result,
      };
    }
    if (entry.phase === 'REJECTED' && entry.error) {
      return {
        outcome: 'REJECTED',
        clientRequestId: entry.clientRequestId,
        error: entry.error,
      };
    }
    const originalPayload = JSON.parse(entry.serializedPayload) as Record<
      string,
      unknown
    >;
    entry.phase = 'IN_FLIGHT';
    try {
      const result = await storeFetchJson<TResult>(url, {
        ...options,
        method: 'POST',
        body: { ...originalPayload, client_request_id: entry.clientRequestId },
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
        {
          ...options,
          method: 'GET',
        },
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
        // Server confirmed it never persisted the original attempt; replay with SAME clientRequestId.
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
