<script setup lang="ts">
withDefaults(defineProps<{ name: string; size?: number; fill?: boolean }>(), {
  size: 20,
  fill: false,
})
</script>

<template>
  <span
    class="material-symbols-outlined shrink-0 select-none"
    :style="{ fontSize: `${size}px`, fontVariationSettings: `'FILL' ${fill ? 1 : 0}` }"
    aria-hidden="true"
    >{{ name }}</span
  >
</template>
