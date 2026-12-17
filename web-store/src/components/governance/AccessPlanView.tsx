'use client';

import React, { Suspense, useEffect, useRef, useState } from 'react';
import Link from 'next/link';
import { useSearchParams } from 'next/navigation';
import { storeFetchJson } from '@/lib/api-client';
import {
  SYNTHETIC_ACCESS_PLAN_CANDIDATES,
  type AccessPlanCandidateRecord,
} from '@/lib/governance-data';
import {
  aggregateHostAccessReceipt,
  type HostReceiptItemState,
} from '@/lib/governance-engine';
import { localizeHref, pickLocale, type Locale } from '@/lib/i18n';
import { GOVERNANCE_MESSAGES } from '@/locales/governance.messages';
import {
  GovernanceEmptyOrPaginationFooter,
  GovernanceFilterBar,
  useGovernanceFilteredPagination,
} from '@/components/governance/GovernanceFilterShell';
import { CreditsAmount, Numeric } from '@/components/ui/Numeric';
import {
  AppleSwitch,
  HairlineCard,
  SegmentedControl,
  StatusBadge,
} from '@/components/ui/Primitives';
import {
  useGovernanceCenterStore,
  type AccessCarrierPath,
} from '@/stores/useGovernanceCenterStore';
import { useShellUiStore } from '@/stores/useShellUiStore';

function receiptStateTone(
  st: HostReceiptItemState | 'partial_blocked',
): 'success' | 'error' | 'warning' | 'neutral' {
  if (st === 'succeeded') {
    return 'success';
  }
  if (st === 'failed') {
    return 'error';
  }
  if (st === 'pending' || st === 'partial_blocked') {
    return 'warning';
  }
  return 'neutral';
}

function AccessPlanInner({
  locale,
}: {
  readonly locale: Locale;
}): React.JSX.Element {
  const dict = pickLocale(GOVERNANCE_MESSAGES, locale).access;
  const searchParams = useSearchParams();

  const carrierPath = useGovernanceCenterStore((s) => s.carrierPath);
  const selectedAccessSlug = useGovernanceCenterStore(
    (s) => s.selectedAccessSlug,
  );
  const upgradeTargetVersion = useGovernanceCenterStore(
    (s) => s.upgradeTargetVersion,
  );
  const issuedPlan = useGovernanceCenterStore((s) => s.issuedPlan);
  const controlledFallbackOpen = useGovernanceCenterStore(
    (s) => s.controlledFallbackOpen,
  );
  const retainSafeComponents = useGovernanceCenterStore(
    (s) => s.retainSafeComponents,
  );

  const setCarrierPath = useGovernanceCenterStore((s) => s.setCarrierPath);
  const selectAccessCandidate = useGovernanceCenterStore(
    (s) => s.selectAccessCandidate,
  );
  const issueSignedAccessPlan = useGovernanceCenterStore(
    (s) => s.issueSignedAccessPlan,
  );
  const setControlledFallbackOpen = useGovernanceCenterStore(
    (s) => s.setControlledFallbackOpen,
  );
  const setRetainSafeComponents = useGovernanceCenterStore(
    (s) => s.setRetainSafeComponents,
  );
  const returnToAdjustAccessPlan = useGovernanceCenterStore(
    (s) => s.returnToAdjustAccessPlan,
  );
  const setMobileBarHeight = useShellUiStore((s) => s.setMobileActionBarHeight);

  const [copyFeedback, setCopyFeedback] = useState<'code' | 'json' | null>(null);
  const mobileBarRef = useRef<HTMLDivElement | null>(null);

  // Hydrate ?slug= & ?upgrade_to= URL prefill
  useEffect(() => {
    const rawSlug = searchParams.get('slug');
    const rawUpgradeTo = searchParams.get('upgrade_to');
    if (rawSlug) {
      const exists = SYNTHETIC_ACCESS_PLAN_CANDIDATES.some(
        (c) => c.slug === rawSlug,
      );
      if (exists) {
        selectAccessCandidate(rawSlug, rawUpgradeTo);
      }
    }
  }, [searchParams, selectAccessCandidate]);

  // Register 390px mobile Safe-Area sticky action bar height for collision avoidance
  useEffect(() => {
    const node = mobileBarRef.current;
    if (!node) {
      return;
    }
    const sync = (): void =>
      setMobileBarHeight(node.getBoundingClientRect().height);
    sync();
    window.addEventListener('resize', sync);
    return () => {
      window.removeEventListener('resize', sync);
      setMobileBarHeight(0);
    };
  }, [setMobileBarHeight]);

  const fp = useGovernanceFilteredPagination(SYNTHETIC_ACCESS_PLAN_CANDIDATES);

  const activeCandidate: AccessPlanCandidateRecord =
    SYNTHETIC_ACCESS_PLAN_CANDIDATES.find(
      (c) => c.slug === selectedAccessSlug,
    ) ?? SYNTHETIC_ACCESS_PLAN_CANDIDATES[0]!;

  const targetVersion =
    upgradeTargetVersion ?? activeCandidate.currentVersion;
  const aggregatedReceipt = aggregateHostAccessReceipt(
    activeCandidate.receiptItems,
    retainSafeComponents,
  );

  const handleIssueAndLaunch = async (): Promise<void> => {
    const localSnapshot = issueSignedAccessPlan(
      activeCandidate.slug,
      targetVersion,
    );

    try {
      await storeFetchJson('/api/store/v1/access-plans', {
        method: 'POST',
        body: {
          plan_kind: upgradeTargetVersion ? 'upgrade' : 'initial',
          selected_slugs: [activeCandidate.slug],
          target_version: targetVersion,
        },
        timeoutMs: 3_500,
      });
    } catch {
      // Offline / static export mode uses deterministic zero-credential local snapshot.
    }

    // Desktop non-mobile attempt to trigger sage:// minimal reference URI; 3.5s auto-open fallback
    const isNarrowMobile =
      typeof window !== 'undefined' && window.innerWidth <= 760;
    if (!isNarrowMobile && typeof window !== 'undefined') {
      try {
        const anchor = document.createElement('a');
        anchor.href = localSnapshot.launchUri;
        anchor.style.display = 'none';
        document.body.appendChild(anchor);
        anchor.click();
        document.body.removeChild(anchor);
      } catch {
        setControlledFallbackOpen(true);
      }
      window.setTimeout(() => {
        setControlledFallbackOpen(true);
      }, 3_500);
    } else {
      setControlledFallbackOpen(true);
    }
  };

  const handleCopyText = async (
    kind: 'code' | 'json',
    value: string,
  ): Promise<void> => {
    try {
      await navigator.clipboard.writeText(value);
    } catch {
      // Ignore headless clipboard restriction.
    }
    setCopyFeedback(kind);
    window.setTimeout(() => {
      setCopyFeedback((prev) => (prev === kind ? null : prev));
    }, 2_500);
  };

  return (
    <div className="space-y-5 pb-20 md:pb-4">
      {/* Hero + Three Hard Security Notices */}
      <HairlineCard elevated className="space-y-3 p-5 sm:p-6">
        <div className="flex flex-wrap items-center justify-between gap-2">
          <StatusBadge tone="primary">{dict.badge}</StatusBadge>
          <StatusBadge tone="warning">{dict.frozenNotice}</StatusBadge>
        </div>
        <h1 className="text-2xl font-semibold tracking-tight text-on-surface sm:text-3xl">
          {dict.title}
        </h1>
        <p className="max-w-3xl text-xs leading-relaxed text-on-surface-muted sm:text-sm">
          {dict.subtitle}
        </p>
        <div className="flex flex-wrap gap-2 text-[11px]">
          <span className="rounded border border-border bg-surface-soft px-2.5 py-1 font-medium text-on-surface">
            {dict.zeroCredNotice}
          </span>
          <span className="rounded border border-border bg-surface-tint px-2.5 py-1 font-medium text-primary-text">
            {dict.neverSelfSignNotice}
          </span>
        </div>
      </HairlineCard>

      {/* Shared 6-Asset × 10-Domain Filter Bar */}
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

      {/* Candidate Selector Cards (Paginated 3 Desktop / 2 Mobile) */}
      {fp.pagedItems.length > 0 && (
        <div className="grid grid-cols-1 gap-3 md:grid-cols-3">
          {fp.pagedItems.map((cand) => {
            const isSelected = cand.slug === activeCandidate.slug;
            return (
              <button
                key={cand.slug}
                type="button"
                onClick={() => selectAccessCandidate(cand.slug, null)}
                className={`flex flex-col items-start justify-between rounded-md border p-4 text-left text-xs spring-transition ${
                  isSelected
                    ? 'border-primary bg-surface-tint shadow-apple-sm'
                    : 'border-border bg-surface hover:bg-surface-soft'
                }`}
              >
                <div className="w-full space-y-1.5">
                  <div className="flex items-center justify-between gap-2">
                    <span className="font-semibold text-on-surface">
                      {locale === 'en' ? cand.nameEn : cand.nameZh}
                    </span>
                    <code className="font-mono text-[11px] text-on-surface-muted tabular-nums">
                      <Numeric value={cand.currentVersion} mono />
                    </code>
                  </div>
                  <div className="text-[11px] text-on-surface-muted">
                    {locale === 'en'
                      ? cand.targetBucketLabelEn
                      : cand.targetBucketLabelZh}
                  </div>
                </div>
              </button>
            );
          })}
        </div>
      )}

      <GovernanceEmptyOrPaginationFooter
        locale={locale}
        totalFiltered={fp.filteredItems.length}
        safePage={fp.safePage}
        totalPages={fp.totalPages}
        onPageChange={fp.setPage}
        onResetAll={fp.resetAllFilters}
      />

      {/* L4 Carrier Path A / B Switcher */}
      <HairlineCard className="space-y-4 p-5">
        <SegmentedControl
          ariaLabel={dict.pathTabsLabel}
          activeKey={carrierPath}
          onSelect={(key) => setCarrierPath(key as AccessCarrierPath)}
          options={[
            { key: 'desktop_workspace', label: dict.pathA },
            { key: 'mcp_api_cli', label: dict.pathB },
          ]}
        />

        {carrierPath === 'desktop_workspace' ? (
          <div className="space-y-2.5 text-xs">
            <p className="text-on-surface-muted">{dict.pathADesc}</p>
            <div className="flex flex-wrap gap-1.5">
              {dict.pathBuckets.map((bucket) => (
                <span
                  key={bucket}
                  className="rounded-full border border-border bg-surface-soft px-3 py-1 font-medium text-on-surface"
                >
                  {bucket}
                </span>
              ))}
            </div>
          </div>
        ) : (
          <div className="space-y-3 rounded-md border border-border bg-surface-soft p-4 text-xs">
            <p className="leading-relaxed text-on-surface-muted">
              {dict.pathBDesc}
            </p>
            <div className="flex flex-wrap items-center gap-2.5">
              <Link
                href={localizeHref('/device/', locale)}
                className="inline-flex min-h-[38px] items-center rounded-full bg-primary px-4 font-medium text-on-primary hover:bg-primary-hover"
              >
                {dict.pathBCtaDevice}
              </Link>
              <Link
                href={`${localizeHref('/remote/', locale)}#mcp-guide`}
                className="inline-flex min-h-[38px] items-center rounded-full border border-border bg-surface px-4 font-medium text-on-surface hover:bg-surface-tint"
              >
                {dict.pathBCtaDocs}
              </Link>
            </div>
          </div>
        )}
      </HairlineCard>

      {/* Reuse vs Added Delta Card + Desktop Launch & Controlled Offline Import */}
      <HairlineCard className="space-y-4 p-5 sm:p-6">
        <div className="flex flex-wrap items-center justify-between gap-2">
          <h2 className="text-base font-semibold text-on-surface">
            {dict.diffCardTitle} ·{' '}
            {locale === 'en' ? activeCandidate.nameEn : activeCandidate.nameZh}{' '}
            (<Numeric value={targetVersion} mono />)
          </h2>
          <StatusBadge tone="neutral">{dict.frozenNotice}</StatusBadge>
        </div>

        <div className="grid grid-cols-1 gap-3 md:grid-cols-2">
          <div className="rounded-md border border-border bg-surface-soft p-4 text-xs">
            <div className="font-semibold text-success">
              {dict.reusedColTitle}
            </div>
            <ul className="mt-2 space-y-1.5 text-on-surface-muted">
              {(locale === 'en'
                ? activeCandidate.reusedComponentsEn
                : activeCandidate.reusedComponentsZh
              ).map((line) => (
                <li key={line}>✓ {line}</li>
              ))}
            </ul>
          </div>

          <div className="rounded-md border border-border bg-surface-soft p-4 text-xs">
            <div className="font-semibold text-primary-text">
              {dict.addedColTitle}
            </div>
            <ul className="mt-2 space-y-1.5 text-on-surface-muted">
              {(locale === 'en'
                ? activeCandidate.addedComponentsEn
                : activeCandidate.addedComponentsZh
              ).map((line) => (
                <li key={line}>+ {line}</li>
              ))}
            </ul>
          </div>
        </div>

        <div className="flex flex-wrap items-center justify-between gap-3 rounded-md border border-border bg-surface-soft px-4 py-3 text-xs">
          <div>
            <span className="font-semibold text-on-surface">
              {dict.authDeltaLabel}
            </span>{' '}
            <span className="text-on-surface-muted">
              {locale === 'en'
                ? activeCandidate.authDeltaEn
                : activeCandidate.authDeltaZh}
            </span>
          </div>
          <div>
            <span className="font-semibold text-on-surface">
              {dict.quotaDeltaLabel}
            </span>{' '}
            <CreditsAmount
              amount={activeCandidate.estimatedUnitCredits}
              className="text-primary-text"
            />
          </div>
        </div>

        {/* Desktop Launch CTA + [唤起失败？受控导入] Toggle */}
        <div className="flex flex-wrap items-center gap-3 pt-1">
          <button
            type="button"
            onClick={() => void handleIssueAndLaunch()}
            className="inline-flex min-h-[44px] items-center rounded-full bg-primary px-5 text-xs font-medium text-on-primary hover:bg-primary-hover sm:text-sm"
          >
            {dict.issueAndLaunchBtn}
          </button>

          <button
            type="button"
            aria-expanded={controlledFallbackOpen}
            onClick={() => {
              if (!issuedPlan) {
                issueSignedAccessPlan(activeCandidate.slug, targetVersion);
              }
              setControlledFallbackOpen(!controlledFallbackOpen);
            }}
            className="inline-flex min-h-[44px] items-center rounded-full border border-border bg-surface-soft px-4 text-xs font-medium text-on-surface hover:bg-surface-tint"
          >
            {dict.fallbackToggleBtn}
          </button>
        </div>

        {/* Controlled Offline Import Fallback Panel */}
        {controlledFallbackOpen && issuedPlan && (
          <div
            data-controlled-import-panel="true"
            className="space-y-3 rounded-md border border-border bg-surface-tint p-4 text-xs"
          >
            <div className="flex flex-wrap items-center justify-between gap-2">
              <span className="font-semibold text-on-surface">
                {dict.fallbackTitle}
              </span>
              <code className="rounded border border-border bg-surface px-2.5 py-0.5 font-mono font-semibold text-primary-text tabular-nums">
                {issuedPlan.planCode}
              </code>
            </div>

            <p className="text-[11px] text-on-surface-muted">
              {dict.zeroCredNotice} · URI: <code>{issuedPlan.launchUri}</code>
            </p>

            <pre className="max-h-40 overflow-auto rounded border border-border bg-surface p-3 font-mono text-[11px] text-on-surface tabular-nums">
              {issuedPlan.offlineEnvelopeJson}
            </pre>

            <div className="flex flex-wrap items-center gap-2">
              <button
                type="button"
                onClick={() => void handleCopyText('code', issuedPlan.planCode)}
                className="inline-flex min-h-[36px] items-center rounded-full bg-primary px-4 font-medium text-on-primary hover:bg-primary-hover"
              >
                {copyFeedback === 'code'
                  ? dict.copiedShortCode
                  : dict.copyShortCodeBtn}
              </button>
              <button
                type="button"
                onClick={() =>
                  void handleCopyText('json', issuedPlan.offlineEnvelopeJson)
                }
                className="inline-flex min-h-[36px] items-center rounded-full border border-border bg-surface px-4 font-medium text-on-surface hover:bg-surface-soft"
              >
                {copyFeedback === 'json'
                  ? dict.copiedOfflineJson
                  : dict.copyOfflineSummaryBtn}
              </button>
            </div>
          </div>
        )}
      </HairlineCard>

      {/* Host AccessReceipt Four-State Verification View */}
      <HairlineCard className="space-y-4 p-5 sm:p-6">
        <div className="flex flex-wrap items-center justify-between gap-3">
          <div>
            <h2 className="text-base font-semibold text-on-surface">
              {dict.receiptSectionTitle}
            </h2>
            <p className="mt-0.5 text-xs text-on-surface-muted">
              {dict.neverSelfSignNotice}
            </p>
          </div>

          <StatusBadge tone={receiptStateTone(aggregatedReceipt.overallState)}>
            {dict.receiptStates[aggregatedReceipt.overallState]}
          </StatusBadge>
        </div>

        {/* Partial Retention Warning Callout */}
        {aggregatedReceipt.overallState === 'partial_blocked' && (
          <div
            role="alert"
            className="rounded-md border border-warning/50 bg-warning-soft px-4 py-3 text-xs font-medium text-warning"
          >
            {dict.partialWarningBanner}
          </div>
        )}

        <ul className="divide-y divide-border rounded-md border border-border bg-surface-soft text-xs">
          {activeCandidate.receiptItems.map((item) => (
            <li
              key={item.slug}
              className="flex flex-wrap items-center justify-between gap-2 px-4 py-3"
            >
              <div>
                <div className="font-semibold text-on-surface">
                  {locale === 'en' ? item.nameEn : item.nameZh}
                </div>
                <div className="mt-0.5 text-[11px] text-on-surface-muted">
                  {locale === 'en' ? item.messageEn : item.messageZh}
                  {item.reasonCode ? ` (${item.reasonCode})` : ''}
                </div>
              </div>
              <StatusBadge tone={receiptStateTone(item.state)}>
                {dict.receiptStates[item.state]}
              </StatusBadge>
            </li>
          ))}
        </ul>

        <div className="flex flex-wrap items-center justify-between gap-3 pt-1 text-xs">
          <div className="flex items-center gap-2.5">
            <AppleSwitch
              checked={retainSafeComponents}
              onChange={setRetainSafeComponents}
              label={dict.retainSafeToggleLabel}
            />
            <span className="font-medium text-on-surface">
              {dict.retainSafeToggleLabel}
            </span>
          </div>

          <button
            type="button"
            onClick={returnToAdjustAccessPlan}
            className="inline-flex min-h-[38px] items-center rounded-full border border-border bg-surface px-4 font-medium text-on-surface hover:bg-surface-soft"
          >
            {dict.returnAdjustBtn}
          </button>
        </div>
      </HairlineCard>

      {/* 390px Mobile 44px Safe-Area Liquid Glass Primary Action Bar */}
      <div
        ref={mobileBarRef}
        style={{
          paddingBottom: 'max(10px, env(safe-area-inset-bottom))',
        }}
        className="liquid-glass-dock fixed inset-x-0 bottom-0 z-40 px-4 pt-2.5 md:hidden"
      >
        <div className="mx-auto flex max-w-lg items-center justify-between gap-2">
          <span className="min-w-0 flex-1 truncate text-xs text-on-surface-muted">
            {dict.mobileThumbSummary}
          </span>
          <button
            type="button"
            onClick={() => void handleIssueAndLaunch()}
            className="inline-flex min-h-[44px] min-w-[44px] shrink-0 items-center justify-center rounded-full bg-primary px-4 text-xs font-medium text-on-primary hover:bg-primary-hover active:scale-[0.97]"
          >
            {dict.issueAndLaunchBtn}
          </button>
        </div>
      </div>
    </div>
  );
}

export function AccessPlanView({
  locale,
}: {
  readonly locale: Locale;
}): React.JSX.Element {
  return (
    <Suspense fallback={<div className="min-h-[240px]" />}>
      <AccessPlanInner locale={locale} />
    </Suspense>
  );
}
