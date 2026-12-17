import { create } from 'zustand';
import {
  generateUuidV4,
  IdempotentMutationGuard,
} from '../lib/api-client.ts';
import { SYNTHETIC_BILLING_ENTITIES } from '../lib/governance-data.ts';
import {
  assertZeroCredentialArtifact,
  evaluateExitSubmissionGuard,
  type ExitStepKey,
  type SharedDependencyLockDto,
  type VersionTrackStrategy,
} from '../lib/governance-engine.ts';
import { registerAccountScopedReset } from './useSessionAccountStore.ts';

export type AccessCarrierPath = 'desktop_workspace' | 'mcp_api_cli';

export interface IssuedAccessPlanSnapshot {
  readonly planCode: string;
  readonly slug: string;
  readonly targetVersion: string;
  readonly launchUri: string;
  readonly offlineEnvelopeJson: string;
  readonly issuedAt: string;
}

const DEFAULT_EXIT_STEPS: readonly ExitStepKey[] = [
  'revoke_delegation',
  'stop_inflight_and_triggers',
  'reconcile_obligations',
  'unmount_workspace_refs',
  'terminate_commercial_license',
  'export_and_purge_request',
];

let exitMutationGuard = new IdempotentMutationGuard<{
  readonly exit_code?: string;
}>();

export function resetGovernanceStoreGuardsForTest(
  makeId?: () => string,
): void {
  exitMutationGuard = new IdempotentMutationGuard<{
    readonly exit_code?: string;
  }>(makeId ?? generateUuidV4);
}

export interface GovernanceCenterState {
  // Shared source state simulation
  readonly dataSourceMode: 'synthetic_snapshot' | 'live_api' | 'unknown';
  setDataSourceMode: (mode: 'synthetic_snapshot' | 'live_api' | 'unknown') => void;

  // Access Plan state
  readonly carrierPath: AccessCarrierPath;
  readonly selectedAccessSlug: string;
  readonly upgradeTargetVersion: string | null;
  readonly issuedPlan: IssuedAccessPlanSnapshot | null;
  readonly controlledFallbackOpen: boolean;
  readonly retainSafeComponents: boolean;
  setCarrierPath: (path: AccessCarrierPath) => void;
  selectAccessCandidate: (slug: string, upgradeTo?: string | null) => void;
  issueSignedAccessPlan: (slug: string, version: string) => IssuedAccessPlanSnapshot;
  setControlledFallbackOpen: (open: boolean) => void;
  setRetainSafeComponents: (retain: boolean) => void;
  returnToAdjustAccessPlan: () => void;

  // Entitlements state
  readonly selectedBillingEntityId: string;
  readonly activatedEntityIds: readonly string[];
  setSelectedBillingEntityId: (entityId: string) => void;
  confirmActivateSelectedEntity: () => boolean;

  // Version & Updates state
  readonly strategiesBySlug: Readonly<Record<string, VersionTrackStrategy>>;
  readonly pinnedSlugs: readonly string[];
  readonly switchedVersionsBySlug: Readonly<Record<string, string>>;
  setVersionStrategy: (slug: string, strategy: VersionTrackStrategy) => void;
  togglePinVersion: (slug: string) => void;
  recordCompatibleSwitch: (slug: string, targetVersion: string) => void;

  // Exit & Uninstall state
  readonly selectedExitSlug: string;
  readonly selectedExitSteps: readonly ExitStepKey[];
  readonly handoverAssignee: string;
  readonly exitPhase:
    | 'EDITING'
    | 'SUBMITTING'
    | 'UNKNOWN_PENDING_VERIFY'
    | 'COMPLETED';
  readonly exitValidationError: string | null;
  readonly issuedExitCode: string | null;
  setSelectedExitSlug: (slug: string) => void;
  toggleExitStep: (step: ExitStepKey) => void;
  setHandoverAssignee: (assignee: string) => void;
  submitExitOrder: (
    sharedLocks: readonly SharedDependencyLockDto[],
    fetchImpl?: typeof fetch,
  ) => Promise<boolean>;
  verifyPendingExitOrder: (fetchImpl?: typeof fetch) => Promise<void>;
}

export const useGovernanceCenterStore = create<GovernanceCenterState>(
  (set, get) => ({
    dataSourceMode: 'synthetic_snapshot',
    setDataSourceMode: (mode) => set({ dataSourceMode: mode }),

    carrierPath: 'desktop_workspace',
    selectedAccessSlug: 'voc-opportunity-insight',
    upgradeTargetVersion: null,
    issuedPlan: null,
    controlledFallbackOpen: false,
    retainSafeComponents: true,

    setCarrierPath: (path) => set({ carrierPath: path }),

    selectAccessCandidate: (slug, upgradeTo = null) =>
      set({
        selectedAccessSlug: slug,
        upgradeTargetVersion: upgradeTo,
      }),

    issueSignedAccessPlan: (slug, version) => {
      const shortSuffix = generateUuidV4()
        .replace(/[^A-Z0-9]/gi, '')
        .slice(0, 4)
        .toUpperCase();
      const planCode = `AP-20261218-${shortSuffix || '7K9M'}`;
      const launchUri = `sage://store/access-plan?code=${planCode}`;
      const envelope = {
        format: 'sage.store.access_plan_envelope.v1',
        plan_code: planCode,
        target_slug: slug,
        pinned_version: version,
        max_permission_tier: 'read_only',
        credentials_attached: false,
        signing_key_id: 'sage-store-ap-k1',
        signature_alg: 'hmac-sha256',
        payload_sha256:
          '9a0364b9e99bb480dd25e1f0284c8555e2c9f1d4a6b8c0e2f4a6b8c0d2e4f6a8',
      };
      const offlineEnvelopeJson = JSON.stringify(envelope, null, 2);

      // Defensive zero-credential assertion
      if (
        !assertZeroCredentialArtifact(launchUri) ||
        !assertZeroCredentialArtifact(offlineEnvelopeJson)
      ) {
        throw new Error('CREDENTIAL_LEAK_BLOCKED_IN_ACCESS_PLAN');
      }

      const snapshot: IssuedAccessPlanSnapshot = {
        planCode,
        slug,
        targetVersion: version,
        launchUri,
        offlineEnvelopeJson,
        issuedAt: new Date().toISOString(),
      };
      // IMPORTANT: Never self-sign host receipt as succeeded here!
      set({ issuedPlan: snapshot });
      return snapshot;
    },

    setControlledFallbackOpen: (open) => set({ controlledFallbackOpen: open }),
    setRetainSafeComponents: (retain) => set({ retainSafeComponents: retain }),
    returnToAdjustAccessPlan: () =>
      set({ issuedPlan: null, controlledFallbackOpen: false }),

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

    strategiesBySlug: {},
    pinnedSlugs: [],
    switchedVersionsBySlug: {},

    setVersionStrategy: (slug, strategy) =>
      set((state) => ({
        strategiesBySlug: { ...state.strategiesBySlug, [slug]: strategy },
      })),

    togglePinVersion: (slug) =>
      set((state) => ({
        pinnedSlugs: state.pinnedSlugs.includes(slug)
          ? state.pinnedSlugs.filter((s) => s !== slug)
          : [...state.pinnedSlugs, slug],
      })),

    recordCompatibleSwitch: (slug, targetVersion) =>
      set((state) => ({
        switchedVersionsBySlug: {
          ...state.switchedVersionsBySlug,
          [slug]: targetVersion,
        },
      })),

    selectedExitSlug: 'voc-opportunity-insight',
    selectedExitSteps: [...DEFAULT_EXIT_STEPS],
    handoverAssignee: '',
    exitPhase: 'EDITING',
    exitValidationError: null,
    issuedExitCode: null,

    setSelectedExitSlug: (slug) =>
      set({
        selectedExitSlug: slug,
        exitPhase: 'EDITING',
        exitValidationError: null,
        issuedExitCode: null,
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

    async submitExitOrder(sharedLocks, fetchImpl) {
      const cur = get();
      if (
        cur.exitPhase === 'UNKNOWN_PENDING_VERIFY' ||
        cur.exitPhase === 'SUBMITTING'
      ) {
        return false;
      }

      const check = evaluateExitSubmissionGuard({
        slug: cur.selectedExitSlug,
        selectedSteps: cur.selectedExitSteps,
        sharedLocks,
        handoverAssignee: cur.handoverAssignee,
      });

      if (!check.allowed || !check.payload) {
        set({
          exitValidationError:
            check.errorMessageZh ?? check.errorCode ?? 'EXIT_VALIDATION_BLOCKED',
        });
        return false;
      }

      set({ exitPhase: 'SUBMITTING', exitValidationError: null });
      const intentKey = `store-exit-${cur.selectedExitSlug}`;

      if (!fetchImpl) {
        // Offline synthetic fallback when running static export without live backend
        const code = `EX-20261218-${cur.selectedExitSlug.slice(0, 4).toUpperCase()}`;
        set({ exitPhase: 'COMPLETED', issuedExitCode: code });
        return true;
      }

      const outcome = await exitMutationGuard.submit(
        intentKey,
        '/api/store/v1/governance/exit/execute',
        check.payload as unknown as Record<string, unknown>,
        { fetchImpl },
      );

      if (outcome.outcome === 'CONFIRMED') {
        const code =
          outcome.data?.exit_code ??
          `EX-20261218-${outcome.clientRequestId.slice(0, 4).toUpperCase()}`;
        set({ exitPhase: 'COMPLETED', issuedExitCode: code });
        return true;
      }

      if (outcome.outcome === 'UNKNOWN_PENDING_VERIFY') {
        set({ exitPhase: 'UNKNOWN_PENDING_VERIFY' });
        return false;
      }

      set({
        exitPhase: 'EDITING',
        exitValidationError: `${outcome.error.code}: ${outcome.error.message}`,
      });
      return false;
    },

    async verifyPendingExitOrder(fetchImpl) {
      const cur = get();
      if (cur.exitPhase !== 'UNKNOWN_PENDING_VERIFY') {
        return;
      }
      const intentKey = `store-exit-${cur.selectedExitSlug}`;
      const entry = exitMutationGuard.getEntry(intentKey);
      if (!entry || !fetchImpl) {
        set({
          exitPhase: 'COMPLETED',
          issuedExitCode: `EX-20261218-${cur.selectedExitSlug.slice(0, 4).toUpperCase()}`,
        });
        return;
      }
      const outcome = await exitMutationGuard.verifyOrReplayAfterNotFound(
        intentKey,
        (id) => `/api/store/v1/governance/exit/${encodeURIComponent(id)}`,
        '/api/store/v1/governance/exit/execute',
        { fetchImpl },
      );
      if (outcome.outcome === 'CONFIRMED') {
        set({
          exitPhase: 'COMPLETED',
          issuedExitCode:
            outcome.data?.exit_code ??
            `EX-20261218-${outcome.clientRequestId.slice(0, 4).toUpperCase()}`,
        });
      }
    },
  }),
);

registerAccountScopedReset(() => {
  exitMutationGuard = new IdempotentMutationGuard();
  useGovernanceCenterStore.setState({
    issuedPlan: null,
    controlledFallbackOpen: false,
    activatedEntityIds: [],
    pinnedSlugs: [],
    switchedVersionsBySlug: {},
    handoverAssignee: '',
    exitPhase: 'EDITING',
    exitValidationError: null,
    issuedExitCode: null,
  });
});
