import type { Locale } from './i18n.ts';

export type SanitizationRuleCode =
  | 'REAL_AMAZON_ASIN'
  | 'API_SECRET_OR_TOKEN'
  | 'EMAIL_ADDRESS'
  | 'PHONE_NUMBER'
  | 'TAX_IDENTIFIER'
  | 'LOCAL_FILE_PATH';

export type RedactionPlaceholder =
  | '[REDACTED_ASIN]'
  | '[REDACTED_KEY]'
  | '[REDACTED_EMAIL]'
  | '[REDACTED_PHONE]'
  | '[REDACTED_TAX_ID]'
  | '[REDACTED_PATH]';

export type LocalizedRedactionPlaceholderZh =
  | '[商品标识已脱敏]'
  | '[密钥已脱敏]'
  | '[联系方式已脱敏]'
  | '[税号已脱敏]'
  | '[本地路径已脱敏]';

export interface SanitizationHit {
  readonly field: string;
  readonly rule: SanitizationRuleCode;
  readonly matchText: string;
  readonly placeholder: RedactionPlaceholder;
  readonly placeholderZh: LocalizedRedactionPlaceholderZh;
}

interface RuleDefinition {
  readonly rule: SanitizationRuleCode;
  readonly pattern: RegExp;
  readonly placeholder: RedactionPlaceholder;
  readonly placeholderZh: LocalizedRedactionPlaceholderZh;
}

const RULES: readonly RuleDefinition[] = [
  {
    rule: 'REAL_AMAZON_ASIN',
    pattern: /\bB0[A-Z0-9]{8}\b/gi,
    placeholder: '[REDACTED_ASIN]',
    placeholderZh: '[商品标识已脱敏]',
  },
  {
    rule: 'API_SECRET_OR_TOKEN',
    pattern:
      /\b(?:sk-[A-Za-z0-9_-]{8,}|AKIA[0-9A-Z]{12,}|ghp_[A-Za-z0-9]{10,}|Bearer\s+[A-Za-z0-9._~+/=-]{8,})/gi,
    placeholder: '[REDACTED_KEY]',
    placeholderZh: '[密钥已脱敏]',
  },
  {
    rule: 'EMAIL_ADDRESS',
    pattern: /\b[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}\b/g,
    placeholder: '[REDACTED_EMAIL]',
    placeholderZh: '[联系方式已脱敏]',
  },
  {
    rule: 'PHONE_NUMBER',
    pattern: /(?:\+?86[-\s]?)?1[3-9]\d{9}\b|\+\d{1,3}[-\s]?\d{6,12}\b/g,
    placeholder: '[REDACTED_PHONE]',
    placeholderZh: '[联系方式已脱敏]',
  },
  {
    rule: 'TAX_IDENTIFIER',
    pattern:
      /\b(?:9[123]\d{6}[0-9A-HJ-NPQRTUWXY]{10}|(?:VAT|EIN)[-\s:]?[A-Z0-9-]{8,15}|(?:DE|FR|IT|ES)\d{9})\b/g,
    placeholder: '[REDACTED_TAX_ID]',
    placeholderZh: '[税号已脱敏]',
  },
  {
    rule: 'LOCAL_FILE_PATH',
    pattern:
      /(?:[A-Za-z]:\\(?:Users|Documents|Desktop|Temp|var|etc)\\[^\s,;'"<>]+|(?<![A-Za-z0-9_:])\/(?:Users|home|private|var\/folders)\/[^\s,;'"<>]+)/g,
    placeholder: '[REDACTED_PATH]',
    placeholderZh: '[本地路径已脱敏]',
  },
];

export function detectSensitiveTokens(
  fields: Readonly<Record<string, string>>,
): SanitizationHit[] {
  const hits: SanitizationHit[] = [];
  for (const [field, value] of Object.entries(fields)) {
    if (!value) {
      continue;
    }
    for (const def of RULES) {
      const regex = new RegExp(def.pattern.source, def.pattern.flags);
      let match: RegExpExecArray | null = regex.exec(value);
      while (match !== null) {
        hits.push({
          field,
          rule: def.rule,
          matchText: match[0],
          placeholder: def.placeholder,
          placeholderZh: def.placeholderZh,
        });
        match = regex.exec(value);
      }
    }
  }
  return hits;
}

export function redactSensitiveText(input: string): string {
  let output = input;
  for (const def of RULES) {
    const regex = new RegExp(def.pattern.source, def.pattern.flags);
    output = output.replace(regex, def.placeholder);
  }
  return output;
}

export function redactSensitiveTextForLocale(
  input: string,
  locale: Locale | 'code' = 'code',
): string {
  if (locale !== 'zh') {
    return redactSensitiveText(input);
  }
  let output = input;
  for (const def of RULES) {
    const regex = new RegExp(def.pattern.source, def.pattern.flags);
    output = output.replace(regex, def.placeholderZh);
  }
  return output;
}

/**
 * Redacts product tokens inside a 6-dimension scope product list into valid
 * ASCII safe placeholders (SYN_REDACTED_PRODUCT) that pass SixDimScope validation.
 */
export function sanitizeScopeProductTokens(
  tokens: readonly string[],
): string[] {
  const cleaned = new Set<string>();
  for (const raw of tokens) {
    const trimmed = raw.trim();
    if (!trimmed) {
      continue;
    }
    const hits = detectSensitiveTokens({ product: trimmed });
    if (hits.length > 0 || !/^[A-Za-z0-9][A-Za-z0-9_./:-]{1,119}$/.test(trimmed)) {
      cleaned.add('SYN_REDACTED_PRODUCT');
    } else {
      cleaned.add(trimmed);
    }
  }
  return Array.from(cleaned).sort();
}
