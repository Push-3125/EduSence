<script setup lang="ts">
import AppIcon from './AppIcon.vue'

defineProps<{ id: string; label: string; icon: string; hint?: string }>()
</script>

<template>
  <div>
    <div class="flex items-center justify-between gap-2">
      <label class="field-label" :for="id">{{ label }}</label>
      <span v-if="hint" class="mb-2 text-xs text-ink-2">{{ hint }}</span>
    </div>
    <div class="relative [&_input]:pl-12 [&_select]:pl-12">
      <AppIcon :name="icon" class="pointer-events-none absolute top-3.5 left-4 z-10 text-ink-2" />
      <slot />
    </div>
  </div>
</template>
