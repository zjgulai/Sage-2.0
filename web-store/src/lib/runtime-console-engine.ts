export const MAX_INPUT_UPLOAD_BYTES = 21 * 1024 * 1024;
export const MAX_WF_TABLE_UPLOAD_BYTES = 10 * 1024 * 1024;
export const MAX_APPEAL_UPLOAD_BYTES = 5 * 1024 * 1024;
export const MAX_ACTIVE_API_KEYS = 20;
export const MAX_MONTHLY_BUDGET_CREDITS = 10_000_000;

export type UploadPurpose = 'input' | 'appeal' | 'wf_table';

export type UploadValidationResult =
  | { readonly valid: true; readonly maxBytes: number }
  | {
      readonly valid: false;
      readonly code:
        | 'FILE_EMPTY'
        | 'FILE_TOO_LARGE_21MB'
        | 'FILE_TOO_LARGE_10MB'
        | 'FILE_TOO_LARGE_5MB';
      readonly maxBytes: number;
      readonly messageZh: string;
      readonly messageEn: string;
    };

export function validateUploadFileSize(
  sizeBytes: number,
  purpose: UploadPurpose = 'input',
): UploadValidationResult {
  const maxBytes =
    purpose === 'appeal'
      ? MAX_APPEAL_UPLOAD_BYTES
      : purpose === 'wf_table'
        ? MAX_WF_TABLE_UPLOAD_BYTES
        : MAX_INPUT_UPLOAD_BYTES;
  if (!Number.isFinite(sizeBytes) || sizeBytes <= 0) {
    return {
      valid: false,
      code: 'FILE_EMPTY',
      maxBytes,
      messageZh: '上传文件不能为空，请选择有效的图片或业务资料文件。',
      messageEn: 'Uploaded file cannot be empty. Please select a valid asset file.',
    };
  }
  if (sizeBytes > maxBytes) {
    if (purpose === 'wf_table') {
      return {
        valid: false,
        code: 'FILE_TOO_LARGE_10MB',
        maxBytes,
        messageZh: '单张结构化表格文件不得超过 10 MB，请拆分或精简后再上传。',
        messageEn: 'Tabular file exceeds the 10 MB limit. Please split or reduce the file and retry.',
      };
    }
    const isInput = purpose === 'input';
    return {
      valid: false,
      code: isInput ? 'FILE_TOO_LARGE_21MB' : 'FILE_TOO_LARGE_5MB',
      maxBytes,
      messageZh: isInput
        ? '单次上传资料不得超过 21 MB，请压缩或拆分批次后再试。'
        : '申诉补充凭证单文件不得超过 5 MB，请裁剪后上传。',
      messageEn: isInput
        ? 'Input upload exceeds the 21 MB per-file limit. Compress or split into batches.'
        : 'Appeal attachment exceeds the 5 MB limit. Please resize and retry.',
    };
  }
  return { valid: true, maxBytes };
}

/* -------------------------------------------------------------------------- */
/* Dual-Fact Stop Execution vs. Credit Reservation Release Verification       */
/* -------------------------------------------------------------------------- */

export type ExecutionStopState =
  | 'running'
  | 'stop_requested'
  | 'stopped'
  | 'already_terminated';

export type ReservationReleaseState =
  | 'held'
  | 'reconciliation_pending'
  | 'released_zero_charge'
  | 'partially_settled_remainder_released';

export interface StopAndReleaseAuditInput {
  readonly execution_stop_state: ExecutionStopState;
  readonly reservation_release_state: ReservationReleaseState;
  readonly execution_stop_detail?: string;
  readonly reservation_id?: string;
  readonly reserved_credits: number;
  readonly settled_credits: number;
  readonly released_credits: number;
}

export interface StopAndReleaseViewEvaluation {
  readonly bannerTone: 'warning' | 'success' | 'neutral';
  readonly executionTone: 'warning' | 'success' | 'neutral';
  readonly releaseTone: 'warning' | 'success';
  readonly creditsRefundedConfirmed: boolean;
  readonly auditPreserved: true;
  readonly headlineZh: string;
  readonly headlineEn: string;
  readonly executionLabelZh: string;
  readonly executionLabelEn: string;
  readonly releaseLabelZh: string;
  readonly releaseLabelEn: string;
  readonly auditNoteZh: string;
  readonly auditNoteEn: string;
}

export function evaluateStopAndReleaseState(
  audit: StopAndReleaseAuditInput,
): StopAndReleaseViewEvaluation {
  const execMap: Record<
    ExecutionStopState,
    {
      readonly tone: 'warning' | 'success' | 'neutral';
      readonly zh: string;
      readonly en: string;
    }
  > = {
    running: {
      tone: 'neutral',
      zh: '执行引擎运行中',
      en: 'Execution engine running',
    },
    stop_requested: {
      tone: 'warning',
      zh: '已发送停止指令 · 等待引擎安全收尾',
      en: 'Stop requested · awaiting safe engine drain',
    },
    stopped: {
      tone: 'neutral',
      zh: '任务执行已终止',
      en: 'Execution terminated',
    },
    already_terminated: {
      tone: 'neutral',
      zh: '任务此前已处于终态',
      en: 'Run was already in terminal state',
    },
  };

  const isReleaseConfirmed =
    audit.reservation_release_state === 'released_zero_charge' ||
    audit.reservation_release_state === 'partially_settled_remainder_released';

  let releaseLabelZh = '';
  let releaseLabelEn = '';
  if (audit.reservation_release_state === 'held') {
    releaseLabelZh = '预留额度仍处于冻结占用（待停止收尾后核销解冻）';
    releaseLabelEn = 'Reserved credits still held pending engine stop completion';
  } else if (audit.reservation_release_state === 'reconciliation_pending') {
    releaseLabelZh = '预留额度待账本对账确认（对账完成前不计为可用余额）';
    releaseLabelEn = 'Reserved credits awaiting ledger reconciliation confirmation';
  } else if (audit.reservation_release_state === 'released_zero_charge') {
    releaseLabelZh = '未产生成果单元 · 预留额度已解冻释放（0 credit 实扣）';
    releaseLabelEn = 'Zero billable units · reserved credits released (0 credit charged)';
  } else {
    releaseLabelZh = '已完成单元按实结算 · 剩余预留额度已解冻释放';
    releaseLabelEn = 'Completed units settled · remaining reservation released';
  }

  let headlineZh = '';
  let headlineEn = '';
  let bannerTone: 'warning' | 'success' | 'neutral' = 'warning';

  if (!isReleaseConfirmed) {
    bannerTone = 'warning';
    if (audit.reservation_release_state === 'reconciliation_pending') {
      headlineZh = '任务已停止 · 预留额度待账本对账确认';
      headlineEn = 'Task stopped · reserved credits awaiting ledger reconciliation';
    } else {
      headlineZh = '停止指令受理中 · 预留额度尚未解冻';
      headlineEn = 'Stop request accepted · reserved credits still held';
    }
  } else {
    bannerTone = 'success';
    headlineZh = '任务停止与预留额度解冻均已分步核验完成';
    headlineEn = 'Both execution stop and reservation release independently verified';
  }

  const execInfo = execMap[audit.execution_stop_state];

  return {
    bannerTone,
    executionTone: execInfo.tone,
    releaseTone: isReleaseConfirmed ? 'success' : 'warning',
    creditsRefundedConfirmed: isReleaseConfirmed,
    auditPreserved: true,
    headlineZh,
    headlineEn,
    executionLabelZh: execInfo.zh,
    executionLabelEn: execInfo.en,
    releaseLabelZh,
    releaseLabelEn,
    auditNoteZh: '停止运行与额度解冻分步独立核验，全链路运行审计记录永久保留、不予抹除。',
    auditNoteEn:
      'Stop requests and credit release are verified as separate facts; immutable audit logs are never erased.',
  };
}

/* -------------------------------------------------------------------------- */
/* Outbound Draft Review Gate (Copy / Export Blocked Unless reviewed_ready)   */
/* -------------------------------------------------------------------------- */

export type OutboundDraftState =
  | 'drafting'
  | 'lvh_reviewing'
  | 'reviewed_ready'
  | 'rejected';

export interface OutboundDraftItem {
  readonly id: string;
  readonly titleZh: string;
  readonly titleEn: string;
  readonly contentZh: string;
  readonly contentEn: string;
  readonly state: OutboundDraftState;
}

export function canExportOrCopyDraft(state: OutboundDraftState): boolean {
  return state === 'reviewed_ready';
}

export async function guardDraftClipboardAction(
  draft: OutboundDraftItem,
  locale: 'zh' | 'en',
  writeClipboard: (text: string) => Promise<void> | void,
): Promise<{
  readonly copied: boolean;
  readonly blockedReason: 'DRAFT_REVIEW_NOT_READY' | null;
}> {
  if (!canExportOrCopyDraft(draft.state)) {
    return {
      copied: false,
      blockedReason: 'DRAFT_REVIEW_NOT_READY',
    };
  }
  const text = locale === 'en' ? draft.contentEn : draft.contentZh;
  await writeClipboard(text);
  return {
    copied: true,
    blockedReason: null,
  };
}

/* -------------------------------------------------------------------------- */
/* Post-Delivery Cross-Product Matter Reference Binding (#M-204)              */
/* -------------------------------------------------------------------------- */

const STRICT_MATTER_BIND_REGEX = /^#?M-(\d{3,8})$/i;
const AMAZON_ASIN_PATTERN = /\bB0[A-Z0-9]{8}\b/i;

export type MatterBindValidationResult =
  | {
      readonly valid: true;
      readonly normalizedMatterRef: string;
    }
  | {
      readonly valid: false;
      readonly code:
        | 'MATTER_REF_EMPTY'
        | 'MATTER_REF_CONTAINS_ASIN_OR_PII'
        | 'INVALID_MATTER_REF';
      readonly messageZh: string;
      readonly messageEn: string;
    };

export function validateMatterBindRef(rawInput: string): MatterBindValidationResult {
  const trimmed = rawInput.trim();
  if (!trimmed) {
    return {
      valid: false,
      code: 'MATTER_REF_EMPTY',
      messageZh: '请输入已获准的 Sage 事项编号（格式如 M-204 或 #M-204）。',
      messageEn: 'Enter an approved Sage matter reference (e.g. M-204 or #M-204).',
    };
  }
  if (AMAZON_ASIN_PATTERN.test(trimmed)) {
    return {
      valid: false,
      code: 'MATTER_REF_CONTAINS_ASIN_OR_PII',
      messageZh: '严禁传入商品 ASIN 或私有商品标识，仅允许填写获准事项短编号（如 #M-204）。',
      messageEn:
        'Product ASINs and private identifiers are prohibited. Only short matter IDs like #M-204 are accepted.',
    };
  }
  const match = STRICT_MATTER_BIND_REGEX.exec(trimmed);
  if (!match || !match[1]) {
    return {
      valid: false,
      code: 'INVALID_MATTER_REF',
      messageZh:
        '事项编号格式无效：仅接受 #M-三位至八位数字（如 M-204），禁止附带自由长文本或事项正文。',
      messageEn:
        'Invalid matter format: only #M-<3-8 digits> (e.g. M-204) is accepted; free-form text is rejected.',
    };
  }
  return {
    valid: true,
    normalizedMatterRef: `#M-${match[1]}`,
  };
}

export interface MatterBindingRecord {
  readonly run_id: string;
  readonly matter_ref: string;
  readonly execution_context: 'matter_linked';
  readonly re_executed: false;
  readonly additional_credits_charged: 0;
  readonly requires_independent_recipient_acceptance: true;
  readonly recipient_acceptance_state:
    | 'pending_independent_recipient'
    | 'accepted_by_recipient'
    | 'rejected_by_recipient';
  readonly started_by_user_id: string;
  readonly bound_at: string;
}

export function createDeterministicMatterBinding(
  runId: string,
  normalizedMatterRef: string,
  startedByUserId: string,
  nowIso = new Date().toISOString(),
): MatterBindingRecord {
  return {
    run_id: runId,
    matter_ref: normalizedMatterRef,
    execution_context: 'matter_linked',
    re_executed: false,
    additional_credits_charged: 0,
    requires_independent_recipient_acceptance: true,
    recipient_acceptance_state: 'pending_independent_recipient',
    started_by_user_id: startedByUserId,
    bound_at: nowIso,
  };
}

export function canActorAcceptBoundMatter(
  startedByUserId: string,
  actorUserId: string,
): {
  readonly allowed: boolean;
  readonly errorCode: 'INDEPENDENT_RECIPIENT_REQUIRED' | null;
} {
  if (!actorUserId || startedByUserId === actorUserId) {
    return {
      allowed: false,
      errorCode: 'INDEPENDENT_RECIPIENT_REQUIRED',
    };
  }
  return {
    allowed: true,
    errorCode: null,
  };
}

/* -------------------------------------------------------------------------- */
/* RFC 8628 Device Code 4-Step / 7-State Machine & Read-Only Ceiling Guard    */
/* -------------------------------------------------------------------------- */

export type DeviceAuthFlowStep =
  | 'verify_code'
  | 'select_account'
  | 'blocked_non_owner'
  | 'configure_key'
  | 'approved'
  | 'denied'
  | 'expired';

export interface DeviceCandidateAccount {
  readonly id: string;
  readonly nameZh: string;
  readonly nameEn: string;
  readonly kind: 'personal' | 'business';
  readonly role: 'owner' | 'billing_admin' | 'member';
  readonly activeKeysCount: number;
}

export interface DeviceSecurityGuardrailContract {
  readonly actionCeilingTier: 'L0_L1_READ_ONLY_AND_REVIEW';
  readonly grantsExternalStoreWrite: false;
  readonly subjectToEnterpriseInstantRevocation: true;
  readonly badgeZh: string;
  readonly badgeEn: string;
}

export const MANDATORY_DEVICE_SECURITY_GUARDRAIL: DeviceSecurityGuardrailContract =
  Object.freeze({
    actionCeilingTier: 'L0_L1_READ_ONLY_AND_REVIEW',
    grantsExternalStoreWrite: false,
    subjectToEnterpriseInstantRevocation: true,
    badgeZh:
      'L0–L1 只读与审核封顶 · 不授予外部电商店铺写权限 · 受企业授权即时撤权约束',
    badgeEn:
      'L0–L1 Read-Only & Audit Ceiling · Zero External Store Write Access · Subject to Instant Enterprise Revocation',
  });

const DEVICE_CODE_CLEAN_REGEX = /^[A-Z0-9]{4}-[A-Z0-9]{4}$/;

export function normalizeDeviceUserCode(raw: string): {
  readonly valid: boolean;
  readonly formatted: string;
} {
  const alnum = raw.toUpperCase().replace(/[^A-Z0-9]/g, '');
  if (alnum.length === 8) {
    const formatted = `${alnum.slice(0, 4)}-${alnum.slice(4, 8)}`;
    return { valid: DEVICE_CODE_CLEAN_REGEX.test(formatted), formatted };
  }
  const trimmed = raw.trim().toUpperCase();
  return {
    valid: DEVICE_CODE_CLEAN_REGEX.test(trimmed),
    formatted: trimmed,
  };
}

export function evaluateDeviceAccountSelection(
  account: DeviceCandidateAccount,
): {
  readonly nextStep: 'configure_key' | 'blocked_non_owner';
  readonly allowed: boolean;
  readonly errorCode: 'OWNER_REQUIRED' | null;
  readonly guardrail: DeviceSecurityGuardrailContract;
} {
  if (account.kind === 'business' && account.role !== 'owner') {
    return {
      nextStep: 'blocked_non_owner',
      allowed: false,
      errorCode: 'OWNER_REQUIRED',
      guardrail: MANDATORY_DEVICE_SECURITY_GUARDRAIL,
    };
  }
  return {
    nextStep: 'configure_key',
    allowed: true,
    errorCode: null,
    guardrail: MANDATORY_DEVICE_SECURITY_GUARDRAIL,
  };
}

export interface DeviceKeyConfigInput {
  readonly keyName: string;
  readonly perRunCap: number;
  readonly monthlyBudget: number;
  readonly ttlDays: 90 | 180 | 365;
  readonly selectedWorkflows: readonly string[];
  readonly existingActiveKeyCount: number;
  readonly replaceKeyId?: string | null;
}

export type DeviceKeyConfigValidation =
  | {
      readonly valid: true;
      readonly guardrail: DeviceSecurityGuardrailContract;
    }
  | {
      readonly valid: false;
      readonly code:
        | 'KEY_NAME_REQUIRED'
        | 'BUDGET_OUT_OF_RANGE'
        | 'PER_RUN_CAP_EXCEEDS_MONTHLY_BUDGET'
        | 'INVALID_TTL_DAYS'
        | 'WORKFLOW_SCOPE_EMPTY'
        | 'KEY_LIMIT_REPLACE_REQUIRED';
      readonly messageZh: string;
      readonly messageEn: string;
    };

export function validateDeviceKeyConfig(
  input: DeviceKeyConfigInput,
): DeviceKeyConfigValidation {
  if (!input.keyName.trim()) {
    return {
      valid: false,
      code: 'KEY_NAME_REQUIRED',
      messageZh: '请填写 API Key 标识名称（例如：Mac 终端 Claude Code 只读连接）。',
      messageEn: 'Please provide an API Key name.',
    };
  }
  if (
    !Number.isInteger(input.perRunCap) ||
    !Number.isInteger(input.monthlyBudget) ||
    input.perRunCap < 1 ||
    input.monthlyBudget < 1 ||
    input.monthlyBudget > MAX_MONTHLY_BUDGET_CREDITS
  ) {
    return {
      valid: false,
      code: 'BUDGET_OUT_OF_RANGE',
      messageZh: '单次上限与月度配额须为 1 至 10,000,000 之间的正整数 credits。',
      messageEn:
        'Per-run cap and monthly budget must be integers between 1 and 10,000,000 credits.',
    };
  }
  if (input.perRunCap > input.monthlyBudget) {
    return {
      valid: false,
      code: 'PER_RUN_CAP_EXCEEDS_MONTHLY_BUDGET',
      messageZh: '单次运行上限不得大于月度总预算配额，请调低单次上限或提高月预算。',
      messageEn: 'Per-run cap cannot exceed monthly budget quota.',
    };
  }
  if (![90, 180, 365].includes(input.ttlDays)) {
    return {
      valid: false,
      code: 'INVALID_TTL_DAYS',
      messageZh: 'Key 有效期仅支持 90 天、180 天或 365 天。',
      messageEn: 'Key validity must be 90, 180, or 365 days.',
    };
  }
  if (input.selectedWorkflows.length === 0) {
    return {
      valid: false,
      code: 'WORKFLOW_SCOPE_EMPTY',
      messageZh: '请至少勾选 1 项允许调用的已上架/内测只读能力。',
      messageEn: 'Select at least one runnable or beta read-only workflow.',
    };
  }
  if (input.existingActiveKeyCount >= MAX_ACTIVE_API_KEYS && !input.replaceKeyId) {
    return {
      valid: false,
      code: 'KEY_LIMIT_REPLACE_REQUIRED',
      messageZh:
        '当前账户活跃 Key 已达 20 把上限，请选择一把旧 Key 进行轮换替换（旧 Key 享 24h 宽限期）。',
      messageEn:
        'Account reached the 20 active keys limit. Select an existing key to rotate (24h grace period).',
    };
  }
  return {
    valid: true,
    guardrail: MANDATORY_DEVICE_SECURITY_GUARDRAIL,
  };
}

/* -------------------------------------------------------------------------- */
/* Console Entity Naming & Unauthenticated/Empty Zero-Fake-Balance Resolver   */
/* -------------------------------------------------------------------------- */

export const CANONICAL_ENTERPRISE_DISPLAY_ZH = '众妙之门 · 企业';
export const CANONICAL_ENTERPRISE_DISPLAY_EN = 'Zhongmiao Gate · Enterprise';

export interface LiveFundingSnapshot {
  readonly available: number;
  readonly reserved?: number;
  readonly monthlyBudgetCap?: number;
  readonly monthCharged?: number;
  readonly accountName?: string;
  readonly accountKind?: 'personal' | 'business';
  readonly role?: 'owner' | 'billing_admin' | 'member';
}

export interface ConsoleBalancePresentation {
  readonly state: 'authenticated_live' | 'unauthenticated_guest' | 'empty_unverified';
  readonly showNumericBalances: boolean;
  readonly entityBadgeZh: string;
  readonly entityBadgeEn: string;
  readonly availableCredits: number | null;
  readonly reservedCredits: number | null;
  readonly monthlyBudgetCap: number | null;
  readonly monthChargedCredits: number | null;
}

export function resolveConsoleBalanceView(params: {
  readonly authenticated: boolean;
  readonly liveFunding: LiveFundingSnapshot | null;
}): ConsoleBalancePresentation {
  if (!params.authenticated) {
    return {
      state: 'unauthenticated_guest',
      showNumericBalances: false,
      entityBadgeZh: '未登录访客 · 账本待核验',
      entityBadgeEn: 'Unauthenticated Guest · Ledger Unverified',
      availableCredits: null,
      reservedCredits: null,
      monthlyBudgetCap: null,
      monthChargedCredits: null,
    };
  }
  if (!params.liveFunding) {
    return {
      state: 'empty_unverified',
      showNumericBalances: false,
      entityBadgeZh: CANONICAL_ENTERPRISE_DISPLAY_ZH,
      entityBadgeEn: CANONICAL_ENTERPRISE_DISPLAY_EN,
      availableCredits: null,
      reservedCredits: null,
      monthlyBudgetCap: null,
      monthChargedCredits: null,
    };
  }

  const isBusiness = (params.liveFunding.accountKind ?? 'business') === 'business';
  const rawName = (params.liveFunding.accountName ?? '').trim();
  const entityBadgeZh = isBusiness
    ? rawName && !rawName.includes('众妙之门')
      ? `${rawName} · 企业`
      : CANONICAL_ENTERPRISE_DISPLAY_ZH
    : rawName
      ? `${rawName} · 个人`
      : '个人独立主体 · 个人';

  const entityBadgeEn = isBusiness
    ? CANONICAL_ENTERPRISE_DISPLAY_EN
    : 'Personal Billing Subject';

  return {
    state: 'authenticated_live',
    showNumericBalances: true,
    entityBadgeZh,
    entityBadgeEn,
    availableCredits: params.liveFunding.available,
    reservedCredits: params.liveFunding.reserved ?? 0,
    monthlyBudgetCap: params.liveFunding.monthlyBudgetCap ?? null,
    monthChargedCredits: params.liveFunding.monthCharged ?? 0,
  };
}

export function inspectStorageForPlaintextApiKey(
  storages: readonly Pick<Storage, 'length' | 'key' | 'getItem'>[],
): number {
  let leakedCount = 0;
  for (const storage of storages) {
    for (let i = 0; i < storage.length; i += 1) {
      const k = storage.key(i);
      if (!k) continue;
      const val = storage.getItem(k) ?? '';
      if (/sk-sage-[a-zA-Z0-9_-]{8,}/.test(val)) {
        leakedCount += 1;
      }
    }
  }
  return leakedCount;
}
