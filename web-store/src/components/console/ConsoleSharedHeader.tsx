'use client';

import React, { useEffect, useState } from 'react';
import Link from 'next/link';
import { usePathname } from 'next/navigation';
import { localizeHref, pickLocale, type Locale } from '@/lib/i18n';
import {
  CANONICAL_ENTERPRISE_DISPLAY_EN,
  CANONICAL_ENTERPRISE_DISPLAY_ZH,
  type ConsoleBalancePresentation,
} from '@/lib/runtime-console-engine';
import { DEVICE_CONSOLE_MESSAGES } from '@/locales/device-console.messages';
import { ConsoleSubNav } from '@/components/shell/SubNavBars';
import { HairlineCard, StatusBadge } from '@/components/ui/Primitives';

export function ConsoleSharedHeader({
  locale,
  authenticated,
  balanceView,
  demoPreviewEnabled,
  onToggleDemoPreview,
}: {
  readonly locale: Locale;
  readonly authenticated: boolean;
  readonly balanceView: ConsoleBalancePresentation;
  readonly demoPreviewEnabled: boolean;
  readonly onToggleDemoPreview: () => void;
}): React.JSX.Element {
  const dict = pickLocale(DEVICE_CONSOLE_MESSAGES, locale).console;

  const profileOrgHref =
    locale === 'en'
      ? '/pages/profile-en.html#organization'
      : '/pages/profile.html#organization';
  const billingHref =
    locale === 'en'
      ? '/pages/billing-en.html#credits'
      : '/pages/billing.html#credits';
  const pathname = usePathname();
  const [queryAndHash, setQueryAndHash] = useState<{ search: string; hash: string }>({
    search: '',
    hash: '',
  });

  useEffect(() => {
    setQueryAndHash({
      search: window.location.search,
      hash: window.location.hash,
    });
  }, [pathname]);

  const rawPath = pathname || '/';
  const publicPath = rawPath.startsWith('/store')
    ? rawPath
    : `/store${rawPath.startsWith('/') ? rawPath : `/${rawPath}`}`;
  const authHref = `${
    locale === 'en' ? '/pages/auth-en.html' : '/pages/auth.html'
  }?return=${encodeURIComponent(`${publicPath}${queryAndHash.search}${queryAndHash.hash}`)}`;

  const displayedEntityBadge = demoPreviewEnabled
    ? locale === 'en'
      ? CANONICAL_ENTERPRISE_DISPLAY_EN
      : CANONICAL_ENTERPRISE_DISPLAY_ZH
    : locale === 'en'
      ? balanceView.entityBadgeEn
      : balanceView.entityBadgeZh;

  return (
    <div className="space-y-4">
      {/* Top Quick Return Bar to Sage Store Pillars */}
      <div className="flex flex-wrap items-center justify-between gap-2 rounded-lg border border-border bg-surface-soft px-4 py-2.5 text-xs">
        <div className="flex flex-wrap items-center gap-3">
          <span className="text-on-surface-muted">{dict.returnBarLabel}</span>
          <Link
            href={localizeHref('/', locale)}
            className="font-medium text-primary-text hover:underline"
          >
            {dict.returnDiscover}
          </Link>
          <span className="text-border">·</span>
          <Link
            href={localizeHref('/owned/', locale)}
            className="font-medium text-primary-text hover:underline"
          >
            {dict.returnOwned}
          </Link>
          <span className="text-border">·</span>
          <Link
            href={localizeHref('/remote/', locale)}
            className="font-medium text-primary-text hover:underline"
          >
            {dict.returnRemote}
          </Link>
        </div>

        <div className="flex flex-wrap items-center gap-3">
          <StatusBadge tone="primary">{displayedEntityBadge}</StatusBadge>
          <a
            href={profileOrgHref}
            className="font-medium text-on-surface-muted hover:text-on-surface"
          >
            {dict.profileOrgLink}
          </a>
          <a
            href={billingHref}
            className="font-medium text-on-surface-muted hover:text-on-surface"
          >
            {dict.billingCreditsLink}
          </a>
        </div>
      </div>

      <ConsoleSubNav locale={locale} />

      {/* Permanent Controlled Trial Credits Non-RMB Boundary Banner */}
      <div className="rounded-md border border-border bg-surface-tint px-4 py-3 text-xs leading-relaxed text-on-surface">
        {dict.nonRmbBoundaryTitle}
      </div>

      {/* Honest Unauthenticated Guest Empty State (Zero Fake Balances by Default) */}
      {!authenticated && (
        <HairlineCard className="flex flex-col justify-between gap-3 p-4 sm:flex-row sm:items-center">
          <div>
            <div className="text-xs font-semibold text-on-surface sm:text-sm">
              {dict.guestBannerTitle}
            </div>
            <p className="mt-1 text-xs text-on-surface-muted">
              {dict.guestBannerDesc}
            </p>
          </div>
          <div className="flex flex-wrap items-center gap-2">
            <button
              type="button"
              onClick={onToggleDemoPreview}
              className="min-h-[38px] rounded-full border border-border bg-surface-soft px-3.5 text-xs font-medium text-on-surface hover:bg-surface-tint"
            >
              {demoPreviewEnabled ? dict.demoToggleOff : dict.demoToggleOn}
            </button>
            <a
              href={authHref}
              className="inline-flex min-h-[38px] items-center rounded-full bg-primary px-4 text-xs font-medium text-on-primary hover:bg-primary-hover"
            >
              {dict.guestSignInCta}
            </a>
          </div>
        </HairlineCard>
      )}
    </div>
  );
}
