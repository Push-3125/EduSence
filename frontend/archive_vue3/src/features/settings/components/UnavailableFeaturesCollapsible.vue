<script setup lang="ts">
import AppIcon from '@/components/common/AppIcon.vue'

withDefaults(
  defineProps<{
    title?: string
    subtitle?: string
  }>(),
  {
    title: 'Các tính năng bảo mật & thông báo nâng cao (Sắp ra mắt)',
    subtitle: 'Các tùy chọn dưới đây đang được phát triển phía máy chủ và hiện chưa khả dụng.',
  },
)
</script>

<template>
  <details class="card group mt-6">
    <summary class="flex cursor-pointer list-none items-center justify-between gap-3">
      <div class="flex items-center gap-3">
        <span class="flex size-9 shrink-0 items-center justify-center rounded-field bg-muted text-ink-2">
          <AppIcon name="upcoming" :size="18" />
        </span>
        <div>
          <p class="text-sm font-semibold">{{ title }}</p>
          <p class="text-xs text-ink-2">{{ subtitle }}</p>
        </div>
      </div>
      <span class="chip chip-muted">Chưa khả dụng</span>
    </summary>
    <div class="mt-4 space-y-5 border-t border-line pt-4">
      <slot />
    </div>
  </details>
</template>
