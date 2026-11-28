<script setup lang="ts">
import { computed, ref, watch } from 'vue';
import { useRoute, useRouter } from 'vue-router';
import {
  Play,
  Layers,
  Award,
  CheckCircle2,
  Info,
  AlertCircle,
  Check,
  Lock,
  Download,
} from 'lucide-vue-next';
import { exportQuestionBank } from '../../api/questionBanks';
import Card from '../../components/ui/Card.vue';
import Button from '../../components/ui/Button.vue';
import Badge from '../../components/ui/Badge.vue';
import Skeleton from '../../components/ui/Skeleton.vue';
import Modal from '../../components/ui/Modal.vue';
import { useUIStore } from '../../stores/ui';
import {
  useQuestionBanks,
  usePracticeAttempts,
  useGenerateCustomQuestions,
  useGenerateCourseQuestions,
  useCourses,
  useCourseChapters,
  useStartAttempt,
} from './composables';
import { getCompletedBankIds, getExamUnlockStatus } from './examUnlockUtils';
import { formatBankDisplayTitle, getBankPracticeState } from './draftStorage';
import { EDUSENSE_3D_ASSETS } from '../../components/ui/edusenseAssets';
import {
  DEFAULT_QUESTION_BANK_FALLBACK_MESSAGE,
  SYSTEM_PRESET_MATRICES,
  shouldShowMode2ChapterScope,
  validateCustomQuestionConfig,
  type BackendQuizPreset,
  type DifficultyLevel,
  type PracticeQuestionBankDTO,
} from '../../types';

type GeneratorMode = 'custom' | 'preset';
type BankFilterKey = 'all' | 'chapter_review' | 'midterm' | 'final' | 'custom';

const router = useRouter();
const route = useRoute();
const uiStore = useUIStore();

const initialCourseParam =
  typeof route.query.course_id === 'string' ? route.query.course_id : '';
const isWeaknessReviewMode = computed(() => route.query.mode === 'weakness_70_30');
const initialChapterIdsParam =
  typeof route.query.chapter_ids === 'string'
    ? route.query.chapter_ids.split(',').map((s) => s.trim()).filter(Boolean)
    : [];
const initialModeParam: GeneratorMode =
  route.query.mode === 'preset' ? 'preset' : 'custom';

// 2 independent generator modes
const generatorMode = ref<GeneratorMode>(initialModeParam);
const selectedCourseId = ref<string>(initialCourseParam);

// Mode 1 (Custom) state
const selectedChapterIds = ref<string[]>(initialChapterIdsParam);
const numMultipleChoice = ref<number>(10);
const numShortAnswer = ref<number>(2);
const numEssay = ref<number>(0);
const difficulty = ref<DifficultyLevel>(isWeaknessReviewMode.value ? 'easy' : 'medium');
const exportingBankKey = ref<string | null>(null);

const handleExportBank = async (
  bankId: string,
  mode: 'questions_only' | 'with_answers' = 'questions_only'
) => {
  const key = `${bankId}:${mode}`;
  if (exportingBankKey.value) return;
  exportingBankKey.value = key;
  try {
    await exportQuestionBank(bankId, mode);
    uiStore.addToast({
      title:
        mode === 'with_answers'
          ? 'Đã xuất bộ đề có đáp án (DOCX)'
          : 'Đã xuất đề bài (DOCX)',
      description:
        mode === 'with_answers'
          ? 'Đã tải xuống bộ đề kèm đáp án và lời giải thích dạng Word (DOCX).'
          : 'Đã tải xuống đề bài (không kèm đáp án) dạng Word (DOCX) để bạn tự luyện.',
      variant: 'success',
    });
  } catch (err: unknown) {
    uiStore.addToast({
      title: 'Xuất bộ đề thất bại',
      description: err instanceof Error ? err.message : 'Không thể xuất tệp bộ đề.',
      variant: 'error',
    });
  } finally {
    exportingBankKey.value = null;
  }
};

// Mode 2 (Preset 4-step) state
const preset = ref<BackendQuizPreset>('chapter_review');
const presetChapterId = ref<string>('');

// Fallback status, created bank modal & bank list filter
const fallbackNotice = ref<string | null>(null);
const createdBank = ref<PracticeQuestionBankDTO | null>(null);
const regeneratingBankId = ref<string | null>(null);
const bankFilter = ref<BankFilterKey>('all');

// Queries & Mutations
const {
  data: banksData,
  isLoading: isLoadingBanks,
  isError: isBanksError,
  refetch: refetchBanks,
} = useQuestionBanks();

const banks = computed(() =>
  (banksData.value?.data || []).filter((b) => {
    const isActive = !b.status || b.status.toUpperCase() === 'ACTIVE';
    const qCount = b.question_count ?? b.questions?.length ?? 0;
    return isActive && qCount > 0;
  })
);

const { data: attemptsData, isLoading: isLoadingAttempts } = usePracticeAttempts();
const attempts = computed(() => attemptsData.value?.data || []);

const { data: coursesData } = useCourses();
const courses = computed(() => coursesData.value?.items || []);

// Default selectedCourseId when courses load
watch(
  courses,
  (list) => {
    if (!selectedCourseId.value && list.length > 0) {
      selectedCourseId.value = list[0].id;
    }
  },
  { immediate: true }
);

const { data: courseChaptersData, isLoading: isLoadingCourseChapters } =
  useCourseChapters(() => selectedCourseId.value || undefined);
const courseChapters = computed(() => courseChaptersData.value?.items || []);

// Reset selected chapters and preset chapter when switching courses
watch(selectedCourseId, () => {
  selectedChapterIds.value = [];
  presetChapterId.value = '';
});

const handleToggleChapter = (chapterId: string) => {
  if (selectedChapterIds.value.includes(chapterId)) {
    selectedChapterIds.value = selectedChapterIds.value.filter((id) => id !== chapterId);
  } else {
    selectedChapterIds.value = [...selectedChapterIds.value, chapterId];
  }
};

const generateCustomMutation = useGenerateCustomQuestions();
const generateCourseMutation = useGenerateCourseQuestions();
const startAttemptMutation = useStartAttempt();

const totalCustomQuestions = computed(
  () =>
    (Number.isFinite(numMultipleChoice.value) ? numMultipleChoice.value : 0) +
    (Number.isFinite(numShortAnswer.value) ? numShortAnswer.value : 0) +
    (Number.isFinite(numEssay.value) ? numEssay.value : 0)
);

const isCustomValid = computed(() =>
  validateCustomQuestionConfig({
    courseId: selectedCourseId.value,
    selectedChapterIds: selectedChapterIds.value,
    numMultipleChoice: numMultipleChoice.value,
    numShortAnswer: numShortAnswer.value,
    numEssay: numEssay.value,
  })
);

const hasCustomRangeError = computed(
  () =>
    totalCustomQuestions.value < 1 ||
    numMultipleChoice.value < 0 ||
    numMultipleChoice.value > 50 ||
    numShortAnswer.value < 0 ||
    numShortAnswer.value > 20 ||
    numEssay.value < 0 ||
    numEssay.value > 10
);

const activePresetMatrix = computed(() => SYSTEM_PRESET_MATRICES[preset.value]);

const difficultyOptions: ReadonlyArray<{ value: DifficultyLevel; label: string }> = [
  { value: 'easy', label: 'Dễ' },
  { value: 'medium', label: 'Trung bình' },
  { value: 'hard', label: 'Khó' },
];

const presetKeys: ReadonlyArray<BackendQuizPreset> = [
  'chapter_review',
  'midterm',
  'final',
];

const setNumericField = (
  field: 'mc' | 'sa' | 'essay',
  event: Event
) => {
  const input = event.target as HTMLInputElement;
  const val = input.value === '' ? 0 : Number(input.value);
  const safeVal = Number.isNaN(val) ? 0 : val;
  if (field === 'mc') numMultipleChoice.value = safeVal;
  else if (field === 'sa') numShortAnswer.value = safeVal;
  else numEssay.value = safeVal;
};

const handleStartPractice = async (bankId: string) => {
  const state = getBankPracticeState(attempts.value, bankId);
  if (state.status === 'continue' && state.inProgressAttempt) {
    router.push(`/practice/${bankId}/attempt?attempt_id=${state.inProgressAttempt.id}`);
    return;
  }
  if (state.status === 'completed' && state.latestGradedAttempt) {
    router.push(`/practice/${bankId}/attempt?attempt_id=${state.latestGradedAttempt.id}`);
    return;
  }
  if (state.latestGradingAttempt) {
    router.push(`/practice/${bankId}/attempt?attempt_id=${state.latestGradingAttempt.id}`);
    return;
  }

  try {
    const res = await startAttemptMutation.mutateAsync({ bankId, resume: true });
    uiStore.addToast({
      title: 'Bắt đầu làm bài thi',
      description: 'Lượt làm bài đã được khởi tạo. Chúc bạn làm bài tốt!',
      variant: 'success',
    });
    router.push(`/practice/${bankId}/attempt?attempt_id=${res.attempt_id}`);
  } catch (err) {
    uiStore.addToast({
      title: 'Lỗi bắt đầu bài thi',
      description:
        err instanceof Error ? err.message : 'Không thể bắt đầu lượt làm bài.',
      variant: 'error',
    });
  }
};

const handleBankCreated = (newBank: PracticeQuestionBankDTO) => {
  createdBank.value = newBank;
  if (newBank.is_fallback) {
    const msg =
      newBank.fallback_message || DEFAULT_QUESTION_BANK_FALLBACK_MESSAGE;
    fallbackNotice.value = msg;
  } else {
    fallbackNotice.value = null;
    uiStore.addToast({
      title: 'Sinh đề thi thành công',
      description: `Đã tạo bộ đề "${newBank.name}".`,
      variant: 'success',
    });
  }
};

const handleGenerateCustom = async () => {
  if (!selectedCourseId.value) {
    uiStore.addToast({
      title: 'Chưa chọn môn học',
      description: 'Vui lòng chọn môn học trước khi sinh đề.',
      variant: 'warning',
    });
    return;
  }
  if (selectedChapterIds.value.length === 0) {
    uiStore.addToast({
      title: 'Chưa chọn chương học',
      description: 'Vui lòng chọn ít nhất 1 chương học.',
      variant: 'warning',
    });
    return;
  }
  if (!isCustomValid.value) {
    uiStore.addToast({
      title: 'Cấu hình câu hỏi không hợp lệ',
      description:
        'Tổng số câu hỏi phải từ 1 trở lên và không vượt quá giới hạn từng dạng.',
      variant: 'warning',
    });
    return;
  }

  try {
    const newBank = await generateCustomMutation.mutateAsync({
      course_id: selectedCourseId.value,
      chapter_ids: selectedChapterIds.value,
      num_multiple_choice: numMultipleChoice.value,
      num_short_answer: numShortAnswer.value,
      num_essay: numEssay.value,
      difficulty: difficulty.value,
      ...(regeneratingBankId.value ? { quiz_set_id: regeneratingBankId.value } : {}),
    });
    regeneratingBankId.value = null;
    handleBankCreated(newBank);
  } catch (err) {
    uiStore.addToast({
      title: 'Không thể tạo bộ đề',
      description: err instanceof Error ? err.message : 'Vui lòng thử lại sau.',
      variant: 'error',
    });
  }
};

const handleGeneratePreset = async () => {
  if (!selectedCourseId.value) {
    uiStore.addToast({
      title: 'Chưa chọn môn học',
      description: 'Vui lòng chọn môn học.',
      variant: 'warning',
    });
    return;
  }

  const chosenChapter =
    preset.value === 'chapter_review' && presetChapterId.value
      ? courseChapters.value.find((c) => c.id === presetChapterId.value)
      : undefined;

  try {
    const newBank = await generateCourseMutation.mutateAsync({
      courseId: selectedCourseId.value,
      payload: {
        preset: preset.value,
        chapter_id: chosenChapter?.id ?? null,
        chapter_index: chosenChapter?.chapter_index ?? null,
        chapter_name: chosenChapter?.title ?? null,
        ...(regeneratingBankId.value ? { quiz_set_id: regeneratingBankId.value } : {}),
      },
    });
    regeneratingBankId.value = null;
    handleBankCreated(newBank);
  } catch (err) {
    uiStore.addToast({
      title: 'Không thể tạo bộ đề',
      description: err instanceof Error ? err.message : 'Vui lòng thử lại sau.',
      variant: 'error',
    });
  }
};

const totalAttempts = computed(() => attempts.value.length);
const completedAttempts = computed(() =>
  attempts.value.filter((a) => a.graded_at || a.status === 'graded')
);
const avgScore = computed(() => {
  if (completedAttempts.value.length === 0) return '0.0';
  const sum = completedAttempts.value.reduce((acc, a) => {
    const raw = a.total_score || 0;
    const max = a.max_score || 10;
    const normalized = max > 0 && max !== 10 ? (raw / max) * 10 : raw;
    return acc + normalized;
  }, 0);
  return (sum / completedAttempts.value.length).toFixed(1);
});

const getBankCategory = (bank: PracticeQuestionBankDTO) => {
  if (bank.preset_type === 'chapter_review') return 'chapter_review' as const;
  if (bank.preset_type === 'midterm') return 'midterm' as const;
  if (bank.preset_type === 'final' && bank.bank_type !== 'consolidated') {
    return 'final' as const;
  }
  return 'custom' as const;
};

const courseNameById = computed(
  () => new Map(courses.value.map((c) => [c.id, c.name]))
);

const completedBankIds = computed(() => getCompletedBankIds(attempts.value));

const filterPills = computed(() => {
  const counts = {
    all: banks.value.length,
    chapter_review: banks.value.filter((b) => getBankCategory(b) === 'chapter_review').length,
    midterm: banks.value.filter((b) => getBankCategory(b) === 'midterm').length,
    final: banks.value.filter((b) => getBankCategory(b) === 'final').length,
    custom: banks.value.filter((b) => getBankCategory(b) === 'custom').length,
  };

  const pills: Array<{
    key: BankFilterKey;
    label: string;
    count: number;
    hideIfZero?: boolean;
  }> = [
    { key: 'all', label: 'Tất cả', count: counts.all },
    { key: 'chapter_review', label: 'Ôn tập chương', count: counts.chapter_review },
    { key: 'midterm', label: 'Giữa kỳ', count: counts.midterm },
    { key: 'final', label: 'Cuối kỳ', count: counts.final },
    { key: 'custom', label: 'Tự định nghĩa', count: counts.custom, hideIfZero: true },
  ];

  return pills.filter((p) => !p.hideIfZero || p.count > 0);
});

const filteredBankRows = computed(() => {
  const list =
    bankFilter.value === 'all'
      ? banks.value
      : banks.value.filter((b) => getBankCategory(b) === bankFilter.value);

  const rows = list.map((bank) => {
    const category = getBankCategory(bank);
    const questions = bank.questions || [];
    const qCount = bank.question_count ?? questions.length;
    const mcCount = questions.filter((q) => q.question_type === 'multiple_choice').length;
    const saCount = questions.filter((q) => q.question_type === 'short_answer').length;
    const essayCount = questions.filter((q) => q.question_type === 'essay').length;
    const breakdownParts: string[] = [];
    if (mcCount > 0) breakdownParts.push('Trắc nghiệm');
    if (saCount > 0) breakdownParts.push('Câu hỏi ngắn');
    if (essayCount > 0) breakdownParts.push('Tự luận');
    const breakdownText =
      breakdownParts.join(' · ') ||
      bank.description ||
      'Bộ đề luyện tập theo cấu trúc EduSense';

    const courseTitle =
      (bank.course_id ? courseNameById.value.get(bank.course_id) : undefined) ||
      bank.chapter_name ||
      'Ôn tập tổng hợp';

    const badgeMeta =
      category === 'midterm'
        ? {
            label: 'Giữa kỳ',
            cls: 'bg-warning-container text-on-warning-container border border-warning-border',
          }
        : category === 'final'
          ? {
              label: 'Cuối kỳ',
              cls: 'bg-success-container text-success border border-success-border',
            }
          : category === 'chapter_review'
            ? {
                label: 'Ôn tập chương',
                cls: 'bg-primary-container text-primary-text border border-primary-border',
              }
            : {
                label: 'Tự định nghĩa',
                cls: 'bg-surface-container text-text-secondary border border-border',
              };

    const unlock = getExamUnlockStatus(bank, banks.value, completedBankIds.value);
    const practiceState = getBankPracticeState(attempts.value, bank.id);

    const displayTitle = formatBankDisplayTitle(bank, category);

    return {
      bank,
      category,
      qCount,
      breakdownText,
      courseTitle,
      badgeMeta,
      unlock,
      practiceState,
      displayTitle,
    };
  });

  // Thứ tự ưu tiên: Tiếp tục (0) -> Làm bài (1, ưu tiên đã mở khóa trước bị khóa) -> Hoàn thành (2)
  return rows
    .map((row, originalIdx) => ({ row, originalIdx }))
    .sort((a, b) => {
      if (a.row.practiceState.priority !== b.row.practiceState.priority) {
        return a.row.practiceState.priority - b.row.practiceState.priority;
      }
      if (a.row.unlock.isLocked !== b.row.unlock.isLocked) {
        return a.row.unlock.isLocked ? 1 : -1;
      }
      return a.originalIdx - b.originalIdx;
    })
    .map((item) => item.row);
});

const handleRegenerateBank = (
  bank: PracticeQuestionBankDTO,
  category: 'chapter_review' | 'midterm' | 'final' | 'custom'
) => {
  regeneratingBankId.value = bank.id;
  if (bank.course_id) selectedCourseId.value = bank.course_id;
  if (
    category === 'chapter_review' ||
    category === 'midterm' ||
    category === 'final'
  ) {
    generatorMode.value = 'preset';
    preset.value = category;
  } else {
    generatorMode.value = 'custom';
  }
  window.scrollTo({ top: 0, behavior: 'smooth' });
};

const handleStartCreatedBank = () => {
  if (!createdBank.value) return;
  const bId = createdBank.value.id;
  createdBank.value = null;
  handleStartPractice(bId);
};
</script>

<template>
  <div class="space-y-6 min-w-0">
    <!-- Top Asymmetric Bento Header -->
    <div class="grid grid-cols-1 lg:grid-cols-12 gap-4 items-stretch">
      <div
        class="lg:col-span-8 flex flex-col sm:flex-row items-start sm:items-center justify-between gap-4 bg-surface p-6 rounded-2xl border border-border shadow-[var(--elevation-card)] min-w-0"
      >
        <div class="flex items-center gap-4 min-w-0">
          <img
            :src="EDUSENSE_3D_ASSETS.quiz"
            alt="Minh họa 3D Luyện thi & Ngân hàng Đề"
            class="hidden sm:block w-16 h-16 rounded-2xl object-cover border border-primary-border shadow-2xs shrink-0"
          />
          <div class="min-w-0">
            <div class="flex items-center gap-2.5 flex-wrap">
              <h1 class="text-xl sm:text-2xl font-extrabold text-text-primary tracking-tight">
                Luyện thi &amp; Ngân hàng Đề
              </h1>
              <Skeleton v-if="isLoadingBanks" class-name="h-5 w-16 rounded-full" />
              <Badge v-else variant="lavender">{{ banks.length }} bộ đề</Badge>
            </div>
            <p class="text-xs sm:text-sm text-text-secondary mt-1">
              Sinh đề luyện tập theo 2 chế độ độc lập (Tự định nghĩa hoặc Theo Barem hệ thống) và quản lý ngân hàng câu hỏi 3 dạng.
            </p>
          </div>
        </div>
      </div>

      <!-- Right 4 Cols: Active Recall Highlight Bento -->
      <div
        class="lg:col-span-4 rounded-2xl bg-[image:var(--gradient-brand)] p-5 text-on-primary shadow-[var(--elevation-card)] flex items-center justify-between gap-4"
      >
        <div class="space-y-1">
          <span class="text-[10px] font-mono uppercase tracking-wider text-purple-100 font-bold">
            Active Recall &amp; Rubric AI
          </span>
          <p class="text-sm font-extrabold leading-snug">
            Phân tích chi tiết từng câu trả lời &amp; chỉ rõ lỗ hổng kiến thức
          </p>
          <p class="text-[11px] text-purple-100">
            Trắc nghiệm · Câu hỏi ngắn · Tự luận
          </p>
        </div>
        <Award class="w-9 h-9 text-purple-100 shrink-0 opacity-90" :stroke-width="2" aria-hidden="true" />
      </div>
    </div>

    <!-- Fallback Banner (soft warning/info — NOT red error) -->
    <div
      v-if="fallbackNotice"
      role="status"
      class="rounded-2xl bg-warning-container border border-warning-border px-4 py-3 text-xs sm:text-sm text-on-warning-container flex items-start justify-between gap-3"
    >
      <div class="flex items-start gap-2.5">
        <Info class="w-4.5 h-4.5 text-warning shrink-0 mt-0.5" aria-hidden="true" />
        <p class="font-medium leading-relaxed">{{ fallbackNotice }}</p>
      </div>
      <button
        type="button"
        class="text-xs font-semibold underline shrink-0 cursor-pointer"
        @click="fallbackNotice = null"
      >
        Ẩn
      </button>
    </div>

    <!-- Stats Bento Overview -->
    <div class="grid grid-cols-1 sm:grid-cols-3 gap-4">
      <Card class="p-5 flex items-center gap-3.5 rounded-2xl">
        <Layers class="w-7 h-7 text-primary-text shrink-0" :stroke-width="2.2" aria-hidden="true" />
        <div>
          <span class="text-[11px] font-bold text-text-secondary uppercase">Số bộ đề</span>
          <Skeleton v-if="isLoadingBanks" class-name="h-7 w-12 mt-1 rounded-lg" />
          <p v-else class="text-xl font-extrabold text-text-primary tabular-nums">{{ banks.length }}</p>
        </div>
      </Card>

      <Card class="p-5 flex items-center gap-3.5 rounded-2xl">
        <CheckCircle2 class="w-7 h-7 text-success shrink-0" :stroke-width="2.2" aria-hidden="true" />
        <div>
          <span class="text-[11px] font-bold text-text-secondary uppercase">Lượt làm bài</span>
          <Skeleton v-if="isLoadingAttempts" class-name="h-7 w-12 mt-1 rounded-lg" />
          <p v-else class="text-xl font-extrabold text-text-primary tabular-nums">{{ totalAttempts }}</p>
        </div>
      </Card>

      <Card class="p-5 flex items-center gap-3.5 rounded-2xl">
        <Award class="w-7 h-7 text-warning shrink-0" :stroke-width="2.2" aria-hidden="true" />
        <div>
          <span class="text-[11px] font-bold text-text-secondary uppercase">Điểm trung bình</span>
          <Skeleton v-if="isLoadingAttempts" class-name="h-7 w-20 mt-1 rounded-lg" />
          <p v-else class="text-xl font-extrabold text-text-primary tabular-nums">{{ avgScore }} / 10</p>
        </div>
      </Card>
    </div>

    <!-- 2-MODE QUESTION GENERATOR WORKSPACE -->
    <Card class="rounded-2xl space-y-6">
      <!-- Page Header -->
      <div class="flex flex-col md:flex-row md:items-center justify-between gap-4 pb-4 border-b border-border">
        <div>
          <h2 class="text-lg sm:text-xl font-extrabold text-text-primary">
            Sinh bộ đề luyện tập AI
          </h2>
          <p class="text-xs sm:text-sm text-text-secondary mt-0.5">
            Chọn 1 trong 2 chế độ dưới đây để cấu hình đề luyện tập theo nhu cầu hoặc theo barem chuẩn
          </p>
        </div>

        <!-- Mode Switcher -->
        <div
          role="tablist"
          aria-label="Chọn chế độ sinh đề"
          class="grid grid-cols-2 gap-2 shrink-0"
        >
          <button
            type="button"
            role="tab"
            :aria-selected="generatorMode === 'custom'"
            :class="[
              'min-h-[40px] max-sm:min-h-[44px] px-4 py-2 rounded-lg text-xs sm:text-sm font-semibold flex items-center justify-center transition-colors cursor-pointer focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-primary',
              generatorMode === 'custom'
                ? 'bg-primary text-on-primary shadow-xs'
                : 'bg-surface border border-outline text-text-primary hover:bg-surface-container-low',
            ]"
            @click="generatorMode = 'custom'"
          >
            Tự định nghĩa
          </button>

          <button
            type="button"
            role="tab"
            :aria-selected="generatorMode === 'preset'"
            :class="[
              'min-h-[40px] max-sm:min-h-[44px] px-4 py-2 rounded-lg text-xs sm:text-sm font-semibold flex items-center justify-center transition-colors cursor-pointer focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-primary',
              generatorMode === 'preset'
                ? 'bg-primary text-on-primary shadow-xs'
                : 'bg-surface border border-outline text-text-primary hover:bg-surface-container-low',
            ]"
            @click="generatorMode = 'preset'"
          >
            Theo Barem
          </button>
        </div>
      </div>

      <!-- MODE 1: CUSTOM 2-COLUMN ASYMMETRIC LAYOUT (65% Left - 35% Right) -->
      <form
        v-if="generatorMode === 'custom'"
        class="grid grid-cols-1 lg:grid-cols-12 gap-6 items-start"
        @submit.prevent="handleGenerateCustom"
      >
        <!-- Left Column (~65%): Course & Chapters Selection -->
        <div class="lg:col-span-8 space-y-5">
          <!-- 1. Select Course -->
          <div class="space-y-2">
            <label
              for="custom-course-select"
              class="flex items-center gap-2 text-sm font-bold text-text-primary"
            >
              <span
                class="w-5 h-5 rounded-full bg-primary text-on-primary text-[11px] font-bold inline-flex items-center justify-center shrink-0"
              >
                1
              </span>
              <span>Môn học</span>
            </label>
            <select
              id="custom-course-select"
              v-model="selectedCourseId"
              class="w-full min-h-[42px] px-3.5 py-2 rounded-xl bg-surface border border-border text-sm font-medium text-text-primary focus:outline-none focus:ring-2 focus:ring-primary/25 focus:border-primary"
            >
              <option value="">-- Chọn môn học --</option>
              <option v-for="c in courses" :key="c.id" :value="c.id">
                {{ c.course_code ? `${c.course_code} - ` : '' }}{{ c.name }}
              </option>
            </select>
          </div>

          <!-- 2. Select Chapters -->
          <div class="space-y-2.5">
            <div class="flex flex-wrap items-center justify-between gap-2">
              <div class="flex items-center gap-2 text-sm font-bold text-text-primary">
                <span
                  class="w-5 h-5 rounded-full bg-primary text-on-primary text-[11px] font-bold inline-flex items-center justify-center shrink-0"
                >
                  2
                </span>
                <span>
                  Chọn chương học (Đã chọn {{ selectedChapterIds.length }}/{{ courseChapters.length }} chương)
                </span>
              </div>
              <div v-if="courseChapters.length > 0" class="flex items-center gap-2 text-xs">
                <button
                  type="button"
                  class="font-semibold text-primary-text hover:underline cursor-pointer"
                  @click="selectedChapterIds = courseChapters.map((c) => c.id)"
                >
                  Chọn tất cả
                </button>
                <span class="text-text-muted" aria-hidden="true">•</span>
                <button
                  type="button"
                  class="font-semibold text-text-secondary hover:text-text-primary hover:underline cursor-pointer"
                  @click="selectedChapterIds = []"
                >
                  Bỏ chọn
                </button>
              </div>
            </div>

            <!-- Chapter List Scrollbox -->
            <div
              v-if="isLoadingCourseChapters"
              class="border border-border rounded-xl p-2.5 space-y-2 bg-surface"
            >
              <Skeleton class-name="h-11 rounded-lg" />
              <Skeleton class-name="h-11 rounded-lg" />
              <Skeleton class-name="h-11 rounded-lg" />
            </div>
            <div
              v-else-if="courseChapters.length === 0"
              class="p-4 rounded-xl border border-dashed border-border-strong bg-surface-container-low/40 flex items-start gap-2.5 text-xs text-text-secondary leading-relaxed"
            >
              <Info class="w-4 h-4 text-primary-text shrink-0 mt-0.5" aria-hidden="true" />
              <p>
                Môn học này chưa có danh sách chương tách sẵn. Hãy tải tài liệu lên và chạy tóm tắt môn học trước khi chọn chương.{{ ' ' }}
                <button
                  v-if="selectedCourseId"
                  type="button"
                  class="font-semibold text-primary-text underline underline-offset-2 hover:opacity-80 cursor-pointer"
                  @click="router.push(`/courses/${selectedCourseId}`)"
                >
                  Đi tới môn học để tải tài liệu
                </button>
              </p>
            </div>
            <div
              v-else
              class="border border-border rounded-xl p-2.5 max-h-[380px] overflow-y-auto space-y-2 bg-surface"
            >
              <button
                v-for="chap in courseChapters"
                :key="chap.id"
                type="button"
                role="checkbox"
                :aria-checked="selectedChapterIds.includes(chap.id)"
                :class="[
                  'w-full min-h-[44px] px-3.5 py-2.5 rounded-xl border flex items-center gap-3 text-left transition-colors cursor-pointer focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-primary',
                  selectedChapterIds.includes(chap.id)
                    ? 'bg-primary text-on-primary border-primary'
                    : 'bg-surface-container-low/60 border-border text-text-primary hover:bg-surface-container',
                ]"
                @click="handleToggleChapter(chap.id)"
              >
                <Check
                  v-if="selectedChapterIds.includes(chap.id)"
                  class="w-4 h-4 text-on-primary shrink-0"
                  :stroke-width="2.5"
                  aria-hidden="true"
                />
                <span
                  v-else
                  class="w-4 h-4 rounded border border-border-strong bg-surface shrink-0"
                  aria-hidden="true"
                />
                <span class="text-xs sm:text-sm font-medium truncate">
                  Chương {{ chap.chapter_index }}: {{ chap.title }}
                </span>
              </button>
            </div>
          </div>
        </div>

        <!-- Right Column (~35%): Custom Matrix & Difficulty Card -->
        <div
          class="lg:col-span-4 rounded-2xl border border-border bg-surface p-5 shadow-[var(--elevation-card)] space-y-4"
        >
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
                for="custom-mc-count"
                class="inline-flex items-center gap-2 text-xs font-semibold text-text-secondary"
              >
                <span class="w-2.5 h-2.5 rounded-sm bg-primary shrink-0" />
                <span>Trắc nghiệm (0–50)</span>
              </label>
              <input
                id="custom-mc-count"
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
                for="custom-sa-count"
                class="inline-flex items-center gap-2 text-xs font-semibold text-text-secondary"
              >
                <span class="w-2.5 h-2.5 rounded-sm bg-emerald-500 shrink-0" />
                <span>Câu hỏi ngắn (0–20)</span>
              </label>
              <input
                id="custom-sa-count"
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
                for="custom-essay-count"
                class="inline-flex items-center gap-2 text-xs font-semibold text-text-secondary"
              >
                <span class="w-2.5 h-2.5 rounded-sm bg-slate-400 shrink-0" />
                <span>Tự luận (0–10)</span>
              </label>
              <input
                id="custom-essay-count"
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
            <div class="flex items-center justify-between text-xs">
              <span class="font-bold text-text-primary">Độ khó đề</span>
              <span class="text-text-muted tabular-nums">
                Phạm vi: {{ selectedChapterIds.length }}/{{ courseChapters.length }} chương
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

          <!-- Generate Button -->
          <Button
            type="submit"
            variant="primary"
            size="md"
            :disabled="!isCustomValid"
            :is-loading="generateCustomMutation.isPending.value"
            class="w-full"
          >
            Sinh đề
          </Button>
        </div>
      </form>

      <!-- MODE 2: SYSTEM PRESET MATRIX FLOW -->
      <form v-if="generatorMode === 'preset'" @submit.prevent="handleGeneratePreset">
        <div class="grid grid-cols-1 lg:grid-cols-12 gap-6 items-start">
          <!-- Left Column (~65%): Course, Exam Structure, Chapter Scope -->
          <div class="lg:col-span-8 space-y-5">
            <!-- 1. Course Scope -->
            <div class="space-y-2">
              <label
                for="preset-course-select"
                class="flex items-center gap-2 text-sm font-bold text-text-primary"
              >
                <span
                  class="w-5 h-5 rounded-full bg-primary text-on-primary text-[11px] font-bold inline-flex items-center justify-center shrink-0"
                >
                  1
                </span>
                <span>Môn học</span>
              </label>
              <select
                id="preset-course-select"
                v-model="selectedCourseId"
                class="w-full min-h-[42px] px-3.5 py-2 rounded-xl bg-surface border border-border text-sm font-medium text-text-primary focus:outline-none focus:ring-2 focus:ring-primary/25 focus:border-primary"
              >
                <option value="">-- Chọn môn học --</option>
                <option v-for="c in courses" :key="c.id" :value="c.id">
                  {{ c.course_code ? `${c.course_code} - ` : '' }}{{ c.name }}
                </option>
              </select>
            </div>

            <!-- 2. System Exam Structure -->
            <div class="space-y-2.5">
              <div class="flex items-center gap-2 text-sm font-bold text-text-primary">
                <span
                  class="w-5 h-5 rounded-full bg-primary text-on-primary text-[11px] font-bold inline-flex items-center justify-center shrink-0"
                >
                  2
                </span>
                <span>Cấu trúc bài kiểm tra</span>
              </div>

              <div
                role="radiogroup"
                aria-label="Chọn cấu trúc bài kiểm tra"
                class="grid grid-cols-1 md:grid-cols-3 gap-3"
              >
                <button
                  v-for="presetKey in presetKeys"
                  :key="presetKey"
                  type="button"
                  role="radio"
                  :aria-checked="preset === presetKey"
                  :class="[
                    'p-4 rounded-xl border text-left space-y-2 transition-all cursor-pointer focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-primary',
                    preset === presetKey
                      ? 'bg-primary-container/50 text-text-primary border-primary ring-1 ring-primary'
                      : 'bg-surface text-text-primary border-border hover:border-primary-border',
                  ]"
                  @click="
                    preset = presetKey;
                    if (presetKey !== 'chapter_review') {
                      presetChapterId = '';
                    }
                  "
                >
                  <div class="flex items-center justify-between gap-2">
                    <span class="text-sm font-bold">{{ SYSTEM_PRESET_MATRICES[presetKey].label }}</span>
                    <span
                      :class="[
                        'px-2 py-0.5 rounded-full text-[11px] font-bold tabular-nums shrink-0',
                        preset === presetKey
                          ? 'bg-primary text-on-primary'
                          : 'bg-surface-container text-text-secondary',
                      ]"
                    >
                      {{ SYSTEM_PRESET_MATRICES[presetKey].totalQuestions }} câu
                    </span>
                  </div>
                  <p class="text-xs text-text-secondary leading-relaxed">
                    {{ SYSTEM_PRESET_MATRICES[presetKey].subtitle }}
                  </p>
                </button>
              </div>
            </div>

            <!-- 3. Chapter Scope -->
            <div class="space-y-2.5">
              <div class="flex items-center gap-2 text-sm font-bold text-text-primary">
                <span
                  class="w-5 h-5 rounded-full bg-primary text-on-primary text-[11px] font-bold inline-flex items-center justify-center shrink-0"
                >
                  3
                </span>
                <span>Phạm vi chương</span>
              </div>

              <div
                v-if="!shouldShowMode2ChapterScope(preset)"
                class="p-4 rounded-xl border border-dashed border-border-strong bg-surface-container-low/40 flex items-start gap-2.5 text-xs text-text-secondary leading-relaxed"
              >
                <Info class="w-4 h-4 text-primary-text shrink-0 mt-0.5" aria-hidden="true" />
                <p>
                  Cấu trúc <strong class="text-text-primary">{{ activePresetMatrix.label }}</strong>{{ ' ' }}
                  tự động tổng hợp theo barem chuẩn trên phạm vi:{{ ' ' }}
                  <strong class="text-text-primary">{{ activePresetMatrix.chapterWeighting }}</strong>.
                </p>
              </div>
              <div
                v-else-if="courseChapters.length === 0"
                class="p-4 rounded-xl border border-dashed border-border-strong bg-surface-container-low/40 flex items-start gap-2.5 text-xs text-text-secondary leading-relaxed"
              >
                <Info class="w-4 h-4 text-primary-text shrink-0 mt-0.5" aria-hidden="true" />
                <p>
                  Môn học chưa có danh sách chương tách sẵn, nên đề sẽ ôn tập trên{{ ' ' }}
                  <strong class="text-text-primary">toàn bộ tài liệu</strong> của môn.{{ ' ' }}
                  <button
                    v-if="selectedCourseId"
                    type="button"
                    class="font-semibold text-primary-text underline underline-offset-2 hover:opacity-80 cursor-pointer"
                    @click="router.push(`/courses/${selectedCourseId}`)"
                  >
                    Tải thêm tài liệu để tách chương
                  </button>
                </p>
              </div>
              <div
                v-else
                class="grid grid-cols-1 md:grid-cols-2 gap-2.5 max-h-[260px] overflow-y-auto pr-1"
              >
                <button
                  type="button"
                  :class="[
                    'min-h-[42px] px-3.5 py-2 rounded-xl border text-left text-xs font-semibold transition-colors cursor-pointer',
                    presetChapterId === ''
                      ? 'bg-primary text-on-primary border-primary'
                      : 'bg-surface text-text-primary border-border hover:bg-surface-container-low',
                  ]"
                  @click="presetChapterId = ''"
                >
                  Tất cả các chương trọng tâm
                </button>
                <button
                  v-for="chap in courseChapters"
                  :key="chap.id"
                  type="button"
                  :class="[
                    'min-h-[42px] px-3.5 py-2 rounded-xl border text-left text-xs font-semibold transition-colors cursor-pointer truncate',
                    presetChapterId === chap.id
                      ? 'bg-primary text-on-primary border-primary'
                      : 'bg-surface text-text-primary border-border hover:bg-surface-container-low',
                  ]"
                  @click="presetChapterId = chap.id"
                >
                  Chương {{ chap.chapter_index }}: {{ chap.title }}
                </button>
              </div>
            </div>
          </div>

          <!-- Right Column (~35%): Standard Matrix Summary Card -->
          <div
            class="lg:col-span-4 rounded-2xl border border-border bg-surface p-5 shadow-[var(--elevation-card)] space-y-4"
          >
            <div class="space-y-1.5">
              <p class="text-[11px] font-bold uppercase tracking-wider text-text-muted">
                MA TRẬN ĐỀ CHUẨN
              </p>
              <div class="flex items-baseline gap-2">
                <span class="text-3xl font-extrabold text-text-primary tabular-nums">
                  {{ activePresetMatrix.totalQuestions }}
                </span>
                <span class="text-xs font-semibold text-text-secondary">
                  câu · {{ activePresetMatrix.label }}
                </span>
              </div>
            </div>

            <!-- Stacked Bar -->
            <div
              v-if="activePresetMatrix.totalQuestions > 0"
              class="h-2.5 w-full rounded-full overflow-hidden flex bg-surface-container"
            >
              <div
                v-if="activePresetMatrix.multipleChoice > 0"
                class="bg-primary h-full transition-all"
                :style="{
                  width: `${(activePresetMatrix.multipleChoice / activePresetMatrix.totalQuestions) * 100}%`,
                }"
              />
              <div
                v-if="activePresetMatrix.shortAnswer > 0"
                class="bg-emerald-500 h-full transition-all"
                :style="{
                  width: `${(activePresetMatrix.shortAnswer / activePresetMatrix.totalQuestions) * 100}%`,
                }"
              />
              <div
                v-if="activePresetMatrix.essay > 0"
                class="bg-slate-400 h-full transition-all"
                :style="{
                  width: `${(activePresetMatrix.essay / activePresetMatrix.totalQuestions) * 100}%`,
                }"
              />
            </div>

            <!-- Question Type Breakdown -->
            <div class="space-y-2 text-xs">
              <div class="flex items-center justify-between">
                <span class="inline-flex items-center gap-2 text-text-secondary font-medium">
                  <span class="w-2.5 h-2.5 rounded-sm bg-primary shrink-0" />
                  Trắc nghiệm
                </span>
                <span class="font-bold text-text-primary tabular-nums">
                  {{ activePresetMatrix.multipleChoice }}
                </span>
              </div>
              <div class="flex items-center justify-between">
                <span class="inline-flex items-center gap-2 text-text-secondary font-medium">
                  <span class="w-2.5 h-2.5 rounded-sm bg-emerald-500 shrink-0" />
                  Câu hỏi ngắn
                </span>
                <span class="font-bold text-text-primary tabular-nums">
                  {{ activePresetMatrix.shortAnswer }}
                </span>
              </div>
              <div class="flex items-center justify-between">
                <span class="inline-flex items-center gap-2 text-text-secondary font-medium">
                  <span class="w-2.5 h-2.5 rounded-sm bg-slate-400 shrink-0" />
                  Tự luận
                </span>
                <span class="font-bold text-text-primary tabular-nums">
                  {{ activePresetMatrix.essay }}
                </span>
              </div>
            </div>

            <!-- Difficulty & Scope Metadata -->
            <div class="border-t border-border pt-3 space-y-1.5 text-xs text-text-secondary leading-relaxed">
              <p>
                <strong class="text-text-primary">Độ khó:</strong>{{ ' ' }}
                {{ activePresetMatrix.difficultySummary }}
              </p>
              <p>
                <strong class="text-text-primary">Phạm vi:</strong>{{ ' ' }}
                {{ activePresetMatrix.chapterWeighting }}
              </p>
            </div>

            <!-- Submit Button -->
            <Button
              type="submit"
              variant="primary"
              size="md"
              :disabled="!selectedCourseId"
              :is-loading="generateCourseMutation.isPending.value"
              class="w-full"
            >
              Sinh đề theo Barem
            </Button>
          </div>
        </div>
      </form>
    </Card>

    <!-- Loading Skeletons -->
    <div v-if="isLoadingBanks" class="grid grid-cols-1 md:grid-cols-2 gap-6">
      <Skeleton class-name="h-44 rounded-2xl" />
      <Skeleton class-name="h-44 rounded-2xl" />
    </div>

    <!-- Error State -->
    <Card
      v-if="isBanksError && !isLoadingBanks"
      class="p-8 text-center space-y-3 rounded-2xl border-error-border"
    >
      <p class="text-sm font-semibold text-error">
        Không thể tải danh sách bộ đề luyện tập từ máy chủ.
      </p>
      <Button variant="outline" size="md" @click="refetchBanks()">
        Thử tải lại
      </Button>
    </Card>

    <!-- Danh sách bộ đề của bạn -->
    <div v-if="!isLoadingBanks && !isBanksError" class="space-y-4">
      <div class="flex flex-col sm:flex-row sm:items-center sm:justify-between gap-3">
        <h2 class="text-base sm:text-lg font-extrabold text-text-primary">
          Bộ đề của bạn
        </h2>

        <div class="flex flex-wrap items-center gap-2">
          <button
            v-for="pill in filterPills"
            :key="pill.key"
            type="button"
            :class="[
              'px-3.5 py-1.5 rounded-full text-xs font-bold inline-flex items-center gap-1.5 transition-colors cursor-pointer',
              bankFilter === pill.key
                ? 'bg-primary text-on-primary shadow-sm'
                : 'bg-surface border border-border text-text-secondary hover:bg-surface-container-low hover:text-text-primary',
            ]"
            @click="bankFilter = pill.key"
          >
            <span>{{ pill.label }}</span>
            <span class="tabular-nums opacity-90">{{ pill.count }}</span>
          </button>
        </div>
      </div>

      <div
        v-if="filteredBankRows.length > 0"
        class="bg-surface rounded-2xl border border-border overflow-hidden divide-y divide-border shadow-[var(--elevation-card)]"
      >
        <div
          v-for="row in filteredBankRows"
          :key="row.bank.id"
          :class="[
            'flex flex-col md:flex-row md:items-center gap-3 md:gap-4 px-5 py-3.5 transition-colors min-w-0',
            row.qCount === 0
              ? 'bg-error-container/25 hover:bg-error-container/35'
              : row.unlock.isLocked
                ? 'bg-surface-container-low/30 opacity-85'
                : 'hover:bg-surface-container-low/60',
          ]"
        >
          <!-- Badge -->
          <div class="md:w-[116px] shrink-0">
            <span
              :class="[
                'inline-flex items-center justify-center px-3 py-1 rounded-lg text-[11px] font-bold whitespace-nowrap',
                row.badgeMeta.cls,
              ]"
            >
              {{ row.badgeMeta.label }}
            </span>
          </div>

          <!-- Title & Course Name -->
          <div class="flex-1 min-w-0">
            <div class="flex items-start gap-1.5 min-w-0">
              <Lock
                v-if="row.unlock.isLocked"
                class="w-3.5 h-3.5 text-warning shrink-0 mt-0.5"
                aria-hidden="true"
              />
              <p class="text-sm font-bold text-text-primary leading-snug break-words whitespace-normal">
                {{ row.displayTitle }}
              </p>
            </div>
            <p class="text-xs text-text-secondary leading-snug break-words whitespace-normal mt-0.5">
              {{ row.courseTitle }}
            </p>
            <p
              v-if="row.unlock.isLocked && row.unlock.lockReason"
              class="text-[11px] text-warning truncate mt-0.5"
            >
              {{ row.unlock.lockReason }}
            </p>
          </div>

          <!-- Question Count -->
          <div class="md:w-16 shrink-0">
            <span
              :class="[
                'text-xs font-extrabold tabular-nums whitespace-nowrap',
                row.qCount === 0 ? 'text-error' : 'text-text-primary',
              ]"
            >
              {{ row.qCount }} câu
            </span>
          </div>

          <!-- Breakdown or Warning -->
          <div class="md:w-48 shrink-0 min-w-0">
            <p
              :class="[
                'text-xs truncate',
                row.qCount === 0 ? 'text-error font-medium' : 'text-text-secondary',
              ]"
            >
              {{ row.qCount === 0 ? 'Chưa có câu hỏi, cần sinh lại' : row.breakdownText }}
            </p>
          </div>

          <!-- Export Columns (2 fixed-width slots so every row aligns vertically) -->
          <div class="shrink-0 flex items-center gap-1.5 md:grid md:grid-cols-2 md:w-[172px]">
            <template v-if="row.qCount > 0">
              <button
                type="button"
                title="Xuất file Đề bài (không đáp án)"
                :disabled="Boolean(exportingBankKey)"
                class="w-full inline-flex items-center justify-center gap-1 px-2.5 py-1.5 rounded-lg border border-border bg-surface hover:border-primary text-[11px] font-semibold text-text-secondary hover:text-text-primary transition-colors cursor-pointer disabled:opacity-50 whitespace-nowrap"
                @click="handleExportBank(row.bank.id, 'questions_only')"
              >
                <Download class="w-3 h-3 shrink-0" aria-hidden="true" />
                <span>Đề bài</span>
              </button>
              <button
                v-if="row.practiceState.status === 'completed'"
                type="button"
                title="Xuất file Đáp án & giải thích"
                :disabled="Boolean(exportingBankKey)"
                class="w-full inline-flex items-center justify-center gap-1 px-2.5 py-1.5 rounded-lg border border-primary-border bg-primary-container/50 hover:bg-primary-container text-[11px] font-semibold text-primary-text transition-colors cursor-pointer disabled:opacity-50 whitespace-nowrap"
                @click="handleExportBank(row.bank.id, 'with_answers')"
              >
                <Download class="w-3 h-3 shrink-0" aria-hidden="true" />
                <span>Đáp án</span>
              </button>
              <span v-else class="hidden md:block" aria-hidden="true" />
            </template>
          </div>

          <!-- Primary Action Column (fixed width so all rows align) -->
          <div class="shrink-0 md:w-[116px]">
            <Button
              v-if="row.qCount === 0"
              type="button"
              variant="outline"
              size="sm"
              class="w-full"
              @click="handleRegenerateBank(row.bank, row.category)"
            >
              Sinh lại
            </Button>
            <Button
              v-else
              type="button"
              :variant="
                row.unlock.isLocked
                  ? 'ghost'
                  : row.practiceState.status === 'continue'
                    ? 'warning'
                    : row.practiceState.status === 'completed'
                      ? 'success'
                      : 'primary'
              "
              size="sm"
              :disabled="row.unlock.isLocked"
              :title="row.unlock.lockReason || undefined"
              :is-loading="startAttemptMutation.isPending.value"
              :class="[
                'w-full',
                !row.unlock.isLocked ? '!border !border-black' : '',
              ]"
              @click="handleStartPractice(row.bank.id)"
            >
              <template v-if="row.unlock.isLocked" #leftIcon>
                <Lock class="w-3.5 h-3.5" />
              </template>
              {{
                row.unlock.isLocked
                  ? 'Khóa'
                  : row.practiceState.status === 'continue'
                    ? 'Tiếp tục'
                    : row.practiceState.status === 'completed'
                      ? 'Xem kết quả'
                      : 'Làm bài'
              }}
            </Button>
          </div>
        </div>
      </div>

      <Card v-else class="p-8 text-center space-y-3 rounded-2xl">
        <img
          :src="EDUSENSE_3D_ASSETS.quiz"
          alt="Chưa có bộ đề nào"
          class="w-20 h-20 rounded-2xl object-cover mx-auto border border-primary-border"
        />
        <p class="text-sm font-bold text-text-primary">
          {{
            banks.length === 0
              ? 'Chưa có bộ đề nào'
              : 'Không có bộ đề nào thuộc nhóm đã chọn'
          }}
        </p>
        <p class="text-xs text-text-secondary">
          {{
            banks.length === 0
              ? 'Hãy dùng trình sinh đề phía trên để tạo bộ đề luyện tập đầu tiên cho môn học của bạn.'
              : 'Hãy chọn tab khác hoặc sinh thêm bộ đề mới ở phía trên.'
          }}
        </p>
      </Card>
    </div>

    <!-- Modal xem đề vừa tạo kèm nút Làm bài -->
    <Modal
      :is-open="Boolean(createdBank)"
      title="Đề thi đã sẵn sàng"
      @close="createdBank = null"
    >
      <div v-if="createdBank" class="space-y-4">
        <div
          v-if="createdBank.is_fallback"
          role="status"
          class="rounded-xl bg-warning-container border border-warning-border p-3 text-xs text-on-warning-container flex items-start gap-2"
        >
          <Info class="w-4 h-4 text-warning shrink-0 mt-0.5" aria-hidden="true" />
          <p class="leading-relaxed font-medium">
            {{
              createdBank.fallback_message ||
              'Hệ thống AI đang chạm hạn mức xử lý. Đề luyện tập đã được tổng hợp tự động từ Ngân hàng câu hỏi của môn học.'
            }}
          </p>
        </div>

        <div class="p-4 rounded-xl bg-primary-container/60 border border-primary-border space-y-2">
          <Badge :variant="createdBank.is_fallback ? 'warning' : 'lavender'">
            {{ createdBank.is_fallback ? 'Tổng hợp từ Ngân hàng đề' : 'Bộ đề AI mới' }}
          </Badge>
          <h3 class="text-base font-extrabold text-text-primary">
            {{ formatBankDisplayTitle(createdBank, getBankCategory(createdBank)) }}
          </h3>
          <p class="text-xs text-text-secondary">{{ createdBank.description }}</p>
          <div class="pt-2 text-xs font-bold text-on-primary-container tabular-nums">
            Tổng số câu hỏi: {{ createdBank.questions?.length || 0 }} câu
          </div>
        </div>

        <div class="flex flex-wrap items-center justify-between gap-2 pt-2">
          <div class="flex items-center gap-1.5">
            <Button
              variant="outline"
              size="sm"
              :is-loading="exportingBankKey === `${createdBank.id}:questions_only`"
              :disabled="Boolean(exportingBankKey)"
              @click="handleExportBank(createdBank.id, 'questions_only')"
            >
              <template #leftIcon>
                <Download class="w-3.5 h-3.5" />
              </template>
              Đề bài
            </Button>
          </div>
          <div class="flex items-center gap-2">
            <Button variant="outline" size="md" @click="createdBank = null">
              Để sau
            </Button>
            <Button variant="primary" size="md" @click="handleStartCreatedBank">
              <template #leftIcon>
                <Play class="w-4 h-4" />
              </template>
              Làm bài ngay
            </Button>
          </div>
        </div>
      </div>
    </Modal>
  </div>
</template>
