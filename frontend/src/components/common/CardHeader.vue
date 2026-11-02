<script setup lang="ts">
import AppIcon from './AppIcon.vue'

defineProps<{ icon?: string; title: string; subtitle?: string; headingId?: string }>()
</script>

<template>
  <div class="mb-5 flex flex-wrap items-center justify-between gap-3 border-b border-line pb-4">
    <div class="flex min-w-0 items-center gap-3">
      <AppIcon v-if="icon" :name="icon" :size="24" class="text-primary" />
      <div class="min-w-0">
        <h2 :id="headingId" class="text-xl font-semibold">{{ title }}</h2>
        <p v-if="subtitle" class="text-sm text-ink-2">{{ subtitle }}</p>
      </div>
    </div>
    <div v-if="$slots.default" class="flex flex-wrap items-center gap-2">
      <slot />
    </div>
  </div>
</template>
