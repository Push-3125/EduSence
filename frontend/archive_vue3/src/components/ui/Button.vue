<script setup lang="ts">
import { computed } from 'vue'
import { Loader2 } from 'lucide-vue-next'

export type ButtonVariant = 'primary' | 'secondary' | 'outline' | 'ghost' | 'danger'
export type ButtonSize = 'sm' | 'md' | 'lg'

interface Props {
  variant?: ButtonVariant
  size?: ButtonSize
  isLoading?: boolean
  disabled?: boolean
  type?: 'button' | 'submit' | 'reset'
  class?: string
}

const props = withDefaults(defineProps<Props>(), {
  variant: 'primary',
  size: 'md',
  isLoading: false,
  disabled: false,
  type: 'button',
  class: '',
})

const emit = defineEmits<{
  (e: 'click', event: MouseEvent): void
}>()

const variantClasses: Record<ButtonVariant, string> = {
  primary:
    'bg-[#7C3AED] text-white hover:bg-[#6D28D9] border border-[#6D28D9]/20 shadow-sm hover:shadow-[#7C3AED]/20',
  secondary:
    'bg-[#EDE9FE] text-[#6D28D9] hover:bg-[#DDD6FE] border border-[#DDD6FE]/80',
  outline:
    'bg-white text-[#334155] border border-[#E5E7EB] hover:bg-[#F8FAFC] hover:border-[#7C3AED]/40 hover:text-[#6D28D9] shadow-2xs',
  ghost:
    'bg-transparent text-[#334155] hover:bg-[#EDE9FE]/50 hover:text-[#6D28D9] border border-transparent',
  danger:
    'bg-[#EF4444] text-white hover:bg-[#DC2626] border border-transparent shadow-sm',
}

const sizeClasses: Record<ButtonSize, string> = {
  sm: 'min-h-[36px] px-3.5 py-1.5 text-xs rounded-xl gap-1.5',
  md: 'min-h-[42px] px-4.5 py-2 text-sm rounded-xl gap-2',
  lg: 'min-h-[48px] px-5.5 py-2.5 text-sm sm:text-base rounded-2xl gap-2.5',
}

const buttonClass = computed(() => {
  return `inline-flex items-center justify-center font-semibold tracking-tight transition-all duration-150 active:scale-[0.985] focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-[#7C3AED] focus-visible:ring-offset-2 disabled:opacity-50 disabled:pointer-events-none cursor-pointer ${variantClasses[props.variant]} ${sizeClasses[props.size]} ${props.class}`
})
</script>

<template>
  <button
    :type="type"
    :disabled="disabled || isLoading"
    :class="buttonClass"
    @click="(e) => emit('click', e)"
  >
    <Loader2 v-if="isLoading" class="w-4 h-4 animate-spin shrink-0" :stroke-width="2.2" aria-hidden="true" />
    <slot name="leftIcon" />
    <slot />
    <slot v-if="!isLoading" name="rightIcon" />
  </button>
</template>
