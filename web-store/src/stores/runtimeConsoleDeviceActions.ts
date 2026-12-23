import { storeFetchJson } from '../lib/api-client.ts';
import {
  mapDeviceAccountResponse,
  mapDeviceConfirmResponse,
  mapDeviceLookupResponse,
} from '../lib/store-api-mappers.ts';
import { describeStoreError } from '../lib/store-http.ts';
import {
  MANDATORY_DEVICE_SECURITY_GUARDRAIL,
  normalizeDeviceUserCode,
  validateDeviceKeyConfig,
} from '../lib/runtime-console-engine.ts';
import {
  INITIAL_DEVICE_KEY_DRAFT,
  type RuntimeConsoleStoreState,
} from './runtimeConsoleStoreTypes.ts';
import {
  failResult,
  requestOptions,
  type RuntimeConsoleGet,
  type RuntimeConsoleSet,
} from './runtimeConsoleActionHelpers.ts';

export function createDeviceActions(
  set: RuntimeConsoleSet,
  get: RuntimeConsoleGet,
): Pick<
  RuntimeConsoleStoreState,
  | 'setDeviceUserCode'
  | 'submitVerifyDeviceCode'
  | 'selectDeviceAccount'
  | 'reopenDeviceAccounts'
  | 'updateDeviceKeyDraft'
  | 'submitConfirmDeviceAuth'
  | 'submitDenyDeviceAuth'
  | 'markDeviceCodeExpired'
  | 'resetDeviceFlow'
> {
  return {
    setDeviceUserCode(raw) {
      set({
        deviceUserCode: raw,
        deviceCodeError: null,
        deviceErrorText: null,
        deviceErrorStatus: null,
      });
    },

    async submitVerifyDeviceCode(rawOverride, options) {
      const raw = rawOverride ?? get().deviceUserCode;
      const normalized = normalizeDeviceUserCode(raw);
      if (!normalized.valid) {
        set({
          deviceCodeError: 'INVALID_DEVICE_USER_CODE',
          deviceErrorText: 'INVALID_DEVICE_USER_CODE',
          deviceErrorStatus: null,
        });
        return failResult('INVALID_DEVICE_USER_CODE', null);
      }
      set({
        deviceUserCode: normalized.formatted,
        deviceLoading: true,
        deviceCodeError: null,
        deviceErrorText: null,
        deviceErrorStatus: null,
      });
      try {
        const rawResp = await storeFetchJson<unknown>(
          `/api/store/device?code=${encodeURIComponent(normalized.formatted)}`,
          {
            method: 'GET',
            ...requestOptions({ timeoutMs: 5_000, ...options }),
          },
        );
        const lookup = mapDeviceLookupResponse(rawResp);
        set({
          deviceUserCode: lookup.userCode || normalized.formatted,
          deviceClientName: lookup.clientName,
          deviceExpiresAt: lookup.expiresAt,
          deviceAccounts: lookup.accounts,
          deviceStep: 'select_account',
          deviceAccountBlockCode: null,
          deviceLoading: false,
          deviceCodeError: null,
          deviceErrorText: null,
          deviceErrorStatus: null,
        });
        return { ok: true, errorCode: null, errorText: null };
      } catch (err) {
        const info = describeStoreError(err);
        const isExpired = info.status === 410 || info.code === 'DEVICE_CODE_EXPIRED';
        set({
          deviceLoading: false,
          deviceCodeError: info.code,
          deviceErrorText: info.text,
          deviceErrorStatus: info.status,
          deviceStep: isExpired ? 'expired' : get().deviceStep,
        });
        return failResult(info.code, info.text);
      }
    },

    async selectDeviceAccount(accountId, options) {
      const code = get().deviceUserCode;
      set({
        deviceLoading: true,
        deviceErrorText: null,
        deviceErrorStatus: null,
      });
      try {
        const rawResp = await storeFetchJson<unknown>(
          `/api/store/device/account?code=${encodeURIComponent(code)}&account_id=${encodeURIComponent(accountId)}`,
          {
            method: 'GET',
            ...requestOptions({ timeoutMs: 5_000, ...options }),
          },
        );
        const scope = mapDeviceAccountResponse(rawResp);
        set((state) => ({
          selectedDeviceAccountId: accountId,
          deviceAccountKeys: scope.keys,
          deviceAccountWorkflows: scope.workflows,
          deviceAccountCount: scope.count,
          deviceAccountLimit: scope.limit,
          deviceAccountAtLimit: scope.atLimit,
          deviceAccountBudget: scope.budget,
          deviceStep: 'configure_key',
          deviceAccountBlockCode: null,
          deviceKeyValidationError: null,
          deviceKeyDraft: {
            ...state.deviceKeyDraft,
            selectedWorkflows: [],
            replaceKeyId: null,
          },
          deviceLoading: false,
          deviceErrorText: null,
          deviceErrorStatus: null,
        }));
        return {
          allowed: true,
          nextStep: 'configure_key' as const,
          errorCode: null,
        };
      } catch (err) {
        const info = describeStoreError(err);
        if (info.status === 403 && info.code === 'OWNER_REQUIRED') {
          set({
            selectedDeviceAccountId: accountId,
            deviceStep: 'blocked_non_owner',
            deviceAccountBlockCode: 'OWNER_REQUIRED',
            deviceLoading: false,
            deviceErrorText: info.text,
            deviceErrorStatus: info.status,
          });
          return {
            allowed: false,
            nextStep: 'blocked_non_owner' as const,
            errorCode: 'OWNER_REQUIRED',
          };
        }
        set({
          deviceLoading: false,
          deviceErrorText: info.text,
          deviceErrorStatus: info.status,
        });
        return {
          allowed: false,
          nextStep: get().deviceStep,
          errorCode: info.code,
        };
      }
    },

    reopenDeviceAccounts() {
      set((state) => ({
        deviceStep: 'select_account',
        deviceAccountBlockCode: null,
        deviceKeyValidationError: null,
        deviceErrorText: null,
        deviceErrorStatus: null,
        deviceKeyDraft: {
          ...INITIAL_DEVICE_KEY_DRAFT,
          keyName: state.deviceKeyDraft.keyName,
          perRunCap: state.deviceKeyDraft.perRunCap,
          monthlyBudget: state.deviceKeyDraft.monthlyBudget,
          ttlDays: state.deviceKeyDraft.ttlDays,
        },
      }));
    },

    updateDeviceKeyDraft(patch) {
      set((state) => ({
        deviceKeyDraft: { ...state.deviceKeyDraft, ...patch },
        deviceKeyValidationError: null,
      }));
    },

    async submitConfirmDeviceAuth(options) {
      const state = get();
      const account = state.deviceAccounts.find(
        (a) => a.id === state.selectedDeviceAccountId,
      );
      if (!account) {
        set({ deviceKeyValidationError: 'DEVICE_ACCOUNT_NOT_SELECTED' });
        return failResult('DEVICE_ACCOUNT_NOT_SELECTED', null);
      }
      const keyCheck = validateDeviceKeyConfig({
        ...state.deviceKeyDraft,
        existingActiveKeyCount: state.deviceAccountCount,
      });
      if (!keyCheck.valid) {
        set({ deviceKeyValidationError: keyCheck.code });
        return failResult(keyCheck.code, null);
      }
      set({
        deviceLoading: true,
        deviceKeyValidationError: null,
        deviceErrorText: null,
        deviceErrorStatus: null,
      });
      try {
        const rawResp = await storeFetchJson<unknown>(
          '/api/store/device/confirm',
          {
            method: 'POST',
            body: {
              code: state.deviceUserCode,
              account_id: state.selectedDeviceAccountId,
              replace_key_id: state.deviceKeyDraft.replaceKeyId ?? null,
              name: state.deviceKeyDraft.keyName.trim(),
              workflows: [...state.deviceKeyDraft.selectedWorkflows],
              monthly_budget: state.deviceKeyDraft.monthlyBudget,
              per_run_cap: state.deviceKeyDraft.perRunCap,
              validity_days: state.deviceKeyDraft.ttlDays,
            },
            ...requestOptions({ timeoutMs: 6_000, ...options }),
          },
        );
        const summary = mapDeviceConfirmResponse(rawResp);
        set({
          deviceStep: 'approved',
          deviceConfirmSummary: summary,
          deviceGuardrail: MANDATORY_DEVICE_SECURITY_GUARDRAIL,
          deviceLoading: false,
          deviceErrorText: null,
          deviceErrorStatus: null,
        });
        return { ok: true, errorCode: null, errorText: null };
      } catch (err) {
        const info = describeStoreError(err);
        set({
          deviceLoading: false,
          deviceErrorText: info.text,
          deviceErrorStatus: info.status,
        });
        return failResult(info.code, info.text);
      }
    },

    async submitDenyDeviceAuth(options) {
      const state = get();
      set({
        deviceLoading: true,
        deviceErrorText: null,
        deviceErrorStatus: null,
      });
      try {
        await storeFetchJson<unknown>('/api/store/device/deny', {
          method: 'POST',
          body: { code: state.deviceUserCode },
          ...requestOptions({ timeoutMs: 5_000, ...options }),
        });
        set({
          deviceStep: 'denied',
          deviceLoading: false,
          deviceErrorText: null,
          deviceErrorStatus: null,
        });
        return { ok: true, errorCode: null, errorText: null };
      } catch (err) {
        const info = describeStoreError(err);
        set({
          deviceLoading: false,
          deviceErrorText: info.text,
          deviceErrorStatus: info.status,
        });
        return failResult(info.code, info.text);
      }
    },

    markDeviceCodeExpired() {
      set({ deviceStep: 'expired', deviceCodeError: 'DEVICE_CODE_EXPIRED' });
    },

    resetDeviceFlow() {
      set({
        deviceStep: 'verify_code',
        deviceUserCode: '',
        deviceCodeError: null,
        deviceErrorText: null,
        deviceErrorStatus: null,
        deviceLoading: false,
        deviceClientName: '',
        deviceExpiresAt: null,
        deviceAccounts: [],
        deviceAccountKeys: [],
        deviceAccountWorkflows: [],
        deviceAccountCount: 0,
        deviceAccountLimit: 0,
        deviceAccountAtLimit: false,
        deviceAccountBudget: null,
        selectedDeviceAccountId: '',
        deviceAccountBlockCode: null,
        deviceKeyValidationError: null,
        deviceConfirmSummary: null,
        deviceKeyDraft: INITIAL_DEVICE_KEY_DRAFT,
      });
    },

  };
}
