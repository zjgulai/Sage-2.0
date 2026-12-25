import type { CatalogAssetDto } from './catalog-types.ts';
import type { AccessPlanCandidateRecord, BillingEntityOption, DesktopWorkspaceMountBucket, EntitlementLicenseRecord, ExitGovernanceRecord, OwnedCapabilityRecord } from './governance-data.ts';
import type { GateCheckState, HostReceiptItemState, OwnedGateDimensionKey, OwnedSevenGateInput } from './governance-engine.ts';
import type { Locale } from './i18n.ts';
import type { AssetKind } from './static-slugs.ts';
import { asNullableNumber, asNumber, asRecord, asString, type UnknownRecord } from './store-api-mappers.ts';
import { mapAccessPlansList, type IssuedAccessPlanSnapshot } from './store-governance-mappers.ts';

const VALID_KINDS: ReadonlySet<AssetKind> = new Set(['workflow', 'workbench', 'skill', 'knowledge_base', 'extension_package', 'tool_service']);
const VALID_SIX_DIMS: ReadonlySet<Exclude<OwnedGateDimensionKey, 'available'>> = new Set(['mounted', 'observable', 'enabled', 'approved', 'version_compatible', 'auth_valid']);
const BUCKET_BY_KIND: Readonly<Record<AssetKind, { readonly bucket: DesktopWorkspaceMountBucket; readonly zh: string; readonly en: string }>> = {
  workflow: { bucket: 'workflow', zh: '工作流归口（桌面端工作流与关联规则包）', en: 'Workflow Bucket (Desktop Workflows & Linked Rule Packs)' },
  workbench: { bucket: 'expert', zh: '专家工作台归口（桌面端角色与工作台）', en: 'Specialist Workbench Bucket (Desktop Role & Workbench)' },
  knowledge_base: { bucket: 'knowledge_center', zh: '知识中心归口（官方合规与业务知识库）', en: 'Knowledge Center Bucket (Official Compliance & Domain Packs)' },
  extension_package: { bucket: 'extension', zh: '扩展归口（工作区扩展能力包）', en: 'Extension Bucket (Workspace Extension Package)' },
  tool_service: { bucket: 'automation', zh: '自动化与连接归口（只读连接器与工具服务）', en: 'Automation & Connector Bucket (Read-Only Tool Services)' },
  skill: { bucket: 'workflow', zh: '技能包归口（可复用原子技能单元）', en: 'Skill Pack Bucket (Reusable Atomic Skill Units)' },
};
const ADOPTION_LABELS: Readonly<Record<string, readonly [string, string]>> = {
  desktop_mounted: ['桌面已挂载', 'Desktop Mounted'],
  desktop_partial_blocked: ['桌面部分受阻', 'Desktop Partial Blocked'],
  controlled_beta: ['受控内测', 'Controlled Beta'],
  desktop_automation: ['桌面自动化', 'Desktop Automation'],
  sage_pack_builtin: ['内置基线包', 'Built-in Baseline Pack'],
};
const ROLE_LABELS: Readonly<Record<string, readonly [string, string]>> = {
  owner: ['所有者', 'Owner'],
  billing_admin: ['计费管理员', 'Billing Admin'],
  member: ['成员', 'Member'],
};

const toAssetKind = (raw: unknown, fallback: AssetKind = 'workflow'): AssetKind =>
  typeof raw === 'string' && VALID_KINDS.has(raw as AssetKind) ? (raw as AssetKind) : fallback;

const toGateState = (raw: unknown): GateCheckState =>
  raw === 'passed' || raw === 'not_applicable' ? 'passed' : raw === 'blocked' || raw === 'pending' ? raw : 'unknown';

export function receiptStateTone(st: HostReceiptItemState | 'partial_blocked'): 'success' | 'error' | 'warning' | 'neutral' {
  if (st === 'succeeded') return 'success';
  if (st === 'failed') return 'error';
  return st === 'pending' || st === 'partial_blocked' ? 'warning' : 'neutral';
}

export function resolvePlanReceiptState(plan: IssuedAccessPlanSnapshot): HostReceiptItemState | 'partial_blocked' {
  if (plan.latestReceipt) return plan.latestReceipt.overallState;
  const st = plan.receiptOverallState;
  return st === 'succeeded' || st === 'failed' || st === 'pending' || st === 'partial_blocked' ? st : 'unknown';
}

export function mapCatalogToAccessCandidates(
  catalogItems: readonly CatalogAssetDto[],
  fallbackCandidates: readonly AccessPlanCandidateRecord[],
): readonly AccessPlanCandidateRecord[] {
  const eligible = catalogItems.filter((item) => item.declared_supply_state !== 'explicit_gap');
  if (eligible.length === 0) return fallbackCandidates;
  const fbBySlug = new Map(fallbackCandidates.map((fb) => [fb.slug, fb]));
  return eligible.map((item) => {
    const fb = fbBySlug.get(item.slug);
    const bucket = BUCKET_BY_KIND[item.asset_kind] ?? BUCKET_BY_KIND.workflow;
    const version = item.versions.solution_release_version || fb?.currentVersion || 'v1.0.0';
    const reuse = item.workspace_reuse.items;
    const reusedZh = reuse.filter((r) => r.status === 'reused_in_workspace').map((r) => r.label_zh || r.slug);
    const reusedEn = reuse.filter((r) => r.status === 'reused_in_workspace').map((r) => r.label_en || r.slug);
    const addedZh = reuse.filter((r) => r.status !== 'reused_in_workspace').map((r) => r.label_zh || r.slug);
    const addedEn = reuse.filter((r) => r.status !== 'reused_in_workspace').map((r) => r.label_en || r.slug);
    const depZh = item.dependencies.all.map((d) => d.label_zh || d.slug);
    const depEn = item.dependencies.all.map((d) => d.label_en || d.slug);
    return {
      slug: item.slug, assetKind: item.asset_kind, wave: item.wave, bizDomainId: item.biz_domain_id,
      nameZh: item.name_zh || fb?.nameZh || item.slug, nameEn: item.name_en || fb?.nameEn || item.slug,
      targetBucket: fb?.targetBucket ?? bucket.bucket,
      targetBucketLabelZh: fb?.targetBucketLabelZh ?? bucket.zh,
      targetBucketLabelEn: fb?.targetBucketLabelEn ?? bucket.en,
      currentVersion: version,
      reusedComponentsZh: reusedZh.length > 0 ? reusedZh : fb?.reusedComponentsZh ?? (depZh.length > 0 ? depZh : ['当前工作区暂无可复用前置依赖']),
      reusedComponentsEn: reusedEn.length > 0 ? reusedEn : fb?.reusedComponentsEn ?? (depEn.length > 0 ? depEn : ['No reusable workspace prerequisites yet']),
      addedComponentsZh: addedZh.length > 0 ? addedZh : fb?.addedComponentsZh ?? [`${item.name_zh || item.slug} ${version}`],
      addedComponentsEn: addedEn.length > 0 ? addedEn : fb?.addedComponentsEn ?? [`${item.name_en || item.slug} ${version}`],
      authDeltaZh: fb?.authDeltaZh ?? '按受控只读边界核验所需数据源连接（严格锁定 read_only，0 写权限）',
      authDeltaEn: fb?.authDeltaEn ?? 'Verifies scoped read-only data connections (locked to read_only, 0 write access)',
      estimatedUnitCredits: typeof item.pricing.unit_price_credits === 'number' ? item.pricing.unit_price_credits : (fb?.estimatedUnitCredits ?? 0),
      receiptItems: fb?.receiptItems ?? [],
    };
  });
}

export interface AccessPlanDeltaView {
  readonly reusedLines: readonly string[];
  readonly addedLines: readonly string[];
  readonly authDeltaText: string;
  readonly estimatedUnitCredits: number;
  readonly availableCreditsText: string | null;
  readonly liveDeductionEnabled: boolean | null;
  readonly isServerDelta: boolean;
}

function formatDeltaComponent(entry: unknown, locale: Locale): string | null {
  const rec = asRecord(entry);
  const slug = asString(rec?.slug);
  if (!rec || !slug) return null;
  const ver = asString(rec.version);
  const suffix = asString(rec.sanbao_bucket) || asString(rec.asset_kind);
  const head = ver ? `${slug} ${ver}` : slug;
  return suffix ? (locale === 'en' ? `${head} (${suffix})` : `${head} · ${suffix}`) : head;
}

export function resolveAccessPlanDeltaView(
  activeCandidate: AccessPlanCandidateRecord,
  issuedPlan: IssuedAccessPlanSnapshot | null,
  locale: Locale,
): AccessPlanDeltaView {
  const diff = issuedPlan?.reuseDiff ?? null;
  const hasServer = diff !== null && (
    Array.isArray(diff.reused_components) || Array.isArray(diff.added_components) ||
    Array.isArray(diff.permission_deltas) || asRecord(diff.quota_impact) !== null
  );
  if (!hasServer || !diff) {
    return {
      reusedLines: locale === 'en' ? activeCandidate.reusedComponentsEn : activeCandidate.reusedComponentsZh,
      addedLines: locale === 'en' ? activeCandidate.addedComponentsEn : activeCandidate.addedComponentsZh,
      authDeltaText: locale === 'en' ? activeCandidate.authDeltaEn : activeCandidate.authDeltaZh,
      estimatedUnitCredits: activeCandidate.estimatedUnitCredits,
      availableCreditsText: null, liveDeductionEnabled: null, isServerDelta: false,
    };
  }
  const reused = (Array.isArray(diff.reused_components) ? diff.reused_components : [])
    .map((e) => formatDeltaComponent(e, locale)).filter((v): v is string => v !== null);
  const added = (Array.isArray(diff.added_components) ? diff.added_components : [])
    .map((e) => formatDeltaComponent(e, locale)).filter((v): v is string => v !== null);
  const perms = (Array.isArray(diff.permission_deltas) ? diff.permission_deltas : [])
    .map((e) => {
      const rec = asRecord(e);
      const conn = asString(rec?.connector_type);
      return conn ? `${conn} (${asString(rec?.required_tier) || 'read_only'})` : null;
    })
    .filter((v): v is string => v !== null);
  const quota = asRecord(diff.quota_impact);
  const avail = quota?.available_credits;
  return {
    reusedLines: reused.length > 0 ? reused : [locale === 'en' ? 'No pre-existing components reused' : '本次快照无已复用既有组件'],
    addedLines: added.length > 0 ? added : [locale === 'en' ? 'All required components already mounted' : '所需组件均已就绪，无新增挂载项'],
    authDeltaText: perms.length > 0
      ? (locale === 'en' ? `Adds scoped read-only connector authorization: ${perms.join(', ')}` : `新增受控只读连接授权：${perms.join('、')}`)
      : (locale === 'en' ? 'No new external connector authorizations required (read_only ceiling maintained)' : '本次计划无新增外部连接器授权（保持只读权限封顶）'),
    estimatedUnitCredits: asNullableNumber(quota?.estimated_unit_credits) ?? activeCandidate.estimatedUnitCredits,
    availableCreditsText: typeof avail === 'string' && avail.trim() ? avail : typeof avail === 'number' && Number.isFinite(avail) ? String(avail) : null,
    liveDeductionEnabled: typeof quota?.live_deduction_enabled === 'boolean' ? quota.live_deduction_enabled : null,
    isServerDelta: true,
  };
}

export const extractHistoricalAccessPlans = (raw: unknown): readonly IssuedAccessPlanSnapshot[] =>
  mapAccessPlansList(raw);

function mapBackendSevenGatesToSix(rawGates: readonly unknown[]): readonly OwnedSevenGateInput[] {
  const byDim = new Map<string, { state: GateCheckState; reasonZh?: string; reasonEn?: string }>();
  for (const entry of rawGates) {
    const rec = asRecord(entry);
    const dim = asString(rec?.dimension);
    if (!rec || !dim) continue;
    const reason = asString(rec.blocker_reason);
    byDim.set(dim, {
      state: toGateState(rec.state),
      reasonZh: asString(rec.blocker_reason_zh) || reason || undefined,
      reasonEn: asString(rec.blocker_reason_en) || reason || undefined,
    });
  }
  const [mounted, observable, approved, versionCompat, authValid, quotaReady, available] =
    ['mounted', 'engine_ready', 'compliance_ready', 'scoped', 'authorized', 'quota_ready', 'available'].map((k) => byDim.get(k));
  const otherFiveOk = [mounted, observable, approved, versionCompat, authValid].every((g) => (g?.state ?? 'passed') === 'passed');
  const enabled = quotaReady && quotaReady.state !== 'passed' ? quotaReady : !quotaReady && available ? available : available && available.state !== 'passed' && otherFiveOk ? available : quotaReady ?? available;
  return ([['mounted', mounted], ['observable', observable], ['enabled', enabled], ['approved', approved], ['version_compatible', versionCompat], ['auth_valid', authValid]] as const).map(([dimension, g]) => ({
    dimension, state: g?.state ?? 'unknown',
    ...(g?.reasonZh ? { customReasonZh: g.reasonZh } : {}),
    ...(g?.reasonEn ? { customReasonEn: g.reasonEn } : {}),
  }));
}

function normalizeSixGates(item: UnknownRecord, fb?: OwnedCapabilityRecord): readonly OwnedSevenGateInput[] {
  if (Array.isArray(item.sixGates) && item.sixGates.length > 0) {
    const out = item.sixGates.flatMap((entry) => {
      const rec = asRecord(entry);
      const dim = asString(rec?.dimension);
      if (!rec || !VALID_SIX_DIMS.has(dim as Exclude<OwnedGateDimensionKey, 'available'>)) return [];
      const customReasonZh = asString(rec.customReasonZh) || undefined;
      const customReasonEn = asString(rec.customReasonEn) || undefined;
      return [{
        dimension: dim as Exclude<OwnedGateDimensionKey, 'available'>,
        state: toGateState(rec.state),
        ...(customReasonZh ? { customReasonZh } : {}),
        ...(customReasonEn ? { customReasonEn } : {}),
      }];
    });
    if (out.length > 0) return out;
  }
  if (Array.isArray(item.gates_7d) && item.gates_7d.length > 0) return mapBackendSevenGatesToSix(item.gates_7d);
  return fb?.sixGates ?? (['mounted', 'observable', 'enabled', 'approved', 'version_compatible', 'auth_valid'] as const).map(
    (dimension) => ({ dimension, state: 'unknown' as const }),
  );
}

export interface NormalizedOwnedResult {
  readonly records: readonly OwnedCapabilityRecord[];
  readonly isLiveResponse: boolean;
}

export function normalizeOwnedCapabilityRecords(
  rawResponse: unknown,
  fallbackRecords: readonly OwnedCapabilityRecord[],
): NormalizedOwnedResult {
  const body = asRecord(rawResponse);
  if (!body || !Array.isArray(body.items)) return { records: fallbackRecords, isLiveResponse: false };
  if (body.items.length === 0) {
    const isRealEmpty = body.zero_second_ledger === true || body.total === 0 || asRecord(body.account) !== null;
    return isRealEmpty ? { records: [], isLiveResponse: true } : { records: fallbackRecords, isLiveResponse: false };
  }
  const fbBySlug = new Map(fallbackRecords.map((fb) => [fb.slug, fb]));
  const records = body.items.flatMap((entry) => {
    const item = asRecord(entry);
    const slug = asString(item?.slug);
    if (!item || !slug) return [];
    const fb = fbBySlug.get(slug);
    const assetKind = toAssetKind(item.assetKind ?? item.asset_kind, fb?.assetKind ?? 'workflow');
    const versions = asRecord(item.versions);
    const sources = Array.isArray(item.adoption_sources) ? item.adoption_sources.filter((s): s is string => typeof s === 'string') : [];
    const srcZh = sources.map((s) => ADOPTION_LABELS[s]?.[0] ?? s).join(' · ');
    const srcEn = sources.map((s) => ADOPTION_LABELS[s]?.[1] ?? s).join(' · ');
    const bucket = BUCKET_BY_KIND[assetKind] ?? BUCKET_BY_KIND.workflow;
    return [{
      slug, assetKind, wave: (item.wave === 2 ? 2 : (fb?.wave ?? 1)) as 1 | 2,
      bizDomainId: asNumber(item.bizDomainId ?? item.biz_domain_id ?? item.biz_domain, fb?.bizDomainId ?? 1),
      nameZh: asString(item.nameZh) || asString(item.name_zh) || asString(item.name) || fb?.nameZh || slug,
      nameEn: asString(item.nameEn) || asString(item.name_en) || asString(item.name) || fb?.nameEn || slug,
      summaryZh: asString(item.summaryZh) || asString(item.summary_zh) || asString(item.summary) || fb?.summaryZh || '',
      summaryEn: asString(item.summaryEn) || asString(item.summary_en) || asString(item.summary) || fb?.summaryEn || '',
      pinnedReleaseVersion: asString(item.pinnedReleaseVersion) || asString(item.pinned_release_version) || asString(versions?.solution_release_version) || fb?.pinnedReleaseVersion || 'v1.0.0',
      workspaceSlotZh: asString(item.workspaceSlotZh) || (srcZh ? `${bucket.zh.split('（')[0]} · ${srcZh}` : fb?.workspaceSlotZh ?? bucket.zh),
      workspaceSlotEn: asString(item.workspaceSlotEn) || (srcEn ? `${bucket.en.split(' (')[0]} · ${srcEn}` : fb?.workspaceSlotEn ?? bucket.en),
      sixGates: normalizeSixGates(item, fb),
    }];
  });
  return records.length > 0 ? { records, isLiveResponse: true } : { records: fallbackRecords, isLiveResponse: false };
}

export interface LiveBillingEntityOption extends BillingEntityOption { readonly apiKeysLimit: number; }
export interface NormalizedEntitlementsPayload {
  readonly entities: readonly LiveBillingEntityOption[];
  readonly records: readonly EntitlementLicenseRecord[];
  readonly isLiveResponse: boolean;
  readonly activeEntityId: string | null;
}

export function normalizeEntitlementsLivePayload(
  rawResponse: unknown,
  catalogItems: readonly CatalogAssetDto[],
  fallbackEntities: readonly BillingEntityOption[],
  fallbackRecords: readonly EntitlementLicenseRecord[],
): NormalizedEntitlementsPayload {
  const body = asRecord(rawResponse);
  const catBySlug = new Map(catalogItems.map((c) => [c.slug, c]));
  const fbBySlug = new Map(fallbackRecords.map((r) => [r.slug, r]));
  const defaultEntities: readonly LiveBillingEntityOption[] = fallbackEntities.map((e) => ({ ...e, apiKeysLimit: 20 }));
  if (!body) return { entities: defaultEntities, records: fallbackRecords, isLiveResponse: false, activeEntityId: null };

  const [account, verif, funding, quota] = [asRecord(body.account), asRecord(body.entity_verification), asRecord(body.funding), asRecord(body.quota_summary)];
  const hasEnvelope = Boolean(account || verif || funding || quota);
  let entities = defaultEntities;
  let activeEntityId: string | null = null;
  if (hasEnvelope) {
    const rawKind = asString(verif?.entity_kind) || asString(account?.kind);
    const kind: 'personal' | 'enterprise' = rawKind === 'business' || rawKind === 'enterprise' ? 'enterprise' : 'personal';
    const allowed = verif?.formal_activation_allowed === true || body.formal_activation_allowed === true;
    const rolePair = ROLE_LABELS[asString(account?.role) || 'member'] ?? ['成员', 'Member'];
    const name = asString(account?.name) || (kind === 'enterprise' ? '当前企业计费主体' : '当前个人计费主体');
    const entityId = asString(account?.id) || fallbackEntities[0]?.entityId || 'acct-live';
    entities = [{
      entityId, kind, displayNameZh: name, displayNameEn: name,
      verificationState: allowed ? 'verified' : 'pending_primary_admin',
      roleLabelZh: `${rolePair[0]} · ${allowed ? '已完成主体核验' : '待企业主管理员确认授权范围'}`,
      roleLabelEn: `${rolePair[1]} · ${allowed ? 'Entity Verified' : 'Awaiting Primary Admin Confirmation'}`,
      sharedPoolAvailableCredits: asNumber(funding?.available, 0),
      reservedFrozenCredits: asNumber(quota?.month_reserved_credits, 0),
      monthlyCapCredits: asNumber(quota?.monthly_budget_credits ?? 0, 0),
      activeApiKeysCount: asNumber(quota?.active_api_keys_count, 0),
      apiKeysLimit: asNumber(quota?.api_keys_limit ?? 20, 20),
    }];
    activeEntityId = entityId;
  }

  const rawItems = Array.isArray(body.items) ? body.items : [];
  let records: EntitlementLicenseRecord[] = [];
  if (rawItems.length > 0) {
    records = rawItems.flatMap((entry) => {
      const rec = asRecord(entry);
      const slug = asString(rec?.slug);
      if (!rec || !slug) return [];
      const fb = fbBySlug.get(slug);
      const cat = catBySlug.get(slug);
      return [{
        slug, assetKind: toAssetKind(rec.assetKind ?? rec.asset_kind, cat?.asset_kind ?? fb?.assetKind ?? 'workflow'),
        wave: (rec.wave === 2 ? 2 : (cat?.wave ?? fb?.wave ?? 1)) as 1 | 2,
        bizDomainId: asNumber(rec.bizDomainId ?? rec.biz_domain_id ?? rec.biz_domain, cat?.biz_domain_id ?? fb?.bizDomainId ?? 1),
        nameZh: asString(rec.nameZh) || asString(rec.name_zh) || cat?.name_zh || fb?.nameZh || slug,
        nameEn: asString(rec.nameEn) || asString(rec.name_en) || cat?.name_en || fb?.nameEn || slug,
        licenseStateZh: asString(rec.licenseStateZh) || asString(rec.license_state_zh) || fb?.licenseStateZh || '受控试跑许可（未自动装配）',
        licenseStateEn: asString(rec.licenseStateEn) || asString(rec.license_state_en) || fb?.licenseStateEn || 'Controlled Trial License (Not Auto-Mounted)',
        freeTrialRemainingUnits: asNumber(rec.freeTrialRemainingUnits ?? rec.free_trial_remaining_units, fb?.freeTrialRemainingUnits ?? 0),
        unitCredits: asNumber(rec.unitCredits ?? rec.unit_credits ?? rec.unit_price_credits, cat?.pricing.unit_price_credits ?? fb?.unitCredits ?? 0),
        maxPermissionTier: 'read_only' as const,
      }];
    });
  } else if (hasEnvelope || Array.isArray(body.trial_entitlements)) {
    const trialBySlug = new Map<string, { units: number; available: boolean }>();
    for (const entry of Array.isArray(body.trial_entitlements) ? body.trial_entitlements : []) {
      const t = asRecord(entry);
      const slug = asString(t?.workflow) || asString(t?.slug);
      if (slug) trialBySlug.set(slug, { units: asNumber(t?.trial_units, 0), available: t?.trial_available === true });
    }
    const wfItems = catalogItems.filter((c) => c.asset_kind === 'workflow' && c.declared_supply_state !== 'explicit_gap');
    const orderedSlugs = Array.from(new Set([...(wfItems.length > 0 ? wfItems.map((c) => c.slug) : fallbackRecords.map((r) => r.slug)), ...trialBySlug.keys()]));
    records = orderedSlugs.map((slug) => {
      const cat = catBySlug.get(slug);
      const fb = fbBySlug.get(slug);
      const trial = trialBySlug.get(slug);
      const isRunnable = cat?.declared_supply_state === 'runnable';
      return {
        slug, assetKind: cat?.asset_kind ?? fb?.assetKind ?? 'workflow', wave: cat?.wave ?? fb?.wave ?? 1,
        bizDomainId: cat?.biz_domain_id ?? fb?.bizDomainId ?? 1,
        nameZh: cat?.name_zh || fb?.nameZh || slug, nameEn: cat?.name_en || fb?.nameEn || slug,
        licenseStateZh: trial?.available ? '受控免费试跑许可已就绪（未自动装配）' : isRunnable ? '共享池受控预留许可已就绪（未自动装配）' : fb?.licenseStateZh ?? '筹备期许可预览（未自动装配）',
        licenseStateEn: trial?.available ? 'Controlled Free Trial License Ready (Not Auto-Mounted)' : isRunnable ? 'Shared-Pool Controlled Reservation Ready (Not Auto-Mounted)' : fb?.licenseStateEn ?? 'Preparation License Preview (Not Auto-Mounted)',
        freeTrialRemainingUnits: trial ? (trial.available ? trial.units : 0) : (cat?.pricing.trial_available ? cat.pricing.trial_units : (fb?.freeTrialRemainingUnits ?? 0)),
        unitCredits: cat?.pricing.unit_price_credits ?? fb?.unitCredits ?? 0,
        maxPermissionTier: 'read_only',
      };
    });
  }
  return { entities, records: records.length > 0 ? records : fallbackRecords, isLiveResponse: hasEnvelope || rawItems.length > 0 || Array.isArray(body.trial_entitlements), activeEntityId };
}

export function buildDynamicExitTargets(
  ownedItems: readonly OwnedCapabilityRecord[],
  catalogItems: readonly CatalogAssetDto[],
  fallbackRecords: readonly ExitGovernanceRecord[],
): readonly ExitGovernanceRecord[] {
  const fbBySlug = new Map(fallbackRecords.map((fb) => [fb.slug, fb]));
  const toTarget = (
    item: { readonly slug: string; readonly assetKind: AssetKind; readonly wave: 1 | 2; readonly bizDomainId: number; readonly nameZh: string; readonly nameEn: string },
  ): ExitGovernanceRecord => {
    const fb = fbBySlug.get(item.slug);
    return { ...item, inflightRunsCount: fb?.inflightRunsCount ?? 0, openAppealsCount: fb?.openAppealsCount ?? 0, exportableDeliverablesCount: fb?.exportableDeliverablesCount ?? 0, sharedLocks: fb?.sharedLocks ?? [] };
  };
  if (ownedItems.length > 0) return ownedItems.map(toTarget);
  const eligible = catalogItems.filter((c) => c.declared_supply_state !== 'explicit_gap');
  const source = eligible.filter((c) => c.asset_kind === 'workflow');
  const chosen = source.length > 0 ? source : eligible;
  return chosen.length > 0
    ? chosen.map((c) => toTarget({ slug: c.slug, assetKind: c.asset_kind, wave: c.wave, bizDomainId: c.biz_domain_id, nameZh: c.name_zh, nameEn: c.name_en }))
    : fallbackRecords;
}
