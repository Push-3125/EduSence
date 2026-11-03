<script setup lang="ts">
import AppIcon from './AppIcon.vue'

defineProps<{ icon?: string; title: string; subtitle?: string; headingId?: string }>()
</script>

<template>
  <div class="mb-4 flex flex-wrap items-center justify-between gap-3 border-b border-line pb-3">
    <div class="flex min-w-0 items-center gap-2.5">
      <AppIcon v-if="icon" :name="icon" :size="20" class="text-primary" />
      <div class="min-w-0">
        <h2 :id="headingId" class="text-base font-semibold tracking-tight text-ink">{{ title }}</h2>
        <p v-if="subtitle" class="text-xs text-ink-2">{{ subtitle }}</p>
      </div>
    </div>
    <div v-if="$slots.default" class="flex flex-wrap items-center gap-2">
      <slot />
    </div>
  </div>
</template>
