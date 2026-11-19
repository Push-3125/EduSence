<script setup lang="ts">
import { computed } from 'vue'

export type BadgeVariant = 'lavender' | 'primary' | 'success' | 'warning' | 'danger' | 'neutral'

interface Props {
  variant?: BadgeVariant
  class?: string
}

const props = withDefaults(defineProps<Props>(), {
  variant: 'lavender',
  class: '',
})

const badgeVariantClasses: Record<BadgeVariant, string> = {
  lavender: 'bg-[#EDE9FE] text-[#6D28D9] border border-[#DDD6FE]',
  primary: 'bg-[#7C3AED] text-white border border-[#6D28D9]',
  success: 'bg-emerald-50 text-emerald-700 border border-emerald-200',
  warning: 'bg-amber-50 text-amber-800 border border-amber-200',
  danger: 'bg-red-50 text-red-700 border border-red-200',
  neutral: 'bg-[#F8FAFC] text-[#334155] border border-[#E5E7EB]',
}

const badgeClass = computed(() => {
  return `inline-flex items-center gap-1 px-2.5 py-0.5 rounded-lg text-[11px] font-bold tracking-tight tabular-nums ${badgeVariantClasses[props.variant]} ${props.class}`
})
</script>

<template>
  <span :class="badgeClass">
    <slot />
  </span>
</template>
