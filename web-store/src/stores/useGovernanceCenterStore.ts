import { create } from 'zustand';
import {
  generateUuidV4,
  IdempotentMutationGuard,
  storeFetchJson,
} from '../lib/api-client.ts';
import {
  SYNTHETIC_BILLING_ENTITIES,
  SYNTHETIC_VERSION_RECORDS,
} from '../lib/governance-data.ts';
import {
  assertZeroCredentialArtifact,
  type ExitStepKey,
} from '../lib/governance-engine.ts';
import { asRecord } from '../lib/store-api-mappers.ts';
import {
  buildDefaultOperatingScope,
  mapAccessPlanDetail,
  mapAccessPlanSnapshot,
  type IssuedAccessPlanSnapshot,
} from '../lib/store-governance-mappers.ts';
import { describeStoreError } from '../lib/store-http.ts';
import {
  registerAccountScopedReset,
  useSessionAccountStore,
} from './useSessionAccountStore.ts';
import type {
  AccessCarrierPath,
  GovernanceCenterState,
  IssueAccessPlanOptions,
} from './governanceStoreTypes.ts';
import { createVersionActions } from './governanceVersionActions.ts';
import {
  createExitActions,
  resetGovernanceExitGuard,
} from './governanceExitActions.ts';

export type {
  AccessCarrierPath,
  GovernanceCenterState,
  GovernanceRequestOptions,
  IssueAccessPlanOptions,
  VersionActionResult,
} from './governanceStoreTypes.ts';
export type { IssuedAccessPlanSnapshot } from '../lib/store-governance-mappers.ts';

const DEFAULT_EXIT_STEPS: readonly ExitStepKey[] = [
  'revoke_delegation',
  'stop_inflight_and_triggers',
  'reconcile_obligations',
  'unmount_workspace_refs',
  'terminate_commercial_license',
  'export_and_purge_request',
];

let accessPlanGuard = new IdempotentMutationGuard<{
  readonly access_plan?: Record<string, unknown> | null;
}>();

export function resetGovernanceStoreGuardsForTest(
  makeId?: () => string,
): void {
  resetGovernanceExitGuard(makeId);
  accessPlanGuard = new IdempotentMutationGuard(makeId ?? generateUuidV4);
}

export const useGovernanceCenterStore = create<GovernanceCenterState>(
  (set, get) => ({
    dataSourceMode: 'unknown',
    setDataSourceMode: (mode) => set({ dataSourceMode: mode }),

    carrierPath: 'desktop_workspace',
    selectedAccessSlug: 'voc-opportunity-insight',
    upgradeTargetVersion: null,
    upgradePlanKind: null,
    upgradeSupersedesPlanCode: null,
    issuedPlan: null,
    controlledFallbackOpen: false,
    retainSafeComponents: true,
    accessPlanPending: false,
    accessPlanError: null,
    receiptPolling: false,
    receiptError: null,

    setCarrierPath: (path: AccessCarrierPath) => set({ carrierPath: path }),

    selectAccessCandidate: (slug, upgradeTo = null, upgradeMeta) => {
      accessPlanGuard = new IdempotentMutationGuard();
      set({
        selectedAccessSlug: slug,
        upgradeTargetVersion: upgradeTo,
        upgradePlanKind: upgradeMeta?.planKind ?? null,
        upgradeSupersedesPlanCode: upgradeMeta?.supersedesPlanCode ?? null,
        issuedPlan: null,
        controlledFallbackOpen: false,
        accessPlanError: null,
        receiptError: null,
        receiptPolling: false,
      });
    },

    async issueSignedAccessPlan(slug, targetVersion, options: IssueAccessPlanOptions = {}) {
      const current = get();
      const planKind =
        options.planKind ??
        current.upgradePlanKind ??
        (current.upgradeTargetVersion ? 'upgrade' : 'initial');
      const supersedesPlanCode =
        options.supersedesPlanCode !== undefined
          ? options.supersedesPlanCode
          : current.upgradeSupersedesPlanCode;
      const fetcher = options.fetchImpl ?? globalThis.fetch;
      set({
        accessPlanPending: true,
        accessPlanError: null,
        receiptError: null,
        receiptPolling: false,
      });
      const payload: Record<string, unknown> = {
        plan_kind: planKind,
        operating_scope: buildDefaultOperatingScope(),
        selected_slugs: [slug],
      };
      if (supersedesPlanCode) {
        payload.supersedes_plan_code = supersedesPlanCode;
      }
      const intentKey = `access-plan:${slug}:${planKind}`;
      const outcome = await accessPlanGuard.submit(
        intentKey,
        '/api/store/v1/access-plans',
        payload,
        { fetchImpl: fetcher, timeoutMs: options.timeoutMs ?? 6_000 },
      );
      if (outcome.outcome === 'CONFIRMED') {
        const body = asRecord(outcome.data);
        const snapshot = mapAccessPlanSnapshot(body?.access_plan, {
          slug,
          targetVersion: targetVersion ?? undefined,
        });
        if (!snapshot) {
          set({
            accessPlanPending: false,
            issuedPlan: null,
            accessPlanError: 'INVALID_ACCESS_PLAN_RESPONSE',
          });
          return null;
        }
        if (
          !assertZeroCredentialArtifact(snapshot.launchUri) ||
          (snapshot.offlineEnvelopeJson &&
            !assertZeroCredentialArtifact(snapshot.offlineEnvelopeJson))
        ) {
          set({
            accessPlanPending: false,
            issuedPlan: null,
            accessPlanError: 'CREDENTIAL_LEAK_BLOCKED_IN_ACCESS_PLAN',
          });
          return null;
        }
        set({
          accessPlanPending: false,
          issuedPlan: snapshot,
          accessPlanError: null,
          receiptError: null,
          dataSourceMode: 'live_api',
        });
        return snapshot;
      }
      if (outcome.outcome === 'UNKNOWN_PENDING_VERIFY') {
        set({
          accessPlanPending: false,
          issuedPlan: null,
          accessPlanError: 'UNKNOWN_PENDING_VERIFY',
        });
        return null;
      }
      const info = describeStoreError(outcome.error);
      set({
        accessPlanPending: false,
        issuedPlan: null,
        accessPlanError: info.text,
      });
      return null;
    },

    async pollAccessPlanReceipt(planCode, options = {}) {
      const code = planCode ?? get().issuedPlan?.planCode;
      if (!code) {
        set({ receiptError: 'ACCESS_PLAN_CODE_REQUIRED' });
        return null;
      }
      set({ receiptPolling: true, receiptError: null });
      try {
        const raw = await storeFetchJson<unknown>(
          `/api/store/v1/access-plans/${encodeURIComponent(code)}`,
          {
            method: 'GET',
            fetchImpl: options.fetchImpl ?? globalThis.fetch,
            timeoutMs: options.timeoutMs ?? 5_000,
          },
        );
        const existing = get().issuedPlan;
        const snapshot =
          mapAccessPlanDetail(raw) ??
          mapAccessPlanSnapshot(asRecord(raw)?.access_plan, {
            slug: existing?.slug,
            targetVersion: existing?.targetVersion,
          });
        if (!snapshot) {
          set({
            receiptPolling: false,
            receiptError: 'INVALID_ACCESS_PLAN_RECEIPT_RESPONSE',
          });
          return null;
        }
        const merged: IssuedAccessPlanSnapshot = {
          ...snapshot,
          slug: snapshot.slug || existing?.slug || '',
          targetVersion: snapshot.targetVersion || existing?.targetVersion || '',
        };
        set({
          issuedPlan: merged,
          receiptPolling: false,
          receiptError: null,
        });
        return merged;
      } catch (err) {
        const info = describeStoreError(err);
        set({ receiptPolling: false, receiptError: info.text });
        return null;
      }
    },

    setControlledFallbackOpen: (open) => set({ controlledFallbackOpen: open }),
    setRetainSafeComponents: (retain) => set({ retainSafeComponents: retain }),
    returnToAdjustAccessPlan: () => {
      accessPlanGuard = new IdempotentMutationGuard();
      set({
        issuedPlan: null,
        controlledFallbackOpen: false,
        accessPlanError: null,
        receiptError: null,
        receiptPolling: false,
      });
    },

    selectedBillingEntityId:
      SYNTHETIC_BILLING_ENTITIES[0]?.entityId ?? 'acct-personal-verified-01',
    activatedEntityIds: [],

    setSelectedBillingEntityId: (entityId) =>
      set({ selectedBillingEntityId: entityId }),

    confirmActivateSelectedEntity: () => {
      const entityId = get().selectedBillingEntityId;
      const meta = SYNTHETIC_BILLING_ENTITIES.find(
        (e) => e.entityId === entityId,
      );
      if (!meta || meta.verificationState !== 'verified') {
        return false;
      }
      set((state) => ({
        activatedEntityIds: state.activatedEntityIds.includes(entityId)
          ? state.activatedEntityIds
          : [...state.activatedEntityIds, entityId],
      }));
      return true;
    },

    versionRecords: [],
    versionsLoading: false,
    versionsError: null,
    versionPinDisclaimers: [],
    strategiesBySlug: {},
    pinnedSlugs: [],
    switchedVersionsBySlug: {},
    versionActionPending: false,
    versionActionError: null,
    versionUpgradeRoute: null,

    ...createVersionActions(set, get),

    selectedExitSlug: 'voc-opportunity-insight',
    selectedExitSteps: [...DEFAULT_EXIT_STEPS],
    handoverAssignee: '',
    exitPhase: 'EDITING',
    exitValidationError: null,
    issuedExitCode: null,
    exitTicket: null,
    handoverCandidates: [],
    handoverLoading: false,
    handoverError: null,
    exitPreview: null,
    exitPreviewLoading: false,
    exitPreviewError: null,

    setSelectedExitSlug: (slug) =>
      set({
        selectedExitSlug: slug,
        exitPhase: 'EDITING',
        exitValidationError: null,
        issuedExitCode: null,
        exitTicket: null,
        exitPreview: null,
        exitPreviewError: null,
      }),

    toggleExitStep: (step) =>
      set((state) => {
        if (state.exitPhase === 'UNKNOWN_PENDING_VERIFY') {
          return state;
        }
        const exists = state.selectedExitSteps.includes(step);
        return {
          selectedExitSteps: exists
            ? state.selectedExitSteps.filter((s) => s !== step)
            : [...state.selectedExitSteps, step],
          exitValidationError: null,
        };
      }),

    setHandoverAssignee: (assignee) =>
      set({ handoverAssignee: assignee, exitValidationError: null }),

    ...createExitActions(set, get),
  }),
);

registerAccountScopedReset(() => {
  accessPlanGuard = new IdempotentMutationGuard();
  resetGovernanceExitGuard();
  useGovernanceCenterStore.setState({
    issuedPlan: null,
    controlledFallbackOpen: false,
    accessPlanPending: false,
    accessPlanError: null,
    receiptPolling: false,
    receiptError: null,
    activatedEntityIds: [],
    versionRecords: [],
    versionsLoading: false,
    versionsError: null,
    versionPinDisclaimers: [],
    strategiesBySlug: {},
    pinnedSlugs: [],
    switchedVersionsBySlug: {},
    versionActionPending: false,
    versionActionError: null,
    versionUpgradeRoute: null,
    handoverAssignee: '',
    handoverCandidates: [],
    handoverLoading: false,
    handoverError: null,
    exitPhase: 'EDITING',
    exitValidationError: null,
    issuedExitCode: null,
    exitTicket: null,
    exitPreview: null,
    exitPreviewLoading: false,
    exitPreviewError: null,
  });
});
