'use client';

import React from 'react';
import { pickLocale, type Locale } from '@/lib/i18n';
import { formatRunStateLabel } from '@/lib/formatters';
import type { RemoteRunRecordDto } from '@/lib/runtime-console-data';
import { isSignedDownloadLinkUsable } from '@/lib/store-http';
import { TRIAL_REMOTE_MESSAGES } from '@/locales/trial-remote.messages';
import {
  OutboundDraftGatePanel,
  PostDeliveryMatterBindCard,
  StopReleaseAuditBanner,
} from '@/components/trial-remote/RunStopAndMatterPanels';
import { DeliverableViewRouter } from '@/components/run/DeliverableViewRouter';
import { Numeric } from '@/components/ui/Numeric';
import { HairlineCard, StatusBadge } from '@/components/ui/Primitives';

function SignedUnitAction({
  url,
  label,
  unavailableLabel,
}: {
  readonly url: string | null;
  readonly label: string;
  readonly unavailableLabel: string;
}): React.JSX.Element {
  if (isSignedDownloadLinkUsable(url)) {
    return (
      <a
        href={url!}
        target="_blank"
        rel="noopener noreferrer"
        className="inline-flex min-h-[34px] items-center rounded-full border border-border bg-surface px-3 text-[11px] font-medium text-primary-text hover:bg-surface-tint"
      >
        {label}
      </a>
    );
  }
  return (
    <button
      type="button"
      disabled
      className="inline-flex min-h-[34px] cursor-not-allowed items-center rounded-full border border-border bg-surface px-3 text-[11px] font-medium text-on-surface-muted opacity-60"
    >
      {label} · {unavailableLabel}
    </button>
  );
}

export function WebRunRunningStepCard({
  locale,
  run,
  actionPending,
  onRefresh,
  onStop,
  onRetry,
  onViewDeliverables,
}: {
  readonly locale: Locale;
  readonly run: RemoteRunRecordDto;
  readonly actionPending: boolean;
  readonly onRefresh: () => void;
  readonly onStop: () => void;
  readonly onRetry: () => void;
  readonly onViewDeliverables: () => void;
}): React.JSX.Element {
  const dict = pickLocale(TRIAL_REMOTE_MESSAGES, locale).wizard;

  return (
    <HairlineCard elevated className="space-y-5 p-6">
      <div className="flex flex-wrap items-center justify-between gap-2">
        <div>
          <span className="text-xs text-on-surface-muted">
            {dict.running.runNoLabel}：
          </span>
          <Numeric
            mono
            value={run.runNumber}
            className="text-sm font-semibold text-on-surface"
          />
        </div>
        <StatusBadge tone="primary">{formatRunStateLabel(run.state, locale)}</StatusBadge>
      </div>

      <div>
        <div className="flex items-center justify-between text-xs text-on-surface-muted">
          <span>{dict.running.progressLabel}</span>
          <Numeric value={`${run.progressPercent}%`} />
        </div>
        <div className="mt-2 h-2.5 w-full overflow-hidden rounded-full bg-surface-soft">
          <div
            style={{ width: `${run.progressPercent}%` }}
            className="h-full bg-primary spring-transition"
          />
        </div>
      </div>

      {run.failureCode && (
        <p className="text-xs font-medium text-error">{run.failureCode}</p>
      )}

      {run.state === 'failed' && run.deliverableView != null && (
        <DeliverableViewRouter
          locale={locale}
          view={run.deliverableView}
          deliverables={run.deliverables}
        />
      )}

      {run.stopAudit && (
        <StopReleaseAuditBanner locale={locale} audit={run.stopAudit} />
      )}

      <div className="flex flex-wrap items-center gap-2.5">
        <button
          type="button"
          disabled={actionPending}
          onClick={onRefresh}
          className="min-h-[40px] rounded-full border border-border bg-surface px-4 text-xs font-medium text-on-surface hover:bg-surface-soft disabled:opacity-50"
        >
          {dict.running.refreshBtn}
        </button>
        <button
          type="button"
          disabled={!run.canCancel || actionPending}
          onClick={onStop}
          className="min-h-[40px] rounded-full border border-border bg-warning-soft px-4 text-xs font-medium text-warning disabled:cursor-not-allowed disabled:opacity-50"
        >
          {dict.running.stopBtn}
        </button>
        <button
          type="button"
          disabled={run.state !== 'failed' || actionPending}
          onClick={onRetry}
          className="min-h-[40px] rounded-full border border-border bg-surface px-4 text-xs font-medium text-on-surface-muted hover:text-on-surface disabled:cursor-not-allowed disabled:opacity-50"
        >
          {dict.running.retryBtn}
        </button>
        {run.state === 'delivered' && (
          <button
            type="button"
            onClick={onViewDeliverables}
            className="min-h-[40px] rounded-full bg-primary px-4 text-xs font-medium text-on-primary hover:bg-primary-hover"
          >
            {locale === 'en'
              ? 'View deliverables & review →'
              : '查看产物与交付验收 →'}
          </button>
        )}
      </div>
    </HairlineCard>
  );
}

export function WebRunDeliveryStepCard({
  locale,
  run,
  actionPending,
  onAccept,
  onOpenAppeal,
  onOpenMaterials,
}: {
  readonly locale: Locale;
  readonly run: RemoteRunRecordDto;
  readonly actionPending: boolean;
  readonly onAccept: () => void;
  readonly onOpenAppeal: () => void;
  readonly onOpenMaterials: () => void;
}): React.JSX.Element {
  const dict = pickLocale(TRIAL_REMOTE_MESSAGES, locale).wizard;

  return (
    <div className="space-y-5">
      <HairlineCard elevated className="p-6">
        <div className="flex flex-wrap items-center justify-between gap-2">
          <h2 className="text-lg font-semibold text-on-surface">
            {dict.delivery.title}
          </h2>
          <StatusBadge
            tone={run.remainingAppealHours > 0 ? 'warning' : 'neutral'}
          >
            {dict.delivery.windowCountdownLabel}：
            <Numeric value={`${run.remainingAppealHours}h`} />
          </StatusBadge>
        </div>

        <div className="mt-4 flex flex-wrap items-center gap-3">
          {run.acceptedAt ? (
            <StatusBadge tone="success">
              {dict.delivery.acceptedBadge}
            </StatusBadge>
          ) : run.appealState === 'open' ? (
            <>
              <StatusBadge tone="warning">
                {dict.delivery.appealOpenBadge}
              </StatusBadge>
              <button
                type="button"
                disabled={run.appealMaterialsSubmitted >= 10 || actionPending}
                onClick={onOpenMaterials}
                className="min-h-[40px] rounded-full border border-border bg-surface px-4 text-xs font-medium text-on-surface hover:bg-surface-soft disabled:opacity-50"
              >
                {dict.delivery.appealSupplementBtn} (
                <Numeric value={`${run.appealMaterialsSubmitted}/10`} />)
              </button>
            </>
          ) : run.canAccept || run.canAppeal ? (
            <>
              <button
                type="button"
                disabled={!run.canAccept || actionPending}
                onClick={onAccept}
                className="min-h-[44px] rounded-full bg-primary px-5 text-xs font-medium text-on-primary hover:bg-primary-hover disabled:opacity-50 sm:text-sm"
              >
                {dict.delivery.acceptBtn}
              </button>
              <button
                type="button"
                disabled={!run.canAppeal || actionPending}
                onClick={onOpenAppeal}
                className="min-h-[44px] rounded-full border border-border bg-surface px-5 text-xs font-medium text-on-surface hover:bg-surface-soft disabled:opacity-50 sm:text-sm"
              >
                {dict.delivery.appealBtn}
              </button>
            </>
          ) : (
            <StatusBadge tone="neutral">
              {locale === 'en'
                ? 'Acceptance / appeal window closed'
                : '验收与申诉窗口已关闭'}
            </StatusBadge>
          )}
        </div>

        <div className="mt-6 border-t border-border pt-4">
          <h3 className="text-sm font-semibold text-on-surface">
            {dict.delivery.deliverablesTitle}
          </h3>
          {run.deliverables.length === 0 &&
            !run.summaryCsv &&
            run.unitLinks.every(
              (u) => !u.inputUrl && !u.annotationUrl,
            ) && (
              <p className="mt-3 text-xs text-on-surface-muted">
                {locale === 'en'
                  ? 'No signed download link generated yet (or it has expired). Refresh after delivery completes.'
                  : '暂未生成可用签名下载链接（可能尚未生成或已过期），交付完成刷新后重试。'}
              </p>
            )}
          {run.deliverables.length > 0 && (
            <div className="mt-3 space-y-2.5">
              {run.deliverables.map((dlv) => {
                const usable = isSignedDownloadLinkUsable(dlv.url);
                return (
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
                        {(locale === 'en' ? dlv.summaryEn : dlv.summaryZh) ||
                          dlv.contentType}
                      </p>
                    </div>
                    {usable ? (
                      <a
                        href={dlv.url!}
                        target="_blank"
                        rel="noopener noreferrer"
                        className="inline-flex min-h-[36px] shrink-0 items-center justify-center rounded-full border border-border bg-surface px-3.5 text-xs font-medium text-primary-text hover:bg-surface-tint"
                      >
                        {dict.delivery.downloadCta}
                      </a>
                    ) : (
                      <button
                        type="button"
                        disabled
                        className="inline-flex min-h-[36px] shrink-0 cursor-not-allowed items-center justify-center rounded-full border border-border bg-surface px-3.5 text-xs font-medium text-on-surface-muted opacity-60"
                      >
                        {locale === 'en'
                          ? 'Signed link unavailable / expired'
                          : '签名链接未生成或已过期'}
                      </button>
                    )}
                  </div>
                );
              })}
            </div>
          )}
          {run.summaryCsv && (
            <div className="mt-3 flex flex-wrap gap-2">
              {(['zh', 'en'] as const).map((lang) => {
                const url = run.summaryCsv?.[lang] ?? '';
                const usable = isSignedDownloadLinkUsable(url);
                const label =
                  lang === 'zh'
                    ? locale === 'en'
                      ? 'Summary CSV (zh)'
                      : '对账明细 CSV（中文）'
                    : locale === 'en'
                      ? 'Summary CSV (en)'
                      : '对账明细 CSV（英文）';
                return usable ? (
                  <a
                    key={lang}
                    href={url}
                    target="_blank"
                    rel="noopener noreferrer"
                    className="inline-flex min-h-[36px] items-center rounded-full border border-border bg-surface-soft px-3.5 text-xs font-medium text-primary-text hover:bg-surface-tint"
                  >
                    {label}
                  </a>
                ) : (
                  <button
                    key={lang}
                    type="button"
                    disabled
                    className="inline-flex min-h-[36px] cursor-not-allowed items-center rounded-full border border-border bg-surface-soft px-3.5 text-xs font-medium text-on-surface-muted opacity-60"
                  >
                    {label} · {locale === 'en' ? 'expired' : '已过期'}
                  </button>
                );
              })}
            </div>
          )}
          {run.unitLinks.length > 0 && (
            <div className="mt-4 space-y-2">
              <h4 className="text-xs font-semibold text-on-surface-muted">
                {locale === 'en'
                  ? 'Per-unit signed artifacts'
                  : '逐单元签名交付件'}
              </h4>
              {run.unitLinks.map((unit) => (
                <div
                  key={unit.position}
                  className="flex flex-col justify-between gap-2 rounded-md border border-border bg-surface-soft p-3 sm:flex-row sm:items-center"
                >
                  <div className="min-w-0">
                    <div className="font-mono text-xs font-semibold text-on-surface">
                      {`UNIT-${unit.position.padStart(2, '0')}`} · {unit.filename}
                    </div>
                    <div className="mt-0.5 text-[11px] text-on-surface-muted">
                      {unit.state || '—'}
                    </div>
                  </div>
                  <div className="flex flex-wrap items-center gap-2">
                    <SignedUnitAction
                      url={unit.inputUrl}
                      label={locale === 'en' ? 'Input file' : '输入原图'}
                      unavailableLabel={locale === 'en' ? 'expired' : '已过期'}
                    />
                    <SignedUnitAction
                      url={unit.annotationUrl}
                      label={locale === 'en' ? 'Annotated image' : '标注结果图'}
                      unavailableLabel={locale === 'en' ? 'expired' : '已过期'}
                    />
                  </div>
                </div>
              ))}
            </div>
          )}
        </div>
      </HairlineCard>

      {run.deliverableView != null && (
        <DeliverableViewRouter
          locale={locale}
          view={run.deliverableView}
          deliverables={run.deliverables}
        />
      )}

      <OutboundDraftGatePanel locale={locale} drafts={run.drafts} />
      <PostDeliveryMatterBindCard
        locale={locale}
        runNumber={run.runNumber}
        boundMatterRef={run.boundMatterRef}
      />
    </div>
  );
}
