'use client';

import React from 'react';
import type { Locale } from '@/lib/i18n';
import { formatDeliverableValue, resolveJsonPointer, type DeliverableBlockDto } from '@/lib/workflow-schema-types';
import { HairlineCard, StatusBadge } from '@/components/ui/Primitives';

type ChartSpecBlockDto = Extract<DeliverableBlockDto, { block_type: 'chart_spec' }>;

const VB_W = 640;
const VB_H = 260;
const PAD = { top: 28, right: 24, bottom: 48, left: 68 } as const;
const PLOT_W = VB_W - PAD.left - PAD.right;
const PLOT_H = VB_H - PAD.top - PAD.bottom;

function toNum(v: unknown): number {
  if (typeof v === 'number' && Number.isFinite(v)) return v;
  const n = Number(String(v ?? '').replace(/,/g, ''));
  return Number.isFinite(n) ? n : 0;
}

function shortLabel(v: unknown, max = 10): string {
  const s = String(v ?? '').trim();
  return s.length > max ? `${s.slice(0, max - 1)}…` : s;
}

function makeScaleY(values: readonly number[]): { readonly yOf: (v: number) => number; readonly ticks: readonly number[] } {
  let min = Math.min(0, ...values);
  let max = Math.max(0, ...values);
  if (min === max) max = min + 1;
  const pad = (max - min) * 0.1;
  min = min < 0 ? min - pad : 0;
  max = max > 0 ? max + pad : 0;
  const span = max - min || 1;
  return { yOf: (v: number) => PAD.top + PLOT_H - ((v - min) / span) * PLOT_H, ticks: [min, min + span / 2, max] };
}

function renderGrid(ticks: readonly number[], yOf: (v: number) => number, currency?: string): React.JSX.Element {
  return (
    <g>
      {ticks.map((tick, idx) => {
        const y = yOf(tick);
        return (
          <g key={idx}>
            <line x1={PAD.left} x2={VB_W - PAD.right} y1={y} y2={y} stroke="var(--color-border)" strokeDasharray="3 3" />
            <text x={PAD.left - 8} y={y + 3} textAnchor="end" fontSize="10" fill="var(--color-on-surface-muted)">
              {formatDeliverableValue(tick, currency ? 'currency_decimal' : 'number', currency)}
            </text>
          </g>
        );
      })}
      <line x1={PAD.left} x2={VB_W - PAD.right} y1={yOf(0)} y2={yOf(0)} stroke="var(--color-on-surface-muted)" strokeWidth="1" />
    </g>
  );
}

function renderBarsOrWaterfall(
  rows: readonly unknown[],
  block: ChartSpecBlockDto,
  mode: 'bar' | 'waterfall',
  currency?: string,
): React.JSX.Element {
  let running = 0;
  const items = rows.map((row, idx) => {
    const label = shortLabel(resolveJsonPointer(row, block.x_field_pointer) ?? `#${idx + 1}`, 9);
    const val = toNum(resolveJsonPointer(row, block.y_field_pointer));
    const kind = String(resolveJsonPointer(row, block.kind_field_pointer) ?? '');
    if (mode === 'bar') return { label, start: 0, end: val, display: val, fill: val >= 0 ? 'var(--color-primary)' : 'var(--color-error)' };
    if (kind === 'subtotal' || kind === 'total') {
      running = val;
      return { label, start: 0, end: val, display: val, fill: 'var(--color-primary)' };
    }
    const delta = kind === 'deduction' && val > 0 ? -val : val;
    const start = running;
    const end = running + delta;
    running = end;
    return { label, start, end, display: delta, fill: delta >= 0 ? 'var(--color-success)' : 'var(--color-error)' };
  });

  const scale = makeScaleY(items.flatMap((it) => [it.start, it.end]));
  const step = PLOT_W / Math.max(1, items.length);
  const barW = Math.max(14, Math.min(48, step * 0.56));

  return (
    <>
      {renderGrid(scale.ticks, scale.yOf, currency)}
      {items.map((it, idx) => {
        const cx = PAD.left + step * idx + step / 2;
        const x = cx - barW / 2;
        const yTop = scale.yOf(Math.max(it.start, it.end));
        const yBot = scale.yOf(Math.min(it.start, it.end));
        const h = Math.max(2, yBot - yTop);
        const nextCx = PAD.left + step * (idx + 1) + step / 2;
        const valY = it.display >= 0 ? Math.max(14, yTop - 6) : Math.min(VB_H - PAD.bottom - 4, yBot + 12);
        return (
          <g key={`${it.label}-${idx}`}>
            {mode === 'waterfall' && idx + 1 < items.length && (
              <line x1={x + barW} x2={nextCx - barW / 2} y1={scale.yOf(it.end)} y2={scale.yOf(it.end)} stroke="var(--color-border)" strokeDasharray="2 2" />
            )}
            <rect x={x} y={yTop} width={barW} height={h} rx={3} fill={it.fill} />
            <text x={cx} y={valY} textAnchor="middle" fontSize="10" fill="var(--color-on-surface)">
              {formatDeliverableValue(it.display, currency ? 'currency_decimal' : 'number', currency)}
            </text>
            <text x={cx} y={VB_H - PAD.bottom + 18} textAnchor="middle" fontSize="10" fill="var(--color-on-surface-muted)">
              {it.label}
            </text>
          </g>
        );
      })}
    </>
  );
}

function renderLine(rows: readonly unknown[], block: ChartSpecBlockDto, currency?: string): React.JSX.Element {
  const pts = rows.map((row, idx) => ({
    label: shortLabel(resolveJsonPointer(row, block.x_field_pointer) ?? `#${idx + 1}`, 8),
    yVal: toNum(resolveJsonPointer(row, block.y_field_pointer)),
  }));
  const scale = makeScaleY(pts.map((p) => p.yVal));
  const dx = pts.length > 1 ? PLOT_W / (pts.length - 1) : 0;
  const coords = pts.map((p, i) => ({
    ...p,
    cx: pts.length > 1 ? PAD.left + dx * i : PAD.left + PLOT_W / 2,
    cy: scale.yOf(p.yVal),
  }));
  return (
    <>
      {renderGrid(scale.ticks, scale.yOf, currency)}
      <polyline fill="none" stroke="var(--color-primary)" strokeWidth="2.5" points={coords.map((c) => `${c.cx.toFixed(1)},${c.cy.toFixed(1)}`).join(' ')} />
      {coords.map((c, idx) => (
        <g key={`${c.label}-${idx}`}>
          <circle cx={c.cx} cy={c.cy} r={4} fill="var(--color-primary)" stroke="var(--color-surface)" strokeWidth="1.5" />
          <text x={c.cx} y={Math.max(14, c.cy - 8)} textAnchor="middle" fontSize="10" fill="var(--color-on-surface)">
            {formatDeliverableValue(c.yVal, currency ? 'currency_decimal' : 'number', currency)}
          </text>
          <text x={c.cx} y={VB_H - PAD.bottom + 18} textAnchor="middle" fontSize="10" fill="var(--color-on-surface-muted)">{c.label}</text>
        </g>
      ))}
    </>
  );
}

function renderQuadrant(rows: readonly unknown[], block: ChartSpecBlockDto): React.JSX.Element {
  const pts = rows.map((row, idx) => ({
    x: toNum(resolveJsonPointer(row, block.x_field_pointer)),
    y: toNum(resolveJsonPointer(row, block.y_field_pointer)),
    label: shortLabel(resolveJsonPointer(row, block.label_field_pointer ?? '/label_zh') ?? `#${idx + 1}`, 8),
  }));
  const xs = pts.map((p) => p.x);
  const ys = pts.map((p) => p.y);
  const minX = Math.min(...xs);
  const minY = Math.min(...ys);
  const spanX = Math.max(...xs) - minX || 1;
  const spanY = Math.max(...ys) - minY || 1;
  const xOf = (v: number) => PAD.left + 16 + ((v - minX) / spanX) * (PLOT_W - 32);
  const yOf = (v: number) => PAD.top + PLOT_H - 12 - ((v - minY) / spanY) * (PLOT_H - 24);
  const midX = PAD.left + PLOT_W / 2;
  const midY = PAD.top + PLOT_H / 2;
  return (
    <>
      <rect x={PAD.left} y={PAD.top} width={PLOT_W} height={PLOT_H} fill="var(--color-surface-soft)" stroke="var(--color-border)" />
      <line x1={midX} x2={midX} y1={PAD.top} y2={PAD.top + PLOT_H} stroke="var(--color-border)" strokeDasharray="4 3" />
      <line x1={PAD.left} x2={PAD.left + PLOT_W} y1={midY} y2={midY} stroke="var(--color-border)" strokeDasharray="4 3" />
      {pts.map((p, idx) => {
        const cx = xOf(p.x);
        const cy = yOf(p.y);
        const fill = cx >= midX && cy <= midY ? 'var(--color-success)' : cx < midX && cy > midY ? 'var(--color-error)' : 'var(--color-primary)';
        return (
          <g key={`${p.label}-${idx}`}>
            <circle cx={cx} cy={cy} r={5.5} fill={fill} stroke="var(--color-surface)" strokeWidth="1.5" />
            <text x={cx + 8} y={cy + 3} fontSize="10" fill="var(--color-on-surface)">{p.label}</text>
          </g>
        );
      })}
    </>
  );
}

export function DeliverableSvgChartBlock({
  block,
  data,
  locale,
}: {
  readonly block: ChartSpecBlockDto;
  readonly data: Readonly<Record<string, unknown>>;
  readonly locale: Locale;
}): React.JSX.Element {
  const rawSeries = resolveJsonPointer(data, block.series_pointer);
  const rows = Array.isArray(rawSeries) ? rawSeries : [];
  const curVal = resolveJsonPointer(data, block.currency_pointer);
  const currency = typeof curVal === 'string' && curVal ? curVal : undefined;
  const title = locale === 'en' ? block.title_en || block.title_zh || 'Chart' : block.title_zh || block.title_en || '图表视图';
  const kind = block.chart_type === 'waterfall' || block.chart_type === 'line' || block.chart_type === 'quadrant' ? block.chart_type : 'bar';

  return (
    <HairlineCard data-block-type="chart_spec" data-chart-type={kind} className="p-5">
      <div className="flex flex-wrap items-center justify-between gap-2">
        <h3 className="text-sm font-semibold text-on-surface">{title}</h3>
        <div className="flex flex-wrap items-center gap-1.5">
          {block.provenance_kind === 'deterministic_op' && (
            <StatusBadge tone="primary">{locale === 'en' ? 'Deterministic op' : '确定性算子'}</StatusBadge>
          )}
          <StatusBadge tone="neutral">{kind}</StatusBadge>
        </div>
      </div>
      {rows.length === 0 ? (
        <p className="mt-3 text-xs text-on-surface-muted">{locale === 'en' ? 'No chart series available.' : '暂无可视化图表数据。'}</p>
      ) : (
        <div className="mt-3 overflow-x-auto">
          <svg
            role="img"
            aria-label={title}
            viewBox={`0 0 ${VB_W} ${VB_H}`}
            className="h-auto w-full min-w-[360px] tabular-nums"
            style={{ fontVariantNumeric: 'tabular-nums lining-nums' }}
          >
            <title>{title}</title>
            {kind === 'line' ? renderLine(rows, block, currency) : kind === 'quadrant' ? renderQuadrant(rows, block) : renderBarsOrWaterfall(rows, block, kind, currency)}
          </svg>
        </div>
      )}
    </HairlineCard>
  );
}
