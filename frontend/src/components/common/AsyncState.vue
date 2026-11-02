<script setup lang="ts">
import AppIcon from './AppIcon.vue'

withDefaults(
  defineProps<{
    loading: boolean
    error: string | null
    empty?: boolean
    emptyIcon?: string
    emptyTitle?: string
    emptyHint?: string
    rows?: number
  }>(),
  {
    empty: false,
    emptyIcon: 'inbox',
    emptyTitle: 'Chưa có dữ liệu',
    emptyHint: '',
    rows: 3,
  },
)

defineEmits<{ retry: [] }>()
</script>

<template>
  <div v-if="loading" class="space-y-3" role="status" aria-label="Đang tải dữ liệu">
    <div v-for="row in rows" :key="row" class="h-16 animate-pulse rounded-field bg-muted" />
  </div>

  <div
    v-else-if="error"
    class="flex flex-wrap items-center gap-4 rounded-field bg-danger-soft p-4 text-danger"
    role="alert"
  >
    <AppIcon name="cloud_off" />
    <p class="min-w-0 flex-1 text-sm font-medium">{{ error }}</p>
    <button type="button" class="btn btn-soft" @click="$emit('retry')">
      <AppIcon name="refresh" :size="18" />
      Thử lại
    </button>
  </div>

  <div v-else-if="empty" class="flex flex-col items-center gap-2 px-4 py-10 text-center">
    <span class="flex size-14 items-center justify-center rounded-full bg-primary-soft text-primary">
      <AppIcon :name="emptyIcon" :size="28" />
    </span>
    <p class="mt-2 font-semibold text-ink">{{ emptyTitle }}</p>
    <p v-if="emptyHint" class="max-w-md text-sm text-ink-2">{{ emptyHint }}</p>
    <slot name="empty-action" />
  </div>

  <slot v-else />
</template>
