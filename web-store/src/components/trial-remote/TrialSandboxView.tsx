'use client';

import React, { Suspense, useEffect, useMemo, useState } from 'react';
import Link from 'next/link';
import { useSearchParams } from 'next/navigation';
import { storeFetchJson } from '@/lib/api-client';
import {
  evaluateDualGateStatus,
  WAVE1_CATALOG_ITEMS,
  WAVE2_CATALOG_ITEMS,
} from '@/lib/catalog-data';
import { localizeHref, pickLocale, type Locale } from '@/lib/i18n';
import {
  SANDBOX_ISOLATION_PRINCIPLES,
  SYNTHETIC_TRIAL_SAMPLES,
  type SyntheticTrialSampleDto,
  type SyntheticTrialVerdictRow,
} from '@/lib/runtime-console-data';
import { TRIAL_REMOTE_MESSAGES } from '@/locales/trial-remote.messages';
import { TrialRemoteSubNav } from '@/components/shell/SubNavBars';
import { ThumbZoneActionBar } from '@/components/shell/ThumbZoneActionBar';
import { CreditsAmount, Numeric } from '@/components/ui/Numeric';
import {
  HairlineCard,
  SegmentedControl,
  StatusBadge,
} from '@/components/ui/Primitives';

type VerdictFilterKey = 'all' | 'non_compliant' | 'compliant' | 'honest_retained';

function TrialSlugQuerySync({
  onSlug,
}: {
  readonly onSlug: (slug: string) => void;
}): null {
  const searchParams = useSearchParams();
  const requestedSlug = searchParams.get('slug') ?? '';

  useEffect(() => {
    if (requestedSlug) {
      onSlug(requestedSlug);
    }
  }, [onSlug, requestedSlug]);

  return null;
}

export function TrialSandboxView({
  locale,
}: {
  readonly locale: Locale;
}): React.JSX.Element {
  const dict = pickLocale(TRIAL_REMOTE_MESSAGES, locale).trial;

  const [activeInstanceId, setActiveInstanceId] = useState<
    SyntheticTrialSampleDto['instanceId']
  >(SYNTHETIC_TRIAL_SAMPLES[0]!.instanceId);
  const [verdictFilter, setVerdictFilter] = useState<VerdictFilterKey>('all');
  const [liveSampleReady, setLiveSampleReady] = useState<boolean>(false);
  const [signedUpSlugs, setSignedUpSlugs] = useState<Record<string, boolean>>({});
  const [liveRunnableSlugs, setLiveRunnableSlugs] = useState<
    Record<string, boolean>
  >({});

  const handleRequestedSlug = React.useCallback((slug: string) => {
    const matched = SYNTHETIC_TRIAL_SAMPLES.find((s) => s.workflowSlug === slug);
    if (matched) {
      setActiveInstanceId(matched.instanceId);
    }
  }, []);

  const activeSample = useMemo(
    () =>
      SYNTHETIC_TRIAL_SAMPLES.find((s) => s.instanceId === activeInstanceId) ??
      SYNTHETIC_TRIAL_SAMPLES[0]!,
    [activeInstanceId],
  );

  useEffect(() => {
    let cancelled = false;
    async function probeSandboxAndWorkflows(): Promise<void> {
      try {
        await storeFetchJson<unknown>(
          `/api/store/v1/trials/synthetic?slug=${encodeURIComponent(activeSample.workflowSlug)}&instance=${encodeURIComponent(activeSample.instanceId)}&lang=${locale}`,
          { method: 'GET', timeoutMs: 3_500 },
        );
        if (!cancelled) {
          setLiveSampleReady(true);
        }
      } catch {
        if (!cancelled) {
          setLiveSampleReady(false);
        }
      }

      try {
        const wfResp = await storeFetchJson<{
          readonly workflows?: readonly {
            readonly slug?: string;
            readonly runnable?: boolean;
          }[];
        }>('/api/store/workflows', { method: 'GET', timeoutMs: 3_500 });
        if (!cancelled && Array.isArray(wfResp?.workflows)) {
          const map: Record<string, boolean> = {};
          for (const wf of wfResp.workflows) {
            if (wf.slug) {
              map[wf.slug] = Boolean(wf.runnable);
            }
          }
          setLiveRunnableSlugs(map);
        }
      } catch {
        // Keep deterministic Wave 1 baseline gates when offline.
      }
    }
    void probeSandboxAndWorkflows();
    return () => {
      cancelled = true;
    };
  }, [activeSample.instanceId, activeSample.workflowSlug, locale]);

  const filteredRows: readonly SyntheticTrialVerdictRow[] = useMemo(() => {
    if (verdictFilter === 'all') {
      return activeSample.rows;
    }
    return activeSample.rows.filter((r) => r.verdict === verdictFilter);
  }, [activeSample.rows, verdictFilter]);

  async function handleDemandSignup(workflowSlug: string): Promise<void> {
    setSignedUpSlugs((prev) => ({ ...prev, [workflowSlug]: true }));
    try {
      await storeFetchJson('/api/store/signups', {
        method: 'POST',
        body: { workflow: workflowSlug, notify: true },
        timeoutMs: 4_000,
      });
    } catch {
      // Optimistic local state retained for offline preview; user guided to notification prefs.
    }
  }

  const profileNotifyHref =
    locale === 'en'
      ? '/pages/profile-en.html#notifications'
      : '/pages/profile.html#notifications';

  return (
    <div className="space-y-8 pb-20 md:pb-8">
      <Suspense fallback={null}>
        <TrialSlugQuerySync onSlug={handleRequestedSlug} />
      </Suspense>
      <TrialRemoteSubNav locale={locale} />

      {/* Hero & 3 Sandbox Isolation Principles */}
      <HairlineCard elevated className="p-6 sm:p-8">
        <div className="flex flex-wrap items-center justify-between gap-2">
          <StatusBadge tone="primary">{dict.badge}</StatusBadge>
          <StatusBadge tone={liveSampleReady ? 'success' : 'neutral'}>
            {liveSampleReady ? dict.sampleLiveTag : dict.sampleFallbackTag}
          </StatusBadge>
        </div>
        <h1 className="mt-3 text-2xl font-semibold tracking-tight text-on-surface sm:text-3xl">
          {dict.title}
        </h1>
        <p className="mt-2 max-w-3xl text-sm leading-relaxed text-on-surface-muted sm:text-base">
          {dict.subtitle}
        </p>

        <div className="mt-6">
          <h2 className="text-xs font-semibold uppercase tracking-wider text-on-surface-muted">
            {dict.sandboxSectionTitle}
          </h2>
          <div className="mt-3 grid grid-cols-1 gap-3 md:grid-cols-3">
            {SANDBOX_ISOLATION_PRINCIPLES.map((p) => (
              <div
                key={p.key}
                className="rounded-md border border-border bg-surface-soft p-4"
              >
                <div className="text-sm font-semibold text-on-surface">
                  {locale === 'en' ? p.titleEn : p.titleZh}
                </div>
                <p className="mt-1.5 text-xs leading-relaxed text-on-surface-muted">
                  {locale === 'en' ? p.descEn : p.descZh}
                </p>
              </div>
            ))}
          </div>
        </div>
      </HairlineCard>

      {/* Provenance-Graded Synthetic Sample Interactive Player */}
      <HairlineCard className="p-6 sm:p-8">
        <div className="flex flex-col justify-between gap-4 border-b border-border pb-5 lg:flex-row lg:items-center">
          <div>
            <div className="flex flex-wrap items-center gap-2">
              <StatusBadge tone="primary">
                {locale === 'en'
                  ? activeSample.provenanceBadgeEn
                  : activeSample.provenanceBadgeZh}
              </StatusBadge>
              <Numeric
                mono
                value={activeSample.instanceId}
                className="text-xs text-on-surface-muted"
              />
            </div>
            <h2 className="mt-2 text-lg font-semibold text-on-surface sm:text-xl">
              {dict.samplePickerTitle}
            </h2>
          </div>

          <div className="flex flex-wrap gap-2">
            {SYNTHETIC_TRIAL_SAMPLES.map((sample) => {
              const selected = sample.instanceId === activeSample.instanceId;
              return (
                <button
                  key={sample.instanceId}
                  type="button"
                  onClick={() => {
                    setActiveInstanceId(sample.instanceId);
                    setVerdictFilter('all');
                  }}
                  className={`min-h-[40px] rounded-full border px-4 py-1.5 text-xs font-medium spring-transition sm:text-sm ${
                    selected
                      ? 'border-primary bg-primary text-on-primary'
                      : 'border-border bg-surface text-on-surface hover:bg-surface-soft'
                  }`}
                >
                  {locale === 'en'
                    ? sample.workflowNameEn
                    : sample.workflowNameZh}
                </button>
              );
            })}
          </div>
        </div>

        <div className="mt-5 grid grid-cols-1 gap-3 sm:grid-cols-3">
          <div className="rounded-md border border-border bg-surface-soft p-3.5">
            <div className="text-xs text-on-surface-muted">
              {dict.marketChannelLabel}
            </div>
            <div className="mt-1 text-xs font-medium text-on-surface sm:text-sm">
              {locale === 'en'
                ? activeSample.marketChannelEn
                : activeSample.marketChannelZh}
            </div>
          </div>
          <div className="rounded-md border border-border bg-surface-soft p-3.5">
            <div className="text-xs text-on-surface-muted">
              {dict.inputSummaryLabel}
            </div>
            <div className="mt-1 text-xs font-medium text-on-surface sm:text-sm">
              {locale === 'en'
                ? activeSample.inputSummaryEn
                : activeSample.inputSummaryZh}
            </div>
          </div>
          <div className="rounded-md border border-border bg-surface-tint p-3.5">
            <div className="text-xs text-primary-text">
              {dict.settlementSimLabel}
            </div>
            <div className="mt-1 text-xs font-semibold text-on-surface sm:text-sm">
              {dict.settlementSimValue}
            </div>
          </div>
        </div>

        <div className="mt-5 flex flex-wrap items-center justify-between gap-3">
          <SegmentedControl
            ariaLabel={dict.samplePickerTitle}
            activeKey={verdictFilter}
            onSelect={(k) => setVerdictFilter(k as VerdictFilterKey)}
            options={[
              { key: 'all', label: dict.verdictFilterAll },
              { key: 'non_compliant', label: dict.verdictNonCompliant },
              { key: 'compliant', label: dict.verdictCompliant },
              { key: 'honest_retained', label: dict.verdictHonestRetained },
            ]}
          />

          <div className="flex flex-wrap items-center gap-2">
            <Link
              href={localizeHref(
                `/detail/${activeSample.workflowSlug}/`,
                locale,
              )}
              className="inline-flex min-h-[40px] items-center rounded-full border border-border bg-surface px-4 text-xs font-medium text-on-surface hover:bg-surface-soft"
            >
              {dict.viewSpecCta}
            </Link>
            <Link
              href={localizeHref(
                `/run/?workflow=${encodeURIComponent(activeSample.workflowSlug)}`,
                locale,
              )}
              className="inline-flex min-h-[40px] items-center rounded-full bg-primary px-4 text-xs font-medium text-on-primary hover:bg-primary-hover"
            >
              {dict.launchRealRunCta}
            </Link>
          </div>
        </div>

        {/* Verdict Rows */}
        <div className="mt-5 space-y-3">
          {filteredRows.map((row) => {
            const badgeTone =
              row.verdict === 'non_compliant'
                ? 'error'
                : row.verdict === 'compliant'
                  ? 'success'
                  : 'warning';
            const badgeLabel =
              row.verdict === 'non_compliant'
                ? dict.verdictNonCompliant
                : row.verdict === 'compliant'
                  ? dict.verdictCompliant
                  : dict.verdictHonestRetained;
            return (
              <div
                key={row.unitId}
                className="rounded-md border border-border bg-surface p-4"
              >
                <div className="flex flex-wrap items-center justify-between gap-2">
                  <div className="flex flex-wrap items-center gap-2">
                    <Numeric
                      mono
                      value={row.unitId}
                      className="text-xs font-semibold text-on-surface-muted"
                    />
                    <span className="text-sm font-semibold text-on-surface">
                      {locale === 'en' ? row.assetLabelEn : row.assetLabelZh}
                    </span>
                    <span className="text-xs text-on-surface-muted">
                      · {locale === 'en' ? row.ruleDomainEn : row.ruleDomainZh}
                    </span>
                  </div>
                  <div className="flex items-center gap-2">
                    <StatusBadge tone={badgeTone}>{badgeLabel}</StatusBadge>
                    <CreditsAmount
                      amount={row.simulatedCredits}
                      className="text-xs text-on-surface-muted"
                    />
                  </div>
                </div>
                <p className="mt-2 text-xs leading-relaxed text-on-surface sm:text-sm">
                  {locale === 'en' ? row.findingEn : row.findingZh}
                </p>
                <div className="mt-2 rounded bg-surface-soft px-3 py-2 text-xs text-on-surface-muted">
                  <span className="font-semibold text-on-surface">
                    {dict.remediationLabel}：
                  </span>
                  {locale === 'en' ? row.remediationEn : row.remediationZh}
                </div>
              </div>
            );
          })}
        </div>
      </HairlineCard>

      {/* Wave 1 Workflows Readiness & Preparing Notification Sign-Up */}
      <section className="space-y-4">
        <div>
          <h2 className="text-lg font-semibold text-on-surface sm:text-xl">
            {dict.wave1SectionTitle}
          </h2>
          <p className="mt-1 text-xs text-on-surface-muted sm:text-sm">
            {dict.wave1Subtitle}
          </p>
        </div>

        <div className="grid grid-cols-1 gap-4 md:grid-cols-2">
          {WAVE1_CATALOG_ITEMS.map((item) => {
            const effectiveRuntimeGate =
              liveRunnableSlugs[item.slug] === true
                ? 'runnable'
                : item.runtime_gate_state;
            const gate = evaluateDualGateStatus(
              item.declared_supply_state,
              effectiveRuntimeGate,
            );
            const isSignedUp = Boolean(signedUpSlugs[item.slug]);

            return (
              <HairlineCard
                key={item.slug}
                className="flex flex-col justify-between p-5"
              >
                <div>
                  <div className="flex flex-wrap items-center justify-between gap-2">
                    <h3 className="text-base font-semibold text-on-surface">
                      {locale === 'en' ? item.name_en : item.name_zh}
                    </h3>
                    <StatusBadge
                      tone={
                        gate.badgeTone === 'success'
                          ? 'success'
                          : gate.badgeTone === 'warning'
                            ? 'warning'
                            : 'neutral'
                      }
                    >
                      {locale === 'en' ? gate.labelEn : gate.labelZh}
                    </StatusBadge>
                  </div>
                  <p className="mt-2 text-xs leading-relaxed text-on-surface-muted sm:text-sm">
                    {locale === 'en' ? item.summary_en : item.summary_zh}
                  </p>
                </div>

                <div className="mt-4 space-y-2.5 border-t border-border pt-3.5">
                  {gate.isLiveRunnable ? (
                    <div className="flex flex-wrap items-center justify-between gap-2">
                      <CreditsAmount
                        amount={item.pricing.unit_price_credits}
                        suffix={
                          locale === 'en'
                            ? `/ ${item.pricing.unit_label_en}`
                            : `/ ${item.pricing.unit_label_zh}`
                        }
                        className="text-xs text-on-surface-muted"
                      />
                      <Link
                        href={localizeHref(
                          `/run/?workflow=${encodeURIComponent(item.slug)}`,
                          locale,
                        )}
                        className="inline-flex min-h-[38px] items-center rounded-full bg-primary px-4 text-xs font-medium text-on-primary hover:bg-primary-hover"
                      >
                        {dict.launchRealRunCta}
                      </Link>
                    </div>
                  ) : (
                    <div className="space-y-2">
                      <div className="flex flex-wrap items-center justify-between gap-2">
                        <button
                          type="button"
                          onClick={() => void handleDemandSignup(item.slug)}
                          disabled={isSignedUp}
                          className={`inline-flex min-h-[38px] items-center rounded-full border px-4 text-xs font-medium spring-transition ${
                            isSignedUp
                              ? 'border-border bg-surface-soft text-success'
                              : 'border-primary bg-surface-tint text-primary-text hover:bg-primary hover:text-on-primary'
                          }`}
                        >
                          {isSignedUp ? dict.signupDone : dict.signupButton}
                        </button>
                        <Link
                          href={localizeHref(`/detail/${item.slug}/`, locale)}
                          className="text-xs font-medium text-primary-text hover:underline"
                        >
                          {dict.viewSpecCta}
                        </Link>
                      </div>
                      <p className="text-xs text-on-surface-muted">
                        {dict.notifyGuidePrefix}{' '}
                        <a
                          href={profileNotifyHref}
                          className="font-medium text-primary-text underline"
                        >
                          {dict.notifyGuideLink}
                        </a>
                      </p>
                    </div>
                  )}
                </div>
              </HairlineCard>
            );
          })}
        </div>
      </section>

      {/* Wave 2 Non-Workflow 5 Asset Classes Explicit Supply Gaps */}
      <section className="space-y-4">
        <div>
          <h2 className="text-lg font-semibold text-on-surface sm:text-xl">
            {dict.wave2SectionTitle}
          </h2>
          <p className="mt-1 text-xs text-on-surface-muted sm:text-sm">
            {dict.wave2Subtitle}
          </p>
        </div>

        <div className="grid grid-cols-1 gap-4 md:grid-cols-2 lg:grid-cols-3">
          {WAVE2_CATALOG_ITEMS.map((item) => {
            const gapHref = localizeHref(
              `/gap/?asset_kind=${encodeURIComponent(item.asset_kind)}&biz_domain=${item.biz_domain_id}&q=${encodeURIComponent(locale === 'en' ? item.name_en : item.name_zh)}`,
              locale,
            );
            return (
              <HairlineCard
                key={item.slug}
                className="flex flex-col justify-between p-5"
              >
                <div>
                  <div className="flex items-center justify-between gap-2">
                    <StatusBadge tone="neutral">
                      {locale === 'en' ? 'Wave 2 Supply Gap' : '波 2 待供给缺口'}
                    </StatusBadge>
                    <Numeric
                      value={item.versions.capability_standard_version}
                      mono
                      className="text-xs text-on-surface-muted"
                    />
                  </div>
                  <h3 className="mt-2.5 text-sm font-semibold text-on-surface sm:text-base">
                    {locale === 'en' ? item.name_en : item.name_zh}
                  </h3>
                  <p className="mt-1.5 text-xs leading-relaxed text-on-surface-muted">
                    {locale === 'en' ? item.summary_en : item.summary_zh}
                  </p>
                </div>
                <div className="mt-4 pt-3 border-t border-border">
                  <Link
                    href={gapHref}
                    className="inline-flex min-h-[38px] items-center rounded-full border border-border bg-surface-soft px-3.5 text-xs font-medium text-primary-text hover:bg-surface-tint"
                  >
                    {dict.wave2GapCta}
                  </Link>
                </div>
              </HairlineCard>
            );
          })}
        </div>
      </section>

      <ThumbZoneActionBar
        summaryLabel={dict.mobileBarSummary}
        primaryLabel={dict.mobileBarPrimary}
        primaryHref={localizeHref(
          `/run/?workflow=${encodeURIComponent(activeSample.workflowSlug)}`,
          locale,
        )}
        secondaryLabel={dict.mobileBarSecondary}
        secondaryHref={localizeHref('/remote/', locale)}
      />
    </div>
  );
}
