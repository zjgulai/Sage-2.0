import {
  generateUuidV4,
  IdempotentMutationGuard,
  type IdempotentMutationOutcome,
} from '../lib/api-client.ts';
import { hasBlockingSanitizationHits } from '../lib/sanitization.ts';
import { findBizDomainById } from '../lib/taxonomy-data.ts';
import { ALLOWED_GAP_KINDS, parseScopeInputsToSixDim, scanDraftFields } from './gapDraft.ts';
import type { GapFeedbackState, GapGet, GapReceiptDto, GapSet } from './gapStoreTypes.ts';

const GAP_INTENT_KEY = 'gap-feedback';
let mutationGuard = new IdempotentMutationGuard<unknown>();
let accountEpoch = 0;

export function resetGapIntent(): void {
  accountEpoch += 1;
  mutationGuard.resetIntent(GAP_INTENT_KEY);
}

export function resetGapMutationGuardForTest(customIdFactory?: () => string): void {
  accountEpoch += 1;
  mutationGuard = new IdempotentMutationGuard<unknown>(customIdFactory ?? generateUuidV4);
}

/** Only a complete, matching server receipt can confirm a persisted submission. */
export function readGapReceipt(value: unknown, expectedId: string): GapReceiptDto | null {
  if (typeof value !== 'object' || value === null || !('receipt' in value)) {
    return null;
  }
  const receipt = value.receipt;
  if (typeof receipt !== 'object' || receipt === null) {
    return null;
  }
  const raw = receipt as Record<string, unknown>;
  if (
    typeof raw.feedback_number !== 'string' || !/^GFB-\d{8}-[A-Z0-9]+$/.test(raw.feedback_number) ||
    raw.client_request_id !== expectedId ||
    !['accepted', 'evaluating', 'not_undertaken'].includes(String(raw.registry_state)) ||
    typeof raw.public_visible !== 'boolean' ||
    typeof raw.submitted_at !== 'string' || !Number.isFinite(Date.parse(raw.submitted_at)) ||
    (raw.idempotent_replay !== undefined && typeof raw.idempotent_replay !== 'boolean')
  ) {
    return null;
  }
  return {
    feedback_number: raw.feedback_number,
    client_request_id: expectedId,
    registry_state: raw.registry_state as GapReceiptDto['registry_state'],
    public_visible: raw.public_visible,
    submitted_at: raw.submitted_at,
    ...(typeof raw.idempotent_replay === 'boolean' ? { idempotent_replay: raw.idempotent_replay } : {}),
  };
}

function applyMutationOutcome(set: GapSet, outcome: IdempotentMutationOutcome<unknown>): void {
  if (outcome.outcome === 'CONFIRMED') {
    const receipt = readGapReceipt(outcome.data, outcome.clientRequestId);
    if (!receipt) {
      set({
        phase: 'UNKNOWN_PENDING_VERIFY',
        clientRequestId: outcome.clientRequestId,
        receipt: null,
        validationError: 'INVALID_GAP_RECEIPT: 服务端未返回可核验回执，请查询原提交。',
      });
      return;
    }
    set({
      phase: 'CONFIRMED_SUBMITTED',
      clientRequestId: outcome.clientRequestId,
      receipt,
      validationError: null,
    });
    return;
  }
  if (outcome.outcome === 'UNKNOWN_PENDING_VERIFY') {
    set({ phase: 'UNKNOWN_PENDING_VERIFY', clientRequestId: outcome.clientRequestId, receipt: null });
    return;
  }
  set({
    phase: 'EDITING',
    receipt: null,
    validationError: `${outcome.error.code}: ${outcome.error.message}`,
  });
}

function isValidLine(value: string, min: number, max: number): boolean {
  const line = value.trim();
  const size = [...line].length;
  return size >= min && size <= max && !/[\u0000-\u0008\u000B-\u001F]/.test(line);
}

export function createGapMutationActions(set: GapSet, get: GapGet): Pick<
  GapFeedbackState,
  'buildSubmissionPayload' | 'submitFeedback' | 'verifyPendingReceipt' | 'startNewDraft'
> {
  return {
    buildSubmissionPayload() {
      const cur = get();
      if (cur.triageRoute !== 'unsupplied') {
        set({ validationError: 'ROUTE_NOT_ELIGIBLE' });
        return null;
      }
      if (cur.attachEnterpriseData !== false) {
        set({ validationError: 'ENTERPRISE_DATA_FORBIDDEN' });
        return null;
      }
      const hits = scanDraftFields(cur);
      set({ hits });
      if (hasBlockingSanitizationHits(hits)) {
        set({ validationError: 'SANITIZATION_REQUIRED' });
        return null;
      }
      if (!cur.redactionConfirmed) {
        set({ validationError: 'SANITIZED_ACK_REQUIRED' });
        return null;
      }
      if (!isValidLine(cur.scenarioTitle, 2, 120) || !isValidLine(cur.expectedOutcome, 10, 1000) ||
          !isValidLine(cur.expectedDeliverable, 0, 240) || !isValidLine(cur.sourceSearchQuery, 0, 120)) {
        set({ validationError: 'INVALID_REQUEST: 文本字段长度或格式无效。' });
        return null;
      }
      const domain = findBizDomainById(cur.bizDomainId);
      if (!domain || !ALLOWED_GAP_KINDS.has(cur.assetKind) || !Number.isInteger(cur.impactScore) ||
          cur.impactScore < 1 || cur.impactScore > 10) {
        set({ validationError: 'INVALID_REQUEST: 经营域、资产类别或紧迫度无效。' });
        return null;
      }
      try {
        const scope = parseScopeInputsToSixDim(cur);
        set({ validationError: null });
        return {
          gap_route: 'unsupplied',
          attach_enterprise_data: false,
          sanitized_ack: true,
          asset_kind: cur.assetKind,
          business_domain: domain.labelZh,
          biz_domain_id: cur.bizDomainId,
          impact_score: cur.impactScore,
          scenario_title: cur.scenarioTitle.trim(),
          expected_outcome: cur.expectedOutcome.trim(),
          expected_deliverable: cur.expectedDeliverable.trim(),
          operating_scope: scope,
          source_search_query: cur.sourceSearchQuery.trim(),
        };
      } catch (err) {
        set({ validationError: err instanceof Error ? err.message : 'INVALID_OPERATING_SCOPE' });
        return null;
      }
    },

    async submitFeedback(fetchImpl) {
      const cur = get();
      if (cur.triageRoute !== 'unsupplied' || cur.phase !== 'EDITING') {
        return;
      }
      const payload = cur.buildSubmissionPayload();
      if (!payload) {
        return;
      }
      // Retain biz_domain_id on the public local DTO, not the backend wire whitelist.
      const { biz_domain_id: localDomainId, ...wirePayload } = payload;
      void localDomainId;
      const prepared = mutationGuard.prepareIntent(GAP_INTENT_KEY, wirePayload);
      if (new TextEncoder().encode(JSON.stringify({ ...wirePayload, client_request_id: prepared.clientRequestId })).length > 16384) {
        set({ validationError: 'INVALID_BODY_SIZE' });
        return;
      }
      const epoch = accountEpoch;
      set({ phase: 'SUBMITTING', clientRequestId: prepared.clientRequestId, validationError: null });
      const outcome = await mutationGuard.submit(
        GAP_INTENT_KEY, '/api/store/v1/gaps/feedback', wirePayload, fetchImpl ? { fetchImpl } : {},
      );
      if (epoch === accountEpoch) {
        applyMutationOutcome(set, outcome);
      }
    },

    async verifyPendingReceipt(fetchImpl) {
      if (get().phase !== 'UNKNOWN_PENDING_VERIFY') {
        return;
      }
      const epoch = accountEpoch;
      const outcome = await mutationGuard.verifyOrReplayAfterNotFound(
        GAP_INTENT_KEY,
        (id) => `/api/store/v1/gaps/feedback/${encodeURIComponent(id)}`,
        '/api/store/v1/gaps/feedback',
        fetchImpl ? { fetchImpl } : {},
      );
      if (epoch === accountEpoch) {
        applyMutationOutcome(set, outcome);
      }
    },

    startNewDraft() {
      if (get().phase === 'UNKNOWN_PENDING_VERIFY' || get().phase === 'SUBMITTING') {
        return;
      }
      resetGapIntent();
      set({
        phase: 'EDITING',
        scenarioTitle: '',
        expectedOutcome: '',
        expectedDeliverable: '',
        sourceSearchQuery: '',
        redactionConfirmed: false,
        hits: [],
        validationError: null,
        clientRequestId: generateUuidV4(),
        receipt: null,
      });
    },
  };
}
