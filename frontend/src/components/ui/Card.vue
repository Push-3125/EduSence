<script setup lang="ts">
withDefaults(
  defineProps<{
    hoverable?: boolean;
    noPadding?: boolean;
  }>(),
  {
    hoverable: false,
    noPadding: false,
  },
);
</script>

<template>
  <div
    :class="`bg-surface rounded-2xl border border-border shadow-[var(--elevation-card)] ${
      noPadding ? '' : 'p-6'
    } ${
      hoverable
        ? 'transition-all duration-200 motion-reduce:transition-none hover:-translate-y-0.5 motion-reduce:hover:translate-y-0 hover:border-primary/45 hover:shadow-[var(--elevation-primary-hover)]'
        : ''
    }`"
  >
    <slot />
  </div>
</template>
