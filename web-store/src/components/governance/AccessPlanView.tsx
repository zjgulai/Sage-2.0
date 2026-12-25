'use client';

import React, { Suspense, useEffect, useRef, useState } from 'react';
import Link from 'next/link';
import { useSearchParams } from 'next/navigation';
import { storeFetchJson } from '@/lib/api-client';
import {
  extractHistoricalAccessPlans,
  mapCatalogToAccessCandidates,
  receiptStateTone,
  resolveAccessPlanDeltaView,
  resolvePlanReceiptState,
} from '@/lib/access-plan-live';
import { fetchCatalogWithFallback } from '@/lib/catalog-data';
import {
  SYNTHETIC_ACCESS_PLAN_CANDIDATES,
  type AccessPlanCandidateRecord,
} from '@/lib/governance-data';
import { aggregateHostAccessReceipt } from '@/lib/governance-engine';
import {
  mapAccessPlanReceiptItems,
  parseAccessPlanUrlPrefill,
  type IssuedAccessPlanSnapshot,
} from '@/lib/store-governance-mappers';
import { describeStoreError } from '@/lib/store-http';
import { localizeHref, pickLocale, type Locale } from '@/lib/i18n';
import { GOVERNANCE_MESSAGES } from '@/locales/governance.messages';
import {
  GovernanceEmptyOrPaginationFooter,
  GovernanceFilterBar,
  useGovernanceFilteredPagination,
} from '@/components/governance/GovernanceFilterShell';
import { CreditsAmount, Numeric } from '@/components/ui/Numeric';
import { AppleSwitch, HairlineCard, SegmentedControl, StatusBadge } from '@/components/ui/Primitives';
import { useGovernanceCenterStore, type AccessCarrierPath } from '@/stores/useGovernanceCenterStore';
import { useShellUiStore } from '@/stores/useShellUiStore';

function AccessPlanInner({ locale }: { readonly locale: Locale }): React.JSX.Element {
  const dict = pickLocale(GOVERNANCE_MESSAGES, locale).access;
  const searchParams = useSearchParams();

  const carrierPath = useGovernanceCenterStore((s) => s.carrierPath);
  const selectedAccessSlug = useGovernanceCenterStore((s) => s.selectedAccessSlug);
  const upgradeTargetVersion = useGovernanceCenterStore((s) => s.upgradeTargetVersion);
  const issuedPlan = useGovernanceCenterStore((s) => s.issuedPlan);
  const controlledFallbackOpen = useGovernanceCenterStore((s) => s.controlledFallbackOpen);
  const retainSafeComponents = useGovernanceCenterStore((s) => s.retainSafeComponents);
  const accessPlanPending = useGovernanceCenterStore((s) => s.accessPlanPending);
  const accessPlanError = useGovernanceCenterStore((s) => s.accessPlanError);
  const receiptPolling = useGovernanceCenterStore((s) => s.receiptPolling);
  const receiptError = useGovernanceCenterStore((s) => s.receiptError);

  const setCarrierPath = useGovernanceCenterStore((s) => s.setCarrierPath);
  const selectAccessCandidate = useGovernanceCenterStore((s) => s.selectAccessCandidate);
  const issueSignedAccessPlan = useGovernanceCenterStore((s) => s.issueSignedAccessPlan);
  const pollAccessPlanReceipt = useGovernanceCenterStore((s) => s.pollAccessPlanReceipt);
  const setControlledFallbackOpen = useGovernanceCenterStore((s) => s.setControlledFallbackOpen);
  const setRetainSafeComponents = useGovernanceCenterStore((s) => s.setRetainSafeComponents);
  const returnToAdjustAccessPlan = useGovernanceCenterStore((s) => s.returnToAdjustAccessPlan);
  const setMobileBarHeight = useShellUiStore((s) => s.setMobileActionBarHeight);

  const [candidates, setCandidates] = useState<readonly AccessPlanCandidateRecord[]>(SYNTHETIC_ACCESS_PLAN_CANDIDATES);
  const [historicalPlans, setHistoricalPlans] = useState<readonly IssuedAccessPlanSnapshot[]>([]);
  const [selectedHistoricalPlan, setSelectedHistoricalPlan] = useState<IssuedAccessPlanSnapshot | null>(null);
  const [copyFeedback, setCopyFeedback] = useState<'code' | 'json' | null>(null);
  const [copyError, setCopyError] = useState<string | null>(null);
  const mobileBarRef = useRef<HTMLDivElement | null>(null);
  const fallbackTimerRef = useRef<number | null>(null);
  const fallbackListenerCleanupRef = useRef<(() => void) | null>(null);

  useEffect(() => {
    return () => {
      if (fallbackTimerRef.current !== null) {
        window.clearTimeout(fallbackTimerRef.current);
        fallbackTimerRef.current = null;
      }
      fallbackListenerCleanupRef.current?.();
    };
  }, []);

  useEffect(() => {
    let active = true;
    void fetchCatalogWithFallback(locale)
      .then((res) => {
        if (active && res.items.length > 0) {
          setCandidates(mapCatalogToAccessCandidates(res.items, SYNTHETIC_ACCESS_PLAN_CANDIDATES));
        }
      })
      .catch(() => { /* Offline retains baseline candidates. */ });
    void storeFetchJson<unknown>('/api/store/v1/access-plans', { method: 'GET', timeoutMs: 4_000 })
      .then((raw) => {
        if (active) setHistoricalPlans(extractHistoricalAccessPlans(raw));
      })
      .catch(() => { /* Offline/unauthenticated keeps empty history. */ });
    return () => { active = false; };
  }, [locale]);

  useEffect(() => {
    const prefill = parseAccessPlanUrlPrefill(searchParams);
    if (prefill.slug && candidates.some((c) => c.slug === prefill.slug)) {
      selectAccessCandidate(prefill.slug, prefill.upgradeTo, {
        planKind: prefill.planKind,
        supersedesPlanCode: prefill.supersedesPlanCode,
      });
    }
  }, [searchParams, candidates, selectAccessCandidate]);

  useEffect(() => {
    const node = mobileBarRef.current;
    if (!node) return;
    const sync = (): void => setMobileBarHeight(node.getBoundingClientRect().height);
    sync();
    window.addEventListener('resize', sync);
    return () => {
      window.removeEventListener('resize', sync);
      setMobileBarHeight(0);
    };
  }, [setMobileBarHeight]);

  const fp = useGovernanceFilteredPagination(candidates);
  const activeCandidate: AccessPlanCandidateRecord =
    candidates.find((c) => c.slug === selectedAccessSlug) ?? candidates[0]!;
  const displayedPlan = issuedPlan ?? selectedHistoricalPlan;
  const targetVersion = upgradeTargetVersion ?? activeCandidate.currentVersion;
  const deltaView = resolveAccessPlanDeltaView(activeCandidate, displayedPlan, locale);
  const receiptItems = mapAccessPlanReceiptItems(displayedPlan);
  const aggregatedReceipt = aggregateHostAccessReceipt(receiptItems, retainSafeComponents);
  const activePlanCode = displayedPlan?.planCode ?? null;
  const receiptFinal =
    displayedPlan?.latestReceipt != null && displayedPlan.latestReceipt.overallState !== 'pending';

  useEffect(() => {
    if (!activePlanCode || receiptFinal) return;
    let cancelled = false;
    let attempts = 0;
    const timer = globalThis.setInterval(() => {
      if (cancelled) return;
      attempts += 1;
      if (attempts > 12) { globalThis.clearInterval(timer); return; }
      void pollAccessPlanReceipt(activePlanCode).then((snap) => {
        if (snap?.latestReceipt && snap.latestReceipt.overallState !== 'pending') {
          globalThis.clearInterval(timer);
        }
      });
    }, 3_000);
    return () => { cancelled = true; globalThis.clearInterval(timer); };
  }, [activePlanCode, receiptFinal, pollAccessPlanReceipt]);

  const scheduleControlledFallback = (): void => {
    if (typeof window === 'undefined' || typeof document === 'undefined') {
      setControlledFallbackOpen(true);
      return;
    }
    if (fallbackTimerRef.current !== null) {
      window.clearTimeout(fallbackTimerRef.current);
      fallbackTimerRef.current = null;
    }
    fallbackListenerCleanupRef.current?.();

    const clearTimer = (): void => {
      if (fallbackTimerRef.current !== null) {
        window.clearTimeout(fallbackTimerRef.current);
        fallbackTimerRef.current = null;
      }
    };
    function onWindowBlur(): void { clearTimer(); cleanupListeners(); }
    function onVisibilityChange(): void {
      if (document.visibilityState === 'hidden') { clearTimer(); cleanupListeners(); }
    }
    const cleanupListeners = (): void => {
      window.removeEventListener('blur', onWindowBlur);
      document.removeEventListener('visibilitychange', onVisibilityChange);
      fallbackListenerCleanupRef.current = null;
    };
    window.addEventListener('blur', onWindowBlur);
    document.addEventListener('visibilitychange', onVisibilityChange);
    fallbackListenerCleanupRef.current = cleanupListeners;
    fallbackTimerRef.current = window.setTimeout(() => {
      clearTimer();
      cleanupListeners();
      if (document.visibilityState === 'hidden') return;
      setControlledFallbackOpen(true);
    }, 3_500);
  };

  const handleIssueAndLaunch = async (): Promise<void> => {
    setSelectedHistoricalPlan(null);
    const snapshot = await issueSignedAccessPlan(activeCandidate.slug, targetVersion);
    if (!snapshot) return;
    setHistoricalPlans((prev) => [snapshot, ...prev.filter((p) => p.planCode !== snapshot.planCode)]);
    const isNarrowMobile = typeof window !== 'undefined' && window.innerWidth <= 760;
    if (!isNarrowMobile && typeof window !== 'undefined') {
      try {
        const anchor = document.createElement('a');
        anchor.href = snapshot.launchUri;
        anchor.style.display = 'none';
        document.body.appendChild(anchor);
        anchor.click();
        document.body.removeChild(anchor);
      } catch { setControlledFallbackOpen(true); }
      scheduleControlledFallback();
    } else {
      setControlledFallbackOpen(true);
    }
  };

  const handleCopyText = async (kind: 'code' | 'json', value: string): Promise<void> => {
    setCopyError(null);
    if (typeof navigator === 'undefined' || !navigator.clipboard?.writeText) {
      setCopyFeedback(null);
      setCopyError(locale === 'en' ? 'Clipboard API is unavailable in this browser.' : '当前浏览器不支持剪贴板复制，请手动选中文本复制。');
      return;
    }
    try { await navigator.clipboard.writeText(value); } catch (err) {
      setCopyFeedback(null);
      setCopyError(describeStoreError(err).text);
      return;
    }
    setCopyFeedback(kind);
    window.setTimeout(() => setCopyFeedback((prev) => (prev === kind ? null : prev)), 2_500);
  };

  return (
    <div className="space-y-5 pb-20 md:pb-4">
      <HairlineCard elevated className="space-y-3 p-5 sm:p-6">
        <div className="flex flex-wrap items-center justify-between gap-2">
          <StatusBadge tone="primary">{dict.badge}</StatusBadge>
          <StatusBadge tone="warning">{dict.frozenNotice}</StatusBadge>
        </div>
        <h1 className="text-2xl font-semibold tracking-tight text-on-surface sm:text-3xl">{dict.title}</h1>
        <p className="max-w-3xl text-xs leading-relaxed text-on-surface-muted sm:text-sm">{dict.subtitle}</p>
        <div className="flex flex-wrap gap-2 text-[11px]">
          <span className="rounded bg-surface-soft px-2.5 py-1 font-medium text-on-surface">{dict.zeroCredNotice}</span>
          <span className="rounded bg-surface-tint px-2.5 py-1 font-medium text-primary-text">{dict.neverSelfSignNotice}</span>
        </div>
      </HairlineCard>

      <GovernanceFilterBar
        locale={locale}
        query={fp.query}
        selectedAssetKind={fp.selectedAssetKind}
        selectedBizDomainId={fp.selectedBizDomainId}
        isWave2ClassSelected={fp.isWave2ClassSelected}
        onQueryChange={fp.setQuery}
        onToggleAssetKind={fp.toggleAssetKind}
        onBizDomainChange={fp.setBizDomainId}
        onResetAll={fp.resetAllFilters}
      />

      {fp.pagedItems.length > 0 && (
        <div className="grid grid-cols-1 gap-3 md:grid-cols-3">
          {fp.pagedItems.map((cand) => {
            const isSelected = cand.slug === activeCandidate.slug;
            return (
              <button
                key={cand.slug}
                type="button"
                onClick={() => { setSelectedHistoricalPlan(null); selectAccessCandidate(cand.slug, null); }}
                className={`flex flex-col items-start justify-between rounded-md border p-4 text-left text-xs spring-transition ${
                  isSelected ? 'border-primary bg-surface-tint shadow-apple-sm' : 'border-border bg-surface hover:bg-surface-soft'
                }`}
              >
                <div className="w-full space-y-1.5">
                  <div className="flex items-center justify-between gap-2">
                    <span className="font-semibold text-on-surface">{locale === 'en' ? cand.nameEn : cand.nameZh}</span>
                    <code className="font-mono text-[11px] text-on-surface-muted tabular-nums"><Numeric value={cand.currentVersion} mono /></code>
                  </div>
                  <div className="text-[11px] text-on-surface-muted">{locale === 'en' ? cand.targetBucketLabelEn : cand.targetBucketLabelZh}</div>
                </div>
              </button>
            );
          })}
        </div>
      )}

      <GovernanceEmptyOrPaginationFooter
        locale={locale} totalFiltered={fp.filteredItems.length} safePage={fp.safePage}
        totalPages={fp.totalPages} onPageChange={fp.setPage} onResetAll={fp.resetAllFilters}
      />

      <HairlineCard className="space-y-4 p-5">
        <SegmentedControl
          ariaLabel={dict.pathTabsLabel}
          activeKey={carrierPath}
          onSelect={(key) => setCarrierPath(key as AccessCarrierPath)}
          options={[{ key: 'desktop_workspace', label: dict.pathA }, { key: 'mcp_api_cli', label: dict.pathB }]}
        />
        {carrierPath === 'desktop_workspace' ? (
          <div className="space-y-2.5 text-xs">
            <p className="text-on-surface-muted">{dict.pathADesc}</p>
            <div className="flex flex-wrap gap-1.5">
              {dict.pathBuckets.map((bucket) => (
                <span key={bucket} className="rounded-full bg-surface-soft px-3 py-1 font-medium text-on-surface">{bucket}</span>
              ))}
            </div>
          </div>
        ) : (
          <div className="space-y-3 rounded-md bg-surface-soft p-4 text-xs">
            <p className="leading-relaxed text-on-surface-muted">{dict.pathBDesc}</p>
            <div className="flex flex-wrap items-center gap-2.5">
              <Link href={localizeHref('/device/', locale)} className="inline-flex min-h-[38px] items-center rounded-full bg-primary px-4 font-medium text-on-primary hover:bg-primary-hover">{dict.pathBCtaDevice}</Link>
              <Link href={`${localizeHref('/remote/', locale)}#mcp-guide`} className="inline-flex min-h-[38px] items-center rounded-full border border-border bg-surface px-4 font-medium text-on-surface hover:bg-surface-tint">{dict.pathBCtaDocs}</Link>
            </div>
          </div>
        )}
      </HairlineCard>

      <HairlineCard className="space-y-4 p-5 sm:p-6">
        <div className="flex flex-wrap items-center justify-between gap-2">
          <h2 className="text-base font-semibold text-on-surface">
            {dict.diffCardTitle} · {locale === 'en' ? activeCandidate.nameEn : activeCandidate.nameZh} (<Numeric value={targetVersion} mono />)
          </h2>
          <StatusBadge tone={deltaView.isServerDelta ? 'success' : 'neutral'}>
            {deltaView.isServerDelta ? (locale === 'en' ? 'Live Server Reuse Diff' : '服务端实时差异快照') : dict.frozenNotice}
          </StatusBadge>
        </div>

        <div className="grid grid-cols-1 gap-3 md:grid-cols-2">
          <div className="rounded-md bg-surface-soft p-4 text-xs">
            <div className="font-semibold text-success">{dict.reusedColTitle}</div>
            <ul className="mt-2 space-y-1.5 text-on-surface-muted">
              {deltaView.reusedLines.map((line) => <li key={line}>✓ {line}</li>)}
            </ul>
          </div>
          <div className="rounded-md bg-surface-soft p-4 text-xs">
            <div className="font-semibold text-primary-text">{dict.addedColTitle}</div>
            <ul className="mt-2 space-y-1.5 text-on-surface-muted">
              {deltaView.addedLines.map((line) => <li key={line}>+ {line}</li>)}
            </ul>
          </div>
        </div>

        <div className="flex flex-wrap items-center justify-between gap-3 rounded-md bg-surface-soft px-4 py-3 text-xs">
          <div>
            <span className="font-semibold text-on-surface">{dict.authDeltaLabel}</span>{' '}
            <span className="text-on-surface-muted">{deltaView.authDeltaText}</span>
          </div>
          <div className="flex flex-wrap items-center gap-3">
            <span>
              <span className="font-semibold text-on-surface">{dict.quotaDeltaLabel}</span>{' '}
              <CreditsAmount amount={deltaView.estimatedUnitCredits} className="text-primary-text" />
            </span>
            {deltaView.availableCreditsText && (
              <span className="text-on-surface-muted tabular-nums">
                {locale === 'en' ? 'Available:' : '当前可用：'} <Numeric value={deltaView.availableCreditsText} />
              </span>
            )}
          </div>
        </div>

        {accessPlanError && (
          <div role="alert" className="rounded-md border border-error/40 bg-error-soft px-4 py-2.5 text-xs font-medium text-error">{accessPlanError}</div>
        )}
        <div className="flex flex-wrap items-center gap-3 pt-1">
          <button
            type="button"
            disabled={accessPlanPending}
            onClick={() => void handleIssueAndLaunch()}
            className="inline-flex min-h-[44px] items-center rounded-full bg-primary px-5 text-xs font-medium text-on-primary hover:bg-primary-hover disabled:cursor-not-allowed disabled:bg-surface-soft disabled:text-on-surface-muted sm:text-sm"
          >
            {dict.issueAndLaunchBtn}
          </button>
          <button
            type="button"
            aria-expanded={controlledFallbackOpen}
            disabled={accessPlanPending}
            onClick={() => {
              if (!displayedPlan) {
                void (async () => {
                  const snap = await issueSignedAccessPlan(activeCandidate.slug, targetVersion);
                  if (snap) { setSelectedHistoricalPlan(null); setControlledFallbackOpen(true); }
                })();
                return;
              }
              setControlledFallbackOpen(!controlledFallbackOpen);
            }}
            className="inline-flex min-h-[44px] items-center rounded-full border border-border bg-surface-soft px-4 text-xs font-medium text-on-surface hover:bg-surface-tint disabled:cursor-not-allowed disabled:text-on-surface-muted"
          >
            {dict.fallbackToggleBtn}
          </button>
        </div>

        {controlledFallbackOpen && displayedPlan && (
          <div data-controlled-import-panel="true" className="space-y-3 rounded-md bg-surface-tint p-4 text-xs">
            <div className="flex flex-wrap items-center justify-between gap-2">
              <span className="font-semibold text-on-surface">{dict.fallbackTitle}</span>
              <code className="rounded bg-surface px-2.5 py-0.5 font-mono font-semibold text-primary-text tabular-nums">{displayedPlan.planCode}</code>
            </div>
            <p className="text-[11px] text-on-surface-muted">{dict.zeroCredNotice} · URI: <code>{displayedPlan.launchUri}</code></p>
            <pre className="max-h-40 overflow-auto rounded bg-surface p-3 font-mono text-[11px] text-on-surface tabular-nums">{displayedPlan.offlineEnvelopeJson}</pre>
            <div className="flex flex-wrap items-center gap-2">
              <button type="button" onClick={() => void handleCopyText('code', displayedPlan.planCode)} className="inline-flex min-h-[36px] items-center rounded-full bg-primary px-4 font-medium text-on-primary hover:bg-primary-hover">
                {copyFeedback === 'code' ? dict.copiedShortCode : dict.copyShortCodeBtn}
              </button>
              <button type="button" onClick={() => void handleCopyText('json', displayedPlan.offlineEnvelopeJson)} className="inline-flex min-h-[36px] items-center rounded-full border border-border bg-surface px-4 font-medium text-on-surface hover:bg-surface-soft">
                {copyFeedback === 'json' ? dict.copiedOfflineJson : dict.copyOfflineSummaryBtn}
              </button>
            </div>
            {copyError && <p role="alert" className="text-[11px] font-medium text-error">{copyError}</p>}
          </div>
        )}
      </HairlineCard>

      {historicalPlans.length > 0 && (
        <HairlineCard className="space-y-3 p-5">
          <div className="flex flex-wrap items-center justify-between gap-2">
            <h2 className="text-sm font-semibold text-on-surface">{locale === 'en' ? 'Recent Issued Access Plans' : '近期已签发接入计划'}</h2>
            <span className="text-xs text-on-surface-muted tabular-nums"><Numeric value={historicalPlans.length} /></span>
          </div>
          <ul className="divide-y divide-border text-xs">
            {historicalPlans.slice(0, 6).map((plan) => {
              const inspecting = displayedPlan?.planCode === plan.planCode;
              const toneState = resolvePlanReceiptState(plan);
              return (
                <li key={plan.planCode} className="flex flex-wrap items-center justify-between gap-2 py-2.5">
                  <div className="space-y-0.5">
                    <div className="flex flex-wrap items-center gap-2">
                      <code className="font-mono font-semibold text-on-surface tabular-nums">{plan.planCode}</code>
                      <span className="text-on-surface-muted">{plan.slug || '—'} {plan.targetVersion ? `(${plan.targetVersion})` : ''}</span>
                    </div>
                    <div className="text-[11px] text-on-surface-muted tabular-nums">{plan.issuedAt || '—'}</div>
                  </div>
                  <div className="flex items-center gap-2">
                    <StatusBadge tone={receiptStateTone(toneState)}>{dict.receiptStates[toneState]}</StatusBadge>
                    <button
                      type="button"
                      disabled={receiptPolling && inspecting}
                      onClick={() => { setSelectedHistoricalPlan(plan); void pollAccessPlanReceipt(plan.planCode); }}
                      className={`inline-flex min-h-[32px] items-center rounded-full px-3 text-[11px] font-medium ${
                        inspecting ? 'bg-primary text-on-primary' : 'border border-border bg-surface-soft text-on-surface hover:bg-surface-tint'
                      } disabled:cursor-not-allowed disabled:text-on-surface-muted`}
                    >
                      {inspecting ? (locale === 'en' ? 'Inspecting' : '正在查看') : (locale === 'en' ? 'Inspect Receipt' : '查看回执')}
                    </button>
                  </div>
                </li>
              );
            })}
          </ul>
        </HairlineCard>
      )}

      <HairlineCard className="space-y-4 p-5 sm:p-6">
        <div className="flex flex-wrap items-center justify-between gap-3">
          <div>
            <h2 className="text-base font-semibold text-on-surface">{dict.receiptSectionTitle}</h2>
            <p className="mt-0.5 text-xs text-on-surface-muted">{dict.neverSelfSignNotice}</p>
            {displayedPlan?.latestReceipt && (
              <p className="mt-1 font-mono text-[11px] text-on-surface-muted tabular-nums">
                {displayedPlan.latestReceipt.receiptId} · {displayedPlan.latestReceipt.hostVersion || '—'} · {displayedPlan.latestReceipt.reportedAt || '—'}
              </p>
            )}
            {receiptPolling && (
              <p className="mt-1 text-[11px] text-on-surface-muted">
                {locale === 'en' ? 'Polling host receipt from server…' : '正在轮询桌面宿主回执…'}
              </p>
            )}
          </div>
          <StatusBadge tone={receiptStateTone(aggregatedReceipt.overallState)}>
            {dict.receiptStates[aggregatedReceipt.overallState]}
          </StatusBadge>
        </div>

        {receiptError && <div role="alert" className="rounded-md border border-error/40 bg-error-soft px-4 py-2.5 text-xs font-medium text-error">{receiptError}</div>}
        {aggregatedReceipt.overallState === 'partial_blocked' && (
          <div role="alert" className="rounded-md border border-warning/50 bg-warning-soft px-4 py-3 text-xs font-medium text-warning">{dict.partialWarningBanner}</div>
        )}

        {receiptItems.length === 0 ? (
          <div className="rounded-md bg-surface-soft p-4 text-xs text-on-surface-muted">
            {displayedPlan
              ? (locale === 'en' ? 'No host receipt reported yet. The Store never self-signs a succeeded receipt; waiting for the desktop host to report.' : '尚未收到桌面宿主回执。商店绝不自行签署成功回执，请等待桌面宿主上报。')
              : (locale === 'en' ? 'No access plan issued yet. Issue a plan via the server first to receive host receipts.' : '尚未签发生效接入计划，请先通过服务端签发后再查看宿主回执。')}
          </div>
        ) : (
          <ul className="divide-y divide-border rounded-md bg-surface-soft text-xs">
            {receiptItems.map((item) => (
              <li key={item.slug} className="flex flex-wrap items-center justify-between gap-2 px-4 py-3">
                <div>
                  <div className="font-semibold text-on-surface">{locale === 'en' ? item.nameEn : item.nameZh}</div>
                  <div className="mt-0.5 text-[11px] text-on-surface-muted">
                    {locale === 'en' ? item.messageEn : item.messageZh}
                    {item.reasonCode ? ` (${item.reasonCode})` : ''}
                  </div>
                </div>
                <StatusBadge tone={receiptStateTone(item.state)}>{dict.receiptStates[item.state]}</StatusBadge>
              </li>
            ))}
          </ul>
        )}

        <div className="flex flex-wrap items-center justify-between gap-3 pt-1 text-xs">
          <div className="flex items-center gap-2.5">
            <AppleSwitch checked={retainSafeComponents} onChange={setRetainSafeComponents} label={dict.retainSafeToggleLabel} />
            <span className="font-medium text-on-surface">{dict.retainSafeToggleLabel}</span>
          </div>
          <button
            type="button"
            onClick={() => { setSelectedHistoricalPlan(null); returnToAdjustAccessPlan(); }}
            className="inline-flex min-h-[38px] items-center rounded-full border border-border bg-surface px-4 font-medium text-on-surface hover:bg-surface-soft"
          >
            {dict.returnAdjustBtn}
          </button>
        </div>
      </HairlineCard>

      <div
        ref={mobileBarRef}
        style={{ paddingBottom: 'max(10px, env(safe-area-inset-bottom))' }}
        className="liquid-glass-dock fixed inset-x-0 bottom-0 z-40 px-4 pt-2.5 md:hidden"
      >
        <div className="mx-auto flex max-w-lg items-center justify-between gap-2">
          <span className="min-w-0 flex-1 truncate text-xs text-on-surface-muted">{dict.mobileThumbSummary}</span>
          <button
            type="button"
            disabled={accessPlanPending}
            onClick={() => void handleIssueAndLaunch()}
            className="inline-flex min-h-[44px] min-w-[44px] shrink-0 items-center justify-center rounded-full bg-primary px-4 text-xs font-medium text-on-primary hover:bg-primary-hover active:scale-[0.97] disabled:cursor-not-allowed disabled:bg-surface-soft disabled:text-on-surface-muted"
          >
            {dict.issueAndLaunchBtn}
          </button>
        </div>
      </div>
    </div>
  );
}

export function AccessPlanView({ locale }: { readonly locale: Locale }): React.JSX.Element {
  return (
    <Suspense fallback={<div className="min-h-[240px]" />}>
      <AccessPlanInner locale={locale} />
    </Suspense>
  );
}
