'use client';

import React, { Suspense, useCallback, useEffect, useMemo, useState } from 'react';
import Link from 'next/link';
import { useSearchParams } from 'next/navigation';
import { storeFetchJson } from '@/lib/api-client';
import {
  fetchCatalogWithFallback,
  WAVE1_CATALOG_ITEMS,
  type CatalogAssetDto,
} from '@/lib/catalog-data';
import { localizeHref, pickLocale, type Locale } from '@/lib/i18n';
import {
  MAX_INPUT_UPLOAD_BYTES,
  validateUploadFileSize,
} from '@/lib/runtime-console-engine';
import {
  CONTENT_REVIEW_CATEGORIES,
  EMPTY_QUOTE,
  mapQuoteEnvelope,
} from '@/lib/store-run-mappers';
import { describeStoreError } from '@/lib/store-http';
import { TRIAL_REMOTE_MESSAGES } from '@/locales/trial-remote.messages';
import {
  useRuntimeConsoleStore,
  type WizardStepNumber,
} from '@/stores/useRuntimeConsoleStore';
import { useSessionAccountStore } from '@/stores/useSessionAccountStore';
import { AppealDrawerModal } from '@/components/trial-remote/RunStopAndMatterPanels';
import {
  MobileWizardStickyBar,
  WebRunQuoteStepCard,
  WebRunUploadStepCard,
} from '@/components/trial-remote/WebRunUploadAndQuoteSteps';
import {
  WebRunDeliveryStepCard,
  WebRunRunningStepCard,
} from '@/components/trial-remote/WebRunStatusCards';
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
  const runStartPhase = useRuntimeConsoleStore((s) => s.runStartPhase);
  const runActionError = useRuntimeConsoleStore((s) => s.runActionError);
  const runDetailError = useRuntimeConsoleStore((s) => s.runDetailError);
  const runsError = useRuntimeConsoleStore((s) => s.runsError);

  const setWizardStep = useRuntimeConsoleStore((s) => s.setWizardStep);
  const setSelectedWorkflowSlug = useRuntimeConsoleStore(
    (s) => s.setSelectedWorkflowSlug,
  );
  const setActiveRunNumber = useRuntimeConsoleStore(
    (s) => s.setActiveRunNumber,
  );
  const applyLoadedQuote = useRuntimeConsoleStore((s) => s.applyLoadedQuote);
  const uploadInputFile = useRuntimeConsoleStore((s) => s.uploadInputFile);
  const estimateSentiment = useRuntimeConsoleStore(
    (s) => s.estimateSentiment,
  );
  const requestQuote = useRuntimeConsoleStore((s) => s.requestQuote);
  const confirmQuoteIdempotent = useRuntimeConsoleStore(
    (s) => s.confirmQuoteIdempotent,
  );
  const verifyPendingQuoteConfirm = useRuntimeConsoleStore(
    (s) => s.verifyPendingQuoteConfirm,
  );
  const startRemoteRunIdempotent = useRuntimeConsoleStore(
    (s) => s.startRemoteRunIdempotent,
  );
  const rejectQuote = useRuntimeConsoleStore((s) => s.rejectQuote);
  const loadRunDetail = useRuntimeConsoleStore((s) => s.loadRunDetail);
  const loadRunDrafts = useRuntimeConsoleStore((s) => s.loadRunDrafts);
  const runStop = useRuntimeConsoleStore((s) => s.runStop);
  const acceptRun = useRuntimeConsoleStore((s) => s.acceptRun);
  const retryRun = useRuntimeConsoleStore((s) => s.retryRun);

  const [uploadedFileId, setUploadedFileId] = useState<string | null>(null);
  const [uploadedFileSummary, setUploadedFileSummary] = useState<string | null>(
    null,
  );
  const [uploadError, setUploadError] = useState<string | null>(null);
  const [contentCategory, setContentCategory] = useState<string>(
    CONTENT_REVIEW_CATEGORIES[0]?.value ?? '吸奶器',
  );
  const [productRef, setProductRef] = useState<string>('');
  const [windowDays, setWindowDays] = useState<number>(90);
  const [estimatedReviews, setEstimatedReviews] = useState<number | null>(null);
  const [estimateError, setEstimateError] = useState<string | null>(null);
  const [estimatePending, setEstimatePending] = useState<boolean>(false);
  const [quoteError, setQuoteError] = useState<string | null>(null);
  const [quotePending, setQuotePending] = useState<boolean>(false);
  const [actionPending, setActionPending] = useState<boolean>(false);
  const [quoteVoided, setQuoteVoided] = useState<boolean>(false);
  const [isAppealOpen, setIsAppealOpen] = useState<boolean>(false);
  const [appealMode, setAppealMode] = useState<'appeal' | 'materials'>(
    'appeal',
  );
  const [detailLoadedFor, setDetailLoadedFor] = useState<string>('');
  const [draftsLoadedFor, setDraftsLoadedFor] = useState<string>('');
  const [catalogItems, setCatalogItems] =
    useState<readonly CatalogAssetDto[]>(WAVE1_CATALOG_ITEMS);

  useEffect(() => {
    let active = true;
    void fetchCatalogWithFallback(locale).then((res) => {
      if (active && res.items.length > 0) {
        setCatalogItems(res.items);
      }
    });
    return () => {
      active = false;
    };
  }, [locale]);

  const runnableWorkflows = useMemo(
    () =>
      catalogItems.filter(
        (w) =>
          w.asset_kind === 'workflow' &&
          (w.runtime_gate_state === 'runnable' ||
            (w.declared_supply_state === 'runnable' &&
              w.runtime_gate_state !== 'not_executable')),
      ),
    [catalogItems],
  );

  useEffect(() => {
    if (initialMode === 'confirm') {
      setWizardStep(2);
    }
  }, [initialMode, setWizardStep]);

  const handleUrlSync = useCallback(
    ({ runNo, quoteCode, workflow, appeal }: WizardUrlParamsPayload) => {
      if (workflow) {
        setSelectedWorkflowSlug(workflow);
      }
      if (initialMode === 'confirm' || quoteCode) {
        if (quoteCode) {
          applyLoadedQuote({
            ...EMPTY_QUOTE,
            quoteCode,
            workflowSlug: workflow ?? '',
          });
          setQuoteError(null);
          setQuotePending(true);
          void storeFetchJson<unknown>(
            `/api/store/quotes/${encodeURIComponent(quoteCode)}`,
            { method: 'GET', timeoutMs: 5_000 },
          )
            .then((resp) => {
              const mapped = mapQuoteEnvelope(resp, workflow ?? '');
              if (!mapped) {
                applyLoadedQuote(EMPTY_QUOTE);
                setQuoteError('INVALID_QUOTE_RESPONSE');
                return;
              }
              // quote_detail returns run_id/processed/decision inside resp.quote;
              // treat processed/confirmed quotes as already decided so the UI
              // never re-offers confirm/reject (backend would 409 QUOTE_PROCESSED).
              applyLoadedQuote(mapped);
              if (mapped.runNumber) {
                setActiveRunNumber(mapped.runNumber);
                void loadRunDetail(mapped.runNumber).then((run) => {
                  if (run) {
                    setWizardStep(run.state === 'delivered' ? 4 : 3);
                  }
                });
              }
            })
            .catch((err) => {
              applyLoadedQuote(EMPTY_QUOTE);
              setQuoteError(describeStoreError(err).text);
            })
            .finally(() => {
              setQuotePending(false);
            });
        }
        setWizardStep(2);
        return;
      }

      if (runNo) {
        setActiveRunNumber(runNo);
        void loadRunDetail(runNo).then((run) => {
          if (run) {
            setWizardStep(run.state === 'delivered' ? 4 : 3);
          }
        });
        if (appeal === '1') {
          setAppealMode('appeal');
          setIsAppealOpen(true);
        }
      }
    },
    [
      initialMode,
      loadRunDetail,
      applyLoadedQuote,
      setActiveRunNumber,
      setSelectedWorkflowSlug,
      setWizardStep,
    ],
  );

  const currentRun = useMemo(
    () => runs.find((r) => r.runNumber === activeRunNumber) ?? runs[0] ?? null,
    [activeRunNumber, runs],
  );

  useEffect(() => {
    if (wizardStep !== 3 && wizardStep !== 4) return;
    if (!currentRun) return;
    if (detailLoadedFor === currentRun.runNumber) return;
    setDetailLoadedFor(currentRun.runNumber);
    void loadRunDetail(currentRun.runNumber).then((fresh) => {
      if (fresh && fresh.state === 'delivered') {
        setWizardStep(4);
      }
    });
  }, [
    currentRun,
    detailLoadedFor,
    loadRunDetail,
    setWizardStep,
    wizardStep,
  ]);

  useEffect(() => {
    if (wizardStep !== 4 || !currentRun) return;
    if (draftsLoadedFor === currentRun.runNumber) return;
    setDraftsLoadedFor(currentRun.runNumber);
    void loadRunDrafts(currentRun.runNumber);
  }, [currentRun, draftsLoadedFor, loadRunDrafts, wizardStep]);

  async function handleFileInput(
    e: React.ChangeEvent<HTMLInputElement>,
  ): Promise<void> {
    const file = e.target.files?.[0];
    if (!file) return;
    const valid = validateUploadFileSize(file.size, 'input');
    if (!valid.valid) {
      setUploadError(locale === 'en' ? valid.messageEn : valid.messageZh);
      setUploadedFileSummary(null);
      setUploadedFileId(null);
      return;
    }
    setUploadError(null);
    setUploadedFileSummary(null);
    setUploadedFileId(null);
    const res = await uploadInputFile(file, 'input');
    if (!res.ok || !res.fileId) {
      setUploadError(res.errorText ?? 'UPLOAD_FAILED');
      return;
    }
    setUploadedFileId(res.fileId);
    setUploadedFileSummary(res.fileSummary ?? file.name);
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
    setEstimateError(null);
    setEstimatePending(true);
    const res = await estimateSentiment(productRef, windowDays);
    setEstimatePending(false);
    if (res.ok && res.estimatedReviews !== null) {
      setEstimatedReviews(res.estimatedReviews);
      if (res.suggest90Days && windowDays === 30) {
        setWindowDays(90);
      }
    } else {
      setEstimatedReviews(null);
      setEstimateError(res.errorText ?? 'ESTIMATE_UNAVAILABLE');
    }
  }

  async function handleCreateQuote(): Promise<void> {
    setQuoteError(null);
    setQuoteVoided(false);
    const wf =
      runnableWorkflows.find((w) => w.slug === selectedWorkflowSlug) ??
      runnableWorkflows[0];
    if (!wf) {
      setQuoteError('NO_RUNNABLE_WORKFLOW');
      return;
    }
    const isContentReview = wf.slug === 'content-review';
    if (isContentReview && !uploadedFileId) {
      setQuoteError(
        locale === 'en'
          ? 'Upload 1 compliance input image before requesting a quote.'
          : '请先上传 1 张待审核输入图片后再申请报价。',
      );
      return;
    }
    if (!isContentReview && !productRef.trim()) {
      setQuoteError(
        locale === 'en'
          ? 'Enter a product reference (ASIN or product URL) before requesting a quote.'
          : '请先填写商品引用（ASIN 或商品链接）后再申请报价。',
      );
      return;
    }
    setQuotePending(true);
    const res = await requestQuote({
      workflowSlug: wf.slug,
      ...(isContentReview
        ? { category: contentCategory, fileIds: [uploadedFileId!] }
        : { productRef: productRef.trim(), reviewWindowDays: windowDays }),
    });
    setQuotePending(false);
    if (!res.ok) {
      setQuoteError(res.errorText ?? res.errorCode ?? 'QUOTE_FAILED');
    }
  }

  async function handleConfirmQuote(): Promise<void> {
    if (!activeQuote.quoteCode) return;
    setQuoteError(null);
    setQuotePending(true);
    if (activeQuote.needsOwnerConfirm) {
      const res = await confirmQuoteIdempotent(activeQuote.quoteCode);
      setQuotePending(false);
      if (res.outcome === 'REJECTED') {
        setQuoteError(
          useRuntimeConsoleStore.getState().quoteConfirmError ??
            'QUOTE_CONFIRM_FAILED',
        );
      }
      return;
    }
    const res = await startRemoteRunIdempotent(activeQuote.quoteCode);
    setQuotePending(false);
    if (res.outcome === 'REJECTED') {
      setQuoteError(
        useRuntimeConsoleStore.getState().runActionError ?? 'RUN_START_FAILED',
      );
    }
  }

  async function handleRejectQuote(): Promise<void> {
    setQuoteError(null);
    if (activeQuote.needsOwnerConfirm) {
      setQuotePending(true);
      const res = await rejectQuote(activeQuote.quoteCode);
      setQuotePending(false);
      if (!res.ok) {
        setQuoteError(res.errorText ?? res.errorCode ?? 'QUOTE_REJECT_FAILED');
        return;
      }
    }
    setQuoteVoided(true);
  }

  async function handleRefreshRun(): Promise<void> {
    if (!currentRun) return;
    setActionPending(true);
    const fresh = await loadRunDetail(currentRun.runNumber);
    setActionPending(false);
    if (fresh && fresh.state === 'delivered') {
      setWizardStep(4);
    }
  }

  async function handleStopRunningJob(): Promise<void> {
    if (!currentRun) return;
    setActionPending(true);
    await runStop(currentRun.runNumber);
    setActionPending(false);
  }

  async function handleAcceptDelivery(): Promise<void> {
    if (!currentRun) return;
    setActionPending(true);
    await acceptRun(currentRun.runNumber);
    setActionPending(false);
  }

  async function handleRetryRun(): Promise<void> {
    if (!currentRun) return;
    setActionPending(true);
    const res = await retryRun(
      currentRun.runNumber,
      locale === 'en' ? 'en' : 'zh',
    );
    setActionPending(false);
    if (res.ok) {
      setQuoteError(null);
      setQuoteVoided(false);
    }
  }

  const isQuoteUnknownLocked =
    quoteConfirmPhase === 'UNKNOWN_PENDING_VERIFY' ||
    runStartPhase === 'UNKNOWN_PENDING_VERIFY';
  const authHref =
    locale === 'en'
      ? `/pages/auth-en.html?return=${encodeURIComponent('/store/en/run/')}`
      : `/pages/auth.html?return=${encodeURIComponent('/store/run/')}`;
  const stepTabs: readonly {
    readonly step: WizardStepNumber;
    readonly label: string;
  }[] = [
    { step: 1, label: dict.steps.s1 },
    { step: 2, label: dict.steps.s2 },
    { step: 3, label: dict.steps.s3 },
    { step: 4, label: dict.steps.s4 },
  ];
  const activeErrors = [
    runDetailError,
    runActionError,
    runsError,
    runStartPhase === 'UNKNOWN_PENDING_VERIFY'
      ? locale === 'en'
        ? 'Run start result is pending verification. Refresh run history before retrying.'
        : '启动结果待核验，请先刷新运行记录确认后再操作。'
      : null,
  ].filter((msg): msg is string => Boolean(msg));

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
        aria-label={locale === 'en' ? 'Run wizard steps' : '运行向导步骤'}
        className="grid grid-cols-2 gap-2 rounded-lg border border-border bg-surface-soft p-1.5 sm:grid-cols-4"
      >
        {stepTabs.map((t) => {
          const active = wizardStep === t.step;
          const disabled = t.step >= 3 && !currentRun;
          return (
            <button
              key={t.step}
              type="button"
              disabled={disabled}
              onClick={() => setWizardStep(t.step)}
              className={`min-h-[40px] rounded-md px-3 py-1.5 text-xs font-medium spring-transition disabled:cursor-not-allowed disabled:opacity-40 sm:text-sm ${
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

      {activeErrors.length > 0 && (
        <div
          role="alert"
          className="space-y-1 rounded-md border border-error/40 bg-error-soft px-4 py-2.5 text-xs font-medium text-error"
        >
          {activeErrors.map((msg) => (
            <p key={msg}>{msg}</p>
          ))}
        </div>
      )}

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
          contentCategory={contentCategory}
          onContentCategoryChange={setContentCategory}
          productRef={productRef}
          onProductRefChange={setProductRef}
          windowDays={windowDays}
          onWindowDaysChange={setWindowDays}
          estimatedReviews={estimatedReviews}
          estimateError={estimateError}
          estimatePending={estimatePending}
          onEstimateSentiment={() => void handleEstimateSentiment()}
          quoteError={quoteError}
          quotePending={quotePending || estimatePending}
          onCreateQuote={() => void handleCreateQuote()}
        />
      )}

      {wizardStep === 2 && (
        <WebRunQuoteStepCard
          locale={locale}
          activeQuote={activeQuote}
          isQuoteUnknownLocked={isQuoteUnknownLocked}
          quoteVoided={quoteVoided}
          quoteConfirmed={quoteConfirmPhase === 'CONFIRMED'}
          quoteError={quoteError}
          actionPending={quotePending}
          onVerifyPendingQuote={() =>
            void verifyPendingQuoteConfirm(activeQuote.quoteCode)
          }
          onRejectQuote={() => void handleRejectQuote()}
          onConfirmQuote={() => void handleConfirmQuote()}
        />
      )}

      {wizardStep === 3 && currentRun && (
        <WebRunRunningStepCard
          locale={locale}
          run={currentRun}
          actionPending={actionPending}
          onRefresh={() => void handleRefreshRun()}
          onStop={() => void handleStopRunningJob()}
          onRetry={() => void handleRetryRun()}
          onViewDeliverables={() => setWizardStep(4)}
        />
      )}

      {wizardStep === 3 && !currentRun && (
        <HairlineCard className="space-y-3 p-6 text-xs text-on-surface-muted sm:text-sm">
          <p>
            {locale === 'en'
              ? 'No active run record found. Start a run or open an existing run from Remote Pod.'
              : '未找到对应的运行记录，请从远程运行舱发起或选择已有运行。'}
          </p>
          <Link
            href={localizeHref('/remote/', locale)}
            className="inline-flex min-h-[40px] items-center rounded-full bg-primary px-4 text-xs font-medium text-on-primary"
          >
            {dict.backToRemote}
          </Link>
        </HairlineCard>
      )}

      {wizardStep === 4 && currentRun && (
        <WebRunDeliveryStepCard
          locale={locale}
          run={currentRun}
          actionPending={actionPending}
          onAccept={() => void handleAcceptDelivery()}
          onOpenAppeal={() => {
            setAppealMode('appeal');
            setIsAppealOpen(true);
          }}
          onOpenMaterials={() => {
            setAppealMode('materials');
            setIsAppealOpen(true);
          }}
        />
      )}

      {wizardStep === 4 && !currentRun && (
        <HairlineCard className="space-y-3 p-6 text-xs text-on-surface-muted sm:text-sm">
          <p>
            {locale === 'en'
              ? 'No delivered run selected. Open an existing run from Remote Pod.'
              : '尚未选择已交付运行，请从远程运行舱打开已有运行记录。'}
          </p>
          <Link
            href={localizeHref('/remote/', locale)}
            className="inline-flex min-h-[40px] items-center rounded-full bg-primary px-4 text-xs font-medium text-on-primary"
          >
            {dict.backToRemote}
          </Link>
        </HairlineCard>
      )}

      {isAppealOpen && currentRun && (
        <AppealDrawerModal
          locale={locale}
          runNumber={currentRun.runNumber}
          isOpen={isAppealOpen}
          mode={appealMode}
          unitIds={currentRun.unitIds}
          onClose={() => setIsAppealOpen(false)}
          onSubmitted={() => {
            void loadRunDetail(currentRun.runNumber);
          }}
        />
      )}

      {wizardStep === 1 && (
        <MobileWizardStickyBar
          summaryLabel={
            locale === 'en'
              ? '≤ 21 MB · 72h · server quote'
              : '≤ 21 MB · 72h · 服务端受控报价'
          }
          primaryLabel={dict.upload.generateQuoteBtn}
          disabled={quotePending || estimatePending}
          onPrimaryClick={() => void handleCreateQuote()}
        />
      )}
      {wizardStep === 2 && (
        <MobileWizardStickyBar
          summaryLabel={`${activeQuote.quoteCode || '—'} · ${activeQuote.maxCredits} credits`}
          primaryLabel={dict.quote.confirmBtn}
          disabled={isQuoteUnknownLocked || quoteVoided || quotePending || !activeQuote.quoteCode}
          onPrimaryClick={() => void handleConfirmQuote()}
        />
      )}
    </div>
  );
}
