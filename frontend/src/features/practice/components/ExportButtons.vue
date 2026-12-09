<script setup lang="ts">
import { ref } from 'vue';
import { ChevronDown, Download, FileSpreadsheet, FileText } from 'lucide-vue-next';
import Button from '../../../components/ui/Button.vue';
import { exportPracticeAttempt } from '../../../api/practice';
import { exportQuestionBank } from '../../../api/questionBanks';
import { useUIStore } from '../../../stores/ui';

const props = withDefaults(
  defineProps<{
    target: 'bank' | 'attempt';
    targetId: string;
    canExportWithAnswers?: boolean;
    compact?: boolean;
    disabled?: boolean;
  }>(),
  {
    canExportWithAnswers: false,
    compact: false,
    disabled: false,
  },
);

const uiStore = useUIStore();
const isMenuOpen = ref(false);
const activeActionKey = ref<string | null>(null);

const triggerExport = async (
  fmt: 'pdf' | 'docx',
  mode: 'questions_only' | 'with_answers' = 'questions_only',
) => {
  if (activeActionKey.value || props.disabled) return;
  const key = `${fmt}:${mode}`;
  activeActionKey.value = key;
  isMenuOpen.value = false;

  try {
    const result =
      props.target === 'attempt'
        ? await exportPracticeAttempt(props.targetId, fmt)
        : await exportQuestionBank(props.targetId, fmt, mode);

    uiStore.addToast({
      title: `Đã xuất tệp ${fmt.toUpperCase()}`,
      description: `Tải xuống thành công "${result.filename}".`,
      variant: 'success',
    });
  } catch (err: unknown) {
    uiStore.addToast({
      title: `Không thể xuất tệp ${fmt.toUpperCase()}`,
      description:
        err instanceof Error && err.message
          ? err.message
          : 'Vui lòng thử lại sau.',
      variant: 'error',
    });
  } finally {
    activeActionKey.value = null;
  }
};
</script>

<template>
  <!-- Attempt Review Mode: 2 direct buttons (PDF & DOCX) -->
  <div v-if="target === 'attempt'" class="inline-flex flex-wrap items-center gap-2">
    <Button
      variant="outline"
      :size="compact ? 'sm' : 'md'"
      :disabled="disabled || Boolean(activeActionKey)"
      :is-loading="activeActionKey === 'pdf:questions_only'"
      @click="triggerExport('pdf')"
    >
      <template #leftIcon>
        <FileText class="w-3.5 h-3.5 text-error" />
      </template>
      Xuất PDF
    </Button>
    <Button
      variant="outline"
      :size="compact ? 'sm' : 'md'"
      :disabled="disabled || Boolean(activeActionKey)"
      :is-loading="activeActionKey === 'docx:questions_only'"
      @click="triggerExport('docx')"
    >
      <template #leftIcon>
        <FileSpreadsheet class="w-3.5 h-3.5 text-primary-text" />
      </template>
      Xuất DOCX
    </Button>
  </div>

  <!-- Question Bank Mode: Dropdown menu with PDF/DOCX × questions_only / with_answers -->
  <div v-else class="relative inline-block">
    <Button
      type="button"
      variant="outline"
      size="sm"
      :disabled="disabled || Boolean(activeActionKey)"
      :is-loading="Boolean(activeActionKey)"
      :aria-expanded="isMenuOpen"
      aria-haspopup="menu"
      @click="isMenuOpen = !isMenuOpen"
    >
      <template #leftIcon>
        <Download class="w-3.5 h-3.5" />
      </template>
      <span>{{ compact ? 'Xuất' : 'Xuất đề' }}</span>
      <ChevronDown class="w-3.5 h-3.5 ml-0.5" aria-hidden="true" />
    </Button>

    <div
      v-if="isMenuOpen"
      class="fixed inset-0 z-30"
      aria-hidden="true"
      @click="isMenuOpen = false"
    />

    <div
      v-if="isMenuOpen"
      role="menu"
      class="absolute right-0 mt-1.5 w-60 rounded-xl border border-border bg-surface shadow-lg py-1.5 z-40 text-xs"
    >
      <p class="px-3 py-1 text-[10px] font-bold uppercase tracking-wider text-text-muted">
        Chỉ đề bài (tự làm)
      </p>
      <button
        type="button"
        role="menuitem"
        class="w-full px-3 py-2 text-left flex items-center gap-2 text-text-primary hover:bg-surface-container-low cursor-pointer"
        @click="triggerExport('pdf', 'questions_only')"
      >
        <FileText class="w-3.5 h-3.5 text-error shrink-0" aria-hidden="true" />
        <span>Tải PDF — Chỉ đề bài</span>
      </button>
      <button
        type="button"
        role="menuitem"
        class="w-full px-3 py-2 text-left flex items-center gap-2 text-text-primary hover:bg-surface-container-low cursor-pointer"
        @click="triggerExport('docx', 'questions_only')"
      >
        <FileSpreadsheet class="w-3.5 h-3.5 text-primary-text shrink-0" aria-hidden="true" />
        <span>Tải DOCX — Chỉ đề bài</span>
      </button>

      <div class="my-1 border-t border-border" />
      <p class="px-3 py-1 text-[10px] font-bold uppercase tracking-wider text-text-muted">
        Kèm đáp án &amp; giải thích
      </p>
      <button
        type="button"
        role="menuitem"
        :disabled="!canExportWithAnswers"
        :title="
          canExportWithAnswers
            ? 'Xuất PDF kèm đáp án chuẩn và nhãn CLO'
            : 'Cần hoàn thành ít nhất 1 lượt làm bài được chấm điểm trước khi xuất kèm đáp án'
        "
        class="w-full px-3 py-2 text-left flex items-center gap-2 text-text-primary hover:bg-surface-container-low cursor-pointer disabled:opacity-45 disabled:cursor-not-allowed"
        @click="triggerExport('pdf', 'with_answers')"
      >
        <FileText class="w-3.5 h-3.5 text-error shrink-0" aria-hidden="true" />
        <span>Tải PDF — Kèm đáp án</span>
      </button>
      <button
        type="button"
        role="menuitem"
        :disabled="!canExportWithAnswers"
        :title="
          canExportWithAnswers
            ? 'Xuất DOCX kèm đáp án chuẩn và nhãn CLO'
            : 'Cần hoàn thành ít nhất 1 lượt làm bài được chấm điểm trước khi xuất kèm đáp án'
        "
        class="w-full px-3 py-2 text-left flex items-center gap-2 text-text-primary hover:bg-surface-container-low cursor-pointer disabled:opacity-45 disabled:cursor-not-allowed"
        @click="triggerExport('docx', 'with_answers')"
      >
        <FileSpreadsheet class="w-3.5 h-3.5 text-primary-text shrink-0" aria-hidden="true" />
        <span>Tải DOCX — Kèm đáp án</span>
      </button>
    </div>
  </div>
</template>
