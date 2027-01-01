import { asBool, asNumber, asNullableNumber, asRecord, asString } from './store-api-mappers.ts';
import type { OutboundDraftItem, OutboundDraftState, StopAndReleaseAuditInput } from './runtime-console-engine.ts';
import {
  isTabularUploadProperty,
  parseDeliverableViewV1,
  type DeliverableViewV1Dto,
  type WorkflowInputSchemaDto,
} from './workflow-schema-types.ts';


/* -------------------------------------------------------------------------- */
/* Runs / quote / drafts contracts                                            */
/* -------------------------------------------------------------------------- */

export interface StoreDeliverableItemDto {
  readonly id: string;
  readonly kind: string;
  readonly filename: string;
  readonly format: string;
  readonly sizeLabel: string;
  readonly contentType: string;
  readonly url: string | null;
  readonly summaryZh: string;
  readonly summaryEn: string;
}

export interface StoreRunUnitLinkDto {
  readonly position: string;
  readonly filename: string;
  readonly state: string;
  readonly inputUrl: string | null;
  readonly annotationUrl: string | null;
}

export interface RemoteRunRecordDto {
  readonly runNumber: string;
  readonly quoteCode: string;
  readonly workflowSlug: string;
  readonly workflowNameZh: string;
  readonly workflowNameEn: string;
  readonly executionContext: 'standalone' | 'matter_linked';
  readonly state: 'queued' | 'running' | 'delivered' | 'cancelled' | 'failed';
  readonly progressPercent: number;
  readonly unitsCount: number;
  readonly reservedCredits: number;
  readonly chargedCredits: number;
  readonly refundedCredits: number;
  readonly createdAt: string;
  readonly appealDeadline: string;
  readonly remainingAppealHours: number;
  readonly canCancel: boolean;
  readonly canAccept: boolean;
  readonly canAppeal: boolean;
  readonly acceptedAt: string | null;
  readonly appealState: 'none' | 'open' | 'upheld' | 'rejected';
  readonly appealMaterialsSubmitted: number;
  readonly boundMatterRef: string | null;
  readonly stopAudit: StopAndReleaseAuditInput | null;
  readonly deliverables: readonly StoreDeliverableItemDto[];
  readonly summaryCsv: { readonly zh: string; readonly en: string } | null;
  readonly unitIds: readonly string[];
  readonly unitLinks: readonly StoreRunUnitLinkDto[];
  readonly drafts: readonly OutboundDraftItem[];
  readonly isSyntheticPreview: boolean;
  readonly failureCode: string | null;
  readonly deliverableView?: DeliverableViewV1Dto | null;
}

const RUN_STATES = new Set(['queued', 'running', 'delivered', 'cancelled', 'failed']);

function normalizeRunState(value: unknown): RemoteRunRecordDto['state'] {
  return typeof value === 'string' && RUN_STATES.has(value)
    ? (value as RemoteRunRecordDto['state'])
    : 'queued';
}

function normalizeStopAudit(raw: unknown): StopAndReleaseAuditInput | null {
  const item = asRecord(raw);
  if (!item) return null;
  const exec = asString(item.execution_stop_state);
  const release = asString(item.reservation_release_state);
  const execStates = new Set(['running', 'stop_requested', 'stopped', 'already_terminated']);
  const releaseStates = new Set([
    'held',
    'reconciliation_pending',
    'released_zero_charge',
    'partially_settled_remainder_released',
  ]);
  if (!execStates.has(exec) || !releaseStates.has(release)) {
    return null;
  }
  return {
    execution_stop_state: exec as StopAndReleaseAuditInput['execution_stop_state'],
    reservation_release_state:
      release as StopAndReleaseAuditInput['reservation_release_state'],
    ...(asString(item.execution_stop_detail)
      ? { execution_stop_detail: asString(item.execution_stop_detail) }
      : {}),
    ...(asString(item.reservation_id)
      ? { reservation_id: asString(item.reservation_id) }
      : {}),
    reserved_credits: asNumber(item.reserved_credits),
    settled_credits: asNumber(item.settled_credits),
    released_credits: asNumber(item.released_credits),
  };
}

function formatBytesLabel(size: number): string {
  if (size <= 0) return '—';
  if (size >= 1024 * 1024) return `${(size / (1024 * 1024)).toFixed(1)} MB`;
  if (size >= 1024) return `${Math.round(size / 1024)} KB`;
  return `${size} B`;
}

function mapDeliverables(raw: unknown): readonly StoreDeliverableItemDto[] {
  if (!Array.isArray(raw)) return [];
  const out: StoreDeliverableItemDto[] = [];
  for (const entry of raw) {
    const item = asRecord(entry);
    if (!item) continue;
    const kind = asString(item.kind) || 'deliverable';
    const filename = asString(item.filename) || kind;
    const size = asNumber(item.size);
    const contentType = asString(item.content_type);
    out.push({
      id: kind,
      kind,
      filename,
      format: kind.toUpperCase(),
      sizeLabel: formatBytesLabel(size),
      contentType,
      url: asString(item.url) || null,
      summaryZh: '',
      summaryEn: '',
    });
  }
  return out;
}

function computeRemainingAppealHours(deadlineIso: string): number {
  if (!deadlineIso) return 0;
  const deadline = Date.parse(deadlineIso);
  if (!Number.isFinite(deadline)) return 0;
  const diffMs = deadline - Date.now();
  if (diffMs <= 0) return 0;
  return Math.ceil(diffMs / 3_600_000);
}

export function mapDraftDict(raw: unknown): OutboundDraftItem | null {
  const item = asRecord(raw);
  if (!item) return null;
  const id = asString(item.draft_id) || asString(item.id);
  if (!id) return null;
  const stateRaw = asString(item.state);
  const state: OutboundDraftState =
    stateRaw === 'reviewed_ready' || stateRaw === 'lvh_reviewing' || stateRaw === 'rejected'
      ? stateRaw
      : 'drafting';
  const title = asString(item.title);
  const body = asString(item.body);
  return {
    id,
    titleZh: title,
    titleEn: title,
    contentZh: body,
    contentEn: body,
    state,
  };
}

export function mapDraftsResponse(raw: unknown): readonly OutboundDraftItem[] {
  const body = asRecord(raw) ?? {};
  const rawDrafts = Array.isArray(body.drafts) ? body.drafts : [];
  const drafts: OutboundDraftItem[] = [];
  for (const entry of rawDrafts) {
    const mapped = mapDraftDict(entry);
    if (mapped) drafts.push(mapped);
  }
  return drafts;
}

export function mapRunDict(
  raw: unknown,
  options: { readonly isSyntheticPreview?: boolean } = {},
): RemoteRunRecordDto | null {
  const run = asRecord(raw);
  if (!run) return null;
  const runNumber = asString(run.run_id);
  if (!runNumber) return null;
  const progress = asRecord(run.progress);
  const done = asNumber(progress?.done);
  const total = asNumber(progress?.total);
  const state = normalizeRunState(run.state);
  const progressPercent =
    total > 0 ? Math.min(100, Math.round((done / total) * 100)) : state === 'delivered' ? 100 : 0;
  const appeal = asRecord(run.appeal);
  const appealRawState = asString(appeal?.state);
  const appealState: RemoteRunRecordDto['appealState'] =
    appealRawState === 'open'
      ? 'open'
      : appealRawState === 'decided'
        ? asNumber(appeal?.refund_credits) > 0
          ? 'upheld'
          : 'rejected'
        : 'none';
  const materials = appeal && Array.isArray(appeal.materials) ? appeal.materials : [];
  const summaryCsvRaw = asRecord(run.summary_csv);
  const summaryCsv =
    summaryCsvRaw && asString(summaryCsvRaw.zh) && asString(summaryCsvRaw.en)
      ? { zh: asString(summaryCsvRaw.zh), en: asString(summaryCsvRaw.en) }
      : null;
  const createdAt = asString(run.created_at);
  const appealDeadline = asString(run.appeal_deadline);
  const workflowSlug = asString(run.workflow);
  const rawUnits = Array.isArray(run.unit_rows) ? run.unit_rows : [];
  const unitIds: string[] = [];
  const unitLinks: StoreRunUnitLinkDto[] = [];
  for (const rawUnit of rawUnits) {
    const unit = asRecord(rawUnit);
    if (!unit) continue;
    const rawPosition = unit.position;
    const position =
      typeof rawPosition === 'number' && Number.isFinite(rawPosition)
        ? String(rawPosition)
        : asString(rawPosition) || asString(unit.unit_id);
    if (position) {
      unitIds.push(position);
      unitLinks.push({
        position,
        filename: asString(unit.filename) || `UNIT-${position}`,
        state: asString(unit.state),
        inputUrl: asString(unit.input_url) || null,
        annotationUrl: asString(unit.annotation_url) || null,
      });
    }
  }

  return {
    runNumber,
    quoteCode: asString(run.quote_code),
    workflowSlug,
    workflowNameZh: asString(run.workflow_name_zh) || workflowSlug,
    workflowNameEn: asString(run.workflow_name_en) || workflowSlug,
    executionContext:
      run.execution_context === 'matter_linked' ? 'matter_linked' : 'standalone',
    state,
    progressPercent,
    unitsCount: asNumber(run.units),
    reservedCredits: asNumber(run.reserved),
    chargedCredits: asNumber(run.charged),
    refundedCredits: asNumber(run.refunded),
    createdAt,
    appealDeadline: appealDeadline || '—',
    remainingAppealHours: computeRemainingAppealHours(appealDeadline),
    canCancel: asBool(run.can_cancel),
    canAccept: asBool(run.can_accept),
    canAppeal: asBool(run.can_appeal),
    acceptedAt: asString(run.accepted_at) || null,
    appealState,
    appealMaterialsSubmitted: materials.length,
    boundMatterRef: asString(run.bound_matter_ref) || null,
    stopAudit: normalizeStopAudit(run.stop_and_release_audit),
    deliverables: mapDeliverables(run.deliverables),
    summaryCsv,
    unitIds,
    unitLinks,
    drafts: [],
    isSyntheticPreview: Boolean(options.isSyntheticPreview),
    failureCode: asString(run.failure_code) || null,
    deliverableView: parseDeliverableViewV1(run.deliverable_view),
  };
}

export interface RunsListResponse {
  readonly items: readonly RemoteRunRecordDto[];
  readonly offset: number;
  readonly nextOffset: number | null;
  readonly counts: { readonly review: number; readonly appealsOpen: number };
  readonly scope: string;
}

export function mapRunsListResponse(raw: unknown): RunsListResponse {
  const body = asRecord(raw) ?? {};
  const rawItems = Array.isArray(body.items) ? body.items : [];
  const items: RemoteRunRecordDto[] = [];
  for (const entry of rawItems) {
    const mapped = mapRunDict(entry);
    if (mapped) items.push(mapped);
  }
  const countsRaw = asRecord(body.counts);
  return {
    items,
    offset: asNumber(body.offset),
    nextOffset: asNullableNumber(body.next_offset),
    counts: {
      review: asNumber(countsRaw?.review),
      appealsOpen: asNumber(countsRaw?.appeals_open),
    },
    scope: asString(body.scope) || 'mine',
  };
}

export function mapRunEnvelope(raw: unknown): RemoteRunRecordDto | null {
  const body = asRecord(raw) ?? {};
  return mapRunDict(body.run);
}

export function mapStopAuditEnvelope(raw: unknown): {
  readonly runNumber: string;
  readonly runState: string;
  readonly audit: StopAndReleaseAuditInput | null;
} {
  const body = asRecord(raw) ?? {};
  return {
    runNumber: asString(body.run_id),
    runState: asString(body.run_state),
    audit: normalizeStopAudit(body.stop_and_release_audit),
  };
}

/* -------------------------------------------------------------------------- */
/* Quote contracts                                                            */
/* -------------------------------------------------------------------------- */

export interface ActiveQuoteDraftDto {
  readonly quoteCode: string;
  readonly workflowSlug: string;
  readonly units: number;
  readonly unitPrice: number;
  readonly trialUnits: number;
  readonly paidUnits: number;
  readonly maxCredits: number;
  readonly expiresInMinutes: number;
  readonly needsOwnerConfirm: boolean;
  readonly expiresAt: string | null;
  readonly summary: string;
  readonly runNumber: string | null;
  readonly processed: boolean;
  readonly decision: string | null;
}

export const EMPTY_QUOTE: ActiveQuoteDraftDto = {
  quoteCode: '',
  workflowSlug: '',
  units: 0,
  unitPrice: 0,
  trialUnits: 0,
  paidUnits: 0,
  maxCredits: 0,
  expiresInMinutes: 0,
  needsOwnerConfirm: false,
  expiresAt: null,
  summary: '',
  runNumber: null,
  processed: false,
  decision: null,
};

export function mapQuoteDict(
  raw: unknown,
  fallbackWorkflowSlug = '',
): ActiveQuoteDraftDto | null {
  const quote = asRecord(raw);
  if (!quote) return null;
  const quoteCode = asString(quote.quote_id);
  if (!quoteCode) return null;
  const expiresAt = asString(quote.expires_at) || null;
  let expiresInMinutes = 0;
  if (expiresAt) {
    const deadline = Date.parse(expiresAt);
    if (Number.isFinite(deadline)) {
      expiresInMinutes = Math.max(0, Math.ceil((deadline - Date.now()) / 60_000));
    }
  }
  return {
    quoteCode,
    workflowSlug: asString(quote.workflow) || fallbackWorkflowSlug,
    units: asNumber(quote.units),
    unitPrice: asNumber(quote.unit_price),
    trialUnits: asNumber(quote.trial_units),
    paidUnits: asNumber(quote.paid_units),
    maxCredits: asNumber(quote.max_credits),
    expiresInMinutes,
    needsOwnerConfirm: asBool(quote.needs_confirm),
    expiresAt,
    summary: asString(quote.summary),
    runNumber: asString(quote.run_id) || null,
    processed: asBool(quote.processed),
    decision: asString(quote.decision) || null,
  };
}

export function mapQuoteEnvelope(
  raw: unknown,
  fallbackWorkflowSlug = '',
): ActiveQuoteDraftDto | null {
  const body = asRecord(raw) ?? {};
  return mapQuoteDict(body.quote, fallbackWorkflowSlug);
}

export interface QuoteRequestInput {
  readonly workflowSlug: string;
  readonly category?: string;
  readonly fileIds?: readonly string[];
  readonly productRef?: string;
  readonly reviewWindowDays?: number;
  readonly platform?: string;
  readonly query?: string;
  readonly maxRecords?: number;
  readonly workflowInputs?: Readonly<Record<string, unknown>>;
}

export function buildQuoteRequestPayload(
  input: QuoteRequestInput,
): Record<string, unknown> {
  const payload: Record<string, unknown> = { workflow: input.workflowSlug };
  const category = input.category?.trim();
  if (category) payload.category = category;
  if (input.fileIds && input.fileIds.length > 0) {
    payload.file_ids = [...input.fileIds];
  }
  const productRef = input.productRef?.trim();
  if (productRef) payload.product_ref = productRef;
  if (typeof input.reviewWindowDays === 'number' && input.reviewWindowDays > 0) {
    payload.review_window_days = input.reviewWindowDays;
  }
  const platform = input.platform?.trim();
  if (platform) payload.platform = platform;
  const query = input.query?.trim();
  if (query) payload.query = query;
  if (typeof input.maxRecords === 'number' && input.maxRecords > 0) {
    payload.max_records = input.maxRecords;
  }
  if (input.workflowInputs) {
    payload.inputs = input.workflowInputs;
  }
  return payload;
}

export interface TabularSlotBinding {
  readonly fileId: string;
  readonly filename: string;
  readonly format: 'csv' | 'xlsx';
}

export type DynamicWorkflowInputsResult =
  | {
      readonly ok: true;
      readonly fileIds: readonly string[];
      readonly workflowInputs: Readonly<Record<string, unknown>>;
    }
  | {
      readonly ok: false;
      readonly errorMessage: string;
    };

export function validateAndPackDynamicWorkflowInputs(
  schema: WorkflowInputSchemaDto,
  dynamicValues: Readonly<Record<string, unknown>>,
  uploads: Readonly<Record<string, TabularSlotBinding>>,
  locale: 'zh' | 'en',
): DynamicWorkflowInputsResult {
  for (const reqKey of schema.required) {
    const prop = schema.properties[reqKey];
    if (prop && isTabularUploadProperty(prop)) {
      if (!uploads[reqKey]?.fileId) {
        return {
          ok: false,
          errorMessage:
            locale === 'en'
              ? `Upload the required table file for "${reqKey}" before requesting a quote.`
              : `请先上传必填表格文件「${reqKey}」后再申请报价。`,
        };
      }
      continue;
    }
    const val = dynamicValues[reqKey];
    if (val === undefined || val === null || (typeof val === 'string' && val.trim().length === 0)) {
      return {
        ok: false,
        errorMessage:
          locale === 'en'
            ? `Fill in the required field "${reqKey}" before requesting a quote.`
            : `请先填写必填参数「${reqKey}」后再申请报价。`,
      };
    }
  }
  const fileIds: string[] = [];
  const workflowInputs: Record<string, unknown> = {};
  for (const [k, v] of Object.entries(dynamicValues)) {
    if (v === undefined || v === null) continue;
    if (typeof v === 'string') {
      if (v.trim().length > 0) workflowInputs[k] = v.trim();
    } else {
      workflowInputs[k] = v;
    }
  }
  for (const [slotKey, entry] of Object.entries(uploads)) {
    fileIds.push(entry.fileId);
    workflowInputs[slotKey] = {
      file_id: entry.fileId,
      filename: entry.filename,
      format: entry.format,
    };
  }
  return { ok: true, fileIds, workflowInputs };
}

export const CONTENT_REVIEW_CATEGORIES: readonly {
  readonly value: string;
  readonly labelZh: string;
  readonly labelEn: string;
}[] = [
  { value: '吸奶器', labelZh: '吸奶器', labelEn: 'Breast pumps' },
  { value: '婴幼儿', labelZh: '婴幼儿', labelEn: 'Baby products' },
  { value: '家纺', labelZh: '家纺', labelEn: 'Home textiles' },
  { value: '家居', labelZh: '家居', labelEn: 'Home goods' },
  { value: '喂养', labelZh: '喂养', labelEn: 'Feeding' },
  { value: '服纺', labelZh: '服纺', labelEn: 'Apparel' },
  { value: '护肤', labelZh: '护肤', labelEn: 'Skincare' },
  { value: '孕产', labelZh: '孕产', labelEn: 'Maternity' },
  { value: '快消', labelZh: '快消', labelEn: 'FMCG' },
];

