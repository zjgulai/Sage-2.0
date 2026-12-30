import { create } from 'zustand';
import type {
  ActionTierLevel,
  DeclaredSupplyState,
  MarketplacePlatformKey,
} from '../lib/catalog-data.ts';
import type { PlanTierFilterKey } from '../lib/skill-starter-packs.ts';
import type { AssetKind } from '../lib/static-slugs.ts';
import { parseStrictBizDomainId } from '../lib/taxonomy-data.ts';
import { registerAccountScopedReset } from './useSessionAccountStore.ts';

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
  'matter_ref',
  'matter',
  'match_tags',
  'q',
  'platform',
  'supply',
  'l4',
  'asset_kind',
  'biz_domain',
  'problem_family',
  'plan_tier',
]);

const ALLOWED_PLAN_TIERS = new Set<string>([
  'all',
  'free',
  'pro',
  'pro_plus',
  'ultra',
]);

const ALLOWED_PLATFORMS = new Set<string>([
  'amazon',
  'shopify',
  'tiktok_shop',
  'meta_cross',
]);

const ALLOWED_SUPPLY = new Set<string>([
  'runnable',
  'preparing',
  'explicit_gap',
]);

const ALLOWED_TIERS = new Set<string>(['L0', 'L1', 'L2', 'L3', 'L4']);

const ALLOWED_KINDS = new Set<string>([
  'workflow',
  'workbench',
  'skill',
  'knowledge_base',
  'extension_package',
  'tool_service',
]);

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

  const rawPlatform = params.get('platform');
  const platform =
    rawPlatform && ALLOWED_PLATFORMS.has(rawPlatform)
      ? (rawPlatform as MarketplacePlatformKey)
      : null;
  if (rawPlatform !== null && !platform) {
    didSanitize = true;
  } else if (platform) {
    cleanParams.set('platform', platform);
  }

  const rawSupply = params.get('supply');
  const supply =
    rawSupply && ALLOWED_SUPPLY.has(rawSupply)
      ? (rawSupply as DeclaredSupplyState)
      : null;
  if (rawSupply !== null && !supply) {
    didSanitize = true;
  } else if (supply) {
    cleanParams.set('supply', supply);
  }

  const rawTier = params.get('l4');
  const actionTier =
    rawTier && ALLOWED_TIERS.has(rawTier)
      ? (rawTier as ActionTierLevel)
      : null;
  if (rawTier !== null && !actionTier) {
    didSanitize = true;
  } else if (actionTier) {
    cleanParams.set('l4', actionTier);
  }

  const rawKind = params.get('asset_kind');
  const assetKind =
    rawKind && ALLOWED_KINDS.has(rawKind) ? (rawKind as AssetKind) : null;
  if (rawKind !== null && !assetKind) {
    didSanitize = true;
  } else if (assetKind) {
    cleanParams.set('asset_kind', assetKind);
  }

  const rawBizDomain = params.get('biz_domain');
  const bizDomainId = parseStrictBizDomainId(rawBizDomain);
  if (rawBizDomain !== null && bizDomainId === null) {
    didSanitize = true;
  } else if (bizDomainId !== null) {
    cleanParams.set('biz_domain', String(bizDomainId));
  }

  const rawPf = params.get('problem_family');
  const problemFamilyId =
    rawPf && /^pf-[a-z0-9-]+$/.test(rawPf) ? rawPf : null;
  if (rawPf !== null && !problemFamilyId) {
    didSanitize = true;
  } else if (problemFamilyId) {
    cleanParams.set('problem_family', problemFamilyId);
  }

  const rawPlanTier = params.get('plan_tier');
  const normalizedPlanTier = rawPlanTier?.trim().toLowerCase() ?? '';
  const planTier: PlanTierFilterKey =
    normalizedPlanTier && ALLOWED_PLAN_TIERS.has(normalizedPlanTier)
      ? (normalizedPlanTier as PlanTierFilterKey)
      : 'all';
  if (rawPlanTier !== null && !ALLOWED_PLAN_TIERS.has(normalizedPlanTier)) {
    didSanitize = true;
  } else if (planTier !== 'all') {
    cleanParams.set('plan_tier', planTier);
  }

  const serialized = cleanParams.toString();
  return {
    matterRef,
    matchTags: validTags,
    query,
    platform,
    supply,
    actionTier,
    assetKind,
    bizDomainId,
    problemFamilyId,
    planTier,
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
