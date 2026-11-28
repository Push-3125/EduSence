<script setup lang="ts">
import { computed, ref, watch } from 'vue';
import { RouterLink, useRoute, useRouter } from 'vue-router';
import {
  AlertCircle,
  ArrowLeft,
  ArrowRight,
  BookOpen,
  Check,
  ClipboardList,
  FileText,
  Layers,
  Pencil,
  Play,
  RotateCw,
  Sparkles,
  Tag,
  X,
} from 'lucide-vue-next';
import AIMarkdown from '../../components/ui/AIMarkdown.vue';
import Badge from '../../components/ui/Badge.vue';
import Button from '../../components/ui/Button.vue';
import Card from '../../components/ui/Card.vue';
import ConfirmDialog from '../../components/ui/ConfirmDialog.vue';
import EmptyState from '../../components/ui/EmptyState.vue';
import Modal from '../../components/ui/Modal.vue';
import Skeleton from '../../components/ui/Skeleton.vue';
import { useUIStore } from '../../stores/ui';
import ChapterQuizConfigModal, { type ChapterQuizConfigPayload } from './ChapterQuizConfigModal.vue';
import { findChapterExerciseBank, getChapterExerciseButtonState } from './chapterQuizHelpers';
import { useGenerateCustomQuestions, usePracticeAttempts } from '../practice/composables';
import { getBankPracticeState } from '../practice/draftStorage';
import type { PracticeQuestionBankDTO } from '../../types';
import {
  useCourseChapterDetail,
  useCourseChapters,
  useCourseCLOs,
  useCourseQuestionBanks,
  useSetChapterCLOs,
  useStartPracticeAttempt,
  useSummarizeChapterCurrent,
  useUpdateChapterSummaryInline,
} from './composables';

const route = useRoute();
const router = useRouter();
const uiStore = useUIStore();

const courseId = computed(() => (typeof route.params.courseId === 'string' ? route.params.courseId : undefined));
const chapterId = computed(() => (typeof route.params.chapterId === 'string' ? route.params.chapterId : undefined));

const {
  data: chapter,
  isLoading,
  isError,
  refetch,
} = useCourseChapterDetail(courseId, chapterId);

const { data: chapterListData } = useCourseChapters(courseId);
const { data: cloListData } = useCourseCLOs(courseId);
const { data: courseBanksData } = useCourseQuestionBanks(courseId);
const { data: practiceAttemptsData } = usePracticeAttempts();

const updateSummaryMutation = useUpdateChapterSummaryInline();
const summarizeChapterMutation = useSummarizeChapterCurrent();
const setChapterCLOsMutation = useSetChapterCLOs();
const generateChapterQuizMutation = useGenerateCustomQuestions();
const startPracticeAttemptMutation = useStartPracticeAttempt();

const chapters = computed(() => chapterListData.value?.items ?? []);
const courseCLOs = computed(() => cloListData.value?.items ?? []);
const hasCourseCLOs = computed(() => (cloListData.value?.has_clos ?? false) || courseCLOs.value.length > 0);
const missingCLOBanner = computed(
  () =>
    cloListData.value?.fallback_banner_message ||
    'Môn học chưa có Chuẩn đầu ra (CLO). Hệ thống đang tóm tắt ở chế độ tiêu chuẩn — hãy bổ sung CLO ở trang Môn học để bám sát chuẩn đầu ra.',
);

// YC 1: Inline Editor state
const isEditingSummary = ref(false);
const draftSummaryContent = ref('');

// YC 4: Overwrite confirmation dialog when re-summarizing an edited chapter
const showOverwriteConfirm = ref(false);

// YC 5: Chapter CLO mapping modal
const showCLOMapModal = ref(false);
const selectedChapterCLOIds = ref<string[]>([]);

// Chapter Exercise generation state
const showQuizConfigModal = ref(false);
const justCreatedBank = ref<PracticeQuestionBankDTO | null>(null);

watch(
  () => chapter.value?.id,
  () => {
    isEditingSummary.value = false;
    draftSummaryContent.value = '';
    showOverwriteConfirm.value = false;
    showQuizConfigModal.value = false;
    justCreatedBank.value = null;
  },
);

const hasDetailedSummary = computed(() => Boolean(chapter.value?.detailed_summary?.trim()));
const chapterExerciseBank = computed(() => {
  const fromList = findChapterExerciseBank(courseBanksData.value?.data, chapter.value);
  if (fromList) return fromList;
  if (
    justCreatedBank.value &&
    chapter.value &&
    justCreatedBank.value.chapter_index === chapter.value.chapter_index
  ) {
    return justCreatedBank.value;
  }
  return null;
});
const exerciseButtonState = computed(() =>
  getChapterExerciseButtonState({
    hasDetailedSummary: hasDetailedSummary.value,
    isSummarizing: summarizeChapterMutation.isPending.value,
    existingBank: chapterExerciseBank.value,
  }),
);
const keyTopics = computed(() => (Array.isArray(chapter.value?.key_topics) ? chapter.value!.key_topics : []));
const keyConcepts = computed(() => (Array.isArray(chapter.value?.key_concepts) ? chapter.value!.key_concepts : []));
const chapterCLOCodes = computed(() =>
  Array.isArray(chapter.value?.clo_codes) ? chapter.value!.clo_codes : [],
);
const isEmptyContent = computed(
  () => !hasDetailedSummary.value && keyTopics.value.length === 0 && keyConcepts.value.length === 0,
);

const currentIdxInList = computed(() =>
  chapter.value ? chapters.value.findIndex((c) => c.id === chapter.value!.id) : -1,
);
const prevChapter = computed(() =>
  currentIdxInList.value > 0 ? chapters.value[currentIdxInList.value - 1] : null,
);
const nextChapter = computed(() =>
  currentIdxInList.value >= 0 && currentIdxInList.value < chapters.value.length - 1
    ? chapters.value[currentIdxInList.value + 1]
    : null,
);

const pageRangeLabel = computed(() => {
  const ch = chapter.value;
  if (!ch || ch.start_page == null) return null;
  if (ch.end_page != null && ch.end_page !== ch.start_page) {
    return `Trang ${ch.start_page}–${ch.end_page}`;
  }
  return `Trang ${ch.start_page}`;
});

const startInlineEdit = () => {
  if (!chapter.value) return;
  draftSummaryContent.value = chapter.value.detailed_summary || '';
  isEditingSummary.value = true;
};

const cancelInlineEdit = () => {
  isEditingSummary.value = false;
  draftSummaryContent.value = '';
};

const saveInlineEdit = async () => {
  if (!chapter.value || !courseId.value) return;
  const trimmed = draftSummaryContent.value.trim();
  if (!trimmed) {
    uiStore.addToast({
      title: 'Nội dung trống',
      description: 'Nội dung tóm tắt chương không được để trống.',
      variant: 'warning',
    });
    return;
  }
  try {
    await updateSummaryMutation.mutateAsync({
      courseId: courseId.value,
      chapterId: chapter.value.id,
      content: draftSummaryContent.value,
    });
    isEditingSummary.value = false;
    uiStore.addToast({
      title: 'Đã lưu chỉnh sửa tóm tắt',
      description: 'Bản tóm tắt đã cập nhật và sẽ được dùng cho các luồng tổng hợp & sinh bài tập.',
      variant: 'success',
    });
  } catch (err) {
    uiStore.addToast({
      title: 'Lưu chỉnh sửa thất bại',
      description: err instanceof Error ? err.message : 'Không thể lưu thay đổi.',
      variant: 'error',
    });
  }
};

const runChapterSummarize = async (confirmOverwrite: boolean) => {
  if (!chapter.value || !courseId.value || summarizeChapterMutation.isPending.value) return;
  try {
    await summarizeChapterMutation.mutateAsync({
      courseId: courseId.value,
      chapterId: chapter.value.id,
      confirm_overwrite: confirmOverwrite,
    });
    showOverwriteConfirm.value = false;
    isEditingSummary.value = false;
    uiStore.addToast({
      title: 'Đã tóm tắt chương thành công',
      description: 'Bản tóm tắt chi tiết trọng tâm ôn thi cho chương đã được cập nhật.',
      variant: 'success',
    });
  } catch (err) {
    uiStore.addToast({
      title: 'Không thể tóm tắt chương',
      description: err instanceof Error ? err.message : 'Vui lòng thử lại sau.',
      variant: 'error',
    });
  }
};

const handleResummarizeClick = () => {
  if (!chapter.value) return;
  // YC 4: Always warn & require explicit confirmation before overwriting an edited chapter summary
  if (chapter.value.is_edited) {
    showOverwriteConfirm.value = true;
    return;
  }
  void runChapterSummarize(false);
};

const openCLOMapModal = () => {
  selectedChapterCLOIds.value = [...(chapter.value?.clo_ids ?? [])];
  showCLOMapModal.value = true;
};

const toggleChapterCLO = (cloId: string) => {
  if (selectedChapterCLOIds.value.includes(cloId)) {
    selectedChapterCLOIds.value = selectedChapterCLOIds.value.filter((id) => id !== cloId);
  } else {
    selectedChapterCLOIds.value = [...selectedChapterCLOIds.value, cloId];
  }
};

const saveChapterCLOMapping = async () => {
  if (!chapter.value || !courseId.value) return;
  try {
    await setChapterCLOsMutation.mutateAsync({
      courseId: courseId.value,
      chapterId: chapter.value.id,
      cloIds: selectedChapterCLOIds.value,
    });
    showCLOMapModal.value = false;
    uiStore.addToast({
      title: 'Đã cập nhật CLO cho chương',
      description: 'Khi tóm tắt hoặc sinh câu hỏi cho chương này, AI sẽ chỉ nạp đúng các CLO đã chọn.',
      variant: 'success',
    });
  } catch (err) {
    uiStore.addToast({
      title: 'Cập nhật CLO thất bại',
      description: err instanceof Error ? err.message : 'Không thể lưu ánh xạ CLO.',
      variant: 'error',
    });
  }
};

const handleGenerateChapterQuiz = async (config: ChapterQuizConfigPayload) => {
  if (!chapter.value || !courseId.value || generateChapterQuizMutation.isPending.value) return;
  showQuizConfigModal.value = false;
  try {
    const created = await generateChapterQuizMutation.mutateAsync({
      course_id: courseId.value,
      chapter_ids: [chapter.value.id],
      num_multiple_choice: config.num_multiple_choice,
      num_short_answer: config.num_short_answer,
      num_essay: config.num_essay,
      difficulty: config.difficulty,
      preset_type: 'chapter_review',
    });
    justCreatedBank.value = created;
    uiStore.addToast({
      title: 'Đã tạo bài tập cho chương',
      description: `Bài tập Chương ${chapter.value.chapter_index} đã sẵn sàng và được lưu vào mục Bài tập theo chương.`,
      variant: 'success',
    });
  } catch (err) {
    uiStore.addToast({
      title: 'Tạo bài tập thất bại',
      description: err instanceof Error ? err.message : 'Không thể tạo bài tập cho chương này.',
      variant: 'error',
    });
  }
};

const handleStartChapterPractice = async () => {
  const bank = chapterExerciseBank.value;
  if (!bank || startPracticeAttemptMutation.isPending.value) return;
  const state = getBankPracticeState(practiceAttemptsData.value?.data, bank.id);
  if (state.status === 'continue' && state.inProgressAttempt) {
    void router.push(`/practice/${bank.id}/attempt?attempt_id=${state.inProgressAttempt.id}`);
    return;
  }
  if (state.status === 'completed' && state.latestGradedAttempt) {
    void router.push(`/practice/${bank.id}/attempt?attempt_id=${state.latestGradedAttempt.id}`);
    return;
  }
  try {
    const res = await startPracticeAttemptMutation.mutateAsync({ bankId: bank.id, resume: true });
    void router.push(`/practice/${bank.id}/attempt?attempt_id=${res.attempt_id}`);
  } catch {
    void router.push(`/practice/${bank.id}/attempt`);
  }
};
</script>

<template>
  <!-- Loading Skeleton -->
  <div v-if="isLoading" class="max-w-[800px] mx-auto space-y-6 py-2">
    <Skeleton class-name="h-6 w-48" />
    <Skeleton class-name="h-40 w-full rounded-2xl" />
    <Skeleton class-name="h-72 w-full rounded-2xl" />
    <Skeleton class-name="h-44 w-full rounded-2xl" />
  </div>

  <!-- Error State -->
  <div v-else-if="isError || !chapter" class="max-w-[800px] mx-auto py-6">
    <Card class="p-8 text-center space-y-4 border-error-border">
      <AlertCircle class="w-10 h-10 text-error mx-auto" aria-hidden="true" />
      <div class="space-y-1">
        <h1 class="text-lg font-semibold text-text-primary">
          Không thể tải nội dung chương học
        </h1>
        <p class="text-sm text-text-secondary">
          Chương không tồn tại, bạn chưa có quyền truy cập hoặc kết nối tạm thời gián đoạn.
        </p>
      </div>
      <div class="flex flex-wrap items-center justify-center gap-3 pt-2">
        <Button variant="outline" size="md" @click="refetch()">
          <template #leftIcon>
            <RotateCw class="w-4 h-4" />
          </template>
          Thử lại
        </Button>
        <RouterLink :to="courseId ? `/courses/${courseId}` : '/courses'">
          <Button variant="primary" size="md">
            <template #leftIcon>
              <ArrowLeft class="w-4 h-4" />
            </template>
            Quay lại môn học
          </Button>
        </RouterLink>
      </div>
    </Card>
  </div>

  <!-- Chapter Detail -->
  <article v-else class="max-w-[800px] mx-auto space-y-6 pb-8">
    <div class="flex flex-wrap items-center justify-between gap-3">
      <RouterLink
        :to="`/courses/${chapter.course_id}`"
        class="inline-flex items-center gap-2 min-h-[44px] sm:min-h-[36px] text-sm font-medium text-primary-text hover:underline focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-primary rounded-lg px-1"
      >
        <ArrowLeft class="w-4 h-4" aria-hidden="true" />
        <span>Quay lại {{ chapter.course_title || 'Chi tiết môn học' }}</span>
      </RouterLink>

      <div class="flex flex-wrap items-center gap-2">
        <Button
          variant="outline"
          size="sm"
          :is-loading="summarizeChapterMutation.isPending.value"
          @click="handleResummarizeClick"
        >
          <template #leftIcon>
            <RotateCw class="w-4 h-4" />
          </template>
          {{ hasDetailedSummary ? 'Tóm tắt lại chương' : 'Tóm tắt chương' }}
        </Button>

        <Button
          v-if="exerciseButtonState === 'create'"
          variant="primary"
          size="sm"
          :is-loading="generateChapterQuizMutation.isPending.value"
          :disabled="generateChapterQuizMutation.isPending.value"
          @click="showQuizConfigModal = true"
        >
          <template #leftIcon>
            <ClipboardList class="w-4 h-4" />
          </template>
          Tạo bài tập
        </Button>
        <Button
          v-else-if="exerciseButtonState === 'practice'"
          variant="primary"
          size="sm"
          :is-loading="startPracticeAttemptMutation.isPending.value"
          :disabled="startPracticeAttemptMutation.isPending.value"
          @click="handleStartChapterPractice"
        >
          <template #leftIcon>
            <Play class="w-4 h-4" />
          </template>
          Làm bài ngay
        </Button>

        <RouterLink
          :to="`/chat?course_id=${chapter.course_id}&chapter_id=${chapter.id}&chapter_index=${chapter.chapter_index}&chapter_title=${encodeURIComponent(chapter.title)}`"
        >
          <Button variant="secondary" size="sm">
            <template #leftIcon>
              <Sparkles class="w-4 h-4" />
            </template>
            Hỏi AI về chương này
          </Button>
        </RouterLink>
      </div>
    </div>

    <!-- YC 5: Fallback banner when course has no CLOs -->
    <div
      v-if="!hasCourseCLOs"
      role="status"
      class="rounded-2xl bg-warning-container border border-warning-border px-4 py-3 text-xs sm:text-sm text-on-warning-container flex items-start sm:items-center justify-between gap-3"
    >
      <div class="flex items-start gap-2.5">
        <AlertCircle class="w-4 h-4 shrink-0 mt-0.5 text-warning" aria-hidden="true" />
        <p class="font-medium leading-relaxed">{{ missingCLOBanner }}</p>
      </div>
      <RouterLink
        :to="`/courses/${chapter.course_id}`"
        class="text-xs font-bold text-primary-text hover:underline shrink-0"
      >
        Bổ sung CLO
      </RouterLink>
    </div>

    <!-- Chapter Header -->
    <Card class="space-y-3">
      <div class="flex flex-wrap items-center justify-between gap-2">
        <div class="flex flex-wrap items-center gap-2">
          <Badge variant="lavender">Chương {{ chapter.chapter_index }}</Badge>
          <Badge variant="neutral">
            {{ chapter.source_mode === 'textbook_toc' ? 'Mục lục giáo trình' : 'Bài giảng' }}
          </Badge>
          <Badge v-if="pageRangeLabel" variant="neutral">{{ pageRangeLabel }}</Badge>
          <Badge v-if="chapter.is_edited" variant="success">Đã chỉnh sửa</Badge>
          <Badge
            v-for="cloCode in chapterCLOCodes"
            :key="cloCode"
            variant="primary"
          >
            [{{ cloCode }}]
          </Badge>
        </div>

        <Button
          v-if="hasCourseCLOs"
          variant="outline"
          size="sm"
          @click="openCLOMapModal"
        >
          <template #leftIcon>
            <Tag class="w-3.5 h-3.5" />
          </template>
          Gắn CLO chương
        </Button>
      </div>

      <h1 class="text-xl sm:text-2xl font-bold text-text-primary leading-snug">
        {{ chapter.title }}
      </h1>

      <p v-if="chapter.short_description" class="text-sm sm:text-base text-text-secondary leading-relaxed">
        {{ chapter.short_description }}
      </p>
    </Card>

    <EmptyState
      v-if="isEmptyContent"
      title="Chương này chưa có nội dung tóm tắt chi tiết"
      description="Bấm Tóm tắt chương để AI tạo bản tóm tắt chi tiết trọng tâm ôn thi riêng cho chương này."
      action-label="Tóm tắt chương ngay"
      @action="handleResummarizeClick"
    >
      <template #icon>
        <BookOpen />
      </template>
    </EmptyState>

    <template v-else>
      <!-- Detailed Summary + YC 1 Inline Editor -->
      <Card v-if="hasDetailedSummary || isEditingSummary" class="space-y-4">
        <div class="flex flex-wrap items-center justify-between gap-2 pb-3 border-b border-border">
          <div class="flex items-center gap-2 flex-wrap">
            <FileText class="w-5 h-5 text-primary-text shrink-0" aria-hidden="true" />
            <h2 class="text-base sm:text-lg font-semibold text-text-primary">
              Tóm tắt chi tiết kiến thức
            </h2>
            <Badge variant="neutral">Chi tiết • Trọng tâm ôn thi</Badge>
            <Badge v-if="chapter.is_edited" variant="success">Đã chỉnh sửa tay</Badge>
            <Badge v-else variant="lavender">AI Cached</Badge>
          </div>

          <div class="flex items-center gap-2">
            <Button
              v-if="!isEditingSummary"
              variant="outline"
              size="sm"
              @click="startInlineEdit"
            >
              <template #leftIcon>
                <Pencil class="w-3.5 h-3.5" />
              </template>
              Chỉnh sửa
            </Button>
            <template v-else>
              <Button
                variant="outline"
                size="sm"
                :disabled="updateSummaryMutation.isPending.value"
                @click="cancelInlineEdit"
              >
                <template #leftIcon>
                  <X class="w-3.5 h-3.5" />
                </template>
                Hủy
              </Button>
              <Button
                variant="primary"
                size="sm"
                :is-loading="updateSummaryMutation.isPending.value"
                @click="saveInlineEdit"
              >
                <template #leftIcon>
                  <Check class="w-3.5 h-3.5" />
                </template>
                Lưu
              </Button>
            </template>
          </div>
        </div>

        <div v-if="chapterCLOCodes.length > 0" class="flex flex-wrap items-center gap-1.5">
          <span class="text-xs font-semibold text-text-secondary">Bám sát chuẩn đầu ra:</span>
          <Badge
            v-for="cloCode in chapterCLOCodes"
            :key="`sum-${cloCode}`"
            variant="primary"
          >
            [{{ cloCode }}]
          </Badge>
        </div>

        <!-- Inline Markdown / Plain Text Editor (YC 1) -->
        <div v-if="isEditingSummary" class="space-y-2">
          <label for="chapter-summary-editor" class="sr-only">
            Chỉnh sửa nội dung tóm tắt chương (Markdown)
          </label>
          <textarea
            id="chapter-summary-editor"
            v-model="draftSummaryContent"
            rows="14"
            placeholder="Nhập nội dung tóm tắt Markdown cho chương..."
            class="w-full rounded-xl border border-outline bg-surface-container-low p-4 text-sm font-mono text-text-primary leading-relaxed focus:outline-none focus:ring-2 focus:ring-primary"
          />
          <p class="text-xs text-text-muted">
            Hỗ trợ định dạng Markdown. Nội dung sau khi lưu sẽ được dùng trực tiếp khi tổng hợp cụm chương và sinh bài tập.
          </p>
        </div>

        <div v-else class="text-sm sm:text-base leading-relaxed text-text-primary">
          <AIMarkdown :content="chapter.detailed_summary" />
        </div>
      </Card>

      <!-- Key Topics -->
      <Card v-if="keyTopics.length > 0" class="space-y-3">
        <div class="flex items-center gap-2">
          <Layers class="w-5 h-5 text-primary-text shrink-0" aria-hidden="true" />
          <h2 class="text-base font-semibold text-text-primary">
            Chủ đề trọng tâm ({{ keyTopics.length }})
          </h2>
        </div>
        <div class="flex flex-wrap gap-2">
          <span
            v-for="(topic, idx) in keyTopics"
            :key="`${topic}-${idx}`"
            class="inline-flex items-center px-3 py-1 rounded-full text-xs font-medium bg-surface-container text-text-secondary border border-border"
          >
            #{{ topic }}
          </span>
        </div>
      </Card>

      <!-- Key Concepts -->
      <Card v-if="keyConcepts.length > 0" class="space-y-4">
        <div class="pb-3 border-b border-border">
          <h2 class="text-base font-semibold text-text-primary">
            Khái niệm cốt lõi ({{ keyConcepts.length }})
          </h2>
          <p class="text-xs text-text-muted mt-0.5">
            Định nghĩa và thuật ngữ quan trọng cần ghi nhớ trong chương
          </p>
        </div>
        <div class="space-y-3">
          <div
            v-for="(item, idx) in keyConcepts"
            :key="`${item.concept || item.term || idx}-${idx}`"
            class="p-4 rounded-xl bg-primary-container/60 border border-primary-border space-y-1.5"
          >
            <h3 class="text-sm font-semibold text-on-primary-container">
              {{ item.concept || item.term || `Khái niệm ${idx + 1}` }}
            </h3>
            <div class="text-sm text-text-primary leading-relaxed">
              <AIMarkdown :content="item.definition || 'Chưa có mô tả chi tiết.'" />
            </div>
          </div>
        </div>
      </Card>
    </template>

    <!-- Previous / Next Chapter Navigation -->
    <nav
      v-if="prevChapter || nextChapter"
      aria-label="Điều hướng chương"
      class="flex items-center justify-between gap-3 pt-2"
    >
      <RouterLink
        v-if="prevChapter"
        :to="`/courses/${chapter.course_id}/chapters/${prevChapter.id}`"
        class="inline-flex items-center gap-2 px-4 py-2.5 rounded-xl bg-surface border border-border hover:border-primary transition-colors focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-primary"
      >
        <ArrowLeft class="w-4 h-4 text-primary-text shrink-0" aria-hidden="true" />
        <span class="text-sm font-semibold text-text-primary">Chương trước</span>
      </RouterLink>
      <div v-else />

      <RouterLink
        v-if="nextChapter"
        :to="`/courses/${chapter.course_id}/chapters/${nextChapter.id}`"
        class="inline-flex items-center gap-2 px-4 py-2.5 rounded-xl bg-surface border border-border hover:border-primary transition-colors focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-primary"
      >
        <span class="text-sm font-semibold text-text-primary">Chương tiếp theo</span>
        <ArrowRight class="w-4 h-4 text-primary-text shrink-0" aria-hidden="true" />
      </RouterLink>
      <div v-else />
    </nav>

    <!-- YC 4: Overwrite Confirmation Dialog when chapter has is_edited=true -->
    <ConfirmDialog
      :is-open="showOverwriteConfirm"
      title="Cảnh báo ghi đè bản tóm tắt đã chỉnh sửa"
      description="Chương này đang có bản tóm tắt bạn đã chỉnh sửa tay. Nếu tiếp tục tóm tắt lại bằng AI, toàn bộ nội dung bạn đã sửa sẽ bị ghi đè. Bạn có chắc chắn muốn tiếp tục?"
      confirm-label="Xác nhận ghi đè"
      cancel-label="Hủy"
      :is-danger="true"
      :is-loading="summarizeChapterMutation.isPending.value"
      @close="showOverwriteConfirm = false"
      @confirm="runChapterSummarize(true)"
    />

    <!-- YC 5: Chapter CLO Mapping Modal -->
    <Modal
      :is-open="showCLOMapModal"
      :title="`Ánh xạ CLO cho Chương ${chapter.chapter_index}`"
      @close="showCLOMapModal = false"
    >
      <div class="space-y-4">
        <p class="text-xs text-text-secondary leading-relaxed">
          Chọn đúng các Chuẩn đầu ra (CLO) thuộc chương này. Khi tóm tắt hoặc sinh câu hỏi cho chương, AI sẽ chỉ nạp các CLO đã chọn.
        </p>

        <div v-if="courseCLOs.length === 0" class="text-xs text-text-muted italic py-3">
          Môn học chưa có CLO nào.
        </div>
        <div v-else class="space-y-2 max-h-72 overflow-y-auto pr-1">
          <label
            v-for="clo in courseCLOs"
            :key="clo.id"
            class="flex items-start gap-3 p-3 rounded-xl border border-border bg-surface-container-low cursor-pointer hover:border-primary transition-colors"
          >
            <input
              type="checkbox"
              :checked="selectedChapterCLOIds.includes(clo.id)"
              class="mt-0.5 rounded border-outline text-primary focus:ring-primary"
              @change="toggleChapterCLO(clo.id)"
            />
            <div class="min-w-0 space-y-0.5">
              <div class="flex items-center gap-2">
                <Badge variant="primary">[{{ clo.code }}]</Badge>
              </div>
              <p class="text-xs text-text-primary leading-relaxed">{{ clo.description }}</p>
            </div>
          </label>
        </div>

        <div class="flex justify-end gap-2 pt-2">
          <Button variant="outline" size="sm" @click="showCLOMapModal = false">Hủy</Button>
          <Button
            variant="primary"
            size="sm"
            :is-loading="setChapterCLOsMutation.isPending.value"
            @click="saveChapterCLOMapping"
          >
            Lưu ánh xạ CLO
          </Button>
        </div>
      </div>
    </Modal>

    <!-- Chapter Exercise Custom Configuration Modal -->
    <ChapterQuizConfigModal
      v-if="courseId && chapter"
      :is-open="showQuizConfigModal"
      :course-id="courseId"
      :chapter-id="chapter.id"
      :chapter-index="chapter.chapter_index"
      :chapter-title="chapter.title"
      @close="showQuizConfigModal = false"
      @submit="handleGenerateChapterQuiz"
    />
  </article>
</template>
