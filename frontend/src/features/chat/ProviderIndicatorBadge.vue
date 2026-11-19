<script setup lang="ts">
import { computed } from 'vue';
import { getProviderBadgeMeta } from './chatPresentationUtils';

const props = defineProps<{
  provider?: string | null;
  modelName?: string | null;
}>();

const meta = computed(() => getProviderBadgeMeta(props.provider, props.modelName));
</script>

<template>
  <span
    v-if="meta"
    :class="`inline-flex items-center px-2 py-0.5 rounded-full text-[11px] font-bold tracking-tight ${meta.className}`"
  >
    {{ meta.label }}
  </span>
</template>
