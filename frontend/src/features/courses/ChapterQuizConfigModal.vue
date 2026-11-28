<script setup lang="ts">
import { computed, ref, watch } from 'vue';
import { AlertCircle } from 'lucide-vue-next';
import Button from '../../components/ui/Button.vue';
import Modal from '../../components/ui/Modal.vue';
import { validateCustomQuestionConfig, type DifficultyLevel } from '../../types';

export interface ChapterQuizConfigPayload {
  num_multiple_choice: number;
  num_short_answer: number;
  num_essay: number;
  difficulty: DifficultyLevel;
}

const props = defineProps<{
  isOpen: boolean;
  courseId: string;
  chapterId: string;
  chapterIndex: number;
  chapterTitle: string;
}>();

const emit = defineEmits<{
  close: [];
  submit: [payload: ChapterQuizConfigPayload];
}>();

const numMultipleChoice = ref(10);
const numShortAnswer = ref(2);
const numEssay = ref(0);
const difficulty = ref<DifficultyLevel>('medium');

const difficultyOptions: ReadonlyArray<{ value: DifficultyLevel; label: string }> = [
  { value: 'easy', label: 'Dễ' },
  { value: 'medium', label: 'Trung bình' },
  { value: 'hard', label: 'Khó' },
];

watch(
  () => [props.isOpen, props.chapterId] as const,
  ([open]) => {
    if (open) {
      numMultipleChoice.value = 10;
      numShortAnswer.value = 2;
      numEssay.value = 0;
      difficulty.value = 'medium';
    }
  },
);

const totalCustomQuestions = computed(
  () =>
    (Number.isFinite(numMultipleChoice.value) ? numMultipleChoice.value : 0) +
    (Number.isFinite(numShortAnswer.value) ? numShortAnswer.value : 0) +
    (Number.isFinite(numEssay.value) ? numEssay.value : 0),
);

const hasCustomRangeError = computed(
  () =>
    totalCustomQuestions.value < 1 ||
    numMultipleChoice.value < 0 ||
    numMultipleChoice.value > 50 ||
    numShortAnswer.value < 0 ||
    numShortAnswer.value > 20 ||
    numEssay.value < 0 ||
    numEssay.value > 10,
);

const isCustomValid = computed(() =>
  validateCustomQuestionConfig({
    courseId: props.courseId,
    selectedChapterIds: props.chapterId ? [props.chapterId] : [],
    numMultipleChoice: numMultipleChoice.value,
    numShortAnswer: numShortAnswer.value,
    numEssay: numEssay.value,
  }),
);

function setNumericField(field: 'mc' | 'sa' | 'essay', event: Event) {
  const raw = (event.target as HTMLInputElement).value;
  const parsed = raw === '' ? 0 : Math.floor(Number(raw));
  const safeVal = Number.isFinite(parsed) ? Math.max(0, parsed) : 0;
  if (field === 'mc') numMultipleChoice.value = safeVal;
  else if (field === 'sa') numShortAnswer.value = safeVal;
  else numEssay.value = safeVal;
}

function handleSubmit() {
  if (!isCustomValid.value) return;
  emit('submit', {
    num_multiple_choice: numMultipleChoice.value,
    num_short_answer: numShortAnswer.value,
    num_essay: numEssay.value,
    difficulty: difficulty.value,
  });
}
</script>

<template>
  <Modal
    :is-open="isOpen"
    title="Tạo bài tập theo chương"
    max-width-class="max-w-md"
    @close="emit('close')"
  >
    <form class="space-y-4" @submit.prevent="handleSubmit">
      <div class="space-y-1.5">
        <p class="text-[11px] font-bold uppercase tracking-wider text-text-muted">
          CẤU HÌNH ĐỀ TỰ ĐỊNH NGHĨA
        </p>
        <div class="flex items-baseline gap-2">
          <span class="text-3xl font-extrabold text-text-primary tabular-nums">
            {{ Math.max(0, totalCustomQuestions) }}
          </span>
          <span class="text-xs font-semibold text-text-secondary">
            câu · Tự định nghĩa
          </span>
        </div>
      </div>

      <!-- Stacked Bar -->
      <div class="h-2.5 w-full rounded-full overflow-hidden flex bg-surface-container">
        <template v-if="totalCustomQuestions > 0">
          <div
            v-if="numMultipleChoice > 0"
            class="bg-primary h-full transition-all"
            :style="{ width: `${(numMultipleChoice / totalCustomQuestions) * 100}%` }"
          />
          <div
            v-if="numShortAnswer > 0"
            class="bg-emerald-500 h-full transition-all"
            :style="{ width: `${(numShortAnswer / totalCustomQuestions) * 100}%` }"
          />
          <div
            v-if="numEssay > 0"
            class="bg-slate-400 h-full transition-all"
            :style="{ width: `${(numEssay / totalCustomQuestions) * 100}%` }"
          />
        </template>
      </div>

      <!-- 3 Numeric Inputs Aligned with Color Dots -->
      <div class="space-y-2.5">
        <div class="flex items-center justify-between gap-3">
          <label
            for="chapter-custom-mc-count"
            class="inline-flex items-center gap-2 text-xs font-semibold text-text-secondary"
          >
            <span class="w-2.5 h-2.5 rounded-sm bg-primary shrink-0" />
            <span>Trắc nghiệm (0–50)</span>
          </label>
          <input
            id="chapter-custom-mc-count"
            type="number"
            :min="0"
            :max="50"
            :value="numMultipleChoice"
            class="w-20 min-h-[36px] px-2.5 py-1 rounded-lg bg-surface border border-border text-sm font-bold text-right text-text-primary tabular-nums focus:outline-none focus:ring-2 focus:ring-primary/25 focus:border-primary"
            @input="setNumericField('mc', $event)"
          />
        </div>

        <div class="flex items-center justify-between gap-3">
          <label
            for="chapter-custom-sa-count"
            class="inline-flex items-center gap-2 text-xs font-semibold text-text-secondary"
          >
            <span class="w-2.5 h-2.5 rounded-sm bg-emerald-500 shrink-0" />
            <span>Câu hỏi ngắn (0–20)</span>
          </label>
          <input
            id="chapter-custom-sa-count"
            type="number"
            :min="0"
            :max="20"
            :value="numShortAnswer"
            class="w-20 min-h-[36px] px-2.5 py-1 rounded-lg bg-surface border border-border text-sm font-bold text-right text-text-primary tabular-nums focus:outline-none focus:ring-2 focus:ring-primary/25 focus:border-primary"
            @input="setNumericField('sa', $event)"
          />
        </div>

        <div class="flex items-center justify-between gap-3">
          <label
            for="chapter-custom-essay-count"
            class="inline-flex items-center gap-2 text-xs font-semibold text-text-secondary"
          >
            <span class="w-2.5 h-2.5 rounded-sm bg-slate-400 shrink-0" />
            <span>Tự luận (0–10)</span>
          </label>
          <input
            id="chapter-custom-essay-count"
            type="number"
            :min="0"
            :max="10"
            :value="numEssay"
            class="w-20 min-h-[36px] px-2.5 py-1 rounded-lg bg-surface border border-border text-sm font-bold text-right text-text-primary tabular-nums focus:outline-none focus:ring-2 focus:ring-primary/25 focus:border-primary"
            @input="setNumericField('essay', $event)"
          />
        </div>
      </div>

      <p
        v-if="hasCustomRangeError"
        class="text-xs font-medium text-error flex items-center gap-1.5"
      >
        <AlertCircle class="w-3.5 h-3.5 shrink-0" aria-hidden="true" />
        <span>
          {{
            totalCustomQuestions < 1
              ? 'Tổng số câu hỏi của 3 dạng phải đạt tối thiểu 1 câu.'
              : 'Số lượng câu hỏi vượt quá giới hạn cho phép (0–50, 0–20, 0–10).'
          }}
        </span>
      </p>

      <!-- Difficulty & Scope -->
      <div class="border-t border-border pt-3 space-y-2.5">
        <div class="flex items-center justify-between gap-2 text-xs">
          <span class="font-bold text-text-primary shrink-0">Độ khó đề</span>
          <span class="text-text-muted truncate" :title="`Chương ${chapterIndex}: ${chapterTitle}`">
            Phạm vi: Chương {{ chapterIndex }}
          </span>
        </div>
        <div
          role="radiogroup"
          aria-label="Chọn độ khó"
          class="grid grid-cols-3 gap-2"
        >
          <button
            v-for="opt in difficultyOptions"
            :key="opt.value"
            type="button"
            role="radio"
            :aria-checked="difficulty === opt.value"
            :class="[
              'min-h-[36px] px-2.5 py-1.5 rounded-lg border text-xs font-semibold transition-colors cursor-pointer',
              difficulty === opt.value
                ? 'bg-primary text-on-primary border-primary'
                : 'bg-surface text-text-primary border-border hover:bg-surface-container-low',
            ]"
            @click="difficulty = opt.value"
          >
            {{ opt.label }}
          </button>
        </div>
      </div>

      <!-- Footer Actions -->
      <div class="flex items-center justify-end gap-2 pt-2 border-t border-border">
        <Button type="button" variant="outline" size="md" @click="emit('close')">
          Hủy
        </Button>
        <Button
          type="submit"
          variant="primary"
          size="md"
          :disabled="!isCustomValid"
        >
          Sinh đề
        </Button>
      </div>
    </form>
  </Modal>
</template>
