'use client';

import React, { useEffect, useMemo, useState } from 'react';
import {
  fetchCatalogWithFallback,
  filterCatalogAssets,
  SYNTHETIC_CATALOG_ITEMS,
  type ActionTierLevel,
  type CatalogAssetDto,
  type CatalogDataSourceState,
  type DeclaredSupplyState,
  type MarketplacePlatformKey,
} from '@/lib/catalog-data';
import { pickLocale, type Locale } from '@/lib/i18n';
import { DISCOVER_MESSAGES } from '@/locales/discover.messages';
import { CapabilityCard } from '@/components/catalog/CapabilityCard';
import { StickyCompareDock } from '@/components/catalog/StickyCompareDock';
import { SourcingContextBanner } from '@/components/funnel/SourcingContextBanner';
import { TabbedFacetNavigator } from '@/components/funnel/TabbedFacetNavigator';
import { ZeroResultGapCard } from '@/components/funnel/ZeroResultGapCard';
import { Numeric } from '@/components/ui/Numeric';
import { StatusBadge } from '@/components/ui/Primitives';
import { useCompareDockStore } from '@/stores/useCompareDockStore';
import { useShellUiStore } from '@/stores/useShellUiStore';
import { useSourcingFunnelStore } from '@/stores/useSourcingFunnelStore';

const PLATFORM_KEYS: readonly MarketplacePlatformKey[] = [
  'amazon',
  'shopify',
  'tiktok_shop',
  'meta_cross',
];

const SUPPLY_KEYS: readonly DeclaredSupplyState[] = [
  'runnable',
  'preparing',
  'explicit_gap',
];

const TIER_KEYS: readonly Exclude<ActionTierLevel, 'L0'>[] = [
  'L1',
  'L2',
  'L3',
  'L4',
];

export { filterCatalogAssets };

export function DiscoverCatalogView({
  locale,
}: {
  readonly locale: Locale;
}): React.JSX.Element {
  const dict = pickLocale(DISCOVER_MESSAGES, locale);
  const openCmdK = useShellUiStore((s) => s.openCmdK);
  const compareCount = useCompareDockStore((s) => s.items.length);

  const query = useSourcingFunnelStore((s) => s.query);
  const matchTags = useSourcingFunnelStore((s) => s.matchTags);
  const selectedPlatforms = useSourcingFunnelStore((s) => s.selectedPlatforms);
  const selectedSupplyStates = useSourcingFunnelStore(
    (s) => s.selectedSupplyStates,
  );
  const selectedActionTiers = useSourcingFunnelStore((s) => s.selectedActionTiers);
  const selectedProblemFamilyId = useSourcingFunnelStore(
    (s) => s.selectedProblemFamilyId,
  );
  const selectedBizDomainId = useSourcingFunnelStore((s) => s.selectedBizDomainId);
  const selectedTaskKeyword = useSourcingFunnelStore((s) => s.selectedTaskKeyword);
  const selectedAssetKinds = useSourcingFunnelStore((s) => s.selectedAssetKinds);
  const page = useSourcingFunnelStore((s) => s.page);

  const hydrateFromUrlSearch = useSourcingFunnelStore(
    (s) => s.hydrateFromUrlSearch,
  );
  const setQuery = useSourcingFunnelStore((s) => s.setQuery);
  const togglePlatform = useSourcingFunnelStore((s) => s.togglePlatform);
  const toggleSupplyState = useSourcingFunnelStore((s) => s.toggleSupplyState);
  const toggleActionTier = useSourcingFunnelStore((s) => s.toggleActionTier);
  const setPage = useSourcingFunnelStore((s) => s.setPage);
  const resetFilters = useSourcingFunnelStore((s) => s.resetFilters);

  const [catalogItems, setCatalogItems] =
    useState<readonly CatalogAssetDto[]>(SYNTHETIC_CATALOG_ITEMS);
  const [sourceState, setSourceState] =
    useState<CatalogDataSourceState>('synthetic_snapshot');
  const [isMobileViewport, setIsMobileViewport] = useState(false);

  // Whitelist URL parsing + replaceState cleanup on initial client mount
  useEffect(() => {
    const parsed = hydrateFromUrlSearch(window.location.search);
    if (parsed.didSanitize) {
      const cleanUrl = `${window.location.pathname}${parsed.cleanedSearch}${window.location.hash}`;
      window.history.replaceState(null, '', cleanUrl);
    }
  }, [hydrateFromUrlSearch]);

  // Responsive page size: Desktop = 3 items/page, Mobile (<768px) = 2 items/page
  useEffect(() => {
    const mq = window.matchMedia('(max-width: 767px)');
    const apply = (): void => setIsMobileViewport(mq.matches);
    apply();
    mq.addEventListener('change', apply);
    return () => mq.removeEventListener('change', apply);
  }, []);

  // Fetch live /api/store/v1/catalog with deterministic synthetic baseline fallback
  useEffect(() => {
    let active = true;
    void fetchCatalogWithFallback(locale).then((res) => {
      if (!active) {
        return;
      }
      setSourceState(res.source);
      setCatalogItems(res.items);
    });
    return () => {
      active = false;
    };
  }, [locale]);

  const toggleUnknownSimulation = (): void => {
    if (sourceState === 'unknown_pending_verify') {
      setSourceState('synthetic_snapshot');
      setCatalogItems(SYNTHETIC_CATALOG_ITEMS);
    } else {
      setSourceState('unknown_pending_verify');
      setCatalogItems(
        SYNTHETIC_CATALOG_ITEMS.map((it) =>
          it.wave === 1 ? { ...it, runtime_gate_state: 'unknown' as const } : it,
        ),
      );
    }
  };

  const filteredItems = useMemo(
    () =>
      filterCatalogAssets(catalogItems, {
        query,
        matchTags,
        selectedPlatforms,
        selectedSupplyStates,
        selectedActionTiers,
        selectedProblemFamilyId,
        selectedBizDomainId,
        selectedTaskKeyword,
        selectedAssetKinds,
      }),
    [
      catalogItems,
      query,
      matchTags,
      selectedPlatforms,
      selectedSupplyStates,
      selectedActionTiers,
      selectedProblemFamilyId,
      selectedBizDomainId,
      selectedTaskKeyword,
      selectedAssetKinds,
    ],
  );

  const matchingWave1Count = useMemo(
    () => filteredItems.filter((item) => item.wave === 1).length,
    [filteredItems],
  );

  const pageSize = isMobileViewport ? 2 : 3;
  const totalPages = Math.max(1, Math.ceil(filteredItems.length / pageSize));
  const safePage = Math.min(page, totalPages);
  const pagedItems = useMemo(() => {
    const start = (safePage - 1) * pageSize;
    return filteredItems.slice(start, start + pageSize);
  }, [filteredItems, safePage, pageSize]);

  const hasActiveFilters =
    query.trim().length > 0 ||
    matchTags.length > 0 ||
    selectedPlatforms.length > 0 ||
    selectedSupplyStates.length > 0 ||
    selectedActionTiers.length > 0 ||
    selectedProblemFamilyId !== null ||
    selectedBizDomainId !== null ||
    selectedAssetKinds.length > 0;

  const showZeroWave1ReserveCatch =
    filteredItems.length === 0 ||
    (query.trim().length > 0 && matchingWave1Count === 0);

  return (
    <div className={`space-y-4 ${compareCount > 0 ? 'pb-24' : ''}`}>
      {/* ① SourcingContextBanner (Whitelist ?matter_ref=M-204 & ?match_tags= max 3) */}
      <SourcingContextBanner locale={locale} />

      {/* Compact First-Viewport Hero + Pinned Search + Quick Filters */}
      <section className="rounded-xl border border-border bg-hero-surface p-4 text-hero-text shadow-apple-md sm:p-6">
        <div className="flex flex-wrap items-center justify-between gap-2">
          <span className="inline-flex items-center rounded-full border border-on-surface-muted/30 bg-on-surface/10 px-2.5 py-0.5 text-[11px] font-medium text-hero-muted">
            {dict.funnel.eyebrow}
          </span>
          <div className="flex flex-wrap items-center gap-2">
            <StatusBadge
              tone={
                sourceState === 'live_api'
                  ? 'success'
                  : sourceState === 'unknown_pending_verify'
                    ? 'warning'
                    : 'neutral'
              }
            >
              {sourceState === 'live_api'
                ? dict.funnel.liveBadge
                : sourceState === 'unknown_pending_verify'
                  ? dict.funnel.unknownBadge
                  : dict.funnel.snapshotBadge}
            </StatusBadge>
            <button
              type="button"
              onClick={toggleUnknownSimulation}
              className="rounded-full border border-on-surface-muted/30 px-2.5 py-0.5 text-[11px] text-hero-muted hover:text-hero-text"
            >
              {sourceState === 'unknown_pending_verify'
                ? dict.funnel.restoreSnapshotBtn
                : dict.funnel.simulateUnknownBtn}
            </button>
          </div>
        </div>

        <h1 className="mt-2 text-xl font-semibold tracking-tight sm:text-2xl">
          {dict.funnel.title}
        </h1>
        <p className="mt-1 max-w-3xl text-xs leading-relaxed text-hero-muted sm:text-sm">
          {dict.funnel.subtitle}
        </p>

        {/* Pinned Main Search Box with Clear × and ⌘K Hint */}
        <div className="mt-3.5 flex items-center gap-2 rounded-full border border-on-surface-muted/35 bg-surface px-3.5 py-1.5 text-on-surface shadow-apple-sm">
          <span aria-hidden="true" className="text-xs text-on-surface-muted">
            ⌕
          </span>
          <input
            type="search"
            value={query}
            onChange={(e) => setQuery(e.target.value)}
            placeholder={dict.funnel.searchPlaceholder}
            className="min-h-[32px] w-full bg-transparent text-xs text-on-surface placeholder:text-on-surface-muted focus:outline-none sm:text-sm"
          />
          {query.length > 0 && (
            <button
              type="button"
              aria-label={dict.funnel.clearSearchAria}
              onClick={() => setQuery('')}
              className="inline-flex h-6 w-6 shrink-0 items-center justify-center rounded-full bg-surface-soft text-xs font-semibold text-on-surface-muted hover:text-on-surface"
            >
              ×
            </button>
          )}
          <button
            type="button"
            onClick={openCmdK}
            className="hidden shrink-0 items-center gap-1 rounded-full border border-border bg-surface-soft px-2.5 py-1 text-[11px] text-on-surface-muted hover:text-on-surface sm:inline-flex"
          >
            <span>{dict.funnel.cmdkHint}</span>
            <kbd className="font-mono tabular-nums">⌘K</kbd>
          </button>
        </div>

        {/* Platform + Supply State + L4 Action Tier Quick Filter Strip */}
        <div className="mt-3 flex flex-wrap items-center gap-1.5 text-[11px]">
          <span className="mr-0.5 text-hero-muted">
            {dict.funnel.filterPlatformLabel}:
          </span>
          {PLATFORM_KEYS.map((pk) => {
            const active = selectedPlatforms.includes(pk);
            return (
              <button
                key={pk}
                type="button"
                onClick={() => togglePlatform(pk)}
                className={`rounded-full border px-2.5 py-0.5 font-medium spring-transition ${
                  active
                    ? 'border-primary bg-primary text-on-primary'
                    : 'border-on-surface-muted/30 bg-on-surface/10 text-hero-text hover:bg-on-surface/20'
                }`}
              >
                {dict.funnel.platforms[pk]}
              </button>
            );
          })}

          <span className="ml-2 mr-0.5 text-hero-muted">
            {dict.funnel.filterSupplyLabel}:
          </span>
          {SUPPLY_KEYS.map((sk) => {
            const active = selectedSupplyStates.includes(sk);
            return (
              <button
                key={sk}
                type="button"
                onClick={() => toggleSupplyState(sk)}
                className={`rounded-full border px-2.5 py-0.5 font-medium spring-transition ${
                  active
                    ? 'border-primary bg-primary text-on-primary'
                    : 'border-on-surface-muted/30 bg-on-surface/10 text-hero-text hover:bg-on-surface/20'
                }`}
              >
                {dict.funnel.supplyFilters[sk]}
              </button>
            );
          })}

          <span className="ml-2 mr-0.5 text-hero-muted">
            {dict.funnel.filterTierLabel}:
          </span>
          {TIER_KEYS.map((tk) => {
            const active = selectedActionTiers.includes(tk);
            return (
              <button
                key={tk}
                type="button"
                onClick={() => toggleActionTier(tk)}
                className={`rounded-full border px-2.5 py-0.5 font-mono spring-transition ${
                  active
                    ? 'border-primary bg-primary text-on-primary'
                    : 'border-on-surface-muted/30 bg-on-surface/10 text-hero-text hover:bg-on-surface/20'
                }`}
              >
                {dict.funnel.tierFilters[tk]}
              </button>
            );
          })}

          {hasActiveFilters && (
            <button
              type="button"
              onClick={resetFilters}
              className="ml-auto rounded-full border border-on-surface-muted/40 px-2.5 py-0.5 text-hero-muted hover:text-hero-text"
            >
              {dict.funnel.resetAllBtn}
            </button>
          )}
        </div>
      </section>

      {/* ② TabbedFacetNavigator (4 Collapsible Dimensions, Default Collapsed for Above-the-Fold Cards) */}
      <TabbedFacetNavigator locale={locale} />

      {/* ③ Search 0-Result Intelligent Wave 2 Reserve Catch Card */}
      {showZeroWave1ReserveCatch && (
        <ZeroResultGapCard
          locale={locale}
          query={query}
          selectedBizDomainId={selectedBizDomainId}
          onResetFilters={resetFilters}
        />
      )}

      {/* ④ Paginated Capability Cards Grid (Desktop 3/page, Mobile 2/page) */}
      {pagedItems.length > 0 && (
        <section aria-label={dict.funnel.eyebrow} className="space-y-4">
          <div className="grid grid-cols-1 gap-4 md:grid-cols-2 xl:grid-cols-3">
            {pagedItems.map((item) => (
              <CapabilityCard key={item.slug} locale={locale} item={item} />
            ))}
          </div>

          {/* Linked Pagination Bar */}
          <nav
            aria-label="Catalog Pagination"
            className="flex flex-wrap items-center justify-between gap-3 rounded-md border border-border bg-surface px-4 py-2.5 text-xs"
          >
            <div className="text-on-surface-muted tabular-nums">
              {dict.cards.paginationSummaryPrefix}{' '}
              <Numeric
                value={safePage}
                className="font-semibold text-on-surface"
              />{' '}
              {dict.cards.paginationSummaryMid}{' '}
              <Numeric value={totalPages} />{' '}
              {dict.cards.paginationSummarySuffix}{' '}
              <Numeric
                value={filteredItems.length}
                className="font-semibold text-on-surface"
              />{' '}
              {dict.cards.paginationItemsUnit}
              <span className="ml-2 hidden sm:inline">
                ({dict.cards.pageSizeHintDesktop})
              </span>
            </div>

            <div className="flex items-center gap-2">
              <button
                type="button"
                disabled={safePage <= 1}
                onClick={() => setPage(safePage - 1)}
                className="inline-flex min-h-[36px] items-center rounded-full border border-border bg-surface-soft px-3.5 font-medium text-on-surface disabled:opacity-40"
              >
                {dict.cards.paginationPrev}
              </button>
              <button
                type="button"
                disabled={safePage >= totalPages}
                onClick={() => setPage(safePage + 1)}
                className="inline-flex min-h-[36px] items-center rounded-full border border-border bg-surface-soft px-3.5 font-medium text-on-surface disabled:opacity-40"
              >
                {dict.cards.paginationNext}
              </button>
            </div>
          </nav>
        </section>
      )}

      {/* ⑤ Sticky Frosted-Glass Compare Dock with Cross-Layer Guard */}
      <StickyCompareDock locale={locale} />
    </div>
  );
}
