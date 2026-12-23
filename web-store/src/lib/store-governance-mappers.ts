import type {
  ExitStepKey,
  FourDimensionVersionDiff,
  HostReceiptComponentItem,
  HostReceiptItemState,
  SharedDependencyLockDto,
  VersionTrackStrategy,
} from './governance-engine.ts';
import {
  SYNTHETIC_ACCESS_PLAN_CANDIDATES,
  SYNTHETIC_EXIT_RECORDS,
  type VersionGovernanceRecord,
} from './governance-data.ts';
import { asBool, asNumber, asNullableNumber, asRecord, asString, type UnknownRecord } from './store-api-mappers.ts';

/* -------------------------------------------------------------------------- */
/* Governance: access plan / receipt / version / exit contracts               */
/* -------------------------------------------------------------------------- */

export interface AccessPlanReceiptDto {
  readonly receiptId: string;
  readonly overallState: HostReceiptItemState | 'partial_blocked';
  readonly retainedSafeComponents: boolean;
  readonly hostInstanceId: string;
  readonly hostVersion: string;
  readonly planSha256: string;
  readonly reportedAt: string;
  readonly rawItems: readonly UnknownRecord[];
}

export interface IssuedAccessPlanSnapshot {
  readonly planCode: string;
  readonly slug: string;
  readonly targetVersion: string;
  readonly launchUri: string;
  readonly offlineEnvelopeJson: string;
  readonly issuedAt: string;
  readonly expiresAt: string | null;
  readonly planState: string;
  readonly receiptOverallState: string;
  readonly latestReceipt: AccessPlanReceiptDto | null;
  readonly items: readonly UnknownRecord[];
  readonly reuseDiff: UnknownRecord | null;
}

export function parseReceiptDto(raw: unknown): AccessPlanReceiptDto | null {
  const item = asRecord(raw);
  if (!item) return null;
  const stateRaw = asString(item.overall_state);
  const overallState: AccessPlanReceiptDto['overallState'] =
    stateRaw === 'succeeded' ||
    stateRaw === 'failed' ||
    stateRaw === 'pending' ||
    stateRaw === 'unknown' ||
    stateRaw === 'partial_blocked'
      ? stateRaw
      : 'unknown';
  const rawItems = Array.isArray(item.items)
    ? item.items.filter((entry): entry is UnknownRecord => asRecord(entry) !== null)
    : [];
  return {
    receiptId: asString(item.receipt_id),
    overallState,
    retainedSafeComponents: asBool(item.retained_safe_components),
    hostInstanceId: asString(item.host_instance_id),
    hostVersion: asString(item.host_version),
    planSha256: asString(item.plan_sha256),
    reportedAt: asString(item.reported_at),
    rawItems,
  };
}

export function mapAccessPlanSnapshot(
  raw: unknown,
  fallback: { readonly slug?: string; readonly targetVersion?: string } = {},
): IssuedAccessPlanSnapshot | null {
  const item = asRecord(raw);
  if (!item) return null;
  const planCode = asString(item.plan_code);
  if (!planCode) return null;
  const itemsRaw = Array.isArray(item.items) ? item.items : [];
  const items: UnknownRecord[] = [];
  for (const entry of itemsRaw) {
    const rec = asRecord(entry);
    if (rec) items.push(rec);
  }
  const offlineBundle = asRecord(item.offline_bundle);
  const envelope = asRecord(offlineBundle?.envelope);
  const launchUri = asString(item.launch_uri);
  const slugFromItems = items.find((it) => asString(it.slug) === (fallback.slug ?? ''));
  const slug = fallback.slug || asString(items[0]?.slug);
  const targetVersion =
    fallback.targetVersion ||
    (slugFromItems ? asString(slugFromItems.pinned_version) : asString(items[0]?.pinned_version));
  return {
    planCode,
    slug,
    targetVersion,
    launchUri,
    offlineEnvelopeJson: envelope ? JSON.stringify(envelope, null, 2) : '',
    issuedAt: asString(item.issued_at),
    expiresAt: asString(item.expires_at) || null,
    planState: asString(item.plan_state),
    receiptOverallState: asString(item.receipt_overall_state) || 'unknown',
    latestReceipt: parseReceiptDto(item.latest_receipt),
    items,
    reuseDiff: asRecord(item.reuse_diff),
  };
}

export function mapAccessPlansList(raw: unknown): readonly IssuedAccessPlanSnapshot[] {
  const body = asRecord(raw) ?? {};
  const items = Array.isArray(body.items) ? body.items : [];
  const plans: IssuedAccessPlanSnapshot[] = [];
  for (const entry of items) {
    const mapped = mapAccessPlanSnapshot(entry);
    if (mapped) plans.push(mapped);
  }
  return plans;
}

export function mapAccessPlanDetail(raw: unknown): IssuedAccessPlanSnapshot | null {
  const body = asRecord(raw) ?? {};
  return mapAccessPlanSnapshot(body.access_plan);
}

export interface AccessPlanUrlPrefill {
  readonly slug: string | null;
  readonly upgradeTo: string | null;
  readonly planKind: 'upgrade' | null;
  readonly supersedesPlanCode: string | null;
}

/**
 * Parses AccessPlanView URL prefill parameters, including the 409 version
 * escalation route `/store/access/?mode=upgrade&from=<plan_code>&slug=<slug>&upgrade_to=<version>`.
 */
export function parseAccessPlanUrlPrefill(query: {
  get(name: string): string | null;
}): AccessPlanUrlPrefill {
  const mode = query.get('mode');
  return {
    slug: query.get('slug'),
    upgradeTo: query.get('upgrade_to'),
    planKind: mode === 'upgrade' ? 'upgrade' : null,
    supersedesPlanCode: query.get('from') || null,
  };
}

export function mapAccessPlanReceiptItems(
  plan: IssuedAccessPlanSnapshot | null,
): readonly HostReceiptComponentItem[] {
  if (!plan || !plan.latestReceipt) {
    return [];
  }
  const metaBySlug = new Map<string, UnknownRecord>();
  for (const item of plan.items) {
    const slug = asString(item.slug);
    if (slug) metaBySlug.set(slug, item);
  }
  const catalogNames = new Map<string, readonly [string, string]>();
  for (const cand of SYNTHETIC_ACCESS_PLAN_CANDIDATES) {
    catalogNames.set(cand.slug, [cand.nameZh, cand.nameEn]);
  }
  const out: HostReceiptComponentItem[] = [];
  for (const rawItem of plan.latestReceipt.rawItems) {
    const slug = asString(rawItem.slug);
    if (!slug) continue;
    const stateRaw = asString(rawItem.state);
    const state: HostReceiptItemState =
      stateRaw === 'succeeded' || stateRaw === 'failed' || stateRaw === 'pending'
        ? stateRaw
        : 'unknown';
    const meta = metaBySlug.get(slug);
    const catalog = catalogNames.get(slug);
    const assetKindRaw = asString(rawItem.asset_kind) || asString(meta?.asset_kind);
    const assetKind = (assetKindRaw || 'workflow') as HostReceiptComponentItem['assetKind'];
    const message = asString(rawItem.message);
    out.push({
      slug,
      assetKind,
      nameZh: asString(meta?.name_zh) || catalog?.[0] || slug,
      nameEn: asString(meta?.name_en) || catalog?.[1] || slug,
      state,
      retainedSafe: asBool(rawItem.retained_safe),
      reasonCode: asString(rawItem.reason_code),
      messageZh: message,
      messageEn: message,
    });
  }
  return out;
}

export function buildDefaultOperatingScope(): Record<string, unknown> {
  return {
    schema_version: '1.0',
    brand: '*',
    market: ['US'],
    channel: ['amazon'],
    product: '*',
    period: { mode: 'rolling_days', days: 90 },
    campaign: '*',
  };
}

export function mapVersionApiRecord(
  raw: unknown,
  fallback: VersionGovernanceRecord | undefined,
): VersionGovernanceRecord | null {
  const item = asRecord(raw);
  if (!item) return null;
  const slug = asString(item.slug) || fallback?.slug;
  if (!slug) return null;
  const fourDim = asRecord(item.four_dim_diff);
  const perm = asRecord(fourDim?.permission_tier);
  const conns = asRecord(fourDim?.external_connections);
  const scope = asRecord(fourDim?.operating_scope);
  const abi = asRecord(fourDim?.engine_interface_abi);
  const addedConnectors = Array.isArray(conns?.added_connectors)
    ? conns.added_connectors.filter((v): v is string => typeof v === 'string')
    : [];
  const expandedDims = Array.isArray(scope?.expanded_dimensions)
    ? scope.expanded_dimensions.filter((v): v is string => typeof v === 'string')
    : [];
  const narrowedDims = Array.isArray(scope?.narrowed_dimensions)
    ? scope.narrowed_dimensions.filter((v): v is string => typeof v === 'string')
    : [];
  const permissionEscalated = asBool(perm?.escalated);
  const abiBreaking = asBool(abi?.breaking);
  const hasPrivilegeEscalation =
    Boolean(item.permission_escalation_detected) ||
    permissionEscalated ||
    addedConnectors.length > 0 ||
    expandedDims.length > 0 ||
    abiBreaking;
  const currentAbi = asString(abi?.current_abi) || fallback?.engineInterfaceVersion || '—';
  const targetAbi = asString(abi?.target_abi) || currentAbi;
  const addedPermissions = [...addedConnectors, ...expandedDims.map((d) => `scope:${d}`)];
  const diff: FourDimensionVersionDiff = {
    ioContractZh: `引擎接口 ${currentAbi} → ${targetAbi}（${abiBreaking ? '存在破坏性变更' : '向后兼容'}）。`,
    ioContractEn: `Engine interface ${currentAbi} → ${targetAbi} (${abiBreaking ? 'breaking change' : 'backward compatible'}).`,
    knowledgeHalfLifeZh:
      narrowedDims.length > 0
        ? `经营范围收窄维度：${narrowedDims.join('、')}。`
        : '本次版本切换未收窄任何经营范围维度。',
    knowledgeHalfLifeEn:
      narrowedDims.length > 0
        ? `Operating scope narrowed dimensions: ${narrowedDims.join(', ')}.`
        : 'No operating scope dimension narrowed by this version switch.',
    privilegeScopeZh: `权限层级 ${asString(perm?.current) || 'read_only'} → ${asString(perm?.target) || 'read_only'}；新增外部连接：${addedConnectors.join('、') || '无'}；扩权维度：${expandedDims.join('、') || '无'}。`,
    privilegeScopeEn: `Permission tier ${asString(perm?.current) || 'read_only'} → ${asString(perm?.target) || 'read_only'}; added connectors: ${addedConnectors.join(', ') || 'none'}; expanded scope: ${expandedDims.join(', ') || 'none'}.`,
    meteringRuleZh: '计费规则以服务端返回的最新治理策略为准（接口未返回独立计费变更说明）。',
    meteringRuleEn: 'Metering follows the latest server governance policy (no separate metering change field returned).',
    hasPrivilegeEscalation,
    addedPermissions,
  };
  const strategyRaw = asString(item.strategy) || fallback?.defaultStrategy || 'FOLLOW';
  const strategy: VersionTrackStrategy =
    strategyRaw === 'EXTEND' || strategyRaw === 'INDEPENDENT' ? strategyRaw : 'FOLLOW';
  return {
    slug,
    assetKind: fallback?.assetKind ?? 'workflow',
    wave: fallback?.wave ?? 1,
    bizDomainId: fallback?.bizDomainId ?? 0,
    nameZh: asString(item.name_zh) || fallback?.nameZh || slug,
    nameEn: asString(item.name_en) || fallback?.nameEn || slug,
    activePlanCode: asString(item.active_plan_code) || fallback?.activePlanCode || '—',
    capabilityStandardVersion: fallback?.capabilityStandardVersion ?? '—',
    currentReleaseVersion: asString(item.pinned_version) || fallback?.currentReleaseVersion || '—',
    latestReleaseVersion:
      asString(item.latest_release_version) || fallback?.latestReleaseVersion || '—',
    engineInterfaceVersion: requireAbiLabel(abi?.target_abi, fallback?.engineInterfaceVersion),
    defaultStrategy: strategy,
    diff,
  };
}

function requireAbiLabel(value: unknown, fallback: string | undefined): string {
  const text = asString(value);
  return text || fallback || '—';
}

const UI_STEP_TO_BACKEND_KEY: Readonly<Record<ExitStepKey, string>> = {
  revoke_delegation: 'revoke_credentials',
  stop_inflight_and_triggers: 'stop_inflight_and_triggers',
  reconcile_obligations: 'reconcile_obligations',
  unmount_workspace_refs: 'unmount_workspace_refs',
  terminate_commercial_license: 'terminate_entitlement_binding',
  export_and_purge_request: 'export_history_and_purge_request',
};

export function buildExitActionsMatrix(
  selectedSteps: readonly ExitStepKey[],
): Record<string, boolean> {
  const selected = new Set(selectedSteps);
  const matrix: Record<string, boolean> = {};
  for (const [uiKey, backendKey] of Object.entries(UI_STEP_TO_BACKEND_KEY)) {
    matrix[backendKey] = selected.has(uiKey as ExitStepKey);
  }
  return matrix;
}

export interface ExitTicketDto {
  readonly exitCode: string;
  readonly overallState: string;
  readonly targetSlug: string;
  readonly purgeRequested: boolean;
  readonly idempotentReplay: boolean;
  readonly steps: readonly UnknownRecord[];
}

export function mapExitTicketEnvelope(raw: unknown): ExitTicketDto | null {
  const body = asRecord(raw);
  const ticket = asRecord(body?.exit_ticket);
  if (!ticket) return null;
  const exitCode = asString(ticket.exit_code);
  if (!exitCode) return null;
  const steps = Array.isArray(ticket.steps)
    ? ticket.steps.filter((entry): entry is UnknownRecord => asRecord(entry) !== null)
    : [];
  return {
    exitCode,
    overallState: asString(ticket.overall_state),
    targetSlug: asString(ticket.target_slug),
    purgeRequested: asBool(ticket.purge_requested),
    idempotentReplay: asBool(ticket.idempotent_replay),
    steps,
  };
}

export interface HandoverCandidateDto {
  readonly token: string;
  readonly labelZh: string;
  readonly labelEn: string;
  readonly role: string;
}

export function mapOrganizationMembers(
  raw: unknown,
  activeAccountKind: 'personal' | 'business',
  personalName: string,
): readonly HandoverCandidateDto[] {
  if (activeAccountKind === 'personal') {
    return [
      {
        token: 'self',
        labelZh: personalName ? `${personalName}（本人）` : '本人（self）',
        labelEn: personalName ? `${personalName} (self)` : 'Self (self)',
        role: 'owner',
      },
    ];
  }
  const body = asRecord(raw) ?? {};
  const members = Array.isArray(body.members) ? body.members : [];
  const out: HandoverCandidateDto[] = [];
  for (const entry of members) {
    const item = asRecord(entry);
    if (!item) continue;
    if (item.active === false) continue;
    const id = asString(String(item.id ?? ''));
    if (!id) continue;
    const role = asString(item.role) || 'member';
    const masked = asString(item.masked_identifier) || `#${id}`;
    out.push({
      token: id,
      labelZh: `${role} · ${masked} (ID ${id})`,
      labelEn: `${role} · ${masked} (ID ${id})`,
      role,
    });
  }
  return out;
}

export interface SyntheticTrialApiResponse {
  readonly synthetic: boolean;
  readonly fixtureStandard: string;
  readonly sourceTier: string;
  readonly slug: string;
  readonly sandboxEligible: boolean;
  readonly supplyState: string;
  readonly instanceKey: string | null;
  readonly instanceTitle: string | null;
  readonly instanceCategory: string;
  readonly instanceProductRef: string;
  readonly isolationNotice: string;
  readonly maxTrialImages: number;
  readonly autoRecycleHours: number;
  readonly unitPriceCredits: number;
  readonly reservedCredits: number;
  readonly chargedCredits: number;
  readonly releasedCredits: number;
  readonly billingEffect: string;
  readonly realTrialRunnable: boolean;
  readonly realTrialAvailable: boolean;
  readonly realTrialTargetRoute: string;
}

export function mapSyntheticTrialResponse(raw: unknown): SyntheticTrialApiResponse | null {
  const body = asRecord(raw);
  if (!body) return null;
  const policy = asRecord(body.quota_and_isolation_policy) ?? {};
  const inst = asRecord(body.selected_instance) ?? {};
  const settlement = asRecord(body.simulated_settlement) ?? {};
  const bridge = asRecord(body.real_trial_bridge) ?? {};
  return {
    synthetic: asBool(body.synthetic),
    fixtureStandard: asString(body.fixture_standard),
    sourceTier: asString(body.source_tier),
    slug: asString(body.slug),
    sandboxEligible: asBool(body.sandbox_eligible),
    supplyState: asString(body.supply_state),
    instanceKey: asString(inst.instance_key) || null,
    instanceTitle: asString(inst.title) || null,
    instanceCategory: asString(inst.category),
    instanceProductRef: asString(inst.product_ref),
    isolationNotice: asString(policy.isolation_notice),
    maxTrialImages: asNumber(policy.max_trial_images),
    autoRecycleHours: asNumber(policy.auto_recycle_hours),
    unitPriceCredits: asNumber(settlement.unit_price_credits),
    reservedCredits: asNumber(settlement.reserved_credits),
    chargedCredits: asNumber(settlement.charged_credits),
    releasedCredits: asNumber(settlement.released_credits),
    billingEffect: asString(settlement.billing_effect),
    realTrialRunnable: asBool(bridge.runnable),
    realTrialAvailable: asBool(bridge.trial_available),
    realTrialTargetRoute: asString(bridge.target_route),
  };
}

export const TRIAL_LOCAL_TO_API_INSTANCE_KEY: Readonly<Record<string, string>> = {
  SYN0000101: 'inst_syn_01',
  SYN0000102: 'inst_syn_02',
  SYN0000103: 'inst_syn_03',
};

/* -------------------------------------------------------------------------- */
/* Exit preview / version list contracts                                      */
/* -------------------------------------------------------------------------- */

export interface ExitPreviewDto {
  readonly targetSlug: string;
  readonly targetAssetKind: string;
  readonly handoverAssigneeRequired: boolean;
  readonly inflightRunsCount: number;
  readonly openAppealsCount: number;
  readonly unsettledReconciliationsCount: number;
  readonly directBlockingLocks: readonly SharedDependencyLockDto[];
  readonly sharedDependencyLocks: readonly SharedDependencyLockDto[];
  readonly blockedBySharedLock: boolean;
  readonly exportManifest: UnknownRecord | null;
  readonly unsubscribeNotAutoUninstall: boolean;
}

function mapExitLockList(
  raw: unknown,
  fallbackNamesBySlug: ReadonlyMap<string, readonly [string, string]>,
): readonly SharedDependencyLockDto[] {
  if (!Array.isArray(raw)) return [];
  const out: SharedDependencyLockDto[] = [];
  for (const entry of raw) {
    const item = asRecord(entry);
    if (!item) continue;
    const slug = asString(item.slug) || asString(item.lock_source) || 'unknown';
    const names = fallbackNamesBySlug.get(slug);
    const source = asString(item.lock_source) || 'shared_dependency';
    const occupiedBy = asString(item.occupied_by) || '—';
    const lockCode = asString(item.lock_code) || 'SHARED_DEPENDENCY_LOCKED';
    const action = asString(item.action);
    const detail = `${source} · ${occupiedBy}${action ? ` · ${action}` : ''}`;
    out.push({
      componentSlug: slug,
      componentNameZh: names?.[0] ?? slug,
      componentNameEn: names?.[1] ?? slug,
      lockedByWorkOrderRef: occupiedBy,
      lockedByConsumerZh: `${detail} (${lockCode})`,
      lockedByConsumerEn: `${detail} (${lockCode})`,
    });
  }
  return out;
}

export function mapExitPreviewEnvelope(raw: unknown): ExitPreviewDto | null {
  const body = asRecord(raw);
  const preview = asRecord(body?.preview);
  if (!preview) return null;
  const namesBySlug = new Map<string, readonly [string, string]>();
  for (const rec of SYNTHETIC_EXIT_RECORDS) {
    namesBySlug.set(rec.slug, [rec.nameZh, rec.nameEn]);
  }
  return {
    targetSlug: asString(preview.target_slug),
    targetAssetKind: asString(preview.target_asset_kind),
    handoverAssigneeRequired: asBool(preview.handover_assignee_required),
    inflightRunsCount: asNumber(preview.inflight_runs_count),
    openAppealsCount: asNumber(preview.open_appeals_count),
    unsettledReconciliationsCount: asNumber(preview.unsettled_reconciliations_count),
    directBlockingLocks: mapExitLockList(preview.direct_blocking_locks, namesBySlug),
    sharedDependencyLocks: mapExitLockList(preview.shared_dependency_locks, namesBySlug),
    blockedBySharedLock: asBool(preview.blocked_by_shared_lock),
    exportManifest: asRecord(preview.export_manifest),
    unsubscribeNotAutoUninstall: preview.unsubscribe_is_not_auto_uninstall !== false,
  };
}

export interface VersionListApiResponse {
  readonly records: readonly VersionGovernanceRecord[];
  readonly pinDisclaimers: readonly string[];
}

export function mapVersionListResponse(
  raw: unknown,
  fallbacks: readonly VersionGovernanceRecord[],
): VersionListApiResponse {
  const body = asRecord(raw) ?? {};
  const fallbackBySlug = new Map<string, VersionGovernanceRecord>();
  for (const rec of fallbacks) fallbackBySlug.set(rec.slug, rec);
  const items = Array.isArray(body.items) ? body.items : [];
  const records: VersionGovernanceRecord[] = [];
  for (const entry of items) {
    const rec = asRecord(entry);
    if (!rec) continue;
    const slug = asString(rec.slug);
    const mapped = mapVersionApiRecord(rec, slug ? fallbackBySlug.get(slug) : undefined);
    if (mapped) records.push(mapped);
  }
  const pinDisclaimers = Array.isArray(body.pin_disclaimers)
    ? body.pin_disclaimers.filter((v): v is string => typeof v === 'string')
    : [];
  return { records, pinDisclaimers };
}
