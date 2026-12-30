'use client';

import React, { useMemo, useState } from 'react';
import type { IdempotentMutationGuard } from '@/lib/api-client';
import { formatArmingError, issueArmingAccessPlan, type SeatRoleArmingDto } from '@/lib/arming-catalog-defs';
import { pickLocale, type Locale } from '@/lib/i18n';
import { DISCOVER_MESSAGES } from '@/locales/discover.messages';
import { Numeric } from '@/components/ui/Numeric';
import { HairlineCard, StatusBadge } from '@/components/ui/Primitives';
import { useSessionAccountStore } from '@/stores/useSessionAccountStore';
import { useSourcingFunnelStore } from '@/stores/useSourcingFunnelStore';

interface IssuedRolePlanState { readonly planCode: string; readonly deepLink: string; readonly copied: boolean; }

export function RoleArmingGridPanel({
  locale, roles, guard, offlineFallback,
}: {
  readonly locale: Locale;
  readonly roles: readonly SeatRoleArmingDto[];
  readonly guard: IdempotentMutationGuard<unknown>;
  readonly offlineFallback: boolean;
}): React.JSX.Element {
  const messages = pickLocale(DISCOVER_MESSAGES, locale);
  const dict = messages.starterPacks;
  const arming = messages.threeAxisArming;
  const authenticated = useSessionAccountStore((s) => s.authenticated);
  const activeAccountId = useSessionAccountStore((s) => s.activeAccountId);
  const selectedSeatRole = useSourcingFunnelStore((s) => s.selectedSeatRole);
  const selectSeatRole = useSourcingFunnelStore((s) => s.selectSeatRole);

  const [selectedDomain, setSelectedDomain] = useState<string>('all');
  const [roleQuery, setRoleQuery] = useState('');
  const [pendingRole, setPendingRole] = useState<string | null>(null);
  const [errorByRole, setErrorByRole] = useState<Readonly<Record<string, string>>>({});
  const [issuedByRole, setIssuedByRole] = useState<Readonly<Record<string, IssuedRolePlanState>>>({});

  const authReturnHref = `${locale === 'en' ? '/pages/auth-en.html' : '/pages/auth.html'}?return=${encodeURIComponent(locale === 'en' ? '/store/en/' : '/store/')}`;
  const pricingHref = locale === 'en' ? '/pages/pricing-en.html' : '/pages/pricing.html';

  const domains = useMemo(() => {
    const seen = new Map<string, string>();
    for (const r of roles) {
      const label = locale === 'en' ? r.domain_en : r.domain_zh;
      if (label && !seen.has(r.domain_zh)) seen.set(r.domain_zh, label);
    }
    return Array.from(seen.entries());
  }, [roles, locale]);

  const filteredRoles = useMemo(() => {
    const q = roleQuery.trim().toLowerCase();
    return roles.filter((r) => {
      if (selectedDomain !== 'all' && r.domain_zh !== selectedDomain) return false;
      if (!q) return true;
      return [
        r.persona_name, r.role_title_zh, r.role_title_en, r.role_slug,
        r.domain_zh, r.domain_en, r.plane_label_zh, r.plane_label_en,
        r.deliverable_summary_zh, r.deliverable_summary_en,
      ].join(' ').toLowerCase().includes(q);
    });
  }, [roles, selectedDomain, roleQuery]);

  const handleIssue = async (role: SeatRoleArmingDto): Promise<void> => {
    if (role.installable_slugs.length === 0 || pendingRole !== null) return;
    setPendingRole(role.role_slug);
    setErrorByRole((prev) => { const next = { ...prev }; delete next[role.role_slug]; return next; });
    const outcome = await issueArmingAccessPlan({
      guard, activeAccountId, itemId: `role:${role.role_slug}`, slugs: role.installable_slugs,
    });
    setPendingRole(null);
    if (outcome.ok) {
      setIssuedByRole((prev) => ({ ...prev, [role.role_slug]: { planCode: outcome.planCode, deepLink: outcome.deepLink, copied: false } }));
      return;
    }
    setErrorByRole((prev) => ({ ...prev, [role.role_slug]: formatArmingError(outcome, dict) }));
  };

  const handleCopy = async (roleSlug: string, planCode: string): Promise<void> => {
    try {
      await navigator.clipboard?.writeText(planCode);
      setIssuedByRole((prev) => (prev[roleSlug] ? { ...prev, [roleSlug]: { ...prev[roleSlug], copied: true } } : prev));
    } catch {
      setErrorByRole((prev) => ({ ...prev, [roleSlug]: dict.copyFailedError }));
    }
  };

  if (roles.length === 0) {
    return (
      <div className="rounded-md border border-border bg-surface p-4 text-xs text-on-surface-muted">
        {offlineFallback ? arming.roleOfflineHint : arming.roleEmptyHint}
      </div>
    );
  }

  return (
    <div data-role-arming-panel="true" className="space-y-3">
      <div className="flex flex-wrap items-center gap-2">
        <input
          type="search"
          value={roleQuery}
          onChange={(e) => setRoleQuery(e.target.value)}
          placeholder={arming.roleSearchPlaceholder}
          className="min-h-[34px] min-w-[220px] flex-1 rounded-full border border-border bg-surface px-3.5 text-xs text-on-surface placeholder:text-on-surface-muted focus:border-primary focus:outline-none"
        />
        <StatusBadge tone="neutral">
          <Numeric value={filteredRoles.length} mono /><span>/</span><Numeric value={roles.length} mono />
        </StatusBadge>
      </div>

      <div className="flex flex-wrap items-center gap-1.5 text-[11px]">
        <button
          type="button"
          aria-pressed={selectedDomain === 'all'}
          onClick={() => setSelectedDomain('all')}
          className={`rounded-full border px-2.5 py-0.5 font-medium spring-transition ${
            selectedDomain === 'all' ? 'border-primary bg-surface-tint text-primary-text' : 'border-border bg-surface text-on-surface-muted hover:text-on-surface'
          }`}
        >
          {arming.allDomains}
        </button>
        {domains.map(([key, label]) => (
          <button
            key={key}
            type="button"
            aria-pressed={selectedDomain === key}
            onClick={() => setSelectedDomain(selectedDomain === key ? 'all' : key)}
            className={`rounded-full border px-2.5 py-0.5 font-medium spring-transition ${
              selectedDomain === key ? 'border-primary bg-surface-tint text-primary-text' : 'border-border bg-surface text-on-surface-muted hover:text-on-surface'
            }`}
          >
            {label}
          </button>
        ))}
      </div>

      {filteredRoles.length === 0 ? (
        <p className="rounded-md border border-border bg-surface p-4 text-xs text-on-surface-muted">{arming.roleEmptyHint}</p>
      ) : (
        <div className="grid max-h-[580px] grid-cols-1 gap-3 overflow-y-auto pr-1 md:grid-cols-2 xl:grid-cols-3">
          {filteredRoles.map((role) => {
            const isRoleActive = selectedSeatRole === role.role_slug;
            const isBusy = pendingRole === role.role_slug;
            const issued = issuedByRole[role.role_slug];
            const roleErr = errorByRole[role.role_slug];
            const showUpgrade = role.locked_upgrade_count > 0 || (authenticated && role.runnable_count > 0 && role.installable_count === 0);

            return (
              <HairlineCard key={role.role_slug} data-seat-role-slug={role.role_slug} className="flex flex-col justify-between gap-2.5 p-3.5">
                <div className="space-y-1.5">
                  <div className="flex items-start justify-between gap-2">
                    <div className="min-w-0">
                      <h3 className="truncate text-sm font-semibold text-on-surface">
                        {role.persona_name} · {locale === 'en' ? role.role_title_en : role.role_title_zh}
                      </h3>
                      <p className="text-[11px] text-on-surface-muted">
                        {locale === 'en' ? role.domain_en : role.domain_zh} · {locale === 'en' ? role.plane_label_en : role.plane_label_zh}
                      </p>
                    </div>
                    <StatusBadge tone={role.role_group === 'executive_governance' ? 'primary' : 'neutral'} className="shrink-0">
                      {role.role_group === 'executive_governance' ? arming.executiveBadge : arming.specialistBadge}
                    </StatusBadge>
                  </div>
                  <p className="line-clamp-2 text-xs leading-relaxed text-on-surface-muted">
                    {locale === 'en' ? role.deliverable_summary_en : role.deliverable_summary_zh}
                  </p>
                  <div className="flex flex-wrap items-center gap-2 rounded-md border border-border bg-surface-soft px-2.5 py-1.5 text-[11px]">
                    <span className="text-on-surface">{dict.installablePrefix} <Numeric value={role.installable_count} mono className="font-semibold text-success" /></span>
                    <span className="text-on-surface-muted">{dict.lockedPrefix} <Numeric value={role.locked_upgrade_count} mono className="font-semibold text-on-surface" /></span>
                    <span className="ml-auto text-on-surface-muted"><Numeric value={role.total_skills} mono /> {arming.skillsUnit}</span>
                  </div>
                </div>

                <div className="space-y-1.5 border-t border-border/70 pt-2">
                  <button
                    type="button"
                    aria-pressed={isRoleActive}
                    onClick={() => selectSeatRole(role.role_slug)}
                    className={`inline-flex min-h-[32px] w-full items-center justify-center rounded-full border px-3 text-xs font-medium spring-transition ${
                      isRoleActive ? 'border-primary bg-surface-tint text-primary-text' : 'border-border bg-surface text-on-surface hover:bg-surface-soft'
                    }`}
                  >
                    {isRoleActive ? arming.filterRoleSkillsActive : arming.filterRoleSkillsBtn}
                  </button>
                  {role.runnable_count > 0 && !authenticated && (
                    <a href={authReturnHref} className="inline-flex min-h-[32px] w-full items-center justify-center rounded-full bg-primary px-3 text-xs font-medium text-on-primary hover:bg-primary-hover">
                      {dict.createPlanCta}
                    </a>
                  )}
                  {role.runnable_count > 0 && authenticated && role.installable_count > 0 && (
                    <button
                      type="button"
                      disabled={isBusy || pendingRole !== null}
                      onClick={() => void handleIssue(role)}
                      className="inline-flex min-h-[32px] w-full items-center justify-center rounded-full bg-primary px-3 text-xs font-medium text-on-primary hover:bg-primary-hover disabled:opacity-60"
                    >
                      {isBusy ? dict.creatingPlanCta : dict.createPlanCta}
                    </button>
                  )}
                  {issued && (
                    <div className="space-y-1.5 rounded-md border border-border bg-surface-tint p-2 text-[11px]">
                      <div className="flex items-center justify-between gap-1.5">
                        <span className="font-mono font-semibold text-on-surface">{issued.planCode}</span>
                        <button type="button" onClick={() => void handleCopy(role.role_slug, issued.planCode)} className="rounded-full border border-border bg-surface px-2 py-0.5 text-[10px] font-medium text-on-surface hover:bg-surface-soft">
                          {issued.copied ? dict.copiedCodeBtn : dict.copyCodeBtn}
                        </button>
                      </div>
                      <a href={issued.deepLink} className="inline-flex w-full items-center justify-center rounded-full border border-border bg-surface px-2.5 py-1 text-[11px] font-medium text-primary-text hover:bg-surface-soft">
                        {dict.openDesktopBtn}
                      </a>
                    </div>
                  )}
                  {roleErr && <p role="alert" className="rounded-md border border-error/40 bg-error-soft px-2 py-1 text-[11px] text-error">{roleErr}</p>}
                  {showUpgrade && (
                    <a href={pricingHref} className="inline-flex min-h-[30px] w-full items-center justify-center rounded-full border border-border bg-surface px-3 text-[11px] font-medium text-on-surface hover:bg-surface-soft">
                      {dict.upgradeCta}
                    </a>
                  )}
                </div>
              </HairlineCard>
            );
          })}
        </div>
      )}
    </div>
  );
}
