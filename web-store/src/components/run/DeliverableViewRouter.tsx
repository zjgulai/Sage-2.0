'use client';

import React from 'react';
import type { Locale } from '@/lib/i18n';
import type { StoreDeliverableItemDto } from '@/lib/store-run-mappers';
import {
  resolveJsonPointer,
  type DeliverableBlockDto,
  type DeliverableViewV1Dto,
} from '@/lib/workflow-schema-types';
import { HairlineCard, StatusBadge } from '@/components/ui/Primitives';
import {
  ActionBoardBlock, DiffPanelBlock, EvidencePassportBlock,
  FileDownloadsBlock, KpiStripBlock, VerdictBannerBlock,
} from '@/components/run/DeliverableBasicBlocks';
import { DeliverableDataTableBlock } from '@/components/run/DeliverableDataTableBlock';
import { DeliverableSvgChartBlock } from '@/components/run/DeliverableSvgChartBlock';

const DERIVED_NUMERIC_BLOCK_TYPES = new Set([
  'kpi_strip', 'diff_panel', 'chart_spec', 'data_table', 'action_board',
]);

const DEFAULT_NON_EQUIV_ZH =
  '本交付视图仅提供基于确定性核算与只读规则校验的经营诊断，不等同于自动财务过账、法务审计意见或外部系统写入授权，最终决策与入账请由人工复核确认。';
const DEFAULT_NON_EQUIV_EN =
  'This deliverable provides read-only deterministic diagnostics only. It is not equivalent to automated ledger posting, legal/audit attestation, or external write authorization; human review is required before action.';

function renderBlock(
  block: DeliverableBlockDto,
  view: DeliverableViewV1Dto,
  locale: Locale,
  deliverables: readonly StoreDeliverableItemDto[],
): React.JSX.Element {
  switch (block.block_type) {
    case 'verdict_banner':
      return <VerdictBannerBlock key={block.block_id} block={block} data={view.data} locale={locale} />;
    case 'kpi_strip':
      return <KpiStripBlock key={block.block_id} block={block} data={view.data} locale={locale} />;
    case 'diff_panel':
      return <DiffPanelBlock key={block.block_id} block={block} data={view.data} locale={locale} />;
    case 'chart_spec':
      return <DeliverableSvgChartBlock key={block.block_id} block={block} data={view.data} locale={locale} />;
    case 'data_table':
      return <DeliverableDataTableBlock key={block.block_id} block={block} data={view.data} locale={locale} />;
    case 'action_board':
      return <ActionBoardBlock key={block.block_id} block={block} data={view.data} locale={locale} />;
    case 'evidence_passport':
      return <EvidencePassportBlock key={block.block_id} block={block} data={view.data} locale={locale} />;
    case 'file_downloads':
      return <FileDownloadsBlock key={block.block_id} block={block} data={view.data} locale={locale} deliverables={deliverables} />;
    case 'unknown_fallback':
      return (
        <HairlineCard key={block.block_id} data-block-type="unknown_fallback" className="p-4">
          <div className="flex flex-wrap items-center justify-between gap-2">
            <h3 className="text-sm font-semibold text-on-surface">
              {block.title_zh || (locale === 'en' ? 'Unsupported view block' : '暂未适配的视图区块')}
            </h3>
            <StatusBadge tone="neutral">{block.raw_type}</StatusBadge>
          </div>
          <p className="mt-2 text-xs text-on-surface-muted">
            {locale === 'en'
              ? `Block type "${block.raw_type}" is not supported in this viewer; raw output remains available in the structured result file.`
              : `当前视图暂未适配该区块类型（${block.raw_type}），完整原始字段仍保留在结构化结果文件中。`}
          </p>
        </HairlineCard>
      );
  }
}

export function DeliverableViewRouter({
  locale,
  view,
  deliverables,
}: {
  readonly locale: Locale;
  readonly view: DeliverableViewV1Dto;
  readonly deliverables: readonly StoreDeliverableItemDto[];
}): React.JSX.Element {
  const notices = view.constitutional_notices;
  const fallback = view.indeterminate_fallback;
  const indeterminateToken = notices?.indeterminate_verdict_token || 'INDETERMINATE_MISSING_INPUT';
  const verdictVal = resolveJsonPointer(view.data, fallback?.when_verdict_pointer || '/verdict');
  const isIndeterminate = typeof verdictVal === 'string' && verdictVal === indeterminateToken;
  const suppressDerived = isIndeterminate && fallback?.suppress_derived_numeric_blocks !== false;
  const rawMissing = resolveJsonPointer(view.data, fallback?.missing_fields_pointer || '/missing_fields');
  const missingFields = Array.isArray(rawMissing)
    ? rawMissing.filter((item): item is string => typeof item === 'string' && item.trim().length > 0)
    : [];

  const nonEquivText =
    locale === 'en'
      ? notices?.non_equivalence_banner_en || DEFAULT_NON_EQUIV_EN
      : notices?.non_equivalence_banner_zh || DEFAULT_NON_EQUIV_ZH;
  const viewTitle = locale === 'en' ? view.title_en || view.title_zh : view.title_zh || view.title_en;
  const visibleBlocks = suppressDerived
    ? view.blocks.filter((b) => !DERIVED_NUMERIC_BLOCK_TYPES.has(b.block_type))
    : view.blocks;

  return (
    <section
      aria-label={viewTitle || (locale === 'en' ? 'Workflow deliverable view' : '工作流交付视图')}
      data-deliverable-view="sage.deliverable_view.v1"
      className="space-y-4"
    >
      <div
        role="note"
        data-non-equivalence-banner="true"
        className="rounded-md border border-border bg-surface-tint px-4 py-3 text-xs leading-relaxed text-on-surface"
      >
        <div className="flex flex-wrap items-center justify-between gap-2">
          <span className="font-semibold text-primary-text">
            {viewTitle || (locale === 'en' ? 'Read-only deliverable' : '只读交付视图')}
          </span>
          <div className="flex flex-wrap items-center gap-1.5">
            <StatusBadge tone="primary">{locale === 'en' ? 'Read-only advisory' : '只读建议 · 零外部写入'}</StatusBadge>
            {notices?.deterministic_arithmetic_only !== false && (
              <StatusBadge tone="neutral">{locale === 'en' ? 'Deterministic math' : '确定性算子核算'}</StatusBadge>
            )}
          </div>
        </div>
        <p className="mt-1.5 text-on-surface-muted">{nonEquivText}</p>
      </div>

      {isIndeterminate && (
        <div role="alert" data-indeterminate-banner="true" className="rounded-md border border-border bg-warning-soft p-4 text-xs text-warning">
          <div className="flex flex-wrap items-center justify-between gap-2">
            <h3 className="text-sm font-semibold">
              {locale === 'en'
                ? fallback?.banner_title_en || 'Required input fields missing — zero-credit protection active'
                : fallback?.banner_title_zh || '必填对账字段缺失，已触发零扣费拒答保护'}
            </h3>
            <StatusBadge tone="warning">0 credit</StatusBadge>
          </div>
          <p className="mt-1.5 text-on-surface">
            {locale === 'en'
              ? 'Derived numeric tables and charts are suppressed to prevent fabricated estimates. Supply the missing columns below and re-run.'
              : '已自动隐藏衍生数值区块与图表以防失真推算，本次不扣除任何额度。请补齐下列缺失字段后重新提交。'}
          </p>
          {missingFields.length > 0 && (
            <ul className="mt-2.5 flex flex-wrap gap-1.5" aria-label={locale === 'en' ? 'Missing fields' : '缺失字段'}>
              {missingFields.map((field) => (
                <li key={field} className="rounded-full border border-border bg-surface px-2.5 py-0.5 font-mono text-[11px] text-on-surface">
                  {field}
                </li>
              ))}
            </ul>
          )}
        </div>
      )}

      {visibleBlocks.map((block) => renderBlock(block, view, locale, deliverables))}
    </section>
  );
}
