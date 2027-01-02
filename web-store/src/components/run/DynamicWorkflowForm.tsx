'use client';

import React from 'react';
import type { Locale } from '@/lib/i18n';
import {
  isTabularUploadProperty,
  type WorkflowInputPropertyDto,
  type WorkflowInputSchemaDto,
} from '@/lib/workflow-schema-types';
import { buildWorkflowXlsxTemplateUrl } from '@/lib/workflow-trial-api';
import { StatusBadge } from '@/components/ui/Primitives';

export interface WfTableUploadEntry {
  readonly fileId: string;
  readonly filename: string;
  readonly format: 'csv' | 'xlsx';
  readonly summary?: string;
}

export interface DynamicWorkflowFormProps {
  readonly locale: Locale;
  readonly workflowSlug?: string;
  readonly schema: WorkflowInputSchemaDto;
  readonly values: Readonly<Record<string, unknown>>;
  readonly uploads: Readonly<Record<string, WfTableUploadEntry>>;
  readonly slotErrors?: Readonly<Record<string, string>>;
  readonly uploadingSlot?: string | null;
  readonly disabled?: boolean;
  readonly onChange: (fieldKey: string, value: unknown) => void;
  readonly onUploadTableSlot: (slotKey: string, file: File) => void;
}

const FIELD_LABELS: Readonly<Record<string, readonly [string, string]>> = {
  base_currency: ['核算基准币种', 'Reporting Base Currency'],
  settlement_period: ['核算账期 (YYYY-MM)', 'Settlement Period (YYYY-MM)'],
  fx_basis: ['汇率折算口径', 'FX Translation Basis'],
  variance_materiality_threshold: ['重大差异判定阈值', 'Materiality Threshold'],
  brand_alias: ['店铺或品牌代称（可选）', 'Storefront / Brand Alias (Optional)'],
  orders_table: ['订单交易明细表', 'Orders Transactions Table'],
  settlement_table: ['平台结算批次表', 'Marketplace Settlement Table'],
  cost_pool_table: ['公共费用池分摊表', 'Shared Cost Pool Table'],
};

function fieldLabel(key: string, locale: Locale): string {
  const pair = FIELD_LABELS[key];
  return pair ? (locale === 'en' ? pair[1] : pair[0]) : key.replace(/_/g, ' ');
}

function resolveScalarProperty(prop: WorkflowInputPropertyDto, defs?: Readonly<Record<string, unknown>>): WorkflowInputPropertyDto {
  if (!prop.$ref || isTabularUploadProperty(prop)) return prop;
  const refName = prop.$ref.startsWith('#/$defs/') ? prop.$ref.slice(8) : '';
  const raw = refName ? defs?.[refName] : undefined;
  const d = raw && typeof raw === 'object' && !Array.isArray(raw) ? (raw as Record<string, unknown>) : null;
  if (d) {
    return {
      ...(typeof d.type === 'string' ? { type: d.type } : {}), ...(typeof d.pattern === 'string' ? { pattern: d.pattern } : {}),
      ...(typeof d.format === 'string' ? { format: d.format } : {}), ...(d.default !== undefined ? { default: d.default } : {}),
      ...(Array.isArray(d.enum) ? { enum: d.enum.filter((x): x is string => typeof x === 'string') } : {}),
      ...(typeof d.minimum === 'number' ? { minimum: d.minimum } : {}), ...(typeof d.maximum === 'number' ? { maximum: d.maximum } : {}),
      ...prop,
    };
  }
  return prop.$ref.endsWith('/DecimalString') ? { type: 'string', pattern: '^-?(?:0|[1-9]\\d*)(?:\\.\\d{1,6})?$', ...prop } : prop;
}

export function isScalarProperty(prop: WorkflowInputPropertyDto, defs?: Readonly<Record<string, unknown>>): boolean {
  if (isTabularUploadProperty(prop)) return false;
  const r = resolveScalarProperty(prop, defs);
  return (Array.isArray(r.enum) && r.enum.length > 0) || r.type === 'string' || r.type === 'number' || r.type === 'integer' || r.type === 'boolean';
}

export function buildInitialDynamicFormValues(schema: WorkflowInputSchemaDto): Record<string, unknown> {
  const initial: Record<string, unknown> = {};
  for (const [key, rawProp] of Object.entries(schema.properties)) {
    if (!isScalarProperty(rawProp, schema.$defs)) continue;
    const prop = resolveScalarProperty(rawProp, schema.$defs);
    if (prop.default !== undefined) initial[key] = prop.default;
    else if (Array.isArray(prop.enum) && prop.enum.length > 0) initial[key] = prop.enum[0];
    else if (prop.type === 'boolean') initial[key] = false;
    else if (prop.type === 'string') {
      const pat = prop.pattern ?? '', desc = prop.description ?? '';
      if (pat.includes('20\\d{2}') || desc.includes('YYYY-MM') || key.includes('period')) initial[key] = '2026-12';
      else if (pat === '^0\\.\\d{2,4}$') initial[key] = '0.0050';
      else if (rawProp.$ref?.endsWith('/DecimalString')) initial[key] = key.includes('rate') ? '0.10' : key.includes('threshold') ? '10.00' : '0.00';
      else if (key.includes('materiality') || key.includes('threshold')) initial[key] = '0.0050';
      else initial[key] = '';
    } else if (prop.type === 'number' || prop.type === 'integer') {
      initial[key] = typeof prop.minimum === 'number' ? prop.minimum : '';
    }
  }
  return initial;
}

export function buildCsvTemplateContent(columns: readonly string[]): string {
  const escaped = columns.map((c) => (/[",\n\r]/.test(c) ? `"${c.replace(/"/g, '""')}"` : c));
  return `\ufeff${escaped.join(',')}\n`;
}

function downloadCsvTemplate(slotKey: string, columns: readonly string[]): void {
  if (typeof window === 'undefined' || typeof document === 'undefined') return;
  const blob = new Blob([buildCsvTemplateContent(columns)], { type: 'text/csv;charset=utf-8' });
  const url = URL.createObjectURL(blob);
  const anchor = document.createElement('a');
  anchor.href = url;
  anchor.download = `${slotKey}-template.csv`;
  document.body.appendChild(anchor);
  anchor.click();
  document.body.removeChild(anchor);
  URL.revokeObjectURL(url);
}

export function DynamicWorkflowForm({
  locale,
  workflowSlug,
  schema,
  values,
  uploads,
  slotErrors = {},
  uploadingSlot = null,
  disabled = false,
  onChange,
  onUploadTableSlot,
}: DynamicWorkflowFormProps): React.JSX.Element {
  const isEn = locale === 'en';
  const requiredSet = new Set(schema.required);
  const entries = Object.entries(schema.properties);
  const scalarEntries = entries
    .filter(([, prop]) => isScalarProperty(prop, schema.$defs))
    .map(([key, prop]) => [key, resolveScalarProperty(prop, schema.$defs)] as const);
  const tabularEntries = entries.filter(([, prop]) => isTabularUploadProperty(prop));

  return (
    <div data-dynamic-workflow-form="true" className="space-y-5">
      {scalarEntries.length > 0 && (
        <div className="rounded-md border border-border bg-surface p-4">
          <div className="text-xs font-semibold text-on-surface sm:text-sm">
            {isEn ? 'Structured Parameters' : '结构化核算参数'}
          </div>
          <div className="mt-3 grid grid-cols-1 gap-4 sm:grid-cols-2">
            {scalarEntries.map(([key, prop]) => {
              const required = requiredSet.has(key);
              const val = values[key];
              const inputId = `wf-field-${key}`;
              const inputCls = 'min-h-[40px] w-full rounded border border-border bg-surface-soft px-3 text-xs text-on-surface';
              return (
                <div key={key} className="space-y-1.5">
                  <label htmlFor={inputId} className="flex items-center gap-1.5 text-xs font-semibold text-on-surface">
                    <span>{fieldLabel(key, locale)}</span>
                    {required && <span aria-hidden="true" className="text-error">*</span>}
                  </label>
                  {Array.isArray(prop.enum) && prop.enum.length > 0 ? (
                    <select id={inputId} required={required} disabled={disabled} value={String(val ?? prop.enum[0] ?? '')} onChange={(e) => onChange(key, e.target.value)} className={inputCls}>
                      {prop.enum.map((opt) => (
                        <option key={String(opt)} value={String(opt)}>{String(opt)}</option>
                      ))}
                    </select>
                  ) : prop.type === 'boolean' ? (
                    <label className="inline-flex min-h-[40px] items-center gap-2 text-xs text-on-surface">
                      <input id={inputId} type="checkbox" disabled={disabled} checked={Boolean(val)} onChange={(e) => onChange(key, e.target.checked)} className="h-4 w-4 rounded border-border" />
                      <span>{prop.description ?? key}</span>
                    </label>
                  ) : prop.type === 'number' || prop.type === 'integer' ? (
                    <input id={inputId} type="number" required={required} disabled={disabled} step={prop.type === 'integer' ? 1 : 'any'} min={prop.minimum} max={prop.maximum} value={val === undefined || val === null ? '' : String(val)} onChange={(e) => onChange(key, e.target.value === '' ? '' : Number(e.target.value))} className={`${inputCls} font-mono tabular-nums`} />
                  ) : (
                    <input id={inputId} type="text" required={required} disabled={disabled} pattern={prop.pattern} value={val === undefined || val === null ? '' : String(val)} onChange={(e) => onChange(key, e.target.value)} className={`${inputCls} font-mono tabular-nums`} />
                  )}
                  {(prop.description || prop.pattern) && prop.type !== 'boolean' && (
                    <p className="text-[11px] leading-relaxed text-on-surface-muted">
                      {prop.description}{prop.pattern ? ` (${prop.pattern})` : ''}
                    </p>
                  )}
                </div>
              );
            })}
          </div>
        </div>
      )}

      {tabularEntries.length > 0 && (
        <div className="space-y-3">
          {tabularEntries.map(([slotKey, prop]) => {
            const required = requiredSet.has(slotKey);
            const cols = prop['x-required-columns'] ?? [];
            const uploaded = uploads[slotKey];
            const slotErr = slotErrors[slotKey];
            const isBusy = uploadingSlot === slotKey;
            return (
              <div key={slotKey} data-tabular-slot={slotKey} className="rounded-md border border-dashed border-border bg-surface-soft p-4">
                <div className="flex flex-wrap items-center justify-between gap-2">
                  <div className="flex flex-wrap items-center gap-2">
                    <span className="text-xs font-semibold text-on-surface sm:text-sm">{fieldLabel(slotKey, locale)}</span>
                    <StatusBadge tone={required ? 'primary' : 'neutral'}>
                      {required ? (isEn ? 'Required' : '必填表') : (isEn ? 'Optional' : '可选表')}
                    </StatusBadge>
                  </div>
                  {cols.length > 0 && (
                    <div className="flex flex-wrap items-center gap-2">
                      {workflowSlug && (
                        <a href={buildWorkflowXlsxTemplateUrl(workflowSlug, slotKey, locale)} download data-xlsx-template-slot={slotKey} className="inline-flex min-h-[34px] items-center rounded-full border border-border bg-primary px-3 text-xs font-medium text-on-primary hover:bg-primary-hover">
                          {isEn ? 'Download .xlsx Template' : '下载标准 .xlsx 模板'}
                        </a>
                      )}
                      <button type="button" onClick={() => downloadCsvTemplate(slotKey, cols)} className="min-h-[34px] rounded-full border border-border bg-surface px-3 text-xs font-medium text-primary-text hover:bg-surface-tint">
                        {isEn ? 'Download CSV Template' : '下载标准空模板 CSV'}
                      </button>
                    </div>
                  )}
                </div>
                {prop.description && <p className="mt-1.5 text-xs text-on-surface-muted">{prop.description}</p>}
                {cols.length > 0 && (
                  <div className="mt-2.5 flex flex-wrap gap-1.5">
                    {cols.map((col) => (
                      <span key={col} className="rounded border border-border bg-surface px-2 py-0.5 font-mono text-[11px] text-on-surface-muted">
                        {col}
                      </span>
                    ))}
                  </div>
                )}
                <div className="mt-3 flex flex-wrap items-center gap-3">
                  <input type="file" accept=".csv,.xlsx" disabled={disabled || isBusy} aria-label={fieldLabel(slotKey, locale)} onChange={(e) => { const f = e.target.files?.[0]; if (f) onUploadTableSlot(slotKey, f); }} className="text-xs text-on-surface" />
                  <span className="text-[11px] text-on-surface-muted">{isEn ? 'CSV / XLSX <= 10 MB' : '支持 CSV / XLSX（单表 ≤ 10 MB）'}</span>
                </div>
                {isBusy && <p className="mt-2 text-xs text-primary-text">{isEn ? 'Uploading table…' : '正在校验并上传表格…'}</p>}
                {uploaded && (
                  <p className="mt-2 text-xs font-medium text-success">
                    {isEn ? 'Uploaded: ' : '已上传：'}<span className="font-mono">{uploaded.summary ?? uploaded.filename}</span>
                  </p>
                )}
                {slotErr && <p role="alert" className="mt-2 text-xs font-medium text-error">{slotErr}</p>}
              </div>
            );
          })}
        </div>
      )}
    </div>
  );
}
