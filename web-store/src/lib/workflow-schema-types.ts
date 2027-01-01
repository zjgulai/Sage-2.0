import { asBool, asRecord, asString } from './store-api-mappers.ts';

export interface WorkflowInputPropertyDto {
  readonly type?: string; readonly title?: string; readonly enum?: readonly string[];
  readonly pattern?: string; readonly format?: string; readonly description?: string;
  readonly default?: unknown; readonly minimum?: number; readonly maximum?: number;
  readonly minLength?: number; readonly maxLength?: number; readonly $ref?: string;
  readonly 'x-required-columns'?: readonly string[]; readonly 'x-missing-column-policy'?: string;
  readonly items?: Readonly<Record<string, unknown>>;
}

export interface WorkflowInputSchemaDto {
  readonly title: string; readonly description: string; readonly required: readonly string[];
  readonly properties: Readonly<Record<string, WorkflowInputPropertyDto>>;
  readonly $defs?: Readonly<Record<string, unknown>>;
}

export const ALLOWED_DELIVERABLE_BLOCK_TYPES = [
  'verdict_banner', 'kpi_strip', 'data_table', 'chart_spec',
  'action_board', 'diff_panel', 'evidence_passport', 'file_downloads',
] as const;
export type DeliverableBlockType = (typeof ALLOWED_DELIVERABLE_BLOCK_TYPES)[number];

export interface DeliverableKpiItemDto {
  readonly kpi_id: string; readonly label_zh: string; readonly label_en?: string;
  readonly value_pointer: string; readonly currency_pointer?: string; readonly delta_pointer?: string;
  readonly provenance_kind?: string; readonly operator_ref?: string; readonly format_kind?: string;
}
export interface DeliverableTableColumnDto {
  readonly col_key: string; readonly header_zh: string; readonly header_en?: string;
  readonly cell_pointer: string; readonly align?: 'left' | 'center' | 'right';
  readonly value_kind?: string; readonly provenance_kind?: string;
}
export interface DeliverableArtifactRefDto {
  readonly artifact_id: string; readonly label_zh: string; readonly label_en?: string;
  readonly deliverable_kind: string; readonly format?: string; readonly filename_pointer?: string;
}
interface BlockBase { readonly block_id: string; readonly title_zh?: string; readonly title_en?: string; }

export type DeliverableBlockDto =
  | (BlockBase & { readonly block_type: 'verdict_banner'; readonly verdict_pointer: string; readonly headline_pointer: string; readonly status_tone_pointer?: string; readonly severity_pointer?: string })
  | (BlockBase & { readonly block_type: 'kpi_strip'; readonly items: readonly DeliverableKpiItemDto[] })
  | (BlockBase & { readonly block_type: 'diff_panel'; readonly pairs_pointer: string; readonly label_field_pointer: string; readonly left_label_zh?: string; readonly left_value_pointer: string; readonly right_label_zh?: string; readonly right_value_pointer: string; readonly delta_value_pointer?: string; readonly currency_pointer?: string; readonly provenance_kind?: string })
  | (BlockBase & { readonly block_type: 'chart_spec'; readonly chart_type: string; readonly series_pointer: string; readonly x_field_pointer: string; readonly y_field_pointer: string; readonly kind_field_pointer?: string; readonly label_field_pointer?: string; readonly currency_pointer?: string; readonly provenance_kind?: string })
  | (BlockBase & { readonly block_type: 'data_table'; readonly rows_pointer: string; readonly empty_text_zh?: string; readonly empty_text_en?: string; readonly columns: readonly DeliverableTableColumnDto[] })
  | (BlockBase & { readonly block_type: 'action_board'; readonly actions_pointer: string; readonly priority_field_pointer: string; readonly summary_field_pointer: string; readonly owner_role_field_pointer?: string; readonly impact_field_pointer?: string; readonly currency_pointer?: string; readonly action_mode?: string; readonly external_write_buttons_allowed: false })
  | (BlockBase & { readonly block_type: 'evidence_passport'; readonly dismissible: false; readonly sample_size_pointer: string; readonly period_window_pointer: string; readonly methodology_pointer: string; readonly data_completeness_pointer: string; readonly abstention_boundaries_pointer: string; readonly content_digest_pointer: string; readonly non_equivalence_statement_zh?: string; readonly non_equivalence_statement_en?: string })
  | (BlockBase & { readonly block_type: 'file_downloads'; readonly artifacts: readonly DeliverableArtifactRefDto[] })
  | { readonly block_id: string; readonly block_type: 'unknown_fallback'; readonly raw_type: string; readonly title_zh?: string };

export interface DeliverableViewV1Dto {
  readonly schema_version: 'sage.deliverable_view.v1';
  readonly workflow_slug: string; readonly title_zh: string; readonly title_en: string;
  readonly action_ceiling: string; readonly external_write_authorized: false;
  readonly constitutional_notices?: { readonly matter_outcome_non_equivalence?: boolean; readonly non_equivalence_banner_zh?: string; readonly non_equivalence_banner_en?: string; readonly deterministic_arithmetic_only?: boolean; readonly indeterminate_verdict_token?: string };
  readonly indeterminate_fallback?: { readonly when_verdict_pointer: string; readonly banner_title_zh?: string; readonly banner_title_en?: string; readonly missing_fields_pointer?: string; readonly suppress_derived_numeric_blocks?: boolean };
  readonly blocks: readonly DeliverableBlockDto[]; readonly data: Readonly<Record<string, unknown>>;
}

const optStr = (v: unknown): string | undefined => (typeof v === 'string' && v.length > 0 ? v : undefined);
const optNum = (v: unknown): number | undefined => (typeof v === 'number' && Number.isFinite(v) ? v : undefined);
const strArr = (v: unknown): readonly string[] => (Array.isArray(v) ? v.filter((x): x is string => typeof x === 'string') : []);
const recArr = (v: unknown): readonly Record<string, unknown>[] => (Array.isArray(v) ? v.map(asRecord).filter((x): x is Record<string, unknown> => x !== null) : []);

export function isTabularUploadProperty(prop: WorkflowInputPropertyDto): boolean {
  return Boolean(prop.$ref?.endsWith('/TabularUploadSlot') || Array.isArray(prop['x-required-columns']));
}

export function parseWorkflowInputSchema(raw: unknown): WorkflowInputSchemaDto | null {
  const rec = asRecord(raw);
  const rawProps = asRecord(rec?.properties);
  if (!rec || !rawProps) return null;
  const properties: Record<string, WorkflowInputPropertyDto> = {};
  for (const [key, val] of Object.entries(rawProps)) {
    const p = asRecord(val);
    if (!p) continue;
    const itemRec = asRecord(p.items);
    properties[key] = {
      ...(optStr(p.type) ? { type: optStr(p.type) } : {}), ...(optStr(p.title) ? { title: optStr(p.title) } : {}),
      ...(Array.isArray(p.enum) ? { enum: strArr(p.enum) } : {}), ...(optStr(p.pattern) ? { pattern: optStr(p.pattern) } : {}),
      ...(optStr(p.format) ? { format: optStr(p.format) } : {}), ...(optStr(p.description) ? { description: optStr(p.description) } : {}),
      ...(p.default !== undefined ? { default: p.default } : {}), ...(optNum(p.minimum) !== undefined ? { minimum: optNum(p.minimum) } : {}),
      ...(optNum(p.maximum) !== undefined ? { maximum: optNum(p.maximum) } : {}), ...(optNum(p.minLength) !== undefined ? { minLength: optNum(p.minLength) } : {}),
      ...(optNum(p.maxLength) !== undefined ? { maxLength: optNum(p.maxLength) } : {}), ...(optStr(p.$ref) ? { $ref: optStr(p.$ref) } : {}),
      ...(Array.isArray(p['x-required-columns']) ? { 'x-required-columns': strArr(p['x-required-columns']) } : {}),
      ...(optStr(p['x-missing-column-policy']) ? { 'x-missing-column-policy': optStr(p['x-missing-column-policy']) } : {}),
      ...(itemRec ? { items: itemRec } : {}),
    };
  }
  const defs = asRecord(rec.$defs);
  return { title: asString(rec.title), description: asString(rec.description), required: strArr(rec.required), properties, ...(defs ? { $defs: defs } : {}) };
}

function parseBlock(raw: unknown, idx: number): DeliverableBlockDto | null {
  const b = asRecord(raw);
  if (!b) return null;
  const base: BlockBase = { block_id: asString(b.block_id) || `block_${idx}`, ...(optStr(b.title_zh) ? { title_zh: optStr(b.title_zh) } : {}), ...(optStr(b.title_en) ? { title_en: optStr(b.title_en) } : {}) };
  const t = asString(b.block_type);
  if (t === 'verdict_banner') return { ...base, block_type: 'verdict_banner', verdict_pointer: asString(b.verdict_pointer, '/verdict'), headline_pointer: asString(b.headline_pointer, '/headline_zh'), status_tone_pointer: optStr(b.status_tone_pointer), severity_pointer: optStr(b.severity_pointer) };
  if (t === 'kpi_strip') return { ...base, block_type: 'kpi_strip', items: recArr(b.items).map((it, i) => ({ kpi_id: asString(it.kpi_id) || `kpi_${i}`, label_zh: asString(it.label_zh), label_en: optStr(it.label_en), value_pointer: asString(it.value_pointer), currency_pointer: optStr(it.currency_pointer), delta_pointer: optStr(it.delta_pointer), provenance_kind: optStr(it.provenance_kind), operator_ref: optStr(it.operator_ref), format_kind: optStr(it.format_kind) })) };
  if (t === 'diff_panel') return { ...base, block_type: 'diff_panel', pairs_pointer: asString(b.pairs_pointer), label_field_pointer: asString(b.label_field_pointer, '/pair_label_zh'), left_label_zh: optStr(b.left_label_zh), left_value_pointer: asString(b.left_value_pointer, '/left_amount'), right_label_zh: optStr(b.right_label_zh), right_value_pointer: asString(b.right_value_pointer, '/right_amount'), delta_value_pointer: optStr(b.delta_value_pointer), currency_pointer: optStr(b.currency_pointer), provenance_kind: optStr(b.provenance_kind) };
  if (t === 'chart_spec') return { ...base, block_type: 'chart_spec', chart_type: asString(b.chart_type, 'bar'), series_pointer: asString(b.series_pointer), x_field_pointer: asString(b.x_field_pointer), y_field_pointer: asString(b.y_field_pointer), kind_field_pointer: optStr(b.kind_field_pointer), label_field_pointer: optStr(b.label_field_pointer), currency_pointer: optStr(b.currency_pointer), provenance_kind: optStr(b.provenance_kind) };
  if (t === 'data_table') return { ...base, block_type: 'data_table', rows_pointer: asString(b.rows_pointer), empty_text_zh: optStr(b.empty_text_zh), empty_text_en: optStr(b.empty_text_en), columns: recArr(b.columns).map((c, i) => ({ col_key: asString(c.col_key) || `col_${i}`, header_zh: asString(c.header_zh), header_en: optStr(c.header_en), cell_pointer: asString(c.cell_pointer), align: c.align === 'left' || c.align === 'center' || c.align === 'right' ? c.align : undefined, value_kind: optStr(c.value_kind), provenance_kind: optStr(c.provenance_kind) })) };
  if (t === 'action_board') return { ...base, block_type: 'action_board', actions_pointer: asString(b.actions_pointer), priority_field_pointer: asString(b.priority_field_pointer, '/priority'), summary_field_pointer: asString(b.summary_field_pointer, '/summary_zh'), owner_role_field_pointer: optStr(b.owner_role_field_pointer), impact_field_pointer: optStr(b.impact_field_pointer), currency_pointer: optStr(b.currency_pointer), action_mode: optStr(b.action_mode), external_write_buttons_allowed: false };
  if (t === 'evidence_passport') return { ...base, block_type: 'evidence_passport', dismissible: false, sample_size_pointer: asString(b.sample_size_pointer), period_window_pointer: asString(b.period_window_pointer), methodology_pointer: asString(b.methodology_pointer), data_completeness_pointer: asString(b.data_completeness_pointer), abstention_boundaries_pointer: asString(b.abstention_boundaries_pointer), content_digest_pointer: asString(b.content_digest_pointer), non_equivalence_statement_zh: optStr(b.non_equivalence_statement_zh), non_equivalence_statement_en: optStr(b.non_equivalence_statement_en) };
  if (t === 'file_downloads') return { ...base, block_type: 'file_downloads', artifacts: recArr(b.artifacts).map((a, i) => ({ artifact_id: asString(a.artifact_id) || `art_${i}`, label_zh: asString(a.label_zh), label_en: optStr(a.label_en), deliverable_kind: asString(a.deliverable_kind), format: optStr(a.format), filename_pointer: optStr(a.filename_pointer) })) };
  return { block_id: base.block_id, block_type: 'unknown_fallback', raw_type: t || 'unknown', ...(base.title_zh ? { title_zh: base.title_zh } : {}) };
}

export function parseDeliverableViewV1(raw: unknown): DeliverableViewV1Dto | null {
  const rec = asRecord(raw);
  if (!rec || rec.schema_version !== 'sage.deliverable_view.v1' || !Array.isArray(rec.blocks)) return null;
  const n = asRecord(rec.constitutional_notices), f = asRecord(rec.indeterminate_fallback);
  return {
    schema_version: 'sage.deliverable_view.v1', workflow_slug: asString(rec.workflow_slug), title_zh: asString(rec.title_zh), title_en: asString(rec.title_en), action_ceiling: asString(rec.action_ceiling), external_write_authorized: false,
    ...(n ? { constitutional_notices: { matter_outcome_non_equivalence: n.matter_outcome_non_equivalence === undefined ? undefined : asBool(n.matter_outcome_non_equivalence), non_equivalence_banner_zh: optStr(n.non_equivalence_banner_zh), non_equivalence_banner_en: optStr(n.non_equivalence_banner_en), deterministic_arithmetic_only: n.deterministic_arithmetic_only === undefined ? undefined : asBool(n.deterministic_arithmetic_only), indeterminate_verdict_token: optStr(n.indeterminate_verdict_token) } } : {}),
    ...(f ? { indeterminate_fallback: { when_verdict_pointer: asString(f.when_verdict_pointer, '/verdict'), banner_title_zh: optStr(f.banner_title_zh), banner_title_en: optStr(f.banner_title_en), missing_fields_pointer: optStr(f.missing_fields_pointer), suppress_derived_numeric_blocks: f.suppress_derived_numeric_blocks === undefined ? true : asBool(f.suppress_derived_numeric_blocks) } } : {}),
    blocks: rec.blocks.map((entry, idx) => parseBlock(entry, idx)).filter((x): x is DeliverableBlockDto => x !== null),
    data: asRecord(rec.data) ?? {},
  };
}

export function resolveJsonPointer(root: unknown, pointer: string | undefined): unknown {
  if (pointer === undefined || pointer === null) return undefined;
  if (pointer === '') return root;
  if (!pointer.startsWith('/')) return undefined;
  let cur: unknown = root;
  for (const rawSeg of pointer.slice(1).split('/')) {
    if (cur === null || cur === undefined) return undefined;
    const seg = rawSeg.replace(/~1/g, '/').replace(/~0/g, '~');
    if (Array.isArray(cur)) { if (!/^(?:0|[1-9]\d*)$/.test(seg)) return undefined; cur = cur[Number(seg)]; }
    else if (typeof cur === 'object') {
      if (seg === '__proto__' || seg === 'constructor' || seg === 'prototype' || !Object.prototype.hasOwnProperty.call(cur, seg)) return undefined;
      cur = (cur as Record<string, unknown>)[seg];
    } else return undefined;
  }
  return cur;
}
const CURRENCY_SYM: Readonly<Record<string, string>> = { USD: '$', EUR: '€', GBP: '£', JPY: '¥', CNY: '¥' };
const ZERO_DEC = new Set(['JPY', 'KRW', 'VND']);
export function formatDeliverableValue(val: unknown, kind?: string, currency?: string): string {
  if (val === null || val === undefined || val === '') return '—';
  const raw = typeof val === 'string' ? val.trim() : typeof val === 'number' || typeof val === 'boolean' ? String(val) : JSON.stringify(val);
  const num = typeof val === 'number' ? val : Number(raw.replace(/,/g, ''));
  const n = Object.is(num, -0) || num === 0 ? 0 : num;
  if ((kind === 'currency_decimal' || kind === 'currency') && Number.isFinite(n)) {
    const code = (currency || '').toUpperCase(), sym = CURRENCY_SYM[code] ?? (code ? `${code} ` : ''), d = ZERO_DEC.has(code) ? 0 : 2;
    return `${n < 0 ? '-' : ''}${sym}${Math.abs(n).toLocaleString('en-US', { minimumFractionDigits: d, maximumFractionDigits: d })}`;
  }
  if ((kind === 'percent_decimal' || kind === 'percent') && !raw.endsWith('%') && Number.isFinite(n)) return `${n.toFixed(2)}%`;
  if (kind === 'ratio_decimal' && Number.isFinite(n)) return `${n.toFixed(2)}x`;
  if ((kind === 'number' || kind === 'decimal') && Number.isFinite(n)) return n.toLocaleString('en-US', { maximumFractionDigits: 4 });
  return raw;
}
