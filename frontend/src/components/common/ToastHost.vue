<script setup lang="ts">
import { useToast } from '@/composables/useToast'
import AppIcon from './AppIcon.vue'

const { toasts, dismiss } = useToast()
</script>

<template>
  <div class="fixed right-4 bottom-4 z-50 flex w-80 max-w-[calc(100vw-2rem)] flex-col gap-2" aria-live="polite">
    <div
      v-for="toast in toasts"
      :key="toast.id"
      class="flex items-start gap-3 rounded-field bg-card p-4 text-sm shadow-card"
      :class="toast.kind === 'error' ? 'text-danger' : 'text-ink'"
      :role="toast.kind === 'error' ? 'alert' : 'status'"
    >
      <AppIcon :name="toast.kind === 'error' ? 'error' : 'check_circle'" />
      <p class="min-w-0 flex-1">{{ toast.message }}</p>
      <button type="button" class="cursor-pointer" aria-label="Đóng thông báo" @click="dismiss(toast.id)">
        <AppIcon name="close" :size="18" />
      </button>
    </div>
  </div>
</template>
