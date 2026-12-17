'use client';

import React, { useEffect, useMemo, useState } from 'react';
import Link from 'next/link';
import { storeFetchJson } from '@/lib/api-client';
import {
  SYNTHETIC_OWNED_CAPABILITIES,
  type OwnedCapabilityRecord,
} from '@/lib/governance-data';
import {
  evaluateOwnedSevenGates,
  type GateCheckState,
  type OwnedGateDimensionKey,
} from '@/lib/governance-engine';
import { localizeHref, pickLocale, type Locale } from '@/lib/i18n';
import { GOVERNANCE_MESSAGES } from '@/locales/governance.messages';
import {
  GovernanceEmptyOrPaginationFooter,
  GovernanceFilterBar,
  useGovernanceFilteredPagination,
} from '@/components/governance/GovernanceFilterShell';
import { Numeric } from '@/components/ui/Numeric';
import { HairlineCard, StatusBadge } from '@/components/ui/Primitives';
import { useGovernanceCenterStore } from '@/stores/useGovernanceCenterStore';

function gateTone(
  state: GateCheckState,
): 'success' | 'error' | 'warning' | 'neutral' {
  if (state === 'passed') {
    return 'success';
  }
  if (state === 'blocked') {
    return 'error';
  }
  if (state === 'pending') {
    return 'warning';
  }
  return 'neutral';
}

export function OwnedView({
  locale,
}: {
  readonly locale: Locale;
}): React.JSX.Element {
  const dict = pickLocale(GOVERNANCE_MESSAGES, locale).owned;
  const dataSourceMode = useGovernanceCenterStore((s) => s.dataSourceMode);
  const setDataSourceMode = useGovernanceCenterStore(
    (s) => s.setDataSourceMode,
  );

  const [records, setRecords] = useState<readonly OwnedCapabilityRecord[]>(
    SYNTHETIC_OWNED_CAPABILITIES,
  );
  const [expandedGateMap, setExpandedGateMap] = useState<
    Readonly<Record<string, OwnedGateDimensionKey | null>>
  >({});
  const [copiedSlug, setCopiedSlug] = useState<string | null>(null);

  useEffect(() => {
    let active = true;
    void storeFetchJson<{
      readonly items?: readonly OwnedCapabilityRecord[];
    }>(`/api/store/v1/governance/owned?lang=${locale}`, {
      method: 'GET',
      timeoutMs: 4_000,
    })
      .then((res) => {
        if (active && Array.isArray(res?.items) && res.items.length > 0) {
          setRecords(res.items);
          setDataSourceMode('live_api');
        }
      })
      .catch(() => {
        // Offline / static export mode keeps deterministic synthetic baseline.
      });
    return () => {
      active = false;
    };
  }, [locale, setDataSourceMode]);

  const effectiveRecords = useMemo(() => {
    if (dataSourceMode !== 'unknown') {
      return records;
    }
    return records.map((rec) => ({
      ...rec,
      sixGates: rec.sixGates.map((g) =>
        g.dimension === 'observable' || g.state !== 'passed'
          ? { ...g, state: 'unknown' as const }
          : g,
      ),
    }));
  }, [records, dataSourceMode]);

  const fp = useGovernanceFilteredPagination(effectiveRecords);

  const handleCopyUrgeSummary = async (
    slug: string,
    text: string,
  ): Promise<void> => {
    try {
      await navigator.clipboard.writeText(text);
    } catch {
      // Clipboard may be unavailable in headless environments.
    }
    setCopiedSlug(slug);
    window.setTimeout(() => {
      setCopiedSlug((prev) => (prev === slug ? null : prev));
    }, 2_500);
  };

  return (
    <div className="space-y-5">
      {/* Hero + Explicit Single-Ledger & Immediate-Revocation Declaration */}
      <HairlineCard elevated className="space-y-3 p-5 sm:p-6">
        <StatusBadge tone="primary">{dict.badge}</StatusBadge>
        <h1 className="text-2xl font-semibold tracking-tight text-on-surface sm:text-3xl">
          {dict.title}
        </h1>
        <p className="max-w-3xl text-xs leading-relaxed text-on-surface-muted sm:text-sm">
          {dict.subtitle}
        </p>
        <div className="rounded-md border border-border bg-surface-tint px-3.5 py-2.5 text-xs font-medium text-on-surface">
          {dict.ledgerDisclaimer}
        </div>
      </HairlineCard>

      {/* Shared 6-Asset × 10-Domain Filter Bar + UNKNOWN Recovery */}
      <GovernanceFilterBar
        locale={locale}
        query={fp.query}
        selectedAssetKind={fp.selectedAssetKind}
        selectedBizDomainId={fp.selectedBizDomainId}
        isWave2ClassSelected={fp.isWave2ClassSelected}
        showUnknownToggle
        onQueryChange={fp.setQuery}
        onToggleAssetKind={fp.toggleAssetKind}
        onBizDomainChange={fp.setBizDomainId}
        onResetAll={fp.resetAllFilters}
      />

      {/* Adopted Capability Cards with Expandable 7-Dimension Remediation */}
      {fp.pagedItems.length > 0 && (
        <div className="space-y-4">
          {fp.pagedItems.map((rec) => {
            const report = evaluateOwnedSevenGates(
              rec.slug,
              rec.nameZh,
              rec.nameEn,
              rec.sixGates,
            );
            const firstNonPassed =
              report.gates.find((g) => g.state !== 'passed')?.dimension ?? null;
            const activeExpandedDim =
              expandedGateMap[rec.slug] === undefined
                ? firstNonPassed
                : expandedGateMap[rec.slug];
            const activeGateObj = report.gates.find(
              (g) => g.dimension === activeExpandedDim,
            );

            return (
              <HairlineCard
                key={rec.slug}
                data-owned-card={rec.slug}
                className="space-y-4 p-5"
              >
                <div className="flex flex-wrap items-start justify-between gap-3">
                  <div>
                    <div className="flex flex-wrap items-center gap-2 text-xs">
                      <span className="rounded bg-surface-soft px-2.5 py-0.5 font-medium text-on-surface">
                        {locale === 'en'
                          ? rec.workspaceSlotEn
                          : rec.workspaceSlotZh}
                      </span>
                      <code className="rounded border border-border bg-surface px-2 py-0.5 font-mono text-[11px] text-on-surface-muted tabular-nums">
                        <Numeric value={rec.pinnedReleaseVersion} mono />
                      </code>
                    </div>
                    <h2 className="mt-2 text-base font-semibold text-on-surface sm:text-lg">
                      {locale === 'en' ? rec.nameEn : rec.nameZh}
                    </h2>
                    <p className="mt-1 text-xs leading-relaxed text-on-surface-muted">
                      {locale === 'en' ? rec.summaryEn : rec.summaryZh}
                    </p>
                  </div>

                  <StatusBadge
                    tone={report.isOverallAvailable ? 'success' : 'warning'}
                  >
                    {report.isOverallAvailable
                      ? dict.overallReadyBadge
                      : dict.overallBlockedBadge}
                  </StatusBadge>
                </div>

                {/* 7-Dimension Gate Pill Row */}
                <div className="space-y-2 border-t border-border pt-3">
                  <div className="text-[11px] text-on-surface-muted">
                    {dict.clickGateHint}
                  </div>
                  <div className="flex flex-wrap gap-1.5">
                    {report.gates.map((gate) => {
                      const isNonPassed = gate.state !== 'passed';
                      const isExpanded =
                        activeGateObj?.dimension === gate.dimension &&
                        isNonPassed;
                      const tone = gateTone(gate.state);
                      return (
                        <button
                          key={gate.dimension}
                          type="button"
                          disabled={!isNonPassed}
                          aria-expanded={isExpanded}
                          onClick={() =>
                            setExpandedGateMap((prev) => ({
                              ...prev,
                              [rec.slug]:
                                prev[rec.slug] === gate.dimension
                                  ? null
                                  : gate.dimension,
                            }))
                          }
                          className={`inline-flex min-h-[34px] items-center gap-1.5 rounded-full border px-3 py-1 text-xs font-medium tabular-nums spring-transition ${
                            isExpanded
                              ? 'border-primary bg-surface-tint text-primary-text'
                              : tone === 'success'
                                ? 'border-border bg-success-soft text-success'
                                : tone === 'error'
                                  ? 'border-error/40 bg-error-soft text-error hover:border-error'
                                  : tone === 'warning'
                                    ? 'border-warning/40 bg-warning-soft text-warning hover:border-warning'
                                    : 'border-border bg-surface-soft text-on-surface-muted hover:text-on-surface'
                          }`}
                        >
                          <Numeric value={gate.order} mono />
                          <span>
                            {locale === 'en' ? gate.labelEn : gate.labelZh}
                          </span>
                          <span className="font-mono text-[10px] opacity-80">
                            [{gate.state}]
                          </span>
                        </button>
                      );
                    })}
                  </div>
                </div>

                {/* Inline Three-Element Remediation Bar */}
                {activeGateObj?.remediation && (
                  <div
                    data-gate-remediation={activeGateObj.dimension}
                    className="grid grid-cols-1 gap-3 rounded-md border border-border bg-surface-soft p-4 text-xs md:grid-cols-3"
                  >
                    <div>
                      <div className="font-semibold text-on-surface">
                        {dict.remediationReasonLabel}
                      </div>
                      <p className="mt-1 leading-relaxed text-on-surface-muted">
                        {locale === 'en'
                          ? activeGateObj.remediation.plainReasonEn
                          : activeGateObj.remediation.plainReasonZh}
                      </p>
                    </div>

                    <div>
                      <div className="font-semibold text-on-surface">
                        {dict.remediationOwnerLabel}
                      </div>
                      <div className="mt-1.5">
                        <StatusBadge tone="primary">
                          {locale === 'en'
                            ? activeGateObj.remediation.ownerRoleLabelEn
                            : activeGateObj.remediation.ownerRoleLabelZh}
                        </StatusBadge>
                      </div>
                    </div>

                    <div className="flex flex-col justify-between gap-2">
                      <div className="font-semibold text-on-surface">
                        {dict.remediationActionLabel}
                      </div>
                      {activeGateObj.remediation.targetRoute ? (
                        <Link
                          href={localizeHref(
                            activeGateObj.remediation.targetRoute,
                            locale,
                          )}
                          className="inline-flex min-h-[38px] items-center justify-center rounded-full bg-primary px-4 text-xs font-medium text-on-primary hover:bg-primary-hover"
                        >
                          {locale === 'en'
                            ? activeGateObj.remediation.actionLabelEn
                            : activeGateObj.remediation.actionLabelZh}{' '}
                          →
                        </Link>
                      ) : (
                        <button
                          type="button"
                          onClick={() =>
                            void handleCopyUrgeSummary(
                              rec.slug,
                              (locale === 'en'
                                ? activeGateObj.remediation?.urgeSummaryEn
                                : activeGateObj.remediation?.urgeSummaryZh) ??
                                '',
                            )
                          }
                          className="inline-flex min-h-[38px] items-center justify-center rounded-full bg-primary px-4 text-xs font-medium text-on-primary hover:bg-primary-hover"
                        >
                          {copiedSlug === rec.slug
                            ? dict.copiedToast
                            : locale === 'en'
                              ? activeGateObj.remediation.actionLabelEn
                              : activeGateObj.remediation.actionLabelZh}
                        </button>
                      )}
                    </div>
                  </div>
                )}
              </HairlineCard>
            );
          })}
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
