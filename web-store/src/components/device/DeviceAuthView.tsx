'use client';

import React, { Suspense, useEffect } from 'react';
import Link from 'next/link';
import { useSearchParams } from 'next/navigation';
import { localizeHref, pickLocale, type Locale } from '@/lib/i18n';
import { MANDATORY_DEVICE_SECURITY_GUARDRAIL } from '@/lib/runtime-console-engine';
import {
  buildDeviceAuthLoginHref,
  DEVICE_CONSOLE_MESSAGES,
} from '@/locales/device-console.messages';
import { useRuntimeConsoleStore } from '@/stores/useRuntimeConsoleStore';
import { useSessionAccountStore } from '@/stores/useSessionAccountStore';
import { McpDeveloperDocsPanel } from '@/components/device/McpDeveloperDocsPanel';
import { ConsoleSubNav } from '@/components/shell/SubNavBars';
import { Numeric } from '@/components/ui/Numeric';
import { HairlineCard, StatusBadge } from '@/components/ui/Primitives';

export { buildDeviceAuthLoginHref };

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

function keyValidationMessage(code: string | null, locale: Locale): string {
  const zh = locale !== 'en';
  switch (code) {
    case 'KEY_NAME_REQUIRED':
      return zh ? '请填写 API Key 标识名称。' : 'Please provide an API Key name.';
    case 'BUDGET_OUT_OF_RANGE':
      return zh
        ? '单次上限与月度配额须为 1 至 10,000,000 之间的正整数 credits。'
        : 'Per-run cap and monthly budget must be integers between 1 and 10,000,000 credits.';
    case 'PER_RUN_CAP_EXCEEDS_MONTHLY_BUDGET':
      return zh
        ? '单次运行上限不得大于月度总预算配额。'
        : 'Per-run cap cannot exceed monthly budget quota.';
    case 'INVALID_TTL_DAYS':
      return zh
        ? 'Key 有效期仅支持 90 天、180 天或 365 天。'
        : 'Key validity must be 90, 180, or 365 days.';
    case 'WORKFLOW_SCOPE_EMPTY':
      return zh
        ? '请至少勾选 1 项允许调用的只读能力。'
        : 'Select at least one allowed read-only workflow.';
    case 'KEY_LIMIT_REPLACE_REQUIRED':
      return zh
        ? '当前账户活跃 Key 已达上限，请选择一把旧 Key 进行轮换替换。'
        : 'Account reached the active key limit. Select an existing key to rotate.';
    case 'DEVICE_ACCOUNT_NOT_SELECTED':
      return zh ? '请先选择计费账户。' : 'Please select a billing account first.';
    default:
      return code ?? '';
  }
}

export function DeviceAuthView({
  locale,
}: {
  readonly locale: Locale;
}): React.JSX.Element {
  const dict = pickLocale(DEVICE_CONSOLE_MESSAGES, locale).device;
  const authenticated = useSessionAccountStore((s) => s.authenticated);

  const deviceStep = useRuntimeConsoleStore((s) => s.deviceStep);
  const deviceUserCode = useRuntimeConsoleStore((s) => s.deviceUserCode);
  const deviceCodeError = useRuntimeConsoleStore((s) => s.deviceCodeError);
  const deviceErrorText = useRuntimeConsoleStore((s) => s.deviceErrorText);
  const deviceErrorStatus = useRuntimeConsoleStore((s) => s.deviceErrorStatus);
  const deviceLoading = useRuntimeConsoleStore((s) => s.deviceLoading);
  const deviceClientName = useRuntimeConsoleStore((s) => s.deviceClientName);
  const deviceExpiresAt = useRuntimeConsoleStore((s) => s.deviceExpiresAt);
  const deviceAccounts = useRuntimeConsoleStore((s) => s.deviceAccounts);
  const deviceAccountKeys = useRuntimeConsoleStore((s) => s.deviceAccountKeys);
  const deviceAccountWorkflows = useRuntimeConsoleStore(
    (s) => s.deviceAccountWorkflows,
  );
  const deviceAccountCount = useRuntimeConsoleStore((s) => s.deviceAccountCount);
  const deviceAccountLimit = useRuntimeConsoleStore((s) => s.deviceAccountLimit);
  const selectedDeviceAccountId = useRuntimeConsoleStore(
    (s) => s.selectedDeviceAccountId,
  );
  const deviceKeyDraft = useRuntimeConsoleStore((s) => s.deviceKeyDraft);
  const deviceKeyValidationError = useRuntimeConsoleStore(
    (s) => s.deviceKeyValidationError,
  );
  const deviceConfirmSummary = useRuntimeConsoleStore(
    (s) => s.deviceConfirmSummary,
  );

  const setDeviceUserCode = useRuntimeConsoleStore((s) => s.setDeviceUserCode);
  const submitVerifyDeviceCode = useRuntimeConsoleStore(
    (s) => s.submitVerifyDeviceCode,
  );
  const selectDeviceAccount = useRuntimeConsoleStore(
    (s) => s.selectDeviceAccount,
  );
  const reopenDeviceAccounts = useRuntimeConsoleStore(
    (s) => s.reopenDeviceAccounts,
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

  const selectedAccount =
    deviceAccounts.find((a) => a.id === selectedDeviceAccountId) ?? null;
  const personalAccount =
    deviceAccounts.find((a) => a.kind === 'personal') ?? null;
  const selectableDeviceWorkflows = deviceAccountWorkflows.filter(
    (wf) => wf.status === 'listed',
  );
  const errorLine =
    deviceErrorText || deviceCodeError
      ? `${deviceErrorText ?? deviceCodeError}${
          deviceErrorStatus ? ` (${deviceErrorStatus})` : ''
        }`
      : null;
  const loginHref = buildDeviceAuthLoginHref(locale, deviceUserCode);

  async function handleVerifyCodeSubmit(e: React.FormEvent): Promise<void> {
    e.preventDefault();
    if (!authenticated) {
      if (typeof window !== 'undefined') {
        window.location.assign(loginHref);
      }
      return;
    }
    await submitVerifyDeviceCode();
  }

  async function handleSelectAccount(accountId: string): Promise<void> {
    await selectDeviceAccount(accountId);
  }

  async function handleConfirmAuthorize(e: React.FormEvent): Promise<void> {
    e.preventDefault();
    await submitConfirmDeviceAuth();
  }

  async function handleDenyAuthorize(): Promise<void> {
    await submitDenyDeviceAuth();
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
              {deviceCodeError === 'INVALID_DEVICE_USER_CODE' && (
                <p role="alert" className="mt-2 text-xs font-medium text-error">
                  {dict.verifyStep.invalidError}
                </p>
              )}
              {errorLine && deviceCodeError !== 'INVALID_DEVICE_USER_CODE' && (
                <p role="alert" className="mt-2 text-xs font-medium text-error">
                  {errorLine}
                </p>
              )}
            </div>

            {!authenticated ? (
              <div
                data-device-auth-signin-prompt="true"
                className="space-y-3 rounded-md border border-border bg-surface-tint p-4"
              >
                <p className="text-xs leading-relaxed text-on-surface sm:text-sm">
                  {dict.verifyStep.signInRequiredHint}
                </p>
                <div className="flex flex-wrap items-center gap-3">
                  <a
                    href={loginHref}
                    className="inline-flex min-h-[44px] items-center justify-center rounded-full bg-primary px-6 text-xs font-medium text-on-primary hover:bg-primary-hover sm:text-sm"
                  >
                    {dict.verifyStep.signInToAuthorizeBtn}
                  </a>
                </div>
              </div>
            ) : (
              <div className="flex flex-wrap items-center gap-3">
                <button
                  type="submit"
                  disabled={deviceLoading}
                  className="min-h-[44px] rounded-full bg-primary px-6 text-xs font-medium text-on-primary hover:bg-primary-hover disabled:opacity-50 sm:text-sm"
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
            )}
          </form>
        )}

        {/* STEP 2: Select Personal / Enterprise Account */}
        {deviceStep === 'select_account' && (
          <div className="mt-6 space-y-4 border-t border-border pt-6">
            <h2 className="text-base font-semibold text-on-surface">
              {dict.accountStep.title}
            </h2>
            {(deviceClientName || deviceExpiresAt) && (
              <p className="text-xs text-on-surface-muted">
                {deviceClientName}
                {deviceExpiresAt ? ` · ${deviceExpiresAt}` : ''}
              </p>
            )}
            {errorLine && (
              <p role="alert" className="text-xs font-medium text-error">
                {errorLine}
              </p>
            )}
            {deviceAccounts.length === 0 ? (
              <p className="text-xs text-on-surface-muted sm:text-sm">
                {locale === 'en'
                  ? 'No billing accounts returned for this device code.'
                  : '该设备码未返回可用的计费账户。'}
              </p>
            ) : (
              <div className="grid grid-cols-1 gap-3 md:grid-cols-3">
                {deviceAccounts.map((acct) => {
                  const isNonOwnerBusiness =
                    acct.kind === 'business' && acct.role !== 'owner';
                  return (
                    <button
                      key={acct.id}
                      type="button"
                      disabled={deviceLoading}
                      onClick={() => void handleSelectAccount(acct.id)}
                      className="flex flex-col justify-between rounded-md border border-border bg-surface-soft p-4 text-left hover:border-primary hover:bg-surface-tint disabled:opacity-50"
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
                          {acct.name}
                        </div>
                      </div>
                      <div className="mt-3 text-xs text-on-surface-muted">
                        {locale === 'en' ? 'Balance' : '可用余额'}:{' '}
                        {acct.balance === null ? (
                          '—'
                        ) : (
                          <Numeric value={acct.balance} />
                        )}
                      </div>
                    </button>
                  );
                })}
              </div>
            )}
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
              {selectedAccount
                ? locale === 'en'
                  ? `Your seat in "${selectedAccount.name}" is a regular member role and cannot issue external API keys drawing from shared enterprise quota.`
                  : `你在「${selectedAccount.name}」中的角色为普通成员，无法代表企业签发外部 API Key。`
                : dict.accountStep.blockedDesc}
            </p>
            {errorLine && (
              <p className="text-xs font-medium text-error">{errorLine}</p>
            )}
            <div className="flex flex-wrap items-center gap-3">
              {personalAccount && (
                <button
                  type="button"
                  disabled={deviceLoading}
                  onClick={() => void handleSelectAccount(personalAccount.id)}
                  className="min-h-[44px] rounded-full bg-primary px-5 text-xs font-medium text-on-primary hover:bg-primary-hover disabled:opacity-50"
                >
                  {dict.accountStep.switchToPersonalBtn}
                </button>
              )}
              <button
                type="button"
                onClick={reopenDeviceAccounts}
                className="min-h-[44px] rounded-full border border-border bg-surface px-4 text-xs font-medium text-on-surface"
              >
                {locale === 'en' ? 'Back to account selection' : '返回账户选择'}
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
            <div className="rounded-md border border-border bg-surface-tint p-4">
              <div className="text-xs font-semibold text-primary-text">
                {dict.configStep.guardrailTitle}
              </div>
              <div className="mt-1 text-xs font-semibold text-on-surface sm:text-sm">
                {locale === 'en'
                  ? MANDATORY_DEVICE_SECURITY_GUARDRAIL.badgeEn
                  : MANDATORY_DEVICE_SECURITY_GUARDRAIL.badgeZh}
              </div>
              {selectedAccount && (
                <div className="mt-1 text-xs text-on-surface-muted">
                  {selectedAccount.name} ·{' '}
                  {deviceAccountCount}/{deviceAccountLimit || 20}
                </div>
              )}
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
              {selectableDeviceWorkflows.length === 0 ? (
                <p className="mt-2 text-xs text-on-surface-muted">
                  {locale === 'en'
                    ? 'No listed read-only workflows available for this account.'
                    : '当前账户暂无可授权的已上架只读工作流。'}
                </p>
              ) : (
                <div className="mt-2 flex flex-wrap gap-2">
                  {selectableDeviceWorkflows.map((wf) => {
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
                        {locale === 'en' ? wf.nameEn : wf.nameZh}
                      </button>
                    );
                  })}
                </div>
              )}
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
                {deviceAccountKeys.map((k) => (
                  <option key={k.id} value={k.id}>
                    {k.name} ({k.display})
                  </option>
                ))}
              </select>
            </div>

            {deviceKeyValidationError && (
              <p role="alert" className="text-xs font-semibold text-error">
                {keyValidationMessage(deviceKeyValidationError, locale)}
              </p>
            )}
            {errorLine && (
              <p role="alert" className="text-xs font-semibold text-error">
                {errorLine}
              </p>
            )}

            <div className="flex flex-wrap items-center gap-3 pt-2">
              <button
                type="submit"
                disabled={deviceLoading}
                className="min-h-[44px] rounded-full bg-primary px-6 text-xs font-medium text-on-primary hover:bg-primary-hover disabled:opacity-50 sm:text-sm"
              >
                {dict.configStep.approveBtn}
              </button>
              <button
                type="button"
                disabled={deviceLoading}
                onClick={() => void handleDenyAuthorize()}
                className="min-h-[44px] rounded-full border border-border bg-surface px-5 text-xs font-medium text-on-surface hover:bg-surface-soft disabled:opacity-50 sm:text-sm"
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
            {deviceConfirmSummary?.item && (
              <p className="text-xs text-on-surface-muted">
                {deviceConfirmSummary.account?.name ?? selectedAccount?.name} ·{' '}
                {deviceConfirmSummary.item.name} (
                {deviceConfirmSummary.item.display})
              </p>
            )}
            {deviceConfirmSummary?.replaced && (
              <p className="text-xs text-on-surface-muted">
                {locale === 'en' ? 'Replaced key' : '已替换旧 Key'}：{' '}
                {deviceConfirmSummary.replaced.name} (
                {deviceConfirmSummary.replaced.display})
              </p>
            )}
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
            {errorLine && (
              <p className="text-xs font-medium text-error">{errorLine}</p>
            )}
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
