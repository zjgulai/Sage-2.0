'use client';

import React, { useEffect, useState } from 'react';
import { storeFetchJson } from '@/lib/api-client';
import { pickLocale, type Locale } from '@/lib/i18n';
import {
  canExportOrCopyDraft,
  evaluateStopAndReleaseState,
  validateUploadFileSize,
  type OutboundDraftItem,
  type StopAndReleaseAuditInput,
} from '@/lib/runtime-console-engine';
import { asRecord, asString } from '@/lib/store-api-mappers';
import { describeStoreError } from '@/lib/store-http';
import { TRIAL_REMOTE_MESSAGES } from '@/locales/trial-remote.messages';
import { useRuntimeConsoleStore } from '@/stores/useRuntimeConsoleStore';
import { CreditsAmount, Numeric } from '@/components/ui/Numeric';
import { HairlineCard, StatusBadge } from '@/components/ui/Primitives';

/* -------------------------------------------------------------------------- */
/* 1. Two-Fact Stop Request vs. Reservation Release Verification Banner       */
/* -------------------------------------------------------------------------- */

export function StopReleaseAuditBanner({
  locale,
  audit,
}: {
  readonly locale: Locale;
  readonly audit: StopAndReleaseAuditInput;
}): React.JSX.Element {
  const view = evaluateStopAndReleaseState(audit);
  const bgCls =
    view.bannerTone === 'success'
      ? 'border-border bg-success-soft'
      : 'border-border bg-warning-soft';

  return (
    <div
      role="status"
      className={`rounded-md border p-4 ${bgCls}`}
      data-stop-release-audit="true"
    >
      <div className="flex flex-wrap items-center justify-between gap-2">
        <span className="text-sm font-semibold text-on-surface">
          {locale === 'en' ? view.headlineEn : view.headlineZh}
        </span>
        <StatusBadge tone={view.bannerTone}>
          {locale === 'en' ? 'Two-Fact Independent Audit' : '停跑与释额分步核验'}
        </StatusBadge>
      </div>

      <div className="mt-3 grid grid-cols-1 gap-3 md:grid-cols-2">
        <div className="rounded border border-border bg-surface p-3">
          <div className="text-xs font-medium text-on-surface-muted">
            {locale === 'en' ? 'Fact ① · Engine Stop State' : '事实 ① · 执行停止状态'}
          </div>
          <div className="mt-1 text-xs font-semibold text-on-surface sm:text-sm">
            {locale === 'en' ? view.executionLabelEn : view.executionLabelZh}
          </div>
        </div>

        <div className="rounded border border-border bg-surface p-3">
          <div className="flex items-center justify-between gap-2">
            <span className="text-xs font-medium text-on-surface-muted">
              {locale === 'en'
                ? 'Fact ② · Credit Reservation State'
                : '事实 ② · 预留额度解冻状态'}
            </span>
            <CreditsAmount
              amount={audit.reserved_credits}
              className="text-xs text-on-surface-muted"
            />
          </div>
          <div className="mt-1 text-xs font-semibold text-on-surface sm:text-sm">
            {locale === 'en' ? view.releaseLabelEn : view.releaseLabelZh}
          </div>
        </div>
      </div>

      <p className="mt-2.5 text-xs text-on-surface-muted">
        {locale === 'en' ? view.auditNoteEn : view.auditNoteZh}
      </p>
    </div>
  );
}

/* -------------------------------------------------------------------------- */
/* 2. Outbound Copy Draft Compliance Gate (Locked Unless reviewed_ready)      */
/* -------------------------------------------------------------------------- */

export function OutboundDraftGatePanel({
  locale,
  drafts,
}: {
  readonly locale: Locale;
  readonly drafts: readonly OutboundDraftItem[];
}): React.JSX.Element {
  const dict = pickLocale(TRIAL_REMOTE_MESSAGES, locale).wizard.delivery;
  const [copiedId, setCopiedId] = useState<string | null>(null);
  const [actionError, setActionError] = useState<string | null>(null);
  const [busyId, setBusyId] = useState<string | null>(null);

  if (drafts.length === 0) {
    return <></>;
  }

  async function handleCopyDraft(draft: OutboundDraftItem): Promise<void> {
    setActionError(null);
    if (!canExportOrCopyDraft(draft.state)) {
      setActionError(
        locale === 'en'
          ? 'Draft is not reviewed_ready; copy stays locked.'
          : '草稿尚未通过外发合规复核（reviewed_ready），禁止复制。',
      );
      return;
    }
    if (typeof navigator === 'undefined' || !navigator.clipboard?.writeText) {
      setActionError(
        locale === 'en'
          ? 'Clipboard API is unavailable in this browser.'
          : '当前浏览器不支持剪贴板写入，请手动复制草稿正文。',
      );
      return;
    }
    setBusyId(draft.id);
    try {
      const raw = await storeFetchJson<unknown>(
        `/api/store/drafts/${encodeURIComponent(draft.id)}/copy`,
        {
          method: 'POST',
          body: {},
          timeoutMs: 3_500,
        },
      );
      const draftRec = asRecord(asRecord(raw)?.draft);
      const text =
        asString(draftRec?.body) ||
        (locale === 'en' ? draft.contentEn : draft.contentZh);
      await navigator.clipboard.writeText(text);
      setCopiedId(draft.id);
    } catch (err) {
      setActionError(describeStoreError(err).text);
    } finally {
      setBusyId(null);
    }
  }

  async function handleExportDraft(draft: OutboundDraftItem): Promise<void> {
    if (!canExportOrCopyDraft(draft.state)) {
      setActionError(
        locale === 'en'
          ? 'Draft is not reviewed_ready; export stays locked.'
          : '草稿尚未通过外发合规复核（reviewed_ready），禁止导出。',
      );
      return;
    }
    setActionError(null);
    setBusyId(draft.id);
    let exportedText = locale === 'en' ? draft.contentEn : draft.contentZh;
    try {
      const raw = await storeFetchJson<unknown>(
        `/api/store/drafts/${encodeURIComponent(draft.id)}/export`,
        {
          method: 'POST',
          body: {},
          timeoutMs: 3_500,
        },
      );
      const draftRec = asRecord(asRecord(raw)?.draft);
      exportedText = asString(draftRec?.body) || exportedText;
    } catch (err) {
      setActionError(describeStoreError(err).text);
      setBusyId(null);
      return;
    }
    setBusyId(null);
    if (typeof document !== 'undefined') {
      const blob = new Blob([exportedText], {
        type: 'text/plain;charset=utf-8',
      });
      const url = URL.createObjectURL(blob);
      const a = document.createElement('a');
      a.href = url;
      a.download = `${draft.id}.txt`;
      a.click();
      URL.revokeObjectURL(url);
    }
  }

  return (
    <HairlineCard className="p-5">
      <h3 className="text-sm font-semibold text-on-surface sm:text-base">
        {dict.draftsTitle}
      </h3>
      {actionError && (
        <p role="alert" className="mt-2 text-xs font-medium text-error">
          {actionError}
        </p>
      )}
      <div className="mt-3 space-y-3">
        {drafts.map((draft) => {
          const allowed = canExportOrCopyDraft(draft.state);
          return (
            <div
              key={draft.id}
              className="rounded-md border border-border bg-surface-soft p-4"
            >
              <div className="flex flex-wrap items-center justify-between gap-2">
                <span className="text-xs font-semibold text-on-surface sm:text-sm">
                  {locale === 'en' ? draft.titleEn : draft.titleZh}
                </span>
                <StatusBadge tone={allowed ? 'success' : 'warning'}>
                  {allowed ? dict.draftReadyBadge : dict.draftLockedBadge}
                </StatusBadge>
              </div>
              <pre className="mt-2 whitespace-pre-wrap font-sans text-xs leading-relaxed text-on-surface-muted">
                {locale === 'en' ? draft.contentEn : draft.contentZh}
              </pre>
              <div className="mt-3 flex flex-wrap items-center gap-2">
                <button
                  type="button"
                  disabled={!allowed || busyId === draft.id}
                  onClick={() => void handleCopyDraft(draft)}
                  className={`min-h-[38px] rounded-full px-4 text-xs font-medium ${
                    allowed
                      ? 'bg-primary text-on-primary hover:bg-primary-hover'
                      : 'cursor-not-allowed border border-border bg-surface text-on-surface-muted opacity-60'
                  }`}
                >
                  {dict.copyDraftBtn}
                </button>
                <button
                  type="button"
                  disabled={!allowed || busyId === draft.id}
                  onClick={() => void handleExportDraft(draft)}
                  className={`min-h-[38px] rounded-full border border-border px-4 text-xs font-medium ${
                    allowed
                      ? 'bg-surface text-on-surface hover:bg-surface-tint'
                      : 'cursor-not-allowed bg-surface text-on-surface-muted opacity-60'
                  }`}
                >
                  {dict.exportDraftBtn}
                </button>
                {copiedId === draft.id && (
                  <span className="text-xs font-medium text-success">
                    {dict.draftCopiedNotice}
                  </span>
                )}
              </div>
            </div>
          );
        })}
      </div>
    </HairlineCard>
  );
}

/* -------------------------------------------------------------------------- */
/* 3. 72h Per-Unit Quality Appeal Drawer / Modal                              */
/* -------------------------------------------------------------------------- */

export function AppealDrawerModal({
  locale,
  runNumber,
  isOpen,
  onClose,
  onSubmitted,
  mode = 'appeal',
  unitIds = [],
}: {
  readonly locale: Locale;
  readonly runNumber: string;
  readonly isOpen: boolean;
  readonly onClose: () => void;
  readonly onSubmitted: () => void;
  readonly mode?: 'appeal' | 'materials';
  readonly unitIds?: readonly string[];
}): React.JSX.Element {
  const dict = pickLocale(TRIAL_REMOTE_MESSAGES, locale).wizard.appealModal;
  const [unitId, setUnitId] = useState<string>('');
  const [reason, setReason] = useState<string>('');
  const [uploadError, setUploadError] = useState<string | null>(null);
  const [attachmentName, setAttachmentName] = useState<string | null>(null);
  const [uploadedFileId, setUploadedFileId] = useState<string | null>(null);
  const [uploading, setUploading] = useState<boolean>(false);
  const [submitting, setSubmitting] = useState<boolean>(false);
  const [submitError, setSubmitError] = useState<string | null>(null);

  const uploadInputFile = useRuntimeConsoleStore((s) => s.uploadInputFile);
  const submitAppeal = useRuntimeConsoleStore((s) => s.submitAppeal);
  const addAppealMaterials = useRuntimeConsoleStore(
    (s) => s.addAppealMaterials,
  );

  useEffect(() => {
    if (!isOpen) return;
    setUnitId('');
    setReason('');
    setUploadError(null);
    setAttachmentName(null);
    setUploadedFileId(null);
    setUploading(false);
    setSubmitting(false);
    setSubmitError(null);
  }, [isOpen]);

  if (!isOpen) {
    return <></>;
  }

  async function handleAppealFileChange(
    e: React.ChangeEvent<HTMLInputElement>,
  ): Promise<void> {
    const f = e.target.files?.[0];
    if (!f) return;
    const check = validateUploadFileSize(f.size, 'appeal');
    if (!check.valid) {
      setUploadError(locale === 'en' ? check.messageEn : check.messageZh);
      setAttachmentName(null);
      setUploadedFileId(null);
      return;
    }
    setUploadError(null);
    setUploading(true);
    const res = await uploadInputFile(f, 'appeal');
    setUploading(false);
    if (!res.ok || !res.fileId) {
      setUploadError(res.errorText ?? 'UPLOAD_FAILED');
      setAttachmentName(null);
      setUploadedFileId(null);
      return;
    }
    setUploadedFileId(res.fileId);
    setAttachmentName(res.fileSummary ?? f.name);
  }

  async function handleSubmit(e: React.FormEvent): Promise<void> {
    e.preventDefault();
    const trimmed = reason.trim();
    if (uploading || submitting) return;
    if (mode === 'appeal' && !trimmed) return;
    if (mode === 'materials' && !trimmed && !uploadedFileId) {
      setSubmitError(
        locale === 'en'
          ? 'Write a supplementary note or upload an evidence file.'
          : '请填写补充说明或上传举证附件。',
      );
      return;
    }
    setSubmitting(true);
    setSubmitError(null);
    const res =
      mode === 'materials'
        ? await addAppealMaterials(runNumber, {
            ...(trimmed ? { note: trimmed } : {}),
            ...(uploadedFileId ? { fileIds: [uploadedFileId] } : {}),
          })
        : await submitAppeal(runNumber, {
            reason: trimmed,
            ...(unitId ? { unitId } : {}),
            ...(uploadedFileId ? { fileIds: [uploadedFileId] } : {}),
          });
    setSubmitting(false);
    if (!res.ok) {
      setSubmitError(res.errorText ?? res.errorCode ?? 'SUBMIT_FAILED');
      return;
    }
    onSubmitted();
    onClose();
  }

  return (
    <div
      role="dialog"
      aria-modal="true"
      aria-label={dict.title}
      className="fixed inset-0 z-50 flex items-end justify-center bg-black/40 p-0 sm:items-center sm:p-4"
    >
      <div className="w-full max-w-lg rounded-t-xl border border-border bg-surface p-6 shadow-apple-sheet sm:rounded-lg">
        <div className="flex items-center justify-between gap-2">
          <h3 className="text-base font-semibold text-on-surface sm:text-lg">
            {mode === 'materials'
              ? locale === 'en'
                ? 'Add Appeal Evidence'
                : '补充申诉举证材料'
              : dict.title}
          </h3>
          <Numeric
            mono
            value={runNumber}
            className="text-xs text-on-surface-muted"
          />
        </div>
        <p className="mt-1.5 text-xs leading-relaxed text-on-surface-muted">
          {dict.subtitle}
        </p>

        <form onSubmit={(e) => void handleSubmit(e)} className="mt-4 space-y-4">
          {mode === 'appeal' && (
            <div>
              <label className="block text-xs font-medium text-on-surface">
                {dict.unitSelectLabel}
              </label>
              <select
                value={unitId}
                onChange={(e) => setUnitId(e.target.value)}
                className="mt-1 min-h-[40px] w-full rounded border border-border bg-surface-soft px-3 text-xs text-on-surface sm:text-sm"
              >
                <option value="">
                  {locale === 'en' ? 'All units in this run' : '全部单元'}
                </option>
                {unitIds.map((uid) => (
                  <option key={uid} value={uid}>
                    {`UNIT-${String(uid).padStart(2, '0')}`}
                  </option>
                ))}
              </select>
            </div>
          )}

          <div>
            <textarea
              rows={3}
              required={mode === 'appeal'}
              value={reason}
              onChange={(e) => setReason(e.target.value)}
              placeholder={dict.reasonPlaceholder}
              className="w-full rounded border border-border bg-surface-soft p-3 text-xs text-on-surface sm:text-sm"
            />
          </div>

          <div>
            <input
              type="file"
              accept="image/*"
              disabled={uploading || submitting}
              onChange={(e) => void handleAppealFileChange(e)}
              className="block w-full text-xs text-on-surface-muted"
            />
            {uploading && (
              <p className="mt-1 text-xs text-on-surface-muted">
                {locale === 'en' ? 'Uploading evidence…' : '正在上传举证附件…'}
              </p>
            )}
            {attachmentName && (
              <p className="mt-1 text-xs text-success">{attachmentName}</p>
            )}
            {uploadError && (
              <p role="alert" className="mt-1 text-xs text-error">
                {uploadError}
              </p>
            )}
          </div>

          {submitError && (
            <p role="alert" className="text-xs font-medium text-error">
              {submitError}
            </p>
          )}

          <div className="flex flex-wrap items-center justify-end gap-2 pt-2">
            <button
              type="button"
              onClick={onClose}
              className="min-h-[44px] rounded-full border border-border bg-surface px-4 text-xs font-medium text-on-surface"
            >
              {dict.cancelBtn}
            </button>
            <button
              type="submit"
              disabled={
                uploading ||
                submitting ||
                (mode === 'appeal'
                  ? !reason.trim()
                  : !reason.trim() && !uploadedFileId)
              }
              className="min-h-[44px] rounded-full bg-primary px-5 text-xs font-medium text-on-primary hover:bg-primary-hover disabled:opacity-50"
            >
              {submitting
                ? locale === 'en'
                  ? 'Submitting…'
                  : '提交中…'
                : mode === 'materials'
                  ? locale === 'en'
                    ? 'Add Evidence'
                    : '提交补充材料'
                  : dict.submitAppealBtn}
            </button>
          </div>
        </form>
      </div>
    </div>
  );
}

/* -------------------------------------------------------------------------- */
/* 4. Post-Delivery Cross-Product Continuation Card (bind-matter -> #M-204)   */
/* -------------------------------------------------------------------------- */

export function PostDeliveryMatterBindCard({
  locale,
  runNumber,
  boundMatterRef,
}: {
  readonly locale: Locale;
  readonly runNumber: string;
  readonly boundMatterRef: string | null;
}): React.JSX.Element {
  const dict = pickLocale(TRIAL_REMOTE_MESSAGES, locale).wizard.delivery;
  const matterBindInput = useRuntimeConsoleStore((s) => s.matterBindInput);
  const matterBindPhase = useRuntimeConsoleStore((s) => s.matterBindPhase);
  const matterBindErrorCode = useRuntimeConsoleStore(
    (s) => s.matterBindErrorCode,
  );
  const setMatterBindInput = useRuntimeConsoleStore(
    (s) => s.setMatterBindInput,
  );
  const bindRunToMatterIdempotent = useRuntimeConsoleStore(
    (s) => s.bindRunToMatterIdempotent,
  );
  const verifyPendingMatterBind = useRuntimeConsoleStore(
    (s) => s.verifyPendingMatterBind,
  );
  const validatePreview = validateMatterRefErrorText(matterBindErrorCode, locale);

  const isUnknownLocked = matterBindPhase === 'UNKNOWN_PENDING_VERIFY';

  async function handleBindSubmit(e: React.FormEvent): Promise<void> {
    e.preventDefault();
    await bindRunToMatterIdempotent(runNumber, matterBindInput);
  }

  return (
    <HairlineCard tinted className="p-5">
      <div className="flex flex-wrap items-center justify-between gap-2">
        <h3 className="text-sm font-semibold text-on-surface sm:text-base">
          {dict.matterCardTitle}
        </h3>
        <StatusBadge tone={boundMatterRef ? 'success' : 'primary'}>
          {boundMatterRef
            ? `${dict.matterBoundSuccessPrefix}${boundMatterRef}`
            : '0 credit'}
        </StatusBadge>
      </div>
      <p className="mt-2 text-xs leading-relaxed text-on-surface-muted sm:text-sm">
        {dict.matterCardRules}
      </p>

      {isUnknownLocked && (
        <div
          role="alert"
          className="mt-3 rounded-md border border-border bg-warning-soft p-3 text-xs text-warning"
        >
          <p>{dict.matterUnknownBanner}</p>
          <button
            type="button"
            onClick={() =>
              void verifyPendingMatterBind(runNumber, matterBindInput)
            }
            className="mt-2 inline-flex min-h-[38px] items-center rounded-full bg-primary px-4 text-xs font-medium text-on-primary"
          >
            {dict.matterVerifyBtn}
          </button>
        </div>
      )}

      {boundMatterRef ? (
        <div className="mt-3 rounded-md border border-border bg-surface p-3 text-xs text-success sm:text-sm">
          <span className="font-semibold">{dict.matterBoundSuccessPrefix}</span>
          <Numeric mono value={boundMatterRef} className="font-semibold" />
          <span>{dict.matterBoundAuditSuffix}</span>
        </div>
      ) : (
        <form
          onSubmit={(e) => void handleBindSubmit(e)}
          className="mt-4 flex flex-col gap-2.5 sm:flex-row sm:items-center"
        >
          <input
            type="text"
            value={matterBindInput}
            disabled={isUnknownLocked}
            onChange={(e) => setMatterBindInput(e.target.value)}
            placeholder={dict.matterInputPlaceholder}
            aria-label={dict.matterCardTitle}
            className="min-h-[44px] flex-1 rounded border border-border bg-surface px-3.5 font-mono text-xs text-on-surface sm:text-sm"
          />
          <button
            type="submit"
            disabled={isUnknownLocked}
            className="min-h-[44px] shrink-0 rounded-full bg-primary px-5 text-xs font-medium text-on-primary hover:bg-primary-hover disabled:cursor-not-allowed disabled:opacity-50 sm:text-sm"
          >
            {dict.matterBindBtn}
          </button>
        </form>
      )}

      {validatePreview && (
        <p role="alert" className="mt-2 text-xs font-medium text-error">
          {validatePreview}
        </p>
      )}
    </HairlineCard>
  );
}

function validateMatterRefErrorText(
  code: string | null,
  locale: Locale,
): string | null {
  if (!code) return null;
  if (code === 'MATTER_REF_CONTAINS_ASIN_OR_PII') {
    return locale === 'en'
      ? 'Product ASINs and private identifiers are prohibited; enter only short approved matter IDs like #M-204.'
      : '严禁传入商品 ASIN 或私有商品标识，仅允许填写获准事项短编号（如 #M-204）。';
  }
  if (code === 'INVALID_MATTER_REF' || code === 'MATTER_REF_EMPTY') {
    return locale === 'en'
      ? 'Invalid format: enter #M-<3-8 digits> (e.g. M-204 or #M-204) without free-form text.'
      : '事项编号格式校验未通过：仅放行 M-204 / #M-204 等短事项编号，拦截自由长文本。';
  }
  return locale === 'en'
    ? `Matter binding blocked (${code}).`
    : `事项关联暂未接通（${code}），请核验登录态或回执。`;
}
