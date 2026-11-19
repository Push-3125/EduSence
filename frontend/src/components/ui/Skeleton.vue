<script setup lang="ts">
withDefaults(
  defineProps<{
    className?: string;
  }>(),
  {
    className: 'h-24 w-full',
  },
);
</script>

<template>
  <div
    aria-busy="true"
    aria-live="polite"
    :class="`animate-pulse motion-reduce:animate-none rounded-xl bg-surface-container dark:bg-surface-elevated ${className}`"
  />
</template>
