<script setup lang="ts">
import { ChevronLeft, ChevronRight } from 'lucide-vue-next';
import Button from './Button.vue';

const props = defineProps<{
  currentPage: number;
  totalPages: number;
  pageSize?: number;
  totalCount?: number;
}>();

const emit = defineEmits<{
  (e: 'page-change', page: number): void;
  (e: 'update:currentPage', page: number): void;
}>();

const goToPage = (page: number) => {
  emit('page-change', page);
  emit('update:currentPage', page);
};
</script>

<template>
  <div
    v-if="!(totalPages <= 1 && !totalCount)"
    class="flex flex-col sm:flex-row items-center justify-between gap-4 py-3"
  >
    <p v-if="totalCount !== undefined && pageSize !== undefined" class="text-xs text-[#94A3B8]">
      Hiển thị
      <span class="font-medium text-[#334155]">
        {{ Math.min((props.currentPage - 1) * props.pageSize + 1, props.totalCount) }}
      </span>
      -
      <span class="font-medium text-[#334155]">
        {{ Math.min(props.currentPage * props.pageSize, props.totalCount) }}
      </span>
      trong tổng số <span class="font-medium text-[#334155]">{{ props.totalCount }}</span> mục
    </p>

    <div class="flex items-center gap-1.5 ml-auto">
      <Button
        variant="outline"
        size="sm"
        :disabled="currentPage <= 1"
        aria-label="Trang trước"
        @click="goToPage(currentPage - 1)"
      >
        <template #leftIcon>
          <ChevronLeft class="w-4 h-4" />
        </template>
        Trước
      </Button>

      <span class="px-3 py-1 text-xs font-medium text-[#334155] bg-white rounded-xl border border-[#E5E7EB]">
        {{ currentPage }} / {{ Math.max(totalPages, 1) }}
      </span>

      <Button
        variant="outline"
        size="sm"
        :disabled="currentPage >= totalPages"
        aria-label="Trang tiếp"
        @click="goToPage(currentPage + 1)"
      >
        Sau
        <template #rightIcon>
          <ChevronRight class="w-4 h-4" />
        </template>
      </Button>
    </div>
  </div>
</template>
