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
    :class="`bg-white rounded-2xl border border-[#E5E7EB] shadow-[0_1px_3px_0_rgba(15,23,42,0.03)] ${
      noPadding ? '' : 'p-6'
    } ${
      hoverable
        ? 'transition-all duration-200 hover:-translate-y-0.5 hover:border-[#7C3AED]/45 hover:shadow-[0_10px_25px_-5px_rgba(124,58,237,0.08)]'
        : ''
    }`"
  >
    <slot />
  </div>
</template>
