'use client';

import React from 'react';
import type { Locale } from '@/lib/i18n';
import type { StoreDeliverableItemDto } from '@/lib/store-run-mappers';
import { isSignedDownloadLinkUsable } from '@/lib/store-http';
import { formatDeliverableValue, resolveJsonPointer, type DeliverableBlockDto } from '@/lib/workflow-schema-types';
import { Numeric } from '@/components/ui/Numeric';
import { HairlineCard, StatusBadge, type BadgeTone } from '@/components/ui/Primitives';

type BlockOf<T extends DeliverableBlockDto['block_type']> = Extract<DeliverableBlockDto, { block_type: T }>;
type DataRoot = Readonly<Record<string, unknown>>;

const strVal = (v: unknown): string => (typeof v === 'string' ? v : v === null || v === undefined ? '' : String(v));
const pickTitle = (b: { readonly title_zh?: string; readonly title_en?: string }, locale: Locale, fbZh: string, fbEn: string): string =>
  locale === 'en' ? b.title_en || b.title_zh || fbEn : b.title_zh || b.title_en || fbZh;
const mapTone = (raw: string): BadgeTone =>
  raw === 'positive' || raw === 'success' ? 'success' : raw === 'warning' ? 'warning' : raw === 'error' || raw === 'danger' || raw === 'negative' ? 'error' : 'neutral';

const VERDICT_ZH: Readonly<Record<string, string>> = { RECONCILED_PASS: '对账闭合通过', VARIANCE_ACTION_REQUIRED: '存在差异待人工复核', INDETERMINATE_MISSING_INPUT: '输入缺失已零扣费拒答' };
const VERDICT_EN: Readonly<Record<string, string>> = { RECONCILED_PASS: 'Reconciled pass', VARIANCE_ACTION_REQUIRED: 'Variance review required', INDETERMINATE_MISSING_INPUT: 'Missing input abstained' };
const SEV_ZH: Readonly<Record<string, string>> = { NONE: '无异常', MINOR: '轻微差异', MODERATE: '中等差异', MAJOR: '重大差异', ABSTAINED: '已拒答' };
const SEV_EN: Readonly<Record<string, string>> = { NONE: 'None', MINOR: 'Minor', MODERATE: 'Moderate', MAJOR: 'Major', ABSTAINED: 'Abstained' };

export function VerdictBannerBlock({ block, data, locale }: { readonly block: BlockOf<'verdict_banner'>; readonly data: DataRoot; readonly locale: Locale }): React.JSX.Element {
  const verdict = strVal(resolveJsonPointer(data, block.verdict_pointer));
  const headline = strVal(resolveJsonPointer(data, block.headline_pointer));
  const tone = mapTone(strVal(resolveJsonPointer(data, block.status_tone_pointer)));
  const severity = strVal(resolveJsonPointer(data, block.severity_pointer));
  const vLabel = (locale === 'en' ? VERDICT_EN[verdict] : VERDICT_ZH[verdict]) ?? (verdict || '—');
  const sLabel = (locale === 'en' ? SEV_EN[severity] : SEV_ZH[severity]) ?? severity;
  return (
    <HairlineCard elevated data-block-type="verdict_banner" className="p-5">
      <div className="flex flex-wrap items-center justify-between gap-2">
        <h3 className="text-base font-semibold text-on-surface">{pickTitle(block, locale, '核算裁决', 'Verdict')}</h3>
        <div className="flex flex-wrap items-center gap-2">
          <StatusBadge tone={tone}>{vLabel}</StatusBadge>
          {severity && <StatusBadge tone="neutral">{sLabel}</StatusBadge>}
        </div>
      </div>
      {headline && <p className="mt-2.5 text-sm leading-relaxed text-on-surface">{headline}</p>}
    </HairlineCard>
  );
}

export function KpiStripBlock({ block, data, locale }: { readonly block: BlockOf<'kpi_strip'>; readonly data: DataRoot; readonly locale: Locale }): React.JSX.Element {
  return (
    <HairlineCard data-block-type="kpi_strip" className="p-5">
      <h3 className="text-sm font-semibold text-on-surface">{pickTitle(block, locale, '核心指标', 'Key metrics')}</h3>
      <div className="mt-3 grid grid-cols-1 gap-3 sm:grid-cols-2 lg:grid-cols-4">
        {block.items.map((item) => {
          const cur = strVal(resolveJsonPointer(data, item.currency_pointer)) || undefined;
          const val = formatDeliverableValue(resolveJsonPointer(data, item.value_pointer), item.format_kind, cur);
          const deltaRaw = item.delta_pointer ? resolveJsonPointer(data, item.delta_pointer) : undefined;
          return (
            <div key={item.kpi_id} className="rounded-md border border-border bg-surface-soft p-3.5">
              <div className="flex items-start justify-between gap-1.5">
                <span className="text-xs text-on-surface-muted">{locale === 'en' ? item.label_en || item.label_zh : item.label_zh}</span>
                {item.provenance_kind === 'deterministic_op' && (
                  <StatusBadge tone="primary" className="shrink-0 text-[10px]">{locale === 'en' ? 'Deterministic op' : '确定性算子'}</StatusBadge>
                )}
              </div>
              <div className="mt-2"><Numeric value={val} className="text-lg font-semibold text-on-surface" /></div>
              {deltaRaw !== undefined && deltaRaw !== null && deltaRaw !== '' && (
                <div className="mt-1 text-[11px] text-on-surface-muted">
                  {locale === 'en' ? 'Adjustment: ' : '建议调账：'}
                  <Numeric value={formatDeliverableValue(deltaRaw, item.format_kind, cur)} />
                </div>
              )}
            </div>
          );
        })}
      </div>
    </HairlineCard>
  );
}

export function DiffPanelBlock({ block, data, locale }: { readonly block: BlockOf<'diff_panel'>; readonly data: DataRoot; readonly locale: Locale }): React.JSX.Element {
  const rawPairs = resolveJsonPointer(data, block.pairs_pointer);
  const pairs = Array.isArray(rawPairs) ? rawPairs : [];
  const cur = strVal(resolveJsonPointer(data, block.currency_pointer ?? '/deterministic_outputs/kpis/base_currency')) || undefined;
  return (
    <HairlineCard data-block-type="diff_panel" className="p-5">
      <div className="flex flex-wrap items-center justify-between gap-2">
        <h3 className="text-sm font-semibold text-on-surface">{pickTitle(block, locale, '双口径对账对比', 'Reconciliation diff')}</h3>
        {block.provenance_kind === 'deterministic_op' && <StatusBadge tone="primary">{locale === 'en' ? 'Deterministic op' : '确定性算子'}</StatusBadge>}
      </div>
      {pairs.length === 0 ? (
        <p className="mt-3 text-xs text-on-surface-muted">{locale === 'en' ? 'No comparison pairs available.' : '暂无双口径对比明细。'}</p>
      ) : (
        <div className="mt-3 space-y-2.5">
          {pairs.map((pair, idx) => {
            const label = strVal(resolveJsonPointer(pair, block.label_field_pointer)) || `#${idx + 1}`;
            const leftVal = resolveJsonPointer(pair, block.left_value_pointer);
            const rightVal = resolveJsonPointer(pair, block.right_value_pointer);
            const deltaVal = block.delta_value_pointer ? resolveJsonPointer(pair, block.delta_value_pointer) : undefined;
            const hasDiff = Number.isFinite(Number(deltaVal)) && Math.abs(Number(deltaVal)) > 0;
            return (
              <div key={`${label}-${idx}`} className="grid grid-cols-1 gap-2 rounded-md border border-border bg-surface-soft p-3.5 sm:grid-cols-4 sm:items-center">
                <div className="text-xs font-semibold text-on-surface">{label}</div>
                <div className="text-xs text-on-surface-muted">
                  <span>{block.left_label_zh || (locale === 'en' ? 'Baseline' : '基准金额')}：</span>
                  <Numeric value={formatDeliverableValue(leftVal, 'currency_decimal', cur)} className="font-medium text-on-surface" />
                </div>
                <div className="text-xs text-on-surface-muted">
                  <span>{block.right_label_zh || (locale === 'en' ? 'Booked' : '对照金额')}：</span>
                  <Numeric value={formatDeliverableValue(rightVal, 'currency_decimal', cur)} className="font-medium text-on-surface" />
                </div>
                <div className="text-xs sm:text-right">
                  <span className="text-on-surface-muted">{locale === 'en' ? 'Delta: ' : '差额：'}</span>
                  <Numeric value={formatDeliverableValue(deltaVal, 'currency_decimal', cur)} className={`font-semibold ${hasDiff ? 'text-warning' : 'text-success'}`} />
                </div>
              </div>
            );
          })}
        </div>
      )}
    </HairlineCard>
  );
}

export function ActionBoardBlock({ block, data, locale }: { readonly block: BlockOf<'action_board'>; readonly data: DataRoot; readonly locale: Locale }): React.JSX.Element {
  const rawActions = resolveJsonPointer(data, block.actions_pointer);
  const actions = Array.isArray(rawActions) ? rawActions : [];
  const cur = strVal(resolveJsonPointer(data, block.currency_pointer ?? '/deterministic_outputs/kpis/base_currency')) || undefined;
  const prioTone = (p: string): BadgeTone => (p === 'P0' ? 'error' : p === 'P1' ? 'warning' : p === 'P2' ? 'primary' : 'neutral');
  return (
    <HairlineCard data-block-type="action_board" className="p-5">
      <div className="flex flex-wrap items-center justify-between gap-2">
        <h3 className="text-sm font-semibold text-on-surface">{pickTitle(block, locale, '只读经营复核建议', 'Read-only advisory actions')}</h3>
        <StatusBadge tone="neutral">{locale === 'en' ? 'Advisory only · No writes' : '只读建议 · 零写入动作'}</StatusBadge>
      </div>
      {actions.length === 0 ? (
        <p className="mt-3 text-xs text-on-surface-muted">{locale === 'en' ? 'No follow-up actions required.' : '本期无待处理调账建议。'}</p>
      ) : (
        <ul className="mt-3 space-y-2.5">
          {actions.map((item, idx) => {
            const priority = strVal(resolveJsonPointer(item, block.priority_field_pointer)) || 'P2';
            const summary = strVal(resolveJsonPointer(item, block.summary_field_pointer));
            const owner = strVal(resolveJsonPointer(item, block.owner_role_field_pointer));
            const impact = block.impact_field_pointer ? resolveJsonPointer(item, block.impact_field_pointer) : undefined;
            return (
              <li key={`${priority}-${idx}`} className="rounded-md border border-border bg-surface-soft p-3.5">
                <div className="flex flex-wrap items-center justify-between gap-2">
                  <div className="flex flex-wrap items-center gap-2">
                    <StatusBadge tone={prioTone(priority)}>{priority}</StatusBadge>
                    {owner && <span className="text-xs font-medium text-on-surface-muted">{owner}</span>}
                  </div>
                  {impact !== undefined && impact !== null && impact !== '' && (
                    <Numeric value={formatDeliverableValue(impact, 'currency_decimal', cur)} className="text-xs font-semibold text-on-surface" />
                  )}
                </div>
                <p className="mt-2 text-xs leading-relaxed text-on-surface">{summary}</p>
              </li>
            );
          })}
        </ul>
      )}
    </HairlineCard>
  );
}

export function EvidencePassportBlock({ block, data, locale }: { readonly block: BlockOf<'evidence_passport'>; readonly data: DataRoot; readonly locale: Locale }): React.JSX.Element {
  const rows: readonly { readonly k: string; readonly v: string; readonly mono?: boolean }[] = [
    { k: locale === 'en' ? 'Sample size' : '样本规模', v: strVal(resolveJsonPointer(data, block.sample_size_pointer)) || '—' },
    { k: locale === 'en' ? 'Period window' : '统计周期', v: strVal(resolveJsonPointer(data, block.period_window_pointer)) || '—' },
    { k: locale === 'en' ? 'Data completeness' : '数据完整度', v: strVal(resolveJsonPointer(data, block.data_completeness_pointer)) || '—' },
    { k: locale === 'en' ? 'Methodology' : '核算方法', v: strVal(resolveJsonPointer(data, block.methodology_pointer)) || '—' },
    { k: locale === 'en' ? 'Abstention boundaries' : '拒答与适用边界', v: strVal(resolveJsonPointer(data, block.abstention_boundaries_pointer)) || '—' },
    { k: locale === 'en' ? 'Input snapshot SHA-256' : '输入快照摘要 (SHA-256)', v: strVal(resolveJsonPointer(data, block.content_digest_pointer)) || '—', mono: true },
  ];
  const stmt = locale === 'en'
    ? block.non_equivalence_statement_en || block.non_equivalence_statement_zh || 'Read-only deterministic verification output; not an automated accounting posting or audit attestation.'
    : block.non_equivalence_statement_zh || '本工作流产出为只读核验报告，所有数值来自确定性算子，不构成自动入账执行或外部审计鉴证结论。';
  return (
    <HairlineCard tinted data-block-type="evidence_passport" className="p-5">
      <h3 className="text-sm font-semibold text-on-surface">{pickTitle(block, locale, '核算证据护照与边界声明', 'Evidence passport')}</h3>
      <dl className="mt-3 grid grid-cols-1 gap-2.5 sm:grid-cols-2">
        {rows.map((r) => (
          <div key={r.k} className="rounded-md border border-border bg-surface p-3">
            <dt className="text-[11px] font-medium text-on-surface-muted">{r.k}</dt>
            <dd className={`mt-1 text-xs text-on-surface ${r.mono ? 'break-all font-mono tabular-nums' : ''}`}>{r.v}</dd>
          </div>
        ))}
      </dl>
      <p className="mt-3 rounded-md border border-border bg-surface p-3 text-xs leading-relaxed text-on-surface-muted">{stmt}</p>
    </HairlineCard>
  );
}

export function FileDownloadsBlock({ block, data, locale, deliverables }: { readonly block: BlockOf<'file_downloads'>; readonly data: DataRoot; readonly locale: Locale; readonly deliverables: readonly StoreDeliverableItemDto[] }): React.JSX.Element {
  return (
    <HairlineCard data-block-type="file_downloads" className="p-5">
      <h3 className="text-sm font-semibold text-on-surface">{pickTitle(block, locale, '对账成果与底稿下载', 'Deliverable downloads')}</h3>
      <div className="mt-3 space-y-2.5">
        {block.artifacts.map((art) => {
          const matched = deliverables.find((d) => d.kind === art.deliverable_kind);
          const resolvedName = strVal(resolveJsonPointer(data, art.filename_pointer)) || matched?.filename || `${art.artifact_id}.${art.format ?? 'dat'}`;
          const usable = isSignedDownloadLinkUsable(matched?.url);
          const fmtTag = (art.format || matched?.format || '').toUpperCase();
          return (
            <div key={art.artifact_id} className="flex flex-col justify-between gap-2 rounded-md border border-border bg-surface-soft p-3.5 sm:flex-row sm:items-center">
              <div className="min-w-0">
                <div className="flex flex-wrap items-center gap-2">
                  <span className="text-xs font-semibold text-on-surface">{locale === 'en' ? art.label_en || art.label_zh : art.label_zh}</span>
                  {fmtTag && <StatusBadge tone="neutral">{fmtTag}</StatusBadge>}
                </div>
                <div className="mt-1 truncate font-mono text-[11px] text-on-surface-muted">{resolvedName}{matched?.sizeLabel ? ` (${matched.sizeLabel})` : ''}</div>
              </div>
              {usable ? (
                <a href={matched!.url!} target="_blank" rel="noopener noreferrer" className="inline-flex min-h-[36px] shrink-0 items-center justify-center rounded-full border border-border bg-surface px-3.5 text-xs font-medium text-primary-text hover:bg-surface-tint">{locale === 'en' ? 'Download' : '下载文件'}</a>
              ) : (
                <StatusBadge tone="neutral">{locale === 'en' ? 'Signed link unavailable' : '签名链接暂不可用'}</StatusBadge>
              )}
            </div>
          );
        })}
      </div>
    </HairlineCard>
  );
}
