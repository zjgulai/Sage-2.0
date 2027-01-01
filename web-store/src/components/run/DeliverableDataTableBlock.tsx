'use client';

import React, { useMemo, useState } from 'react';
import type { Locale } from '@/lib/i18n';
import {
  formatDeliverableValue,
  resolveJsonPointer,
  type DeliverableBlockDto,
  type DeliverableTableColumnDto,
} from '@/lib/workflow-schema-types';
import { Numeric } from '@/components/ui/Numeric';
import { HairlineCard, StatusBadge } from '@/components/ui/Primitives';

type DataTableBlockDto = Extract<DeliverableBlockDto, { block_type: 'data_table' }>;

const PAGE_SIZE = 10;
const NUMERIC_KINDS = new Set(['currency_decimal', 'currency', 'percent_decimal', 'percent', 'ratio_decimal', 'number', 'decimal']);
const isNumericCol = (c: DeliverableTableColumnDto): boolean => c.align === 'right' || (c.value_kind !== undefined && NUMERIC_KINDS.has(c.value_kind));
const isVarianceCol = (c: DeliverableTableColumnDto): boolean => /variance|delta|adjustment/i.test(c.col_key);

function toFiniteNumber(val: unknown): number | null {
  if (typeof val === 'number' && Number.isFinite(val)) return val;
  if (typeof val === 'string' && val.trim() !== '') {
    const parsed = Number(val.replace(/,/g, '').replace(/%$/, ''));
    if (Number.isFinite(parsed)) return parsed;
  }
  return null;
}

export function DeliverableDataTableBlock({
  block,
  data,
  locale,
}: {
  readonly block: DataTableBlockDto;
  readonly data: Readonly<Record<string, unknown>>;
  readonly locale: Locale;
}): React.JSX.Element {
  const [query, setQuery] = useState('');
  const [sortCol, setSortCol] = useState<string | null>(null);
  const [sortDir, setSortDir] = useState<'asc' | 'desc'>('desc');
  const [page, setPage] = useState(1);

  const rawRows = resolveJsonPointer(data, block.rows_pointer);
  const rows = useMemo(() => (Array.isArray(rawRows) ? rawRows : []), [rawRows]);
  const baseCurrencyVal = resolveJsonPointer(data, '/deterministic_outputs/kpis/base_currency');
  const baseCurrency = typeof baseCurrencyVal === 'string' && baseCurrencyVal ? baseCurrencyVal : undefined;
  const hasDeterministic = block.columns.some((c) => c.provenance_kind === 'deterministic_op');

  const filteredRows = useMemo(() => {
    const q = query.trim().toLowerCase();
    if (!q) return rows;
    return rows.filter((row) =>
      block.columns.some((col) => {
        const val = resolveJsonPointer(row, col.cell_pointer);
        return val !== null && val !== undefined && String(val).toLowerCase().includes(q);
      }),
    );
  }, [rows, query, block.columns]);

  const sortedRows = useMemo(() => {
    if (!sortCol) return filteredRows;
    const colDef = block.columns.find((c) => c.col_key === sortCol);
    if (!colDef) return filteredRows;
    const numeric = isNumericCol(colDef);
    const mult = sortDir === 'asc' ? 1 : -1;
    return [...filteredRows].sort((a, b) => {
      const va = resolveJsonPointer(a, colDef.cell_pointer);
      const vb = resolveJsonPointer(b, colDef.cell_pointer);
      if (numeric) {
        return ((toFiniteNumber(va) ?? Number.NEGATIVE_INFINITY) - (toFiniteNumber(vb) ?? Number.NEGATIVE_INFINITY)) * mult;
      }
      return String(va ?? '').localeCompare(String(vb ?? '')) * mult;
    });
  }, [filteredRows, sortCol, sortDir, block.columns]);

  const totalPages = Math.max(1, Math.ceil(sortedRows.length / PAGE_SIZE));
  const safePage = Math.min(page, totalPages);
  const pageRows = sortedRows.slice((safePage - 1) * PAGE_SIZE, safePage * PAGE_SIZE);

  const toggleSort = (colKey: string) => {
    if (sortCol === colKey) setSortDir((d) => (d === 'asc' ? 'desc' : 'asc'));
    else { setSortCol(colKey); setSortDir('desc'); }
    setPage(1);
  };

  const title = locale === 'en' ? block.title_en || block.title_zh || 'Data table' : block.title_zh || block.title_en || '明细数据表';
  const emptyText = locale === 'en' ? block.empty_text_en || block.empty_text_zh || 'No rows available.' : block.empty_text_zh || '暂无明细记录';

  return (
    <HairlineCard data-block-type="data_table" className="p-5">
      <div className="flex flex-col justify-between gap-3 sm:flex-row sm:items-center">
        <div className="flex flex-wrap items-center gap-2">
          <h3 className="text-sm font-semibold text-on-surface">{title}</h3>
          {hasDeterministic && <StatusBadge tone="primary">{locale === 'en' ? 'Deterministic op' : '确定性算子'}</StatusBadge>}
          <StatusBadge tone="neutral">{`${filteredRows.length} ${locale === 'en' ? 'rows' : '条'}`}</StatusBadge>
        </div>
        {rows.length > 0 && (
          <input
            type="search"
            value={query}
            onChange={(e) => { setQuery(e.target.value); setPage(1); }}
            aria-label={locale === 'en' ? `Filter ${title}` : `筛选${title}`}
            placeholder={locale === 'en' ? 'Filter rows...' : '按批次、编码或归因筛选...'}
            className="min-h-[34px] w-full rounded-full border border-border bg-surface-soft px-3.5 text-xs text-on-surface placeholder:text-on-surface-muted sm:w-60"
          />
        )}
      </div>

      {pageRows.length === 0 ? (
        <p className="mt-4 text-xs text-on-surface-muted">{emptyText}</p>
      ) : (
        <div className="mt-3 overflow-x-auto rounded-md border border-border">
          <table className="w-full border-collapse text-xs">
            <thead className="bg-surface-soft text-on-surface-muted">
              <tr>
                {block.columns.map((col) => {
                  const numeric = isNumericCol(col);
                  const active = sortCol === col.col_key;
                  const alignCls = col.align === 'center' ? 'text-center' : numeric ? 'text-right' : 'text-left';
                  return (
                    <th
                      key={col.col_key}
                      scope="col"
                      aria-sort={active ? (sortDir === 'asc' ? 'ascending' : 'descending') : 'none'}
                      className={`whitespace-nowrap border-b border-border px-3 py-2.5 font-medium ${alignCls}`}
                    >
                      <button type="button" onClick={() => toggleSort(col.col_key)} className="inline-flex items-center gap-1 hover:text-on-surface">
                        <span>{locale === 'en' ? col.header_en || col.header_zh : col.header_zh}</span>
                        {active && <span aria-hidden="true">{sortDir === 'asc' ? '↑' : '↓'}</span>}
                      </button>
                    </th>
                  );
                })}
              </tr>
            </thead>
            <tbody className="divide-y divide-border bg-surface">
              {pageRows.map((row, rowIdx) => (
                <tr key={rowIdx} className="hover:bg-surface-soft">
                  {block.columns.map((col) => {
                    const rawVal = resolveJsonPointer(row, col.cell_pointer);
                    const numeric = isNumericCol(col);
                    const formatted = formatDeliverableValue(rawVal, col.value_kind, baseCurrency);
                    const num = numeric ? toFiniteNumber(rawVal) : null;
                    const highlight = isVarianceCol(col) && num !== null && Math.abs(num) > 0;
                    const alignCls = col.align === 'center' ? 'text-center' : numeric ? 'text-right tabular-nums' : 'text-left';
                    return (
                      <td key={col.col_key} className={`whitespace-nowrap px-3 py-2.5 text-on-surface ${alignCls}`}>
                        {col.value_kind === 'badge' ? (
                          <StatusBadge tone="neutral">{formatted}</StatusBadge>
                        ) : numeric ? (
                          <Numeric value={formatted} className={highlight ? 'rounded-sm bg-warning-soft px-1.5 py-0.5 font-semibold text-warning' : ''} />
                        ) : (
                          formatted
                        )}
                      </td>
                    );
                  })}
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}

      {totalPages > 1 && (
        <div className="mt-3 flex items-center justify-between text-xs text-on-surface-muted">
          <Numeric value={`${safePage} / ${totalPages}`} />
          <div className="flex items-center gap-2">
            <button
              type="button"
              disabled={safePage <= 1}
              onClick={() => setPage((p) => Math.max(1, p - 1))}
              className="min-h-[32px] rounded-full border border-border bg-surface px-3 font-medium text-on-surface hover:bg-surface-soft disabled:opacity-50"
            >
              {locale === 'en' ? 'Previous' : '上一页'}
            </button>
            <button
              type="button"
              disabled={safePage >= totalPages}
              onClick={() => setPage((p) => Math.min(totalPages, p + 1))}
              className="min-h-[32px] rounded-full border border-border bg-surface px-3 font-medium text-on-surface hover:bg-surface-soft disabled:opacity-50"
            >
              {locale === 'en' ? 'Next' : '下一页'}
            </button>
          </div>
        </div>
      )}
    </HairlineCard>
  );
}
