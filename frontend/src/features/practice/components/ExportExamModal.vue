<script setup lang="ts">
import { computed, ref, watch } from 'vue';
import { Download, FileText, FileCheck, Sparkles } from 'lucide-vue-next';
import Modal from '../../../components/ui/Modal.vue';
import Button from '../../../components/ui/Button.vue';
import Badge from '../../../components/ui/Badge.vue';
import { useUIStore } from '../../../stores/ui';
import { useExportPracticeAttempt, useExportQuestionBank } from '../composables';
import type { ExportFileFormat, QuestionBankExportMode } from '../../../types';

const props = withDefaults(
  defineProps<{
    isOpen: boolean;
    exportKind?: 'bank' | 'attempt';
    targetId?: string | null;
    targetTitle?: string;
    initialMode?: QuestionBankExportMode;
    lockToQuestionsOnly?: boolean;
  }>(),
  {
    exportKind: 'bank',
    targetId: null,
    targetTitle: 'Bài ôn tập EduSense',
    initialMode: 'questions_only',
    lockToQuestionsOnly: false,
  },
);

const emit = defineEmits<{
  (e: 'close'): void;
}>();

const uiStore = useUIStore();
const selectedFormat = ref<ExportFileFormat>('pdf');
const selectedMode = ref<QuestionBankExportMode>(props.initialMode);

watch(
  () => [props.isOpen, props.initialMode, props.lockToQuestionsOnly] as const,
  ([open, initMode, lockedOnly]) => {
    if (open) {
      selectedMode.value = lockedOnly ? 'questions_only' : initMode;
    }
  },
);

const exportBankMutation = useExportQuestionBank();
const exportAttemptMutation = useExportPracticeAttempt();

const isExporting = computed(
  () => exportBankMutation.isPending.value || exportAttemptMutation.isPending.value,
);

const modalHeading = computed(() =>
  props.exportKind === 'attempt'
    ? 'Xuất bản xem lại bài đã làm'
    : 'Xuất bài ôn tập (PDF & DOCX)',
);

const formatOptions: ReadonlyArray<{
  value: ExportFileFormat;
  label: string;
  desc: string;
}> = [
  {
    value: 'pdf',
    label: 'Tài liệu PDF (.pdf)',
    desc: 'Chuẩn in ấn khổ A4, nhúng font tiếng Việt, giữ cố định công thức & bảng biểu.',
  },
  {
    value: 'docx',
    label: 'Microsoft Word (.docx)',
    desc: 'Hỗ trợ chỉnh sửa trực tiếp, công thức toán học OMML gốc và bảng biểu chuẩn.',
  },
];

const modeOptions: ReadonlyArray<{
  value: QuestionBankExportMode;
  label: string;
  desc: string;
}> = [
  {
    value: 'questions_only',
    label: 'Chỉ đề bài (In tự làm)',
    desc: 'Gồm đề bài, khung điền Họ tên/MSSV và dòng kẻ làm bài; ẩn toàn bộ đáp án.',
  },
  {
    value: 'with_answers',
    label: 'Kèm đáp án, lời giải & [CLOx]',
    desc: 'Bao gồm đáp án chuẩn, giải thích chi tiết, nguồn trích dẫn và nhãn chuẩn đầu ra.',
  },
];

const handleExport = async () => {
  if (!props.targetId || isExporting.value) return;

  try {
    if (props.exportKind === 'attempt') {
      const res = await exportAttemptMutation.mutateAsync({
        attemptId: props.targetId,
        format: selectedFormat.value,
      });
      uiStore.addToast({
        title: 'Đã xuất bản xem lại bài làm',
        description: `Tệp "${res.filename}" đã được tải xuống thành công.`,
        variant: 'success',
      });
    } else {
      const res = await exportBankMutation.mutateAsync({
        bankId: props.targetId,
        format: selectedFormat.value,
        mode: props.lockToQuestionsOnly ? 'questions_only' : selectedMode.value,
      });
      uiStore.addToast({
        title: 'Đã xuất bài ôn tập',
        description: `Tệp "${res.filename}" đã được tải xuống thành công.`,
        variant: 'success',
      });
    }
    emit('close');
  } catch (err: unknown) {
    uiStore.addToast({
      title: 'Không thể xuất tệp',
      description:
        err instanceof Error && err.message
          ? err.message
          : 'Đã xảy ra lỗi trong quá trình tạo tệp xuất. Vui lòng thử lại.',
      variant: 'error',
    });
  }
};
</script>

<template>
  <Modal :is-open="isOpen" :title="modalHeading" max-width-class="max-w-xl" @close="emit('close')">
    <div class="space-y-5">
      <!-- Target Summary Banner -->
      <div
        class="p-3.5 rounded-xl bg-surface-container-low border border-border flex items-start justify-between gap-3"
      >
        <div class="min-w-0 space-y-1">
          <span class="text-xs font-semibold text-text-secondary block">
            {{ exportKind === 'attempt' ? 'Lượt làm bài được chọn:' : 'Bộ đề ôn tập được chọn:' }}
          </span>
          <p class="text-sm font-bold text-text-primary break-words">
            {{ targetTitle }}
          </p>
        </div>
        <Badge variant="lavender" class="shrink-0">0 AI Token</Badge>
      </div>

      <!-- Step 1: Format Selector -->
      <div class="space-y-2">
        <span class="text-xs font-bold uppercase tracking-wider text-text-secondary block">
          1. Chọn định dạng tệp xuất
        </span>
        <div
          role="radiogroup"
          aria-label="Chọn định dạng tệp xuất"
          class="grid grid-cols-1 sm:grid-cols-2 gap-2.5"
        >
          <button
            v-for="fmt in formatOptions"
            :key="fmt.value"
            type="button"
            role="radio"
            :aria-checked="selectedFormat === fmt.value"
            :class="[
              'p-3.5 rounded-xl border text-left space-y-1 transition-all cursor-pointer focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-primary',
              selectedFormat === fmt.value
                ? 'bg-primary-container/55 border-primary ring-1 ring-primary text-text-primary'
                : 'bg-surface border-border hover:border-primary-border text-text-primary',
            ]"
            @click="selectedFormat = fmt.value"
          >
            <div class="flex items-center gap-2">
              <FileText class="w-4 h-4 text-primary-text shrink-0" aria-hidden="true" />
              <span class="text-xs sm:text-sm font-bold">{{ fmt.label }}</span>
            </div>
            <p class="text-xs text-text-secondary leading-relaxed">
              {{ fmt.desc }}
            </p>
          </button>
        </div>
      </div>

      <!-- Step 2: Mode Selector (Only for Question Bank Export) -->
      <div v-if="exportKind === 'bank' && !lockToQuestionsOnly" class="space-y-2">
        <span class="text-xs font-bold uppercase tracking-wider text-text-secondary block">
          2. Chọn chế độ nội dung
        </span>
        <div
          role="radiogroup"
          aria-label="Chọn chế độ nội dung xuất"
          class="grid grid-cols-1 sm:grid-cols-2 gap-2.5"
        >
          <button
            v-for="mOpt in modeOptions"
            :key="mOpt.value"
            type="button"
            role="radio"
            :aria-checked="selectedMode === mOpt.value"
            :class="[
              'p-3.5 rounded-xl border text-left space-y-1 transition-all cursor-pointer focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-primary',
              selectedMode === mOpt.value
                ? 'bg-primary-container/55 border-primary ring-1 ring-primary text-text-primary'
                : 'bg-surface border-border hover:border-primary-border text-text-primary',
            ]"
            @click="selectedMode = mOpt.value"
          >
            <div class="flex items-center gap-2">
              <Sparkles
                v-if="mOpt.value === 'with_answers'"
                class="w-4 h-4 text-primary-text shrink-0"
                aria-hidden="true"
              />
              <FileCheck v-else class="w-4 h-4 text-primary-text shrink-0" aria-hidden="true" />
              <span class="text-xs sm:text-sm font-bold">{{ mOpt.label }}</span>
            </div>
            <p class="text-xs text-text-secondary leading-relaxed">
              {{ mOpt.desc }}
            </p>
          </button>
        </div>
      </div>

      <!-- Info note for Attempt Review export -->
      <div
        v-else-if="exportKind === 'attempt'"
        class="p-3.5 rounded-xl bg-primary-container/40 border border-primary-border text-xs text-text-primary leading-relaxed"
      >
        Bản xem lại bao gồm đầy đủ <strong>đề bài</strong>, <strong>bài làm của sinh viên</strong>,
        <strong>điểm số từng câu</strong>, <strong>nhận xét chấm bài từ AI</strong>, đáp án chuẩn,
        nhãn <strong>[CLOx]</strong> và <strong>bảng chấm điểm Rubric tự luận</strong>.
      </div>
    </div>

    <template #footer>
      <Button variant="outline" size="md" :disabled="isExporting" @click="emit('close')">
        Hủy
      </Button>
      <Button
        variant="primary"
        size="md"
        :is-loading="isExporting"
        :disabled="!targetId"
        @click="handleExport"
      >
        <template #leftIcon>
          <Download class="w-4 h-4" />
        </template>
        Tải tệp {{ selectedFormat.toUpperCase() }}
      </Button>
    </template>
  </Modal>
</template>
