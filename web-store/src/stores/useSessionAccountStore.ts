import { create } from 'zustand';

export interface BillingAccountSummary {
  readonly id: string;
  readonly name: string;
  readonly kind: 'personal' | 'business';
  readonly role?: 'owner' | 'billing_admin' | 'member';
}

export interface SessionSnapshotPayload {
  readonly authenticated: boolean;
  readonly csrf_token?: string;
  readonly active_account_id?: string | null;
  readonly user?: {
    readonly username?: string;
    readonly display_name?: string;
  } | null;
  readonly accounts?: readonly BillingAccountSummary[];
}

type ResetCallback = () => void;
const accountScopedResetCallbacks = new Set<ResetCallback>();

export function registerAccountScopedReset(callback: ResetCallback): () => void {
  accountScopedResetCallbacks.add(callback);
  return () => {
    accountScopedResetCallbacks.delete(callback);
  };
}

export function resetAllAccountScopedStores(): void {
  for (const callback of accountScopedResetCallbacks) {
    callback();
  }
}

export interface SessionAccountState {
  readonly initialized: boolean;
  readonly authenticated: boolean;
  readonly csrfToken: string | null;
  readonly activeAccountId: string | null;
  readonly userDisplayName: string | null;
  readonly accounts: readonly BillingAccountSummary[];
  readonly accountChangedAlert: boolean;
  applySessionPayload: (payload: SessionSnapshotPayload) => void;
  setActiveAccountId: (accountId: string | null) => void;
  markAccountChangedAndReset: () => void;
  dismissAccountChangedAlert: () => void;
}

export const useSessionAccountStore = create<SessionAccountState>((set, get) => ({
  initialized: false,
  authenticated: false,
  csrfToken: null,
  activeAccountId: null,
  userDisplayName: null,
  accounts: [],
  accountChangedAlert: false,

  applySessionPayload(payload) {
    const prevAccount = get().activeAccountId;
    const nextAccount = payload.active_account_id ?? payload.accounts?.[0]?.id ?? null;
    if (prevAccount && nextAccount && prevAccount !== nextAccount) {
      resetAllAccountScopedStores();
    }
    set({
      initialized: true,
      authenticated: Boolean(payload.authenticated),
      csrfToken: payload.csrf_token ?? get().csrfToken,
      activeAccountId: nextAccount,
      userDisplayName:
        payload.user?.display_name ?? payload.user?.username ?? null,
      accounts: payload.accounts ?? [],
    });
  },

  setActiveAccountId(accountId) {
    const prev = get().activeAccountId;
    if (prev !== accountId) {
      resetAllAccountScopedStores();
    }
    set({ activeAccountId: accountId, accountChangedAlert: false });
  },

  markAccountChangedAndReset() {
    resetAllAccountScopedStores();
    set({ accountChangedAlert: true });
  },

  dismissAccountChangedAlert() {
    set({ accountChangedAlert: false });
  },
}));
