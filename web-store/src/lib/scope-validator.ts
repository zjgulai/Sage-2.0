export const ALLOWED_CHANNELS = [
  'amazon',
  'shopify',
  'tiktok_shop',
  'meta_ads',
  'tiktok_ads',
  'google_ads',
  'youtube',
  'instagram',
  'reddit',
] as const;

export type SupportedChannel = (typeof ALLOWED_CHANNELS)[number];
export type ScopePeriodMode = 'unbounded' | 'rolling_days' | 'date_range';

export interface ScopePeriodValue {
  readonly mode: ScopePeriodMode;
  readonly days?: number;
  readonly start_date?: string;
  readonly end_date?: string;
}

export interface SixDimScopeValue {
  readonly schema_version: '1.0';
  readonly brand: '*' | readonly string[];
  readonly market: '*' | readonly string[];
  readonly channel: '*' | readonly SupportedChannel[];
  readonly product: '*' | readonly string[];
  readonly period: ScopePeriodValue;
  readonly campaign: '*' | 'none' | readonly string[];
}

const REQUIRED_KEYS = [
  'schema_version',
  'brand',
  'market',
  'channel',
  'product',
  'period',
  'campaign',
] as const;

const BRAND_RE = /^[a-z0-9][a-z0-9_-]{1,63}$/;
const MARKET_RE = /^[A-Z]{2}$/;
const PRODUCT_RE = /^[A-Za-z0-9][A-Za-z0-9_./:-]{1,119}$/;
const CAMPAIGN_RE = /^[A-Za-z0-9][A-Za-z0-9_.:-]{1,79}$/;
const REAL_ASIN_RE = /\bB0[A-Z0-9]{8}\b/i;

export class SixDimScopeValidationError extends Error {
  readonly field: string;
  readonly reasonCode: string;

  constructor(field: string, reasonCode: string, message: string) {
    super(`${field}: [${reasonCode}] ${message}`);
    this.name = 'SixDimScopeValidationError';
    this.field = field;
    this.reasonCode = reasonCode;
  }
}

export function validateSixDimScope(
  raw: Record<string, unknown>,
  options: { forbidRealAsin?: boolean } = {},
): SixDimScopeValue {
  const keys = Object.keys(raw);
  if (
    keys.length !== REQUIRED_KEYS.length ||
    !REQUIRED_KEYS.every((k) => Object.prototype.hasOwnProperty.call(raw, k))
  ) {
    throw new SixDimScopeValidationError(
      'root',
      'UNKNOWN_OR_MISSING_DIMENSION',
      'Six-dimension scope must contain exact required dimension keys.',
    );
  }

  if (raw.schema_version !== '1.0') {
    throw new SixDimScopeValidationError(
      'schema_version',
      'UNSUPPORTED_SCHEMA_VERSION',
      'schema_version must equal "1.0".',
    );
  }

  const brand = validateStringSet(raw.brand, 'brand', 50, BRAND_RE);
  const market = validateStringSet(raw.market, 'market', 60, MARKET_RE);
  const channel = validateChannelSet(raw.channel);
  const product = validateProductSet(raw.product, Boolean(options.forbidRealAsin));
  const period = validatePeriod(raw.period);
  const campaign = validateCampaignSet(raw.campaign);

  return {
    schema_version: '1.0',
    brand,
    market,
    channel,
    product,
    period,
    campaign,
  };
}

function validateStringSet(
  val: unknown,
  field: string,
  maxItems: number,
  pattern: RegExp,
): '*' | readonly string[] {
  if (val === '*') {
    return '*';
  }
  if (!Array.isArray(val) || val.length < 1 || val.length > maxItems) {
    throw new SixDimScopeValidationError(
      field,
      'CARDINALITY_OUT_OF_RANGE',
      `${field} must be "*" or a non-empty list up to ${maxItems} items.`,
    );
  }
  const seen = new Set<string>();
  const normalized: string[] = [];
  for (const item of val) {
    if (typeof item !== 'string' || !pattern.test(item)) {
      throw new SixDimScopeValidationError(
        field,
        'INVALID_TOKEN',
        `Invalid token in ${field}.`,
      );
    }
    if (seen.has(item)) {
      throw new SixDimScopeValidationError(
        field,
        'DUPLICATE_ITEMS',
        `Duplicate entry "${item}" in ${field}.`,
      );
    }
    seen.add(item);
    normalized.push(item);
  }
  normalized.sort();
  return normalized;
}

function validateChannelSet(val: unknown): '*' | readonly SupportedChannel[] {
  if (val === '*') {
    return '*';
  }
  const allowedSet = new Set<string>(ALLOWED_CHANNELS);
  if (!Array.isArray(val) || val.length < 1 || val.length > ALLOWED_CHANNELS.length) {
    throw new SixDimScopeValidationError(
      'channel',
      'CARDINALITY_OUT_OF_RANGE',
      'channel must be "*" or a supported channel list.',
    );
  }
  const seen = new Set<SupportedChannel>();
  const out: SupportedChannel[] = [];
  for (const item of val) {
    if (typeof item !== 'string' || !allowedSet.has(item)) {
      throw new SixDimScopeValidationError(
        'channel',
        'UNSUPPORTED_CHANNEL',
        'Unsupported channel identifier.',
      );
    }
    const typed = item as SupportedChannel;
    if (seen.has(typed)) {
      throw new SixDimScopeValidationError(
        'channel',
        'DUPLICATE_ITEMS',
        'Duplicate channel identifier.',
      );
    }
    seen.add(typed);
    out.push(typed);
  }
  out.sort();
  return out;
}

function validateProductSet(
  val: unknown,
  forbidRealAsin: boolean,
): '*' | readonly string[] {
  if (val === '*') {
    return '*';
  }
  if (!Array.isArray(val) || val.length < 1 || val.length > 200) {
    throw new SixDimScopeValidationError(
      'product',
      'CARDINALITY_OUT_OF_RANGE',
      'product list must contain 1..200 items.',
    );
  }
  const seen = new Set<string>();
  const out: string[] = [];
  for (const rawItem of val) {
    if (typeof rawItem !== 'string') {
      throw new SixDimScopeValidationError('product', 'INVALID_PRODUCT_TOKEN', 'Product must be string.');
    }
    const trimmed = rawItem.trim();
    if (!PRODUCT_RE.test(trimmed) || trimmed.includes('..')) {
      throw new SixDimScopeValidationError('product', 'INVALID_PRODUCT_TOKEN', 'Invalid product identifier.');
    }
    if (forbidRealAsin && REAL_ASIN_RE.test(trimmed)) {
      throw new SixDimScopeValidationError('product', 'REAL_ASIN_FORBIDDEN', 'Real marketplace B0 ASIN is forbidden.');
    }
    if (seen.has(trimmed)) {
      throw new SixDimScopeValidationError('product', 'DUPLICATE_ITEMS', 'Duplicate product reference.');
    }
    seen.add(trimmed);
    out.push(trimmed);
  }
  out.sort();
  return out;
}

function validatePeriod(val: unknown): ScopePeriodValue {
  if (typeof val !== 'object' || val === null || Array.isArray(val)) {
    throw new SixDimScopeValidationError('period', 'INVALID_TYPE', 'period must be an object.');
  }
  const rec = val as Record<string, unknown>;
  const mode = rec.mode;
  if (mode === 'unbounded') {
    if (Object.keys(rec).length !== 1) {
      throw new SixDimScopeValidationError('period', 'FORBIDDEN_PERIOD_PARAMETERS', 'unbounded period takes no extra keys.');
    }
    return { mode: 'unbounded' };
  }
  if (mode === 'rolling_days') {
    const days = rec.days;
    if (
      Object.keys(rec).length !== 2 ||
      typeof days !== 'number' ||
      !Number.isInteger(days) ||
      days < 1 ||
      days > 366
    ) {
      throw new SixDimScopeValidationError('period', 'ROLLING_DAYS_OUT_OF_RANGE', 'days must be integer 1..366.');
    }
    return { mode: 'rolling_days', days };
  }
  if (mode === 'date_range') {
    const start = rec.start_date;
    const end = rec.end_date;
    if (
      Object.keys(rec).length !== 3 ||
      typeof start !== 'string' ||
      typeof end !== 'string' ||
      !/^\d{4}-\d{2}-\d{2}$/.test(start) ||
      !/^\d{4}-\d{2}-\d{2}$/.test(end) ||
      start > end
    ) {
      throw new SixDimScopeValidationError('period', 'INVALID_PERIOD_DATE', 'Invalid date_range.');
    }
    return { mode: 'date_range', start_date: start, end_date: end };
  }
  throw new SixDimScopeValidationError('period', 'INVALID_PERIOD_MODE', 'Unsupported period mode.');
}

function validateCampaignSet(val: unknown): '*' | 'none' | readonly string[] {
  if (val === '*' || val === 'none') {
    return val;
  }
  if (!Array.isArray(val) || val.length < 1 || val.length > 100) {
    throw new SixDimScopeValidationError('campaign', 'CARDINALITY_OUT_OF_RANGE', 'campaign list must contain 1..100 items.');
  }
  const seen = new Set<string>();
  const out: string[] = [];
  for (const item of val) {
    if (typeof item !== 'string' || item === '*' || item === 'none' || !CAMPAIGN_RE.test(item)) {
      throw new SixDimScopeValidationError('campaign', 'INVALID_CAMPAIGN_TOKEN', 'Invalid campaign identifier.');
    }
    if (seen.has(item)) {
      throw new SixDimScopeValidationError('campaign', 'DUPLICATE_ITEMS', 'Duplicate campaign identifier.');
    }
    seen.add(item);
    out.push(item);
  }
  out.sort();
  return out;
}

export function canonicalSixDimScopeJson(scope: SixDimScopeValue): string {
  const periodObj: Record<string, unknown> = {};
  if (scope.period.days !== undefined) {
    periodObj.days = scope.period.days;
  }
  if (scope.period.end_date !== undefined) {
    periodObj.end_date = scope.period.end_date;
  }
  periodObj.mode = scope.period.mode;
  if (scope.period.start_date !== undefined) {
    periodObj.start_date = scope.period.start_date;
  }

  const ordered = {
    brand: scope.brand,
    campaign: scope.campaign,
    channel: scope.channel,
    market: scope.market,
    period: periodObj,
    product: scope.product,
    schema_version: scope.schema_version,
  };
  return JSON.stringify(ordered);
}
