import type { AssetKind } from './static-slugs.ts';

export interface ProblemFamilyItem {
  readonly id: string;
  readonly labelZh: string;
  readonly labelEn: string;
  readonly descZh: string;
  readonly descEn: string;
  readonly relatedSlugs: readonly string[];
}

export interface L2SubdomainItem {
  readonly id: string;
  readonly labelZh: string;
  readonly labelEn: string;
  readonly tasksZh: readonly string[];
  readonly tasksEn: readonly string[];
}

export interface BusinessDomainTaxonomyItem {
  readonly id: number; // 1..10 strict integer ID
  readonly labelZh: string;
  readonly labelEn: string;
  readonly catalogAliasZh: string;
  readonly subdomains: readonly L2SubdomainItem[];
}

export interface AssetClassSpec {
  readonly kind: AssetKind;
  readonly wave: 1 | 2;
  readonly labelZh: string;
  readonly labelEn: string;
  readonly badgeZh: string;
  readonly badgeEn: string;
  readonly summaryZh: string;
  readonly summaryEn: string;
  readonly wave2AdmissionHintZh: string;
  readonly wave2AdmissionHintEn: string;
}

export const PROBLEM_FAMILIES: readonly ProblemFamilyItem[] = [
  {
    id: 'pf-compliance-audit',
    labelZh: '图文与宣称合规预审',
    labelEn: 'Visual & Claim Compliance Pre-Audit',
    descZh: '上架前核验主图留白、功能宣称禁用词与多站点标签规范',
    descEn: 'Pre-launch verification of image safety margins, restricted claims, and locale labels',
    relatedSlugs: ['content-review', 'creative-compliance-workbench', 'platform-general-compliance-pack', 'multi-market-locale-glossary'],
  },
  {
    id: 'pf-return-sentiment',
    labelZh: '差评与退货动因诊断',
    labelEn: 'Negative Review & Return Driver Diagnosis',
    descZh: '从公开退货反馈中定位尺码、包装破损与说明歧义主因',
    descEn: 'Isolates sizing, packaging damage, and manual ambiguity drivers from public reviews',
    relatedSlugs: ['user-sentiment-analysis', 'review-topic-clustering'],
  },
  {
    id: 'pf-voc-opportunity',
    labelZh: '品类痛点与新品机会洞察',
    labelEn: 'Category Pain Points & Product Opportunity',
    descZh: '提炼未被满足的消费场景缺口，支撑老品改良与新品立项',
    descEn: 'Extracts unmet usage scenarios to back product improvements and new launches',
    relatedSlugs: ['voc-opportunity-insight', 'review-topic-clustering'],
  },
  {
    id: 'pf-ad-attribution',
    labelZh: '跨渠道广告花费与归因异常',
    labelEn: 'Cross-Channel Ad Spend & Attribution Anomalies',
    descZh: '只读复盘多渠道花费异动、素材疲劳与转化漏斗断点',
    descEn: 'Read-only review of spend spikes, creative fatigue, and conversion drop-offs',
    relatedSlugs: ['ad-diagnosis'],
  },
  {
    id: 'pf-public-collection',
    labelZh: '公开市场与门店结构化采集',
    labelEn: 'Public Storefront Structured Data Collection',
    descZh: '仅对无需登录的公开商品与评价页面做去重采集与字段校验',
    descEn: 'Collects and validates records strictly from publicly accessible storefront pages',
    relatedSlugs: ['data-collect', 'store-remote-mcp-gateway'],
  },
  {
    id: 'pf-brand-nps',
    labelZh: '品牌口碑与代理推荐值测算',
    labelEn: 'Brand Reputation & Proxy NPS Estimation',
    descZh: '基于公开星级与评价极性估算口碑置信区间，明示非实名问卷',
    descEn: 'Estimates proxy recommendation intervals from public ratings with confidence bounds',
    relatedSlugs: ['voc-nps-estimation'],
  },
  {
    id: 'pf-video-creative',
    labelZh: '短视频分镜与钩子结构拆解',
    labelEn: 'Short-Video Storyboard & Hook Teardown',
    descZh: '拆解前三秒钩子、证据节奏与合规风险提示，输出原创拍摄提纲',
    descEn: 'Deconstructs 3-second hooks and proof pacing into original shooting outlines',
    relatedSlugs: ['storyboard', 'viral-remake'],
  },
  {
    id: 'pf-policy-readiness',
    labelZh: '多站点环保税务与政策准入',
    labelEn: 'Multi-Market EPR, Tax & Policy Readiness',
    descZh: '核对新站点环保包装责任、禁限售清单与本土化合规词表储备',
    descEn: 'Checks environmental packaging rules, restricted items, and local compliance glossaries',
    relatedSlugs: ['multi-market-locale-glossary', 'platform-general-compliance-pack'],
  },
] as const;

/**
 * 10 Business Domains -> exact 52 L2 subdomains -> exact 117 L3 concrete seller business tasks.
 * Pure numeric IDs 1..10; zero internal R&D codes.
 */
export const TEN_BUSINESS_DOMAINS: readonly BusinessDomainTaxonomyItem[] = [
  {
    id: 1,
    labelZh: '新市场进入',
    labelEn: 'New Market Entry',
    catalogAliasZh: '新市场进入',
    subdomains: [
      {
        id: '1-1',
        labelZh: '站点容量与竞争格局评估',
        labelEn: 'Market Sizing & Competitive Landscape',
        tasksZh: ['目标国家品类公开容量初筛', '头部公开商品价格带分布核对', '季节性需求波峰日历梳理'],
        tasksEn: ['Public category volume screening', 'Top listing price-band distribution check', 'Seasonal demand calendar mapping'],
      },
      {
        id: '1-2',
        labelZh: '消费者文化与语言习惯适配',
        labelEn: 'Cultural & Linguistic Localization',
        tasksZh: ['本土消费痛点高频表达提炼', '多语种尺码与度量单位换算核查'],
        tasksEn: ['Local consumer pain-point phrasing', 'Multi-locale sizing & unit conversion audit'],
      },
      {
        id: '1-3',
        labelZh: '渠道入驻模式对比',
        labelEn: 'Channel Entry Mode Comparison',
        tasksZh: ['第三方平台与独立站组合测算', '新站点首批测试选品清单比选'],
        tasksEn: ['Marketplace vs DTC mix comparison', 'Pilot SKU shortlist selection'],
      },
      {
        id: '1-4',
        labelZh: '本土定价与税费毛利预演',
        labelEn: 'Local Pricing & Landed Margin Rehearsal',
        tasksZh: ['含关税与尾程运费到岸毛利试算', '本土心理价位尾数策略验证', '促销折扣叠加击穿底价预警'],
        tasksEn: ['Landed margin calculation with duties', 'Local psychological price-point check', 'Stacked-discount floor-price warning'],
      },
      {
        id: '1-5',
        labelZh: '冷启动里程碑复盘',
        labelEn: 'Cold-Start Milestone Review',
        tasksZh: ['首 30 天种子口碑健康度盘点', '新站点继续投入或止损评估'],
        tasksEn: ['First 30-day seed review health audit', 'Go/no-go continuation review'],
      },
    ],
  },
  {
    id: 2,
    labelZh: '产品与创新',
    labelEn: 'Product & Innovation',
    catalogAliasZh: '产品与创新',
    subdomains: [
      {
        id: '2-1',
        labelZh: '客户之声需求挖掘',
        labelEn: 'Voice-of-Customer Need Mining',
        tasksZh: ['公开评论未满足痛点聚类', '高频使用场景缺口矩阵提取', '竞品改良呼声优先级排序'],
        tasksEn: ['Unmet pain-point clustering', 'Usage scenario gap extraction', 'Improvement request prioritization'],
      },
      {
        id: '2-2',
        labelZh: '新品定义与卖点收敛',
        labelEn: 'Product Definition & Value Proposition',
        tasksZh: ['核心差异化卖点三句提炼', '目标人群购买异议预判清单'],
        tasksEn: ['Core differentiator distillation', 'Buyer objection checklist'],
      },
      {
        id: '2-3',
        labelZh: '商品图文与包装合规预审',
        labelEn: 'Visual & Packaging Compliance Audit',
        tasksZh: ['主图主体安全距离逐图测量', '功能宣称绝对化与医疗暗示核查', '包装背标认证标识清晰度预检'],
        tasksEn: ['Hero image safety margin measurement', 'Restricted & medical claim check', 'Back-label certification legibility audit'],
      },
      {
        id: '2-4',
        labelZh: '老品迭代与缺陷闭环',
        labelEn: 'Product Iteration & Defect Closure',
        tasksZh: ['批次质量差评诱因定位', '说明书图文易读性改良核对'],
        tasksEn: ['Batch defect review root-cause check', 'User manual readability improvement'],
      },
      {
        id: '2-5',
        labelZh: '产品线组合梯度梳理',
        labelEn: 'Assortment Tier Architecture',
        tasksZh: ['引流款与利润款角色划分', '冗余长尾变体精简评估'],
        tasksEn: ['Traffic vs margin SKU tiering', 'Redundant variant pruning review'],
      },
      {
        id: '2-6',
        labelZh: '样品试用反馈结构化归档',
        labelEn: 'Sample Trial Feedback Structuring',
        tasksZh: ['早期体验官测评反馈标签化归类'],
        tasksEn: ['Early tester feedback tagging'],
      },
    ],
  },
  {
    id: 3,
    labelZh: '品牌与增长',
    labelEn: 'Brand & Growth',
    catalogAliasZh: '品牌与增长',
    subdomains: [
      {
        id: '3-1',
        labelZh: '品牌叙事与调性一致性',
        labelEn: 'Brand Narrative & Tone Consistency',
        tasksZh: ['跨站点品牌核心主张统一核对', '视觉色彩与字体规范偏离巡检'],
        tasksEn: ['Cross-site value proposition alignment', 'Visual palette & typography drift check'],
      },
      {
        id: '3-2',
        labelZh: '公开口碑健康度追踪',
        labelEn: 'Public Reputation Health Tracking',
        tasksZh: ['公开社区品牌提及情感极性统计', '突发负面话题早期预警摘要'],
        tasksEn: ['Public community sentiment polarity stats', 'Emerging negative topic early summary'],
      },
      {
        id: '3-3',
        labelZh: '增长飞轮漏斗诊断',
        labelEn: 'Growth Flywheel Funnel Diagnosis',
        tasksZh: ['新客首购到复购流失节点拆解', '跨品类连带购买机会识别', '会员分层活跃度只读复盘'],
        tasksEn: ['First-to-repeat purchase drop-off analysis', 'Cross-category attach opportunity find', 'Loyalty tier activity read-only review'],
      },
      {
        id: '3-4',
        labelZh: '红人合作内容契合度评估',
        labelEn: 'Creator Content Fit Evaluation',
        tasksZh: ['公开达人往期内容调性匹配初筛', '合作种草视频卖点传达完整度核对'],
        tasksEn: ['Creator public content tone screening', 'Sponsored video key-message coverage check'],
      },
      {
        id: '3-5',
        labelZh: '大促战役主题策划复盘',
        labelEn: 'Seasonal Campaign Theme Post-Mortem',
        tasksZh: ['黑五网一核心主张转化效率复盘', '节日礼盒包装话题热度归因'],
        tasksEn: ['Peak-season campaign theme post-mortem', 'Holiday gift-box buzz attribution'],
      },
      {
        id: '3-6',
        labelZh: '品牌资产沉淀盘点',
        labelEn: 'Brand Asset Inventory',
        tasksZh: ['高转化实拍证言素材归档盘点', '品牌常见问题权威答复口径更新'],
        tasksEn: ['High-converting testimonial archiving', 'Canonical brand FAQ refresh'],
      },
    ],
  },
  {
    id: 4,
    labelZh: '渠道经营',
    labelEn: 'Channel Operations',
    catalogAliasZh: '渠道经营',
    subdomains: [
      {
        id: '4-1',
        labelZh: '平台商品详情页转化诊断',
        labelEn: 'Marketplace Listing Conversion Audit',
        tasksZh: ['标题五点描述核心词覆盖核查', 'A+ 图文对比表信息完整度巡检', '评论区买家高频追问反哺详情页'],
        tasksEn: ['Title & bullet keyword coverage audit', 'Enhanced content comparison chart check', 'Q&A recurring question listing update'],
      },
      {
        id: '4-2',
        labelZh: '独立站着陆页体验核查',
        labelEn: 'DTC Landing Page Experience Check',
        tasksZh: ['移动端首屏核心卖点与信任徽标检查', '结账前运费与退换政策透明度核对'],
        tasksEn: ['Mobile above-the-fold trust badge check', 'Pre-checkout shipping & return clarity'],
      },
      {
        id: '4-3',
        labelZh: '公开市场价格与促销监测',
        labelEn: 'Public Price & Deal Monitoring',
        tasksZh: ['公开竞品日常价与闪促频次统计', '跨渠道同款商品价差偏离预警'],
        tasksEn: ['Public price & lightning-deal cadence stats', 'Cross-channel price parity alert'],
      },
      {
        id: '4-4',
        labelZh: '社交电商橱窗与直播选品',
        labelEn: 'Social Commerce Showcase Curation',
        tasksZh: ['短视频挂车商品点击转化归因', '直播间口播禁用宣称词预审'],
        tasksEn: ['Short-video product anchor conversion review', 'Livestream script restricted-claim check'],
      },
      {
        id: '4-5',
        labelZh: '店铺绩效健康指标只读巡检',
        labelEn: 'Storefront Health Metric Inspection',
        tasksZh: ['导出绩效报表异常波动归因摘要', '商品违规下架申诉举证材料清单梳理'],
        tasksEn: ['Exported account-health anomaly summary', 'Listing reinstatement evidence checklist'],
      },
      {
        id: '4-6',
        labelZh: '多站点目录同步核对',
        labelEn: 'Multi-Storefront Catalog Parity Check',
        tasksZh: ['父子变体绑定关系一致性核查', '多站点缺货变体流量承接评估'],
        tasksEn: ['Parent-child variation integrity check', 'Out-of-stock variant traffic spillover check'],
      },
    ],
  },
  {
    id: 5,
    labelZh: '营销与投放',
    labelEn: 'Marketing & Paid Media',
    catalogAliasZh: '品牌与增长',
    subdomains: [
      {
        id: '5-1',
        labelZh: '站内搜索广告效率诊断',
        labelEn: 'Marketplace Search Ads Diagnosis',
        tasksZh: ['高花费零转化搜索词只读识别', '品牌词与品类词预算配比健康核对', '广告位溢价产出性价比复盘'],
        tasksEn: ['High-spend zero-order query detection', 'Branded vs generic budget ratio check', 'Placement bid multiplier ROI review'],
      },
      {
        id: '5-2',
        labelZh: '社媒信息流投放归因',
        labelEn: 'Paid Social Attribution Review',
        tasksZh: ['素材前三秒完播率与点击率断层分析', '受众包频次过高疲劳预警', '跨平台归因口径差异对账摘要'],
        tasksEn: ['Hook hold-rate vs CTR drop-off analysis', 'Audience frequency fatigue warning', 'Cross-platform attribution reconciliation'],
      },
      {
        id: '5-3',
        labelZh: '促销优惠券投产复盘',
        labelEn: 'Coupon & Promotion ROI Post-Mortem',
        tasksZh: ['优惠券核销率与自然单蚕食测算', '会员专享折扣增量贡献评估'],
        tasksEn: ['Coupon redemption & cannibalization check', 'Member-exclusive discount lift review'],
      },
      {
        id: '5-4',
        labelZh: '站外引流落地承接核对',
        labelEn: 'Off-Site Traffic Landing Alignment',
        tasksZh: ['广告承诺卖点与落地页首图一致性检查', '联盟营销渠道有效新客占比复盘'],
        tasksEn: ['Ad promise vs landing hero consistency', 'Affiliate new-to-brand share review'],
      },
      {
        id: '5-5',
        labelZh: '月度投放预算分配沙盘',
        labelEn: 'Monthly Media Budget Sandbox',
        tasksZh: ['淡旺季渠道预算弹性区间推演', '投放异常止损阈值建议书生成'],
        tasksEn: ['Peak/off-peak budget elasticity modeling', 'Spend anomaly circuit-breaker memo'],
      },
    ],
  },
  {
    id: 6,
    labelZh: '内容与创意',
    labelEn: 'Content & Creative',
    catalogAliasZh: '品牌与增长',
    subdomains: [
      {
        id: '6-1',
        labelZh: '短视频分镜脚本结构化设计',
        labelEn: 'Short-Video Storyboard Structuring',
        tasksZh: ['卖点痛点对白分镜脚本生成', '画面景别时长与字幕节奏编排', '拍摄道具与场景准备清单输出'],
        tasksEn: ['Pain-to-benefit storyboard generation', 'Shot duration & caption pacing layout', 'Shooting prop & scene checklist'],
      },
      {
        id: '6-2',
        labelZh: '高互动视频结构拆解改写',
        labelEn: 'High-Engagement Video Teardown',
        tasksZh: ['公开热门视频前三秒视觉钩子拆解', '证据演示段落转为自有品牌原创提纲'],
        tasksEn: ['Public viral 3-second hook breakdown', 'Proof segment adaptation to original brief'],
      },
      {
        id: '6-3',
        labelZh: '多场景商品静物与生活图规划',
        labelEn: 'Product & Lifestyle Visual Planning',
        tasksZh: ['六张附图功能角色分工策划', '尺寸对比图与包装清单图规范检查'],
        tasksEn: ['Six-slot secondary image role planning', 'Dimension & what-is-in-box visual audit'],
      },
      {
        id: '6-4',
        labelZh: '多语种本土化文案润色核验',
        labelEn: 'Multilingual Copy Localization Audit',
        tasksZh: ['机翻生硬表达与文化禁忌词纠偏', '邮件营销主题行打开率要素检查'],
        tasksEn: ['Awkward translation & cultural taboo fix', 'Email subject-line engagement check'],
      },
      {
        id: '6-5',
        labelZh: '创意素材复用与版本归档',
        labelEn: 'Creative Asset Reuse & Versioning',
        tasksZh: ['高点击视觉元素标签化沉淀', '过期节日促销角标清理巡检'],
        tasksEn: ['High-CTR visual motif tagging', 'Expired seasonal badge cleanup check'],
      },
    ],
  },
  {
    id: 7,
    labelZh: '服务与体验',
    labelEn: 'Service & Customer Experience',
    catalogAliasZh: '服务与体验',
    subdomains: [
      {
        id: '7-1',
        labelZh: '退货原因与负向体验深潜',
        labelEn: 'Return Driver & Friction Deep-Dive',
        tasksZh: ['退货评价按质量尺码期望落差聚类', '包装破损与漏发配件高频证据摘录', '二次销售损失结构化整改优先级'],
        tasksEn: ['Return review clustering by defect/sizing', 'Packaging damage verbatim evidence extract', 'Resale-loss remediation prioritization'],
      },
      {
        id: '7-2',
        labelZh: '公开口碑代理净推荐值测算',
        labelEn: 'Proxy NPS & Confidence Estimation',
        tasksZh: ['公开星级分布转代理推荐区间测算', '推荐者与贬损者核心驱动词对比'],
        tasksEn: ['Star-rating to proxy NPS interval calc', 'Promoter vs detractor driver comparison'],
      },
      {
        id: '7-3',
        labelZh: '售前高频咨询知识库建设',
        labelEn: 'Pre-Sale FAQ Knowledge Curation',
        tasksZh: ['兼容性与尺寸选购常见疑问提炼', '多语种客服标准应答草稿审校'],
        tasksEn: ['Compatibility & sizing pre-sale FAQ extract', 'Multilingual support reply draft audit'],
      },
      {
        id: '7-4',
        labelZh: '售后排障指引优化',
        labelEn: 'Post-Purchase Troubleshooting Optimization',
        tasksZh: ['首次安装失败高频卡点图文指引优化', '保修政策透明告知合规检查'],
        tasksEn: ['First-time setup friction guide update', 'Warranty disclosure compliance check'],
      },
      {
        id: '7-5',
        labelZh: '客户体验月度复盘简报',
        labelEn: 'Monthly CX Executive Briefing',
        tasksZh: ['星级趋势异动与批次关联度复盘', '客服工单主题向产品研发反馈闭环'],
        tasksEn: ['Rating trend vs batch correlation review', 'Support ticket to R&D feedback loop'],
      },
    ],
  },
  {
    id: 8,
    labelZh: '供应与履约',
    labelEn: 'Supply & Fulfillment',
    catalogAliasZh: '供应与履约',
    subdomains: [
      {
        id: '8-1',
        labelZh: '多仓安全库存与断货风险预警',
        labelEn: 'Multi-Warehouse Stockout Risk Alerting',
        tasksZh: ['导出周转表测算断货风险窗口', '大促备货缓冲天数只读压力测试', '滞销冗余库龄分层清仓模拟'],
        tasksEn: ['Stockout window calc from turnover exports', 'Peak-season safety-stock stress test', 'Aging inventory clearance simulation'],
      },
      {
        id: '8-2',
        labelZh: '头程与尾程物流时效复盘',
        labelEn: 'First-Mile & Last-Mile SLA Review',
        tasksZh: ['港口拥堵与妥投延误差评关联分析', '轻小件包装减重降费空间测算'],
        tasksEn: ['Delivery delay vs negative review correlation', 'Dimensional weight packaging optimization'],
      },
      {
        id: '8-3',
        labelZh: '供应商批次质量一致性核对',
        labelEn: 'Supplier Batch Quality Consistency',
        tasksZh: ['出货检验缺陷项与终端退货交叉核对', '关键部件替代料变更风险清单'],
        tasksEn: ['QC defect vs customer return cross-check', 'Component substitution risk checklist'],
      },
      {
        id: '8-4',
        labelZh: '退件翻新与逆向物流评估',
        labelEn: 'Reverse Logistics & Refurbishment',
        tasksZh: ['海外仓退件可二次上架比例核算', '高退货率商品就地销毁与退运比选'],
        tasksEn: ['Return restocking eligibility calculation', 'Local disposal vs return-shipping comparison'],
      },
      {
        id: '8-5',
        labelZh: '履约异常应急预案推演',
        labelEn: 'Fulfillment Contingency Rehearsal',
        tasksZh: ['主力仓爆仓分流备用渠道预案', '极端天气延迟发货买家安抚口径草稿'],
        tasksEn: ['Warehouse overflow backup routing plan', 'Weather delay buyer notice draft'],
      },
    ],
  },
  {
    id: 9,
    labelZh: '财务与经营分析',
    labelEn: 'Finance & Business Analytics',
    catalogAliasZh: '经营与组织',
    subdomains: [
      {
        id: '9-1',
        labelZh: '单品全链路单位经济模型复盘',
        labelEn: 'SKU Unit Economics Post-Mortem',
        tasksZh: ['扣除退货广告仓储后的真实贡献毛利核算', '广告占比超标亏损商品红黄灯盘点', '汇率波动对多站点净利率敏感度测算'],
        tasksEn: ['Net contribution margin after returns & ads', 'Ad-heavy unprofitable SKU traffic-light audit', 'FX volatility net-margin sensitivity calc'],
      },
      {
        id: '9-2',
        labelZh: '平台账单与佣金差异只读核对',
        labelEn: 'Settlement & Fee Variance Reconciliation',
        tasksZh: ['尺寸重测导致配送费跳档异常筛查', '长期仓储附加费即将触发批次提醒'],
        tasksEn: ['Fee-tier jump detection from re-measurement', 'Aged-inventory surcharge upcoming alert'],
      },
      {
        id: '9-3',
        labelZh: '现金流周转与采购回款推演',
        labelEn: 'Cash Conversion Cycle Modeling',
        tasksZh: ['账期错配下的旺季备货资金峰值估算', '促销降价去库存回笼现金效率对比', '多主体共享额度预算消耗月度对账'],
        tasksEn: ['Peak inventory working-capital peak estimate', 'Markdown cash-recovery efficiency check', 'Shared credit budget monthly reconciliation'],
      },
      {
        id: '9-4',
        labelZh: '经营周报与管理层决策摘要',
        labelEn: 'Weekly Executive Operating Brief',
        tasksZh: ['跨渠道核心指标异动归因一页纸', '下周重点事项优先级与资源分配建议'],
        tasksEn: ['One-page cross-channel KPI variance brief', 'Next-week priority & resource allocation memo'],
      },
    ],
  },
  {
    id: 10,
    labelZh: '出海准备与政策',
    labelEn: 'Global Readiness & Policy Compliance',
    catalogAliasZh: '经营与组织',
    subdomains: [
      {
        id: '10-1',
        labelZh: '欧洲与多国生产者责任延伸合规',
        labelEn: 'EPR & Environmental Packaging Compliance',
        tasksZh: ['德国法国包装法与电池回收标识核查', '电子电气设备回收注册品类自查', '环保可降解宣称佐证要求核对'],
        tasksEn: ['DE/FR packaging & battery EPR mark check', 'WEEE category registration self-audit', 'Eco-friendly claim substantiation check'],
      },
      {
        id: '10-2',
        labelZh: '知识产权与外观专利公开排查',
        labelEn: 'IP & Design Patent Public Screening',
        tasksZh: ['目标市场公开外观专利图文近似初筛', '商品标题与描述潜在商标词误用扫描'],
        tasksEn: ['Public design-patent visual similarity screen', 'Title & bullet trademark misuse scan'],
      },
      {
        id: '10-3',
        labelZh: '产品安全认证与禁限售准入',
        labelEn: 'Product Safety & Restricted Item Gate',
        tasksZh: ['婴童玩具与接触食品材质认证清单核查', '带电与磁性商品航空运输文件预检'],
        tasksEn: ['Child & food-contact safety cert checklist', 'Battery & magnetic air-transport doc precheck'],
      },
      {
        id: '10-4',
        labelZh: '跨境税务与海关编码合规预检',
        labelEn: 'Cross-Border Tax & HS Code Readiness',
        tasksZh: ['欧洲多国增值税申报口径只读核对', '进出口海关编码归类与原产地标签检查'],
        tasksEn: ['EU VAT filing rule read-only check', 'HS code classification & origin-label audit'],
      },
      {
        id: '10-5',
        labelZh: '消费者隐私与数据出境边界',
        labelEn: 'Consumer Privacy & Data Boundary',
        tasksZh: ['独立站追踪脚本告知合规自查', '公开评价采集零买家隐私触碰边界核验'],
        tasksEn: ['DTC cookie consent disclosure self-check', 'Zero-PII public review boundary verification'],
      },
    ],
  },
] as const;

export const SIX_ASSET_CLASSES: readonly AssetClassSpec[] = [
  {
    kind: 'workflow',
    wave: 1,
    labelZh: '工作流',
    labelEn: 'Workflows',
    badgeZh: '波 1 在供',
    badgeEn: 'Wave 1 Live',
    summaryZh: '按可核验结果单元计费的端到端经营分析与预审流水线，支持合成样例试跑与 72h 申诉保护。',
    summaryEn: 'End-to-end outcome-billed operational pipelines with synthetic sample trials and 72h appeal protection.',
    wave2AdmissionHintZh: '请说明期望输入文件格式、明确交付报告颗粒度以及不能越权的只读红线，平台将评估结果可度量性。',
    wave2AdmissionHintEn: 'Specify expected input file formats, deliverable report granularity, and read-only boundaries.',
  },
  {
    kind: 'workbench',
    wave: 2,
    labelZh: '工作台',
    labelEn: 'Workbenches',
    badgeZh: '波 2 显式缺口',
    badgeEn: 'Wave 2 Explicit Gap',
    summaryZh: '面向专项复核与人机协同标注的多视图桌面工作空间（波 2 规划储备，当前仅展示规格与收集缺口）。',
    summaryEn: 'Multi-pane collaborative review workspaces planned for Wave 2 (spec preview & gap intake only).',
    wave2AdmissionHintZh: '工作台类需求请重点描述团队日常复核工位分工、高频比对视图与需要保留的人工终裁节点。',
    wave2AdmissionHintEn: 'Describe team review roles, side-by-side comparison views, and required human sign-off checkpoints.',
  },
  {
    kind: 'skill',
    wave: 2,
    labelZh: '技能包',
    labelEn: 'Skill Packs',
    badgeZh: '波 2 显式缺口',
    badgeEn: 'Wave 2 Explicit Gap',
    summaryZh: '可被多条工作流或专家职责复用的单一原子测算与规则识别能力（波 2 显式缺口）。',
    summaryEn: 'Reusable atomic measurement and rule-detection skills shared across workflows (Wave 2 explicit gap).',
    wave2AdmissionHintZh: '技能包类需求请聚焦单一确定性测算动作（如尺寸留白测量、主题聚类或置信区间计算）及输入输出字段。',
    wave2AdmissionHintEn: 'Focus on a single deterministic operation and its structured input/output fields.',
  },
  {
    kind: 'knowledge_base',
    wave: 2,
    labelZh: '正式知识库',
    labelEn: 'Official Knowledge Bases',
    badgeZh: '波 2 显式缺口',
    badgeEn: 'Wave 2 Explicit Gap',
    summaryZh: '经法务与行业双审的公开平台规则、站点政策与方法论基准库，按公开治理层级挂载（零企业私密语料混入）。',
    summaryEn: 'Curated public marketplace rules, locale policies, and methodology packs with zero private tenant data.',
    wave2AdmissionHintZh: '正式知识库仅收录公开可溯源的平台规则、行业法规与标准方法论，严禁附带任何企业内部私密文档或客户名单。',
    wave2AdmissionHintEn: 'Official knowledge bases accept only publicly verifiable marketplace rules and regulations; never attach private files.',
  },
  {
    kind: 'extension_package',
    wave: 2,
    labelZh: '扩展包',
    labelEn: 'Extension Packages',
    badgeZh: '波 2 显式缺口',
    badgeEn: 'Wave 2 Explicit Gap',
    summaryZh: '针对特定细分品类（如母婴、带电家电）或特定国家站点的增量词表与审核量表插件（波 2 显式缺口）。',
    summaryEn: 'Category-specific rubrics and multi-locale restricted-claim glossaries (Wave 2 explicit gap).',
    wave2AdmissionHintZh: '扩展包需求请注明目标细分品类、目标国家站点代码（如 US / DE / JP）及需叠加的行业专属合规规则维度。',
    wave2AdmissionHintEn: 'Indicate target product category, ISO market codes, and domain-specific compliance rubric dimensions.',
  },
  {
    kind: 'tool_service',
    wave: 2,
    labelZh: '连接与工具服务',
    labelEn: 'Connectors & Tool Services',
    badgeZh: '波 2 显式缺口',
    badgeEn: 'Wave 2 Explicit Gap',
    summaryZh: '严格锁定只读权限上限的数据源连接预检与外部 AI 助手远程受控网关服务（波 2 显式缺口）。',
    summaryEn: 'Read-only data connectors and controlled remote MCP gateway tool services (Wave 2 explicit gap).',
    wave2AdmissionHintZh: '连接与工具服务严格遵守只读权限上限，不承接任何自动改价、改预算、删评或绕过平台登录态抓取的需求。',
    wave2AdmissionHintEn: 'Connectors enforce a strict read-only ceiling; automated price writes or login-bypass scraping are never undertaken.',
  },
] as const;

export function countTaxonomyTotals(): {
  readonly domains: number;
  readonly subdomains: number;
  readonly tasks: number;
} {
  let subdomains = 0;
  let tasks = 0;
  for (const domain of TEN_BUSINESS_DOMAINS) {
    subdomains += domain.subdomains.length;
    for (const sub of domain.subdomains) {
      tasks += sub.tasksZh.length;
    }
  }
  return {
    domains: TEN_BUSINESS_DOMAINS.length,
    subdomains,
    tasks,
  };
}

/**
 * Strictly parses an integer in 1..10 using Number.parseInt(v, 10) after
 * full-string digit validation so "1" (新市场进入) and "10" (出海准备与政策)
 * never collide via prefix matching and malformed strings ("8px", "5.5", "0", "11") return null.
 */
export function parseStrictBizDomainId(
  raw: string | null | undefined,
): number | null {
  if (typeof raw !== 'string') {
    return null;
  }
  const trimmed = raw.trim();
  if (!/^[0-9]{1,2}$/.test(trimmed)) {
    return null;
  }
  const parsed = Number.parseInt(trimmed, 10);
  if (!Number.isInteger(parsed) || parsed < 1 || parsed > 10) {
    return null;
  }
  return parsed;
}

export function parseStrictOneToTen(
  raw: string | null | undefined,
  fallback = 5,
): number {
  const parsed = parseStrictBizDomainId(raw);
  return parsed ?? fallback;
}

export function findBizDomainById(
  domainId: number | null | undefined,
): BusinessDomainTaxonomyItem | null {
  if (typeof domainId !== 'number') {
    return null;
  }
  return TEN_BUSINESS_DOMAINS.find((d) => d.id === domainId) ?? null;
}
