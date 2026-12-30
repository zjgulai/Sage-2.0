"""Three-axis on-demand arming API: GET /api/store/v1/catalog/starter-packs.

Projects 20 scenario starter packs, 53 digital employee seat roles (zero internal
seat IDs), and 5 vertical category mastery packs with tier-aware installable slugs.
"""
from __future__ import annotations

import json
from typing import Any

from django.http import HttpRequest, JsonResponse

from .desktop_governance.models import CapabilityCandidateRecord
from .http import error
from .store_skill_tier_policy import PLAN_TIER_ORDER, normalize_plan_tier, resolve_account_highest_plan_tier
from .store_v2_catalog import _resolve_optional_member, _validate_single_query_params
from .store_v2_registry import ASSET_REGISTRY
from .store_v2_seat_roles import get_role_slug_for_skill_slug, list_public_seat_roles
from .store_v2_serializers import seller_json_response

ALLOWED_STARTER_PACK_PARAMS: frozenset[str] = frozenset({'lang', 'axis'})
ALLOWED_AXES: frozenset[str] = frozenset({'all', 'scenario', 'role', 'category'})
PACK_MAX_ITEMS, ROLE_MAX_ITEMS, PREVIEW_LIMIT = 24, 64, 8
_AXIS_PREVIEW_LIMITS: dict[str, tuple[int, int, int]] = {'all': (3, 1, 3)}

_SCENARIO_ROWS: tuple[tuple[str, str, str, str, str, str, tuple[str, ...], tuple[str, ...]], ...] = (
    ('amazon-bestseller-kit', 'Amazon', '亚马逊精品爆单包', 'Amazon Bestseller Launch Kit', '覆盖选品评估、主图点击层级、卖点压测与多语种重构。', 'Covers niche scoring, hero-image hierarchy, copy testing, and localization.', ('category-size-concentration-check', 'niche-demand-entry-scorer', 'competitor-weakness-positioning-matrix', 'new-product-spec-differentiation-card', 'hero-image-click-hierarchy-brief', 'bullet-aplus-conversion-stress-test', 'organic-rank-longtail-coverage-audit', 'quad-locale-native-listing-rewrite', 'safety-distance-measure', 'customer-review-evidence-audit'), ('rd-', 'omni-', 'price-')),
    ('tiktok-viral-creator-kit', 'TikTok', 'TikTok 短视频与达人增长包', 'TikTok Short-Video & Creator Growth Kit', '聚焦分镜拆解、钩子疲劳评估、达人分层建联与直播节奏复盘。', 'Focuses on storyboard teardown, hook fatigue, creator vetting, and livestream pacing.', ('short-video-storyboard-deconstructor', 'video-hook-fatigue-scorecard', 'ugc-review-remix-script-checklist', 'creator-outreach-vetting-tier-card', 'livestream-script-pacing-review', 'monthly-content-matrix-calendar', 'social-comment-engagement-deescalation', 'campaign-stoploss-scaling-card'), ('omni-', 'crm-')),
    ('dtc-shopify-ltv-kit', 'DTC', '独立站 DTC 与私域复购包', 'DTC Storefront & Retention LTV Kit', '打通货盘漏斗复盘、售前答疑引导、口碑聚类与投放异动诊断。', 'Connects storefront funnels, presales guidance, review clustering, and ROAS checks.', ('storefront-catalog-funnel-review', 'cold-start-pmf-validation-checklist', 'presales-faq-buying-guide-card', 'ai-shopping-assistant-intent-fit', 'voc-nps-confidence-rubric', 'review-topic-clustering', 'customer-review-evidence-audit', 'ad-roas-cpa-anomaly-diagnosis'), ('crm-', 'omni-', 'data-')),
    ('eu-us-compliance-shield-kit', 'EU-US-JP Regulatory', '欧美合规与账号安全防封包', 'EU & US Compliance & Account Shield Kit', '核查禁用宣称、敏感类目、欧代环保责任与账号申诉证据链。', 'Checks restricted claims, sensitive categories, EU/US dossiers, and appeal plans.', ('restricted-claim-copy-check', 'sensitive-category-rule-check', 'eu-gpsr-epr-authorized-rep-check', 'product-cert-label-dossier-checklist', 'privacy-tax-customs-access-check', 'multilingual-policy-claim-evidence-gate', 'account-health-poa-appeal-verifier', 'quality-account-incident-tracker'), ('guard-',)),
    ('supply-chain-qc-warehouse-kit', 'Supply Chain & QC', '供应链研发、品控与海外仓降本包', 'Supply Chain, QC & Warehouse Cost Kit', '串联报价起订量比选、多仓安全库存预警、头程退损与现金流压测。', 'Links supplier quotes, safety-stock alerts, freight loss audits, and cashflow checks.', ('supplier-quote-comparison-moq-check', 'multi-site-safety-stock-reorder-alert', 'freight-channel-return-loss-audit', 'promo-cashflow-runway-stress-check', 'new-product-spec-differentiation-card', 'product-cert-label-dossier-checklist', 'price-band-assortment-audit'), ('scm-', 'rd-')),
    ('omnichannel-ads-pricing-kit', 'Ads & Pricing', '全域广告投放与价格博弈包', 'Omnichannel Ads & Pricing Strategy Kit', '排查预算稀释、无效流量、跨渠道增量与大促叠加底价护栏。', 'Audits budget dilution, wasted spend, incrementality, and promo floor guardrails.', ('ad-budget-dilution-checklist', 'ad-roas-cpa-anomaly-diagnosis', 'cross-platform-ad-structure-audit', 'negative-keyword-invalid-traffic-audit', 'campaign-stoploss-scaling-card', 'cross-channel-incrementality-audit', 'peak-promo-stack-budget-guardrail', 'price-band-assortment-audit', 'unit-margin-breakeven-roas-audit'), ('price-', 'omni-', 'data-')),
    ('brand-defense-antifraud-kit', 'Brand Defense', '品牌护城河与反欺诈打假包', 'Brand Moat & Anti-Fraud Protection Kit', '筑牢知识产权预扫、评论反证留痕、结算暗扣核对与冲突隔离。', 'Builds IP prescans, review evidence audits, hidden-fee checks, and conflict guards.', ('ip-patent-trademark-copyright-prescan', 'customer-review-evidence-audit', 'social-comment-engagement-deescalation', 'four-axis-independent-review', 'interest-conflict-screening', 'constraint-boundary-ledger-check', 'settlement-variance-hidden-fee-reconcile', 'account-health-poa-appeal-verifier'), ('guard-', 'crm-')),
    ('executive-command-center-kit', 'Executive & CFO', '老板与管理层全域指挥中枢包 · 旗舰版', 'Executive Command Center Kit · Flagship', '汇集组合止损、经营节奏复盘、异常分流、毛利结算与规则准入评估。', 'Unifies stop-loss reviews, cadence checks, triage routing, margin, and gate audits.', ('portfolio-stop-loss-assessment', 'governance-cadence-review-check', 'team-role-shortfall-review', 'policy-rule-promotion-assessment', 'executive-conflict-recusal-check', 'anomaly-queue-triage-routing', 'unit-margin-breakeven-roas-audit', 'settlement-variance-hidden-fee-reconcile', 'promo-cashflow-runway-stress-check', 'supply-runtime-compliance-audit', 'experience-promotion-gate-review', 'skill-blind-eval-snapshot'), ('ceo-', 'data-', 'price-', 'guard-')),
    ('amazon-fba-buybox-defense-kit', 'FBA', '亚马逊 FBA 库容与购物车保卫包', 'Amazon FBA Capacity & Buy Box Defense Kit', '围绕仓储绩效抢救、防超尺寸跳档、黄金购物车夺回与跟卖取证驱逐。', 'Defends FBA capacity scores, dimweight tiers, Buy Box share, and hijacker takedowns.', ('scm-fba-ipi-score-rescue', 'scm-aging-180d-clearance-plan', 'scm-air-expedite-vs-throttle', 'scm-unsellable-inventory-zeroout', 'price-buybox-loss-recovery', 'price-competitor-stockout-lift', 'rd-packaging-dimweight-rightsize', 'guard-hijacker-evidence-removal', 'guard-malicious-review-attack-appeal', 'multi-site-safety-stock-reorder-alert'), ('scm-',)),
    ('tiktok-mall-livestream-kit', 'TikTok', 'TikTok 内容商城与直播转化包', 'TikTok Content Mall & Livestream Conversion Kit', '打通短视频挂车与货架商城联动、直播留存节奏、二创测试与达人放大。', 'Aligns short-video feeds with mall search, livestream pacing, UGC remixing, and creator scale.', ('omni-tiktok-content-mall-sync', 'livestream-script-pacing-review', 'short-video-storyboard-deconstructor', 'video-hook-fatigue-scorecard', 'ugc-review-remix-script-checklist', 'creator-outreach-vetting-tier-card', 'monthly-content-matrix-calendar', 'social-comment-engagement-deescalation', 'guard-promo-abuse-fake-order-screen'), ('omni-tiktok',)),
    ('dtc-checkout-conversion-kit', 'DTC', '独立站结账转化与拒付防护包', 'DTC Checkout Conversion & Chargeback Shield Kit', '专攻结账弃单定位、信任组件压测、欺诈单发货前拦截与信用卡拒付抗辩。', 'Fixes checkout abandonment, trust widgets, pre-ship fraud holds, and chargeback disputes.', ('omni-shopify-checkout-abandon-diag', 'omni-dtc-trust-widget-stress-test', 'omni-dtc-amazon-twoway-funnel', 'storefront-catalog-funnel-review', 'presales-faq-buying-guide-card', 'crm-crosssell-threshold-bundle', 'guard-preship-fraud-order-hold', 'guard-chargeback-dispute-packet', 'crm-sms-compliance-guardrail'), ('omni-dtc', 'omni-shopify')),
    ('walmart-emerging-marketplaces-kit', 'Walmart', '沃尔玛官仓与新兴垂类平台拓展包', 'Walmart WFS & Emerging Marketplace Launch Kit', '覆盖沃尔玛官仓冷启动、垂类平台适配、多平台防超卖与跨站点隔离自检。', 'Guides Walmart WFS launch, vertical channel fit, oversell prevention, and isolation checks.', ('omni-walmart-wfs-coldstart', 'omni-vertical-marketplace-fit', 'omni-new-channel-90d-breakeven', 'omni-multisite-association-selfcheck', 'scm-omnichannel-oversell-guard', 'scm-multi-wh-transfer-rebalance', 'data-cross-channel-sku-master-gov', 'price-launch-penetration-vs-skimming'), ('omni-walmart', 'omni-vertical')),
    ('temu-half-managed-margin-kit', 'Temu', 'Temu 半托管核价与轻出海毛利保卫包', 'Temu Half-Managed Pricing & Margin Shield Kit', '聚焦半托管平台核价防亏、底价熔断、非降价反击与头程包装减重降本。', 'Protects margins under half-managed price checks with floor guards, non-discount plays, and dimweight tuning.', ('omni-half-managed-price-guard', 'price-dynamic-floor-ceiling-guard', 'price-war-non-discount-counterplay', 'price-offsite-promo-code-leak-guard', 'price-prepromo-60day-anchor-guard', 'rd-packaging-dimweight-rightsize', 'scm-container-load-consolidation', 'scm-3pl-quote-surcharge-audit', 'unit-margin-breakeven-roas-audit'), ('omni-half',)),
    ('offline-b2b-bigbox-retail-kit', 'Offline B2B', '线下商超提案与 B2B 分销防串货包', 'Big-Box Retail Pitch & B2B Channel Fencing Kit', '筹备商超选品报价单、阶梯返利价盘、同品不同规隔离与经销商控价断供。', 'Prepares retail pitch linesheets, tiered rebate policies, exclusive SKUs, and MAP enforcement.', ('omni-bigbox-retail-pitch-linesheet', 'omni-b2b-rebate-map-protection', 'omni-exclusive-sku-channel-fencing', 'omni-new-channel-90d-breakeven', 'guard-reseller-map-policy-cutoff', 'rd-golden-sample-signoff-gate', 'rd-aql-shipment-inspection-plan', 'scm-peak-capacity-countdown-lock', 'scm-factory-capacity-breach-alert'), ('omni-b2b', 'omni-bigbox')),
    ('eu-us-jp-regulatory-localization-kit', 'EU-US-JP Regulatory', '欧美日多站点法规认证与本土化准入包', 'EU / US / JP Regulatory, Cert & Localization Kit', '串联欧代环保责任、物理认证文档、税务隐私海关自检与四语种合规改写。', 'Combines EU safety/recycling checks, cert dossiers, tax/customs readiness, and four-locale copy.', ('eu-gpsr-epr-authorized-rep-check', 'product-cert-label-dossier-checklist', 'privacy-tax-customs-access-check', 'multilingual-policy-claim-evidence-gate', 'guard-tariff-ban-policy-emergency', 'quad-locale-native-listing-rewrite', 'restricted-claim-copy-check', 'sensitive-category-rule-check', 'guard-overseas-trademark-squat-watch', 'guard-dmca-counternotice-prep'), ('guard-tariff',)),
    ('cfo-cashflow-profit-armor-kit', 'Executive & CFO', '首席财务官现金流与汇率利盾包', 'CFO Cashflow, FX & Profit Margin Armor Kit', '压测多币种汇率缓冲、账期现金周期、全盘盈利矩阵与采购舞弊审计。', 'Stress-tests FX buffers, cash conversion cycles, SKU profitability, and procurement integrity.', ('ceo-cash-conversion-cycle-opt', 'ceo-multicurrency-budget-stress-test', 'ceo-sku-profitability-matrix', 'ceo-rd-investment-roi-gate', 'ceo-channel-dependency-risk-audit', 'price-multi-currency-fx-buffer', 'price-clearance-markdown-ladder', 'settlement-variance-hidden-fee-reconcile', 'promo-cashflow-runway-stress-check', 'guard-procurement-kickback-audit'), ('ceo-',)),
    ('executive-annual-warroom-kit', 'Executive & CFO', '经营年度拆盘与大促作战室统筹包', 'Annual Target Planning & Peak War-Room Kit', '支撑年度净利拆盘、跨部门目标仲裁、新国家准入决策与大促全盘指挥。', 'Supports annual P&L targets, goal arbitration, market entry gates, and peak war-room control.', ('ceo-annual-gmv-netprofit-decomposition', 'ceo-board-review-brief', 'ceo-brand-equity-premium-diagnosis', 'ceo-cross-dept-goal-arbitration', 'ceo-new-country-market-entry', 'ceo-org-capacity-bottleneck-audit', 'ceo-peak-promo-war-room', 'portfolio-stop-loss-assessment', 'governance-cadence-review-check', 'data-northstar-gmv-drilldown'), ('ceo-',)),
    ('product-rd-tooling-qa-kit', 'Supply Chain & QC', '产品开模研发与量产品控门禁包', 'Product R&D, Tooling & Production QA Gate Kit', '覆盖手板开模评审、物料替代降本、工程变更管控、迭代切换与出货抽检。', 'Governs tooling risks, BOM substitutions, engineering changes, transitions, and AQL checks.', ('rd-tooling-prototype-risk-review', 'rd-bom-cost-substitution-audit', 'rd-ecn-change-control-gate', 'rd-golden-sample-signoff-gate', 'rd-aql-shipment-inspection-plan', 'rd-ista3a-drop-pack-validation', 'rd-generation-transition-phaseout', 'rd-spare-parts-consumables-plan', 'guard-single-source-bcp-plan'), ('rd-',)),
    ('returns-reverse-logistics-rescue-kit', 'Reverse Logistics', '退货逆向物流与差评根因闭环包', 'Returns, Reverse Logistics & Defect Closure Kit', '打通退货物理缺陷归因、八步法纠正闭环、逆向翻新销毁核算与差评挽回。', 'Connects physical defect attribution, CAPA closure, refurbishment P&L, and review recovery.', ('freight-channel-return-loss-audit', 'scm-reverse-refurb-destroy-pnl', 'scm-port-congestion-alt-route', 'rd-return-physical-defect-attribution', 'rd-manual-unboxing-anti-badreview', 'rd-8d-capa-complaint-loop', 'crm-rma-warranty-abuse-screen', 'crm-onestar-review-recovery', 'price-longtail-sku-prune-lift'), ('rd-return', 'scm-reverse')),
    ('lifecycle-crm-experiment-kit', 'DTC', '会员全周期复购与增量实验治理包', 'Lifecycle Retention CRM & Incrementality Lab Kit', '构建四段邮件流、会员梯度、沉睡唤醒、舆情响应与对照实验防污染校验。', 'Unifies email flows, VIP tiers, reactivation, crisis comms, and clean incrementality tests.', ('crm-lifecycle-email-flow-blueprint', 'crm-rfm-vip-tiering-matrix', 'crm-subscription-reorder-cadence', 'crm-dormant-buyer-reactivation', 'crm-nps-referral-advocacy-loop', 'crm-warranty-insert-registration', 'crm-crisis-comms-tiered-response', 'crm-overseas-pr-media-outreach', 'data-ab-test-sample-stop-gate', 'data-regional-holdout-lift-check', 'data-full-funnel-attribution-cal', 'data-forecast-error-bias-correction'), ('crm-', 'data-')),
)

_CATEGORY_ROWS: tuple[tuple[str, str, str, str, str, str, tuple[str, ...]], ...] = (
    ('vertical-3c-electronics-mastery', '3c_electronics', '3C 消费电子高客单精耕包', '3C Consumer Electronics Mastery Pack', '针对带电高客单数码品，覆盖开模物料、认证标签、八步客诉、保修防滥用与购物车防守。', 'Covers tooling, BOM, certs, complaint closure, warranty abuse checks, and Buy Box defense for electronics.', ('rd-tooling-prototype-risk-review', 'rd-bom-cost-substitution-audit', 'rd-ecn-change-control-gate', 'rd-ista3a-drop-pack-validation', 'rd-spare-parts-consumables-plan', 'rd-8d-capa-complaint-loop', 'product-cert-label-dossier-checklist', 'ip-patent-trademark-copyright-prescan', 'crm-rma-warranty-abuse-screen', 'crm-warranty-insert-registration', 'price-buybox-loss-recovery', 'price-dynamic-floor-ceiling-guard', 'ai-shopping-assistant-intent-fit', 'presales-faq-buying-guide-card', 'guard-brand-registry-anticounterfeit', 'unit-margin-breakeven-roas-audit')),
    ('vertical-bulky-home-furniture-mastery', 'bulky_home', '大件家居与庭院降本护利包', 'Bulky Home & Furniture Margin Pack', '攻克大件超尺寸跳档、整柜装柜率、多海外仓调拨、港口备选线、跌落包装与退货销毁核算。', 'Solves dimweight surcharges, container fill, multi-warehouse transfer, drop-pack QA, and return P&L.', ('rd-packaging-dimweight-rightsize', 'rd-ista3a-drop-pack-validation', 'rd-manual-unboxing-anti-badreview', 'scm-container-load-consolidation', 'scm-multi-wh-transfer-rebalance', 'scm-3pl-quote-surcharge-audit', 'scm-port-congestion-alt-route', 'freight-channel-return-loss-audit', 'scm-reverse-refurb-destroy-pnl', 'scm-aging-180d-clearance-plan', 'multi-site-safety-stock-reorder-alert', 'ceo-cash-conversion-cycle-opt', 'omni-bigbox-retail-pitch-linesheet', 'omni-b2b-rebate-map-protection', 'price-seasonal-peak-trough-decomp')),
    ('vertical-beauty-personal-care-mastery', 'beauty_personal_care', '美妆个护合规与复购增长包', 'Beauty & Personal Care Growth & Compliance Pack', '严守功效宣称禁用红线，叠加周期订阅留存、礼盒溢价、短视频种草二创与突发舆情分级响应。', 'Guards efficacy claims while scaling subscriptions, giftset bundles, creator video remix, and crisis comms.', ('restricted-claim-copy-check', 'sensitive-category-rule-check', 'multilingual-policy-claim-evidence-gate', 'eu-gpsr-epr-authorized-rep-check', 'crm-subscription-reorder-cadence', 'crm-rfm-vip-tiering-matrix', 'crm-lifecycle-email-flow-blueprint', 'crm-dormant-buyer-reactivation', 'crm-sms-compliance-guardrail', 'crm-crisis-comms-tiered-response', 'price-giftset-bundle-premium', 'short-video-storyboard-deconstructor', 'ugc-review-remix-script-checklist', 'video-hook-fatigue-scorecard', 'creator-outreach-vetting-tier-card')),
    ('vertical-kids-pet-safety-mastery', 'kids_pets', '儿童母婴与宠物安全长效包', 'Kids, Baby & Pet Safety Mastery Pack', '强化高敏类目细则、安全认证文档、产前样签封、出货抽检、差评挽回与安心购复购闭环。', 'Strengthens sensitive-category rules, cert dossiers, sample signoff, AQL checks, and trust retention.', ('sensitive-category-rule-check', 'product-cert-label-dossier-checklist', 'eu-gpsr-epr-authorized-rep-check', 'restricted-claim-copy-check', 'rd-golden-sample-signoff-gate', 'rd-aql-shipment-inspection-plan', 'rd-8d-capa-complaint-loop', 'rd-return-physical-defect-attribution', 'quality-account-incident-tracker', 'guard-malicious-review-attack-appeal', 'crm-onestar-review-recovery', 'crm-warranty-insert-registration', 'crm-subscription-reorder-cadence', 'crm-nps-referral-advocacy-loop', 'presales-faq-buying-guide-card')),
    ('vertical-apparel-footwear-bags-mastery', 'apparel_footwear', '服饰鞋包多变体与季末清仓包', 'Apparel, Footwear & Bags Assortment Pack', '围绕季节性波峰定价、滞销阶梯清仓、多平台防超卖、首图点击与直播话术节奏优化。', 'Manages seasonal pricing, markdown ladders, oversell guards, hero visuals, and livestream pacing.', ('price-seasonal-peak-trough-decomp', 'price-clearance-markdown-ladder', 'price-band-assortment-audit', 'price-longtail-sku-prune-lift', 'price-prepromo-60day-anchor-guard', 'scm-aging-180d-clearance-plan', 'scm-omnichannel-oversell-guard', 'scm-unsellable-inventory-zeroout', 'scm-air-expedite-vs-throttle', 'hero-image-click-hierarchy-brief', 'quad-locale-native-listing-rewrite', 'short-video-storyboard-deconstructor', 'livestream-script-pacing-review', 'crm-crosssell-threshold-bundle', 'freight-channel-return-loss-audit', 'data-forecast-error-bias-correction')),
)

SCENARIO_STARTER_PACKS: tuple[dict[str, Any], ...] = tuple(
    {'id': r[0], 'scenario_group': r[1], 'title_zh': r[2], 'title_en': r[3], 'summary_zh': r[4], 'summary_en': r[5], 'core_slugs': r[6], 'auto_expand_prefixes': r[7], 'max_items': PACK_MAX_ITEMS}
    for r in _SCENARIO_ROWS
)
VERTICAL_CATEGORY_PACKS: tuple[dict[str, Any], ...] = tuple(
    {'id': r[0], 'category_key': r[1], 'title_zh': r[2], 'title_en': r[3], 'summary_zh': r[4], 'summary_en': r[5], 'core_slugs': r[6], 'max_items': PACK_MAX_ITEMS}
    for r in _CATEGORY_ROWS
)
CATEGORY_CORE_SLUGS_BY_KEY: dict[str, tuple[str, ...]] = {p['category_key']: tuple(p['core_slugs']) for p in VERTICAL_CATEGORY_PACKS}


def _load_published_slugs() -> set[str]:
    latest: dict[str, str] = {}
    for slug_val, state in CapabilityCandidateRecord.objects.order_by('-recorded_at', '-id').values_list('slug', 'admission_state'):
        latest.setdefault(slug_val, state)
    return {slug_val for slug_val, state in latest.items() if state == 'published'}


def _summarize_skills(
    entries: list[dict[str, Any]], *, runnable_slugs: set[str], tier_rank: int, max_items: int, is_en: bool, preview_limit: int = PREVIEW_LIMIT, include_overflow: bool = False,
) -> dict[str, Any]:
    runnable, installable, locked = [], [], 0
    for entry in entries:
        if entry['slug'] not in runnable_slugs:
            continue
        runnable.append(entry)
        req = normalize_plan_tier(entry.get('min_plan_tier') or 'free')
        if tier_rank >= PLAN_TIER_ORDER[req]:
            installable.append(entry)
        else:
            locked += 1
    preview_skills = [
        {
            'slug': e['slug'], 'name': e['name_en'] if is_en else e['name_zh'],
            'required_plan_tier': (req := normalize_plan_tier(e.get('min_plan_tier') or 'free')),
            'tier_unlocked': tier_rank >= PLAN_TIER_ORDER[req],
            'declared_supply_state': 'runnable' if e['slug'] in runnable_slugs else e['static_supply_state'],
        }
        for e in (runnable or entries)[:preview_limit]
    ]
    out: dict[str, Any] = {
        'max_items': max_items, 'total_skills': len(entries), 'runnable_count': len(runnable),
        'installable_count': len(installable), 'locked_upgrade_count': locked,
        'installable_slugs': [e['slug'] for e in installable[:max_items]], 'preview_skills': preview_skills,
    }
    if include_overflow:
        overflow = max(0, len(installable) - max_items)
        out['overflow_count'], out['truncated'] = overflow, overflow > 0
    return out


def _select_pack_entries(
    core_slugs: tuple[str, ...], prefixes: tuple[str, ...], *, category_key: str | None,
    skill_by_slug: dict[str, dict[str, Any]], ordered_skills: list[dict[str, Any]], max_items: int,
) -> list[dict[str, Any]]:
    selected, seen = [], set()
    for slug in core_slugs:
        entry = skill_by_slug.get(slug)
        if entry is not None and slug not in seen and len(selected) < max_items:
            seen.add(slug)
            selected.append(entry)
    if len(selected) < max_items and (prefixes or category_key):
        for entry in ordered_skills:
            if len(selected) >= max_items:
                break
            slug = entry['slug']
            if slug in seen:
                continue
            if (category_key is not None and entry.get('category') == category_key) or any(slug.startswith(p) for p in prefixes):
                seen.add(slug)
                selected.append(entry)
    return selected


def starter_packs_view(request: HttpRequest) -> JsonResponse:
    """GET /api/store/v1/catalog/starter-packs"""
    if request.method != 'GET':
        resp = error(request, 'METHOD_NOT_ALLOWED', 405)
        resp['Allow'] = 'GET'
        return resp
    try:
        params = _validate_single_query_params(request, ALLOWED_STARTER_PACK_PARAMS)
        lang, axis = params.get('lang', 'zh'), params.get('axis', 'all')
        if lang not in ('zh', 'en') or axis not in ALLOWED_AXES:
            raise ValueError('INVALID_REQUEST')
    except ValueError:
        return error(request, 'INVALID_REQUEST', 422, '查询参数不合法。')

    member = _resolve_optional_member(request)
    account = member.account if member is not None else None
    current_plan_tier = resolve_account_highest_plan_tier(account)
    tier_rank, is_en = PLAN_TIER_ORDER[current_plan_tier], lang == 'en'
    published_slugs = _load_published_slugs()

    skill_entries = [e for e in ASSET_REGISTRY if e['asset_kind'] == 'skill' and e['static_supply_state'] != 'explicit_gap']
    skill_by_slug = {e['slug']: e for e in skill_entries}
    runnable_slugs = {e['slug'] for e in skill_entries if e['slug'] in published_slugs or e['static_supply_state'] == 'runnable'}
    ordered_skills = sorted(skill_entries, key=lambda e: (0 if e['slug'] in runnable_slugs else 1, e['slug']))

    scen_lim, role_lim, cat_lim = _AXIS_PREVIEW_LIMITS.get(axis, (PREVIEW_LIMIT, PREVIEW_LIMIT, PREVIEW_LIMIT))
    scenario_packs = [
        {
            'id': p['id'], 'scenario_group': p['scenario_group'], 'title_zh': p['title_zh'],
            'title_en': p['title_en'], 'summary_zh': p['summary_zh'], 'summary_en': p['summary_en'],
            **_summarize_skills(
                _select_pack_entries(p['core_slugs'], p['auto_expand_prefixes'], category_key=None, skill_by_slug=skill_by_slug, ordered_skills=ordered_skills, max_items=PACK_MAX_ITEMS),
                runnable_slugs=runnable_slugs, tier_rank=tier_rank, max_items=PACK_MAX_ITEMS, is_en=is_en, preview_limit=scen_lim,
            ),
        }
        for p in (SCENARIO_STARTER_PACKS if axis in ('all', 'scenario') else ())
    ]

    roles_base = list_public_seat_roles(lang)
    seat_roles: list[dict[str, Any]] = []
    if axis in ('all', 'role'):
        by_role: dict[str, list[dict[str, Any]]] = {}
        for entry in skill_entries:
            rs = get_role_slug_for_skill_slug(entry['slug'])
            if rs:
                by_role.setdefault(rs, []).append(entry)
        for role in roles_base:
            r_entries = sorted(
                by_role.get(role['role_slug'], ()),
                key=lambda e: (
                    0 if e['slug'] in runnable_slugs else 1,
                    0 if tier_rank >= PLAN_TIER_ORDER[normalize_plan_tier(e.get('min_plan_tier') or 'free')] else 1,
                    PLAN_TIER_ORDER[normalize_plan_tier(e.get('min_plan_tier') or 'free')], e['slug'],
                ),
            )
            seat_roles.append({
                **role,
                **_summarize_skills(r_entries, runnable_slugs=runnable_slugs, tier_rank=tier_rank, max_items=ROLE_MAX_ITEMS, is_en=is_en, preview_limit=role_lim, include_overflow=True),
            })

    category_packs = [
        {
            'id': p['id'], 'category_key': p['category_key'], 'title_zh': p['title_zh'],
            'title_en': p['title_en'], 'summary_zh': p['summary_zh'], 'summary_en': p['summary_en'],
            **_summarize_skills(
                _select_pack_entries(p['core_slugs'], (), category_key=p['category_key'], skill_by_slug=skill_by_slug, ordered_skills=ordered_skills, max_items=PACK_MAX_ITEMS),
                runnable_slugs=runnable_slugs, tier_rank=tier_rank, max_items=PACK_MAX_ITEMS, is_en=is_en, preview_limit=cat_lim,
            ),
        }
        for p in (VERTICAL_CATEGORY_PACKS if axis in ('all', 'category') else ())
    ]

    resp = seller_json_response({
        'authenticated': bool(getattr(request, 'user', None) and request.user.is_authenticated),
        'account_id': str(account.pk) if account is not None else None,
        'current_plan_tier': current_plan_tier, 'schema_version': '1.0',
        'counts': {'scenario_packs': len(SCENARIO_STARTER_PACKS), 'seat_roles': len(roles_base), 'category_packs': len(VERTICAL_CATEGORY_PACKS)},
        'scenario_packs': scenario_packs, 'seat_roles': seat_roles, 'category_packs': category_packs,
    })
    resp.content = json.dumps(json.loads(resp.content), ensure_ascii=False, separators=(',', ':')).encode('utf-8')
    return resp
