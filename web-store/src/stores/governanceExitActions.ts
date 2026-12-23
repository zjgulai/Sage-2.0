import {
  generateUuidV4,
  IdempotentMutationGuard,
  storeFetchJson,
} from '../lib/api-client.ts';
import {
  evaluateExitSubmissionGuard,
  type SharedDependencyLockDto,
} from '../lib/governance-engine.ts';
import {
  buildExitActionsMatrix,
  mapExitPreviewEnvelope,
  mapExitTicketEnvelope,
  mapOrganizationMembers,
} from '../lib/store-governance-mappers.ts';
import { describeStoreError } from '../lib/store-http.ts';
import { useSessionAccountStore } from './useSessionAccountStore.ts';
import type {
  GovernanceCenterState,
  GovernanceGet,
  GovernanceRequestOptions,
  GovernanceSet,
} from './governanceStoreTypes.ts';

let exitMutationGuard = new IdempotentMutationGuard<{
  readonly exit_ticket?: Record<string, unknown> | null;
}>();

export function resetGovernanceExitGuard(makeId?: () => string): void {
  exitMutationGuard = new IdempotentMutationGuard(makeId ?? generateUuidV4);
}

export function createExitActions(
  set: GovernanceSet,
  get: GovernanceGet,
): Pick<
  GovernanceCenterState,
  | 'loadHandoverCandidates'
  | 'loadExitPreview'
  | 'submitExitOrder'
  | 'verifyPendingExitOrder'
  | 'loadExitTicketByCode'
> {
  return {
    async loadHandoverCandidates(options: GovernanceRequestOptions = {}) {
      const session = useSessionAccountStore.getState();
      const activeAccount =
        session.accounts.find((a) => a.id === session.activeAccountId) ??
        session.accounts[0] ??
        null;
      if (!activeAccount) {
        set({
          handoverCandidates: [],
          handoverLoading: false,
          handoverError: 'ACCOUNT_NOT_SELECTED',
        });
        return;
      }
      if (activeAccount.kind === 'personal') {
        set({
          handoverCandidates: mapOrganizationMembers(
            null,
            'personal',
            activeAccount.name,
          ),
          handoverLoading: false,
          handoverError: null,
        });
        return;
      }
      set({ handoverLoading: true, handoverError: null });
      try {
        const raw = await storeFetchJson<unknown>('/api/billing/organization', {
          method: 'GET',
          fetchImpl: options.fetchImpl ?? globalThis.fetch,
          timeoutMs: options.timeoutMs ?? 5_000,
        });
        const candidates = mapOrganizationMembers(
          raw,
          'business',
          activeAccount.name,
        );
        set({
          handoverCandidates: candidates,
          handoverLoading: false,
          handoverError: null,
        });
      } catch (err) {
        const info = describeStoreError(err);
        set({
          handoverCandidates: [],
          handoverLoading: false,
          handoverError: info.text,
        });
      }
    },

    async loadExitPreview(slug, options = {}) {
      const target = slug ?? get().selectedExitSlug;
      set({ exitPreviewLoading: true, exitPreviewError: null });
      try {
        const raw = await storeFetchJson<unknown>(
          '/api/store/v1/governance/exit/preview',
          {
            method: 'POST',
            body: {
              slug: target,
              request_data_purge: get().selectedExitSteps.includes(
                'export_and_purge_request',
              ),
              actions_matrix: buildExitActionsMatrix(get().selectedExitSteps),
            },
            fetchImpl: options.fetchImpl ?? globalThis.fetch,
            timeoutMs: options.timeoutMs ?? 5_000,
          },
        );
        const preview = mapExitPreviewEnvelope(raw);
        if (!preview) {
          set({
            exitPreviewLoading: false,
            exitPreviewError: 'INVALID_EXIT_PREVIEW_RESPONSE',
          });
          return null;
        }
        set({
          exitPreview: preview,
          exitPreviewLoading: false,
          exitPreviewError: null,
          dataSourceMode: 'live_api',
        });
        return preview;
      } catch (err) {
        const info = describeStoreError(err);
        set({
          exitPreviewLoading: false,
          exitPreviewError: info.text,
        });
        return null;
      }
    },

    async submitExitOrder(sharedLocks: readonly SharedDependencyLockDto[] = [], fetchImpl) {
      const cur = get();
      if (
        cur.exitPhase === 'UNKNOWN_PENDING_VERIFY' ||
        cur.exitPhase === 'SUBMITTING'
      ) {
        return false;
      }
      const check = evaluateExitSubmissionGuard({
        slug: cur.selectedExitSlug,
        selectedSteps: cur.selectedExitSteps,
        sharedLocks,
        handoverAssignee: cur.handoverAssignee,
      });
      if (!check.allowed || !check.payload) {
        set({
          exitValidationError:
            check.errorMessageZh ?? check.errorCode ?? 'EXIT_VALIDATION_BLOCKED',
        });
        return false;
      }
      set({ exitPhase: 'SUBMITTING', exitValidationError: null });
      const fetcher = fetchImpl ?? globalThis.fetch;
      const intentKey = `store-exit-${cur.selectedExitSlug}`;
      const outcome = await exitMutationGuard.submit(
        intentKey,
        '/api/store/v1/governance/exit/execute',
        {
          slug: cur.selectedExitSlug,
          handover_assignee: cur.handoverAssignee.trim(),
          actions_matrix: buildExitActionsMatrix(cur.selectedExitSteps),
          request_data_purge: cur.selectedExitSteps.includes(
            'export_and_purge_request',
          ),
        },
        { fetchImpl: fetcher },
      );
      if (outcome.outcome === 'CONFIRMED') {
        const ticket = mapExitTicketEnvelope(outcome.data);
        if (!ticket) {
          set({
            exitPhase: 'EDITING',
            exitValidationError: 'INVALID_EXIT_TICKET_RESPONSE',
          });
          return false;
        }
        set({
          exitPhase: 'COMPLETED',
          issuedExitCode: ticket.exitCode,
          exitTicket: ticket,
          exitValidationError: null,
          dataSourceMode: 'live_api',
        });
        return true;
      }
      if (outcome.outcome === 'UNKNOWN_PENDING_VERIFY') {
        set({ exitPhase: 'UNKNOWN_PENDING_VERIFY' });
        return false;
      }
      const info = describeStoreError(outcome.error);
      set({
        exitPhase: 'EDITING',
        exitValidationError: info.text,
      });
      return false;
    },

    async verifyPendingExitOrder(fetchImpl) {
      const cur = get();
      if (cur.exitPhase !== 'UNKNOWN_PENDING_VERIFY') {
        return;
      }
      const fetcher = fetchImpl ?? globalThis.fetch;
      if (cur.issuedExitCode) {
        const ticket = await get().loadExitTicketByCode(cur.issuedExitCode, {
          fetchImpl: fetcher,
        });
        if (ticket) {
          set({
            exitPhase: 'COMPLETED',
            exitValidationError: null,
          });
        }
        return;
      }
      const intentKey = `store-exit-${cur.selectedExitSlug}`;
      const entry = exitMutationGuard.getEntry(intentKey);
      if (!entry) {
        set({
          exitPhase: 'EDITING',
          exitValidationError: 'EXIT_INTENT_NOT_TRACKED',
        });
        return;
      }
      const outcome = await exitMutationGuard.replayPending(
        intentKey,
        '/api/store/v1/governance/exit/execute',
        { fetchImpl: fetcher },
      );
      if (outcome.outcome === 'CONFIRMED') {
        const ticket = mapExitTicketEnvelope(outcome.data);
        if (!ticket) {
          set({
            exitPhase: 'EDITING',
            exitValidationError: 'INVALID_EXIT_TICKET_RESPONSE',
          });
          return;
        }
        set({
          exitPhase: 'COMPLETED',
          issuedExitCode: ticket.exitCode,
          exitTicket: ticket,
          exitValidationError: null,
        });
      } else if (outcome.outcome === 'UNKNOWN_PENDING_VERIFY') {
        set({ exitValidationError: outcome.reason });
      } else {
        const info = describeStoreError(outcome.error);
        set({ exitPhase: 'EDITING', exitValidationError: info.text });
      }
    },

    async loadExitTicketByCode(exitCode, options = {}) {
      if (!exitCode) {
        set({ exitValidationError: 'EXIT_CODE_REQUIRED' });
        return null;
      }
      try {
        const raw = await storeFetchJson<unknown>(
          `/api/store/v1/governance/exit/${encodeURIComponent(exitCode)}`,
          {
            method: 'GET',
            fetchImpl: options.fetchImpl ?? globalThis.fetch,
            timeoutMs: options.timeoutMs ?? 5_000,
          },
        );
        const ticket = mapExitTicketEnvelope(raw);
        if (!ticket) {
          set({ exitValidationError: 'INVALID_EXIT_TICKET_RESPONSE' });
          return null;
        }
        set({
          exitTicket: ticket,
          issuedExitCode: ticket.exitCode,
          exitPhase: 'COMPLETED',
          exitValidationError: null,
        });
        return ticket;
      } catch (err) {
        const info = describeStoreError(err);
        set({ exitValidationError: info.text });
        return null;
      }
    },
  };
}
