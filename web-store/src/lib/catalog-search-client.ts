import { registerAccountScopedReset, useSessionAccountStore } from '../stores/useSessionAccountStore.ts';
import { filterCatalogAssets, type CatalogDataSourceState, type CatalogFallbackNotice } from './catalog-data.ts';
import { buildLiveCatalogItem } from './catalog-live-factory.ts';
import { mergeLiveCatalogItem } from './catalog-live-merge.ts';
import type { ActionTierLevel, CatalogAssetDto, DeclaredSupplyState, MarketplacePlatformKey } from './catalog-types.ts';
import { WAVE1_CATALOG_ITEMS } from './catalog-wave1.ts';
import { WAVE2_CATALOG_ITEMS } from './catalog-wave2.ts';
import type { Locale } from './i18n.ts';
import type { PlanTierFilterKey } from './skill-starter-packs.ts';
import type { AssetKind } from './static-slugs.ts';

export type SkillLayerFilterKey = 'all' | 'atomic' | 'role' | 'channel_market' | 'composite' | 'category';

const FRONTEND_TO_BACKEND_BIZ_DOMAIN: Readonly<Record<number, string>> = {
  1: '9', 2: '2', 3: '5', 4: '4,8', 5: '5', 6: '5', 7: '6', 8: '3', 9: '1,9', 10: '7,10',
};
const MAX_CACHE_ENTRIES = 32;
const CACHE_TTL_MS = 60_000;
const STATIC_BASELINE_ITEMS: readonly CatalogAssetDto[] = [...WAVE1_CATALOG_ITEMS, ...WAVE2_CATALOG_ITEMS];
const STATIC_ITEM_INDEX: ReadonlyMap<string, CatalogAssetDto> = (() => {
  const index = new Map<string, CatalogAssetDto>();
  for (const item of STATIC_BASELINE_ITEMS) {
    index.set(item.slug, item);
    index.set(item.canonical_slug, item);
    for (const alias of item.aliases) index.set(alias, item);
  }
  return index;
})();

export interface CatalogSearchQuery {
  readonly locale: Locale;
  readonly page?: number;
  readonly pageSize?: number;
  readonly offlinePageSize?: number;
  readonly query?: string;
  readonly matchTags?: readonly string[];
  readonly selectedPlatforms?: readonly MarketplacePlatformKey[];
  readonly selectedSupplyStates?: readonly DeclaredSupplyState[];
  readonly selectedActionTiers?: readonly ActionTierLevel[];
  readonly selectedProblemFamilyId?: string | null;
  readonly selectedBizDomainId?: number | null;
  readonly selectedTaskKeyword?: string | null;
  readonly selectedAssetKinds?: readonly AssetKind[];
  readonly selectedPlanTier?: PlanTierFilterKey | null;
  readonly selectedSkillLayer?: SkillLayerFilterKey | null;
  readonly selectedSeatRole?: string | null;
  readonly selectedCategory?: string | null;
}

export interface CatalogSearchFacets {
  readonly by_kind: Readonly<Record<string, number>>; readonly by_supply_state: Readonly<Record<string, number>>;
  readonly by_biz_domain: Readonly<Record<string, number>>; readonly by_plan_tier: Readonly<Record<string, number>>;
  readonly by_channel: Readonly<Record<string, number>>; readonly by_market: Readonly<Record<string, number>>;
  readonly by_skill_layer: Readonly<Record<string, number>>; readonly by_seat_role: Readonly<Record<string, number>>;
}

export interface CatalogSearchPageResult {
  readonly source: CatalogDataSourceState; readonly fallbackNotice: CatalogFallbackNotice | null;
  readonly items: readonly CatalogAssetDto[]; readonly page: number; readonly pageSize: number;
  readonly totalItems: number; readonly totalPages: number; readonly summaryTotal: number;
  readonly summaryByKind: Readonly<Record<string, number>>; readonly facets: CatalogSearchFacets;
  readonly fromCache: boolean;
}

export interface CatalogSearchOptions {
  readonly signal?: AbortSignal; readonly fetchImpl?: typeof fetch;
  readonly timeoutMs?: number; readonly nowMs?: () => number;
}

const pageCache = new Map<string, { readonly cachedAt: number; readonly result: CatalogSearchPageResult }>();
export function clearCatalogSearchCache(): void { pageCache.clear(); }
registerAccountScopedReset(clearCatalogSearchCache);

export function mapFrontendBizDomainToBackendParam(bizDomainId: number | null | undefined): string | null {
  return typeof bizDomainId === 'number' && Number.isInteger(bizDomainId) ? (FRONTEND_TO_BACKEND_BIZ_DOMAIN[bizDomainId] ?? null) : null;
}

function asCountMap(raw: unknown): Record<string, number> {
  if (!raw || typeof raw !== 'object' || Array.isArray(raw)) return {};
  const out: Record<string, number> = {};
  for (const [k, v] of Object.entries(raw as Record<string, unknown>)) {
    if (typeof v === 'number' && Number.isFinite(v)) out[k] = v;
  }
  return out;
}

function buildSearchParams(q: CatalogSearchQuery): { params: URLSearchParams; hasFilters: boolean; page: number; pageSize: number } {
  const page = Math.max(1, Math.trunc(q.page ?? 1));
  const pageSize = Math.min(300, Math.max(1, Math.trunc(q.pageSize ?? 24)));
  const params = new URLSearchParams({ lang: q.locale, perspective: 'seller', view: 'compact', include_facets: '1', page: String(page), page_size: String(pageSize) });
  let hasFilters = false;
  const setParam = (key: string, val: string | null | undefined): void => {
    if (val) { params.set(key, val); hasFilters = true; }
  };
  const qTokens = Array.from(new Set([q.query?.trim() ?? '', q.selectedTaskKeyword?.trim() ?? '', ...(q.matchTags ?? []).map((t) => t.trim())].filter(Boolean)));
  setParam('q', qTokens.join(' ').slice(0, 80).trim());
  setParam('biz_domain', mapFrontendBizDomainToBackendParam(q.selectedBizDomainId));
  if (q.selectedAssetKinds?.length === 1) setParam('asset_type', q.selectedAssetKinds[0]);
  else if ((q.selectedAssetKinds?.length ?? 0) > 1) hasFilters = true;
  if (q.selectedSupplyStates?.length === 1) setParam('supply_state', q.selectedSupplyStates[0]);
  else if ((q.selectedSupplyStates?.length ?? 0) > 1) hasFilters = true;
  if (q.selectedPlatforms?.length === 1) setParam('platform', q.selectedPlatforms[0] === 'meta_cross' ? 'meta_ads' : q.selectedPlatforms[0]);
  else if ((q.selectedPlatforms?.length ?? 0) > 1) hasFilters = true;
  if (q.selectedActionTiers?.length === 1) setParam('interface_l4', q.selectedActionTiers[0]!.toLowerCase());
  else if ((q.selectedActionTiers?.length ?? 0) > 1) hasFilters = true;
  setParam('problem_family', q.selectedProblemFamilyId);
  if (q.selectedPlanTier && q.selectedPlanTier !== 'all') setParam('plan_tier', q.selectedPlanTier);
  if (q.selectedSkillLayer && q.selectedSkillLayer !== 'all') setParam('skill_layer', q.selectedSkillLayer);
  setParam('seat_role', q.selectedSeatRole);
  setParam('category', q.selectedCategory);
  return { params, hasFilters, page, pageSize };
}

function hydrateCompactItem(rawLive: unknown, locale: Locale): CatalogAssetDto | null {
  if (!rawLive || typeof rawLive !== 'object' || Array.isArray(rawLive)) return null;
  const rec = rawLive as Record<string, unknown>;
  let base = STATIC_ITEM_INDEX.get(typeof rec.slug === 'string' ? rec.slug : '') ??
    STATIC_ITEM_INDEX.get(typeof rec.canonical_slug === 'string' ? rec.canonical_slug : '');
  if (!base && Array.isArray(rec.aliases)) {
    for (const a of rec.aliases) {
      if (typeof a === 'string' && STATIC_ITEM_INDEX.has(a)) { base = STATIC_ITEM_INDEX.get(a); break; }
    }
  }
  return base ? mergeLiveCatalogItem(base, rawLive, locale) : buildLiveCatalogItem(rawLive, locale);
}

function buildFallbackPage(q: CatalogSearchQuery, source: CatalogDataSourceState, notice: CatalogFallbackNotice): CatalogSearchPageResult {
  const baseline = source === 'unknown_pending_verify'
    ? STATIC_BASELINE_ITEMS.map((i) => (i.wave === 1 ? { ...i, runtime_gate_state: 'unknown' as const } : i))
    : STATIC_BASELINE_ITEMS;
  const filtered = filterCatalogAssets(baseline, {
    query: q.query ?? '', matchTags: q.matchTags ?? [], selectedPlatforms: q.selectedPlatforms ?? [],
    selectedSupplyStates: q.selectedSupplyStates ?? [], selectedActionTiers: q.selectedActionTiers ?? [],
    selectedProblemFamilyId: q.selectedProblemFamilyId ?? null, selectedBizDomainId: q.selectedBizDomainId ?? null,
    selectedTaskKeyword: q.selectedTaskKeyword ?? null, selectedAssetKinds: q.selectedAssetKinds ?? [],
    selectedPlanTier: q.selectedPlanTier ?? 'all',
  });
  const effSize = Math.max(1, Math.trunc(q.offlinePageSize ?? q.pageSize ?? 24));
  const totalPages = Math.max(1, Math.ceil(filtered.length / effSize));
  const safePage = Math.min(Math.max(1, Math.trunc(q.page ?? 1)), totalPages);
  const byKind: Record<string, number> = {};
  const bySupply: Record<string, number> = {};
  for (const item of baseline) {
    byKind[item.asset_kind] = (byKind[item.asset_kind] ?? 0) + 1;
    bySupply[item.declared_supply_state] = (bySupply[item.declared_supply_state] ?? 0) + 1;
  }
  return {
    source, fallbackNotice: notice, items: filtered.slice((safePage - 1) * effSize, safePage * effSize),
    page: safePage, pageSize: effSize, totalItems: filtered.length, totalPages, summaryTotal: baseline.length,
    summaryByKind: byKind, fromCache: false,
    facets: { by_kind: byKind, by_supply_state: bySupply, by_biz_domain: {}, by_plan_tier: {}, by_channel: {}, by_market: {}, by_skill_layer: {}, by_seat_role: {} },
  };
}

export async function searchCatalogPage(query: CatalogSearchQuery, options: CatalogSearchOptions = {}): Promise<CatalogSearchPageResult> {
  const now = (options.nowMs ?? Date.now)();
  const { params, hasFilters, page, pageSize } = buildSearchParams(query);
  const accountId = useSessionAccountStore.getState().activeAccountId;
  const cacheKey = `${accountId ?? 'anon'}|${query.locale}|${params.toString()}`;
  const cached = pageCache.get(cacheKey);
  if (cached && now - cached.cachedAt < CACHE_TTL_MS) {
    pageCache.delete(cacheKey);
    pageCache.set(cacheKey, cached);
    return { ...cached.result, fromCache: true };
  }
  if (cached) pageCache.delete(cacheKey);
  const headers: Record<string, string> = { Accept: 'application/json', ...(accountId ? { 'X-Billing-Account': accountId } : {}) };
  const timeoutSignal = AbortSignal.timeout(options.timeoutMs ?? 5_000);
  const signal = options.signal && typeof AbortSignal.any === 'function' ? AbortSignal.any([options.signal, timeoutSignal]) : (options.signal ?? timeoutSignal);
  try {
    const res = await (options.fetchImpl ?? fetch)(`/api/store/v1/catalog?${params.toString()}`, { method: 'GET', credentials: 'same-origin', cache: 'no-store', headers, signal });
    if (!res.ok) {
      if (res.status === 409) useSessionAccountStore.getState().markAccountChangedAndReset();
      const isServer = res.status >= 500 && res.status <= 504;
      return buildFallbackPage(query, isServer ? 'unknown_pending_verify' : 'synthetic_snapshot', isServer ? 'server_unavailable' : 'network_unavailable');
    }
    const body = (await res.json()) as Record<string, unknown>;
    const rawItems = Array.isArray(body?.items) ? body.items : [];
    const pag = (body?.pagination && typeof body.pagination === 'object' ? body.pagination : {}) as Record<string, unknown>;
    const sum = (body?.summary_counts && typeof body.summary_counts === 'object' ? body.summary_counts : {}) as Record<string, unknown>;
    const rawFacets = (body?.facets && typeof body.facets === 'object' ? body.facets : {}) as Record<string, unknown>;
    const totalItems = typeof pag.total_items === 'number' ? pag.total_items : rawItems.length;
    if (page === 1 && !hasFilters && rawItems.length === 0 && totalItems === 0) return buildFallbackPage(query, 'synthetic_snapshot', 'empty_response');
    const items = rawItems.map((raw) => hydrateCompactItem(raw, query.locale)).filter((x): x is CatalogAssetDto => x !== null);
    const result: CatalogSearchPageResult = {
      source: 'live_api', fallbackNotice: null, items, fromCache: false,
      page: typeof pag.page === 'number' ? pag.page : page, pageSize: typeof pag.page_size === 'number' ? pag.page_size : pageSize,
      totalItems, totalPages: typeof pag.total_pages === 'number' ? pag.total_pages : (totalItems > 0 ? Math.ceil(totalItems / pageSize) : 0),
      summaryTotal: typeof sum.total === 'number' ? sum.total : totalItems, summaryByKind: asCountMap(sum.by_kind ?? rawFacets.by_kind),
      facets: {
        by_kind: asCountMap(rawFacets.by_kind ?? sum.by_kind), by_supply_state: asCountMap(rawFacets.by_supply_state ?? sum.by_supply_state),
        by_biz_domain: asCountMap(rawFacets.by_biz_domain), by_plan_tier: asCountMap(rawFacets.by_plan_tier),
        by_channel: asCountMap(rawFacets.by_channel), by_market: asCountMap(rawFacets.by_market),
        by_skill_layer: asCountMap(rawFacets.by_skill_layer), by_seat_role: asCountMap(rawFacets.by_seat_role),
      },
    };
    while (pageCache.size >= MAX_CACHE_ENTRIES) {
      const oldest = pageCache.keys().next().value;
      if (oldest === undefined) break;
      pageCache.delete(oldest);
    }
    pageCache.set(cacheKey, { cachedAt: now, result });
    return result;
  } catch (err) {
    if (options.signal?.aborted) throw err;
    return buildFallbackPage(query, 'synthetic_snapshot', 'network_unavailable');
  }
}
