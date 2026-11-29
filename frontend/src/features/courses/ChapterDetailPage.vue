<script setup lang="ts">
import { computed, ref, watch } from 'vue';
import { RouterLink, useRoute, useRouter } from 'vue-router';
import {
  AlertCircle,
  ArrowLeft,
  ArrowRight,
  BookOpen,
  CheckCircle2,
  ClipboardList,
  Layers,
  Play,
  RotateCw,
  Sparkles,
  Tag,
} from 'lucide-vue-next';
import type { PracticeQuestionBankDTO } from '../../types';
import AIMarkdown from '../../components/ui/AIMarkdown.vue';
import Badge from '../../components/ui/Badge.vue';
import Button from '../../components/ui/Button.vue';
import Card from '../../components/ui/Card.vue';
import Modal from '../../components/ui/Modal.vue';
import Skeleton from '../../components/ui/Skeleton.vue';
import { useUIStore } from '../../stores/ui';
import { usePracticeAttempts } from '../practice/composables';
import InlineSummaryEditor from './components/InlineSummaryEditor.vue';
import FinalExamPromptModal from './components/FinalExamPromptModal.vue';
import {
  useAcknowledgeFinalExamPrompt,
  useChapterCLOs,
  useCourse,
  useCourseChapterDetail,
  useCourseChapters,
  useCourseCLOs,
  useCourseQuestionBanks,
  useEditChapterSummary,
  useGenerateCustomQuestionBank,
  useSetChapterCLOs,
  useStartPracticeAttempt,
  useSummarizeChapter,
} from './composables';

const route = useRoute();
const router = useRouter();
const uiStore = useUIStore();

const courseId = computed(() =>
  typeof route.params.courseId === 'string' ? route.params.courseId : undefined,
);
const chapterId = computed(() =>
  typeof route.params.chapterId === 'string' ? route.params.chapterId : undefined,
);

const {
  data: chapter,
  isLoading,
  isError,
  refetch,
} = useCourseChapterDetail(courseId, chapterId);

const { data: course } = useCourse(courseId);
const { data: chapterListData } = useCourseChapters(courseId);
const { data: courseClosData } = useCourseCLOs(courseId);
const { data: chapterClosData } = useChapterCLOs(courseId, chapterId);
const { data: questionBanksData } = useCourseQuestionBanks(courseId);
const { data: attemptsData } = usePracticeAttempts();

const summarizeChapterMutation = useSummarizeChapter();
const editChapterSummaryMutation = useEditChapterSummary();
const setChapterClosMutation = useSetChapterCLOs();
const generateCustomQuizMutation = useGenerateCustomQuestionBank();
const startAttemptMutation = useStartPracticeAttempt();
const ackFinalPromptMutation = useAcknowledgeFinalExamPrompt();

const chapters = computed(() => chapterListData.value?.items ?? []);
const courseClos = computed(() => courseClosData.value ?? []);
const chapterClos = computed(() => chapterClosData.value ?? []);

const hasDetailedSummary = computed(() =>
  Boolean(chapter.value?.detailed_summary?.trim()),
);
const isChapterGenerating = computed(
  () =>
    chapter.value?.status === 'generating' ||
    summarizeChapterMutation.isPending.value,
);
const keyTopics = computed(() =>
  Array.isArray(chapter.value?.key_topics) ? chapter.value!.key_topics : [],
);
const keyConcepts = computed(() =>
  Array.isArray(chapter.value?.key_concepts) ? chapter.value!.key_concepts : [],
);

// Existing exercise banks belonging to this chapter (newest first)
const chapterBanks = computed(() => {
  const ch = chapter.value;
  if (!ch) return [];
  return (questionBanksData.value?.data ?? [])
    .filter((b) => {
      const isActive = !b.status || b.status.toUpperCase() === 'ACTIVE';
      const qCount = b.question_count ?? b.questions?.length ?? 0;
      if (!isActive || qCount <= 0) return false;
      return (
        (b.preset_type === 'chapter_review' || b.bank_type === 'chapter') &&
        b.chapter_index === ch.chapter_index
      );
    })
    .sort((a, b) => new Date(b.created_at).getTime() - new Date(a.created_at).getTime());
});

// Entry Point 1 (Mục 3.1 & Audit #30): Always show "Tạo bài tập" when chapter summary is completed
const canCreateExercise = computed(
  () => hasDetailedSummary.value && !isChapterGenerating.value,
);

// Overwrite confirmation triggered by backend 409
const confirmOverwriteExternal = ref(false);

// Newly created bank banner (lets user click "Làm bài ngay" explicitly instead of auto-redirecting)
const newlyCreatedBank = ref<PracticeQuestionBankDTO | null>(null);

// Quiz config modal state (Entry Point 1 — YC 11 unlimited generation)
const isQuizModalOpen = ref(false);
const quizMcqCount = ref(5);
const quizShortCount = ref(2);
const quizEssayCount = ref(0);
const quizDifficulty = ref<'easy' | 'medium' | 'hard'>('medium');
const totalQuizCount = computed(
  () => quizMcqCount.value + quizShortCount.value + quizEssayCount.value,
);

// CLO tagging modal state
const isCloModalOpen = ref(false);
const selectedCloIds = ref<string[]>([]);

// Final Exam Prompt Modal (Mục 3.3)
const isFinalPromptDismissedLocally = ref(false);
const completedChaptersCount = computed(
  () =>
    chapters.value.filter(
      (c) => c.has_summary || c.status === 'completed' || c.status === 'ready',
    ).length,
);
const shouldShowFinalExamModal = computed(
  () =>
    !isFinalPromptDismissedLocally.value &&
    chapters.value.length > 0 &&
    completedChaptersCount.value === chapters.value.length &&
    Boolean(course.value) &&
    !course.value?.final_exam_prompted_at,
);

watch([courseId, chapterId], () => {
  confirmOverwriteExternal.value = false;
  isQuizModalOpen.value = false;
  isCloModalOpen.value = false;
  newlyCreatedBank.value = null;
});

const openCloModal = () => {
  selectedCloIds.value = chapterClos.value.map((c) => c.id);
  isCloModalOpen.value = true;
};

const toggleSelectedClo = (cloId: string) => {
  if (selectedCloIds.value.includes(cloId)) {
    selectedCloIds.value = selectedCloIds.value.filter((id) => id !== cloId);
  } else {
    selectedCloIds.value = [...selectedCloIds.value, cloId];
  }
};

const handleSaveChapterCLOs = () => {
  if (!chapter.value || setChapterClosMutation.isPending.value) return;
  setChapterClosMutation.mutate(
    {
      courseId: chapter.value.course_id,
      chapterId: chapter.value.id,
      cloIds: selectedCloIds.value,
    },
    {
      onSuccess: () => {
        isCloModalOpen.value = false;
        uiStore.addToast({
          title: 'Đã cập nhật CLO của chương',
          variant: 'success',
        });
      },
      onError: (err) => {
        uiStore.addToast({
          title: 'Cập nhật CLO thất bại',
          description: err instanceof Error ? err.message : 'Vui lòng thử lại.',
          variant: 'error',
        });
      },
    },
  );
};

const handleSummarizeChapter = (confirmOverwrite = false) => {
  if (!chapter.value || summarizeChapterMutation.isPending.value) return;
  summarizeChapterMutation.mutate(
    {
      courseId: chapter.value.course_id,
      chapterId: chapter.value.id,
      confirm_overwrite: confirmOverwrite,
    },
    {
      onSuccess: () => {
        confirmOverwriteExternal.value = false;
        uiStore.addToast({
          title: 'Đã tóm tắt xong chương học',
          description: `Nội dung chi tiết cho Chương ${chapter.value?.chapter_index} đã sẵn sàng.`,
          variant: 'success',
        });
      },
      onError: (err: unknown) => {
        const status = (err as { status?: number })?.status;
        if (status === 409) {
          confirmOverwriteExternal.value = true;
          return;
        }
        uiStore.addToast({
          title: 'Không thể tóm tắt chương',
          description:
            err instanceof Error && err.message
              ? err.message
              : 'Hệ thống AI tạm thời quá tải. Vui lòng thử lại sau.',
          variant: 'error',
        });
      },
    },
  );
};

const handleSaveEditedSummary = (newSummary: string) => {
  if (!chapter.value || editChapterSummaryMutation.isPending.value) return;
  editChapterSummaryMutation.mutate(
    {
      courseId: chapter.value.course_id,
      chapterId: chapter.value.id,
      payload: { detailed_summary: newSummary },
    },
    {
      onSuccess: () => {
        uiStore.addToast({
          title: 'Đã lưu chỉnh sửa tóm tắt',
          description: 'Các lần sinh bài tập sau sẽ ưu tiên đọc nội dung bạn đã sửa.',
          variant: 'success',
        });
      },
      onError: (err) => {
        uiStore.addToast({
          title: 'Lưu chỉnh sửa thất bại',
          description: err instanceof Error ? err.message : 'Vui lòng thử lại.',
          variant: 'error',
        });
      },
    },
  );
};

const handleCreateChapterQuiz = () => {
  if (!chapter.value || generateCustomQuizMutation.isPending.value) return;
  if (totalQuizCount.value < 1 || totalQuizCount.value > 30) {
    uiStore.addToast({
      title: 'Số lượng câu hỏi không hợp lệ',
      description: 'Tổng số câu hỏi cho mỗi đề phải từ 1 đến 30 câu.',
      variant: 'warning',
    });
    return;
  }

  generateCustomQuizMutation.mutate(
    {
      course_id: chapter.value.course_id,
      chapter_ids: [chapter.value.id],
      num_multiple_choice: quizMcqCount.value,
      num_short_answer: quizShortCount.value,
      num_essay: quizEssayCount.value,
      difficulty: quizDifficulty.value,
      preset_type: 'chapter_review',
    },
    {
      onSuccess: (bank) => {
        isQuizModalOpen.value = false;
        newlyCreatedBank.value = bank;
        const actualCount = bank.question_count ?? bank.questions?.length ?? totalQuizCount.value;
        uiStore.addToast({
          title: 'Đã tạo bài tập theo chương',
          description: `Bộ đề "${bank.name}" (${actualCount} câu) đã sẵn sàng. Bấm "Làm bài ngay" khi bạn muốn bắt đầu.`,
          variant: 'success',
        });
      },
      onError: (err) => {
        uiStore.addToast({
          title: 'Không thể tạo bài tập',
          description: err instanceof Error ? err.message : 'Vui lòng thử lại sau.',
          variant: 'error',
        });
      },
    },
  );
};

const handleStartBankPractice = (bankId: string) => {
  // Audit #32: resume active/grading attempt instead of creating a duplicate attempt
  const existingActive = (attemptsData.value?.data ?? []).find(
    (a) =>
      a.bank_id === bankId &&
      (a.status === 'in_progress' || a.status === 'grading'),
  );
  if (existingActive) {
    void router.push(`/practice/${bankId}/attempt?attempt_id=${existingActive.id}`);
    return;
  }

  startAttemptMutation.mutate(bankId, {
    onSuccess: (res) => {
      void router.push(`/practice/${bankId}/attempt?attempt_id=${res.attempt_id}`);
    },
    onError: () => {
      void router.push(`/practice/${bankId}/attempt`);
    },
  });
};

const handleFinalPromptCreateNow = () => {
  if (!courseId.value) return;
  isFinalPromptDismissedLocally.value = true;
  const targetCourseId = courseId.value;
  ackFinalPromptMutation.mutate(targetCourseId, {
    onSettled: () => {
      void router.push(`/practice?course_id=${targetCourseId}&preset=final`);
    },
  });
};

const handleFinalPromptLater = () => {
  isFinalPromptDismissedLocally.value = true;
  if (courseId.value) {
    ackFinalPromptMutation.mutate(courseId.value);
  }
};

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

    <!-- Chapter Header -->
    <Card class="space-y-4">
      <div class="flex flex-wrap items-center justify-between gap-2">
        <div class="flex flex-wrap items-center gap-2">
          <Badge variant="lavender">Chương {{ chapter.chapter_index }}</Badge>
          <Badge variant="neutral">
            {{ chapter.source_mode === 'textbook_toc' ? 'Mục lục giáo trình' : 'Bài giảng' }}
          </Badge>
          <Badge v-if="pageRangeLabel" variant="neutral">{{ pageRangeLabel }}</Badge>
          <Badge v-if="isChapterGenerating" variant="warning">Đang tóm tắt...</Badge>
          <Badge v-else-if="chapter.is_edited" variant="warning">Đã chỉnh sửa</Badge>
          <Badge v-else-if="hasDetailedSummary" variant="success">Đã tóm tắt</Badge>
          <Badge v-else variant="neutral">Chờ tóm tắt</Badge>
        </div>

        <Button
          v-if="courseClos.length > 0"
          variant="ghost"
          size="sm"
          @click="openCloModal"
        >
          <template #leftIcon>
            <Tag class="w-3.5 h-3.5" />
          </template>
          Gắn CLO
        </Button>
      </div>

      <h1 class="text-xl sm:text-2xl font-bold text-text-primary leading-snug">
        {{ chapter.title }}
      </h1>

      <p
        v-if="chapter.short_description"
        class="text-sm sm:text-base text-text-secondary leading-relaxed"
      >
        {{ chapter.short_description }}
      </p>

      <!-- Mapped CLO Badges (YC 5) -->
      <div v-if="chapterClos.length > 0" class="flex flex-wrap items-center gap-1.5 pt-1">
        <span class="text-xs font-semibold text-text-muted mr-1">Chuẩn đầu ra:</span>
        <Badge
          v-for="clo in chapterClos"
          :key="clo.id"
          variant="primary"
          :title="clo.description"
        >
          [{{ clo.code }}]
        </Badge>
      </div>

      <!-- Primary Chapter Actions: Phương án A Summarize + Entry Point 1 Create Exercise -->
      <div class="flex flex-wrap items-center gap-2.5 pt-2 border-t border-border">
        <Button
          v-if="!hasDetailedSummary"
          variant="primary"
          size="md"
          :is-loading="isChapterGenerating"
          :disabled="isChapterGenerating"
          @click="handleSummarizeChapter(false)"
        >
          <template #leftIcon>
            <Sparkles class="w-4 h-4" />
          </template>
          {{ isChapterGenerating ? 'AI đang tóm tắt chương...' : 'Tóm tắt chương này' }}
        </Button>

        <template v-else>
          <!-- Entry Point 1 (Mục 3.1 & YC 11): Always available to create new exercises -->
          <Button
            v-if="canCreateExercise"
            variant="primary"
            size="sm"
            @click="isQuizModalOpen = true"
          >
            <template #leftIcon>
              <ClipboardList class="w-4 h-4" />
            </template>
            Tạo bài tập
          </Button>

          <Button
            v-if="chapterBanks.length > 0"
            variant="outline"
            size="sm"
            :is-loading="startAttemptMutation.isPending.value"
            @click="handleStartBankPractice(chapterBanks[0].id)"
          >
            <template #leftIcon>
              <Play class="w-3.5 h-3.5" />
            </template>
            Làm bài ngay ({{ chapterBanks.length }} đề)
          </Button>
        </template>
      </div>
    </Card>

    <!-- Newly Created Chapter Quiz Ready Banner (user clicks "Làm bài ngay" explicitly) -->
    <div
      v-if="newlyCreatedBank"
      role="status"
      class="rounded-2xl bg-success-container/70 border border-success-border px-5 py-4 flex flex-col sm:flex-row sm:items-center justify-between gap-3"
    >
      <div class="flex items-start gap-3 min-w-0">
        <CheckCircle2 class="w-5 h-5 text-success shrink-0 mt-0.5" aria-hidden="true" />
        <div class="min-w-0">
          <p class="text-sm font-bold text-on-success-container truncate">
            Đã tạo xong: {{ newlyCreatedBank.name }}
          </p>
          <p class="text-xs text-text-secondary mt-0.5">
            Gồm {{ newlyCreatedBank.question_count ?? newlyCreatedBank.questions?.length ?? 0 }} câu hỏi · Đã lưu vào mục <strong>Bài tập theo chương</strong>.
          </p>
        </div>
      </div>
      <div class="flex items-center gap-2 shrink-0">
        <Button
          variant="primary"
          size="sm"
          :is-loading="startAttemptMutation.isPending.value"
          @click="handleStartBankPractice(newlyCreatedBank.id)"
        >
          <template #leftIcon>
            <Play class="w-3.5 h-3.5" />
          </template>
          Làm bài ngay
        </Button>
        <Button variant="ghost" size="sm" @click="newlyCreatedBank = null">
          Đóng
        </Button>
      </div>
    </div>

    <!-- Pending Chapter On-Demand Summarize Card (QĐ #8 Phương án A) -->
    <Card
      v-if="!hasDetailedSummary && keyTopics.length === 0 && keyConcepts.length === 0"
      class="p-8 text-center space-y-4 rounded-2xl"
    >
      <BookOpen class="w-10 h-10 text-primary-text mx-auto" aria-hidden="true" />
      <div class="space-y-1.5 max-w-md mx-auto">
        <h2 class="text-base font-bold text-text-primary">
          Chương này chưa được tóm tắt chi tiết
        </h2>
        <p class="text-xs sm:text-sm text-text-secondary leading-relaxed">
          Theo chế độ tiết kiệm token, hệ thống chỉ tóm tắt từng chương khi bạn cần học. Bấm nút bên dưới để AI trích xuất tóm tắt chi tiết, chủ đề trọng tâm và khái niệm cốt lõi cho Chương {{ chapter.chapter_index }}.
        </p>
      </div>
      <div class="flex flex-wrap items-center justify-center gap-3 pt-1">
        <Button
          variant="primary"
          size="md"
          :is-loading="isChapterGenerating"
          :disabled="isChapterGenerating"
          @click="handleSummarizeChapter(false)"
        >
          <template #leftIcon>
            <Sparkles class="w-4 h-4" />
          </template>
          {{ isChapterGenerating ? 'Đang tóm tắt chương...' : 'Tóm tắt chương này' }}
        </Button>
      </div>
    </Card>

    <template v-else>
      <!-- Detailed Summary with Inline Editor & Overwrite Guard (YC 1 & YC 4) -->
      <Card v-if="hasDetailedSummary" class="space-y-4">
        <InlineSummaryEditor
          :content="chapter.detailed_summary"
          title="Tóm tắt chi tiết kiến thức"
          :is-edited="Boolean(chapter.is_edited)"
          :is-saving="editChapterSummaryMutation.isPending.value"
          :is-regenerating="isChapterGenerating"
          :confirm-overwrite-external="confirmOverwriteExternal"
          regenerate-label="Tóm tắt lại"
          @save="handleSaveEditedSummary"
          @regenerate="handleSummarizeChapter"
          @dismiss-overwrite="confirmOverwriteExternal = false"
        />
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
            class="p-4 rounded-xl bg-surface-container-low border border-border space-y-1.5"
          >
            <h3 class="text-sm font-semibold text-primary-text">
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

    <!-- Quick Create Chapter Exercise Modal (Entry Point 1) -->
    <Modal
      :is-open="isQuizModalOpen"
      :title="`Tạo bài tập — Chương ${chapter.chapter_index}`"
      max-width-class="max-w-md"
      @close="isQuizModalOpen = false"
    >
      <div class="space-y-4">
        <p class="text-xs text-text-secondary leading-relaxed">
          Sinh bộ đề mới cho chương này (tối đa 30 câu/lần, tự động lọc câu trùng lặp và giữ nguyên các đề cũ).
        </p>

        <div class="grid grid-cols-3 gap-3">
          <div>
            <label class="block text-xs font-semibold text-text-primary mb-1" for="q-mcq">
              Trắc nghiệm
            </label>
            <input
              id="q-mcq"
              v-model.number="quizMcqCount"
              type="number"
              min="0"
              max="30"
              class="w-full rounded-lg border border-border bg-surface px-3 py-2 text-sm text-text-primary tabular-nums focus:outline-none focus:ring-2 focus:ring-primary"
            />
          </div>
          <div>
            <label class="block text-xs font-semibold text-text-primary mb-1" for="q-short">
              Trả lời ngắn
            </label>
            <input
              id="q-short"
              v-model.number="quizShortCount"
              type="number"
              min="0"
              max="20"
              class="w-full rounded-lg border border-border bg-surface px-3 py-2 text-sm text-text-primary tabular-nums focus:outline-none focus:ring-2 focus:ring-primary"
            />
          </div>
          <div>
            <label class="block text-xs font-semibold text-text-primary mb-1" for="q-essay">
              Tự luận
            </label>
            <input
              id="q-essay"
              v-model.number="quizEssayCount"
              type="number"
              min="0"
              max="10"
              class="w-full rounded-lg border border-border bg-surface px-3 py-2 text-sm text-text-primary tabular-nums focus:outline-none focus:ring-2 focus:ring-primary"
            />
          </div>
        </div>

        <div>
          <label class="block text-xs font-semibold text-text-primary mb-1" for="q-diff">
            Độ khó
          </label>
          <select
            id="q-diff"
            v-model="quizDifficulty"
            class="w-full rounded-lg border border-border bg-surface px-3 py-2 text-sm text-text-primary focus:outline-none focus:ring-2 focus:ring-primary"
          >
            <option value="easy">Cơ bản</option>
            <option value="medium">Trung bình</option>
            <option value="hard">Nâng cao</option>
          </select>
        </div>

        <p class="text-xs font-semibold text-text-secondary">
          Tổng số câu:
          <span :class="totalQuizCount < 1 || totalQuizCount > 30 ? 'text-error' : 'text-primary-text'">
            {{ totalQuizCount }} / 30 câu
          </span>
        </p>
      </div>

      <template #footer>
        <Button
          variant="outline"
          size="md"
          :disabled="generateCustomQuizMutation.isPending.value"
          @click="isQuizModalOpen = false"
        >
          Hủy
        </Button>
        <Button
          variant="primary"
          size="md"
          :disabled="totalQuizCount < 1 || totalQuizCount > 30"
          :is-loading="generateCustomQuizMutation.isPending.value"
          @click="handleCreateChapterQuiz"
        >
          <template #leftIcon>
            <Sparkles class="w-4 h-4" />
          </template>
          Tạo bài tập
        </Button>
      </template>
    </Modal>

    <!-- Chapter CLO Mapping Modal (YC 5) -->
    <Modal
      :is-open="isCloModalOpen"
      :title="`Gắn CLO cho Chương ${chapter.chapter_index}`"
      max-width-class="max-w-lg"
      @close="isCloModalOpen = false"
    >
      <div class="space-y-2.5 max-h-[360px] overflow-y-auto pr-1">
        <label
          v-for="clo in courseClos"
          :key="clo.id"
          class="flex items-start gap-3 p-3 rounded-xl border border-border bg-surface-container-low/50 cursor-pointer hover:border-primary transition-colors"
        >
          <input
            type="checkbox"
            :checked="selectedCloIds.includes(clo.id)"
            class="mt-0.5 rounded border-border text-primary focus:ring-primary"
            @change="toggleSelectedClo(clo.id)"
          />
          <div class="min-w-0">
            <Badge variant="primary">{{ clo.code }}</Badge>
            <p class="text-xs text-text-primary mt-1 leading-relaxed">{{ clo.description }}</p>
          </div>
        </label>
      </div>

      <template #footer>
        <Button variant="outline" size="sm" @click="isCloModalOpen = false">Hủy</Button>
        <Button
          variant="primary"
          size="sm"
          :is-loading="setChapterClosMutation.isPending.value"
          @click="handleSaveChapterCLOs"
        >
          Lưu ánh xạ CLO
        </Button>
      </template>
    </Modal>

    <!-- One-time Final Exam Prompt Modal (Mục 3.3) -->
    <FinalExamPromptModal
      :is-open="shouldShowFinalExamModal"
      :course-name="course?.name || chapter.course_title || 'môn học'"
      :completed-chapters="completedChaptersCount"
      :total-chapters="chapters.length"
      :is-loading="ackFinalPromptMutation.isPending.value"
      @create-now="handleFinalPromptCreateNow"
      @later="handleFinalPromptLater"
    />
  </article>
</template>
