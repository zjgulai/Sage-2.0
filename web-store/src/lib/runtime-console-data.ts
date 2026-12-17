import {
  CANONICAL_ENTERPRISE_DISPLAY_EN,
  CANONICAL_ENTERPRISE_DISPLAY_ZH,
  type DeviceCandidateAccount,
  type OutboundDraftItem,
  type StopAndReleaseAuditInput,
} from './runtime-console-engine.ts';

export interface SyntheticTrialVerdictRow {
  readonly unitId: string;
  readonly assetLabelZh: string;
  readonly assetLabelEn: string;
  readonly ruleDomainZh: string;
  readonly ruleDomainEn: string;
  readonly verdict: 'non_compliant' | 'compliant' | 'honest_retained';
  readonly findingZh: string;
  readonly findingEn: string;
  readonly remediationZh: string;
  readonly remediationEn: string;
  readonly simulatedCredits: number;
}

export interface SyntheticTrialSampleDto {
  readonly instanceId: 'SYN0000101' | 'SYN0000102' | 'SYN0000103';
  readonly workflowSlug: string;
  readonly workflowNameZh: string;
  readonly workflowNameEn: string;
  readonly provenanceBadgeZh: string;
  readonly provenanceBadgeEn: string;
  readonly scenarioTitleZh: string;
  readonly scenarioTitleEn: string;
  readonly marketChannelZh: string;
  readonly marketChannelEn: string;
  readonly inputSummaryZh: string;
  readonly inputSummaryEn: string;
  readonly maxImagesLimit: number;
  readonly autoReclaimHours: number;
  readonly trialCreditCost: 0;
  readonly rows: readonly SyntheticTrialVerdictRow[];
}

export const SANDBOX_ISOLATION_PRINCIPLES = [
  {
    key: 'isolated_zero_write',
    titleZh: '默认隔离 · 不写外部经营账户',
    titleEn: 'Isolated by Default · Zero External Store Writes',
    descZh:
      '沙箱试跑全程运行于只读隔离环境，物理阻断对 Amazon / Shopify / TikTok Shop 等真实店铺后台的任何改写指令。',
    descEn:
      'Trials execute inside a read-only sandbox with zero write access to live Amazon, Shopify, or TikTok Shop seller accounts.',
  },
  {
    key: 'traceable_provenance',
    titleZh: '判词与证据链全程可追溯',
    titleEn: 'End-to-End Traceable Verdicts & Evidence',
    descZh:
      '每一条合规判词或评论聚类结论均绑定公开规则条款与定位坐标；缺附件或置信度不足项诚实保留，绝不臆造通过。',
    descEn:
      'Every verdict binds to public policy clauses and coordinates; missing-evidence items remain honestly retained without guessing.',
  },
  {
    key: 'ephemeral_zero_credit',
    titleZh: '最多 5 张图 · 72h 自动回收 · 0 credit 消耗',
    titleEn: 'Up to 5 Images · 72h Auto-Reclaim · 0 credit Cost',
    descZh:
      '公开合成样例与首次受控免额试跑上限 5 个输入单元，临时试跑产物于 72h 后自动物理清退，全程 0 credit 额度消耗。',
    descEn:
      'Synthetic benchmarks and first-trial sandboxes cap at 5 units, auto-purge artifacts after 72h, and consume 0 credit.',
  },
] as const;

export const SYNTHETIC_TRIAL_SAMPLES: readonly SyntheticTrialSampleDto[] = [
  {
    instanceId: 'SYN0000101',
    workflowSlug: 'content-review',
    workflowNameZh: '工业级内容审核',
    workflowNameEn: 'Industrial Content Compliance Review',
    provenanceBadgeZh: 'SOURCED · 公开合成',
    provenanceBadgeEn: 'SOURCED · Public Synthetic',
    scenarioTitleZh: '北美站主图安全边距违规与促销徽章核验样例',
    scenarioTitleEn: 'North America Hero-Image Safety-Margin & Promo Badge Audit Sample',
    marketChannelZh: 'Amazon 北美站 (US) · 消费电子类目',
    marketChannelEn: 'Amazon North America (US) · Consumer Electronics',
    inputSummaryZh: '3 张公开合成商品图 + 1 份待核验认证声明（合成商品编号 SYN0000101）',
    inputSummaryEn: '3 public synthetic product images + 1 pending certification claim (SYN0000101)',
    maxImagesLimit: 5,
    autoReclaimHours: 72,
    trialCreditCost: 0,
    rows: [
      {
        unitId: 'UNIT-01',
        assetLabelZh: '主图 01 · 纯白底正面产品图',
        assetLabelEn: 'Hero Image 01 · Pure-White Front Shot',
        ruleDomainZh: '北美站主图安全边距与占比规范',
        ruleDomainEn: 'NA Hero-Image Safety Margin & Frame Ratio Policy',
        verdict: 'non_compliant',
        findingZh:
          '北美站主图安全边距违规：产品顶部提手紧贴画布上边缘仅 1.2%（低于 5% 安全边距基线），且右下角叠加“限时特惠”非商品促销角标。',
        findingEn:
          'North America hero-image safety-margin violation: top handle sits 1.2% from canvas edge (<5% safe margin) with an unauthorized promo badge.',
        remediationZh: '移除右下角促销角标，将商品主体缩放至画布占比 85%～88% 并保留四边 ≥5% 纯白安全边距。',
        remediationEn:
          'Remove the promotional badge and re-frame subject to 85%–88% fill with >=5% pure-white safety margins.',
        simulatedCredits: 0,
      },
      {
        unitId: 'UNIT-02',
        assetLabelZh: '辅图 02 · 接口尺寸与功率参数图',
        assetLabelEn: 'Secondary Image 02 · Port Dimensions & Wattage Callout',
        ruleDomainZh: '计量单位与绝对化宣传词核查',
        ruleDomainEn: 'Measurement Units & Superlative Claims Check',
        verdict: 'compliant',
        findingZh: '英制/公制双单位（in / mm）对照清晰，未检出夸大医疗或绝对化承诺用语。',
        findingEn: 'Dual imperial/metric units are clear with zero prohibited superlative or medical claims.',
        remediationZh: '符合平台公开规范，可直接保留用于多站点素材包。',
        remediationEn: 'Compliant with public marketplace guidelines; safe to retain.',
        simulatedCredits: 0,
      },
      {
        unitId: 'UNIT-03',
        assetLabelZh: '辅图 03 · 快充协议安全认证徽章局部图',
        assetLabelEn: 'Secondary Image 03 · Fast-Charge Safety Certification Close-Up',
        ruleDomainZh: '授权证书附件交叉核对',
        ruleDomainEn: 'Authorization & Lab Certificate Cross-Check',
        verdict: 'honest_retained',
        findingZh:
          '无法判断 · 诚实保留：画面出现第三方实验室认证标识，但输入包未附对应有效编号证书影印件，拒绝盲目判定合规（该单元免计费）。',
        findingEn:
          'Cannot determine · Honestly retained: certification mark detected without supporting lab certificate attachment; unit excluded from billing.',
        remediationZh: '请在正式运行时补传有效认证证书 PDF，或先行去除图中认证徽章后再外发。',
        remediationEn: 'Attach a valid certificate PDF in formal runs or remove the certification mark before publishing.',
        simulatedCredits: 0,
      },
    ],
  },
  {
    instanceId: 'SYN0000102',
    workflowSlug: 'user-sentiment-analysis',
    workflowNameZh: '用户情感与差评归因分析',
    workflowNameEn: 'Customer Sentiment & Return-Driver Clustering',
    provenanceBadgeZh: 'SOURCED · 公开合成',
    provenanceBadgeEn: 'SOURCED · Public Synthetic',
    scenarioTitleZh: '磁吸无线充电底座 90 天公开评论退货动因聚类',
    scenarioTitleEn: 'Magnetic Wireless Charger 90-Day Public Review Return-Driver Clustering',
    marketChannelZh: 'Amazon 北美站 (US) · 90 天滚动窗口',
    marketChannelEn: 'Amazon North America (US) · 90-Day Rolling Window',
    inputSummaryZh: '128 条公开合成多星级评论样本（合成编号 SYN0000102）',
    inputSummaryEn: '128 public synthetic multi-star review records (SYN0000102)',
    maxImagesLimit: 5,
    autoReclaimHours: 72,
    trialCreditCost: 0,
    rows: [
      {
        unitId: 'CLUST-01',
        assetLabelZh: '负向高频簇 #1（占比 34.0%）',
        assetLabelEn: 'Top Negative Cluster #1 (34.0% share)',
        ruleDomainZh: '散热温升与夜间指示灯干扰',
        ruleDomainEn: 'Thermal Rise & Nighttime LED Glare',
        verdict: 'non_compliant',
        findingZh: '厚手机壳场景下磁吸偏移引发温升保护断充，卧室场景对常亮蓝光指示灯差评集中。',
        findingEn: 'Thick phone cases trigger magnetic misalignment thermal cutoffs; bedroom buyers cite bright blue LED glare.',
        remediationZh: '在五点描述明确兼容壳厚上限（≤2.5mm），下一批次固件改为 10 秒自动熄灯。',
        remediationEn: 'State <=2.5mm case-thickness limit in bullet points and auto-dim LED after 10s in next batch.',
        simulatedCredits: 0,
      },
      {
        unitId: 'CLUST-02',
        assetLabelZh: '正向口碑簇 #1（占比 48.5%）',
        assetLabelEn: 'Top Positive Cluster #1 (48.5% share)',
        ruleDomainZh: '桌面配重稳定性与单手取放体验',
        ruleDomainEn: 'Weighted Base Stability & One-Hand Detach',
        verdict: 'compliant',
        findingZh: '金属配重底座单手取下手机不移位，成为高复购核心卖点。',
        findingEn: 'Weighted alloy base enables one-hand phone removal without sliding—top repeat-purchase driver.',
        remediationZh: '建议将该卖点提至辅图第 2 张进行结构对比展示。',
        remediationEn: 'Promote weighted base stability to Secondary Image #2.',
        simulatedCredits: 0,
      },
    ],
  },
  {
    instanceId: 'SYN0000103',
    workflowSlug: 'voc-opportunity-insight',
    workflowNameZh: '客户之声新品机会洞察',
    workflowNameEn: 'Voice-of-Customer Product Opportunity Insight',
    provenanceBadgeZh: 'SOURCED · 公开合成',
    provenanceBadgeEn: 'SOURCED · Public Synthetic',
    scenarioTitleZh: '便携户外储能电源细分改良空白点矩阵',
    scenarioTitleEn: 'Portable Outdoor Power Station Differentiation Opportunity Matrix',
    marketChannelZh: 'Amazon US & Shopify 独立站跨渠道合成语料',
    marketChannelEn: 'Amazon US & Shopify Cross-Channel Synthetic Corpus',
    inputSummaryZh: '240 条跨品牌公开合成问答与评论摘要（合成编号 SYN0000103）',
    inputSummaryEn: '240 cross-brand public synthetic Q&A and review snippets (SYN0000103)',
    maxImagesLimit: 5,
    autoReclaimHours: 72,
    trialCreditCost: 0,
    rows: [
      {
        unitId: 'OPP-01',
        assetLabelZh: '高潜改良机会点 · 防尘防水硅胶盖连体结构',
        assetLabelEn: 'High-Leverage Opportunity · Tethered Port Dust Cover',
        ruleDomainZh: '露营防潮与配件防丢诉求',
        ruleDomainEn: 'Camping Moisture & Tethered Cover Demand',
        verdict: 'compliant',
        findingZh: '现有竞品分体式防尘塞丢失率高，连体硅胶密封盖诉求提及率环比上升 27%。',
        findingEn: 'Detached rubber plugs are frequently lost outdoors; tethered seal cover mentions rose 27%.',
        remediationZh: '纳入下一代工业设计输入清单，无需新增外部店铺写权限。',
        remediationEn: 'Feed into next-gen ID checklist without requiring external store write permissions.',
        simulatedCredits: 0,
      },
    ],
  },
] as const;

/* -------------------------------------------------------------------------- */
/* Remote Run History & Synthetic Walkthrough Run Fixtures                    */
/* -------------------------------------------------------------------------- */

export interface StoreDeliverableItemDto {
  readonly id: string;
  readonly filename: string;
  readonly format: string;
  readonly sizeLabel: string;
  readonly downloadHref: string;
  readonly summaryZh: string;
  readonly summaryEn: string;
}

export interface RemoteRunRecordDto {
  readonly runNumber: string;
  readonly quoteCode: string;
  readonly workflowSlug: string;
  readonly workflowNameZh: string;
  readonly workflowNameEn: string;
  readonly executionContext: 'standalone' | 'matter_linked';
  readonly state: 'queued' | 'running' | 'delivered' | 'cancelled' | 'failed';
  readonly progressPercent: number;
  readonly unitsCount: number;
  readonly reservedCredits: number;
  readonly chargedCredits: number;
  readonly createdAt: string;
  readonly appealDeadline: string;
  readonly remainingAppealHours: number;
  readonly canCancel: boolean;
  readonly canAccept: boolean;
  readonly canAppeal: boolean;
  readonly acceptedAt: string | null;
  readonly appealState: 'none' | 'open' | 'upheld' | 'rejected';
  readonly appealMaterialsSubmitted: number;
  readonly boundMatterRef: string | null;
  readonly stopAudit: StopAndReleaseAuditInput | null;
  readonly deliverables: readonly StoreDeliverableItemDto[];
  readonly drafts: readonly OutboundDraftItem[];
  readonly isSyntheticPreview: boolean;
}

export const SYNTHETIC_REMOTE_RUNS: readonly RemoteRunRecordDto[] = [
  {
    runNumber: 'R2026121801',
    quoteCode: 'Q20261218A1',
    workflowSlug: 'content-review',
    workflowNameZh: '工业级内容审核',
    workflowNameEn: 'Industrial Content Compliance Review',
    executionContext: 'standalone',
    state: 'delivered',
    progressPercent: 100,
    unitsCount: 4,
    reservedCredits: 45,
    chargedCredits: 30,
    createdAt: '2026-12-18 09:20 UTC',
    appealDeadline: '2026-12-21 09:20 UTC',
    remainingAppealHours: 68,
    canCancel: false,
    canAccept: true,
    canAppeal: true,
    acceptedAt: null,
    appealState: 'none',
    appealMaterialsSubmitted: 0,
    boundMatterRef: null,
    stopAudit: null,
    isSyntheticPreview: true,
    deliverables: [
      {
        id: 'dlv-01',
        filename: 'R2026121801-compliance-verdict-report.json',
        format: 'JSON',
        sizeLabel: '48 KB',
        downloadHref: '/api/store/runs/R2026121801/deliverables/dlv-01',
        summaryZh: '逐图安全边距与禁用宣称核验结构化清单（1 项缺证书单元已自动免扣 15 credits）',
        summaryEn: 'Per-image safety margin & claim audit report (1 missing-certificate unit auto-waived 15 credits)',
      },
      {
        id: 'dlv-02',
        filename: 'R2026121801-annotated-summary.csv',
        format: 'CSV',
        sizeLabel: '16 KB',
        downloadHref: '/api/store/runs/R2026121801/deliverables/dlv-02',
        summaryZh: '整改动作核对表（可直接导入设计师修图清单）',
        summaryEn: 'Actionable remediation table ready for creative retouching checklist',
      },
    ],
    drafts: [
      {
        id: 'drf-ready-01',
        titleZh: '商品五点描述合规替换建议稿（已过独立合规复核）',
        titleEn: 'Compliant Bullet-Point Revision Draft (Compliance Reviewed)',
        contentZh:
          '• 兼容厚度 ≤2.5mm 磁吸保护壳，内置智能温控芯片守护夜间桌面充电安全。\n• 纯白底主图已按北美站 ≥5% 安全边距标准裁剪，零违规促销角标。',
        contentEn:
          '• Compatible with magnetic cases up to 2.5mm thick with built-in thermal protection.\n• Hero image framed with >=5% pure-white safety margins and zero promotional overlays.',
        state: 'reviewed_ready',
      },
      {
        id: 'drf-reviewing-02',
        titleZh: '申诉说明对外沟通草稿（外发合规门禁复核中 · 锁定导出）',
        titleEn: 'External Appeal Draft (Under Outbound Compliance Review · Locked)',
        contentZh: '该草稿正在等待外发合规门禁复核，复核完成前禁止复制或导出。',
        contentEn: 'Draft is undergoing outbound compliance review; copy and export remain locked until approved.',
        state: 'lvh_reviewing',
      },
    ],
  },
  {
    runNumber: 'R2026121802',
    quoteCode: 'Q20261218B2',
    workflowSlug: 'ad-diagnosis',
    workflowNameZh: '跨渠道广告花费归因诊断',
    workflowNameEn: 'Cross-Channel Ad Spend Attribution Diagnosis',
    executionContext: 'standalone',
    state: 'running',
    progressPercent: 62,
    unitsCount: 2,
    reservedCredits: 160,
    chargedCredits: 0,
    createdAt: '2026-12-18 10:05 UTC',
    appealDeadline: '—',
    remainingAppealHours: 72,
    canCancel: true,
    canAccept: false,
    canAppeal: false,
    acceptedAt: null,
    appealState: 'none',
    appealMaterialsSubmitted: 0,
    boundMatterRef: null,
    stopAudit: null,
    isSyntheticPreview: true,
    deliverables: [],
    drafts: [],
  },
  {
    runNumber: 'R2026121709',
    quoteCode: 'Q20261217C9',
    workflowSlug: 'voc-opportunity-insight',
    workflowNameZh: '客户之声新品机会洞察',
    workflowNameEn: 'Voice-of-Customer Product Opportunity Insight',
    executionContext: 'standalone',
    state: 'cancelled',
    progressPercent: 25,
    unitsCount: 3,
    reservedCredits: 200,
    chargedCredits: 0,
    createdAt: '2026-12-17 18:40 UTC',
    appealDeadline: '—',
    remainingAppealHours: 0,
    canCancel: false,
    canAccept: false,
    canAppeal: false,
    acceptedAt: null,
    appealState: 'none',
    appealMaterialsSubmitted: 0,
    boundMatterRef: null,
    stopAudit: {
      execution_stop_state: 'stopped',
      reservation_release_state: 'reconciliation_pending',
      execution_stop_detail: '执行引擎已响应停止指令，已完成 0/3 个结果计费单元。',
      reservation_id: 'rsv_20261217_9c4a',
      reserved_credits: 200,
      settled_credits: 0,
      released_credits: 0,
    },
    isSyntheticPreview: true,
    deliverables: [],
    drafts: [],
  },
];

/* -------------------------------------------------------------------------- */
/* Device Auth Candidate Accounts & Developer Docs Paginated Catalogs         */
/* -------------------------------------------------------------------------- */

export const DEVICE_CANDIDATE_ACCOUNTS: readonly DeviceCandidateAccount[] = [
  {
    id: 'acct-personal-01',
    nameZh: '当前登录卖家 · 个人独立计费账户',
    nameEn: 'Current Seller · Personal Billing Account',
    kind: 'personal',
    role: 'owner',
    activeKeysCount: 2,
  },
  {
    id: 'acct-ent-zhongmiao-owner',
    nameZh: CANONICAL_ENTERPRISE_DISPLAY_ZH,
    nameEn: CANONICAL_ENTERPRISE_DISPLAY_EN,
    kind: 'business',
    role: 'owner',
    activeKeysCount: 6,
  },
  {
    id: 'acct-ent-zhongmiao-member',
    nameZh: `${CANONICAL_ENTERPRISE_DISPLAY_ZH}（普通成员席位视角）`,
    nameEn: `${CANONICAL_ENTERPRISE_DISPLAY_EN} (Member Seat View)`,
    kind: 'business',
    role: 'member',
    activeKeysCount: 6,
  },
];

export const MCP_INTEGRATION_ENDPOINTS = [
  {
    labelZh: '一键安装说明清单 (Markdown)',
    labelEn: 'One-Step Install Manifest (Markdown)',
    url: 'https://store.sagegogo.com/install/market.md',
  },
  {
    labelZh: 'OAuth 2.0 设备码申请端点',
    labelEn: 'OAuth 2.0 Device Authorization Endpoint',
    url: 'https://store.sagegogo.com/oauth/device',
    shortPath: '/oauth/device',
  },
  {
    labelZh: 'OAuth 2.0 令牌轮询与换取端点',
    labelEn: 'OAuth 2.0 Token Polling Endpoint',
    url: 'https://store.sagegogo.com/oauth/token',
    shortPath: '/oauth/token',
  },
  {
    labelZh: 'MCP JSON-RPC 2.0 工具调用网关',
    labelEn: 'MCP JSON-RPC 2.0 Tool Gateway',
    url: 'https://store.sagegogo.com/mcp/v1',
    shortPath: '/mcp/v1',
  },
] as const;

export interface McpToolRowDto {
  readonly toolName: string;
  readonly actionTier: 'L0' | 'L1';
  readonly billingRuleZh: string;
  readonly billingRuleEn: string;
  readonly summaryZh: string;
  readonly summaryEn: string;
}

/** Paginated at 4 rows/page in McpDeveloperDocsPanel */
export const MCP_TOOLS_CATALOG: readonly McpToolRowDto[] = [
  {
    toolName: 'sage_search_capabilities',
    actionTier: 'L0',
    billingRuleZh: '0 credit · 只读检索',
    billingRuleEn: '0 credit · Read-only search',
    summaryZh: '按经营域、站点与问题方向检索已上架及筹备中官方能力目录。',
    summaryEn: 'Search listed and preparing capabilities by business domain, market, and problem family.',
  },
  {
    toolName: 'sage_describe_capability',
    actionTier: 'L0',
    billingRuleZh: '0 credit · 只读规格',
    billingRuleEn: '0 credit · Read-only spec',
    summaryZh: '读取输入门槛、交付样本解剖结构、负向边界与双态门禁就绪状态。',
    summaryEn: 'Read input schema, deliverable anatomy, negative boundaries, and dual-gate readiness.',
  },
  {
    toolName: 'sage_preview_synthetic_trial',
    actionTier: 'L0',
    billingRuleZh: '0 credit · 公开合成沙箱',
    billingRuleEn: '0 credit · Synthetic sandbox',
    summaryZh: '拉取北美站主图安全边距或评论聚类公开合成基准样例与判词。',
    summaryEn: 'Fetch public synthetic trial benchmarks and sample compliance verdicts.',
  },
  {
    toolName: 'sage_check_funding_and_quota',
    actionTier: 'L0',
    billingRuleZh: '0 credit · 额度预检',
    billingRuleEn: '0 credit · Quota preflight',
    summaryZh: '查询当前 Key 绑定的计费主体预算上限、单次封顶与首单免额资格。',
    summaryEn: 'Inspect bound billing subject monthly cap, per-run ceiling, and free-trial eligibility.',
  },
  {
    toolName: 'sage_upload_input_file',
    actionTier: 'L1',
    billingRuleZh: '0 credit · ≤21 MB 临时托管',
    billingRuleEn: '0 credit · <=21 MB staging',
    summaryZh: '上传待审核商品图或公开评论 CSV（72h 自动回收，不写外部店铺）。',
    summaryEn: 'Stage product images or public review CSVs (<=21 MB, auto-purged after 72h).',
  },
  {
    toolName: 'sage_estimate_sentiment_units',
    actionTier: 'L0',
    billingRuleZh: '0 credit · 样本量预估',
    billingRuleEn: '0 credit · Sample estimation',
    summaryZh: '在锁定报价前预估公开评论有效样本条数与建议滚动时间窗。',
    summaryEn: 'Estimate valid public review sample count and rolling window prior to quoting.',
  },
  {
    toolName: 'sage_create_fixed_quote',
    actionTier: 'L1',
    billingRuleZh: '0 credit · 锁定 30m 报价单',
    billingRuleEn: '0 credit · 30m fixed quote',
    summaryZh: '生成 30 分钟固定价格上限报价单；超单次上限时返回网页确认链接。',
    summaryEn: 'Create a 30-minute price-capped quote; returns web confirm URL when exceeding per-run cap.',
  },
  {
    toolName: 'sage_start_isolated_run',
    actionTier: 'L1',
    billingRuleZh: '冻结预留 credits · 合格结算',
    billingRuleEn: 'Reserves credits · outcome settled',
    summaryZh: '以 standalone 独立远程留存模式启动受控试跑，不写任何外部电商店铺。',
    summaryEn: 'Launch an isolated standalone run with credit reservation and zero external store writes.',
  },
  {
    toolName: 'sage_get_run_and_deliverables',
    actionTier: 'L0',
    billingRuleZh: '0 credit · 状态与产物查询',
    billingRuleEn: '0 credit · Status & output',
    summaryZh: '轮询运行进度、分步停跑释额核验状态及签名交付物下载清单。',
    summaryEn: 'Poll run progress, dual-fact stop/release audit status, and signed deliverable links.',
  },
  {
    toolName: 'sage_stop_run',
    actionTier: 'L1',
    billingRuleZh: '0 credit · 分步核验解冻',
    billingRuleEn: '0 credit · Two-fact stop & release',
    summaryZh: '请求终止在途运行并独立返回引擎停止态与账本预留解冻态。',
    summaryEn: 'Request run termination and independently report engine stop vs. reservation release state.',
  },
  {
    toolName: 'sage_submit_72h_appeal',
    actionTier: 'L1',
    billingRuleZh: '0 credit · 申诉成立退回额度',
    billingRuleEn: '0 credit · Refund on upheld appeal',
    summaryZh: '在交付后 72h 窗口内按计费单元发起质量申诉或验收确认。',
    summaryEn: 'Accept delivery or file a per-unit quality appeal within the 72h window.',
  },
] as const;

export interface McpErrorCodeRowDto {
  readonly httpStatus: number;
  readonly code: string;
  readonly recoveryZh: string;
  readonly recoveryEn: string;
}

/** Paginated at 5 rows/page in McpDeveloperDocsPanel */
export const MCP_STANDARD_ERROR_CODES: readonly McpErrorCodeRowDto[] = [
  {
    httpStatus: 401,
    code: 'KEY_REVOKED_OR_EXPIRED',
    recoveryZh: '企业授权已即时撤回或 Key 已到期，请重新发起 /oauth/device 设备码授权。',
    recoveryEn: 'Enterprise delegation revoked or key expired; re-authorize via /oauth/device.',
  },
  {
    httpStatus: 403,
    code: 'OWNER_REQUIRED',
    recoveryZh: '企业计费主体仅限企业主管理员（Owner）签发或确认设备授权与超限报价。',
    recoveryEn: 'Enterprise billing subjects require an Account Owner to approve keys or over-cap quotes.',
  },
  {
    httpStatus: 403,
    code: 'SCOPE_READ_ONLY_CEILING',
    recoveryZh: '触发 L0–L1 只读与审核封顶护栏：Store Key 严禁请求任何外部店铺写权限。',
    recoveryEn: 'Blocked by L0–L1 read-only ceiling: Store keys never grant external store write access.',
  },
  {
    httpStatus: 409,
    code: 'QUOTE_CONFIRM_REQUIRED',
    recoveryZh: '预估额度超出该 Key 单次自动上限，请打开响应中的 /store/confirm/?code=... 完成确认。',
    recoveryEn: 'Quote exceeds per-run auto cap; open the returned /store/confirm/?code=... URL to approve.',
  },
  {
    httpStatus: 409,
    code: 'ACCOUNT_CHANGED',
    recoveryZh: '会话活跃计费主体已切换，客户端须丢弃旧草稿并按新主体重新发起报价。',
    recoveryEn: 'Active billing subject changed; clear cached draft state and re-quote under the active subject.',
  },
  {
    httpStatus: 409,
    code: 'INDEPENDENT_RECIPIENT_REQUIRED',
    recoveryZh: '关联至获准事项的交付物须由非发起人的独立接收人验收，生成者不可自验。',
    recoveryEn: 'Matter-linked deliverables must be accepted by an independent recipient, never self-accepted.',
  },
  {
    httpStatus: 410,
    code: 'DEVICE_CODE_EXPIRED',
    recoveryZh: '8 位设备码已超过 15 分钟有效期，请在本地 CLI 重新生成新设备码。',
    recoveryEn: '8-character device code exceeded its 15-minute TTL; request a fresh code from your CLI.',
  },
  {
    httpStatus: 413,
    code: 'FILE_TOO_LARGE_21MB',
    recoveryZh: '输入资料超过 21 MB（或申诉附件超过 5 MB），请拆分或压缩后重传。',
    recoveryEn: 'Upload exceeds 21 MB input limit (or 5 MB appeal limit); compress or split files.',
  },
  {
    httpStatus: 422,
    code: 'INVALID_MATTER_REF',
    recoveryZh: '事项引用仅接受 #M-三位至八位数字（如 #M-204），拒绝自由文本与商品 ASIN。',
    recoveryEn: 'Matter binding accepts only #M-<3-8 digits> (e.g. #M-204) and rejects free text or ASINs.',
  },
  {
    httpStatus: 503,
    code: 'ENGINE_GATE_NOT_READY',
    recoveryZh: '运行时引擎处于筹备或配额受阻态，请改用 /store/trial/ 公开合成样例试跑。',
    recoveryEn: 'Runtime engine gate is not ready; use /store/trial/ public synthetic benchmarks instead.',
  },
] as const;

/* -------------------------------------------------------------------------- */
/* Console Demo Ledger & API Key Preview Records (Only Shown in Explicit      */
/* Preview or Authenticated Session — NEVER Shown as Fake Guest Balance!)     */
/* -------------------------------------------------------------------------- */

export interface ConsoleUsageBreakdownRow {
  readonly id: string;
  readonly groupKind: 'source' | 'workflow' | 'key';
  readonly labelZh: string;
  readonly labelEn: string;
  readonly runsCount: number;
  readonly billableUnits: number;
  readonly reservedCredits: number;
  readonly monthChargedCredits: number;
  readonly refundedCredits: number;
}

export interface ConsoleApiKeyItemDto {
  readonly id: string;
  readonly name: string;
  readonly maskedPrefix: string;
  readonly status: 'active' | 'rotating_24h_grace' | 'revoked';
  readonly perRunCap: number;
  readonly monthlyBudget: number;
  readonly monthUsed: number;
  readonly ttlDays: 90 | 180 | 365;
  readonly workflows: readonly string[];
  readonly lastUsedAt: string;
  readonly createdAt: string;
}

export interface ConsoleKeyCallLogDto {
  readonly callId: string;
  readonly keyId: string;
  readonly timestamp: string;
  readonly toolOrEndpoint: string;
  readonly workflowSlug: string;
  readonly httpStatus: number;
  readonly creditsDelta: number;
  readonly latencyMs: number;
}

export const DEMO_USAGE_BREAKDOWN: readonly ConsoleUsageBreakdownRow[] = [
  {
    id: 'src-web-standalone',
    groupKind: 'source',
    labelZh: '网页远程运行舱 (standalone 独立留存)',
    labelEn: 'Web Remote Pod (standalone retention)',
    runsCount: 6,
    billableUnits: 19,
    reservedCredits: 160,
    monthChargedCredits: 285,
    refundedCredits: 30,
  },
  {
    id: 'src-mcp-cli',
    groupKind: 'source',
    labelZh: 'MCP / CLI 设备码只读密钥调用',
    labelEn: 'MCP / CLI Device-Authorized Read-Only Keys',
    runsCount: 4,
    billableUnits: 11,
    reservedCredits: 0,
    monthChargedCredits: 165,
    refundedCredits: 0,
  },
  {
    id: 'wf-content-review',
    groupKind: 'workflow',
    labelZh: '工业级内容审核 (content-review)',
    labelEn: 'Industrial Content Review (content-review)',
    runsCount: 5,
    billableUnits: 18,
    reservedCredits: 0,
    monthChargedCredits: 210,
    refundedCredits: 30,
  },
  {
    id: 'wf-user-sentiment',
    groupKind: 'workflow',
    labelZh: '用户情感与差评归因分析 (user-sentiment-analysis)',
    labelEn: 'Customer Sentiment Analysis (user-sentiment-analysis)',
    runsCount: 3,
    billableUnits: 9,
    reservedCredits: 0,
    monthChargedCredits: 240,
    refundedCredits: 0,
  },
  {
    id: 'wf-ad-diagnosis',
    groupKind: 'workflow',
    labelZh: '跨渠道广告花费归因诊断 (ad-diagnosis)',
    labelEn: 'Cross-Channel Ad Attribution Diagnosis (ad-diagnosis)',
    runsCount: 2,
    billableUnits: 3,
    reservedCredits: 160,
    monthChargedCredits: 0,
    refundedCredits: 0,
  },
  {
    id: 'key-mac-claude',
    groupKind: 'key',
    labelZh: 'Mac Studio · Claude Code 只读巡检 (sk-sage-••••7f2a)',
    labelEn: 'Mac Studio · Claude Code Read-Only Audit (sk-sage-••••7f2a)',
    runsCount: 3,
    billableUnits: 8,
    reservedCredits: 0,
    monthChargedCredits: 120,
    refundedCredits: 0,
  },
  {
    id: 'key-ci-precheck',
    groupKind: 'key',
    labelZh: '素材发版前合规预审脚本 (sk-sage-••••3c9e)',
    labelEn: 'Pre-Publish Creative Audit Script (sk-sage-••••3c9e)',
    runsCount: 1,
    billableUnits: 3,
    reservedCredits: 0,
    monthChargedCredits: 45,
    refundedCredits: 0,
  },
];

export const DEMO_API_KEYS: readonly ConsoleApiKeyItemDto[] = [
  {
    id: 'key-01',
    name: 'Mac Studio · Claude Code 只读巡检',
    maskedPrefix: 'sk-sage-••••7f2a',
    status: 'active',
    perRunCap: 150,
    monthlyBudget: 2000,
    monthUsed: 120,
    ttlDays: 180,
    workflows: ['content-review', 'user-sentiment-analysis', 'voc-opportunity-insight'],
    lastUsedAt: '2026-12-18 09:48 UTC',
    createdAt: '2026-11-20',
  },
  {
    id: 'key-02',
    name: '素材发版前合规预审脚本',
    maskedPrefix: 'sk-sage-••••3c9e',
    status: 'rotating_24h_grace',
    perRunCap: 90,
    monthlyBudget: 1200,
    monthUsed: 45,
    ttlDays: 90,
    workflows: ['content-review'],
    lastUsedAt: '2026-12-18 08:12 UTC',
    createdAt: '2026-10-15',
  },
];

export const DEMO_KEY_CALL_LOGS: readonly ConsoleKeyCallLogDto[] = [
  {
    callId: 'call-901',
    keyId: 'key-01',
    timestamp: '2026-12-18 09:48:12 UTC',
    toolOrEndpoint: 'sage_create_fixed_quote',
    workflowSlug: 'content-review',
    httpStatus: 201,
    creditsDelta: 0,
    latencyMs: 142,
  },
  {
    callId: 'call-902',
    keyId: 'key-01',
    timestamp: '2026-12-18 09:48:35 UTC',
    toolOrEndpoint: 'sage_start_isolated_run',
    workflowSlug: 'content-review',
    httpStatus: 201,
    creditsDelta: -30,
    latencyMs: 318,
  },
  {
    callId: 'call-903',
    keyId: 'key-02',
    timestamp: '2026-12-18 08:12:04 UTC',
    toolOrEndpoint: 'sage_search_capabilities',
    workflowSlug: '—',
    httpStatus: 200,
    creditsDelta: 0,
    latencyMs: 64,
  },
];
