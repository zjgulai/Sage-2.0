'use client';

import React from 'react';
import Link from 'next/link';
import { pickLocale, type Locale } from '@/lib/i18n';
import {
  ROUTES_MESSAGES,
  type RoutePageKey,
  type RouteSectionSpec,
} from '@/locales/routes.messages';
import { CapabilityDetailView } from '@/components/catalog/CapabilityDetailView';
import { DiscoverCatalogView } from '@/components/catalog/DiscoverCatalogView';
import {
  ConsoleSubNav,
  TrialRemoteSubNav,
} from '@/components/shell/SubNavBars';
import { ThumbZoneActionBar } from '@/components/shell/ThumbZoneActionBar';
import { Numeric } from '@/components/ui/Numeric';
import { HairlineCard, StatusBadge } from '@/components/ui/Primitives';

export function DiscoverPageView({
  locale,
}: {
  readonly locale: Locale;
}): React.JSX.Element {
  return <DiscoverCatalogView locale={locale} />;
}

export function StaticSlugDetailPageView({
  locale,
  slug,
}: {
  readonly locale: Locale;
  readonly slug: string;
}): React.JSX.Element {
  return <CapabilityDetailView locale={locale} staticSlug={slug} />;
}

export function QueryDetailPageView({
  locale,
}: {
  readonly locale: Locale;
}): React.JSX.Element {
  return <CapabilityDetailView locale={locale} />;
}

export function StandardRouteSkeletonView({
  locale,
  pageKey,
  subNavKind,
}: {
  readonly locale: Locale;
  readonly pageKey: RoutePageKey;
  readonly subNavKind?: 'trialRemote' | 'console' | 'none';
}): React.JSX.Element {
  const spec: RouteSectionSpec = pickLocale(ROUTES_MESSAGES, locale).pages[pageKey];

  return (
    <div>
      {subNavKind === 'trialRemote' && <TrialRemoteSubNav locale={locale} />}
      {subNavKind === 'console' && <ConsoleSubNav locale={locale} />}

      <div className="space-y-6">
        <HairlineCard elevated className="p-6 sm:p-8">
          <StatusBadge tone="primary">{spec.badge}</StatusBadge>
          <h1 className="mt-3 text-2xl font-semibold tracking-tight text-on-surface sm:text-3xl">
            {spec.title}
          </h1>
          <p className="mt-2 max-w-3xl text-sm leading-relaxed text-on-surface-muted sm:text-base">
            {spec.subtitle}
          </p>

          <div className="mt-6 grid grid-cols-1 gap-3 sm:grid-cols-3">
            {spec.metrics.map((metric) => (
              <div
                key={metric.label}
                className="rounded-md border border-border bg-surface-soft px-4 py-3"
              >
                <div className="text-xs text-on-surface-muted">{metric.label}</div>
                <div className="mt-1 text-base font-semibold text-on-surface tabular-nums">
                  <Numeric value={metric.value} />
                </div>
              </div>
            ))}
          </div>

          {(spec.primaryCta || spec.secondaryCta) && (
            <div className="mt-6 flex flex-wrap items-center gap-3">
              {spec.primaryCta && (
                <Link
                  href={spec.primaryCta.path}
                  className="inline-flex min-h-[44px] items-center rounded-full bg-primary px-5 text-xs font-medium text-on-primary hover:bg-primary-hover sm:text-sm"
                >
                  {spec.primaryCta.label}
                </Link>
              )}
              {spec.secondaryCta && (
                <Link
                  href={spec.secondaryCta.path}
                  className="inline-flex min-h-[44px] items-center rounded-full border border-border bg-surface px-5 text-xs font-medium text-on-surface hover:bg-surface-soft sm:text-sm"
                >
                  {spec.secondaryCta.label}
                </Link>
              )}
            </div>
          )}
        </HairlineCard>

        <div className="grid grid-cols-1 gap-4 md:grid-cols-2 lg:grid-cols-3">
          {spec.cards.map((card) => (
            <HairlineCard key={card.title} className="flex flex-col justify-between p-5">
              <div>
                <div className="flex items-center justify-between gap-2">
                  <h2 className="text-sm font-semibold text-on-surface sm:text-base">
                    {card.title}
                  </h2>
                  <StatusBadge tone="neutral">{card.status}</StatusBadge>
                </div>
                <p className="mt-2 text-xs leading-relaxed text-on-surface-muted sm:text-sm">
                  {card.summary}
                </p>
              </div>
            </HairlineCard>
          ))}
        </div>
      </div>

      {spec.mobileThumbSummary && spec.primaryCta && (
        <ThumbZoneActionBar
          summaryLabel={spec.mobileThumbSummary}
          primaryLabel={spec.primaryCta.label}
          primaryHref={spec.primaryCta.path}
          {...(spec.secondaryCta
            ? {
                secondaryLabel: spec.secondaryCta.label,
                secondaryHref: spec.secondaryCta.path,
              }
            : {})}
        />
      )}
    </div>
  );
}
