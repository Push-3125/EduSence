<script setup lang="ts">
import { computed, onUnmounted, ref, watch } from 'vue';
import { useRouter } from 'vue-router';
import {
  Check,
  Search,
  Sparkles,
  ChevronLeft,
  ChevronRight,
  Trash2,
} from 'lucide-vue-next';
import Card from '../../components/ui/Card.vue';
import Button from '../../components/ui/Button.vue';
import Skeleton from '../../components/ui/Skeleton.vue';
import AIMarkdown from '../../components/ui/AIMarkdown.vue';
import { useUIStore } from '../../stores/ui';
import {
  useCourses,
  useCourseChapters,
  usePersonalQuestionBank,
  useSoftDeletePersonalQuestion,
  useCreateQuizFromPersonalBank,
} from './composables';
import type {
  DifficultyLevel,
  PersonalQuestionBankItemDTO,
  QuestionType,
} from '../../types';

const PAGE_LIMIT = 10;

const formatTypeLabel = (qType: string): string => {
  switch (qType) {
    case 'multiple_choice':
      return 'Trắc nghiệm';
    case 'short_answer':
      return 'Câu hỏi ngắn';
    case 'essay':
      return 'Tự luận';
    default:
      return qType;
  }
};

const getDifficultyDotClass = (diff: string): string => {
  switch (diff) {
    case 'easy':
      return 'bg-success';
    case 'hard':
      return 'bg-error';
    default:
      return 'bg-warning';
  }
};

const getDifficultyTitle = (diff: string): string => {
  switch (diff) {
    case 'easy':
      return 'Dễ';
    case 'hard':
      return 'Khó';
    default:
      return 'Trung bình';
  }
};

const normalizeOptions = (options: unknown[] | null | undefined): string[] => {
  if (!Array.isArray(options)) return [];
  return options.map((opt) => {
    if (typeof opt === 'string') return opt;
    if (opt && typeof opt === 'object') {
      const rec = opt as Record<string, unknown>;
      return String(rec.text ?? rec.label ?? rec.value ?? JSON.stringify(opt));
    }
    return String(opt ?? '');
  });
};

const isOptionCorrect = (
  optionText: string,
  index: number,
  correctAnswer: string | null | undefined,
): boolean => {
  if (!correctAnswer) return false;
  const normalizedCorrect = correctAnswer.trim().toLowerCase();
  const letter = String.fromCharCode(65 + index).toLowerCase();
  const normalizedOption = optionText.trim().toLowerCase();
  if (normalizedCorrect === letter) return true;
  if (normalizedCorrect === normalizedOption) return true;
  if (normalizedOption.startsWith(`${letter}.`) || normalizedOption.startsWith(`${letter})`)) {
    const stripped = normalizedOption.slice(2).trim();
    if (stripped === normalizedCorrect) return true;
  }
  return false;
};

const buildSelectionSummary = (
  selectedIds: string[],
  knownItemsMap: Map<string, PersonalQuestionBankItemDTO>,
): string => {
  if (selectedIds.length === 0) return '';
  let mc = 0;
  let sa = 0;
  let essay = 0;
  for (const id of selectedIds) {
    const item = knownItemsMap.get(id);
    if (!item) continue;
    if (item.question_type === 'multiple_choice') mc += 1;
    else if (item.question_type === 'short_answer') sa += 1;
    else if (item.question_type === 'essay') essay += 1;
  }
  const totalKnown = mc + sa + essay;
  if (totalKnown === selectedIds.length) {
    if (mc === totalKnown) return `cả ${mc} là trắc nghiệm`;
    if (sa === totalKnown) return `cả ${sa} là câu hỏi ngắn`;
    if (essay === totalKnown) return `cả ${essay} là tự luận`;
  }
  const parts: string[] = [];
  if (mc > 0) parts.push(`${mc} Trắc nghiệm`);
  if (sa > 0) parts.push(`${sa} Câu hỏi ngắn`);
  if (essay > 0) parts.push(`${essay} Tự luận`);
  return parts.join(', ') || 'đã sẵn sàng tạo đề';
};

const router = useRouter();
const uiStore = useUIStore();

const questionType = ref<QuestionType | ''>('');
const searchInput = ref('');
const debouncedQuery = ref('');
const courseId = ref('');
const chapterId = ref('');
const difficulty = ref<DifficultyLevel | ''>('');
const page = ref(1);

const selectedIds = ref<string[]>([]);
const knownItemsMap = ref<Map<string, PersonalQuestionBankItemDTO>>(new Map());
const activeId = ref<string | null>(null);
const showAnswer = ref(true);

let debounceTimer: ReturnType<typeof setTimeout> | null = null;
watch(searchInput, (val) => {
  if (debounceTimer !== null) clearTimeout(debounceTimer);
  debounceTimer = setTimeout(() => {
    debouncedQuery.value = val.trim();
    page.value = 1;
  }, 250);
});

onUnmounted(() => {
  if (debounceTimer !== null) clearTimeout(debounceTimer);
});

const { data: coursesData } = useCourses();
const courses = computed(() => coursesData.value?.items || []);

const activeCourseIdForChapters = computed(() => courseId.value || undefined);
const { data: chaptersData } = useCourseChapters(activeCourseIdForChapters);
const chapters = computed(() => chaptersData.value?.items || []);

const bankQueryParams = computed(() => ({
  course_id: courseId.value || undefined,
  chapter_id: chapterId.value || undefined,
  question_type: (questionType.value || undefined) as QuestionType | undefined,
  difficulty: (difficulty.value || undefined) as DifficultyLevel | undefined,
  q: debouncedQuery.value || undefined,
  page: page.value,
  limit: PAGE_LIMIT,
}));

const { data: bankData, isLoading, isError, refetch } = usePersonalQuestionBank(bankQueryParams);

const items = computed(() => bankData.value?.items || []);
const total = computed(() => bankData.value?.total ?? 0);
const counts = computed(
  () =>
    bankData.value?.counts_by_type || {
      all: total.value,
      multiple_choice: 0,
      short_answer: 0,
      essay: 0,
    },
);
const totalPages = computed(() => Math.max(1, Math.ceil(total.value / PAGE_LIMIT)));

watch(
  items,
  (list) => {
    if (list.length > 0) {
      const next = new Map(knownItemsMap.value);
      for (const item of list) {
        next.set(item.id, item);
      }
      knownItemsMap.value = next;
    }

    if (list.length === 0) {
      activeId.value = null;
    } else if (!activeId.value || !list.some((i) => i.id === activeId.value)) {
      activeId.value = list[0].id;
    }
  },
  { immediate: true },
);

const activeIndex = computed(() => items.value.findIndex((i) => i.id === activeId.value));
const activeQuestion = computed(() =>
  activeIndex.value >= 0 ? items.value[activeIndex.value] : items.value[0] || null,
);

const softDeleteMutation = useSoftDeletePersonalQuestion();
const createQuizMutation = useCreateQuizFromPersonalBank();

const isAllPageSelected = computed(
  () => items.value.length > 0 && items.value.every((item) => selectedIds.value.includes(item.id)),
);

const toggleSelectPage = () => {
  const pageIds = items.value.map((i) => i.id);
  if (isAllPageSelected.value) {
    selectedIds.value = selectedIds.value.filter((id) => !pageIds.includes(id));
  } else {
    selectedIds.value = Array.from(new Set([...selectedIds.value, ...pageIds]));
  }
};

const toggleSelectOne = (id: string) => {
  selectedIds.value = selectedIds.value.includes(id)
    ? selectedIds.value.filter((x) => x !== id)
    : [...selectedIds.value, id];
};

const handleSoftDelete = async (questionId: string) => {
  try {
    await softDeleteMutation.mutateAsync(questionId);
    selectedIds.value = selectedIds.value.filter((id) => id !== questionId);
    uiStore.addToast({
      title: 'Đã xóa khỏi ngân hàng của bạn',
      description: 'Câu hỏi đã được ẩn khỏi danh sách cá nhân.',
      variant: 'success',
    });
  } catch (err) {
    uiStore.addToast({
      title: 'Không thể xóa câu hỏi',
      description: err instanceof Error ? err.message : 'Vui lòng thử lại sau.',
      variant: 'error',
    });
  }
};

const handleCreateQuiz = async () => {
  if (selectedIds.value.length === 0) return;
  try {
    const result = await createQuizMutation.mutateAsync({
      question_ids: selectedIds.value,
    });
    uiStore.addToast({
      title: 'Đã tạo đề luyện tập',
      description: `Khởi tạo thành công đề từ ${selectedIds.value.length} câu hỏi đã chọn.`,
      variant: 'success',
    });
    void router.push(`/practice/${result.bank.id}/attempt?attempt_id=${result.attempt_id}`);
  } catch (err) {
    uiStore.addToast({
      title: 'Không thể tạo đề',
      description: err instanceof Error ? err.message : 'Vui lòng thử lại sau.',
      variant: 'error',
    });
  }
};

const startNum = computed(() => (total.value === 0 ? 0 : (page.value - 1) * PAGE_LIMIT + 1));
const endNum = computed(() => Math.min(total.value, page.value * PAGE_LIMIT));
const selectionSummary = computed(() =>
  buildSelectionSummary(selectedIds.value, knownItemsMap.value),
);

const tabs = computed<Array<{ key: QuestionType | ''; label: string; count: number }>>(() => [
  { key: '', label: 'Tất cả', count: counts.value.all ?? total.value },
  { key: 'multiple_choice', label: 'Trắc nghiệm', count: counts.value.multiple_choice ?? 0 },
  { key: 'short_answer', label: 'Câu hỏi ngắn', count: counts.value.short_answer ?? 0 },
  { key: 'essay', label: 'Tự luận', count: counts.value.essay ?? 0 },
]);

const visiblePages = computed(() =>
  Array.from({ length: totalPages.value }, (_, idx) => idx + 1).filter(
    (p) => p === 1 || p === totalPages.value || Math.abs(p - page.value) <= 1,
  ),
);

const activeOptions = computed(() =>
  activeQuestion.value ? normalizeOptions(activeQuestion.value.options) : [],
);
</script>

<template>
  <div class="space-y-5 pb-24">
    <!-- Header -->
    <div class="flex flex-col sm:flex-row sm:items-center sm:justify-between gap-3">
      <div>
        <h1 class="text-2xl font-extrabold text-text-primary tracking-tight">Ngân hàng câu hỏi</h1>
        <p class="text-xs sm:text-sm text-text-secondary mt-0.5">
          Danh sách câu hỏi bạn đã khởi tạo trong quá trình học tập và luyện đề.
        </p>
      </div>

      <Button variant="outline" size="md" class="shrink-0 bg-surface" @click="router.push('/practice')">
        <template #leftIcon>
          <Sparkles class="w-4 h-4 text-primary-text" />
        </template>
        Sinh thêm câu hỏi bằng AI
      </Button>
    </div>

    <!-- 4 Underline Tabs -->
    <div class="border-b border-border flex items-center gap-6 overflow-x-auto">
      <button
        v-for="tab in tabs"
        :key="tab.key || 'all'"
        type="button"
        :class="`pb-2.5 text-xs sm:text-sm font-bold inline-flex items-center gap-2 border-b-2 transition-colors whitespace-nowrap cursor-pointer ${
          questionType === tab.key
            ? 'border-primary text-primary-text'
            : 'border-transparent text-text-secondary hover:text-text-primary'
        }`"
        @click="() => { questionType = tab.key; page = 1; }"
      >
        <span>{{ tab.label }}</span>
        <span
          :class="`px-2 py-0.5 rounded-full text-[11px] font-bold tabular-nums ${
            questionType === tab.key
              ? 'bg-primary-container text-primary-text'
              : 'bg-surface-container text-text-secondary'
          }`"
        >
          {{ tab.count }}
        </span>
      </button>
    </div>

    <!-- 4-column Filter Bar -->
    <div class="grid grid-cols-1 md:grid-cols-12 gap-3">
      <div class="md:col-span-4 relative">
        <Search
          class="w-4 h-4 text-text-muted absolute left-3.5 top-1/2 -translate-y-1/2 pointer-events-none"
          aria-hidden="true"
        />
        <input
          v-model="searchInput"
          type="text"
          placeholder="Tìm nội dung câu hỏi..."
          class="w-full h-[40px] pl-10 pr-3.5 py-2 rounded-xl border border-border bg-surface text-xs font-medium text-text-primary placeholder:text-text-muted focus:outline-none focus:ring-2 focus:ring-primary/20 focus:border-primary"
        />
      </div>

      <div class="md:col-span-3">
        <select
          v-model="courseId"
          aria-label="Lọc theo môn học"
          class="w-full h-[40px] px-3.5 py-2 rounded-xl border border-border bg-surface text-xs font-medium text-text-primary truncate focus:outline-none focus:ring-2 focus:ring-primary/20 focus:border-primary"
          @change="() => { chapterId = ''; page = 1; }"
        >
          <option value="">Môn: Tất cả môn học</option>
          <option v-for="c in courses" :key="c.id" :value="c.id">Môn: {{ c.name }}</option>
        </select>
      </div>

      <div class="md:col-span-3">
        <select
          v-model="chapterId"
          :disabled="!courseId"
          aria-label="Lọc theo chương học"
          class="w-full h-[40px] px-3.5 py-2 rounded-xl border border-border bg-surface text-xs font-medium text-text-primary truncate disabled:bg-surface-container-low disabled:text-text-muted disabled:cursor-not-allowed focus:outline-none focus:ring-2 focus:ring-primary/20 focus:border-primary"
          @change="page = 1"
        >
          <option v-if="!courseId" value="">Chương: chọn môn trước</option>
          <template v-else>
            <option value="">Chương: Tất cả chương</option>
            <option v-for="(ch, idx) in chapters" :key="ch.id" :value="ch.id">
              Chương {{ ch.chapter_index || idx + 1 }}: {{ ch.title }}
            </option>
          </template>
        </select>
      </div>

      <div class="md:col-span-2">
        <select
          v-model="difficulty"
          aria-label="Lọc theo độ khó"
          class="w-full h-[40px] px-3.5 py-2 rounded-xl border border-border bg-surface text-xs font-medium text-text-primary truncate focus:outline-none focus:ring-2 focus:ring-primary/20 focus:border-primary"
          @change="page = 1"
        >
          <option value="">Độ khó: Tất cả</option>
          <option value="easy">Độ khó: Dễ</option>
          <option value="medium">Độ khó: Trung bình</option>
          <option value="hard">Độ khó: Khó</option>
        </select>
      </div>
    </div>

    <!-- Main Content -->
    <div v-if="isLoading" class="grid grid-cols-1 lg:grid-cols-12 gap-6">
      <div class="lg:col-span-8 space-y-3">
        <Skeleton class-name="h-20 rounded-xl" />
        <Skeleton class-name="h-20 rounded-xl" />
        <Skeleton class-name="h-20 rounded-xl" />
      </div>
      <div class="lg:col-span-4">
        <Skeleton class-name="h-96 rounded-2xl" />
      </div>
    </div>

    <Card v-else-if="isError" class="p-8 text-center space-y-3 rounded-2xl border-error-border">
      <p class="text-sm font-semibold text-error">
        Không thể tải Ngân hàng câu hỏi. Vui lòng thử lại.
      </p>
      <Button variant="outline" @click="refetch()">Thử lại</Button>
    </Card>

    <Card v-else-if="items.length === 0" class="p-10 text-center space-y-3 rounded-2xl">
      <p class="text-sm font-bold text-text-primary">Chưa có câu hỏi nào phù hợp với bộ lọc</p>
      <p class="text-xs text-text-secondary max-w-md mx-auto">
        Hãy vào trang Sinh bộ đề luyện tập để tạo câu hỏi mới hoặc xóa bộ lọc hiện tại.
      </p>
      <Button variant="primary" @click="router.push('/practice')">Sinh thêm câu hỏi bằng AI</Button>
    </Card>

    <div v-else class="grid grid-cols-1 lg:grid-cols-12 gap-6 items-start">
      <!-- Left Column (8 cols) -->
      <div class="lg:col-span-8 space-y-3">
        <div class="flex flex-wrap items-center justify-between gap-2 px-1 text-xs text-text-secondary">
          <button
            type="button"
            class="inline-flex items-center gap-2 font-medium text-text-primary cursor-pointer"
            @click="toggleSelectPage"
          >
            <span
              :class="`w-4 h-4 rounded border flex items-center justify-center transition-colors ${
                isAllPageSelected
                  ? 'bg-primary border-primary text-white'
                  : 'bg-surface border-border-strong'
              }`"
            >
              <Check v-if="isAllPageSelected" class="w-3 h-3" :stroke-width="3" />
            </span>
            <span>Chọn tất cả trang này</span>
          </button>

          <div class="flex flex-wrap items-center gap-3 text-[11px]">
            <span class="inline-flex items-center gap-1">
              <span class="w-2 h-2 rounded-full bg-error" />
              Khó
            </span>
            <span class="inline-flex items-center gap-1">
              <span class="w-2 h-2 rounded-full bg-warning" />
              Trung bình
            </span>
            <span class="inline-flex items-center gap-1">
              <span class="w-2 h-2 rounded-full bg-success" />
              Dễ
            </span>
            <span class="text-text-muted">·</span>
            <span class="font-semibold text-text-secondary tabular-nums">
              Hiển thị {{ startNum }}-{{ endNum }} / {{ total }} câu hỏi
            </span>
          </div>
        </div>

        <div class="space-y-2.5">
          <div
            v-for="item in items"
            :key="item.id"
            :class="`rounded-xl border px-4 py-3.5 transition-all flex items-start justify-between gap-3 ${
              selectedIds.includes(item.id)
                ? 'bg-primary-container/45 border-primary-border'
                : 'bg-surface border-border hover:border-primary-border/80'
            } ${activeQuestion?.id === item.id ? 'ring-1 ring-primary border-primary' : ''}`"
          >
            <div class="flex items-start gap-3 min-w-0 flex-1">
              <button
                type="button"
                :aria-label="`Chọn câu hỏi ${item.id}`"
                :aria-pressed="selectedIds.includes(item.id)"
                :class="`mt-0.5 w-4.5 h-4.5 rounded border shrink-0 flex items-center justify-center transition-colors cursor-pointer ${
                  selectedIds.includes(item.id)
                    ? 'bg-primary border-primary text-white'
                    : 'bg-surface border-border-strong hover:border-primary'
                }`"
                @click="toggleSelectOne(item.id)"
              >
                <Check v-if="selectedIds.includes(item.id)" class="w-3 h-3" :stroke-width="3" />
              </button>

              <button
                type="button"
                class="min-w-0 flex-1 space-y-2 text-left cursor-pointer focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-primary rounded-lg"
                @click="activeId = item.id"
              >
                <p class="text-xs sm:text-[13px] font-semibold text-text-primary leading-snug line-clamp-2">
                  {{ item.content }}
                </p>
                <div class="flex flex-wrap items-center gap-1.5">
                  <span class="px-2 py-0.5 rounded-md bg-surface-container text-[11px] font-medium text-text-secondary">
                    {{
                      item.chapter_index
                        ? `Chương ${item.chapter_index}`
                        : item.chapter_name || 'Chưa gán chương'
                    }}
                  </span>
                  <span class="px-2 py-0.5 rounded-md bg-surface-container text-[11px] font-medium text-text-secondary">
                    {{ formatTypeLabel(item.question_type) }}
                  </span>
                  <span
                    v-for="cloCode in item.clo_codes || []"
                    :key="`qb-clo-${item.id}-${cloCode}`"
                    class="px-2 py-0.5 rounded-full bg-primary text-on-primary text-[10px] font-bold"
                  >
                    [{{ cloCode }}]
                  </span>
                </div>
              </button>
            </div>

            <span
              :title="`Độ khó: ${getDifficultyTitle(item.difficulty)}`"
              :class="`w-2.5 h-2.5 rounded-full shrink-0 mt-1.5 ${getDifficultyDotClass(item.difficulty)}`"
            />
          </div>
        </div>

        <!-- Pagination -->
        <div class="flex items-center justify-center gap-1.5 pt-2">
          <button
            type="button"
            :disabled="page <= 1"
            aria-label="Trang trước"
            class="w-8 h-8 rounded-lg border border-border bg-surface text-text-secondary flex items-center justify-center disabled:opacity-40 cursor-pointer disabled:cursor-not-allowed hover:bg-surface-container-low"
            @click="page = Math.max(1, page - 1)"
          >
            <ChevronLeft class="w-4 h-4" />
          </button>

          <template v-for="(p, idx) in visiblePages" :key="p">
            <span v-if="idx > 0 && p - visiblePages[idx - 1] > 1" class="px-1.5 text-xs text-text-muted">
              ...
            </span>
            <button
              type="button"
              :class="`w-8 h-8 rounded-lg text-xs font-bold transition-colors cursor-pointer ${
                p === page
                  ? 'bg-primary text-white shadow-sm'
                  : 'border border-border bg-surface text-text-secondary hover:bg-surface-container-low'
              }`"
              @click="page = p"
            >
              {{ p }}
            </button>
          </template>

          <button
            type="button"
            :disabled="page >= totalPages"
            aria-label="Trang sau"
            class="w-8 h-8 rounded-lg border border-border bg-surface text-text-secondary flex items-center justify-center disabled:opacity-40 cursor-pointer disabled:cursor-not-allowed hover:bg-surface-container-low"
            @click="page = Math.min(totalPages, page + 1)"
          >
            <ChevronRight class="w-4 h-4" />
          </button>
        </div>
      </div>

      <!-- Right Column (4 cols): Question Preview -->
      <div class="lg:col-span-4 lg:sticky lg:top-20">
        <Card v-if="activeQuestion" class="p-5 rounded-2xl border border-border space-y-4">
          <div class="space-y-2.5">
            <p class="text-[11px] font-bold uppercase tracking-wider text-text-muted">
              XEM TRƯỚC CÂU ĐANG CHỌN
            </p>

            <div class="flex flex-wrap items-center gap-1.5">
              <span
                v-if="activeQuestion.course_name"
                class="px-2 py-0.5 rounded-md bg-primary-container/60 text-[11px] font-semibold text-primary-text"
              >
                {{ activeQuestion.course_name }}
              </span>
              <span class="px-2 py-0.5 rounded-md bg-surface-container text-[11px] font-medium text-text-secondary">
                {{
                  activeQuestion.chapter_index
                    ? `Chương ${activeQuestion.chapter_index}`
                    : activeQuestion.chapter_name || 'Chưa gán chương'
                }}
              </span>
              <span class="px-2 py-0.5 rounded-md bg-surface-container text-[11px] font-medium text-text-secondary">
                {{ formatTypeLabel(activeQuestion.question_type) }}
              </span>
              <span
                :title="`Độ khó: ${getDifficultyTitle(activeQuestion.difficulty)}`"
                :class="`w-2.5 h-2.5 rounded-full ml-0.5 ${getDifficultyDotClass(activeQuestion.difficulty)}`"
              />
            </div>
          </div>

          <div class="text-sm font-bold text-text-primary leading-relaxed">
            <AIMarkdown :content="activeQuestion.content" />
          </div>

          <div v-if="activeOptions.length > 0" class="space-y-2">
            <div
              v-for="(opt, idx) in activeOptions"
              :key="idx"
              :class="`rounded-xl border px-3 py-2.5 text-xs flex items-start gap-2.5 transition-colors ${
                showAnswer && isOptionCorrect(opt, idx, activeQuestion.correct_answer)
                  ? 'border-success bg-success-container/60 text-text-primary font-semibold'
                  : 'border-border bg-surface text-text-secondary'
              }`"
            >
              <span
                :class="`w-5 h-5 rounded-md shrink-0 flex items-center justify-center text-[11px] font-bold ${
                  showAnswer && isOptionCorrect(opt, idx, activeQuestion.correct_answer)
                    ? 'bg-success text-white'
                    : 'bg-surface-container text-text-secondary'
                }`"
              >
                {{ String.fromCharCode(65 + idx) }}
              </span>
              <span class="leading-relaxed flex-1">{{ opt.replace(/^[A-Da-d][.)]\s*/, '') }}</span>
              <Check
                v-if="showAnswer && isOptionCorrect(opt, idx, activeQuestion.correct_answer)"
                class="w-4 h-4 text-success shrink-0 mt-0.5"
                :stroke-width="3"
              />
            </div>
          </div>

          <div
            v-if="showAnswer && activeOptions.length === 0 && activeQuestion.correct_answer"
            class="p-3 rounded-xl bg-success-container/50 border border-success-border space-y-1"
          >
            <p class="text-[10px] font-extrabold uppercase tracking-wider text-success">
              ĐÁP ÁN THAM KHẢO
            </p>
            <div class="text-xs text-text-primary leading-relaxed">
              <AIMarkdown :content="activeQuestion.correct_answer" />
            </div>
          </div>

          <div
            v-if="showAnswer && activeQuestion.explanation"
            class="p-3.5 rounded-xl bg-surface-container-low border border-border space-y-1"
          >
            <p class="text-[10px] font-extrabold uppercase tracking-wider text-text-muted">
              GIẢI THÍCH
            </p>
            <div class="text-xs text-text-secondary leading-relaxed">
              <AIMarkdown :content="activeQuestion.explanation" />
            </div>
          </div>

          <div class="flex items-center justify-between pt-1 border-t border-border/60 text-xs">
            <span class="text-text-muted">
              {{ showAnswer ? 'Đáp án đang hiển thị' : 'Đáp án đang ẩn' }}
            </span>
            <button
              type="button"
              class="px-3 py-1.5 rounded-lg border border-border bg-surface text-xs font-semibold text-text-primary hover:bg-surface-container-low cursor-pointer"
              @click="showAnswer = !showAnswer"
            >
              {{ showAnswer ? 'Ẩn đáp án' : 'Hiện đáp án' }}
            </button>
          </div>

          <div class="grid grid-cols-2 gap-2.5">
            <button
              type="button"
              :disabled="activeIndex <= 0"
              class="py-2 px-3 rounded-xl border border-border bg-surface text-xs font-semibold text-text-primary hover:bg-surface-container-low disabled:opacity-40 cursor-pointer disabled:cursor-not-allowed"
              @click="() => { if (activeIndex > 0) activeId = items[activeIndex - 1].id; }"
            >
              ← Câu trước
            </button>
            <button
              type="button"
              :disabled="activeIndex < 0 || activeIndex >= items.length - 1"
              class="py-2 px-3 rounded-xl border border-border bg-surface text-xs font-semibold text-text-primary hover:bg-surface-container-low disabled:opacity-40 cursor-pointer disabled:cursor-not-allowed"
              @click="() => { if (activeIndex >= 0 && activeIndex < items.length - 1) activeId = items[activeIndex + 1].id; }"
            >
              Câu tiếp →
            </button>
          </div>

          <div class="text-center pt-1">
            <button
              type="button"
              :disabled="softDeleteMutation.isPending.value"
              class="inline-flex items-center gap-1.5 text-xs font-semibold text-error underline underline-offset-2 hover:opacity-80 cursor-pointer disabled:opacity-40"
              @click="handleSoftDelete(activeQuestion.id)"
            >
              <Trash2 class="w-3.5 h-3.5" aria-hidden="true" />
              <span>Xóa khỏi ngân hàng của tôi</span>
            </button>
          </div>
        </Card>
      </div>
    </div>

    <!-- Floating Dark Selection Bar -->
    <div
      v-if="selectedIds.length > 0"
      class="fixed bottom-5 left-1/2 -translate-x-1/2 z-40 w-[min(92vw,760px)] rounded-2xl bg-slate-900 text-white px-5 py-3.5 shadow-2xl flex flex-wrap items-center justify-between gap-3"
    >
      <div class="text-xs sm:text-sm">
        <span class="font-extrabold">{{ selectedIds.length }} câu đã chọn</span>
        <span v-if="selectionSummary" class="text-slate-300"> · {{ selectionSummary }}</span>
      </div>

      <div class="flex items-center gap-2.5">
        <button
          type="button"
          class="px-3.5 py-2 rounded-xl border border-slate-600 text-xs font-semibold text-slate-200 hover:bg-slate-800 cursor-pointer"
          @click="selectedIds = []"
        >
          Bỏ chọn
        </button>
        <Button
          variant="primary"
          size="md"
          :is-loading="createQuizMutation.isPending.value"
          @click="handleCreateQuiz"
        >
          Tạo đề từ câu đã chọn
        </Button>
      </div>
    </div>
  </div>
</template>
