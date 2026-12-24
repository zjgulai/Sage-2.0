import { storeFetchJson, StoreApiError } from '../../src/lib/api-client.ts';
import type {
  FinalVerdictChoice,
  HardGateChecklistItem,
  HardGateKey,
  HardGateStatus,
  OfficialReviewRecordDto,
  ReviewRecordState,
} from './review-sod.ts';

export interface InternalReviewRecordRaw {
  readonly id?: unknown;
  readonly review_number?: unknown;
  readonly candidate_slug?: unknown;
  readonly candidate_name?: unknown;
  readonly asset_kind?: unknown;
  readonly versions?: {
    readonly capability_standard_version?: unknown;
    readonly solution_release_version?: unknown;
    readonly engine_interface_version?: unknown;
  } | null;
  readonly capability_standard_version?: unknown;
  readonly solution_release_version?: unknown;
  readonly engine_interface_version?: unknown;
  readonly workflow_slug?: unknown;
  readonly price_placeholder_cleared?: unknown;
  readonly submitted_by_id?: unknown;
  readonly submitted_by_name?: unknown;
  readonly producer_user_id?: unknown;
  readonly verified_by_id?: unknown;
  readonly verified_by_name?: unknown;
  readonly verifier_user_id?: unknown;
  readonly decided_by_id?: unknown;
  readonly decided_by_name?: unknown;
  readonly publisher_user_id?: unknown;
  readonly gates_checklist?: unknown;
  readonly gates?: unknown;
  readonly verdict?: unknown;
  readonly verdict_reason?: unknown;
  readonly decision_reason?: unknown;
  readonly boundary_reason?: unknown;
  readonly submitted_at?: unknown;
  readonly verified_at?: unknown;
  readonly decided_at?: unknown;
  readonly [key: string]: unknown;
}

export interface InternalReviewsListRaw {
  readonly items?: unknown;
  readonly offset?: unknown;
  readonly next_offset?: unknown;
  readonly current_staff_user_id?: unknown;
  readonly current_staff_display_name?: unknown;
}

export interface InternalStaffIdentity {
  readonly userId: string;
  readonly displayName: string;
}

export interface InternalReviewListMapped {
  readonly items: readonly OfficialReviewRecordDto[];
  readonly currentStaff: InternalStaffIdentity | null;
  readonly offset: number;
  readonly nextOffset: number | null;
}

export interface HardGateMetadata {
  readonly key: HardGateKey;
  readonly title: string;
  readonly description: string;
  readonly aliases: readonly string[];
}

/**
 * Local presentation metadata for the five hard admission gates.
 * Never sourced from demo review records; backend supplies gate status and evidence.
 */
export const HARD_GATE_METADATA: readonly HardGateMetadata[] = [
  {
    key: 'gate_1_contract_and_pricing',
    title: '① 许可证合规与 Clean-Room 禁历史系统抽取代码门',
    description:
      '核验原生六维范围实现零外部历史系统代码/常量依赖、第三方许可证白名单合规，且中英输入/交付/免扣契约与正式单价已核实。',
    aliases: [
      'gate_1_license_and_clean_room',
      'license_and_clean_room',
      'gate_1',
    ],
  },
  {
    key: 'gate_2_clean_room_provenance',
    title: '② 品牌与客户真实 ASIN / 隐私凭据物理剥离门',
    description:
      '扫描全部提示词模板、示例与单测夹具，确保零客户真实品牌私密资料、零 B0 真实商品号、零密钥与买家联系方式残留。',
    aliases: [
      'gate_2_brand_and_asin_redaction',
      'brand_and_asin_redaction',
      'gate_2',
    ],
  },
  {
    key: 'gate_3_d64_synthetic_fixture',
    title: '③ 合成基准回归与 L2 只读证据上限门',
    description:
      '基于 store_synthetic_v1.json 完成确定性重放验证，确认行动等级严格收敛于只读条款引文（L2 上限），无任何店铺后台写穿透。',
    aliases: [
      'gate_3_d64_synthetic_l2_cap',
      'd64_synthetic_evidence_cap',
      'gate_3',
    ],
  },
  {
    key: 'gate_4_cost_quota_and_appeal',
    title: '④ 双人交叉复核与缺附件离线盲测门（含成本/72h 申诉）',
    description:
      '独立验收人执行缺背标图与损坏文件离线盲测，验证诚实输出“无法判断·诚实保留”且自动免计费释放预留额度，72h 申诉链路就绪。',
    aliases: [
      'gate_4_dual_review_and_blind_test',
      'dual_review_and_blind_test',
      'gate_4',
    ],
  },
  {
    key: 'gate_5_d04_05_seller_redaction',
    title: '⑤ 卖家视角研发代号零泄漏消毒门',
    description:
      '对默认 seller 视角序列化输出执行递归黑名单扫描，确保内部任务编号、知识分层代号与底层执行器名称 0 泄漏。',
    aliases: [
      'gate_5_final_signoff',
      'final_signoff',
      'gate_5',
      'gate_5_d04_05_seller_redaction',
    ],
  },
];

const VALID_REVIEW_STATES: readonly ReviewRecordState[] = [
  'pending_verification',
  'verified_ready',
  'publish',
  'return_for_revision',
  'not_undertaken',
];

const VALID_GATE_STATUSES: readonly HardGateStatus[] = [
  'passed',
  'pending',
  'failed',
];

function asString(value: unknown, fallback = ''): string {
  if (typeof value === 'string') {
    return value;
  }
  if (typeof value === 'number' || typeof value === 'boolean') {
    return String(value);
  }
  return fallback;
}

function asNullableId(value: unknown): string | null {
  if (value === null || value === undefined) {
    return null;
  }
  const text = asString(value, '').trim();
  return text ? text : null;
}

function asNullableName(value: unknown): string | null {
  if (value === null || value === undefined) {
    return null;
  }
  const text = asString(value, '').trim();
  return text ? text : null;
}

function normalizeState(raw: unknown): ReviewRecordState {
  if (
    typeof raw === 'string' &&
    (VALID_REVIEW_STATES as readonly string[]).includes(raw)
  ) {
    return raw as ReviewRecordState;
  }
  return 'pending_verification';
}

interface ParsedGateEntry {
  readonly status: HardGateStatus;
  readonly evidence: string;
}

function parseGateEntry(raw: unknown): ParsedGateEntry {
  if (typeof raw === 'boolean') {
    return { status: raw ? 'passed' : 'failed', evidence: '' };
  }
  if (raw && typeof raw === 'object' && !Array.isArray(raw)) {
    const obj = raw as Record<string, unknown>;
    const rawStatus = obj.status;
    const rawPassed = obj.passed;
    let status: HardGateStatus = 'pending';
    if (
      typeof rawStatus === 'string' &&
      (VALID_GATE_STATUSES as readonly string[]).includes(rawStatus)
    ) {
      status = rawStatus as HardGateStatus;
    } else if (typeof rawPassed === 'boolean') {
      status = rawPassed ? 'passed' : 'failed';
    }
    const evidence = typeof obj.evidence === 'string' ? obj.evidence : '';
    return { status, evidence };
  }
  return { status: 'pending', evidence: '' };
}

function findGateEntry(
  container: unknown,
  meta: HardGateMetadata,
  index: number,
): unknown {
  if (Array.isArray(container)) {
    return container[index];
  }
  if (container && typeof container === 'object') {
    const record = container as Record<string, unknown>;
    const candidates = [meta.key, ...meta.aliases];
    for (const candidate of candidates) {
      if (Object.prototype.hasOwnProperty.call(record, candidate)) {
        return record[candidate];
      }
    }
    const lowerKeyMap = new Map<string, string>();
    for (const key of Object.keys(record)) {
      lowerKeyMap.set(key.toLowerCase(), key);
    }
    for (const candidate of candidates) {
      const matchedKey = lowerKeyMap.get(candidate.toLowerCase());
      if (matchedKey !== undefined) {
        return record[matchedKey];
      }
    }
  }
  return undefined;
}

export function parseGatesChecklist(
  raw: unknown,
): Readonly<Record<HardGateKey, HardGateChecklistItem>> {
  const gates = {} as Record<HardGateKey, HardGateChecklistItem>;
  HARD_GATE_METADATA.forEach((meta, index) => {
    const entry = findGateEntry(raw, meta, index);
    const parsed = parseGateEntry(entry);
    gates[meta.key] = {
      key: meta.key,
      title: meta.title,
      description: meta.description,
      status: parsed.status,
      evidence: parsed.evidence,
    };
  });
  return gates;
}

export function mapInternalReviewRecord(
  raw: InternalReviewRecordRaw,
): OfficialReviewRecordDto {
  const safeRaw: InternalReviewRecordRaw =
    raw && typeof raw === 'object' ? raw : {};
  const versions =
    safeRaw.versions && typeof safeRaw.versions === 'object'
      ? safeRaw.versions
      : null;

  const reviewNumber = asString(safeRaw.review_number, '');
  const candidateSlug = asString(safeRaw.candidate_slug, '');
  const candidateName =
    asString(safeRaw.candidate_name, '').trim() ||
    candidateSlug ||
    reviewNumber ||
    '未命名候选资产';

  const submittedById =
    asNullableId(safeRaw.submitted_by_id) ??
    asNullableId(safeRaw.producer_user_id) ??
    '';
  const submittedByName =
    asString(safeRaw.submitted_by_name, '').trim() || submittedById;

  const verifiedById =
    asNullableId(safeRaw.verified_by_id) ??
    asNullableId(safeRaw.verifier_user_id);
  const verifiedByName = asNullableName(safeRaw.verified_by_name);

  const decidedById =
    asNullableId(safeRaw.decided_by_id) ??
    asNullableId(safeRaw.publisher_user_id);
  const decidedByName = asNullableName(safeRaw.decided_by_name);

  const decisionReason =
    asString(safeRaw.decision_reason, '') ||
    asString(safeRaw.verdict_reason, '');
  const boundaryReason = asString(safeRaw.boundary_reason, '');

  return {
    reviewNumber,
    candidateSlug,
    candidateName,
    assetKind: asString(safeRaw.asset_kind, ''),
    capabilityStandardVersion:
      asString(safeRaw.capability_standard_version, '') ||
      asString(versions?.capability_standard_version, ''),
    solutionReleaseVersion:
      asString(safeRaw.solution_release_version, '') ||
      asString(versions?.solution_release_version, ''),
    engineInterfaceVersion:
      asString(safeRaw.engine_interface_version, '') ||
      asString(versions?.engine_interface_version, ''),
    pricePlaceholderCleared: safeRaw.price_placeholder_cleared === true,
    submittedById,
    submittedByName,
    verifiedById,
    verifiedByName,
    decidedById,
    decidedByName,
    state: normalizeState(safeRaw.verdict),
    gates: parseGatesChecklist(safeRaw.gates_checklist ?? safeRaw.gates),
    decisionReason,
    boundaryReason,
  };
}

export function mapInternalReviewsResponse(
  raw: InternalReviewsListRaw | null | undefined,
): InternalReviewListMapped {
  const safeRaw: InternalReviewsListRaw =
    raw && typeof raw === 'object' ? raw : {};
  const rawItems = Array.isArray(safeRaw.items) ? safeRaw.items : [];
  const items = rawItems
    .filter(
      (item): item is InternalReviewRecordRaw =>
        Boolean(item) && typeof item === 'object' && !Array.isArray(item),
    )
    .map((item) => mapInternalReviewRecord(item));

  const staffId = asNullableId(safeRaw.current_staff_user_id);
  const staffName = asString(safeRaw.current_staff_display_name, '').trim();
  const currentStaff = staffId
    ? { userId: staffId, displayName: staffName || staffId }
    : null;

  const offset =
    typeof safeRaw.offset === 'number' && Number.isFinite(safeRaw.offset)
      ? safeRaw.offset
      : 0;
  const nextOffset =
    typeof safeRaw.next_offset === 'number' &&
    Number.isFinite(safeRaw.next_offset)
      ? safeRaw.next_offset
      : null;

  return { items, currentStaff, offset, nextOffset };
}

export function mapInternalReviewEnvelope(
  raw: unknown,
): OfficialReviewRecordDto {
  if (!raw || typeof raw !== 'object') {
    throw new StoreApiError({
      status: 502,
      code: 'INVALID_SERVER_RESPONSE',
      message: '服务端响应缺少有效评审单数据，已中止本地状态推进。',
    });
  }
  const review = (raw as { readonly review?: unknown }).review;
  if (!review || typeof review !== 'object' || Array.isArray(review)) {
    throw new StoreApiError({
      status: 502,
      code: 'INVALID_SERVER_RESPONSE',
      message: '服务端响应缺少 review 字段，已中止本地状态推进。',
    });
  }
  return mapInternalReviewRecord(review as InternalReviewRecordRaw);
}

export function applyGateDraftStatuses(
  gates: Readonly<Record<HardGateKey, HardGateChecklistItem>>,
  draftStatuses: Partial<Record<HardGateKey, HardGateStatus>> | undefined,
): Readonly<Record<HardGateKey, HardGateChecklistItem>> {
  const merged = {} as Record<HardGateKey, HardGateChecklistItem>;
  for (const meta of HARD_GATE_METADATA) {
    const current = gates[meta.key];
    const draftStatus = draftStatuses?.[meta.key];
    merged[meta.key] = {
      key: meta.key,
      title: current?.title ?? meta.title,
      description: current?.description ?? meta.description,
      status: draftStatus ?? current?.status ?? 'pending',
      evidence: current?.evidence ?? '',
    };
  }
  return merged;
}

export function buildVerifyGatesChecklist(
  gates: Readonly<Record<HardGateKey, HardGateChecklistItem>>,
  draftStatuses: Partial<Record<HardGateKey, HardGateStatus>> = {},
): Record<string, { readonly status: HardGateStatus; readonly evidence: string }> {
  const payload: Record<
    string,
    { readonly status: HardGateStatus; readonly evidence: string }
  > = {};
  for (const meta of HARD_GATE_METADATA) {
    const gate = gates[meta.key];
    payload[meta.key] = {
      status: draftStatuses[meta.key] ?? gate?.status ?? 'pending',
      evidence: gate?.evidence ?? '',
    };
  }
  return payload;
}

export function describeInternalApiError(
  error: unknown,
  fallback: string,
): string {
  if (error instanceof StoreApiError) {
    const detail = error.message?.trim() || fallback;
    return `${fallback}：${detail}（${error.code}）`;
  }
  if (error instanceof Error && error.message.trim()) {
    return `${fallback}：${error.message.trim()}`;
  }
  return fallback;
}

export interface InternalReviewApiOptions {
  readonly fetchImpl?: typeof fetch;
  readonly timeoutMs?: number;
}

export interface InternalDecisionRequestBody {
  readonly verdict: FinalVerdictChoice;
  readonly decision_reason: string;
  readonly boundary_reason: string;
}

function buildRequestOptions(
  options: InternalReviewApiOptions,
  defaults: {
    readonly method: 'GET' | 'POST';
    readonly body?: unknown;
    readonly timeoutMs: number;
  },
): {
  readonly method: 'GET' | 'POST';
  readonly includeAccountHeader: false;
  readonly timeoutMs: number;
  readonly body?: unknown;
  readonly fetchImpl?: typeof fetch;
} {
  return {
    method: defaults.method,
    includeAccountHeader: false,
    timeoutMs: options.timeoutMs ?? defaults.timeoutMs,
    ...(defaults.body !== undefined ? { body: defaults.body } : {}),
    ...(options.fetchImpl ? { fetchImpl: options.fetchImpl } : {}),
  };
}

export async function fetchInternalReviews(
  options: InternalReviewApiOptions = {},
): Promise<InternalReviewListMapped> {
  const raw = await storeFetchJson<InternalReviewsListRaw>(
    '/api/store/internal/official/reviews',
    buildRequestOptions(options, { method: 'GET', timeoutMs: 3_500 }),
  );
  return mapInternalReviewsResponse(raw);
}

export async function submitInternalVerify(
  reviewNumber: string,
  gatesChecklist: Record<
    string,
    { readonly status: HardGateStatus; readonly evidence: string }
  >,
  options: InternalReviewApiOptions = {},
): Promise<OfficialReviewRecordDto> {
  const raw = await storeFetchJson<unknown>(
    `/api/store/internal/official/reviews/${encodeURIComponent(reviewNumber)}/verify`,
    buildRequestOptions(options, {
      method: 'POST',
      body: { gates_checklist: gatesChecklist },
      timeoutMs: 4_000,
    }),
  );
  return mapInternalReviewEnvelope(raw);
}

export async function submitInternalDecision(
  reviewNumber: string,
  body: InternalDecisionRequestBody,
  options: InternalReviewApiOptions = {},
): Promise<OfficialReviewRecordDto> {
  const raw = await storeFetchJson<unknown>(
    `/api/store/internal/official/reviews/${encodeURIComponent(reviewNumber)}/decide`,
    buildRequestOptions(options, {
      method: 'POST',
      body: {
        verdict: body.verdict,
        decision_reason: body.decision_reason,
        boundary_reason: body.boundary_reason,
      },
      timeoutMs: 4_000,
    }),
  );
  return mapInternalReviewEnvelope(raw);
}
