'use client';

import React, { Suspense, useEffect } from 'react';
import Link from 'next/link';
import { useSearchParams } from 'next/navigation';
import { storeFetchJson } from '@/lib/api-client';
import { WAVE1_CATALOG_ITEMS } from '@/lib/catalog-data';
import { localizeHref, pickLocale, type Locale } from '@/lib/i18n';
import { DEVICE_CANDIDATE_ACCOUNTS } from '@/lib/runtime-console-data';
import { MANDATORY_DEVICE_SECURITY_GUARDRAIL } from '@/lib/runtime-console-engine';
import { DEVICE_CONSOLE_MESSAGES } from '@/locales/device-console.messages';
import { useRuntimeConsoleStore } from '@/stores/useRuntimeConsoleStore';
import { McpDeveloperDocsPanel } from '@/components/device/McpDeveloperDocsPanel';
import { ConsoleSubNav } from '@/components/shell/SubNavBars';
import { Numeric } from '@/components/ui/Numeric';
import { HairlineCard, StatusBadge } from '@/components/ui/Primitives';

function DeviceCodeQuerySync({
  onCode,
}: {
  readonly onCode: (code: string) => void;
}): null {
  const searchParams = useSearchParams();
  const queryCode =
    searchParams.get('user_code') ?? searchParams.get('code') ?? '';

  useEffect(() => {
    if (queryCode) {
      onCode(queryCode);
    }
  }, [onCode, queryCode]);

  return null;
}

export function DeviceAuthView({
  locale,
}: {
  readonly locale: Locale;
}): React.JSX.Element {
  const dict = pickLocale(DEVICE_CONSOLE_MESSAGES, locale).device;

  const deviceStep = useRuntimeConsoleStore((s) => s.deviceStep);
  const deviceUserCode = useRuntimeConsoleStore((s) => s.deviceUserCode);
  const deviceCodeError = useRuntimeConsoleStore((s) => s.deviceCodeError);
  const selectedDeviceAccountId = useRuntimeConsoleStore(
    (s) => s.selectedDeviceAccountId,
  );
  const deviceKeyDraft = useRuntimeConsoleStore((s) => s.deviceKeyDraft);
  const deviceKeyValidationError = useRuntimeConsoleStore(
    (s) => s.deviceKeyValidationError,
  );
  const apiKeys = useRuntimeConsoleStore((s) => s.apiKeys);

  const setDeviceUserCode = useRuntimeConsoleStore((s) => s.setDeviceUserCode);
  const submitVerifyDeviceCode = useRuntimeConsoleStore(
    (s) => s.submitVerifyDeviceCode,
  );
  const selectDeviceAccount = useRuntimeConsoleStore(
    (s) => s.selectDeviceAccount,
  );
  const updateDeviceKeyDraft = useRuntimeConsoleStore(
    (s) => s.updateDeviceKeyDraft,
  );
  const submitConfirmDeviceAuth = useRuntimeConsoleStore(
    (s) => s.submitConfirmDeviceAuth,
  );
  const submitDenyDeviceAuth = useRuntimeConsoleStore(
    (s) => s.submitDenyDeviceAuth,
  );
  const markDeviceCodeExpired = useRuntimeConsoleStore(
    (s) => s.markDeviceCodeExpired,
  );
  const resetDeviceFlow = useRuntimeConsoleStore((s) => s.resetDeviceFlow);

  const runnableWorkflows = WAVE1_CATALOG_ITEMS.filter(
    (w) => w.runtime_gate_state === 'runnable',
  );

  async function handleVerifyCodeSubmit(e: React.FormEvent): Promise<void> {
    e.preventDefault();
    const ok = submitVerifyDeviceCode();
    if (!ok) return;
    try {
      await storeFetchJson(
        `/api/store/device?code=${encodeURIComponent(deviceUserCode)}`,
        { method: 'GET', timeoutMs: 3_500 },
      );
    } catch {
      // Deterministic 4-step flow continues cleanly when backend is offline.
    }
  }

  async function handleSelectAccount(accountId: string): Promise<void> {
    const res = selectDeviceAccount(accountId);
    if (!res.allowed) return;
    try {
      await storeFetchJson('/api/store/device/account', {
        method: 'POST',
        body: { code: deviceUserCode, account_id: accountId },
        timeoutMs: 3_500,
      });
    } catch {
      // Local guardrails remain authoritative in preview mode.
    }
  }

  async function handleConfirmAuthorize(e: React.FormEvent): Promise<void> {
    e.preventDefault();
    const res = submitConfirmDeviceAuth();
    if (!res.ok) return;
    try {
      await storeFetchJson('/api/store/device/confirm', {
        method: 'POST',
        body: {
          code: deviceUserCode,
          account_id: selectedDeviceAccountId,
          name: deviceKeyDraft.keyName,
          per_run_cap: deviceKeyDraft.perRunCap,
          monthly_budget: deviceKeyDraft.monthlyBudget,
          ttl_days: deviceKeyDraft.ttlDays,
          workflows: deviceKeyDraft.selectedWorkflows,
          replace_key_id: deviceKeyDraft.replaceKeyId,
        },
        timeoutMs: 4_000,
      });
    } catch {
      // Approved summary state active.
    }
  }

  async function handleDenyAuthorize(): Promise<void> {
    submitDenyDeviceAuth();
    try {
      await storeFetchJson('/api/store/device/deny', {
        method: 'POST',
        body: { code: deviceUserCode },
        timeoutMs: 3_500,
      });
    } catch {
      // Denied state active.
    }
  }

  function toggleWorkflowSelection(slug: string): void {
    const exists = deviceKeyDraft.selectedWorkflows.includes(slug);
    const next = exists
      ? deviceKeyDraft.selectedWorkflows.filter((s) => s !== slug)
      : [...deviceKeyDraft.selectedWorkflows, slug];
    updateDeviceKeyDraft({ selectedWorkflows: next });
  }

  const activeStepIndex =
    deviceStep === 'verify_code' || deviceStep === 'expired'
      ? 1
      : deviceStep === 'select_account' || deviceStep === 'blocked_non_owner'
        ? 2
        : deviceStep === 'configure_key'
          ? 3
          : 4;

  return (
    <div className="space-y-6 pb-12">
      <Suspense fallback={null}>
        <DeviceCodeQuerySync onCode={setDeviceUserCode} />
      </Suspense>
      <div className="flex flex-wrap items-center justify-between gap-2">
        <Link
          href={localizeHref('/access/', locale)}
          className="inline-flex min-h-[36px] items-center text-xs font-medium text-primary-text hover:underline sm:text-sm"
        >
          {dict.backToAccess}
        </Link>
        <StatusBadge tone="primary">{dict.badge}</StatusBadge>
      </div>

      <ConsoleSubNav locale={locale} />

      <HairlineCard elevated className="p-6 sm:p-8">
        <h1 className="text-2xl font-semibold tracking-tight text-on-surface sm:text-3xl">
          {dict.title}
        </h1>
        <p className="mt-2 max-w-3xl text-sm leading-relaxed text-on-surface-muted">
          {dict.subtitle}
        </p>

        {/* 4-Step Indicator */}
        <div className="mt-6 grid grid-cols-2 gap-2 sm:grid-cols-4">
          {[
            { idx: 1, label: dict.steps.s1 },
            { idx: 2, label: dict.steps.s2 },
            { idx: 3, label: dict.steps.s3 },
            { idx: 4, label: dict.steps.s4 },
          ].map((item) => (
            <div
              key={item.idx}
              className={`rounded-md border px-3 py-2 text-xs font-medium ${
                activeStepIndex === item.idx
                  ? 'border-primary bg-primary text-on-primary'
                  : 'border-border bg-surface-soft text-on-surface-muted'
              }`}
            >
              {item.label}
            </div>
          ))}
        </div>

        {/* STEP 1: Verify 8-Char Device Code */}
        {deviceStep === 'verify_code' && (
          <form
            onSubmit={(e) => void handleVerifyCodeSubmit(e)}
            className="mt-6 space-y-4 border-t border-border pt-6"
          >
            <div>
              <label className="block text-xs font-semibold text-on-surface sm:text-sm">
                {dict.verifyStep.label}
              </label>
              <input
                type="text"
                value={deviceUserCode}
                onChange={(e) => setDeviceUserCode(e.target.value)}
                placeholder={dict.verifyStep.placeholder}
                maxLength={12}
                className="mt-2 min-h-[48px] w-full max-w-sm rounded-md border border-border bg-surface-soft px-4 font-mono text-lg font-semibold tracking-widest text-on-surface tabular-nums"
              />
              <p className="mt-2 text-xs text-on-surface-muted">
                {dict.verifyStep.hint}
              </p>
              {deviceCodeError && (
                <p role="alert" className="mt-2 text-xs font-medium text-error">
                  {dict.verifyStep.invalidError}
                </p>
              )}
            </div>

            <div className="flex flex-wrap items-center gap-3">
              <button
                type="submit"
                className="min-h-[44px] rounded-full bg-primary px-6 text-xs font-medium text-on-primary hover:bg-primary-hover sm:text-sm"
              >
                {dict.verifyStep.submitBtn}
              </button>
              <button
                type="button"
                onClick={markDeviceCodeExpired}
                className="min-h-[44px] rounded-full border border-border bg-surface px-4 text-xs font-medium text-on-surface-muted hover:text-on-surface"
              >
                {dict.verifyStep.simulateExpiredBtn}
              </button>
            </div>
          </form>
        )}

        {/* STEP 2: Select Personal / Enterprise Account */}
        {deviceStep === 'select_account' && (
          <div className="mt-6 space-y-4 border-t border-border pt-6">
            <h2 className="text-base font-semibold text-on-surface">
              {dict.accountStep.title}
            </h2>
            <div className="grid grid-cols-1 gap-3 md:grid-cols-3">
              {DEVICE_CANDIDATE_ACCOUNTS.map((acct) => {
                const isNonOwnerBusiness =
                  acct.kind === 'business' && acct.role !== 'owner';
                return (
                  <button
                    key={acct.id}
                    type="button"
                    onClick={() => void handleSelectAccount(acct.id)}
                    className="flex flex-col justify-between rounded-md border border-border bg-surface-soft p-4 text-left hover:border-primary hover:bg-surface-tint"
                  >
                    <div>
                      <StatusBadge
                        tone={isNonOwnerBusiness ? 'warning' : 'success'}
                      >
                        {isNonOwnerBusiness
                          ? dict.accountStep.nonOwnerTag
                          : acct.kind === 'business'
                            ? dict.accountStep.ownerTag
                            : dict.accountStep.personalTag}
                      </StatusBadge>
                      <div className="mt-2.5 text-sm font-semibold text-on-surface">
                        {locale === 'en' ? acct.nameEn : acct.nameZh}
                      </div>
                    </div>
                    <div className="mt-3 text-xs text-on-surface-muted">
                      Active Keys: <Numeric value={`${acct.activeKeysCount}/20`} />
                    </div>
                  </button>
                );
              })}
            </div>
            <button
              type="button"
              onClick={resetDeviceFlow}
              className="text-xs font-medium text-primary-text hover:underline"
            >
              {dict.accountStep.backToStep1Btn}
            </button>
          </div>
        )}

        {/* STEP 2b: Enterprise Non-Owner Blocked State */}
        {deviceStep === 'blocked_non_owner' && (
          <div
            role="alert"
            className="mt-6 space-y-4 rounded-md border border-border bg-warning-soft p-5"
          >
            <div className="text-base font-semibold text-warning">
              {dict.accountStep.blockedTitle}
            </div>
            <p className="text-xs leading-relaxed text-on-surface sm:text-sm">
              {dict.accountStep.blockedDesc}
            </p>
            <div className="flex flex-wrap items-center gap-3">
              <button
                type="button"
                onClick={() => void handleSelectAccount('acct-personal-01')}
                className="min-h-[44px] rounded-full bg-primary px-5 text-xs font-medium text-on-primary hover:bg-primary-hover"
              >
                {dict.accountStep.switchToPersonalBtn}
              </button>
              <button
                type="button"
                onClick={resetDeviceFlow}
                className="min-h-[44px] rounded-full border border-border bg-surface px-4 text-xs font-medium text-on-surface"
              >
                {dict.accountStep.backToStep1Btn}
              </button>
            </div>
          </div>
        )}

        {/* STEP 3: Configure Key Name, Budget Quota & Mandatory Read-Only Ceiling */}
        {deviceStep === 'configure_key' && (
          <form
            onSubmit={(e) => void handleConfirmAuthorize(e)}
            className="mt-6 space-y-5 border-t border-border pt-6"
          >
            {/* Mandatory L0-L1 Read-Only & Review Ceiling Guardrail Banner */}
            <div className="rounded-md border border-border bg-surface-tint p-4">
              <div className="text-xs font-semibold text-primary-text">
                {dict.configStep.guardrailTitle}
              </div>
              <div className="mt-1 text-xs font-semibold text-on-surface sm:text-sm">
                {locale === 'en'
                  ? MANDATORY_DEVICE_SECURITY_GUARDRAIL.badgeEn
                  : MANDATORY_DEVICE_SECURITY_GUARDRAIL.badgeZh}
              </div>
            </div>

            <div className="grid grid-cols-1 gap-4 sm:grid-cols-2">
              <div>
                <label className="block text-xs font-medium text-on-surface">
                  {dict.configStep.keyNameLabel}
                </label>
                <input
                  type="text"
                  value={deviceKeyDraft.keyName}
                  onChange={(e) =>
                    updateDeviceKeyDraft({ keyName: e.target.value })
                  }
                  className="mt-1.5 min-h-[42px] w-full rounded border border-border bg-surface-soft px-3 text-xs text-on-surface sm:text-sm"
                />
              </div>

              <div>
                <label className="block text-xs font-medium text-on-surface">
                  {dict.configStep.ttlLabel}
                </label>
                <select
                  value={deviceKeyDraft.ttlDays}
                  onChange={(e) =>
                    updateDeviceKeyDraft({
                      ttlDays: Number(e.target.value) as 90 | 180 | 365,
                    })
                  }
                  className="mt-1.5 min-h-[42px] w-full rounded border border-border bg-surface-soft px-3 text-xs text-on-surface tabular-nums sm:text-sm"
                >
                  <option value={90}>90d</option>
                  <option value={180}>180d</option>
                  <option value={365}>365d</option>
                </select>
              </div>

              <div>
                <label className="block text-xs font-medium text-on-surface">
                  {dict.configStep.perRunCapLabel}
                </label>
                <input
                  type="number"
                  min={1}
                  value={deviceKeyDraft.perRunCap}
                  onChange={(e) =>
                    updateDeviceKeyDraft({
                      perRunCap: Number(e.target.value),
                    })
                  }
                  className="mt-1.5 min-h-[42px] w-full rounded border border-border bg-surface-soft px-3 font-mono text-xs text-on-surface tabular-nums sm:text-sm"
                />
              </div>

              <div>
                <label className="block text-xs font-medium text-on-surface">
                  {dict.configStep.monthlyBudgetLabel}
                </label>
                <input
                  type="number"
                  min={1}
                  value={deviceKeyDraft.monthlyBudget}
                  onChange={(e) =>
                    updateDeviceKeyDraft({
                      monthlyBudget: Number(e.target.value),
                    })
                  }
                  className="mt-1.5 min-h-[42px] w-full rounded border border-border bg-surface-soft px-3 font-mono text-xs text-on-surface tabular-nums sm:text-sm"
                />
              </div>
            </div>

            <div>
              <div className="text-xs font-medium text-on-surface">
                {dict.configStep.workflowScopeLabel}
              </div>
              <div className="mt-2 flex flex-wrap gap-2">
                {runnableWorkflows.map((wf) => {
                  const checked = deviceKeyDraft.selectedWorkflows.includes(
                    wf.slug,
                  );
                  return (
                    <button
                      key={wf.slug}
                      type="button"
                      onClick={() => toggleWorkflowSelection(wf.slug)}
                      className={`min-h-[36px] rounded-full border px-3.5 text-xs font-medium ${
                        checked
                          ? 'border-primary bg-primary text-on-primary'
                          : 'border-border bg-surface-soft text-on-surface'
                      }`}
                    >
                      {locale === 'en' ? wf.name_en : wf.name_zh}
                    </button>
                  );
                })}
              </div>
            </div>

            <div>
              <label className="block text-xs font-medium text-on-surface">
                {dict.configStep.replaceKeyLabel}
              </label>
              <select
                value={deviceKeyDraft.replaceKeyId ?? ''}
                onChange={(e) =>
                  updateDeviceKeyDraft({
                    replaceKeyId: e.target.value || null,
                  })
                }
                className="mt-1.5 min-h-[40px] w-full rounded border border-border bg-surface-soft px-3 text-xs text-on-surface"
              >
                <option value="">{dict.configStep.noReplaceOption}</option>
                {apiKeys.map((k) => (
                  <option key={k.id} value={k.id}>
                    {k.name} ({k.maskedPrefix})
                  </option>
                ))}
              </select>
            </div>

            {deviceKeyValidationError && (
              <p role="alert" className="text-xs font-semibold text-error">
                {deviceKeyValidationError}
              </p>
            )}

            <div className="flex flex-wrap items-center gap-3 pt-2">
              <button
                type="submit"
                className="min-h-[44px] rounded-full bg-primary px-6 text-xs font-medium text-on-primary hover:bg-primary-hover sm:text-sm"
              >
                {dict.configStep.approveBtn}
              </button>
              <button
                type="button"
                onClick={() => void handleDenyAuthorize()}
                className="min-h-[44px] rounded-full border border-border bg-surface px-5 text-xs font-medium text-on-surface hover:bg-surface-soft sm:text-sm"
              >
                {dict.configStep.denyBtn}
              </button>
            </div>
          </form>
        )}

        {/* STEP 4: Approved Summary */}
        {deviceStep === 'approved' && (
          <div className="mt-6 space-y-4 rounded-md border border-border bg-success-soft p-5">
            <div className="flex items-center gap-2">
              <StatusBadge tone="success">
                {dict.approvedStep.badge}
              </StatusBadge>
              <Numeric
                mono
                value={deviceUserCode}
                className="text-xs font-semibold text-on-surface"
              />
            </div>
            <h2 className="text-lg font-semibold text-on-surface">
              {dict.approvedStep.title}
            </h2>
            <p className="text-xs leading-relaxed text-on-surface sm:text-sm">
              {dict.approvedStep.desc}
            </p>
            <div className="flex flex-wrap items-center gap-3">
              <Link
                href={localizeHref('/console/keys/', locale)}
                className="inline-flex min-h-[44px] items-center rounded-full bg-primary px-5 text-xs font-medium text-on-primary hover:bg-primary-hover"
              >
                {dict.approvedStep.manageKeysCta}
              </Link>
              <button
                type="button"
                onClick={resetDeviceFlow}
                className="min-h-[44px] rounded-full border border-border bg-surface px-4 text-xs font-medium text-on-surface"
              >
                {dict.approvedStep.authorizeAnotherBtn}
              </button>
            </div>
          </div>
        )}

        {/* Denied State */}
        {deviceStep === 'denied' && (
          <div className="mt-6 space-y-3 rounded-md border border-border bg-surface-soft p-5">
            <h2 className="text-base font-semibold text-on-surface">
              {dict.deniedStep.title}
            </h2>
            <p className="text-xs text-on-surface-muted">
              {dict.deniedStep.desc}
            </p>
            <button
              type="button"
              onClick={resetDeviceFlow}
              className="min-h-[40px] rounded-full bg-primary px-4 text-xs font-medium text-on-primary"
            >
              {dict.deniedStep.retryBtn}
            </button>
          </div>
        )}

        {/* Expired Code Recovery State (410 DEVICE_CODE_EXPIRED) */}
        {deviceStep === 'expired' && (
          <div
            role="alert"
            className="mt-6 space-y-3 rounded-md border border-border bg-error-soft p-5"
          >
            <StatusBadge tone="error">{dict.expiredStep.badge}</StatusBadge>
            <h2 className="text-base font-semibold text-on-surface">
              {dict.expiredStep.title}
            </h2>
            <p className="text-xs leading-relaxed text-on-surface-muted sm:text-sm">
              {dict.expiredStep.desc}
            </p>
            <button
              type="button"
              onClick={resetDeviceFlow}
              className="min-h-[44px] rounded-full bg-primary px-5 text-xs font-medium text-on-primary"
            >
              {dict.expiredStep.recoverBtn}
            </button>
          </div>
        )}
      </HairlineCard>

      <McpDeveloperDocsPanel locale={locale} defaultExpanded />
    </div>
  );
}
