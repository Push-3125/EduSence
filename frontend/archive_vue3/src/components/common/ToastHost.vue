<script setup lang="ts">
import { useToast } from '@/composables/useToast'
import AppIcon from './AppIcon.vue'

const { toasts, dismiss } = useToast()
</script>

<template>
  <div
    class="fixed right-4 bottom-4 z-50 flex w-88 max-w-[calc(100vw-2rem)] flex-col gap-2.5"
    aria-live="polite"
  >
    <div
      v-for="toast in toasts"
      :key="toast.id"
      class="flex items-start gap-3 rounded-2xl border-2 bg-card p-4 text-sm font-bold shadow-card"
      :class="
        toast.kind === 'error'
          ? 'border-danger/30 text-danger'
          : 'border-primary/30 text-ink'
      "
      :role="toast.kind === 'error' ? 'alert' : 'status'"
    >
      <AppIcon
        :name="toast.kind === 'error' ? 'error' : 'check_circle'"
        :class="toast.kind === 'error' ? 'text-danger' : 'text-success'"
      />
      <p class="min-w-0 flex-1">{{ toast.message }}</p>
      <button
        type="button"
        class="cursor-pointer rounded-full p-1 text-ink-3 hover:bg-muted hover:text-ink"
        aria-label="Đóng thông báo"
        @click="dismiss(toast.id)"
      >
        <AppIcon name="close" :size="18" />
      </button>
    </div>
  </div>
</template>
