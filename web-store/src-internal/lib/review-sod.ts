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

export const INITIAL_INTERNAL_REVIEW_RECORDS: readonly OfficialReviewRecordDto[] = [
  {
    reviewNumber: 'ORV-20261218-0101',
    candidateSlug: 'content-review',
    candidateName: '工业级内容审核（正式单价核定候选包）',
    assetKind: 'workflow',
    capabilityStandardVersion: '1.2.0',
    solutionReleaseVersion: '1.3.1',
    engineInterfaceVersion: 'mcp-review-v1',
    pricePlaceholderCleared: true,
    submittedById: 'staff_producer_lin',
    submittedByName: '林工（供给制作方）',
    verifiedById: 'staff_verifier_chen',
    verifiedByName: '陈审（独立合规验收方）',
    decidedById: null,
    decidedByName: null,
    state: 'verified_ready',
    decisionReason: '',
    boundaryReason: '',
    gates: {
      gate_1_contract_and_pricing: {
        key: 'gate_1_contract_and_pricing',
        title: '① 许可证合规与 Clean-Room 禁历史系统抽取代码门',
        description: '核验原生六维范围实现零外部历史系统代码/常量依赖、第三方许可证白名单合规，且中英输入/交付/免扣契约与正式单价已核实。',
        status: 'passed',
        evidence: 'Clean-Room 禁词扫描 0 命中；MIT/Apache-2.0 依赖核对通过；正式结果单价已解除占位标志。',
      },
      gate_2_clean_room_provenance: {
        key: 'gate_2_clean_room_provenance',
        title: '② 品牌与客户真实 ASIN / 隐私凭据物理剥离门',
        description: '扫描全部提示词模板、示例与单测夹具，确保零客户真实品牌私密资料、零 B0 真实商品号、零密钥与买家联系方式残留。',
        status: 'passed',
        evidence: '全仓与夹具正则扫描 B0[A-Z0-9]{8} 及 sk-/Bearer 命中数恒为 0，仅含 SYN0000101 合成标识。',
      },
      gate_3_d64_synthetic_fixture: {
        key: 'gate_3_d64_synthetic_fixture',
        title: '③ 合成基准回归与 L2 只读证据上限门',
        description: '基于 store_synthetic_v1.json 完成确定性重放验证，确认行动等级严格收敛于只读条款引文（L2 上限），无任何店铺后台写穿透。',
        status: 'passed',
        evidence: '2 合成租户 × 3 测试实例幂等重放全绿；连接器权限上限锁定 read_only。',
      },
      gate_4_cost_quota_and_appeal: {
        key: 'gate_4_cost_quota_and_appeal',
        title: '④ 双人交叉复核与缺附件离线盲测门（含成本/72h 申诉）',
        description: '独立验收人执行缺背标图与损坏文件离线盲测，验证诚实输出“无法判断·诚实保留”且自动免计费释放预留额度，72h 申诉链路就绪。',
        status: 'passed',
        evidence: '盲测 12 组残缺输入样本：100% 触发诚实保留并释放冻结 credits，零臆测放行。',
      },
      gate_5_d04_05_seller_redaction: {
        key: 'gate_5_d04_05_seller_redaction',
        title: '⑤ 卖家视角研发代号零泄漏消毒门',
        description: '对默认 seller 视角序列化输出执行递归黑名单扫描，确保内部任务编号、知识分层代号与底层执行器名称 0 泄漏。',
        status: 'passed',
        evidence: 'assert_seller_payload_clean 出站字节流扫描 0 命中。',
      },
    },
  },
  {
    reviewNumber: 'ORV-20261218-0102',
    candidateSlug: 'voc-opportunity-insight',
    candidateName: '客户之声品类机会洞察（v1.4 扩域候选包）',
    assetKind: 'workflow',
    capabilityStandardVersion: '1.3.0',
    solutionReleaseVersion: '1.4.0-rc1',
    engineInterfaceVersion: 'mcp-voc-insight-v1',
    pricePlaceholderCleared: false,
    submittedById: 'staff_producer_lin',
    submittedByName: '林工（供给制作方）',
    verifiedById: null,
    verifiedByName: null,
    decidedById: null,
    decidedByName: null,
    state: 'pending_verification',
    decisionReason: '',
    boundaryReason: '',
    gates: {
      gate_1_contract_and_pricing: {
        key: 'gate_1_contract_and_pricing',
        title: '① 许可证合规与 Clean-Room 禁历史系统抽取代码门',
        description: '核验原生六维范围实现零外部历史系统代码依赖、许可证合规与正式定价状态。',
        status: 'pending',
        evidence: 'Clean-Room 扫描通过；待解除正式单价占位标志。',
      },
      gate_2_clean_room_provenance: {
        key: 'gate_2_clean_room_provenance',
        title: '② 品牌与客户真实 ASIN / 隐私凭据物理剥离门',
        description: '确认语料与样例物理剥离真实客户商品标识与联系方式。',
        status: 'passed',
        evidence: '样例全部采用 SYN0000101-SYN0000103 合成编码。',
      },
      gate_3_d64_synthetic_fixture: {
        key: 'gate_3_d64_synthetic_fixture',
        title: '③ 合成基准回归与 L2 只读证据上限门',
        description: '确认合成夹具确定性试跑与外发草稿人工合规门禁锁定。',
        status: 'passed',
        evidence: '外发叙事草稿默认锁定待人工复核后方可复制导出。',
      },
      gate_4_cost_quota_and_appeal: {
        key: 'gate_4_cost_quota_and_appeal',
        title: '④ 双人交叉复核与缺附件离线盲测门（含成本/72h 申诉）',
        description: '验证少于 5 条有效评论时自动免计费释放预留。',
        status: 'pending',
        evidence: '待独立验收人完成德语站点小样本盲测签字。',
      },
      gate_5_d04_05_seller_redaction: {
        key: 'gate_5_d04_05_seller_redaction',
        title: '⑤ 卖家视角研发代号零泄漏消毒门',
        description: '核验默认卖家序列化响应零内部研发代号残留。',
        status: 'passed',
        evidence: '出站消毒器核验通过。',
      },
    },
  },
] as const;
