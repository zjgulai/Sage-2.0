'use client';

import React, { useState } from 'react';
import {
  SOLUTION_BUNDLE_PREVIEWS,
  SPECIALIST_ARCHITECTURE_PREVIEW,
} from '@/lib/catalog-data';
import { pickLocale, type Locale } from '@/lib/i18n';
import {
  PROBLEM_FAMILIES,
  SIX_ASSET_CLASSES,
  TEN_BUSINESS_DOMAINS,
} from '@/lib/taxonomy-data';
import { DISCOVER_MESSAGES } from '@/locales/discover.messages';
import { Numeric } from '@/components/ui/Numeric';
import { StatusBadge } from '@/components/ui/Primitives';
import { useCompareDockStore } from '@/stores/useCompareDockStore';
import {
  useSourcingFunnelStore,
  type FacetTabKey,
} from '@/stores/useSourcingFunnelStore';

const TAB_KEYS: readonly FacetTabKey[] = [
  'problem_families',
  'business_domains',
  'asset_classes',
  'composition_layer',
];

export function TabbedFacetNavigator({
  locale,
}: {
  readonly locale: Locale;
}): React.JSX.Element {
  const dict = pickLocale(DISCOVER_MESSAGES, locale).funnel;
  const activeTab = useSourcingFunnelStore((s) => s.activeFacetTab);
  const setActiveTab = useSourcingFunnelStore((s) => s.setActiveFacetTab);
  const selectedProblemFamilyId = useSourcingFunnelStore(
    (s) => s.selectedProblemFamilyId,
  );
  const selectProblemFamily = useSourcingFunnelStore((s) => s.selectProblemFamily);
  const selectedBizDomainId = useSourcingFunnelStore((s) => s.selectedBizDomainId);
  const selectedTaskKeyword = useSourcingFunnelStore((s) => s.selectedTaskKeyword);
  const selectBizDomain = useSourcingFunnelStore((s) => s.selectBizDomain);
  const selectedAssetKinds = useSourcingFunnelStore((s) => s.selectedAssetKinds);
  const toggleAssetKind = useSourcingFunnelStore((s) => s.toggleAssetKind);

  const toggleCompareItem = useCompareDockStore((s) => s.toggleItem);

  const [expandedDomainId, setExpandedDomainId] = useState<number>(
    selectedBizDomainId ?? 2,
  );

  const activeDomainObj =
    TEN_BUSINESS_DOMAINS.find((d) => d.id === expandedDomainId) ??
    TEN_BUSINESS_DOMAINS[0]!;

  return (
    <div className="space-y-2">
      {/* Compact Horizontal 4-Dimension Collapsible Pill Strip */}
      <div
        role="tablist"
        aria-label={dict.facetTabs.ariaLabel}
        onKeyDown={(e) => {
          if (e.key === 'Escape' && activeTab) {
            e.preventDefault();
            setActiveTab(activeTab);
          }
        }}
        className="flex flex-wrap items-center gap-1.5"
      >
        {TAB_KEYS.map((tabKey) => {
          const isOpen = activeTab === tabKey;
          return (
            <button
              key={tabKey}
              type="button"
              role="tab"
              aria-selected={isOpen}
              onClick={() => setActiveTab(tabKey)}
              className={`inline-flex min-h-[36px] items-center gap-1.5 rounded-full border px-3.5 py-1 text-xs font-medium spring-transition ${
                isOpen
                  ? 'border-primary bg-surface-tint text-primary-text'
                  : 'border-border bg-surface text-on-surface-muted hover:bg-surface-soft hover:text-on-surface'
              }`}
            >
              <span>{dict.facetTabs[tabKey]}</span>
              <span aria-hidden="true" className="text-[10px]">
                {isOpen ? '▴' : '▾'}
              </span>
            </button>
          );
        })}

        {activeTab && (
          <button
            type="button"
            onClick={() => setActiveTab(activeTab)}
            className="ml-auto inline-flex min-h-[32px] items-center rounded-full px-2.5 text-xs text-on-surface-muted hover:text-on-surface"
          >
            {dict.facetTabs.collapseBtn}
          </button>
        )}
      </div>

      {/* Dimension ①: 8 Business Problem Families */}
      {activeTab === 'problem_families' && (
        <div
          role="tabpanel"
          className="grid grid-cols-1 gap-2 rounded-md border border-border bg-surface p-3.5 shadow-apple-sm sm:grid-cols-2 lg:grid-cols-4"
        >
          {PROBLEM_FAMILIES.map((pf) => {
            const selected = selectedProblemFamilyId === pf.id;
            return (
              <button
                key={pf.id}
                type="button"
                onClick={() => selectProblemFamily(pf.id)}
                className={`flex flex-col items-start rounded-md border p-3 text-left spring-transition ${
                  selected
                    ? 'border-primary bg-surface-tint'
                    : 'border-border bg-surface-soft/50 hover:bg-surface-soft'
                }`}
              >
                <div className="text-xs font-semibold text-on-surface">
                  {locale === 'en' ? pf.labelEn : pf.labelZh}
                </div>
                <div className="mt-1 text-[11px] leading-snug text-on-surface-muted">
                  {locale === 'en' ? pf.descEn : pf.descZh}
                </div>
              </button>
            );
          })}
        </div>
      )}

      {/* Dimension ②: 10 Business Domains -> 52 Subdomains -> 117 Concrete Seller Tasks */}
      {activeTab === 'business_domains' && (
        <div
          role="tabpanel"
          className="space-y-3 rounded-md border border-border bg-surface p-4 shadow-apple-sm"
        >
          <p className="text-xs text-on-surface-muted">{dict.taxonomyHint}</p>
          <div className="flex flex-wrap gap-1.5">
            {TEN_BUSINESS_DOMAINS.map((domain) => {
              const isFocused = expandedDomainId === domain.id;
              const isFiltered = selectedBizDomainId === domain.id;
              return (
                <button
                  key={domain.id}
                  type="button"
                  onClick={() => {
                    setExpandedDomainId(domain.id);
                    selectBizDomain(
                      selectedBizDomainId === domain.id && !selectedTaskKeyword
                        ? null
                        : domain.id,
                      null,
                    );
                  }}
                  className={`inline-flex min-h-[34px] items-center gap-1.5 rounded-full border px-3 py-1 text-xs font-medium tabular-nums spring-transition ${
                    isFiltered
                      ? 'border-primary bg-primary text-on-primary'
                      : isFocused
                        ? 'border-primary bg-surface-tint text-primary-text'
                        : 'border-border bg-surface-soft text-on-surface hover:bg-surface-tint'
                  }`}
                >
                  <Numeric value={domain.id} mono />
                  <span>{locale === 'en' ? domain.labelEn : domain.labelZh}</span>
                </button>
              );
            })}
          </div>

          {/* Expanded 52 L2 Subdomains & 117 L3 Concrete Tasks for Active Domain */}
          <div className="grid grid-cols-1 gap-2.5 border-t border-border pt-3 sm:grid-cols-2 lg:grid-cols-3">
            {activeDomainObj.subdomains.map((sub) => {
              const tasks = locale === 'en' ? sub.tasksEn : sub.tasksZh;
              return (
                <div
                  key={sub.id}
                  className="rounded-md border border-border bg-surface-soft p-3"
                >
                  <div className="text-xs font-semibold text-on-surface">
                    {locale === 'en' ? sub.labelEn : sub.labelZh}
                  </div>
                  <div className="mt-2 flex flex-wrap gap-1.5">
                    {tasks.map((taskName) => {
                      const activeTask = selectedTaskKeyword === taskName;
                      return (
                        <button
                          key={taskName}
                          type="button"
                          onClick={() =>
                            selectBizDomain(
                              activeDomainObj.id,
                              activeTask ? null : taskName,
                            )
                          }
                          className={`rounded-full border px-2.5 py-0.5 text-[11px] spring-transition ${
                            activeTask
                              ? 'border-primary bg-primary text-on-primary'
                              : 'border-border bg-surface text-on-surface-muted hover:text-on-surface'
                          }`}
                        >
                          {taskName}
                        </button>
                      );
                    })}
                  </div>
                </div>
              );
            })}
          </div>
        </div>
      )}

      {/* Dimension ③: Six Core Asset Classes (Wave 1 vs Wave 2 Explicit Gaps) */}
      {activeTab === 'asset_classes' && (
        <div
          role="tabpanel"
          className="grid grid-cols-1 gap-2.5 rounded-md border border-border bg-surface p-3.5 shadow-apple-sm sm:grid-cols-2 lg:grid-cols-3"
        >
          {SIX_ASSET_CLASSES.map((cls) => {
            const active = selectedAssetKinds.includes(cls.kind);
            return (
              <button
                key={cls.kind}
                type="button"
                onClick={() => toggleAssetKind(cls.kind)}
                className={`flex flex-col items-start justify-between rounded-md border p-3 text-left spring-transition ${
                  active
                    ? 'border-primary bg-surface-tint'
                    : 'border-border bg-surface-soft/50 hover:bg-surface-soft'
                }`}
              >
                <div className="flex w-full items-center justify-between gap-2">
                  <span className="text-xs font-semibold text-on-surface">
                    {locale === 'en' ? cls.labelEn : cls.labelZh}
                  </span>
                  <StatusBadge tone={cls.wave === 1 ? 'success' : 'neutral'}>
                    {locale === 'en' ? cls.badgeEn : cls.badgeZh}
                  </StatusBadge>
                </div>
                <p className="mt-1.5 text-[11px] leading-relaxed text-on-surface-muted">
                  {locale === 'en' ? cls.summaryEn : cls.summaryZh}
                </p>
              </button>
            );
          })}
        </div>
      )}

      {/* Dimension ④: Composition Layer Previews (3+50 Specialist Templates + 3 Solution Bundles) */}
      {activeTab === 'composition_layer' && (
        <div
          role="tabpanel"
          className="space-y-4 rounded-md border border-border bg-surface p-4 shadow-apple-sm"
        >
          <div className="rounded-md border border-warning/40 bg-warning-soft px-3.5 py-2.5 text-xs text-warning">
            <div className="font-semibold">{dict.compositionBannerTitle}</div>
            <p className="mt-0.5 text-[11px] opacity-90">{dict.compositionBannerDesc}</p>
          </div>

          {/* 3 Solution Bundles */}
          <div>
            <h3 className="text-xs font-semibold text-on-surface">
              {dict.bundlesHeading}
            </h3>
            <div className="mt-2 grid grid-cols-1 gap-3 md:grid-cols-3">
              {SOLUTION_BUNDLE_PREVIEWS.map((bundle) => (
                <div
                  key={bundle.bundle_slug}
                  className="flex flex-col justify-between rounded-md border border-border bg-surface-soft p-3.5"
                >
                  <div>
                    <div className="flex items-center justify-between gap-2">
                      <StatusBadge tone="warning">
                        {locale === 'en'
                          ? bundle.scenario_tag_en
                          : bundle.scenario_tag_zh}
                      </StatusBadge>
                    </div>
                    <div className="mt-2 text-xs font-semibold text-on-surface">
                      {locale === 'en' ? bundle.title_en : bundle.title_zh}
                    </div>
                    <p className="mt-1 text-[11px] leading-relaxed text-on-surface-muted">
                      {locale === 'en' ? bundle.summary_en : bundle.summary_zh}
                    </p>
                    <div className="mt-2 flex flex-wrap gap-1">
                      {bundle.included_assets.map((slug) => (
                        <code
                          key={slug}
                          className="rounded border border-border bg-surface px-1.5 py-0.5 font-mono text-[10px] text-on-surface-muted"
                        >
                          {slug}
                        </code>
                      ))}
                    </div>
                  </div>

                  <button
                    type="button"
                    onClick={() =>
                      toggleCompareItem({
                        slug: bundle.bundle_slug,
                        nameZh: bundle.title_zh,
                        nameEn: bundle.title_en,
                        assetKind: 'bundle',
                        layerGroup: 'solution_bundle',
                      })
                    }
                    className="mt-3 inline-flex min-h-[34px] w-full items-center justify-center rounded-full border border-border bg-surface px-3 text-[11px] font-medium text-on-surface-muted hover:text-on-surface"
                  >
                    {dict.tryMixCompareBtn}
                  </button>
                </div>
              ))}
            </div>
          </div>

          {/* 3+50 Specialist Role Template Architecture */}
          <div className="border-t border-border pt-3">
            <div className="flex flex-wrap items-center justify-between gap-2">
              <h3 className="text-xs font-semibold text-on-surface">
                {dict.specialistHeading}
              </h3>
              <span className="text-xs text-on-surface-muted tabular-nums">
                <Numeric value={SPECIALIST_ARCHITECTURE_PREVIEW.orchestrator_count} /> +{' '}
                <Numeric value={SPECIALIST_ARCHITECTURE_PREVIEW.specialist_count} />
              </span>
            </div>
            <div className="mt-2 grid grid-cols-2 gap-2 sm:grid-cols-4">
              {SPECIALIST_ARCHITECTURE_PREVIEW.domains.map((dom) => (
                <div
                  key={dom.domain_zh}
                  className="rounded border border-border bg-surface-soft px-3 py-2 text-xs"
                >
                  <div className="font-medium text-on-surface">
                    {locale === 'en' ? dom.domain_en : dom.domain_zh}
                  </div>
                  <div className="mt-0.5 text-[11px] text-on-surface-muted tabular-nums">
                    <Numeric value={dom.specialist_count} />{' '}
                    {locale === 'en' ? 'role templates' : '个标准职责席位'}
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
