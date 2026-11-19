import { create } from 'zustand';

export type ToastVariant = 'success' | 'error' | 'warning' | 'info';

export interface ToastItem {
  id: string;
  title: string;
  description?: string;
  variant: ToastVariant;
}

interface UIState {
  isSidebarCollapsed: boolean;
  isMobileDrawerOpen: boolean;
  toasts: ToastItem[];
  toggleSidebar: () => void;
  setSidebarCollapsed: (collapsed: boolean) => void;
  setMobileDrawerOpen: (open: boolean) => void;
  addToast: (toast: Omit<ToastItem, 'id'>) => void;
  removeToast: (id: string) => void;
}

let activeToastTimer: ReturnType<typeof setTimeout> | null = null;
let activeToastShownAt = 0;
const TOAST_DURATION_MS = 4000;
const TOAST_FAST_FORWARD_MS = 350;

export const useUIStore = create<UIState>((set, get) => {
  const scheduleNextToastTimer = (delayMs: number = TOAST_DURATION_MS, resetShownAt = true) => {
    if (activeToastTimer !== null) {
      clearTimeout(activeToastTimer);
      activeToastTimer = null;
    }
    const { toasts } = get();
    if (toasts.length === 0) {
      activeToastShownAt = 0;
      return;
    }
    if (resetShownAt) {
      activeToastShownAt = Date.now();
    }
    const currentId = toasts[0].id;
    activeToastTimer = setTimeout(() => {
      activeToastTimer = null;
      get().removeToast(currentId);
    }, delayMs);
  };

  return {
    isSidebarCollapsed: false,
    isMobileDrawerOpen: false,
    toasts: [],

    toggleSidebar: () => set((state) => ({ isSidebarCollapsed: !state.isSidebarCollapsed })),
    setSidebarCollapsed: (collapsed) => set({ isSidebarCollapsed: collapsed }),
    setMobileDrawerOpen: (open) => set({ isMobileDrawerOpen: open }),

    addToast: (toast) => {
      const { toasts } = get();
      const last = toasts[toasts.length - 1];
      if (
        last &&
        last.title === toast.title &&
        last.description === toast.description &&
        last.variant === toast.variant
      ) {
        return;
      }

      const id = crypto.randomUUID();
      if (toasts.length === 0) {
        set({ toasts: [{ ...toast, id }] });
        scheduleNextToastTimer(TOAST_DURATION_MS, true);
        return;
      }

      const elapsed = Date.now() - activeToastShownAt;
      if (elapsed >= TOAST_FAST_FORWARD_MS) {
        set({ toasts: [{ ...toast, id }] });
        scheduleNextToastTimer(TOAST_DURATION_MS, true);
        return;
      }

      const remainingBeforeNext = Math.max(100, TOAST_FAST_FORWARD_MS - elapsed);
      set({ toasts: [toasts[0], { ...toast, id }] });
      scheduleNextToastTimer(remainingBeforeNext, false);
    },

    removeToast: (id) => {
      const wasHead = get().toasts[0]?.id === id;
      set((state) => ({
        toasts: state.toasts.filter((item) => item.id !== id),
      }));
      if (wasHead) {
        scheduleNextToastTimer(TOAST_DURATION_MS, true);
      }
    },
  };
});
