import {
  IdempotentMutationGuard,
  storeFetchJson,
} from '../lib/api-client.ts';
import {
  asNumber,
  asRecord,
  asString,
} from '../lib/store-api-mappers.ts';
import {
  buildQuoteRequestPayload,
  mapDraftsResponse,
  mapQuoteDict,
  mapQuoteEnvelope,
  mapRunEnvelope,
  mapRunsListResponse,
  mapStopAuditEnvelope,
} from '../lib/store-run-mappers.ts';
import {
  describeStoreError,
  formatStoreError,
  HeaderOnlyMutationGuard,
  storeFetchMultipart,
} from '../lib/store-http.ts';
import {
  createDeterministicMatterBinding,
  validateMatterBindRef,
  type UploadPurpose,
} from '../lib/runtime-console-engine.ts';
import type { RuntimeConsoleStoreState } from './runtimeConsoleStoreTypes.ts';
import {
  failResult,
  mapMatterBindingRecord,
  normalizeUnitPosition,
  requestOptions,
  upsertRun,
  type RuntimeConsoleGet,
  type RuntimeConsoleSet,
} from './runtimeConsoleActionHelpers.ts';

let quoteConfirmGuard = new HeaderOnlyMutationGuard<{
  readonly quote?: { readonly decision?: string; readonly run_id?: string };
}>();
let runStartGuard = new HeaderOnlyMutationGuard<{
  readonly run?: Record<string, unknown>;
}>();
let matterBindGuard = new IdempotentMutationGuard<{
  readonly matter_binding?: Record<string, unknown> | null;
}>();

export function resetRunGuardsForTest(makeId?: () => string): void {
  quoteConfirmGuard = new HeaderOnlyMutationGuard(makeId);
  runStartGuard = new HeaderOnlyMutationGuard(makeId);
  matterBindGuard = new IdempotentMutationGuard(makeId);
}

export function createRunActions(
  set: RuntimeConsoleSet,
  get: RuntimeConsoleGet,
): Pick<
  RuntimeConsoleStoreState,
  | 'loadRuns'
  | 'loadRunDetail'
  | 'loadRunDrafts'
  | 'uploadInputFile'
  | 'estimateSentiment'
  | 'requestQuote'
  | 'confirmQuoteIdempotent'
  | 'verifyPendingQuoteConfirm'
  | 'startRemoteRunIdempotent'
  | 'rejectQuote'
  | 'applyRunStopAudit'
  | 'runStop'
  | 'acceptRun'
  | 'addAppealMaterials'
  | 'retryRun'
  | 'submitAppeal'
  | 'setMatterBindInput'
  | 'bindRunToMatterIdempotent'
  | 'verifyPendingMatterBind'
> {
  return {
    async loadRuns(view = 'all', options) {
      set({ runsLoading: true, runsError: null });
      try {
        const raw = await storeFetchJson<unknown>(
          `/api/store/runs?view=${encodeURIComponent(view)}&offset=0`,
          { method: 'GET', ...requestOptions({ timeoutMs: 5_000, ...options }) },
        );
        const mapped = mapRunsListResponse(raw);
        set({
          runs: mapped.items,
          runsCounts: mapped.counts,
          runsScope: mapped.scope,
          runsLoading: false,
          runsError: null,
        });
      } catch (err) {
        const info = describeStoreError(err);
        set({
          runs: [],
          runsCounts: null,
          runsScope: null,
          runsLoading: false,
          runsError: info.text,
        });
      }
    },

    async loadRunDetail(runNumber, options) {
      set({ runDetailError: null });
      if (!runNumber) {
        set({ runDetailError: 'RUN_NUMBER_REQUIRED' });
        return null;
      }
      try {
        const raw = await storeFetchJson<unknown>(
          `/api/store/runs/${encodeURIComponent(runNumber)}`,
          {
            method: 'GET',
            ...requestOptions({ timeoutMs: 5_000, ...options }),
          },
        );
        const body = asRecord(raw) ?? {};
        const mapped = mapRunEnvelope(body);
        if (!mapped) {
          set({ runDetailError: 'INVALID_RUN_DETAIL_RESPONSE' });
          return null;
        }
        set((state) => ({
          runs: upsertRun(state.runs, mapped),
          activeRunNumber: state.activeRunNumber || mapped.runNumber,
          runDetailError: null,
        }));
        return mapped;
      } catch (err) {
        const info = describeStoreError(err);
        set({ runDetailError: info.text });
        return null;
      }
    },

    async loadRunDrafts(runNumber, options) {
      if (!runNumber) return;
      try {
        const raw = await storeFetchJson<unknown>(
          `/api/store/runs/${encodeURIComponent(runNumber)}/drafts`,
          {
            method: 'GET',
            ...requestOptions({ timeoutMs: 5_000, ...options }),
          },
        );
        const drafts = mapDraftsResponse(raw);
        set((state) => ({
          runs: state.runs.map((r) =>
            r.runNumber === runNumber ? { ...r, drafts } : r,
          ),
        }));
      } catch (err) {
        const info = describeStoreError(err);
        set({ runDetailError: info.text });
      }
    },

    async uploadInputFile(file, purpose: UploadPurpose = 'input', options) {
      const form = new FormData();
      form.append('purpose', purpose);
      form.append('file', file);
      try {
        const raw = await storeFetchMultipart<unknown>(
          '/api/store/files',
          form,
          {
            ...requestOptions({ timeoutMs: 30_000, ...options }),
          },
        );
        const body = asRecord(raw) ?? {};
        const fileRec = asRecord(body.file);
        const fileId = asString(fileRec?.id);
        const filename = asString(fileRec?.filename) || file.name;
        const size = asNumber(fileRec?.size, file.size);
        if (!fileId) {
          return {
            ok: false,
            fileId: null,
            fileSummary: null,
            errorText: 'INVALID_UPLOAD_RESPONSE',
          };
        }
        const mb = (size / (1024 * 1024)).toFixed(2);
        return {
          ok: true,
          fileId,
          fileSummary: `${filename} (${mb} MB)`,
          errorText: null,
        };
      } catch (err) {
        return {
          ok: false,
          fileId: null,
          fileSummary: null,
          errorText: formatStoreError(err),
        };
      }
    },

    async estimateSentiment(productRef, reviewWindowDays, options) {
      try {
        const raw = await storeFetchJson<unknown>(
          '/api/store/sentiment/estimate',
          {
            method: 'POST',
            body: {
              product_ref: productRef.trim(),
              review_window_days: reviewWindowDays,
            },
            ...requestOptions({ timeoutMs: 5_000, ...options }),
          },
        );
        const body = asRecord(raw) ?? {};
        const estimate = asRecord(body.estimate) ?? {};
        const rawCount = estimate.estimated_reviews;
        const estimatedReviews =
          typeof rawCount === 'number' && Number.isFinite(rawCount)
            ? rawCount
            : null;
        const state = asString(estimate.state) || null;
        const suggest90Days = estimate.suggest_90_days === true;
        if (estimatedReviews === null) {
          return {
            ok: false,
            state: state ?? 'unavailable',
            estimatedReviews: null,
            suggest90Days,
            errorText: state === 'unavailable' ? 'ESTIMATE_UNAVAILABLE' : 'ESTIMATE_EMPTY',
          };
        }
        return {
          ok: true,
          state,
          estimatedReviews,
          suggest90Days,
          errorText: null,
        };
      } catch (err) {
        return {
          ok: false,
          state: null,
          estimatedReviews: null,
          suggest90Days: false,
          errorText: formatStoreError(err),
        };
      }
    },

    async requestQuote(input, options) {
      try {
        const raw = await storeFetchJson<unknown>('/api/store/quotes', {
          method: 'POST',
          body: buildQuoteRequestPayload(input),
          ...requestOptions({ timeoutMs: 6_000, ...options }),
        });
        const quote = mapQuoteEnvelope(raw, input.workflowSlug);
        if (!quote) {
          return {
            ok: false,
            quote: null,
            errorCode: 'INVALID_QUOTE_RESPONSE',
            errorText: 'INVALID_QUOTE_RESPONSE',
          };
        }
        set({
          activeQuote: quote,
          wizardStep: 2,
          quoteConfirmPhase: 'IDLE',
          pendingQuoteRequestId: null,
          quoteConfirmError: null,
        });
        return { ok: true, quote, errorCode: null, errorText: null };
      } catch (err) {
        const info = describeStoreError(err);
        return {
          ok: false,
          quote: null,
          errorCode: info.code,
          errorText: info.text,
        };
      }
    },

    async confirmQuoteIdempotent(quoteCode, options = {}) {
      const intentKey = `quote-confirm:${quoteCode}`;
      set({ quoteConfirmError: null });
      const res = await quoteConfirmGuard.submit(
        intentKey,
        `/api/store/quotes/${encodeURIComponent(quoteCode)}/confirm`,
        {},
        requestOptions(options),
      );
      if (res.outcome === 'CONFIRMED') {
        const mappedQuote = mapQuoteDict(res.data?.quote);
        set((state) => ({
          quoteConfirmPhase: 'CONFIRMED',
          pendingQuoteRequestId: res.clientRequestId,
          quoteConfirmError: null,
          ...(mappedQuote ? { activeQuote: mappedQuote } : {}),
        }));
      } else if (res.outcome === 'UNKNOWN_PENDING_VERIFY') {
        set({
          quoteConfirmPhase: 'UNKNOWN_PENDING_VERIFY',
          pendingQuoteRequestId: res.clientRequestId,
        });
      } else {
        set({
          quoteConfirmPhase: 'REJECTED',
          pendingQuoteRequestId: res.clientRequestId,
          quoteConfirmError: res.error.code,
        });
      }
      return { outcome: res.outcome, clientRequestId: res.clientRequestId };
    },

    async verifyPendingQuoteConfirm(quoteCode, options = {}) {
      const intentKey = `quote-confirm:${quoteCode}`;
      const res = await quoteConfirmGuard.verifyOrReplayAfterNotFound(
        intentKey,
        () => `/api/store/quotes/${encodeURIComponent(quoteCode)}`,
        `/api/store/quotes/${encodeURIComponent(quoteCode)}/confirm`,
        requestOptions(options),
      );
      if (res.outcome === 'CONFIRMED') {
        set({
          quoteConfirmPhase: 'CONFIRMED',
          pendingQuoteRequestId: res.clientRequestId,
          quoteConfirmError: null,
        });
      } else if (res.outcome === 'UNKNOWN_PENDING_VERIFY') {
        set({
          quoteConfirmPhase: 'UNKNOWN_PENDING_VERIFY',
          pendingQuoteRequestId: res.clientRequestId,
        });
      } else {
        set({
          quoteConfirmPhase: 'REJECTED',
          pendingQuoteRequestId: res.clientRequestId,
          quoteConfirmError: res.error.code,
        });
      }
      return { outcome: res.outcome, clientRequestId: res.clientRequestId };
    },

    async startRemoteRunIdempotent(quoteCode, options = {}) {
      const intentKey = `run-start:${quoteCode}`;
      set({ runActionError: null });
      const res = await runStartGuard.submit(
        intentKey,
        '/api/store/runs',
        { quote_id: quoteCode },
        requestOptions(options),
      );
      if (res.outcome === 'CONFIRMED') {
        const run = mapRunEnvelope(res.data);
        if (!run) {
          set({
            runStartPhase: 'REJECTED',
            pendingRunStartRequestId: res.clientRequestId,
            runActionError: 'INVALID_RUN_START_RESPONSE',
          });
          return { outcome: 'REJECTED', clientRequestId: res.clientRequestId };
        }
        set((state) => ({
          runStartPhase: 'CONFIRMED',
          pendingRunStartRequestId: res.clientRequestId,
          activeRunNumber: run.runNumber,
          runs: upsertRun(state.runs, run),
          wizardStep: 3,
          runActionError: null,
        }));
      } else if (res.outcome === 'UNKNOWN_PENDING_VERIFY') {
        set({
          runStartPhase: 'UNKNOWN_PENDING_VERIFY',
          pendingRunStartRequestId: res.clientRequestId,
        });
      } else {
        set({
          runStartPhase: 'REJECTED',
          pendingRunStartRequestId: res.clientRequestId,
          runActionError: res.error.code,
        });
      }
      return { outcome: res.outcome, clientRequestId: res.clientRequestId };
    },

    async rejectQuote(quoteCode, options) {
      try {
        await storeFetchJson<unknown>(
          `/api/store/quotes/${encodeURIComponent(quoteCode)}/reject`,
          {
            method: 'POST',
            body: {},
            ...requestOptions({ timeoutMs: 5_000, ...options }),
          },
        );
        return { ok: true, errorCode: null, errorText: null };
      } catch (err) {
        const info = describeStoreError(err);
        return failResult(info.code, info.text);
      }
    },

    applyRunStopAudit(runNumber, audit) {
      set((state) => ({
        runs: state.runs.map((r) =>
          r.runNumber === runNumber
            ? {
                ...r,
                state:
                  audit.execution_stop_state === 'stopped'
                    ? 'cancelled'
                    : r.state,
                canCancel: false,
                stopAudit: audit,
              }
            : r,
        ),
      }));
    },

    async runStop(runNumber, options) {
      set({ runActionError: null });
      try {
        const raw = await storeFetchJson<unknown>(
          `/api/store/v1/runs/${encodeURIComponent(runNumber)}/stop`,
          {
            method: 'POST',
            body: {},
            ...requestOptions({ timeoutMs: 6_000, ...options }),
          },
        );
        const parsed = mapStopAuditEnvelope(raw);
        if (!parsed.audit) {
          set({ runActionError: 'STOP_AUDIT_MISSING' });
          return failResult('STOP_AUDIT_MISSING', 'STOP_AUDIT_MISSING');
        }
        get().applyRunStopAudit(runNumber, parsed.audit);
        if (
          parsed.runState === 'delivered' ||
          parsed.runState === 'failed' ||
          parsed.runState === 'cancelled'
        ) {
          set((state) => ({
            runs: state.runs.map((r) =>
              r.runNumber === runNumber
                ? { ...r, state: parsed.runState as typeof r.state, canCancel: false }
                : r,
            ),
          }));
        }
        return { ok: true, errorCode: null, errorText: null };
      } catch (err) {
        const info = describeStoreError(err);
        set({ runActionError: info.text });
        return failResult(info.code, info.text);
      }
    },

    async acceptRun(runNumber, options) {
      set({ runActionError: null });
      try {
        const raw = await storeFetchJson<unknown>(
          `/api/store/runs/${encodeURIComponent(runNumber)}/accept`,
          {
            method: 'POST',
            body: {},
            ...requestOptions({ timeoutMs: 5_000, ...options }),
          },
        );
        const updated = mapRunEnvelope(raw);
        if (!updated) {
          set({ runActionError: 'INVALID_RUN_RESPONSE' });
          return failResult('INVALID_RUN_RESPONSE', 'INVALID_RUN_RESPONSE');
        }
        set((state) => ({ runs: upsertRun(state.runs, updated) }));
        return { ok: true, errorCode: null, errorText: null };
      } catch (err) {
        const info = describeStoreError(err);
        set({ runActionError: info.text });
        return failResult(info.code, info.text);
      }
    },

    async addAppealMaterials(runNumber, input, options) {
      set({ runActionError: null });
      try {
        const body: Record<string, unknown> = {};
        if (input.note?.trim()) body.note = input.note.trim();
        if (input.fileIds && input.fileIds.length > 0) {
          body.file_ids = [...input.fileIds];
        }
        const raw = await storeFetchJson<unknown>(
          `/api/store/runs/${encodeURIComponent(runNumber)}/materials`,
          {
            method: 'POST',
            body,
            ...requestOptions({ timeoutMs: 5_000, ...options }),
          },
        );
        const updated = mapRunEnvelope(raw);
        if (!updated) {
          set({ runActionError: 'INVALID_RUN_RESPONSE' });
          return failResult('INVALID_RUN_RESPONSE', 'INVALID_RUN_RESPONSE');
        }
        set((state) => ({ runs: upsertRun(state.runs, updated) }));
        return { ok: true, errorCode: null, errorText: null };
      } catch (err) {
        const info = describeStoreError(err);
        set({ runActionError: info.text });
        return failResult(info.code, info.text);
      }
    },

    async retryRun(runNumber, lang = 'zh', options) {
      set({ runActionError: null });
      try {
        const raw = await storeFetchJson<unknown>(
          `/api/store/runs/${encodeURIComponent(runNumber)}/retry`,
          {
            method: 'POST',
            body: { lang },
            ...requestOptions({ timeoutMs: 6_000, ...options }),
          },
        );
        const quote = mapQuoteEnvelope(raw);
        if (!quote) {
          set({ runActionError: 'INVALID_QUOTE_RESPONSE' });
          return {
            ok: false,
            quote: null,
            errorCode: 'INVALID_QUOTE_RESPONSE',
            errorText: 'INVALID_QUOTE_RESPONSE',
          };
        }
        set({
          activeQuote: quote,
          wizardStep: 2,
          quoteConfirmPhase: 'IDLE',
          pendingQuoteRequestId: null,
          quoteConfirmError: null,
        });
        return { ok: true, quote, errorCode: null, errorText: null };
      } catch (err) {
        const info = describeStoreError(err);
        set({ runActionError: info.text });
        return {
          ok: false,
          quote: null,
          errorCode: info.code,
          errorText: info.text,
        };
      }
    },

    async submitAppeal(runNumber, input, options) {
      set({ runActionError: null });
      const reason = input.reason.trim();
      if (!reason) {
        return failResult('REASON_REQUIRED', 'REASON_REQUIRED');
      }
      try {
        const body: Record<string, unknown> = { reason };
        const rawUnits =
          input.units && input.units.length > 0
            ? input.units
            : input.unitId
              ? [input.unitId]
              : [];
        const unitPositions = rawUnits
          .map((unit) => normalizeUnitPosition(unit) ?? unit.trim())
          .filter((unit) => unit.length > 0);
        if (unitPositions.length > 0) body.units = unitPositions;
        body.file_ids = input.fileIds ? [...input.fileIds] : [];
        const raw = await storeFetchJson<unknown>(
          `/api/store/runs/${encodeURIComponent(runNumber)}/appeal`,
          {
            method: 'POST',
            body,
            ...requestOptions({ timeoutMs: 6_000, ...options }),
          },
        );
        const updated = mapRunEnvelope(raw);
        if (!updated) {
          set({ runActionError: 'INVALID_RUN_RESPONSE' });
          return failResult('INVALID_RUN_RESPONSE', 'INVALID_RUN_RESPONSE');
        }
        set((state) => ({
          runs: upsertRun(state.runs, updated),
          runActionError: null,
        }));
        return { ok: true, errorCode: null, errorText: null };
      } catch (err) {
        const info = describeStoreError(err);
        set({ runActionError: info.text });
        return failResult(info.code, info.text);
      }
    },

    setMatterBindInput(raw) {
      if (get().matterBindPhase === 'UNKNOWN_PENDING_VERIFY') {
        return;
      }
      set({ matterBindInput: raw, matterBindErrorCode: null });
    },

    async bindRunToMatterIdempotent(runNumber, rawMatterRef, options = {}) {
      if (get().matterBindPhase === 'UNKNOWN_PENDING_VERIFY') {
        return {
          ok: false,
          phase: 'UNKNOWN_PENDING_VERIFY',
          normalizedMatterRef: null,
          errorCode: 'LOCKED_AWAITING_RECEIPT_VERIFICATION',
          clientRequestId: get().pendingMatterRequestId,
        };
      }
      const check = validateMatterBindRef(rawMatterRef);
      if (!check.valid) {
        set({ matterBindPhase: 'REJECTED', matterBindErrorCode: check.code });
        return {
          ok: false,
          phase: 'REJECTED',
          normalizedMatterRef: null,
          errorCode: check.code,
          clientRequestId: null,
        };
      }
      const normalized = check.normalizedMatterRef;
      const intentKey = `bind-matter:${runNumber}:${normalized}`;
      const { startedByUserId = '', ...reqOpts } = options;
      const res = await matterBindGuard.submit(
        intentKey,
        `/api/store/v1/runs/${encodeURIComponent(runNumber)}/bind-matter`,
        { matter_ref: normalized },
        requestOptions(reqOpts),
      );
      if (res.outcome === 'CONFIRMED') {
        const binding =
          mapMatterBindingRecord(
            res.data?.matter_binding,
            runNumber,
            startedByUserId,
          ) ??
          createDeterministicMatterBinding(runNumber, normalized, startedByUserId);
        set((state) => ({
          matterBindInput: normalized,
          matterBindPhase: 'CONFIRMED',
          pendingMatterRequestId: res.clientRequestId,
          matterBindErrorCode: null,
          latestMatterBinding: binding,
          runs: state.runs.map((r) =>
            r.runNumber === runNumber
              ? {
                  ...r,
                  executionContext: 'matter_linked',
                  boundMatterRef: normalized,
                }
              : r,
          ),
        }));
        return {
          ok: true,
          phase: 'CONFIRMED',
          normalizedMatterRef: normalized,
          errorCode: null,
          clientRequestId: res.clientRequestId,
        };
      }
      if (res.outcome === 'UNKNOWN_PENDING_VERIFY') {
        set({
          matterBindInput: normalized,
          matterBindPhase: 'UNKNOWN_PENDING_VERIFY',
          pendingMatterRequestId: res.clientRequestId,
          matterBindErrorCode: null,
        });
        return {
          ok: false,
          phase: 'UNKNOWN_PENDING_VERIFY',
          normalizedMatterRef: normalized,
          errorCode: 'LOCKED_AWAITING_RECEIPT_VERIFICATION',
          clientRequestId: res.clientRequestId,
        };
      }
      set({
        matterBindPhase: 'REJECTED',
        pendingMatterRequestId: res.clientRequestId,
        matterBindErrorCode: res.error.code,
      });
      return {
        ok: false,
        phase: 'REJECTED',
        normalizedMatterRef: normalized,
        errorCode: res.error.code,
        clientRequestId: res.clientRequestId,
      };
    },

    async verifyPendingMatterBind(runNumber, normalizedMatterRef, options = {}) {
      const intentKey = `bind-matter:${runNumber}:${normalizedMatterRef}`;
      const res = await matterBindGuard.verifyOrReplayAfterNotFound(
        intentKey,
        () => `/api/store/v1/runs/${encodeURIComponent(runNumber)}/governance`,
        `/api/store/v1/runs/${encodeURIComponent(runNumber)}/bind-matter`,
        requestOptions(options),
      );
      if (res.outcome === 'CONFIRMED') {
        const binding =
          mapMatterBindingRecord(res.data?.matter_binding, runNumber, '') ??
          createDeterministicMatterBinding(runNumber, normalizedMatterRef, '');
        set((state) => ({
          matterBindPhase: 'CONFIRMED',
          pendingMatterRequestId: res.clientRequestId,
          latestMatterBinding: binding,
          runs: state.runs.map((r) =>
            r.runNumber === runNumber
              ? {
                  ...r,
                  executionContext: 'matter_linked',
                  boundMatterRef: normalizedMatterRef,
                }
              : r,
          ),
        }));
      } else if (res.outcome === 'UNKNOWN_PENDING_VERIFY') {
        set({
          matterBindPhase: 'UNKNOWN_PENDING_VERIFY',
          pendingMatterRequestId: res.clientRequestId,
        });
      } else {
        set({
          matterBindPhase: 'REJECTED',
          pendingMatterRequestId: res.clientRequestId,
          matterBindErrorCode: res.error.code,
        });
      }
      return { outcome: res.outcome, clientRequestId: res.clientRequestId };
    },

  };
}
