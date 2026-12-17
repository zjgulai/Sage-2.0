import { create } from 'zustand';
import {
  generateUuidV4,
  IdempotentMutationGuard,
} from '../lib/api-client.ts';
import {
  DEVICE_CANDIDATE_ACCOUNTS,
  type ConsoleApiKeyItemDto,
} from '../lib/runtime-console-data.ts';
import {
  createDeterministicMatterBinding,
  evaluateDeviceAccountSelection,
  normalizeDeviceUserCode,
  validateDeviceKeyConfig,
  validateMatterBindRef,
  type MatterBindingRecord,
} from '../lib/runtime-console-engine.ts';
import {
  createInitialRuntimeConsoleData,
  type ActiveQuoteDraftDto,
  type RuntimeConsoleStoreState,
  type UsageGroupTabKey,
  type WizardStepNumber,
} from './runtimeConsoleStoreTypes.ts';
import { registerAccountScopedReset } from './useSessionAccountStore.ts';

export type {
  ActiveQuoteDraftDto,
  RuntimeConsoleStoreState,
  UsageGroupTabKey,
  WizardStepNumber,
};

let quoteConfirmGuard = new IdempotentMutationGuard<{
  readonly quote?: { readonly decision?: string; readonly run_id?: string };
}>();

let matterBindGuard = new IdempotentMutationGuard<{
  readonly matter_binding?: MatterBindingRecord | null;
}>();

let runStartGuard = new IdempotentMutationGuard<{
  readonly run?: { readonly run_id?: string; readonly state?: string };
}>();

export const useRuntimeConsoleStore = create<RuntimeConsoleStoreState>(
  (set, get) => ({
    ...createInitialRuntimeConsoleData(),

    setWizardStep(step) {
      set({ wizardStep: step });
    },

    setSelectedWorkflowSlug(slug) {
      set({ selectedWorkflowSlug: slug });
    },

    setActiveRunNumber(runNumber) {
      set({ activeRunNumber: runNumber });
    },

    setActiveQuote(quote) {
      set({
        activeQuote: quote,
        quoteConfirmPhase: 'IDLE',
        pendingQuoteRequestId: null,
        quoteConfirmError: null,
      });
    },

    async confirmQuoteIdempotent(quoteCode, options = {}) {
      const intentKey = `quote-confirm:${quoteCode}`;
      set({ quoteConfirmError: null });
      const res = await quoteConfirmGuard.submit(
        intentKey,
        `/api/store/quotes/${encodeURIComponent(quoteCode)}/confirm`,
        { quote_code: quoteCode },
        options,
      );

      if (res.outcome === 'CONFIRMED') {
        set({
          quoteConfirmPhase: 'CONFIRMED',
          pendingQuoteRequestId: res.clientRequestId,
          wizardStep: 3,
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

    async verifyPendingQuoteConfirm(quoteCode, options = {}) {
      const intentKey = `quote-confirm:${quoteCode}`;
      const res = await quoteConfirmGuard.verifyOrReplayAfterNotFound(
        intentKey,
        () => `/api/store/quotes/${encodeURIComponent(quoteCode)}`,
        `/api/store/quotes/${encodeURIComponent(quoteCode)}/confirm`,
        options,
      );

      if (res.outcome === 'CONFIRMED') {
        set({
          quoteConfirmPhase: 'CONFIRMED',
          pendingQuoteRequestId: res.clientRequestId,
          wizardStep: 3,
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
      const res = await runStartGuard.submit(
        intentKey,
        '/api/store/runs',
        { quote_id: quoteCode },
        options,
      );
      if (res.outcome === 'CONFIRMED') {
        set({
          runStartPhase: 'CONFIRMED',
          pendingRunStartRequestId: res.clientRequestId,
          wizardStep: 3,
        });
      } else if (res.outcome === 'UNKNOWN_PENDING_VERIFY') {
        set({
          runStartPhase: 'UNKNOWN_PENDING_VERIFY',
          pendingRunStartRequestId: res.clientRequestId,
        });
      } else {
        set({
          runStartPhase: 'REJECTED',
          pendingRunStartRequestId: res.clientRequestId,
        });
      }
      return { outcome: res.outcome, clientRequestId: res.clientRequestId };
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

    markRunAcceptedLocal(runNumber) {
      const nowIso = new Date().toISOString();
      set((state) => ({
        runs: state.runs.map((r) =>
          r.runNumber === runNumber
            ? { ...r, canAccept: false, canAppeal: false, acceptedAt: nowIso }
            : r,
        ),
      }));
    },

    markRunAppealOpenLocal(runNumber) {
      set((state) => ({
        runs: state.runs.map((r) =>
          r.runNumber === runNumber
            ? { ...r, canAccept: false, canAppeal: false, appealState: 'open' }
            : r,
        ),
      }));
    },

    incrementAppealMaterialCountLocal(runNumber) {
      set((state) => ({
        runs: state.runs.map((r) =>
          r.runNumber === runNumber && r.appealMaterialsSubmitted < 10
            ? { ...r, appealMaterialsSubmitted: r.appealMaterialsSubmitted + 1 }
            : r,
        ),
      }));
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
      const { startedByUserId = 'usr-seller-creator-01', ...reqOpts } = options;

      const res = await matterBindGuard.submit(
        intentKey,
        `/api/store/v1/runs/${encodeURIComponent(runNumber)}/bind-matter`,
        { matter_ref: normalized },
        reqOpts,
      );

      if (res.outcome === 'CONFIRMED') {
        const binding =
          res.data?.matter_binding ??
          createDeterministicMatterBinding(
            runNumber,
            normalized,
            startedByUserId,
          );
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
        options,
      );
      if (res.outcome === 'CONFIRMED') {
        const binding =
          res.data?.matter_binding ??
          createDeterministicMatterBinding(
            runNumber,
            normalizedMatterRef,
            'usr-seller-creator-01',
          );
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

    setDeviceUserCode(raw) {
      set({ deviceUserCode: raw, deviceCodeError: null });
    },

    submitVerifyDeviceCode(rawOverride) {
      const raw = rawOverride ?? get().deviceUserCode;
      const normalized = normalizeDeviceUserCode(raw);
      if (!normalized.valid) {
        set({ deviceCodeError: 'INVALID_DEVICE_USER_CODE' });
        return false;
      }
      if (normalized.formatted === 'EXPD-0000') {
        set({
          deviceUserCode: normalized.formatted,
          deviceStep: 'expired',
          deviceCodeError: 'DEVICE_CODE_EXPIRED',
        });
        return false;
      }
      set({
        deviceUserCode: normalized.formatted,
        deviceStep: 'select_account',
        deviceCodeError: null,
        deviceAccountBlockCode: null,
      });
      return true;
    },

    selectDeviceAccount(accountId) {
      const candidate =
        DEVICE_CANDIDATE_ACCOUNTS.find((a) => a.id === accountId) ??
        DEVICE_CANDIDATE_ACCOUNTS[0]!;
      const evalRes = evaluateDeviceAccountSelection(candidate);
      set({
        selectedDeviceAccountId: candidate.id,
        deviceStep: evalRes.nextStep,
        deviceAccountBlockCode: evalRes.errorCode,
        deviceGuardrail: evalRes.guardrail,
      });
      return {
        allowed: evalRes.allowed,
        nextStep: evalRes.nextStep,
        errorCode: evalRes.errorCode,
      };
    },

    updateDeviceKeyDraft(patch) {
      set((state) => ({
        deviceKeyDraft: { ...state.deviceKeyDraft, ...patch },
        deviceKeyValidationError: null,
      }));
    },

    submitConfirmDeviceAuth() {
      const state = get();
      const account =
        DEVICE_CANDIDATE_ACCOUNTS.find(
          (a) => a.id === state.selectedDeviceAccountId,
        ) ?? DEVICE_CANDIDATE_ACCOUNTS[0]!;
      const accountEval = evaluateDeviceAccountSelection(account);
      if (!accountEval.allowed) {
        set({
          deviceStep: 'blocked_non_owner',
          deviceAccountBlockCode: accountEval.errorCode,
        });
        return { ok: false, errorCode: accountEval.errorCode };
      }

      const keyCheck = validateDeviceKeyConfig({
        ...state.deviceKeyDraft,
        existingActiveKeyCount: account.activeKeysCount,
      });
      if (!keyCheck.valid) {
        set({ deviceKeyValidationError: keyCheck.code });
        return { ok: false, errorCode: keyCheck.code };
      }

      set({
        deviceStep: 'approved',
        deviceKeyValidationError: null,
        deviceGuardrail: keyCheck.guardrail,
      });
      return { ok: true, errorCode: null };
    },

    submitDenyDeviceAuth() {
      set({ deviceStep: 'denied' });
    },

    markDeviceCodeExpired() {
      set({ deviceStep: 'expired', deviceCodeError: 'DEVICE_CODE_EXPIRED' });
    },

    resetDeviceFlow() {
      set({
        deviceStep: 'verify_code',
        deviceUserCode: 'HKQT-7342',
        deviceCodeError: null,
        deviceAccountBlockCode: null,
        deviceKeyValidationError: null,
      });
    },

    setUsageGroupTab(tab) {
      set({ usageGroupTab: tab });
    },

    openCreateKeyDrawer() {
      set({
        isCreateKeyDrawerOpen: true,
        ephemeralPlaintextKey: null,
        createKeyError: null,
      });
    },

    closeCreateKeyDrawer() {
      set({
        isCreateKeyDrawerOpen: false,
        ephemeralPlaintextKey: null,
        createKeyError: null,
      });
    },

    createConsoleApiKey(input) {
      const check = validateDeviceKeyConfig(input);
      if (!check.valid) {
        set({ createKeyError: check.code, ephemeralPlaintextKey: null });
        return { ok: false, errorCode: check.code, oneTimeSecret: null };
      }

      const shortSuffix = generateUuidV4().replace(/-/g, '').slice(0, 16);
      const tail4 = shortSuffix.slice(-4);
      const oneTimeSecret = `sk-sage-${shortSuffix}`;

      const newKeyItem: ConsoleApiKeyItemDto = {
        id: `key-${tail4}`,
        name: input.keyName.trim(),
        maskedPrefix: `sk-sage-••••${tail4}`,
        status: 'active',
        perRunCap: input.perRunCap,
        monthlyBudget: input.monthlyBudget,
        monthUsed: 0,
        ttlDays: input.ttlDays,
        workflows: [...input.selectedWorkflows],
        lastUsedAt: '—',
        createdAt: new Date().toISOString().slice(0, 10),
      };

      set((state) => ({
        apiKeys: [
          newKeyItem,
          ...state.apiKeys.map((k) =>
            input.replaceKeyId && k.id === input.replaceKeyId
              ? { ...k, status: 'rotating_24h_grace' as const }
              : k,
          ),
        ],
        ephemeralPlaintextKey: oneTimeSecret,
        createKeyError: null,
      }));

      return { ok: true, errorCode: null, oneTimeSecret };
    },

    rotateConsoleApiKey(keyId) {
      const shortSuffix = generateUuidV4().replace(/-/g, '').slice(0, 16);
      const tail4 = shortSuffix.slice(-4);
      set((state) => ({
        apiKeys: state.apiKeys.map((k) =>
          k.id === keyId
            ? {
                ...k,
                maskedPrefix: `sk-sage-••••${tail4}`,
                status: 'rotating_24h_grace',
              }
            : k,
        ),
      }));
    },

    revokeConsoleApiKey(keyId) {
      set((state) => ({
        apiKeys: state.apiKeys.map((k) =>
          k.id === keyId ? { ...k, status: 'revoked' } : k,
        ),
      }));
    },

    setActiveCallLogKeyId(keyId) {
      set({ activeCallLogKeyId: keyId });
    },

    resetAllRuntimeConsoleState() {
      quoteConfirmGuard = new IdempotentMutationGuard();
      matterBindGuard = new IdempotentMutationGuard();
      runStartGuard = new IdempotentMutationGuard();
      set(createInitialRuntimeConsoleData());
    },
  }),
);

export function resetRuntimeConsoleStoreForTest(makeId?: () => string): void {
  const idFn = makeId ?? generateUuidV4;
  useRuntimeConsoleStore.getState().resetAllRuntimeConsoleState();
  quoteConfirmGuard = new IdempotentMutationGuard(idFn);
  matterBindGuard = new IdempotentMutationGuard(idFn);
  runStartGuard = new IdempotentMutationGuard(idFn);
}

registerAccountScopedReset(() => {
  useRuntimeConsoleStore.getState().resetAllRuntimeConsoleState();
});
