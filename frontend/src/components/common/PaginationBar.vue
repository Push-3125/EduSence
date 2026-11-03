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
    <p class="text-sm font-semibold text-ink-2">{{ summary }}</p>
    <div class="flex items-center gap-1.5">
      <button
        type="button"
        class="btn-icon btn-icon-sm"
        aria-label="Trang trước"
        :disabled="page <= 1"
        @click="$emit('change', page - 1)"
      >
        <AppIcon name="chevron_left" :size="18" />
      </button>
      <template v-for="(item, index) in pages" :key="item">
        <span
          v-if="index > 0 && item - (pages[index - 1] ?? 0) > 1"
          class="px-1 font-bold text-ink-2"
          aria-hidden="true"
        >
          …
        </span>
        <button
          type="button"
          class="size-9 cursor-pointer rounded-full text-sm font-extrabold transition-colors"
          :class="
            item === page
              ? 'bg-primary text-on-primary shadow-cta'
              : 'text-ink hover:bg-muted'
          "
          :aria-current="item === page ? 'page' : undefined"
          :aria-label="`Trang ${item}`"
          @click="$emit('change', item)"
        >
          {{ item }}
        </button>
      </template>
      <button
        type="button"
        class="btn-icon btn-icon-sm"
        aria-label="Trang sau"
        :disabled="page >= totalPages"
        @click="$emit('change', page + 1)"
      >
        <AppIcon name="chevron_right" :size="18" />
      </button>
    </div>
  </nav>
</template>
