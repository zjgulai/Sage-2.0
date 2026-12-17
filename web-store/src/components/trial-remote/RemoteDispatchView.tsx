'use client';

import React, { useState } from 'react';
import Link from 'next/link';
import { storeFetchJson } from '@/lib/api-client';
import { localizeHref, pickLocale, type Locale } from '@/lib/i18n';
import type { StopAndReleaseAuditInput } from '@/lib/runtime-console-engine';
import { TRIAL_REMOTE_MESSAGES } from '@/locales/trial-remote.messages';
import { useRuntimeConsoleStore } from '@/stores/useRuntimeConsoleStore';
import { TrialRemoteSubNav } from '@/components/shell/SubNavBars';
import { ThumbZoneActionBar } from '@/components/shell/ThumbZoneActionBar';
import { StopReleaseAuditBanner } from '@/components/trial-remote/RunStopAndMatterPanels';
import { CreditsAmount, Numeric } from '@/components/ui/Numeric';
import { HairlineCard, StatusBadge } from '@/components/ui/Primitives';

export function RemoteDispatchView({
  locale,
}: {
  readonly locale: Locale;
}): React.JSX.Element {
  const dict = pickLocale(TRIAL_REMOTE_MESSAGES, locale).remote;
  const runs = useRuntimeConsoleStore((s) => s.runs);
  const runStartPhase = useRuntimeConsoleStore((s) => s.runStartPhase);
  const applyRunStopAudit = useRuntimeConsoleStore((s) => s.applyRunStopAudit);

  const [refreshMessage, setRefreshMessage] = useState<string | null>(null);
  const isUnknownSubmitLocked = runStartPhase === 'UNKNOWN_PENDING_VERIFY';

  async function handleRefreshStatus(): Promise<void> {
    try {
      await storeFetchJson('/api/store/runs?view=all&offset=0', {
        method: 'GET',
        timeoutMs: 4_000,
      });
    } catch {
      // Deterministic snapshot remains visible offline.
    }
    setRefreshMessage(dict.refreshedToast);
  }

  async function handleStopRun(
    runNumber: string,
    reservedCredits: number,
  ): Promise<void> {
    try {
      const resp = await storeFetchJson<{
        readonly stop_and_release_audit?: StopAndReleaseAuditInput;
      }>(`/api/store/v1/runs/${encodeURIComponent(runNumber)}/stop`, {
        method: 'POST',
        body: {},
        timeoutMs: 4_500,
      });
      if (resp?.stop_and_release_audit) {
        applyRunStopAudit(runNumber, resp.stop_and_release_audit);
        return;
      }
    } catch {
      // Fall back to honest two-step stop_requested + held audit when backend is offline.
    }
    applyRunStopAudit(runNumber, {
      execution_stop_state: 'stop_requested',
      reservation_release_state: 'held',
      reserved_credits: reservedCredits,
      settled_credits: 0,
      released_credits: 0,
    });
  }

  return (
    <div className="space-y-8 pb-20 md:pb-8">
      <TrialRemoteSubNav locale={locale} />

      {/* Standalone Isolation Hero */}
      <HairlineCard elevated className="p-6 sm:p-8">
        <StatusBadge tone="primary">{dict.standaloneBadge}</StatusBadge>
        <h1 className="mt-3 text-2xl font-semibold tracking-tight text-on-surface sm:text-3xl">
          {dict.title}
        </h1>
        <p className="mt-2 max-w-3xl text-sm leading-relaxed text-on-surface-muted sm:text-base">
          {dict.subtitle}
        </p>

        {isUnknownSubmitLocked && (
          <div
            role="alert"
            className="mt-4 rounded-md border border-border bg-warning-soft p-3.5 text-xs font-medium text-warning sm:text-sm"
          >
            {dict.unknownLockBanner}
          </div>
        )}

        <div className="mt-6 flex flex-wrap items-center gap-3">
          {isUnknownSubmitLocked ? (
            <button
              type="button"
              disabled
              className="min-h-[44px] cursor-not-allowed rounded-full bg-surface-soft px-5 text-xs font-medium text-on-surface-muted opacity-60 sm:text-sm"
            >
              {dict.primaryNewRunCta}
            </button>
          ) : (
            <Link
              href={localizeHref('/run/', locale)}
              className="inline-flex min-h-[44px] items-center rounded-full bg-primary px-5 text-xs font-medium text-on-primary hover:bg-primary-hover sm:text-sm"
            >
              {dict.primaryNewRunCta}
            </Link>
          )}
          <button
            type="button"
            onClick={() => void handleRefreshStatus()}
            className="inline-flex min-h-[44px] items-center rounded-full border border-border bg-surface px-5 text-xs font-medium text-on-surface hover:bg-surface-soft sm:text-sm"
          >
            {dict.actionRefresh}
          </button>
          <Link
            href={localizeHref('/device/', locale)}
            className="inline-flex min-h-[44px] items-center rounded-full border border-border bg-surface-soft px-4 text-xs font-medium text-primary-text hover:bg-surface-tint sm:text-sm"
          >
            {dict.mcpDocsJumpCta}
          </Link>
        </div>

        {refreshMessage && (
          <p className="mt-3 text-xs font-medium text-success">
            {refreshMessage}
          </p>
        )}

        {/* 4-Action Closed-Loop Strip */}
        <div className="mt-6 border-t border-border pt-5">
          <div className="text-xs font-semibold uppercase tracking-wider text-on-surface-muted">
            {dict.controlLoopTitle}
          </div>
          <div className="mt-3 grid grid-cols-1 gap-2.5 sm:grid-cols-2 lg:grid-cols-4">
            {[
              dict.actionSubmit,
              dict.actionRefresh,
              dict.actionStop,
              dict.actionViewArtifact,
            ].map((stepText) => (
              <div
                key={stepText}
                className="rounded-md border border-border bg-surface-soft px-3.5 py-2.5 text-xs font-medium text-on-surface"
              >
                {stepText}
              </div>
            ))}
          </div>
        </div>
      </HairlineCard>

      {/* Remote Jobs & 72h Acceptance History */}
      <section className="space-y-4">
        <h2 className="text-lg font-semibold text-on-surface sm:text-xl">
          {dict.historyTitle}
        </h2>

        <div className="space-y-4">
          {runs.map((run) => {
            const stateTone =
              run.state === 'delivered'
                ? 'success'
                : run.state === 'running' || run.state === 'queued'
                  ? 'primary'
                  : 'warning';
            return (
              <HairlineCard key={run.runNumber} className="p-5 sm:p-6">
                <div className="flex flex-col justify-between gap-3 sm:flex-row sm:items-center">
                  <div>
                    <div className="flex flex-wrap items-center gap-2">
                      <Numeric
                        mono
                        value={run.runNumber}
                        className="text-sm font-semibold text-on-surface"
                      />
                      <StatusBadge tone={stateTone}>{run.state}</StatusBadge>
                      <StatusBadge tone="neutral">
                        {run.executionContext === 'matter_linked' &&
                        run.boundMatterRef
                          ? `${dict.contextMatterLinked} ${run.boundMatterRef}`
                          : dict.contextStandalone}
                      </StatusBadge>
                    </div>
                    <h3 className="mt-1.5 text-base font-semibold text-on-surface">
                      {locale === 'en'
                        ? run.workflowNameEn
                        : run.workflowNameZh}
                    </h3>
                    <div className="mt-1 flex flex-wrap items-center gap-3 text-xs text-on-surface-muted">
                      <Numeric value={run.createdAt} />
                      <span>
                        · {dict.unitsLabel} <Numeric value={run.unitsCount} />
                      </span>
                      <span>
                        · {dict.reservedLabel}{' '}
                        <CreditsAmount amount={run.reservedCredits} />
                      </span>
                      <span>
                        · {dict.chargedLabel}{' '}
                        <CreditsAmount amount={run.chargedCredits} />
                      </span>
                    </div>
                  </div>

                  <div className="flex flex-wrap items-center gap-2">
                    {(run.state === 'running' || run.state === 'queued') && (
                      <button
                        type="button"
                        onClick={() =>
                          void handleStopRun(run.runNumber, run.reservedCredits)
                        }
                        className="inline-flex min-h-[40px] items-center rounded-full border border-border bg-warning-soft px-4 text-xs font-medium text-warning hover:opacity-90"
                      >
                        {dict.stopButton}
                      </button>
                    )}
                    <Link
                      href={localizeHref(
                        `/run/?no=${encodeURIComponent(run.runNumber)}`,
                        locale,
                      )}
                      className="inline-flex min-h-[40px] items-center rounded-full border border-border bg-surface px-4 text-xs font-medium text-primary-text hover:bg-surface-tint"
                    >
                      {dict.viewDeliverableCta}
                    </Link>
                  </div>
                </div>

                {run.stopAudit && (
                  <div className="mt-4">
                    <StopReleaseAuditBanner
                      locale={locale}
                      audit={run.stopAudit}
                    />
                  </div>
                )}
              </HairlineCard>
            );
          })}
        </div>
      </section>

      {/* Bottom Zero-Credential Standalone Professional Workbench Jump Card */}
      <HairlineCard tinted className="p-6">
        <h2 className="text-base font-semibold text-on-surface sm:text-lg">
          {dict.workbenchCardTitle}
        </h2>
        <p className="mt-2 max-w-3xl text-xs leading-relaxed text-on-surface-muted sm:text-sm">
          {dict.workbenchCardDesc}
        </p>
        <div className="mt-4 flex flex-wrap items-center gap-3">
          <Link
            href={localizeHref('/access/', locale)}
            className="inline-flex min-h-[40px] items-center rounded-full bg-primary px-4 text-xs font-medium text-on-primary hover:bg-primary-hover"
          >
            {dict.workbenchAccessCta}
          </Link>
          <Link
            href={localizeHref('/device/', locale)}
            className="inline-flex min-h-[40px] items-center rounded-full border border-border bg-surface px-4 text-xs font-medium text-on-surface hover:bg-surface-soft"
          >
            {dict.workbenchDeviceCta}
          </Link>
        </div>
      </HairlineCard>

      <ThumbZoneActionBar
        summaryLabel={dict.mobileBarSummary}
        primaryLabel={dict.mobileBarPrimary}
        primaryHref={localizeHref('/run/', locale)}
        secondaryLabel={dict.mobileBarSecondary}
        secondaryHref={localizeHref('/trial/', locale)}
      />
    </div>
  );
}
