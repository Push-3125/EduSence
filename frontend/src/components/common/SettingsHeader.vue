<script setup lang="ts">
import AppIcon from './AppIcon.vue'

defineProps<{ crumb: string; title: string; description?: string }>()
</script>

<template>
  <section class="card mb-6 flex flex-wrap items-start justify-between gap-4">
    <div class="min-w-0 flex-1 basis-80">
      <p class="mb-1 flex items-center gap-1 text-xs font-semibold tracking-wider text-ink-2 uppercase">
        Cài đặt tài khoản
        <AppIcon name="chevron_right" :size="14" />
        <span class="text-primary">{{ crumb }}</span>
      </p>
      <h1 class="text-xl font-bold tracking-tight sm:text-2xl">{{ title }}</h1>
      <p v-if="description" class="mt-1 text-sm text-ink-2">{{ description }}</p>
      <slot name="meta" />
    </div>
    <div v-if="$slots.default" class="flex flex-wrap items-center gap-2.5">
      <slot />
    </div>
  </section>
</template>
