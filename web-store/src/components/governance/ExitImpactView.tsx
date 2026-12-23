'use client';

import React, { useEffect } from 'react';
import {
  SYNTHETIC_EXIT_RECORDS,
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
  const handoverCandidates = useGovernanceCenterStore(
    (s) => s.handoverCandidates,
  );
  const handoverLoading = useGovernanceCenterStore((s) => s.handoverLoading);
  const handoverError = useGovernanceCenterStore((s) => s.handoverError);
  const exitPreview = useGovernanceCenterStore((s) => s.exitPreview);
  const exitPreviewLoading = useGovernanceCenterStore(
    (s) => s.exitPreviewLoading,
  );
  const exitPreviewError = useGovernanceCenterStore((s) => s.exitPreviewError);

  const setSelectedExitSlug = useGovernanceCenterStore(
    (s) => s.setSelectedExitSlug,
  );
  const toggleExitStep = useGovernanceCenterStore((s) => s.toggleExitStep);
  const setHandoverAssignee = useGovernanceCenterStore(
    (s) => s.setHandoverAssignee,
  );
  const loadHandoverCandidates = useGovernanceCenterStore(
    (s) => s.loadHandoverCandidates,
  );
  const loadExitPreview = useGovernanceCenterStore((s) => s.loadExitPreview);
  const submitExitOrder = useGovernanceCenterStore((s) => s.submitExitOrder);
  const verifyPendingExitOrder = useGovernanceCenterStore(
    (s) => s.verifyPendingExitOrder,
  );

  const fp = useGovernanceFilteredPagination(SYNTHETIC_EXIT_RECORDS);

  const activeExitRecord: ExitGovernanceRecord =
    SYNTHETIC_EXIT_RECORDS.find((r) => r.slug === selectedExitSlug) ??
    SYNTHETIC_EXIT_RECORDS[0]!;

  useEffect(() => {
    void loadHandoverCandidates();
  }, [loadHandoverCandidates]);

  // Load the server-side zero-side-effect impact preview whenever target changes.
  useEffect(() => {
    void loadExitPreview(activeExitRecord.slug);
  }, [activeExitRecord.slug, loadExitPreview]);

  const allRealLocks = exitPreview
    ? [...exitPreview.directBlockingLocks, ...exitPreview.sharedDependencyLocks]
    : [];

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
                  <code className="block font-mono text-[11px] text-on-surface-muted">
                    {rec.slug}
                  </code>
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

      {/* 6 Indivisible Independent Exit Steps Matrix + shared lock + handover */}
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
                  disabled={isLockedUnknown || isSubmitting}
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

        {/* Server Side-Effect-Free Impact Preview & Shared Dependency Locks */}
        <div className="space-y-3 rounded-md border border-border bg-surface-soft p-4 text-xs">
          <div className="flex flex-wrap items-center justify-between gap-2">
            <h3 className="font-semibold text-on-surface">
              {dict.sharedLockHeading}
            </h3>
            <button
              type="button"
              disabled={exitPreviewLoading}
              onClick={() => void loadExitPreview(activeExitRecord.slug)}
              className="min-h-[32px] rounded-full border border-border bg-surface px-3 text-[11px] font-medium text-on-surface disabled:opacity-50"
            >
              {locale === 'en' ? 'Refresh impact preview' : '刷新影响评估'}
            </button>
          </div>

          {exitPreviewError && (
            <p role="alert" className="font-medium text-error">
              {exitPreviewError}
            </p>
          )}
          {exitPreviewLoading && !exitPreview && (
            <p className="text-on-surface-muted">
              {locale === 'en'
                ? 'Loading exit impact preview…'
                : '正在加载退出影响评估…'}
            </p>
          )}
          {exitPreview && (
            <div className="flex flex-wrap gap-3 text-[11px] text-on-surface-muted tabular-nums">
              <span>
                {locale === 'en' ? 'In-flight runs' : '在途运行'}:{' '}
                <Numeric value={exitPreview.inflightRunsCount} />
              </span>
              <span>
                {locale === 'en' ? 'Open appeals' : '未结申诉'}:{' '}
                <Numeric value={exitPreview.openAppealsCount} />
              </span>
              <span>
                {locale === 'en' ? 'Unsettled reconciliations' : '未结清对账'}:{' '}
                <Numeric value={exitPreview.unsettledReconciliationsCount} />
              </span>
            </div>
          )}
          {exitPreview?.blockedBySharedLock && (
            <p role="alert" className="font-medium text-warning">
              {locale === 'en'
                ? 'Blocked by active shared dependency locks (409 SHARED_DEPENDENCY_LOCKED on unmount).'
                : '存在活跃共享依赖锁，工作区卸载步骤将被服务端 409 SHARED_DEPENDENCY_LOCKED 阻断。'}
            </p>
          )}

          {!exitPreview && !exitPreviewLoading && !exitPreviewError ? (
            <p className="text-on-surface-muted">
              {locale === 'en'
                ? 'No impact preview loaded yet.'
                : '尚未加载退出影响评估。'}
            </p>
          ) : allRealLocks.length === 0 && exitPreview ? (
            <p className="text-on-surface-muted">{dict.sharedLockNone}</p>
          ) : (
            <ul className="space-y-2.5">
              {allRealLocks.map((lock, idx) => (
                <li
                  key={`${lock.componentSlug}-${lock.lockedByWorkOrderRef}-${idx}`}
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
                  <StatusBadge tone="primary">
                    {dict.sharedLockBadge}
                  </StatusBadge>
                </li>
              ))}
            </ul>
          )}
        </div>

        {/* Mandatory Handover Assignee Field (active account members only) */}
        <div className="space-y-2 rounded-md border border-border bg-surface-soft p-4 text-xs">
          <label className="block space-y-1.5">
            <span className="font-semibold text-on-surface">
              {dict.handoverLabel}
            </span>
            <input
              type="text"
              disabled={isLockedUnknown || isSubmitting}
              value={handoverAssignee}
              onChange={(e) => setHandoverAssignee(e.target.value)}
              placeholder={
                locale === 'en'
                  ? 'Select an active member below (or enter member ID / username)'
                  : '请选择下方活跃成员（或输入成员 ID / 用户名）'
              }
              className="min-h-[40px] w-full rounded border border-border bg-surface px-3 text-xs text-on-surface"
            />
          </label>
          {handoverLoading && (
            <p className="text-[11px] text-on-surface-muted">
              {locale === 'en' ? 'Loading active members…' : '正在加载活跃成员…'}
            </p>
          )}
          {handoverError && (
            <p role="alert" className="text-[11px] font-medium text-error">
              {handoverError}
            </p>
          )}
          <div className="flex flex-wrap gap-1.5 pt-1">
            {handoverCandidates.map((cand) => (
              <button
                key={cand.token}
                type="button"
                disabled={isLockedUnknown || isSubmitting}
                onClick={() => setHandoverAssignee(cand.token)}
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
              onClick={() => void submitExitOrder(allRealLocks)}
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
