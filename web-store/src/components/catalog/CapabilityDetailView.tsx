'use client';

import React, { Suspense, useState } from 'react';
import Link from 'next/link';
import { useSearchParams } from 'next/navigation';
import { storeFetchJson } from '@/lib/api-client';
import {
  evaluateDualGateStatus,
  resolveFullCatalogAsset,
  SYNTHETIC_CATALOG_ITEMS,
  type BenchmarkVerdictFilter,
  type CatalogAssetDto,
} from '@/lib/catalog-data';
import { formatCreditsText } from '@/lib/formatters';
import { localizeHref, pickLocale, type Locale } from '@/lib/i18n';
import { useLiveCatalogAsset } from '@/hooks/useLiveCatalogAsset';
import { describeStoreError } from '@/lib/store-http';
import { PRE_RENDERED_DETAIL_SLUGS, type AssetKind } from '@/lib/static-slugs';
import { SIX_ASSET_CLASSES } from '@/lib/taxonomy-data';
import { DISCOVER_MESSAGES } from '@/locales/discover.messages';
import { DualGateBadge } from '@/components/catalog/CapabilityCard';
import { StickyCompareDock } from '@/components/catalog/StickyCompareDock';
import { ThumbZoneActionBar } from '@/components/shell/ThumbZoneActionBar';
import { CreditsAmount, Numeric } from '@/components/ui/Numeric';
import {
  HairlineCard,
  SegmentedControl,
  StatusBadge,
} from '@/components/ui/Primitives';
import { useCompareDockStore } from '@/stores/useCompareDockStore';
import { useSessionAccountStore } from '@/stores/useSessionAccountStore';

const PRE_RENDERED_SLUG_SET = new Set<string>(PRE_RENDERED_DETAIL_SLUGS);

const ALLOWED_ASSET_KINDS = new Set<string>([
  'workflow',
  'workbench',
  'skill',
  'knowledge_base',
  'extension_package',
  'tool_service',
]);

function DeliverableAnatomyCard({
  locale,
  item,
}: {
  readonly locale: Locale;
  readonly item: CatalogAssetDto;
}): React.JSX.Element {
  const dict = pickLocale(DISCOVER_MESSAGES, locale).detail;
  const [filter, setFilter] = useState<BenchmarkVerdictFilter>('all');

  const visibleBenchmarks = item.deliverable_anatomy.benchmark_states.filter(
    (bm) => (filter === 'all' ? true : bm.verdict_state === filter),
  );

  return (
    <HairlineCard data-deliverable-anatomy="true" className="space-y-4 p-5 sm:p-6">
      <div className="flex flex-wrap items-center justify-between gap-2">
        <div>
          <h2 className="text-base font-semibold text-on-surface">
            {dict.anatomyTitle}
          </h2>
          <p className="mt-0.5 text-xs text-on-surface-muted">
            {dict.anatomyHonestHoldHint}
          </p>
        </div>
        <div className="flex flex-wrap items-center gap-2">
          <StatusBadge tone="primary">{dict.anatomyProvenanceBadge}</StatusBadge>
          <code className="rounded border border-border bg-surface-soft px-2 py-0.5 font-mono text-xs text-on-surface-muted tabular-nums">
            {item.deliverable_anatomy.fixture_ref}
          </code>
        </div>
      </div>

      {/* 4-Way Verdict Filter Tabs: 全部 | 不符合 | 符合 | 无法判断·诚实保留 */}
      <SegmentedControl
        ariaLabel={dict.anatomyTitle}
        activeKey={filter}
        onSelect={(key) => setFilter(key as BenchmarkVerdictFilter)}
        options={[
          { key: 'all', label: dict.anatomyFilters.all },
          {
            key: 'non_compliant_with_clause',
            label: dict.anatomyFilters.non_compliant_with_clause,
          },
          { key: 'compliant', label: dict.anatomyFilters.compliant },
          {
            key: 'cannot_judge_missing_input',
            label: dict.anatomyFilters.cannot_judge_missing_input,
          },
        ]}
      />

      <div className="grid grid-cols-1 gap-3 md:grid-cols-3">
        {visibleBenchmarks.map((bm) => {
          const tone =
            bm.verdict_state === 'compliant'
              ? 'success'
              : bm.verdict_state === 'non_compliant_with_clause'
                ? 'error'
                : 'warning';
          return (
            <div
              key={`${bm.verdict_state}-${bm.clause_code}`}
              className="flex flex-col justify-between rounded-md border border-border bg-surface-soft p-4"
            >
              <div className="space-y-2">
                <div className="flex items-center justify-between gap-2">
                  <StatusBadge tone={tone}>
                    {locale === 'en' ? bm.badge_label_en : bm.badge_label_zh}
                  </StatusBadge>
                  <code className="font-mono text-[11px] text-on-surface-muted tabular-nums">
                    {bm.clause_code}
                  </code>
                </div>
                <div className="text-xs font-semibold text-on-surface">
                  {locale === 'en' ? bm.clause_title_en : bm.clause_title_zh}
                </div>
                <p className="text-xs leading-relaxed text-on-surface-muted">
                  {locale === 'en'
                    ? bm.evidence_excerpt_en
                    : bm.evidence_excerpt_zh}
                </p>
              </div>

              <div className="mt-3 border-t border-border pt-2.5 text-[11px] text-on-surface">
                <span className="font-semibold">{dict.anatomyBillingLabel}</span>{' '}
                <span className="text-on-surface-muted">
                  {locale === 'en' ? bm.billing_effect_en : bm.billing_effect_zh}
                </span>
              </div>
            </div>
          );
        })}
      </div>
    </HairlineCard>
  );
}

function DemandSignupCard({
  locale,
  slug,
}: {
  readonly locale: Locale;
  readonly slug: string;
}): React.JSX.Element {
  const dict = pickLocale(DISCOVER_MESSAGES, locale).detail;
  const authenticated = useSessionAccountStore((s) => s.authenticated);
  const [submitted, setSubmitted] = useState(false);
  const [submitting, setSubmitting] = useState(false);
  const [errorText, setErrorText] = useState<string | null>(null);

  const detailReturn = PRE_RENDERED_SLUG_SET.has(slug)
    ? `/detail/${slug}/`
    : `/detail/?slug=${encodeURIComponent(slug)}`;
  const authReturnPath = `${locale === 'en' ? '/pages/auth-en.html' : '/pages/auth.html'}?return=${encodeURIComponent(`/store${localizeHref(detailReturn, locale)}`)}`;
  const profileNotifyHref =
    locale === 'en'
      ? '/pages/profile-en.html#notifications'
      : '/pages/profile.html#notifications';

  const handleSignup = async (): Promise<void> => {
    setSubmitting(true);
    setErrorText(null);
    try {
      await storeFetchJson('/api/store/signups', {
        method: 'POST',
        body: { workflow: slug, notify: true },
      });
      setSubmitted(true);
    } catch (err) {
      const info = describeStoreError(err);
      setErrorText(info.text);
    } finally {
      setSubmitting(false);
    }
  };

  return (
    <HairlineCard tinted className="flex flex-col justify-between gap-4 p-5 sm:flex-row sm:items-center">
      <div>
        <h2 className="text-sm font-semibold text-on-surface">
          {dict.signupTitle}
        </h2>
        <p className="mt-1 text-xs text-on-surface-muted">{dict.signupDesc}</p>
      </div>
      <div className="flex flex-wrap items-center gap-2">
        {!authenticated ? (
          <a
            href={authReturnPath}
            className="inline-flex min-h-[40px] items-center rounded-full bg-primary px-4 text-xs font-medium text-on-primary hover:bg-primary-hover"
          >
            {dict.signupBtnGuest}
          </a>
        ) : submitted ? (
          <div className="flex flex-wrap items-center gap-2 text-xs">
            <StatusBadge tone="success">{dict.signupSubmitted}</StatusBadge>
            <a
              href={profileNotifyHref}
              className="font-medium text-primary-text hover:underline"
            >
              {dict.signupProfileLink} →
            </a>
          </div>
        ) : (
          <button
            type="button"
            disabled={submitting}
            onClick={() => void handleSignup()}
            className="inline-flex min-h-[40px] items-center rounded-full bg-primary px-4 text-xs font-medium text-on-primary hover:bg-primary-hover disabled:cursor-not-allowed disabled:opacity-50"
          >
            {submitting
              ? locale === 'en'
                ? 'Submitting…'
                : '提交中…'
              : dict.signupBtnSubmit}
          </button>
        )}
      </div>
      {errorText && (
        <p role="alert" className="w-full text-xs font-medium text-error">
          {errorText}
        </p>
      )}
    </HairlineCard>
  );
}

function DetailContentInner({
  locale,
  item,
}: {
  readonly locale: Locale;
  readonly item: CatalogAssetDto;
}): React.JSX.Element {
  const dict = pickLocale(DISCOVER_MESSAGES, locale).detail;
  const compareCount = useCompareDockStore((s) => s.items.length);
  const gate = evaluateDualGateStatus(
    item.declared_supply_state,
    item.runtime_gate_state,
    item.wave,
  );

  const title = locale === 'en' ? item.name_en : item.name_zh;
  const summary = locale === 'en' ? item.summary_en : item.summary_zh;
  const gapHref = `${localizeHref('/gap/', locale)}?biz_domain=${item.biz_domain_id}&asset_kind=${encodeURIComponent(item.asset_kind)}&q=${encodeURIComponent(title)}`;
  const trialHref = `${localizeHref('/trial/', locale)}?slug=${encodeURIComponent(item.slug)}`;
  const accessHref = `${localizeHref('/access/', locale)}?slug=${encodeURIComponent(item.slug)}`;
  const remoteHref = `${localizeHref('/remote/', locale)}?slug=${encodeURIComponent(item.slug)}`;

  const inputs = locale === 'en' ? item.explicit_inputs_en : item.explicit_inputs_zh;
  const deliverables =
    locale === 'en'
      ? item.explicit_deliverables_en
      : item.explicit_deliverables_zh;
  const negativeBoundaries =
    locale === 'en'
      ? item.negative_boundaries_en
      : item.negative_boundaries_zh;

  const mobileSummaryLabel = gate.isWave2ExplicitGap
    ? `${title} · ${locale === 'en' ? 'Wave 2 Spec' : '波 2 规格'}`
    : `${title} · ${formatCreditsText(item.pricing.unit_price_credits)}`;

  return (
    <div className={`space-y-6 pb-20 md:pb-6 ${compareCount > 0 ? 'pb-36' : ''}`}>
      {/* Breadcrumb Back + Six-Asset-Class Spec Preview Switcher */}
      <div className="space-y-3">
        <div className="flex flex-wrap items-center justify-between gap-2 text-xs">
          <Link
            href={localizeHref('/', locale)}
            className="font-medium text-primary-text hover:underline"
          >
            {dict.backToDiscover}
          </Link>
          <span className="text-on-surface-muted">
            {locale === 'en'
              ? item.capability_graph.l1_domain_en
              : item.capability_graph.l1_domain_zh}{' '}
            / {' '}
            {locale === 'en'
              ? item.capability_graph.l2_value_stream_en
              : item.capability_graph.l2_value_stream_zh}{' '}
            / {' '}
            {locale === 'en'
              ? item.capability_graph.l4_atomic_unit_en
              : item.capability_graph.l4_atomic_unit_zh}
          </span>
        </div>

        {/* Six Asset Classes Quick Spec Switcher Bar */}
        <div className="rounded-md border border-border bg-surface p-3 shadow-apple-sm">
          <div className="flex flex-wrap items-center justify-between gap-2">
            <span className="text-xs font-semibold text-on-surface">
              {dict.classSwitcherTitle}
            </span>
            <span className="text-[11px] text-on-surface-muted">
              {dict.classSwitcherHint}
            </span>
          </div>
          <div className="mt-2 flex flex-wrap gap-1.5">
            {SIX_ASSET_CLASSES.map((cls) => {
              const repAsset =
                SYNTHETIC_CATALOG_ITEMS.find((a) => a.asset_kind === cls.kind) ??
                SYNTHETIC_CATALOG_ITEMS[0]!;
              const isCurrentKind = item.asset_kind === cls.kind;
              return (
                <Link
                  key={cls.kind}
                  href={`${localizeHref(`/detail/${repAsset.slug}/`, locale)}?asset_type=${cls.kind}`}
                  className={`inline-flex min-h-[34px] items-center gap-1.5 rounded-full border px-3 py-1 text-xs font-medium spring-transition ${
                    isCurrentKind
                      ? 'border-primary bg-surface-tint text-primary-text'
                      : 'border-border bg-surface-soft text-on-surface-muted hover:text-on-surface'
                  }`}
                >
                  <span>{locale === 'en' ? cls.labelEn : cls.labelZh}</span>
                  <span className="text-[10px] opacity-80">
                    ({locale === 'en' ? cls.badgeEn : cls.badgeZh})
                  </span>
                </Link>
              );
            })}
          </div>
        </div>
      </div>

      {/* Wave 2 Explicit Gap Alert (Zero Fake Purchase Buttons!) */}
      {gate.isWave2ExplicitGap && (
        <div className="rounded-md border border-warning/40 bg-warning-soft p-4 text-xs text-warning">
          <div className="font-semibold">{dict.wave2WarningTitle}</div>
          <p className="mt-1 leading-relaxed opacity-90">
            {dict.wave2WarningDesc}
          </p>
        </div>
      )}

      {/* Primary Hero Specification Card + Three-Tier Version Separation */}
      <HairlineCard elevated className="p-5 sm:p-7">
        <div className="flex flex-wrap items-center justify-between gap-2">
          <div className="flex flex-wrap items-center gap-2">
            <StatusBadge tone="primary">
              {locale === 'en'
                ? item.capability_graph.l1_domain_en
                : item.capability_graph.l1_domain_zh}
            </StatusBadge>
            <span className="rounded border border-border bg-surface-soft px-2.5 py-0.5 font-mono text-xs text-on-surface tabular-nums">
              {item.action_tier} ·{' '}
              {locale === 'en'
                ? item.action_tier_label_en
                : item.action_tier_label_zh}
            </span>
          </div>

          <DualGateBadge
            locale={locale}
            declared={item.declared_supply_state}
            runtime={item.runtime_gate_state}
            wave={item.wave}
          />
        </div>

        <h1 className="mt-3 text-2xl font-semibold tracking-tight text-on-surface sm:text-3xl">
          {title}
        </h1>
        <p className="mt-2 max-w-3xl text-sm leading-relaxed text-on-surface-muted">
          {summary}
        </p>

        {/* Three-Tier Version Separation Matrix */}
        <div className="mt-5">
          <div className="mb-2 text-xs font-semibold text-on-surface">
            {dict.versionsTitle}
          </div>
          <div className="grid grid-cols-1 gap-3 sm:grid-cols-3">
            <div className="rounded-md border border-border bg-surface-soft px-4 py-3">
              <div className="text-xs font-medium text-on-surface">
                {dict.versionStandard}
              </div>
              <div className="mt-1 font-mono text-sm font-semibold text-primary-text tabular-nums">
                <Numeric
                  value={item.versions.capability_standard_version}
                  mono
                />
              </div>
              <div className="mt-0.5 text-[11px] text-on-surface-muted">
                {dict.versionStandardHint}
              </div>
            </div>

            <div className="rounded-md border border-border bg-surface-soft px-4 py-3">
              <div className="text-xs font-medium text-on-surface">
                {dict.versionRelease}
              </div>
              <div className="mt-1 font-mono text-sm font-semibold text-primary-text tabular-nums">
                <Numeric value={item.versions.solution_release_version} mono />
              </div>
              <div className="mt-0.5 text-[11px] text-on-surface-muted">
                {dict.versionReleaseHint}
              </div>
            </div>

            <div className="rounded-md border border-border bg-surface-soft px-4 py-3">
              <div className="text-xs font-medium text-on-surface">
                {dict.versionEngine}
              </div>
              <div className="mt-1 font-mono text-sm font-semibold text-primary-text tabular-nums">
                <Numeric value={item.versions.engine_interface_version} mono />
              </div>
              <div className="mt-0.5 text-[11px] text-on-surface-muted">
                {dict.versionEngineHint}
              </div>
            </div>
          </div>
        </div>

        {/* Desktop CTAs: Wave 2 classes strictly show ONLY Gap Registration, zero fake buy buttons */}
        <div className="mt-6 hidden flex-wrap items-center justify-between gap-4 border-t border-border pt-4 md:flex">
          <div>
            {gate.isWave2ExplicitGap ? (
              <span className="text-xs font-medium text-on-surface-muted">
                {locale === 'en'
                  ? item.pricing.unit_label_en
                  : item.pricing.unit_label_zh}
              </span>
            ) : (
              <div className="flex items-baseline gap-2">
                <CreditsAmount
                  amount={item.pricing.unit_price_credits}
                  className="text-xl text-primary-text"
                />
                <span className="text-xs text-on-surface-muted">
                  /{' '}
                  {locale === 'en'
                    ? item.pricing.unit_label_en
                    : item.pricing.unit_label_zh}
                </span>
              </div>
            )}
          </div>

          <div className="flex flex-wrap items-center gap-2.5">
            {gate.isWave2ExplicitGap ? (
              <Link
                href={gapHref}
                className="inline-flex min-h-[44px] items-center rounded-full bg-primary px-5 text-sm font-medium text-on-primary hover:bg-primary-hover"
              >
                {dict.ctaRegisterGap}
              </Link>
            ) : (
              <>
                <Link
                  href={trialHref}
                  className="inline-flex min-h-[44px] items-center rounded-full bg-primary px-5 text-sm font-medium text-on-primary hover:bg-primary-hover"
                >
                  {dict.ctaSampleTrial}
                </Link>
                <Link
                  href={accessHref}
                  className="inline-flex min-h-[44px] items-center rounded-full border border-border bg-surface px-5 text-sm font-medium text-on-surface hover:bg-surface-soft"
                >
                  {dict.ctaCreateAccessPlan}
                </Link>
                {gate.isLiveRunnable && (
                  <Link
                    href={remoteHref}
                    className="inline-flex min-h-[44px] items-center rounded-full border border-border bg-surface-soft px-5 text-sm font-medium text-on-surface hover:bg-surface-tint"
                  >
                    {dict.ctaControlledRemote}
                  </Link>
                )}
              </>
            )}
          </div>
        </div>
      </HairlineCard>

      {/* Three-Stage Zero-Risk Adoption Path Strip */}
      <HairlineCard className="p-5 sm:p-6">
        <h2 className="text-base font-semibold text-on-surface">
          {dict.zeroRiskTitle}
        </h2>
        <div className="mt-3 grid grid-cols-1 gap-3 md:grid-cols-3">
          {dict.zeroRiskStages.map((stage) => (
            <div
              key={stage.step}
              className="rounded-md border border-border bg-surface-soft p-4"
            >
              <div className="flex items-center gap-2">
                <span className="inline-flex h-6 w-6 items-center justify-center rounded-full bg-primary font-mono text-xs font-bold text-on-primary tabular-nums">
                  <Numeric value={stage.step} mono />
                </span>
                <span className="text-xs font-semibold text-on-surface">
                  {stage.title}
                </span>
              </div>
              <p className="mt-2 text-xs leading-relaxed text-on-surface-muted">
                {stage.desc}
              </p>
            </div>
          ))}
        </div>
      </HairlineCard>

      {/* Explicit Input · Explicit Deliverable · Negative Boundaries (What It Never Does) */}
      <section aria-label={dict.ioSectionTitle} className="space-y-3">
        <h2 className="text-base font-semibold text-on-surface">
          {dict.ioSectionTitle}
        </h2>
        <div className="grid grid-cols-1 gap-4 lg:grid-cols-3">
          <HairlineCard className="p-5">
            <h3 className="text-sm font-semibold text-on-surface">
              {dict.explicitInputHeading}
            </h3>
            <ul className="mt-3 space-y-2 text-xs leading-relaxed text-on-surface-muted">
              {inputs.map((inp) => (
                <li key={inp} className="flex items-start gap-2">
                  <span className="mt-0.5 text-primary-text">•</span>
                  <span>{inp}</span>
                </li>
              ))}
            </ul>
          </HairlineCard>

          <HairlineCard className="p-5">
            <h3 className="text-sm font-semibold text-on-surface">
              {dict.explicitDeliverableHeading}
            </h3>
            <ul className="mt-3 space-y-2 text-xs leading-relaxed text-on-surface-muted">
              {deliverables.map((del) => (
                <li key={del} className="flex items-start gap-2">
                  <span className="mt-0.5 text-success">✓</span>
                  <span>{del}</span>
                </li>
              ))}
            </ul>
          </HairlineCard>

          {/* Negative Boundary Card */}
          <div className="rounded-md border border-error/40 bg-error-soft p-5 shadow-apple-sm">
            <h3 className="text-sm font-semibold text-error">
              {dict.negativeBoundaryHeading}
            </h3>
            <ul className="mt-3 space-y-2 text-xs leading-relaxed text-on-surface">
              {negativeBoundaries.map((nb) => (
                <li key={nb} className="flex items-start gap-2">
                  <span className="mt-0.5 font-bold text-error">✕</span>
                  <span>{nb}</span>
                </li>
              ))}
            </ul>
            <div className="mt-4 space-y-1.5 border-t border-error/25 pt-3 text-[11px] text-on-surface-muted">
              <div>
                <strong className="text-on-surface">{dict.notChargedLabel}</strong>{' '}
                {locale === 'en'
                  ? item.pricing.not_charged_rules_en
                  : item.pricing.not_charged_rules_zh}
              </div>
              <div>
                <strong className="text-on-surface">{dict.appealPolicyLabel}</strong>{' '}
                {locale === 'en'
                  ? item.pricing.appeal_policy_en
                  : item.pricing.appeal_policy_zh}
              </div>
            </div>
          </div>
        </div>
      </section>

      {/* DeliverableAnatomy Benchmark Sample Card */}
      <DeliverableAnatomyCard locale={locale} item={item} />

      {/* Structured Dependencies (all / one / optional) & Workspace Asset Reuse Matrix */}
      <div className="grid grid-cols-1 gap-4 lg:grid-cols-2">
        <HairlineCard className="space-y-4 p-5 sm:p-6">
          <h2 className="text-base font-semibold text-on-surface">
            {dict.depsTitle}
          </h2>

          {(
            [
              { key: 'all', title: dict.depsAllLabel, list: item.dependencies.all },
              { key: 'one', title: dict.depsOneLabel, list: item.dependencies.one },
              {
                key: 'optional',
                title: dict.depsOptionalLabel,
                list: item.dependencies.optional,
              },
            ] as const
          ).map((group) => (
            <div key={group.key} className="rounded-md border border-border bg-surface-soft p-3.5">
              <div className="font-mono text-xs font-semibold text-on-surface">
                {group.title}
              </div>
              {group.list.length === 0 ? (
                <p className="mt-1 text-xs text-on-surface-muted">{dict.depsEmpty}</p>
              ) : (
                <ul className="mt-2 space-y-1.5 text-xs">
                  {group.list.map((dep) => (
                    <li
                      key={`${group.key}-${dep.slug}`}
                      className="flex flex-wrap items-center justify-between gap-2 rounded bg-surface px-2.5 py-1.5"
                    >
                      <Link
                        href={PRE_RENDERED_SLUG_SET.has(dep.slug) ? `${localizeHref(`/detail/${dep.slug}/`, locale)}?asset_type=${dep.asset_kind}` : `${localizeHref('/detail/', locale)}?slug=${encodeURIComponent(dep.slug)}&asset_type=${encodeURIComponent(dep.asset_kind)}`}
                        className="font-medium text-primary-text hover:underline"
                      >
                        {locale === 'en' ? dep.label_en : dep.label_zh}
                      </Link>
                      {dep.min_version && (
                        <code className="font-mono text-[11px] text-on-surface-muted tabular-nums">
                          &gt;= <Numeric value={dep.min_version} mono />
                        </code>
                      )}
                    </li>
                  ))}
                </ul>
              )}
            </div>
          ))}

          {/* Workspace Existing Asset Reuse Matrix */}
          <div className="border-t border-border pt-3">
            <h3 className="text-xs font-semibold text-on-surface">
              {dict.reuseMatrixHeading}
            </h3>
            <ul className="mt-2 space-y-2 text-xs">
              {item.workspace_reuse.items.map((ri) => (
                <li
                  key={ri.slug}
                  className="flex flex-wrap items-center justify-between gap-2 rounded-md border border-border bg-surface-soft px-3 py-2"
                >
                  <div>
                    <div className="font-medium text-on-surface">
                      {locale === 'en' ? ri.label_en : ri.label_zh}
                    </div>
                    <div className="text-[11px] text-on-surface-muted">
                      {locale === 'en' ? ri.source_en : ri.source_zh}
                    </div>
                  </div>
                  <StatusBadge
                    tone={
                      ri.status === 'reused_in_workspace' ? 'success' : 'primary'
                    }
                  >
                    {ri.status === 'reused_in_workspace'
                      ? dict.reuseBadgeReused
                      : dict.reuseBadgeDelta}
                  </StatusBadge>
                </li>
              ))}
            </ul>
          </div>
        </HairlineCard>

        {/* Seven-Dimension Runtime Gates */}
        <HairlineCard className="space-y-3 p-5 sm:p-6">
          <h2 className="text-base font-semibold text-on-surface">
            {dict.gatesHeading}
          </h2>
          <ul className="divide-y divide-border text-xs">
            {item.gates_7d.map((g) => {
              const tone =
                g.state === 'passed'
                  ? 'success'
                  : g.state === 'blocked'
                    ? 'error'
                    : g.state === 'pending'
                      ? 'warning'
                      : 'neutral';
              const actionRoute = g.target_route
                ? localizeHref(g.target_route, locale)
                : null;
              return (
                <li key={g.dimension} className="space-y-1.5 py-2.5">
                  <div className="flex items-center justify-between gap-2">
                    <span className="font-medium text-on-surface">
                      <Numeric
                        value={g.order}
                        mono
                        className="mr-1.5 text-on-surface-muted"
                      />
                      {locale === 'en' ? g.label_en : g.label_zh}
                    </span>
                    <StatusBadge tone={tone}>{g.state}</StatusBadge>
                  </div>
                  {(g.blocker_reason_zh || g.blocker_reason_en) && (
                    <div className="flex flex-wrap items-center justify-between gap-2 text-[11px] text-on-surface-muted">
                      <span>
                        {locale === 'en'
                          ? g.blocker_reason_en
                          : g.blocker_reason_zh}
                      </span>
                      {actionRoute && (
                        <Link
                          href={actionRoute}
                          className="font-medium text-primary-text hover:underline"
                        >
                          {locale === 'en'
                            ? g.action_label_en
                            : g.action_label_zh}{' '}
                          →
                        </Link>
                      )}
                    </div>
                  )}
                </li>
              );
            })}
          </ul>
        </HairlineCard>
      </div>

      {/* Preparation Workflow Launch Signup */}
      {item.wave === 1 && item.declared_supply_state === 'preparing' && (
        <DemandSignupCard locale={locale} slug={item.slug} />
      )}

      {/* 390px Mobile 44px Safe-Area Liquid Glass Sticky Action Bar */}
      {gate.isWave2ExplicitGap ? (
        <ThumbZoneActionBar
          summaryLabel={mobileSummaryLabel}
          primaryLabel={dict.ctaRegisterGap}
          primaryHref={gapHref}
        />
      ) : (
        <ThumbZoneActionBar
          summaryLabel={mobileSummaryLabel}
          primaryLabel={dict.ctaSampleTrial}
          primaryHref={trialHref}
          secondaryLabel={dict.ctaCreateAccessPlan}
          secondaryHref={accessHref}
        />
      )}

      {/* Compare Dock Auto-Avoids Mobile Sticky Action Bar via --mobile-action-bar-offset */}
      <StickyCompareDock locale={locale} />
    </div>
  );
}

function QueryDetailResolver({
  locale,
  fallbackSlug,
}: {
  readonly locale: Locale;
  readonly fallbackSlug?: string;
}): React.JSX.Element {
  const params = useSearchParams();
  const querySlug = params.get('slug') ?? fallbackSlug;
  const rawType = params.get('asset_type');
  const preferredKind =
    rawType && ALLOWED_ASSET_KINDS.has(rawType)
      ? (rawType as AssetKind)
      : null;

  const { status, item, retry } = useLiveCatalogAsset(querySlug, locale, preferredKind);
  const d = pickLocale(DISCOVER_MESSAGES, locale).detail;
  if (item) return <DetailContentInner locale={locale} item={item} />;
  const msg = status === 'loading' ? d.loadingTitle : status === 'not_found' ? d.notFoundTitle : d.errorTitle;
  const desc = status === 'loading' ? d.loadingDesc : status === 'not_found' ? d.notFoundDesc : d.errorDesc;
  return (
    <HairlineCard data-detail-state={status} className="mx-auto my-8 max-w-2xl space-y-3 p-6">
      <h1 className="text-lg font-semibold text-on-surface">{msg}</h1>
      <p className="text-sm text-on-surface-muted">{desc}</p>
      <div className="flex flex-wrap gap-2 pt-1">
        {status !== 'loading' && (
          <button type="button" onClick={retry} className="inline-flex min-h-[40px] items-center rounded-full bg-primary px-4 text-xs font-medium text-on-primary hover:bg-primary-hover">{d.retryBtn}</button>
        )}
        <Link href={localizeHref('/', locale)} className="inline-flex min-h-[40px] items-center rounded-full border border-border bg-surface-soft px-4 text-xs font-medium text-on-surface hover:bg-surface">{d.backToDiscover}</Link>
      </div>
    </HairlineCard>
  );
}

export function CapabilityDetailView({
  locale,
  staticSlug,
}: {
  readonly locale: Locale;
  readonly staticSlug?: string;
}): React.JSX.Element {
  const initialItem = staticSlug ? resolveFullCatalogAsset(staticSlug, null) : null;
  const loadingText = pickLocale(DISCOVER_MESSAGES, locale).detail.loadingTitle;
  const suspenseFallback = initialItem ? (
    <DetailContentInner locale={locale} item={initialItem} />
  ) : (
    <HairlineCard className="mx-auto my-8 max-w-2xl p-6 text-sm text-on-surface-muted">{loadingText}</HairlineCard>
  );
  return (
    <Suspense fallback={suspenseFallback}>
      <QueryDetailResolver
        locale={locale}
        {...(staticSlug ? { fallbackSlug: staticSlug } : {})}
      />
    </Suspense>
  );
}
