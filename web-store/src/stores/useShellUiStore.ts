import { create } from 'zustand';

export type ThemePreference = 'light' | 'dark' | 'system';

export interface ShellUiState {
  readonly isCmdKOpen: boolean;
  readonly isMobileDrawerOpen: boolean;
  readonly theme: ThemePreference;
  readonly mobileActionBarHeight: number;
  openCmdK: () => void;
  closeCmdK: () => void;
  toggleCmdK: () => void;
  setMobileDrawerOpen: (open: boolean) => void;
  setTheme: (theme: ThemePreference) => void;
  setMobileActionBarHeight: (heightPx: number) => void;
}

export function applyThemeToDom(theme: ThemePreference): void {
  if (typeof document === 'undefined') {
    return;
  }
  const prefersDark =
    typeof window !== 'undefined' &&
    window.matchMedia('(prefers-color-scheme: dark)').matches;
  const useDark = theme === 'dark' || (theme === 'system' && prefersDark);
  document.documentElement.classList.toggle('dark', useDark);
  try {
    window.localStorage.setItem('sage-store-theme', theme);
  } catch {
    // Ignore storage access errors in restricted private browsing contexts.
  }
}

export const useShellUiStore = create<ShellUiState>((set) => ({
  isCmdKOpen: false,
  isMobileDrawerOpen: false,
  theme: 'system',
  mobileActionBarHeight: 0,

  openCmdK: () => set({ isCmdKOpen: true, isMobileDrawerOpen: false }),
  closeCmdK: () => set({ isCmdKOpen: false }),
  toggleCmdK: () =>
    set((state) => ({
      isCmdKOpen: !state.isCmdKOpen,
      isMobileDrawerOpen: false,
    })),
  setMobileDrawerOpen: (open) => set({ isMobileDrawerOpen: open }),
  setTheme: (theme) => {
    applyThemeToDom(theme);
    set({ theme });
  },
  setMobileActionBarHeight: (heightPx) => {
    if (typeof document !== 'undefined') {
      document.documentElement.style.setProperty(
        '--mobile-action-bar-offset',
        `${Math.max(0, Math.round(heightPx))}px`,
      );
    }
    set({ mobileActionBarHeight: heightPx });
  },
}));
