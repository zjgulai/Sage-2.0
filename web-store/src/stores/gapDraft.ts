import type { Locale } from '../lib/i18n.ts';
import { detectSensitiveTokens, redactSensitiveTextForLocale, type SanitizationHit } from '../lib/sanitization.ts';
import { validateSixDimScope, type SixDimScopeValue, type SupportedChannel } from '../lib/scope-validator.ts';
import type { AssetKind } from '../lib/static-slugs.ts';
import { parseStrictBizDomainId, parseStrictOneToTen } from '../lib/taxonomy-data.ts';
import type { ParsedGapPrefillResult } from './gapStoreTypes.ts';

export const ALLOWED_GAP_KINDS = new Set<string>([
  'workflow',
  'workbench',
  'skill',
  'knowledge_base',
  'extension_package',
  'tool_service',
  'bundle',
]);

/**
 * Whitelist URL prefill parser for /store/gap/ and /store/en/gap/.
 * Uses parseStrictBizDomainId (Number.parseInt(v, 10) with strict 1..10 guard)
 * so biz_domain=1 (新市场进入) and biz_domain=10 (出海准备与政策) never collide!
 */
export function parseGapUrlPrefill(
  rawSearch: string,
  locale: Locale = 'zh',
): ParsedGapPrefillResult {
  const clean = rawSearch.startsWith('?') ? rawSearch.slice(1) : rawSearch;
  const params = new URLSearchParams(clean);

  const bizDomainId = parseStrictBizDomainId(
    params.get('biz_domain') ?? params.get('domain'),
  );

  const rawKind = params.get('asset_kind') ?? params.get('kind');
  const assetKind =
    rawKind && ALLOWED_GAP_KINDS.has(rawKind) ? (rawKind as AssetKind) : null;

  const rawQuery = (params.get('q') ?? params.get('keyword') ?? '')
    .replace(/[<>\u0000-\u001F]/g, '')
    .trim()
    .slice(0, 100);
  const sanitizedQuery = rawQuery
    ? redactSensitiveTextForLocale(rawQuery, locale)
    : '';

  const impactScore = parseStrictOneToTen(params.get('impact'), 5);

  const hasPrefill =
    bizDomainId !== null || assetKind !== null || sanitizedQuery.length > 0;

  return {
    hasPrefill,
    bizDomainId,
    assetKind,
    sanitizedQuery,
    impactScore,
  };
}

export function scanDraftFields(fields: {
  readonly scenarioTitle: string;
  readonly expectedOutcome: string;
  readonly expectedDeliverable: string;
  readonly brandInput: string;
  readonly productInput: string;
  readonly marketInput: string;
  readonly sourceSearchQuery: string;
}): SanitizationHit[] {
  return detectSensitiveTokens({
    scenarioTitle: fields.scenarioTitle,
    expectedOutcome: fields.expectedOutcome,
    expectedDeliverable: fields.expectedDeliverable,
    brandScope: fields.brandInput,
    productScope: fields.productInput,
    marketScope: fields.marketInput,
    sourceSearchQuery: fields.sourceSearchQuery,
  });
}

export function parseScopeInputsToSixDim(state: {
  readonly brandInput: string;
  readonly marketInput: string;
  readonly selectedChannels: readonly SupportedChannel[];
  readonly productInput: string;
  readonly periodMode: 'unbounded' | 'rolling_30' | 'rolling_90';
}): SixDimScopeValue {
  const trimmedBrand = state.brandInput.trim();
  const brand =
    !trimmedBrand || trimmedBrand === '*'
      ? '*'
      : Array.from(
          new Set(
            trimmedBrand
              .split(',')
              .map((s) => s.trim().toLowerCase())
              .filter(Boolean),
          ),
        );

  const trimmedMarket = state.marketInput.trim();
  const market =
    !trimmedMarket || trimmedMarket === '*'
      ? '*'
      : Array.from(
          new Set(
            trimmedMarket
              .split(',')
              .map((s) => s.trim().toUpperCase())
              .filter(Boolean),
          ),
        );

  const channel =
    state.selectedChannels.length === 0 ? '*' : [...state.selectedChannels];

  const trimmedProduct = state.productInput.trim();
  const product =
    !trimmedProduct || trimmedProduct === '*'
      ? '*'
      : Array.from(
          new Set(
            trimmedProduct
              .split(',')
              .map((s) => s.trim())
              .filter(Boolean),
          ),
        );

  const period =
    state.periodMode === 'rolling_30'
      ? { mode: 'rolling_days' as const, days: 30 }
      : state.periodMode === 'rolling_90'
        ? { mode: 'rolling_days' as const, days: 90 }
        : { mode: 'unbounded' as const };

  return validateSixDimScope(
    {
      schema_version: '1.0',
      brand,
      market,
      channel,
      product,
      period,
      campaign: 'none',
    },
    { forbidRealAsin: true },
  );
}

