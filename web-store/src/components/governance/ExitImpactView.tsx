'use client';

import React, { useEffect } from 'react';
import { storeFetchJson } from '@/lib/api-client';
import {
  SYNTHETIC_EXIT_RECORDS,
  SYNTHETIC_HANDOVER_CANDIDATES,
  type ExitGovernanceRecord,
} from '@/lib/governance-data';
import type { ExitStepKey } from '@/lib/governance-engine';
import { pickLocale, type Locale } from '@/lib/i18n';
import { GOVERNANCE_MESSAGES } from '@/locales/governance.messages';
import {
  GovernanceEmptyOrPaginationFooter,
  GovernanceFilterBar,
  useGovernanceFilteredPagination,
} from '@/components/governance/GovernanceFilterShell';
import { Numeric } from '@/components/ui/Numeric';
import { HairlineCard, StatusBadge } from '@/components/ui/Primitives';
import { useGovernanceCenterStore } from '@/stores/useGovernanceCenterStore';

const ORDERED_EXIT_STEP_KEYS: readonly ExitStepKey[] = [
  'revoke_delegation',
  'stop_inflight_and_triggers',
  'reconcile_obligations',
  'unmount_workspace_refs',
  'terminate_commercial_license',
  'export_and_purge_request',
];

export function ExitImpactView({
  locale,
}: {
  readonly locale: Locale;
}): React.JSX.Element {
  const dict = pickLocale(GOVERNANCE_MESSAGES, locale).exit;

  const selectedExitSlug = useGovernanceCenterStore((s) => s.selectedExitSlug);
  const selectedExitSteps = useGovernanceCenterStore(
    (s) => s.selectedExitSteps,
  );
  const handoverAssignee = useGovernanceCenterStore((s) => s.handoverAssignee);
  const exitPhase = useGovernanceCenterStore((s) => s.exitPhase);
  const exitValidationError = useGovernanceCenterStore(
    (s) => s.exitValidationError,
  );
  const issuedExitCode = useGovernanceCenterStore((s) => s.issuedExitCode);

  const setSelectedExitSlug = useGovernanceCenterStore(
    (s) => s.setSelectedExitSlug,
  );
  const toggleExitStep = useGovernanceCenterStore((s) => s.toggleExitStep);
  const setHandoverAssignee = useGovernanceCenterStore(
    (s) => s.setHandoverAssignee,
  );
  const submitExitOrder = useGovernanceCenterStore((s) => s.submitExitOrder);
  const verifyPendingExitOrder = useGovernanceCenterStore(
    (s) => s.verifyPendingExitOrder,
  );

  const fp = useGovernanceFilteredPagination(SYNTHETIC_EXIT_RECORDS);

  const activeExitRecord: ExitGovernanceRecord =
    SYNTHETIC_EXIT_RECORDS.find((r) => r.slug === selectedExitSlug) ??
    SYNTHETIC_EXIT_RECORDS[0]!;

  // Best-effort side-effect-free preview call when switching target capability
  useEffect(() => {
    void storeFetchJson('/api/store/v1/governance/exit/preview', {
      method: 'POST',
      body: { slug: activeExitRecord.slug, request_data_purge: false },
      timeoutMs: 3_500,
    }).catch(() => {
      // Offline / static export mode relies on deterministic synthetic preview locks.
    });
  }, [activeExitRecord.slug]);

  const isLockedUnknown = exitPhase === 'UNKNOWN_PENDING_VERIFY';
  const isSubmitting = exitPhase === 'SUBMITTING';
  const canSubmit =
    !isLockedUnknown &&
    !isSubmitting &&
    handoverAssignee.trim().length > 0 &&
    selectedExitSteps.length > 0;

  return (
    <div className="space-y-5">
      {/* Hero */}
      <HairlineCard elevated className="space-y-3 p-5 sm:p-6">
        <StatusBadge tone="primary">{dict.badge}</StatusBadge>
        <h1 className="text-2xl font-semibold tracking-tight text-on-surface sm:text-3xl">
          {dict.title}
        </h1>
        <p className="max-w-3xl text-xs leading-relaxed text-on-surface-muted sm:text-sm">
          {dict.subtitle}
        </p>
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

      {/* Target Capability Selector Cards */}
      {fp.pagedItems.length > 0 && (
        <div className="grid grid-cols-1 gap-3 md:grid-cols-3">
          {fp.pagedItems.map((rec) => {
            const active = rec.slug === activeExitRecord.slug;
            return (
              <button
                key={rec.slug}
                type="button"
                onClick={() => setSelectedExitSlug(rec.slug)}
                className={`flex flex-col items-start justify-between rounded-md border p-4 text-left text-xs spring-transition ${
                  active
                    ? 'border-primary bg-surface-tint shadow-apple-sm'
                    : 'border-border bg-surface hover:bg-surface-soft'
                }`}
              >
                <div className="w-full space-y-1.5">
                  <div className="font-semibold text-on-surface">
                    {locale === 'en' ? rec.nameEn : rec.nameZh}
                  </div>
                  <div className="flex flex-wrap gap-2 text-[11px] text-on-surface-muted tabular-nums">
                    <span>
                      {locale === 'en' ? 'In-flight' : '在途'}:{' '}
                      <Numeric value={rec.inflightRunsCount} />
                    </span>
                    <span>
                      {locale === 'en' ? 'Shared Locks' : '共享锁'}:{' '}
                      <Numeric value={rec.sharedLocks.length} />
                    </span>
                    <span>
                      {locale === 'en' ? 'Deliverables' : '可导出成果'}:{' '}
                      <Numeric value={rec.exportableDeliverablesCount} />
                    </span>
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

      {/* 6 Indivisible Independent Exit Steps Matrix + #WO-108 Shared Lock + Handover Assignee */}
      <HairlineCard className="space-y-5 p-5 sm:p-6">
        <div className="flex flex-wrap items-center justify-between gap-2">
          <h2 className="text-base font-semibold text-on-surface">
            {dict.stepsHeading} ·{' '}
            {locale === 'en'
              ? activeExitRecord.nameEn
              : activeExitRecord.nameZh}
          </h2>
          <span className="text-xs text-on-surface-muted tabular-nums">
            <Numeric value={selectedExitSteps.length} /> / <Numeric value={6} />
          </span>
        </div>

        <div className="grid grid-cols-1 gap-3 md:grid-cols-2">
          {ORDERED_EXIT_STEP_KEYS.map((stepKey) => {
            const checked = selectedExitSteps.includes(stepKey);
            const meta = dict.steps[stepKey];
            return (
              <label
                key={stepKey}
                className={`flex cursor-pointer items-start gap-3 rounded-md border p-3.5 text-xs spring-transition ${
                  checked
                    ? 'border-primary bg-surface-tint/60'
                    : 'border-border bg-surface-soft'
                }`}
              >
                <input
                  type="checkbox"
                  disabled={isLockedUnknown}
                  checked={checked}
                  onChange={() => toggleExitStep(stepKey)}
                  className="mt-0.5 h-4 w-4 accent-primary"
                />
                <div>
                  <div className="font-semibold text-on-surface">
                    {meta.title}
                  </div>
                  <p className="mt-1 leading-relaxed text-on-surface-muted">
                    {meta.desc}
                  </p>
                </div>
              </label>
            );
          })}
        </div>

        {/* Cross-Work-Order Shared Dependency Protection Lock Panel (e.g. #WO-108) */}
        <div className="space-y-3 rounded-md border border-border bg-surface-soft p-4 text-xs">
          <h3 className="font-semibold text-on-surface">
            {dict.sharedLockHeading}
          </h3>
          {activeExitRecord.sharedLocks.length === 0 ? (
            <p className="text-on-surface-muted">{dict.sharedLockNone}</p>
          ) : (
            <ul className="space-y-2.5">
              {activeExitRecord.sharedLocks.map((lock) => (
                <li
                  key={lock.componentSlug}
                  data-shared-lock-item={lock.componentSlug}
                  className="flex flex-wrap items-center justify-between gap-3 rounded-md border border-primary/35 bg-surface px-3.5 py-2.5"
                >
                  <div className="flex items-start gap-2.5">
                    <input
                      type="checkbox"
                      disabled
                      checked={false}
                      aria-label={`Locked ${lock.componentSlug}`}
                      className="mt-0.5 h-4 w-4 cursor-not-allowed opacity-40"
                    />
                    <div>
                      <div className="font-semibold text-on-surface">
                        {locale === 'en'
                          ? lock.componentNameEn
                          : lock.componentNameZh}{' '}
                        <code className="ml-1 rounded bg-surface-tint px-1.5 py-0.5 font-mono text-[11px] text-primary-text tabular-nums">
                          {lock.lockedByWorkOrderRef}
                        </code>
                      </div>
                      <div className="mt-0.5 text-[11px] text-on-surface-muted">
                        {locale === 'en'
                          ? lock.lockedByConsumerEn
                          : lock.lockedByConsumerZh}
                      </div>
                    </div>
                  </div>

                  <StatusBadge tone="primary">{dict.sharedLockBadge}</StatusBadge>
                </li>
              ))}
            </ul>
          )}
        </div>

        {/* Mandatory Handover Assignee Field */}
        <div className="space-y-2 rounded-md border border-border bg-surface-soft p-4 text-xs">
          <label className="block space-y-1.5">
            <span className="font-semibold text-on-surface">
              {dict.handoverLabel}
            </span>
            <input
              type="text"
              disabled={isLockedUnknown}
              value={handoverAssignee}
              onChange={(e) => setHandoverAssignee(e.target.value)}
              placeholder={dict.handoverPlaceholder}
              className="min-h-[40px] w-full rounded border border-border bg-surface px-3 text-xs text-on-surface"
            />
          </label>
          <div className="flex flex-wrap gap-1.5 pt-1">
            {SYNTHETIC_HANDOVER_CANDIDATES.map((cand) => (
              <button
                key={cand.memberId}
                type="button"
                disabled={isLockedUnknown}
                onClick={() =>
                  setHandoverAssignee(
                    locale === 'en' ? cand.labelEn : cand.labelZh,
                  )
                }
                className="rounded-full border border-border bg-surface px-3 py-1 text-[11px] text-on-surface-muted hover:bg-surface-tint hover:text-primary-text"
              >
                + {locale === 'en' ? cand.labelEn : cand.labelZh}
              </button>
            ))}
          </div>
        </div>

        {exitValidationError && (
          <div
            role="alert"
            className="rounded-md border border-error/40 bg-error-soft px-4 py-2.5 text-xs font-medium text-error"
          >
            {exitValidationError}
          </div>
        )}

        {exitPhase === 'COMPLETED' && issuedExitCode && (
          <div
            data-exit-order-completed="true"
            className="rounded-md border border-success/40 bg-success-soft px-4 py-3 text-xs font-medium text-success"
          >
            {dict.completedExitPrefix}{' '}
            <code className="font-mono font-semibold tabular-nums">
              {issuedExitCode}
            </code>
          </div>
        )}

        <div className="flex justify-end gap-3">
          {isLockedUnknown ? (
            <button
              type="button"
              onClick={() => void verifyPendingExitOrder()}
              className="inline-flex min-h-[44px] items-center rounded-full bg-warning px-5 text-xs font-medium text-on-primary"
            >
              {dict.unknownVerifyBtn}
            </button>
          ) : (
            <button
              type="button"
              data-exit-submit-btn="true"
              disabled={!canSubmit}
              onClick={() => void submitExitOrder(activeExitRecord.sharedLocks)}
              className="inline-flex min-h-[44px] items-center rounded-full bg-primary px-6 text-xs font-medium text-on-primary hover:bg-primary-hover disabled:cursor-not-allowed disabled:opacity-45 sm:text-sm"
            >
              {isSubmitting ? dict.submittingExitBtn : dict.submitExitBtn}
            </button>
          )}
        </div>
      </HairlineCard>
    </div>
  );
}
