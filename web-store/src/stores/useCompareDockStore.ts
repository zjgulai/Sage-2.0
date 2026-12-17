import { create } from 'zustand';
import type { AssetKind } from '../lib/static-slugs.ts';
import { registerAccountScopedReset } from './useSessionAccountStore.ts';

export type CompareLayerGroup =
  | 'atomic_asset'
  | 'solution_bundle'
  | 'role_template';

export interface CompareCandidate {
  readonly slug: string;
  readonly nameZh: string;
  readonly nameEn: string;
  readonly assetKind: AssetKind | 'bundle' | 'role_template';
  readonly layerGroup: CompareLayerGroup;
}

export type CompareRejectionCode =
  | 'CON_01_CROSS_LAYER_FORBIDDEN'
  | 'MAX_4_REACHED';

export interface CompareRejectionNotice {
  readonly code: CompareRejectionCode;
  readonly messageZh: string;
  readonly messageEn: string;
}

export interface CompareDockState {
  readonly items: readonly CompareCandidate[];
  readonly diffOnlyMode: boolean;
  readonly isModalOpen: boolean;
  readonly rejectionNotice: CompareRejectionNotice | null;
  toggleItem: (candidate: CompareCandidate) => void;
  removeItem: (slug: string) => void;
  setDiffOnlyMode: (enabled: boolean) => void;
  setModalOpen: (open: boolean) => void;
  dismissRejection: () => void;
  clearAll: () => void;
}

export const useCompareDockStore = create<CompareDockState>((set, get) => ({
  items: [],
  diffOnlyMode: false,
  isModalOpen: false,
  rejectionNotice: null,

  toggleItem(candidate) {
    const current = get().items;
    const existingIdx = current.findIndex((item) => item.slug === candidate.slug);
    if (existingIdx !== -1) {
      const remaining = current.filter((item) => item.slug !== candidate.slug);
      set({
        items: remaining,
        rejectionNotice: null,
        isModalOpen: remaining.length === 0 ? false : get().isModalOpen,
      });
      return;
    }

    // Cross-layer guard: prevent mixing L2 atomic assets with Wave 2 composition bundles or role templates.
    const anchorGroup = current[0]?.layerGroup;
    if (
      (anchorGroup && anchorGroup !== candidate.layerGroup) ||
      (current.length === 0 && candidate.layerGroup !== 'atomic_asset')
    ) {
      set({
        rejectionNotice: {
          code: 'CON_01_CROSS_LAYER_FORBIDDEN',
          messageZh:
            '组合层整包或专家职责模板与单项基础能力资产层级不同，不支持混选对比；请仅勾选单项基础资产进行横向比对。',
          messageEn:
            'Composition bundles and role templates belong to a different layer and cannot be mixed with atomic capability assets in comparison.',
        },
      });
      return;
    }

    if (current.length >= 4) {
      set({
        rejectionNotice: {
          code: 'MAX_4_REACHED',
          messageZh: '对比栏最多支持并排核对 4 项基础能力资产，请先移除一项后再添加。',
          messageEn: 'Compare dock supports up to 4 capability assets side by side. Remove one item first.',
        },
      });
      return;
    }

    set({
      items: [...current, candidate],
      rejectionNotice: null,
    });
  },

  removeItem(slug) {
    set((state) => {
      const next = state.items.filter((item) => item.slug !== slug);
      return {
        items: next,
        rejectionNotice: null,
        isModalOpen: next.length === 0 ? false : state.isModalOpen,
      };
    });
  },

  setDiffOnlyMode(enabled) {
    set({ diffOnlyMode: enabled });
  },

  setModalOpen(open) {
    set({ isModalOpen: open });
  },

  dismissRejection() {
    set({ rejectionNotice: null });
  },

  clearAll() {
    set({
      items: [],
      isModalOpen: false,
      rejectionNotice: null,
    });
  },
}));

registerAccountScopedReset(() => {
  useCompareDockStore.getState().clearAll();
});
