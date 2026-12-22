import type {
  FourDimensionVersionDiff,
  HostReceiptComponentItem,
  OwnedSevenGateInput,
  SharedDependencyLockDto,
  VersionTrackStrategy,
} from './governance-engine.ts';
import type { AssetKind } from './static-slugs.ts';

// ================= 1. OWNED CAPABILITIES BASELINE =================

export interface OwnedCapabilityRecord {
  readonly slug: string;
  readonly assetKind: AssetKind;
  readonly wave: 1 | 2;
  readonly bizDomainId: number; // 1..10
  readonly nameZh: string;
  readonly nameEn: string;
  readonly summaryZh: string;
  readonly summaryEn: string;
  readonly pinnedReleaseVersion: string;
  readonly workspaceSlotZh: string;
  readonly workspaceSlotEn: string;
  readonly sixGates: readonly OwnedSevenGateInput[];
}

export const SYNTHETIC_OWNED_CAPABILITIES: readonly OwnedCapabilityRecord[] = [
  {
    slug: 'content-review',
    assetKind: 'workflow',
    wave: 1,
    bizDomainId: 2,
    nameZh: '工业级内容审核',
    nameEn: 'Industrial-Grade Content Review',
    summaryZh: '已在合成工作区完成宿主验签挂载，主图安全留白与宣称条款只读核验全部就绪。',
    summaryEn: 'Host-verified mount active in workspace; hero safety margin and claim audit ready.',
    pinnedReleaseVersion: 'v2.3.0',
    workspaceSlotZh: '工作流 · 商品上新合规组',
    workspaceSlotEn: 'Workflow · Product Compliance Group',
    sixGates: [
      { dimension: 'mounted', state: 'passed' },
      { dimension: 'observable', state: 'passed' },
      { dimension: 'enabled', state: 'passed' },
      { dimension: 'approved', state: 'passed' },
      { dimension: 'version_compatible', state: 'passed' },
      { dimension: 'auth_valid', state: 'passed' },
    ],
  },
  {
    slug: 'voc-opportunity-insight',
    assetKind: 'workflow',
    wave: 1,
    bizDomainId: 2,
    nameZh: '客户之声品类机会洞察',
    nameEn: 'Voice-of-Customer Opportunity Insight',
    summaryZh: '已挂载基础工作流，但外发立项事项关联正待独立复核人审批，且新扩展版本待升级重签。',
    summaryEn: 'Base workflow mounted; awaiting independent reviewer sign-off and version upgrade plan.',
    pinnedReleaseVersion: 'v2.3.1',
    workspaceSlotZh: '工作流 · 选品与痛点研究组',
    workspaceSlotEn: 'Workflow · VoC Research Group',
    sixGates: [
      { dimension: 'mounted', state: 'passed' },
      { dimension: 'observable', state: 'passed' },
      { dimension: 'enabled', state: 'passed' },
      { dimension: 'approved', state: 'pending' },
      { dimension: 'version_compatible', state: 'pending' },
      { dimension: 'auth_valid', state: 'passed' },
    ],
  },
  {
    slug: 'user-sentiment-analysis',
    assetKind: 'workflow',
    wave: 1,
    bizDomainId: 7,
    nameZh: '用户情绪与退货动因分析',
    nameEn: 'Customer Sentiment & Return Driver Analysis',
    summaryZh: '欧洲站点公开评论只读源授权已撤回（撤回即时生效），当前自动锁定定时拉取，支持降级手动上传试跑。',
    summaryEn: 'EU public review connector authorization revoked (immediate effect); fallback manual upload available.',
    pinnedReleaseVersion: 'v2.2.4',
    workspaceSlotZh: '工作流 · 售后体验改善组',
    workspaceSlotEn: 'Workflow · Post-Purchase CX Group',
    sixGates: [
      { dimension: 'mounted', state: 'passed' },
      { dimension: 'observable', state: 'passed' },
      { dimension: 'enabled', state: 'blocked' },
      { dimension: 'approved', state: 'passed' },
      { dimension: 'version_compatible', state: 'passed' },
      { dimension: 'auth_valid', state: 'blocked' },
    ],
  },
  {
    slug: 'ad-diagnosis',
    assetKind: 'workflow',
    wave: 1,
    bizDomainId: 5,
    nameZh: '广告投放归因诊断',
    nameEn: 'Ad Attribution & Spend Anomaly Diagnosis',
    summaryZh: '网页端已签发初始接入计划，尚未收到桌面客户端挂载确认回执，暂按未知待决保护。',
    summaryEn: 'Initial Access Plan issued on web; awaiting desktop client host mount receipt.',
    pinnedReleaseVersion: 'v2.1.0',
    workspaceSlotZh: '工作流 · 跨渠道投放复盘组',
    workspaceSlotEn: 'Workflow · Paid Media Review Group',
    sixGates: [
      { dimension: 'mounted', state: 'blocked' },
      { dimension: 'observable', state: 'unknown' },
      { dimension: 'enabled', state: 'pending' },
      { dimension: 'approved', state: 'passed' },
      { dimension: 'version_compatible', state: 'passed' },
      { dimension: 'auth_valid', state: 'passed' },
    ],
  },
] as const;

// ================= 2. ACCESS PLAN & HOST RECEIPT BASELINE =================

export type DesktopWorkspaceMountBucket =
  | 'workflow'
  | 'expert'
  | 'knowledge_center'
  | 'extension'
  | 'automation';

export interface AccessPlanCandidateRecord {
  readonly slug: string;
  readonly assetKind: AssetKind;
  readonly wave: 1 | 2;
  readonly bizDomainId: number;
  readonly nameZh: string;
  readonly nameEn: string;
  readonly targetBucket: DesktopWorkspaceMountBucket;
  readonly targetBucketLabelZh: string;
  readonly targetBucketLabelEn: string;
  readonly currentVersion: string;
  readonly reusedComponentsZh: readonly string[];
  readonly reusedComponentsEn: readonly string[];
  readonly addedComponentsZh: readonly string[];
  readonly addedComponentsEn: readonly string[];
  readonly authDeltaZh: string;
  readonly authDeltaEn: string;
  readonly estimatedUnitCredits: number;
  readonly receiptItems: readonly HostReceiptComponentItem[];
}

export const SYNTHETIC_ACCESS_PLAN_CANDIDATES: readonly AccessPlanCandidateRecord[] = [
  {
    slug: 'voc-opportunity-insight',
    assetKind: 'workflow',
    wave: 1,
    bizDomainId: 2,
    nameZh: '客户之声品类机会洞察',
    nameEn: 'Voice-of-Customer Opportunity Insight',
    targetBucket: 'workflow',
    targetBucketLabelZh: '工作流归口（关联选品专家与知识中心）',
    targetBucketLabelEn: 'Workflow Bucket (Linked to Specialist & Knowledge Center)',
    currentVersion: 'v2.3.1',
    reusedComponentsZh: [
      '跨站点通用图文与宣称合规规则包（已在知识中心就绪）',
      '公开评论分句与主题聚类引擎（工作区内置复用）',
    ],
    reusedComponentsEn: [
      'Cross-Marketplace Compliance Rule Pack (Ready in Knowledge Center)',
      'Public Review Clustering Engine (Built-in Workspace Reuse)',
    ],
    addedComponentsZh: [
      '客户之声品类机会洞察主工作流 v2.3.1',
      '北美与德国站点公开评论只读探针声明',
    ],
    addedComponentsEn: [
      'VoC Opportunity Insight Workflow v2.3.1',
      'US & DE Public Review Read-Only Probe Declaration',
    ],
    authDeltaZh: '新增 Amazon 公开评价页只读连接预检（严格锁定 read_only，0 写权限）',
    authDeltaEn: 'Adds Amazon public review read-only precheck (locked to read_only, 0 write access)',
    estimatedUnitCredits: 200,
    receiptItems: [
      {
        slug: 'platform-general-compliance-pack',
        assetKind: 'knowledge_base',
        nameZh: '跨站点通用图文与宣称合规规则包',
        nameEn: 'Cross-Marketplace Compliance Rule Pack',
        state: 'succeeded',
        retainedSafe: true,
        reasonCode: '',
        messageZh: '宿主已验签并复用本地知识中心既有基线包',
        messageEn: 'Host verified signature and reused existing local pack',
      },
      {
        slug: 'review-topic-clustering',
        assetKind: 'skill',
        nameZh: '公开评论主题聚类原子组件',
        nameEn: 'Public Review Topic Clustering Component',
        state: 'succeeded',
        retainedSafe: true,
        reasonCode: '',
        messageZh: '宿主沙盒兼容性校验通过，安全保留就绪',
        messageEn: 'Host sandbox ABI check passed; safely retained',
      },
      {
        slug: 'voc-opportunity-insight',
        assetKind: 'workflow',
        nameZh: '客户之声品类机会洞察工作流主入口',
        nameEn: 'VoC Opportunity Insight Main Workflow',
        state: 'failed',
        retainedSafe: false,
        reasonCode: 'CONNECTOR_READONLY_PRECHECK_FAILED',
        messageZh: '宿主实测反馈：本地尚未在桌面端完成 Amazon 公开源只读连接确认',
        messageEn: 'Host report: local Amazon public read-only connector not yet confirmed on desktop',
      },
      {
        slug: 'store-remote-mcp-gateway',
        assetKind: 'tool_service',
        nameZh: '自动化定时巡检只读触发槽位',
        nameEn: 'Scheduled Read-Only Inspection Trigger Slot',
        state: 'pending',
        retainedSafe: false,
        reasonCode: 'WAITING_WORKSPACE_ADMIN_CONFIRM',
        messageZh: '宿主待决：等待企业主管理员在桌面端确认巡检频率',
        messageEn: 'Host pending: awaiting workspace admin schedule confirmation',
      },
    ],
  },
  {
    slug: 'content-review',
    assetKind: 'workflow',
    wave: 1,
    bizDomainId: 2,
    nameZh: '工业级内容审核',
    nameEn: 'Industrial-Grade Content Review',
    targetBucket: 'workflow',
    targetBucketLabelZh: '工作流归口（关联图文审核与规则包）',
    targetBucketLabelEn: 'Workflow Bucket (Visual Audit & Rule Pack)',
    currentVersion: 'v2.3.0',
    reusedComponentsZh: ['跨站点通用图文与宣称合规规则包'],
    reusedComponentsEn: ['Cross-Marketplace Visual Compliance Rule Pack'],
    addedComponentsZh: ['工业级内容审核工作流 v2.3.0（含首单 5 张免费试跑额度）'],
    addedComponentsEn: ['Industrial-Grade Content Review v2.3.0 (incl. 5 free trial units)'],
    authDeltaZh: '零外部店铺连接器新增（支持本地图片直传只读审查）',
    authDeltaEn: 'Zero external connector additions (direct local image read-only audit)',
    estimatedUnitCredits: 10,
    receiptItems: [
      {
        slug: 'platform-general-compliance-pack',
        assetKind: 'knowledge_base',
        nameZh: '跨站点通用图文与宣称合规规则包',
        nameEn: 'Cross-Marketplace Compliance Rule Pack',
        state: 'succeeded',
        retainedSafe: true,
        reasonCode: '',
        messageZh: '宿主本地验签通过',
        messageEn: 'Host signature verification succeeded',
      },
      {
        slug: 'content-review',
        assetKind: 'workflow',
        nameZh: '工业级内容审核工作流',
        nameEn: 'Industrial-Grade Content Review Workflow',
        state: 'unknown',
        retainedSafe: false,
        reasonCode: 'AWAITING_HOST_HEARTBEAT',
        messageZh: '未知：网页刚签发计划，尚未收到桌面端认领与挂载回执（Store 绝不自签成功）',
        messageEn: 'Unknown: plan issued on web; awaiting desktop host receipt (Store never self-signs)',
      },
    ],
  },
  {
    slug: 'ad-diagnosis',
    assetKind: 'workflow',
    wave: 1,
    bizDomainId: 5,
    nameZh: '广告投放归因诊断',
    nameEn: 'Ad Attribution & Spend Anomaly Diagnosis',
    targetBucket: 'automation',
    targetBucketLabelZh: '自动化复盘归口（纯只读报表诊断）',
    targetBucketLabelEn: 'Automation Review Bucket (Read-Only Report Diagnosis)',
    currentVersion: 'v2.1.0',
    reusedComponentsZh: ['跨渠道归因口径基线说明包'],
    reusedComponentsEn: ['Cross-Channel Attribution Methodology Pack'],
    addedComponentsZh: ['广告投放归因诊断工作流 v2.1.0'],
    addedComponentsEn: ['Ad Attribution Diagnosis Workflow v2.1.0'],
    authDeltaZh: '仅读取手工导出 CSV，物理关闭广告出价与预算修改接口',
    authDeltaEn: 'Reads exported CSVs only; live ad bid/budget writes physically disabled',
    estimatedUnitCredits: 200,
    receiptItems: [
      {
        slug: 'ad-diagnosis',
        assetKind: 'workflow',
        nameZh: '广告投放归因诊断工作流',
        nameEn: 'Ad Attribution Diagnosis Workflow',
        state: 'pending',
        retainedSafe: false,
        reasonCode: 'HOST_CLAIM_IN_PROGRESS',
        messageZh: '待决：桌面客户端已认领短码，正在本地核对六维经营范围哈希',
        messageEn: 'Pending: desktop client claimed code; verifying 6D scope digest locally',
      },
    ],
  },
] as const;

// ================= 3. ENTITLEMENTS & BILLING ENTITIES BASELINE =================

export interface BillingEntityOption {
  readonly entityId: string;
  readonly kind: 'personal' | 'enterprise';
  readonly displayNameZh: string;
  readonly displayNameEn: string;
  readonly verificationState: 'verified' | 'pending_primary_admin';
  readonly roleLabelZh: string;
  readonly roleLabelEn: string;
  readonly sharedPoolAvailableCredits: number;
  readonly reservedFrozenCredits: number;
  readonly monthlyCapCredits: number;
  readonly activeApiKeysCount: number;
}

export const SYNTHETIC_BILLING_ENTITIES: readonly BillingEntityOption[] = [
  {
    entityId: 'acct-personal-verified-01',
    kind: 'personal',
    displayNameZh: '林远 · 个人独立开发者主体（合成核验示例）',
    displayNameEn: 'Lin · Verified Personal Subject (Synthetic)',
    verificationState: 'verified',
    roleLabelZh: '个人主体所有者 · 已完成主体核验',
    roleLabelEn: 'Personal Owner · Entity Verified',
    sharedPoolAvailableCredits: 500,
    reservedFrozenCredits: 20,
    monthlyCapCredits: 1500,
    activeApiKeysCount: 2,
  },
  {
    entityId: 'acct-ent-zhongmiao-02',
    kind: 'enterprise',
    displayNameZh: '众妙之门 · 企业共享计费主体（待主管理员二次确认）',
    displayNameEn: 'Zhongmiao Enterprise Shared Subject (Pending Primary Admin)',
    verificationState: 'pending_primary_admin',
    roleLabelZh: '企业运营成员 · 待企业主管理员确认授权范围',
    roleLabelEn: 'Enterprise Member · Awaiting Primary Admin Confirmation',
    sharedPoolAvailableCredits: 2400,
    reservedFrozenCredits: 400,
    monthlyCapCredits: 10000,
    activeApiKeysCount: 6,
  },
] as const;

export interface EntitlementLicenseRecord {
  readonly slug: string;
  readonly assetKind: AssetKind;
  readonly wave: 1 | 2;
  readonly bizDomainId: number;
  readonly nameZh: string;
  readonly nameEn: string;
  readonly licenseStateZh: string;
  readonly licenseStateEn: string;
  readonly freeTrialRemainingUnits: number;
  readonly unitCredits: number;
  readonly maxPermissionTier: 'read_only';
}

export const SYNTHETIC_ENTITLEMENT_RECORDS: readonly EntitlementLicenseRecord[] = [
  {
    slug: 'content-review',
    assetKind: 'workflow',
    wave: 1,
    bizDomainId: 2,
    nameZh: '工业级内容审核',
    nameEn: 'Industrial-Grade Content Review',
    licenseStateZh: '受控试跑许可已就绪（未自动装配）',
    licenseStateEn: 'Controlled Trial License Ready (Not Auto-Mounted)',
    freeTrialRemainingUnits: 5,
    unitCredits: 10,
    maxPermissionTier: 'read_only',
  },
  {
    slug: 'voc-opportunity-insight',
    assetKind: 'workflow',
    wave: 1,
    bizDomainId: 2,
    nameZh: '客户之声品类机会洞察',
    nameEn: 'Voice-of-Customer Opportunity Insight',
    licenseStateZh: '受控内测共享池预留许可',
    licenseStateEn: 'Controlled Beta Shared-Pool Reservation License',
    freeTrialRemainingUnits: 2,
    unitCredits: 200,
    maxPermissionTier: 'read_only',
  },
  {
    slug: 'user-sentiment-analysis',
    assetKind: 'workflow',
    wave: 1,
    bizDomainId: 7,
    nameZh: '用户情绪与退货动因分析',
    nameEn: 'Customer Sentiment & Return Driver Analysis',
    licenseStateZh: '许可有效 · 连接器授权已单独撤回',
    licenseStateEn: 'License Active · Connector Auth Revoked Separately',
    freeTrialRemainingUnits: 2,
    unitCredits: 200,
    maxPermissionTier: 'read_only',
  },
  {
    slug: 'ad-diagnosis',
    assetKind: 'workflow',
    wave: 1,
    bizDomainId: 5,
    nameZh: '广告投放归因诊断',
    nameEn: 'Ad Attribution & Spend Anomaly Diagnosis',
    licenseStateZh: '待确认计费主体后激活正式预留',
    licenseStateEn: 'Awaiting Subject Verification for Reservation',
    freeTrialRemainingUnits: 2,
    unitCredits: 200,
    maxPermissionTier: 'read_only',
  },
] as const;

// ================= 4. VERSION & UPDATES BASELINE =================

export interface VersionGovernanceRecord {
  readonly slug: string;
  readonly assetKind: AssetKind;
  readonly wave: 1 | 2;
  readonly bizDomainId: number;
  readonly nameZh: string;
  readonly nameEn: string;
  readonly activePlanCode: string;
  readonly capabilityStandardVersion: string;
  readonly currentReleaseVersion: string;
  readonly latestReleaseVersion: string;
  readonly engineInterfaceVersion: string;
  readonly defaultStrategy: VersionTrackStrategy;
  readonly diff: FourDimensionVersionDiff;
}

export const SYNTHETIC_VERSION_RECORDS: readonly VersionGovernanceRecord[] = [
  {
    slug: 'voc-opportunity-insight',
    assetKind: 'workflow',
    wave: 1,
    bizDomainId: 2,
    nameZh: '客户之声品类机会洞察',
    nameEn: 'Voice-of-Customer Opportunity Insight',
    activePlanCode: 'AP-20261217-7K9M',
    capabilityStandardVersion: 'std-1.3.0',
    currentReleaseVersion: 'v2.3.1',
    latestReleaseVersion: 'v2.4.0',
    engineInterfaceVersion: 'mcp-voc-insight-v1',
    defaultStrategy: 'EXTEND',
    diff: {
      ioContractZh: '新增短视频橱窗评论字段映射，输出报告增加跨渠道痛点对比章节（向后兼容旧 CSV）。',
      ioContractEn: 'Adds social-commerce review columns and cross-channel pain-point section (backward-compatible CSV).',
      knowledgeHalfLifeZh: '品类高频退货诱因基准词表半衰期由 90 天缩短为 45 天滚动刷新。',
      knowledgeHalfLifeEn: 'Category return-driver benchmark glossary half-life tightened from 90d to 45d rolling refresh.',
      privilegeScopeZh: '【检测到扩权边界】新增 TikTok Shop 公开评论只读连接器范围及日本站点（JP）经营地域。',
      privilegeScopeEn: '[Escalation Detected] Adds TikTok Shop public review read-only connector and JP market scope.',
      meteringRuleZh: '结果计费单价维持 200 credits / 份不变；低于 5 条有效评论继续自动免计费。',
      meteringRuleEn: 'Outcome price unchanged at 200 credits/report; <5 valid rows remain auto-waived.',
      hasPrivilegeEscalation: true,
      addedPermissions: ['tiktok_shop_public_reviews_readonly', 'market:JP'],
    },
  },
  {
    slug: 'content-review',
    assetKind: 'workflow',
    wave: 1,
    bizDomainId: 2,
    nameZh: '工业级内容审核',
    nameEn: 'Industrial-Grade Content Review',
    activePlanCode: 'AP-20261216-3W8Q',
    capabilityStandardVersion: 'std-1.2.0',
    currentReleaseVersion: 'v2.3.0',
    latestReleaseVersion: 'v2.3.2',
    engineInterfaceVersion: 'mcp-review-v1',
    defaultStrategy: 'FOLLOW',
    diff: {
      ioContractZh: '输入格式与三态审核报告字段 100% 保持不变，优化透明背景边缘留白测量精度。',
      ioContractEn: 'Input formats and 3-state report schema unchanged; improves transparent-edge margin precision.',
      knowledgeHalfLifeZh: '通用图文合规规则库保持 2026.12 月度稳定基线，半衰期 180 天。',
      knowledgeHalfLifeEn: 'General visual compliance rule pack stays on 2026.12 baseline (180d half-life).',
      privilegeScopeZh: '零权限变化、零连接器新增、零六维经营范围扩大（纯质量补丁）。',
      privilegeScopeEn: 'Zero permission changes, zero new connectors, zero 6D scope expansion.',
      meteringRuleZh: '维持 10 credits / 图（占位价），缺背标无法判断继续免计费。',
      meteringRuleEn: 'Unchanged at 10 credits/image (placeholder); missing back-label remains uncharged.',
      hasPrivilegeEscalation: false,
      addedPermissions: [],
    },
  },
  {
    slug: 'ad-diagnosis',
    assetKind: 'workflow',
    wave: 1,
    bizDomainId: 5,
    nameZh: '广告投放归因诊断',
    nameEn: 'Ad Attribution & Spend Anomaly Diagnosis',
    activePlanCode: 'AP-20261215-9L2P',
    capabilityStandardVersion: 'std-1.3.0',
    currentReleaseVersion: 'v2.1.0',
    latestReleaseVersion: 'v2.2.0',
    engineInterfaceVersion: 'mcp-ad-diagnosis-v1',
    defaultStrategy: 'INDEPENDENT',
    diff: {
      ioContractZh: '新增礼盒大促跨周归因折算列。',
      ioContractEn: 'Adds peak-season multi-week attribution decay column.',
      knowledgeHalfLifeZh: '季节性投放基准半衰期 60 天。',
      knowledgeHalfLifeEn: 'Seasonal paid-media benchmark half-life 60 days.',
      privilegeScopeZh: '【检测到扩权边界】请求新增独立站着陆页公开元信息只读巡检连接范围。',
      privilegeScopeEn: '[Escalation Detected] Requests DTC landing-page public metadata read-only check.',
      meteringRuleZh: '维持 200 credits / 份报告不变。',
      meteringRuleEn: 'Unchanged at 200 credits/report.',
      hasPrivilegeEscalation: true,
      addedPermissions: ['shopify_public_landing_readonly'],
    },
  },
] as const;

// ================= 5. EXIT & UNINSTALL BASELINE =================

export interface ExitGovernanceRecord {
  readonly slug: string;
  readonly assetKind: AssetKind;
  readonly wave: 1 | 2;
  readonly bizDomainId: number;
  readonly nameZh: string;
  readonly nameEn: string;
  readonly inflightRunsCount: number;
  readonly openAppealsCount: number;
  readonly exportableDeliverablesCount: number;
  readonly sharedLocks: readonly SharedDependencyLockDto[];
}

export const SYNTHETIC_HANDOVER_CANDIDATES: readonly {
  readonly memberId: string;
  readonly labelZh: string;
  readonly labelEn: string;
}[] = [
  {
    memberId: 'member_ops_lin',
    labelZh: '林远 · 合规与选品主责（owner@synthetic.sage.invalid）',
    labelEn: 'Lin · Compliance & Product Lead (owner@synthetic.sage.invalid)',
  },
  {
    memberId: 'member_audit_chen',
    labelZh: '陈审 · 经营内控与对账专员（audit@synthetic.sage.invalid）',
    labelEn: 'Chen · Internal Control & Billing Specialist (audit@synthetic.sage.invalid)',
  },
] as const;

export const SYNTHETIC_EXIT_RECORDS: readonly ExitGovernanceRecord[] = [
  {
    slug: 'voc-opportunity-insight',
    assetKind: 'workflow',
    wave: 1,
    bizDomainId: 2,
    nameZh: '客户之声品类机会洞察',
    nameEn: 'Voice-of-Customer Opportunity Insight',
    inflightRunsCount: 1,
    openAppealsCount: 0,
    exportableDeliverablesCount: 6,
    sharedLocks: [
      {
        componentSlug: 'platform-general-compliance-pack',
        componentNameZh: '跨站点通用图文与宣称合规正式知识库',
        componentNameEn: 'Cross-Marketplace Visual & Claim Official Knowledge Base',
        lockedByWorkOrderRef: '#WO-108',
        lockedByConsumerZh: '正被在途工单 #WO-108 及「工业级内容审核」共同引用，锁定保留不强拆',
        lockedByConsumerEn: 'Actively referenced by in-flight work order #WO-108 and Industrial Content Review; locked for retention',
      },
      {
        componentSlug: 'amazon-public-reviews-readonly',
        componentNameZh: 'Amazon 公开评价只读连接器',
        componentNameEn: 'Amazon Public Reviews Read-Only Connector',
        lockedByWorkOrderRef: '#WO-108',
        lockedByConsumerZh: '正被在途工单 #WO-108 与售后退货复盘专家席位共享占用',
        lockedByConsumerEn: 'Shared with active work order #WO-108 and Return Review Specialist slot',
      },
    ],
  },
  {
    slug: 'content-review',
    assetKind: 'workflow',
    wave: 1,
    bizDomainId: 2,
    nameZh: '工业级内容审核',
    nameEn: 'Industrial-Grade Content Review',
    inflightRunsCount: 0,
    openAppealsCount: 1,
    exportableDeliverablesCount: 14,
    sharedLocks: [
      {
        componentSlug: 'platform-general-compliance-pack',
        componentNameZh: '跨站点通用图文与宣称合规正式知识库',
        componentNameEn: 'Cross-Marketplace Visual & Claim Official Knowledge Base',
        lockedByWorkOrderRef: '#WO-108',
        lockedByConsumerZh: '正被在途工单 #WO-108 共享引用，退出本工作流时自动保留该知识库',
        lockedByConsumerEn: 'Referenced by #WO-108; automatically retained during workflow exit',
      },
    ],
  },
  {
    slug: 'ad-diagnosis',
    assetKind: 'workflow',
    wave: 1,
    bizDomainId: 5,
    nameZh: '广告投放归因诊断',
    nameEn: 'Ad Attribution & Spend Anomaly Diagnosis',
    inflightRunsCount: 0,
    openAppealsCount: 0,
    exportableDeliverablesCount: 3,
    sharedLocks: [],
  },
] as const;
