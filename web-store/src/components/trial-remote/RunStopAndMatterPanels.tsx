'use client';

import React, { useEffect, useState } from 'react';
import { storeFetchJson } from '@/lib/api-client';
import { pickLocale, type Locale } from '@/lib/i18n';
import { formatRunStateLabel } from '@/lib/formatters';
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
import type { RemoteRunRecordDto } from '@/lib/store-run-mappers';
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
      globalThis.setTimeout(() => {
        URL.revokeObjectURL(url);
      }, 1_000);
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

const APPEAL_MAX_FILES = 5;

interface AppealUnitOption {
  readonly position: string;
  readonly filename: string;
  readonly state: string;
}

function mapRunUnitOptions(run: RemoteRunRecordDto | null): AppealUnitOption[] {
  if (!run) return [];
  const byPosition = new Map<string, AppealUnitOption>();
  for (const link of run.unitLinks) {
    const position = link.position.trim();
    if (!position) continue;
    byPosition.set(position, {
      position,
      filename: link.filename && link.filename !== `UNIT-${position}` ? link.filename : '',
      state: link.state,
    });
  }
  for (const rawId of run.unitIds) {
    const position = rawId.trim();
    if (position && !byPosition.has(position)) {
      byPosition.set(position, { position, filename: '', state: '' });
    }
  }
  return Array.from(byPosition.values()).sort((a, b) => {
    const an = Number(a.position);
    const bn = Number(b.position);
    if (Number.isFinite(an) && Number.isFinite(bn)) return an - bn;
    return a.position.localeCompare(b.position);
  });
}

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
  const [unitOptions, setUnitOptions] = useState<readonly AppealUnitOption[]>([]);
  const [unitsLoading, setUnitsLoading] = useState<boolean>(false);
  const [unitsError, setUnitsError] = useState<string | null>(null);
  const [reason, setReason] = useState<string>('');
  const [uploadError, setUploadError] = useState<string | null>(null);
  const [attachmentNames, setAttachmentNames] = useState<readonly string[]>([]);
  const [uploadedFileIds, setUploadedFileIds] = useState<readonly string[]>([]);
  const [uploading, setUploading] = useState<boolean>(false);
  const [submitting, setSubmitting] = useState<boolean>(false);
  const [submitError, setSubmitError] = useState<string | null>(null);

  const uploadInputFile = useRuntimeConsoleStore((s) => s.uploadInputFile);
  const submitAppeal = useRuntimeConsoleStore((s) => s.submitAppeal);
  const addAppealMaterials = useRuntimeConsoleStore(
    (s) => s.addAppealMaterials,
  );
  const loadRunDetail = useRuntimeConsoleStore((s) => s.loadRunDetail);

  useEffect(() => {
    if (!isOpen) return;
    setUnitId('');
    setReason('');
    setUploadError(null);
    setAttachmentNames([]);
    setUploadedFileIds([]);
    setUploading(false);
    setSubmitting(false);
    setSubmitError(null);
    setUnitsError(null);

    if (mode !== 'appeal') {
      setUnitOptions([]);
      setUnitsLoading(false);
      return;
    }

    const existing = useRuntimeConsoleStore
      .getState()
      .runs.find((r) => r.runNumber === runNumber) ?? null;
    setUnitOptions(mapRunUnitOptions(existing));
    let active = true;
    setUnitsLoading(true);
    void loadRunDetail(runNumber).then((fresh) => {
      if (!active) return;
      setUnitsLoading(false);
      if (!fresh) {
        setUnitsError(
          locale === 'en'
            ? 'Unable to load real run units. Refresh the run detail and try again.'
            : '未能加载本次运行的真实单元明细，请刷新运行详情后重试。',
        );
        return;
      }
      setUnitOptions(mapRunUnitOptions(fresh));
    });
    return () => {
      active = false;
    };
  }, [isOpen, mode, runNumber, locale, loadRunDetail]);

  if (!isOpen) {
    return <></>;
  }

  async function handleAppealFileChange(
    e: React.ChangeEvent<HTMLInputElement>,
  ): Promise<void> {
    const files = Array.from(e.target.files ?? []);
    e.target.value = '';
    if (files.length === 0) return;
    const remaining = APPEAL_MAX_FILES - uploadedFileIds.length;
    if (remaining <= 0) {
      setUploadError(
        locale === 'en'
          ? `At most ${APPEAL_MAX_FILES} appeal attachments are allowed.`
          : `最多可上传 ${APPEAL_MAX_FILES} 张申诉举证附件。`,
      );
      return;
    }
    const pendingFiles = files.slice(0, remaining);
    const errors: string[] = [];
    const accepted: File[] = [];
    for (const f of pendingFiles) {
      const check = validateUploadFileSize(f.size, 'appeal');
      if (!check.valid) {
        errors.push(locale === 'en' ? check.messageEn : check.messageZh);
      } else {
        accepted.push(f);
      }
    }
    if (files.length > remaining) {
      errors.push(
        locale === 'en'
          ? `Only ${remaining} more attachment slot(s) available; extra files were skipped.`
          : `仅剩余 ${remaining} 个附件名额，超出部分已跳过。`,
      );
    }
    setUploading(true);
    const uploadedIds: string[] = [];
    const uploadedNames: string[] = [];
    for (const f of accepted) {
      const res = await uploadInputFile(f, 'appeal');
      if (!res.ok || !res.fileId) {
        errors.push(res.errorText ?? 'UPLOAD_FAILED');
        continue;
      }
      uploadedIds.push(res.fileId);
      uploadedNames.push(res.fileSummary ?? f.name);
    }
    setUploading(false);
    if (uploadedIds.length > 0) {
      setUploadedFileIds((prev) => [...prev, ...uploadedIds]);
      setAttachmentNames((prev) => [...prev, ...uploadedNames]);
    }
    setUploadError(errors.length > 0 ? errors.join('; ') : null);
  }

  async function handleSubmit(e: React.FormEvent): Promise<void> {
    e.preventDefault();
    const trimmed = reason.trim();
    if (uploading || submitting) return;
    if (mode === 'appeal' && !trimmed) return;
    if (mode === 'materials' && !trimmed && uploadedFileIds.length === 0) {
      setSubmitError(
        locale === 'en'
          ? 'Write a supplementary note or upload an evidence file.'
          : '请填写补充说明或上传举证附件。',
      );
      return;
    }
    const realUnits = unitOptions.map((u) => u.position);
    const selectedUnits = unitId ? [unitId] : realUnits;
    if (mode === 'appeal' && selectedUnits.length === 0) {
      setSubmitError(
        locale === 'en'
          ? 'No real run units loaded. Refresh the run detail and try again.'
          : '尚未加载到真实运行单元，无法提交申诉，请刷新运行详情后重试。',
      );
      return;
    }
    setSubmitting(true);
    setSubmitError(null);
    const fileIds = [...uploadedFileIds];
    const res =
      mode === 'materials'
        ? await addAppealMaterials(runNumber, {
            ...(trimmed ? { note: trimmed } : {}),
            ...(fileIds.length > 0 ? { fileIds } : {}),
          })
        : await submitAppeal(runNumber, {
            reason: trimmed,
            units: selectedUnits,
            ...(fileIds.length > 0 ? { fileIds } : {}),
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
                {unitOptions.map((unit) => (
                  <option key={unit.position} value={unit.position}>
                    {unit.filename
                      ? `${unit.position} · ${unit.filename}`
                      : unit.position}
                    {unit.state ? ` (${formatRunStateLabel(unit.state, locale)})` : ''}
                  </option>
                ))}
              </select>
              {unitsLoading && (
                <p className="mt-1 text-xs text-on-surface-muted">
                  {locale === 'en'
                    ? 'Loading real run units…'
                    : '正在加载真实运行单元…'}
                </p>
              )}
              {unitsError && (
                <p role="alert" className="mt-1 text-xs text-error">
                  {unitsError}
                </p>
              )}
              {!unitsLoading && !unitsError && unitOptions.length === 0 && (
                <p className="mt-1 text-xs text-error">
                  {locale === 'en'
                    ? 'No real run units loaded yet.'
                    : '尚未加载到真实运行单元。'}
                </p>
              )}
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
              multiple
              disabled={
                uploading ||
                submitting ||
                uploadedFileIds.length >= APPEAL_MAX_FILES
              }
              onChange={(e) => void handleAppealFileChange(e)}
              className="block w-full text-xs text-on-surface-muted"
            />
            {uploading && (
              <p className="mt-1 text-xs text-on-surface-muted">
                {locale === 'en' ? 'Uploading evidence…' : '正在上传举证附件…'}
              </p>
            )}
            {attachmentNames.length > 0 && (
              <ul className="mt-1 space-y-1 text-xs text-success">
                {attachmentNames.map((name, idx) => (
                  <li key={`${uploadedFileIds[idx] ?? idx}-${name}`}>{name}</li>
                ))}
              </ul>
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
                  ? !reason.trim() || unitOptions.length === 0
                  : !reason.trim() && uploadedFileIds.length === 0)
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
