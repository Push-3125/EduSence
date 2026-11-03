<script setup lang="ts">
import AppIcon from './AppIcon.vue'

defineProps<{ id: string; label: string; icon: string; hint?: string; error?: string }>()
</script>

<template>
  <div>
    <div class="flex items-center justify-between gap-2">
      <label class="field-label" :for="id">{{ label }}</label>
      <span v-if="hint" class="mb-1.5 text-xs text-ink-2">{{ hint }}</span>
    </div>
    <div class="relative [&_input]:pl-11 [&_select]:pl-11">
      <AppIcon :name="icon" class="pointer-events-none absolute top-3 left-3.5 z-10 text-ink-2" :size="18" />
      <slot />
    </div>
    <p v-if="error" class="field-error" role="alert">{{ error }}</p>
  </div>
</template>
