import { storeFetchJson } from '../lib/api-client.ts';
import {
  asNumber,
  asRecord,
  asString,
  mapConsoleKeysResponse,
  mapKeyCallsResponse,
  mapKeyDict,
  mapUsageResponse,
} from '../lib/store-api-mappers.ts';
import { describeStoreError } from '../lib/store-http.ts';
import { validateDeviceKeyConfig } from '../lib/runtime-console-engine.ts';
import type {
  ApiActionResult,
  RuntimeConsoleStoreState,
} from './runtimeConsoleStoreTypes.ts';
import {
  failResult,
  requestOptions,
  type RuntimeConsoleGet,
  type RuntimeConsoleSet,
} from './runtimeConsoleActionHelpers.ts';

export function createConsoleActions(
  set: RuntimeConsoleSet,
  get: RuntimeConsoleGet,
): Pick<
  RuntimeConsoleStoreState,
  | 'loadUsage'
  | 'loadKeys'
  | 'saveMonthlyBudget'
  | 'openCreateKeyDrawer'
  | 'closeCreateKeyDrawer'
  | 'createConsoleApiKey'
  | 'rotateConsoleApiKey'
  | 'revokeConsoleApiKey'
  | 'setActiveCallLogKeyId'
  | 'loadKeyCallLogs'
> {
  return {
    async loadUsage(groupOverride, options) {
      const group = groupOverride ?? get().usageGroupTab;
      if (groupOverride) set({ usageGroupTab: group });
      set({ usageLoading: true, usageError: null });
      try {
        const raw = await storeFetchJson<unknown>(
          `/api/store/usage?group=${encodeURIComponent(group)}`,
          { method: 'GET', ...requestOptions({ timeoutMs: 5_000, ...options }) },
        );
        const mapped = mapUsageResponse(raw, group);
        set({
          usageRows: mapped.rows,
          usageScope: mapped.scope,
          usageLoading: false,
          usageError: null,
        });
      } catch (err) {
        const info = describeStoreError(err);
        set({
          usageRows: [],
          usageScope: null,
          usageLoading: false,
          usageError: info.text,
        });
      }
    },

    async loadKeys(options) {
      set({ keysLoading: true, keysError: null });
      try {
        const raw = await storeFetchJson<unknown>('/api/store/keys', {
          method: 'GET',
          ...requestOptions({ timeoutMs: 5_000, ...options }),
        });
        const mapped = mapConsoleKeysResponse(raw);
        set({
          apiKeys: mapped.keys,
          consoleMeta: mapped.meta,
          keysLoading: false,
          keysError: null,
        });
      } catch (err) {
        const info = describeStoreError(err);
        set({
          apiKeys: [],
          consoleMeta: null,
          keysLoading: false,
          keysError: info.text,
        });
      }
    },

    async saveMonthlyBudget(monthlyBudget, options) {
      set({ budgetSaving: true, budgetError: null, budgetSavedNotice: false });
      try {
        const raw = await storeFetchJson<unknown>('/api/store/budget', {
          method: 'POST',
          body: { monthly_budget: monthlyBudget },
          ...requestOptions({ timeoutMs: 5_000, ...options }),
        });
        const body = asRecord(raw) ?? {};
        const budgetRaw = asRecord(body.budget);
        set((state) => ({
          budgetSaving: false,
          budgetSavedNotice: true,
          budgetError: null,
          consoleMeta:
            state.consoleMeta && budgetRaw
              ? {
                  ...state.consoleMeta,
                  budget: {
                    monthlyBudget:
                      budgetRaw.monthly_budget === null
                        ? null
                        : asNumber(budgetRaw.monthly_budget),
                    monthUsed: asNumber(budgetRaw.month_used),
                    remaining:
                      budgetRaw.remaining === null
                        ? null
                        : asNumber(budgetRaw.remaining),
                  },
                }
              : state.consoleMeta,
        }));
        return { ok: true, errorCode: null, errorText: null };
      } catch (err) {
        const info = describeStoreError(err);
        set({
          budgetSaving: false,
          budgetSavedNotice: false,
          budgetError: info.text,
        });
        return failResult(info.code, info.text);
      }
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

    async createConsoleApiKey(input, options) {
      const check = validateDeviceKeyConfig(input);
      if (!check.valid) {
        set({ createKeyError: check.code, ephemeralPlaintextKey: null });
        return { ok: false, errorCode: check.code, oneTimeSecret: null };
      }
      set({ createKeyError: null, ephemeralPlaintextKey: null });
      try {
        const raw = await storeFetchJson<unknown>('/api/store/keys', {
          method: 'POST',
          body: {
            name: input.keyName.trim(),
            workflows: [...input.selectedWorkflows],
            monthly_budget: input.monthlyBudget,
            per_run_cap: input.perRunCap,
            validity_days: input.ttlDays,
          },
          ...requestOptions({ timeoutMs: 6_000, ...options }),
        });
        const body = asRecord(raw) ?? {};
        const oneTimeSecret = asString(body.key);
        const item = mapKeyDict(body.item);
        if (!oneTimeSecret || !item) {
          set({
            createKeyError: 'INVALID_SERVER_RESPONSE',
            ephemeralPlaintextKey: null,
          });
          return {
            ok: false,
            errorCode: 'INVALID_SERVER_RESPONSE',
            oneTimeSecret: null,
          };
        }
        set((state) => ({
          apiKeys: [item, ...state.apiKeys.filter((k) => k.id !== item.id)],
          ephemeralPlaintextKey: oneTimeSecret,
          createKeyError: null,
          consoleMeta: state.consoleMeta
            ? {
                ...state.consoleMeta,
                count: state.consoleMeta.count + 1,
              }
            : state.consoleMeta,
        }));
        return { ok: true, errorCode: null, oneTimeSecret };
      } catch (err) {
        const info = describeStoreError(err);
        set({ createKeyError: info.text, ephemeralPlaintextKey: null });
        return { ok: false, errorCode: info.code, oneTimeSecret: null };
      }
    },

    async rotateConsoleApiKey(keyId, options) {
      set({ keyActionPending: true, keyActionError: null });
      try {
        const raw = await storeFetchJson<unknown>(
          `/api/store/keys/${encodeURIComponent(keyId)}/rotate`,
          {
            method: 'POST',
            body: {},
            ...requestOptions({ timeoutMs: 6_000, ...options }),
          },
        );
        const body = asRecord(raw) ?? {};
        const oneTimeSecret = asString(body.key);
        const nextItem = mapKeyDict(body.item);
        const oldItem = mapKeyDict(body.old);
        if (!oneTimeSecret || !nextItem) {
          set({
            keyActionPending: false,
            keyActionError: 'INVALID_SERVER_RESPONSE',
          });
          return failResult('INVALID_SERVER_RESPONSE', 'INVALID_SERVER_RESPONSE');
        }
        set((state) => {
          const withoutOld = oldItem
            ? state.apiKeys.filter((k) => k.id !== oldItem.id && k.id !== nextItem.id)
            : state.apiKeys.filter((k) => k.id !== nextItem.id);
          const updatedOld = oldItem
            ? [{ ...oldItem, status: 'rotating' as const }]
            : [];
          return {
            apiKeys: [nextItem, ...updatedOld, ...withoutOld],
            ephemeralPlaintextKey: oneTimeSecret,
            isCreateKeyDrawerOpen: true,
            createKeyError: null,
            keyActionPending: false,
            keyActionError: null,
          };
        });
        return { ok: true, errorCode: null, errorText: null };
      } catch (err) {
        const info = describeStoreError(err);
        set({ keyActionPending: false, keyActionError: info.text });
        return failResult(info.code, info.text);
      }
    },

    async revokeConsoleApiKey(keyId, options) {
      set({ keyActionPending: true, keyActionError: null });
      try {
        const raw = await storeFetchJson<unknown>(
          `/api/store/keys/${encodeURIComponent(keyId)}/revoke`,
          {
            method: 'POST',
            body: {},
            ...requestOptions({ timeoutMs: 5_000, ...options }),
          },
        );
        const body = asRecord(raw) ?? {};
        const revokedId = asString(body.id) || keyId;
        if (!asString(body.revoked_at)) {
          set({
            keyActionPending: false,
            keyActionError: 'INVALID_SERVER_RESPONSE',
          });
          return failResult('INVALID_SERVER_RESPONSE', 'INVALID_SERVER_RESPONSE');
        }
        set((state) => ({
          apiKeys: state.apiKeys.map((k) =>
            k.id === revokedId ? { ...k, status: 'revoked' as const } : k,
          ),
          keyActionPending: false,
          keyActionError: null,
        }));
        return { ok: true, errorCode: null, errorText: null };
      } catch (err) {
        const info = describeStoreError(err);
        set({ keyActionPending: false, keyActionError: info.text });
        return failResult(info.code, info.text);
      }
    },

    setActiveCallLogKeyId(keyId) {
      set({
        activeCallLogKeyId: keyId,
        callLogs: [],
        callLogsNextOffset: null,
        callLogsError: null,
      });
    },

    async loadKeyCallLogs(keyId, offset = 0, options) {
      set({ callLogsLoading: true, callLogsError: null });
      try {
        const raw = await storeFetchJson<unknown>(
          `/api/store/keys/${encodeURIComponent(keyId)}/calls?offset=${offset}`,
          {
            method: 'GET',
            ...requestOptions({ timeoutMs: 5_000, ...options }),
          },
        );
        const mapped = mapKeyCallsResponse(raw);
        set((state) => ({
          callLogs:
            offset === 0 ? mapped.items : [...state.callLogs, ...mapped.items],
          callLogsNextOffset: mapped.nextOffset,
          callLogsLoading: false,
          callLogsError: null,
        }));
      } catch (err) {
        const info = describeStoreError(err);
        set((state) => ({
          callLogs: offset === 0 ? [] : state.callLogs,
          callLogsLoading: false,
          callLogsError: info.text,
        }));
      }
    },
  };
}
