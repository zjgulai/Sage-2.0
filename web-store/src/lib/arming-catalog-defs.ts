import { storeFetchJson, type IdempotentMutationGuard } from './api-client.ts';
import { assertZeroCredentialArtifact } from './governance-engine.ts';
import type { Locale } from './i18n.ts';
import { SKILL_STARTER_PACKS } from './skill-starter-packs.ts';
import { asRecord } from './store-api-mappers.ts';
import { buildDefaultOperatingScope, mapAccessPlanSnapshot } from './store-governance-mappers.ts';
import { describeStoreError } from './store-http.ts';

export type ArmingAxisKey = 'scenario' | 'role' | 'category';
export const MAX_ARMING_PLAN_ITEMS = 64;
export const CANONICAL_CATEGORY_KEYS = [
  '3c_electronics', 'bulky_home', 'beauty_personal_care', 'kids_pets', 'apparel_footwear',
] as const;
export type CanonicalCategoryKey = (typeof CANONICAL_CATEGORY_KEYS)[number];

const CATEGORY_KEY_ALIASES: Readonly<Record<string, CanonicalCategoryKey>> = {
  '3c_electronics': '3c_electronics', '3c-electronics': '3c_electronics',
  bulky_home: 'bulky_home', bulky_home_furniture: 'bulky_home', 'bulky-home': 'bulky_home',
  beauty_personal_care: 'beauty_personal_care', 'beauty-personal-care': 'beauty_personal_care',
  kids_pets: 'kids_pets', kids_pet_safety: 'kids_pets', 'kids-pets': 'kids_pets',
  apparel_footwear: 'apparel_footwear', apparel_footwear_bags: 'apparel_footwear', 'apparel-footwear': 'apparel_footwear',
};

export function normalizeCategoryKey(raw: string | null | undefined): string | null {
  if (typeof raw !== 'string') return null;
  const key = raw.trim().toLowerCase();
  return !key ? null : key === 'general' ? 'general' : (CATEGORY_KEY_ALIASES[key] ?? null);
}

export interface ArmingPreviewSkillDto {
  readonly slug: string;
  readonly name: string;
  readonly required_plan_tier: string;
  readonly tier_unlocked: boolean;
  readonly declared_supply_state: string;
}

export interface ArmingPackBaseDto {
  readonly id: string;
  readonly title_zh: string;
  readonly title_en: string;
  readonly summary_zh: string;
  readonly summary_en: string;
  readonly max_items: number;
  readonly total_skills: number;
  readonly runnable_count: number;
  readonly installable_count: number;
  readonly locked_upgrade_count: number;
  readonly installable_slugs: readonly string[];
  readonly preview_skills: readonly ArmingPreviewSkillDto[];
}

export interface ScenarioStarterPackDto extends ArmingPackBaseDto {
  readonly scenario_group: string;
}

export interface CategoryStarterPackDto extends ArmingPackBaseDto {
  readonly category_key: CanonicalCategoryKey;
}

export interface SeatRoleArmingDto {
  readonly role_slug: string;
  readonly persona_name: string;
  readonly role_title_zh: string;
  readonly role_title_en: string;
  readonly role_group: 'executive_governance' | 'specialist_role';
  readonly domain_zh: string;
  readonly domain_en: string;
  readonly plane_label_zh: string;
  readonly plane_label_en: string;
  readonly deliverable_summary_zh: string;
  readonly deliverable_summary_en: string;
  readonly max_items: number;
  readonly total_skills: number;
  readonly runnable_count: number;
  readonly installable_count: number;
  readonly locked_upgrade_count: number;
  readonly installable_slugs: readonly string[];
  readonly preview_skills: readonly ArmingPreviewSkillDto[];
}

export interface StarterPacksCatalogResponse {
  readonly authenticated: boolean;
  readonly account_id: string | null;
  readonly current_plan_tier: string;
  readonly schema_version: string;
  readonly counts: { readonly scenario_packs: number; readonly seat_roles: number; readonly category_packs: number };
  readonly scenario_packs: readonly ScenarioStarterPackDto[];
  readonly seat_roles: readonly SeatRoleArmingDto[];
  readonly category_packs: readonly CategoryStarterPackDto[];
  readonly offlineFallback: boolean;
}

const OFFLINE_SCENARIO_GROUPS: Readonly<Record<string, string>> = {
  'amazon-bestseller-kit': 'Amazon', 'tiktok-viral-creator-kit': 'TikTok', 'dtc-shopify-ltv-kit': 'DTC',
  'eu-us-compliance-shield-kit': 'EU-US-JP Regulatory', 'supply-chain-qc-warehouse-kit': 'Supply Chain & QC',
  'omnichannel-ads-pricing-kit': 'Ads & Pricing', 'brand-defense-antifraud-kit': 'Brand Defense',
  'executive-command-center-kit': 'Executive & CFO',
};

export const OFFLINE_SCENARIO_PACKS: readonly ScenarioStarterPackDto[] = SKILL_STARTER_PACKS.map((p) => ({
  id: p.id, scenario_group: OFFLINE_SCENARIO_GROUPS[p.id] ?? 'Amazon',
  title_zh: p.titleZh, title_en: p.titleEn, summary_zh: p.summaryZh, summary_en: p.summaryEn,
  max_items: 24, total_skills: p.coreSlugs.length, runnable_count: 0, installable_count: 0, locked_upgrade_count: 0,
  installable_slugs: [],
  preview_skills: p.coreSlugs.slice(0, 8).map((slug) => ({
    slug, name: slug, required_plan_tier: 'free', tier_unlocked: false, declared_supply_state: 'preparing',
  })),
}));

const OFFLINE_CATEGORY_TUPLES: readonly (readonly [string, CanonicalCategoryKey, string, string, string, string, number])[] = [
  ['vertical-3c-electronics-mastery', '3c_electronics', '3C 消费电子高客单精耕包', '3C Consumer Electronics Mastery Pack',
    '针对带电高客单数码品，覆盖开模物料、认证标签、八步客诉、保修防滥用与购物车防守。',
    'Covers tooling, BOM, certs, complaint closure, warranty abuse checks, and Buy Box defense.', 16],
  ['vertical-bulky-home-furniture-mastery', 'bulky_home', '大件家居与庭院降本护利包', 'Bulky Home & Furniture Margin Pack',
    '攻克大件超尺寸跳档、整柜装柜率、多海外仓调拨、港口备选线、跌落包装与退货核算。',
    'Solves dimweight surcharges, container fill, warehouse transfer, drop-pack QA, and return P&L.', 15],
  ['vertical-beauty-personal-care-mastery', 'beauty_personal_care', '美妆个护合规与复购增长包', 'Beauty & Personal Care Growth & Compliance Pack',
    '严守功效宣称禁用红线，叠加周期订阅留存、礼盒溢价、短视频种草二创与舆情分级响应。',
    'Guards efficacy claims while scaling subscriptions, giftset bundles, video remix, and crisis comms.', 15],
  ['vertical-kids-pet-safety-mastery', 'kids_pets', '儿童母婴与宠物安全长效包', 'Kids, Baby & Pet Safety Mastery Pack',
    '强化高敏类目细则、安全认证文档、产前样签封、出货抽检、差评挽回与安心购复购闭环。',
    'Strengthens sensitive-category rules, cert dossiers, sample signoff, AQL checks, and retention.', 15],
  ['vertical-apparel-footwear-bags-mastery', 'apparel_footwear', '服饰鞋包多变体与季末清仓包', 'Apparel, Footwear & Bags Assortment Pack',
    '围绕季节性波峰定价、滞销阶梯清仓、多平台防超卖、首图点击与直播话术节奏优化。',
    'Manages seasonal pricing, markdown ladders, oversell guards, hero visuals, and livestream pacing.', 16],
];

export const OFFLINE_CATEGORY_PACKS: readonly CategoryStarterPackDto[] = OFFLINE_CATEGORY_TUPLES.map(
  ([id, category_key, title_zh, title_en, summary_zh, summary_en, total_skills]) => ({
    id, category_key, title_zh, title_en, summary_zh, summary_en, max_items: 24, total_skills,
    runnable_count: 0, installable_count: 0, locked_upgrade_count: 0, installable_slugs: [], preview_skills: [],
  }),
);

export function buildOfflineStarterPacksCatalog(): StarterPacksCatalogResponse {
  return {
    authenticated: false, account_id: null, current_plan_tier: 'free', schema_version: 'offline-fallback',
    counts: { scenario_packs: OFFLINE_SCENARIO_PACKS.length, seat_roles: 0, category_packs: OFFLINE_CATEGORY_PACKS.length },
    scenario_packs: OFFLINE_SCENARIO_PACKS, seat_roles: [], category_packs: OFFLINE_CATEGORY_PACKS, offlineFallback: true,
  };
}

export async function fetchStarterPacksCatalog(
  locale: Locale,
  fetchImpl: typeof fetch = fetch,
): Promise<StarterPacksCatalogResponse> {
  try {
    const raw = await storeFetchJson<Partial<StarterPacksCatalogResponse>>(
      `/api/store/v1/catalog/starter-packs?lang=${locale}`,
      { method: 'GET', timeoutMs: 5_000, fetchImpl },
    );
    const scenarioPacks = Array.isArray(raw?.scenario_packs) ? raw.scenario_packs : [];
    const seatRoles = Array.isArray(raw?.seat_roles) ? raw.seat_roles : [];
    const categoryPacks = (Array.isArray(raw?.category_packs) ? raw.category_packs : []).map((pack) => ({
      ...pack,
      category_key: (normalizeCategoryKey(pack.category_key) ?? '3c_electronics') as CanonicalCategoryKey,
    }));
    if (scenarioPacks.length === 0 && seatRoles.length === 0 && categoryPacks.length === 0) {
      return buildOfflineStarterPacksCatalog();
    }
    return {
      authenticated: Boolean(raw?.authenticated),
      account_id: typeof raw?.account_id === 'string' ? raw.account_id : null,
      current_plan_tier: typeof raw?.current_plan_tier === 'string' ? raw.current_plan_tier : 'free',
      schema_version: typeof raw?.schema_version === 'string' ? raw.schema_version : '1.0',
      counts: {
        scenario_packs: raw?.counts?.scenario_packs ?? scenarioPacks.length,
        seat_roles: raw?.counts?.seat_roles ?? seatRoles.length,
        category_packs: raw?.counts?.category_packs ?? categoryPacks.length,
      },
      scenario_packs: scenarioPacks, seat_roles: seatRoles, category_packs: categoryPacks, offlineFallback: false,
    };
  } catch {
    return buildOfflineStarterPacksCatalog();
  }
}

export type ArmingPlanIssueOutcome =
  | { readonly ok: true; readonly planCode: string; readonly deepLink: string; readonly selectedCount: number }
  | { readonly ok: false; readonly errorCode: 'EMPTY_SLUGS' | 'PENDING_VERIFY' | 'INVALID_RESPONSE' | 'CREDENTIAL_BLOCKED' | 'API_ERROR'; readonly message: string };

export async function issueArmingAccessPlan(params: {
  readonly guard: IdempotentMutationGuard<unknown>;
  readonly activeAccountId: string | null;
  readonly itemId: string;
  readonly slugs: readonly string[];
  readonly fetchImpl?: typeof fetch;
}): Promise<ArmingPlanIssueOutcome> {
  const selectedSlugs = Array.from(new Set(params.slugs.map((s) => s.trim()).filter(Boolean))).slice(0, MAX_ARMING_PLAN_ITEMS);
  if (selectedSlugs.length === 0) return { ok: false, errorCode: 'EMPTY_SLUGS', message: 'NO_INSTALLABLE_SLUGS' };
  const intentKey = `arming:${params.activeAccountId ?? 'anon'}:${params.itemId}:${selectedSlugs.join(',')}`;
  const outcome = await params.guard.submit(
    intentKey, '/api/store/v1/access-plans',
    { plan_kind: 'initial', operating_scope: buildDefaultOperatingScope(), selected_slugs: selectedSlugs },
    { timeoutMs: 8_000, ...(params.fetchImpl ? { fetchImpl: params.fetchImpl } : {}) },
  );
  if (outcome.outcome === 'CONFIRMED') {
    const snapshot = mapAccessPlanSnapshot(asRecord(outcome.data)?.access_plan);
    if (!snapshot) return { ok: false, errorCode: 'INVALID_RESPONSE', message: 'INVALID_ACCESS_PLAN' };
    if (
      !assertZeroCredentialArtifact(snapshot.launchUri) ||
      (snapshot.offlineEnvelopeJson && !assertZeroCredentialArtifact(snapshot.offlineEnvelopeJson))
    ) {
      return { ok: false, errorCode: 'CREDENTIAL_BLOCKED', message: 'CREDENTIAL_BLOCKED' };
    }
    const fallback = `sage://store/access-plan?code=${encodeURIComponent(snapshot.planCode)}`;
    const deepLink = snapshot.launchUri.startsWith('sage://store/access-plan?') ? snapshot.launchUri : fallback;
    return { ok: true, planCode: snapshot.planCode, deepLink, selectedCount: selectedSlugs.length };
  }
  if (outcome.outcome === 'UNKNOWN_PENDING_VERIFY') return { ok: false, errorCode: 'PENDING_VERIFY', message: outcome.reason };
  return { ok: false, errorCode: 'API_ERROR', message: describeStoreError(outcome.error).text };
}

export const SCENARIO_GROUP_ZH_LABELS: Readonly<Record<string, string>> = {
  Amazon: '亚马逊', TikTok: 'TikTok', DTC: '独立站 DTC', FBA: 'FBA 履约',
  Walmart: '沃尔玛', Temu: 'Temu 半托管', 'Offline B2B': '线下商超与分销',
  'EU-US-JP Regulatory': '欧美日合规', 'Supply Chain & QC': '供应链与品控',
  'Ads & Pricing': '广告与定价', 'Brand Defense': '品牌护城河',
  'Executive & CFO': '经营与财务', 'Reverse Logistics': '退货与逆向物流',
};

export function formatArmingError(
  outcome: Extract<ArmingPlanIssueOutcome, { readonly ok: false }>,
  dict: { readonly pendingVerifyError: string; readonly credentialBlockedError: string; readonly invalidResponseError: string },
): string {
  if (outcome.errorCode === 'PENDING_VERIFY') return dict.pendingVerifyError;
  if (outcome.errorCode === 'CREDENTIAL_BLOCKED') return dict.credentialBlockedError;
  if (outcome.errorCode === 'INVALID_RESPONSE') return dict.invalidResponseError;
  return outcome.message;
}
