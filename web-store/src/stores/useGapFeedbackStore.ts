import { create } from 'zustand';
import { generateUuidV4 } from '../lib/api-client.ts';
import { registerAccountScopedReset } from './useSessionAccountStore.ts';
import { createGapStateActions } from './gapStateActions.ts';
import { createGapMutationActions, resetGapIntent } from './gapMutationActions.ts';
import type { GapFeedbackState } from './gapStoreTypes.ts';

export type { GapTriageRoute, GapSubmitPhase, GapRegistryState, GapReceiptDto, PublicGapRegistryEntryDto, ParsedGapPrefillResult, GapFeedbackSubmissionPayload, GapFeedbackState } from './gapStoreTypes.ts';
export { SYNTHETIC_GAP_REGISTRY_SEED } from './gapRegistryData.ts';
export { parseGapUrlPrefill } from './gapDraft.ts';
export { resetGapMutationGuardForTest } from './gapMutationActions.ts';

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

  ...createGapStateActions(set, get),
  ...createGapMutationActions(set, get),
}));

registerAccountScopedReset(() => {
  resetGapIntent();
  useGapFeedbackStore.setState({
    phase: 'EDITING',
    receipt: null,
    validationError: null,
    redactionConfirmed: false,
    clientRequestId: generateUuidV4(),
  });
});
