<script setup lang="ts">
import { computed } from 'vue'

const props = withDefaults(defineProps<{ value: number; size?: number; label?: string }>(), {
  size: 72,
  label: '',
})

const RADIUS = 42
const circumference = 2 * Math.PI * RADIUS
const percent = computed(() => Math.min(100, Math.max(0, Math.round(props.value))))
const offset = computed(() => circumference * (1 - percent.value / 100))
</script>

<template>
  <div
    class="relative shrink-0"
    :style="{ width: `${size}px`, height: `${size}px` }"
    role="img"
    :aria-label="`${label} ${percent}%`.trim()"
  >
    <svg viewBox="0 0 100 100" class="size-full -rotate-90">
      <circle cx="50" cy="50" :r="RADIUS" fill="none" stroke-width="9" class="stroke-muted-strong" />
      <circle
        cx="50"
        cy="50"
        :r="RADIUS"
        fill="none"
        stroke-width="9"
        stroke-linecap="round"
        class="stroke-primary transition-all"
        :stroke-dasharray="circumference"
        :stroke-dashoffset="offset"
      />
    </svg>
    <span class="absolute inset-0 flex flex-col items-center justify-center text-sm font-semibold text-ink">
      <slot>{{ percent }}%</slot>
    </span>
  </div>
</template>
