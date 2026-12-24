// Six-dimension operating scope model and deterministic validator.
// Parity source of truth: backend/store_operating_scope.py.

export const SCHEMA_VERSION = '1.0' as const;

export const DIMENSION_NAMES = [
  'brand',
  'market',
  'channel',
  'product',
  'period',
  'campaign',
] as const;

const REQUIRED_TOP_LEVEL_KEYS = [
  'schema_version',
  'brand',
  'market',
  'channel',
  'product',
  'period',
  'campaign',
] as const;

const REQUIRED_TOP_LEVEL_KEY_SET: ReadonlySet<string> = new Set(REQUIRED_TOP_LEVEL_KEYS);

// Official ISO-3166-1 alpha-2 country and territory codes (249 codes).
export const ISO_3166_ALPHA2_MARKETS = [
  'AD', 'AE', 'AF', 'AG', 'AI', 'AL', 'AM', 'AO', 'AQ', 'AR', 'AS', 'AT', 'AU', 'AW', 'AX', 'AZ',
  'BA', 'BB', 'BD', 'BE', 'BF', 'BG', 'BH', 'BI', 'BJ', 'BL', 'BM', 'BN', 'BO', 'BQ', 'BR', 'BS', 'BT', 'BV', 'BW', 'BY', 'BZ',
  'CA', 'CC', 'CD', 'CF', 'CG', 'CH', 'CI', 'CK', 'CL', 'CM', 'CN', 'CO', 'CR', 'CU', 'CV', 'CW', 'CX', 'CY', 'CZ',
  'DE', 'DJ', 'DK', 'DM', 'DO', 'DZ', 'EC', 'EE', 'EG', 'EH', 'ER', 'ES', 'ET', 'FI', 'FJ', 'FK', 'FM', 'FO', 'FR',
  'GA', 'GB', 'GD', 'GE', 'GF', 'GG', 'GH', 'GI', 'GL', 'GM', 'GN', 'GP', 'GQ', 'GR', 'GS', 'GT', 'GU', 'GW', 'GY',
  'HK', 'HM', 'HN', 'HR', 'HT', 'HU', 'ID', 'IE', 'IL', 'IM', 'IN', 'IO', 'IQ', 'IR', 'IS', 'IT',
  'JE', 'JM', 'JO', 'JP', 'KE', 'KG', 'KH', 'KI', 'KM', 'KN', 'KP', 'KR', 'KW', 'KY', 'KZ',
  'LA', 'LB', 'LC', 'LI', 'LK', 'LR', 'LS', 'LT', 'LU', 'LV', 'LY', 'MA', 'MC', 'MD', 'ME', 'MF', 'MG', 'MH', 'MK', 'ML', 'MM', 'MN', 'MO', 'MP', 'MQ', 'MR', 'MS', 'MT', 'MU', 'MV', 'MW', 'MX', 'MY', 'MZ',
  'NA', 'NC', 'NE', 'NF', 'NG', 'NI', 'NL', 'NO', 'NP', 'NR', 'NU', 'NZ', 'OM', 'PA', 'PE', 'PF', 'PG', 'PH', 'PK', 'PL', 'PM', 'PN', 'PR', 'PS', 'PT', 'PW', 'PY', 'QA',
  'RE', 'RO', 'RS', 'RU', 'RW', 'SA', 'SB', 'SC', 'SD', 'SE', 'SG', 'SH', 'SI', 'SJ', 'SK', 'SL', 'SM', 'SN', 'SO', 'SR', 'SS', 'ST', 'SV', 'SX', 'SY', 'SZ',
  'TC', 'TD', 'TF', 'TG', 'TH', 'TJ', 'TK', 'TL', 'TM', 'TN', 'TO', 'TR', 'TT', 'TV', 'TW', 'TZ', 'UA', 'UG', 'UM', 'US', 'UY', 'UZ', 'VA', 'VC', 'VE', 'VG', 'VI', 'VN', 'VU', 'WF', 'WS', 'YE', 'YT', 'ZA', 'ZM', 'ZW',
] as const;

const ISO_3166_ALPHA2_MARKET_SET: ReadonlySet<string> = new Set(ISO_3166_ALPHA2_MARKETS);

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

const ALLOWED_CHANNEL_SET: ReadonlySet<string> = new Set(ALLOWED_CHANNELS);

export const PERIOD_MODES = ['unbounded', 'rolling_days', 'date_range'] as const;
const PERIOD_MODE_SET: ReadonlySet<string> = new Set(PERIOD_MODES);
const ALLOWED_PERIOD_KEYS: ReadonlySet<string> = new Set([
  'mode',
  'days',
  'start_date',
  'end_date',
]);

export const MAX_BRAND_COUNT = 50;
export const MAX_MARKET_COUNT = 60;
export const MAX_CHANNEL_COUNT = ALLOWED_CHANNELS.length;
export const MAX_PRODUCT_COUNT = 200;
export const MAX_CAMPAIGN_COUNT = 100;
export const MAX_ROLLING_DAYS = 366;
export const MAX_DATE_SPAN_DAYS = 732;

export type SupportedChannel = (typeof ALLOWED_CHANNELS)[number];
export type ScopePeriodMode = (typeof PERIOD_MODES)[number];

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

const BRAND_RE = /^[a-z0-9][a-z0-9_-]{1,63}$/;
const MARKET_RE = /^[A-Z]{2}$/;
const PRODUCT_RE = /^[A-Za-z0-9][A-Za-z0-9_./:-]{1,119}$/;
const CAMPAIGN_RE = /^[A-Za-z0-9][A-Za-z0-9_.:-]{1,79}$/;
// Python `\d` matches Unicode decimal digits; date.fromisoformat then rejects non-ASCII.
const ISO_DATE_RE = /^\p{Nd}{4}-\p{Nd}{2}-\p{Nd}{2}$/u;
const REAL_ASIN_RE = /\bB0[A-Z0-9]{8}\b/i;
const SENSITIVE_TOKEN_RE =
  /(?:(?:^|[^a-z0-9])sk-[a-z0-9_-]{6,}|\bakia[0-9a-z]{12,}\b|\bghp_[a-z0-9]{10,}\b|\bbearer\s+[a-z0-9._-]+)/i;

// Exact set of 29 whitespace code points stripped by Python str.strip().
const PY_STRIP_RE =
  /^[\t\n\v\f\r \x1c-\x1f\x85\xa0\u1680\u2000-\u200a\u2028\u2029\u202f\u205f\u3000]+|[\t\n\v\f\r \x1c-\x1f\x85\xa0\u1680\u2000-\u200a\u2028\u2029\u202f\u205f\u3000]+$/g;

const MONTH_DAYS = [0, 31, 28, 31, 30, 31, 30, 31, 31, 30, 31, 30, 31] as const;
const DAYS_BEFORE_MONTH = [0, 31, 59, 90, 120, 151, 181, 212, 243, 273, 304, 334] as const;

export class SixDimScopeValidationError extends Error {
  static readonly httpStatus = 422;
  static readonly errorCode = 'INVALID_OPERATING_SCOPE';

  readonly field: string;
  readonly reasonCode: string;
  readonly errorCode: string = SixDimScopeValidationError.errorCode;
  readonly httpStatus: number = SixDimScopeValidationError.httpStatus;
  readonly rawMessage: string;

  constructor(field: string, reasonCode: string, message: string) {
    super(`${field}: [${reasonCode}] ${message}`);
    this.name = 'SixDimScopeValidationError';
    this.field = field;
    this.reasonCode = reasonCode;
    this.rawMessage = message;
  }

  toDict(): {
    error: string;
    field: string;
    reason_code: string;
    message: string;
  } {
    return {
      error: this.errorCode,
      field: this.field,
      reason_code: this.reasonCode,
      message: this.rawMessage,
    };
  }
}

function isPlainObject(value: unknown): value is Record<string, unknown> {
  return Object.prototype.toString.call(value) === '[object Object]';
}

function hasOwn(record: Record<string, unknown>, key: string): boolean {
  return Object.prototype.hasOwnProperty.call(record, key);
}

function compareCodePoints(left: string, right: string): number {
  const leftChars = Array.from(left);
  const rightChars = Array.from(right);
  const shared = Math.min(leftChars.length, rightChars.length);
  for (let i = 0; i < shared; i += 1) {
    const diff =
      (leftChars[i]!.codePointAt(0) ?? 0) - (rightChars[i]!.codePointAt(0) ?? 0);
    if (diff !== 0) return diff;
  }
  return leftChars.length - rightChars.length;
}

function sortCodePoints<T extends string>(values: readonly T[]): T[] {
  return [...values].sort(compareCodePoints);
}

function pythonStrip(value: string): string {
  return value.replace(PY_STRIP_RE, '');
}

function isLeapYear(year: number): boolean {
  return year % 4 === 0 && (year % 100 !== 0 || year % 400 === 0);
}

function daysInMonth(year: number, month: number): number {
  if (month === 2 && isLeapYear(year)) return 29;
  return MONTH_DAYS[month]!;
}

// Pure Gregorian ordinal so day differences match Python date.toordinal() arithmetic.
function daysFromCivil(year: number, month: number, day: number): number {
  const priorYear = year - 1;
  const daysBeforeYear =
    365 * priorYear +
    Math.floor(priorYear / 4) -
    Math.floor(priorYear / 100) +
    Math.floor(priorYear / 400);
  const leapAdjustment = month > 2 && isLeapYear(year) ? 1 : 0;
  return daysBeforeYear + DAYS_BEFORE_MONTH[month - 1]! + leapAdjustment + day;
}

function checkNoSensitiveToken(
  field: 'brand' | 'product' | 'campaign',
  token: string,
): void {
  if (SENSITIVE_TOKEN_RE.test(token)) {
    throw new SixDimScopeValidationError(
      field,
      'SENSITIVE_TOKEN_DETECTED',
      `Dimension ${field} contains a secret-like credential pattern.`,
    );
  }
}

function validateBrand(value: unknown): '*' | readonly string[] {
  if (value === '*') return '*';
  if (!Array.isArray(value)) {
    throw new SixDimScopeValidationError(
      'brand',
      'INVALID_TYPE',
      'brand must be "*" or a non-empty list of lowercase brand identifiers.',
    );
  }
  if (value.length < 1 || value.length > MAX_BRAND_COUNT) {
    throw new SixDimScopeValidationError(
      'brand',
      'CARDINALITY_OUT_OF_RANGE',
      `brand list must contain between 1 and ${MAX_BRAND_COUNT} items.`,
    );
  }
  const seen = new Set<string>();
  const items: string[] = [];
  for (const item of value) {
    if (typeof item !== 'string' || !BRAND_RE.test(item)) {
      throw new SixDimScopeValidationError(
        'brand',
        'INVALID_BRAND_TOKEN',
        'Each brand identifier must match ^[a-z0-9][a-z0-9_-]{1,63}$.',
      );
    }
    checkNoSensitiveToken('brand', item);
    if (seen.has(item)) {
      throw new SixDimScopeValidationError(
        'brand',
        'DUPLICATE_ITEMS',
        `Duplicate brand identifier "${item}" is not allowed.`,
      );
    }
    seen.add(item);
    items.push(item);
  }
  return sortCodePoints(items);
}

function validateMarket(value: unknown): '*' | readonly string[] {
  if (value === '*') return '*';
  if (!Array.isArray(value)) {
    throw new SixDimScopeValidationError(
      'market',
      'INVALID_TYPE',
      'market must be "*" or a non-empty list of ISO-3166-1 alpha-2 codes.',
    );
  }
  if (value.length < 1 || value.length > MAX_MARKET_COUNT) {
    throw new SixDimScopeValidationError(
      'market',
      'CARDINALITY_OUT_OF_RANGE',
      `market list must contain between 1 and ${MAX_MARKET_COUNT} items.`,
    );
  }
  const seen = new Set<string>();
  const items: string[] = [];
  for (const item of value) {
    if (
      typeof item !== 'string' ||
      !MARKET_RE.test(item) ||
      !ISO_3166_ALPHA2_MARKET_SET.has(item)
    ) {
      throw new SixDimScopeValidationError(
        'market',
        'INVALID_MARKET_CODE',
        'Each market must be a valid uppercase ISO-3166-1 alpha-2 code.',
      );
    }
    if (seen.has(item)) {
      throw new SixDimScopeValidationError(
        'market',
        'DUPLICATE_ITEMS',
        `Duplicate market code "${item}" is not allowed.`,
      );
    }
    seen.add(item);
    items.push(item);
  }
  return sortCodePoints(items);
}

function validateChannel(value: unknown): '*' | readonly SupportedChannel[] {
  if (value === '*') return '*';
  if (!Array.isArray(value)) {
    throw new SixDimScopeValidationError(
      'channel',
      'INVALID_TYPE',
      'channel must be "*" or a non-empty list of supported channel names.',
    );
  }
  if (value.length < 1 || value.length > MAX_CHANNEL_COUNT) {
    throw new SixDimScopeValidationError(
      'channel',
      'CARDINALITY_OUT_OF_RANGE',
      `channel list must contain between 1 and ${MAX_CHANNEL_COUNT} items.`,
    );
  }
  const seen = new Set<SupportedChannel>();
  const items: SupportedChannel[] = [];
  for (const item of value) {
    if (typeof item !== 'string' || !ALLOWED_CHANNEL_SET.has(item)) {
      throw new SixDimScopeValidationError(
        'channel',
        'UNSUPPORTED_CHANNEL',
        'Each channel must belong to ALLOWED_CHANNELS.',
      );
    }
    const typed = item as SupportedChannel;
    if (seen.has(typed)) {
      throw new SixDimScopeValidationError(
        'channel',
        'DUPLICATE_ITEMS',
        `Duplicate channel "${item}" is not allowed.`,
      );
    }
    seen.add(typed);
    items.push(typed);
  }
  return sortCodePoints(items);
}

function validateProduct(
  value: unknown,
  forbidRealAsin: boolean,
): '*' | readonly string[] {
  if (value === '*') return '*';
  if (!Array.isArray(value)) {
    throw new SixDimScopeValidationError(
      'product',
      'INVALID_TYPE',
      'product must be "*" or a non-empty list of product references.',
    );
  }
  if (value.length < 1 || value.length > MAX_PRODUCT_COUNT) {
    throw new SixDimScopeValidationError(
      'product',
      'CARDINALITY_OUT_OF_RANGE',
      `product list must contain between 1 and ${MAX_PRODUCT_COUNT} items.`,
    );
  }
  const seen = new Set<string>();
  const items: string[] = [];
  for (const rawItem of value) {
    if (typeof rawItem !== 'string') {
      throw new SixDimScopeValidationError(
        'product',
        'INVALID_PRODUCT_TOKEN',
        'Each product reference must be a string.',
      );
    }
    const item = pythonStrip(rawItem);
    if (!PRODUCT_RE.test(item) || item.includes('..')) {
      throw new SixDimScopeValidationError(
        'product',
        'INVALID_PRODUCT_TOKEN',
        'Each product reference must match ^[A-Za-z0-9][A-Za-z0-9_./:-]{1,119}$ without "..".',
      );
    }
    checkNoSensitiveToken('product', item);
    if (forbidRealAsin && REAL_ASIN_RE.test(item)) {
      throw new SixDimScopeValidationError(
        'product',
        'REAL_ASIN_FORBIDDEN',
        'Real marketplace B0-prefixed ASIN values are forbidden in sanitized or synthetic scope.',
      );
    }
    if (seen.has(item)) {
      throw new SixDimScopeValidationError(
        'product',
        'DUPLICATE_ITEMS',
        `Duplicate product reference "${item}" is not allowed.`,
      );
    }
    seen.add(item);
    items.push(item);
  }
  return sortCodePoints(items);
}

function parseIsoDate(rawValue: unknown, subField: 'start_date' | 'end_date'): number {
  if (typeof rawValue !== 'string' || !ISO_DATE_RE.test(rawValue)) {
    throw new SixDimScopeValidationError(
      'period',
      'INVALID_PERIOD_DATE',
      `${subField} must be an ISO calendar date string formatted as YYYY-MM-DD.`,
    );
  }
  const year = Number(rawValue.slice(0, 4));
  const month = Number(rawValue.slice(5, 7));
  const day = Number(rawValue.slice(8, 10));
  if (
    !Number.isInteger(year) ||
    year < 1 ||
    year > 9999 ||
    !Number.isInteger(month) ||
    month < 1 ||
    month > 12 ||
    !Number.isInteger(day) ||
    day < 1 ||
    day > daysInMonth(year, month)
  ) {
    throw new SixDimScopeValidationError(
      'period',
      'INVALID_PERIOD_DATE',
      `${subField} is not a valid calendar date.`,
    );
  }
  return daysFromCivil(year, month, day);
}

function validatePeriod(value: unknown): ScopePeriodValue {
  if (!isPlainObject(value)) {
    throw new SixDimScopeValidationError(
      'period',
      'INVALID_TYPE',
      'period must be an object specifying mode and mode-specific fields.',
    );
  }
  const keys = Object.keys(value);
  const extraKeys = sortCodePoints(keys.filter((key) => !ALLOWED_PERIOD_KEYS.has(key)));
  if (extraKeys.length > 0) {
    throw new SixDimScopeValidationError(
      'period',
      'UNKNOWN_PERIOD_KEY',
      `Unsupported period field(s): ${extraKeys.join(', ')}.`,
    );
  }
  const mode = hasOwn(value, 'mode') ? value['mode'] : undefined;
  if (typeof mode !== 'string' || !PERIOD_MODE_SET.has(mode)) {
    throw new SixDimScopeValidationError(
      'period',
      'INVALID_PERIOD_MODE',
      'period.mode must be one of "unbounded", "rolling_days", or "date_range".',
    );
  }
  if (mode === 'unbounded') {
    if (keys.length !== 1) {
      throw new SixDimScopeValidationError(
        'period',
        'FORBIDDEN_PERIOD_PARAMETERS',
        'unbounded period must not specify days, start_date, or end_date.',
      );
    }
    return { mode: 'unbounded' };
  }
  if (mode === 'rolling_days') {
    if (keys.length !== 2 || !hasOwn(value, 'days')) {
      throw new SixDimScopeValidationError(
        'period',
        'INVALID_ROLLING_DAYS_PARAMETERS',
        'rolling_days period requires only mode and days.',
      );
    }
    const days = value['days'];
    if (
      typeof days !== 'number' ||
      !Number.isInteger(days) ||
      days < 1 ||
      days > MAX_ROLLING_DAYS
    ) {
      throw new SixDimScopeValidationError(
        'period',
        'ROLLING_DAYS_OUT_OF_RANGE',
        `period.days must be an integer between 1 and ${MAX_ROLLING_DAYS}.`,
      );
    }
    return { mode: 'rolling_days', days };
  }
  if (
    keys.length !== 3 ||
    !hasOwn(value, 'start_date') ||
    !hasOwn(value, 'end_date')
  ) {
    throw new SixDimScopeValidationError(
      'period',
      'INVALID_DATE_RANGE_PARAMETERS',
      'date_range period requires only mode, start_date, and end_date.',
    );
  }
  const startStr = value['start_date'];
  const endStr = value['end_date'];
  const startOrdinal = parseIsoDate(startStr, 'start_date');
  const endOrdinal = parseIsoDate(endStr, 'end_date');
  if (startOrdinal > endOrdinal) {
    throw new SixDimScopeValidationError(
      'period',
      'INVERTED_DATE_RANGE',
      'period.start_date must be less than or equal to period.end_date.',
    );
  }
  if (endOrdinal - startOrdinal > MAX_DATE_SPAN_DAYS) {
    throw new SixDimScopeValidationError(
      'period',
      'DATE_RANGE_SPAN_EXCEEDED',
      `period date span must not exceed ${MAX_DATE_SPAN_DAYS} days.`,
    );
  }
  return {
    mode: 'date_range',
    start_date: startStr as string,
    end_date: endStr as string,
  };
}

function validateCampaign(value: unknown): '*' | 'none' | readonly string[] {
  if (value === '*') return '*';
  if (value === 'none') return 'none';
  if (!Array.isArray(value)) {
    throw new SixDimScopeValidationError(
      'campaign',
      'INVALID_TYPE',
      'campaign must be "*", "none", or a non-empty list of campaign identifiers.',
    );
  }
  if (value.length < 1 || value.length > MAX_CAMPAIGN_COUNT) {
    throw new SixDimScopeValidationError(
      'campaign',
      'CARDINALITY_OUT_OF_RANGE',
      `campaign list must contain between 1 and ${MAX_CAMPAIGN_COUNT} items.`,
    );
  }
  const seen = new Set<string>();
  const items: string[] = [];
  for (const item of value) {
    if (typeof item !== 'string') {
      throw new SixDimScopeValidationError(
        'campaign',
        'INVALID_CAMPAIGN_TOKEN',
        'Each campaign identifier must be a string.',
      );
    }
    if (item === '*' || item === 'none') {
      throw new SixDimScopeValidationError(
        'campaign',
        'RESERVED_CAMPAIGN_SENTINEL_IN_LIST',
        'Wildcard "*" and "none" cannot be mixed inside a campaign list.',
      );
    }
    if (!CAMPAIGN_RE.test(item)) {
      throw new SixDimScopeValidationError(
        'campaign',
        'INVALID_CAMPAIGN_TOKEN',
        'Each campaign identifier must match ^[A-Za-z0-9][A-Za-z0-9_.:-]{1,79}$.',
      );
    }
    checkNoSensitiveToken('campaign', item);
    if (seen.has(item)) {
      throw new SixDimScopeValidationError(
        'campaign',
        'DUPLICATE_ITEMS',
        `Duplicate campaign identifier "${item}" is not allowed.`,
      );
    }
    seen.add(item);
    items.push(item);
  }
  return sortCodePoints(items);
}

export function validateSixDimScope(
  raw: unknown,
  options: { forbidRealAsin?: boolean } = {},
): SixDimScopeValue {
  if (!isPlainObject(raw)) {
    throw new SixDimScopeValidationError(
      'root',
      'INVALID_CONTAINER_TYPE',
      'Operating scope payload must be a JSON object.',
    );
  }
  const rawKeys = Object.keys(raw);
  const unknown = sortCodePoints(
    rawKeys.filter((key) => !REQUIRED_TOP_LEVEL_KEY_SET.has(key)),
  );
  const missing = sortCodePoints(
    REQUIRED_TOP_LEVEL_KEYS.filter((key) => !hasOwn(raw, key)),
  );
  if (unknown.length > 0 || missing.length > 0) {
    const targetField = unknown.length > 0 ? unknown[0]! : missing[0]!;
    const detailParts: string[] = [];
    if (missing.length > 0) {
      detailParts.push(`missing: ${missing.join(', ')}`);
    }
    if (unknown.length > 0) {
      detailParts.push(`unknown: ${unknown.join(', ')}`);
    }
    throw new SixDimScopeValidationError(
      targetField,
      'UNKNOWN_OR_MISSING_DIMENSION',
      `Operating scope keys mismatch (${detailParts.join('; ')}).`,
    );
  }

  const schemaVersion = raw['schema_version'];
  if (typeof schemaVersion !== 'string' || schemaVersion !== SCHEMA_VERSION) {
    throw new SixDimScopeValidationError(
      'schema_version',
      'UNSUPPORTED_SCHEMA_VERSION',
      `schema_version must equal "${SCHEMA_VERSION}".`,
    );
  }

  const brand = validateBrand(raw['brand']);
  const market = validateMarket(raw['market']);
  const channel = validateChannel(raw['channel']);
  const product = validateProduct(raw['product'], Boolean(options?.forbidRealAsin));
  const period = validatePeriod(raw['period']);
  const campaign = validateCampaign(raw['campaign']);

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

export const canonicalJson = canonicalSixDimScopeJson;
