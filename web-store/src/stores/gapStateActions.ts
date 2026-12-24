import { ALLOWED_CHANNELS } from '../lib/scope-validator.ts';
import { detectSensitiveTokens, hasBlockingSanitizationHits, redactSensitiveTextForLocale, sanitizeScopeProductTokens } from '../lib/sanitization.ts';
import { ALLOWED_GAP_KINDS, parseGapUrlPrefill, scanDraftFields } from './gapDraft.ts';
import type { GapFeedbackState, GapSet, GapGet } from './gapStoreTypes.ts';

export function createGapStateActions(set: GapSet, get: GapGet): Pick<GapFeedbackState,
  'applyUrlPrefill'
  | 'clearPrefill'
  | 'setTriageRoute'
  | 'setBizDomainId'
  | 'setAssetKind'
  | 'setImpactScore'
  | 'setScenarioTitle'
  | 'setExpectedOutcome'
  | 'setExpectedDeliverable'
  | 'setBrandInput'
  | 'setMarketInput'
  | 'toggleChannel'
  | 'setProductInput'
  | 'setPeriodMode'
  | 'setRedactionConfirmed'
  | 'applyOneClickRedaction'
  | 'setLedgerStateFilter'
  | 'setLedgerPage'> {
  return {
    applyUrlPrefill(rawSearch, locale = 'zh') {
      const parsed = parseGapUrlPrefill(rawSearch, locale);
      if (get().phase === 'UNKNOWN_PENDING_VERIFY' || get().phase === 'SUBMITTING') {
        return parsed;
      }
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
        marketInput: get().marketInput,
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
      if (get().phase === 'UNKNOWN_PENDING_VERIFY' || get().phase === 'SUBMITTING') {
        return;
      }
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
      if (get().phase === 'UNKNOWN_PENDING_VERIFY' || get().phase === 'SUBMITTING') {
        return;
      }
      set({ triageRoute: route, validationError: null });
    },

    setBizDomainId(id) {
      if (get().phase === 'UNKNOWN_PENDING_VERIFY' || get().phase === 'SUBMITTING') {
        return;
      }
      if (Number.isInteger(id) && id >= 1 && id <= 10) {
        set({ bizDomainId: id });
      }
    },

    setAssetKind(kind) {
      if (get().phase === 'UNKNOWN_PENDING_VERIFY' || get().phase === 'SUBMITTING') {
        return;
      }
      if (ALLOWED_GAP_KINDS.has(kind)) {
        set({ assetKind: kind });
      }
    },

    setImpactScore(score) {
      if (get().phase === 'UNKNOWN_PENDING_VERIFY' || get().phase === 'SUBMITTING') {
        return;
      }
      if (Number.isInteger(score) && score >= 1 && score <= 10) {
        set({ impactScore: score });
      }
    },

    setScenarioTitle(val) {
      if (get().phase === 'UNKNOWN_PENDING_VERIFY' || get().phase === 'SUBMITTING') {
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
      if (get().phase === 'UNKNOWN_PENDING_VERIFY' || get().phase === 'SUBMITTING') {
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
      if (get().phase === 'UNKNOWN_PENDING_VERIFY' || get().phase === 'SUBMITTING') {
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
      if (get().phase === 'UNKNOWN_PENDING_VERIFY' || get().phase === 'SUBMITTING') {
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
      if (get().phase === 'UNKNOWN_PENDING_VERIFY' || get().phase === 'SUBMITTING') {
        return;
      }
      set({ marketInput: val, validationError: null, hits: scanDraftFields({ ...get(), marketInput: val }) });
    },

    toggleChannel(ch) {
      if (get().phase === 'UNKNOWN_PENDING_VERIFY' || get().phase === 'SUBMITTING') {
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
      if (get().phase === 'UNKNOWN_PENDING_VERIFY' || get().phase === 'SUBMITTING') {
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
      if (get().phase === 'UNKNOWN_PENDING_VERIFY' || get().phase === 'SUBMITTING') {
        return;
      }
      set({ periodMode: mode, validationError: null });
    },

    setRedactionConfirmed(confirmed) {
      if (get().phase === 'UNKNOWN_PENDING_VERIFY' || get().phase === 'SUBMITTING') {
        return;
      }
      set({ redactionConfirmed: confirmed, validationError: null });
    },

    applyOneClickRedaction(locale = 'zh') {
      if (get().phase === 'UNKNOWN_PENDING_VERIFY' || get().phase === 'SUBMITTING') {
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

      const nextMarket = hasBlockingSanitizationHits(detectSensitiveTokens({ market: cur.marketInput })) ? '*' : cur.marketInput;
      const nextBrand =
        hasBlockingSanitizationHits(detectSensitiveTokens({ brand: cur.brandInput }))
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
        marketInput: nextMarket,
        productInput: nextProduct,
        sourceSearchQuery: nextQuery,
      });

      set({
        scenarioTitle: nextTitle,
        expectedOutcome: nextOutcome,
        expectedDeliverable: nextDeliverable,
        sourceSearchQuery: nextQuery,
        brandInput: nextBrand,
        marketInput: nextMarket,
        productInput: nextProduct,
        hits: remainingHits,
        validationError: null,
      });
    },

    setLedgerStateFilter(filter) {
      set({ ledgerStateFilter: filter, ledgerPage: 1 });
    },

    setLedgerPage(page) {
      set({ ledgerPage: Math.max(1, Math.trunc(page)) });
    },
  };
}
