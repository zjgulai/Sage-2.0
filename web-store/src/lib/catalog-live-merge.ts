import type {
  ActionTierLevel,
  CatalogAssetDto,
  DeclaredSupplyState,
  DeliverableBenchmarkItem,
  DependencyNodeDto,
  MarketplacePlatformKey,
  RuntimeGateState,
  SevenDimGateDto,
  WorkspaceReuseItemDto,
} from './catalog-types.ts';
import type { Locale } from './i18n.ts';
import type { AssetKind } from './static-slugs.ts';
import { TEN_BUSINESS_DOMAINS } from './taxonomy-data.ts';
import { parseWorkflowInputSchema } from './workflow-schema-types.ts';

type MutableRecord = Record<string, unknown>;

const L1_DOMAIN_FALLBACK_IDS: Readonly<Record<string, number>> = {
  '数据与AI运行': 4,
  '财务与合规': 10,
  '经营与组织': 9,
  '服务与体验': 7,
  '品牌与增长': 3,
  '产品与创新': 2,
  '渠道经营': 4,
  '营销与投放': 5,
  '内容与创意': 6,
  '供应与履约': 8,
  '新市场进入': 1,
  '出海准备与政策': 10,
};

function matchFrontendBizDomainByLabel(label: string | undefined): number | undefined {
  if (!label) return undefined;
  const trimmed = label.trim();
  if (!trimmed) return undefined;
  const exact = TEN_BUSINESS_DOMAINS.find((d) => d.labelZh === trimmed);
  if (exact) return exact.id;
  const mapped = L1_DOMAIN_FALLBACK_IDS[trimmed];
  if (mapped !== undefined) return mapped;
  return TEN_BUSINESS_DOMAINS.find((d) => d.catalogAliasZh === trimmed)?.id;
}

export function resolveFrontendBizDomainId(rawLive: unknown, fallback = 2): number {
  const live = asRecord(rawLive);
  if (!live) return fallback;
  const graph = asRecord(live.capability_graph);
  const byLabel =
    matchFrontendBizDomainByLabel(pickString(graph, 'l1_domain_zh')) ??
    matchFrontendBizDomainByLabel(pickString(graph, 'l1_domain'));
  if (byLabel !== undefined) return byLabel;
  const rawId = asNumber(live.biz_domain_id) ?? asNumber(live.biz_domain);
  if (rawId !== undefined && Number.isInteger(rawId) && rawId >= 1 && rawId <= 10) {
    return rawId;
  }
  return fallback;
}

const ASSET_KINDS: ReadonlySet<AssetKind> = new Set<AssetKind>([
  'workflow',
  'workbench',
  'skill',
  'knowledge_base',
  'extension_package',
  'tool_service',
]);
const SUPPLY_STATES: ReadonlySet<DeclaredSupplyState> = new Set<DeclaredSupplyState>([
  'runnable',
  'preparing',
  'explicit_gap',
]);
const RUNTIME_STATES: ReadonlySet<RuntimeGateState> = new Set<RuntimeGateState>([
  'runnable',
  'ready',
  'preparing',
  'degraded_sample_only',
  'blocked_prerequisite',
  'not_executable',
  'unknown',
]);
const ACTION_TIERS: ReadonlySet<ActionTierLevel> = new Set<ActionTierLevel>([
  'L0',
  'L1',
  'L2',
  'L3',
  'L4',
]);
const PLATFORM_KEYS: ReadonlySet<MarketplacePlatformKey> =
  new Set<MarketplacePlatformKey>([
    'amazon',
    'shopify',
    'tiktok_shop',
    'meta_cross',
  ]);
const GATE_DIMENSIONS: ReadonlySet<SevenDimGateDto['dimension']> =
  new Set<SevenDimGateDto['dimension']>([
    'mounted',
    'authorized',
    'scoped',
    'quota_ready',
    'engine_ready',
    'compliance_ready',
    'available',
  ]);
const GATE_STATES: ReadonlySet<SevenDimGateDto['state']> = new Set<
  SevenDimGateDto['state']
>(['passed', 'blocked', 'pending', 'not_applicable']);
const BENCH_VERDICTS: ReadonlySet<DeliverableBenchmarkItem['verdict_state']> =
  new Set<DeliverableBenchmarkItem['verdict_state']>([
    'non_compliant_with_clause',
    'compliant',
    'cannot_judge_missing_input',
  ]);

const OWNER_ROLE_LABELS: Readonly<
  Record<string, { readonly zh: string; readonly en: string }>
> = {
  workspace_admin: { zh: '工作区管理员', en: 'Workspace Admin' },
  billing_admin: { zh: '计费管理员', en: 'Billing Admin' },
  platform_ops: { zh: '平台供给运营', en: 'Platform Supply Ops' },
  account_owner: { zh: '账户所有者', en: 'Account Owner' },
};

function asRecord(value: unknown): MutableRecord | null {
  return value !== null && typeof value === 'object' && !Array.isArray(value)
    ? (value as MutableRecord)
    : null;
}

function asString(value: unknown): string | undefined {
  return typeof value === 'string' && value.trim().length > 0
    ? value
    : undefined;
}

function asNumber(value: unknown): number | undefined {
  return typeof value === 'number' && Number.isFinite(value) ? value : undefined;
}

function asBoolean(value: unknown): boolean | undefined {
  return typeof value === 'boolean' ? value : undefined;
}

function asStringArray(value: unknown): string[] | undefined {
  if (!Array.isArray(value)) return undefined;
  const items = value.filter(
    (item): item is string => typeof item === 'string' && item.trim().length > 0,
  );
  return items.length > 0 ? items : undefined;
}

function pickString(
  rec: MutableRecord | null,
  ...keys: string[]
): string | undefined {
  if (!rec) return undefined;
  for (const key of keys) {
    const value = asString(rec[key]);
    if (value !== undefined) return value;
  }
  return undefined;
}

function pickStringArray(
  rec: MutableRecord | null,
  ...keys: string[]
): string[] | undefined {
  if (!rec) return undefined;
  for (const key of keys) {
    const value = asStringArray(rec[key]);
    if (value !== undefined) return value;
  }
  return undefined;
}

function mergeCapabilityGraph(
  raw: unknown,
  base: CatalogAssetDto['capability_graph'],
  locale: Locale,
): CatalogAssetDto['capability_graph'] {
  const rec = asRecord(raw);
  if (!rec) return base;
  const isZh = locale === 'zh';
  const l1Zh = pickString(rec, 'l1_domain_zh') ?? (isZh ? pickString(rec, 'l1_domain') : undefined);
  const l1En = pickString(rec, 'l1_domain_en') ?? (!isZh ? pickString(rec, 'l1_domain') : undefined);
  const l2Zh =
    pickString(rec, 'l2_value_stream_zh') ??
    (isZh ? pickString(rec, 'l2_value_stream') : undefined);
  const l2En =
    pickString(rec, 'l2_value_stream_en') ??
    (!isZh ? pickString(rec, 'l2_value_stream') : undefined);
  const l3Zh =
    pickString(rec, 'l3_capability_group_zh') ??
    (isZh ? pickString(rec, 'l3_capability_group') : undefined);
  const l3En =
    pickString(rec, 'l3_capability_group_en') ??
    (!isZh ? pickString(rec, 'l3_capability_group') : undefined);
  const l4Zh =
    pickString(rec, 'l4_atomic_unit_zh') ??
    (isZh ? pickString(rec, 'l4_atomic_unit') : undefined);
  const l4En =
    pickString(rec, 'l4_atomic_unit_en') ??
    (!isZh ? pickString(rec, 'l4_atomic_unit') : undefined);
  return {
    l1_domain_zh: l1Zh ?? base.l1_domain_zh,
    l1_domain_en: l1En ?? base.l1_domain_en,
    l2_value_stream_zh: l2Zh ?? base.l2_value_stream_zh,
    l2_value_stream_en: l2En ?? base.l2_value_stream_en,
    l3_capability_group_zh: l3Zh ?? base.l3_capability_group_zh,
    l3_capability_group_en: l3En ?? base.l3_capability_group_en,
    l4_atomic_unit_zh: l4Zh ?? base.l4_atomic_unit_zh,
    l4_atomic_unit_en: l4En ?? base.l4_atomic_unit_en,
  };
}

function mergeVersions(
  raw: unknown,
  base: CatalogAssetDto['versions'],
): CatalogAssetDto['versions'] {
  const rec = asRecord(raw);
  if (!rec) return base;
  return {
    capability_standard_version:
      pickString(rec, 'capability_standard_version') ??
      base.capability_standard_version,
    solution_release_version:
      pickString(rec, 'solution_release_version') ??
      base.solution_release_version,
    engine_interface_version:
      pickString(rec, 'engine_interface_version') ??
      base.engine_interface_version,
  };
}

function mergePricing(
  raw: unknown,
  base: CatalogAssetDto['pricing'],
  locale: Locale,
): CatalogAssetDto['pricing'] {
  const rec = asRecord(raw);
  if (!rec) return base;
  const isZh = locale === 'zh';
  const rawBillingMode = asString(rec.billing_mode);
  const billingMode: CatalogAssetDto['pricing']['billing_mode'] =
    rawBillingMode === 'per_outcome_unit' || rawBillingMode === 'wave2_reserve'
      ? rawBillingMode
      : base.billing_mode;
  const unitPrice = asNumber(rec.unit_price_credits);
  const pricePlaceholder = asBoolean(rec.price_placeholder);
  const trialUnits = asNumber(rec.trial_units);
  const trialAvailable = asBoolean(rec.trial_available);
  const unitLabelZh =
    pickString(rec, 'unit_label_zh') ??
    (isZh ? pickString(rec, 'unit_label') : undefined);
  const unitLabelEn =
    pickString(rec, 'unit_label_en') ??
    (!isZh ? pickString(rec, 'unit_label') : undefined);
  const notChargedZh =
    pickString(rec, 'not_charged_rules_zh') ??
    (isZh ? pickString(rec, 'not_charged_rules') : undefined);
  const notChargedEn =
    pickString(rec, 'not_charged_rules_en') ??
    (!isZh ? pickString(rec, 'not_charged_rules') : undefined);
  const appealZh =
    pickString(rec, 'appeal_policy_zh') ??
    (isZh ? pickString(rec, 'appeal_policy') : undefined);
  const appealEn =
    pickString(rec, 'appeal_policy_en') ??
    (!isZh ? pickString(rec, 'appeal_policy') : undefined);

  return {
    billing_mode: billingMode,
    unit_price_credits: unitPrice ?? base.unit_price_credits,
    price_placeholder: pricePlaceholder ?? base.price_placeholder,
    unit_label_zh: unitLabelZh ?? base.unit_label_zh,
    unit_label_en: unitLabelEn ?? base.unit_label_en,
    not_charged_rules_zh: notChargedZh ?? base.not_charged_rules_zh,
    not_charged_rules_en: notChargedEn ?? base.not_charged_rules_en,
    trial_units: trialUnits ?? base.trial_units,
    trial_available: trialAvailable ?? base.trial_available,
    appeal_policy_zh: appealZh ?? base.appeal_policy_zh,
    appeal_policy_en: appealEn ?? base.appeal_policy_en,
  };
}

function mapDependencyList(
  raw: unknown,
  baseList: readonly DependencyNodeDto[],
): readonly DependencyNodeDto[] {
  if (!Array.isArray(raw)) return baseList;
  const bySlug = new Map(baseList.map((dep) => [dep.slug, dep]));
  const mapped: DependencyNodeDto[] = [];
  for (const item of raw) {
    const rec = asRecord(item);
    if (!rec) continue;
    const slug = pickString(rec, 'slug');
    const rawKind = pickString(rec, 'asset_kind');
    const baseDep = slug ? bySlug.get(slug) : undefined;
    const assetKind =
      rawKind && ASSET_KINDS.has(rawKind as AssetKind)
        ? (rawKind as AssetKind)
        : baseDep?.asset_kind;
    if (!slug || !assetKind) continue;
    const sharedLabel = pickString(rec, 'label');
    const minVersion = pickString(rec, 'min_version');
    mapped.push({
      asset_kind: assetKind,
      slug,
      label_zh:
        pickString(rec, 'label_zh') ?? sharedLabel ?? baseDep?.label_zh ?? slug,
      label_en:
        pickString(rec, 'label_en') ?? sharedLabel ?? baseDep?.label_en ?? slug,
      ...(minVersion ?? baseDep?.min_version
        ? { min_version: minVersion ?? baseDep?.min_version }
        : {}),
    });
  }
  return mapped.length > 0 ? mapped : baseList;
}

function mergeDependencies(
  raw: unknown,
  base: CatalogAssetDto['dependencies'],
): CatalogAssetDto['dependencies'] {
  const rec = asRecord(raw);
  if (!rec) return base;
  return {
    all: mapDependencyList(rec.all, base.all),
    one: mapDependencyList(rec.one, base.one),
    optional: mapDependencyList(rec.optional, base.optional),
  };
}

function mergeWorkspaceReuse(
  raw: unknown,
  base: CatalogAssetDto['workspace_reuse'],
  locale: Locale,
): CatalogAssetDto['workspace_reuse'] {
  const rec = asRecord(raw);
  if (!rec) return base;
  const bySlug = new Map(base.items.map((item) => [item.slug, item]));
  let items: WorkspaceReuseItemDto[] = [...base.items];
  if (Array.isArray(rec.items)) {
    const mapped: WorkspaceReuseItemDto[] = [];
    for (const entry of rec.items) {
      const item = asRecord(entry);
      if (!item) continue;
      const slug = pickString(item, 'slug');
      const rawKind = pickString(item, 'asset_kind');
      const rawStatus = pickString(item, 'status');
      const assetKind =
        rawKind && ASSET_KINDS.has(rawKind as AssetKind)
          ? (rawKind as AssetKind)
          : bySlug.get(slug ?? '')?.asset_kind;
      if (
        !slug ||
        !assetKind ||
        (rawStatus !== 'reused_in_workspace' && rawStatus !== 'delta_new_mount')
      ) {
        continue;
      }
      const baseItem = bySlug.get(slug);
      const rawSource = pickString(item, 'source');
      const sourceZh =
        pickString(item, 'source_zh') ??
        (locale === 'zh' ? rawSource : undefined) ??
        baseItem?.source_zh ??
        slug;
      const sourceEn =
        pickString(item, 'source_en') ??
        (locale === 'en' ? rawSource : undefined) ??
        baseItem?.source_en ??
        slug;
      mapped.push({
        slug,
        asset_kind: assetKind,
        label_zh: pickString(item, 'label_zh') ?? baseItem?.label_zh ?? slug,
        label_en: pickString(item, 'label_en') ?? baseItem?.label_en ?? slug,
        status: rawStatus,
        source_zh: sourceZh,
        source_en: sourceEn,
      });
    }
    items = mapped;
  }
  return {
    evaluated: asBoolean(rec.evaluated) ?? base.evaluated,
    reused_count: asNumber(rec.reused_count) ?? base.reused_count,
    delta_count: asNumber(rec.delta_count) ?? base.delta_count,
    items,
  };
}

function mergeGates(
  raw: unknown,
  base: readonly SevenDimGateDto[],
): readonly SevenDimGateDto[] {
  if (!Array.isArray(raw)) return base;
  const baseByDimension = new Map(base.map((gate) => [gate.dimension, gate]));
  const mapped: SevenDimGateDto[] = [];
  for (const entry of raw) {
    const rec = asRecord(entry);
    if (!rec) continue;
    const dimension = pickString(rec, 'dimension');
    if (
      !dimension ||
      !GATE_DIMENSIONS.has(dimension as SevenDimGateDto['dimension'])
    ) {
      continue;
    }
    const dim = dimension as SevenDimGateDto['dimension'];
    const baseGate = baseByDimension.get(dim);
    const rawState = pickString(rec, 'state');
    const state: SevenDimGateDto['state'] =
      rawState && GATE_STATES.has(rawState as SevenDimGateDto['state'])
        ? (rawState as SevenDimGateDto['state'])
        : (baseGate?.state ?? 'pending');
    const blocker = pickString(rec, 'blocker_reason');
    const ownerCode = pickString(rec, 'owner_role');
    const ownerLabels = ownerCode ? OWNER_ROLE_LABELS[ownerCode] : undefined;
    const remedy = asRecord(rec.remediation_action);
    const targetRoute =
      pickString(remedy, 'target_route') ?? baseGate?.target_route ?? null;
    mapped.push({
      dimension: dim,
      order: asNumber(rec.order) ?? baseGate?.order ?? mapped.length + 1,
      label_zh: pickString(rec, 'label_zh') ?? baseGate?.label_zh ?? dim,
      label_en: pickString(rec, 'label_en') ?? baseGate?.label_en ?? dim,
      state,
      blocker_reason_zh:
        pickString(rec, 'blocker_reason_zh') ??
        blocker ??
        baseGate?.blocker_reason_zh ??
        null,
      blocker_reason_en:
        pickString(rec, 'blocker_reason_en') ??
        blocker ??
        baseGate?.blocker_reason_en ??
        null,
      owner_role_zh:
        pickString(rec, 'owner_role_zh') ??
        ownerLabels?.zh ??
        ownerCode ??
        baseGate?.owner_role_zh ??
        null,
      owner_role_en:
        pickString(rec, 'owner_role_en') ??
        ownerLabels?.en ??
        ownerCode ??
        baseGate?.owner_role_en ??
        null,
      target_route: targetRoute,
      action_label_zh:
        pickString(remedy, 'label_zh') ??
        pickString(rec, 'action_label_zh') ??
        baseGate?.action_label_zh ??
        null,
      action_label_en:
        pickString(remedy, 'label_en') ??
        pickString(rec, 'action_label_en') ??
        baseGate?.action_label_en ??
        null,
    });
  }
  return mapped.length > 0 ? mapped : base;
}

function mergeBenchmarks(
  raw: unknown,
  base: readonly DeliverableBenchmarkItem[],
): readonly DeliverableBenchmarkItem[] {
  if (!Array.isArray(raw)) return base;
  const baseByVerdict = new Map(
    base.map((benchmark) => [benchmark.verdict_state, benchmark]),
  );
  const mapped: DeliverableBenchmarkItem[] = [];
  for (const entry of raw) {
    const rec = asRecord(entry);
    if (!rec) continue;
    const rawVerdict = pickString(rec, 'verdict_state');
    if (
      !rawVerdict ||
      !BENCH_VERDICTS.has(
        rawVerdict as DeliverableBenchmarkItem['verdict_state'],
      )
    ) {
      continue;
    }
    const verdict =
      rawVerdict as DeliverableBenchmarkItem['verdict_state'];
    const baseItem = baseByVerdict.get(verdict);
    const clauseTitle = pickString(rec, 'clause_title');
    const evidence = pickString(rec, 'evidence_excerpt');
    const billing = pickString(rec, 'billing_effect');
    mapped.push({
      verdict_state: verdict,
      badge_label_zh:
        pickString(rec, 'badge_label_zh') ?? baseItem?.badge_label_zh ?? verdict,
      badge_label_en:
        pickString(rec, 'badge_label_en') ?? baseItem?.badge_label_en ?? verdict,
      clause_code:
        pickString(rec, 'clause_code') ?? baseItem?.clause_code ?? 'GEN-RULE-01',
      clause_title_zh:
        pickString(rec, 'clause_title_zh') ??
        clauseTitle ??
        baseItem?.clause_title_zh ??
        '',
      clause_title_en:
        pickString(rec, 'clause_title_en') ??
        clauseTitle ??
        baseItem?.clause_title_en ??
        '',
      evidence_excerpt_zh:
        pickString(rec, 'evidence_excerpt_zh') ??
        evidence ??
        baseItem?.evidence_excerpt_zh ??
        '',
      evidence_excerpt_en:
        pickString(rec, 'evidence_excerpt_en') ??
        evidence ??
        baseItem?.evidence_excerpt_en ??
        '',
      billing_effect_zh:
        pickString(rec, 'billing_effect_zh') ??
        billing ??
        baseItem?.billing_effect_zh ??
        '',
      billing_effect_en:
        pickString(rec, 'billing_effect_en') ??
        billing ??
        baseItem?.billing_effect_en ??
        '',
    });
  }
  return mapped.length > 0 ? mapped : base;
}

function mergeDeliverableAnatomy(
  raw: unknown,
  base: CatalogAssetDto['deliverable_anatomy'],
): CatalogAssetDto['deliverable_anatomy'] {
  const rec = asRecord(raw);
  if (!rec) return base;
  return {
    synthetic: true,
    fixture_ref: pickString(rec, 'fixture_ref') ?? base.fixture_ref,
    benchmark_states: mergeBenchmarks(
      rec.benchmark_states,
      base.benchmark_states,
    ),
  };
}

/**
 * Merges every field returned by GET /api/store/v1/catalog into a frontend
 * CatalogAssetDto baseline instead of only overriding two supply-state fields.
 * Server-only projection differences (snake_case active-language aliases,
 * backend owner-role codes, service channel vocabularies) are normalized here.
 */
export function mergeLiveCatalogItem(
  base: CatalogAssetDto,
  rawLive: unknown,
  locale: Locale = 'zh',
): CatalogAssetDto {
  const live = asRecord(rawLive);
  if (!live) return base;

  const isZh = locale === 'zh';
  const rawKind = pickString(live, 'asset_kind', 'asset_type');
  const assetKind =
    rawKind && ASSET_KINDS.has(rawKind as AssetKind)
      ? (rawKind as AssetKind)
      : base.asset_kind;
  const slug = pickString(live, 'slug') ?? base.slug;
  const canonicalSlug =
    pickString(live, 'canonical_slug') ?? slug;
  const aliases = asStringArray(live.aliases) ?? base.aliases;
  const bizDomainId = resolveFrontendBizDomainId(live, base.biz_domain_id);
  const requiredPlanTier =
    asString(live.required_plan_tier) ?? base.required_plan_tier;
  const tierUnlocked = asBoolean(live.tier_unlocked) ?? base.tier_unlocked;
  const problemFamilyId = pickString(live, 'problem_family');
  const problemFamilyIds =
    asStringArray(live.problem_family_ids) ??
    (problemFamilyId && problemFamilyId.startsWith('pf-')
      ? [problemFamilyId]
      : base.problem_family_ids);
  const supportedChannels =
    pickStringArray(live, 'supported_channels') ??
    pickStringArray(asRecord(live.supported_operating_scope), 'channels') ??
    base.supported_channels;
  const explicitPlatforms = asStringArray(live.platforms);
  const derivedPlatforms = pickStringArray(
    asRecord(live.supported_operating_scope),
    'channels',
  )
    ?.map((channel) => {
      if (channel === 'meta_ads') return 'meta_cross';
      if (channel === 'tiktok_ads') return 'tiktok_shop';
      if (channel === 'google_ads') return 'amazon';
      return channel;
    })
    .filter((channel): channel is MarketplacePlatformKey =>
      PLATFORM_KEYS.has(channel as MarketplacePlatformKey),
    );
  const platforms: readonly MarketplacePlatformKey[] =
    explicitPlatforms &&
    explicitPlatforms.every((p) => PLATFORM_KEYS.has(p as MarketplacePlatformKey)) &&
    explicitPlatforms.length > 0
      ? (explicitPlatforms as MarketplacePlatformKey[])
      : derivedPlatforms && derivedPlatforms.length > 0
        ? Array.from(new Set(derivedPlatforms))
        : base.platforms;
  const rawActionTier =
    pickString(live, 'action_tier', 'interface_l4') ?? undefined;
  const actionTier =
    rawActionTier && ACTION_TIERS.has(rawActionTier as ActionTierLevel)
      ? (rawActionTier as ActionTierLevel)
      : base.action_tier;
  const rawSupplyState = pickString(live, 'declared_supply_state');
  const declaredSupplyState: DeclaredSupplyState =
    rawSupplyState && SUPPLY_STATES.has(rawSupplyState as DeclaredSupplyState)
      ? (rawSupplyState as DeclaredSupplyState)
      : base.declared_supply_state;
  const rawRuntimeState = pickString(live, 'runtime_gate_state');
  const runtimeGateState: RuntimeGateState =
    rawRuntimeState && RUNTIME_STATES.has(rawRuntimeState as RuntimeGateState)
      ? (rawRuntimeState as RuntimeGateState)
      : base.runtime_gate_state;

  const rawNegative = live.negative_boundaries;
  const negativeRecord = asRecord(rawNegative);
  const activeNotDone = pickString(negativeRecord, 'not_done');
  const negativeZh =
    asStringArray(rawNegative) ??
    asStringArray(live.negative_boundaries_zh) ??
    (isZh && activeNotDone ? [activeNotDone] : undefined) ??
    base.negative_boundaries_zh;
  const negativeEn =
    asStringArray(rawNegative) ??
    asStringArray(live.negative_boundaries_en) ??
    (!isZh && activeNotDone ? [activeNotDone] : undefined) ??
    base.negative_boundaries_en;

  const activeName = pickString(live, 'name');
  const activeSummary = pickString(live, 'summary');
  const pricingRaw = asRecord(live.pricing);
  const parsedInputSchema =
    live.input_schema !== undefined
      ? parseWorkflowInputSchema(live.input_schema)
      : base.input_schema;

  return {
    slug,
    canonical_slug: canonicalSlug,
    aliases,
    asset_kind: assetKind,
    wave: base.wave,
    biz_domain_id:
      Number.isInteger(bizDomainId) && bizDomainId >= 1 && bizDomainId <= 10
        ? bizDomainId
        : base.biz_domain_id,
    problem_family_ids: problemFamilyIds,
    platforms,
    action_tier: actionTier,
    action_tier_label_zh:
      pickString(live, 'action_tier_label_zh') ?? base.action_tier_label_zh,
    action_tier_label_en:
      pickString(live, 'action_tier_label_en') ?? base.action_tier_label_en,
    name_zh:
      pickString(live, 'name_zh') ??
      (isZh ? activeName : undefined) ??
      base.name_zh,
    name_en:
      pickString(live, 'name_en') ??
      (!isZh ? activeName : undefined) ??
      base.name_en,
    summary_zh:
      pickString(live, 'summary_zh') ??
      (isZh ? activeSummary : undefined) ??
      base.summary_zh,
    summary_en:
      pickString(live, 'summary_en') ??
      (!isZh ? activeSummary : undefined) ??
      base.summary_en,
    capability_graph: mergeCapabilityGraph(
      live.capability_graph,
      base.capability_graph,
      locale,
    ),
    versions: mergeVersions(live.versions, base.versions),
    pricing: mergePricing(pricingRaw, base.pricing, locale),
    explicit_inputs_zh:
      pickStringArray(live, 'explicit_inputs_zh') ??
      base.explicit_inputs_zh,
    explicit_inputs_en:
      pickStringArray(live, 'explicit_inputs_en') ??
      base.explicit_inputs_en,
    explicit_deliverables_zh:
      pickStringArray(live, 'explicit_deliverables_zh') ??
      base.explicit_deliverables_zh,
    explicit_deliverables_en:
      pickStringArray(live, 'explicit_deliverables_en') ??
      base.explicit_deliverables_en,
    negative_boundaries_zh: negativeZh,
    negative_boundaries_en: negativeEn,
    supported_channels: supportedChannels,
    input_threshold_zh:
      pickString(live, 'input_threshold_zh') ?? base.input_threshold_zh,
    input_threshold_en:
      pickString(live, 'input_threshold_en') ?? base.input_threshold_en,
    deliverable_granularity_zh:
      pickString(live, 'deliverable_granularity_zh') ??
      base.deliverable_granularity_zh,
    deliverable_granularity_en:
      pickString(live, 'deliverable_granularity_en') ??
      base.deliverable_granularity_en,
    dependencies: mergeDependencies(live.dependencies, base.dependencies),
    workspace_reuse: mergeWorkspaceReuse(
      live.workspace_reuse,
      base.workspace_reuse,
      locale,
    ),
    declared_supply_state: declaredSupplyState,
    runtime_gate_state: runtimeGateState,
    ...(requiredPlanTier !== undefined
      ? { required_plan_tier: requiredPlanTier }
      : {}),
    ...(tierUnlocked !== undefined ? { tier_unlocked: tierUnlocked } : {}),
    gates_7d: mergeGates(live.gates_7d, base.gates_7d),
    deliverable_anatomy: mergeDeliverableAnatomy(
      live.deliverable_anatomy,
      base.deliverable_anatomy,
    ),
    ...(parsedInputSchema !== undefined
      ? { input_schema: parsedInputSchema }
      : {}),
  };
}
