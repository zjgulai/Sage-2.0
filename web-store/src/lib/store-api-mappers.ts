/* Shared parsing helpers and console/device API DTO mappers. */


export type UnknownRecord = Record<string, unknown>;

export function asRecord(value: unknown): UnknownRecord | null {
  return typeof value === 'object' && value !== null && !Array.isArray(value)
    ? (value as UnknownRecord)
    : null;
}

export function asString(value: unknown, fallback = ''): string {
  return typeof value === 'string' ? value : fallback;
}

export function asNumber(value: unknown, fallback = 0): number {
  if (typeof value === 'number' && Number.isFinite(value)) {
    return value;
  }
  if (typeof value === 'string' && value.trim() !== '') {
    const parsed = Number(value);
    if (Number.isFinite(parsed)) {
      return parsed;
    }
  }
  return fallback;
}

export function asNullableNumber(value: unknown): number | null {
  if (value === null || value === undefined || value === '') {
    return null;
  }
  return asNumber(value);
}

export function asBool(value: unknown): boolean {
  return value === true;
}

/* -------------------------------------------------------------------------- */
/* API Key console contracts                                                  */
/* -------------------------------------------------------------------------- */

export interface ConsoleApiKeyItemDto {
  readonly id: string;
  readonly name: string;
  readonly display: string;
  readonly prefix: string;
  readonly last4: string;
  readonly status: 'active' | 'rotating' | 'expiring' | 'revoked';
  readonly workflows: readonly string[];
  readonly monthlyBudget: number;
  readonly perRunCap: number;
  readonly monthUsed: number;
  readonly reserved: number;
  readonly validityDays: number;
  readonly expiresAt: string | null;
  readonly rotationEndsAt: string | null;
  readonly lastUsedAt: string | null;
  readonly createdAt: string | null;
  readonly source: string;
  readonly clientName: string;
}

export function mapKeyStatus(raw: unknown): ConsoleApiKeyItemDto['status'] {
  if (raw === 'rotating' || raw === 'expiring' || raw === 'revoked') {
    return raw;
  }
  return 'active';
}

export function mapKeyDict(raw: unknown): ConsoleApiKeyItemDto | null {
  const item = asRecord(raw);
  if (!item) return null;
  const id = asString(item.id);
  if (!id) return null;
  const prefix = asString(item.prefix);
  const last4 = asString(item.last4);
  const display = asString(item.display) || `${prefix}…${last4}`;
  const workflowsRaw = Array.isArray(item.workflows) ? item.workflows : [];
  const workflows = workflowsRaw.filter(
    (entry): entry is string => typeof entry === 'string',
  );
  return {
    id,
    name: asString(item.name),
    display,
    prefix,
    last4,
    status: mapKeyStatus(item.status),
    workflows,
    monthlyBudget: asNumber(item.monthly_budget),
    perRunCap: asNumber(item.per_run_cap),
    monthUsed: asNumber(item.month_used),
    reserved: asNumber(item.reserved),
    validityDays: asNumber(item.validity_days),
    expiresAt: asString(item.expires_at) || null,
    rotationEndsAt: asString(item.rotation_ends_at) || null,
    lastUsedAt: asString(item.last_used_at) || null,
    createdAt: asString(item.created_at) || null,
    source: asString(item.source),
    clientName: asString(item.client_name),
  };
}

export interface StoreWorkflowOptionDto {
  readonly slug: string;
  readonly nameZh: string;
  readonly nameEn: string;
  readonly status: string;
}

export function mapWorkflowOption(raw: unknown): StoreWorkflowOptionDto | null {
  const item = asRecord(raw);
  if (!item) return null;
  const slug = asString(item.slug);
  if (!slug) return null;
  return {
    slug,
    nameZh: asString(item.name_zh) || slug,
    nameEn: asString(item.name_en) || slug,
    status: asString(item.status) || 'preparing',
  };
}

export function mapWorkflowOptions(raw: unknown): readonly StoreWorkflowOptionDto[] {
  if (!Array.isArray(raw)) return [];
  const out: StoreWorkflowOptionDto[] = [];
  for (const entry of raw) {
    const mapped = mapWorkflowOption(entry);
    if (mapped) out.push(mapped);
  }
  return out;
}

export interface BudgetSummaryDto {
  readonly monthlyBudget: number | null;
  readonly monthUsed: number;
  readonly remaining: number | null;
}

export function mapBudgetSummary(raw: unknown): BudgetSummaryDto | null {
  const item = asRecord(raw);
  if (!item) return null;
  return {
    monthlyBudget: asNullableNumber(item.monthly_budget),
    monthUsed: asNumber(item.month_used),
    remaining: asNullableNumber(item.remaining),
  };
}

export interface ConsoleMetaDto {
  readonly account: {
    readonly id: string;
    readonly name: string;
    readonly kind: 'personal' | 'business';
  } | null;
  readonly role: string | null;
  readonly canManage: boolean;
  readonly canRevoke: boolean;
  readonly limit: number;
  readonly count: number;
  readonly atLimit: boolean;
  readonly budget: BudgetSummaryDto | null;
  readonly balance: number | null;
  readonly balanceScope: string | null;
  readonly workflows: readonly StoreWorkflowOptionDto[];
}

export interface ConsoleKeysResponse {
  readonly keys: readonly ConsoleApiKeyItemDto[];
  readonly meta: ConsoleMetaDto;
}

export function mapConsoleKeysResponse(raw: unknown): ConsoleKeysResponse {
  const body = asRecord(raw) ?? {};
  const keysRaw = Array.isArray(body.keys) ? body.keys : [];
  const keys: ConsoleApiKeyItemDto[] = [];
  for (const entry of keysRaw) {
    const mapped = mapKeyDict(entry);
    if (mapped) keys.push(mapped);
  }
  const accountRaw = asRecord(body.account);
  return {
    keys,
    meta: {
      account: accountRaw
        ? {
            id: asString(accountRaw.id),
            name: asString(accountRaw.name),
            kind: accountRaw.kind === 'business' ? 'business' : 'personal',
          }
        : null,
      role: asString(body.role) || null,
      canManage: asBool(body.can_manage),
      canRevoke: asBool(body.can_revoke),
      limit: asNumber(body.limit),
      count: asNumber(body.count),
      atLimit: asBool(body.at_limit),
      budget: mapBudgetSummary(body.budget),
      balance: asNullableNumber(body.balance),
      balanceScope: asString(body.balance_scope) || null,
      workflows: mapWorkflowOptions(body.workflows),
    },
  };
}

/* -------------------------------------------------------------------------- */
/* Usage ledger contract                                                      */
/* -------------------------------------------------------------------------- */

export interface ConsoleUsageRowDto {
  readonly id: string;
  readonly groupKind: 'source' | 'workflow' | 'key';
  readonly labelZh: string;
  readonly labelEn: string;
  readonly runsCount: number;
  readonly billableUnits: number;
  readonly reservedCredits: number;
  readonly monthChargedCredits: number;
  readonly refundedCredits: number;
  readonly chargedCredits: number;
  readonly listChargeCredits: number;
}

export interface ConsoleUsageResponse {
  readonly group: 'source' | 'workflow' | 'key';
  readonly scope: string;
  readonly rows: readonly ConsoleUsageRowDto[];
}

const SOURCE_GROUP_LABELS: Readonly<Record<string, readonly [string, string]>> = {
  web: ['网页远程运行舱', 'Web Remote Pod'],
  app: ['桌面端 App 运行', 'Desktop App Run'],
  agent: ['AI 工具 / Key 调用', 'AI Tool / Key Calls'],
};

function normalizeUsageGroup(value: unknown): 'source' | 'workflow' | 'key' {
  if (value === 'source' || value === 'key') return value;
  return 'workflow';
}

export function mapUsageResponse(
  raw: unknown,
  fallbackGroup: 'source' | 'workflow' | 'key',
): ConsoleUsageResponse {
  const body = asRecord(raw) ?? {};
  const group = normalizeUsageGroup(body.group ?? fallbackGroup);
  const items = Array.isArray(body.items) ? body.items : [];
  const rows: ConsoleUsageRowDto[] = [];
  for (const entry of items) {
    const item = asRecord(entry);
    if (!item) continue;
    const id = asString(item.id) || 'unknown';
    let labelZh = id;
    let labelEn = id;
    if (group === 'workflow') {
      labelZh = asString(item.name_zh) || asString(item.name) || id;
      labelEn = asString(item.name_en) || asString(item.name) || id;
    } else if (group === 'key') {
      const name = asString(item.name);
      const display = asString(item.display) || id;
      labelZh = name ? `${name} (${display})` : display;
      labelEn = name ? `${name} (${display})` : display;
    } else {
      const pair = SOURCE_GROUP_LABELS[id];
      if (pair) {
        labelZh = pair[0];
        labelEn = pair[1];
      }
    }
    rows.push({
      id,
      groupKind: group,
      labelZh,
      labelEn,
      runsCount: asNumber(item.runs),
      billableUnits: asNumber(item.units),
      reservedCredits: asNumber(item.reserved),
      monthChargedCredits: asNumber(item.month_charged),
      refundedCredits: asNumber(item.refunded),
      chargedCredits: asNumber(item.charged),
      listChargeCredits: asNumber(item.list_charge),
    });
  }
  return {
    group,
    scope: asString(body.scope) || 'mine',
    rows,
  };
}

/* -------------------------------------------------------------------------- */
/* API key call logs contract                                                 */
/* -------------------------------------------------------------------------- */

export interface ConsoleKeyCallLogDto {
  readonly callId: string;
  readonly timestamp: string;
  readonly tool: string;
  readonly runId: string;
  readonly ip: string;
  readonly outcome: string;
  readonly credits: number;
}

export interface KeyCallsResponse {
  readonly items: readonly ConsoleKeyCallLogDto[];
  readonly nextOffset: number | null;
}

export function mapKeyCallsResponse(raw: unknown): KeyCallsResponse {
  const body = asRecord(raw) ?? {};
  const rawItems = Array.isArray(body.items) ? body.items : [];
  const items: ConsoleKeyCallLogDto[] = [];
  rawItems.forEach((entry, index) => {
    const item = asRecord(entry);
    if (!item) return;
    const createdAt = asString(item.created_at);
    const tool = asString(item.tool) || 'unknown';
    items.push({
      callId: `${createdAt || 'call'}-${index}`,
      timestamp: createdAt,
      tool,
      runId: asString(item.run_id),
      ip: asString(item.ip),
      outcome: asString(item.outcome),
      credits: asNumber(item.credits),
    });
  });
  return {
    items,
    nextOffset: asNullableNumber(body.next_offset),
  };
}

/* -------------------------------------------------------------------------- */
/* Device auth contracts                                                      */
/* -------------------------------------------------------------------------- */

export interface DeviceAccountOptionDto {
  readonly id: string;
  readonly name: string;
  readonly kind: 'personal' | 'business';
  readonly role: 'owner' | 'billing_admin' | 'member';
  readonly balance: number | null;
}

export interface DeviceLookupResponse {
  readonly userCode: string;
  readonly clientName: string;
  readonly expiresAt: string;
  readonly accounts: readonly DeviceAccountOptionDto[];
}

export function mapDeviceLookupResponse(raw: unknown): DeviceLookupResponse {
  const body = asRecord(raw) ?? {};
  const accountsRaw = Array.isArray(body.accounts) ? body.accounts : [];
  const accounts: DeviceAccountOptionDto[] = [];
  for (const entry of accountsRaw) {
    const item = asRecord(entry);
    if (!item) continue;
    const id = asString(item.id);
    if (!id) continue;
    const roleRaw = asString(item.role);
    const role: DeviceAccountOptionDto['role'] =
      roleRaw === 'owner' || roleRaw === 'billing_admin' ? roleRaw : 'member';
    accounts.push({
      id,
      name: asString(item.name) || id,
      kind: item.kind === 'business' ? 'business' : 'personal',
      role,
      balance: asNullableNumber(item.balance),
    });
  }
  return {
    userCode: asString(body.user_code),
    clientName: asString(body.client_name),
    expiresAt: asString(body.expires_at),
    accounts,
  };
}

export interface DeviceAccountKeyDto {
  readonly id: string;
  readonly name: string;
  readonly display: string;
  readonly lastUsedAt: string | null;
  readonly status: string;
}

export interface DeviceAccountScopeResponse {
  readonly keys: readonly DeviceAccountKeyDto[];
  readonly count: number;
  readonly limit: number;
  readonly atLimit: boolean;
  readonly budget: BudgetSummaryDto | null;
  readonly workflows: readonly StoreWorkflowOptionDto[];
}

export function mapDeviceAccountResponse(raw: unknown): DeviceAccountScopeResponse {
  const body = asRecord(raw) ?? {};
  const keysRaw = Array.isArray(body.keys) ? body.keys : [];
  const keys: DeviceAccountKeyDto[] = [];
  for (const entry of keysRaw) {
    const item = asRecord(entry);
    if (!item) continue;
    const id = asString(item.id);
    if (!id) continue;
    keys.push({
      id,
      name: asString(item.name),
      display: asString(item.display) || id,
      lastUsedAt: asString(item.last_used_at) || null,
      status: asString(item.status) || 'active',
    });
  }
  return {
    keys,
    count: asNumber(body.count),
    limit: asNumber(body.limit),
    atLimit: asBool(body.at_limit),
    budget: mapBudgetSummary(body.budget),
    workflows: mapWorkflowOptions(body.workflows),
  };
}

export interface DeviceConfirmSummaryDto {
  readonly item: ConsoleApiKeyItemDto | null;
  readonly account: { readonly id: string; readonly name: string; readonly kind: string } | null;
  readonly replaced: ConsoleApiKeyItemDto | null;
}

export function mapDeviceConfirmResponse(raw: unknown): DeviceConfirmSummaryDto {
  const body = asRecord(raw) ?? {};
  const accountRaw = asRecord(body.account);
  return {
    item: mapKeyDict(body.item),
    account: accountRaw
      ? {
          id: asString(accountRaw.id),
          name: asString(accountRaw.name),
          kind: asString(accountRaw.kind),
        }
      : null,
    replaced: mapKeyDict(body.replaced),
  };
}

