import { create } from 'zustand';
import {
  createInitialRuntimeConsoleData,
  type RuntimeConsoleStoreState,
} from './runtimeConsoleStoreTypes.ts';
import { createConsoleActions } from './runtimeConsoleConsoleActions.ts';
import {
  createRunActions,
  resetRunGuardsForTest,
} from './runtimeConsoleRunActions.ts';
import { createDeviceActions } from './runtimeConsoleDeviceActions.ts';
import { upsertRun } from './runtimeConsoleActionHelpers.ts';
import { registerAccountScopedReset } from './useSessionAccountStore.ts';

export type {
  RuntimeConsoleStoreState,
  UsageGroupTabKey,
  WizardStepNumber,
} from './runtimeConsoleStoreTypes.ts';
export type { ActiveQuoteDraftDto } from '../lib/store-run-mappers.ts';

export const useRuntimeConsoleStore = create<RuntimeConsoleStoreState>(
  (set, get) => ({
    ...createInitialRuntimeConsoleData(),

    setWizardStep(step) {
      set({ wizardStep: step });
    },

    setSelectedWorkflowSlug(slug) {
      set({ selectedWorkflowSlug: slug });
    },

    setActiveRunNumber(runNumber) {
      set({ activeRunNumber: runNumber });
    },

    setActiveQuote(quote) {
      set({
        activeQuote: quote,
        quoteConfirmPhase: 'IDLE',
        pendingQuoteRequestId: null,
        quoteConfirmError: null,
      });
    },

    applyLoadedQuote(quote) {
      const quoteConfirmPhase =
        quote.decision === 'rejected'
          ? ('REJECTED' as const)
          : quote.processed || quote.decision === 'confirmed'
            ? ('CONFIRMED' as const)
            : ('IDLE' as const);
      set({
        activeQuote: quote,
        quoteConfirmPhase,
        pendingQuoteRequestId: null,
        quoteConfirmError: null,
      });
    },

    applyDeliveredRun(run) {
      set((state) => ({
        runs: upsertRun(state.runs, run),
        activeRunNumber: run.runNumber,
        runDetailError: null,
        runActionError: null,
      }));
    },

    ...createConsoleActions(set, get),
    ...createRunActions(set, get),
    ...createDeviceActions(set, get),

    resetAllRuntimeConsoleState() {
      resetRunGuardsForTest();
      set(createInitialRuntimeConsoleData());
    },
  }),
);

export function resetRuntimeConsoleStoreForTest(makeId?: () => string): void {
  useRuntimeConsoleStore.getState().resetAllRuntimeConsoleState();
  resetRunGuardsForTest(makeId);
}

registerAccountScopedReset(() => {
  useRuntimeConsoleStore.getState().resetAllRuntimeConsoleState();
});
