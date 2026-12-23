import type { VersionGovernanceRecord } from '../lib/governance-data.ts';
import type {
  ExitStepKey,
  SharedDependencyLockDto,
  VersionTrackStrategy,
} from '../lib/governance-engine.ts';
import type {
  ExitPreviewDto,
  ExitTicketDto,
  HandoverCandidateDto,
  IssuedAccessPlanSnapshot,
} from '../lib/store-governance-mappers.ts';

export type AccessCarrierPath = 'desktop_workspace' | 'mcp_api_cli';

export interface GovernanceRequestOptions {
  readonly fetchImpl?: typeof fetch;
  readonly timeoutMs?: number;
}

export interface IssueAccessPlanOptions extends GovernanceRequestOptions {
  readonly planKind?: 'initial' | 'upgrade' | 'scope_change';
  readonly supersedesPlanCode?: string | null;
}

export interface VersionActionResult {
  readonly ok: boolean;
  readonly errorCode: string | null;
  readonly errorText: string | null;
  readonly upgradeRoute: string | null;
}

export interface GovernanceCenterState {
  // Shared source state
  readonly dataSourceMode: 'synthetic_snapshot' | 'live_api' | 'unknown';
  setDataSourceMode: (mode: 'synthetic_snapshot' | 'live_api' | 'unknown') => void;

  // Access Plan state
  readonly carrierPath: AccessCarrierPath;
  readonly selectedAccessSlug: string;
  readonly upgradeTargetVersion: string | null;
  readonly upgradePlanKind: 'initial' | 'upgrade' | 'scope_change' | null;
  readonly upgradeSupersedesPlanCode: string | null;
  readonly issuedPlan: IssuedAccessPlanSnapshot | null;
  readonly controlledFallbackOpen: boolean;
  readonly retainSafeComponents: boolean;
  readonly accessPlanPending: boolean;
  readonly accessPlanError: string | null;
  readonly receiptPolling: boolean;
  readonly receiptError: string | null;
  setCarrierPath: (path: AccessCarrierPath) => void;
  selectAccessCandidate: (
    slug: string,
    upgradeTo?: string | null,
    upgradeMeta?: {
      readonly planKind?: 'initial' | 'upgrade' | 'scope_change' | null;
      readonly supersedesPlanCode?: string | null;
    },
  ) => void;
  issueSignedAccessPlan: (
    slug: string,
    targetVersion?: string | null,
    options?: IssueAccessPlanOptions,
  ) => Promise<IssuedAccessPlanSnapshot | null>;
  pollAccessPlanReceipt: (
    planCode?: string,
    options?: GovernanceRequestOptions,
  ) => Promise<IssuedAccessPlanSnapshot | null>;
  setControlledFallbackOpen: (open: boolean) => void;
  setRetainSafeComponents: (retain: boolean) => void;
  returnToAdjustAccessPlan: () => void;

  // Entitlements state (legacy subject-selection guard)
  readonly selectedBillingEntityId: string;
  readonly activatedEntityIds: readonly string[];
  setSelectedBillingEntityId: (entityId: string) => void;
  confirmActivateSelectedEntity: () => boolean;

  // Version & Updates state
  readonly versionRecords: readonly VersionGovernanceRecord[];
  readonly versionsLoading: boolean;
  readonly versionsError: string | null;
  readonly versionPinDisclaimers: readonly string[];
  readonly strategiesBySlug: Readonly<Record<string, VersionTrackStrategy>>;
  readonly pinnedSlugs: readonly string[];
  readonly switchedVersionsBySlug: Readonly<Record<string, string>>;
  readonly versionActionPending: boolean;
  readonly versionActionError: string | null;
  readonly versionUpgradeRoute: string | null;
  loadVersions: (
    locale?: 'zh' | 'en',
    options?: GovernanceRequestOptions,
  ) => Promise<void>;
  setVersionStrategy: (slug: string, strategy: VersionTrackStrategy) => void;
  switchVersion: (
    slug: string,
    targetVersion: string,
    strategy?: VersionTrackStrategy,
    options?: GovernanceRequestOptions,
  ) => Promise<VersionActionResult>;
  togglePinVersion: (
    slug: string,
    options?: GovernanceRequestOptions,
  ) => Promise<VersionActionResult>;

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
  readonly exitTicket: ExitTicketDto | null;
  readonly handoverCandidates: readonly HandoverCandidateDto[];
  readonly handoverLoading: boolean;
  readonly handoverError: string | null;
  readonly exitPreview: ExitPreviewDto | null;
  readonly exitPreviewLoading: boolean;
  readonly exitPreviewError: string | null;
  setSelectedExitSlug: (slug: string) => void;
  toggleExitStep: (step: ExitStepKey) => void;
  setHandoverAssignee: (assignee: string) => void;
  loadHandoverCandidates: (
    options?: GovernanceRequestOptions,
  ) => Promise<void>;
  loadExitPreview: (
    slug?: string,
    options?: GovernanceRequestOptions,
  ) => Promise<ExitPreviewDto | null>;
  submitExitOrder: (
    sharedLocks?: readonly SharedDependencyLockDto[],
    fetchImpl?: typeof fetch,
  ) => Promise<boolean>;
  verifyPendingExitOrder: (fetchImpl?: typeof fetch) => Promise<void>;
  loadExitTicketByCode: (
    exitCode: string,
    options?: GovernanceRequestOptions,
  ) => Promise<ExitTicketDto | null>;
}

export type GovernanceSet = (
  partial:
    | Partial<GovernanceCenterState>
    | ((state: GovernanceCenterState) => Partial<GovernanceCenterState>),
) => void;

export type GovernanceGet = () => GovernanceCenterState;
