import { create } from 'zustand';
import type { ArmingAxisKey } from '../lib/arming-catalog-defs.ts';
import type {
  ActionTierLevel,
  DeclaredSupplyState,
  MarketplacePlatformKey,
} from '../lib/catalog-data.ts';
import type { PlanTierFilterKey } from '../lib/skill-starter-packs.ts';
import type { AssetKind } from '../lib/static-slugs.ts';
import { parseStrictBizDomainId } from '../lib/taxonomy-data.ts';
import { registerAccountScopedReset } from './useSessionAccountStore.ts';

export type { ArmingAxisKey };

export type SkillLayerFilterKey =
  | 'all'
  | 'atomic'
  | 'role'
  | 'channel_market'
  | 'composite'
  | 'category';

export type FacetTabKey =
  | 'problem_families'
  | 'business_domains'
  | 'asset_classes'
  | 'composition_layer';

/**
 * Strict whitelist regex for Sage minimal matter reference (e.g. "M-204" or "#M-204").
 * Rejects XSS scripts, arbitrary IDs, and real marketplace B0 ASINs.
 */
const MATTER_REF_RE = /^#?([A-Z]{1,4}-\d{1,6})$/;

const WHITELISTED_DISCOVER_PARAMS = new Set<string>([
  'matter_ref', 'matter', 'match_tags', 'q', 'platform', 'supply', 'l4',
  'asset_kind', 'biz_domain', 'problem_family', 'plan_tier',
  'skill_layer', 'seat_role', 'category',
]);
const ALLOWED_SKILL_LAYERS = new Set<string>(['all', 'atomic', 'role', 'channel_market', 'composite', 'category']);
const ALLOWED_CATEGORIES = new Set<string>(['3c_electronics', 'bulky_home', 'beauty_personal_care', 'kids_pets', 'apparel_footwear', 'general']);
const ALLOWED_PLAN_TIERS = new Set<string>(['all', 'free', 'pro', 'pro_plus', 'ultra']);
const ALLOWED_PLATFORMS = new Set<string>(['amazon', 'shopify', 'tiktok_shop', 'meta_cross']);
const ALLOWED_SUPPLY = new Set<string>(['runnable', 'preparing', 'explicit_gap']);
const ALLOWED_TIERS = new Set<string>(['L0', 'L1', 'L2', 'L3', 'L4']);
const ALLOWED_KINDS = new Set<string>(['workflow', 'workbench', 'skill', 'knowledge_base', 'extension_package', 'tool_service']);

const SEAT_ROLE_SLUG_RE = /^[a-z0-9][a-z0-9-]{1,62}$/;
const FORBIDDEN_SEAT_ROLE_RE = /^(?:agt|mgt|ext|specialist-seat)(?:[-_0-9]|$)/i;

export function sanitizePublicSeatRoleParam(raw: string | null | undefined): string | null {
  if (typeof raw !== 'string') return null;
  const trimmed = raw.trim();
  if (!trimmed || FORBIDDEN_SEAT_ROLE_RE.test(trimmed)) return null;
  return SEAT_ROLE_SLUG_RE.test(trimmed) ? trimmed : null;
}

function pickAllowedParam<T extends string>(
  params: URLSearchParams,
  cleanParams: URLSearchParams,
  key: string,
  allowed: ReadonlySet<string>,
  normalize = false,
): { readonly value: T | null; readonly sanitized: boolean } {
  const raw = params.get(key);
  if (raw === null) return { value: null, sanitized: false };
  const candidate = normalize ? raw.trim().toLowerCase() : raw;
  if (!candidate || !allowed.has(candidate)) return { value: null, sanitized: true };
  cleanParams.set(key, candidate);
  return { value: candidate as T, sanitized: normalize && candidate !== raw };
}

export function parseMatterRefToken(
  raw: string | null | undefined,
): string | null {
  if (typeof raw !== 'string') {
    return null;
  }
  const trimmed = raw.trim();
  const match = MATTER_REF_RE.exec(trimmed);
  return match?.[1] ?? null;
}

export function sanitizeMatchTagToken(raw: string): string | null {
  const cleaned = raw
    .replace(/[<>"'`\\\u0000-\u001F]/g, '')
    .trim()
    .slice(0, 28);
  if (!cleaned || /\bB0[A-Z0-9]{8}\b/i.test(cleaned)) {
    return null;
  }
  return cleaned;
}

export interface ParsedDiscoverUrlResult {
  readonly matterRef: string | null;
  readonly matchTags: readonly string[];
  readonly query: string;
  readonly platform: MarketplacePlatformKey | null;
  readonly supply: DeclaredSupplyState | null;
  readonly actionTier: ActionTierLevel | null;
  readonly assetKind: AssetKind | null;
  readonly bizDomainId: number | null;
  readonly problemFamilyId: string | null;
  readonly planTier: PlanTierFilterKey;
  readonly skillLayer: SkillLayerFilterKey;
  readonly seatRole: string | null;
  readonly category: string | null;
  readonly cleanedSearch: string;
  readonly didSanitize: boolean;
}

/**
 * Whitelist parses discover URL query parameters (?matter_ref=, ?match_tags= max 3, etc.)
 * and produces a sanitized query string for window.history.replaceState when any non-whitelisted
 * parameter, invalid matter_ref, or >3 match_tags were stripped.
 */
export function parseAndSanitizeDiscoverSearch(
  rawSearch: string,
): ParsedDiscoverUrlResult {
  const normalizedInput = rawSearch.startsWith('?')
    ? rawSearch.slice(1)
    : rawSearch;
  const params = new URLSearchParams(normalizedInput);
  const cleanParams = new URLSearchParams();
  let didSanitize = false;

  for (const key of Array.from(params.keys())) {
    if (!WHITELISTED_DISCOVER_PARAMS.has(key)) {
      didSanitize = true;
    }
  }

  const rawMatter = params.get('matter_ref') ?? params.get('matter');
  const matterRef = parseMatterRefToken(rawMatter);
  if (rawMatter !== null && matterRef === null) {
    didSanitize = true;
  }
  if (matterRef) {
    cleanParams.set('matter_ref', matterRef);
    if (params.has('matter')) {
      didSanitize = true;
    }
  }

  const rawTagEntries = params.getAll('match_tags');
  const splitTags = rawTagEntries.flatMap((entry) => entry.split(','));
  const validTags: string[] = [];
  for (const item of splitTags) {
    if (!item.trim()) {
      continue;
    }
    const sanitized = sanitizeMatchTagToken(item);
    if (!sanitized) {
      didSanitize = true;
      continue;
    }
    if (validTags.includes(sanitized)) {
      didSanitize = true;
      continue;
    }
    if (validTags.length >= 3) {
      didSanitize = true;
      continue;
    }
    validTags.push(sanitized);
  }
  if (validTags.length > 0) {
    cleanParams.set('match_tags', validTags.join(','));
  } else if (params.has('match_tags')) {
    didSanitize = true;
  }

  const rawQuery = params.get('q');
  const query = rawQuery
    ? rawQuery.replace(/[<>\u0000-\u001F]/g, '').trim().slice(0, 80)
    : '';
  if (rawQuery !== null && query !== rawQuery) {
    didSanitize = true;
  }
  if (query) {
    cleanParams.set('q', query);
  }

  const pPlat = pickAllowedParam<MarketplacePlatformKey>(params, cleanParams, 'platform', ALLOWED_PLATFORMS);
  const pSupply = pickAllowedParam<DeclaredSupplyState>(params, cleanParams, 'supply', ALLOWED_SUPPLY);
  const pTier = pickAllowedParam<ActionTierLevel>(params, cleanParams, 'l4', ALLOWED_TIERS);
  const pKind = pickAllowedParam<AssetKind>(params, cleanParams, 'asset_kind', ALLOWED_KINDS);
  const pCat = pickAllowedParam<string>(params, cleanParams, 'category', ALLOWED_CATEGORIES, true);
  if (pPlat.sanitized || pSupply.sanitized || pTier.sanitized || pKind.sanitized || pCat.sanitized) {
    didSanitize = true;
  }

  const rawBizDomain = params.get('biz_domain');
  const bizDomainId = parseStrictBizDomainId(rawBizDomain);
  if (rawBizDomain !== null && bizDomainId === null) didSanitize = true;
  else if (bizDomainId !== null) cleanParams.set('biz_domain', String(bizDomainId));

  const rawPf = params.get('problem_family');
  const problemFamilyId = rawPf && /^pf-[a-z0-9-]+$/.test(rawPf) ? rawPf : null;
  if (rawPf !== null && !problemFamilyId) didSanitize = true;
  else if (problemFamilyId) cleanParams.set('problem_family', problemFamilyId);

  const rawPlanTier = params.get('plan_tier');
  const normPlanTier = rawPlanTier?.trim().toLowerCase() ?? '';
  const planTier: PlanTierFilterKey =
    normPlanTier && ALLOWED_PLAN_TIERS.has(normPlanTier) ? (normPlanTier as PlanTierFilterKey) : 'all';
  if (rawPlanTier !== null && !ALLOWED_PLAN_TIERS.has(normPlanTier)) didSanitize = true;
  else if (planTier !== 'all') cleanParams.set('plan_tier', planTier);

  const rawSkillLayer = params.get('skill_layer');
  const normSkillLayer = rawSkillLayer?.trim().toLowerCase() ?? '';
  const skillLayer: SkillLayerFilterKey =
    normSkillLayer && ALLOWED_SKILL_LAYERS.has(normSkillLayer) ? (normSkillLayer as SkillLayerFilterKey) : 'all';
  if (rawSkillLayer !== null && !ALLOWED_SKILL_LAYERS.has(normSkillLayer)) didSanitize = true;
  else if (skillLayer !== 'all') cleanParams.set('skill_layer', skillLayer);

  const rawSeatRole = params.get('seat_role');
  const seatRole = sanitizePublicSeatRoleParam(rawSeatRole);
  if (rawSeatRole !== null && (!seatRole || seatRole !== rawSeatRole)) didSanitize = true;
  if (seatRole) cleanParams.set('seat_role', seatRole);

  const serialized = cleanParams.toString();
  return {
    matterRef,
    matchTags: validTags,
    query,
    platform: pPlat.value,
    supply: pSupply.value,
    actionTier: pTier.value,
    assetKind: pKind.value,
    bizDomainId,
    problemFamilyId,
    planTier,
    skillLayer,
    seatRole,
    category: pCat.value,
    cleanedSearch: serialized ? `?${serialized}` : '',
    didSanitize,
  };
}

export interface SourcingFunnelState {
  readonly matterContextRef: string | null;
  readonly stashedMatterContext: {
    readonly matterRef: string;
    readonly matchTags: readonly string[];
  } | null;
  readonly matchTags: readonly string[];
  readonly query: string;
  readonly activeFacetTab: FacetTabKey | null;
  readonly selectedPlatforms: readonly MarketplacePlatformKey[];
  readonly selectedSupplyStates: readonly DeclaredSupplyState[];
  readonly selectedActionTiers: readonly ActionTierLevel[];
  readonly selectedProblemFamilyId: string | null;
  readonly selectedBizDomainId: number | null;
  readonly selectedTaskKeyword: string | null;
  readonly selectedAssetKinds: readonly AssetKind[];
  readonly selectedPlanTier: PlanTierFilterKey;
  readonly selectedSkillLayer: SkillLayerFilterKey;
  readonly selectedSeatRole: string | null;
  readonly selectedCategory: string | null;
  readonly activeArmingAxis: ArmingAxisKey;
  readonly page: number;
  hydrateFromUrlSearch: (rawSearch: string) => ParsedDiscoverUrlResult;
  setMatterContext: (rawRef: string | null, rawTags?: readonly string[]) => void;
  updateLocalMatchTags: (nextTags: readonly string[]) => void;
  switchToStandaloneMode: () => void;
  restoreStashedMatterContext: () => void;
  setQuery: (nextQuery: string) => void;
  setActiveFacetTab: (tab: FacetTabKey | null) => void;
  togglePlatform: (platform: MarketplacePlatformKey) => void;
  toggleSupplyState: (state: DeclaredSupplyState) => void;
  toggleActionTier: (tier: ActionTierLevel) => void;
  selectProblemFamily: (id: string | null) => void;
  selectBizDomain: (domainId: number | null, taskKeyword?: string | null) => void;
  toggleAssetKind: (kind: AssetKind) => void;
  selectPlanTier: (tier: PlanTierFilterKey) => void;
  selectSkillLayer: (layer: SkillLayerFilterKey) => void;
  selectSeatRole: (roleSlug: string | null) => void;
  selectCategory: (category: string | null) => void;
  setActiveArmingAxis: (axis: ArmingAxisKey) => void;
  setPage: (nextPage: number) => void;
  resetFilters: () => void;
}

export const useSourcingFunnelStore = create<SourcingFunnelState>((set, get) => ({
  matterContextRef: null,
  stashedMatterContext: null,
  matchTags: [],
  query: '',
  activeFacetTab: null,
  selectedPlatforms: [],
  selectedSupplyStates: [],
  selectedActionTiers: [],
  selectedProblemFamilyId: null,
  selectedBizDomainId: null,
  selectedTaskKeyword: null,
  selectedAssetKinds: [],
  selectedPlanTier: 'all',
  selectedSkillLayer: 'all',
  selectedSeatRole: null,
  selectedCategory: null,
  activeArmingAxis: 'scenario',
  page: 1,

  hydrateFromUrlSearch(rawSearch) {
    const parsed = parseAndSanitizeDiscoverSearch(rawSearch);
    set({
      matterContextRef: parsed.matterRef,
      stashedMatterContext: null,
      matchTags: parsed.matchTags,
      query: parsed.query,
      selectedPlatforms: parsed.platform ? [parsed.platform] : [],
      selectedSupplyStates: parsed.supply ? [parsed.supply] : [],
      selectedActionTiers: parsed.actionTier ? [parsed.actionTier] : [],
      selectedAssetKinds: parsed.assetKind ? [parsed.assetKind] : [],
      selectedBizDomainId: parsed.bizDomainId,
      selectedProblemFamilyId: parsed.problemFamilyId,
      selectedTaskKeyword: null,
      selectedPlanTier: parsed.planTier,
      selectedSkillLayer: parsed.skillLayer,
      selectedSeatRole: parsed.seatRole,
      selectedCategory: parsed.category,
      page: 1,
    });
    return parsed;
  },

  setMatterContext(rawRef, rawTags = []) {
    const parsedRef = parseMatterRefToken(rawRef);
    const cleanedTags = rawTags
      .map((t) => sanitizeMatchTagToken(t))
      .filter((t): t is string => t !== null)
      .slice(0, 3);
    set({
      matterContextRef: parsedRef,
      matchTags: parsedRef ? cleanedTags : [],
      stashedMatterContext: null,
      page: 1,
    });
  },

  updateLocalMatchTags(nextTags) {
    const cleaned = Array.from(
      new Set(
        nextTags
          .map((t) => sanitizeMatchTagToken(t))
          .filter((t): t is string => t !== null),
      ),
    ).slice(0, 3);
    set({ matchTags: cleaned, page: 1 });
  },

  switchToStandaloneMode() {
    const currentRef = get().matterContextRef;
    const currentTags = get().matchTags;
    if (!currentRef) {
      return;
    }
    set({
      matterContextRef: null,
      matchTags: [],
      stashedMatterContext: {
        matterRef: currentRef,
        matchTags: currentTags,
      },
      page: 1,
    });
  },

  restoreStashedMatterContext() {
    const stashed = get().stashedMatterContext;
    if (!stashed) {
      return;
    }
    set({
      matterContextRef: stashed.matterRef,
      matchTags: stashed.matchTags,
      stashedMatterContext: null,
      page: 1,
    });
  },

  setQuery(nextQuery) {
    set({ query: nextQuery.slice(0, 80), page: 1 });
  },

  setActiveFacetTab(tab) {
    set((state) => ({
      activeFacetTab: state.activeFacetTab === tab ? null : tab,
    }));
  },

  togglePlatform(platform) {
    set((state) => {
      const exists = state.selectedPlatforms.includes(platform);
      return {
        selectedPlatforms: exists
          ? state.selectedPlatforms.filter((p) => p !== platform)
          : [...state.selectedPlatforms, platform],
        page: 1,
      };
    });
  },

  toggleSupplyState(supply) {
    set((state) => {
      const exists = state.selectedSupplyStates.includes(supply);
      return {
        selectedSupplyStates: exists
          ? state.selectedSupplyStates.filter((s) => s !== supply)
          : [...state.selectedSupplyStates, supply],
        page: 1,
      };
    });
  },

  toggleActionTier(tier) {
    set((state) => {
      const exists = state.selectedActionTiers.includes(tier);
      return {
        selectedActionTiers: exists
          ? state.selectedActionTiers.filter((t) => t !== tier)
          : [...state.selectedActionTiers, tier],
        page: 1,
      };
    });
  },

  selectProblemFamily(id) {
    set((state) => ({
      selectedProblemFamilyId: state.selectedProblemFamilyId === id ? null : id,
      page: 1,
    }));
  },

  selectBizDomain(domainId, taskKeyword = null) {
    set({
      selectedBizDomainId: domainId,
      selectedTaskKeyword: taskKeyword,
      page: 1,
    });
  },

  toggleAssetKind(kind) {
    set((state) => {
      const exists = state.selectedAssetKinds.includes(kind);
      return {
        selectedAssetKinds: exists
          ? state.selectedAssetKinds.filter((k) => k !== kind)
          : [...state.selectedAssetKinds, kind],
        page: 1,
      };
    });
  },

  selectPlanTier(tier) {
    set({ selectedPlanTier: tier, page: 1 });
  },

  selectSkillLayer(layer) {
    set({ selectedSkillLayer: layer, page: 1 });
  },

  selectSeatRole(roleSlug) {
    const clean = sanitizePublicSeatRoleParam(roleSlug);
    set((state) => ({
      selectedSeatRole: clean && state.selectedSeatRole === clean ? null : clean,
      page: 1,
    }));
  },

  selectCategory(category) {
    const clean = category && ALLOWED_CATEGORIES.has(category) ? category : null;
    set((state) => ({
      selectedCategory: clean && state.selectedCategory === clean ? null : clean,
      page: 1,
    }));
  },

  setActiveArmingAxis(axis) {
    set({ activeArmingAxis: axis });
  },

  setPage(nextPage) {
    set({ page: Math.max(1, Math.trunc(nextPage)) });
  },

  resetFilters() {
    set({
      query: '',
      selectedPlatforms: [],
      selectedSupplyStates: [],
      selectedActionTiers: [],
      selectedProblemFamilyId: null,
      selectedBizDomainId: null,
      selectedTaskKeyword: null,
      selectedAssetKinds: [],
      selectedPlanTier: 'all',
      selectedSkillLayer: 'all',
      selectedSeatRole: null,
      selectedCategory: null,
      matchTags: [],
      page: 1,
    });
  },
}));

registerAccountScopedReset(() => {
  useSourcingFunnelStore.setState({
    matterContextRef: null,
    stashedMatterContext: null,
    matchTags: [],
    page: 1,
  });
});
