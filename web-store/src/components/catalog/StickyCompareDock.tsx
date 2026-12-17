'use client';

import React from 'react';
import {
  evaluateDualGateStatus,
  resolveFullCatalogAsset,
  type CatalogAssetDto,
} from '@/lib/catalog-data';
import { formatCreditsText } from '@/lib/formatters';
import { pickLocale, type Locale } from '@/lib/i18n';
import { DISCOVER_MESSAGES } from '@/locales/discover.messages';
import { Numeric } from '@/components/ui/Numeric';
import { AppleSwitch } from '@/components/ui/Primitives';
import { useCompareDockStore } from '@/stores/useCompareDockStore';
import { useShellUiStore } from '@/stores/useShellUiStore';

interface CompareMatrixRow {
  readonly key: string;
  readonly label: string;
  readonly values: readonly string[];
  readonly hasDifference: boolean;
}

function buildCompareRows(
  assets: readonly CatalogAssetDto[],
  locale: Locale,
  rowLabels: (typeof DISCOVER_MESSAGES)['zh']['compare']['rows'],
): readonly CompareMatrixRow[] {
  const extractors: readonly {
    key: string;
    label: string;
    getVal: (a: CatalogAssetDto) => string;
  }[] = [
    {
      key: 'platforms',
      label: rowLabels.platforms,
      getVal: (a) => a.supported_channels.join(', '),
    },
    {
      key: 'inputThreshold',
      label: rowLabels.inputThreshold,
      getVal: (a) =>
        locale === 'en' ? a.input_threshold_en : a.input_threshold_zh,
    },
    {
      key: 'deliverableGranularity',
      label: rowLabels.deliverableGranularity,
      getVal: (a) => {
        const gran =
          locale === 'en'
            ? a.deliverable_granularity_en
            : a.deliverable_granularity_zh;
        if (a.wave === 2) {
          return `${gran} (${locale === 'en' ? 'Wave 2 Spec' : '波 2 规格'})`;
        }
        return `${gran} · ${formatCreditsText(a.pricing.unit_price_credits)}`;
      },
    },
    {
      key: 'negativeBoundaries',
      label: rowLabels.negativeBoundaries,
      getVal: (a) =>
        (locale === 'en'
          ? a.negative_boundaries_en[0]
          : a.negative_boundaries_zh[0]) ?? '',
    },
    {
      key: 'actionTier',
      label: rowLabels.actionTier,
      getVal: (a) =>
        `${a.action_tier} · ${
          locale === 'en' ? a.action_tier_label_en : a.action_tier_label_zh
        }`,
    },
    {
      key: 'workspaceReuse',
      label: rowLabels.workspaceReuse,
      getVal: (a) =>
        locale === 'en'
          ? `${a.workspace_reuse.reused_count} reused / ${a.workspace_reuse.delta_count} new mount`
          : `可复用 ${a.workspace_reuse.reused_count} 项 / 增量挂载 ${a.workspace_reuse.delta_count} 项`,
    },
    {
      key: 'gatewayState',
      label: rowLabels.gatewayState,
      getVal: (a) => {
        const gate = evaluateDualGateStatus(
          a.declared_supply_state,
          a.runtime_gate_state,
          a.wave,
        );
        return locale === 'en' ? gate.labelEn : gate.labelZh;
      },
    },
  ];

  return extractors.map((ext) => {
    const values = assets.map((a) => ext.getVal(a));
    const unique = new Set(values);
    return {
      key: ext.key,
      label: ext.label,
      values,
      hasDifference: assets.length <= 1 ? true : unique.size > 1,
    };
  });
}

export function StickyCompareDock({
  locale,
}: {
  readonly locale: Locale;
}): React.JSX.Element | null {
  const dict = pickLocale(DISCOVER_MESSAGES, locale).compare;
  const items = useCompareDockStore((s) => s.items);
  const diffOnlyMode = useCompareDockStore((s) => s.diffOnlyMode);
  const isModalOpen = useCompareDockStore((s) => s.isModalOpen);
  const rejectionNotice = useCompareDockStore((s) => s.rejectionNotice);
  const removeItem = useCompareDockStore((s) => s.removeItem);
  const setDiffOnlyMode = useCompareDockStore((s) => s.setDiffOnlyMode);
  const setModalOpen = useCompareDockStore((s) => s.setModalOpen);
  const dismissRejection = useCompareDockStore((s) => s.dismissRejection);
  const clearAll = useCompareDockStore((s) => s.clearAll);

  const mobileActionBarHeight = useShellUiStore((s) => s.mobileActionBarHeight);
  const compactMode = mobileActionBarHeight > 0;

  if (items.length === 0 && !rejectionNotice) {
    return null;
  }

  const resolvedAssets = items.map((c) => resolveFullCatalogAsset(c.slug));
  const compareRows = buildCompareRows(resolvedAssets, locale, dict.rows);

  return (
    <>
      <aside
        aria-label={dict.dockTitle}
        data-sticky-compare-dock="true"
        style={{
          bottom:
            'calc(var(--mobile-action-bar-offset, 0px) + max(12px, env(safe-area-inset-bottom)))',
        }}
        className="fixed inset-x-3 z-30 mx-auto max-w-4xl spring-transition sm:inset-x-6"
      >
        <div className="liquid-glass-dock rounded-xl border border-border px-4 py-2.5 shadow-apple-sheet">
          {rejectionNotice && (
            <div
              role="alert"
              className="mb-2 flex items-center justify-between gap-2 rounded-md border border-warning/40 bg-warning-soft px-3 py-1.5 text-xs text-warning"
            >
              <span>
                {locale === 'en'
                  ? rejectionNotice.messageEn
                  : rejectionNotice.messageZh}
              </span>
              <button
                type="button"
                onClick={dismissRejection}
                className="shrink-0 font-semibold hover:underline"
              >
                ×
              </button>
            </div>
          )}

          {items.length > 0 && (
            <div className="flex flex-wrap items-center justify-between gap-2">
              <div className="flex min-w-0 flex-1 flex-wrap items-center gap-1.5">
                <span className="text-xs font-semibold text-on-surface tabular-nums">
                  {dict.dockTitle} (<Numeric value={items.length} />{' '}
                  {dict.dockCountSuffix})
                </span>
                {!compactMode &&
                  items.map((item) => (
                    <span
                      key={item.slug}
                      className="inline-flex items-center gap-1 rounded-full border border-border bg-surface px-2.5 py-0.5 text-xs text-on-surface"
                    >
                      <span className="max-w-[140px] truncate">
                        {locale === 'en' ? item.nameEn : item.nameZh}
                      </span>
                      <button
                        type="button"
                        aria-label={`Remove ${item.slug}`}
                        onClick={() => removeItem(item.slug)}
                        className="text-on-surface-muted hover:text-on-surface"
                      >
                        ×
                      </button>
                    </span>
                  ))}
              </div>

              <div className="flex shrink-0 items-center gap-2">
                <button
                  type="button"
                  onClick={clearAll}
                  className="inline-flex min-h-[38px] items-center rounded-full border border-border bg-surface px-3 text-xs font-medium text-on-surface-muted hover:text-on-surface"
                >
                  {dict.clearBtn}
                </button>
                <button
                  type="button"
                  onClick={() => setModalOpen(true)}
                  className="inline-flex min-h-[38px] items-center rounded-full bg-primary px-4 text-xs font-medium text-on-primary hover:bg-primary-hover"
                >
                  {dict.openModalBtn} (<Numeric value={items.length} />)
                </button>
              </div>
            </div>
          )}
        </div>
      </aside>

      {/* Compare Diff Modal with Apple Switch [仅高亮差异项] */}
      {isModalOpen && items.length > 0 && (
        <div
          role="dialog"
          aria-modal="true"
          aria-label={dict.modalTitle}
          className="fixed inset-0 z-50 flex items-center justify-center bg-on-surface/35 p-3 sm:p-6"
          onClick={(e) => {
            if (e.target === e.currentTarget) {
              setModalOpen(false);
            }
          }}
        >
          <div className="flex max-h-[88vh] w-full max-w-5xl flex-col overflow-hidden rounded-lg border border-border bg-surface shadow-apple-sheet">
            <div className="flex flex-wrap items-center justify-between gap-3 border-b border-border px-5 py-3.5">
              <h2 className="text-base font-semibold text-on-surface">
                {dict.modalTitle}
              </h2>
              <div className="flex items-center gap-3">
                <div className="flex items-center gap-2 text-xs text-on-surface">
                  <span>{dict.diffOnlySwitchLabel}</span>
                  <AppleSwitch
                    checked={diffOnlyMode}
                    onChange={setDiffOnlyMode}
                    label={dict.diffOnlySwitchLabel}
                  />
                </div>
                <button
                  type="button"
                  onClick={() => setModalOpen(false)}
                  className="inline-flex min-h-[36px] items-center rounded-full border border-border bg-surface-soft px-3.5 text-xs font-medium text-on-surface hover:bg-surface-tint"
                >
                  {dict.closeModalBtn}
                </button>
              </div>
            </div>

            {diffOnlyMode && (
              <div className="border-b border-border bg-surface-tint px-5 py-2 text-xs text-primary-text">
                {dict.identicalCollapsedNotice}
              </div>
            )}

            <div className="overflow-auto p-4 sm:p-5">
              <table className="w-full min-w-[640px] border-collapse text-left text-xs">
                <thead>
                  <tr className="border-b border-border bg-surface-soft">
                    <th className="w-44 p-3 font-semibold text-on-surface-muted">
                      {locale === 'en' ? 'Dimension' : '对比维度'}
                    </th>
                    {resolvedAssets.map((asset) => (
                      <th
                        key={asset.slug}
                        className="p-3 font-semibold text-on-surface"
                      >
                        {locale === 'en' ? asset.name_en : asset.name_zh}
                      </th>
                    ))}
                  </tr>
                </thead>
                <tbody className="divide-y divide-border">
                  {compareRows.map((row) => {
                    const dimmed = diffOnlyMode && !row.hasDifference;
                    return (
                      <tr
                        key={row.key}
                        className={
                          dimmed
                            ? 'opacity-40'
                            : row.hasDifference && diffOnlyMode
                              ? 'bg-surface-tint/60'
                              : ''
                        }
                      >
                        <th className="p-3 align-top font-medium text-on-surface">
                          {row.label}
                        </th>
                        {row.values.map((val, idx) => (
                          <td
                            key={`${row.key}-${resolvedAssets[idx]?.slug ?? idx}`}
                            className={`p-3 align-top leading-relaxed text-on-surface-muted tabular-nums ${
                              diffOnlyMode && row.hasDifference
                                ? 'border-l-2 border-primary font-medium text-on-surface'
                                : ''
                            }`}
                          >
                            {val}
                          </td>
                        ))}
                      </tr>
                    );
                  })}
                </tbody>
              </table>
            </div>
          </div>
        </div>
      )}
    </>
  );
}
