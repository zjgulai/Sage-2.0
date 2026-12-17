'use client';

import React, { Suspense, useEffect, useMemo, useState } from 'react';
import Link from 'next/link';
import { useSearchParams } from 'next/navigation';
import { storeFetchJson } from '@/lib/api-client';
import { WAVE1_CATALOG_ITEMS } from '@/lib/catalog-data';
import { localizeHref, pickLocale, type Locale } from '@/lib/i18n';
import {
  MAX_INPUT_UPLOAD_BYTES,
  validateUploadFileSize,
  type StopAndReleaseAuditInput,
} from '@/lib/runtime-console-engine';
import { TRIAL_REMOTE_MESSAGES } from '@/locales/trial-remote.messages';
import {
  useRuntimeConsoleStore,
  type WizardStepNumber,
} from '@/stores/useRuntimeConsoleStore';
import { useSessionAccountStore } from '@/stores/useSessionAccountStore';
import {
  AppealDrawerModal,
  OutboundDraftGatePanel,
  PostDeliveryMatterBindCard,
  StopReleaseAuditBanner,
} from '@/components/trial-remote/RunStopAndMatterPanels';
import {
  MobileWizardStickyBar,
  WebRunQuoteStepCard,
  WebRunUploadStepCard,
} from '@/components/trial-remote/WebRunUploadAndQuoteSteps';
import { Numeric } from '@/components/ui/Numeric';
import { HairlineCard, StatusBadge } from '@/components/ui/Primitives';

interface WizardUrlParamsPayload {
  readonly runNo: string | null;
  readonly quoteCode: string | null;
  readonly workflow: string | null;
  readonly appeal: string | null;
}

function WizardUrlQuerySync({
  onSync,
}: {
  readonly onSync: (params: WizardUrlParamsPayload) => void;
}): null {
  const searchParams = useSearchParams();
  const runNo = searchParams.get('no') ?? searchParams.get('run');
  const quoteCode = searchParams.get('code') ?? searchParams.get('quote');
  const workflow = searchParams.get('workflow');
  const appeal = searchParams.get('appeal');

  useEffect(() => {
    onSync({ runNo, quoteCode, workflow, appeal });
  }, [appeal, onSync, quoteCode, runNo, workflow]);

  return null;
}

export function WebRunWizardView({
  locale,
  initialMode = 'run',
}: {
  readonly locale: Locale;
  readonly initialMode?: 'run' | 'confirm';
}): React.JSX.Element {
  const dict = pickLocale(TRIAL_REMOTE_MESSAGES, locale).wizard;

  const authenticated = useSessionAccountStore((s) => s.authenticated);
  const wizardStep = useRuntimeConsoleStore((s) => s.wizardStep);
  const selectedWorkflowSlug = useRuntimeConsoleStore(
    (s) => s.selectedWorkflowSlug,
  );
  const activeQuote = useRuntimeConsoleStore((s) => s.activeQuote);
  const runs = useRuntimeConsoleStore((s) => s.runs);
  const activeRunNumber = useRuntimeConsoleStore((s) => s.activeRunNumber);
  const quoteConfirmPhase = useRuntimeConsoleStore((s) => s.quoteConfirmPhase);

  const setWizardStep = useRuntimeConsoleStore((s) => s.setWizardStep);
  const setSelectedWorkflowSlug = useRuntimeConsoleStore(
    (s) => s.setSelectedWorkflowSlug,
  );
  const setActiveRunNumber = useRuntimeConsoleStore(
    (s) => s.setActiveRunNumber,
  );
  const setActiveQuote = useRuntimeConsoleStore((s) => s.setActiveQuote);
  const confirmQuoteIdempotent = useRuntimeConsoleStore(
    (s) => s.confirmQuoteIdempotent,
  );
  const verifyPendingQuoteConfirm = useRuntimeConsoleStore(
    (s) => s.verifyPendingQuoteConfirm,
  );
  const applyRunStopAudit = useRuntimeConsoleStore((s) => s.applyRunStopAudit);
  const markRunAcceptedLocal = useRuntimeConsoleStore(
    (s) => s.markRunAcceptedLocal,
  );
  const markRunAppealOpenLocal = useRuntimeConsoleStore(
    (s) => s.markRunAppealOpenLocal,
  );
  const incrementAppealMaterialCountLocal = useRuntimeConsoleStore(
    (s) => s.incrementAppealMaterialCountLocal,
  );

  const [uploadedFileSummary, setUploadedFileSummary] = useState<string | null>(
    'SYN0000101-hero-front.png (1.4 MB)',
  );
  const [uploadError, setUploadError] = useState<string | null>(null);
  const [productRef, setProductRef] = useState<string>('SYN0000102');
  const [windowDays, setWindowDays] = useState<number>(90);
  const [estimatedReviews, setEstimatedReviews] = useState<number | null>(null);
  const [quoteVoided, setQuoteVoided] = useState<boolean>(false);
  const [isAppealOpen, setIsAppealOpen] = useState<boolean>(false);

  const runnableWorkflows = useMemo(
    () =>
      WAVE1_CATALOG_ITEMS.filter((w) => w.runtime_gate_state === 'runnable'),
    [],
  );

  useEffect(() => {
    if (initialMode === 'confirm') {
      setWizardStep(2);
    }
  }, [initialMode, setWizardStep]);

  const handleUrlSync = React.useCallback(
    ({ runNo, quoteCode, workflow, appeal }: WizardUrlParamsPayload) => {
      if (workflow) {
        setSelectedWorkflowSlug(workflow);
      }
      if (initialMode === 'confirm' || quoteCode) {
        if (quoteCode) {
          setActiveQuote({ ...activeQuote, quoteCode });
          void storeFetchJson<{
            readonly quote?: {
              readonly quote_id?: string;
              readonly workflow?: string;
              readonly units?: number;
              readonly unit_price?: number;
              readonly trial_units?: number;
              readonly paid_units?: number;
              readonly max_credits?: number;
            };
          }>(`/api/store/quotes/${encodeURIComponent(quoteCode)}`, {
            method: 'GET',
            timeoutMs: 3_500,
          })
            .then((resp) => {
              if (resp?.quote) {
                setActiveQuote({
                  quoteCode: resp.quote.quote_id ?? quoteCode,
                  workflowSlug: resp.quote.workflow ?? selectedWorkflowSlug,
                  units: resp.quote.units ?? 4,
                  unitPrice: resp.quote.unit_price ?? 15,
                  trialUnits: resp.quote.trial_units ?? 0,
                  paidUnits: resp.quote.paid_units ?? 4,
                  maxCredits: resp.quote.max_credits ?? 60,
                  expiresInMinutes: 30,
                  needsOwnerConfirm: true,
                });
              }
            })
            .catch(() => undefined);
        }
        setWizardStep(2);
        return;
      }

      if (runNo) {
        setActiveRunNumber(runNo);
        const matched = runs.find((r) => r.runNumber === runNo);
        setWizardStep(matched && matched.state !== 'delivered' ? 3 : 4);
        if (appeal === '1') {
          setIsAppealOpen(true);
        }
      }
    },
    // eslint-disable-next-line react-hooks/exhaustive-deps
    [initialMode],
  );

  const currentRun = useMemo(
    () => runs.find((r) => r.runNumber === activeRunNumber) ?? runs[0]!,
    [activeRunNumber, runs],
  );

  async function handleFileInput(
    e: React.ChangeEvent<HTMLInputElement>,
  ): Promise<void> {
    const file = e.target.files?.[0];
    if (!file) return;
    const valid = validateUploadFileSize(file.size, 'input');
    if (!valid.valid) {
      setUploadError(locale === 'en' ? valid.messageEn : valid.messageZh);
      setUploadedFileSummary(null);
      return;
    }
    setUploadError(null);
    const mb = (file.size / (1024 * 1024)).toFixed(2);
    setUploadedFileSummary(`${file.name} (${mb} MB)`);

    try {
      const form = new FormData();
      form.append('purpose', 'input');
      form.append('file', file);
      await fetch('/api/store/files', {
        method: 'POST',
        credentials: 'same-origin',
        body: form,
      });
    } catch {
      // Offline preview staged locally.
    }
  }

  function handleSimulateOversize(): void {
    const check = validateUploadFileSize(
      MAX_INPUT_UPLOAD_BYTES + 1024 * 1024,
      'input',
    );
    if (!check.valid) {
      setUploadError(locale === 'en' ? check.messageEn : check.messageZh);
    }
  }

  async function handleEstimateSentiment(): Promise<void> {
    try {
      const resp = await storeFetchJson<{
        readonly estimate?: { readonly estimated_reviews?: number };
      }>('/api/store/sentiment/estimate', {
        method: 'POST',
        body: { product_ref: productRef, review_window_days: windowDays },
        timeoutMs: 4_000,
      });
      setEstimatedReviews(resp?.estimate?.estimated_reviews ?? 128);
    } catch {
      setEstimatedReviews(128);
    }
  }

  async function handleCreateQuote(): Promise<void> {
    setQuoteVoided(false);
    const wf =
      runnableWorkflows.find((w) => w.slug === selectedWorkflowSlug) ??
      runnableWorkflows[0]!;
    try {
      const resp = await storeFetchJson<{
        readonly quote?: {
          readonly quote_id?: string;
          readonly units?: number;
          readonly unit_price?: number;
          readonly trial_units?: number;
          readonly paid_units?: number;
          readonly max_credits?: number;
          readonly needs_confirm?: boolean;
        };
      }>('/api/store/quotes', {
        method: 'POST',
        body: { workflow: wf.slug, units: 4 },
        timeoutMs: 4_500,
      });
      if (resp?.quote?.quote_id) {
        setActiveQuote({
          quoteCode: resp.quote.quote_id,
          workflowSlug: wf.slug,
          units: resp.quote.units ?? 4,
          unitPrice: resp.quote.unit_price ?? wf.pricing.unit_price_credits,
          trialUnits: resp.quote.trial_units ?? 2,
          paidUnits: resp.quote.paid_units ?? 2,
          maxCredits:
            resp.quote.max_credits ?? wf.pricing.unit_price_credits * 2,
          expiresInMinutes: 30,
          needsOwnerConfirm: Boolean(resp.quote.needs_confirm),
        });
        setWizardStep(2);
        return;
      }
    } catch {
      // Deterministic quote fallback.
    }
    setActiveQuote({
      quoteCode: 'Q20261218A1',
      workflowSlug: wf.slug,
      units: 4,
      unitPrice: wf.pricing.unit_price_credits,
      trialUnits: 2,
      paidUnits: 2,
      maxCredits: wf.pricing.unit_price_credits * 2,
      expiresInMinutes: 30,
      needsOwnerConfirm: false,
    });
    setWizardStep(2);
  }

  async function handleConfirmQuote(): Promise<void> {
    const res = await confirmQuoteIdempotent(activeQuote.quoteCode);
    if (res.outcome === 'REJECTED' && !authenticated) {
      setActiveRunNumber('R2026121802');
      setWizardStep(3);
    }
  }

  async function handleRejectQuote(): Promise<void> {
    setQuoteVoided(true);
    try {
      await storeFetchJson(
        `/api/store/quotes/${encodeURIComponent(activeQuote.quoteCode)}/reject`,
        { method: 'POST', body: {}, timeoutMs: 4_000 },
      );
    } catch {
      // Marked voided locally.
    }
  }

  async function handleStopRunningJob(): Promise<void> {
    try {
      const resp = await storeFetchJson<{
        readonly stop_and_release_audit?: StopAndReleaseAuditInput;
      }>(
        `/api/store/v1/runs/${encodeURIComponent(currentRun.runNumber)}/stop`,
        { method: 'POST', body: {}, timeoutMs: 4_500 },
      );
      if (resp?.stop_and_release_audit) {
        applyRunStopAudit(currentRun.runNumber, resp.stop_and_release_audit);
        return;
      }
    } catch {
      // Honest stopped + reconciliation_pending split audit fallback.
    }
    applyRunStopAudit(currentRun.runNumber, {
      execution_stop_state: 'stopped',
      reservation_release_state: 'reconciliation_pending',
      reserved_credits: currentRun.reservedCredits,
      settled_credits: 0,
      released_credits: 0,
    });
  }

  async function handleAcceptDelivery(): Promise<void> {
    markRunAcceptedLocal(currentRun.runNumber);
    try {
      await storeFetchJson(
        `/api/store/runs/${encodeURIComponent(currentRun.runNumber)}/accept`,
        { method: 'POST', body: {}, timeoutMs: 4_000 },
      );
    } catch {
      // Local acceptance preview updated.
    }
  }

  async function handleSupplementMaterials(): Promise<void> {
    incrementAppealMaterialCountLocal(currentRun.runNumber);
    try {
      await storeFetchJson(
        `/api/store/runs/${encodeURIComponent(currentRun.runNumber)}/materials`,
        {
          method: 'POST',
          body: { note: 'Supplementary compliance certificate reference' },
          timeoutMs: 4_000,
        },
      );
    } catch {
      // Local counter updated.
    }
  }

  const isQuoteUnknownLocked = quoteConfirmPhase === 'UNKNOWN_PENDING_VERIFY';
  const authHref = locale === 'en' ? '/pages/auth-en.html' : '/pages/auth.html';
  const stepTabs: readonly {
    readonly step: WizardStepNumber;
    readonly label: string;
  }[] = [
    { step: 1, label: dict.steps.s1 },
    { step: 2, label: dict.steps.s2 },
    { step: 3, label: dict.steps.s3 },
    { step: 4, label: dict.steps.s4 },
  ];

  return (
    <div className="space-y-6 pb-24 md:pb-8">
      <Suspense fallback={null}>
        <WizardUrlQuerySync onSync={handleUrlSync} />
      </Suspense>
      <div className="flex flex-wrap items-center justify-between gap-3">
        <Link
          href={localizeHref('/remote/', locale)}
          className="inline-flex min-h-[36px] items-center text-xs font-medium text-primary-text hover:underline sm:text-sm"
        >
          {dict.backToRemote}
        </Link>
        <StatusBadge tone="primary">{dict.standalonePill}</StatusBadge>
      </div>

      <div className="rounded-md border border-border bg-surface-tint p-4">
        <div className="text-xs font-semibold text-primary-text sm:text-sm">
          {dict.nonRmbBanner}
        </div>
        <p className="mt-1 text-xs leading-relaxed text-on-surface-muted">
          {dict.nonRmbSubtext}
        </p>
      </div>

      {!authenticated && (
        <HairlineCard className="flex flex-col justify-between gap-3 p-4 sm:flex-row sm:items-center">
          <div>
            <div className="text-xs font-semibold text-on-surface sm:text-sm">
              {dict.guestPreviewTitle}
            </div>
            <p className="mt-1 text-xs text-on-surface-muted">
              {dict.guestPreviewDesc}
            </p>
          </div>
          <a
            href={authHref}
            className="inline-flex min-h-[40px] shrink-0 items-center justify-center rounded-full border border-border bg-surface-soft px-4 text-xs font-medium text-on-surface hover:bg-surface-tint"
          >
            {dict.guestSignInCta}
          </a>
        </HairlineCard>
      )}

      <nav
        aria-label="Run Wizard Steps"
        className="grid grid-cols-2 gap-2 rounded-lg border border-border bg-surface-soft p-1.5 sm:grid-cols-4"
      >
        {stepTabs.map((t) => {
          const active = wizardStep === t.step;
          return (
            <button
              key={t.step}
              type="button"
              onClick={() => {
                if (t.step === 4) setActiveRunNumber('R2026121801');
                else if (t.step === 3) setActiveRunNumber('R2026121802');
                setWizardStep(t.step);
              }}
              className={`min-h-[40px] rounded-md px-3 py-1.5 text-xs font-medium spring-transition sm:text-sm ${
                active
                  ? 'bg-primary text-on-primary shadow-apple-sm'
                  : 'text-on-surface-muted hover:bg-surface hover:text-on-surface'
              }`}
            >
              {t.label}
            </button>
          );
        })}
      </nav>

      {wizardStep === 1 && (
        <WebRunUploadStepCard
          locale={locale}
          runnableWorkflows={runnableWorkflows}
          selectedWorkflowSlug={selectedWorkflowSlug}
          onSelectWorkflow={setSelectedWorkflowSlug}
          uploadedFileSummary={uploadedFileSummary}
          uploadError={uploadError}
          onFileInput={(e) => void handleFileInput(e)}
          onSimulateOversize={handleSimulateOversize}
          productRef={productRef}
          onProductRefChange={setProductRef}
          windowDays={windowDays}
          onWindowDaysChange={setWindowDays}
          estimatedReviews={estimatedReviews}
          onEstimateSentiment={() => void handleEstimateSentiment()}
          onCreateQuote={() => void handleCreateQuote()}
        />
      )}

      {wizardStep === 2 && (
        <WebRunQuoteStepCard
          locale={locale}
          activeQuote={activeQuote}
          isQuoteUnknownLocked={isQuoteUnknownLocked}
          quoteVoided={quoteVoided}
          onVerifyPendingQuote={() =>
            void verifyPendingQuoteConfirm(activeQuote.quoteCode)
          }
          onRejectQuote={() => void handleRejectQuote()}
          onConfirmQuote={() => void handleConfirmQuote()}
        />
      )}

      {wizardStep === 3 && (
        <HairlineCard elevated className="space-y-5 p-6">
          <div className="flex flex-wrap items-center justify-between gap-2">
            <div>
              <span className="text-xs text-on-surface-muted">
                {dict.running.runNoLabel}：
              </span>
              <Numeric
                mono
                value={currentRun.runNumber}
                className="text-sm font-semibold text-on-surface"
              />
            </div>
            <StatusBadge tone="primary">{currentRun.state}</StatusBadge>
          </div>

          <div>
            <div className="flex items-center justify-between text-xs text-on-surface-muted">
              <span>{dict.running.progressLabel}</span>
              <Numeric value={`${currentRun.progressPercent}%`} />
            </div>
            <div className="mt-2 h-2.5 w-full overflow-hidden rounded-full bg-surface-soft">
              <div
                style={{ width: `${currentRun.progressPercent}%` }}
                className="h-full bg-primary spring-transition"
              />
            </div>
          </div>

          {currentRun.stopAudit && (
            <StopReleaseAuditBanner
              locale={locale}
              audit={currentRun.stopAudit}
            />
          )}

          <div className="flex flex-wrap items-center gap-2.5">
            <button
              type="button"
              onClick={() =>
                void storeFetchJson(
                  `/api/store/runs/${encodeURIComponent(currentRun.runNumber)}`,
                  { method: 'GET', timeoutMs: 3_500 },
                ).catch(() => undefined)
              }
              className="min-h-[40px] rounded-full border border-border bg-surface px-4 text-xs font-medium text-on-surface hover:bg-surface-soft"
            >
              {dict.running.refreshBtn}
            </button>
            <button
              type="button"
              onClick={() => void handleStopRunningJob()}
              className="min-h-[40px] rounded-full border border-border bg-warning-soft px-4 text-xs font-medium text-warning"
            >
              {dict.running.stopBtn}
            </button>
            <button
              type="button"
              onClick={() => void handleSupplementMaterials()}
              className="min-h-[40px] rounded-full border border-border bg-surface px-4 text-xs font-medium text-on-surface-muted hover:text-on-surface"
            >
              {dict.running.supplementBtn}
            </button>
            <button
              type="button"
              onClick={() =>
                void storeFetchJson(
                  `/api/store/runs/${encodeURIComponent(currentRun.runNumber)}/retry`,
                  { method: 'POST', body: {}, timeoutMs: 3_500 },
                ).catch(() => undefined)
              }
              className="min-h-[40px] rounded-full border border-border bg-surface px-4 text-xs font-medium text-on-surface-muted hover:text-on-surface"
            >
              {dict.running.retryBtn}
            </button>
            <button
              type="button"
              onClick={() => {
                setActiveRunNumber('R2026121801');
                setWizardStep(4);
              }}
              className="min-h-[40px] rounded-full bg-primary px-4 text-xs font-medium text-on-primary hover:bg-primary-hover"
            >
              {dict.running.advanceDemoBtn}
            </button>
          </div>
        </HairlineCard>
      )}

      {wizardStep === 4 && (
        <div className="space-y-5">
          <HairlineCard elevated className="p-6">
            <div className="flex flex-wrap items-center justify-between gap-2">
              <h2 className="text-lg font-semibold text-on-surface">
                {dict.delivery.title}
              </h2>
              <StatusBadge tone="warning">
                {dict.delivery.windowCountdownLabel}：
                <Numeric value={`${currentRun.remainingAppealHours}h`} />
              </StatusBadge>
            </div>

            <div className="mt-4 flex flex-wrap items-center gap-3">
              {currentRun.acceptedAt ? (
                <StatusBadge tone="success">
                  {dict.delivery.acceptedBadge}
                </StatusBadge>
              ) : currentRun.appealState === 'open' ? (
                <>
                  <StatusBadge tone="warning">
                    {dict.delivery.appealOpenBadge}
                  </StatusBadge>
                  <button
                    type="button"
                    disabled={currentRun.appealMaterialsSubmitted >= 10}
                    onClick={() => void handleSupplementMaterials()}
                    className="min-h-[40px] rounded-full border border-border bg-surface px-4 text-xs font-medium text-on-surface hover:bg-surface-soft disabled:opacity-50"
                  >
                    {dict.delivery.appealSupplementBtn} (
                    <Numeric
                      value={`${currentRun.appealMaterialsSubmitted}/10`}
                    />
                    )
                  </button>
                </>
              ) : (
                <>
                  <button
                    type="button"
                    onClick={() => void handleAcceptDelivery()}
                    className="min-h-[44px] rounded-full bg-primary px-5 text-xs font-medium text-on-primary hover:bg-primary-hover sm:text-sm"
                  >
                    {dict.delivery.acceptBtn}
                  </button>
                  <button
                    type="button"
                    onClick={() => setIsAppealOpen(true)}
                    className="min-h-[44px] rounded-full border border-border bg-surface px-5 text-xs font-medium text-on-surface hover:bg-surface-soft sm:text-sm"
                  >
                    {dict.delivery.appealBtn}
                  </button>
                </>
              )}
            </div>

            {currentRun.deliverables.length > 0 && (
              <div className="mt-6 border-t border-border pt-4">
                <h3 className="text-sm font-semibold text-on-surface">
                  {dict.delivery.deliverablesTitle}
                </h3>
                <div className="mt-3 space-y-2.5">
                  {currentRun.deliverables.map((dlv) => (
                    <div
                      key={dlv.id}
                      className="flex flex-col justify-between gap-2 rounded-md border border-border bg-surface-soft p-3.5 sm:flex-row sm:items-center"
                    >
                      <div>
                        <div className="font-mono text-xs font-semibold text-on-surface">
                          {dlv.filename}{' '}
                          <span className="text-on-surface-muted">
                            ({dlv.sizeLabel})
                          </span>
                        </div>
                        <p className="mt-0.5 text-xs text-on-surface-muted">
                          {locale === 'en' ? dlv.summaryEn : dlv.summaryZh}
                        </p>
                      </div>
                      <a
                        href={dlv.downloadHref}
                        className="inline-flex min-h-[36px] shrink-0 items-center justify-center rounded-full border border-border bg-surface px-3.5 text-xs font-medium text-primary-text hover:bg-surface-tint"
                      >
                        {dict.delivery.downloadCta}
                      </a>
                    </div>
                  ))}
                </div>
              </div>
            )}
          </HairlineCard>

          <OutboundDraftGatePanel locale={locale} drafts={currentRun.drafts} />
          <PostDeliveryMatterBindCard
            locale={locale}
            runNumber={currentRun.runNumber}
            boundMatterRef={currentRun.boundMatterRef}
          />
        </div>
      )}

      <AppealDrawerModal
        locale={locale}
        runNumber={currentRun.runNumber}
        isOpen={isAppealOpen}
        onClose={() => setIsAppealOpen(false)}
        onSubmitted={() => markRunAppealOpenLocal(currentRun.runNumber)}
      />

      {wizardStep === 1 && (
        <MobileWizardStickyBar
          summaryLabel="≤ 21 MB · 72h · 0 credit quote"
          primaryLabel={dict.upload.generateQuoteBtn}
          onPrimaryClick={() => void handleCreateQuote()}
        />
      )}
      {wizardStep === 2 && (
        <MobileWizardStickyBar
          summaryLabel={`${activeQuote.quoteCode} · ${activeQuote.maxCredits} credits`}
          primaryLabel={dict.quote.confirmBtn}
          disabled={isQuoteUnknownLocked || quoteVoided}
          onPrimaryClick={() => void handleConfirmQuote()}
        />
      )}
    </div>
  );
}
