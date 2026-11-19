<script setup lang="ts">
import Button from './Button.vue';

defineProps<{
  title: string;
  description: string;
  actionLabel?: string;
}>();

const emit = defineEmits<{
  (e: 'action'): void;
}>();
</script>

<template>
  <div class="flex flex-col items-center justify-center text-center p-8 sm:p-12 rounded-2xl bg-surface border border-border shadow-[var(--elevation-card)]">
    <div
      aria-hidden="true"
      class="text-primary-text mb-4 flex items-center justify-center [&>svg]:w-14 [&>svg]:h-14 [&>svg]:stroke-[2]"
    >
      <slot name="icon" />
    </div>
    <h3 class="text-base font-semibold text-text-primary mb-1.5">{{ title }}</h3>
    <p class="text-sm text-text-muted max-w-md mb-6 leading-relaxed">{{ description }}</p>
    <Button v-if="actionLabel" variant="primary" @click="emit('action')">
      {{ actionLabel }}
    </Button>
  </div>
</template>
