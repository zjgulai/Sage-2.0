'use client';

import React, { useEffect, useMemo, useState } from 'react';
import Link from 'next/link';
import { storeFetchJson } from '@/lib/api-client';
import { localizeHref, pickLocale, type Locale } from '@/lib/i18n';
import {
  formatExecutionContextLabel,
  formatRunStateLabel,
} from '@/lib/formatters';
import {
  DEMO_API_KEYS,
  SYNTHETIC_REMOTE_RUNS,
  type RemoteRunRecordDto,
} from '@/lib/runtime-console-data';
import {
  resolveConsoleBalanceView,
  type LiveFundingSnapshot,
} from '@/lib/runtime-console-engine';
import { asNumber, asRecord } from '@/lib/store-api-mappers';
import { describeStoreError } from '@/lib/store-http';
import { DEVICE_CONSOLE_MESSAGES } from '@/locales/device-console.messages';
import { useRuntimeConsoleStore } from '@/stores/useRuntimeConsoleStore';
import { useSessionAccountStore } from '@/stores/useSessionAccountStore';
import { ConsoleSharedHeader } from '@/components/console/ConsoleSharedHeader';
import { CreditsAmount, Numeric } from '@/components/ui/Numeric';
import { HairlineCard, StatusBadge } from '@/components/ui/Primitives';

interface FundingBaseSnapshot extends LiveFundingSnapshot {}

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
  const runsLoading = useRuntimeConsoleStore((s) => s.runsLoading);
  const runsError = useRuntimeConsoleStore((s) => s.runsError);
  const runsScope = useRuntimeConsoleStore((s) => s.runsScope);
  const runsCounts = useRuntimeConsoleStore((s) => s.runsCounts);
  const apiKeys = useRuntimeConsoleStore((s) => s.apiKeys);
  const consoleMeta = useRuntimeConsoleStore((s) => s.consoleMeta);
  const keysError = useRuntimeConsoleStore((s) => s.keysError);
  const selectedWorkflowSlug = useRuntimeConsoleStore(
    (s) => s.selectedWorkflowSlug,
  );
  const loadRuns = useRuntimeConsoleStore((s) => s.loadRuns);
  const loadKeys = useRuntimeConsoleStore((s) => s.loadKeys);

  const [fundingBase, setFundingBase] = useState<FundingBaseSnapshot | null>(
    null,
  );
  const [overviewError, setOverviewError] = useState<string | null>(null);
  const [orgSnapshot, setOrgSnapshot] = useState<{
    readonly totalMembers: number;
    readonly seatCount: number;
    readonly assignedSeats: number;
  } | null>(null);
  const [demoPreviewEnabled, setDemoPreviewEnabled] = useState<boolean>(false);

  const isReviewView = mode === 'review';

  useEffect(() => {
    if (!authenticated) return;
    void loadRuns(isReviewView ? 'review' : 'all');
  }, [isReviewView, authenticated, loadRuns]);

  useEffect(() => {
    if (!authenticated) {
      setFundingBase(null);
      setOrgSnapshot(null);
      setOverviewError(null);
      return;
    }
    let cancelled = false;
    async function hydrateOverview(): Promise<void> {
      void loadKeys();
      let accountKind: 'business' | 'personal' | null = null;
      try {
        const fResp = await storeFetchJson<unknown>(
          `/api/store/funding?workflow=${encodeURIComponent(selectedWorkflowSlug)}`,
          { method: 'GET', timeoutMs: 4_000 },
        );
        const body = asRecord(fResp) ?? {};
        const funding = asRecord(body.funding);
        const availableRaw = funding?.available;
        const available =
          availableRaw === undefined || availableRaw === null
            ? NaN
            : asNumber(availableRaw, NaN);
        if (!cancelled && Number.isFinite(available)) {
          const capObj = asRecord(funding?.cap);
          const capLimit =
            capObj?.limit === undefined ? NaN : asNumber(capObj.limit, NaN);
          const account = asRecord(body.account);
          const roleRaw = typeof body.role === 'string' ? body.role : '';
          const snapshot: FundingBaseSnapshot = {
            available,
            ...(Number.isFinite(capLimit)
              ? { monthlyBudgetCap: capLimit }
              : {}),
            ...(typeof account?.name === 'string' && account.name
              ? { accountName: account.name }
              : {}),
            ...(account?.kind === 'business' || account?.kind === 'personal'
              ? { accountKind: account.kind }
              : {}),
            ...(roleRaw === 'owner' ||
            roleRaw === 'billing_admin' ||
            roleRaw === 'member'
              ? { role: roleRaw }
              : {}),
          };
          setFundingBase(snapshot);
          setOverviewError(null);
          accountKind = snapshot.accountKind ?? null;
        } else if (!cancelled) {
          setFundingBase(null);
          setOverviewError('INVALID_FUNDING_RESPONSE');
        }
      } catch (err) {
        if (!cancelled) {
          setFundingBase(null);
          setOverviewError(describeStoreError(err).text);
        }
        return;
      }

      if (accountKind !== 'business') {
        if (!cancelled) setOrgSnapshot(null);
        return;
      }
      try {
        const orgRaw = await storeFetchJson<unknown>('/api/billing/organization', {
          method: 'GET',
          timeoutMs: 4_000,
        });
        const org = asRecord(orgRaw);
        if (!cancelled && org) {
          setOrgSnapshot({
            totalMembers: asNumber(org.total_members),
            seatCount: asNumber(org.seat_count),
            assignedSeats: asNumber(org.assigned_seats),
          });
        }
      } catch (err) {
        if (!cancelled) {
          setOrgSnapshot(null);
          setOverviewError(describeStoreError(err).text);
        }
      }
    }
    void hydrateOverview();
    return () => {
      cancelled = true;
    };
  }, [authenticated, loadKeys, selectedWorkflowSlug]);

  const demoActive = demoPreviewEnabled && !authenticated;

  const liveFunding = useMemo<LiveFundingSnapshot | null>(() => {
    if (!fundingBase) return null;
    const reservedSum = storeRuns.reduce(
      (sum, r) => sum + (r.reservedCredits || 0),
      0,
    );
    return {
      ...fundingBase,
      ...(consoleMeta?.budget?.monthlyBudget != null &&
      fundingBase.monthlyBudgetCap === undefined
        ? { monthlyBudgetCap: consoleMeta.budget.monthlyBudget }
        : {}),
      reserved: reservedSum,
      monthCharged: consoleMeta?.budget?.monthUsed ?? 0,
    };
  }, [consoleMeta, fundingBase, storeRuns]);

  const balanceView = useMemo(
    () =>
      resolveConsoleBalanceView({
        authenticated,
        liveFunding,
      }),
    [authenticated, liveFunding],
  );

  const visibleRuns = useMemo<readonly RemoteRunRecordDto[]>(() => {
    if (demoActive) {
      return isReviewView
        ? SYNTHETIC_REMOTE_RUNS.filter(
            (r) => r.state === 'delivered' || r.appealState === 'open',
          )
        : SYNTHETIC_REMOTE_RUNS;
    }
    if (!authenticated) return [];
    return storeRuns;
  }, [authenticated, demoActive, isReviewView, storeRuns]);

  const visibleKeys = demoActive ? DEMO_API_KEYS : apiKeys;
  const activeKeysCount = visibleKeys.filter(
    (k) => k.status !== 'revoked',
  ).length;
  const keyLimit = consoleMeta?.limit ?? 20;

  const entityBadge = liveFunding
    ? liveFunding.accountName
      ? `${liveFunding.accountName} · ${liveFunding.accountKind === 'business' ? (locale === 'en' ? 'Enterprise' : '企业') : locale === 'en' ? 'Personal' : '个人'}`
      : locale === 'en'
        ? 'Active Billing Account'
        : '当前计费主体'
    : demoActive
      ? dict.overview.enterpriseSubjectValue
      : '—';

  const seatSummaryText =
    orgSnapshot && liveFunding?.accountKind === 'business'
      ? `${orgSnapshot.assignedSeats} / ${orgSnapshot.seatCount} (${locale === 'en' ? 'members' : '成员'} ${orgSnapshot.totalMembers})`
      : liveFunding && liveFunding.accountKind === 'personal'
        ? locale === 'en'
          ? 'Personal account (no org seats)'
          : '个人账户（无企业席位）'
        : demoActive
          ? dict.overview.seatSummaryValue
          : '—';

  return (
    <div className="space-y-6 pb-12">
      <ConsoleSharedHeader
        locale={locale}
        authenticated={authenticated}
        balanceView={balanceView}
        demoPreviewEnabled={demoPreviewEnabled}
        onToggleDemoPreview={() => setDemoPreviewEnabled((v) => !v)}
      />

      {overviewError && (
        <div
          role="alert"
          className="rounded-md border border-error/40 bg-error-soft px-4 py-2.5 text-xs font-medium text-error"
        >
          {overviewError}
        </div>
      )}
      {keysError && !demoActive && (
        <div
          role="alert"
          className="rounded-md border border-error/40 bg-error-soft px-4 py-2.5 text-xs font-medium text-error"
        >
          {keysError}
        </div>
      )}

      {mode === 'overview' && (
        <>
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

          <HairlineCard className="p-6">
            <div className="flex flex-wrap items-center justify-between gap-2">
              <h2 className="text-base font-semibold text-on-surface sm:text-lg">
                {dict.overview.enterpriseCardTitle}
              </h2>
              <StatusBadge tone="primary">{entityBadge}</StatusBadge>
            </div>

            <div className="mt-4 grid grid-cols-1 gap-3 md:grid-cols-3">
              <div className="rounded-md border border-border bg-surface-soft p-3.5">
                <div className="text-xs text-on-surface-muted">
                  {dict.overview.seatSummaryLabel}
                </div>
                <div className="mt-1 text-xs font-semibold text-on-surface tabular-nums sm:text-sm">
                  {seatSummaryText}
                </div>
              </div>

              <div className="rounded-md border border-border bg-surface-soft p-3.5">
                <div className="text-xs text-on-surface-muted">
                  {dict.overview.keyQuotaLabel}
                </div>
                <div className="mt-1 text-xs font-semibold text-on-surface tabular-nums sm:text-sm">
                  {authenticated || demoActive ? (
                    <Numeric value={`${activeKeysCount} / ${keyLimit}`} />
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

      <HairlineCard className="p-6">
        <div className="flex flex-wrap items-center justify-between gap-2">
          <div>
            <h1 className="text-lg font-semibold text-on-surface sm:text-xl">
              {isReviewView ? dict.runs.titleReview : dict.runs.titleAll}
            </h1>
            <p className="mt-1 text-xs text-on-surface-muted sm:text-sm">
              {isReviewView ? dict.runs.subtitleReview : dict.runs.subtitleAll}
            </p>
          </div>
          {(runsCounts || runsScope) && !demoActive && authenticated && (
            <div className="flex flex-wrap items-center gap-2 text-[11px] text-on-surface-muted tabular-nums">
              {runsScope && (
                <span className="rounded-full border border-border bg-surface-soft px-2.5 py-1">
                  {runsScope === 'account'
                    ? locale === 'en'
                      ? 'Account scope'
                      : '账户范围'
                    : locale === 'en'
                      ? 'My runs'
                      : '我的运行'}
                </span>
              )}
              {runsCounts && (
                <>
                  <span className="rounded-full border border-border bg-surface-soft px-2.5 py-1">
                    {locale === 'en' ? 'Pending review' : '待验收'}:{' '}
                    {runsCounts.review}
                  </span>
                  <span className="rounded-full border border-border bg-surface-soft px-2.5 py-1">
                    {locale === 'en' ? 'Open appeals' : '申诉中'}:{' '}
                    {runsCounts.appealsOpen}
                  </span>
                </>
              )}
            </div>
          )}
        </div>

        {runsError && !demoActive && (
          <p role="alert" className="mt-3 text-xs font-medium text-error">
            {runsError}
          </p>
        )}

        {runsLoading && visibleRuns.length === 0 ? (
          <div className="mt-5 rounded-md border border-border bg-surface-soft p-6 text-center text-xs text-on-surface-muted sm:text-sm">
            {locale === 'en' ? 'Loading runs…' : '正在加载运行记录…'}
          </div>
        ) : visibleRuns.length === 0 ? (
          <div className="mt-5 rounded-md border border-border bg-surface-soft p-6 text-center text-xs text-on-surface-muted sm:text-sm">
            {dict.runs.emptyState}
          </div>
        ) : (
          <>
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
                          {formatExecutionContextLabel(run.executionContext, locale)}
                          {run.boundMatterRef ? ` · ${run.boundMatterRef}` : ''}
                        </div>
                      </td>
                      <td className="py-3.5 pr-4">
                        <StatusBadge
                          tone={run.state === 'delivered' ? 'success' : 'warning'}
                        >
                          {formatRunStateLabel(run.state, locale)}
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
                      {formatRunStateLabel(run.state, locale)}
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
