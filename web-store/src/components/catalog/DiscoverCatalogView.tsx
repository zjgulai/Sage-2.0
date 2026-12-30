'use client';

import React, { useEffect, useMemo, useState } from 'react';
import Link from 'next/link';
import {
  fetchCatalogWithFallback,
  filterCatalogAssets,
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
import { SkillStarterPacksSection } from '@/components/catalog/SkillStarterPacksSection';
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
  const selectedPlanTier = useSourcingFunnelStore((s) => s.selectedPlanTier);
  const page = useSourcingFunnelStore((s) => s.page);

  const hydrateFromUrlSearch = useSourcingFunnelStore(
    (s) => s.hydrateFromUrlSearch,
  );
  const setQuery = useSourcingFunnelStore((s) => s.setQuery);
  const togglePlatform = useSourcingFunnelStore((s) => s.togglePlatform);
  const toggleSupplyState = useSourcingFunnelStore((s) => s.toggleSupplyState);
  const toggleActionTier = useSourcingFunnelStore((s) => s.toggleActionTier);
  const toggleAssetKind = useSourcingFunnelStore((s) => s.toggleAssetKind);
  const selectBizDomain = useSourcingFunnelStore((s) => s.selectBizDomain);
  const selectPlanTier = useSourcingFunnelStore((s) => s.selectPlanTier);
  const setPage = useSourcingFunnelStore((s) => s.setPage);
  const resetFilters = useSourcingFunnelStore((s) => s.resetFilters);

  const [catalogItems, setCatalogItems] =
    useState<readonly CatalogAssetDto[]>(SYNTHETIC_CATALOG_ITEMS);
  const [sourceState, setSourceState] =
    useState<CatalogDataSourceState>('synthetic_snapshot');
  const [fallbackNotice, setFallbackNotice] =
    useState<CatalogFallbackNotice | null>(null);
  const [isMobileViewport, setIsMobileViewport] = useState(false);

  // Whitelist URL parsing + replaceState cleanup on initial client mount
  useEffect(() => {
    const parsed = hydrateFromUrlSearch(window.location.search);
    if (parsed.didSanitize) {
      const cleanUrl = `${window.location.pathname}${parsed.cleanedSearch}${window.location.hash}`;
      window.history.replaceState(null, '', cleanUrl);
    }
  }, [hydrateFromUrlSearch]);

  // Deep link `/pages/store.html#apply` → `/store/#apply` (and `/store/en/#apply`):
  // align the target after hydration and on same-page hash navigation.
  useEffect(() => {
    const alignApplyAnchor = (): void => {
      if (window.location.hash !== '#apply') {
        return;
      }
      const target = document.getElementById('apply');
      if (!target) {
        return;
      }
      const reduced = window.matchMedia('(prefers-reduced-motion: reduce)').matches;
      target.scrollIntoView({
        behavior: reduced ? 'auto' : 'smooth',
        block: 'start',
      });
    };
    alignApplyAnchor();
    window.addEventListener('hashchange', alignApplyAnchor);
    return () => {
      window.removeEventListener('hashchange', alignApplyAnchor);
    };
  }, []);

  // Responsive page size: Desktop = 12 items/page, Mobile (<768px) = 6 items/page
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
      setFallbackNotice(res.fallbackNotice ?? null);
    });
    return () => {
      active = false;
    };
  }, [locale]);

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
        selectedPlanTier,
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
      selectedPlanTier,
    ],
  );

  const kindCounts = useMemo(() => {
    const counts: Record<AssetKind, number> = {
      workflow: 0,
      workbench: 0,
      skill: 0,
      knowledge_base: 0,
      extension_package: 0,
      tool_service: 0,
    };
    for (const item of catalogItems) {
      counts[item.asset_kind] = (counts[item.asset_kind] ?? 0) + 1;
    }
    return counts;
  }, [catalogItems]);

  const inSupplyMatchCount = useMemo(
    () =>
      filteredItems.filter(
        (item) => item.declared_supply_state !== 'explicit_gap',
      ).length,
    [filteredItems],
  );

  const pageSize = isMobileViewport ? 6 : 12;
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
    selectedTaskKeyword !== null ||
    selectedAssetKinds.length > 0 ||
    selectedPlanTier !== 'all';

  const showZeroWave1ReserveCatch =
    filteredItems.length === 0 ||
    (query.trim().length > 0 && inSupplyMatchCount === 0);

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

      {/* Live Per-Kind Asset Count Pills Bar */}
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
            for (const kind of selectedAssetKinds) {
              toggleAssetKind(kind);
            }
          }}
          className={`inline-flex min-h-[32px] items-center gap-1.5 rounded-full border px-3 py-1 font-medium spring-transition ${
            selectedAssetKinds.length === 0
              ? 'border-primary bg-surface-tint text-primary-text'
              : 'border-border bg-surface text-on-surface-muted hover:text-on-surface'
          }`}
        >
          <span>{dict.cards.kindAllLabel}</span>
          <Numeric value={catalogItems.length} mono />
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
              <Numeric value={kindCounts[cls.kind]} mono />
            </button>
          );
        })}
      </div>

      {/* Subscription Tier & Business Scenario Domain Quick Pills */}
      <div className="space-y-2">
        <div
          role="group"
          aria-label={dict.cards.planTierFilterAria}
          data-plan-tier-pills="true"
          className="flex flex-wrap items-center gap-1.5 text-xs"
        >
          <span className="mr-0.5 text-[11px] text-on-surface-muted">
            {dict.cards.planTierFilterLabel}:
          </span>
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
          <span className="mr-0.5 text-[11px] text-on-surface-muted">
            {dict.cards.domainFilterLabel}:
          </span>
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
      </div>

      {/* 8 Scenario Skill Starter Packs */}
      <SkillStarterPacksSection locale={locale} catalogItems={catalogItems} />

      {/* ③ Search 0-Result Intelligent Wave 2 Reserve Catch Card */}
      {showZeroWave1ReserveCatch && (
        <ZeroResultGapCard
          locale={locale}
          query={query}
          selectedBizDomainId={selectedBizDomainId}
          onResetFilters={resetFilters}
        />
      )}

      {/* ④ Paginated Capability Cards Grid (Desktop 12/page, Mobile 6/page) */}
      {pagedItems.length > 0 && (
        <section aria-label={dict.funnel.eyebrow} className="space-y-4">
          <div className="grid grid-cols-1 gap-4 md:grid-cols-2 xl:grid-cols-3">
            {pagedItems.map((item) => (
              <CapabilityCard key={item.slug} locale={locale} item={item} />
            ))}
          </div>

          {/* Linked Pagination Bar */}
          <nav
            aria-label={dict.cards.paginationAria}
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

      {/* ⑤ Requirement intake / application deep-link target (#apply) */}
      <section
        id="apply"
        data-store-apply="true"
        aria-labelledby="store-apply-title"
        className="scroll-mt-24 rounded-xl border border-border bg-surface p-5 text-on-surface sm:p-6"
      >
        <p className="text-xs font-medium text-primary-text">{dict.apply.eyebrow}</p>
        <h2
          id="store-apply-title"
          className="mt-1 text-lg font-semibold tracking-tight sm:text-xl"
        >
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

      {/* ⑥ Sticky Frosted-Glass Compare Dock with Cross-Layer Guard */}
      <StickyCompareDock locale={locale} />
    </div>
  );
}
