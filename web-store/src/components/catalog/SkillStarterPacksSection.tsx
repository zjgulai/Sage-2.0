'use client';

import React, { useMemo, useRef, useState } from 'react';
import { IdempotentMutationGuard } from '@/lib/api-client';
import type { CatalogAssetDto } from '@/lib/catalog-data';
import { assertZeroCredentialArtifact } from '@/lib/governance-engine';
import { pickLocale, type Locale } from '@/lib/i18n';
import {
  normalizeRequiredPlanTier,
  resolveSkillStarterPacks,
  type ResolvedSkillStarterPack,
} from '@/lib/skill-starter-packs';
import { asRecord } from '@/lib/store-api-mappers';
import { buildDefaultOperatingScope, mapAccessPlanSnapshot } from '@/lib/store-governance-mappers';
import { describeStoreError } from '@/lib/store-http';
import { DISCOVER_MESSAGES } from '@/locales/discover.messages';
import { Numeric } from '@/components/ui/Numeric';
import { HairlineCard, StatusBadge } from '@/components/ui/Primitives';
import { useSessionAccountStore } from '@/stores/useSessionAccountStore';

interface IssuedPackPlanState {
  readonly planCode: string;
  readonly deepLink: string;
  readonly copied: boolean;
}

function safeDeepLink(rawLaunchUri: string, planCode: string): string {
  const fallback = `sage://store/access-plan?code=${encodeURIComponent(planCode)}`;
  return rawLaunchUri.startsWith('sage://store/access-plan?') ? rawLaunchUri : fallback;
}

function omitKey(prev: Readonly<Record<string, string>>, key: string): Record<string, string> {
  const next = { ...prev };
  delete next[key];
  return next;
}

export function SkillStarterPacksSection({
  locale,
  catalogItems,
}: {
  readonly locale: Locale;
  readonly catalogItems: readonly CatalogAssetDto[];
}): React.JSX.Element {
  const dict = pickLocale(DISCOVER_MESSAGES, locale).starterPacks;
  const authenticated = useSessionAccountStore((s) => s.authenticated);
  const activeAccountId = useSessionAccountStore((s) => s.activeAccountId);
  const guardRef = useRef<IdempotentMutationGuard<unknown> | null>(null);
  if (!guardRef.current) guardRef.current = new IdempotentMutationGuard<unknown>();

  const [expandedIds, setExpandedIds] = useState<Readonly<Record<string, boolean>>>({});
  const [pendingPackId, setPendingPackId] = useState<string | null>(null);
  const [errorByPack, setErrorByPack] = useState<Readonly<Record<string, string>>>({});
  const [issuedByPack, setIssuedByPack] = useState<Readonly<Record<string, IssuedPackPlanState>>>({});

  const packs = useMemo(() => resolveSkillStarterPacks(catalogItems), [catalogItems]);
  const authReturnHref = `${locale === 'en' ? '/pages/auth-en.html' : '/pages/auth.html'}?return=${encodeURIComponent(locale === 'en' ? '/store/en/' : '/store/')}`;
  const pricingHref = locale === 'en' ? '/pages/pricing-en.html' : '/pages/pricing.html';

  const handleCopyCode = async (packId: string, planCode: string): Promise<void> => {
    try {
      await navigator.clipboard?.writeText(planCode);
      setIssuedByPack((prev) =>
        prev[packId] ? { ...prev, [packId]: { ...prev[packId], copied: true } } : prev,
      );
    } catch {
      setErrorByPack((prev) => ({ ...prev, [packId]: dict.copyFailedError }));
    }
  };

  const handleCreatePlan = async (pack: ResolvedSkillStarterPack): Promise<void> => {
    if (pack.installableSkills.length === 0 || pendingPackId !== null) return;
    const selectedSlugs = pack.installableSkills.map((skill) => skill.slug);
    const intentKey = `starter-pack:${activeAccountId ?? 'anon'}:${pack.id}:${selectedSlugs.join(',')}`;
    setPendingPackId(pack.id);
    setErrorByPack((prev) => omitKey(prev, pack.id));
    const outcome = await guardRef.current!.submit(
      intentKey,
      '/api/store/v1/access-plans',
      { plan_kind: 'initial', operating_scope: buildDefaultOperatingScope(), selected_slugs: selectedSlugs },
      { timeoutMs: 8_000 },
    );
    setPendingPackId(null);

    if (outcome.outcome === 'CONFIRMED') {
      const snapshot = mapAccessPlanSnapshot(asRecord(outcome.data)?.access_plan);
      if (!snapshot) {
        setErrorByPack((prev) => ({ ...prev, [pack.id]: dict.invalidResponseError }));
        return;
      }
      if (
        !assertZeroCredentialArtifact(snapshot.launchUri) ||
        (snapshot.offlineEnvelopeJson && !assertZeroCredentialArtifact(snapshot.offlineEnvelopeJson))
      ) {
        setErrorByPack((prev) => ({ ...prev, [pack.id]: dict.credentialBlockedError }));
        return;
      }
      setIssuedByPack((prev) => ({
        ...prev,
        [pack.id]: { planCode: snapshot.planCode, deepLink: safeDeepLink(snapshot.launchUri, snapshot.planCode), copied: false },
      }));
      return;
    }
    const errText = outcome.outcome === 'UNKNOWN_PENDING_VERIFY' ? dict.pendingVerifyError : describeStoreError(outcome.error).text;
    setErrorByPack((prev) => ({ ...prev, [pack.id]: errText }));
  };

  return (
    <section
      aria-labelledby="starter-packs-heading"
      data-skill-starter-packs="true"
      className="space-y-3 rounded-xl border border-border bg-surface-soft p-4 sm:p-5"
    >
      <div className="flex flex-wrap items-end justify-between gap-2">
        <div>
          <p className="text-[11px] font-medium text-primary-text">{dict.eyebrow}</p>
          <h2 id="starter-packs-heading" className="text-base font-semibold text-on-surface sm:text-lg">{dict.title}</h2>
          <p className="mt-0.5 text-xs text-on-surface-muted">{dict.subtitle}</p>
        </div>
        <StatusBadge tone="neutral">
          <span>{dict.packCountPrefix}</span>
          <Numeric value={packs.length} mono />
          <span>{dict.packCountSuffix}</span>
        </StatusBadge>
      </div>

      <div className="grid grid-cols-1 gap-3 md:grid-cols-2 xl:grid-cols-4">
        {packs.map((pack) => {
          const isExpanded = Boolean(expandedIds[pack.id]);
          const listId = `starter-pack-list-${pack.id}`;
          const totalReady = pack.allRunnableSkills.length;
          const installableCount = pack.installableSkills.length;
          const lockedCount = pack.lockedUpgradeSkills.length;
          const issued = issuedByPack[pack.id];
          const packError = errorByPack[pack.id];
          const isBusy = pendingPackId === pack.id;
          const showUpgrade = lockedCount > 0 || (authenticated && totalReady > 0 && installableCount === 0);

          return (
            <HairlineCard key={pack.id} data-starter-pack-id={pack.id} className="flex flex-col justify-between gap-3 p-3.5">
              <div className="space-y-2">
                <div className="flex items-start justify-between gap-2">
                  <h3 className="text-sm font-semibold leading-snug text-on-surface">
                    {locale === 'en' ? pack.titleEn : pack.titleZh}
                  </h3>
                  <StatusBadge tone={totalReady > 0 ? 'primary' : 'neutral'} className="shrink-0">
                    <Numeric value={totalReady} mono />
                    <span>{dict.readyUnit}</span>
                  </StatusBadge>
                </div>
                <p className="line-clamp-2 text-xs leading-relaxed text-on-surface-muted">
                  {locale === 'en' ? pack.summaryEn : pack.summaryZh}
                </p>

                {totalReady === 0 ? (
                  <p className="rounded-md border border-border bg-surface-soft px-2.5 py-2 text-[11px] text-on-surface-muted">{dict.preparingHint}</p>
                ) : (
                  <div className="space-y-1 rounded-md border border-border bg-surface-soft px-2.5 py-2 text-[11px] text-on-surface">
                    <p>{dict.installablePrefix} <Numeric value={installableCount} mono className="font-semibold text-success" /> {dict.installableSuffix}</p>
                    <p className="text-on-surface-muted">{dict.lockedPrefix} <Numeric value={lockedCount} mono className="font-semibold text-on-surface" /> {dict.lockedSuffix}</p>
                  </div>
                )}

                {totalReady > 0 && (
                  <button
                    type="button"
                    aria-expanded={isExpanded}
                    aria-controls={listId}
                    onClick={() => setExpandedIds((prev) => ({ ...prev, [pack.id]: !prev[pack.id] }))}
                    className="inline-flex w-full items-center justify-between rounded-md border border-border bg-surface px-2.5 py-1.5 text-[11px] font-medium text-on-surface-muted hover:text-on-surface"
                  >
                    <span>{isExpanded ? dict.collapseBtn : dict.expandBtn}</span>
                    <span aria-hidden="true">{isExpanded ? '−' : '+'}</span>
                  </button>
                )}

                {isExpanded && totalReady > 0 && (
                  <ul id={listId} className="max-h-48 space-y-1.5 overflow-y-auto rounded-md border border-border bg-surface p-2 text-[11px]">
                    {pack.allRunnableSkills.map((skill) => {
                      const tier = normalizeRequiredPlanTier(skill.required_plan_tier);
                      return (
                        <li key={skill.slug} className="flex items-center justify-between gap-1.5 border-b border-border/60 pb-1 last:border-b-0 last:pb-0">
                          <span className="truncate text-on-surface">{locale === 'en' ? skill.name_en : skill.name_zh}</span>
                          <StatusBadge tone={skill.tier_unlocked === false ? 'warning' : 'success'} className="shrink-0 px-1.5 py-0 text-[10px]">
                            {dict.tierBadges[tier]}
                          </StatusBadge>
                        </li>
                      );
                    })}
                  </ul>
                )}
              </div>

              <div className="space-y-2 border-t border-border/70 pt-2.5">
                {totalReady > 0 && !authenticated && (
                  <a href={authReturnHref} className="inline-flex min-h-[34px] w-full items-center justify-center rounded-full bg-primary px-3 text-xs font-medium text-on-primary hover:bg-primary-hover">
                    {dict.createPlanCta}
                  </a>
                )}
                {totalReady > 0 && authenticated && installableCount > 0 && (
                  <button
                    type="button"
                    disabled={isBusy || pendingPackId !== null}
                    onClick={() => void handleCreatePlan(pack)}
                    className="inline-flex min-h-[34px] w-full items-center justify-center rounded-full bg-primary px-3 text-xs font-medium text-on-primary hover:bg-primary-hover disabled:opacity-60"
                  >
                    {isBusy ? dict.creatingPlanCta : dict.createPlanCta}
                  </button>
                )}
                {issued && (
                  <div className="space-y-1.5 rounded-md border border-border bg-surface-tint p-2 text-[11px]">
                    <div className="flex items-center justify-between gap-1.5">
                      <span className="font-mono font-semibold text-on-surface">{issued.planCode}</span>
                      <button
                        type="button"
                        onClick={() => void handleCopyCode(pack.id, issued.planCode)}
                        className="rounded-full border border-border bg-surface px-2 py-0.5 text-[10px] font-medium text-on-surface hover:bg-surface-soft"
                      >
                        {issued.copied ? dict.copiedCodeBtn : dict.copyCodeBtn}
                      </button>
                    </div>
                    <a href={issued.deepLink} className="inline-flex w-full items-center justify-center rounded-full border border-border bg-surface px-2.5 py-1 text-[11px] font-medium text-primary-text hover:bg-surface-soft">
                      {dict.openDesktopBtn}
                    </a>
                  </div>
                )}
                {packError && (
                  <p role="alert" className="rounded-md border border-error/40 bg-error-soft px-2 py-1.5 text-[11px] text-error">{packError}</p>
                )}
                {showUpgrade && (
                  <a href={pricingHref} className="inline-flex min-h-[32px] w-full items-center justify-center rounded-full border border-border bg-surface px-3 text-[11px] font-medium text-on-surface hover:bg-surface-soft">
                    {dict.upgradeCta}
                  </a>
                )}
              </div>
            </HairlineCard>
          );
        })}
      </div>
    </section>
  );
}
