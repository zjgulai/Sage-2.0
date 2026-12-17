import type { Locale } from './i18n.ts';
import type { AssetKind } from './static-slugs.ts';

// ================= 1. OWNED: 7-DIMENSION GATE DIAGNOSTIC & REMEDIATION =================

export type OwnedGateDimensionKey =
  | 'mounted'
  | 'observable'
  | 'enabled'
  | 'approved'
  | 'version_compatible'
  | 'auth_valid'
  | 'available';

export type GateCheckState = 'passed' | 'blocked' | 'pending' | 'unknown';

export type OwnerRoleBadgeKey =
  | 'enterprise_admin'
  | 'independent_reviewer'
  | 'business_owner';

export type RemediationActionKind =
  | 'create_supplement_plan'
  | 'copy_urge_summary'
  | 'degrade_manual_trial';

export interface RemediationTriad {
  readonly plainReasonZh: string;
  readonly plainReasonEn: string;
  readonly ownerRole: OwnerRoleBadgeKey;
  readonly ownerRoleLabelZh: string;
  readonly ownerRoleLabelEn: string;
  readonly actionKind: RemediationActionKind;
  readonly actionLabelZh: string;
  readonly actionLabelEn: string;
  readonly targetRoute: string | null;
  readonly urgeSummaryZh: string | null;
  readonly urgeSummaryEn: string | null;
}

export interface OwnedSevenGateInput {
  readonly dimension: Exclude<OwnedGateDimensionKey, 'available'>;
  readonly state: GateCheckState;
  readonly customReasonZh?: string;
  readonly customReasonEn?: string;
}

export interface EvaluatedSevenGateItem {
  readonly dimension: OwnedGateDimensionKey;
  readonly order: number;
  readonly labelZh: string;
  readonly labelEn: string;
  readonly state: GateCheckState;
  readonly remediation: RemediationTriad | null;
}

export interface EvaluatedSevenGateReport {
  readonly isOverallAvailable: boolean;
  readonly gates: readonly EvaluatedSevenGateItem[];
  readonly nonPassedCount: number;
}

const GATE_LABELS: Readonly<
  Record<OwnedGateDimensionKey, { readonly order: number; readonly zh: string; readonly en: string }>
> = {
  mounted: { order: 1, zh: '已挂载', en: 'Mounted' },
  observable: { order: 2, zh: '可观测', en: 'Observable' },
  enabled: { order: 3, zh: '已启用', en: 'Enabled' },
  approved: { order: 4, zh: '已获批', en: 'Approved' },
  version_compatible: { order: 5, zh: '版本兼容', en: 'Version Compatible' },
  auth_valid: { order: 6, zh: '授权有效', en: 'Auth Valid' },
  available: { order: 7, zh: '当前可用', en: 'Currently Available' },
};

function buildRemediationForDimension(
  slug: string,
  capabilityNameZh: string,
  capabilityNameEn: string,
  dim: Exclude<OwnedGateDimensionKey, 'available'>,
  state: Exclude<GateCheckState, 'passed'>,
  customReasonZh?: string,
  customReasonEn?: string,
): RemediationTriad {
  if (dim === 'mounted' || dim === 'version_compatible') {
    return {
      plainReasonZh:
        customReasonZh ??
        (dim === 'mounted'
          ? '目标桌面工作区尚未回传有效的宿主装配回执，网页端不会伪造已挂载状态。'
          : '工作区固定版本与最新标准契约存在代际差异，需重签接入快照对齐。'),
      plainReasonEn:
        customReasonEn ??
        (dim === 'mounted'
          ? 'Target desktop workspace has not returned a verified host mount receipt yet.'
          : 'Pinned workspace version diverges from current contract baseline; re-issue Access Plan.'),
      ownerRole: 'enterprise_admin',
      ownerRoleLabelZh: '企业主管理员',
      ownerRoleLabelEn: 'Enterprise Primary Admin',
      actionKind: 'create_supplement_plan',
      actionLabelZh: '生成补充接入计划',
      actionLabelEn: 'Generate Supplement Access Plan',
      targetRoute: `/access/?slug=${encodeURIComponent(slug)}`,
      urgeSummaryZh: null,
      urgeSummaryEn: null,
    };
  }

  if (dim === 'approved' || dim === 'observable') {
    const role: OwnerRoleBadgeKey =
      dim === 'approved' ? 'independent_reviewer' : 'business_owner';
    return {
      plainReasonZh:
        customReasonZh ??
        (dim === 'approved'
          ? '该能力输出关联正式经营事项，正等待独立复核人完成前置审批确认。'
          : '宿主运行健康心跳超时或处于未知待核验态，需提醒主责人刷新宿主回执。'),
      plainReasonEn:
        customReasonEn ??
        (dim === 'approved'
          ? 'Awaiting sign-off from an independent reviewer before matter-linked dispatch.'
          : 'Host observability heartbeat is pending or unverified; ping owner to sync host.'),
      ownerRole: role,
      ownerRoleLabelZh: role === 'independent_reviewer' ? '独立复核人' : '经营主责',
      ownerRoleLabelEn:
        role === 'independent_reviewer' ? 'Independent Reviewer' : 'Business Lead',
      actionKind: 'copy_urge_summary',
      actionLabelZh: '复制催办摘要',
      actionLabelEn: 'Copy Follow-Up Summary',
      targetRoute: null,
      urgeSummaryZh: `【能力门禁待办】请协助核验能力「${capabilityNameZh} (${slug})」的${GATE_LABELS[dim].zh}门禁（当前状态：${state}），核验通过后方可派发正式运行。`,
      urgeSummaryEn: `[Capability Gate Action] Please verify "${capabilityNameEn} (${slug})" gate "${GATE_LABELS[dim].en}" (current: ${state}) to unlock formal execution.`,
    };
  }

  // dim === 'enabled' || dim === 'auth_valid'
  return {
    plainReasonZh:
      customReasonZh ??
      (dim === 'auth_valid'
        ? '只读数据源授权已撤回或过期（授权撤回即时生效），在恢复授权前可降级使用手动上传样本试跑。'
        : '桌面自动化触发开关处于关闭保护态，可先在网页端以免连接器手动上传模式单次试跑。'),
    plainReasonEn:
      customReasonEn ??
      (dim === 'auth_valid'
        ? 'Read-only data authorization was revoked or expired (revocation takes effect immediately); fall back to manual file upload trial.'
        : 'Workspace trigger is disabled; run a standalone manual upload trial without connectors.'),
    ownerRole: dim === 'auth_valid' ? 'enterprise_admin' : 'business_owner',
    ownerRoleLabelZh: dim === 'auth_valid' ? '企业主管理员' : '经营主责',
    ownerRoleLabelEn:
      dim === 'auth_valid' ? 'Enterprise Primary Admin' : 'Business Lead',
    actionKind: 'degrade_manual_trial',
    actionLabelZh: '降级为免连接器手动上传试跑',
    actionLabelEn: 'Fallback to Connector-Free Manual Trial',
    targetRoute: `/trial/?slug=${encodeURIComponent(slug)}&mode=manual_upload`,
    urgeSummaryZh: null,
    urgeSummaryEn: null,
  };
}

/**
 * Evaluates 7 readiness gates for an adopted capability.
 * STRICT INVARIANT: If ANY of the 6 prerequisite gates is not 'passed',
 * `isOverallAvailable` MUST be false and the 7th gate (`available`) is locked to 'blocked'.
 */
export function evaluateOwnedSevenGates(
  slug: string,
  capabilityNameZh: string,
  capabilityNameEn: string,
  sixGates: readonly OwnedSevenGateInput[],
): EvaluatedSevenGateReport {
  const orderedKeys: readonly Exclude<OwnedGateDimensionKey, 'available'>[] = [
    'mounted',
    'observable',
    'enabled',
    'approved',
    'version_compatible',
    'auth_valid',
  ];

  const evaluatedSix: EvaluatedSevenGateItem[] = orderedKeys.map((dimKey) => {
    const found = sixGates.find((g) => g.dimension === dimKey);
    const state: GateCheckState = found?.state ?? 'unknown';
    const meta = GATE_LABELS[dimKey];
    const remediation =
      state === 'passed'
        ? null
        : buildRemediationForDimension(
            slug,
            capabilityNameZh,
            capabilityNameEn,
            dimKey,
            state,
            found?.customReasonZh,
            found?.customReasonEn,
          );
    return {
      dimension: dimKey,
      order: meta.order,
      labelZh: meta.zh,
      labelEn: meta.en,
      state,
      remediation,
    };
  });

  const nonPassed = evaluatedSix.filter((g) => g.state !== 'passed');
  const isOverallAvailable = nonPassed.length === 0;

  const seventhGate: EvaluatedSevenGateItem = {
    dimension: 'available',
    order: 7,
    labelZh: GATE_LABELS.available.zh,
    labelEn: GATE_LABELS.available.en,
    state: isOverallAvailable ? 'passed' : 'blocked',
    remediation: isOverallAvailable
      ? null
      : {
          plainReasonZh: `前置门禁尚有 ${nonPassed.length} 项未通过，整套方案暂不可派发正式运行。`,
          plainReasonEn: `${nonPassed.length} prerequisite gate(s) not yet passed; formal dispatch remains locked.`,
          ownerRole: nonPassed[0]?.remediation?.ownerRole ?? 'business_owner',
          ownerRoleLabelZh:
            nonPassed[0]?.remediation?.ownerRoleLabelZh ?? '经营主责',
          ownerRoleLabelEn:
            nonPassed[0]?.remediation?.ownerRoleLabelEn ?? 'Business Lead',
          actionKind:
            nonPassed[0]?.remediation?.actionKind ?? 'create_supplement_plan',
          actionLabelZh:
            nonPassed[0]?.remediation?.actionLabelZh ?? '生成补充接入计划',
          actionLabelEn:
            nonPassed[0]?.remediation?.actionLabelEn ??
            'Generate Supplement Access Plan',
          targetRoute:
            nonPassed[0]?.remediation?.targetRoute ??
            `/access/?slug=${encodeURIComponent(slug)}`,
          urgeSummaryZh: nonPassed[0]?.remediation?.urgeSummaryZh ?? null,
          urgeSummaryEn: nonPassed[0]?.remediation?.urgeSummaryEn ?? null,
        },
  };

  return {
    isOverallAvailable,
    gates: [...evaluatedSix, seventhGate],
    nonPassedCount: isOverallAvailable ? 0 : nonPassed.length,
  };
}

// ================= 2. ACCESS PLAN & HOST RECEIPT FOUR-STATE AGGREGATOR =================

export type HostReceiptItemState = 'succeeded' | 'failed' | 'pending' | 'unknown';

export type HostReceiptOverallState =
  | 'succeeded'
  | 'failed'
  | 'pending'
  | 'unknown'
  | 'partial_blocked';

export interface HostReceiptComponentItem {
  readonly slug: string;
  readonly assetKind: AssetKind;
  readonly nameZh: string;
  readonly nameEn: string;
  readonly state: HostReceiptItemState;
  readonly retainedSafe: boolean;
  readonly reasonCode: string;
  readonly messageZh: string;
  readonly messageEn: string;
}

export interface AggregatedHostReceiptResult {
  readonly overallState: HostReceiptOverallState;
  readonly canDispatchFullSolution: boolean;
  readonly retainedSafeCount: number;
  readonly blockedOrPendingCount: number;
  readonly partialRetentionNoticeZh: string | null;
  readonly partialRetentionNoticeEn: string | null;
}

/**
 * Aggregates per-component host receipts reported exclusively by the desktop host.
 * STRICT INVARIANT:
 * - Store never self-signs 'succeeded' (empty / unreceived items -> 'unknown').
 * - Partial success with retainSafeComponents=true locks `overallState` to 'partial_blocked'
 *   and keeps `canDispatchFullSolution = false`.
 */
export function aggregateHostAccessReceipt(
  items: readonly HostReceiptComponentItem[],
  retainSafeComponents: boolean,
): AggregatedHostReceiptResult {
  if (items.length === 0) {
    return {
      overallState: 'unknown',
      canDispatchFullSolution: false,
      retainedSafeCount: 0,
      blockedOrPendingCount: 0,
      partialRetentionNoticeZh: null,
      partialRetentionNoticeEn: null,
    };
  }

  const succeededItems = items.filter((i) => i.state === 'succeeded');
  const failedItems = items.filter((i) => i.state === 'failed');
  const pendingItems = items.filter((i) => i.state === 'pending');
  const nonSucceededCount = items.length - succeededItems.length;

  if (succeededItems.length === items.length) {
    return {
      overallState: 'succeeded',
      canDispatchFullSolution: true,
      retainedSafeCount: succeededItems.length,
      blockedOrPendingCount: 0,
      partialRetentionNoticeZh: null,
      partialRetentionNoticeEn: null,
    };
  }

  if (succeededItems.length > 0 && nonSucceededCount > 0 && retainSafeComponents) {
    return {
      overallState: 'partial_blocked',
      canDispatchFullSolution: false,
      retainedSafeCount: succeededItems.length,
      blockedOrPendingCount: nonSucceededCount,
      partialRetentionNoticeZh:
        '部分组件保留 ≠ 整套方案可用：已就绪的安全组件已在工作区保留，但未全过门前绝不派发整单运行。',
      partialRetentionNoticeEn:
        'Retaining partial safe components != full solution availability: full execution stays locked until all items pass.',
    };
  }

  if (failedItems.length === items.length) {
    return {
      overallState: 'failed',
      canDispatchFullSolution: false,
      retainedSafeCount: 0,
      blockedOrPendingCount: items.length,
      partialRetentionNoticeZh: null,
      partialRetentionNoticeEn: null,
    };
  }

  if (pendingItems.length > 0) {
    return {
      overallState: 'pending',
      canDispatchFullSolution: false,
      retainedSafeCount: succeededItems.length,
      blockedOrPendingCount: nonSucceededCount,
      partialRetentionNoticeZh: null,
      partialRetentionNoticeEn: null,
    };
  }

  return {
    overallState: 'unknown',
    canDispatchFullSolution: false,
    retainedSafeCount: 0,
    blockedOrPendingCount: nonSucceededCount,
    partialRetentionNoticeZh: null,
    partialRetentionNoticeEn: null,
  };
}

const FORBIDDEN_CREDENTIAL_RE =
  /\b(?:sk-sage-[A-Za-z0-9_-]+|sk-[A-Za-z0-9_-]{8,}|Bearer\s+[A-Za-z0-9._-]+|sessionid|csrftoken)\b/i;

export function assertZeroCredentialArtifact(serialized: string): boolean {
  return !FORBIDDEN_CREDENTIAL_RE.test(serialized);
}

// ================= 3. VERSION UPDATE: 4D DIFF & PRIVILEGE ESCALATION GUARD =================

export type VersionTrackStrategy = 'FOLLOW' | 'EXTEND' | 'INDEPENDENT';

export interface FourDimensionVersionDiff {
  readonly ioContractZh: string;
  readonly ioContractEn: string;
  readonly knowledgeHalfLifeZh: string;
  readonly knowledgeHalfLifeEn: string;
  readonly privilegeScopeZh: string;
  readonly privilegeScopeEn: string;
  readonly meteringRuleZh: string;
  readonly meteringRuleEn: string;
  readonly hasPrivilegeEscalation: boolean;
  readonly addedPermissions: readonly string[];
}

export interface VersionSwitchEvaluation {
  readonly canDirectSwitch: boolean;
  readonly blockedCode: 'REQUIRES_UPGRADE_ACCESS_PLAN' | 'PINNED_INDEPENDENT' | null;
  readonly upgradeAccessHref: string | null;
}

/**
 * Blocks silent version switching whenever privilege or scope escalation is detected,
 * routing the user to /access/ (or /en/access/) with upgrade query parameters.
 */
export function evaluateVersionUpdateDecision(input: {
  readonly slug: string;
  readonly currentReleaseVersion: string;
  readonly targetReleaseVersion: string;
  readonly activePlanCode: string;
  readonly strategy: VersionTrackStrategy;
  readonly diff: FourDimensionVersionDiff;
  readonly locale?: Locale;
}): VersionSwitchEvaluation {
  const prefix = input.locale === 'en' ? '/en/access/' : '/access/';

  if (input.diff.hasPrivilegeEscalation) {
    const params = new URLSearchParams({
      slug: input.slug,
      upgrade_to: input.targetReleaseVersion,
      mode: 'upgrade',
      from: input.activePlanCode,
    });
    return {
      canDirectSwitch: false,
      blockedCode: 'REQUIRES_UPGRADE_ACCESS_PLAN',
      upgradeAccessHref: `${prefix}?${params.toString()}`,
    };
  }

  if (input.strategy === 'INDEPENDENT') {
    return {
      canDirectSwitch: false,
      blockedCode: 'PINNED_INDEPENDENT',
      upgradeAccessHref: null,
    };
  }

  return {
    canDirectSwitch: true,
    blockedCode: null,
    upgradeAccessHref: null,
  };
}

// ================= 4. EXIT & UNINSTALL: 6-STEP MATRIX, SHARED LOCK & HANDOVER GUARD =================

export type ExitStepKey =
  | 'revoke_delegation'
  | 'stop_inflight_and_triggers'
  | 'reconcile_obligations'
  | 'unmount_workspace_refs'
  | 'terminate_commercial_license'
  | 'export_and_purge_request';

export interface SharedDependencyLockDto {
  readonly componentSlug: string;
  readonly componentNameZh: string;
  readonly componentNameEn: string;
  readonly lockedByWorkOrderRef: string; // e.g. "#WO-108"
  readonly lockedByConsumerZh: string;
  readonly lockedByConsumerEn: string;
}

export interface ExitExecutionValidationResult {
  readonly allowed: boolean;
  readonly errorCode:
    | 'SHARED_DEPENDENCY_LOCKED'
    | 'HANDOVER_ASSIGNEE_REQUIRED'
    | 'NO_EXIT_STEP_SELECTED'
    | null;
  readonly errorMessageZh: string | null;
  readonly errorMessageEn: string | null;
  readonly payload: {
    readonly slug: string;
    readonly selected_steps: readonly ExitStepKey[];
    readonly retained_shared_components: readonly string[];
    readonly handover_assignee: string;
    readonly request_data_purge: boolean;
  } | null;
}

/**
 * Validates the 6-step indivisible exit matrix:
 * 1. Blocks forced detachment of any shared dependency locked by active work orders (e.g. #WO-108).
 * 2. Requires non-empty `handoverAssignee` before submitting the exit execution order.
 */
export function evaluateExitSubmissionGuard(input: {
  readonly slug: string;
  readonly selectedSteps: readonly ExitStepKey[];
  readonly sharedLocks: readonly SharedDependencyLockDto[];
  readonly forceDetachComponentSlugs?: readonly string[];
  readonly handoverAssignee: string;
}): ExitExecutionValidationResult {
  const lockedSlugs = new Set(input.sharedLocks.map((l) => l.componentSlug));
  const forcedLocked = (input.forceDetachComponentSlugs ?? []).filter((s) =>
    lockedSlugs.has(s),
  );

  if (forcedLocked.length > 0) {
    const hitLock = input.sharedLocks.find(
      (l) => l.componentSlug === forcedLocked[0],
    );
    const refLabel = hitLock?.lockedByWorkOrderRef ?? '#WO-108';
    return {
      allowed: false,
      errorCode: 'SHARED_DEPENDENCY_LOCKED',
      errorMessageZh: `共享依赖保护锁阻断：组件「${hitLock?.componentNameZh ?? forcedLocked[0]}」正被在途工单 ${refLabel} 引用，严禁强拆卸载。`,
      errorMessageEn: `Shared dependency lock active: "${hitLock?.componentNameEn ?? forcedLocked[0]}" is actively referenced by ${refLabel} and cannot be force-detached.`,
      payload: null,
    };
  }

  const assignee = input.handoverAssignee.trim();
  if (!assignee) {
    return {
      allowed: false,
      errorCode: 'HANDOVER_ASSIGNEE_REQUIRED',
      errorMessageZh: '请先指定非空的「接续责任人」，确保退出后未结对账与历史归档有人承接。',
      errorMessageEn: 'A non-empty Handover Assignee is required before executing capability exit.',
      payload: null,
    };
  }

  if (input.selectedSteps.length === 0) {
    return {
      allowed: false,
      errorCode: 'NO_EXIT_STEP_SELECTED',
      errorMessageZh: '请至少勾选一项需要执行的退出分步动作。',
      errorMessageEn: 'Select at least one exit step from the 6-step matrix.',
      payload: null,
    };
  }

  return {
    allowed: true,
    errorCode: null,
    errorMessageZh: null,
    errorMessageEn: null,
    payload: {
      slug: input.slug,
      selected_steps: [...input.selectedSteps],
      retained_shared_components: Array.from(lockedSlugs).sort(),
      handover_assignee: assignee,
      request_data_purge: input.selectedSteps.includes(
        'export_and_purge_request',
      ),
    },
  };
}
