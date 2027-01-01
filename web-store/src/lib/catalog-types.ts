import type { AssetKind } from './static-slugs.ts';
import type { WorkflowInputSchemaDto } from './workflow-schema-types.ts';

export type DeclaredSupplyState = 'runnable' | 'preparing' | 'explicit_gap';

export type RuntimeGateState =
  | 'runnable'
  | 'ready'
  | 'preparing'
  | 'degraded_sample_only'
  | 'blocked_prerequisite'
  | 'not_executable'
  | 'unknown';

export type ActionTierLevel = 'L0' | 'L1' | 'L2' | 'L3' | 'L4';

export type MarketplacePlatformKey =
  | 'amazon'
  | 'shopify'
  | 'tiktok_shop'
  | 'meta_cross';

export type BenchmarkVerdictFilter =
  | 'all'
  | 'non_compliant_with_clause'
  | 'compliant'
  | 'cannot_judge_missing_input';

export interface DeliverableBenchmarkItem {
  readonly verdict_state: Exclude<BenchmarkVerdictFilter, 'all'>;
  readonly badge_label_zh: string;
  readonly badge_label_en: string;
  readonly clause_code: string;
  readonly clause_title_zh: string;
  readonly clause_title_en: string;
  readonly evidence_excerpt_zh: string;
  readonly evidence_excerpt_en: string;
  readonly billing_effect_zh: string;
  readonly billing_effect_en: string;
}

export interface DependencyNodeDto {
  readonly asset_kind: AssetKind;
  readonly slug: string;
  readonly label_zh: string;
  readonly label_en: string;
  readonly min_version?: string;
}

export interface WorkspaceReuseItemDto {
  readonly slug: string;
  readonly asset_kind: AssetKind;
  readonly label_zh: string;
  readonly label_en: string;
  readonly status: 'reused_in_workspace' | 'delta_new_mount';
  readonly source_zh: string;
  readonly source_en: string;
}

export interface SevenDimGateDto {
  readonly dimension:
    | 'mounted'
    | 'authorized'
    | 'scoped'
    | 'quota_ready'
    | 'engine_ready'
    | 'compliance_ready'
    | 'available';
  readonly order: number;
  readonly label_zh: string;
  readonly label_en: string;
  readonly state: 'passed' | 'blocked' | 'pending' | 'not_applicable';
  readonly blocker_reason_zh: string | null;
  readonly blocker_reason_en: string | null;
  readonly owner_role_zh: string | null;
  readonly owner_role_en: string | null;
  readonly target_route: string | null;
  readonly action_label_zh: string | null;
  readonly action_label_en: string | null;
}

export interface CatalogAssetDto {
  readonly slug: string;
  readonly canonical_slug: string;
  readonly aliases: readonly string[];
  readonly asset_kind: AssetKind;
  readonly wave: 1 | 2;
  readonly biz_domain_id: number; // 1..10
  readonly problem_family_ids: readonly string[];
  readonly platforms: readonly MarketplacePlatformKey[];
  readonly action_tier: ActionTierLevel;
  readonly action_tier_label_zh: string;
  readonly action_tier_label_en: string;
  readonly name_zh: string;
  readonly name_en: string;
  readonly summary_zh: string;
  readonly summary_en: string;
  readonly capability_graph: {
    readonly l1_domain_zh: string;
    readonly l1_domain_en: string;
    readonly l2_value_stream_zh: string;
    readonly l2_value_stream_en: string;
    readonly l3_capability_group_zh: string;
    readonly l3_capability_group_en: string;
    readonly l4_atomic_unit_zh: string;
    readonly l4_atomic_unit_en: string;
  };
  readonly versions: {
    readonly capability_standard_version: string;
    readonly solution_release_version: string;
    readonly engine_interface_version: string;
  };
  readonly pricing: {
    readonly billing_mode: 'per_outcome_unit' | 'wave2_reserve';
    readonly unit_price_credits: number;
    readonly price_placeholder: boolean;
    readonly unit_label_zh: string;
    readonly unit_label_en: string;
    readonly not_charged_rules_zh: string;
    readonly not_charged_rules_en: string;
    readonly trial_units: number;
    readonly trial_available: boolean;
    readonly appeal_policy_zh: string;
    readonly appeal_policy_en: string;
  };
  readonly explicit_inputs_zh: readonly string[];
  readonly explicit_inputs_en: readonly string[];
  readonly explicit_deliverables_zh: readonly string[];
  readonly explicit_deliverables_en: readonly string[];
  readonly negative_boundaries_zh: readonly string[];
  readonly negative_boundaries_en: readonly string[];
  readonly supported_channels: readonly string[];
  readonly input_threshold_zh: string;
  readonly input_threshold_en: string;
  readonly deliverable_granularity_zh: string;
  readonly deliverable_granularity_en: string;
  readonly dependencies: {
    readonly all: readonly DependencyNodeDto[];
    readonly one: readonly DependencyNodeDto[];
    readonly optional: readonly DependencyNodeDto[];
  };
  readonly workspace_reuse: {
    readonly evaluated: boolean;
    readonly reused_count: number;
    readonly delta_count: number;
    readonly items: readonly WorkspaceReuseItemDto[];
  };
  readonly declared_supply_state: DeclaredSupplyState;
  readonly runtime_gate_state: RuntimeGateState;
  readonly required_plan_tier?: string;
  readonly tier_unlocked?: boolean;
  readonly gates_7d: readonly SevenDimGateDto[];
  readonly deliverable_anatomy: {
    readonly synthetic: true;
    readonly fixture_ref: string;
    readonly benchmark_states: readonly DeliverableBenchmarkItem[];
  };
  readonly input_schema?: WorkflowInputSchemaDto | null;
}

export interface SolutionBundlePreviewDto {
  readonly bundle_slug: string;
  readonly title_zh: string;
  readonly title_en: string;
  readonly scenario_tag_zh: string;
  readonly scenario_tag_en: string;
  readonly summary_zh: string;
  readonly summary_en: string;
  readonly included_assets: readonly string[];
  readonly optional_preparing_assets: readonly string[];
}

export interface SpecialistDomainPreviewDto {
  readonly domain_zh: string;
  readonly domain_en: string;
  readonly specialist_count: number;
  readonly recommended_asset_slugs: readonly string[];
}

export interface Wave2ReserveSpecDto {
  readonly id: string;
  readonly matchKeywords: readonly string[];
  readonly bizDomainId: number;
  readonly assetKind: AssetKind;
  readonly titleZh: string;
  readonly titleEn: string;
  readonly summaryZh: string;
  readonly summaryEn: string;
  readonly boundaryNoteZh: string;
  readonly boundaryNoteEn: string;
}

export interface DualGateEvaluation {
  readonly isLiveRunnable: boolean;
  readonly isWave2ExplicitGap: boolean;
  readonly badgeTone: 'success' | 'warning' | 'neutral';
  readonly labelZh: string;
  readonly labelEn: string;
  readonly detailHintZh: string;
  readonly detailHintEn: string;
}

/**
 * Decouples declared_supply_state from runtime_gate_state.
 * STRICT RULE: Never light a green runnable badge unless declared === 'runnable'
 * AND runtime is 'runnable' or 'ready'.
 */
export function evaluateDualGateStatus(
  declared: DeclaredSupplyState,
  runtime: RuntimeGateState,
  wave: 1 | 2 = 1,
): DualGateEvaluation {
  if (declared === 'explicit_gap' || wave === 2) {
    return {
      isLiveRunnable: false,
      isWave2ExplicitGap: true,
      badgeTone: 'neutral',
      labelZh: '波 2 显式缺口 · 仅规格预览',
      labelEn: 'Wave 2 Explicit Gap · Spec Only',
      detailHintZh: '当前波次暂不提供购买或装配，支持查阅规格或带参登记供给缺口。',
      detailHintEn: 'Not purchasable or auto-mounted in Wave 1; inspect spec or register gap.',
    };
  }

  if (runtime === 'unknown') {
    return {
      isLiveRunnable: false,
      isWave2ExplicitGap: false,
      badgeTone: 'warning',
      labelZh: '网关状态待核验 · 只读保护',
      labelEn: 'Gateway Unverified · Read-Only Guard',
      detailHintZh: '实时目录接口暂不可达，已降级为合成基线只读快照，严禁假亮绿灯。',
      detailHintEn: 'Catalog gateway unreachable; degraded to read-only baseline snapshot.',
    };
  }

  if (
    declared === 'runnable' &&
    (runtime === 'runnable' || runtime === 'ready')
  ) {
    return {
      isLiveRunnable: true,
      isWave2ExplicitGap: false,
      badgeTone: 'success',
      labelZh: '开放可试跑 · 网关已就绪',
      labelEn: 'Runnable · Gateway Ready',
      detailHintZh: '声明供给态与运行时网关双核验通过，支持零额度合成样例与受控试跑。',
      detailHintEn: 'Both supply state and runtime gateway verified for controlled trial.',
    };
  }

  if (
    runtime === 'preparing' ||
    runtime === 'degraded_sample_only' ||
    runtime === 'blocked_prerequisite'
  ) {
    return {
      isLiveRunnable: false,
      isWave2ExplicitGap: false,
      badgeTone: 'warning',
      labelZh: '开放受控试跑 · 需核验网关就绪 / 筹备中',
      labelEn: 'Controlled Trial · Verify Gateway Readiness / Preparing',
      detailHintZh: '执行引擎处于受控内测或仅开放合成样例沙盒，不激活实时计费运行。',
      detailHintEn: 'Controlled beta or synthetic sample mode only; live billing disabled.',
    };
  }

  return {
    isLiveRunnable: false,
    isWave2ExplicitGap: false,
    badgeTone: 'neutral',
    labelZh: '筹备规划中 · 开放上架通知',
    labelEn: 'In Preparation · Notify on Launch',
    detailHintZh: '执行器尚未接入线上报价，可先查阅交付样本规格或登记上线通知。',
    detailHintEn: 'Executor not yet open for live quotes; preview spec or subscribe for launch.',
  };
}

export function makeStandardGates(
  slug: string,
  declared: DeclaredSupplyState,
  runtime: RuntimeGateState,
): readonly SevenDimGateDto[] {
  const isReady =
    declared === 'runnable' && (runtime === 'runnable' || runtime === 'ready');
  const isExec = runtime !== 'not_executable';
  return [
    {
      dimension: 'mounted',
      order: 1,
      label_zh: '桌面工作区挂载回执',
      label_en: 'Desktop Workspace Mount Receipt',
      state: 'pending',
      blocker_reason_zh: '当前网页浏览尚未绑定桌面宿主挂载回执（可直接试跑网页合成样例）。',
      blocker_reason_en: 'No desktop host mount receipt bound yet (web synthetic sample available).',
      owner_role_zh: '工作区管理员',
      owner_role_en: 'Workspace Admin',
      target_route: `/access/?slug=${slug}`,
      action_label_zh: '生成桌面接入计划',
      action_label_en: 'Create Access Plan',
    },
    {
      dimension: 'authorized',
      order: 2,
      label_zh: '只读数据源连接授权',
      label_en: 'Read-Only Connector Authorization',
      state: 'passed',
      blocker_reason_zh: null,
      blocker_reason_en: null,
      owner_role_zh: null,
      owner_role_en: null,
      target_route: null,
      action_label_zh: null,
      action_label_en: null,
    },
    {
      dimension: 'scoped',
      order: 3,
      label_zh: '六维经营适用范围核验',
      label_en: 'Six-Dimension Scope Check',
      state: 'passed',
      blocker_reason_zh: null,
      blocker_reason_en: null,
      owner_role_zh: null,
      owner_role_en: null,
      target_route: null,
      action_label_zh: null,
      action_label_en: null,
    },
    {
      dimension: 'quota_ready',
      order: 4,
      label_zh: '共享额度与免费试跑余量',
      label_en: 'Shared Credits & Free Trial Quota',
      state: 'passed',
      blocker_reason_zh: null,
      blocker_reason_en: null,
      owner_role_zh: null,
      owner_role_en: null,
      target_route: null,
      action_label_zh: null,
      action_label_en: null,
    },
    {
      dimension: 'engine_ready',
      order: 5,
      label_zh: '执行引擎与网关连通性',
      label_en: 'Execution Engine & Gateway Readiness',
      state: isReady ? 'passed' : isExec ? 'pending' : 'not_applicable',
      blocker_reason_zh: isReady
        ? null
        : '执行网关处于受控筹备或合成样例核验模式，暂不开放实时计费扣额。',
      blocker_reason_en: isReady
        ? null
        : 'Gateway in controlled preparation or synthetic sample verification mode.',
      owner_role_zh: isReady ? null : '平台供给运营',
      owner_role_en: isReady ? null : 'Platform Supply Ops',
      target_route: isReady ? null : `/trial/?slug=${slug}`,
      action_label_zh: isReady ? null : '体验官方合成样例',
      action_label_en: isReady ? null : 'Try Synthetic Sample',
    },
    {
      dimension: 'compliance_ready',
      order: 6,
      label_zh: '只读权限上限与合规边界',
      label_en: 'Read-Only Ceiling & Compliance Gate',
      state: 'passed',
      blocker_reason_zh: null,
      blocker_reason_en: null,
      owner_role_zh: null,
      owner_role_en: null,
      target_route: null,
      action_label_zh: null,
      action_label_en: null,
    },
    {
      dimension: 'available',
      order: 7,
      label_zh: '综合可用终态判定',
      label_en: 'Overall Availability Verdict',
      state: isReady ? 'passed' : 'blocked',
      blocker_reason_zh: isReady
        ? null
        : '需待前置网关核验就绪或波 2 准入评审完成后方开放正式运行。',
      blocker_reason_en: isReady
        ? null
        : 'Requires gateway readiness or Wave 2 admission review before live execution.',
      owner_role_zh: isReady ? null : '账户所有者',
      owner_role_en: isReady ? null : 'Account Owner',
      target_route: isReady ? null : `/gap/?q=${encodeURIComponent(slug)}`,
      action_label_zh: isReady ? null : '登记需求或查看样例',
      action_label_en: isReady ? null : 'Register Gap or Preview Sample',
    },
  ];
}

export function makeBenchmarks(
  nonCompliantClause: string,
  nonCompliantTitleZh: string,
  nonCompliantTitleEn: string,
  nonCompliantEvidenceZh: string,
  nonCompliantEvidenceEn: string,
): readonly DeliverableBenchmarkItem[] {
  return [
    {
      verdict_state: 'non_compliant_with_clause',
      badge_label_zh: '不符合 · 引用条款',
      badge_label_en: 'Non-Compliant · Clause Cited',
      clause_code: nonCompliantClause,
      clause_title_zh: nonCompliantTitleZh,
      clause_title_en: nonCompliantTitleEn,
      evidence_excerpt_zh: nonCompliantEvidenceZh,
      evidence_excerpt_en: nonCompliantEvidenceEn,
      billing_effect_zh: '计入有效交付结果单元（支持 72h 内对误判发起带证据申诉免扣）',
      billing_effect_en: 'Counted as valid outcome unit (72h appeal protection applies)',
    },
    {
      verdict_state: 'compliant',
      badge_label_zh: '符合',
      badge_label_en: 'Compliant',
      clause_code: 'GEN-CLAIM-SAFE-01',
      clause_title_zh: '功能描述与公开事实一致性核查',
      clause_title_en: 'Functional Claim & Verifiable Evidence Check',
      evidence_excerpt_zh: '合成基准样本中的全部量化参数与功能表述均在合规词表范围内，未检出违规风险。',
      evidence_excerpt_en: 'All quantitative statements in synthetic sample fall within compliant bounds.',
      billing_effect_zh: '计入有效交付结果单元（报告正文归档“核验通过”）',
      billing_effect_en: 'Counted as valid outcome unit (marked verified compliant)',
    },
    {
      verdict_state: 'cannot_judge_missing_input',
      badge_label_zh: '无法判断 · 诚实保留',
      badge_label_en: 'Undetermined · Honest Hold',
      clause_code: 'GEN-INPUT-HOLD-02',
      clause_title_zh: '关键附件或高分辨率背标缺失时的诚实保留保护',
      clause_title_en: 'Honest Hold When Required Attachment Is Missing',
      evidence_excerpt_zh: '上传样本缺少包装背标特写或有效样本不足阈值，系统诚实标注“无法判断·诚实保留”，绝不臆测编造结论。',
      evidence_excerpt_en: 'Missing required attachment or below sample threshold; honestly retained without fabrication.',
      billing_effect_zh: '缺附件或无有效结论单元自动标“未计费”并全额释放冻结预留 credits',
      billing_effect_en: 'Not charged; reserved credits automatically released in full',
    },
  ];
}
