<script setup lang="ts">
export type BadgeVariant = 'lavender' | 'primary' | 'success' | 'warning' | 'danger' | 'neutral';

withDefaults(
  defineProps<{
    variant?: BadgeVariant;
  }>(),
  {
    variant: 'lavender',
  },
);

const badgeVariantClasses: Record<BadgeVariant, string> = {
  lavender: 'bg-primary-container text-on-primary-container border border-primary-border',
  primary: 'bg-primary text-on-primary border border-primary',
  success: 'bg-success-container text-on-success-container border border-success-border',
  warning: 'bg-warning-container text-on-warning-container border border-warning-border',
  danger: 'bg-error-container text-on-error-container border border-error-border',
  neutral: 'bg-surface-container text-text-secondary border border-border',
};
</script>

<template>
  <span
    :class="`inline-flex items-center gap-1 px-2.5 py-0.5 rounded-full text-[11px] font-bold tracking-tight tabular-nums ${badgeVariantClasses[variant]}`"
  >
    <slot />
  </span>
</template>
