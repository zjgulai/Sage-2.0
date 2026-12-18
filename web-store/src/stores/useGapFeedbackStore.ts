import { create } from 'zustand';
import {
  generateUuidV4,
  IdempotentMutationGuard,
  storeFetchJson,
  type StoreApiError,
} from '../lib/api-client.ts';
import type { Locale } from '../lib/i18n.ts';
import {
  detectSensitiveTokens,
  redactSensitiveTextForLocale,
  sanitizeScopeProductTokens,
  type SanitizationHit,
} from '../lib/sanitization.ts';
import {
  ALLOWED_CHANNELS,
  validateSixDimScope,
  type SixDimScopeValue,
  type SupportedChannel,
} from '../lib/scope-validator.ts';
import type { AssetKind } from '../lib/static-slugs.ts';
import {
  findBizDomainById,
  parseStrictBizDomainId,
  parseStrictOneToTen,
} from '../lib/taxonomy-data.ts';
import { registerAccountScopedReset } from './useSessionAccountStore.ts';

export type GapTriageRoute = 'unsupplied' | 'unconnected' | 'missing_input';

export type GapSubmitPhase =
  | 'EDITING'
  | 'SUBMITTING'
  | 'UNKNOWN_PENDING_VERIFY'
  | 'CONFIRMED_SUBMITTED';

export type GapRegistryState = 'accepted' | 'evaluating' | 'not_undertaken';

export interface GapReceiptDto {
  readonly feedback_number: string;
  readonly client_request_id: string;
  readonly registry_state: GapRegistryState;
  readonly public_visible: boolean;
  readonly submitted_at: string;
  readonly idempotent_replay?: boolean;
}

export interface PublicGapRegistryEntryDto {
  readonly feedback_number: string;
  readonly asset_kind: AssetKind;
  readonly biz_domain_id: number;
  readonly business_domain_zh: string;
  readonly business_domain_en: string;
  readonly registry_state: GapRegistryState;
  readonly public_title_zh: string;
  readonly public_title_en: string;
  readonly public_summary_zh: string;
  readonly public_summary_en: string;
  readonly boundary_reason_zh: string;
  readonly boundary_reason_en: string;
  readonly updated_at: string;
}

export const SYNTHETIC_GAP_REGISTRY_SEED: readonly PublicGapRegistryEntryDto[] = [
  {
    feedback_number: 'GFB-20261215-2B4C',
    asset_kind: 'workflow',
    biz_domain_id: 8,
    business_domain_zh: '供应与履约',
    business_domain_en: 'Supply & Fulfillment',
    registry_state: 'accepted',
    public_title_zh: '多仓安全库存断货预警窗口只读复盘',
    public_title_en: 'Multi-Warehouse Stockout Risk Window Read-Only Review',
    public_summary_zh: '基于卖家自行导出的库存周转与在途周期表测算断货预警窗口，不触碰 ERP 采购写权限。',
    public_summary_en: 'Calculates stockout alert windows from exported turnover sheets without ERP write access.',
    boundary_reason_zh: '',
    boundary_reason_en: '',
    updated_at: '2026-12-15',
  },
  {
    feedback_number: 'GFB-20261216-5H7N',
    asset_kind: 'workflow',
    biz_domain_id: 10,
    business_domain_zh: '出海准备与政策',
    business_domain_en: 'Global Readiness & Policy Compliance',
    registry_state: 'evaluating',
    public_title_zh: '德法站点包装回收 EPR 印刷标志上架前图文核查',
    public_title_en: 'DE / FR Packaging EPR Recycling Mark Pre-Launch Visual Check',
    public_summary_zh: '正在评估多国环保回收标志高清视觉样本基准库与免扣费无法判断边界的可度量性。',
    public_summary_en: 'Evaluating visual benchmark rubrics and honest-hold rules for EU EPR recycling marks.',
    boundary_reason_zh: '',
    boundary_reason_en: '',
    updated_at: '2026-12-16',
  },
  {
    feedback_number: 'GFB-20261216-9Q1W',
    asset_kind: 'extension_package',
    biz_domain_id: 1,
    business_domain_zh: '新市场进入',
    business_domain_en: 'New Market Entry',
    registry_state: 'evaluating',
    public_title_zh: '日本与中东站点小家电度量单位与电压标识本土化词表',
    public_title_en: 'JP & Middle East Small-Appliance Voltage & Unit Glossary Pack',
    public_summary_zh: '评估多语种插头规格、电压赫兹与本土习惯单位换算图文核对量表。',
    public_summary_en: 'Evaluating multi-locale voltage, plug standard, and unit-conversion glossary pack.',
    boundary_reason_zh: '',
    boundary_reason_en: '',
    updated_at: '2026-12-16',
  },
  {
    feedback_number: 'GFB-20261217-8M3P',
    asset_kind: 'tool_service',
    biz_domain_id: 4,
    business_domain_zh: '渠道经营',
    business_domain_en: 'Channel Operations',
    registry_state: 'not_undertaken',
    public_title_zh: '绕过平台登录态与人机验证采集竞品后台私密转化率',
    public_title_en: 'Bypassing Login & CAPTCHA to Scrape Competitor Private Conversion Rates',
    public_summary_zh: '请求抓取受登录态与访问控制保护的非公开卖家中心经营指标。',
    public_summary_en: 'Requests automated extraction of protected non-public seller-center metrics.',
    boundary_reason_zh: '违反平台数据安全与合规红线：Sage 仅处理卖家自有获准数据或免登录公开网页信息，明确不承接任何绕过登录鉴权、突破验证码或窃取竞品私密后台数据的需求。',
    boundary_reason_en: 'Violates compliance boundary: Sage processes only authorized first-party exports or login-free public information, and never undertakes login/CAPTCHA bypass or private competitor scraping.',
    updated_at: '2026-12-17',
  },
  {
    feedback_number: 'GFB-20261217-4R6T',
    asset_kind: 'workflow',
    biz_domain_id: 5,
    business_domain_zh: '营销与投放',
    business_domain_en: 'Marketing & Paid Media',
    registry_state: 'not_undertaken',
    public_title_zh: '夜间无人值守自动高频调整店铺广告出价与追加预算',
    public_title_en: 'Unattended Automated High-Frequency Live Ad Bid & Budget Writes',
    public_summary_zh: '请求由云端直接持有广告账户写权限并在夜间自动上调预算。',
    public_summary_en: 'Requests cloud write credentials to raise live ad bids and daily budgets unattended.',
    boundary_reason_zh: '超出首批只读安全上限：当前能力市场物理关闭外部电商店铺与广告后台高危写穿透，仅提供只读归因诊断建议，绝不代客自动改价或追加预算。',
    boundary_reason_en: 'Exceeds read-only permission ceiling: Store physically disables live ad/storefront write-through to prevent runaway spend.',
    updated_at: '2026-12-17',
  },
] as const;

const ALLOWED_GAP_KINDS = new Set<string>([
  'workflow',
  'workbench',
  'skill',
  'knowledge_base',
  'extension_package',
  'tool_service',
]);

export interface ParsedGapPrefillResult {
  readonly hasPrefill: boolean;
  readonly bizDomainId: number | null;
  readonly assetKind: AssetKind | null;
  readonly sanitizedQuery: string;
  readonly impactScore: number;
}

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

export interface GapFeedbackSubmissionPayload {
  readonly gap_route: 'unsupplied';
  readonly attach_enterprise_data: false;
  readonly asset_kind: AssetKind;
  readonly business_domain: string;
  readonly biz_domain_id: number;
  readonly impact_score: number;
  readonly scenario_title: string;
  readonly expected_outcome: string;
  readonly expected_deliverable: string;
  readonly operating_scope: SixDimScopeValue;
  readonly source_search_query: string;
}

export interface GapFeedbackState {
  readonly triageRoute: GapTriageRoute;
  readonly phase: GapSubmitPhase;
  readonly hasPrefill: boolean;
  readonly bizDomainId: number; // 1..10
  readonly assetKind: AssetKind;
  readonly impactScore: number; // 1..10
  readonly scenarioTitle: string;
  readonly expectedOutcome: string;
  readonly expectedDeliverable: string;
  readonly sourceSearchQuery: string;
  readonly brandInput: string;
  readonly marketInput: string;
  readonly selectedChannels: readonly SupportedChannel[];
  readonly productInput: string;
  readonly periodMode: 'unbounded' | 'rolling_30' | 'rolling_90';
  readonly attachEnterpriseData: false;
  readonly redactionConfirmed: boolean;
  readonly hits: readonly SanitizationHit[];
  readonly validationError: string | null;
  readonly clientRequestId: string;
  readonly receipt: GapReceiptDto | null;
  readonly ledgerStateFilter: 'all' | GapRegistryState;
  readonly ledgerDomainFilter: number | null;
  readonly ledgerAssetKindFilter: AssetKind | null;
  readonly ledgerPage: number;

  applyUrlPrefill: (rawSearch: string, locale?: Locale) => ParsedGapPrefillResult;
  clearPrefill: () => void;
  setTriageRoute: (route: GapTriageRoute) => void;
  setBizDomainId: (id: number) => void;
  setAssetKind: (kind: AssetKind) => void;
  setImpactScore: (score: number) => void;
  setScenarioTitle: (val: string) => void;
  setExpectedOutcome: (val: string) => void;
  setExpectedDeliverable: (val: string) => void;
  setBrandInput: (val: string) => void;
  setMarketInput: (val: string) => void;
  toggleChannel: (ch: SupportedChannel) => void;
  setProductInput: (val: string) => void;
  setPeriodMode: (mode: 'unbounded' | 'rolling_30' | 'rolling_90') => void;
  setRedactionConfirmed: (confirmed: boolean) => void;
  applyOneClickRedaction: (locale?: Locale) => void;
  buildSubmissionPayload: () => GapFeedbackSubmissionPayload | null;
  submitFeedback: (fetchImpl?: typeof fetch) => Promise<void>;
  verifyPendingReceipt: (fetchImpl?: typeof fetch) => Promise<void>;
  startNewDraft: () => void;
  setLedgerStateFilter: (filter: 'all' | GapRegistryState) => void;
  setLedgerPage: (page: number) => void;
}

function scanDraftFields(fields: {
  readonly scenarioTitle: string;
  readonly expectedOutcome: string;
  readonly expectedDeliverable: string;
  readonly brandInput: string;
  readonly productInput: string;
  readonly sourceSearchQuery: string;
}): SanitizationHit[] {
  return detectSensitiveTokens({
    scenarioTitle: fields.scenarioTitle,
    expectedOutcome: fields.expectedOutcome,
    expectedDeliverable: fields.expectedDeliverable,
    brandScope: fields.brandInput,
    productScope: fields.productInput,
    sourceSearchQuery: fields.sourceSearchQuery,
  });
}

function parseScopeInputsToSixDim(state: {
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

const GAP_INTENT_KEY = 'store-gap-feedback-v1';
let gapMutationGuard = new IdempotentMutationGuard<{ receipt?: GapReceiptDto }>();

export function resetGapMutationGuardForTest(
  customIdFactory?: () => string,
): void {
  gapMutationGuard = new IdempotentMutationGuard<{ receipt?: GapReceiptDto }>(
    customIdFactory ?? generateUuidV4,
  );
}

export const useGapFeedbackStore = create<GapFeedbackState>((set, get) => ({
  triageRoute: 'unsupplied',
  phase: 'EDITING',
  hasPrefill: false,
  bizDomainId: 2,
  assetKind: 'workflow',
  impactScore: 5,
  scenarioTitle: '',
  expectedOutcome: '',
  expectedDeliverable: '',
  sourceSearchQuery: '',
  brandInput: '*',
  marketInput: 'US, DE',
  selectedChannels: ['amazon', 'shopify'],
  productInput: '*',
  periodMode: 'rolling_30',
  attachEnterpriseData: false,
  redactionConfirmed: false,
  hits: [],
  validationError: null,
  clientRequestId: generateUuidV4(),
  receipt: null,
  ledgerStateFilter: 'all',
  ledgerDomainFilter: null,
  ledgerAssetKindFilter: null,
  ledgerPage: 1,

  applyUrlPrefill(rawSearch, locale = 'zh') {
    const parsed = parseGapUrlPrefill(rawSearch, locale);
    if (!parsed.hasPrefill) {
      return parsed;
    }
    const nextDomain = parsed.bizDomainId ?? get().bizDomainId;
    const nextKind = parsed.assetKind ?? get().assetKind;
    const nextTitle = parsed.sanitizedQuery
      ? locale === 'en'
        ? `Capability need for: ${parsed.sanitizedQuery}`
        : `关于「${parsed.sanitizedQuery}」的能力供给诉求`
      : get().scenarioTitle;
    const nextOutcome = parsed.sanitizedQuery
      ? locale === 'en'
        ? `Need verifiable read-only deliverables covering ${parsed.sanitizedQuery}.`
        : `希望针对「${parsed.sanitizedQuery}」提供边界清晰、结果可核验且零店铺写穿透的标准能力支持。`
      : get().expectedOutcome;

    const hits = scanDraftFields({
      scenarioTitle: nextTitle,
      expectedOutcome: nextOutcome,
      expectedDeliverable: get().expectedDeliverable,
      brandInput: get().brandInput,
      productInput: get().productInput,
      sourceSearchQuery: parsed.sanitizedQuery,
    });

    set({
      hasPrefill: true,
      triageRoute: 'unsupplied',
      bizDomainId: nextDomain,
      assetKind: nextKind,
      impactScore: parsed.impactScore,
      sourceSearchQuery: parsed.sanitizedQuery,
      scenarioTitle: nextTitle,
      expectedOutcome: nextOutcome,
      hits,
      ledgerDomainFilter: parsed.bizDomainId,
      ledgerAssetKindFilter: parsed.assetKind,
      ledgerPage: 1,
    });
    return parsed;
  },

  clearPrefill() {
    set({
      hasPrefill: false,
      bizDomainId: 2,
      assetKind: 'workflow',
      impactScore: 5,
      sourceSearchQuery: '',
      scenarioTitle: '',
      expectedOutcome: '',
      hits: [],
      validationError: null,
      ledgerDomainFilter: null,
      ledgerAssetKindFilter: null,
      ledgerPage: 1,
    });
  },

  setTriageRoute(route) {
    if (get().phase === 'UNKNOWN_PENDING_VERIFY') {
      return;
    }
    set({ triageRoute: route, validationError: null });
  },

  setBizDomainId(id) {
    if (get().phase === 'UNKNOWN_PENDING_VERIFY') {
      return;
    }
    if (Number.isInteger(id) && id >= 1 && id <= 10) {
      set({ bizDomainId: id });
    }
  },

  setAssetKind(kind) {
    if (get().phase === 'UNKNOWN_PENDING_VERIFY') {
      return;
    }
    set({ assetKind: kind });
  },

  setImpactScore(score) {
    if (get().phase === 'UNKNOWN_PENDING_VERIFY') {
      return;
    }
    if (Number.isInteger(score) && score >= 1 && score <= 10) {
      set({ impactScore: score });
    }
  },

  setScenarioTitle(val) {
    if (get().phase === 'UNKNOWN_PENDING_VERIFY') {
      return;
    }
    const cur = get();
    set({
      scenarioTitle: val,
      validationError: null,
      hits: scanDraftFields({ ...cur, scenarioTitle: val }),
    });
  },

  setExpectedOutcome(val) {
    if (get().phase === 'UNKNOWN_PENDING_VERIFY') {
      return;
    }
    const cur = get();
    set({
      expectedOutcome: val,
      validationError: null,
      hits: scanDraftFields({ ...cur, expectedOutcome: val }),
    });
  },

  setExpectedDeliverable(val) {
    if (get().phase === 'UNKNOWN_PENDING_VERIFY') {
      return;
    }
    const cur = get();
    set({
      expectedDeliverable: val,
      validationError: null,
      hits: scanDraftFields({ ...cur, expectedDeliverable: val }),
    });
  },

  setBrandInput(val) {
    if (get().phase === 'UNKNOWN_PENDING_VERIFY') {
      return;
    }
    const cur = get();
    set({
      brandInput: val,
      validationError: null,
      hits: scanDraftFields({ ...cur, brandInput: val }),
    });
  },

  setMarketInput(val) {
    if (get().phase === 'UNKNOWN_PENDING_VERIFY') {
      return;
    }
    set({ marketInput: val, validationError: null });
  },

  toggleChannel(ch) {
    if (get().phase === 'UNKNOWN_PENDING_VERIFY') {
      return;
    }
    if (!ALLOWED_CHANNELS.includes(ch)) {
      return;
    }
    set((state) => {
      const exists = state.selectedChannels.includes(ch);
      return {
        selectedChannels: exists
          ? state.selectedChannels.filter((c) => c !== ch)
          : [...state.selectedChannels, ch],
        validationError: null,
      };
    });
  },

  setProductInput(val) {
    if (get().phase === 'UNKNOWN_PENDING_VERIFY') {
      return;
    }
    const cur = get();
    set({
      productInput: val,
      validationError: null,
      hits: scanDraftFields({ ...cur, productInput: val }),
    });
  },

  setPeriodMode(mode) {
    if (get().phase === 'UNKNOWN_PENDING_VERIFY') {
      return;
    }
    set({ periodMode: mode, validationError: null });
  },

  setRedactionConfirmed(confirmed) {
    if (get().phase === 'UNKNOWN_PENDING_VERIFY') {
      return;
    }
    set({ redactionConfirmed: confirmed, validationError: null });
  },

  applyOneClickRedaction(locale = 'zh') {
    if (get().phase === 'UNKNOWN_PENDING_VERIFY') {
      return;
    }
    const cur = get();
    const nextTitle = redactSensitiveTextForLocale(cur.scenarioTitle, locale);
    const nextOutcome = redactSensitiveTextForLocale(
      cur.expectedOutcome,
      locale,
    );
    const nextDeliverable = redactSensitiveTextForLocale(
      cur.expectedDeliverable,
      locale,
    );
    const nextQuery = redactSensitiveTextForLocale(
      cur.sourceSearchQuery,
      locale,
    );

    const nextBrand =
      detectSensitiveTokens({ brand: cur.brandInput }).length > 0
        ? '*'
        : cur.brandInput;

    let nextProduct = cur.productInput;
    if (cur.productInput.trim() && cur.productInput.trim() !== '*') {
      const tokens = cur.productInput.split(',').map((s) => s.trim());
      const sanitizedTokens = sanitizeScopeProductTokens(tokens);
      nextProduct =
        sanitizedTokens.length > 0 ? sanitizedTokens.join(', ') : '*';
    }

    const remainingHits = scanDraftFields({
      scenarioTitle: nextTitle,
      expectedOutcome: nextOutcome,
      expectedDeliverable: nextDeliverable,
      brandInput: nextBrand,
      productInput: nextProduct,
      sourceSearchQuery: nextQuery,
    });

    set({
      scenarioTitle: nextTitle,
      expectedOutcome: nextOutcome,
      expectedDeliverable: nextDeliverable,
      sourceSearchQuery: nextQuery,
      brandInput: nextBrand,
      productInput: nextProduct,
      hits: remainingHits,
      validationError: null,
    });
  },

  buildSubmissionPayload() {
    const cur = get();
    // Hard Triage Route Guard: unconnected & missing_input NEVER generate a gap submission payload!
    if (cur.triageRoute !== 'unsupplied') {
      return null;
    }
    if (cur.attachEnterpriseData !== false) {
      return null;
    }
    const currentHits = scanDraftFields(cur);
    if (currentHits.length > 0) {
      set({
        hits: currentHits,
        validationError: 'SANITIZATION_REQUIRED',
      });
      return null;
    }
    if (!cur.redactionConfirmed) {
      set({ validationError: 'REDACTION_CONFIRMATION_REQUIRED' });
      return null;
    }
    const title = cur.scenarioTitle.trim();
    const outcome = cur.expectedOutcome.trim();
    if (title.length < 4 || outcome.length < 10) {
      set({ validationError: 'SUMMARY_TOO_SHORT' });
      return null;
    }

    try {
      const validatedScope = parseScopeInputsToSixDim(cur);
      const domainMeta = findBizDomainById(cur.bizDomainId);
      return {
        gap_route: 'unsupplied',
        attach_enterprise_data: false,
        asset_kind: cur.assetKind,
        business_domain: domainMeta?.labelZh ?? '产品与创新',
        biz_domain_id: cur.bizDomainId,
        impact_score: cur.impactScore,
        scenario_title: title,
        expected_outcome: outcome,
        expected_deliverable: cur.expectedDeliverable.trim(),
        operating_scope: validatedScope,
        source_search_query: cur.sourceSearchQuery,
      };
    } catch (err) {
      set({
        validationError:
          err instanceof Error ? err.message : 'INVALID_SIX_DIM_SCOPE',
      });
      return null;
    }
  },

  async submitFeedback(fetchImpl) {
    const cur = get();
    if (cur.triageRoute !== 'unsupplied') {
      return;
    }
    if (cur.phase === 'UNKNOWN_PENDING_VERIFY' || cur.phase === 'SUBMITTING') {
      return;
    }

    const payload = cur.buildSubmissionPayload();
    if (!payload) {
      return;
    }

    const prepared = gapMutationGuard.prepareIntent(
      GAP_INTENT_KEY,
      payload as unknown as Record<string, unknown>,
    );
    set({
      phase: 'SUBMITTING',
      clientRequestId: prepared.clientRequestId,
      validationError: null,
    });

    const outcome = await gapMutationGuard.submit(
      GAP_INTENT_KEY,
      '/api/store/v1/gaps/feedback',
      payload as unknown as Record<string, unknown>,
      fetchImpl ? { fetchImpl } : {},
    );

    if (outcome.outcome === 'CONFIRMED') {
      const receipt: GapReceiptDto = outcome.data?.receipt ?? {
        feedback_number: `GFB-20261218-${outcome.clientRequestId.slice(0, 4).toUpperCase()}`,
        client_request_id: outcome.clientRequestId,
        registry_state: 'evaluating',
        public_visible: false,
        submitted_at: new Date().toISOString(),
      };
      set({
        phase: 'CONFIRMED_SUBMITTED',
        clientRequestId: outcome.clientRequestId,
        receipt,
      });
      return;
    }

    if (outcome.outcome === 'UNKNOWN_PENDING_VERIFY') {
      set({
        phase: 'UNKNOWN_PENDING_VERIFY',
        clientRequestId: outcome.clientRequestId,
      });
      return;
    }

    const apiError: StoreApiError = outcome.error;
    set({
      phase: 'EDITING',
      validationError: `${apiError.code}: ${apiError.message}`,
    });
  },

  async verifyPendingReceipt(fetchImpl) {
    if (get().phase !== 'UNKNOWN_PENDING_VERIFY') {
      return;
    }
    const outcome = await gapMutationGuard.verifyOrReplayAfterNotFound(
      GAP_INTENT_KEY,
      (id) => `/api/store/v1/gaps/feedback/${encodeURIComponent(id)}`,
      '/api/store/v1/gaps/feedback',
      fetchImpl ? { fetchImpl } : {},
    );

    if (outcome.outcome === 'CONFIRMED') {
      const receipt: GapReceiptDto = outcome.data?.receipt ?? {
        feedback_number: `GFB-20261218-${outcome.clientRequestId.slice(0, 4).toUpperCase()}`,
        client_request_id: outcome.clientRequestId,
        registry_state: 'evaluating',
        public_visible: false,
        submitted_at: new Date().toISOString(),
      };
      set({
        phase: 'CONFIRMED_SUBMITTED',
        clientRequestId: outcome.clientRequestId,
        receipt,
      });
      return;
    }

    if (outcome.outcome === 'REJECTED') {
      set({
        phase: 'EDITING',
        validationError: `${outcome.error.code}: ${outcome.error.message}`,
      });
    }
  },

  startNewDraft() {
    gapMutationGuard.resetIntent(GAP_INTENT_KEY);
    set({
      phase: 'EDITING',
      scenarioTitle: '',
      expectedOutcome: '',
      expectedDeliverable: '',
      redactionConfirmed: false,
      hits: [],
      validationError: null,
      clientRequestId: generateUuidV4(),
      receipt: null,
    });
  },

  setLedgerStateFilter(filter) {
    set({ ledgerStateFilter: filter, ledgerPage: 1 });
  },

  setLedgerPage(page) {
    set({ ledgerPage: Math.max(1, Math.trunc(page)) });
  },
}));

registerAccountScopedReset(() => {
  gapMutationGuard.resetIntent(GAP_INTENT_KEY);
  useGapFeedbackStore.setState({
    phase: 'EDITING',
    receipt: null,
    validationError: null,
    redactionConfirmed: false,
    clientRequestId: generateUuidV4(),
  });
});
