<script setup lang="ts">
import { Loader2 } from 'lucide-vue-next';

export type ButtonVariant =
  | 'primary'
  | 'secondary'
  | 'outline'
  | 'ghost'
  | 'danger'
  | 'success'
  | 'warning';
export type ButtonSize = 'sm' | 'md' | 'lg';

withDefaults(
  defineProps<{
    variant?: ButtonVariant;
    size?: ButtonSize;
    isLoading?: boolean;
    disabled?: boolean;
    type?: 'button' | 'submit' | 'reset';
  }>(),
  {
    variant: 'primary',
    size: 'md',
    isLoading: false,
    disabled: false,
    type: 'button',
  },
);

const variantClasses: Record<ButtonVariant, string> = {
  primary:
    'bg-primary text-on-primary hover:bg-primary-hover active:bg-primary-strong border border-transparent shadow-sm hover:shadow-[var(--elevation-primary-hover)]',
  secondary:
    'bg-primary-container text-on-primary-container hover:bg-purple-200 dark:hover:bg-purple-850 border border-primary-border',
  outline:
    'bg-surface text-text-primary border border-outline hover:bg-purple-50 dark:hover:bg-surface-elevated hover:border-primary hover:text-primary-text shadow-2xs',
  ghost:
    'bg-transparent text-text-primary hover:bg-primary-container/60 dark:hover:bg-surface-elevated hover:text-primary-text border border-transparent',
  danger:
    'bg-error text-on-error hover:opacity-90 border border-transparent shadow-sm',
  success:
    'bg-green-600 text-white hover:bg-green-700 active:bg-green-800 border border-transparent shadow-sm',
  warning:
    'bg-yellow-100 text-slate-900 hover:bg-yellow-200 active:bg-yellow-300 border border-yellow-300 font-semibold shadow-sm',
};

const sizeClasses: Record<ButtonSize, string> = {
  sm: 'min-h-[36px] px-3.5 py-1.5 text-xs rounded-lg gap-1.5',
  md: 'min-h-[40px] max-sm:min-h-[44px] px-4.5 py-2 text-sm rounded-lg gap-2',
  lg: 'min-h-[46px] px-5.5 py-2.5 text-sm sm:text-base rounded-xl gap-2.5',
};
</script>

<template>
  <button
    :type="type"
    :disabled="disabled || isLoading"
    :class="`inline-flex items-center justify-center font-medium tracking-tight transition-all duration-150 motion-reduce:transition-none active:scale-[0.985] motion-reduce:active:scale-100 focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-primary focus-visible:ring-offset-2 focus-visible:ring-offset-surface disabled:bg-disabled-bg disabled:text-disabled-on disabled:border-disabled-border disabled:shadow-none disabled:pointer-events-none cursor-pointer ${variantClasses[variant]} ${sizeClasses[size]}`"
  >
    <Loader2
      v-if="isLoading"
      class="w-4 h-4 animate-spin motion-reduce:animate-none shrink-0"
      :stroke-width="2.2"
      aria-hidden="true"
    />
    <span
      v-else-if="$slots.leftIcon"
      class="shrink-0 flex items-center [&>svg]:w-4 [&>svg]:h-4 [&>svg]:stroke-[2.2]"
      aria-hidden="true"
    >
      <slot name="leftIcon" />
    </span>
    <span v-if="$slots.default">
      <slot />
    </span>
    <span
      v-if="!isLoading && $slots.rightIcon"
      class="shrink-0 flex items-center [&>svg]:w-4 [&>svg]:h-4 [&>svg]:stroke-[2.2]"
      aria-hidden="true"
    >
      <slot name="rightIcon" />
    </span>
  </button>
</template>
