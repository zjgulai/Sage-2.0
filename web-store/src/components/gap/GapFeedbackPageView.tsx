'use client';

import React, { useEffect } from 'react';
import Link from 'next/link';
import { SYNTHETIC_CATALOG_ITEMS } from '@/lib/catalog-data';
import { localizeHref, pickLocale, type Locale } from '@/lib/i18n';
import { ALLOWED_CHANNELS, type SupportedChannel } from '@/lib/scope-validator';
import { hasBlockingSanitizationHits } from '@/lib/sanitization';
import type { AssetKind } from '@/lib/static-slugs';
import {
  findBizDomainById,
  SIX_ASSET_CLASSES,
  TEN_BUSINESS_DOMAINS,
} from '@/lib/taxonomy-data';
import { GAP_MESSAGES } from '@/locales/gap.messages';
import { PublicGapRegistryTable } from '@/components/gap/PublicGapRegistryTable';
import { Numeric } from '@/components/ui/Numeric';
import {
  HairlineCard,
  SegmentedControl,
  StatusBadge,
} from '@/components/ui/Primitives';
import {
  useGapFeedbackStore,
  type GapTriageRoute,
} from '@/stores/useGapFeedbackStore';

export function GapFeedbackPageView({
  locale,
}: {
  readonly locale: Locale;
}): React.JSX.Element {
  const dict = pickLocale(GAP_MESSAGES, locale);

  const triageRoute = useGapFeedbackStore((s) => s.triageRoute);
  const phase = useGapFeedbackStore((s) => s.phase);
  const hasPrefill = useGapFeedbackStore((s) => s.hasPrefill);
  const bizDomainId = useGapFeedbackStore((s) => s.bizDomainId);
  const assetKind = useGapFeedbackStore((s) => s.assetKind);
  const impactScore = useGapFeedbackStore((s) => s.impactScore);
  const scenarioTitle = useGapFeedbackStore((s) => s.scenarioTitle);
  const expectedOutcome = useGapFeedbackStore((s) => s.expectedOutcome);
  const expectedDeliverable = useGapFeedbackStore((s) => s.expectedDeliverable);
  const sourceSearchQuery = useGapFeedbackStore((s) => s.sourceSearchQuery);
  const brandInput = useGapFeedbackStore((s) => s.brandInput);
  const marketInput = useGapFeedbackStore((s) => s.marketInput);
  const selectedChannels = useGapFeedbackStore((s) => s.selectedChannels);
  const productInput = useGapFeedbackStore((s) => s.productInput);
  const periodMode = useGapFeedbackStore((s) => s.periodMode);
  const redactionConfirmed = useGapFeedbackStore((s) => s.redactionConfirmed);
  const hits = useGapFeedbackStore((s) => s.hits);
  const validationError = useGapFeedbackStore((s) => s.validationError);
  const clientRequestId = useGapFeedbackStore((s) => s.clientRequestId);
  const receipt = useGapFeedbackStore((s) => s.receipt);

  const applyUrlPrefill = useGapFeedbackStore((s) => s.applyUrlPrefill);
  const clearPrefill = useGapFeedbackStore((s) => s.clearPrefill);
  const setTriageRoute = useGapFeedbackStore((s) => s.setTriageRoute);
  const setBizDomainId = useGapFeedbackStore((s) => s.setBizDomainId);
  const setAssetKind = useGapFeedbackStore((s) => s.setAssetKind);
  const setImpactScore = useGapFeedbackStore((s) => s.setImpactScore);
  const setScenarioTitle = useGapFeedbackStore((s) => s.setScenarioTitle);
  const setExpectedOutcome = useGapFeedbackStore((s) => s.setExpectedOutcome);
  const setExpectedDeliverable = useGapFeedbackStore(
    (s) => s.setExpectedDeliverable,
  );
  const setBrandInput = useGapFeedbackStore((s) => s.setBrandInput);
  const setMarketInput = useGapFeedbackStore((s) => s.setMarketInput);
  const toggleChannel = useGapFeedbackStore((s) => s.toggleChannel);
  const setProductInput = useGapFeedbackStore((s) => s.setProductInput);
  const setPeriodMode = useGapFeedbackStore((s) => s.setPeriodMode);
  const setRedactionConfirmed = useGapFeedbackStore(
    (s) => s.setRedactionConfirmed,
  );
  const applyOneClickRedaction = useGapFeedbackStore(
    (s) => s.applyOneClickRedaction,
  );
  const submitFeedback = useGapFeedbackStore((s) => s.submitFeedback);
  const verifyPendingReceipt = useGapFeedbackStore(
    (s) => s.verifyPendingReceipt,
  );
  const startNewDraft = useGapFeedbackStore((s) => s.startNewDraft);

  useEffect(() => {
    applyUrlPrefill(window.location.search, locale);
  }, [applyUrlPrefill, locale]);

  const handleClearPrefill = (): void => {
    clearPrefill();
    window.history.replaceState(null, '', window.location.pathname);
  };

  const selectedDomainMeta = findBizDomainById(bizDomainId);
  const selectedClassMeta =
    SIX_ASSET_CLASSES.find((c) => c.kind === assetKind) ?? SIX_ASSET_CLASSES[0]!;

  const isLockedUnknown = phase === 'UNKNOWN_PENDING_VERIFY';
  const isSubmitting = phase === 'SUBMITTING';
  const blockingHits = hits.filter((hit) => !hit.warning);
  const warningHits = hits.filter((hit) => hit.warning);
  const isSubmitDisabled =
    isLockedUnknown ||
    isSubmitting ||
    hasBlockingSanitizationHits(hits) ||
    !redactionConfirmed ||
    scenarioTitle.trim().length < 2 ||
    expectedOutcome.trim().length < 10;

  const matchedLiveWorkflows = SYNTHETIC_CATALOG_ITEMS.filter(
    (it) => it.wave === 1 && it.declared_supply_state === 'runnable',
  ).slice(0, 3);

  return (
    <div className="space-y-6">
      {/* Hero & Non-Commitment Disclaimer */}
      <section className="rounded-xl border border-border bg-hero-surface p-5 text-hero-text shadow-apple-md sm:p-7">
        <span className="inline-flex items-center rounded-full border border-on-surface-muted/30 bg-on-surface/10 px-3 py-0.5 text-xs font-medium text-hero-muted">
          {dict.hero.badge}
        </span>
        <h1 className="mt-2.5 text-2xl font-semibold tracking-tight sm:text-3xl">
          {dict.hero.title}
        </h1>
        <p className="mt-1.5 max-w-3xl text-xs leading-relaxed text-hero-muted sm:text-sm">
          {dict.hero.subtitle}
        </p>
        <div className="mt-4 inline-flex items-center rounded-md border border-on-surface-muted/30 bg-on-surface/10 px-3.5 py-2 text-xs text-hero-text">
          {dict.hero.disclaimer}
        </div>
      </section>

      {/* URL Whitelist Exact Prefill Banner + [清除预填] */}
      {hasPrefill && (
        <div
          data-gap-prefill-banner="true"
          className="flex flex-wrap items-center justify-between gap-3 rounded-md border border-border bg-surface-tint px-4 py-3 text-xs"
        >
          <div className="flex flex-wrap items-center gap-2">
            <span className="font-semibold text-on-surface">
              {dict.prefill.bannerPrefix}:
            </span>
            {selectedDomainMeta && (
              <StatusBadge tone="primary">
                {dict.prefill.domainTagPrefix} #{selectedDomainMeta.id} ·{' '}
                {locale === 'en'
                  ? selectedDomainMeta.labelEn
                  : selectedDomainMeta.labelZh}
              </StatusBadge>
            )}
            <StatusBadge tone="neutral">
              {dict.prefill.assetTagPrefix} ·{' '}
              {locale === 'en'
                ? selectedClassMeta.labelEn
                : selectedClassMeta.labelZh}
            </StatusBadge>
            {sourceSearchQuery && (
              <StatusBadge tone="neutral">
                {dict.prefill.queryTagPrefix}: {sourceSearchQuery}
              </StatusBadge>
            )}
          </div>
          <button
            type="button"
            onClick={handleClearPrefill}
            className="inline-flex min-h-[34px] items-center rounded-full border border-border bg-surface px-3.5 text-xs font-medium text-on-surface hover:bg-surface-soft"
          >
            {dict.prefill.clearBtn}
          </button>
        </div>
      )}

      {/* Step 1: Three-Way Triage Selector */}
      <HairlineCard className="space-y-4 p-5 sm:p-6">
        <h2 className="text-base font-semibold text-on-surface">
          {dict.triage.heading}
        </h2>

        <SegmentedControl
          ariaLabel={dict.triage.ariaLabel}
          activeKey={triageRoute}
          onSelect={(key) => setTriageRoute(key as GapTriageRoute)}
          options={[
            {
              key: 'unsupplied',
              label: dict.triage.routes.unsupplied.label,
            },
            {
              key: 'unconnected',
              label: dict.triage.routes.unconnected.label,
            },
            {
              key: 'missing_input',
              label: dict.triage.routes.missing_input.label,
            },
          ]}
        />

        <p className="text-xs leading-relaxed text-on-surface-muted">
          {dict.triage.routes[triageRoute].desc}
        </p>

        {/* Route ②: Unconnected -> Submit Button Physically Unmounted, Match Cards + /access/ Precheck */}
        {triageRoute === 'unconnected' && (
          <div
            data-triage-panel="unconnected"
            className="space-y-4 rounded-md border border-border bg-surface-soft p-4"
          >
            <div>
              <h3 className="text-sm font-semibold text-on-surface">
                {dict.triage.unconnectedGuideTitle}
              </h3>
              <p className="mt-1 text-xs text-on-surface-muted">
                {dict.triage.unconnectedGuideDesc}
              </p>
            </div>

            <div className="grid grid-cols-1 gap-3 md:grid-cols-3">
              {matchedLiveWorkflows.map((wf) => (
                <div
                  key={wf.slug}
                  className="flex flex-col justify-between rounded-md border border-border bg-surface p-3.5"
                >
                  <div>
                    <div className="text-xs font-semibold text-on-surface">
                      {locale === 'en' ? wf.name_en : wf.name_zh}
                    </div>
                    <p className="mt-1 text-[11px] leading-relaxed text-on-surface-muted">
                      {locale === 'en' ? wf.summary_en : wf.summary_zh}
                    </p>
                  </div>
                  <div className="mt-3 flex items-center gap-2">
                    <Link
                      href={`${localizeHref('/access/', locale)}?slug=${encodeURIComponent(wf.slug)}`}
                      className="inline-flex min-h-[36px] flex-1 items-center justify-center rounded-full bg-primary px-3 text-xs font-medium text-on-primary hover:bg-primary-hover"
                    >
                      {dict.triage.unconnectedCtaAccess}
                    </Link>
                    <Link
                      href={localizeHref(`/detail/${wf.slug}/`, locale)}
                      className="inline-flex min-h-[36px] items-center justify-center rounded-full border border-border bg-surface-soft px-3 text-xs text-on-surface"
                    >
                      {dict.triage.unconnectedCtaDetail}
                    </Link>
                  </div>
                </div>
              ))}
            </div>
          </div>
        )}

        {/* Route ③: Missing Input -> Submit Button Physically Unmounted, Guide Back to Materials / Synthetic Trial */}
        {triageRoute === 'missing_input' && (
          <div
            data-triage-panel="missing_input"
            className="space-y-4 rounded-md border border-border bg-surface-soft p-4"
          >
            <div>
              <h3 className="text-sm font-semibold text-on-surface">
                {dict.triage.missingInputGuideTitle}
              </h3>
              <p className="mt-1 text-xs leading-relaxed text-on-surface-muted">
                {dict.triage.missingInputGuideDesc}
              </p>
            </div>

            <ul className="space-y-1.5 rounded-md border border-border bg-surface p-3.5 text-xs text-on-surface">
              {dict.triage.missingInputChecklist.map((line) => (
                <li key={line} className="flex items-start gap-2">
                  <span className="text-primary-text">•</span>
                  <span>{line}</span>
                </li>
              ))}
            </ul>

            <div className="flex flex-wrap items-center gap-3">
              <Link
                href={localizeHref('/trial/', locale)}
                className="inline-flex min-h-[40px] items-center rounded-full bg-primary px-4 text-xs font-medium text-on-primary hover:bg-primary-hover"
              >
                {dict.triage.missingInputCtaTrial}
              </Link>
              <Link
                href={localizeHref('/', locale)}
                className="inline-flex min-h-[40px] items-center rounded-full border border-border bg-surface px-4 text-xs font-medium text-on-surface hover:bg-surface-tint"
              >
                {dict.triage.missingInputCtaDiscover}
              </Link>
            </div>
          </div>
        )}
      </HairlineCard>

      {/* Route ①: Unsupplied -> Dynamic Wave 2 Admission Hint + Sanitized 6D Scope Submission Form */}
      {triageRoute === 'unsupplied' && (
        <HairlineCard data-triage-panel="unsupplied" className="space-y-5 p-5 sm:p-6">
          <div className="flex flex-wrap items-center justify-between gap-2">
            <h2 className="text-base font-semibold text-on-surface">
              {dict.form.heading}
            </h2>
            <StatusBadge tone="primary">
              attach_enterprise_data: false
            </StatusBadge>
          </div>

          {phase === 'CONFIRMED_SUBMITTED' && receipt ? (
            <div
              data-gap-receipt-confirmed="true"
              className="space-y-3 rounded-md border border-success/40 bg-success-soft p-5 text-xs"
            >
              <StatusBadge tone="success">{dict.confirmed.badge}</StatusBadge>
              <div className="text-base font-semibold text-on-surface">
                {dict.confirmed.titlePrefix}{' '}
                <code className="font-mono text-success tabular-nums">
                  {receipt.feedback_number}
                </code>
              </div>
              <p className="leading-relaxed text-on-surface-muted">
                {dict.confirmed.desc}
              </p>
              <button
                type="button"
                onClick={startNewDraft}
                className="inline-flex min-h-[40px] items-center rounded-full bg-primary px-4 text-xs font-medium text-on-primary hover:bg-primary-hover"
              >
                {dict.confirmed.newDraftBtn}
              </button>
            </div>
          ) : (
            <form
              onSubmit={(e) => {
                e.preventDefault();
                void submitFeedback();
              }}
              className="space-y-5"
            >
              {/* Dynamic Wave 2 Admission Requirement Hint (Pure Seller Language, Zero Internal Codes) */}
              <div className="rounded-md border border-border bg-surface-tint px-4 py-3 text-xs text-on-surface">
                <span className="font-semibold">
                  {dict.form.wave2HintPrefix}
                </span>{' '}
                <span>
                  {locale === 'en'
                    ? selectedClassMeta.wave2AdmissionHintEn
                    : selectedClassMeta.wave2AdmissionHintZh}
                </span>
              </div>

              {/* Weak-Network Timeout UNKNOWN_PENDING_VERIFY Lock Banner */}
              {isLockedUnknown && (
                <div
                  role="alert"
                  data-gap-unknown-lock="true"
                  className="space-y-3 rounded-md border border-warning/50 bg-warning-soft p-4 text-xs text-warning"
                >
                  <div className="font-semibold">{dict.unknownGuard.title}</div>
                  <p className="leading-relaxed">
                    {dict.unknownGuard.descPrefix}
                    <code className="font-mono font-semibold tabular-nums">
                      {clientRequestId.slice(0, 8)}
                    </code>
                    {dict.unknownGuard.descSuffix}
                  </p>
                  <button
                    type="button"
                    onClick={() => void verifyPendingReceipt()}
                    className="inline-flex min-h-[40px] items-center rounded-full bg-primary px-4 text-xs font-medium text-on-primary hover:bg-primary-hover"
                  >
                    {dict.unknownGuard.verifyBtn}
                  </button>
                </div>
              )}

              {/* Real-Time Sensitive Info Amber Detection Banner + [一键替换为脱敏占位符] */}
              {blockingHits.length > 0 && (
                <div
                  role="alert"
                  data-sanitization-banner="true"
                  className="space-y-3 rounded-md border border-warning/50 bg-warning-soft p-4 text-xs text-warning"
                >
                  <div className="font-semibold">
                    {dict.sanitization.warningTitle}
                  </div>
                  <p>{dict.sanitization.warningDesc}</p>
                  <ul className="space-y-1 font-mono text-[11px]">
                    {blockingHits.map((hit, idx) => (
                      <li key={`${hit.field}-${hit.rule}-${idx}`}>
                        • {dict.sanitization.matchedFieldLabel} [{hit.field}]:{' '}
                        <code>{hit.rule}</code> →{' '}
                        <code>
                          {locale === 'en' ? hit.placeholder : hit.placeholderZh}
                        </code>
                      </li>
                    ))}
                  </ul>
                  <button
                    type="button"
                    onClick={() => applyOneClickRedaction(locale)}
                    className="inline-flex min-h-[40px] items-center rounded-full bg-primary px-4 text-xs font-medium text-on-primary hover:bg-primary-hover"
                  >
                    {dict.sanitization.oneClickRedactBtn}
                  </button>
                </div>
              )}

              {warningHits.length > 0 && (
                <div
                  role="status"
                  aria-live="polite"
                  data-sanitization-warning="true"
                  className="rounded-md border border-border bg-surface-tint px-4 py-3 text-xs text-on-surface-muted"
                >
                  {locale === 'en'
                    ? 'Technical terms detected. Consider plain business language; this advisory does not block submission.'
                    : '检测到技术术语。建议用业务语言描述；此提示不阻止提交。'}
                </div>
              )}

              {/* Primary Classification Row: 1..10 Business Domain, Asset Class, Impact 1..10 */}
              <div className="grid grid-cols-1 gap-4 md:grid-cols-3">
                <label className="block space-y-1.5 text-xs">
                  <span className="font-medium text-on-surface">
                    {dict.form.bizDomainLabel}
                  </span>
                  <select
                    disabled={isLockedUnknown}
                    value={String(bizDomainId)}
                    onChange={(e) => {
                      const nextId = Number.parseInt(e.target.value, 10);
                      setBizDomainId(nextId);
                    }}
                    className="min-h-[40px] w-full rounded border border-border bg-surface px-3 text-xs text-on-surface tabular-nums"
                  >
                    {TEN_BUSINESS_DOMAINS.map((dom) => (
                      <option key={dom.id} value={String(dom.id)}>
                        {dom.id}. {locale === 'en' ? dom.labelEn : dom.labelZh}
                      </option>
                    ))}
                  </select>
                </label>

                <label className="block space-y-1.5 text-xs">
                  <span className="font-medium text-on-surface">
                    {dict.form.assetKindLabel}
                  </span>
                  <select
                    disabled={isLockedUnknown}
                    value={assetKind}
                    onChange={(e) => setAssetKind(e.target.value as AssetKind)}
                    className="min-h-[40px] w-full rounded border border-border bg-surface px-3 text-xs text-on-surface"
                  >
                    {SIX_ASSET_CLASSES.map((cls) => (
                      <option key={cls.kind} value={cls.kind}>
                        {locale === 'en' ? cls.labelEn : cls.labelZh} (
                        {locale === 'en' ? cls.badgeEn : cls.badgeZh})
                      </option>
                    ))}
                  </select>
                </label>

                <label className="block space-y-1.5 text-xs">
                  <span className="font-medium text-on-surface">
                    {dict.form.impactScoreLabel}:{' '}
                    <Numeric value={impactScore} className="font-semibold" />
                  </span>
                  <input
                    type="range"
                    min={1}
                    max={10}
                    step={1}
                    disabled={isLockedUnknown}
                    value={impactScore}
                    onChange={(e) =>
                      setImpactScore(Number.parseInt(e.target.value, 10))
                    }
                    className="mt-2 w-full accent-primary"
                  />
                </label>
              </div>

              {/* Sanitized Text Fields */}
              <div className="space-y-4">
                <label className="block space-y-1.5 text-xs">
                  <span className="font-medium text-on-surface">
                    {dict.form.scenarioTitleLabel}
                  </span>
                  <input
                    type="text"
                    disabled={isLockedUnknown}
                    value={scenarioTitle}
                    onChange={(e) => setScenarioTitle(e.target.value)}
                    placeholder={dict.form.scenarioTitlePlaceholder}
                    className="min-h-[40px] w-full rounded border border-border bg-surface px-3 text-xs text-on-surface"
                  />
                </label>

                <label className="block space-y-1.5 text-xs">
                  <span className="font-medium text-on-surface">
                    {dict.form.expectedOutcomeLabel}
                  </span>
                  <textarea
                    rows={4}
                    disabled={isLockedUnknown}
                    value={expectedOutcome}
                    onChange={(e) => setExpectedOutcome(e.target.value)}
                    placeholder={dict.form.expectedOutcomePlaceholder}
                    className="w-full rounded border border-border bg-surface p-3 text-xs leading-relaxed text-on-surface"
                  />
                </label>

                <label className="block space-y-1.5 text-xs">
                  <span className="font-medium text-on-surface">
                    {dict.form.expectedDeliverableLabel}
                  </span>
                  <input
                    type="text"
                    disabled={isLockedUnknown}
                    value={expectedDeliverable}
                    onChange={(e) => setExpectedDeliverable(e.target.value)}
                    placeholder={dict.form.expectedDeliverablePlaceholder}
                    className="min-h-[40px] w-full rounded border border-border bg-surface px-3 text-xs text-on-surface"
                  />
                </label>
              </div>

              {/* 6-Dimension Operating Scenario Sub-Panel (Validated via scope-validator.ts) */}
              <div className="space-y-3 rounded-md border border-border bg-surface-soft p-4">
                <h3 className="text-xs font-semibold text-on-surface">
                  {dict.form.scopeSectionTitle}
                </h3>
                <div className="grid grid-cols-1 gap-3 sm:grid-cols-2">
                  <label className="block space-y-1 text-xs">
                    <span className="text-on-surface-muted">
                      {dict.form.scopeBrandLabel}
                    </span>
                    <input
                      type="text"
                      disabled={isLockedUnknown}
                      value={brandInput}
                      onChange={(e) => setBrandInput(e.target.value)}
                      className="min-h-[36px] w-full rounded border border-border bg-surface px-3 font-mono text-xs text-on-surface"
                    />
                  </label>

                  <label className="block space-y-1 text-xs">
                    <span className="text-on-surface-muted">
                      {dict.form.scopeMarketLabel}
                    </span>
                    <input
                      type="text"
                      disabled={isLockedUnknown}
                      value={marketInput}
                      onChange={(e) => setMarketInput(e.target.value)}
                      className="min-h-[36px] w-full rounded border border-border bg-surface px-3 font-mono text-xs text-on-surface"
                    />
                  </label>

                  <label className="block space-y-1 text-xs">
                    <span className="text-on-surface-muted">
                      {dict.form.scopeProductLabel}
                    </span>
                    <input
                      type="text"
                      disabled={isLockedUnknown}
                      value={productInput}
                      onChange={(e) => setProductInput(e.target.value)}
                      className="min-h-[36px] w-full rounded border border-border bg-surface px-3 font-mono text-xs text-on-surface"
                    />
                  </label>

                  <label className="block space-y-1 text-xs">
                    <span className="text-on-surface-muted">
                      {dict.form.scopePeriodLabel}
                    </span>
                    <select
                      disabled={isLockedUnknown}
                      value={periodMode}
                      onChange={(e) =>
                        setPeriodMode(
                          e.target.value as
                            | 'unbounded'
                            | 'rolling_30'
                            | 'rolling_90',
                        )
                      }
                      className="min-h-[36px] w-full rounded border border-border bg-surface px-3 text-xs text-on-surface"
                    >
                      <option value="unbounded">
                        {dict.form.scopePeriodUnbounded}
                      </option>
                      <option value="rolling_30">
                        {dict.form.scopePeriodRolling30}
                      </option>
                      <option value="rolling_90">
                        {dict.form.scopePeriodRolling90}
                      </option>
                    </select>
                  </label>
                </div>

                <div className="space-y-1.5 text-xs">
                  <span className="text-on-surface-muted">
                    {dict.form.scopeChannelLabel}:
                  </span>
                  <div className="flex flex-wrap gap-1.5">
                    {ALLOWED_CHANNELS.map((ch: SupportedChannel) => {
                      const active = selectedChannels.includes(ch);
                      return (
                        <button
                          key={ch}
                          type="button"
                          disabled={isLockedUnknown}
                          onClick={() => toggleChannel(ch)}
                          className={`rounded-full border px-2.5 py-0.5 font-mono text-[11px] spring-transition ${
                            active
                              ? 'border-primary bg-primary text-on-primary'
                              : 'border-border bg-surface text-on-surface-muted hover:text-on-surface'
                          }`}
                        >
                          {ch}
                        </button>
                      );
                    })}
                  </div>
                </div>
              </div>

              {/* Zero Private Data Lock & Sanitization Checkbox */}
              <div className="space-y-3 rounded-md border border-border bg-surface-soft p-4 text-xs">
                <div>
                  <div className="font-semibold text-on-surface">
                    {dict.form.zeroPrivateLockTitle}
                  </div>
                  <p className="mt-0.5 text-on-surface-muted">
                    {dict.form.zeroPrivateLockDesc}
                  </p>
                </div>

                <label className="flex cursor-pointer items-start gap-2.5">
                  <input
                    type="checkbox"
                    disabled={isLockedUnknown}
                    checked={redactionConfirmed}
                    onChange={(e) => setRedactionConfirmed(e.target.checked)}
                    className="mt-0.5 h-4 w-4 accent-primary"
                  />
                  <span className="font-medium text-on-surface">
                    {dict.form.confirmCheckboxLabel}
                  </span>
                </label>
              </div>

              {validationError && (
                <div
                  role="alert"
                  className="rounded-md border border-error/40 bg-error-soft px-3.5 py-2.5 text-xs text-error"
                >
                  {validationError}
                </div>
              )}

              <div className="flex items-center justify-end">
                <button
                  type="submit"
                  data-gap-submit-btn="true"
                  disabled={isSubmitDisabled}
                  className="inline-flex min-h-[44px] items-center justify-center rounded-full bg-primary px-6 text-sm font-medium text-on-primary hover:bg-primary-hover disabled:cursor-not-allowed disabled:opacity-45"
                >
                  {isSubmitting ? dict.form.submittingBtn : dict.form.submitBtn}
                </button>
              </div>
            </form>
          )}
        </HairlineCard>
      )}

      {/* Three-State Public Sanitized Gap Ledger */}
      <PublicGapRegistryTable locale={locale} />
    </div>
  );
}
