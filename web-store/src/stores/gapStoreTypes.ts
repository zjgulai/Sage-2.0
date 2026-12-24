import type { StoreApi } from 'zustand';
import type { Locale } from '../lib/i18n.ts';
import type { SanitizationHit } from '../lib/sanitization.ts';
import type { SixDimScopeValue, SupportedChannel } from '../lib/scope-validator.ts';
import type { AssetKind } from '../lib/static-slugs.ts';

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

export interface ParsedGapPrefillResult {
  readonly hasPrefill: boolean;
  readonly bizDomainId: number | null;
  readonly assetKind: AssetKind | null;
  readonly sanitizedQuery: string;
  readonly impactScore: number;
}

export interface GapFeedbackSubmissionPayload {
  readonly gap_route: 'unsupplied';
  readonly attach_enterprise_data: false;
  readonly sanitized_ack: true;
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


export type GapSet = StoreApi<GapFeedbackState>['setState'];
export type GapGet = StoreApi<GapFeedbackState>['getState'];
