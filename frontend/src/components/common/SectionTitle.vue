<script setup lang="ts">
defineProps<{ title: string; note?: string }>()
</script>

<template>
  <div class="mt-8 mb-3 flex flex-wrap items-end justify-between gap-2 first:mt-0">
    <h2 class="border-l-4 border-primary pl-2 text-xl font-semibold">{{ title }}</h2>
    <p v-if="note" class="text-xs text-ink-2">{{ note }}</p>
  </div>
</template>
