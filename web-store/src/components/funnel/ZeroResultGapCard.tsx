'use client';

import React from 'react';
import Link from 'next/link';
import { matchWave2ReserveSpec } from '@/lib/catalog-data';
import { localizeHref, pickLocale, type Locale } from '@/lib/i18n';
import { DISCOVER_MESSAGES } from '@/locales/discover.messages';
import { HairlineCard, StatusBadge } from '@/components/ui/Primitives';

export function ZeroResultGapCard({
  locale,
  query,
  selectedBizDomainId,
  onResetFilters,
}: {
  readonly locale: Locale;
  readonly query: string;
  readonly selectedBizDomainId: number | null;
  readonly onResetFilters: () => void;
}): React.JSX.Element {
  const dict = pickLocale(DISCOVER_MESSAGES, locale).zeroResult;
  const trimmedQuery = query.trim();
  const reserveSpec = matchWave2ReserveSpec(trimmedQuery);

  const gapParams = new URLSearchParams();
  if (trimmedQuery) {
    gapParams.set('q', trimmedQuery);
  }
  gapParams.set(
    'biz_domain',
    String(selectedBizDomainId ?? reserveSpec.bizDomainId),
  );
  gapParams.set('asset_kind', reserveSpec.assetKind);

  const gapHref = `${localizeHref('/gap/', locale)}?${gapParams.toString()}`;

  return (
    <HairlineCard
      tinted
      data-zero-result-gap-card="true"
      className="space-y-4 p-5 sm:p-6"
    >
      <div className="flex flex-wrap items-center justify-between gap-2">
        <StatusBadge tone="warning">{dict.badge}</StatusBadge>
        <span className="text-xs text-on-surface-muted">
          {dict.reserveMatchedTitle}
        </span>
      </div>

      <div>
        <h2 className="text-base font-semibold text-on-surface sm:text-lg">
          {trimmedQuery
            ? `${dict.headingPrefix}「${trimmedQuery}」`
            : dict.headingFallback}
        </h2>
      </div>

      {/* Matched Wave 2 Planned Reserve Spec Card */}
      <div className="rounded-md border border-border bg-surface p-4">
        <div className="text-sm font-semibold text-on-surface">
          {locale === 'en' ? reserveSpec.titleEn : reserveSpec.titleZh}
        </div>
        <p className="mt-1.5 text-xs leading-relaxed text-on-surface-muted">
          {locale === 'en' ? reserveSpec.summaryEn : reserveSpec.summaryZh}
        </p>
        <p className="mt-2 rounded bg-surface-soft px-3 py-1.5 text-[11px] text-on-surface-muted">
          {locale === 'en'
            ? reserveSpec.boundaryNoteEn
            : reserveSpec.boundaryNoteZh}
        </p>
      </div>

      <div className="flex flex-wrap items-center gap-3">
        <Link
          href={gapHref}
          className="inline-flex min-h-[44px] items-center justify-center rounded-full bg-primary px-5 text-xs font-medium text-on-primary hover:bg-primary-hover sm:text-sm"
        >
          {trimmedQuery
            ? `${dict.registerCtaPrefix}${trimmedQuery}${dict.registerCtaSuffix}`
            : dict.registerCtaGeneric}
        </Link>
        <button
          type="button"
          onClick={onResetFilters}
          className="inline-flex min-h-[44px] items-center justify-center rounded-full border border-border bg-surface px-4 text-xs font-medium text-on-surface hover:bg-surface-soft"
        >
          {dict.relaxFiltersBtn}
        </button>
      </div>
    </HairlineCard>
  );
}
