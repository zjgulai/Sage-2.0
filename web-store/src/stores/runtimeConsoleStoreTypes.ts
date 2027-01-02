import type { MutationPhase, StoreRequestOptions } from '../lib/api-client.ts';
import type {
  ConsoleApiKeyItemDto,
  ConsoleKeyCallLogDto,
  ConsoleMetaDto,
  ConsoleUsageRowDto,
  DeviceAccountKeyDto,
  DeviceAccountOptionDto,
  DeviceConfirmSummaryDto,
  BudgetSummaryDto,
  StoreWorkflowOptionDto,
} from '../lib/store-api-mappers.ts';
import type {
  ActiveQuoteDraftDto,
  QuoteRequestInput,
  RemoteRunRecordDto,
} from '../lib/store-run-mappers.ts';
import {
  MANDATORY_DEVICE_SECURITY_GUARDRAIL,
  type DeviceAuthFlowStep,
  type DeviceKeyConfigInput,
  type DeviceSecurityGuardrailContract,
  type MatterBindingRecord,
  type StopAndReleaseAuditInput,
} from '../lib/runtime-console-engine.ts';

export type WizardStepNumber = 1 | 2 | 3 | 4;
export type UsageGroupTabKey = 'source' | 'workflow' | 'key';
export type ConsoleRequestOptions = Pick<
  StoreRequestOptions,
  'fetchImpl' | 'timeoutMs'
>;

export const EMPTY_ACTIVE_QUOTE: ActiveQuoteDraftDto = {
  quoteCode: '',
  workflowSlug: '',
  units: 0,
  unitPrice: 0,
  trialUnits: 0,
  paidUnits: 0,
  maxCredits: 0,
  expiresInMinutes: 0,
  needsOwnerConfirm: false,
  expiresAt: null,
  summary: '',
  runNumber: null,
  processed: false,
  decision: null,
};

export const INITIAL_DEVICE_KEY_DRAFT: Omit<
  DeviceKeyConfigInput,
  'existingActiveKeyCount'
> = {
  keyName: '',
  perRunCap: 150,
  monthlyBudget: 2000,
  ttlDays: 180,
  selectedWorkflows: [],
  replaceKeyId: null,
};

export interface ApiActionResult {
  readonly ok: boolean;
  readonly errorCode: string | null;
  readonly errorText: string | null;
}

export interface QuoteActionResult {
  readonly ok: boolean;
  readonly quote: ActiveQuoteDraftDto | null;
  readonly errorCode: string | null;
  readonly errorText: string | null;
}

export interface RuntimeConsoleDataSlices {
  readonly wizardStep: WizardStepNumber;
  readonly selectedWorkflowSlug: string;
  readonly activeQuote: ActiveQuoteDraftDto;
  readonly runs: readonly RemoteRunRecordDto[];
  readonly activeRunNumber: string;
  readonly runsLoading: boolean;
  readonly runsError: string | null;
  readonly runsScope: string | null;
  readonly runsCounts: {
    readonly review: number;
    readonly appealsOpen: number;
  } | null;
  readonly runDetailError: string | null;
  readonly runActionError: string | null;

  readonly quoteConfirmPhase: MutationPhase;
  readonly pendingQuoteRequestId: string | null;
  readonly quoteConfirmError: string | null;

  readonly runStartPhase: MutationPhase;
  readonly pendingRunStartRequestId: string | null;

  readonly matterBindInput: string;
  readonly matterBindPhase: MutationPhase;
  readonly pendingMatterRequestId: string | null;
  readonly matterBindErrorCode: string | null;
  readonly latestMatterBinding: MatterBindingRecord | null;

  readonly deviceStep: DeviceAuthFlowStep;
  readonly deviceUserCode: string;
  readonly deviceCodeError: string | null;
  readonly deviceErrorText: string | null;
  readonly deviceErrorStatus: number | null;
  readonly deviceLoading: boolean;
  readonly deviceClientName: string;
  readonly deviceExpiresAt: string | null;
  readonly deviceAccounts: readonly DeviceAccountOptionDto[];
  readonly deviceAccountKeys: readonly DeviceAccountKeyDto[];
  readonly deviceAccountWorkflows: readonly StoreWorkflowOptionDto[];
  readonly deviceAccountCount: number;
  readonly deviceAccountLimit: number;
  readonly deviceAccountAtLimit: boolean;
  readonly deviceAccountBudget: BudgetSummaryDto | null;
  readonly selectedDeviceAccountId: string;
  readonly deviceAccountBlockCode: 'OWNER_REQUIRED' | null;
  readonly deviceKeyDraft: Omit<DeviceKeyConfigInput, 'existingActiveKeyCount'>;
  readonly deviceKeyValidationError: string | null;
  readonly deviceConfirmSummary: DeviceConfirmSummaryDto | null;
  readonly deviceGuardrail: DeviceSecurityGuardrailContract;

  readonly usageGroupTab: UsageGroupTabKey;
  readonly usageRows: readonly ConsoleUsageRowDto[];
  readonly usageScope: string | null;
  readonly usageLoading: boolean;
  readonly usageError: string | null;

  readonly apiKeys: readonly ConsoleApiKeyItemDto[];
  readonly consoleMeta: ConsoleMetaDto | null;
  readonly keysLoading: boolean;
  readonly keysError: string | null;
  readonly isCreateKeyDrawerOpen: boolean;
  readonly ephemeralPlaintextKey: string | null;
  readonly createKeyError: string | null;
  readonly keyActionError: string | null;
  readonly keyActionPending: boolean;

  readonly budgetSaving: boolean;
  readonly budgetSavedNotice: boolean;
  readonly budgetError: string | null;

  readonly activeCallLogKeyId: string | null;
  readonly callLogs: readonly ConsoleKeyCallLogDto[];
  readonly callLogsNextOffset: number | null;
  readonly callLogsLoading: boolean;
  readonly callLogsError: string | null;
}

export function createInitialRuntimeConsoleData(): RuntimeConsoleDataSlices {
  return {
    wizardStep: 1,
    selectedWorkflowSlug: 'content-review',
    activeQuote: EMPTY_ACTIVE_QUOTE,
    runs: [],
    activeRunNumber: '',
    runsLoading: false,
    runsError: null,
    runsScope: null,
    runsCounts: null,
    runDetailError: null,
    runActionError: null,
    quoteConfirmPhase: 'IDLE',
    pendingQuoteRequestId: null,
    quoteConfirmError: null,
    runStartPhase: 'IDLE',
    pendingRunStartRequestId: null,
    matterBindInput: '#M-204',
    matterBindPhase: 'IDLE',
    pendingMatterRequestId: null,
    matterBindErrorCode: null,
    latestMatterBinding: null,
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
    deviceKeyDraft: INITIAL_DEVICE_KEY_DRAFT,
    deviceKeyValidationError: null,
    deviceConfirmSummary: null,
    deviceGuardrail: MANDATORY_DEVICE_SECURITY_GUARDRAIL,
    usageGroupTab: 'source',
    usageRows: [],
    usageScope: null,
    usageLoading: false,
    usageError: null,
    apiKeys: [],
    consoleMeta: null,
    keysLoading: false,
    keysError: null,
    isCreateKeyDrawerOpen: false,
    ephemeralPlaintextKey: null,
    createKeyError: null,
    keyActionError: null,
    keyActionPending: false,
    budgetSaving: false,
    budgetSavedNotice: false,
    budgetError: null,
    activeCallLogKeyId: null,
    callLogs: [],
    callLogsNextOffset: null,
    callLogsLoading: false,
    callLogsError: null,
  };
}

export interface RuntimeConsoleStoreState extends RuntimeConsoleDataSlices {
  setWizardStep: (step: WizardStepNumber) => void;
  setSelectedWorkflowSlug: (slug: string) => void;
  setActiveRunNumber: (runNumber: string) => void;
  setActiveQuote: (quote: ActiveQuoteDraftDto) => void;
  applyLoadedQuote: (quote: ActiveQuoteDraftDto) => void;
  applyDeliveredRun: (run: RemoteRunRecordDto) => void;

  loadUsage: (
    group?: UsageGroupTabKey,
    options?: ConsoleRequestOptions,
  ) => Promise<void>;
  loadKeys: (options?: ConsoleRequestOptions) => Promise<void>;
  saveMonthlyBudget: (
    monthlyBudget: number,
    options?: ConsoleRequestOptions,
  ) => Promise<ApiActionResult>;

  openCreateKeyDrawer: () => void;
  closeCreateKeyDrawer: () => void;
  createConsoleApiKey: (
    input: DeviceKeyConfigInput,
    options?: ConsoleRequestOptions,
  ) => Promise<{
    readonly ok: boolean;
    readonly errorCode: string | null;
    readonly oneTimeSecret: string | null;
  }>;
  rotateConsoleApiKey: (
    keyId: string,
    options?: ConsoleRequestOptions,
  ) => Promise<ApiActionResult>;
  revokeConsoleApiKey: (
    keyId: string,
    options?: ConsoleRequestOptions,
  ) => Promise<ApiActionResult>;
  setActiveCallLogKeyId: (keyId: string | null) => void;
  loadKeyCallLogs: (
    keyId: string,
    offset?: number,
    options?: ConsoleRequestOptions,
  ) => Promise<void>;

  loadRuns: (
    view?: 'all' | 'review' | 'appeals',
    options?: ConsoleRequestOptions,
  ) => Promise<void>;
  loadRunDetail: (
    runNumber: string,
    options?: ConsoleRequestOptions,
  ) => Promise<RemoteRunRecordDto | null>;
  loadRunDrafts: (
    runNumber: string,
    options?: ConsoleRequestOptions,
  ) => Promise<void>;

  uploadInputFile: (
    file: File,
    purpose?: 'input' | 'appeal' | 'wf_table',
    options?: ConsoleRequestOptions,
  ) => Promise<{
    readonly ok: boolean;
    readonly fileId: string | null;
    readonly fileSummary: string | null;
    readonly errorText: string | null;
  }>;
  estimateSentiment: (
    productRef: string,
    reviewWindowDays: number,
    options?: ConsoleRequestOptions,
  ) => Promise<{
    readonly ok: boolean;
    readonly state: string | null;
    readonly estimatedReviews: number | null;
    readonly suggest90Days: boolean;
    readonly errorText: string | null;
  }>;
  requestQuote: (
    input: QuoteRequestInput,
    options?: ConsoleRequestOptions,
  ) => Promise<QuoteActionResult>;

  confirmQuoteIdempotent: (
    quoteCode: string,
    options?: ConsoleRequestOptions,
  ) => Promise<{
    readonly outcome: 'CONFIRMED' | 'UNKNOWN_PENDING_VERIFY' | 'REJECTED';
    readonly clientRequestId: string;
  }>;
  verifyPendingQuoteConfirm: (
    quoteCode: string,
    options?: ConsoleRequestOptions,
  ) => Promise<{
    readonly outcome: 'CONFIRMED' | 'UNKNOWN_PENDING_VERIFY' | 'REJECTED';
    readonly clientRequestId: string;
  }>;
  startRemoteRunIdempotent: (
    quoteCode: string,
    options?: ConsoleRequestOptions,
  ) => Promise<{
    readonly outcome: 'CONFIRMED' | 'UNKNOWN_PENDING_VERIFY' | 'REJECTED';
    readonly clientRequestId: string;
  }>;
  rejectQuote: (
    quoteCode: string,
    options?: ConsoleRequestOptions,
  ) => Promise<ApiActionResult>;

  applyRunStopAudit: (
    runNumber: string,
    audit: StopAndReleaseAuditInput,
  ) => void;
  runStop: (
    runNumber: string,
    options?: ConsoleRequestOptions,
  ) => Promise<ApiActionResult>;
  acceptRun: (
    runNumber: string,
    options?: ConsoleRequestOptions,
  ) => Promise<ApiActionResult>;
  addAppealMaterials: (
    runNumber: string,
    input: { readonly note?: string; readonly fileIds?: readonly string[] },
    options?: ConsoleRequestOptions,
  ) => Promise<ApiActionResult>;
  retryRun: (
    runNumber: string,
    lang?: 'zh' | 'en',
    options?: ConsoleRequestOptions,
  ) => Promise<QuoteActionResult>;
  submitAppeal: (
    runNumber: string,
    input: {
      readonly unitId?: string;
      readonly units?: readonly string[];
      readonly reason: string;
      readonly fileIds?: readonly string[];
    },
    options?: ConsoleRequestOptions,
  ) => Promise<ApiActionResult>;

  setMatterBindInput: (raw: string) => void;
  bindRunToMatterIdempotent: (
    runNumber: string,
    rawMatterRef: string,
    options?: ConsoleRequestOptions & {
      readonly startedByUserId?: string;
    },
  ) => Promise<{
    readonly ok: boolean;
    readonly phase: MutationPhase;
    readonly normalizedMatterRef: string | null;
    readonly errorCode: string | null;
    readonly clientRequestId: string | null;
  }>;
  verifyPendingMatterBind: (
    runNumber: string,
    normalizedMatterRef: string,
    options?: ConsoleRequestOptions,
  ) => Promise<{
    readonly outcome: 'CONFIRMED' | 'UNKNOWN_PENDING_VERIFY' | 'REJECTED';
    readonly clientRequestId: string;
  }>;

  setDeviceUserCode: (raw: string) => void;
  submitVerifyDeviceCode: (
    rawOverride?: string,
    options?: ConsoleRequestOptions,
  ) => Promise<ApiActionResult>;
  selectDeviceAccount: (
    accountId: string,
    options?: ConsoleRequestOptions,
  ) => Promise<{
    readonly allowed: boolean;
    readonly nextStep: DeviceAuthFlowStep;
    readonly errorCode: 'OWNER_REQUIRED' | string | null;
  }>;
  reopenDeviceAccounts: () => void;
  updateDeviceKeyDraft: (
    patch: Partial<Omit<DeviceKeyConfigInput, 'existingActiveKeyCount'>>,
  ) => void;
  submitConfirmDeviceAuth: (
    options?: ConsoleRequestOptions,
  ) => Promise<ApiActionResult>;
  submitDenyDeviceAuth: (
    options?: ConsoleRequestOptions,
  ) => Promise<ApiActionResult>;
  markDeviceCodeExpired: () => void;
  resetDeviceFlow: () => void;

  resetAllRuntimeConsoleState: () => void;
}
