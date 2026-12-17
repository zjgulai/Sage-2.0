export type AssetKind =
  | 'workflow'
  | 'workbench'
  | 'skill'
  | 'knowledge_base'
  | 'extension_package'
  | 'tool_service';

export type SupplyState = 'runnable' | 'preparing' | 'explicit_gap';

export interface StaticCatalogSummaryItem {
  readonly slug: string;
  readonly aliases: readonly string[];
  readonly assetKind: AssetKind;
  readonly domainZh: string;
  readonly domainEn: string;
  readonly nameZh: string;
  readonly nameEn: string;
  readonly summaryZh: string;
  readonly summaryEn: string;
  readonly unitPriceCredits: number;
  readonly unitLabelZh: string;
  readonly unitLabelEn: string;
  readonly trialUnits: number;
  readonly supplyState: SupplyState;
  readonly version: string;
  readonly channels: readonly string[];
}

/**
 * 8 canonical Wave 1 StoreWorkflow items (consumed by CmdKPalette & route baseline checks).
 */
export const STATIC_WORKFLOW_ITEMS: readonly StaticCatalogSummaryItem[] = [
  {
    slug: 'content-review',
    aliases: ['industrial-content-audit'],
    assetKind: 'workflow',
    domainZh: '产品与创新',
    domainEn: 'Product & Innovation',
    nameZh: '工业级内容审核',
    nameEn: 'Industrial-Grade Content Review',
    summaryZh: '按设计规范与站点图文合规规则逐项测量安全距离，输出带条款依据的逐图审核报告。',
    summaryEn: 'Audits product and lifestyle imagery against visual safety margins and marketplace compliance clauses.',
    unitPriceCredits: 10,
    unitLabelZh: '每张图一份审核报告',
    unitLabelEn: 'per audited image report',
    trialUnits: 5,
    supplyState: 'runnable',
    version: '1.3.0',
    channels: ['amazon', 'shopify', 'tiktok_shop'],
  },
  {
    slug: 'storyboard',
    aliases: ['product-storyboard'],
    assetKind: 'workflow',
    domainZh: '内容与创意',
    domainEn: 'Content & Creative',
    nameZh: '商品分镜脚本设计',
    nameEn: 'Product Storyboard',
    summaryZh: '围绕商品核心卖点与目标受众生成结构化短视频分镜脚本、景别节奏与合规风险提示。',
    summaryEn: 'Generates structured short-video storyboards, shot pacing, and claim risk callouts from product highlights.',
    unitPriceCredits: 300,
    unitLabelZh: '每套完整分镜方案',
    unitLabelEn: 'per storyboard package',
    trialUnits: 0,
    supplyState: 'preparing',
    version: '1.1.0',
    channels: ['tiktok_shop', 'instagram', 'youtube'],
  },
  {
    slug: 'data-collect',
    aliases: ['external-data-collection'],
    assetKind: 'workflow',
    domainZh: '渠道经营',
    domainEn: 'Channel Operations',
    nameZh: '公开市场数据采集',
    nameEn: 'Public Market Data Collection',
    summaryZh: '仅针对无需登录即可公开访问的商品与评论页执行结构化采集、去重与字段校验。',
    summaryEn: 'Collects, deduplicates, and validates structured records exclusively from publicly accessible storefront pages.',
    unitPriceCredits: 1,
    unitLabelZh: '每条有效去重记录',
    unitLabelEn: 'per validated public record',
    trialUnits: 20,
    supplyState: 'runnable',
    version: '1.3.0',
    channels: ['amazon', 'shopify', 'reddit'],
  },
  {
    slug: 'ad-diagnosis',
    aliases: [],
    assetKind: 'workflow',
    domainZh: '营销与投放',
    domainEn: 'Marketing & Paid Media',
    nameZh: '广告投放归因诊断',
    nameEn: 'Ad Attribution Diagnosis',
    summaryZh: '基于导出的投放报表诊断花费异动、受众疲劳与转化漏斗断点，仅输出复盘建议不直接改价。',
    summaryEn: 'Diagnoses spend anomalies, creative fatigue, and funnel drop-offs from exported ad reports in read-only mode.',
    unitPriceCredits: 200,
    unitLabelZh: '每次跨活动诊断报告',
    unitLabelEn: 'per cross-campaign diagnostic report',
    trialUnits: 2,
    supplyState: 'runnable',
    version: '1.3.0',
    channels: ['meta_ads', 'tiktok_ads', 'google_ads'],
  },
  {
    slug: 'viral-remake',
    aliases: ['viral-video-replication'],
    assetKind: 'workflow',
    domainZh: '内容与创意',
    domainEn: 'Content & Creative',
    nameZh: '高互动视频结构拆解与原创改写',
    nameEn: 'High-Performing Video Teardown & Adaptation',
    summaryZh: '拆解公开高互动视频的前三秒钩子、证据节奏与行动号召，映射为自有品牌原创拍摄提纲。',
    summaryEn: 'Deconstructs public video hooks, proof pacing, and CTAs into an original shooting outline for your brand.',
    unitPriceCredits: 300,
    unitLabelZh: '每份原创改写提纲',
    unitLabelEn: 'per adapted shooting outline',
    trialUnits: 0,
    supplyState: 'preparing',
    version: '1.0.0',
    channels: ['tiktok_shop', 'youtube', 'instagram'],
  },
  {
    slug: 'user-sentiment-analysis',
    aliases: [],
    assetKind: 'workflow',
    domainZh: '服务与体验',
    domainEn: 'Service & Experience',
    nameZh: '用户情绪与退货动因分析',
    nameEn: 'Customer Sentiment & Return Driver Analysis',
    summaryZh: '按评论样本分层聚类正负向体验维度，关联差评原句引文并标记样本不足时的不确定区间。',
    summaryEn: 'Clusters customer reviews into sentiment and return-driver themes with verbatim evidence citations.',
    unitPriceCredits: 200,
    unitLabelZh: '每份分层情感诊断报告',
    unitLabelEn: 'per tiered sentiment report',
    trialUnits: 2,
    supplyState: 'runnable',
    version: '1.3.0',
    channels: ['amazon', 'shopify', 'tiktok_shop'],
  },
  {
    slug: 'voc-opportunity-insight',
    aliases: [],
    assetKind: 'workflow',
    domainZh: '产品与创新',
    domainEn: 'Product & Innovation',
    nameZh: '客户之声品类机会洞察',
    nameEn: 'Voice-of-Customer Opportunity Insight',
    summaryZh: '从公开用户反馈中提炼未被满足的改良痛点、使用场景缺口与下一代选品立项依据。',
    summaryEn: 'Extracts unmet product pain points, usage gaps, and next-generation improvement opportunities from public feedback.',
    unitPriceCredits: 200,
    unitLabelZh: '每份品类机会洞察报告',
    unitLabelEn: 'per opportunity insight report',
    trialUnits: 2,
    supplyState: 'runnable',
    version: '1.3.0',
    channels: ['amazon', 'reddit', 'youtube'],
  },
  {
    slug: 'voc-nps-estimation',
    aliases: [],
    assetKind: 'workflow',
    domainZh: '服务与体验',
    domainEn: 'Service & Experience',
    nameZh: '公开口碑代理净推荐值测算',
    nameEn: 'Public Review Proxy NPS Estimation',
    summaryZh: '基于公开评分与文本极性估算代理口碑推荐区间及置信度，明确区分代理测算与实名问卷。',
    summaryEn: 'Estimates proxy recommendation intervals and confidence bounds from public ratings and review polarity.',
    unitPriceCredits: 150,
    unitLabelZh: '每份口碑置信区间报告',
    unitLabelEn: 'per proxy confidence report',
    trialUnits: 2,
    supplyState: 'runnable',
    version: '1.3.0',
    channels: ['amazon', 'shopify', 'tiktok_shop'],
  },
] as const;

export const STATIC_WAVE2_REPRESENTATIVE_ITEMS: readonly StaticCatalogSummaryItem[] = [
  {
    slug: 'creative-compliance-workbench',
    aliases: [],
    assetKind: 'workbench',
    domainZh: '产品与创新',
    domainEn: 'Product & Innovation',
    nameZh: '商品视觉与宣称合规审核工作台',
    nameEn: 'Product Visual & Claim Compliance Workbench',
    summaryZh: '面向设计师与合规运营的并排图层比对、安全留白标尺与人工复核签字桌面工作台（波 2 显式缺口）。',
    summaryEn: 'Side-by-side visual layer diff, margin ruler, and human sign-off desktop workbench (Wave 2 explicit gap).',
    unitPriceCredits: 0,
    unitLabelZh: '波 2 规格预览',
    unitLabelEn: 'Wave 2 spec preview',
    trialUnits: 0,
    supplyState: 'explicit_gap',
    version: '0.9.0-preview',
    channels: ['amazon', 'shopify', 'tiktok_shop'],
  },
  {
    slug: 'review-topic-clustering',
    aliases: [],
    assetKind: 'skill',
    domainZh: '服务与体验',
    domainEn: 'Service & Experience',
    nameZh: '公开评论主题与退货动因聚类技能包',
    nameEn: 'Public Review Topic & Return Clustering Skill Pack',
    summaryZh: '确定性评价分句、极性打标与原句引文抽取原子技能（波 2 独立技能包显式缺口）。',
    summaryEn: 'Deterministic sentence segmentation, polarity tagging, and citation extraction skill (Wave 2 explicit gap).',
    unitPriceCredits: 0,
    unitLabelZh: '波 2 规格预览',
    unitLabelEn: 'Wave 2 spec preview',
    trialUnits: 0,
    supplyState: 'explicit_gap',
    version: '1.1.0-preview',
    channels: ['amazon', 'shopify', 'tiktok_shop'],
  },
  {
    slug: 'platform-general-compliance-pack',
    aliases: [],
    assetKind: 'knowledge_base',
    domainZh: '出海准备与政策',
    domainEn: 'Global Readiness & Policy Compliance',
    nameZh: '跨站点通用图文与宣称合规正式知识库',
    nameEn: 'Cross-Marketplace Visual & Claim Official Knowledge Base',
    summaryZh: '汇编公开可查的跨境电商主图规范、绝对化禁用词与安全警示标志基线（波 2 显式缺口）。',
    summaryEn: 'Curated public marketplace hero-image rules, restricted claims, and safety mark baselines (Wave 2 explicit gap).',
    unitPriceCredits: 0,
    unitLabelZh: '波 2 规格预览',
    unitLabelEn: 'Wave 2 spec preview',
    trialUnits: 0,
    supplyState: 'explicit_gap',
    version: '2026.12-baseline',
    channels: ['amazon', 'shopify', 'tiktok_shop'],
  },
  {
    slug: 'multi-market-locale-glossary',
    aliases: [],
    assetKind: 'extension_package',
    domainZh: '出海准备与政策',
    domainEn: 'Global Readiness & Policy Compliance',
    nameZh: '美欧日多站点合规词表与品类规则扩展包',
    nameEn: 'US / EU / JP Multi-Market Compliance Glossary Extension Pack',
    summaryZh: '叠加母婴喂养、便携家电等细分品类审核量表及美德日多语种禁用宣称词表插件（波 2 显式缺口）。',
    summaryEn: 'Adds vertical category rubrics and US/DE/JP restricted-claim glossaries (Wave 2 explicit gap).',
    unitPriceCredits: 0,
    unitLabelZh: '波 2 规格预览',
    unitLabelEn: 'Wave 2 spec preview',
    trialUnits: 0,
    supplyState: 'explicit_gap',
    version: '0.8.0-preview',
    channels: ['amazon', 'shopify', 'tiktok_shop'],
  },
  {
    slug: 'store-remote-mcp-gateway',
    aliases: [],
    assetKind: 'tool_service',
    domainZh: '渠道经营',
    domainEn: 'Channel Operations',
    nameZh: '外部 AI 助手受控 MCP 只读连接与工具服务',
    nameEn: 'Controlled Remote MCP Read-Only Connector & Tool Service',
    summaryZh: '支持通过设备码受限 Key 安全调用已授权工作流；自定义外部只读数据源连接器包列入波 2 显式缺口。',
    summaryEn: 'Controlled OAuth device-code MCP gateway; custom external read-only connectors tracked as Wave 2 gap.',
    unitPriceCredits: 0,
    unitLabelZh: '波 2 规格预览',
    unitLabelEn: 'Wave 2 spec preview',
    trialUnits: 0,
    supplyState: 'explicit_gap',
    version: '1.0.0-spec',
    channels: ['amazon', 'shopify', 'tiktok_shop', 'meta_ads'],
  },
] as const;

export const ALL_STATIC_CATALOG_SUMMARIES: readonly StaticCatalogSummaryItem[] = [
  ...STATIC_WORKFLOW_ITEMS,
  ...STATIC_WAVE2_REPRESENTATIVE_ITEMS,
];

/**
 * Pre-renders all 8 Wave 1 workflows + 5 Wave 2 representative assets + 4 legacy aliases
 * so clicking any Wave 1 or Wave 2 card or visiting legacy alias paths yields 0 broken links.
 */
export const PRE_RENDERED_DETAIL_SLUGS: readonly string[] = [
  ...ALL_STATIC_CATALOG_SUMMARIES.map((item) => item.slug),
  ...STATIC_WORKFLOW_ITEMS.flatMap((item) => item.aliases),
];

export const SLUG_ALIAS_MAP: Readonly<Record<string, string>> = Object.freeze(
  ALL_STATIC_CATALOG_SUMMARIES.reduce<Record<string, string>>((acc, item) => {
    acc[item.slug] = item.slug;
    for (const alias of item.aliases) {
      acc[alias] = item.slug;
    }
    return acc;
  }, {}),
);

export function resolveCatalogItemBySlug(
  rawSlug: string | null | undefined,
): StaticCatalogSummaryItem {
  const normalized = (rawSlug ?? '').trim().toLowerCase();
  const canonical = SLUG_ALIAS_MAP[normalized] ?? 'content-review';
  return (
    ALL_STATIC_CATALOG_SUMMARIES.find((item) => item.slug === canonical) ??
    STATIC_WORKFLOW_ITEMS[0]!
  );
}
