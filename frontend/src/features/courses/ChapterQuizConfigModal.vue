<script setup lang="ts">
import { computed, ref, watch } from 'vue';
import { Sparkles } from 'lucide-vue-next';
import Button from '../../components/ui/Button.vue';
import Modal from '../../components/ui/Modal.vue';
import { sanitizeQuestionCount } from './chapterQuizHelpers';

export interface ChapterQuizConfigSubmitPayload {
  num_multiple_choice: number;
  num_short_answer: number;
  num_essay: number;
  difficulty: 'easy' | 'medium' | 'hard';
}

const props = defineProps<{
  isOpen: boolean;
  chapterIndex: number;
  isLoading?: boolean;
}>();

const emit = defineEmits<{
  (e: 'close'): void;
  (e: 'submit', payload: ChapterQuizConfigSubmitPayload): void;
}>();

const mcqCount = ref(5);
const shortCount = ref(2);
const essayCount = ref(0);
const difficulty = ref<'easy' | 'medium' | 'hard'>('medium');

watch(
  () => props.isOpen,
  (open) => {
    if (open) {
      mcqCount.value = sanitizeQuestionCount(mcqCount.value, 30);
      shortCount.value = sanitizeQuestionCount(shortCount.value, 20);
      essayCount.value = sanitizeQuestionCount(essayCount.value, 10);
    }
  },
);

const normalizedMcq = computed(() => sanitizeQuestionCount(mcqCount.value, 30));
const normalizedShort = computed(() => sanitizeQuestionCount(shortCount.value, 20));
const normalizedEssay = computed(() => sanitizeQuestionCount(essayCount.value, 10));

const totalCount = computed(
  () => normalizedMcq.value + normalizedShort.value + normalizedEssay.value,
);
const isValid = computed(() => totalCount.value >= 1 && totalCount.value <= 30);

const handleSubmit = () => {
  if (!isValid.value || props.isLoading) return;
  mcqCount.value = normalizedMcq.value;
  shortCount.value = normalizedShort.value;
  essayCount.value = normalizedEssay.value;
  emit('submit', {
    num_multiple_choice: normalizedMcq.value,
    num_short_answer: normalizedShort.value,
    num_essay: normalizedEssay.value,
    difficulty: difficulty.value,
  });
};
</script>

<template>
  <Modal
    :is-open="isOpen"
    :title="`Tạo bài tập — Chương ${chapterIndex}`"
    max-width-class="max-w-md"
    @close="emit('close')"
  >
    <div class="space-y-4">
      <p class="text-xs text-text-secondary leading-relaxed">
        Sinh bộ đề mới cho chương này (tối đa 30 câu/lần, tự động lọc câu trùng lặp và giữ nguyên các đề cũ).
      </p>

      <div class="grid grid-cols-3 gap-3">
        <div>
          <label class="block text-xs font-semibold text-text-primary mb-1" for="chapter-q-mcq">
            Trắc nghiệm
          </label>
          <input
            id="chapter-q-mcq"
            v-model.number="mcqCount"
            type="number"
            min="0"
            max="30"
            step="1"
            class="w-full rounded-lg border border-border bg-surface px-3 py-2 text-sm text-text-primary tabular-nums focus:outline-none focus:ring-2 focus:ring-primary"
            @blur="mcqCount = sanitizeQuestionCount(mcqCount, 30)"
          />
        </div>
        <div>
          <label class="block text-xs font-semibold text-text-primary mb-1" for="chapter-q-short">
            Trả lời ngắn
          </label>
          <input
            id="chapter-q-short"
            v-model.number="shortCount"
            type="number"
            min="0"
            max="20"
            step="1"
            class="w-full rounded-lg border border-border bg-surface px-3 py-2 text-sm text-text-primary tabular-nums focus:outline-none focus:ring-2 focus:ring-primary"
            @blur="shortCount = sanitizeQuestionCount(shortCount, 20)"
          />
        </div>
        <div>
          <label class="block text-xs font-semibold text-text-primary mb-1" for="chapter-q-essay">
            Tự luận
          </label>
          <input
            id="chapter-q-essay"
            v-model.number="essayCount"
            type="number"
            min="0"
            max="10"
            step="1"
            class="w-full rounded-lg border border-border bg-surface px-3 py-2 text-sm text-text-primary tabular-nums focus:outline-none focus:ring-2 focus:ring-primary"
            @blur="essayCount = sanitizeQuestionCount(essayCount, 10)"
          />
        </div>
      </div>

      <div>
        <label class="block text-xs font-semibold text-text-primary mb-1" for="chapter-q-diff">
          Độ khó
        </label>
        <select
          id="chapter-q-diff"
          v-model="difficulty"
          class="w-full rounded-lg border border-border bg-surface px-3 py-2 text-sm text-text-primary focus:outline-none focus:ring-2 focus:ring-primary"
        >
          <option value="easy">Cơ bản</option>
          <option value="medium">Trung bình</option>
          <option value="hard">Nâng cao</option>
        </select>
      </div>

      <p class="text-xs font-semibold text-text-secondary">
        Tổng số câu:
        <span :class="!isValid ? 'text-error' : 'text-primary-text'">
          {{ totalCount }} / 30 câu
        </span>
      </p>
    </div>

    <template #footer>
      <Button
        variant="outline"
        size="md"
        :disabled="Boolean(isLoading)"
        @click="emit('close')"
      >
        Hủy
      </Button>
      <Button
        variant="primary"
        size="md"
        :disabled="!isValid"
        :is-loading="Boolean(isLoading)"
        @click="handleSubmit"
      >
        <template #leftIcon>
          <Sparkles class="w-4 h-4" />
        </template>
        Tạo bài tập
      </Button>
    </template>
  </Modal>
</template>
