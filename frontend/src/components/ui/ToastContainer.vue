<script setup lang="ts">
import { computed } from 'vue';
import { CheckCircle2, AlertCircle, AlertTriangle, Info, X } from 'lucide-vue-next';
import { useUIStore, type ToastVariant } from '../../stores/ui';

const uiStore = useUIStore();

const currentToast = computed(() => uiStore.toasts[0] ?? null);
const queuedCount = computed(() => Math.max(0, uiStore.toasts.length - 1));

const iconComponentMap: Record<ToastVariant, unknown> = {
  success: CheckCircle2,
  error: AlertCircle,
  warning: AlertTriangle,
  info: Info,
};

const iconColorMap: Record<ToastVariant, string> = {
  success: 'text-success',
  error: 'text-error',
  warning: 'text-warning',
  info: 'text-info',
};
</script>

<template>
  <Teleport to="body">
    <div
      v-if="currentToast"
      class="fixed bottom-4 right-4 z-70 flex flex-col gap-2.5 max-w-sm w-full pointer-events-none px-4 sm:px-0"
      aria-live="polite"
    >
      <div
        :key="currentToast.id"
        :role="currentToast.variant === 'error' ? 'alert' : 'status'"
        class="pointer-events-auto flex items-start justify-between gap-3 p-4 bg-surface-elevated rounded-2xl border border-border shadow-[var(--elevation-popover)] transition-all animate-in fade-in slide-in-from-bottom-2 motion-reduce:animate-none motion-reduce:transition-none"
      >
        <div class="flex items-start gap-3">
          <component
            :is="iconComponentMap[currentToast.variant]"
            :class="`w-6 h-6 shrink-0 mt-0.5 ${iconColorMap[currentToast.variant]}`"
            :stroke-width="2.2"
            aria-hidden="true"
          />
          <div>
            <div class="flex items-center gap-2 flex-wrap">
              <p class="text-sm font-semibold text-text-primary">{{ currentToast.title }}</p>
              <span
                v-if="queuedCount > 0"
                class="text-[10px] font-mono font-bold px-1.5 py-0.5 rounded-full bg-surface-container text-text-secondary"
              >
                +{{ queuedCount }} chờ
              </span>
            </div>
            <p v-if="currentToast.description" class="text-xs text-text-muted mt-0.5 leading-relaxed">
              {{ currentToast.description }}
            </p>
          </div>
        </div>
        <button
          type="button"
          aria-label="Đóng thông báo"
          class="relative text-text-muted hover:text-text-primary p-1 rounded-lg hover:bg-surface-container focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-primary after:absolute after:-inset-2 sm:after:inset-0 cursor-pointer"
          @click="uiStore.removeToast(currentToast.id)"
        >
          <X class="w-4 h-4" aria-hidden="true" />
        </button>
      </div>
    </div>
  </Teleport>
</template>
