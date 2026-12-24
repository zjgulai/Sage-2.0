'use client';

import React, { useEffect, useRef, useState } from 'react';
import { pickLocale, type Locale } from '@/lib/i18n';
import type { DeviceKeyConfigInput } from '@/lib/runtime-console-engine';
import { MANDATORY_DEVICE_SECURITY_GUARDRAIL } from '@/lib/runtime-console-engine';
import type {
  ConsoleKeyCallLogDto,
  StoreWorkflowOptionDto,
} from '@/lib/store-api-mappers';
import { DEVICE_CONSOLE_MESSAGES } from '@/locales/device-console.messages';
import { Numeric } from '@/components/ui/Numeric';
import { StatusBadge } from '@/components/ui/Primitives';

export function CreateKeyDrawer({
  locale,
  ephemeralPlaintextKey,
  createKeyError,
  workflowOptions,
  existingActiveKeyCount,
  onClose,
  onCreate,
}: {
  readonly locale: Locale;
  readonly ephemeralPlaintextKey: string | null;
  readonly createKeyError: string | null;
  readonly workflowOptions: readonly StoreWorkflowOptionDto[];
  readonly existingActiveKeyCount: number;
  readonly onClose: () => void;
  readonly onCreate: (input: DeviceKeyConfigInput) => Promise<void> | void;
}): React.JSX.Element {
  const dict = pickLocale(DEVICE_CONSOLE_MESSAGES, locale).console;
  const [keyName, setKeyName] = useState<string>(
    locale === 'en' ? 'Read-Only Inspection Key' : '只读能力巡检密钥',
  );
  const [perRunCap, setPerRunCap] = useState<number>(150);
  const [monthlyBudget, setMonthlyBudget] = useState<number>(2000);
  const [ttlDays, setTtlDays] = useState<90 | 180 | 365>(180);
  const selectableWorkflows = workflowOptions.filter(
    (w) => w.status === 'listed',
  );
  const [selectedWorkflows, setSelectedWorkflows] = useState<string[]>(() =>
    selectableWorkflows.slice(0, 3).map((w) => w.slug),
  );
  const initializedSelectionRef = useRef<boolean>(selectedWorkflows.length > 0);
  const [copyError, setCopyError] = useState<string | null>(null);

  useEffect(() => {
    if (initializedSelectionRef.current || selectableWorkflows.length === 0) {
      return;
    }
    initializedSelectionRef.current = true;
    setSelectedWorkflows(selectableWorkflows.slice(0, 3).map((w) => w.slug));
  }, [selectableWorkflows]);

  function toggleWorkflow(slug: string): void {
    initializedSelectionRef.current = true;
    setSelectedWorkflows((prev) =>
      prev.includes(slug) ? prev.filter((s) => s !== slug) : [...prev, slug],
    );
  }

  async function handleCopySecret(): Promise<void> {
    if (!ephemeralPlaintextKey) return;
    setCopyError(null);
    if (typeof navigator === 'undefined' || !navigator.clipboard?.writeText) {
      setCopyError(
        locale === 'en'
          ? 'Clipboard API is unavailable. Select and copy the key manually.'
          : '当前浏览器不支持剪贴板复制，请手动选中密钥复制。',
      );
      return;
    }
    try {
      await navigator.clipboard.writeText(ephemeralPlaintextKey);
    } catch {
      setCopyError(
        locale === 'en'
          ? 'Copy failed. Select the key and copy it manually.'
          : '复制失败，请手动选中密钥复制。',
      );
    }
  }

  return (
    <div
      role="dialog"
      aria-modal="true"
      aria-label={dict.keys.drawerTitle}
      className="fixed inset-0 z-50 flex items-end justify-center bg-black/40 p-0 sm:items-center sm:p-4"
    >
      <div className="w-full max-w-lg rounded-t-xl border border-border bg-surface p-6 shadow-apple-sheet sm:rounded-lg">
        <h2 className="text-base font-semibold text-on-surface sm:text-lg">
          {dict.keys.drawerTitle}
        </h2>
        <p className="mt-1.5 rounded bg-surface-tint px-3 py-2 text-xs font-medium text-primary-text">
          {locale === 'en'
            ? MANDATORY_DEVICE_SECURITY_GUARDRAIL.badgeEn
            : MANDATORY_DEVICE_SECURITY_GUARDRAIL.badgeZh}
        </p>

        {ephemeralPlaintextKey ? (
          <div className="mt-4 space-y-4">
            <p className="text-xs font-semibold text-warning">
              {dict.keys.oneTimeTitle}
            </p>
            <div className="rounded border border-border bg-surface-soft p-3 font-mono text-xs font-semibold text-on-surface break-all">
              {ephemeralPlaintextKey}
            </div>
            {copyError && (
              <p role="alert" className="text-xs font-medium text-error">
                {copyError}
              </p>
            )}
            <div className="flex flex-wrap justify-end gap-2">
              <button
                type="button"
                onClick={() => void handleCopySecret()}
                className="min-h-[44px] rounded-full border border-border bg-surface px-4 text-xs font-medium text-on-surface"
              >
                {dict.keys.copyKeyBtn}
              </button>
              <button
                type="button"
                onClick={onClose}
                className="min-h-[44px] rounded-full bg-primary px-5 text-xs font-medium text-on-primary"
              >
                {dict.keys.closeDrawerBtn}
              </button>
            </div>
          </div>
        ) : (
          <form
            onSubmit={(e) => {
              e.preventDefault();
              void onCreate({
                keyName,
                perRunCap,
                monthlyBudget,
                ttlDays: ttlDays,
                selectedWorkflows,
                existingActiveKeyCount,
                replaceKeyId: null,
              });
            }}
            className="mt-4 space-y-3.5"
          >
            <input
              type="text"
              value={keyName}
              aria-label={locale === 'en' ? 'Key name' : 'Key 名称'}
              onChange={(e) => setKeyName(e.target.value)}
              className="min-h-[42px] w-full rounded border border-border bg-surface-soft px-3 text-xs text-on-surface sm:text-sm"
            />
            <div className="grid grid-cols-3 gap-2">
              <input
                type="number"
                min={1}
                value={perRunCap}
                onChange={(e) => setPerRunCap(Number(e.target.value))}
                aria-label={locale === 'en' ? 'Per-run cap' : '单次运行上限'}
                className="min-h-[42px] rounded border border-border bg-surface-soft px-3 font-mono text-xs text-on-surface tabular-nums"
              />
              <input
                type="number"
                min={1}
                value={monthlyBudget}
                onChange={(e) => setMonthlyBudget(Number(e.target.value))}
                aria-label={locale === 'en' ? 'Monthly budget' : '月度预算'}
                className="min-h-[42px] rounded border border-border bg-surface-soft px-3 font-mono text-xs text-on-surface tabular-nums"
              />
              <select
                value={ttlDays}
                aria-label={locale === 'en' ? 'Validity period' : '有效期'}
                onChange={(e) =>
                  setTtlDays(Number(e.target.value) as 90 | 180 | 365)
                }
                className="min-h-[42px] rounded border border-border bg-surface-soft px-3 text-xs text-on-surface tabular-nums"
              >
                <option value={90}>{locale === 'en' ? '90 days' : '90 天'}</option>
                <option value={180}>{locale === 'en' ? '180 days' : '180 天'}</option>
                <option value={365}>{locale === 'en' ? '365 days' : '365 天'}</option>
              </select>
            </div>

            <fieldset className="rounded border border-border bg-surface-soft p-3">
              <legend className="px-1 text-[11px] font-medium text-on-surface-muted">
                {locale === 'en' ? 'Allowed workflows' : '允许调用的工作流'}
              </legend>
              {selectableWorkflows.length === 0 ? (
                <p className="text-xs text-on-surface-muted">
                  {locale === 'en'
                    ? 'No listed workflows available for this account.'
                    : '当前账户暂无可用工作流。'}
                </p>
              ) : (
                <div className="flex max-h-28 flex-col gap-1 overflow-y-auto">
                  {selectableWorkflows.map((w) => (
                    <label
                      key={w.slug}
                      className="flex items-center gap-2 text-xs text-on-surface"
                    >
                      <input
                        type="checkbox"
                        checked={selectedWorkflows.includes(w.slug)}
                        onChange={() => toggleWorkflow(w.slug)}
                      />
                      <span>{locale === 'en' ? w.nameEn : w.nameZh}</span>
                    </label>
                  ))}
                </div>
              )}
            </fieldset>

            {createKeyError && (
              <p role="alert" className="text-xs font-medium text-error">
                {createKeyError}
              </p>
            )}

            <div className="flex justify-end gap-2 pt-2">
              <button
                type="button"
                onClick={onClose}
                className="min-h-[44px] rounded-full border border-border bg-surface px-4 text-xs font-medium text-on-surface"
              >
                {locale === 'en' ? 'Cancel' : '取消'}
              </button>
              <button
                type="submit"
                className="min-h-[44px] rounded-full bg-primary px-5 text-xs font-medium text-on-primary"
              >
                {dict.keys.submitCreateBtn}
              </button>
            </div>
          </form>
        )}
      </div>
    </div>
  );
}

export function CallLogsDrawer({
  locale,
  keyId,
  logs,
  loading,
  error,
  nextOffset,
  demoActive,
  onClose,
  onLoadMore,
  onExportLogs,
}: {
  readonly locale: Locale;
  readonly keyId: string;
  readonly logs: readonly ConsoleKeyCallLogDto[];
  readonly loading: boolean;
  readonly error: string | null;
  readonly nextOffset: number | null;
  readonly demoActive: boolean;
  readonly onClose: () => void;
  readonly onLoadMore: (offset: number) => void;
  readonly onExportLogs: (logs: readonly ConsoleKeyCallLogDto[]) => void;
}): React.JSX.Element {
  const dict = pickLocale(DEVICE_CONSOLE_MESSAGES, locale).console;

  return (
    <div
      role="dialog"
      aria-modal="true"
      aria-label={dict.keys.logsDrawerTitle}
      className="fixed inset-0 z-50 flex items-end justify-center bg-black/40 p-0 sm:items-center sm:p-4"
    >
      <div className="w-full max-w-2xl rounded-t-xl border border-border bg-surface p-6 shadow-apple-sheet sm:rounded-lg">
        <div className="flex flex-wrap items-center justify-between gap-2">
          <h2 className="text-base font-semibold text-on-surface">
            {dict.keys.logsDrawerTitle}
          </h2>
          <div className="flex items-center gap-2">
            <button
              type="button"
              onClick={() => onExportLogs(logs)}
              className="min-h-[36px] rounded-full border border-border bg-surface-soft px-3.5 text-xs font-medium text-on-surface"
            >
              {dict.keys.exportLogsCsvBtn}
            </button>
            <button
              type="button"
              onClick={onClose}
              className="min-h-[36px] rounded-full bg-primary px-4 text-xs font-medium text-on-primary"
            >
              {dict.keys.closeLogsBtn}
            </button>
          </div>
        </div>

        <div className="mt-4 space-y-2">
          {error && (
            <p role="alert" className="text-xs font-medium text-error">
              {error}
            </p>
          )}
          {loading && logs.length === 0 && (
            <p className="text-center text-xs text-on-surface-muted">
              {locale === 'en' ? 'Loading call logs…' : '正在加载调用日志…'}
            </p>
          )}
          {!loading && logs.length === 0 && !error && (
            <p className="text-center text-xs text-on-surface-muted">
              {locale === 'en'
                ? 'No call logs for this key yet.'
                : '该 Key 暂无调用日志。'}
            </p>
          )}
          {logs.map((log) => (
            <div
              key={log.callId}
              className="flex flex-wrap items-center justify-between gap-2 rounded border border-border bg-surface-soft p-3 text-xs tabular-nums"
            >
              <div>
                <code className="font-mono font-semibold text-on-surface">
                  {log.tool}
                </code>
                <span className="ml-2 text-on-surface-muted">{log.timestamp}</span>
                {log.runId && (
                  <span className="ml-2 text-on-surface-muted">{log.runId}</span>
                )}
                {log.ip && (
                  <span className="ml-2 text-on-surface-muted">{log.ip}</span>
                )}
              </div>
              <div className="flex items-center gap-3">
                <StatusBadge tone={log.outcome === 'ok' ? 'success' : 'error'}>
                  {log.outcome
                    ? locale === 'en'
                      ? log.outcome
                      : log.outcome === 'ok'
                        ? '成功'
                        : '异常'
                    : '—'}
                </StatusBadge>
                <Numeric value={log.credits} />
              </div>
            </div>
          ))}
          {!demoActive && nextOffset !== null && (
            <button
              type="button"
              disabled={loading}
              onClick={() => onLoadMore(nextOffset)}
              className="min-h-[36px] w-full rounded-full border border-border bg-surface-soft px-3.5 text-xs font-medium text-on-surface disabled:opacity-50"
            >
              {locale === 'en' ? 'Load more' : '加载更多'}
            </button>
          )}
        </div>
        <Numeric value={keyId} className="mt-3 block text-[11px] text-on-surface-muted" />
      </div>
    </div>
  );
}
