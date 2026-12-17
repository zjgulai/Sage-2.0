'use client';

import React, { useEffect, useMemo, useState } from 'react';
import { storeFetchJson } from '@/lib/api-client';
import { pickLocale, type Locale } from '@/lib/i18n';
import { SIX_ASSET_CLASSES } from '@/lib/taxonomy-data';
import { GAP_MESSAGES } from '@/locales/gap.messages';
import { Numeric } from '@/components/ui/Numeric';
import {
  HairlineCard,
  SegmentedControl,
  StatusBadge,
} from '@/components/ui/Primitives';
import {
  SYNTHETIC_GAP_REGISTRY_SEED,
  useGapFeedbackStore,
  type GapRegistryState,
  type PublicGapRegistryEntryDto,
} from '@/stores/useGapFeedbackStore';

const LEDGER_PAGE_SIZE = 3;

export function PublicGapRegistryTable({
  locale,
}: {
  readonly locale: Locale;
}): React.JSX.Element {
  const dict = pickLocale(GAP_MESSAGES, locale).registry;
  const heroDict = pickLocale(GAP_MESSAGES, locale).hero;

  const stateFilter = useGapFeedbackStore((s) => s.ledgerStateFilter);
  const domainFilter = useGapFeedbackStore((s) => s.ledgerDomainFilter);
  const assetKindFilter = useGapFeedbackStore((s) => s.ledgerAssetKindFilter);
  const sourceQuery = useGapFeedbackStore((s) => s.sourceSearchQuery);
  const ledgerPage = useGapFeedbackStore((s) => s.ledgerPage);
  const setStateFilter = useGapFeedbackStore((s) => s.setLedgerStateFilter);
  const setLedgerPage = useGapFeedbackStore((s) => s.setLedgerPage);

  const [entries, setEntries] = useState<readonly PublicGapRegistryEntryDto[]>(
    SYNTHETIC_GAP_REGISTRY_SEED,
  );

  useEffect(() => {
    let active = true;
    void storeFetchJson<{
      readonly items?: readonly PublicGapRegistryEntryDto[];
    }>(`/api/store/v1/gaps/registry?lang=${locale}`, {
      method: 'GET',
      timeoutMs: 4_000,
    })
      .then((res) => {
        if (active && Array.isArray(res?.items) && res.items.length > 0) {
          setEntries(res.items);
        }
      })
      .catch(() => {
        // Keep deterministic synthetic baseline ledger when offline/static.
      });
    return () => {
      active = false;
    };
  }, [locale]);

  const filtered = useMemo(() => {
    const q = sourceQuery.trim().toLowerCase();
    return entries.filter((entry) => {
      if (stateFilter !== 'all' && entry.registry_state !== stateFilter) {
        return false;
      }
      if (domainFilter !== null && entry.biz_domain_id !== domainFilter) {
        return false;
      }
      if (assetKindFilter !== null && entry.asset_kind !== assetKindFilter) {
        return false;
      }
      if (q) {
        const hay = `${entry.public_title_zh} ${entry.public_title_en} ${entry.public_summary_zh} ${entry.public_summary_en} ${entry.business_domain_zh} ${entry.business_domain_en}`.toLowerCase();
        // If prefilled query matches ledger items, narrow to them; otherwise only filter if domain wasn't already set
        if (!hay.includes(q) && domainFilter === null && assetKindFilter === null) {
          return false;
        }
      }
      return true;
    });
  }, [entries, stateFilter, domainFilter, assetKindFilter, sourceQuery]);

  const totalPages = Math.max(1, Math.ceil(filtered.length / LEDGER_PAGE_SIZE));
  const safePage = Math.min(ledgerPage, totalPages);
  const paged = filtered.slice(
    (safePage - 1) * LEDGER_PAGE_SIZE,
    safePage * LEDGER_PAGE_SIZE,
  );

  const stateBadgeMeta = (
    st: GapRegistryState,
  ): { tone: 'success' | 'warning' | 'error'; label: string } => {
    if (st === 'accepted') {
      return { tone: 'success', label: dict.stateFilters.accepted };
    }
    if (st === 'not_undertaken') {
      return { tone: 'error', label: dict.stateFilters.not_undertaken };
    }
    return { tone: 'warning', label: dict.stateFilters.evaluating };
  };

  return (
    <HairlineCard
      data-public-gap-registry="true"
      className="space-y-4 p-5 sm:p-6"
    >
      <div className="flex flex-wrap items-start justify-between gap-3">
        <div>
          <h2 className="text-base font-semibold text-on-surface sm:text-lg">
            {dict.heading}
          </h2>
          <p className="mt-0.5 text-xs text-on-surface-muted">
            {dict.subheading}
          </p>
        </div>

        <SegmentedControl
          ariaLabel={dict.heading}
          activeKey={stateFilter}
          onSelect={(key) =>
            setStateFilter(key as 'all' | GapRegistryState)
          }
          options={[
            { key: 'all', label: dict.stateFilters.all },
            { key: 'accepted', label: dict.stateFilters.accepted },
            { key: 'evaluating', label: dict.stateFilters.evaluating },
            { key: 'not_undertaken', label: dict.stateFilters.not_undertaken },
          ]}
        />
      </div>

      {/* Explicit Non-Commitment & Original Duty Disclaimer */}
      <div className="rounded-md border border-border bg-surface-soft px-3.5 py-2 text-xs font-medium text-on-surface-muted">
        {heroDict.disclaimer}
      </div>

      {paged.length === 0 ? (
        <div className="rounded-md border border-border bg-surface-soft p-6 text-center text-xs text-on-surface-muted">
          {dict.emptyText}
        </div>
      ) : (
        <div className="space-y-3">
          {paged.map((entry) => {
            const badge = stateBadgeMeta(entry.registry_state);
            const clsMeta = SIX_ASSET_CLASSES.find(
              (c) => c.kind === entry.asset_kind,
            );
            const clsLabel =
              locale === 'en'
                ? (clsMeta?.labelEn ?? entry.asset_kind)
                : (clsMeta?.labelZh ?? entry.asset_kind);
            const boundaryReason =
              locale === 'en'
                ? entry.boundary_reason_en
                : entry.boundary_reason_zh;

            return (
              <div
                key={entry.feedback_number}
                className="rounded-md border border-border bg-surface p-4"
              >
                <div className="flex flex-wrap items-center justify-between gap-2">
                  <div className="flex flex-wrap items-center gap-2 text-xs">
                    <code className="rounded bg-surface-soft px-2 py-0.5 font-mono text-on-surface tabular-nums">
                      {entry.feedback_number}
                    </code>
                    <span className="rounded bg-surface-tint px-2 py-0.5 font-medium text-primary-text">
                      {clsLabel}
                    </span>
                    <span className="text-on-surface-muted">
                      {locale === 'en'
                        ? entry.business_domain_en
                        : entry.business_domain_zh}
                    </span>
                  </div>

                  <div className="flex items-center gap-2">
                    <time className="text-[11px] text-on-surface-muted tabular-nums">
                      {entry.updated_at}
                    </time>
                    <StatusBadge tone={badge.tone}>{badge.label}</StatusBadge>
                  </div>
                </div>

                <h3 className="mt-2 text-sm font-semibold text-on-surface">
                  {locale === 'en'
                    ? entry.public_title_en
                    : entry.public_title_zh}
                </h3>
                <p className="mt-1 text-xs leading-relaxed text-on-surface-muted">
                  {locale === 'en'
                    ? entry.public_summary_en
                    : entry.public_summary_zh}
                </p>

                {/* Mandatory Concrete Boundary Rejection Reason for not_undertaken */}
                {entry.registry_state === 'not_undertaken' && boundaryReason && (
                  <div className="mt-3 rounded-md border border-error/35 bg-error-soft px-3.5 py-2.5 text-xs text-error">
                    <span className="font-semibold">
                      {dict.boundaryReasonLabel}
                    </span>{' '}
                    <span>{boundaryReason}</span>
                  </div>
                )}
              </div>
            );
          })}
        </div>
      )}

      {/* Ledger Pagination */}
      <div className="flex items-center justify-between border-t border-border pt-3 text-xs text-on-surface-muted">
        <span className="tabular-nums">
          {dict.pageSummary} <Numeric value={safePage} /> /{' '}
          <Numeric value={totalPages} /> (
          <Numeric value={filtered.length} />)
        </span>
        <div className="flex items-center gap-2">
          <button
            type="button"
            disabled={safePage <= 1}
            onClick={() => setLedgerPage(safePage - 1)}
            className="inline-flex min-h-[34px] items-center rounded-full border border-border bg-surface-soft px-3 font-medium text-on-surface disabled:opacity-40"
          >
            {dict.prevBtn}
          </button>
          <button
            type="button"
            disabled={safePage >= totalPages}
            onClick={() => setLedgerPage(safePage + 1)}
            className="inline-flex min-h-[34px] items-center rounded-full border border-border bg-surface-soft px-3 font-medium text-on-surface disabled:opacity-40"
          >
            {dict.nextBtn}
          </button>
        </div>
      </div>
    </HairlineCard>
  );
}
