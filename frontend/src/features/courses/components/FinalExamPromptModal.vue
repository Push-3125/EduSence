<script setup lang="ts">
import { Award, Sparkles } from 'lucide-vue-next';
import Button from '../../../components/ui/Button.vue';
import Modal from '../../../components/ui/Modal.vue';

withDefaults(
  defineProps<{
    isOpen: boolean;
    courseName: string;
    completedChapters: number;
    totalChapters: number;
    isLoading?: boolean;
  }>(),
  {
    isLoading: false,
  },
);

const emit = defineEmits<{
  (e: 'create-now'): void;
  (e: 'later'): void;
}>();
</script>

<template>
  <Modal
    :is-open="isOpen"
    title="Hoàn thành toàn bộ tóm tắt môn học"
    max-width-class="max-w-lg"
    @close="emit('later')"
  >
    <div class="space-y-4">
      <div class="flex items-start gap-3.5 p-4 rounded-2xl bg-success-container/60 border border-success-border">
        <Award class="w-7 h-7 text-success shrink-0 mt-0.5" aria-hidden="true" />
        <div class="space-y-1">
          <p class="text-sm font-bold text-on-success-container">
            Bạn đã tóm tắt xong {{ completedChapters }}/{{ totalChapters }} chương của môn {{ courseName }}!
          </p>
          <p class="text-xs text-text-secondary leading-relaxed">
            Bây giờ bạn có thể tạo ngay <strong>Bài tập tổng kết môn</strong> để kiểm tra lại toàn bộ kiến thức. Hệ thống sẽ tái sử dụng các bản tóm tắt chương sẵn có (bao gồm nội dung bạn đã sửa tay) để tiết kiệm token và ưu tiên các phần bạn còn yếu.
          </p>
        </div>
      </div>

      <p class="text-xs text-text-muted">
        Gợi ý này chỉ hiển thị 1 lần duy nhất cho mỗi môn học. Bạn luôn có thể tạo Bài tập tổng kết sau tại mục <strong>Công cụ AI → Luyện tập</strong>.
      </p>
    </div>

    <template #footer>
      <Button variant="outline" size="md" :disabled="isLoading" @click="emit('later')">
        Để sau
      </Button>
      <Button variant="primary" size="md" :is-loading="isLoading" @click="emit('create-now')">
        <template #leftIcon>
          <Sparkles class="w-4 h-4" />
        </template>
        Tạo ngay
      </Button>
    </template>
  </Modal>
</template>
