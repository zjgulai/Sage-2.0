import type { CatalogAssetDto } from './catalog-types.ts';

export type PlanTierFilterKey = 'all' | 'free' | 'pro' | 'pro_plus' | 'ultra';

export const PLAN_TIER_FILTER_KEYS: readonly PlanTierFilterKey[] = [
  'all', 'free', 'pro', 'pro_plus', 'ultra',
];

export const STARTER_PACK_MAX_ITEMS = 24;

export interface SkillStarterPackDefinition {
  readonly id: string;
  readonly titleZh: string;
  readonly titleEn: string;
  readonly summaryZh: string;
  readonly summaryEn: string;
  readonly coreSlugs: readonly string[];
  readonly autoExpandPrefixes: readonly string[];
}

export interface ResolvedSkillStarterPack extends SkillStarterPackDefinition {
  readonly allRunnableSkills: readonly CatalogAssetDto[];
  readonly installableSkills: readonly CatalogAssetDto[];
  readonly lockedUpgradeSkills: readonly CatalogAssetDto[];
}

export const SKILL_STARTER_PACKS: readonly SkillStarterPackDefinition[] = [
  {
    id: 'amazon-bestseller-kit',
    titleZh: '亚马逊精品爆单包',
    titleEn: 'Amazon Bestseller Launch Kit',
    summaryZh: '覆盖选品评估、主图点击层级、卖点压测与多语种重构。',
    summaryEn: 'Covers niche scoring, hero-image hierarchy, copy testing, and localization.',
    coreSlugs: [
      'category-size-concentration-check',
      'niche-demand-entry-scorer',
      'competitor-weakness-positioning-matrix',
      'new-product-spec-differentiation-card',
      'hero-image-click-hierarchy-brief',
      'bullet-aplus-conversion-stress-test',
      'organic-rank-longtail-coverage-audit',
      'quad-locale-native-listing-rewrite',
      'safety-distance-measure',
      'customer-review-evidence-audit',
    ],
    autoExpandPrefixes: ['rd-', 'omni-', 'price-'],
  },
  {
    id: 'tiktok-viral-creator-kit',
    titleZh: 'TikTok 短视频与达人增长包',
    titleEn: 'TikTok Short-Video & Creator Growth Kit',
    summaryZh: '聚焦分镜拆解、钩子疲劳评估、达人分层建联与直播节奏复盘。',
    summaryEn: 'Focuses on storyboard teardown, hook fatigue, creator vetting, and livestream pacing.',
    coreSlugs: [
      'short-video-storyboard-deconstructor',
      'video-hook-fatigue-scorecard',
      'ugc-review-remix-script-checklist',
      'creator-outreach-vetting-tier-card',
      'livestream-script-pacing-review',
      'monthly-content-matrix-calendar',
      'social-comment-engagement-deescalation',
      'campaign-stoploss-scaling-card',
    ],
    autoExpandPrefixes: ['omni-', 'crm-'],
  },
  {
    id: 'dtc-shopify-ltv-kit',
    titleZh: '独立站 DTC 与私域复购包',
    titleEn: 'DTC Storefront & Retention LTV Kit',
    summaryZh: '打通货盘漏斗复盘、售前答疑引导、口碑聚类与投放异动诊断。',
    summaryEn: 'Connects storefront funnels, presales guidance, review clustering, and ROAS checks.',
    coreSlugs: [
      'storefront-catalog-funnel-review',
      'cold-start-pmf-validation-checklist',
      'presales-faq-buying-guide-card',
      'ai-shopping-assistant-intent-fit',
      'voc-nps-confidence-rubric',
      'review-topic-clustering',
      'customer-review-evidence-audit',
      'ad-roas-cpa-anomaly-diagnosis',
    ],
    autoExpandPrefixes: ['crm-', 'omni-', 'data-'],
  },
  {
    id: 'eu-us-compliance-shield-kit',
    titleZh: '欧美合规与账号安全防封包',
    titleEn: 'EU & US Compliance & Account Shield Kit',
    summaryZh: '核查禁用宣称、敏感类目、欧代环保责任与账号申诉证据链。',
    summaryEn: 'Checks restricted claims, sensitive categories, EU/US dossiers, and POA appeals.',
    coreSlugs: [
      'restricted-claim-copy-check',
      'sensitive-category-rule-check',
      'eu-gpsr-epr-authorized-rep-check',
      'product-cert-label-dossier-checklist',
      'privacy-tax-customs-access-check',
      'multilingual-policy-claim-evidence-gate',
      'account-health-poa-appeal-verifier',
      'quality-account-incident-tracker',
    ],
    autoExpandPrefixes: ['guard-'],
  },
  {
    id: 'supply-chain-qc-warehouse-kit',
    titleZh: '供应链研发、品控与海外仓降本包',
    titleEn: 'Supply Chain, QC & Warehouse Cost Kit',
    summaryZh: '串联报价起订量比选、多仓安全库存预警、头程退损与现金流压测。',
    summaryEn: 'Links supplier quotes, safety-stock alerts, freight loss audits, and cashflow checks.',
    coreSlugs: [
      'supplier-quote-comparison-moq-check',
      'multi-site-safety-stock-reorder-alert',
      'freight-channel-return-loss-audit',
      'promo-cashflow-runway-stress-check',
      'new-product-spec-differentiation-card',
      'product-cert-label-dossier-checklist',
      'price-band-assortment-audit',
    ],
    autoExpandPrefixes: ['scm-', 'rd-'],
  },
  {
    id: 'omnichannel-ads-pricing-kit',
    titleZh: '全域广告投放与价格博弈包',
    titleEn: 'Omnichannel Ads & Pricing Strategy Kit',
    summaryZh: '排查预算稀释、无效流量、跨渠道增量与大促叠加底价护栏。',
    summaryEn: 'Audits budget dilution, wasted spend, incrementality, and promo floor guardrails.',
    coreSlugs: [
      'ad-budget-dilution-checklist',
      'ad-roas-cpa-anomaly-diagnosis',
      'cross-platform-ad-structure-audit',
      'negative-keyword-invalid-traffic-audit',
      'campaign-stoploss-scaling-card',
      'cross-channel-incrementality-audit',
      'peak-promo-stack-budget-guardrail',
      'price-band-assortment-audit',
      'unit-margin-breakeven-roas-audit',
    ],
    autoExpandPrefixes: ['price-', 'omni-', 'data-'],
  },
  {
    id: 'brand-defense-antifraud-kit',
    titleZh: '品牌护城河与反欺诈打假包',
    titleEn: 'Brand Moat & Anti-Fraud Protection Kit',
    summaryZh: '筑牢知识产权预扫、评论反证留痕、结算暗扣核对与冲突隔离。',
    summaryEn: 'Builds IP prescans, review evidence audits, hidden-fee checks, and conflict guards.',
    coreSlugs: [
      'ip-patent-trademark-copyright-prescan',
      'customer-review-evidence-audit',
      'social-comment-engagement-deescalation',
      'four-axis-independent-review',
      'interest-conflict-screening',
      'constraint-boundary-ledger-check',
      'settlement-variance-hidden-fee-reconcile',
      'account-health-poa-appeal-verifier',
    ],
    autoExpandPrefixes: ['guard-', 'crm-'],
  },
  {
    id: 'executive-command-center-kit',
    titleZh: '老板与管理层全域指挥中枢包 · 旗舰版',
    titleEn: 'Executive Command Center Kit · Flagship',
    summaryZh: '汇集组合止损、经营节奏复盘、异常分流、毛利结算与规则准入评估。',
    summaryEn: 'Unifies stop-loss reviews, cadence checks, triage routing, margin, and gate audits.',
    coreSlugs: [
      'portfolio-stop-loss-assessment',
      'governance-cadence-review-check',
      'team-role-shortfall-review',
      'policy-rule-promotion-assessment',
      'executive-conflict-recusal-check',
      'anomaly-queue-triage-routing',
      'unit-margin-breakeven-roas-audit',
      'settlement-variance-hidden-fee-reconcile',
      'promo-cashflow-runway-stress-check',
      'supply-runtime-compliance-audit',
      'experience-promotion-gate-review',
      'skill-blind-eval-snapshot',
    ],
    autoExpandPrefixes: ['ceo-', 'data-', 'price-', 'guard-'],
  },
];

export function normalizeRequiredPlanTier(
  rawTier: string | null | undefined,
): Exclude<PlanTierFilterKey, 'all'> {
  const normalized = (rawTier ?? 'free').trim().toLowerCase();
  if (normalized === 'ultra' || normalized === 'teams' || normalized === 'enterprise') return 'ultra';
  if (normalized === 'pro_plus') return 'pro_plus';
  if (normalized === 'pro') return 'pro';
  return 'free';
}

export function matchesPlanTierFilter(
  item: CatalogAssetDto,
  tier: PlanTierFilterKey,
): boolean {
  return tier === 'all' || normalizeRequiredPlanTier(item.required_plan_tier) === tier;
}

export function resolveSkillStarterPacks(
  catalogItems: readonly CatalogAssetDto[],
): ResolvedSkillStarterPack[] {
  const runnableSkills = catalogItems.filter(
    (item) => item.asset_kind === 'skill' && item.declared_supply_state === 'runnable',
  );
  const bySlug = new Map<string, CatalogAssetDto>();
  for (const skill of runnableSkills) {
    if (!bySlug.has(skill.slug)) bySlug.set(skill.slug, skill);
  }

  return SKILL_STARTER_PACKS.map((pack) => {
    const selected: CatalogAssetDto[] = [];
    const seen = new Set<string>();
    const pushIfNew = (skill: CatalogAssetDto | undefined): void => {
      if (skill && !seen.has(skill.slug) && selected.length < STARTER_PACK_MAX_ITEMS) {
        seen.add(skill.slug);
        selected.push(skill);
      }
    };
    for (const slug of pack.coreSlugs) pushIfNew(bySlug.get(slug));
    for (const skill of runnableSkills) {
      if (selected.length >= STARTER_PACK_MAX_ITEMS) break;
      if (pack.autoExpandPrefixes.some((prefix) => skill.slug.startsWith(prefix))) {
        pushIfNew(skill);
      }
    }
    return {
      ...pack,
      allRunnableSkills: selected,
      installableSkills: selected.filter((skill) => skill.tier_unlocked !== false),
      lockedUpgradeSkills: selected.filter((skill) => skill.tier_unlocked === false),
    };
  });
}
