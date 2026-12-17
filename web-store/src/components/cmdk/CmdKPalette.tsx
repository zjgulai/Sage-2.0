'use client';

import React, { useEffect, useMemo, useRef, useState } from 'react';
import Link from 'next/link';
import { useRouter } from 'next/navigation';
import { localizeHref, pickLocale, type Locale } from '@/lib/i18n';
import { STATIC_WORKFLOW_ITEMS } from '@/lib/static-slugs';
import { SHELL_MESSAGES } from '@/locales/shell.messages';
import { useShellUiStore } from '@/stores/useShellUiStore';

function isEditableElement(target: EventTarget | null): boolean {
  if (!(target instanceof HTMLElement)) {
    return false;
  }
  const tag = target.tagName;
  if (tag === 'INPUT' || tag === 'TEXTAREA' || tag === 'SELECT') {
    return true;
  }
  return target.isContentEditable;
}

export function CmdKPalette({ locale }: { readonly locale: Locale }): React.JSX.Element | null {
  const dict = pickLocale(SHELL_MESSAGES, locale);
  const router = useRouter();
  const isOpen = useShellUiStore((s) => s.isCmdKOpen);
  const openCmdK = useShellUiStore((s) => s.openCmdK);
  const closeCmdK = useShellUiStore((s) => s.closeCmdK);
  const toggleCmdK = useShellUiStore((s) => s.toggleCmdK);

  const [query, setQuery] = useState('');
  const inputRef = useRef<HTMLInputElement | null>(null);
  const previousFocusRef = useRef<HTMLElement | null>(null);

  useEffect(() => {
    function handleKeyDown(event: KeyboardEvent): void {
      if ((event.metaKey || event.ctrlKey) && event.key.toLowerCase() === 'k') {
        event.preventDefault();
        if (!useShellUiStore.getState().isCmdKOpen) {
          previousFocusRef.current =
            document.activeElement instanceof HTMLElement ? document.activeElement : null;
        }
        toggleCmdK();
        return;
      }
      if (
        event.key === '/' &&
        !event.metaKey &&
        !event.ctrlKey &&
        !event.altKey &&
        !useShellUiStore.getState().isCmdKOpen &&
        !isEditableElement(event.target)
      ) {
        event.preventDefault();
        previousFocusRef.current =
          document.activeElement instanceof HTMLElement ? document.activeElement : null;
        openCmdK();
        return;
      }
      if (event.key === 'Escape' && useShellUiStore.getState().isCmdKOpen) {
        event.preventDefault();
        closeCmdK();
      }
    }
    window.addEventListener('keydown', handleKeyDown);
    return () => window.removeEventListener('keydown', handleKeyDown);
  }, [closeCmdK, openCmdK, toggleCmdK]);

  useEffect(() => {
    if (isOpen) {
      setQuery('');
      window.requestAnimationFrame(() => {
        inputRef.current?.focus();
      });
    } else if (previousFocusRef.current) {
      previousFocusRef.current.focus();
      previousFocusRef.current = null;
    }
  }, [isOpen]);

  const pillarEntries = useMemo(
    () => [
      { label: dict.pillars.discover, href: localizeHref('/', locale) },
      { label: dict.pillars.trialRemote, href: localizeHref('/trial/', locale) },
      { label: dict.pillars.capabilities, href: localizeHref('/owned/', locale) },
      { label: dict.pillars.gap, href: localizeHref('/gap/', locale) },
      { label: dict.pillars.console, href: localizeHref('/console/', locale) },
    ],
    [dict, locale],
  );

  const normalizedQuery = query.trim().toLowerCase();

  const matchedWorkflows = useMemo(() => {
    if (!normalizedQuery) {
      return STATIC_WORKFLOW_ITEMS;
    }
    return STATIC_WORKFLOW_ITEMS.filter((item) => {
      const hay = `${item.slug} ${item.nameZh} ${item.nameEn} ${item.summaryZh} ${item.summaryEn} ${item.domainZh} ${item.domainEn}`.toLowerCase();
      return hay.includes(normalizedQuery);
    });
  }, [normalizedQuery]);

  const matchedPillars = useMemo(() => {
    if (!normalizedQuery) {
      return pillarEntries;
    }
    return pillarEntries.filter((p) => p.label.toLowerCase().includes(normalizedQuery));
  }, [normalizedQuery, pillarEntries]);

  if (!isOpen) {
    return null;
  }

  const gapFallbackHref = `${localizeHref('/gap/', locale)}?q=${encodeURIComponent(query.trim())}`;
  const hasMatches = matchedWorkflows.length > 0 || matchedPillars.length > 0;

  return (
    <div
      role="dialog"
      aria-modal="true"
      aria-label={dict.cmdkButtonLabel}
      className="fixed inset-0 z-50 flex items-start justify-center bg-on-surface/30 px-4 pt-16 sm:pt-24"
      onClick={(e) => {
        if (e.target === e.currentTarget) {
          closeCmdK();
        }
      }}
    >
      <div className="w-full max-w-2xl overflow-hidden rounded-lg border border-border bg-surface shadow-apple-sheet">
        <div className="flex items-center gap-3 border-b border-border px-4 py-3">
          <span className="font-mono text-xs text-on-surface-muted" aria-hidden="true">
            ⌘K
          </span>
          <input
            ref={inputRef}
            type="search"
            value={query}
            onChange={(e) => setQuery(e.target.value)}
            onKeyDown={(e) => {
              if (e.key === 'Enter' && !hasMatches && query.trim()) {
                closeCmdK();
                router.push(gapFallbackHref);
              }
            }}
            placeholder={dict.cmdkPlaceholder}
            className="w-full bg-transparent text-sm text-on-surface placeholder:text-on-surface-muted focus:outline-none"
          />
          <button
            type="button"
            onClick={closeCmdK}
            className="shrink-0 rounded border border-border bg-surface-soft px-2 py-1 text-xs text-on-surface-muted hover:text-on-surface"
          >
            {dict.cmdkCloseHint}
          </button>
        </div>

        <div className="max-h-[65vh] overflow-y-auto p-3">
          {!normalizedQuery && (
            <div className="mb-3">
              <div className="px-2 pb-1.5 text-xs font-medium text-on-surface-muted">
                {dict.cmdkSectionPresets}
              </div>
              <div className="flex flex-wrap gap-1.5 px-2">
                {dict.presets.map((preset) => (
                  <Link
                    key={preset.query}
                    href={preset.target}
                    onClick={closeCmdK}
                    className="rounded-full border border-border bg-surface-soft px-3 py-1 text-xs text-on-surface hover:bg-surface-tint hover:text-primary-text"
                  >
                    {preset.query}
                  </Link>
                ))}
              </div>
            </div>
          )}

          {matchedPillars.length > 0 && (
            <div className="mb-3">
              <div className="px-2 pb-1 text-xs font-medium text-on-surface-muted">
                {dict.cmdkSectionPillars}
              </div>
              <div className="grid grid-cols-1 gap-1 sm:grid-cols-2">
                {matchedPillars.map((entry) => (
                  <Link
                    key={entry.href}
                    href={entry.href}
                    onClick={closeCmdK}
                    className="flex min-h-[40px] items-center justify-between rounded px-3 py-2 text-sm text-on-surface hover:bg-surface-soft"
                  >
                    <span>{entry.label}</span>
                    <span className="font-mono text-xs text-on-surface-muted">→</span>
                  </Link>
                ))}
              </div>
            </div>
          )}

          {matchedWorkflows.length > 0 && (
            <div>
              <div className="px-2 pb-1 text-xs font-medium text-on-surface-muted">
                {dict.cmdkSectionWorkflows}
              </div>
              <ul className="space-y-1">
                {matchedWorkflows.map((wf) => (
                  <li key={wf.slug}>
                    <Link
                      href={localizeHref(`/detail/${wf.slug}/`, locale)}
                      onClick={closeCmdK}
                      className="flex items-start justify-between gap-3 rounded px-3 py-2 hover:bg-surface-soft"
                    >
                      <div>
                        <div className="text-sm font-medium text-on-surface">
                          {locale === 'en' ? wf.nameEn : wf.nameZh}
                        </div>
                        <div className="text-xs text-on-surface-muted">
                          {locale === 'en' ? wf.summaryEn : wf.summaryZh}
                        </div>
                      </div>
                      <span className="shrink-0 rounded-full bg-surface-tint px-2 py-0.5 text-xs text-primary-text tabular-nums">
                        {wf.unitPriceCredits} credits
                      </span>
                    </Link>
                  </li>
                ))}
              </ul>
            </div>
          )}

          {!hasMatches && query.trim().length > 0 && (
            <div className="rounded-md border border-border bg-surface-soft p-4">
              <p className="text-sm text-on-surface">
                {dict.cmdkEmptyPrefix} “{query.trim()}”
              </p>
              <Link
                href={gapFallbackHref}
                onClick={closeCmdK}
                className="mt-3 inline-flex min-h-[40px] items-center rounded-full bg-primary px-4 py-2 text-xs font-medium text-on-primary hover:bg-primary-hover"
              >
                {dict.cmdkEmptyAction} →
              </Link>
            </div>
          )}
        </div>
      </div>
    </div>
  );
}
