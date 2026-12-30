import { storeFetchJson, StoreApiError } from './api-client.ts';
import {
  mergeLiveCatalogItem,
  resolveFrontendBizDomainId,
} from './catalog-live-merge.ts';
import {
  makeBenchmarks,
  makeStandardGates,
  type ActionTierLevel,
  type CatalogAssetDto,
  type DeclaredSupplyState,
  type RuntimeGateState,
} from './catalog-types.ts';
import { WAVE1_CATALOG_ITEMS } from './catalog-wave1.ts';
import { WAVE2_CATALOG_ITEMS } from './catalog-wave2.ts';
import type { Locale } from './i18n.ts';
import type { AssetKind } from './static-slugs.ts';
import { TEN_BUSINESS_DOMAINS } from './taxonomy-data.ts';

export { resolveFrontendBizDomainId };

const VALID_KINDS = new Set<AssetKind>([
  'workflow', 'workbench', 'skill', 'knowledge_base', 'extension_package', 'tool_service',
]);
const VALID_SUPPLY = new Set<DeclaredSupplyState>(['runnable', 'preparing', 'explicit_gap']);
const VALID_RUNTIME = new Set<RuntimeGateState>([
  'runnable', 'ready', 'preparing', 'degraded_sample_only', 'blocked_prerequisite', 'not_executable', 'unknown',
]);
const VALID_TIERS = new Set<ActionTierLevel>(['L0', 'L1', 'L2', 'L3', 'L4']);

const PROBLEM_FAMILY_MAP: Readonly<Record<string, string>> = {
  visual_compliance: 'pf-compliance-audit',
  review_sentiment: 'pf-return-sentiment',
  opportunity_discovery: 'pf-voc-opportunity',
  ad_attribution: 'pf-ad-attribution',
  public_data_collection: 'pf-public-collection',
  mcp_integration: 'pf-public-collection',
  input_channel: 'pf-public-collection',
  satisfaction_baseline: 'pf-brand-nps',
  video_creative: 'pf-video-creative',
  supply_compliance: 'pf-policy-readiness',
  locale_adaptation: 'pf-policy-readiness',
};

const TIER_LABELS: Readonly<Record<ActionTierLevel, readonly [string, string]>> = {
  L0: ['L0 只读知识参考', 'L0 Read-Only Reference'],
  L1: ['L1 只读诊断与连接', 'L1 Read-Only Diagnosis'],
  L2: ['L2 条款与证据核验', 'L2 Clause & Evidence Audit'],
  L3: ['L3 复核门禁草稿建议', 'L3 Review-Gated Draft'],
  L4: ['L4 受控接口预检', 'L4 Controlled Interface Precheck'],
};

const STATIC_BASELINE_ITEMS: readonly CatalogAssetDto[] = [
  ...WAVE1_CATALOG_ITEMS,
  ...WAVE2_CATALOG_ITEMS,
];

function readStr(rec: Record<string, unknown>, key: string): string | undefined {
  const val = rec[key];
  return typeof val === 'string' && val.trim().length > 0 ? val.trim() : undefined;
}

function defaultActionTier(kind: AssetKind, raw: Record<string, unknown>): ActionTierLevel {
  const explicit = readStr(raw, 'action_tier') ?? readStr(raw, 'interface_l4');
  if (explicit && VALID_TIERS.has(explicit as ActionTierLevel)) {
    return explicit as ActionTierLevel;
  }
  return kind === 'skill' || kind === 'knowledge_base' ? 'L2' : 'L1';
}

function mapProblemFamilies(raw: Record<string, unknown>): readonly string[] {
  if (Array.isArray(raw.problem_family_ids)) {
    const ids = raw.problem_family_ids.filter(
      (v): v is string => typeof v === 'string' && v.trim().length > 0,
    );
    if (ids.length > 0) return ids;
  }
  const token = readStr(raw, 'problem_family');
  if (!token) return [];
  if (token.startsWith('pf-')) return [token];
  return PROBLEM_FAMILY_MAP[token] ? [PROBLEM_FAMILY_MAP[token]] : [];
}

export function buildLiveCatalogItem(
  rawLive: unknown,
  locale: Locale = 'zh',
): CatalogAssetDto | null {
  if (rawLive === null || typeof rawLive !== 'object' || Array.isArray(rawLive)) {
    return null;
  }
  const live = rawLive as Record<string, unknown>;
  const slug = readStr(live, 'slug');
  const rawKind = readStr(live, 'asset_kind') ?? readStr(live, 'asset_type');
  if (!slug || !rawKind || !VALID_KINDS.has(rawKind as AssetKind)) return null;
  const assetKind = rawKind as AssetKind;
  const rawSupply = readStr(live, 'declared_supply_state');
  const declared: DeclaredSupplyState = rawSupply && VALID_SUPPLY.has(rawSupply as DeclaredSupplyState) ? (rawSupply as DeclaredSupplyState) : 'preparing';
  const rawRuntime = readStr(live, 'runtime_gate_state');
  const runtime: RuntimeGateState = rawRuntime && VALID_RUNTIME.has(rawRuntime as RuntimeGateState) ? (rawRuntime as RuntimeGateState) : 'preparing';
  const wave: 1 | 2 = declared === 'explicit_gap' ? 2 : 1;
  const bizDomainId = resolveFrontendBizDomainId(live, 2);
  const domainMeta = TEN_BUSINESS_DOMAINS.find((d) => d.id === bizDomainId) ?? TEN_BUSINESS_DOMAINS[1]!;
  const actionTier = defaultActionTier(assetKind, live);
  const [tierZh, tierEn] = TIER_LABELS[actionTier];
  const nameFallback = readStr(live, 'name') ?? slug;
  const summaryFallback = readStr(live, 'summary') ?? (locale === 'en' ? 'Read-only capability asset synced from the live catalog gateway.' : '从实时目录网关同步的只读能力资产。');

  const skeleton: CatalogAssetDto = {
    slug,
    canonical_slug: readStr(live, 'canonical_slug') ?? slug,
    aliases: [],
    asset_kind: assetKind,
    wave,
    biz_domain_id: bizDomainId,
    problem_family_ids: mapProblemFamilies(live),
    platforms: ['amazon', 'shopify'],
    action_tier: actionTier,
    action_tier_label_zh: tierZh,
    action_tier_label_en: tierEn,
    name_zh: readStr(live, 'name_zh') ?? nameFallback,
    name_en: readStr(live, 'name_en') ?? nameFallback,
    summary_zh: readStr(live, 'summary_zh') ?? summaryFallback,
    summary_en: readStr(live, 'summary_en') ?? summaryFallback,
    capability_graph: {
      l1_domain_zh: domainMeta.labelZh, l1_domain_en: domainMeta.labelEn,
      l2_value_stream_zh: domainMeta.labelZh, l2_value_stream_en: domainMeta.labelEn,
      l3_capability_group_zh: readStr(live, 'name_zh') ?? nameFallback,
      l3_capability_group_en: readStr(live, 'name_en') ?? nameFallback,
      l4_atomic_unit_zh: readStr(live, 'name_zh') ?? nameFallback,
      l4_atomic_unit_en: readStr(live, 'name_en') ?? nameFallback,
    },
    versions: { capability_standard_version: '1.0.0', solution_release_version: '1.0.0', engine_interface_version: 'skill-cv-v1' },
    pricing: {
      billing_mode: wave === 2 ? 'wave2_reserve' : 'per_outcome_unit',
      unit_price_credits: 0, price_placeholder: false,
      unit_label_zh: wave === 2 ? '储备规格预览' : '随工作区共享开放',
      unit_label_en: wave === 2 ? 'Reserve spec preview' : 'Included with workspace',
      not_charged_rules_zh: '仅只读核验或随工作区开放，未产生有效交付单元不扣费。',
      not_charged_rules_en: 'Read-only or workspace-included; zero charge without valid outcome units.',
      trial_units: 0, trial_available: false,
      appeal_policy_zh: '支持 72 小时验收期内带证据申诉复核。',
      appeal_policy_en: 'Eligible for 72-hour evidence-backed appeal review.',
    },
    explicit_inputs_zh: ['公开脱敏业务文本或结构化表格（不含买家私密信息）'],
    explicit_inputs_en: ['Sanitized public business text or structured tables (zero buyer PII)'],
    explicit_deliverables_zh: ['带证据引文与核验边界的结构化结果清单'],
    explicit_deliverables_en: ['Structured output manifest with evidence citations and boundaries'],
    negative_boundaries_zh: ['仅执行只读分析核查，不自动修改线上店铺数据，不越权访问私密资料'],
    negative_boundaries_en: ['Strictly read-only analysis; never modifies live store listings or private records'],
    supported_channels: ['amazon', 'shopify'],
    input_threshold_zh: '公开脱敏样本输入（零私密资料）',
    input_threshold_en: 'Sanitized public sample input (zero private data)',
    deliverable_granularity_zh: '带证据出处与边界声明的结构化清单',
    deliverable_granularity_en: 'Evidence-anchored structured manifest',
    dependencies: { all: [], one: [], optional: [] },
    workspace_reuse: { evaluated: false, reused_count: 0, delta_count: 0, items: [] },
    declared_supply_state: declared,
    runtime_gate_state: runtime,
    gates_7d: makeStandardGates(slug, declared, runtime),
    deliverable_anatomy: {
      synthetic: true, fixture_ref: 'SYN0000101',
      benchmark_states: makeBenchmarks(
        'GEN-EV-CHECK-01', '公开样本证据出处核验示例', 'Public Sample Evidence Check',
        '以官方公开合成样本展示核验条款、证据出处及边界说明。',
        'Illustrates clause citations, evidence links, and boundaries on synthetic data.',
      ),
    },
  };

  return { ...mergeLiveCatalogItem(skeleton, live, locale), wave, biz_domain_id: bizDomainId };
}

export interface CatalogDetailFetchResult {
  readonly state: 'resolved' | 'not_found' | 'error';
  readonly item: CatalogAssetDto | null;
}

export async function fetchCatalogDetailWithFallback(
  slug: string,
  locale: Locale,
  fetchImpl: typeof fetch = fetch,
): Promise<CatalogDetailFetchResult> {
  const trimmed = slug.trim();
  if (!trimmed) return { state: 'not_found', item: null };
  const normalized = trimmed.toLowerCase();
  const staticBase = STATIC_BASELINE_ITEMS.find(
    (entry) =>
      entry.slug.toLowerCase() === normalized ||
      entry.aliases.some((alias) => alias.toLowerCase() === normalized),
  );
  try {
    const resp = await storeFetchJson<{ readonly item?: unknown }>(
      `/api/store/v1/catalog/${encodeURIComponent(trimmed)}?lang=${locale}&perspective=seller`,
      { method: 'GET', timeoutMs: 4_500, fetchImpl },
    );
    const item = resp?.item
      ? staticBase
        ? mergeLiveCatalogItem(staticBase, resp.item, locale)
        : buildLiveCatalogItem(resp.item, locale)
      : null;
    if (!item) return { state: staticBase ? 'error' : 'not_found', item: staticBase ?? null };
    return { state: 'resolved', item };
  } catch (err) {
    if (err instanceof StoreApiError && err.status === 404) {
      return { state: 'not_found', item: null };
    }
    return { state: 'error', item: staticBase ?? null };
  }
}
