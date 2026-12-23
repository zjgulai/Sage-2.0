'use client';

import React, { useEffect, useRef, useState } from 'react';
import Link from 'next/link';
import { usePathname } from 'next/navigation';
import { InspectorSlot } from '@sage/inspector-slot';
import { refreshAuthSession } from '@/lib/api-client';
import {
  localizeHref,
  pickLocale,
  switchLocaleHref,
  type Locale,
} from '@/lib/i18n';
import { SHELL_MESSAGES } from '@/locales/shell.messages';
import { CmdKPalette } from '@/components/cmdk/CmdKPalette';
import { LegalIcpFooter } from '@/components/shell/LegalIcpFooter';
import { useSessionAccountStore } from '@/stores/useSessionAccountStore';
import { applyThemeToDom, useShellUiStore } from '@/stores/useShellUiStore';

type PillarKey = 'discover' | 'trialRemote' | 'capabilities' | 'gap' | 'console';

function resolveActivePillar(pathname: string): PillarKey {
  let bare = pathname || '/';
  if (bare === '/en' || bare === '/en/') {
    bare = '/';
  } else if (bare.startsWith('/en/')) {
    bare = bare.slice('/en'.length);
  }

  if (
    bare.startsWith('/trial') ||
    bare.startsWith('/remote') ||
    bare.startsWith('/run') ||
    bare.startsWith('/confirm')
  ) {
    return 'trialRemote';
  }
  if (
    bare.startsWith('/owned') ||
    bare.startsWith('/access') ||
    bare.startsWith('/entitlements') ||
    bare.startsWith('/version') ||
    bare.startsWith('/exit')
  ) {
    return 'capabilities';
  }
  if (bare.startsWith('/gap')) {
    return 'gap';
  }
  if (bare.startsWith('/console') || bare.startsWith('/device')) {
    return 'console';
  }
  return 'discover';
}

export function StoreShell({
  locale,
  subHeader,
  children,
}: {
  readonly locale: Locale;
  readonly subHeader?: React.ReactNode;
  readonly children: React.ReactNode;
}): React.JSX.Element {
  const dict = pickLocale(SHELL_MESSAGES, locale);
  const pathname = usePathname();
  const activePillar = resolveActivePillar(pathname);

  const openCmdK = useShellUiStore((s) => s.openCmdK);
  const isMobileDrawerOpen = useShellUiStore((s) => s.isMobileDrawerOpen);
  const setMobileDrawerOpen = useShellUiStore((s) => s.setMobileDrawerOpen);
  const theme = useShellUiStore((s) => s.theme);
  const setTheme = useShellUiStore((s) => s.setTheme);

  const authenticated = useSessionAccountStore((s) => s.authenticated);
  const userDisplayName = useSessionAccountStore((s) => s.userDisplayName);
  const accountChangedAlert = useSessionAccountStore((s) => s.accountChangedAlert);
  const dismissAccountChangedAlert = useSessionAccountStore(
    (s) => s.dismissAccountChangedAlert,
  );

  const [queryAndHash, setQueryAndHash] = useState<{ search: string; hash: string }>({
    search: '',
    hash: '',
  });
  const [productMenuOpen, setProductMenuOpen] = useState(false);

  const drawerToggleRef = useRef<HTMLButtonElement | null>(null);
  const firstDrawerFocusRef = useRef<HTMLAnchorElement | null>(null);

  useEffect(() => {
    document.documentElement.lang = locale === 'en' ? 'en' : 'zh-CN';
  }, [locale]);

  useEffect(() => {
    setQueryAndHash({
      search: window.location.search,
      hash: window.location.hash,
    });
  }, [pathname]);

  useEffect(() => {
    try {
      const saved = window.localStorage.getItem('sage-store-theme');
      if (saved === 'light' || saved === 'dark' || saved === 'system') {
        setTheme(saved);
      } else {
        applyThemeToDom('system');
      }
    } catch {
      applyThemeToDom('system');
    }
    void refreshAuthSession();
  }, [setTheme]);

  useEffect(() => {
    if (!isMobileDrawerOpen) {
      return;
    }
    window.requestAnimationFrame(() => {
      firstDrawerFocusRef.current?.focus();
    });
    const onKey = (e: KeyboardEvent): void => {
      if (e.key === 'Escape') {
        e.preventDefault();
        setMobileDrawerOpen(false);
        drawerToggleRef.current?.focus();
      }
    };
    window.addEventListener('keydown', onKey);
    return () => window.removeEventListener('keydown', onKey);
  }, [isMobileDrawerOpen, setMobileDrawerOpen]);

  const pillars: readonly { key: PillarKey; label: string; href: string }[] = [
    { key: 'discover', label: dict.pillars.discover, href: localizeHref('/', locale) },
    {
      key: 'trialRemote',
      label: dict.pillars.trialRemote,
      href: localizeHref('/trial/', locale),
    },
    {
      key: 'capabilities',
      label: dict.pillars.capabilities,
      href: localizeHref('/owned/', locale),
    },
    { key: 'gap', label: dict.pillars.gap, href: localizeHref('/gap/', locale) },
    {
      key: 'console',
      label: dict.pillars.console,
      href: localizeHref('/console/', locale),
    },
  ];

  const targetLocale: Locale = locale === 'en' ? 'zh' : 'en';
  const langSwitchHref = switchLocaleHref(
    pathname,
    targetLocale,
    queryAndHash.search,
    queryAndHash.hash,
  );
  const rawPath = pathname || '/';
  const publicPath = rawPath.startsWith('/store')
    ? rawPath
    : `/store${rawPath.startsWith('/') ? rawPath : `/${rawPath}`}`;
  const authReturn = `${publicPath}${queryAndHash.search}${queryAndHash.hash}`;
  const authHref = `${
    locale === 'en' ? '/pages/auth-en.html' : '/pages/auth.html'
  }?return=${encodeURIComponent(authReturn)}`;

  return (
    <div
      lang={locale === 'en' ? 'en' : 'zh-CN'}
      className="flex min-h-dvh flex-col bg-surface text-on-surface"
    >
      <InspectorSlot />

      <header className="liquid-glass-header sticky top-0 z-30">
        <div className="mx-auto flex h-14 max-w-[1360px] items-center justify-between gap-3 px-4 sm:px-10 md:h-16 lg:px-14">
          {/* Brand + Product Switcher */}
          <div className="relative flex items-center gap-2.5">
            <Link
              href={localizeHref('/', locale)}
              className="inline-flex items-center gap-2 rounded-md py-1 pr-1 text-sm font-semibold tracking-tight text-on-surface"
            >
              <span className="inline-flex h-7 w-7 items-center justify-center rounded-md bg-primary text-xs font-bold text-on-primary">
                S
              </span>
              <span>Sage</span>
              <span className="rounded-full border border-border bg-surface-soft px-2 py-0.5 text-xs font-medium text-on-surface-muted">
                {dict.brandSubtitle}
              </span>
            </Link>

            <button
              type="button"
              aria-label={dict.productSwitcherLabel}
              aria-expanded={productMenuOpen}
              onClick={() => setProductMenuOpen((prev) => !prev)}
              className="sage-product-toggle hidden h-7 w-7 items-center justify-center rounded-full border border-border bg-surface-soft text-xs text-on-surface-muted hover:text-on-surface sm:inline-flex"
            >
              ▾
            </button>

            {productMenuOpen && (
              <div className="absolute left-0 top-12 z-40 w-64 rounded-md border border-border bg-surface p-1.5 shadow-apple-md">
                <a
                  href={dict.footer.mainSiteHref}
                  className="block rounded px-3 py-2 text-xs text-on-surface hover:bg-surface-soft"
                >
                  {dict.productSageSite}
                </a>
                <Link
                  href={localizeHref('/', locale)}
                  onClick={() => setProductMenuOpen(false)}
                  className="block rounded bg-surface-tint px-3 py-2 text-xs font-medium text-primary-text"
                >
                  {dict.productSageStore}
                </Link>
              </div>
            )}
          </div>

          {/* 5 Primary Pillars (Desktop >= 1180px / xl) */}
          <nav
            aria-label="Primary Store Navigation"
            className="hidden items-center gap-1 xl:flex"
          >
            {pillars.map((pillar) => {
              const isActive = activePillar === pillar.key;
              return (
                <Link
                  key={pillar.key}
                  href={pillar.href}
                  aria-current={isActive ? 'page' : undefined}
                  className={`inline-flex min-h-[36px] items-center rounded-full px-3.5 py-1.5 text-sm font-medium spring-transition ${
                    isActive
                      ? 'bg-surface-tint text-primary-text'
                      : 'text-on-surface-muted hover:bg-surface-soft hover:text-on-surface'
                  }`}
                >
                  {pillar.label}
                </Link>
              );
            })}
          </nav>

          {/* Right Controls: Cmd+K, Language, Theme, Account, Mobile Drawer Toggle */}
          <div className="flex items-center gap-2">
            <button
              type="button"
              onClick={openCmdK}
              aria-label={dict.cmdkButtonLabel}
              className="inline-flex min-h-[36px] items-center gap-2 rounded-full border border-border bg-surface-soft px-3 py-1 text-xs text-on-surface-muted hover:border-primary hover:text-on-surface"
            >
              <span>{dict.cmdkButtonLabel}</span>
              <kbd className="rounded border border-border bg-surface px-1.5 py-0.5 font-mono text-[11px] tabular-nums">
                ⌘K
              </kbd>
            </button>

            <Link
              href={langSwitchHref}
              aria-label={dict.langSwitchLabel}
              className="sage-language-toggle inline-flex min-h-[36px] items-center rounded-full border border-border bg-surface px-2.5 py-1 text-xs font-medium text-on-surface hover:bg-surface-soft"
            >
              {locale === 'en' ? '中文' : 'EN'}
            </Link>

            <button
              type="button"
              aria-label={dict.themeToggleLabel}
              onClick={() => setTheme(theme === 'dark' ? 'light' : 'dark')}
              className="hidden min-h-[36px] items-center rounded-full border border-border bg-surface px-2.5 py-1 text-xs text-on-surface-muted hover:text-on-surface sm:inline-flex"
            >
              {theme === 'dark' ? dict.themeLight : dict.themeDark}
            </button>

            {authenticated && userDisplayName ? (
              <span className="hidden rounded-full bg-surface-tint px-3 py-1 text-xs font-medium text-primary-text lg:inline-flex">
                {userDisplayName}
              </span>
            ) : (
              <a
                href={authHref}
                className="hidden min-h-[36px] items-center rounded-full bg-primary px-3.5 py-1 text-xs font-medium text-on-primary hover:bg-primary-hover lg:inline-flex"
              >
                {dict.accountSignIn}
              </a>
            )}

            <button
              ref={drawerToggleRef}
              type="button"
              aria-expanded={isMobileDrawerOpen}
              aria-label={
                isMobileDrawerOpen ? dict.mobileMenuClose : dict.mobileMenuOpen
              }
              onClick={() => setMobileDrawerOpen(!isMobileDrawerOpen)}
              className="menu-toggle inline-flex min-h-[44px] min-w-[44px] items-center justify-center rounded-full border border-border bg-surface text-sm text-on-surface xl:hidden"
            >
              {isMobileDrawerOpen ? '✕' : '☰'}
            </button>
          </div>
        </div>

        {/* 390px / <=1180px Responsive Drawer */}
        {isMobileDrawerOpen && (
          <div className="mobile-nav border-t border-border bg-surface px-4 py-4 shadow-apple-sheet xl:hidden">
            <div className="mx-auto max-w-[1360px] space-y-3">
              <div className="rounded-md border border-border bg-surface-soft p-2.5">
                <a
                  ref={firstDrawerFocusRef}
                  href={dict.footer.mainSiteHref}
                  className="sage-product-toggle flex min-h-[44px] items-center justify-between rounded px-2 text-xs font-medium text-on-surface hover:bg-surface"
                >
                  <span>{dict.productSageSite}</span>
                  <span>↗</span>
                </a>
              </div>

              <nav className="grid grid-cols-1 gap-1" aria-label="Mobile Pillars">
                {pillars.map((pillar) => {
                  const isActive = activePillar === pillar.key;
                  return (
                    <Link
                      key={pillar.key}
                      href={pillar.href}
                      onClick={() => setMobileDrawerOpen(false)}
                      className={`flex min-h-[44px] items-center justify-between rounded-md px-3 text-sm font-medium ${
                        isActive
                          ? 'bg-surface-tint text-primary-text'
                          : 'text-on-surface hover:bg-surface-soft'
                      }`}
                    >
                      <span>{pillar.label}</span>
                      <span className="font-mono text-xs text-on-surface-muted">→</span>
                    </Link>
                  );
                })}
              </nav>

              <div className="flex flex-wrap items-center justify-between gap-2 border-t border-border pt-3">
                <button
                  type="button"
                  onClick={() => setTheme(theme === 'dark' ? 'light' : 'dark')}
                  className="inline-flex min-h-[44px] items-center rounded-full border border-border bg-surface-soft px-4 text-xs font-medium text-on-surface"
                >
                  {theme === 'dark' ? dict.themeLight : dict.themeDark}
                </button>
                <a
                  href={authHref}
                  className="inline-flex min-h-[44px] items-center rounded-full bg-primary px-4 text-xs font-medium text-on-primary"
                >
                  {authenticated && userDisplayName
                    ? userDisplayName
                    : dict.accountSignIn}
                </a>
              </div>
            </div>
          </div>
        )}
      </header>

      {accountChangedAlert && (
        <div
          role="alert"
          className="border-b border-border bg-warning-soft px-4 py-2.5 text-xs text-warning"
        >
          <div className="mx-auto flex max-w-[1360px] items-center justify-between gap-3 sm:px-10 lg:px-14">
            <span>{dict.accountChangedNotice}</span>
            <button
              type="button"
              onClick={dismissAccountChangedAlert}
              className="shrink-0 underline"
            >
              OK
            </button>
          </div>
        </div>
      )}

      {subHeader}

      <main className="mx-auto w-full max-w-[1360px] flex-1 px-4 py-8 pb-24 sm:px-10 md:pb-12 lg:px-14">
        {children}
      </main>

      <LegalIcpFooter locale={locale} />
      <CmdKPalette locale={locale} />
    </div>
  );
}
