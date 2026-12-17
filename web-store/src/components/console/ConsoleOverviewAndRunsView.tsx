'use client';

import React, { useEffect, useMemo, useState } from 'react';
import Link from 'next/link';
import { storeFetchJson } from '@/lib/api-client';
import { localizeHref, pickLocale, type Locale } from '@/lib/i18n';
import {
  resolveConsoleBalanceView,
  type LiveFundingSnapshot,
} from '@/lib/runtime-console-engine';
import { DEVICE_CONSOLE_MESSAGES } from '@/locales/device-console.messages';
import { useRuntimeConsoleStore } from '@/stores/useRuntimeConsoleStore';
import { useSessionAccountStore } from '@/stores/useSessionAccountStore';
import { ConsoleSharedHeader } from '@/components/console/ConsoleSharedHeader';
import { CreditsAmount, Numeric } from '@/components/ui/Numeric';
import { HairlineCard, StatusBadge } from '@/components/ui/Primitives';

export function ConsoleOverviewAndRunsView({
  locale,
  mode,
}: {
  readonly locale: Locale;
  readonly mode: 'overview' | 'runs' | 'review';
}): React.JSX.Element {
  const dict = pickLocale(DEVICE_CONSOLE_MESSAGES, locale).console;
  const authenticated = useSessionAccountStore((s) => s.authenticated);
  const storeRuns = useRuntimeConsoleStore((s) => s.runs);
  const apiKeys = useRuntimeConsoleStore((s) => s.apiKeys);

  const [liveFunding, setLiveFunding] = useState<LiveFundingSnapshot | null>(
    null,
  );
  const [demoPreviewEnabled, setDemoPreviewEnabled] = useState<boolean>(false);

  useEffect(() => {
    let cancelled = false;
    async function hydrateConsole(): Promise<void> {
      try {
        const viewParam = mode === 'review' ? 'review' : 'all';
        await storeFetchJson(`/api/store/runs?view=${viewParam}&offset=0`, {
          method: 'GET',
          timeoutMs: 3_500,
        });
      } catch {
        // Offline/guest handled cleanly below.
      }
      if (!authenticated) {
        return;
      }
      try {
        const fResp = await storeFetchJson<{
          readonly funding?: {
            readonly available?: number;
            readonly cap?: number;
          };
          readonly account?: {
            readonly name?: string;
            readonly kind?: 'personal' | 'business';
          };
          readonly role?: 'owner' | 'billing_admin' | 'member';
        }>('/api/store/funding', { method: 'GET', timeoutMs: 3_500 });
        if (
          !cancelled &&
          typeof fResp?.funding?.available === 'number'
        ) {
          const snapshot: LiveFundingSnapshot = {
            available: fResp.funding.available,
            ...(typeof fResp.funding.cap === 'number'
              ? { monthlyBudgetCap: fResp.funding.cap }
              : {}),
            ...(fResp.account?.name ? { accountName: fResp.account.name } : {}),
            ...(fResp.account?.kind ? { accountKind: fResp.account.kind } : {}),
            ...(fResp.role ? { role: fResp.role } : {}),
          };
          setLiveFunding(snapshot);
        }
      } catch {
        // Keep unverified empty ledger when API is unreachable.
      }
    }
    void hydrateConsole();
    return () => {
      cancelled = true;
    };
  }, [authenticated, mode]);

  const balanceView = useMemo(
    () =>
      resolveConsoleBalanceView({
        authenticated,
        liveFunding,
      }),
    [authenticated, liveFunding],
  );

  const visibleRuns = useMemo(() => {
    if (!authenticated && !demoPreviewEnabled) {
      return [];
    }
    if (mode === 'review') {
      return storeRuns.filter(
        (r) => r.state === 'delivered' || r.appealState === 'open',
      );
    }
    return storeRuns;
  }, [authenticated, demoPreviewEnabled, mode, storeRuns]);

  const activeKeysCount = apiKeys.filter((k) => k.status !== 'revoked').length;

  return (
    <div className="space-y-6 pb-12">
      <ConsoleSharedHeader
        locale={locale}
        authenticated={authenticated}
        balanceView={balanceView}
        demoPreviewEnabled={demoPreviewEnabled}
        onToggleDemoPreview={() => setDemoPreviewEnabled((v) => !v)}
      />

      {mode === 'overview' && (
        <>
          {/* Ledger Metric Strip — Strictly Zero Fake Balances in Guest/Empty State */}
          <HairlineCard elevated className="p-6">
            <h1 className="text-xl font-semibold text-on-surface sm:text-2xl">
              {dict.overview.title}
            </h1>
            <p className="mt-1.5 text-xs text-on-surface-muted sm:text-sm">
              {dict.overview.subtitle}
            </p>

            <div className="mt-5 grid grid-cols-1 gap-3 sm:grid-cols-3">
              <div className="rounded-md border border-border bg-surface-soft p-4">
                <div className="text-xs text-on-surface-muted">
                  {dict.overview.availableLabel}
                </div>
                <div className="mt-1.5 text-lg font-semibold text-on-surface tabular-nums">
                  {balanceView.showNumericBalances &&
                  balanceView.availableCredits !== null ? (
                    <CreditsAmount amount={balanceView.availableCredits} />
                  ) : (
                    <Numeric value="—" />
                  )}
                </div>
              </div>

              <div className="rounded-md border border-border bg-surface-soft p-4">
                <div className="text-xs text-on-surface-muted">
                  {dict.overview.reservedLabel}
                </div>
                <div className="mt-1.5 text-lg font-semibold text-on-surface tabular-nums">
                  {balanceView.showNumericBalances &&
                  balanceView.reservedCredits !== null ? (
                    <CreditsAmount amount={balanceView.reservedCredits} />
                  ) : (
                    <Numeric value="—" />
                  )}
                </div>
              </div>

              <div className="rounded-md border border-border bg-surface-soft p-4">
                <div className="text-xs text-on-surface-muted">
                  {dict.overview.monthUsedLabel}
                </div>
                <div className="mt-1.5 text-lg font-semibold text-on-surface tabular-nums">
                  {balanceView.showNumericBalances &&
                  balanceView.monthChargedCredits !== null ? (
                    <CreditsAmount amount={balanceView.monthChargedCredits} />
                  ) : (
                    <Numeric value="—" />
                  )}
                </div>
              </div>
            </div>
          </HairlineCard>

          {/* Read-Only Enterprise Seat & Governance Quota Overview */}
          <HairlineCard className="p-6">
            <div className="flex flex-wrap items-center justify-between gap-2">
              <h2 className="text-base font-semibold text-on-surface sm:text-lg">
                {dict.overview.enterpriseCardTitle}
              </h2>
              <StatusBadge tone="primary">
                {dict.overview.enterpriseSubjectValue}
              </StatusBadge>
            </div>

            <div className="mt-4 grid grid-cols-1 gap-3 md:grid-cols-3">
              <div className="rounded-md border border-border bg-surface-soft p-3.5">
                <div className="text-xs text-on-surface-muted">
                  {dict.overview.seatSummaryLabel}
                </div>
                <div className="mt-1 text-xs font-semibold text-on-surface tabular-nums sm:text-sm">
                  {authenticated || demoPreviewEnabled ? (
                    <Numeric value={dict.overview.seatSummaryValue} />
                  ) : (
                    <Numeric value="—" />
                  )}
                </div>
              </div>

              <div className="rounded-md border border-border bg-surface-soft p-3.5">
                <div className="text-xs text-on-surface-muted">
                  {dict.overview.keyQuotaLabel}
                </div>
                <div className="mt-1 text-xs font-semibold text-on-surface tabular-nums sm:text-sm">
                  {authenticated || demoPreviewEnabled ? (
                    <Numeric value={`${activeKeysCount} / 20`} />
                  ) : (
                    <Numeric value="—" />
                  )}
                </div>
              </div>

              <div className="rounded-md border border-border bg-surface-tint p-3.5">
                <div className="text-xs text-primary-text">
                  {locale === 'en' ? 'Action Ceiling' : '外发权限上限'}
                </div>
                <div className="mt-1 text-xs font-semibold text-on-surface">
                  {dict.overview.permissionCapValue}
                </div>
              </div>
            </div>
          </HairlineCard>
        </>
      )}

      {/* Runs / 72h Review & Appeal Queue Table (Desktop Table -> 390px Stacked Cards) */}
      <HairlineCard className="p-6">
        <h1 className="text-lg font-semibold text-on-surface sm:text-xl">
          {mode === 'review' ? dict.runs.titleReview : dict.runs.titleAll}
        </h1>
        <p className="mt-1 text-xs text-on-surface-muted sm:text-sm">
          {mode === 'review' ? dict.runs.subtitleReview : dict.runs.subtitleAll}
        </p>

        {visibleRuns.length === 0 ? (
          <div className="mt-5 rounded-md border border-border bg-surface-soft p-6 text-center text-xs text-on-surface-muted sm:text-sm">
            {dict.runs.emptyState}
          </div>
        ) : (
          <>
            {/* Desktop Semantic Table */}
            <div className="mt-5 hidden overflow-x-auto md:block">
              <table className="w-full border-collapse text-left text-xs sm:text-sm">
                <thead>
                  <tr className="border-b border-border text-on-surface-muted">
                    <th className="py-2.5 pr-4 font-medium">{dict.runs.colRunNo}</th>
                    <th className="py-2.5 pr-4 font-medium">{dict.runs.colWorkflow}</th>
                    <th className="py-2.5 pr-4 font-medium">{dict.runs.colState}</th>
                    <th className="py-2.5 pr-4 font-medium">{dict.runs.colCredits}</th>
                    <th className="py-2.5 text-right font-medium">{dict.runs.colAction}</th>
                  </tr>
                </thead>
                <tbody className="divide-y divide-border">
                  {visibleRuns.map((run) => (
                    <tr key={run.runNumber}>
                      <td className="py-3.5 pr-4">
                        <Numeric
                          mono
                          value={run.runNumber}
                          className="block font-semibold text-on-surface"
                        />
                        <Numeric
                          value={run.createdAt}
                          className="text-xs text-on-surface-muted"
                        />
                      </td>
                      <td className="py-3.5 pr-4">
                        <div className="font-medium text-on-surface">
                          {locale === 'en'
                            ? run.workflowNameEn
                            : run.workflowNameZh}
                        </div>
                        <div className="text-xs text-on-surface-muted">
                          {run.executionContext}
                          {run.boundMatterRef ? ` · ${run.boundMatterRef}` : ''}
                        </div>
                      </td>
                      <td className="py-3.5 pr-4">
                        <StatusBadge
                          tone={
                            run.state === 'delivered' ? 'success' : 'warning'
                          }
                        >
                          {run.state}
                        </StatusBadge>
                        {run.remainingAppealHours > 0 && (
                          <span className="ml-2 text-xs text-on-surface-muted tabular-nums">
                            72h (<Numeric value={`${run.remainingAppealHours}h`} />)
                          </span>
                        )}
                      </td>
                      <td className="py-3.5 pr-4 tabular-nums">
                        <CreditsAmount amount={run.reservedCredits} /> /{' '}
                        <CreditsAmount amount={run.chargedCredits} />
                      </td>
                      <td className="py-3.5 text-right">
                        <Link
                          href={localizeHref(
                            `/run/?no=${encodeURIComponent(run.runNumber)}`,
                            locale,
                          )}
                          className="font-medium text-primary-text hover:underline"
                        >
                          {dict.runs.openRunCta}
                        </Link>
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>

            {/* 390px Mobile Overflow-Free Stacked Card Stream */}
            <div className="mt-4 space-y-3 md:hidden">
              {visibleRuns.map((run) => (
                <div
                  key={run.runNumber}
                  className="rounded-md border border-border bg-surface-soft p-4"
                >
                  <div className="flex items-center justify-between gap-2">
                    <Numeric
                      mono
                      value={run.runNumber}
                      className="text-xs font-semibold text-on-surface"
                    />
                    <StatusBadge
                      tone={run.state === 'delivered' ? 'success' : 'warning'}
                    >
                      {run.state}
                    </StatusBadge>
                  </div>
                  <div className="mt-1.5 text-sm font-semibold text-on-surface">
                    {locale === 'en' ? run.workflowNameEn : run.workflowNameZh}
                  </div>
                  <div className="mt-2 flex flex-wrap items-center justify-between gap-2 text-xs text-on-surface-muted">
                    <span>
                      <CreditsAmount amount={run.reservedCredits} /> /{' '}
                      <CreditsAmount amount={run.chargedCredits} />
                    </span>
                    <Link
                      href={localizeHref(
                        `/run/?no=${encodeURIComponent(run.runNumber)}`,
                        locale,
                      )}
                      className="font-medium text-primary-text"
                    >
                      {dict.runs.openRunCta}
                    </Link>
                  </div>
                </div>
              ))}
            </div>
          </>
        )}
      </HairlineCard>
    </div>
  );
}
