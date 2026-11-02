<script setup lang="ts">
import AppIcon from './AppIcon.vue'

defineProps<{ page: number; totalPages: number; summary: string }>()
defineEmits<{ change: [page: number] }>()
</script>

<template>
  <nav class="flex flex-wrap items-center justify-between gap-3 p-4" aria-label="Phân trang">
    <p class="text-sm text-ink-2">{{ summary }}</p>
    <div class="flex items-center gap-2">
      <button
        type="button"
        class="btn-icon"
        aria-label="Trang trước"
        :disabled="page <= 1"
        @click="$emit('change', page - 1)"
      >
        <AppIcon name="chevron_left" />
      </button>
      <span class="text-sm font-medium" aria-current="page">{{ page }} / {{ totalPages || 1 }}</span>
      <button
        type="button"
        class="btn-icon"
        aria-label="Trang sau"
        :disabled="page >= totalPages"
        @click="$emit('change', page + 1)"
      >
        <AppIcon name="chevron_right" />
      </button>
    </div>
  </nav>
</template>
