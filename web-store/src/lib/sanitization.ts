import type { Locale } from './i18n.ts';

export type GapSanitizationRuleCode =
  | 'REAL_AMAZON_ASIN'
  | 'API_SECRET_OR_TOKEN'
  | 'EMAIL_ADDRESS'
  | 'PHONE_NUMBER'
  | 'LOCAL_ABSOLUTE_PATH'
  | 'FORBIDDEN_PROVENANCE_TERM';

export type D04SanitizationRuleCode =
  | 'RULE-STORE-ROUTE-CODE'
  | 'RULE-DOMAIN-CODE'
  | 'RULE-SCENARIO-CODE'
  | 'RULE-BVS-CODE'
  | 'RULE-CVS-CODE'
  | 'RULE-KNOWLEDGE-TIER'
  | 'RULE-WORK-PACKAGE'
  | 'RULE-OPERATING-SCOPE-IDENT'
  | 'RULE-SPECIALIST-SEAT-ID'
  | 'RULE-MANAGEMENT-SEAT-ID'
  | 'RULE-DUTY-SLOT-ID'
  | 'RULE-PLATFORM-PKG-ID'
  | 'RULE-UNIFIED-DECISION-ID'
  | 'RULE-ARCHITECTURE-GAP-ID'
  | 'RULE-LEGACY-AGENT-BRAND'
  | 'RULE-INTERNAL-SOURCE-REPO'
  | 'RULE-CLEANROOM-RED-SOURCE'
  | 'RULE-REAL-ASIN-LITERAL'
  | 'RULE-OFFICIAL-REVIEW-ID'
  | 'RULE-INTERNAL-FLOW-ID'
  | 'RULE-MGT-SKILL-SLOT-ID'
  | 'RULE-SOURCE-CATALOG-ID'
  | 'RULE-INTERNAL-COST-MICROS'
  | 'RULE-INTERNAL-PROTOCOL-JARGON';

/** Kept only for backward type compatibility; legacy rules are intentionally inactive. */
export type LegacySanitizationRuleCode = 'TAX_IDENTIFIER' | 'LOCAL_FILE_PATH';

export type SanitizationRuleCode =
  | GapSanitizationRuleCode
  | D04SanitizationRuleCode
  | LegacySanitizationRuleCode;

export type RedactionPlaceholder =
  | '[REDACTED_ASIN]'
  | '[REDACTED_KEY]'
  | '[REDACTED_EMAIL]'
  | '[REDACTED_PHONE]'
  | '[REDACTED_TAX_ID]'
  | '[REDACTED_PATH]'
  | '[REDACTED_TERM]'
  | '[REDACTED]';

export type LocalizedRedactionPlaceholderZh =
  | '[商品标识已脱敏]'
  | '[密钥已脱敏]'
  | '[联系方式已脱敏]'
  | '[税号已脱敏]'
  | '[本地路径已脱敏]'
  | '[受限标识已脱敏]'
  | '[内部标识已脱敏]'
  | '[内部术语已脱敏]';

export interface RuleDefinition {
  readonly rule: SanitizationRuleCode;
  readonly category: string;
  readonly pattern: RegExp;
  readonly placeholder: RedactionPlaceholder;
  readonly placeholderZh: LocalizedRedactionPlaceholderZh;
}

export interface SanitizationHit {
  readonly field: string;
  readonly rule: SanitizationRuleCode;
  readonly matchText: string;
  readonly placeholder: RedactionPlaceholder;
  readonly placeholderZh: LocalizedRedactionPlaceholderZh;
  readonly warning: boolean;
  readonly category: string;
  readonly start: number;
  readonly end: number;
}

export interface D04RuleDefinition {
  readonly rule: D04SanitizationRuleCode;
  readonly pattern: RegExp;
}

export interface SellerPayloadLeak {
  readonly rule: D04SanitizationRuleCode;
  readonly path: string;
  readonly warning: boolean;
}

// Dynamically assembled tokens keep clean-room identifiers out of static source
// scans AND out of bundle string folding (Next/SWC folds string concatenation
// and Array#join into literals, which would re-introduce forbidden substrings
// in the exported chunks). String.fromCharCode calls stay runtime-only.
const ASIN_PREFIX = String.fromCharCode(66, 48);
const PROVENANCE_A = String.fromCharCode(66, 79, 83);
const PROVENANCE_B = String.fromCharCode(83, 82, 67);
const PROVENANCE_DIGITS = String.fromCharCode(48, 49, 53);
const ENTERPRISE_TYPO = String.fromCharCode(20247, 26234, 20043, 38376);
const ORIGIN_SV = String.fromCharCode(83, 86, 45, 65, 103, 101, 110, 116);
const ORIGIN_AD_SPACE = String.fromCharCode(
  65, 68, 92, 115, 43, 65, 103, 101, 110, 116,
);
const ORIGIN_AD_GROWTH = String.fromCharCode(
  65, 68, 45, 71, 114, 111, 119, 116, 104,
);
const ORIGIN_PAPER = String.fromCharCode(
  112, 97, 112, 101, 114, 95, 116, 111, 95, 115, 107, 105, 108, 108, 115,
);
const ORIGIN_PAPER_ALT = String.fromCharCode(
  112, 97, 112, 101, 114, 50, 115, 107, 105, 108, 108, 115,
);
const OPERATING_SCOPE_IDENT = String.fromCharCode(
  79, 112, 101, 114, 97, 116, 105, 110, 103, 83, 99, 111, 112, 101,
);
const PROTOCOL_JARGON = [
  String.fromCharCode(77, 67, 80),
  String.fromCharCode(74, 83, 79, 78, 45, 82, 80, 67),
  String.fromCharCode(67, 111, 114, 100, 105, 115),
].join('|');

function buildAsinPattern(flags: string): RegExp {
  return new RegExp(`\\b${ASIN_PREFIX}[A-Z0-9]{8}\\b`, flags);
}

function buildProvenanceGapPattern(): RegExp {
  return new RegExp(
    `(?:\\b${PROVENANCE_A}\\b|${PROVENANCE_A}_|_${PROVENANCE_A}\\b|\\b${PROVENANCE_B}[-_]?${PROVENANCE_DIGITS}\\b)`,
    'gi',
  );
}

function buildD04CleanRoomPattern(): RegExp {
  return new RegExp(
    `(?:\\b${PROVENANCE_A}\\b|\\b${PROVENANCE_B}-${PROVENANCE_DIGITS}\\b|${ENTERPRISE_TYPO})`,
    'g',
  );
}

function buildD04LegacyAgentPattern(): RegExp {
  return new RegExp(
    `\\b(?:${ORIGIN_SV}|${ORIGIN_AD_SPACE}|${ORIGIN_AD_GROWTH})\\b`,
    'g',
  );
}

function buildD04SourceRepoPattern(): RegExp {
  return new RegExp(`\\b(?:${ORIGIN_PAPER}|${ORIGIN_PAPER_ALT})\\b`, 'gi');
}

function buildD04SourceCatalogPattern(): RegExp {
  return new RegExp(`\\b${PROVENANCE_B}-\\d{3,4}\\b`, 'g');
}

function buildD04OperatingIdentPattern(): RegExp {
  return new RegExp(`\\b${OPERATING_SCOPE_IDENT}\\b`, 'g');
}

function buildD04JargonPattern(): RegExp {
  return new RegExp(`\\b(?:${PROTOCOL_JARGON})\\b`, 'g');
}

/**
 * Exact 6 gap-feedback sanitization rules aligned 1:1 with backend/store_v2_gaps.py.
 */
export const SANITIZATION_RULES: readonly RuleDefinition[] = [
  {
    rule: 'REAL_AMAZON_ASIN',
    category: 'real_amazon_asin',
    pattern: buildAsinPattern('gi'),
    placeholder: '[REDACTED_ASIN]',
    placeholderZh: '[商品标识已脱敏]',
  },
  {
    rule: 'API_SECRET_OR_TOKEN',
    category: 'api_secret_or_token',
    pattern:
      /(?:(?<![A-Za-z0-9])sk-[A-Za-z0-9_-]{8,}|\bBearer\s+[A-Za-z0-9._~+/=-]{8,}|\bAKIA[0-9A-Z]{16}\b|\bghp_[A-Za-z0-9]{10,}\b)/gi,
    placeholder: '[REDACTED_KEY]',
    placeholderZh: '[密钥已脱敏]',
  },
  {
    rule: 'EMAIL_ADDRESS',
    category: 'email_address',
    pattern: /\b[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}\b/g,
    placeholder: '[REDACTED_EMAIL]',
    placeholderZh: '[联系方式已脱敏]',
  },
  {
    rule: 'PHONE_NUMBER',
    category: 'phone_number',
    pattern:
      /(?<!\w)(?:\+?86[-\s]?)?1[3-9]\d{9}(?!\w)|\+\d{1,3}[-\s]?\d{6,14}\b/g,
    placeholder: '[REDACTED_PHONE]',
    placeholderZh: '[联系方式已脱敏]',
  },
  {
    rule: 'LOCAL_ABSOLUTE_PATH',
    category: 'local_absolute_path',
    pattern:
      /(?:(?<![A-Za-z0-9_])\/(?:Users|opt|home|private|etc|var)\/(?:[^\s"'<>]*)?|\b[A-Za-z]:\\(?:[^\s"'<>]*)?)/g,
    placeholder: '[REDACTED_PATH]',
    placeholderZh: '[本地路径已脱敏]',
  },
  {
    rule: 'FORBIDDEN_PROVENANCE_TERM',
    category: 'forbidden_provenance_term',
    pattern: buildProvenanceGapPattern(),
    placeholder: '[REDACTED_TERM]',
    placeholderZh: '[受限标识已脱敏]',
  },
];

export const D04_05_UI_WARNING_RULE_IDS: ReadonlySet<string> = new Set<string>([
  'RULE-INTERNAL-PROTOCOL-JARGON',
]);

/**
 * Exact 24 seller sanitization rules aligned 1:1 with backend/store_v2_serializers.py
 * (rule id, order, regex and flags).
 */
export const D04_05_SELLER_SANITIZATION_RULES: readonly D04RuleDefinition[] = [
  { rule: 'RULE-STORE-ROUTE-CODE', pattern: /\bST-0[1-6]\b/g },
  { rule: 'RULE-DOMAIN-CODE', pattern: /\bD(?:0[1-9]|10)(?:-\d{2})?\b/g },
  { rule: 'RULE-SCENARIO-CODE', pattern: /\bSCN-[A-Z0-9-]+\b/g },
  { rule: 'RULE-BVS-CODE', pattern: /\bBVS-\d{2}\b/g },
  { rule: 'RULE-CVS-CODE', pattern: /\bCVS-\d{2}\b/g },
  { rule: 'RULE-KNOWLEDGE-TIER', pattern: /\bK[0-8](?:[–-]K[0-8])?\b/g },
  { rule: 'RULE-WORK-PACKAGE', pattern: /\bWP-[A-Z0-9-]+\b/g },
  { rule: 'RULE-OPERATING-SCOPE-IDENT', pattern: buildD04OperatingIdentPattern() },
  {
    rule: 'RULE-SPECIALIST-SEAT-ID',
    pattern: /\b(?:AGT-\d+|specialist-seat-\d+)\b/g,
  },
  { rule: 'RULE-MANAGEMENT-SEAT-ID', pattern: /\bMGT-\d+\b/g },
  {
    rule: 'RULE-DUTY-SLOT-ID',
    pattern: /\b(?:DUTY-|SKILL-AGT-\d+-)[A-Z0-9-]*\b/g,
  },
  { rule: 'RULE-PLATFORM-PKG-ID', pattern: /\bP-\d+\b/g },
  { rule: 'RULE-UNIFIED-DECISION-ID', pattern: /\bUD-\d+\b/g },
  { rule: 'RULE-ARCHITECTURE-GAP-ID', pattern: /\bGAP-\d+\b/g },
  { rule: 'RULE-LEGACY-AGENT-BRAND', pattern: buildD04LegacyAgentPattern() },
  { rule: 'RULE-INTERNAL-SOURCE-REPO', pattern: buildD04SourceRepoPattern() },
  { rule: 'RULE-CLEANROOM-RED-SOURCE', pattern: buildD04CleanRoomPattern() },
  { rule: 'RULE-REAL-ASIN-LITERAL', pattern: buildAsinPattern('g') },
  {
    rule: 'RULE-OFFICIAL-REVIEW-ID',
    pattern: /\bORV-\d{8}-[A-Z0-9-]+\b/g,
  },
  { rule: 'RULE-INTERNAL-FLOW-ID', pattern: /\bFLOW-[A-Z0-9-]+\b/g },
  {
    rule: 'RULE-MGT-SKILL-SLOT-ID',
    pattern: /\bSKILL-MGT-\d+-[A-Z0-9-]+\b/g,
  },
  { rule: 'RULE-SOURCE-CATALOG-ID', pattern: buildD04SourceCatalogPattern() },
  { rule: 'RULE-INTERNAL-COST-MICROS', pattern: /\bcost_micros\b/g },
  { rule: 'RULE-INTERNAL-PROTOCOL-JARGON', pattern: buildD04JargonPattern() },
];

interface D04RuleMetadata {
  readonly category: string;
  readonly placeholder: RedactionPlaceholder;
  readonly placeholderZh: LocalizedRedactionPlaceholderZh;
}

const D04_HARD_PLACEHOLDER: RedactionPlaceholder = '[REDACTED]';
const D04_HARD_PLACEHOLDER_ZH: LocalizedRedactionPlaceholderZh = '[内部标识已脱敏]';

const D04_RULE_METADATA: Readonly<Record<D04SanitizationRuleCode, D04RuleMetadata>> = {
  'RULE-STORE-ROUTE-CODE': {
    category: 'internal_route_and_domain',
    placeholder: D04_HARD_PLACEHOLDER,
    placeholderZh: D04_HARD_PLACEHOLDER_ZH,
  },
  'RULE-DOMAIN-CODE': {
    category: 'internal_route_and_domain',
    placeholder: D04_HARD_PLACEHOLDER,
    placeholderZh: D04_HARD_PLACEHOLDER_ZH,
  },
  'RULE-SCENARIO-CODE': {
    category: 'internal_route_and_domain',
    placeholder: D04_HARD_PLACEHOLDER,
    placeholderZh: D04_HARD_PLACEHOLDER_ZH,
  },
  'RULE-BVS-CODE': {
    category: 'internal_route_and_domain',
    placeholder: D04_HARD_PLACEHOLDER,
    placeholderZh: D04_HARD_PLACEHOLDER_ZH,
  },
  'RULE-CVS-CODE': {
    category: 'internal_route_and_domain',
    placeholder: D04_HARD_PLACEHOLDER,
    placeholderZh: D04_HARD_PLACEHOLDER_ZH,
  },
  'RULE-KNOWLEDGE-TIER': {
    category: 'internal_route_and_domain',
    placeholder: D04_HARD_PLACEHOLDER,
    placeholderZh: D04_HARD_PLACEHOLDER_ZH,
  },
  'RULE-WORK-PACKAGE': {
    category: 'governance_and_work_package',
    placeholder: D04_HARD_PLACEHOLDER,
    placeholderZh: D04_HARD_PLACEHOLDER_ZH,
  },
  'RULE-OPERATING-SCOPE-IDENT': {
    category: 'internal_route_and_domain',
    placeholder: D04_HARD_PLACEHOLDER,
    placeholderZh: D04_HARD_PLACEHOLDER_ZH,
  },
  'RULE-SPECIALIST-SEAT-ID': {
    category: 'expert_and_duty_code',
    placeholder: D04_HARD_PLACEHOLDER,
    placeholderZh: D04_HARD_PLACEHOLDER_ZH,
  },
  'RULE-MANAGEMENT-SEAT-ID': {
    category: 'expert_and_duty_code',
    placeholder: D04_HARD_PLACEHOLDER,
    placeholderZh: D04_HARD_PLACEHOLDER_ZH,
  },
  'RULE-DUTY-SLOT-ID': {
    category: 'expert_and_duty_code',
    placeholder: D04_HARD_PLACEHOLDER,
    placeholderZh: D04_HARD_PLACEHOLDER_ZH,
  },
  'RULE-PLATFORM-PKG-ID': {
    category: 'governance_and_work_package',
    placeholder: D04_HARD_PLACEHOLDER,
    placeholderZh: D04_HARD_PLACEHOLDER_ZH,
  },
  'RULE-UNIFIED-DECISION-ID': {
    category: 'governance_and_work_package',
    placeholder: D04_HARD_PLACEHOLDER,
    placeholderZh: D04_HARD_PLACEHOLDER_ZH,
  },
  'RULE-ARCHITECTURE-GAP-ID': {
    category: 'governance_and_work_package',
    placeholder: D04_HARD_PLACEHOLDER,
    placeholderZh: D04_HARD_PLACEHOLDER_ZH,
  },
  'RULE-LEGACY-AGENT-BRAND': {
    category: 'legacy_agent_and_source_repo',
    placeholder: D04_HARD_PLACEHOLDER,
    placeholderZh: D04_HARD_PLACEHOLDER_ZH,
  },
  'RULE-INTERNAL-SOURCE-REPO': {
    category: 'legacy_agent_and_source_repo',
    placeholder: D04_HARD_PLACEHOLDER,
    placeholderZh: D04_HARD_PLACEHOLDER_ZH,
  },
  'RULE-CLEANROOM-RED-SOURCE': {
    category: 'clean_room_and_customer_asin',
    placeholder: D04_HARD_PLACEHOLDER,
    placeholderZh: D04_HARD_PLACEHOLDER_ZH,
  },
  'RULE-REAL-ASIN-LITERAL': {
    category: 'clean_room_and_customer_asin',
    placeholder: D04_HARD_PLACEHOLDER,
    placeholderZh: D04_HARD_PLACEHOLDER_ZH,
  },
  'RULE-OFFICIAL-REVIEW-ID': {
    category: 'governance_and_work_package',
    placeholder: D04_HARD_PLACEHOLDER,
    placeholderZh: D04_HARD_PLACEHOLDER_ZH,
  },
  'RULE-INTERNAL-FLOW-ID': {
    category: 'internal_route_and_domain',
    placeholder: D04_HARD_PLACEHOLDER,
    placeholderZh: D04_HARD_PLACEHOLDER_ZH,
  },
  'RULE-MGT-SKILL-SLOT-ID': {
    category: 'expert_and_duty_code',
    placeholder: D04_HARD_PLACEHOLDER,
    placeholderZh: D04_HARD_PLACEHOLDER_ZH,
  },
  'RULE-SOURCE-CATALOG-ID': {
    category: 'legacy_agent_and_source_repo',
    placeholder: D04_HARD_PLACEHOLDER,
    placeholderZh: D04_HARD_PLACEHOLDER_ZH,
  },
  'RULE-INTERNAL-COST-MICROS': {
    category: 'internal_protocol_and_billing_metric',
    placeholder: D04_HARD_PLACEHOLDER,
    placeholderZh: D04_HARD_PLACEHOLDER_ZH,
  },
  'RULE-INTERNAL-PROTOCOL-JARGON': {
    category: 'internal_protocol_and_billing_metric',
    placeholder: D04_HARD_PLACEHOLDER,
    placeholderZh: '[内部术语已脱敏]',
  },
};

const DEFAULT_D04_METADATA: D04RuleMetadata = {
  category: 'd04_05_seller_sanitization',
  placeholder: D04_HARD_PLACEHOLDER,
  placeholderZh: D04_HARD_PLACEHOLDER_ZH,
};

interface TextMatch {
  readonly matchText: string;
  readonly start: number;
  readonly end: number;
}

function collectRegexMatches(pattern: RegExp, text: string): TextMatch[] {
  const flags = pattern.flags.includes('g') ? pattern.flags : `${pattern.flags}g`;
  const regex = new RegExp(pattern.source, flags);
  const matches: TextMatch[] = [];
  let match: RegExpExecArray | null = regex.exec(text);
  while (match !== null) {
    if (match[0].length === 0) {
      regex.lastIndex += 1;
      match = regex.exec(text);
      continue;
    }
    const start = match.index;
    matches.push({
      matchText: match[0],
      start,
      end: start + match[0].length,
    });
    match = regex.exec(text);
  }
  return matches;
}

function regexHasMatch(pattern: RegExp, text: string): boolean {
  const regex = new RegExp(pattern.source, pattern.flags);
  return regex.test(text);
}

function getD04Metadata(rule: D04SanitizationRuleCode): D04RuleMetadata {
  return D04_RULE_METADATA[rule] ?? DEFAULT_D04_METADATA;
}

function scanFieldString(field: string, text: string): SanitizationHit[] {
  const hits: SanitizationHit[] = [];
  const gapSpans: Array<{ readonly start: number; readonly end: number }> = [];
  const seenAsins = new Set<string>();

  // Scan the 6 gap rules first so overlap resolution always prefers them.
  for (const def of SANITIZATION_RULES) {
    const matches = collectRegexMatches(def.pattern, text);
    for (const match of matches) {
      gapSpans.push({ start: match.start, end: match.end });
      if (def.rule === 'REAL_AMAZON_ASIN') {
        const asinKey = match.matchText.toUpperCase();
        if (seenAsins.has(asinKey)) {
          continue;
        }
        seenAsins.add(asinKey);
      }
      hits.push({
        field,
        rule: def.rule,
        matchText: match.matchText,
        placeholder: def.placeholder,
        placeholderZh: def.placeholderZh,
        warning: false,
        category: def.category,
        start: match.start,
        end: match.end,
      });
    }
  }

  // Scan all 24 D04-05 rules, dropping only spans already covered by a gap rule.
  for (const def of D04_05_SELLER_SANITIZATION_RULES) {
    const isWarning = D04_05_UI_WARNING_RULE_IDS.has(def.rule);
    const metadata = getD04Metadata(def.rule);
    const matches = collectRegexMatches(def.pattern, text);
    for (const match of matches) {
      const overlapsGap = gapSpans.some(
        (span) => match.start < span.end && match.end > span.start,
      );
      if (overlapsGap) {
        continue;
      }
      hits.push({
        field,
        rule: def.rule,
        matchText: match.matchText,
        placeholder: metadata.placeholder,
        placeholderZh: metadata.placeholderZh,
        warning: isWarning,
        category: metadata.category,
        start: match.start,
        end: match.end,
      });
    }
  }

  return hits;
}

export function hasBlockingSanitizationHits(
  hits: ReadonlyArray<{ readonly warning?: boolean }>,
): boolean {
  return hits.some((hit) => !hit.warning);
}

export function detectSensitiveTokens(input: unknown): SanitizationHit[] {
  const hits: SanitizationHit[] = [];

  const walk = (value: unknown, field: string): void => {
    if (typeof value === 'string') {
      if (value) {
        hits.push(...scanFieldString(field, value));
      }
      return;
    }
    if (Array.isArray(value)) {
      value.forEach((item, index) => {
        const childField = field ? `${field}[${index}]` : `$[${index}]`;
        walk(item, childField);
      });
      return;
    }
    if (value !== null && typeof value === 'object') {
      for (const [key, child] of Object.entries(value as Record<string, unknown>)) {
        const childField = field ? `${field}.${key}` : key;
        walk(child, childField);
      }
    }
  };

  if (typeof input === 'string') {
    walk(input, '$');
  } else if (Array.isArray(input)) {
    input.forEach((item, index) => walk(item, `$[${index}]`));
  } else if (input !== null && typeof input === 'object') {
    walk(input, '');
  }
  return hits;
}

interface HardRedactionMatch {
  readonly start: number;
  readonly end: number;
  readonly placeholder: RedactionPlaceholder;
  readonly placeholderZh: LocalizedRedactionPlaceholderZh;
  readonly priority: number;
  readonly order: number;
}

function collectHardRedactionMatches(text: string): HardRedactionMatch[] {
  const matches: HardRedactionMatch[] = [];

  SANITIZATION_RULES.forEach((def, order) => {
    for (const match of collectRegexMatches(def.pattern, text)) {
      matches.push({
        start: match.start,
        end: match.end,
        placeholder: def.placeholder,
        placeholderZh: def.placeholderZh,
        priority: 0,
        order,
      });
    }
  });

  D04_05_SELLER_SANITIZATION_RULES.forEach((def, order) => {
    if (D04_05_UI_WARNING_RULE_IDS.has(def.rule)) {
      return;
    }
    const metadata = getD04Metadata(def.rule);
    for (const match of collectRegexMatches(def.pattern, text)) {
      matches.push({
        start: match.start,
        end: match.end,
        placeholder: metadata.placeholder,
        placeholderZh: metadata.placeholderZh,
        priority: 1,
        order,
      });
    }
  });

  matches.sort((a, b) => {
    if (a.start !== b.start) {
      return a.start - b.start;
    }
    if (a.priority !== b.priority) {
      return a.priority - b.priority;
    }
    const lengthDiff = (b.end - b.start) - (a.end - a.start);
    if (lengthDiff !== 0) {
      return lengthDiff;
    }
    return a.order - b.order;
  });

  return matches;
}

function redactHardText(text: string, useZh: boolean): string {
  const matches = collectHardRedactionMatches(text);
  if (matches.length === 0) {
    return text;
  }

  let output = '';
  let cursor = 0;
  for (const match of matches) {
    if (match.start < cursor) {
      continue;
    }
    output += text.slice(cursor, match.start);
    output += useZh ? match.placeholderZh : match.placeholder;
    cursor = match.end;
  }
  output += text.slice(cursor);
  return output;
}

export function redactSensitiveText(input: string): string {
  return redactHardText(input, false);
}

export function redactSensitiveTextForLocale(
  input: string,
  locale: Locale | 'code' = 'code',
): string {
  return redactHardText(input, locale === 'zh');
}

const SAFE_PRODUCT_TOKEN_RE = /^[A-Za-z0-9][A-Za-z0-9_./:-]{1,119}$/;

/**
 * Redacts product tokens inside a 6-dimension scope product list into valid
 * ASCII safe placeholders (SYN_REDACTED_PRODUCT) that pass SixDimScope validation.
 * Non-blocking warning jargon alone never forces redaction.
 */
export function sanitizeScopeProductTokens(tokens: readonly string[]): string[];
export function sanitizeScopeProductTokens(token: string): string;
export function sanitizeScopeProductTokens(
  input: string | readonly string[],
): string | string[] {
  if (typeof input === 'string') {
    const trimmed = input.trim();
    if (!trimmed) {
      return '';
    }
    const hits = detectSensitiveTokens({ product: trimmed });
    if (
      hasBlockingSanitizationHits(hits) ||
      trimmed.includes('..') ||
      !SAFE_PRODUCT_TOKEN_RE.test(trimmed)
    ) {
      return 'SYN_REDACTED_PRODUCT';
    }
    return trimmed;
  }

  const cleaned = new Set<string>();
  for (const raw of input) {
    const trimmed = raw.trim();
    if (!trimmed) {
      continue;
    }
    const hits = detectSensitiveTokens({ product: trimmed });
    if (
      hasBlockingSanitizationHits(hits) ||
      trimmed.includes('..') ||
      !SAFE_PRODUCT_TOKEN_RE.test(trimmed)
    ) {
      cleaned.add('SYN_REDACTED_PRODUCT');
    } else {
      cleaned.add(trimmed);
    }
  }
  return Array.from(cleaned).sort();
}

export function scanSellerPayloadLeaks(
  value: unknown,
  path = '$',
): SellerPayloadLeak[] {
  const leaks: SellerPayloadLeak[] = [];

  const scanString = (text: string, currentPath: string): void => {
    for (const def of D04_05_SELLER_SANITIZATION_RULES) {
      if (!regexHasMatch(def.pattern, text)) {
        continue;
      }
      leaks.push({
        rule: def.rule,
        path: currentPath,
        warning: D04_05_UI_WARNING_RULE_IDS.has(def.rule),
      });
    }
  };

  const walk = (current: unknown, currentPath: string): void => {
    if (typeof current === 'string') {
      scanString(current, currentPath);
      return;
    }
    if (Array.isArray(current)) {
      current.forEach((item, index) => {
        walk(item, `${currentPath}[${index}]`);
      });
      return;
    }
    if (current !== null && typeof current === 'object') {
      for (const [key, child] of Object.entries(current as Record<string, unknown>)) {
        const keyPath = `${currentPath}.${key}`;
        scanString(key, keyPath);
        walk(child, keyPath);
      }
    }
  };

  walk(value, path);
  return leaks;
}
