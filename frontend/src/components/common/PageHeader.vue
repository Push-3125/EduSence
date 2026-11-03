<script setup lang="ts">
defineProps<{ title: string; description?: string; eyebrow?: string }>()
</script>

<template>
  <header class="mb-6 flex flex-wrap items-start justify-between gap-4">
    <div class="min-w-0 max-w-3xl">
      <p v-if="eyebrow" class="mb-1 text-xs font-semibold tracking-wider text-primary-strong uppercase">
        {{ eyebrow }}
      </p>
      <h1 class="text-xl font-bold tracking-tight text-ink sm:text-2xl">{{ title }}</h1>
      <p v-if="description" class="mt-1 text-sm text-ink-2">{{ description }}</p>
      <slot name="meta" />
    </div>
    <div v-if="$slots.actions || $slots.default" class="flex flex-wrap items-center gap-2.5">
      <slot name="actions" />
      <slot />
    </div>
  </header>
</template>
