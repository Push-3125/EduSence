import { defineStore } from 'pinia';
import { ref } from 'vue';

export type ToastVariant = 'success' | 'error' | 'warning' | 'info';

export interface ToastItem {
  id: string;
  title: string;
  description?: string;
  variant: ToastVariant;
}

export interface UpgradePromptPayload {
  title: string;
  message: string;
  limitType?: string | null;
  ctaLabel?: string;
}

let activeToastTimer: ReturnType<typeof setTimeout> | null = null;
let activeToastShownAt = 0;
const TOAST_DURATION_MS = 4000;
const TOAST_FAST_FORWARD_MS = 350;

export const useUIStore = defineStore('ui', () => {
  const isSidebarCollapsed = ref(false);
  const isMobileDrawerOpen = ref(false);
  const toasts = ref<ToastItem[]>([]);
  const upgradePrompt = ref<UpgradePromptPayload | null>(null);

  const scheduleNextToastTimer = (delayMs: number = TOAST_DURATION_MS, resetShownAt = true) => {
    if (activeToastTimer !== null) {
      clearTimeout(activeToastTimer);
      activeToastTimer = null;
    }
    if (toasts.value.length === 0) {
      activeToastShownAt = 0;
      return;
    }
    if (resetShownAt) {
      activeToastShownAt = Date.now();
    }
    const currentId = toasts.value[0].id;
    activeToastTimer = setTimeout(() => {
      activeToastTimer = null;
      removeToast(currentId);
    }, delayMs);
  };

  const toggleSidebar = () => {
    isSidebarCollapsed.value = !isSidebarCollapsed.value;
  };

  const setSidebarCollapsed = (collapsed: boolean) => {
    isSidebarCollapsed.value = collapsed;
  };

  const setMobileDrawerOpen = (open: boolean) => {
    isMobileDrawerOpen.value = open;
  };

  const removeToast = (id: string) => {
    const wasHead = toasts.value[0]?.id === id;
    toasts.value = toasts.value.filter((item) => item.id !== id);
    if (wasHead) {
      scheduleNextToastTimer(TOAST_DURATION_MS, true);
    }
  };

  const addToast = (toast: Omit<ToastItem, 'id'>) => {
    const last = toasts.value[toasts.value.length - 1];
    if (
      last &&
      last.title === toast.title &&
      last.description === toast.description &&
      last.variant === toast.variant
    ) {
      return;
    }

    const id = crypto.randomUUID();
    if (toasts.value.length === 0) {
      toasts.value = [{ ...toast, id }];
      scheduleNextToastTimer(TOAST_DURATION_MS, true);
      return;
    }

    const elapsed = Date.now() - activeToastShownAt;
    if (elapsed >= TOAST_FAST_FORWARD_MS) {
      toasts.value = [{ ...toast, id }];
      scheduleNextToastTimer(TOAST_DURATION_MS, true);
      return;
    }

    const remainingBeforeNext = Math.max(100, TOAST_FAST_FORWARD_MS - elapsed);
    toasts.value = [toasts.value[0], { ...toast, id }];
    scheduleNextToastTimer(remainingBeforeNext, false);
  };

  const showUpgradePrompt = (payload: UpgradePromptPayload) => {
    upgradePrompt.value = payload;
  };

  const closeUpgradePrompt = () => {
    upgradePrompt.value = null;
  };

  return {
    isSidebarCollapsed,
    isMobileDrawerOpen,
    toasts,
    upgradePrompt,
    toggleSidebar,
    setSidebarCollapsed,
    setMobileDrawerOpen,
    addToast,
    removeToast,
    showUpgradePrompt,
    closeUpgradePrompt,
  };
});
