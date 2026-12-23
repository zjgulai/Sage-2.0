'use client';

import React, { useEffect } from 'react';
import Link from 'next/link';
import {
  evaluateVersionUpdateDecision,
  type VersionTrackStrategy,
} from '@/lib/governance-engine';
import { localizeHref, pickLocale, type Locale } from '@/lib/i18n';
import { GOVERNANCE_MESSAGES } from '@/locales/governance.messages';
import {
  GovernanceEmptyOrPaginationFooter,
  GovernanceFilterBar,
  useGovernanceFilteredPagination,
} from '@/components/governance/GovernanceFilterShell';
import { Numeric } from '@/components/ui/Numeric';
import {
  HairlineCard,
  SegmentedControl,
  StatusBadge,
} from '@/components/ui/Primitives';
import { useGovernanceCenterStore } from '@/stores/useGovernanceCenterStore';

export function VersionUpdateView({
  locale,
}: {
  readonly locale: Locale;
}): React.JSX.Element {
  const dict = pickLocale(GOVERNANCE_MESSAGES, locale).version;

  const records = useGovernanceCenterStore((s) => s.versionRecords);
  const versionsLoading = useGovernanceCenterStore((s) => s.versionsLoading);
  const versionsError = useGovernanceCenterStore((s) => s.versionsError);
  const strategiesBySlug = useGovernanceCenterStore((s) => s.strategiesBySlug);
  const pinnedSlugs = useGovernanceCenterStore((s) => s.pinnedSlugs);
  const switchedVersionsBySlug = useGovernanceCenterStore(
    (s) => s.switchedVersionsBySlug,
  );
  const versionActionPending = useGovernanceCenterStore(
    (s) => s.versionActionPending,
  );
  const versionActionError = useGovernanceCenterStore(
    (s) => s.versionActionError,
  );
  const versionUpgradeRoute = useGovernanceCenterStore(
    (s) => s.versionUpgradeRoute,
  );
  const loadVersions = useGovernanceCenterStore((s) => s.loadVersions);
  const setVersionStrategy = useGovernanceCenterStore(
    (s) => s.setVersionStrategy,
  );
  const switchVersion = useGovernanceCenterStore((s) => s.switchVersion);
  const togglePinVersion = useGovernanceCenterStore(
    (s) => s.togglePinVersion,
  );

  useEffect(() => {
    void loadVersions(locale === 'en' ? 'en' : 'zh');
  }, [locale, loadVersions]);

  const fp = useGovernanceFilteredPagination(records);

  const handleCompatibleSwitch = async (
    rec: (typeof records)[number],
    strategy: VersionTrackStrategy,
  ): Promise<void> => {
    const evalRes = evaluateVersionUpdateDecision({
      slug: rec.slug,
      currentReleaseVersion: rec.currentReleaseVersion,
      targetReleaseVersion: rec.latestReleaseVersion,
      activePlanCode: rec.activePlanCode,
      strategy,
      diff: rec.diff,
      locale,
    });
    if (!evalRes.canDirectSwitch) {
      return;
    }
    await switchVersion(rec.slug, rec.latestReleaseVersion, strategy);
  };

  return (
    <div className="space-y-5">
      {/* Hero + Wave 2 Three Version Freeze Principles */}
      <HairlineCard elevated className="space-y-3 p-5 sm:p-6">
        <StatusBadge tone="primary">{dict.badge}</StatusBadge>
        <h1 className="text-2xl font-semibold tracking-tight text-on-surface sm:text-3xl">
          {dict.title}
        </h1>
        <p className="max-w-3xl text-xs leading-relaxed text-on-surface-muted sm:text-sm">
          {dict.subtitle}
        </p>

        <div className="rounded-md border border-border bg-surface-soft p-3.5 text-xs">
          <div className="font-semibold text-on-surface">
            {dict.wave2FreezeTitle}
          </div>
          <ul className="mt-1.5 space-y-1 text-on-surface-muted">
            {dict.wave2FreezeRules.map((rule) => (
              <li key={rule}>{rule}</li>
            ))}
          </ul>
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

      {versionsLoading && records.length === 0 && (
        <HairlineCard className="p-5 text-center text-xs text-on-surface-muted sm:text-sm">
          {locale === 'en'
            ? 'Loading version governance records…'
            : '正在加载版本治理记录…'}
        </HairlineCard>
      )}
      {versionsError && (
        <div
          role="alert"
          className="rounded-md border border-error/40 bg-error-soft px-4 py-2.5 text-xs font-medium text-error"
        >
          {versionsError}
        </div>
      )}
      {versionActionError && (
        <div
          role="alert"
          className="rounded-md border border-error/40 bg-error-soft px-4 py-2.5 text-xs font-medium text-error"
        >
          {versionActionError}
        </div>
      )}
      {versionUpgradeRoute && (
        <div className="rounded-md border border-warning/50 bg-warning-soft px-4 py-2.5 text-xs font-medium text-warning">
          <Link href={localizeHref(versionUpgradeRoute, locale)} className="underline">
            {locale === 'en'
              ? 'Upgrade Access Plan required →'
              : '前往签发升级接入计划 →'}
          </Link>
        </div>
      )}

      {/* Version & 4D Diff Cards */}
      {fp.pagedItems.length > 0 && (
        <div className="space-y-4">
          {fp.pagedItems.map((rec) => {
            const activeStrategy: VersionTrackStrategy =
              strategiesBySlug[rec.slug] ?? rec.defaultStrategy;
            const isPinned =
              pinnedSlugs.includes(rec.slug) ||
              activeStrategy === 'INDEPENDENT';
            const switchedTo = switchedVersionsBySlug[rec.slug];

            const evalDecision = evaluateVersionUpdateDecision({
              slug: rec.slug,
              currentReleaseVersion: switchedTo ?? rec.currentReleaseVersion,
              targetReleaseVersion: rec.latestReleaseVersion,
              activePlanCode: rec.activePlanCode,
              strategy: activeStrategy,
              diff: rec.diff,
              locale,
            });

            return (
              <HairlineCard
                key={rec.slug}
                data-version-card={rec.slug}
                className="space-y-4 p-5 sm:p-6"
              >
                <div className="flex flex-wrap items-center justify-between gap-3">
                  <div>
                    <h2 className="text-base font-semibold text-on-surface sm:text-lg">
                      {locale === 'en' ? rec.nameEn : rec.nameZh}
                    </h2>
                    <div className="mt-0.5 font-mono text-xs text-on-surface-muted tabular-nums">
                      Plan: {rec.activePlanCode}
                    </div>
                  </div>

                  <SegmentedControl
                    ariaLabel={dict.strategyLabel}
                    activeKey={activeStrategy}
                    onSelect={(key) =>
                      setVersionStrategy(rec.slug, key as VersionTrackStrategy)
                    }
                    options={[
                      { key: 'FOLLOW', label: dict.strategies.FOLLOW },
                      { key: 'EXTEND', label: dict.strategies.EXTEND },
                      { key: 'INDEPENDENT', label: dict.strategies.INDEPENDENT },
                    ]}
                  />
                </div>

                {/* Three-Tier Version Separation */}
                <div className="grid grid-cols-1 gap-3 sm:grid-cols-3">
                  <div className="rounded-md border border-border bg-surface-soft px-3.5 py-2.5 text-xs">
                    <div className="text-on-surface-muted">
                      {dict.tierStandard}
                    </div>
                    <div className="mt-1 font-mono font-semibold text-on-surface tabular-nums">
                      <Numeric value={rec.capabilityStandardVersion} mono />
                    </div>
                  </div>

                  <div className="rounded-md border border-border bg-surface-soft px-3.5 py-2.5 text-xs">
                    <div className="text-on-surface-muted">
                      {dict.tierRelease}
                    </div>
                    <div className="mt-1 font-mono font-semibold text-primary-text tabular-nums">
                      <Numeric
                        value={switchedTo ?? rec.currentReleaseVersion}
                        mono
                      />{' '}
                      → <Numeric value={rec.latestReleaseVersion} mono />
                    </div>
                  </div>

                  <div className="rounded-md border border-border bg-surface-soft px-3.5 py-2.5 text-xs">
                    <div className="text-on-surface-muted">
                      {dict.tierEngine}
                    </div>
                    <div className="mt-1 font-mono font-semibold text-on-surface tabular-nums">
                      <Numeric value={rec.engineInterfaceVersion} mono />
                    </div>
                  </div>
                </div>

                {/* Four-Dimension Structured Substantive Diff */}
                <div className="space-y-2">
                  <h3 className="text-xs font-semibold text-on-surface">
                    {dict.diffHeading}
                  </h3>
                  <div className="grid grid-cols-1 gap-3 md:grid-cols-2">
                    <div className="rounded-md border border-border bg-surface-soft p-3.5 text-xs">
                      <div className="font-semibold text-on-surface">
                        {dict.diffIo}
                      </div>
                      <p className="mt-1 leading-relaxed text-on-surface-muted">
                        {locale === 'en'
                          ? rec.diff.ioContractEn
                          : rec.diff.ioContractZh}
                      </p>
                    </div>

                    <div className="rounded-md border border-border bg-surface-soft p-3.5 text-xs">
                      <div className="font-semibold text-on-surface">
                        {dict.diffHalfLife}
                      </div>
                      <p className="mt-1 leading-relaxed text-on-surface-muted">
                        {locale === 'en'
                          ? rec.diff.knowledgeHalfLifeEn
                          : rec.diff.knowledgeHalfLifeZh}
                      </p>
                    </div>

                    <div
                      className={`rounded-md border p-3.5 text-xs ${
                        rec.diff.hasPrivilegeEscalation
                          ? 'border-warning/50 bg-warning-soft text-warning'
                          : 'border-border bg-surface-soft text-on-surface'
                      }`}
                    >
                      <div className="font-semibold">{dict.diffPrivilege}</div>
                      <p className="mt-1 leading-relaxed">
                        {locale === 'en'
                          ? rec.diff.privilegeScopeEn
                          : rec.diff.privilegeScopeZh}
                      </p>
                    </div>

                    <div className="rounded-md border border-border bg-surface-soft p-3.5 text-xs">
                      <div className="font-semibold text-on-surface">
                        {dict.diffMetering}
                      </div>
                      <p className="mt-1 leading-relaxed text-on-surface-muted">
                        {locale === 'en'
                          ? rec.diff.meteringRuleEn
                          : rec.diff.meteringRuleZh}
                      </p>
                    </div>
                  </div>
                </div>

                {/* Escalation Hard Blocker Banner */}
                {rec.diff.hasPrivilegeEscalation && (
                  <div
                    role="alert"
                    className="rounded-md border border-error/40 bg-error-soft px-4 py-2.5 text-xs font-medium text-error"
                  >
                    {dict.escalationBlockedBanner}
                  </div>
                )}

                {/* Action Bar */}
                <div className="space-y-2 border-t border-border pt-3">
                  <div className="flex flex-wrap items-center justify-between gap-3">
                    <div className="flex flex-wrap items-center gap-2.5">
                      {evalDecision.blockedCode ===
                        'REQUIRES_UPGRADE_ACCESS_PLAN' &&
                      evalDecision.upgradeAccessHref ? (
                        <Link
                          href={evalDecision.upgradeAccessHref}
                          className="inline-flex min-h-[42px] items-center rounded-full bg-primary px-5 text-xs font-medium text-on-primary hover:bg-primary-hover"
                        >
                          {dict.upgradePlanCta}
                        </Link>
                      ) : switchedTo === rec.latestReleaseVersion ? (
                        <StatusBadge tone="success">
                          {dict.switchedBadge} ({switchedTo})
                        </StatusBadge>
                      ) : (
                        <button
                          type="button"
                          disabled={
                            !evalDecision.canDirectSwitch ||
                            isPinned ||
                            versionActionPending
                          }
                          onClick={() =>
                            void handleCompatibleSwitch(rec, activeStrategy)
                          }
                          className="inline-flex min-h-[42px] items-center rounded-full bg-primary px-5 text-xs font-medium text-on-primary hover:bg-primary-hover disabled:cursor-not-allowed disabled:opacity-45"
                        >
                          {dict.directSwitchBtn}
                        </button>
                      )}

                      <button
                        type="button"
                        aria-pressed={isPinned}
                        disabled={versionActionPending}
                        onClick={() => void togglePinVersion(rec.slug)}
                        className={`inline-flex min-h-[42px] items-center rounded-full border px-4 text-xs font-medium spring-transition disabled:opacity-45 ${
                          isPinned
                            ? 'border-primary bg-surface-tint text-primary-text'
                            : 'border-border bg-surface text-on-surface hover:bg-surface-soft'
                        }`}
                      >
                        {isPinned ? dict.pinnedBadge : dict.pinBtn}
                      </button>
                    </div>
                  </div>

                  <p className="text-[11px] text-on-surface-muted">
                    {dict.pinDisclaimer}
                  </p>
                </div>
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
