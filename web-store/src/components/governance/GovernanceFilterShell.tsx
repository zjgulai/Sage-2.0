'use client';

import React, { useEffect, useMemo, useState } from 'react';
import Link from 'next/link';
import { localizeHref, pickLocale, type Locale } from '@/lib/i18n';
import type { AssetKind } from '@/lib/static-slugs';
import { SIX_ASSET_CLASSES, TEN_BUSINESS_DOMAINS } from '@/lib/taxonomy-data';
import { GOVERNANCE_MESSAGES } from '@/locales/governance.messages';
import { Numeric } from '@/components/ui/Numeric';
import { HairlineCard, StatusBadge } from '@/components/ui/Primitives';
import { useGovernanceCenterStore } from '@/stores/useGovernanceCenterStore';

export interface GovernanceFilterableItem {
  readonly slug: string;
  readonly assetKind: AssetKind;
  readonly bizDomainId: number;
  readonly nameZh: string;
  readonly nameEn: string;
  readonly summaryZh?: string;
  readonly summaryEn?: string;
}

export function useGovernanceFilteredPagination<T extends GovernanceFilterableItem>(
  items: readonly T[],
) {
  const [query, setQueryState] = useState('');
  const [selectedAssetKind, setSelectedAssetKindState] =
    useState<AssetKind | null>(null);
  const [selectedBizDomainId, setSelectedBizDomainIdState] = useState<
    number | null
  >(null);
  const [page, setPage] = useState(1);
  const [isMobile, setIsMobile] = useState(false);

  useEffect(() => {
    const mq = window.matchMedia('(max-width: 767px)');
    const sync = (): void => setIsMobile(mq.matches);
    sync();
    mq.addEventListener('change', sync);
    return () => mq.removeEventListener('change', sync);
  }, []);

  const setQuery = (val: string): void => {
    setQueryState(val.slice(0, 80));
    setPage(1);
  };

  const toggleAssetKind = (kind: AssetKind): void => {
    setSelectedAssetKindState((prev) => (prev === kind ? null : kind));
    setPage(1);
  };

  const setBizDomainId = (domainId: number | null): void => {
    setSelectedBizDomainIdState(domainId);
    setPage(1);
  };

  const resetAllFilters = (): void => {
    setQueryState('');
    setSelectedAssetKindState(null);
    setSelectedBizDomainIdState(null);
    setPage(1);
  };

  const filteredItems = useMemo(() => {
    const q = query.trim().toLowerCase();
    return items.filter((item) => {
      if (selectedAssetKind && item.assetKind !== selectedAssetKind) {
        return false;
      }
      if (
        selectedBizDomainId !== null &&
        item.bizDomainId !== selectedBizDomainId
      ) {
        return false;
      }
      if (q) {
        const hay = `${item.slug} ${item.nameZh} ${item.nameEn} ${item.summaryZh ?? ''} ${item.summaryEn ?? ''}`.toLowerCase();
        if (!hay.includes(q)) {
          return false;
        }
      }
      return true;
    });
  }, [items, query, selectedAssetKind, selectedBizDomainId]);

  const pageSize = isMobile ? 2 : 3;
  const totalPages = Math.max(1, Math.ceil(filteredItems.length / pageSize));
  const safePage = Math.min(page, totalPages);
  const pagedItems = useMemo(() => {
    const start = (safePage - 1) * pageSize;
    return filteredItems.slice(start, start + pageSize);
  }, [filteredItems, safePage, pageSize]);

  const isWave2ClassSelected =
    selectedAssetKind !== null && selectedAssetKind !== 'workflow';

  return {
    query,
    selectedAssetKind,
    selectedBizDomainId,
    isWave2ClassSelected,
    filteredItems,
    pagedItems,
    safePage,
    totalPages,
    setQuery,
    toggleAssetKind,
    setBizDomainId,
    setPage,
    resetAllFilters,
  };
}

export function GovernanceFilterBar({
  locale,
  query,
  selectedAssetKind,
  selectedBizDomainId,
  isWave2ClassSelected,
  showUnknownToggle = false,
  onQueryChange,
  onToggleAssetKind,
  onBizDomainChange,
  onResetAll,
}: {
  readonly locale: Locale;
  readonly query: string;
  readonly selectedAssetKind: AssetKind | null;
  readonly selectedBizDomainId: number | null;
  readonly isWave2ClassSelected: boolean;
  readonly showUnknownToggle?: boolean;
  readonly onQueryChange: (q: string) => void;
  readonly onToggleAssetKind: (kind: AssetKind) => void;
  readonly onBizDomainChange: (id: number | null) => void;
  readonly onResetAll: () => void;
}): React.JSX.Element {
  const dict = pickLocale(GOVERNANCE_MESSAGES, locale).sharedFilter;
  const dataSourceMode = useGovernanceCenterStore((s) => s.dataSourceMode);
  const setDataSourceMode = useGovernanceCenterStore(
    (s) => s.setDataSourceMode,
  );

  const hasFilters =
    query.trim().length > 0 ||
    selectedAssetKind !== null ||
    selectedBizDomainId !== null;

  const wave2GapHref = `${localizeHref('/gap/', locale)}?asset_kind=${encodeURIComponent(selectedAssetKind ?? 'workbench')}${selectedBizDomainId ? `&biz_domain=${selectedBizDomainId}` : ''}`;

  return (
    <HairlineCard className="space-y-3 p-4">
      {/* Search + 10 Business Domains + Data Source / UNKNOWN Recovery */}
      <div className="flex flex-wrap items-center gap-2.5">
        <div className="flex min-w-[220px] flex-1 items-center gap-2 rounded-full border border-border bg-surface-soft px-3.5 py-1.5">
          <span aria-hidden="true" className="text-xs text-on-surface-muted">
            ⌕
          </span>
          <input
            type="search"
            value={query}
            onChange={(e) => onQueryChange(e.target.value)}
            placeholder={dict.searchPlaceholder}
            className="min-h-[28px] w-full bg-transparent text-xs text-on-surface placeholder:text-on-surface-muted focus:outline-none"
          />
          {query.length > 0 && (
            <button
              type="button"
              aria-label={dict.clearSearchAria}
              onClick={() => onQueryChange('')}
              className="text-xs font-semibold text-on-surface-muted hover:text-on-surface"
            >
              ×
            </button>
          )}
        </div>

        <select
          aria-label={dict.domainLabel}
          value={selectedBizDomainId === null ? '' : String(selectedBizDomainId)}
          onChange={(e) => {
            const val = e.target.value;
            onBizDomainChange(val ? Number.parseInt(val, 10) : null);
          }}
          className="min-h-[36px] rounded-full border border-border bg-surface-soft px-3.5 text-xs text-on-surface tabular-nums"
        >
          <option value="">{dict.allDomainsOption}</option>
          {TEN_BUSINESS_DOMAINS.map((dom) => (
            <option key={dom.id} value={String(dom.id)}>
              {dom.id}. {locale === 'en' ? dom.labelEn : dom.labelZh}
            </option>
          ))}
        </select>

        {showUnknownToggle && (
          <div className="flex items-center gap-1.5">
            <StatusBadge
              tone={
                dataSourceMode === 'live_api'
                  ? 'success'
                  : dataSourceMode === 'unknown'
                    ? 'warning'
                    : 'neutral'
              }
            >
              {dataSourceMode === 'live_api'
                ? dict.liveBadge
                : dataSourceMode === 'unknown'
                  ? dict.unknownBadge
                  : dict.snapshotBadge}
            </StatusBadge>
            <button
              type="button"
              onClick={() =>
                setDataSourceMode(
                  dataSourceMode === 'unknown'
                    ? 'synthetic_snapshot'
                    : 'unknown',
                )
              }
              className="rounded-full border border-border bg-surface px-2.5 py-1 text-[11px] font-medium text-primary-text hover:bg-surface-tint"
            >
              {dataSourceMode === 'unknown'
                ? dict.recoverUnknownBtn
                : dict.simulateUnknownBtn}
            </button>
          </div>
        )}
      </div>

      {/* Six Core Asset Classes Pills */}
      <div className="flex flex-wrap items-center gap-1.5 text-xs">
        <span className="mr-1 text-on-surface-muted">
          {dict.assetClassLabel}:
        </span>
        {SIX_ASSET_CLASSES.map((cls) => {
          const active = selectedAssetKind === cls.kind;
          return (
            <button
              key={cls.kind}
              type="button"
              onClick={() => onToggleAssetKind(cls.kind)}
              className={`inline-flex min-h-[30px] items-center gap-1 rounded-full border px-2.5 py-0.5 text-[11px] font-medium spring-transition ${
                active
                  ? 'border-primary bg-primary text-on-primary'
                  : 'border-border bg-surface-soft text-on-surface-muted hover:text-on-surface'
              }`}
            >
              <span>{locale === 'en' ? cls.labelEn : cls.labelZh}</span>
              <span className="opacity-75">
                ({cls.wave === 1 ? (locale === 'en' ? 'Wave 1' : '波 1') : locale === 'en' ? 'Wave 2 Gap' : '波 2 缺口'})
              </span>
            </button>
          );
        })}

        {hasFilters && (
          <button
            type="button"
            onClick={onResetAll}
            className="ml-auto rounded-full border border-border bg-surface px-2.5 py-0.5 text-[11px] font-medium text-primary-text hover:bg-surface-tint"
          >
            {dict.resetBtn}
          </button>
        )}
      </div>

      {/* Honest Wave 2 Explicit Gap Callout with Direct Link to /gap/ */}
      {isWave2ClassSelected && (
        <div className="flex flex-wrap items-center justify-between gap-3 rounded-md border border-warning/40 bg-warning-soft px-3.5 py-2.5 text-xs text-warning">
          <div>
            <div className="font-semibold">{dict.wave2BannerTitle}</div>
            <p className="mt-0.5 text-[11px] opacity-90">{dict.wave2BannerDesc}</p>
          </div>
          <Link
            href={wave2GapHref}
            className="inline-flex min-h-[36px] shrink-0 items-center rounded-full bg-primary px-4 text-xs font-medium text-on-primary hover:bg-primary-hover"
          >
            {dict.wave2RegisterCta}
          </Link>
        </div>
      )}
    </HairlineCard>
  );
}

export function GovernanceEmptyOrPaginationFooter({
  locale,
  totalFiltered,
  safePage,
  totalPages,
  onPageChange,
  onResetAll,
}: {
  readonly locale: Locale;
  readonly totalFiltered: number;
  readonly safePage: number;
  readonly totalPages: number;
  readonly onPageChange: (nextPage: number) => void;
  readonly onResetAll: () => void;
}): React.JSX.Element {
  const dict = pickLocale(GOVERNANCE_MESSAGES, locale).sharedFilter;

  if (totalFiltered === 0) {
    return (
      <HairlineCard tinted className="space-y-3 p-6 text-center">
        <h3 className="text-sm font-semibold text-on-surface">
          {dict.emptyTitle}
        </h3>
        <p className="mx-auto max-w-lg text-xs text-on-surface-muted">
          {dict.emptyDesc}
        </p>
        <div className="pt-1">
          <button
            type="button"
            onClick={onResetAll}
            className="inline-flex min-h-[40px] items-center rounded-full bg-primary px-5 text-xs font-medium text-on-primary hover:bg-primary-hover"
          >
            {dict.resetBtn}
          </button>
        </div>
      </HairlineCard>
    );
  }

  return (
    <nav
      aria-label={locale === 'en' ? 'Governance pagination' : '能力治理分页'}
      className="flex flex-wrap items-center justify-between gap-3 rounded-md border border-border bg-surface px-4 py-2.5 text-xs"
    >
      <div className="text-on-surface-muted tabular-nums">
        {dict.pagePrefix}{' '}
        <Numeric value={safePage} className="font-semibold text-on-surface" />{' '}
        {dict.pageMid} <Numeric value={totalPages} /> {dict.pageSuffix}{' '}
        <Numeric
          value={totalFiltered}
          className="font-semibold text-on-surface"
        />{' '}
        {dict.itemsUnit}
        <span className="ml-2 hidden sm:inline">({dict.pageSizeHint})</span>
      </div>
      <div className="flex items-center gap-2">
        <button
          type="button"
          disabled={safePage <= 1}
          onClick={() => onPageChange(safePage - 1)}
          className="inline-flex min-h-[34px] items-center rounded-full border border-border bg-surface-soft px-3.5 font-medium text-on-surface disabled:opacity-40"
        >
          {dict.prevBtn}
        </button>
        <button
          type="button"
          disabled={safePage >= totalPages}
          onClick={() => onPageChange(safePage + 1)}
          className="inline-flex min-h-[34px] items-center rounded-full border border-border bg-surface-soft px-3.5 font-medium text-on-surface disabled:opacity-40"
        >
          {dict.nextBtn}
        </button>
      </div>
    </nav>
  );
}
