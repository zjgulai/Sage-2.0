'use client';

import React, { useEffect, useState } from 'react';
import type { Locale } from '@/lib/i18n';
import type { RemoteRunRecordDto } from '@/lib/store-run-mappers';
import type { DeliverableViewV1Dto } from '@/lib/workflow-schema-types';
import { fetchWorkflowGuestPreview, runWorkflowSampleTrial } from '@/lib/workflow-trial-api';
import { DeliverableViewRouter } from '@/components/run/DeliverableViewRouter';
import { HairlineCard, StatusBadge } from '@/components/ui/Primitives';

export interface WorkflowSampleTrialBarProps {
  readonly locale: Locale;
  readonly workflowSlug: string;
  readonly authenticated: boolean;
  readonly authHref: string;
  readonly disabled?: boolean;
  readonly initialGuestPreview?: DeliverableViewV1Dto | null;
  readonly initialGuestNotice?: string | null;
  readonly fetchImpl?: typeof fetch;
  readonly onSampleRunDelivered: (run: RemoteRunRecordDto) => void;
}

export function WorkflowSampleTrialBar({
  locale,
  workflowSlug,
  authenticated,
  authHref,
  disabled = false,
  initialGuestPreview = null,
  initialGuestNotice = null,
  fetchImpl,
  onSampleRunDelivered,
}: WorkflowSampleTrialBarProps): React.JSX.Element {
  const isEn = locale === 'en';
  const [pending, setPending] = useState(false);
  const [errorText, setErrorText] = useState<string | null>(null);
  const [guestPreview, setGuestPreview] = useState<DeliverableViewV1Dto | null>(initialGuestPreview);
  const [guestNotice, setGuestNotice] = useState<string | null>(initialGuestNotice);

  useEffect(() => {
    setErrorText(null);
    setGuestPreview(initialGuestPreview);
    setGuestNotice(initialGuestNotice);
  }, [initialGuestNotice, initialGuestPreview, workflowSlug]);

  async function handleRunSample(): Promise<void> {
    if (!workflowSlug || pending || disabled) return;
    setErrorText(null);
    setPending(true);
    const reqOpts = fetchImpl ? { fetchImpl } : undefined;
    if (authenticated) {
      const res = await runWorkflowSampleTrial(workflowSlug, locale, reqOpts);
      setPending(false);
      if (!res.ok) { setErrorText(res.errorText); return; }
      onSampleRunDelivered(res.run);
      return;
    }
    const res = await fetchWorkflowGuestPreview(workflowSlug, locale, reqOpts);
    setPending(false);
    if (!res.ok) { setErrorText(res.errorText); return; }
    setGuestPreview(res.view);
    setGuestNotice(res.guestPreviewNotice);
  }

  const defaultGuestNotice = isEn
    ? 'Sign in to export the full signed .xlsx workbook and Markdown report at 0 Credits.'
    : '登录后即可 0 Credits 导出完整签名 .xlsx Excel 工作簿与对账报告。';

  return (
    <HairlineCard
      tinted
      data-sample-trial-bar="true"
      data-sample-trial-mode={authenticated ? 'authenticated' : 'guest'}
      className="space-y-4 p-4 sm:p-5"
    >
      <div className="flex flex-col justify-between gap-3 sm:flex-row sm:items-center">
        <div className="space-y-1">
          <div className="flex flex-wrap items-center gap-2">
            <StatusBadge tone="success">{isEn ? '0 Credits · 3s Instant Trial' : '0 Credits · 3 秒免表试跑'}</StatusBadge>
            <StatusBadge tone="neutral">
              {authenticated ? (isEn ? 'Full report + .xlsx export' : '完整报告 + .xlsx 下载') : (isEn ? 'Guest 8-block preview' : '游客 8 积木秒看')}
            </StatusBadge>
          </div>
          <p className="text-xs leading-relaxed text-on-surface-muted">
            {authenticated
              ? isEn
                ? 'Run the server-owned desensitized cross-border sample to inspect all 8 deliverable blocks and signed .xlsx / .md / .json downloads at zero cost.'
                : '无需整理自有表格，一键调用官方脱敏跨境样本完成确定性核算，秒出完整 8 积木报告与 7 天签名 .xlsx / .md / .json 下载。'
              : isEn
                ? 'Preview all 8 deliverable blocks instantly without signing in. Sign in anytime to run a 0-Credit sample and export the full .xlsx workbook.'
                : '无需登录即可秒看完整 8 积木交付视图；登录后可 0 Credits 生成真实报告并导出标准 .xlsx 工作簿。'}
          </p>
        </div>
        <button
          type="button"
          data-sample-trial-cta="true"
          disabled={disabled || pending || !workflowSlug}
          onClick={() => void handleRunSample()}
          className="inline-flex min-h-[44px] shrink-0 items-center justify-center rounded-full bg-primary px-5 text-xs font-semibold text-on-primary shadow-apple-sm spring-transition hover:bg-primary-hover disabled:cursor-not-allowed disabled:opacity-50 sm:text-sm"
        >
          {pending
            ? isEn ? 'Loading standard sample…' : '正在载入标准示例数据…'
            : isEn
              ? 'No spreadsheet handy? Load standard sample (3s · 0 Credits)'
              : '手头暂无报表？一键载入跨境标准示例数据（3 秒体验 · 0 Credits）'}
        </button>
      </div>

      {errorText && (
        <p role="alert" className="rounded-md border border-error/40 bg-error-soft px-3.5 py-2 text-xs font-medium text-error">
          {errorText}
        </p>
      )}

      {!authenticated && guestPreview && (
        <div data-guest-sample-preview="true" className="space-y-4 border-t border-border pt-4">
          <div className="flex flex-col justify-between gap-2.5 rounded-md border border-border bg-surface p-3.5 sm:flex-row sm:items-center">
            <p className="text-xs text-on-surface">
              <span className="font-semibold text-primary-text">
                {isEn ? 'Guest 8-block preview ready. ' : '已完成 8 积木游客预览。'}
              </span>
              <span className="text-on-surface-muted">{guestNotice || defaultGuestNotice}</span>
            </p>
            <div className="flex shrink-0 flex-wrap items-center gap-2">
              <a
                href={authHref}
                data-guest-export-signin="true"
                className="inline-flex min-h-[36px] items-center rounded-full bg-primary px-4 text-xs font-medium text-on-primary hover:bg-primary-hover"
              >
                {isEn ? 'Sign in to export Excel' : '登录可导出 Excel'}
              </a>
              <button
                type="button"
                onClick={() => setGuestPreview(null)}
                className="inline-flex min-h-[36px] items-center rounded-full border border-border bg-surface-soft px-3 text-xs font-medium text-on-surface-muted hover:text-on-surface"
              >
                {isEn ? 'Hide preview' : '收起预览'}
              </button>
            </div>
          </div>
          <DeliverableViewRouter locale={locale} view={guestPreview} deliverables={[]} />
        </div>
      )}
    </HairlineCard>
  );
}
