<script setup lang="ts">
defineProps<{ label: string; disabled?: boolean }>()

const model = defineModel<boolean>({ required: true })
</script>

<template>
  <label class="relative inline-flex shrink-0" :class="disabled ? 'cursor-not-allowed opacity-60' : 'cursor-pointer'">
    <span class="sr-only">{{ label }}</span>
    <input v-model="model" type="checkbox" class="peer sr-only" :disabled="disabled" />
    <span
      class="h-6 w-11 rounded-full bg-muted-strong transition-colors peer-checked:bg-primary peer-focus-visible:outline-2 peer-focus-visible:outline-offset-2 peer-focus-visible:outline-primary"
    />
    <span class="absolute top-0.5 left-0.5 size-5 rounded-full bg-card shadow transition-transform peer-checked:translate-x-5" />
  </label>
</template>
