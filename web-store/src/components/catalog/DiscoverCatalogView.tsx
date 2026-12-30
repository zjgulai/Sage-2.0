'use client';

import React, { useEffect, useMemo, useRef, useState } from 'react';
import Link from 'next/link';
import {
  filterCatalogAssets,
  searchCatalogPage,
  SYNTHETIC_CATALOG_ITEMS,
  type ActionTierLevel,
  type CatalogAssetDto,
  type CatalogDataSourceState,
  type CatalogFallbackNotice,
  type DeclaredSupplyState,
  type MarketplacePlatformKey,
} from '@/lib/catalog-data';
import { localizeHref, pickLocale, type Locale } from '@/lib/i18n';
import type { AssetKind } from '@/lib/static-slugs';
import { SIX_ASSET_CLASSES, TEN_BUSINESS_DOMAINS } from '@/lib/taxonomy-data';
import { PLAN_TIER_FILTER_KEYS } from '@/lib/skill-starter-packs';
import { DISCOVER_MESSAGES } from '@/locales/discover.messages';
import { CapabilityCard } from '@/components/catalog/CapabilityCard';
import { StickyCompareDock } from '@/components/catalog/StickyCompareDock';
import { ThreeAxisArmingSection } from '@/components/catalog/ThreeAxisArmingSection';
import { SourcingContextBanner } from '@/components/funnel/SourcingContextBanner';
import { TabbedFacetNavigator } from '@/components/funnel/TabbedFacetNavigator';
import { ZeroResultGapCard } from '@/components/funnel/ZeroResultGapCard';
import { Numeric } from '@/components/ui/Numeric';
import { StatusBadge } from '@/components/ui/Primitives';
import { useCompareDockStore } from '@/stores/useCompareDockStore';
import { useSessionAccountStore } from '@/stores/useSessionAccountStore';
import { useShellUiStore } from '@/stores/useShellUiStore';
import { useSourcingFunnelStore } from '@/stores/useSourcingFunnelStore';

const PLATFORM_KEYS: readonly MarketplacePlatformKey[] = [
  'amazon', 'shopify', 'tiktok_shop', 'meta_cross',
];
const SUPPLY_KEYS: readonly DeclaredSupplyState[] = [
  'runnable', 'preparing', 'explicit_gap',
];
const TIER_KEYS: readonly Exclude<ActionTierLevel, 'L0'>[] = [
  'L1', 'L2', 'L3', 'L4',
];
const LIVE_PAGE_SIZE = 24;

function computeInitialKindCounts(): Record<string, number> {
  const counts: Record<string, number> = {};
  for (const item of SYNTHETIC_CATALOG_ITEMS) {
    counts[item.asset_kind] = (counts[item.asset_kind] ?? 0) + 1;
  }
  return counts;
}

export { filterCatalogAssets };

export function DiscoverCatalogView({
  locale,
}: {
  readonly locale: Locale;
}): React.JSX.Element {
  const dict = pickLocale(DISCOVER_MESSAGES, locale);
  const openCmdK = useShellUiStore((s) => s.openCmdK);
  const compareCount = useCompareDockStore((s) => s.items.length);
  const activeAccountId = useSessionAccountStore((s) => s.activeAccountId);

  const query = useSourcingFunnelStore((s) => s.query);
  const matchTags = useSourcingFunnelStore((s) => s.matchTags);
  const selectedPlatforms = useSourcingFunnelStore((s) => s.selectedPlatforms);
  const selectedSupplyStates = useSourcingFunnelStore((s) => s.selectedSupplyStates);
  const selectedActionTiers = useSourcingFunnelStore((s) => s.selectedActionTiers);
  const selectedProblemFamilyId = useSourcingFunnelStore((s) => s.selectedProblemFamilyId);
  const selectedBizDomainId = useSourcingFunnelStore((s) => s.selectedBizDomainId);
  const selectedTaskKeyword = useSourcingFunnelStore((s) => s.selectedTaskKeyword);
  const selectedAssetKinds = useSourcingFunnelStore((s) => s.selectedAssetKinds);
  const selectedPlanTier = useSourcingFunnelStore((s) => s.selectedPlanTier);
  const selectedSkillLayer = useSourcingFunnelStore((s) => s.selectedSkillLayer);
  const selectedSeatRole = useSourcingFunnelStore((s) => s.selectedSeatRole);
  const selectedCategory = useSourcingFunnelStore((s) => s.selectedCategory);
  const page = useSourcingFunnelStore((s) => s.page);

  const hydrateFromUrlSearch = useSourcingFunnelStore((s) => s.hydrateFromUrlSearch);
  const setQuery = useSourcingFunnelStore((s) => s.setQuery);
  const togglePlatform = useSourcingFunnelStore((s) => s.togglePlatform);
  const toggleSupplyState = useSourcingFunnelStore((s) => s.toggleSupplyState);
  const toggleActionTier = useSourcingFunnelStore((s) => s.toggleActionTier);
  const toggleAssetKind = useSourcingFunnelStore((s) => s.toggleAssetKind);
  const selectBizDomain = useSourcingFunnelStore((s) => s.selectBizDomain);
  const selectPlanTier = useSourcingFunnelStore((s) => s.selectPlanTier);
  const selectSkillLayer = useSourcingFunnelStore((s) => s.selectSkillLayer);
  const selectSeatRole = useSourcingFunnelStore((s) => s.selectSeatRole);
  const selectCategory = useSourcingFunnelStore((s) => s.selectCategory);
  const setPage = useSourcingFunnelStore((s) => s.setPage);
  const resetFilters = useSourcingFunnelStore((s) => s.resetFilters);

  const [isMobileViewport, setIsMobileViewport] = useState(false);
  const [debouncedQuery, setDebouncedQuery] = useState(query);
  const [pagedItems, setPagedItems] = useState<readonly CatalogAssetDto[]>(() =>
    SYNTHETIC_CATALOG_ITEMS.slice(0, 12),
  );
  const [sourceState, setSourceState] = useState<CatalogDataSourceState>('synthetic_snapshot');
  const [fallbackNotice, setFallbackNotice] = useState<CatalogFallbackNotice | null>(null);
  const [totalItems, setTotalItems] = useState<number>(SYNTHETIC_CATALOG_ITEMS.length);
  const [totalPages, setTotalPages] = useState<number>(Math.max(1, Math.ceil(SYNTHETIC_CATALOG_ITEMS.length / 12)));
  const [summaryTotal, setSummaryTotal] = useState<number>(SYNTHETIC_CATALOG_ITEMS.length);
  const [summaryByKind, setSummaryByKind] = useState<Readonly<Record<string, number>>>(() =>
    computeInitialKindCounts(),
  );
  const [isSearching, setIsSearching] = useState(false);
  const requestSeqRef = useRef(0);

  // Whitelist URL parsing + replaceState cleanup on initial client mount
  useEffect(() => {
    const parsed = hydrateFromUrlSearch(window.location.search);
    if (parsed.didSanitize) {
      const cleanUrl = `${window.location.pathname}${parsed.cleanedSearch}${window.location.hash}`;
      window.history.replaceState(null, '', cleanUrl);
    }
  }, [hydrateFromUrlSearch]);

  // Deep link `/pages/store.html#apply` -> `/store/#apply`
  useEffect(() => {
    const alignApplyAnchor = (): void => {
      if (window.location.hash !== '#apply') return;
      const target = document.getElementById('apply');
      if (!target) return;
      const reduced = window.matchMedia('(prefers-reduced-motion: reduce)').matches;
      target.scrollIntoView({ behavior: reduced ? 'auto' : 'smooth', block: 'start' });
    };
    alignApplyAnchor();
    window.addEventListener('hashchange', alignApplyAnchor);
    return () => window.removeEventListener('hashchange', alignApplyAnchor);
  }, []);

  // Responsive offline fallback page size: Desktop = 12/page, Mobile (<768px) = 6/page
  useEffect(() => {
    const mq = window.matchMedia('(max-width: 767px)');
    const apply = (): void => setIsMobileViewport(mq.matches);
    apply();
    mq.addEventListener('change', apply);
    return () => mq.removeEventListener('change', apply);
  }, []);

  // 220 ms search debounce
  useEffect(() => {
    if (!query.trim()) {
      setDebouncedQuery('');
      return;
    }
    const timer = window.setTimeout(() => setDebouncedQuery(query), 220);
    return () => window.clearTimeout(timer);
  }, [query]);

  const offlinePageSize = isMobileViewport ? 6 : 12;

  // Server-paged search with requestSeq + AbortController race guard
  useEffect(() => {
    const seq = ++requestSeqRef.current;
    const controller = new AbortController();
    setIsSearching(true);
    void searchCatalogPage(
      {
        locale,
        page,
        pageSize: LIVE_PAGE_SIZE,
        offlinePageSize,
        query: debouncedQuery,
        matchTags,
        selectedPlatforms,
        selectedSupplyStates,
        selectedActionTiers,
        selectedProblemFamilyId,
        selectedBizDomainId,
        selectedTaskKeyword,
        selectedAssetKinds,
        selectedPlanTier,
        selectedSkillLayer,
        selectedSeatRole,
        selectedCategory,
      },
      { signal: controller.signal },
    )
      .then((res) => {
        if (seq !== requestSeqRef.current) return;
        setSourceState(res.source);
        setFallbackNotice(res.fallbackNotice);
        setPagedItems(res.items);
        setTotalItems(res.totalItems);
        setTotalPages(Math.max(1, res.totalPages));
        setSummaryTotal(res.summaryTotal);
        setSummaryByKind(
          Object.keys(res.summaryByKind).length > 0 ? res.summaryByKind : res.facets.by_kind,
        );
        setIsSearching(false);
      })
      .catch(() => {
        if (seq === requestSeqRef.current) setIsSearching(false);
      });
    return () => {
      controller.abort();
    };
  }, [
    locale,
    activeAccountId,
    page,
    offlinePageSize,
    debouncedQuery,
    matchTags,
    selectedPlatforms,
    selectedSupplyStates,
    selectedActionTiers,
    selectedProblemFamilyId,
    selectedBizDomainId,
    selectedTaskKeyword,
    selectedAssetKinds,
    selectedPlanTier,
    selectedSkillLayer,
    selectedSeatRole,
    selectedCategory,
  ]);

  const inSupplyMatchCount = useMemo(
    () =>
      pagedItems.filter(
        (item) => item.declared_supply_state !== 'explicit_gap',
      ).length,
    [pagedItems],
  );

  const safePage = Math.min(page, Math.max(1, totalPages));

  const hasActiveFilters =
    query.trim().length > 0 ||
    matchTags.length > 0 ||
    selectedPlatforms.length > 0 ||
    selectedSupplyStates.length > 0 ||
    selectedActionTiers.length > 0 ||
    selectedProblemFamilyId !== null ||
    selectedBizDomainId !== null ||
    selectedTaskKeyword !== null ||
    selectedAssetKinds.length > 0 ||
    selectedPlanTier !== 'all' ||
    selectedSkillLayer !== 'all' ||
    selectedSeatRole !== null ||
    selectedCategory !== null;

  const showZeroWave1ReserveCatch =
    !isSearching &&
    (pagedItems.length === 0 ||
      (debouncedQuery.trim().length > 0 && inSupplyMatchCount === 0));

  const categoryLabelMap: Readonly<Record<string, string>> = dict.cards.categoryLabels;
  const skillLayerLabelMap: Readonly<Record<string, string>> = dict.cards.skillLayerLabels;

  return (
    <div className={`space-y-4 ${compareCount > 0 ? 'pb-24' : ''}`}>
      <SourcingContextBanner locale={locale} />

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
          </div>
        </div>

        {fallbackNotice && (
          <div
            role="status"
            data-catalog-offline-notice={fallbackNotice}
            className="mt-3 rounded-md border border-warning/40 bg-warning/10 px-3 py-2 text-xs leading-relaxed text-hero-text"
          >
            {dict.funnel.offlineSnapshotNotice}
          </div>
        )}

        <h1 className="mt-2 text-xl font-semibold tracking-tight sm:text-2xl">
          {dict.funnel.title}
        </h1>
        <p className="mt-1 max-w-3xl text-xs leading-relaxed text-hero-muted sm:text-sm">
          {dict.funnel.subtitle}
        </p>

        <div className="mt-3.5 flex items-center gap-2 rounded-full border border-on-surface-muted/35 bg-surface px-3.5 py-1.5 text-on-surface shadow-apple-sm">
          <span aria-hidden="true" className="text-xs text-on-surface-muted">⌕</span>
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

        <div className="mt-3 flex flex-wrap items-center gap-1.5 text-[11px]">
          <span className="mr-0.5 text-hero-muted">{dict.funnel.filterPlatformLabel}:</span>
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

          <span className="ml-2 mr-0.5 text-hero-muted">{dict.funnel.filterSupplyLabel}:</span>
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

          <span className="ml-2 mr-0.5 text-hero-muted">{dict.funnel.filterTierLabel}:</span>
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

      <TabbedFacetNavigator locale={locale} />

      <div
        role="group"
        aria-label={dict.cards.kindFilterAria}
        data-kind-count-pills="true"
        className="flex flex-wrap items-center gap-1.5 text-xs"
      >
        <button
          type="button"
          aria-pressed={selectedAssetKinds.length === 0}
          onClick={() => {
            for (const kind of selectedAssetKinds) toggleAssetKind(kind);
          }}
          className={`inline-flex min-h-[32px] items-center gap-1.5 rounded-full border px-3 py-1 font-medium spring-transition ${
            selectedAssetKinds.length === 0
              ? 'border-primary bg-surface-tint text-primary-text'
              : 'border-border bg-surface text-on-surface-muted hover:text-on-surface'
          }`}
        >
          <span>{dict.cards.kindAllLabel}</span>
          <Numeric value={summaryTotal} mono />
        </button>
        {SIX_ASSET_CLASSES.map((cls) => {
          const active = selectedAssetKinds.includes(cls.kind);
          return (
            <button
              key={cls.kind}
              type="button"
              aria-pressed={active}
              data-kind-pill={cls.kind}
              onClick={() => toggleAssetKind(cls.kind)}
              className={`inline-flex min-h-[32px] items-center gap-1.5 rounded-full border px-3 py-1 font-medium spring-transition ${
                active
                  ? 'border-primary bg-surface-tint text-primary-text'
                  : 'border-border bg-surface text-on-surface-muted hover:text-on-surface'
              }`}
            >
              <span>{locale === 'en' ? cls.labelEn : cls.labelZh}</span>
              <Numeric value={summaryByKind[cls.kind] ?? 0} mono />
            </button>
          );
        })}
      </div>

      <div className="space-y-2">
        <div
          role="group"
          aria-label={dict.cards.planTierFilterAria}
          data-plan-tier-pills="true"
          className="flex flex-wrap items-center gap-1.5 text-xs"
        >
          <span className="mr-0.5 text-[11px] text-on-surface-muted">{dict.cards.planTierFilterLabel}:</span>
          {PLAN_TIER_FILTER_KEYS.map((tier) => {
            const active = selectedPlanTier === tier;
            return (
              <button
                key={tier}
                type="button"
                aria-pressed={active}
                data-plan-tier-pill={tier}
                onClick={() => selectPlanTier(tier)}
                className={`inline-flex min-h-[30px] items-center rounded-full border px-3 py-0.5 font-medium spring-transition ${
                  active
                    ? 'border-primary bg-surface-tint text-primary-text'
                    : 'border-border bg-surface text-on-surface-muted hover:text-on-surface'
                }`}
              >
                {dict.cards.planTierLabels[tier]}
              </button>
            );
          })}
        </div>

        <div
          role="group"
          aria-label={dict.cards.domainFilterAria}
          data-biz-domain-pills="true"
          className="flex flex-wrap items-center gap-1.5 text-xs"
        >
          <span className="mr-0.5 text-[11px] text-on-surface-muted">{dict.cards.domainFilterLabel}:</span>
          <button
            type="button"
            aria-pressed={selectedBizDomainId === null}
            onClick={() => selectBizDomain(null, null)}
            className={`inline-flex min-h-[30px] items-center rounded-full border px-3 py-0.5 font-medium spring-transition ${
              selectedBizDomainId === null
                ? 'border-primary bg-surface-tint text-primary-text'
                : 'border-border bg-surface text-on-surface-muted hover:text-on-surface'
            }`}
          >
            {dict.cards.domainAllLabel}
          </button>
          {TEN_BUSINESS_DOMAINS.map((domain) => {
            const active = selectedBizDomainId === domain.id;
            return (
              <button
                key={domain.id}
                type="button"
                aria-pressed={active}
                data-biz-domain-pill={domain.id}
                onClick={() => selectBizDomain(active ? null : domain.id, null)}
                className={`inline-flex min-h-[30px] items-center rounded-full border px-3 py-0.5 font-medium spring-transition ${
                  active
                    ? 'border-primary bg-surface-tint text-primary-text'
                    : 'border-border bg-surface text-on-surface-muted hover:text-on-surface'
                }`}
              >
                {locale === 'en' ? domain.labelEn : domain.labelZh}
              </button>
            );
          })}
        </div>

        {(selectedSeatRole || selectedCategory || selectedSkillLayer !== 'all') && (
          <div data-active-kilo-filters="true" className="flex flex-wrap items-center gap-1.5 text-xs">
            {selectedSeatRole && (
              <button
                type="button"
                onClick={() => selectSeatRole(null)}
                className="inline-flex min-h-[28px] items-center gap-1.5 rounded-full border border-primary bg-surface-tint px-3 py-0.5 font-medium text-primary-text"
              >
                <span>{dict.cards.activeSeatRolePrefix}: {selectedSeatRole}</span>
                <span aria-hidden="true">×</span>
              </button>
            )}
            {selectedCategory && (
              <button
                type="button"
                onClick={() => selectCategory(null)}
                className="inline-flex min-h-[28px] items-center gap-1.5 rounded-full border border-primary bg-surface-tint px-3 py-0.5 font-medium text-primary-text"
              >
                <span>{dict.cards.activeCategoryPrefix}: {categoryLabelMap[selectedCategory] ?? selectedCategory}</span>
                <span aria-hidden="true">×</span>
              </button>
            )}
            {selectedSkillLayer !== 'all' && (
              <button
                type="button"
                onClick={() => selectSkillLayer('all')}
                className="inline-flex min-h-[28px] items-center gap-1.5 rounded-full border border-primary bg-surface-tint px-3 py-0.5 font-medium text-primary-text"
              >
                <span>{dict.cards.activeSkillLayerPrefix}: {skillLayerLabelMap[selectedSkillLayer] ?? selectedSkillLayer}</span>
                <span aria-hidden="true">×</span>
              </button>
            )}
          </div>
        )}
      </div>

      <ThreeAxisArmingSection locale={locale} />

      {showZeroWave1ReserveCatch && (
        <ZeroResultGapCard
          locale={locale}
          query={query}
          selectedBizDomainId={selectedBizDomainId}
          onResetFilters={resetFilters}
        />
      )}

      {isSearching && (
        <p role="status" className="text-xs text-on-surface-muted">{dict.cards.loadingCatalogHint}</p>
      )}

      {pagedItems.length > 0 && (
        <section aria-label={dict.funnel.eyebrow} className="space-y-4">
          <div className="grid grid-cols-1 gap-4 md:grid-cols-2 xl:grid-cols-3">
            {pagedItems.map((item) => (
              <CapabilityCard key={item.slug} locale={locale} item={item} />
            ))}
          </div>

          <nav
            aria-label={dict.cards.paginationAria}
            className="flex flex-wrap items-center justify-between gap-3 rounded-md border border-border bg-surface px-4 py-2.5 text-xs"
          >
            <div className="text-on-surface-muted tabular-nums">
              {dict.cards.paginationSummaryPrefix}{' '}
              <Numeric value={safePage} className="font-semibold text-on-surface" />{' '}
              {dict.cards.paginationSummaryMid}{' '}
              <Numeric value={totalPages} />{' '}
              {dict.cards.paginationSummarySuffix}{' '}
              <Numeric value={totalItems} className="font-semibold text-on-surface" />{' '}
              {dict.cards.paginationItemsUnit}
              <span className="ml-2 hidden sm:inline">
                ({sourceState === 'live_api' ? dict.cards.pageSizeHintLive : dict.cards.pageSizeHintDesktop})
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

      <section
        id="apply"
        data-store-apply="true"
        aria-labelledby="store-apply-title"
        className="scroll-mt-24 rounded-xl border border-border bg-surface p-5 text-on-surface sm:p-6"
      >
        <p className="text-xs font-medium text-primary-text">{dict.apply.eyebrow}</p>
        <h2 id="store-apply-title" className="mt-1 text-lg font-semibold tracking-tight sm:text-xl">
          {dict.apply.title}
        </h2>
        <p className="mt-2 max-w-3xl text-xs leading-relaxed text-on-surface-muted sm:text-sm">
          {dict.apply.description}
        </p>
        <div className="mt-4 flex flex-wrap items-center gap-3">
          <Link
            href={localizeHref('/gap/', locale)}
            className="inline-flex min-h-[44px] items-center justify-center rounded-full bg-primary px-5 text-xs font-medium text-on-primary hover:bg-primary-hover sm:text-sm"
          >
            {dict.apply.registerCta}
          </Link>
          <Link
            href={localizeHref('/trial/', locale)}
            className="inline-flex min-h-[44px] items-center justify-center rounded-full border border-border bg-surface-soft px-5 text-xs font-medium text-on-surface hover:bg-surface sm:text-sm"
          >
            {dict.apply.trialCta}
          </Link>
        </div>
      </section>

      <StickyCompareDock locale={locale} />
    </div>
  );
}
