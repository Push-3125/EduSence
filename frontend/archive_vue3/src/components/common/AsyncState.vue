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
  <div v-if="loading" class="space-y-3.5" role="status" aria-label="Đang tải dữ liệu">
    <div
      v-for="row in rows"
      :key="row"
      class="h-20 animate-pulse rounded-card border-2 border-line bg-muted"
    />
  </div>

  <div
    v-else-if="error"
    class="flex flex-wrap items-center gap-4 rounded-card border-2 border-danger/30 bg-danger-soft p-5 text-danger"
    role="alert"
  >
    <span class="flex size-11 shrink-0 items-center justify-center rounded-2xl bg-card text-danger">
      <AppIcon name="cloud_off" :size="22" />
    </span>
    <p class="min-w-0 flex-1 text-sm font-bold">{{ error }}</p>
    <button type="button" class="btn btn-soft" @click="$emit('retry')">
      <AppIcon name="refresh" :size="18" />
      Thử lại
    </button>
  </div>

  <div v-else-if="empty" class="card flex flex-col items-center gap-2 px-6 py-12 text-center">
    <span class="flex size-16 items-center justify-center rounded-3xl bg-primary-soft text-primary-strong">
      <AppIcon :name="emptyIcon" :size="30" />
    </span>
    <p class="mt-2 text-lg font-extrabold text-ink">{{ emptyTitle }}</p>
    <p v-if="emptyHint" class="max-w-md text-sm font-medium text-ink-2">{{ emptyHint }}</p>
    <div v-if="$slots['empty-action']" class="mt-3">
      <slot name="empty-action" />
    </div>
  </div>

  <slot v-else />
</template>
