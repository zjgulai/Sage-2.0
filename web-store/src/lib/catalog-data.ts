import { storeFetchJson, StoreApiError } from './api-client.ts';
import {
  evaluateDualGateStatus,
  type ActionTierLevel,
  type BenchmarkVerdictFilter,
  type CatalogAssetDto,
  type DeclaredSupplyState,
  type DeliverableBenchmarkItem,
  type DependencyNodeDto,
  type DualGateEvaluation,
  type MarketplacePlatformKey,
  type RuntimeGateState,
  type SevenDimGateDto,
  type SolutionBundlePreviewDto,
  type SpecialistDomainPreviewDto,
  type Wave2ReserveSpecDto,
  type WorkspaceReuseItemDto,
} from './catalog-types.ts';
import { WAVE1_CATALOG_ITEMS } from './catalog-wave1.ts';
import {
  matchWave2ReserveSpec,
  SOLUTION_BUNDLE_PREVIEWS,
  SPECIALIST_ARCHITECTURE_PREVIEW,
  WAVE2_CATALOG_ITEMS,
  WAVE2_RESERVE_SPECS,
} from './catalog-wave2.ts';
import type { Locale } from './i18n.ts';
import type { AssetKind } from './static-slugs.ts';
import { PROBLEM_FAMILIES } from './taxonomy-data.ts';
import { mergeLiveCatalogItem } from './catalog-live-merge.ts';
import { buildLiveCatalogItem } from './catalog-live-factory.ts';
import {
  matchesPlanTierFilter,
  type PlanTierFilterKey,
} from './skill-starter-packs.ts';

export {
  evaluateDualGateStatus,
  matchWave2ReserveSpec,
  SOLUTION_BUNDLE_PREVIEWS,
  SPECIALIST_ARCHITECTURE_PREVIEW,
  WAVE1_CATALOG_ITEMS,
  WAVE2_CATALOG_ITEMS,
  WAVE2_RESERVE_SPECS,
  type ActionTierLevel,
  type BenchmarkVerdictFilter,
  type CatalogAssetDto,
  type DeclaredSupplyState,
  type DeliverableBenchmarkItem,
  type DependencyNodeDto,
  type DualGateEvaluation,
  type MarketplacePlatformKey,
  type PlanTierFilterKey,
  type RuntimeGateState,
  type SevenDimGateDto,
  type SolutionBundlePreviewDto,
  type SpecialistDomainPreviewDto,
  type Wave2ReserveSpecDto,
  type WorkspaceReuseItemDto,
};

export const SYNTHETIC_CATALOG_ITEMS: readonly CatalogAssetDto[] = [
  ...WAVE1_CATALOG_ITEMS,
  ...WAVE2_CATALOG_ITEMS,
];

const CANONICAL_AND_ALIAS_INDEX: Readonly<Record<string, CatalogAssetDto>> =
  Object.freeze(
    SYNTHETIC_CATALOG_ITEMS.reduce<Record<string, CatalogAssetDto>>(
      (acc, item) => {
        acc[item.slug] = item;
        for (const alias of item.aliases) {
          acc[alias] = item;
        }
        return acc;
      },
      {},
    ),
  );

export function resolveFullCatalogAsset(
  rawSlug: string | null | undefined,
  preferredAssetKind?: AssetKind | null,
): CatalogAssetDto {
  const normalized = (rawSlug ?? '').trim().toLowerCase();
  if (normalized && CANONICAL_AND_ALIAS_INDEX[normalized]) {
    return CANONICAL_AND_ALIAS_INDEX[normalized];
  }
  if (preferredAssetKind) {
    const byKind = SYNTHETIC_CATALOG_ITEMS.find(
      (item) => item.asset_kind === preferredAssetKind,
    );
    if (byKind) {
      return byKind;
    }
  }
  return SYNTHETIC_CATALOG_ITEMS[0]!;
}

export function filterCatalogAssets(
  items: readonly CatalogAssetDto[],
  filters: {
    readonly query: string;
    readonly matchTags: readonly string[];
    readonly selectedPlatforms: readonly MarketplacePlatformKey[];
    readonly selectedSupplyStates: readonly DeclaredSupplyState[];
    readonly selectedActionTiers: readonly ActionTierLevel[];
    readonly selectedProblemFamilyId: string | null;
    readonly selectedBizDomainId: number | null;
    readonly selectedTaskKeyword: string | null;
    readonly selectedAssetKinds: readonly string[];
    readonly selectedPlanTier?: PlanTierFilterKey | null;
  },
): CatalogAssetDto[] {
  const normalizedQuery = filters.query.trim().toLowerCase();
  const activeProblemFamily = filters.selectedProblemFamilyId
    ? PROBLEM_FAMILIES.find((pf) => pf.id === filters.selectedProblemFamilyId)
    : null;

  return items.filter((item) => {
    if (
      filters.selectedPlanTier &&
      filters.selectedPlanTier !== 'all' &&
      !matchesPlanTierFilter(item, filters.selectedPlanTier)
    ) {
      return false;
    }
    if (
      filters.selectedAssetKinds.length > 0 &&
      !filters.selectedAssetKinds.includes(item.asset_kind)
    ) {
      return false;
    }
    if (
      filters.selectedSupplyStates.length > 0 &&
      !filters.selectedSupplyStates.includes(item.declared_supply_state)
    ) {
      return false;
    }
    if (
      filters.selectedPlatforms.length > 0 &&
      !filters.selectedPlatforms.some((p) => item.platforms.includes(p))
    ) {
      return false;
    }
    if (
      filters.selectedActionTiers.length > 0 &&
      !filters.selectedActionTiers.includes(item.action_tier)
    ) {
      return false;
    }
    if (
      activeProblemFamily &&
      !item.problem_family_ids.includes(activeProblemFamily.id) &&
      !activeProblemFamily.relatedSlugs.includes(item.slug)
    ) {
      return false;
    }
    if (
      filters.selectedBizDomainId !== null &&
      item.biz_domain_id !== filters.selectedBizDomainId
    ) {
      return false;
    }

    const haystack = [
      item.slug,
      ...item.aliases,
      item.name_zh,
      item.name_en,
      item.summary_zh,
      item.summary_en,
      item.capability_graph.l1_domain_zh,
      item.capability_graph.l1_domain_en,
      item.capability_graph.l2_value_stream_zh,
      item.capability_graph.l2_value_stream_en,
      item.capability_graph.l3_capability_group_zh,
      item.capability_graph.l4_atomic_unit_zh,
      ...item.supported_channels,
    ]
      .join(' ')
      .toLowerCase();

    if (normalizedQuery && !haystack.includes(normalizedQuery)) {
      return false;
    }
    if (
      filters.selectedTaskKeyword &&
      !haystack.includes(filters.selectedTaskKeyword.toLowerCase())
    ) {
      return false;
    }
    if (filters.matchTags.length > 0) {
      const matchesAnyTag = filters.matchTags.some((tag) =>
        haystack.includes(tag.toLowerCase()),
      );
      if (!matchesAnyTag) {
        return false;
      }
    }
    return true;
  });
}

export type CatalogDataSourceState =
  | 'live_api'
  | 'synthetic_snapshot'
  | 'unknown_pending_verify';

export type CatalogFallbackNotice =
  | 'network_unavailable'
  | 'server_unavailable'
  | 'empty_response';

export interface HydratedCatalogResult {
  readonly source: CatalogDataSourceState;
  readonly items: readonly CatalogAssetDto[];
  /** Non-null whenever the live catalog request failed or returned no items. */
  readonly fallbackNotice?: CatalogFallbackNotice | null;
}

interface CatalogPageResponse {
  readonly items?: readonly unknown[];
  readonly pagination?: {
    readonly total_pages?: number;
  };
}

function matchesStaticItem(rawLive: unknown, baseItem: CatalogAssetDto): boolean {
  if (rawLive === null || typeof rawLive !== 'object') return false;
  const li = rawLive as {
    readonly slug?: unknown;
    readonly canonical_slug?: unknown;
    readonly aliases?: unknown;
  };
  if (li.slug === baseItem.slug || li.canonical_slug === baseItem.slug) {
    return true;
  }
  if (Array.isArray(li.aliases) && li.aliases.some((alias) => alias === baseItem.slug)) {
    return true;
  }
  return typeof li.slug === 'string' && baseItem.aliases.includes(li.slug);
}

export async function fetchCatalogWithFallback(
  locale: Locale,
  fetchImpl: typeof fetch = fetch,
): Promise<HydratedCatalogResult> {
  try {
    const resp = await storeFetchJson<CatalogPageResponse>(
      `/api/store/v1/catalog?lang=${locale}&perspective=seller&page_size=200`,
      {
        method: 'GET',
        timeoutMs: 4_500,
        fetchImpl,
      },
    );
    if (!Array.isArray(resp?.items) || resp.items.length === 0) {
      return {
        source: 'synthetic_snapshot',
        items: SYNTHETIC_CATALOG_ITEMS,
        fallbackNotice: 'empty_response',
      };
    }
    const allLiveItems: unknown[] = [...resp.items];
    const rawTotalPages = resp.pagination?.total_pages;
    const totalPages =
      typeof rawTotalPages === 'number' && Number.isFinite(rawTotalPages)
        ? Math.min(Math.max(1, Math.trunc(rawTotalPages)), 10)
        : 1;
    for (let nextPage = 2; nextPage <= totalPages; nextPage += 1) {
      const pageResp = await storeFetchJson<CatalogPageResponse>(
        `/api/store/v1/catalog?lang=${locale}&perspective=seller&page_size=200&page=${nextPage}`,
        {
          method: 'GET',
          timeoutMs: 4_500,
          fetchImpl,
        },
      );
      if (Array.isArray(pageResp?.items) && pageResp.items.length > 0) {
        allLiveItems.push(...pageResp.items);
      }
    }
    const matchedLive = new Set<unknown>();
    const merged: CatalogAssetDto[] = SYNTHETIC_CATALOG_ITEMS.map((baseItem) => {
      const liveMatch = allLiveItems.find((rawLive) => matchesStaticItem(rawLive, baseItem));
      if (!liveMatch) {
        return baseItem;
      }
      matchedLive.add(liveMatch);
      return mergeLiveCatalogItem(baseItem, liveMatch, locale);
    });
    const seenSlugs = new Set<string>(merged.map((item) => item.slug));
    for (const rawLive of allLiveItems) {
      if (matchedLive.has(rawLive)) continue;
      const built = buildLiveCatalogItem(rawLive, locale);
      if (!built || seenSlugs.has(built.slug)) continue;
      seenSlugs.add(built.slug);
      merged.push(built);
    }
    return { source: 'live_api', items: merged, fallbackNotice: null };
  } catch (err) {
    if (
      err instanceof StoreApiError &&
      (err.status === 500 || err.status === 502 || err.status === 503 || err.status === 504)
    ) {
      return {
        source: 'unknown_pending_verify',
        items: SYNTHETIC_CATALOG_ITEMS.map((item) =>
          item.wave === 1
            ? { ...item, runtime_gate_state: 'unknown' as const }
            : item,
        ),
        fallbackNotice: 'server_unavailable',
      };
    }
    return {
      source: 'synthetic_snapshot',
      items: SYNTHETIC_CATALOG_ITEMS,
      fallbackNotice: 'network_unavailable',
    };
  }
}

export {
  clearCatalogSearchCache,
  mapFrontendBizDomainToBackendParam,
  searchCatalogPage,
  type CatalogSearchFacets,
  type CatalogSearchOptions,
  type CatalogSearchPageResult,
  type CatalogSearchQuery,
} from './catalog-search-client.ts';
