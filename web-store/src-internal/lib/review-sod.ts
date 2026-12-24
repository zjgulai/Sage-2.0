export type HardGateKey =
  | 'gate_1_contract_and_pricing'
  | 'gate_2_clean_room_provenance'
  | 'gate_3_d64_synthetic_fixture'
  | 'gate_4_cost_quota_and_appeal'
  | 'gate_5_d04_05_seller_redaction';

export type HardGateStatus = 'passed' | 'pending' | 'failed';

export type FinalVerdictChoice =
  | 'publish'
  | 'return_for_revision'
  | 'not_undertaken';

export type ReviewRecordState =
  | 'pending_verification'
  | 'verified_ready'
  | 'publish'
  | 'return_for_revision'
  | 'not_undertaken';

export interface HardGateChecklistItem {
  readonly key: HardGateKey;
  readonly title: string;
  readonly description: string;
  readonly status: HardGateStatus;
  readonly evidence: string;
}

export interface OfficialReviewRecordDto {
  readonly reviewNumber: string;
  readonly candidateSlug: string;
  readonly candidateName: string;
  readonly assetKind: string;
  readonly capabilityStandardVersion: string;
  readonly solutionReleaseVersion: string;
  readonly engineInterfaceVersion: string;
  readonly pricePlaceholderCleared: boolean;
  readonly submittedById: string;
  readonly submittedByName: string;
  readonly verifiedById: string | null;
  readonly verifiedByName: string | null;
  readonly decidedById: string | null;
  readonly decidedByName: string | null;
  readonly state: ReviewRecordState;
  readonly gates: Readonly<Record<HardGateKey, HardGateChecklistItem>>;
  readonly decisionReason: string;
  readonly boundaryReason: string;
}

export interface SeparationOfDutiesEvaluation {
  readonly canVerify: boolean;
  readonly canDecide: boolean;
  readonly verifyBlockedCode:
    | 'SOD_SELF_VERIFY_FORBIDDEN'
    | 'ALREADY_FINALIZED'
    | 'UNAUTHENTICATED_STAFF'
    | null;
  readonly verifyBlockedMessage: string | null;
  readonly decideBlockedCode:
    | 'SOD_SELF_PUBLISH_FORBIDDEN'
    | 'AWAITING_INDEPENDENT_VERIFICATION'
    | 'ALREADY_FINALIZED'
    | 'UNAUTHENTICATED_STAFF'
    | null;
  readonly decideBlockedMessage: string | null;
}

const FINAL_STATES = new Set<ReviewRecordState>([
  'publish',
  'return_for_revision',
  'not_undertaken',
]);

/**
 * Pure Separation-of-Duties (SoD) evaluator enforcing strict 3-role mutual exclusion:
 * 1. Producer (submittedById) can NEVER independently verify their own submission.
 * 2. Publisher (decidedById) can NEVER equal submittedById OR verifiedById,
 *    and cannot decide before independent verification is recorded.
 */
export function evaluateSeparationOfDuties(
  currentUserId: string | null | undefined,
  record: Pick<
    OfficialReviewRecordDto,
    'submittedById' | 'verifiedById' | 'state'
  >,
): SeparationOfDutiesEvaluation {
  const actor = (currentUserId ?? '').trim();
  if (!actor) {
    return {
      canVerify: false,
      canDecide: false,
      verifyBlockedCode: 'UNAUTHENTICATED_STAFF',
      verifyBlockedMessage: '未检测到内部授权员工身份，核验与签发操作已锁定。',
      decideBlockedCode: 'UNAUTHENTICATED_STAFF',
      decideBlockedMessage: '未检测到内部授权员工身份，终裁操作已锁定。',
    };
  }

  if (FINAL_STATES.has(record.state)) {
    return {
      canVerify: false,
      canDecide: false,
      verifyBlockedCode: 'ALREADY_FINALIZED',
      verifyBlockedMessage: '该评审单已完成终裁归档，不可重复修改核验记录。',
      decideBlockedCode: 'ALREADY_FINALIZED',
      decideBlockedMessage: '该评审单已完成终裁归档。',
    };
  }

  let canVerify = true;
  let verifyBlockedCode: SeparationOfDutiesEvaluation['verifyBlockedCode'] = null;
  let verifyBlockedMessage: string | null = null;

  if (actor === record.submittedById) {
    canVerify = false;
    verifyBlockedCode = 'SOD_SELF_VERIFY_FORBIDDEN';
    verifyBlockedMessage =
      '三权分离互斥阻断：当前登录员工为本单【制作方】，严禁自提自验。请切换独立验收方核验。';
  }

  let canDecide = true;
  let decideBlockedCode: SeparationOfDutiesEvaluation['decideBlockedCode'] = null;
  let decideBlockedMessage: string | null = null;

  if (!record.verifiedById) {
    canDecide = false;
    decideBlockedCode = 'AWAITING_INDEPENDENT_VERIFICATION';
    decideBlockedMessage =
      '尚未完成独立验收方五道硬门签字，终裁发布工位暂未解锁。';
  } else if (actor === record.submittedById || actor === record.verifiedById) {
    canDecide = false;
    decideBlockedCode = 'SOD_SELF_PUBLISH_FORBIDDEN';
    decideBlockedMessage =
      '三权分离互斥阻断：当前登录员工已担任本单【制作方】或【独立验收方】，严禁兼任有权发布方执行终裁。';
  }

  return {
    canVerify,
    canDecide,
    verifyBlockedCode,
    verifyBlockedMessage,
    decideBlockedCode,
    decideBlockedMessage,
  };
}

export function areAllFiveHardGatesPassed(
  gates: Readonly<Record<HardGateKey, HardGateChecklistItem>>,
): boolean {
  return Object.values(gates).every((g) => g.status === 'passed');
}

export interface DecisionValidationResult {
  readonly allowed: boolean;
  readonly errorCode:
    | SeparationOfDutiesEvaluation['decideBlockedCode']
    | 'HARD_GATES_INCOMPLETE'
    | 'PRICE_PLACEHOLDER_NOT_CLEARED'
    | 'REVISION_REASON_REQUIRED'
    | 'BOUNDARY_REASON_REQUIRED'
    | null;
  readonly errorMessage: string | null;
}

export function validateFinalDecisionAction(
  currentUserId: string | null | undefined,
  record: OfficialReviewRecordDto,
  choice: FinalVerdictChoice,
  draftReason: string,
): DecisionValidationResult {
  const sod = evaluateSeparationOfDuties(currentUserId, record);
  if (!sod.canDecide) {
    return {
      allowed: false,
      errorCode: sod.decideBlockedCode,
      errorMessage: sod.decideBlockedMessage,
    };
  }

  if (choice === 'publish') {
    if (!areAllFiveHardGatesPassed(record.gates)) {
      return {
        allowed: false,
        errorCode: 'HARD_GATES_INCOMPLETE',
        errorMessage: '五道源码与资产准入硬门尚未全部通过（passed），禁止签发官方发布。',
      };
    }
    if (!record.pricePlaceholderCleared) {
      return {
        allowed: false,
        errorCode: 'PRICE_PLACEHOLDER_NOT_CLEARED',
        errorMessage: '当前候选资产仍处于占位单价状态（price_placeholder=true），解除占位价前禁止签发上架。',
      };
    }
    return { allowed: true, errorCode: null, errorMessage: null };
  }

  if (choice === 'return_for_revision') {
    if (draftReason.trim().length < 10) {
      return {
        allowed: false,
        errorCode: 'REVISION_REASON_REQUIRED',
        errorMessage: '退回补充剥离或补测时，请填写不少于 10 个字符的具体整改要求。',
      };
    }
    return { allowed: true, errorCode: null, errorMessage: null };
  }

  // choice === 'not_undertaken'
  if (draftReason.trim().length < 10) {
    return {
      allowed: false,
      errorCode: 'BOUNDARY_REASON_REQUIRED',
      errorMessage: '选择「明确不承接」归档时，必须填写不少于 10 个字符的具体合规/供给边界拒因。',
    };
  }
  return { allowed: true, errorCode: null, errorMessage: null };
}
