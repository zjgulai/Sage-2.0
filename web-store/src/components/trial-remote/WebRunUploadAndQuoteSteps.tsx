'use client';

import React, { useEffect, useRef } from 'react';
import type { CatalogAssetDto } from '@/lib/catalog-data';
import { pickLocale, type Locale } from '@/lib/i18n';
import { CONTENT_REVIEW_CATEGORIES, type RemoteRunRecordDto } from '@/lib/store-run-mappers';
import type { WorkflowInputSchemaDto } from '@/lib/workflow-schema-types';
import { TRIAL_REMOTE_MESSAGES } from '@/locales/trial-remote.messages';
import type { ActiveQuoteDraftDto } from '@/stores/useRuntimeConsoleStore';
import { useShellUiStore } from '@/stores/useShellUiStore';
import {
  DynamicWorkflowForm,
  type WfTableUploadEntry,
} from '@/components/run/DynamicWorkflowForm';
import { WorkflowSampleTrialBar } from '@/components/run/WorkflowSampleTrialBar';
import { CreditsAmount, Numeric } from '@/components/ui/Numeric';
import { HairlineCard, StatusBadge } from '@/components/ui/Primitives';

export function MobileWizardStickyBar({
  summaryLabel,
  primaryLabel,
  disabled,
  onPrimaryClick,
}: {
  readonly summaryLabel: string;
  readonly primaryLabel: string;
  readonly disabled?: boolean;
  readonly onPrimaryClick: () => void;
}): React.JSX.Element {
  const barRef = useRef<HTMLDivElement | null>(null);
  const setHeight = useShellUiStore((s) => s.setMobileActionBarHeight);

  useEffect(() => {
    const node = barRef.current;
    if (!node) return;
    const update = (): void => setHeight(node.getBoundingClientRect().height);
    update();
    let observer: ResizeObserver | null = null;
    if (typeof ResizeObserver !== 'undefined') {
      observer = new ResizeObserver(() => update());
      observer.observe(node);
    }
    window.addEventListener('resize', update);
    return () => {
      observer?.disconnect();
      window.removeEventListener('resize', update);
      setHeight(0);
    };
  }, [setHeight]);

  return (
    <div
      ref={barRef}
      data-thumb-zone-bar="true"
      style={{ paddingBottom: 'max(10px, env(safe-area-inset-bottom))' }}
      className="liquid-glass-dock fixed inset-x-0 bottom-0 z-40 px-4 pt-2.5 md:hidden"
    >
      <div className="mx-auto flex max-w-lg items-center justify-between gap-2">
        <div className="min-w-0 flex-1 truncate text-xs text-on-surface-muted tabular-nums">
          {summaryLabel}
        </div>
        <button
          type="button"
          disabled={disabled}
          onClick={onPrimaryClick}
          className="inline-flex min-h-[44px] min-w-[44px] shrink-0 items-center justify-center rounded-full bg-primary px-4 text-xs font-medium text-on-primary hover:bg-primary-hover active:scale-[0.97] disabled:cursor-not-allowed disabled:opacity-50"
        >
          {primaryLabel}
        </button>
      </div>
    </div>
  );
}

export function WebRunUploadStepCard({
  locale,
  runnableWorkflows,
  selectedWorkflowSlug,
  onSelectWorkflow,
  uploadedFileSummary,
  uploadError,
  onFileInput,
  onSimulateOversize,
  contentCategory,
  onContentCategoryChange,
  productRef,
  onProductRefChange,
  windowDays,
  onWindowDaysChange,
  estimatedReviews,
  estimateError,
  estimatePending,
  onEstimateSentiment,
  quoteError,
  quotePending,
  onCreateQuote,
  activeInputSchema = null,
  dynamicValues = {},
  wfTableUploads = {},
  slotUploadErrors = {},
  uploadingSlot = null,
  onDynamicChange,
  onUploadTableSlot,
  authenticated = false,
  authHref,
  onSampleRunDelivered,
}: {
  readonly locale: Locale;
  readonly runnableWorkflows: readonly CatalogAssetDto[];
  readonly selectedWorkflowSlug: string;
  readonly onSelectWorkflow: (slug: string) => void;
  readonly uploadedFileSummary: string | null;
  readonly uploadError: string | null;
  readonly onFileInput: (e: React.ChangeEvent<HTMLInputElement>) => void;
  readonly onSimulateOversize: () => void;
  readonly contentCategory: string;
  readonly onContentCategoryChange: (category: string) => void;
  readonly productRef: string;
  readonly onProductRefChange: (val: string) => void;
  readonly windowDays: number;
  readonly onWindowDaysChange: (days: number) => void;
  readonly estimatedReviews: number | null;
  readonly estimateError: string | null;
  readonly estimatePending: boolean;
  readonly onEstimateSentiment: () => void;
  readonly quoteError: string | null;
  readonly quotePending: boolean;
  readonly onCreateQuote: () => void;
  readonly activeInputSchema?: WorkflowInputSchemaDto | null;
  readonly dynamicValues?: Readonly<Record<string, unknown>>;
  readonly wfTableUploads?: Readonly<Record<string, WfTableUploadEntry>>;
  readonly slotUploadErrors?: Readonly<Record<string, string>>;
  readonly uploadingSlot?: string | null;
  readonly onDynamicChange?: (fieldKey: string, value: unknown) => void;
  readonly onUploadTableSlot?: (slotKey: string, file: File) => void;
  readonly authenticated?: boolean;
  readonly authHref?: string;
  readonly onSampleRunDelivered?: (run: RemoteRunRecordDto) => void;
}): React.JSX.Element {
  const dict = pickLocale(TRIAL_REMOTE_MESSAGES, locale).wizard.upload;
  const hasDynamicSchema = activeInputSchema !== null;
  const isContentReview = !hasDynamicSchema && selectedWorkflowSlug === 'content-review';
  const showProductInputs = !hasDynamicSchema && !isContentReview;

  return (
    <HairlineCard elevated className="space-y-5 p-6">
      <div>
        <label className="block text-xs font-semibold text-on-surface sm:text-sm">
          {dict.selectWorkflowLabel}
        </label>
        <select
          value={selectedWorkflowSlug}
          onChange={(e) => onSelectWorkflow(e.target.value)}
          className="mt-2 min-h-[44px] w-full rounded-md border border-border bg-surface-soft px-3.5 text-xs text-on-surface sm:text-sm"
        >
          {runnableWorkflows.map((wf) => (
            <option key={wf.slug} value={wf.slug}>
              {locale === 'en' ? wf.name_en : wf.name_zh} (
              {wf.pricing.unit_price_credits} credits /{' '}
              {locale === 'en'
                ? wf.pricing.unit_label_en
                : wf.pricing.unit_label_zh}
              )
            </option>
          ))}
        </select>
      </div>

      {hasDynamicSchema && activeInputSchema && (
        <>
          <WorkflowSampleTrialBar
            locale={locale}
            workflowSlug={selectedWorkflowSlug}
            authenticated={authenticated}
            authHref={
              authHref ??
              (locale === 'en'
                ? '/pages/auth-en.html?return=%2Fstore%2Fen%2Frun%2F'
                : '/pages/auth.html?return=%2Fstore%2Frun%2F')
            }
            disabled={quotePending}
            onSampleRunDelivered={(run) => onSampleRunDelivered?.(run)}
          />
          <DynamicWorkflowForm
            locale={locale}
            workflowSlug={selectedWorkflowSlug}
            schema={activeInputSchema}
            values={dynamicValues}
            uploads={wfTableUploads}
            slotErrors={slotUploadErrors}
            uploadingSlot={uploadingSlot}
            disabled={quotePending}
            onChange={(fieldKey, value) => onDynamicChange?.(fieldKey, value)}
            onUploadTableSlot={(slotKey, file) =>
              onUploadTableSlot?.(slotKey, file)
            }
          />
        </>
      )}

      {isContentReview && (
        <>
          <div>
            <label className="block text-xs font-semibold text-on-surface sm:text-sm">
              {locale === 'en' ? 'Product Category' : '商品品类'}
            </label>
            <select
              value={contentCategory}
              onChange={(e) => onContentCategoryChange(e.target.value)}
              className="mt-2 min-h-[44px] w-full rounded-md border border-border bg-surface-soft px-3.5 text-xs text-on-surface sm:text-sm"
            >
              {CONTENT_REVIEW_CATEGORIES.map((cat) => (
                <option key={cat.value} value={cat.value}>
                  {locale === 'en' ? cat.labelEn : cat.labelZh}
                </option>
              ))}
            </select>
          </div>

          <div className="rounded-md border border-dashed border-border bg-surface-soft p-5">
            <div className="text-xs font-semibold text-on-surface sm:text-sm">
              {dict.dropzoneTitle}
            </div>
            <p className="mt-1 text-xs text-on-surface-muted">{dict.dropzoneHint}</p>
            <div className="mt-3 flex flex-wrap items-center gap-3">
              <input
                type="file"
                accept="image/*"
                onChange={onFileInput}
                className="text-xs text-on-surface"
              />
              <button
                type="button"
                onClick={onSimulateOversize}
                className="min-h-[36px] rounded-full border border-border bg-surface px-3.5 text-xs font-medium text-on-surface-muted hover:text-on-surface"
              >
                {dict.simulateOversizeBtn}
              </button>
            </div>
            {uploadedFileSummary && (
              <p className="mt-2 text-xs font-medium text-success">
                {dict.selectedFilePrefix}
                <Numeric value={uploadedFileSummary} />
              </p>
            )}
            {uploadError && (
              <p role="alert" className="mt-2 text-xs font-medium text-error">
                {uploadError}
              </p>
            )}
          </div>
        </>
      )}

      {showProductInputs && (
        <div className="rounded-md border border-border bg-surface p-4">
          <div className="text-xs font-semibold text-on-surface sm:text-sm">
            {dict.sentimentEstimateTitle}
          </div>
          <div className="mt-3 grid grid-cols-1 gap-3 sm:grid-cols-3">
            <input
              type="text"
              value={productRef}
              onChange={(e) => onProductRefChange(e.target.value)}
              aria-label={dict.productRefLabel}
              placeholder={dict.productRefLabel}
              className="min-h-[40px] rounded border border-border bg-surface-soft px-3 font-mono text-xs text-on-surface"
            />
            <select
              value={windowDays}
              onChange={(e) => onWindowDaysChange(Number(e.target.value))}
              aria-label={dict.windowDaysLabel}
              className="min-h-[40px] rounded border border-border bg-surface-soft px-3 text-xs text-on-surface"
            >
              <option value={30}>{locale === 'en' ? '30 days' : '30 天'}</option>
              <option value={90}>{locale === 'en' ? '90 days' : '90 天'}</option>
            </select>
            <button
              type="button"
              disabled={estimatePending || quotePending}
              onClick={onEstimateSentiment}
              className="min-h-[40px] rounded-full border border-border bg-surface-soft px-4 text-xs font-medium text-on-surface hover:bg-surface-tint disabled:opacity-50"
            >
              {dict.runEstimateBtn}
            </button>
          </div>
          {estimatedReviews !== null && (
            <p className="mt-2 text-xs font-medium text-primary-text">
              {dict.estimateReadyPrefix}
              <Numeric value={estimatedReviews} />
            </p>
          )}
          {estimateError && (
            <p role="alert" className="mt-2 text-xs font-medium text-error">
              {estimateError}
            </p>
          )}
        </div>
      )}

      {quoteError && (
        <p
          role="alert"
          className="rounded-md border border-error/40 bg-error-soft px-3.5 py-2.5 text-xs font-medium text-error"
        >
          {quoteError}
        </p>
      )}

      <div className="hidden justify-end md:flex">
        <button
          type="button"
          disabled={quotePending}
          onClick={onCreateQuote}
          className="min-h-[44px] rounded-full bg-primary px-6 text-sm font-medium text-on-primary hover:bg-primary-hover disabled:cursor-not-allowed disabled:opacity-50"
        >
          {dict.generateQuoteBtn}
        </button>
      </div>
    </HairlineCard>
  );
}

export function WebRunQuoteStepCard({
  locale,
  activeQuote,
  isQuoteUnknownLocked,
  quoteVoided,
  quoteConfirmed,
  quoteError,
  actionPending,
  onVerifyPendingQuote,
  onRejectQuote,
  onConfirmQuote,
}: {
  readonly locale: Locale;
  readonly activeQuote: ActiveQuoteDraftDto;
  readonly isQuoteUnknownLocked: boolean;
  readonly quoteVoided: boolean;
  readonly quoteConfirmed: boolean;
  readonly quoteError: string | null;
  readonly actionPending: boolean;
  readonly onVerifyPendingQuote: () => void;
  readonly onRejectQuote: () => void;
  readonly onConfirmQuote: () => void;
}): React.JSX.Element {
  const dict = pickLocale(TRIAL_REMOTE_MESSAGES, locale).wizard.quote;

  return (
    <HairlineCard elevated className="space-y-5 p-6">
      <div className="flex flex-wrap items-center justify-between gap-2">
        <h2 className="text-lg font-semibold text-on-surface">{dict.title}</h2>
        <StatusBadge tone="primary">
          {dict.lockTtlLabel}{' '}
          <Numeric value={`${activeQuote.expiresInMinutes}m`} />
        </StatusBadge>
      </div>

      {!activeQuote.quoteCode && (
        <p className="rounded-md border border-border bg-surface-soft p-4 text-xs text-on-surface-muted">
          {locale === 'en'
            ? 'No active quote yet. Generate a server quote from step 1 first.'
            : '尚未生成有效报价，请先在步骤 1 向服务端申请报价。'}
        </p>
      )}

      <div className="grid grid-cols-2 gap-3 sm:grid-cols-4">
        <div className="rounded-md border border-border bg-surface-soft p-3.5">
          <div className="text-xs text-on-surface-muted">{dict.quoteCodeLabel}</div>
          <Numeric
            mono
            value={activeQuote.quoteCode || '—'}
            className="mt-1 block text-sm font-semibold text-on-surface"
          />
        </div>
        <div className="rounded-md border border-border bg-surface-soft p-3.5">
          <div className="text-xs text-on-surface-muted">{dict.totalUnitsLabel}</div>
          <Numeric
            value={activeQuote.units}
            className="mt-1 block text-sm font-semibold text-on-surface"
          />
        </div>
        <div className="rounded-md border border-border bg-surface-soft p-3.5">
          <div className="text-xs text-on-surface-muted">{dict.freeTrialUnitsLabel}</div>
          <Numeric
            value={activeQuote.trialUnits}
            className="mt-1 block text-sm font-semibold text-success"
          />
        </div>
        <div className="rounded-md border border-border bg-surface-tint p-3.5">
          <div className="text-xs text-primary-text">{dict.maxCreditsLabel}</div>
          <CreditsAmount
            amount={activeQuote.maxCredits}
            className="mt-1 block text-sm font-semibold text-on-surface"
          />
        </div>
      </div>

      {activeQuote.summary && (
        <p className="rounded-md border border-border bg-surface-soft p-3.5 text-xs leading-relaxed text-on-surface">
          {activeQuote.summary}
        </p>
      )}

      {isQuoteUnknownLocked && (
        <div
          role="alert"
          className="rounded-md border border-border bg-warning-soft p-4 text-xs text-warning sm:text-sm"
        >
          <p>{dict.unknownLockedBanner}</p>
          <button
            type="button"
            onClick={onVerifyPendingQuote}
            className="mt-3 inline-flex min-h-[40px] items-center rounded-full bg-primary px-4 text-xs font-medium text-on-primary"
          >
            {dict.verifyReceiptBtn}
          </button>
        </div>
      )}

      {quoteVoided && (
        <p className="text-xs font-medium text-on-surface-muted">
          {dict.rejectedNotice}
        </p>
      )}

      {quoteConfirmed && (
        <p className="rounded-md border border-success/40 bg-success-soft px-3.5 py-2.5 text-xs font-medium text-success">
          {locale === 'en'
            ? 'Quote confirmed. The requesting AI tool can now start this run.'
            : '报价已确认，发起本次报价的 AI 工具现在可以启动运行。'}
        </p>
      )}

      {quoteError && (
        <p
          role="alert"
          className="rounded-md border border-error/40 bg-error-soft px-3.5 py-2.5 text-xs font-medium text-error"
        >
          {quoteError}
        </p>
      )}

      <div className="flex flex-wrap items-center justify-end gap-3">
        <button
          type="button"
          disabled={
            isQuoteUnknownLocked ||
            quoteVoided ||
            quoteConfirmed ||
            actionPending ||
            !activeQuote.quoteCode
          }
          onClick={onRejectQuote}
          className="min-h-[44px] rounded-full border border-border bg-surface px-5 text-xs font-medium text-on-surface hover:bg-surface-soft disabled:opacity-50 sm:text-sm"
        >
          {dict.rejectBtn}
        </button>
        <button
          type="button"
          disabled={
            isQuoteUnknownLocked ||
            quoteVoided ||
            quoteConfirmed ||
            actionPending ||
            !activeQuote.quoteCode
          }
          onClick={onConfirmQuote}
          className="hidden min-h-[44px] rounded-full bg-primary px-6 text-sm font-medium text-on-primary hover:bg-primary-hover disabled:cursor-not-allowed disabled:opacity-50 md:inline-flex md:items-center"
        >
          {dict.confirmBtn}
        </button>
      </div>
    </HairlineCard>
  );
}
