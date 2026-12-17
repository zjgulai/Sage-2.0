'use client';

import React from 'react';
import Link from 'next/link';
import { usePathname } from 'next/navigation';
import { localizeHref, pickLocale, type Locale } from '@/lib/i18n';
import { SHELL_MESSAGES } from '@/locales/shell.messages';
import { SegmentedControl } from '@/components/ui/Primitives';

function normalizeBareSubpath(pathname: string): string {
  let bare = pathname || '/';
  if (bare === '/en' || bare === '/en/') {
    bare = '/';
  } else if (bare.startsWith('/en/')) {
    bare = bare.slice('/en'.length);
  }
  if (bare !== '/' && !bare.endsWith('/')) {
    bare = `${bare}/`;
  }
  return bare;
}

export function TrialRemoteSubNav({
  locale,
}: {
  readonly locale: Locale;
}): React.JSX.Element {
  const dict = pickLocale(SHELL_MESSAGES, locale);
  const pathname = usePathname();
  const bare = normalizeBareSubpath(pathname);
  const activeKey = bare.startsWith('/trial/') ? 'trial' : 'remote';

  return (
    <div className="mb-6 flex items-center justify-between">
      <SegmentedControl
        ariaLabel={dict.trialRemoteTabs.ariaLabel}
        activeKey={activeKey}
        options={[
          {
            key: 'trial',
            label: dict.trialRemoteTabs.trial,
            href: localizeHref('/trial/', locale),
          },
          {
            key: 'remote',
            label: dict.trialRemoteTabs.remote,
            href: localizeHref('/remote/', locale),
          },
        ]}
      />
    </div>
  );
}

export function GovernanceSubNav({
  locale,
}: {
  readonly locale: Locale;
}): React.JSX.Element {
  const dict = pickLocale(SHELL_MESSAGES, locale);
  const pathname = usePathname();
  const bare = normalizeBareSubpath(pathname);

  const items = [
    { key: 'owned', path: '/owned/', label: dict.governanceTabs.owned },
    { key: 'access', path: '/access/', label: dict.governanceTabs.access },
    { key: 'entitlements', path: '/entitlements/', label: dict.governanceTabs.entitlements },
    { key: 'version', path: '/version/', label: dict.governanceTabs.version },
    { key: 'exit', path: '/exit/', label: dict.governanceTabs.exit },
  ] as const;

  return (
    <nav
      aria-label={dict.governanceTabs.ariaLabel}
      className="mb-6 flex items-center gap-1.5 overflow-x-auto rounded-xl border border-border bg-surface-soft p-1.5"
    >
      {items.map((item) => {
        const isActive = bare === item.path;
        return (
          <Link
            key={item.key}
            href={localizeHref(item.path, locale)}
            aria-current={isActive ? 'page' : undefined}
            className={`inline-flex min-h-[38px] shrink-0 items-center rounded-full px-3.5 py-1.5 text-xs font-medium spring-transition sm:text-sm ${
              isActive
                ? 'bg-primary text-on-primary shadow-apple-sm'
                : 'text-on-surface-muted hover:bg-surface hover:text-on-surface'
            }`}
          >
            {item.label}
          </Link>
        );
      })}
    </nav>
  );
}

export function ConsoleSubNav({
  locale,
}: {
  readonly locale: Locale;
}): React.JSX.Element {
  const dict = pickLocale(SHELL_MESSAGES, locale);
  const pathname = usePathname();
  const bare = normalizeBareSubpath(pathname);

  const items = [
    { key: 'overview', path: '/console/', label: dict.consoleTabs.overview },
    { key: 'runs', path: '/console/runs/', label: dict.consoleTabs.runs },
    { key: 'review', path: '/console/review/', label: dict.consoleTabs.review },
    { key: 'usage', path: '/console/usage/', label: dict.consoleTabs.usage },
    { key: 'keys', path: '/console/keys/', label: dict.consoleTabs.keys },
    { key: 'device', path: '/device/', label: dict.consoleTabs.device },
  ] as const;

  return (
    <nav
      aria-label={dict.consoleTabs.ariaLabel}
      className="mb-6 flex items-center gap-1.5 overflow-x-auto rounded-lg border border-border bg-surface-soft p-1.5"
    >
      {items.map((item) => {
        const isActive = bare === item.path;
        return (
          <Link
            key={item.key}
            href={localizeHref(item.path, locale)}
            aria-current={isActive ? 'page' : undefined}
            className={`inline-flex min-h-[36px] shrink-0 items-center rounded-md px-3 py-1.5 text-xs font-medium spring-transition sm:text-sm ${
              isActive
                ? 'bg-surface text-on-surface shadow-apple-sm'
                : 'text-on-surface-muted hover:text-on-surface'
            }`}
          >
            {item.label}
          </Link>
        );
      })}
    </nav>
  );
}
