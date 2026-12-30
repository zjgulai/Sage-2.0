'use client';

import React from 'react';
import Link from 'next/link';
import {
  evaluateDualGateStatus,
  type CatalogAssetDto,
  type DeclaredSupplyState,
  type RuntimeGateState,
} from '@/lib/catalog-data';
import { localizeHref, pickLocale, type Locale } from '@/lib/i18n';
import { PRE_RENDERED_DETAIL_SLUGS } from '@/lib/static-slugs';
import { SIX_ASSET_CLASSES } from '@/lib/taxonomy-data';
import { DISCOVER_MESSAGES } from '@/locales/discover.messages';
import { CreditsAmount, Numeric } from '@/components/ui/Numeric';
import { HairlineCard, StatusBadge } from '@/components/ui/Primitives';
import { useCompareDockStore } from '@/stores/useCompareDockStore';

const PRE_RENDERED_SLUG_SET = new Set<string>(PRE_RENDERED_DETAIL_SLUGS);

export function DualGateBadge({
  locale,
  declared,
  runtime,
  wave = 1,
}: {
  readonly locale: Locale;
  readonly declared: DeclaredSupplyState;
  readonly runtime: RuntimeGateState;
  readonly wave?: 1 | 2;
}): React.JSX.Element {
  const gate = evaluateDualGateStatus(declared, runtime, wave);
  return (
    <StatusBadge
      tone={gate.badgeTone}
      className="max-w-full truncate"
    >
      <span
        aria-hidden="true"
        className={`inline-block h-1.5 w-1.5 shrink-0 rounded-full ${
          gate.badgeTone === 'success'
            ? 'bg-success'
            : gate.badgeTone === 'warning'
              ? 'bg-warning'
              : 'bg-on-surface-muted'
        }`}
      />
      <span className="truncate">
        {locale === 'en' ? gate.labelEn : gate.labelZh}
      </span>
    </StatusBadge>
  );
}

export function CapabilityCard({
  locale,
  item,
}: {
  readonly locale: Locale;
  readonly item: CatalogAssetDto;
}): React.JSX.Element {
  const dict = pickLocale(DISCOVER_MESSAGES, locale).cards;
  const gate = evaluateDualGateStatus(
    item.declared_supply_state,
    item.runtime_gate_state,
    item.wave,
  );

  const compareItems = useCompareDockStore((s) => s.items);
  const toggleCompareItem = useCompareDockStore((s) => s.toggleItem);
  const isInCompare = compareItems.some((c) => c.slug === item.slug);

  const assetClassMeta = SIX_ASSET_CLASSES.find((c) => c.kind === item.asset_kind);
  const classLabel =
    locale === 'en'
      ? (assetClassMeta?.labelEn ?? item.asset_kind)
      : (assetClassMeta?.labelZh ?? item.asset_kind);
  const name = locale === 'en' ? item.name_en : item.name_zh;
  const summary = locale === 'en' ? item.summary_en : item.summary_zh;
  const domainLabel =
    locale === 'en'
      ? item.capability_graph.l1_domain_en
      : item.capability_graph.l1_domain_zh;

  const detailHref = PRE_RENDERED_SLUG_SET.has(item.slug)
    ? `${localizeHref(`/detail/${item.slug}/`, locale)}?asset_type=${encodeURIComponent(item.asset_kind)}`
    : `${localizeHref('/detail/', locale)}?slug=${encodeURIComponent(item.slug)}&asset_type=${encodeURIComponent(item.asset_kind)}`;
  const gapHref = `${localizeHref('/gap/', locale)}?biz_domain=${item.biz_domain_id}&asset_kind=${encodeURIComponent(item.asset_kind)}&q=${encodeURIComponent(name)}`;
  const trialHref = `${localizeHref('/trial/', locale)}?slug=${encodeURIComponent(item.slug)}`;

  return (
    <HairlineCard
      data-capability-card={item.slug}
      data-wave={item.wave}
      className="flex flex-col justify-between p-4 sm:p-5"
    >
      <div className="space-y-2.5">
        {/* Top Metadata & Decoupled Dual-Gate Status */}
        <div className="flex flex-wrap items-center justify-between gap-2">
          <div className="flex items-center gap-1.5 text-xs">
            <span className="rounded bg-surface-soft px-2 py-0.5 font-medium text-on-surface">
              {classLabel}
            </span>
            <span className="text-on-surface-muted">{domainLabel}</span>
          </div>
          <DualGateBadge
            locale={locale}
            declared={item.declared_supply_state}
            runtime={item.runtime_gate_state}
            wave={item.wave}
          />
        </div>

        {/* Title & Summary */}
        <div>
          <h2 className="text-base font-semibold tracking-tight text-on-surface">
            <Link href={detailHref} className="hover:text-primary-text">
              {name}
            </Link>
          </h2>
          <p className="mt-1 line-clamp-3 text-xs leading-relaxed text-on-surface-muted">
            {summary}
          </p>
        </div>

        {/* Action Tier, Platforms & Workspace Reuse Pill */}
        <div className="flex flex-wrap items-center gap-1.5 pt-0.5 text-[11px]">
          <span className="rounded border border-border bg-surface-soft px-2 py-0.5 font-mono text-on-surface tabular-nums">
            {item.action_tier}
          </span>
          {item.supported_channels.slice(0, 3).map((ch) => (
            <span
              key={ch}
              className="rounded border border-border bg-surface px-2 py-0.5 text-on-surface-muted"
            >
              {ch}
            </span>
          ))}
          {item.workspace_reuse.reused_count > 0 && (
            <span className="rounded bg-surface-tint px-2 py-0.5 text-primary-text tabular-nums">
              {dict.reuseReadyPrefix}{' '}
              <Numeric value={item.workspace_reuse.reused_count} />{' '}
              {dict.reuseUnit}
            </span>
          )}
        </div>
      </div>

      {/* Pricing / Wave 2 Spec Notice & Strict CTAs */}
      <div className="mt-4 space-y-3 border-t border-border pt-3">
        <div className="flex items-center justify-between gap-2 text-xs">
          {gate.isWave2ExplicitGap ? (
            <span className="font-medium text-on-surface-muted">
              {dict.zeroFakeBuyNote}
            </span>
          ) : (
            <div className="flex flex-wrap items-baseline gap-1.5">
              <CreditsAmount
                amount={item.pricing.unit_price_credits}
                className="text-sm text-primary-text"
              />
              <span className="text-[11px] text-on-surface-muted">
                / {locale === 'en' ? item.pricing.unit_label_en : item.pricing.unit_label_zh}
              </span>
            </div>
          )}

          {/* Compare Toggle for L2 Atomic Asset */}
          <button
            type="button"
            aria-pressed={isInCompare}
            onClick={() =>
              toggleCompareItem({
                slug: item.slug,
                nameZh: item.name_zh,
                nameEn: item.name_en,
                assetKind: item.asset_kind,
                layerGroup: 'atomic_asset',
              })
            }
            className={`inline-flex min-h-[30px] shrink-0 items-center gap-1 rounded-full border px-2.5 py-0.5 text-[11px] font-medium spring-transition ${
              isInCompare
                ? 'border-primary bg-surface-tint text-primary-text'
                : 'border-border bg-surface text-on-surface-muted hover:text-on-surface'
            }`}
          >
            <span>{isInCompare ? '✓' : '+'}</span>
            <span>{isInCompare ? dict.compareSelected : dict.compareCheckbox}</span>
          </button>
        </div>

        {/* Action Buttons: Wave 2 Explicit Gaps have ZERO fake purchase buttons! */}
        {gate.isWave2ExplicitGap ? (
          <div className="flex items-center gap-2">
            <Link
              href={detailHref}
              className="inline-flex min-h-[40px] flex-1 items-center justify-center rounded-full border border-border bg-surface px-3.5 text-xs font-medium text-on-surface hover:bg-surface-soft"
            >
              {dict.viewSpecOnly}
            </Link>
            <Link
              href={gapHref}
              className="inline-flex min-h-[40px] flex-1 items-center justify-center rounded-full bg-primary px-3.5 text-xs font-medium text-on-primary hover:bg-primary-hover"
            >
              {dict.registerGapWithParam}
            </Link>
          </div>
        ) : (
          <div className="flex items-center gap-2">
            <Link
              href={detailHref}
              className="inline-flex min-h-[40px] flex-1 items-center justify-center rounded-full bg-primary px-3.5 text-xs font-medium text-on-primary hover:bg-primary-hover"
            >
              {dict.viewDetail}
            </Link>
            {gate.isLiveRunnable ? (
              <Link
                href={trialHref}
                className="inline-flex min-h-[40px] items-center justify-center rounded-full border border-border bg-surface-soft px-3.5 text-xs font-medium text-on-surface hover:bg-surface-tint"
              >
                {dict.trySample}
              </Link>
            ) : item.declared_supply_state === 'preparing' ? (
              <Link
                href={gapHref}
                className="inline-flex min-h-[40px] items-center justify-center rounded-full border border-border bg-surface-soft px-3.5 text-xs font-medium text-on-surface hover:bg-surface-tint"
              >
                {dict.registerGapWithParam}
              </Link>
            ) : (
              <Link
                href={trialHref}
                className="inline-flex min-h-[40px] items-center justify-center rounded-full border border-border bg-surface-soft px-3.5 text-xs font-medium text-on-surface hover:bg-surface-tint"
              >
                {dict.controlledTrial}
              </Link>
            )}
          </div>
        )}
      </div>
    </HairlineCard>
  );
}
