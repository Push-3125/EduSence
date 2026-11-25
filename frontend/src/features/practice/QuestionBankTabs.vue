<script setup lang="ts">
import { computed, ref } from 'vue';
import {
  AlertCircle,
  BookOpen,
  ChevronDown,
  ChevronUp,
  Filter,
  HelpCircle,
  Play,
  RotateCw,
} from 'lucide-vue-next';
import AIMarkdown from '../../components/ui/AIMarkdown.vue';
import Badge from '../../components/ui/Badge.vue';
import Button from '../../components/ui/Button.vue';
import Card from '../../components/ui/Card.vue';
import EmptyState from '../../components/ui/EmptyState.vue';
import Skeleton from '../../components/ui/Skeleton.vue';
import Tabs from '../../components/ui/Tabs.vue';
import type {
  ChapterListItemData,
  DifficultyLevel,
  PracticeQuestionDTO,
  QuestionType,
} from '../../types';
import { useCourseChapters, useCourseQuestionBank } from './composables';

const props = defineProps<{
  courseId: string;
  chapters?: ChapterListItemData[];
  showStartButton?: boolean;
}>();

const emit = defineEmits<{
  (e: 'start-practice-bank', bankId: string): void;
}>();

const DIFFICULTY_META: Record<string, { label: string; variant: 'success' | 'warning' | 'danger' }> = {
  easy: { label: 'Dễ', variant: 'success' },
  medium: { label: 'Trung bình', variant: 'warning' },
  hard: { label: 'Khó', variant: 'danger' },
};

const TAXONOMY_LABELS: Record<string, string> = {
  recognition: 'Nhận biết',
  comprehension: 'Thông hiểu',
  application: 'Vận dụng',
  advanced_application: 'Vận dụng cao',
};

const TAB_LABELS: Record<QuestionType, string> = {
  multiple_choice: 'Trắc nghiệm',
  short_answer: 'Câu hỏi ngắn',
  essay: 'Tự luận',
};

const LETTERS = ['A', 'B', 'C', 'D', 'E', 'F'];

const activeType = ref<QuestionType>('multiple_choice');
const selectedChapterId = ref('');
const selectedDifficulty = ref('');
const expandedIds = ref<Record<string, boolean>>({});

const chaptersFetchCourseId = computed(() => (props.chapters ? undefined : props.courseId));
const { data: chaptersData } = useCourseChapters(chaptersFetchCourseId);
const chapters = computed(() => props.chapters ?? chaptersData.value?.items ?? []);

const queryCourseId = computed(() => props.courseId);
const bankParams = computed(() => ({
  question_type: activeType.value,
  chapter_id: selectedChapterId.value || undefined,
  difficulty: (selectedDifficulty.value || undefined) as DifficultyLevel | undefined,
  limit: 100,
}));

const {
  data: bankData,
  isLoading,
  isError,
  refetch,
} = useCourseQuestionBank(queryCourseId, bankParams);

const counts = computed(
  () =>
    bankData.value?.counts_by_type ?? {
      multiple_choice: 0,
      short_answer: 0,
      essay: 0,
    },
);
const questions = computed(() => bankData.value?.items ?? []);
const hasFilters = computed(() => Boolean(selectedChapterId.value || selectedDifficulty.value));

const toggleExpand = (questionId: string) => {
  expandedIds.value = {
    ...expandedIds.value,
    [questionId]: !expandedIds.value[questionId],
  };
};

const resetFilters = () => {
  selectedChapterId.value = '';
  selectedDifficulty.value = '';
};

const getNormalizedOptions = (question: PracticeQuestionDTO): string[] => {
  if (!Array.isArray(question.options)) return [];
  return question.options.map((opt) => (typeof opt === 'string' ? opt : JSON.stringify(opt)));
};
</script>

<template>
  <div class="space-y-4">
    <div class="flex flex-col lg:flex-row lg:items-center justify-between gap-3">
      <Tabs
        :active-id="activeType"
        aria-label="Ngân hàng câu hỏi theo dạng"
        :items="[
          { id: 'multiple_choice', label: 'Trắc nghiệm', badgeCount: counts.multiple_choice ?? 0 },
          { id: 'short_answer', label: 'Câu hỏi ngắn', badgeCount: counts.short_answer ?? 0 },
          { id: 'essay', label: 'Tự luận', badgeCount: counts.essay ?? 0 },
        ]"
        @change="(id) => { activeType = id as QuestionType; }"
      />

      <div class="flex flex-wrap items-center gap-2">
        <div class="flex items-center gap-1.5 text-xs font-semibold text-text-secondary">
          <Filter class="w-3.5 h-3.5 text-primary-text" aria-hidden="true" />
          <span class="hidden sm:inline">Lọc:</span>
        </div>

        <select
          v-model="selectedChapterId"
          aria-label="Lọc câu hỏi theo chương"
          class="min-h-[38px] max-sm:min-h-[44px] px-3 py-1.5 rounded-lg bg-surface border border-outline text-xs font-medium text-text-primary focus:outline-none focus:ring-2 focus:ring-primary"
        >
          <option value="">Tất cả các chương</option>
          <option v-for="chap in chapters" :key="chap.id" :value="chap.id">
            Chương {{ chap.chapter_index }}: {{ chap.title }}
          </option>
        </select>

        <select
          v-model="selectedDifficulty"
          aria-label="Lọc câu hỏi theo độ khó"
          class="min-h-[38px] max-sm:min-h-[44px] px-3 py-1.5 rounded-lg bg-surface border border-outline text-xs font-medium text-text-primary focus:outline-none focus:ring-2 focus:ring-primary"
        >
          <option value="">Mọi độ khó</option>
          <option value="easy">Dễ</option>
          <option value="medium">Trung bình</option>
          <option value="hard">Khó</option>
        </select>

        <button
          v-if="hasFilters"
          type="button"
          class="min-h-[38px] max-sm:min-h-[44px] px-2.5 text-xs font-semibold text-primary-text hover:underline cursor-pointer"
          @click="resetFilters"
        >
          Đặt lại
        </button>
      </div>
    </div>

    <div v-if="isLoading" class="space-y-3">
      <Skeleton class-name="h-32 w-full" />
      <Skeleton class-name="h-32 w-full" />
    </div>

    <Card v-else-if="isError" class="p-8 text-center space-y-3 border-error-border">
      <AlertCircle class="w-8 h-8 text-error mx-auto" aria-hidden="true" />
      <p class="text-sm font-semibold text-text-primary">
        Không thể tải Ngân hàng câu hỏi của môn học.
      </p>
      <Button variant="outline" size="md" @click="refetch()">
        <template #leftIcon>
          <RotateCw class="w-4 h-4" />
        </template>
        Thử tải lại
      </Button>
    </Card>

    <EmptyState
      v-else-if="questions.length === 0"
      :title="`Chưa có câu hỏi &quot;${TAB_LABELS[activeType]}&quot; nào`"
      :description="
        hasFilters
          ? 'Không có câu hỏi nào khớp với bộ lọc chương/độ khó hiện tại. Hãy thử đặt lại bộ lọc.'
          : `Hãy sinh bộ đề AI mới cho môn học này để hệ thống tự động lưu câu hỏi ${TAB_LABELS[activeType].toLowerCase()} vào ngân hàng.`
      "
      :action-label="hasFilters ? 'Xóa bộ lọc' : undefined"
      @action="resetFilters"
    >
      <template #icon>
        <BookOpen />
      </template>
    </EmptyState>

    <div v-else class="space-y-3">
      <Card
        v-for="(question, idx) in questions"
        :key="question.id"
        class="p-4 sm:p-5 space-y-3 rounded-xl"
      >
        <div class="flex flex-wrap items-center justify-between gap-2">
          <div class="flex flex-wrap items-center gap-1.5">
            <Badge variant="neutral">Câu {{ idx + 1 }}</Badge>
            <Badge :variant="(DIFFICULTY_META[question.difficulty || 'medium'] ?? DIFFICULTY_META.medium).variant">
              {{ (DIFFICULTY_META[question.difficulty || 'medium'] ?? DIFFICULTY_META.medium).label }}
            </Badge>
            <Badge v-if="question.chapter_index" variant="lavender">
              Chương {{ question.chapter_index }}{{ question.chapter_name ? `: ${question.chapter_name}` : '' }}
            </Badge>
            <Badge v-if="question.taxonomy_level" variant="neutral">
              {{ TAXONOMY_LABELS[question.taxonomy_level] || question.taxonomy_level }}
            </Badge>
            <Badge
              v-for="cloCode in question.clo_codes || []"
              :key="`tab-clo-${question.id}-${cloCode}`"
              variant="primary"
            >
              [{{ cloCode }}]
            </Badge>
          </div>

          <Button
            v-if="showStartButton"
            variant="outline"
            size="sm"
            class="max-sm:min-h-[44px]"
            @click="emit('start-practice-bank', question.question_bank_id)"
          >
            <template #leftIcon>
              <Play class="w-3.5 h-3.5" />
            </template>
            Luyện bộ đề này
          </Button>
        </div>

        <div class="text-sm text-text-primary leading-relaxed">
          <AIMarkdown :content="question.content" />
        </div>

        <ul
          v-if="activeType === 'multiple_choice' && getNormalizedOptions(question).length > 0"
          class="space-y-2 pt-1"
        >
          <li
            v-for="(opt, optIdx) in getNormalizedOptions(question)"
            :key="optIdx"
            class="px-3.5 py-2.5 rounded-lg border border-border bg-surface-container-low text-xs sm:text-sm text-text-primary flex items-start gap-2.5"
          >
            <span
              v-if="!/^[A-F][.):\s]/.test(opt.trim())"
              class="font-mono font-bold text-primary-text shrink-0"
            >
              {{ LETTERS[optIdx] || optIdx + 1 }}.
            </span>
            <div class="min-w-0 flex-1">
              <AIMarkdown :content="opt" />
            </div>
          </li>
        </ul>

        <div class="pt-2 border-t border-border flex items-center justify-between gap-2">
          <button
            type="button"
            :aria-expanded="Boolean(expandedIds[question.id])"
            class="inline-flex items-center gap-1.5 min-h-[36px] max-sm:min-h-[44px] px-2 text-xs font-semibold text-primary-text hover:underline cursor-pointer focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-primary rounded-lg"
            @click="toggleExpand(question.id)"
          >
            <HelpCircle class="w-3.5 h-3.5" aria-hidden="true" />
            <span>{{ expandedIds[question.id] ? 'Ẩn chi tiết' : 'Xem thông tin & đáp án' }}</span>
            <ChevronUp v-if="expandedIds[question.id]" class="w-3.5 h-3.5" aria-hidden="true" />
            <ChevronDown v-else class="w-3.5 h-3.5" aria-hidden="true" />
          </button>
        </div>

        <div
          v-if="expandedIds[question.id]"
          class="rounded-xl bg-surface-container-low border border-border p-3.5 space-y-2 text-xs"
        >
          <div v-if="question.correct_answer">
            <span class="font-semibold text-on-success-container block mb-0.5">
              Đáp án tham chiếu:
            </span>
            <div class="text-text-primary">
              <AIMarkdown :content="question.correct_answer" />
            </div>
          </div>

          <div v-if="question.explanation">
            <span class="font-semibold text-text-primary block mb-0.5">
              Giải thích / Gợi ý:
            </span>
            <div class="text-text-secondary">
              <AIMarkdown :content="question.explanation" />
            </div>
          </div>

          <p v-if="!question.correct_answer && !question.explanation" class="text-text-secondary leading-relaxed">
            Đáp án chuẩn và lời giải chi tiết được ẩn khỏi danh sách ngân hàng để đảm bảo tính khách quan khi làm bài, và sẽ hiển thị đầy đủ sau khi bạn nộp bài luyện tập.
          </p>
        </div>
      </Card>
    </div>
  </div>
</template>
