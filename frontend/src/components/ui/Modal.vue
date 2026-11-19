<script setup lang="ts">
import { computed, onUnmounted, watch } from 'vue';
import { X } from 'lucide-vue-next';

const props = withDefaults(
  defineProps<{
    isOpen?: boolean;
    modelValue?: boolean;
    title: string;
    maxWidthClass?: string;
  }>(),
  {
    isOpen: undefined,
    modelValue: undefined,
    maxWidthClass: 'max-w-lg',
  },
);

const emit = defineEmits<{
  (e: 'close'): void;
  (e: 'update:modelValue', value: boolean): void;
  (e: 'update:isOpen', value: boolean): void;
}>();

const open = computed(() => Boolean(props.modelValue ?? props.isOpen));

const handleClose = () => {
  emit('close');
  emit('update:modelValue', false);
  emit('update:isOpen', false);
};

let prevHtmlOverflow = '';
let prevBodyOverflow = '';
let isLocked = false;

const handleKeyDown = (event: KeyboardEvent) => {
  if (event.key === 'Escape') {
    handleClose();
  }
};

const lockScroll = () => {
  if (typeof document === 'undefined' || isLocked) return;
  prevHtmlOverflow = document.documentElement.style.overflow;
  prevBodyOverflow = document.body.style.overflow;
  document.documentElement.style.overflow = 'hidden';
  document.body.style.overflow = 'hidden';
  window.addEventListener('keydown', handleKeyDown);
  isLocked = true;
};

const unlockScroll = () => {
  if (typeof document === 'undefined' || !isLocked) return;
  document.documentElement.style.overflow = prevHtmlOverflow;
  document.body.style.overflow = prevBodyOverflow;
  window.removeEventListener('keydown', handleKeyDown);
  isLocked = false;
};

watch(
  open,
  (val) => {
    if (val) {
      lockScroll();
    } else {
      unlockScroll();
    }
  },
  { immediate: true },
);

onUnmounted(() => {
  unlockScroll();
});
</script>

<template>
  <Teleport to="body">
    <div
      v-if="open"
      class="fixed inset-0 z-50 !m-0 flex items-center justify-center p-4 bg-[var(--scrim)] backdrop-blur-md overscroll-contain"
      role="dialog"
      aria-modal="true"
      aria-labelledby="modal-title"
      @click.self="handleClose"
    >
      <div
        :class="`w-full ${maxWidthClass} max-h-[90vh] flex flex-col bg-surface-elevated rounded-2xl border border-border shadow-[var(--elevation-modal)] overflow-hidden`"
      >
        <div class="flex items-start justify-between gap-3 px-6 py-4 border-b border-border shrink-0">
          <h2 id="modal-title" class="text-base sm:text-lg font-semibold text-text-primary leading-snug">
            {{ title }}
          </h2>
          <button
            type="button"
            aria-label="Đóng hộp thoại"
            class="relative w-9 h-9 shrink-0 inline-flex items-center justify-center rounded-lg text-text-muted hover:text-text-primary hover:bg-surface-container focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-primary after:absolute after:-inset-1.5 sm:after:inset-0 cursor-pointer"
            @click="handleClose"
          >
            <X class="w-5 h-5" aria-hidden="true" />
          </button>
        </div>
        <div class="p-6 flex-1 min-h-0 overflow-y-auto overscroll-contain text-text-primary">
          <slot />
        </div>
        <div
          v-if="$slots.footer"
          class="flex items-center justify-end gap-3 px-6 py-3.5 bg-surface-container-low border-t border-border shrink-0"
        >
          <slot name="footer" />
        </div>
      </div>
    </div>
  </Teleport>
</template>
