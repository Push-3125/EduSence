<script setup lang="ts">
import { computed } from 'vue'

const props = withDefaults(
  defineProps<{ value: number; tone?: 'primary' | 'danger' | 'success'; label?: string }>(),
  { tone: 'primary', label: 'Tiến độ' },
)

const percent = computed(() => Math.min(100, Math.max(0, Math.round(props.value))))
const toneClass = computed(
  () => ({ primary: 'bg-primary', danger: 'bg-danger', success: 'bg-success' })[props.tone],
)
</script>

<template>
  <div
    class="h-2.5 w-full overflow-hidden rounded-full bg-muted-strong"
    role="progressbar"
    :aria-label="label"
    :aria-valuenow="percent"
    aria-valuemin="0"
    aria-valuemax="100"
  >
    <div
      class="h-full rounded-full transition-all duration-300"
      :class="toneClass"
      :style="{ width: `${percent}%` }"
    />
  </div>
</template>
