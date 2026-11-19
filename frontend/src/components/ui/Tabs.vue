<script setup lang="ts">
import { computed } from 'vue';

export interface TabItem {
  id: string;
  label: string;
  badgeCount?: number;
}

const props = withDefaults(
  defineProps<{
    items: TabItem[];
    modelValue?: string;
    activeId?: string;
    ariaLabel?: string;
  }>(),
  {
    ariaLabel: 'Chuyển đổi tab',
  },
);

const emit = defineEmits<{
  (e: 'update:modelValue', id: string): void;
  (e: 'change', id: string): void;
}>();

const currentActiveId = computed(() => props.modelValue ?? props.activeId ?? '');

const selectTab = (id: string) => {
  emit('update:modelValue', id);
  emit('change', id);
};
</script>

<template>
  <div
    role="tablist"
    :aria-label="ariaLabel"
    class="inline-flex flex-wrap items-center gap-1 p-1.5 rounded-2xl bg-white border border-[#E5E7EB] shadow-2xs"
  >
    <button
      v-for="item in items"
      :key="item.id"
      role="tab"
      type="button"
      :aria-selected="item.id === currentActiveId"
      :class="`min-h-[36px] px-4 py-1.5 rounded-xl text-xs sm:text-sm font-bold tracking-tight transition-all duration-150 focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-[#7C3AED] cursor-pointer ${
        item.id === currentActiveId
          ? 'bg-[#7C3AED] text-white shadow-xs'
          : 'text-[#64748B] hover:text-[#334155] hover:bg-[#F3F4F6]'
      }`"
      @click="selectTab(item.id)"
    >
      <span>{{ item.label }}</span>
      <span
        v-if="item.badgeCount !== undefined"
        :class="`ml-2 px-1.5 py-0.5 rounded-md text-[11px] font-mono font-bold tabular-nums ${
          item.id === currentActiveId ? 'bg-[#6D28D9] text-white' : 'bg-[#EDE9FE] text-[#6D28D9]'
        }`"
      >
        {{ item.badgeCount }}
      </span>
    </button>
  </div>
</template>
