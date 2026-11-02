<script setup lang="ts">
import { computed } from 'vue'

import AppIcon from './AppIcon.vue'

const props = defineProps<{ page: number; totalPages: number; summary: string }>()
defineEmits<{ change: [page: number] }>()

const pages = computed(() => {
  const last = Math.max(props.totalPages, 1)
  const wanted = [1, props.page - 1, props.page, props.page + 1, last]
  return [...new Set(wanted)].filter((page) => page >= 1 && page <= last).sort((a, b) => a - b)
})
</script>

<template>
  <nav class="flex flex-wrap items-center justify-between gap-3 p-4" aria-label="Phân trang">
    <p class="text-sm text-ink-2">{{ summary }}</p>
    <div class="flex items-center gap-1">
      <button type="button" class="btn-icon" aria-label="Trang trước" :disabled="page <= 1" @click="$emit('change', page - 1)">
        <AppIcon name="chevron_left" />
      </button>
      <template v-for="(item, index) in pages" :key="item">
        <span v-if="index > 0 && item - (pages[index - 1] ?? 0) > 1" class="px-1 text-ink-2" aria-hidden="true">…</span>
        <button
          type="button"
          class="size-9 cursor-pointer rounded-full text-sm"
          :class="item === page ? 'bg-primary-strong font-semibold text-card' : 'text-ink hover:bg-muted'"
          :aria-current="item === page ? 'page' : undefined"
          :aria-label="`Trang ${item}`"
          @click="$emit('change', item)"
        >
          {{ item }}
        </button>
      </template>
      <button type="button" class="btn-icon" aria-label="Trang sau" :disabled="page >= totalPages" @click="$emit('change', page + 1)">
        <AppIcon name="chevron_right" />
      </button>
    </div>
  </nav>
</template>
