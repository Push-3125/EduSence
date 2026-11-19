<script setup lang="ts">
import { computed } from 'vue'

interface Props {
  hoverable?: boolean
  noPadding?: boolean
  class?: string
}

const props = withDefaults(defineProps<Props>(), {
  hoverable: false,
  noPadding: false,
  class: '',
})

const cardClass = computed(() => {
  return `bg-white rounded-2xl border border-[#E5E7EB] shadow-[0_1px_3px_0_rgba(15,23,42,0.03)] ${
    props.noPadding ? '' : 'p-6'
  } ${
    props.hoverable
      ? 'transition-all duration-200 hover:-translate-y-0.5 hover:border-[#7C3AED]/45 hover:shadow-[0_10px_25px_-5px_rgba(124,58,237,0.08)]'
      : ''
  } ${props.class}`
})
</script>

<template>
  <div :class="cardClass">
    <slot />
  </div>
</template>
