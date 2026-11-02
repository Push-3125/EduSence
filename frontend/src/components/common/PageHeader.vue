<script setup lang="ts">
defineProps<{ title: string; description?: string; eyebrow?: string }>()
</script>

<template>
  <header class="mb-6 flex flex-wrap items-end justify-between gap-4">
    <div class="min-w-0 max-w-3xl">
      <p v-if="eyebrow" class="mb-1 text-xs font-semibold tracking-wide text-primary-strong uppercase">
        {{ eyebrow }}
      </p>
      <h1 class="text-3xl font-bold text-ink">{{ title }}</h1>
      <p v-if="description" class="mt-1.5 text-ink-2">{{ description }}</p>
    </div>
    <div v-if="$slots.actions" class="flex flex-wrap items-center gap-3">
      <slot name="actions" />
    </div>
  </header>
</template>
