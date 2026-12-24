'use client';

import React, { useEffect, useMemo, useRef, useState } from 'react';
import { pickLocale, type Locale } from '@/lib/i18n';
import {
  DEMO_API_KEYS,
  DEMO_KEY_CALL_LOGS,
  DEMO_USAGE_BREAKDOWN,
  type ConsoleApiKeyItemDto,
} from '@/lib/runtime-console-data';
import { resolveConsoleBalanceView } from '@/lib/runtime-console-engine';
import { DEVICE_CONSOLE_MESSAGES } from '@/locales/device-console.messages';
import {
  useRuntimeConsoleStore,
  type UsageGroupTabKey,
} from '@/stores/useRuntimeConsoleStore';
import { useSessionAccountStore } from '@/stores/useSessionAccountStore';
import { ConsoleSharedHeader } from '@/components/console/ConsoleSharedHeader';
import {
  CallLogsDrawer,
  CreateKeyDrawer,
} from '@/components/console/ConsoleKeyDrawers';
import { CreditsAmount, Numeric } from '@/components/ui/Numeric';
import { HairlineCard, StatusBadge } from '@/components/ui/Primitives';

const USAGE_TAB_ORDER: readonly UsageGroupTabKey[] = [
  'source',
  'workflow',
  'key',
];

export function ConsoleUsageAndKeysView({
  locale,
  mode,
}: {
  readonly locale: Locale;
  readonly mode: 'usage' | 'keys';
}): React.JSX.Element {
  const dict = pickLocale(DEVICE_CONSOLE_MESSAGES, locale).console;
  const authenticated = useSessionAccountStore((s) => s.authenticated);

  const usageGroupTab = useRuntimeConsoleStore((s) => s.usageGroupTab);
  const usageRows = useRuntimeConsoleStore((s) => s.usageRows);
  const usageLoading = useRuntimeConsoleStore((s) => s.usageLoading);
  const usageError = useRuntimeConsoleStore((s) => s.usageError);
  const apiKeys = useRuntimeConsoleStore((s) => s.apiKeys);
  const consoleMeta = useRuntimeConsoleStore((s) => s.consoleMeta);
  const keysLoading = useRuntimeConsoleStore((s) => s.keysLoading);
  const keysError = useRuntimeConsoleStore((s) => s.keysError);
  const keyActionError = useRuntimeConsoleStore((s) => s.keyActionError);
  const keyActionPending = useRuntimeConsoleStore((s) => s.keyActionPending);
  const isCreateKeyDrawerOpen = useRuntimeConsoleStore(
    (s) => s.isCreateKeyDrawerOpen,
  );
  const ephemeralPlaintextKey = useRuntimeConsoleStore(
    (s) => s.ephemeralPlaintextKey,
  );
  const createKeyError = useRuntimeConsoleStore((s) => s.createKeyError);
  const budgetSaving = useRuntimeConsoleStore((s) => s.budgetSaving);
  const budgetSavedNotice = useRuntimeConsoleStore(
    (s) => s.budgetSavedNotice,
  );
  const budgetError = useRuntimeConsoleStore((s) => s.budgetError);
  const activeCallLogKeyId = useRuntimeConsoleStore(
    (s) => s.activeCallLogKeyId,
  );
  const callLogs = useRuntimeConsoleStore((s) => s.callLogs);
  const callLogsLoading = useRuntimeConsoleStore((s) => s.callLogsLoading);
  const callLogsError = useRuntimeConsoleStore((s) => s.callLogsError);
  const callLogsNextOffset = useRuntimeConsoleStore(
    (s) => s.callLogsNextOffset,
  );

  const loadUsage = useRuntimeConsoleStore((s) => s.loadUsage);
  const loadKeys = useRuntimeConsoleStore((s) => s.loadKeys);
  const saveMonthlyBudget = useRuntimeConsoleStore((s) => s.saveMonthlyBudget);
  const openCreateKeyDrawer = useRuntimeConsoleStore(
    (s) => s.openCreateKeyDrawer,
  );
  const closeCreateKeyDrawer = useRuntimeConsoleStore(
    (s) => s.closeCreateKeyDrawer,
  );
  const createConsoleApiKey = useRuntimeConsoleStore(
    (s) => s.createConsoleApiKey,
  );
  const rotateConsoleApiKey = useRuntimeConsoleStore(
    (s) => s.rotateConsoleApiKey,
  );
  const revokeConsoleApiKey = useRuntimeConsoleStore(
    (s) => s.revokeConsoleApiKey,
  );
  const setActiveCallLogKeyId = useRuntimeConsoleStore(
    (s) => s.setActiveCallLogKeyId,
  );
  const loadKeyCallLogs = useRuntimeConsoleStore((s) => s.loadKeyCallLogs);

  const [demoPreviewEnabled, setDemoPreviewEnabled] = useState<boolean>(false);
  const [monthlyBudgetInput, setMonthlyBudgetInput] = useState<number>(5000);

  const tabRefs = useRef<Record<UsageGroupTabKey, HTMLButtonElement | null>>({
    source: null,
    workflow: null,
    key: null,
  });

  const balanceView = useMemo(
    () => resolveConsoleBalanceView({ authenticated, liveFunding: null }),
    [authenticated],
  );

  const workflowOptions = useMemo(
    () => consoleMeta?.workflows ?? [],
    [consoleMeta],
  );
  const demoActive = demoPreviewEnabled && !authenticated;

  useEffect(() => {
    if (!authenticated) return;
    if (mode === 'usage') {
      void loadUsage();
    } else {
      void loadKeys();
    }
  }, [mode, authenticated, loadUsage, loadKeys]);

  useEffect(() => {
    const budget = consoleMeta?.budget?.monthlyBudget;
    if (typeof budget === 'number') {
      setMonthlyBudgetInput(budget);
    }
  }, [consoleMeta]);

  // Clean up one-time secret in memory on unmount.
  useEffect(() => {
    return () => {
      closeCreateKeyDrawer();
    };
  }, [closeCreateKeyDrawer]);

  function handleUsageTabKeyDown(
    e: React.KeyboardEvent<HTMLButtonElement>,
    currentTab: UsageGroupTabKey,
  ): void {
    const idx = USAGE_TAB_ORDER.indexOf(currentTab);
    if (idx === -1) return;
    let nextIdx = idx;
    if (e.key === 'ArrowRight') {
      e.preventDefault();
      nextIdx = (idx + 1) % USAGE_TAB_ORDER.length;
    } else if (e.key === 'ArrowLeft') {
      e.preventDefault();
      nextIdx = (idx - 1 + USAGE_TAB_ORDER.length) % USAGE_TAB_ORDER.length;
    } else if (e.key === 'Home') {
      e.preventDefault();
      nextIdx = 0;
    } else if (e.key === 'End') {
      e.preventDefault();
      nextIdx = USAGE_TAB_ORDER.length - 1;
    } else {
      return;
    }
    const nextKey = USAGE_TAB_ORDER[nextIdx]!;
    void loadUsage(nextKey);
    tabRefs.current[nextKey]?.focus();
  }

  const visibleUsageRows = useMemo(() => {
    if (demoActive) {
      return DEMO_USAGE_BREAKDOWN.filter((r) => r.groupKind === usageGroupTab);
    }
    return usageRows;
  }, [demoActive, usageGroupTab, usageRows]);

  const visibleKeys = useMemo(
    () => (demoActive ? DEMO_API_KEYS : apiKeys),
    [apiKeys, demoActive],
  );

  const activeCallLogs = useMemo(() => {
    if (demoActive && activeCallLogKeyId) return DEMO_KEY_CALL_LOGS;
    return callLogs;
  }, [activeCallLogKeyId, callLogs, demoActive]);

  function keyStatusTone(
    status: ConsoleApiKeyItemDto['status'],
  ): 'success' | 'warning' | 'error' {
    if (status === 'active') return 'success';
    if (status === 'revoked') return 'error';
    return 'warning';
  }

  function keyStatusLabel(status: ConsoleApiKeyItemDto['status']): string {
    if (status === 'active') return dict.keys.statusActive;
    if (status === 'rotating') return dict.keys.statusRotating;
    if (status === 'expiring') {
      return locale === 'en' ? 'Expiring soon' : '即将过期';
    }
    return dict.keys.statusRevoked;
  }

  async function handleSaveMonthlyBudget(e: React.FormEvent): Promise<void> {
    e.preventDefault();
    if (!authenticated || demoActive) return;
    await saveMonthlyBudget(monthlyBudgetInput);
  }

  function downloadCsvBlob(filename: string, csvText: string): void {
    if (typeof document === 'undefined') return;
    const blob = new Blob([csvText], { type: 'text/csv;charset=utf-8' });
    const url = URL.createObjectURL(blob);
    const a = document.createElement('a');
    a.href = url;
    a.download = filename;
    a.click();
    window.setTimeout(() => {
      URL.revokeObjectURL(url);
    }, 1_000);
  }

  function handleExportUsageCsv(): void {
    const header =
      'target,runs,units,reserved_credits,month_charged_credits,refunded_credits';
    const lines = visibleUsageRows.map(
      (r) =>
        `"${locale === 'en' ? r.labelEn : r.labelZh}",${r.runsCount},${r.billableUnits},${r.reservedCredits},${r.monthChargedCredits},${r.refundedCredits}`,
    );
    downloadCsvBlob(
      `sage-store-usage-${usageGroupTab}.csv`,
      [header, ...lines].join('\n'),
    );
  }

  function handleExportCallLogs(
    logs: readonly {
      readonly timestamp: string;
      readonly tool: string;
      readonly runId: string;
      readonly ip: string;
      readonly outcome: string;
      readonly credits: number;
    }[],
  ): void {
    downloadCsvBlob(
      `key-calls-${activeCallLogKeyId ?? 'unknown'}.csv`,
      [
        'timestamp,tool,run_id,ip,outcome,credits',
        ...logs.map(
          (c) =>
            `${c.timestamp},${c.tool},${c.runId},${c.ip},${c.outcome},${c.credits}`,
        ),
      ].join('\n'),
    );
  }

  function handleOpenCreateDrawer(): void {
    if (!authenticated || demoActive) return;
    openCreateKeyDrawer();
  }

  async function handleCreateKeySubmit(
    input: Parameters<typeof createConsoleApiKey>[0],
  ): Promise<void> {
    if (!authenticated || demoActive) return;
    await createConsoleApiKey(input);
  }

  function handleOpenCallLogs(keyId: string): void {
    setActiveCallLogKeyId(keyId);
    if (!demoActive) {
      void loadKeyCallLogs(keyId, 0);
    }
  }

  return (
    <div className="space-y-6 pb-12">
      <ConsoleSharedHeader
        locale={locale}
        authenticated={authenticated}
        balanceView={balanceView}
        demoPreviewEnabled={demoPreviewEnabled}
        onToggleDemoPreview={() => setDemoPreviewEnabled((v) => !v)}
      />

      {/* MODE A: Usage Ledger */}
      {mode === 'usage' && (
        <HairlineCard elevated className="space-y-5 p-6">
          <div className="flex flex-col justify-between gap-3 sm:flex-row sm:items-center">
            <div>
              <h1 className="text-xl font-semibold text-on-surface sm:text-2xl">
                {dict.usage.title}
              </h1>
              <p className="mt-1 text-xs text-on-surface-muted sm:text-sm">
                {dict.usage.subtitle}
              </p>
            </div>
            {visibleUsageRows.length > 0 && (
              <button
                type="button"
                onClick={handleExportUsageCsv}
                className="min-h-[40px] shrink-0 rounded-full border border-border bg-surface-soft px-4 text-xs font-medium text-on-surface hover:bg-surface-tint"
              >
                {dict.usage.exportCsvBtn}
              </button>
            )}
          </div>

          <div
            role="tablist"
            aria-label={dict.usage.title}
            className="inline-flex flex-wrap items-center gap-1 rounded-full border border-border bg-surface-soft p-1"
          >
            {(
              [
                { key: 'source', label: dict.usage.tabAllSource },
                { key: 'workflow', label: dict.usage.tabByWorkflow },
                { key: 'key', label: dict.usage.tabByKey },
              ] as const
            ).map((tab) => {
              const isSelected = usageGroupTab === tab.key;
              return (
                <button
                  key={tab.key}
                  ref={(el) => {
                    tabRefs.current[tab.key] = el;
                  }}
                  type="button"
                  role="tab"
                  aria-selected={isSelected}
                  tabIndex={isSelected ? 0 : -1}
                  onClick={() => void loadUsage(tab.key)}
                  onKeyDown={(e) => handleUsageTabKeyDown(e, tab.key)}
                  className={`min-h-[36px] rounded-full px-4 py-1.5 text-xs font-medium spring-transition sm:text-sm ${
                    isSelected
                      ? 'bg-surface text-on-surface shadow-apple-sm'
                      : 'text-on-surface-muted hover:text-on-surface'
                  }`}
                >
                  {tab.label}
                </button>
              );
            })}
          </div>

          {authenticated && (
            <form
              onSubmit={(e) => void handleSaveMonthlyBudget(e)}
              className="flex flex-wrap items-center gap-3 rounded-md border border-border bg-surface-soft p-3.5"
            >
              <label className="text-xs font-medium text-on-surface">
                {dict.usage.budgetSaveLabel}
              </label>
              <input
                type="number"
                min={1}
                value={monthlyBudgetInput}
                onChange={(e) => setMonthlyBudgetInput(Number(e.target.value))}
                className="min-h-[38px] w-36 rounded border border-border bg-surface px-3 font-mono text-xs text-on-surface tabular-nums"
              />
              <button
                type="submit"
                disabled={budgetSaving}
                className="min-h-[38px] rounded-full bg-primary px-4 text-xs font-medium text-on-primary disabled:opacity-50"
              >
                {dict.usage.budgetSaveBtn}
              </button>
              {budgetSavedNotice && (
                <span className="text-xs font-medium text-success">
                  {dict.usage.budgetSavedToast}
                </span>
              )}
              {budgetError && (
                <span role="alert" className="text-xs font-medium text-error">
                  {budgetError}
                </span>
              )}
            </form>
          )}

          {usageError && (
            <p role="alert" className="text-xs font-medium text-error">
              {usageError}
            </p>
          )}
          {usageLoading && visibleUsageRows.length === 0 ? (
            <div className="rounded-md border border-border bg-surface-soft p-6 text-center text-xs text-on-surface-muted sm:text-sm">
              {locale === 'en' ? 'Loading usage ledger…' : '正在加载用量明细…'}
            </div>
          ) : visibleUsageRows.length === 0 ? (
            <div className="rounded-md border border-border bg-surface-soft p-6 text-center text-xs text-on-surface-muted sm:text-sm">
              {dict.usage.emptyState}
            </div>
          ) : (
            <>
              <div className="hidden overflow-x-auto md:block">
                <table className="w-full border-collapse text-left text-xs sm:text-sm">
                  <thead>
                    <tr className="border-b border-border text-on-surface-muted">
                      <th className="py-2.5 pr-4 font-medium">{dict.usage.colTarget}</th>
                      <th className="py-2.5 pr-4 font-medium">{dict.usage.colRunsUnits}</th>
                      <th className="py-2.5 pr-4 font-medium">{dict.usage.colReserved}</th>
                      <th className="py-2.5 pr-4 font-medium">{dict.usage.colCharged}</th>
                      <th className="py-2.5 text-right font-medium">{dict.usage.colRefunded}</th>
                    </tr>
                  </thead>
                  <tbody className="divide-y divide-border">
                    {visibleUsageRows.map((row) => (
                      <tr key={row.id}>
                        <td className="py-3 pr-4 font-medium text-on-surface">
                          {locale === 'en' ? row.labelEn : row.labelZh}
                        </td>
                        <td className="py-3 pr-4 tabular-nums">
                          <Numeric value={row.runsCount} /> /{' '}
                          <Numeric value={row.billableUnits} />
                        </td>
                        <td className="py-3 pr-4">
                          <CreditsAmount amount={row.reservedCredits} />
                        </td>
                        <td className="py-3 pr-4">
                          <CreditsAmount amount={row.monthChargedCredits} />
                        </td>
                        <td className="py-3 text-right">
                          <CreditsAmount amount={row.refundedCredits} />
                        </td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
              <div className="space-y-3 md:hidden">
                {visibleUsageRows.map((row) => (
                  <div key={row.id} className="rounded-md border border-border bg-surface-soft p-4">
                    <div className="text-sm font-semibold text-on-surface">
                      {locale === 'en' ? row.labelEn : row.labelZh}
                    </div>
                    <div className="mt-2 grid grid-cols-2 gap-2 text-xs text-on-surface-muted">
                      <div>
                        {dict.usage.colCharged}: <CreditsAmount amount={row.monthChargedCredits} />
                      </div>
                      <div>
                        {dict.usage.colReserved}: <CreditsAmount amount={row.reservedCredits} />
                      </div>
                    </div>
                  </div>
                ))}
              </div>
            </>
          )}
        </HairlineCard>
      )}

      {/* MODE B: API Keys Manager */}
      {mode === 'keys' && (
        <HairlineCard elevated className="space-y-5 p-6">
          <div className="flex flex-col justify-between gap-3 sm:flex-row sm:items-center">
            <div>
              <h1 className="text-xl font-semibold text-on-surface sm:text-2xl">
                {dict.keys.title}
              </h1>
              <p className="mt-1 text-xs text-on-surface-muted sm:text-sm">
                {dict.keys.subtitle}
              </p>
            </div>
            <button
              type="button"
              onClick={handleOpenCreateDrawer}
              disabled={!authenticated}
              className="min-h-[44px] shrink-0 rounded-full bg-primary px-5 text-xs font-medium text-on-primary hover:bg-primary-hover disabled:opacity-50 sm:text-sm"
            >
              {dict.keys.newKeyBtn}
            </button>
          </div>

          {(keysError || keyActionError) && (
            <p role="alert" className="text-xs font-medium text-error">
              {keysError || keyActionError}
            </p>
          )}
          {keysLoading && visibleKeys.length === 0 ? (
            <div className="rounded-md border border-border bg-surface-soft p-6 text-center text-xs text-on-surface-muted sm:text-sm">
              {locale === 'en' ? 'Loading API keys…' : '正在加载 API Key…'}
            </div>
          ) : visibleKeys.length === 0 ? (
            <div className="rounded-md border border-border bg-surface-soft p-6 text-center text-xs text-on-surface-muted sm:text-sm">
              {dict.keys.emptyState}
            </div>
          ) : (
            <>
              <div className="hidden overflow-x-auto md:block">
                <table className="w-full border-collapse text-left text-xs sm:text-sm">
                  <thead>
                    <tr className="border-b border-border text-on-surface-muted">
                      <th className="py-2.5 pr-4 font-medium">{dict.keys.colNamePrefix}</th>
                      <th className="py-2.5 pr-4 font-medium">{dict.keys.colStatusTtl}</th>
                      <th className="py-2.5 pr-4 font-medium">{dict.keys.colQuota}</th>
                      <th className="py-2.5 text-right font-medium">{dict.keys.colActions}</th>
                    </tr>
                  </thead>
                  <tbody className="divide-y divide-border">
                    {visibleKeys.map((k) => (
                      <tr key={k.id}>
                        <td className="py-3.5 pr-4">
                          <div className="font-semibold text-on-surface">{k.name}</div>
                          <code className="font-mono text-xs text-on-surface-muted">
                            {k.display}
                          </code>
                        </td>
                        <td className="py-3.5 pr-4">
                          <StatusBadge tone={keyStatusTone(k.status)}>
                            {keyStatusLabel(k.status)}
                          </StatusBadge>
                          <span className="ml-2 text-xs text-on-surface-muted tabular-nums">
                            <Numeric value={locale === 'en' ? `${k.validityDays}d` : `${k.validityDays} 天`} />
                          </span>
                        </td>
                        <td className="py-3.5 pr-4 tabular-nums">
                          <CreditsAmount amount={k.perRunCap} /> /{' '}
                          <CreditsAmount amount={k.monthUsed} /> /{' '}
                          <CreditsAmount amount={k.monthlyBudget} />
                          <div className="mt-0.5 text-[11px] text-on-surface-muted">
                            {locale === 'en' ? 'Reserved' : '在途预留'}: <CreditsAmount amount={k.reserved} />
                            {k.expiresAt ? ` · ${k.expiresAt}` : ''}
                          </div>
                        </td>
                        <td className="py-3.5 text-right">
                          <div className="inline-flex flex-wrap justify-end gap-2">
                            <button
                              type="button"
                              onClick={() => handleOpenCallLogs(k.id)}
                              className="min-h-[34px] rounded-full border border-border bg-surface px-3 text-xs font-medium text-on-surface"
                            >
                              {dict.keys.logsBtn}
                            </button>
                            {k.status !== 'revoked' && (
                              <>
                                <button
                                  type="button"
                                  disabled={keyActionPending || demoActive || !authenticated}
                                  onClick={() => void rotateConsoleApiKey(k.id)}
                                  className="min-h-[34px] rounded-full border border-border bg-surface-soft px-3 text-xs font-medium text-primary-text disabled:opacity-50"
                                >
                                  {dict.keys.rotateBtn}
                                </button>
                                <button
                                  type="button"
                                  disabled={keyActionPending || demoActive || !authenticated}
                                  onClick={() => void revokeConsoleApiKey(k.id)}
                                  className="min-h-[34px] rounded-full border border-border bg-error-soft px-3 text-xs font-medium text-error disabled:opacity-50"
                                >
                                  {dict.keys.revokeBtn}
                                </button>
                              </>
                            )}
                          </div>
                        </td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>

              <div className="space-y-3 md:hidden">
                {visibleKeys.map((k) => (
                  <div key={k.id} className="rounded-md border border-border bg-surface-soft p-4">
                    <div className="flex items-center justify-between gap-2">
                      <span className="text-sm font-semibold text-on-surface">{k.name}</span>
                      <StatusBadge tone={keyStatusTone(k.status)}>
                        {keyStatusLabel(k.status)}
                      </StatusBadge>
                    </div>
                    <code className="mt-1 block font-mono text-xs text-on-surface-muted">
                      {k.display}
                    </code>
                    <div className="mt-1 text-[11px] text-on-surface-muted">
                      {locale === 'en' ? `${k.validityDays}d` : `${k.validityDays} 天`} ·{' '}
                      <CreditsAmount amount={k.monthUsed} /> / <CreditsAmount amount={k.monthlyBudget} />
                    </div>
                    <div className="mt-3 flex flex-wrap gap-2">
                      <button
                        type="button"
                        onClick={() => handleOpenCallLogs(k.id)}
                        className="min-h-[38px] rounded-full border border-border bg-surface px-3 text-xs font-medium text-on-surface"
                      >
                        {dict.keys.logsBtn}
                      </button>
                      {k.status !== 'revoked' && (
                        <>
                          <button
                            type="button"
                            disabled={keyActionPending || demoActive || !authenticated}
                            onClick={() => void rotateConsoleApiKey(k.id)}
                            className="min-h-[38px] rounded-full border border-border bg-surface px-3 text-xs font-medium text-primary-text disabled:opacity-50"
                          >
                            {dict.keys.rotateBtn}
                          </button>
                          <button
                            type="button"
                            disabled={keyActionPending || demoActive || !authenticated}
                            onClick={() => void revokeConsoleApiKey(k.id)}
                            className="min-h-[38px] rounded-full border border-border bg-error-soft px-3 text-xs font-medium text-error disabled:opacity-50"
                          >
                            {dict.keys.revokeBtn}
                          </button>
                        </>
                      )}
                    </div>
                  </div>
                ))}
              </div>
            </>
          )}
        </HairlineCard>
      )}

      {isCreateKeyDrawerOpen && (
        <CreateKeyDrawer
          locale={locale}
          ephemeralPlaintextKey={ephemeralPlaintextKey}
          createKeyError={createKeyError}
          workflowOptions={workflowOptions}
          existingActiveKeyCount={
            apiKeys.filter((k) => k.status !== 'revoked').length
          }
          onClose={closeCreateKeyDrawer}
          onCreate={(input) => handleCreateKeySubmit(input)}
        />
      )}

      {activeCallLogKeyId && (
        <CallLogsDrawer
          locale={locale}
          keyId={activeCallLogKeyId}
          logs={activeCallLogs}
          loading={callLogsLoading}
          error={callLogsError}
          nextOffset={callLogsNextOffset}
          demoActive={demoActive}
          onClose={() => setActiveCallLogKeyId(null)}
          onLoadMore={(offset) =>
            void loadKeyCallLogs(activeCallLogKeyId, offset)
          }
          onExportLogs={handleExportCallLogs}
        />
      )}
    </div>
  );
}
