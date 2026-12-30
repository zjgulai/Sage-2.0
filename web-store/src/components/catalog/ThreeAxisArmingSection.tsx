'use client';

import React, { useEffect, useMemo, useRef, useState } from 'react';
import { IdempotentMutationGuard } from '@/lib/api-client';
import {
  buildOfflineStarterPacksCatalog, fetchStarterPacksCatalog, formatArmingError,
  issueArmingAccessPlan, SCENARIO_GROUP_ZH_LABELS,
  type ArmingAxisKey, type ArmingPackBaseDto, type StarterPacksCatalogResponse,
} from '@/lib/arming-catalog-defs';
import { pickLocale, type Locale } from '@/lib/i18n';
import { normalizeRequiredPlanTier } from '@/lib/skill-starter-packs';
import { DISCOVER_MESSAGES } from '@/locales/discover.messages';
import { RoleArmingGridPanel } from '@/components/catalog/RoleArmingGridPanel';
import { Numeric } from '@/components/ui/Numeric';
import { HairlineCard, StatusBadge } from '@/components/ui/Primitives';
import { useSessionAccountStore } from '@/stores/useSessionAccountStore';
import { useSourcingFunnelStore } from '@/stores/useSourcingFunnelStore';

interface IssuedPackState { readonly planCode: string; readonly deepLink: string; readonly copied: boolean; }

export function ThreeAxisArmingSection({ locale }: { readonly locale: Locale }): React.JSX.Element {
  const messages = pickLocale(DISCOVER_MESSAGES, locale);
  const dict = messages.starterPacks;
  const arming = messages.threeAxisArming;
  const authenticated = useSessionAccountStore((s) => s.authenticated);
  const activeAccountId = useSessionAccountStore((s) => s.activeAccountId);
  const activeAxis = useSourcingFunnelStore((s) => s.activeArmingAxis);
  const setActiveAxis = useSourcingFunnelStore((s) => s.setActiveArmingAxis);
  const selectedCategory = useSourcingFunnelStore((s) => s.selectedCategory);
  const selectCategory = useSourcingFunnelStore((s) => s.selectCategory);

  const guardRef = useRef<IdempotentMutationGuard<unknown> | null>(null);
  if (!guardRef.current) guardRef.current = new IdempotentMutationGuard<unknown>();

  const [catalog, setCatalog] = useState<StarterPacksCatalogResponse>(() => buildOfflineStarterPacksCatalog());
  const [scenarioGroup, setScenarioGroup] = useState<string>('all');
  const [expandedIds, setExpandedIds] = useState<Readonly<Record<string, boolean>>>({});
  const [pendingId, setPendingId] = useState<string | null>(null);
  const [errorById, setErrorById] = useState<Readonly<Record<string, string>>>({});
  const [issuedById, setIssuedById] = useState<Readonly<Record<string, IssuedPackState>>>({});

  const authReturnHref = `${locale === 'en' ? '/pages/auth-en.html' : '/pages/auth.html'}?return=${encodeURIComponent(locale === 'en' ? '/store/en/' : '/store/')}`;
  const pricingHref = locale === 'en' ? '/pages/pricing-en.html' : '/pages/pricing.html';

  useEffect(() => {
    let active = true;
    void fetchStarterPacksCatalog(locale).then((next) => { if (active) setCatalog(next); });
    return () => { active = false; };
  }, [locale, activeAccountId]);

  const scenarioGroups = useMemo(
    () => Array.from(new Set(catalog.scenario_packs.map((p) => p.scenario_group).filter(Boolean))),
    [catalog.scenario_packs],
  );
  const visibleScenarios = useMemo(
    () => (scenarioGroup === 'all' ? catalog.scenario_packs : catalog.scenario_packs.filter((p) => p.scenario_group === scenarioGroup)),
    [catalog.scenario_packs, scenarioGroup],
  );

  const handleIssue = async (pack: ArmingPackBaseDto, prefix: string): Promise<void> => {
    if (pack.installable_slugs.length === 0 || pendingId !== null) return;
    setPendingId(pack.id);
    setErrorById((prev) => { const next = { ...prev }; delete next[pack.id]; return next; });
    const outcome = await issueArmingAccessPlan({
      guard: guardRef.current!, activeAccountId, itemId: `${prefix}:${pack.id}`, slugs: pack.installable_slugs,
    });
    setPendingId(null);
    if (outcome.ok) {
      setIssuedById((prev) => ({ ...prev, [pack.id]: { planCode: outcome.planCode, deepLink: outcome.deepLink, copied: false } }));
      return;
    }
    setErrorById((prev) => ({ ...prev, [pack.id]: formatArmingError(outcome, dict) }));
  };

  const handleCopy = async (id: string, planCode: string): Promise<void> => {
    try {
      await navigator.clipboard?.writeText(planCode);
      setIssuedById((prev) => (prev[id] ? { ...prev, [id]: { ...prev[id], copied: true } } : prev));
    } catch {
      setErrorById((prev) => ({ ...prev, [id]: dict.copyFailedError }));
    }
  };

  const renderPackCard = (pack: ArmingPackBaseDto, prefix: 'scenario' | 'category', badgeLabel: string, categoryKey?: string): React.JSX.Element => {
    const isExpanded = Boolean(expandedIds[pack.id]);
    const listId = `arming-pack-list-${pack.id}`;
    const issued = issuedById[pack.id];
    const packErr = errorById[pack.id];
    const isBusy = pendingId === pack.id;
    const isCatActive = Boolean(categoryKey && selectedCategory === categoryKey);
    const showUpgrade = pack.locked_upgrade_count > 0 || (authenticated && pack.runnable_count > 0 && pack.installable_count === 0);

    return (
      <HairlineCard key={pack.id} data-starter-pack-id={pack.id} className="flex flex-col justify-between gap-3 p-3.5">
        <div className="space-y-2">
          <div className="flex items-start justify-between gap-2">
            <h3 className="text-sm font-semibold leading-snug text-on-surface">{locale === 'en' ? pack.title_en : pack.title_zh}</h3>
            <StatusBadge tone={pack.runnable_count > 0 ? 'primary' : 'neutral'} className="shrink-0">
              <Numeric value={pack.runnable_count > 0 ? pack.runnable_count : pack.total_skills} mono />
              <span>{pack.runnable_count > 0 ? dict.readyUnit : arming.skillsUnit}</span>
            </StatusBadge>
          </div>
          <p className="text-[11px] font-medium text-primary-text">{badgeLabel}</p>
          <p className="line-clamp-2 text-xs leading-relaxed text-on-surface-muted">{locale === 'en' ? pack.summary_en : pack.summary_zh}</p>
          {pack.runnable_count === 0 ? (
            <p className="rounded-md border border-border bg-surface-soft px-2.5 py-1.5 text-[11px] text-on-surface-muted">{dict.preparingHint}</p>
          ) : (
            <div className="space-y-1 rounded-md border border-border bg-surface-soft px-2.5 py-1.5 text-[11px] text-on-surface">
              <p>{dict.installablePrefix} <Numeric value={pack.installable_count} mono className="font-semibold text-success" /> {dict.installableSuffix}</p>
              <p className="text-on-surface-muted">{dict.lockedPrefix} <Numeric value={pack.locked_upgrade_count} mono className="font-semibold text-on-surface" /> {dict.lockedSuffix}</p>
            </div>
          )}
          {pack.preview_skills.length > 0 && (
            <button
              type="button" aria-expanded={isExpanded} aria-controls={listId}
              onClick={() => setExpandedIds((prev) => ({ ...prev, [pack.id]: !prev[pack.id] }))}
              className="inline-flex w-full items-center justify-between rounded-md border border-border bg-surface px-2.5 py-1 text-[11px] font-medium text-on-surface-muted hover:text-on-surface"
            >
              <span>{isExpanded ? dict.collapseBtn : dict.expandBtn}</span><span aria-hidden="true">{isExpanded ? '−' : '+'}</span>
            </button>
          )}
          {isExpanded && pack.preview_skills.length > 0 && (
            <ul id={listId} className="max-h-40 space-y-1 overflow-y-auto rounded-md border border-border bg-surface p-2 text-[11px]">
              {pack.preview_skills.map((skill) => {
                const tier = normalizeRequiredPlanTier(skill.required_plan_tier);
                return (
                  <li key={skill.slug} className="flex items-center justify-between gap-1.5 border-b border-border/60 pb-1 last:border-b-0 last:pb-0">
                    <span className="truncate text-on-surface">{skill.name}</span>
                    <StatusBadge tone={skill.tier_unlocked === false ? 'warning' : 'success'} className="shrink-0 px-1.5 py-0 text-[10px]">{dict.tierBadges[tier]}</StatusBadge>
                  </li>
                );
              })}
            </ul>
          )}
        </div>

        <div className="space-y-1.5 border-t border-border/70 pt-2">
          {categoryKey && (
            <button
              type="button" aria-pressed={isCatActive} onClick={() => selectCategory(categoryKey)}
              className={`inline-flex min-h-[32px] w-full items-center justify-center rounded-full border px-3 text-xs font-medium spring-transition ${
                isCatActive ? 'border-primary bg-surface-tint text-primary-text' : 'border-border bg-surface text-on-surface hover:bg-surface-soft'
              }`}
            >
              {isCatActive ? arming.filterCategorySkillsActive : arming.filterCategorySkillsBtn}
            </button>
          )}
          {pack.runnable_count > 0 && !authenticated && (
            <a href={authReturnHref} className="inline-flex min-h-[32px] w-full items-center justify-center rounded-full bg-primary px-3 text-xs font-medium text-on-primary hover:bg-primary-hover">{dict.createPlanCta}</a>
          )}
          {pack.runnable_count > 0 && authenticated && pack.installable_count > 0 && (
            <button
              type="button" disabled={isBusy || pendingId !== null} onClick={() => void handleIssue(pack, prefix)}
              className="inline-flex min-h-[32px] w-full items-center justify-center rounded-full bg-primary px-3 text-xs font-medium text-on-primary hover:bg-primary-hover disabled:opacity-60"
            >
              {isBusy ? dict.creatingPlanCta : dict.createPlanCta}
            </button>
          )}
          {issued && (
            <div className="space-y-1.5 rounded-md border border-border bg-surface-tint p-2 text-[11px]">
              <div className="flex items-center justify-between gap-1.5">
                <span className="font-mono font-semibold text-on-surface">{issued.planCode}</span>
                <button type="button" onClick={() => void handleCopy(pack.id, issued.planCode)} className="rounded-full border border-border bg-surface px-2 py-0.5 text-[10px] font-medium text-on-surface hover:bg-surface-soft">
                  {issued.copied ? dict.copiedCodeBtn : dict.copyCodeBtn}
                </button>
              </div>
              <a href={issued.deepLink} className="inline-flex w-full items-center justify-center rounded-full border border-border bg-surface px-2.5 py-1 text-[11px] font-medium text-primary-text hover:bg-surface-soft">{dict.openDesktopBtn}</a>
            </div>
          )}
          {packErr && <p role="alert" className="rounded-md border border-error/40 bg-error-soft px-2 py-1 text-[11px] text-error">{packErr}</p>}
          {showUpgrade && (
            <a href={pricingHref} className="inline-flex min-h-[30px] w-full items-center justify-center rounded-full border border-border bg-surface px-3 text-[11px] font-medium text-on-surface hover:bg-surface-soft">{dict.upgradeCta}</a>
          )}
        </div>
      </HairlineCard>
    );
  };

  const axes: readonly { readonly key: ArmingAxisKey; readonly count: number; readonly suffix: string }[] = [
    { key: 'scenario', count: catalog.offlineFallback ? 20 : catalog.counts.scenario_packs, suffix: arming.axisScenarioSuffix },
    { key: 'role', count: catalog.offlineFallback ? 53 : catalog.counts.seat_roles, suffix: arming.axisRoleSuffix },
    { key: 'category', count: catalog.offlineFallback ? 5 : catalog.counts.category_packs, suffix: arming.axisCategorySuffix },
  ];

  return (
    <section aria-labelledby="three-axis-arming-heading" data-three-axis-arming="true" className="space-y-3 rounded-xl border border-border bg-surface-soft p-4 sm:p-5">
      <div className="flex flex-wrap items-end justify-between gap-3">
        <div>
          <p className="text-[11px] font-medium text-primary-text">{arming.eyebrow}</p>
          <h2 id="three-axis-arming-heading" className="text-base font-semibold text-on-surface sm:text-lg">{arming.title}</h2>
          <p className="mt-0.5 text-xs text-on-surface-muted">{arming.subtitle}</p>
        </div>
        <div role="tablist" aria-label={arming.axisAria} className="inline-flex flex-wrap items-center gap-1 rounded-full border border-border bg-surface p-1">
          {axes.map((ax) => {
            const selected = activeAxis === ax.key;
            return (
              <button
                key={ax.key} type="button" role="tab" aria-selected={selected} data-arming-axis={ax.key}
                onClick={() => setActiveAxis(ax.key)}
                className={`inline-flex min-h-[32px] items-center gap-1 rounded-full px-3 py-1 text-xs font-medium spring-transition ${
                  selected ? 'bg-primary text-on-primary shadow-apple-sm' : 'text-on-surface-muted hover:text-on-surface'
                }`}
              >
                <Numeric value={ax.count} mono /><span>{ax.suffix}</span>
              </button>
            );
          })}
        </div>
      </div>

      {catalog.offlineFallback && (
        <p className="rounded-md border border-border bg-surface px-3 py-2 text-[11px] text-on-surface-muted">{arming.offlineNotice}</p>
      )}

      {activeAxis === 'scenario' && (
        <div className="space-y-2.5">
          <div className="flex flex-wrap items-center gap-1.5 text-[11px]">
            <button type="button" aria-pressed={scenarioGroup === 'all'} onClick={() => setScenarioGroup('all')} className={`rounded-full border px-2.5 py-0.5 font-medium spring-transition ${scenarioGroup === 'all' ? 'border-primary bg-surface-tint text-primary-text' : 'border-border bg-surface text-on-surface-muted hover:text-on-surface'}`}>
              {arming.allGroups}
            </button>
            {scenarioGroups.map((grp) => (
              <button key={grp} type="button" aria-pressed={scenarioGroup === grp} onClick={() => setScenarioGroup(scenarioGroup === grp ? 'all' : grp)} className={`rounded-full border px-2.5 py-0.5 font-medium spring-transition ${scenarioGroup === grp ? 'border-primary bg-surface-tint text-primary-text' : 'border-border bg-surface text-on-surface-muted hover:text-on-surface'}`}>
                {locale === 'en' ? grp : (SCENARIO_GROUP_ZH_LABELS[grp] ?? grp)}
              </button>
            ))}
          </div>
          <div className="grid max-h-[600px] grid-cols-1 gap-3 overflow-y-auto pr-1 md:grid-cols-2 xl:grid-cols-4">
            {visibleScenarios.map((pack) =>
              renderPackCard(pack, 'scenario', locale === 'en' ? pack.scenario_group : (SCENARIO_GROUP_ZH_LABELS[pack.scenario_group] ?? pack.scenario_group)),
            )}
          </div>
        </div>
      )}

      {activeAxis === 'role' && (
        <RoleArmingGridPanel locale={locale} roles={catalog.seat_roles} guard={guardRef.current} offlineFallback={catalog.offlineFallback} />
      )}

      {activeAxis === 'category' && (
        <div className="grid grid-cols-1 gap-3 md:grid-cols-2 xl:grid-cols-5">
          {catalog.category_packs.map((pack) =>
            renderPackCard(pack, 'category', messages.cards.categoryLabels[pack.category_key] ?? pack.category_key, pack.category_key),
          )}
        </div>
      )}
    </section>
  );
}
