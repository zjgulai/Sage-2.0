'use client';

import React, { useEffect, useMemo, useRef, useState } from 'react';
import { storeFetchJson } from '@/lib/api-client';
import { WAVE1_CATALOG_ITEMS } from '@/lib/catalog-data';
import { pickLocale, type Locale } from '@/lib/i18n';
import {
  DEMO_KEY_CALL_LOGS,
  DEMO_USAGE_BREAKDOWN,
} from '@/lib/runtime-console-data';
import {
  MANDATORY_DEVICE_SECURITY_GUARDRAIL,
  resolveConsoleBalanceView,
} from '@/lib/runtime-console-engine';
import { DEVICE_CONSOLE_MESSAGES } from '@/locales/device-console.messages';
import {
  useRuntimeConsoleStore,
  type UsageGroupTabKey,
} from '@/stores/useRuntimeConsoleStore';
import { useSessionAccountStore } from '@/stores/useSessionAccountStore';
import { ConsoleSharedHeader } from '@/components/console/ConsoleSharedHeader';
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
  const apiKeys = useRuntimeConsoleStore((s) => s.apiKeys);
  const isCreateKeyDrawerOpen = useRuntimeConsoleStore(
    (s) => s.isCreateKeyDrawerOpen,
  );
  const ephemeralPlaintextKey = useRuntimeConsoleStore(
    (s) => s.ephemeralPlaintextKey,
  );
  const createKeyError = useRuntimeConsoleStore((s) => s.createKeyError);
  const activeCallLogKeyId = useRuntimeConsoleStore(
    (s) => s.activeCallLogKeyId,
  );

  const setUsageGroupTab = useRuntimeConsoleStore((s) => s.setUsageGroupTab);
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

  const [demoPreviewEnabled, setDemoPreviewEnabled] = useState<boolean>(false);
  const [monthlyBudgetInput, setMonthlyBudgetInput] = useState<number>(5000);
  const [budgetSavedNotice, setBudgetSavedNotice] = useState<boolean>(false);

  // Create Key Drawer local draft
  const [newKeyName, setNewKeyName] = useState<string>('MCP 只读能力巡检密钥');
  const [newPerRunCap, setNewPerRunCap] = useState<number>(150);
  const [newMonthlyBudget, setNewMonthlyBudget] = useState<number>(2000);
  const [newTtlDays, setNewTtlDays] = useState<90 | 180 | 365>(180);

  const tabRefs = useRef<Record<UsageGroupTabKey, HTMLButtonElement | null>>({
    source: null,
    workflow: null,
    key: null,
  });

  const balanceView = useMemo(
    () => resolveConsoleBalanceView({ authenticated, liveFunding: null }),
    [authenticated],
  );

  useEffect(() => {
    if (mode === 'usage') {
      void storeFetchJson(`/api/store/usage?group=${usageGroupTab}`, {
        method: 'GET',
        timeoutMs: 3_500,
      }).catch(() => undefined);
    } else {
      void storeFetchJson('/api/store/keys', {
        method: 'GET',
        timeoutMs: 3_500,
      }).catch(() => undefined);
    }
  }, [mode, usageGroupTab]);

  // Clean up one-time secret in memory on unmount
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
    setUsageGroupTab(nextKey);
    tabRefs.current[nextKey]?.focus();
  }

  const visibleUsageRows = useMemo(() => {
    if (!authenticated && !demoPreviewEnabled) {
      return [];
    }
    return DEMO_USAGE_BREAKDOWN.filter((r) => r.groupKind === usageGroupTab);
  }, [authenticated, demoPreviewEnabled, usageGroupTab]);

  const visibleKeys = useMemo(() => {
    if (!authenticated && !demoPreviewEnabled) {
      return [];
    }
    return apiKeys;
  }, [apiKeys, authenticated, demoPreviewEnabled]);

  const activeCallLogs = useMemo(
    () =>
      activeCallLogKeyId
        ? DEMO_KEY_CALL_LOGS.filter((c) => c.keyId === activeCallLogKeyId)
        : [],
    [activeCallLogKeyId],
  );

  async function handleSaveMonthlyBudget(e: React.FormEvent): Promise<void> {
    e.preventDefault();
    setBudgetSavedNotice(true);
    try {
      await storeFetchJson('/api/store/budget', {
        method: 'POST',
        body: { monthly_budget: monthlyBudgetInput },
        timeoutMs: 3_500,
      });
    } catch {
      // Local feedback shown in preview mode.
    }
  }

  function downloadCsvBlob(filename: string, csvText: string): void {
    if (typeof document === 'undefined') return;
    const blob = new Blob([csvText], { type: 'text/csv;charset=utf-8' });
    const url = URL.createObjectURL(blob);
    const a = document.createElement('a');
    a.href = url;
    a.download = filename;
    a.click();
    URL.revokeObjectURL(url);
  }

  function handleExportUsageCsv(): void {
    const header = 'target,runs,units,reserved_credits,month_charged_credits,refunded_credits';
    const lines = visibleUsageRows.map(
      (r) =>
        `"${locale === 'en' ? r.labelEn : r.labelZh}",${r.runsCount},${r.billableUnits},${r.reservedCredits},${r.monthChargedCredits},${r.refundedCredits}`,
    );
    downloadCsvBlob(
      `sage-store-usage-${usageGroupTab}.csv`,
      [header, ...lines].join('\n'),
    );
  }

  async function handleCreateKeySubmit(e: React.FormEvent): Promise<void> {
    e.preventDefault();
    const runnableSlugs = WAVE1_CATALOG_ITEMS.filter(
      (w) => w.runtime_gate_state === 'runnable',
    ).map((w) => w.slug);
    const activeCount = apiKeys.filter((k) => k.status !== 'revoked').length;

    const created = createConsoleApiKey({
      keyName: newKeyName,
      perRunCap: newPerRunCap,
      monthlyBudget: newMonthlyBudget,
      ttlDays: newTtlDays,
      selectedWorkflows: runnableSlugs.slice(0, 3),
      existingActiveKeyCount: activeCount,
      replaceKeyId: null,
    });
    if (!created.ok) return;

    try {
      await storeFetchJson('/api/store/keys', {
        method: 'POST',
        body: {
          name: newKeyName,
          per_run_cap: newPerRunCap,
          monthly_budget: newMonthlyBudget,
          ttl_days: newTtlDays,
          workflows: runnableSlugs.slice(0, 3),
        },
        timeoutMs: 4_000,
      });
    } catch {
      // Ephemeral in-memory preview key already issued.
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

      {/* MODE A: Usage Ledger with Left/Right Arrow Key Accessible Tabs */}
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

          {/* Arrow-Key Switchable Usage Tabs: 全部明细 | 按工作流 | 按 Key */}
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
                  onClick={() => setUsageGroupTab(tab.key)}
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

          {/* Monthly Controlled Budget Setting */}
          {(authenticated || demoPreviewEnabled) && (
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
                className="min-h-[38px] rounded-full bg-primary px-4 text-xs font-medium text-on-primary"
              >
                {dict.usage.budgetSaveBtn}
              </button>
              {budgetSavedNotice && (
                <span className="text-xs font-medium text-success">
                  {dict.usage.budgetSavedToast}
                </span>
              )}
            </form>
          )}

          {visibleUsageRows.length === 0 ? (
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

              {/* 390px Mobile Stacked Cards */}
              <div className="space-y-3 md:hidden">
                {visibleUsageRows.map((row) => (
                  <div
                    key={row.id}
                    className="rounded-md border border-border bg-surface-soft p-4"
                  >
                    <div className="text-sm font-semibold text-on-surface">
                      {locale === 'en' ? row.labelEn : row.labelZh}
                    </div>
                    <div className="mt-2 grid grid-cols-2 gap-2 text-xs text-on-surface-muted">
                      <div>
                        {dict.usage.colCharged}:{' '}
                        <CreditsAmount amount={row.monthChargedCredits} />
                      </div>
                      <div>
                        {dict.usage.colReserved}:{' '}
                        <CreditsAmount amount={row.reservedCredits} />
                      </div>
                    </div>
                  </div>
                ))}
              </div>
            </>
          )}
        </HairlineCard>
      )}

      {/* MODE B: API Keys Manager + Bottom Create-Key Drawer + Call Logs Drawer */}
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
              onClick={openCreateKeyDrawer}
              className="min-h-[44px] shrink-0 rounded-full bg-primary px-5 text-xs font-medium text-on-primary hover:bg-primary-hover sm:text-sm"
            >
              {dict.keys.newKeyBtn}
            </button>
          </div>

          {visibleKeys.length === 0 ? (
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
                          <div className="font-semibold text-on-surface">
                            {k.name}
                          </div>
                          <code className="font-mono text-xs text-on-surface-muted">
                            {k.maskedPrefix}
                          </code>
                        </td>
                        <td className="py-3.5 pr-4">
                          <StatusBadge
                            tone={
                              k.status === 'active'
                                ? 'success'
                                : k.status === 'rotating_24h_grace'
                                  ? 'warning'
                                  : 'error'
                            }
                          >
                            {k.status === 'active'
                              ? dict.keys.statusActive
                              : k.status === 'rotating_24h_grace'
                                ? dict.keys.statusRotating
                                : dict.keys.statusRevoked}
                          </StatusBadge>
                          <span className="ml-2 text-xs text-on-surface-muted tabular-nums">
                            <Numeric value={`${k.ttlDays}d`} />
                          </span>
                        </td>
                        <td className="py-3.5 pr-4 tabular-nums">
                          <CreditsAmount amount={k.perRunCap} /> /{' '}
                          <CreditsAmount amount={k.monthUsed} /> of{' '}
                          <CreditsAmount amount={k.monthlyBudget} />
                        </td>
                        <td className="py-3.5 text-right">
                          <div className="inline-flex flex-wrap justify-end gap-2">
                            <button
                              type="button"
                              onClick={() => setActiveCallLogKeyId(k.id)}
                              className="min-h-[34px] rounded-full border border-border bg-surface px-3 text-xs font-medium text-on-surface"
                            >
                              {dict.keys.logsBtn}
                            </button>
                            {k.status !== 'revoked' && (
                              <>
                                <button
                                  type="button"
                                  onClick={() => rotateConsoleApiKey(k.id)}
                                  className="min-h-[34px] rounded-full border border-border bg-surface-soft px-3 text-xs font-medium text-primary-text"
                                >
                                  {dict.keys.rotateBtn}
                                </button>
                                <button
                                  type="button"
                                  onClick={() => revokeConsoleApiKey(k.id)}
                                  className="min-h-[34px] rounded-full border border-border bg-error-soft px-3 text-xs font-medium text-error"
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

              {/* 390px Mobile Overflow-Free Card Stream */}
              <div className="space-y-3 md:hidden">
                {visibleKeys.map((k) => (
                  <div
                    key={k.id}
                    className="rounded-md border border-border bg-surface-soft p-4"
                  >
                    <div className="flex items-center justify-between gap-2">
                      <span className="text-sm font-semibold text-on-surface">
                        {k.name}
                      </span>
                      <StatusBadge
                        tone={k.status === 'active' ? 'success' : 'warning'}
                      >
                        {k.status === 'active'
                          ? dict.keys.statusActive
                          : k.status === 'rotating_24h_grace'
                            ? dict.keys.statusRotating
                            : dict.keys.statusRevoked}
                      </StatusBadge>
                    </div>
                    <code className="mt-1 block font-mono text-xs text-on-surface-muted">
                      {k.maskedPrefix}
                    </code>
                    <div className="mt-3 flex flex-wrap gap-2">
                      <button
                        type="button"
                        onClick={() => setActiveCallLogKeyId(k.id)}
                        className="min-h-[38px] rounded-full border border-border bg-surface px-3 text-xs font-medium text-on-surface"
                      >
                        {dict.keys.logsBtn}
                      </button>
                      {k.status !== 'revoked' && (
                        <>
                          <button
                            type="button"
                            onClick={() => rotateConsoleApiKey(k.id)}
                            className="min-h-[38px] rounded-full border border-border bg-surface px-3 text-xs font-medium text-primary-text"
                          >
                            {dict.keys.rotateBtn}
                          </button>
                          <button
                            type="button"
                            onClick={() => revokeConsoleApiKey(k.id)}
                            className="min-h-[38px] rounded-full border border-border bg-error-soft px-3 text-xs font-medium text-error"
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

      {/* Bottom / Centered Create Key Drawer (Ephemeral Memory-Only Secret) */}
      {isCreateKeyDrawerOpen && (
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
                <div className="flex flex-wrap justify-end gap-2">
                  <button
                    type="button"
                    onClick={() => {
                      if (
                        typeof navigator !== 'undefined' &&
                        navigator.clipboard?.writeText
                      ) {
                        void navigator.clipboard.writeText(
                          ephemeralPlaintextKey,
                        );
                      }
                    }}
                    className="min-h-[44px] rounded-full border border-border bg-surface px-4 text-xs font-medium text-on-surface"
                  >
                    {dict.keys.copyKeyBtn}
                  </button>
                  <button
                    type="button"
                    onClick={closeCreateKeyDrawer}
                    className="min-h-[44px] rounded-full bg-primary px-5 text-xs font-medium text-on-primary"
                  >
                    {dict.keys.closeDrawerBtn}
                  </button>
                </div>
              </div>
            ) : (
              <form
                onSubmit={(e) => void handleCreateKeySubmit(e)}
                className="mt-4 space-y-3.5"
              >
                <input
                  type="text"
                  value={newKeyName}
                  onChange={(e) => setNewKeyName(e.target.value)}
                  className="min-h-[42px] w-full rounded border border-border bg-surface-soft px-3 text-xs text-on-surface sm:text-sm"
                />
                <div className="grid grid-cols-3 gap-2">
                  <input
                    type="number"
                    min={1}
                    value={newPerRunCap}
                    onChange={(e) => setNewPerRunCap(Number(e.target.value))}
                    aria-label="Per-run cap"
                    className="min-h-[42px] rounded border border-border bg-surface-soft px-3 font-mono text-xs text-on-surface tabular-nums"
                  />
                  <input
                    type="number"
                    min={1}
                    value={newMonthlyBudget}
                    onChange={(e) => setNewMonthlyBudget(Number(e.target.value))}
                    aria-label="Monthly budget"
                    className="min-h-[42px] rounded border border-border bg-surface-soft px-3 font-mono text-xs text-on-surface tabular-nums"
                  />
                  <select
                    value={newTtlDays}
                    onChange={(e) =>
                      setNewTtlDays(Number(e.target.value) as 90 | 180 | 365)
                    }
                    className="min-h-[42px] rounded border border-border bg-surface-soft px-3 text-xs text-on-surface tabular-nums"
                  >
                    <option value={90}>90d</option>
                    <option value={180}>180d</option>
                    <option value={365}>365d</option>
                  </select>
                </div>

                {createKeyError && (
                  <p role="alert" className="text-xs font-medium text-error">
                    {createKeyError}
                  </p>
                )}

                <div className="flex justify-end gap-2 pt-2">
                  <button
                    type="button"
                    onClick={closeCreateKeyDrawer}
                    className="min-h-[44px] rounded-full border border-border bg-surface px-4 text-xs font-medium text-on-surface"
                  >
                    Cancel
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
      )}

      {/* Call Logs Drawer */}
      {activeCallLogKeyId && (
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
                  onClick={() =>
                    downloadCsvBlob(
                      `key-calls-${activeCallLogKeyId}.csv`,
                      [
                        'timestamp,tool,workflow,status,credits_delta,latency_ms',
                        ...activeCallLogs.map(
                          (c) =>
                            `${c.timestamp},${c.toolOrEndpoint},${c.workflowSlug},${c.httpStatus},${c.creditsDelta},${c.latencyMs}`,
                        ),
                      ].join('\n'),
                    )
                  }
                  className="min-h-[36px] rounded-full border border-border bg-surface-soft px-3.5 text-xs font-medium text-on-surface"
                >
                  {dict.keys.exportLogsCsvBtn}
                </button>
                <button
                  type="button"
                  onClick={() => setActiveCallLogKeyId(null)}
                  className="min-h-[36px] rounded-full bg-primary px-4 text-xs font-medium text-on-primary"
                >
                  {dict.keys.closeLogsBtn}
                </button>
              </div>
            </div>

            <div className="mt-4 space-y-2">
              {activeCallLogs.map((log) => (
                <div
                  key={log.callId}
                  className="flex flex-wrap items-center justify-between gap-2 rounded border border-border bg-surface-soft p-3 text-xs tabular-nums"
                >
                  <div>
                    <code className="font-mono font-semibold text-on-surface">
                      {log.toolOrEndpoint}
                    </code>
                    <span className="ml-2 text-on-surface-muted">
                      {log.timestamp}
                    </span>
                  </div>
                  <div className="flex items-center gap-3">
                    <StatusBadge tone="success">
                      <Numeric value={log.httpStatus} />
                    </StatusBadge>
                    <Numeric value={`${log.latencyMs}ms`} />
                  </div>
                </div>
              ))}
            </div>
          </div>
        </div>
      )}
    </div>
  );
}
