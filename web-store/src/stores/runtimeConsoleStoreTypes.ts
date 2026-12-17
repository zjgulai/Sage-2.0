import type { MutationPhase, StoreRequestOptions } from '../lib/api-client.ts';
import {
  DEMO_API_KEYS,
  SYNTHETIC_REMOTE_RUNS,
  type ConsoleApiKeyItemDto,
  type RemoteRunRecordDto,
} from '../lib/runtime-console-data.ts';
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

export interface ActiveQuoteDraftDto {
  readonly quoteCode: string;
  readonly workflowSlug: string;
  readonly units: number;
  readonly unitPrice: number;
  readonly trialUnits: number;
  readonly paidUnits: number;
  readonly maxCredits: number;
  readonly expiresInMinutes: number;
  readonly needsOwnerConfirm: boolean;
}

export const INITIAL_QUOTE: ActiveQuoteDraftDto = {
  quoteCode: 'Q20261218A1',
  workflowSlug: 'content-review',
  units: 4,
  unitPrice: 15,
  trialUnits: 2,
  paidUnits: 2,
  maxCredits: 30,
  expiresInMinutes: 30,
  needsOwnerConfirm: false,
};

export const INITIAL_DEVICE_KEY_DRAFT: Omit<
  DeviceKeyConfigInput,
  'existingActiveKeyCount'
> = {
  keyName: 'Mac 终端只读能力密钥',
  perRunCap: 150,
  monthlyBudget: 2000,
  ttlDays: 180,
  selectedWorkflows: ['content-review', 'user-sentiment-analysis'],
  replaceKeyId: null,
};

export interface RuntimeConsoleDataSlices {
  readonly wizardStep: WizardStepNumber;
  readonly selectedWorkflowSlug: string;
  readonly activeQuote: ActiveQuoteDraftDto;
  readonly runs: readonly RemoteRunRecordDto[];
  readonly activeRunNumber: string;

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
  readonly selectedDeviceAccountId: string;
  readonly deviceAccountBlockCode: 'OWNER_REQUIRED' | null;
  readonly deviceKeyDraft: Omit<DeviceKeyConfigInput, 'existingActiveKeyCount'>;
  readonly deviceKeyValidationError: string | null;
  readonly deviceGuardrail: DeviceSecurityGuardrailContract;

  readonly usageGroupTab: UsageGroupTabKey;
  readonly apiKeys: readonly ConsoleApiKeyItemDto[];
  readonly isCreateKeyDrawerOpen: boolean;
  readonly ephemeralPlaintextKey: string | null;
  readonly createKeyError: string | null;
  readonly activeCallLogKeyId: string | null;
}

export function createInitialRuntimeConsoleData(): RuntimeConsoleDataSlices {
  return {
    wizardStep: 1,
    selectedWorkflowSlug: 'content-review',
    activeQuote: INITIAL_QUOTE,
    runs: SYNTHETIC_REMOTE_RUNS,
    activeRunNumber: 'R2026121801',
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
    deviceUserCode: 'HKQT-7342',
    deviceCodeError: null,
    selectedDeviceAccountId: 'acct-ent-zhongmiao-owner',
    deviceAccountBlockCode: null,
    deviceKeyDraft: INITIAL_DEVICE_KEY_DRAFT,
    deviceKeyValidationError: null,
    deviceGuardrail: MANDATORY_DEVICE_SECURITY_GUARDRAIL,
    usageGroupTab: 'source',
    apiKeys: DEMO_API_KEYS,
    isCreateKeyDrawerOpen: false,
    ephemeralPlaintextKey: null,
    createKeyError: null,
    activeCallLogKeyId: null,
  };
}

export interface RuntimeConsoleStoreState extends RuntimeConsoleDataSlices {
  setWizardStep: (step: WizardStepNumber) => void;
  setSelectedWorkflowSlug: (slug: string) => void;
  setActiveRunNumber: (runNumber: string) => void;
  setActiveQuote: (quote: ActiveQuoteDraftDto) => void;

  confirmQuoteIdempotent: (
    quoteCode: string,
    options?: Pick<StoreRequestOptions, 'fetchImpl' | 'timeoutMs'>,
  ) => Promise<{
    readonly outcome: 'CONFIRMED' | 'UNKNOWN_PENDING_VERIFY' | 'REJECTED';
    readonly clientRequestId: string;
  }>;
  verifyPendingQuoteConfirm: (
    quoteCode: string,
    options?: Pick<StoreRequestOptions, 'fetchImpl' | 'timeoutMs'>,
  ) => Promise<{
    readonly outcome: 'CONFIRMED' | 'UNKNOWN_PENDING_VERIFY' | 'REJECTED';
    readonly clientRequestId: string;
  }>;
  startRemoteRunIdempotent: (
    quoteCode: string,
    options?: Pick<StoreRequestOptions, 'fetchImpl' | 'timeoutMs'>,
  ) => Promise<{
    readonly outcome: 'CONFIRMED' | 'UNKNOWN_PENDING_VERIFY' | 'REJECTED';
    readonly clientRequestId: string;
  }>;

  applyRunStopAudit: (runNumber: string, audit: StopAndReleaseAuditInput) => void;
  markRunAcceptedLocal: (runNumber: string) => void;
  markRunAppealOpenLocal: (runNumber: string) => void;
  incrementAppealMaterialCountLocal: (runNumber: string) => void;

  setMatterBindInput: (raw: string) => void;
  bindRunToMatterIdempotent: (
    runNumber: string,
    rawMatterRef: string,
    options?: Pick<StoreRequestOptions, 'fetchImpl' | 'timeoutMs'> & {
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
    options?: Pick<StoreRequestOptions, 'fetchImpl' | 'timeoutMs'>,
  ) => Promise<{
    readonly outcome: 'CONFIRMED' | 'UNKNOWN_PENDING_VERIFY' | 'REJECTED';
    readonly clientRequestId: string;
  }>;

  setDeviceUserCode: (raw: string) => void;
  submitVerifyDeviceCode: (rawOverride?: string) => boolean;
  selectDeviceAccount: (accountId: string) => {
    readonly allowed: boolean;
    readonly nextStep: DeviceAuthFlowStep;
    readonly errorCode: 'OWNER_REQUIRED' | null;
  };
  updateDeviceKeyDraft: (
    patch: Partial<Omit<DeviceKeyConfigInput, 'existingActiveKeyCount'>>,
  ) => void;
  submitConfirmDeviceAuth: () => {
    readonly ok: boolean;
    readonly errorCode: string | null;
  };
  submitDenyDeviceAuth: () => void;
  markDeviceCodeExpired: () => void;
  resetDeviceFlow: () => void;

  setUsageGroupTab: (tab: UsageGroupTabKey) => void;
  openCreateKeyDrawer: () => void;
  closeCreateKeyDrawer: () => void;
  createConsoleApiKey: (input: DeviceKeyConfigInput) => {
    readonly ok: boolean;
    readonly errorCode: string | null;
    readonly oneTimeSecret: string | null;
  };
  rotateConsoleApiKey: (keyId: string) => void;
  revokeConsoleApiKey: (keyId: string) => void;
  setActiveCallLogKeyId: (keyId: string | null) => void;
  resetAllRuntimeConsoleState: () => void;
}
