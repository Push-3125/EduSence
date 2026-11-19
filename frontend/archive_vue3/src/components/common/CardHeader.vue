<script setup lang="ts">
import AppIcon from './AppIcon.vue'

defineProps<{ icon?: string; title: string; subtitle?: string; headingId?: string }>()
</script>

<template>
  <div class="mb-4 flex flex-wrap items-center justify-between gap-3 border-b-2 border-line pb-3.5">
    <div class="flex min-w-0 items-center gap-3">
      <span
        v-if="icon"
        class="flex size-10 shrink-0 items-center justify-center rounded-2xl bg-primary-soft text-primary-strong"
      >
        <AppIcon :name="icon" :size="20" />
      </span>
      <div class="min-w-0">
        <h2 :id="headingId" class="text-lg font-extrabold tracking-tight text-ink">{{ title }}</h2>
        <p v-if="subtitle" class="text-xs font-medium text-ink-2">{{ subtitle }}</p>
      </div>
    </div>
    <div v-if="$slots.default" class="flex flex-wrap items-center gap-2">
      <slot />
    </div>
  </div>
</template>
