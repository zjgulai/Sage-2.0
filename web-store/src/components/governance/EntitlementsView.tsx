'use client';

import React, { useEffect, useState } from 'react';
import { storeFetchJson } from '@/lib/api-client';
import {
  SYNTHETIC_BILLING_ENTITIES,
  SYNTHETIC_ENTITLEMENT_RECORDS,
  type EntitlementLicenseRecord,
} from '@/lib/governance-data';
import { pickLocale, type Locale } from '@/lib/i18n';
import { GOVERNANCE_MESSAGES } from '@/locales/governance.messages';
import {
  GovernanceEmptyOrPaginationFooter,
  GovernanceFilterBar,
  useGovernanceFilteredPagination,
} from '@/components/governance/GovernanceFilterShell';
import { CreditsAmount, Numeric } from '@/components/ui/Numeric';
import { HairlineCard, StatusBadge } from '@/components/ui/Primitives';
import { useGovernanceCenterStore } from '@/stores/useGovernanceCenterStore';

export function EntitlementsView({
  locale,
}: {
  readonly locale: Locale;
}): React.JSX.Element {
  const dict = pickLocale(GOVERNANCE_MESSAGES, locale).entitlements;

  const selectedEntityId = useGovernanceCenterStore(
    (s) => s.selectedBillingEntityId,
  );
  const activatedEntityIds = useGovernanceCenterStore(
    (s) => s.activatedEntityIds,
  );
  const setSelectedEntityId = useGovernanceCenterStore(
    (s) => s.setSelectedBillingEntityId,
  );
  const confirmActivateSelectedEntity = useGovernanceCenterStore(
    (s) => s.confirmActivateSelectedEntity,
  );

  const [records, setRecords] = useState<readonly EntitlementLicenseRecord[]>(
    SYNTHETIC_ENTITLEMENT_RECORDS,
  );

  useEffect(() => {
    let active = true;
    void storeFetchJson<{
      readonly items?: readonly EntitlementLicenseRecord[];
    }>(`/api/store/v1/governance/entitlements?lang=${locale}`, {
      method: 'GET',
      timeoutMs: 4_000,
    })
      .then((res) => {
        if (active && Array.isArray(res?.items) && res.items.length > 0) {
          setRecords(res.items);
        }
      })
      .catch(() => {
        // Offline / static export mode retains synthetic baseline records.
      });
    return () => {
      active = false;
    };
  }, [locale]);

  const activeEntity =
    SYNTHETIC_BILLING_ENTITIES.find((e) => e.entityId === selectedEntityId) ??
    SYNTHETIC_BILLING_ENTITIES[0]!;
  const isEntityVerified = activeEntity.verificationState === 'verified';
  const isActivated = activatedEntityIds.includes(activeEntity.entityId);

  const fp = useGovernanceFilteredPagination(records);

  return (
    <div className="space-y-5">
      {/* Hero + Commercial vs Mounting Boundary Notice */}
      <HairlineCard elevated className="space-y-3 p-5 sm:p-6">
        <StatusBadge tone="primary">{dict.badge}</StatusBadge>
        <h1 className="text-2xl font-semibold tracking-tight text-on-surface sm:text-3xl">
          {dict.title}
        </h1>
        <p className="max-w-3xl text-xs leading-relaxed text-on-surface-muted sm:text-sm">
          {dict.subtitle}
        </p>
        <div className="rounded-md border border-warning/40 bg-warning-soft px-3.5 py-2.5 text-xs font-medium text-warning">
          {dict.coreBoundaryNotice}
        </div>
      </HairlineCard>

      {/* Usage & Billing Subject Verification Selector */}
      <HairlineCard className="space-y-4 p-5 sm:p-6">
        <div className="flex flex-wrap items-center justify-between gap-2">
          <h2 className="text-base font-semibold text-on-surface">
            {dict.entitySelectorHeading}
          </h2>
          <StatusBadge tone={isEntityVerified ? 'success' : 'warning'}>
            {isEntityVerified ? dict.verifiedBadge : dict.pendingAdminBadge}
          </StatusBadge>
        </div>

        <div className="grid grid-cols-1 gap-3 md:grid-cols-2">
          {SYNTHETIC_BILLING_ENTITIES.map((ent) => {
            const selected = ent.entityId === activeEntity.entityId;
            return (
              <button
                key={ent.entityId}
                type="button"
                onClick={() => setSelectedEntityId(ent.entityId)}
                className={`flex flex-col items-start justify-between rounded-md border p-4 text-left text-xs spring-transition ${
                  selected
                    ? 'border-primary bg-surface-tint shadow-apple-sm'
                    : 'border-border bg-surface-soft hover:bg-surface'
                }`}
              >
                <div className="w-full space-y-1.5">
                  <div className="flex items-center justify-between gap-2">
                    <span className="font-semibold text-on-surface">
                      {locale === 'en' ? ent.displayNameEn : ent.displayNameZh}
                    </span>
                    <StatusBadge
                      tone={
                        ent.verificationState === 'verified'
                          ? 'success'
                          : 'warning'
                      }
                    >
                      {ent.verificationState === 'verified'
                        ? locale === 'en'
                          ? 'Verified'
                          : '已核验'
                        : locale === 'en'
                          ? 'Pending Admin'
                          : '待主管理员确认'}
                    </StatusBadge>
                  </div>
                  <div className="text-[11px] text-on-surface-muted">
                    {locale === 'en' ? ent.roleLabelEn : ent.roleLabelZh}
                  </div>
                </div>
              </button>
            );
          })}
        </div>

        {/* 4 Transparent Quota Metrics */}
        <div className="grid grid-cols-2 gap-3 sm:grid-cols-4">
          <div className="rounded-md border border-border bg-surface-soft px-3.5 py-3 text-xs">
            <div className="text-on-surface-muted">{dict.metricsPool}</div>
            <div className="mt-1 text-base font-semibold text-primary-text">
              <CreditsAmount amount={activeEntity.sharedPoolAvailableCredits} />
            </div>
          </div>

          <div className="rounded-md border border-border bg-surface-soft px-3.5 py-3 text-xs">
            <div className="text-on-surface-muted">{dict.metricsFrozen}</div>
            <div className="mt-1 text-base font-semibold text-on-surface">
              <CreditsAmount amount={activeEntity.reservedFrozenCredits} />
            </div>
          </div>

          <div className="rounded-md border border-border bg-surface-soft px-3.5 py-3 text-xs">
            <div className="text-on-surface-muted">{dict.metricsCap}</div>
            <div className="mt-1 text-base font-semibold text-on-surface">
              <CreditsAmount amount={activeEntity.monthlyCapCredits} />
            </div>
          </div>

          <div className="rounded-md border border-border bg-surface-soft px-3.5 py-3 text-xs">
            <div className="text-on-surface-muted">{dict.metricsKeys}</div>
            <div className="mt-1 text-base font-semibold text-on-surface tabular-nums">
              <Numeric value={activeEntity.activeApiKeysCount} /> /{' '}
              <Numeric value={20} />
            </div>
          </div>
        </div>

        <div className="flex flex-wrap items-center justify-between gap-3 border-t border-border pt-3">
          {isActivated && isEntityVerified ? (
            <StatusBadge tone="success">{dict.activatedFeedback}</StatusBadge>
          ) : (
            <span className="text-xs text-on-surface-muted">
              {dict.permissionCeilingTag}
            </span>
          )}

          <button
            type="button"
            disabled={!isEntityVerified}
            onClick={() => confirmActivateSelectedEntity()}
            className="inline-flex min-h-[42px] items-center rounded-full bg-primary px-5 text-xs font-medium text-on-primary hover:bg-primary-hover disabled:cursor-not-allowed disabled:opacity-45"
          >
            {isEntityVerified ? dict.confirmActivateBtn : dict.lockedActivateBtn}
          </button>
        </div>
      </HairlineCard>

      {/* Shared 6-Asset × 10-Domain Filter Bar */}
      <GovernanceFilterBar
        locale={locale}
        query={fp.query}
        selectedAssetKind={fp.selectedAssetKind}
        selectedBizDomainId={fp.selectedBizDomainId}
        isWave2ClassSelected={fp.isWave2ClassSelected}
        onQueryChange={fp.setQuery}
        onToggleAssetKind={fp.toggleAssetKind}
        onBizDomainChange={fp.setBizDomainId}
        onResetAll={fp.resetAllFilters}
      />

      {/* Capability License Cards */}
      {fp.pagedItems.length > 0 && (
        <div className="grid grid-cols-1 gap-4 md:grid-cols-3">
          {fp.pagedItems.map((item) => (
            <HairlineCard
              key={item.slug}
              className="flex flex-col justify-between space-y-3 p-4"
            >
              <div>
                <div className="flex items-center justify-between gap-2">
                  <span className="text-sm font-semibold text-on-surface">
                    {locale === 'en' ? item.nameEn : item.nameZh}
                  </span>
                  <StatusBadge tone="neutral">
                    {item.maxPermissionTier}
                  </StatusBadge>
                </div>
                <p className="mt-1.5 text-xs text-on-surface-muted">
                  {locale === 'en' ? item.licenseStateEn : item.licenseStateZh}
                </p>
              </div>

              <div className="space-y-1.5 border-t border-border pt-2.5 text-xs">
                <div className="flex items-center justify-between">
                  <span className="text-on-surface-muted">
                    {dict.freeTrialPrefix}
                  </span>
                  <Numeric
                    value={item.freeTrialRemainingUnits}
                    className="font-semibold text-on-surface"
                  />
                </div>
                <div className="flex items-center justify-between">
                  <span className="text-on-surface-muted">
                    {locale === 'en' ? 'Unit Reservation' : '单次预留基准'}:
                  </span>
                  <CreditsAmount
                    amount={item.unitCredits}
                    className="text-primary-text"
                  />
                </div>
              </div>
            </HairlineCard>
          ))}
        </div>
      )}

      <GovernanceEmptyOrPaginationFooter
        locale={locale}
        totalFiltered={fp.filteredItems.length}
        safePage={fp.safePage}
        totalPages={fp.totalPages}
        onPageChange={fp.setPage}
        onResetAll={fp.resetAllFilters}
      />
    </div>
  );
}
