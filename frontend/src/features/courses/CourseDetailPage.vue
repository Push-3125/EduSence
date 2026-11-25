<script setup lang="ts">
import { computed, ref, watch } from 'vue';
import { RouterLink, useRoute, useRouter } from 'vue-router';
import {
  ArrowLeft,
  FileText,
  Sparkles,
  Upload,
  Download,
  AlertCircle,
  RotateCw,
  ChevronRight,
  ChevronDown,
  ChevronUp,
  Folder,
  HelpCircle,
  Play,
  CheckSquare,
  CheckCircle2,
  Lock,
  Trash2,
} from 'lucide-vue-next';
import { useMutation, useQueryClient } from '@tanstack/vue-query';
import * as documentsApi from '../../api/documents';
import * as assignmentsApi from '../../api/assignments';
import ConfirmDialog from '../../components/ui/ConfirmDialog.vue';
import Card from '../../components/ui/Card.vue';
import Badge from '../../components/ui/Badge.vue';
import Button from '../../components/ui/Button.vue';
import Tabs from '../../components/ui/Tabs.vue';
import Modal from '../../components/ui/Modal.vue';
import Skeleton from '../../components/ui/Skeleton.vue';
import AIMarkdown from '../../components/ui/AIMarkdown.vue';
import InlineSummaryEditor from '../../components/ui/InlineSummaryEditor.vue';
import DocumentPreviewThumbnail from '../../components/ui/DocumentPreviewThumbnail.vue';
import { EDUSENSE_3D_ASSETS } from '../../components/ui/edusenseAssets';
import { useUIStore } from '../../stores/ui';
import { useUploadQueue } from '../documents/useUploadQueue';
import UploadQueueTray from '../documents/UploadQueueTray.vue';
import DropzoneArea from '../documents/DropzoneArea.vue';
import DocumentSummaryModal from '../documents/DocumentSummaryModal.vue';
import ExportExamModal from '../practice/components/ExportExamModal.vue';
import {
  useCourse,
  useCourseChapters,
  useCourseDocuments,
  useUploadCourseDocument,
  useRetryDocument,
  useCourseSummary,
  useGenerateCourseSummary,
  useUpdateCourseSummary,
  useCourseQuestionBanks,
  useBankAttempts,
  useStartPracticeAttempt,
  useCourseAssignments,
  useCourseExams,
} from './composables';
import { usePracticeAttempts } from '../practice/composables';
import { getCompletedBankIds, getExamUnlockStatus } from '../practice/examUnlockUtils';
import {
  DOCUMENT_ROLE_OPTIONS,
  groupDocumentsByFolder,
  normalizeCourseChaptersList,
  resolveSyllabusBannerState,
  type AttemptDetailDTO,
  type AssignmentData,
  type DocumentData,
  type DocumentRole,
  type PracticeQuestionBankDTO,
} from '../../types';

const formatProjectTitle = (title: string): string => {
  const cleaned = title
    .trim()
    .replace(/^đồ\s*án(?:\s+(?:môn\s*học|cá\s*nhân|học\s*phần))?\s*[:\-–]?\s*/i, '')
    .trim();
  return cleaned ? `Đồ án: ${cleaned}` : 'Đồ án cá nhân';
};

const getShortProjectExcerpt = (description?: string | null): string => {
  if (!description) return '';
  return description
    .replace(/#{1,6}\s*/g, '')
    .replace(/\*\*/g, '')
    .replace(/\|[^\n]*\|/g, ' ')
    .replace(/`+/g, '')
    .replace(/\s+/g, ' ')
    .trim();
};

const route = useRoute();
const router = useRouter();
const queryClient = useQueryClient();
const uiStore = useUIStore();
const uploadQueue = useUploadQueue();

const id = computed(() => (typeof route.params.id === 'string' ? route.params.id : undefined));

const activeTab = ref<'summary' | 'materials' | 'assignments' | 'exams'>('summary');
const uploadRole = ref<DocumentRole>('lecture');
const isUploadModalOpen = ref(false);
const expandedMaterialFolders = ref<Record<string, boolean>>({});
const selectedBank = ref<PracticeQuestionBankDTO | null>(null);
const selectedAssignment = ref<AssignmentData | null>(null);
const pollStartTime = ref<number | null>(null);
const pollTimedOut = ref(false);
const docToDelete = ref<DocumentData | null>(null);
const isSubmitting = ref(false);
const showAllConcepts = ref(false);
const expandedPracticeGroup = ref<'chapter' | 'midterm' | 'final' | 'other' | null>(null);
const exportTargetBank = ref<{ id: string; title: string } | null>(null);
const summaryModalDoc = ref<DocumentData | null>(null);
const courseOverviewError = ref<string | null>(null);
const isOverwriteConfirmOpen = ref(false);

// Reset state cục bộ khi chuyển sang môn học khác
watch(id, () => {
  activeTab.value = 'summary';
  isUploadModalOpen.value = false;
  expandedMaterialFolders.value = {};
  selectedBank.value = null;
  selectedAssignment.value = null;
  pollStartTime.value = null;
  pollTimedOut.value = false;
  docToDelete.value = null;
  isSubmitting.value = false;
  showAllConcepts.value = false;
  expandedPracticeGroup.value = null;
});

const toggleMaterialFolder = (roleKey: DocumentRole) => {
  expandedMaterialFolders.value = {
    ...expandedMaterialFolders.value,
    [roleKey]: !expandedMaterialFolders.value[roleKey],
  };
};

const { data: course, isLoading: isCourseLoading, isError: isCourseError } = useCourse(id);
const { data: chapterListData, isLoading: isChaptersLoading } = useCourseChapters(id);
const { data: documentsData, isLoading: isDocsLoading } = useCourseDocuments(id);
const { data: assignmentsData } = useCourseAssignments(id);
const { data: examsData } = useCourseExams(id);

const documents = computed(() => documentsData.value?.items ?? []);
const readyDocs = computed(() => documents.value.filter((d) => d.status === 'embedded'));
const hasReadyDocs = computed(() => readyDocs.value.length > 0);

const { data: summary, isLoading: isSummaryLoading } = useCourseSummary(id, {
  enabled: computed(() => Boolean(id.value)),
  refetchInterval: (query) => {
    const status = query.state.data?.status;
    if (status === 'generating' && !pollTimedOut.value) {
      return 5000;
    }
    return false;
  },
});

const uploadDocMutation = useUploadCourseDocument();
const retryDocMutation = useRetryDocument();
const deleteDocMutation = useMutation({
  mutationFn: (documentId: string) => documentsApi.deleteDocument(documentId),
  onSuccess: () => {
    void queryClient.invalidateQueries({ queryKey: ['documents'] });
    if (id.value) {
      void queryClient.invalidateQueries({ queryKey: ['courses', id.value] });
      void queryClient.invalidateQueries({ queryKey: ['courses', id.value, 'summary'] });
    }
    uiStore.addToast({
      title: 'Xóa tài liệu thành công',
      description: `Tài liệu "${docToDelete.value?.title || docToDelete.value?.original_file_name}" đã được xóa khỏi hệ thống.`,
      variant: 'success',
    });
    docToDelete.value = null;
  },
  onError: (err: unknown) => {
    const msg = err instanceof Error ? err.message : undefined;
    uiStore.addToast({
      title: 'Xóa tài liệu thất bại',
      description: msg || 'Không thể xóa tài liệu. Vui lòng thử lại.',
      variant: 'error',
    });
  },
});

const generateSummaryMutation = useGenerateCourseSummary();
const updateCourseSummaryMutation = useUpdateCourseSummary();
const startAttemptMutation = useStartPracticeAttempt();

const hasAnyEditedSummary = computed(
  () =>
    Boolean(summary.value?.is_edited) ||
    Boolean(chapterListData.value?.items?.some((ch) => ch.is_edited)),
);

const executeGenerateSummary = (forceRefresh = true, overwriteEdited = false) => {
  if (!id.value || isSubmitting.value || generateSummaryMutation.isPending.value) return;
  isOverwriteConfirmOpen.value = false;
  isSubmitting.value = true;
  generateSummaryMutation.mutate(
    {
      courseId: id.value,
      force_refresh: forceRefresh,
      overwrite_edited: overwriteEdited,
    },
    {
      onSuccess: () => {
        uiStore.addToast({
          title: 'Đã cập nhật tóm tắt môn học',
          description: 'AI đã tổng hợp xong nội dung các chương mới nhất cho môn học.',
          variant: 'success',
        });
      },
      onError: (err) => {
        uiStore.addToast({
          title: 'Không thể tóm tắt môn học',
          description:
            err instanceof Error && err.message
              ? err.message
              : 'Hệ thống AI tạm thời quá tải. Vui lòng thử lại sau.',
          variant: 'error',
        });
      },
      onSettled: () => {
        isSubmitting.value = false;
      },
    },
  );
};

const handleGenerateSummary = (forceRefresh = true) => {
  if (forceRefresh && hasAnyEditedSummary.value) {
    isOverwriteConfirmOpen.value = true;
    return;
  }
  executeGenerateSummary(forceRefresh, false);
};

const handleSaveCourseOverview = (newContent: string) => {
  if (!id.value) return;
  courseOverviewError.value = null;
  updateCourseSummaryMutation.mutate(
    {
      courseId: id.value,
      content: newContent,
    },
    {
      onSuccess: () => {
        uiStore.addToast({
          title: 'Đã lưu tổng quan học phần',
          description:
            'Bản tổng quan môn học đã được cập nhật và đồng bộ cho các luồng tạo đề tổng kết.',
          variant: 'success',
        });
      },
      onError: (err) => {
        courseOverviewError.value =
          err instanceof Error && err.message
            ? err.message
            : 'Không thể lưu tổng quan môn học. Vui lòng thử lại.';
      },
    },
  );
};

const isGenerating = computed(
  () =>
    summary.value?.status === 'generating' ||
    isSubmitting.value ||
    generateSummaryMutation.isPending.value,
);
const isCompleted = computed(
  () => summary.value?.status === 'completed' && Boolean(summary.value?.overview),
);
const hasSummary = computed(() => isCompleted.value);
const chapters = computed(() => summary.value?.chapters || []);
const keyConcepts = computed(() => summary.value?.key_concepts || []);
const visibleConcepts = computed(() =>
  showAllConcepts.value ? keyConcepts.value : keyConcepts.value.slice(0, 3),
);

const cachedChapters = computed(() => chapterListData.value?.items ?? []);
const displayChapters = computed(() =>
  normalizeCourseChaptersList(cachedChapters.value, chapters.value),
);
const syllabusBanner = computed(() =>
  resolveSyllabusBannerState({
    course: course.value,
    chapterList: chapterListData.value,
    summary: summary.value,
  }),
);
const hasSyllabus = computed(() => syllabusBanner.value.hasSyllabus);
const syllabusStatusMessage = computed(() => syllabusBanner.value.statusMessage);

watch([isGenerating, isCompleted], ([gen, comp]) => {
  if (gen && !pollTimedOut.value) {
    if (!pollStartTime.value) {
      pollStartTime.value = Date.now();
    } else if (Date.now() - pollStartTime.value > 120 * 1000) {
      pollTimedOut.value = true;
    }
  } else if (comp) {
    pollStartTime.value = null;
    pollTimedOut.value = false;
  }
});

const { data: questionBanksData, isLoading: isBanksLoading } = useCourseQuestionBanks(id);
const questionBanks = computed(() =>
  (questionBanksData.value?.data ?? []).filter((b) => {
    const isActive = !b.status || b.status.toUpperCase() === 'ACTIVE';
    const qCount = b.question_count ?? b.questions?.length ?? 0;
    return isActive && qCount > 0;
  }),
);

const { data: practiceAttemptsData } = usePracticeAttempts();
const completedBankIds = computed(() => getCompletedBankIds(practiceAttemptsData.value?.data));

const formatCourseBankTitle = (bank: PracticeQuestionBankDTO): string => {
  if ((bank.preset_type === 'chapter_review' || bank.bank_type === 'chapter') && bank.chapter_index) {
    return `Chương ${bank.chapter_index}`;
  }
  const clean = bank.name
    .replace(/^\[[^\]]+\]\s*/, '')
    .replace(/\s*-\s*Ôn tập theo chương$/i, '')
    .trim();
  return clean || bank.name;
};

const practiceGroups = computed(() => {
  const chapterBanks = [...questionBanks.value]
    .filter((b) => b.preset_type === 'chapter_review' || b.bank_type === 'chapter')
    .sort((a, b) => (a.chapter_index ?? 999) - (b.chapter_index ?? 999));
  const midtermBanks = questionBanks.value.filter((b) => b.preset_type === 'midterm');
  const finalBanks = questionBanks.value.filter(
    (b) => b.preset_type === 'final' && b.bank_type !== 'consolidated',
  );
  const otherBanks = questionBanks.value.filter(
    (b) =>
      b.preset_type !== 'chapter_review' &&
      b.bank_type !== 'chapter' &&
      b.preset_type !== 'midterm' &&
      !(b.preset_type === 'final' && b.bank_type !== 'consolidated'),
  );

  return [
    {
      key: 'chapter' as const,
      title: 'Bài tập theo chương',
      subtitle: `${chapterBanks.length} bài tập • Ôn tập củng cố từng chương`,
      banks: chapterBanks,
    },
    {
      key: 'midterm' as const,
      title: 'Bài thi Giữa kỳ',
      subtitle: `${midtermBanks.length} đề thi • Kiểm tra kiến thức nửa đầu học phần`,
      banks: midtermBanks,
    },
    {
      key: 'final' as const,
      title: 'Bài thi Cuối kỳ',
      subtitle: `${finalBanks.length} đề thi • Tổng hợp kiến thức toàn bộ học phần`,
      banks: finalBanks,
    },
    ...(otherBanks.length > 0
      ? [
          {
            key: 'other' as const,
            title: 'Bộ đề luyện tập khác',
            subtitle: `${otherBanks.length} bộ đề • Đề tự chọn & tổng hợp`,
            banks: otherBanks,
          },
        ]
      : []),
  ];
});

const selectedBankId = computed(() => selectedBank.value?.id);
const { data: bankAttemptsData } = useBankAttempts(selectedBankId);
const bankAttempts = computed(() => bankAttemptsData.value?.data ?? []);
const latestAttempt = computed<AttemptDetailDTO | undefined>(() => bankAttempts.value[0]);

const handleOpenAssignmentDetail = (as: AssignmentData) => {
  const hasFiles = Boolean(as.files && as.files.length > 0);
  if (as.status === 'pending' && !hasFiles) {
    selectedAssignment.value = { ...as, status: 'in_progress' };
    void assignmentsApi
      .patchAssignment(as.id, { status: 'in_progress' })
      .then(() => {
        void queryClient.invalidateQueries({ queryKey: ['assignments'] });
      })
      .catch(() => undefined);
  } else {
    selectedAssignment.value = as;
  }
};

const handleFilesSelected = (files: File[]) => {
  if (!files || files.length === 0 || !id.value) return;
  isUploadModalOpen.value = false;
  activeTab.value = 'materials';
  uploadQueue.enqueueFiles(files, id.value, uploadRole.value);
};

const openUploadModal = (role: DocumentRole = uploadRole.value) => {
  uploadRole.value = role;
  isUploadModalOpen.value = true;
};

const handleStartPractice = (bank: PracticeQuestionBankDTO) => {
  startAttemptMutation.mutate(bank.id, {
    onSuccess: (res) => {
      selectedBank.value = null;
      void router.push(`/practice/${bank.id}/attempt?attempt_id=${res.attempt_id}`);
    },
    onError: () => {
      selectedBank.value = null;
      void router.push(`/practice/${bank.id}/attempt`);
    },
  });
};

const getRoleLabel = (role?: string) => {
  const found = DOCUMENT_ROLE_OPTIONS.find((item) => item.value === role);
  return found ? found.label : 'Bài giảng từng buổi';
};

const cleanChapterTitle = (title: string) =>
  title.replace(/^(chương|chapter)\s*\d+\s*[:.\-–—]?\s*/i, '').trim() || title;

const formatScore = (score: number | string, maxScore?: number | null) => {
  const num = Number(score);
  return (maxScore && maxScore !== 10 ? (num / maxScore) * 10 : num).toFixed(1);
};
</script>

<template>
  <!-- Loading Skeleton -->
  <div v-if="isCourseLoading" class="space-y-6">
    <Skeleton class-name="h-4 w-40 rounded-md" />
    <Skeleton class-name="h-32 rounded-2xl" />
    <Skeleton class-name="h-12 rounded-xl" />
    <Skeleton class-name="h-80 rounded-2xl" />
  </div>

  <!-- Course Error State -->
  <div
    v-else-if="isCourseError || !course"
    class="bg-surface rounded-2xl p-10 border border-error-border text-center space-y-4 max-w-md mx-auto mt-8 shadow-[var(--elevation-card)]"
  >
    <AlertCircle class="w-10 h-10 text-error mx-auto" aria-hidden="true" />
    <h2 class="text-base font-bold text-text-primary">Không tìm thấy môn học</h2>
    <p class="text-xs text-text-secondary">Môn học không tồn tại hoặc đã bị gỡ bỏ.</p>
    <RouterLink to="/courses">
      <Button variant="primary" size="sm">Quay lại danh sách</Button>
    </RouterLink>
  </div>

  <!-- Main Workspace -->
  <div v-else class="space-y-6">
    <div class="flex items-center gap-2 text-xs">
      <RouterLink
        to="/courses"
        class="inline-flex items-center gap-1.5 text-primary-text hover:underline font-semibold py-1"
      >
        <ArrowLeft class="w-3.5 h-3.5" aria-hidden="true" />
        Quay lại Danh sách môn học
      </RouterLink>
    </div>

    <!-- Bento Workspace Header Card -->
    <div class="bg-surface p-6 sm:p-7 rounded-2xl border border-border shadow-[var(--elevation-card)] grid grid-cols-1 lg:grid-cols-12 gap-6 items-center">
      <div class="lg:col-span-8 space-y-2">
        <div class="flex items-center gap-2 flex-wrap">
          <Badge variant="lavender">{{ course.course_code || 'CHUNG' }}</Badge>
          <Badge variant="neutral">{{ course.semester }} - {{ course.academic_year }}</Badge>
          <Badge :variant="course.status === 'active' ? 'success' : 'neutral'">
            {{ course.status === 'active' ? 'Đang học' : 'Đã lưu trữ' }}
          </Badge>
          <Badge v-if="hasSyllabus" variant="success">Có Đề cương</Badge>
        </div>
        <h1 class="text-xl sm:text-2xl font-extrabold text-text-primary">{{ course.name }}</h1>
        <p class="text-xs sm:text-sm text-text-secondary font-medium">
          Người hướng dẫn / Giảng viên: {{ course.instructor || 'Tự học trực tuyến' }}
        </p>

        <div class="pt-2 flex flex-wrap items-center gap-3 text-xs font-semibold text-text-primary">
          <span class="px-3 py-1 rounded-xl bg-surface-container-low border border-border">
            Tài liệu sẵn sàng:
            <Skeleton v-if="isDocsLoading" class-name="inline-block h-3.5 w-8 align-middle ml-1 rounded" />
            <strong v-else class="text-primary-text">{{ readyDocs.length }}/{{ documents.length }}</strong>
          </span>
          <span class="px-3 py-1 rounded-xl bg-surface-container-low border border-border">
            Chương trọng tâm:
            <Skeleton v-if="isChaptersLoading && isSummaryLoading" class-name="inline-block h-3.5 w-6 align-middle ml-1 rounded" />
            <strong v-else class="text-primary-text">{{ displayChapters.length }}</strong>
          </span>
          <span class="px-3 py-1 rounded-xl bg-surface-container-low border border-border">
            Bộ đề AI:
            <Skeleton v-if="isBanksLoading" class-name="inline-block h-3.5 w-6 align-middle ml-1 rounded" />
            <strong v-else class="text-primary-text">{{ questionBanks.length }}</strong>
          </span>
        </div>
      </div>

      <div class="lg:col-span-4 flex flex-col sm:flex-row lg:flex-col items-stretch sm:items-center lg:items-end justify-between gap-3 bg-primary-container/50 p-4 rounded-2xl border border-primary-border">
        <div class="flex items-center gap-3">
          <img
            :src="EDUSENSE_3D_ASSETS.rag"
            alt="Minh họa RAG AI"
            class="w-12 h-12 rounded-xl object-cover border border-primary-border bg-surface-container dark:brightness-95 shrink-0"
          />
          <div class="text-left">
            <span class="text-[10px] font-mono font-bold uppercase text-on-primary-container block">
              Trợ lý RAG Môn học
            </span>
            <p class="text-xs font-bold text-text-primary">
              Hỏi đáp trực tiếp trên tài liệu môn này
            </p>
          </div>
        </div>

        <RouterLink :to="`/chat?course_id=${course.id}`" class="w-full sm:w-auto lg:w-full">
          <Button variant="primary" size="sm" class="w-full max-sm:min-h-[44px]">
            <template #leftIcon>
              <Sparkles class="w-4 h-4" />
            </template>
            Hỏi đáp AI môn này
          </Button>
        </RouterLink>
      </div>
    </div>

    <!-- Syllabus Fallback Banner -->
    <div
      v-if="!hasSyllabus && !isChaptersLoading && !isSummaryLoading && !isDocsLoading"
      role="status"
      class="rounded-2xl bg-warning-container border border-warning-border px-4 py-3 text-xs sm:text-sm text-on-warning-container flex items-start sm:items-center gap-2.5"
    >
      <AlertCircle class="w-4.5 h-4.5 shrink-0 mt-0.5 sm:mt-0 text-warning" aria-hidden="true" />
      <p class="font-medium leading-relaxed">
        {{ syllabusStatusMessage }}. Hãy tải lên Đề cương môn học để có đầu ra tóm tắt, bài tập và đồ án tốt nhất.
      </p>
    </div>

    <!-- Tabs Row -->
    <div class="flex flex-col sm:flex-row items-stretch sm:items-center justify-between gap-3">
      <Tabs
        :active-id="activeTab"
        :items="[
          { id: 'summary', label: 'Tóm tắt môn học (AI)' },
          { id: 'materials', label: 'Tài liệu học tập', badgeCount: isDocsLoading ? undefined : documents.length },
          { id: 'assignments', label: 'Bài tập', badgeCount: assignmentsData?.items?.length },
          { id: 'exams', label: 'Lịch thi', badgeCount: examsData?.total },
        ]"
        @change="(tab) => { activeTab = tab as any; }"
      />

      <Button
        variant="outline"
        size="md"
        :is-loading="uploadDocMutation.isPending.value"
        class="font-semibold whitespace-nowrap self-end sm:self-auto"
        @click="openUploadModal(uploadRole)"
      >
        <template #leftIcon>
          <Upload class="w-4 h-4 text-primary-text" />
        </template>
        Tải tài liệu lên
      </Button>
    </div>

    <!-- TAB 1: TÓM TẮT MÔN HỌC (AI) -->
    <div v-if="activeTab === 'summary'" class="space-y-6">
      <Card v-if="isSummaryLoading || isDocsLoading" class="w-full p-6 rounded-2xl space-y-4">
        <Skeleton class-name="h-6 w-1/3 rounded-lg" />
        <Skeleton class-name="h-20 w-full rounded-xl" />
        <Skeleton class-name="h-16 w-full rounded-xl" />
      </Card>

      <Card v-else-if="isGenerating && !pollTimedOut" class="w-full p-10 text-center rounded-2xl">
        <div class="max-w-md mx-auto space-y-4">
          <RotateCw
            class="w-10 h-10 text-primary-text mx-auto animate-spin motion-reduce:animate-none"
            :stroke-width="2"
            aria-hidden="true"
          />
          <h2 class="text-base font-extrabold text-text-primary">Đang chuẩn bị tóm tắt...</h2>
          <p class="text-xs text-text-secondary leading-relaxed">
            Hệ thống đang tự động trích xuất nội dung từ tài liệu khóa học. Quá trình này sẽ mất một vài giây.
          </p>
        </div>
      </Card>

      <template v-else-if="!isCompleted">
        <Card v-if="!hasReadyDocs" class="w-full p-10 text-center rounded-2xl">
          <div class="max-w-md mx-auto space-y-4">
            <img
              :src="EDUSENSE_3D_ASSETS.rag"
              alt="Tải tài liệu để AI tóm tắt"
              class="w-24 h-24 rounded-2xl object-cover mx-auto border border-primary-border shadow-xs"
            />
            <h2 class="text-base font-extrabold text-text-primary">
              Tải tài liệu lên để có thể tóm tắt môn học
            </h2>
            <p class="text-xs text-text-secondary leading-relaxed">
              Sau khi bạn tải lên tài liệu học tập (PDF/DOCX/PPTX) và hệ thống trích xuất xong, bạn có thể bấm nút Tóm tắt để AI tổng hợp toàn bộ môn học.
            </p>
            <div class="pt-2 flex justify-center">
              <Button variant="primary" size="md" @click="openUploadModal('lecture')">
                <template #leftIcon>
                  <Upload class="w-4 h-4" />
                </template>
                Tải tài liệu ngay
              </Button>
            </div>
          </div>
        </Card>

        <Card v-else class="w-full p-8 text-center rounded-2xl">
          <div class="max-w-md mx-auto space-y-4">
            <AlertCircle class="w-10 h-10 text-warning mx-auto" :stroke-width="2" aria-hidden="true" />
            <h2 class="text-base font-extrabold text-text-primary">
              Chưa có tóm tắt tổng quan môn học
            </h2>
            <p class="text-xs text-text-secondary leading-relaxed">
              Môn học đã có {{ readyDocs.length }} tài liệu sẵn sàng. Bạn có thể bấm nút dưới đây để tạo tóm tắt tổng quan cho toàn học phần.
            </p>
            <div class="pt-2 flex justify-center">
              <Button
                variant="primary"
                size="md"
                :disabled="isSubmitting || generateSummaryMutation.isPending.value"
                :is-loading="isSubmitting || generateSummaryMutation.isPending.value"
                @click="handleGenerateSummary(true)"
              >
                <template #leftIcon>
                  <Sparkles class="w-4 h-4" />
                </template>
                Tạo tóm tắt
              </Button>
            </div>
          </div>
        </Card>

        <Card v-if="displayChapters.length > 0" class="space-y-4 rounded-2xl">
          <div class="border-b border-border pb-3">
            <h2 class="text-base font-bold text-text-primary">
              Cấu trúc các chương trọng tâm ({{ displayChapters.length }})
            </h2>
            <p class="text-xs text-text-secondary mt-0.5">
              Chọn một chương bên dưới để xem tóm tắt chi tiết và khái niệm cốt lõi
            </p>
          </div>
          <div class="flex flex-col gap-4">
            <RouterLink
              v-for="chap in displayChapters"
              :key="chap.linkId"
              :to="`/courses/${course.id}/chapters/${chap.linkId}`"
              class="group w-full p-4 sm:p-5 rounded-xl border border-border bg-surface hover:border-primary hover:bg-surface-container-low transition-colors flex items-center justify-between gap-4 focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-primary"
            >
              <div class="min-w-0 space-y-1.5">
                <h3 class="text-sm sm:text-base font-semibold text-text-primary group-hover:text-primary-text transition-colors">
                  Chương {{ chap.chapter_index }}: {{ cleanChapterTitle(chap.title) }}
                </h3>
                <p v-if="chap.short_description" class="text-xs sm:text-sm text-text-secondary leading-relaxed line-clamp-3">
                  {{ chap.short_description }}
                </p>
              </div>
              <ChevronRight
                class="w-5 h-5 text-text-muted group-hover:text-primary-text shrink-0 transition-transform group-hover:translate-x-0.5 motion-reduce:transform-none"
                aria-hidden="true"
              />
            </RouterLink>
          </div>
        </Card>
      </template>

      <div v-else-if="hasSummary && summary" class="grid grid-cols-1 lg:grid-cols-12 gap-6">
        <Card class="lg:col-span-8 space-y-6 rounded-2xl">
          <InlineSummaryEditor
            :content="summary.overview"
            :is-edited="Boolean(summary.is_edited)"
            :updated-at="summary.updated_at"
            :is-saving="updateCourseSummaryMutation.isPending.value"
            :error-message="courseOverviewError"
            title="Tổng quan nội dung học phần"
            subtitle="Bản đồ tri thức và cấu trúc học thuật của môn học"
            unstyled-container
            @save="handleSaveCourseOverview"
            @cancel="courseOverviewError = null"
          >
            <template #headerActions>
              <button
                type="button"
                :disabled="isSubmitting || generateSummaryMutation.isPending.value"
                title="Tóm tắt lại toàn bộ tài liệu môn học"
                class="inline-flex items-center gap-1.5 px-3 py-1.5 min-h-[44px] sm:min-h-[36px] text-xs font-semibold text-primary-text border border-primary-border bg-primary-container/40 hover:bg-primary-container rounded-lg transition-colors cursor-pointer disabled:opacity-50 disabled:cursor-not-allowed focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-primary"
                @click="handleGenerateSummary(true)"
              >
                <RotateCw
                  :class="`w-3.5 h-3.5 ${
                    isSubmitting || generateSummaryMutation.isPending.value
                      ? 'animate-spin motion-reduce:animate-none'
                      : ''
                  }`"
                  aria-hidden="true"
                />
                <span>Tóm tắt lại</span>
              </button>
            </template>
          </InlineSummaryEditor>

          <div>
            <div class="flex items-center justify-between gap-2 mb-3">
              <h3 class="text-sm font-bold text-text-primary uppercase tracking-wider font-mono">
                Cấu trúc các chương trọng tâm
              </h3>
              <span class="text-xs text-text-muted font-medium">
                {{ displayChapters.length }} chương
              </span>
            </div>

            <div v-if="isChaptersLoading && displayChapters.length === 0" class="flex flex-col gap-4">
              <Skeleton class-name="h-24 w-full" />
              <Skeleton class-name="h-24 w-full" />
            </div>
            <p v-else-if="displayChapters.length === 0" class="text-xs text-text-secondary italic p-3">
              Chưa có thông tin chương học chi tiết.
            </p>
            <div v-else class="flex flex-col gap-4">
              <RouterLink
                v-for="chap in displayChapters"
                :key="chap.linkId"
                :to="`/courses/${course.id}/chapters/${chap.linkId}`"
                class="group w-full p-4 sm:p-5 rounded-xl border border-border bg-surface hover:border-primary hover:bg-surface-container-low transition-colors flex items-center justify-between gap-4 focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-primary"
              >
                <div class="min-w-0 space-y-1.5">
                  <div class="flex flex-wrap items-center gap-2">
                    <h4 class="text-sm sm:text-base font-semibold text-text-primary group-hover:text-primary-text transition-colors">
                      Chương {{ chap.chapter_index }}: {{ cleanChapterTitle(chap.title) }}
                    </h4>
                    <Badge v-if="chap.is_edited" variant="success">Đã chỉnh sửa</Badge>
                  </div>
                  <p v-if="chap.short_description" class="text-xs sm:text-sm text-text-secondary leading-relaxed line-clamp-3">
                    {{ chap.short_description }}
                  </p>
                </div>
                <ChevronRight
                  class="w-5 h-5 text-text-muted group-hover:text-primary-text shrink-0 transition-transform group-hover:translate-x-0.5 motion-reduce:transform-none"
                  aria-hidden="true"
                />
              </RouterLink>
            </div>
          </div>
        </Card>

        <Card class="lg:col-span-4 space-y-4 h-fit rounded-2xl">
          <div class="border-b border-border pb-3">
            <h3 class="text-base font-extrabold text-text-primary">
              Khái niệm cốt lõi
            </h3>
            <p class="text-xs text-text-secondary mt-0.5">Các khái niệm chính của môn học</p>
          </div>

          <div class="space-y-2.5">
            <p v-if="keyConcepts.length === 0" class="text-xs text-text-secondary italic p-3">
              Chưa có khái niệm cốt lõi nào được bóc tách.
            </p>
            <template v-else>
              <div
                v-for="(concept, idx) in visibleConcepts"
                :key="idx"
                class="p-3 rounded-xl bg-primary-container/50 border border-primary-border"
              >
                <div class="flex items-center justify-between gap-2">
                  <span class="text-xs font-bold text-on-primary-container block">
                    {{ concept.concept || concept.term || 'Khái niệm' }}
                  </span>
                  <span
                    v-if="concept.chapter_index"
                    class="text-[10px] font-mono font-bold text-primary-text bg-surface px-1.5 py-0.5 rounded shrink-0 whitespace-nowrap"
                  >
                    Chương {{ concept.chapter_index }}
                  </span>
                </div>
                <div class="text-xs text-text-primary mt-1 block leading-relaxed">
                  <AIMarkdown :content="concept.definition || 'Chưa có định nghĩa chi tiết.'" />
                </div>
              </div>

              <button
                v-if="keyConcepts.length > 3"
                type="button"
                :aria-expanded="showAllConcepts"
                class="w-full py-2 px-3 rounded-xl border border-border bg-surface hover:border-primary text-xs font-semibold text-primary-text flex items-center justify-center gap-1.5 transition-colors focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-primary"
                @click="showAllConcepts = !showAllConcepts"
              >
                <span>
                  {{ showAllConcepts ? 'Thu gọn' : `Xem tất cả (${keyConcepts.length} khái niệm)` }}
                </span>
                <ChevronUp v-if="showAllConcepts" class="w-4 h-4" aria-hidden="true" />
                <ChevronDown v-else class="w-4 h-4" aria-hidden="true" />
              </button>
            </template>
          </div>

          <div class="pt-4 border-t border-border space-y-2.5 text-xs text-text-secondary">
            <p>
              Bạn muốn làm rõ các khái niệm trên? Trợ lý AI đã được nhúng sẵn tài liệu của môn
              <strong class="text-text-primary">{{ course.name }}</strong>.
            </p>
            <RouterLink :to="`/chat?course_id=${course.id}`" class="block pt-1">
              <Button variant="secondary" size="md" class="w-full">
                <template #leftIcon>
                  <Sparkles class="w-4 h-4" />
                </template>
                Thảo luận sâu với AI
              </Button>
            </RouterLink>
          </div>
        </Card>
      </div>
    </div>

    <!-- TAB 2: TÀI LIỆU HỌC TẬP -->
    <div v-if="activeTab === 'materials'" class="space-y-4">
      <DropzoneArea
        :document-role="uploadRole"
        :course-title="course.name"
        class-name="mb-4"
        @update:document-role="uploadRole = $event"
        @files-selected="handleFilesSelected"
      />

      <div class="space-y-3">
        <div
          v-for="folder in groupDocumentsByFolder(documents)"
          :key="folder.key"
          class="bg-surface rounded-2xl border border-border overflow-hidden shadow-[var(--elevation-card)]"
        >
          <div
            role="button"
            tabindex="0"
            :aria-expanded="Boolean(expandedMaterialFolders[folder.key])"
            class="flex items-center justify-between gap-3 px-5 py-4 cursor-pointer hover:bg-surface-container-low/60 transition-colors"
            @click="toggleMaterialFolder(folder.key)"
            @keydown.enter.prevent="toggleMaterialFolder(folder.key)"
            @keydown.space.prevent="toggleMaterialFolder(folder.key)"
          >
            <div class="flex items-center gap-3 min-w-0">
              <ChevronDown
                v-if="expandedMaterialFolders[folder.key]"
                class="w-4 h-4 text-text-secondary shrink-0"
                aria-hidden="true"
              />
              <ChevronRight
                v-else
                class="w-4 h-4 text-text-secondary shrink-0"
                aria-hidden="true"
              />
              <Folder class="w-5 h-5 text-primary-text shrink-0" :stroke-width="2" aria-hidden="true" />
              <div class="min-w-0">
                <h3 class="text-sm sm:text-base font-extrabold text-text-primary truncate">
                  {{ folder.label }}
                </h3>
                <span class="text-xs text-text-secondary font-medium">
                  {{ folder.docs.length }} tài liệu
                </span>
              </div>
            </div>
          </div>

          <div
            v-if="expandedMaterialFolders[folder.key]"
            class="p-4 border-t border-border bg-surface-container-low/30"
          >
            <div v-if="folder.docs.length > 0" class="grid grid-cols-1 md:grid-cols-2 gap-4">
              <Card v-for="doc in folder.docs" :key="doc.id" hoverable class="space-y-3 rounded-2xl">
                <DocumentPreviewThumbnail
                  :file-type="doc.file_type"
                  :status="doc.status"
                  :is-ready="doc.status === 'embedded'"
                  :chunks-processed="doc.chunks_processed"
                  :total-chunks="doc.total_chunks"
                  :page-count="doc.page_count"
                  :file-size-bytes="doc.file_size_bytes"
                  :processing-error-code="doc.processing_error_code"
                />

                <div class="flex items-start justify-between gap-2 pt-1">
                  <div class="flex items-start gap-3 min-w-0">
                    <FileText
                      class="w-5 h-5 text-primary-text shrink-0 mt-0.5"
                      :stroke-width="2.2"
                      aria-hidden="true"
                    />
                    <div class="min-w-0">
                      <h3 class="text-sm font-bold text-text-primary truncate">{{ doc.title }}</h3>
                      <p class="text-xs text-text-secondary truncate">{{ doc.original_file_name }}</p>
                    </div>
                  </div>
                  <Badge :variant="doc.document_role === 'syllabus' ? 'primary' : 'lavender'" class="shrink-0">
                    {{ getRoleLabel(doc.document_role) }}
                  </Badge>
                </div>

                <div
                  v-if="doc.status === 'failed'"
                  class="rounded-xl bg-error-container border border-error-border p-2.5 text-xs text-on-error-container flex items-start gap-2"
                >
                  <AlertCircle class="w-4 h-4 shrink-0 mt-0.5 text-error" aria-hidden="true" />
                  <div class="min-w-0">
                    <p class="font-bold">
                      {{
                        doc.processing_error_code === 'PAGE_LIMIT_EXCEEDED'
                          ? 'Vượt quá giới hạn số trang cho phép (tối đa 200 trang).'
                          : doc.processing_error_code === 'QUOTA_EXCEEDED'
                            ? 'Hạn mức AI tạm thời bị nghẽn (429 Rate Limit).'
                            : doc.processing_error_code === 'EMPTY_DOCUMENT'
                              ? 'Tài liệu không có văn bản có thể trích xuất.'
                              : doc.processing_error_code === 'CORRUPT_FILE'
                                ? 'Tệp tin bị hỏng hoặc mã hóa không đọc được.'
                                : 'Bóc tách tài liệu gặp lỗi trong quá trình xử lý.'
                      }}
                    </p>
                    <p class="text-[11px] mt-0.5 opacity-90">
                      {{
                        doc.processing_error_code === 'PAGE_LIMIT_EXCEEDED'
                          ? 'Hệ thống đã nâng giới hạn xử lý lên 200 trang. Hãy bấm Thử lại để AI xử lý.'
                          : doc.processing_error_code === 'QUOTA_EXCEEDED'
                            ? 'Hệ thống đã có cơ chế tự động chờ quota. Hãy bấm Thử lại để AI hoàn tất nhúng vector.'
                            : 'Bạn có thể bấm nút Thử lại để kích hoạt xử lý lại tài liệu này.'
                      }}
                    </p>
                  </div>
                </div>

                <div class="flex items-center justify-between pt-3 border-t border-border text-xs">
                  <span class="text-[11px] text-text-muted font-mono">
                    {{ new Date(doc.created_at).toLocaleDateString('vi-VN') }}
                  </span>
                  <div class="flex flex-wrap items-center gap-2">
                    <Button
                      v-if="doc.status === 'embedded'"
                      variant="secondary"
                      size="sm"
                      @click="summaryModalDoc = doc"
                    >
                      <template #leftIcon>
                        <Sparkles class="w-3.5 h-3.5" />
                      </template>
                      Tóm tắt
                    </Button>
                    <Button
                      v-if="doc.status === 'failed'"
                      variant="secondary"
                      size="sm"
                      :is-loading="retryDocMutation.isPending.value && retryDocMutation.variables.value === doc.id"
                      @click="
                        retryDocMutation.mutate(doc.id, {
                          onSuccess: () => {
                            uiStore.addToast({
                              title: 'Thử lại bóc tách',
                              description: `Đang kích hoạt xử lý lại tài liệu &quot;${doc.original_file_name}&quot;.`,
                              variant: 'info',
                            });
                          },
                          onError: (err: unknown) => {
                            uiStore.addToast({
                              title: 'Thử lại thất bại',
                              description: err instanceof Error ? err.message : 'Không thể kích hoạt xử lý lại.',
                              variant: 'error',
                            });
                          },
                        })
                      "
                    >
                      <template #leftIcon>
                        <RotateCw class="w-3.5 h-3.5" />
                      </template>
                      Thử lại
                    </Button>
                    <Button
                      variant="outline"
                      size="sm"
                      @click="
                        uiStore.addToast({
                          title: 'Tải xuống tài liệu',
                          description: `Đang tải tệp &quot;${doc.original_file_name}&quot;.`,
                          variant: 'info',
                        })
                      "
                    >
                      <template #leftIcon>
                        <Download class="w-3.5 h-3.5" />
                      </template>
                      Tải về
                    </Button>
                    <Button
                      variant="outline"
                      size="sm"
                      class="text-error hover:bg-error-container border-error-border"
                      @click="docToDelete = doc"
                    >
                      <template #leftIcon>
                        <Trash2 class="w-3.5 h-3.5 text-error" />
                      </template>
                      Xóa
                    </Button>
                  </div>
                </div>
              </Card>
            </div>
            <div
              v-else
              class="p-4 bg-surface rounded-xl border border-dashed border-border text-center text-xs text-text-muted"
            >
              Chưa có tài liệu nào trong thư mục này.
            </div>
          </div>
        </div>
      </div>

      <Card v-if="documents.length === 0" class="p-8 text-center text-sm text-text-secondary space-y-3 rounded-2xl">
        <FileText class="w-8 h-8 text-text-muted mx-auto" aria-hidden="true" />
        <p>Chưa có tài liệu nào cho môn học này.</p>
        <Button variant="primary" size="md" @click="openUploadModal('lecture')">
          <template #leftIcon>
            <Upload class="w-4 h-4" />
          </template>
          Tải tài liệu lên ngay
        </Button>
      </Card>
    </div>

    <!-- TAB 3: BÀI TẬP -->
    <div v-if="activeTab === 'assignments'" class="space-y-8">
      <Card class="space-y-5 rounded-2xl">
        <div class="flex flex-col sm:flex-row sm:items-center justify-between gap-3 pb-3 border-b border-border">
          <div>
            <h2 class="text-base font-extrabold text-text-primary flex items-center gap-2">
              <HelpCircle class="w-4.5 h-4.5 text-primary-text" aria-hidden="true" />
              <span>Bộ đề Luyện tập AI</span>
            </h2>
            <p class="text-xs text-text-secondary mt-0.5">
              Các bộ đề luyện tập đã tạo cho môn học này
            </p>
          </div>

          <RouterLink :to="`/practice?course_id=${course.id}`" class="shrink-0">
            <Button variant="primary" size="md">
              <template #leftIcon>
                <Sparkles class="w-4 h-4" />
              </template>
              Sinh đề luyện tập AI
            </Button>
          </RouterLink>
        </div>

        <div v-if="questionBanks.length > 0" class="space-y-3">
          <div
            v-for="group in practiceGroups"
            :key="group.key"
            class="rounded-2xl border border-border bg-surface-container-low/40 overflow-hidden"
          >
            <button
              type="button"
              :aria-expanded="expandedPracticeGroup === group.key"
              class="w-full px-5 py-4 flex items-center gap-3.5 text-left hover:bg-surface-container-low transition-colors cursor-pointer focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-primary"
              @click="expandedPracticeGroup = expandedPracticeGroup === group.key ? null : group.key"
            >
              <ChevronRight
                :class="`w-4 h-4 text-text-secondary shrink-0 transition-transform duration-200 ${
                  expandedPracticeGroup === group.key ? 'rotate-90 text-primary-text' : ''
                }`"
                aria-hidden="true"
              />
              <Folder class="w-5 h-5 text-primary-text shrink-0" aria-hidden="true" />
              <div class="min-w-0 flex-1">
                <p class="text-sm font-bold text-text-primary">{{ group.title }}</p>
                <p class="text-xs text-text-secondary mt-0.5">{{ group.subtitle }}</p>
              </div>
            </button>

            <div
              v-if="expandedPracticeGroup === group.key"
              class="px-5 pb-4 pt-2 border-t border-border/60 bg-surface/40"
            >
              <p v-if="group.banks.length === 0" class="text-xs text-text-secondary italic py-2">
                Chưa có bài tập nào trong mục này.
              </p>
              <div v-else class="grid grid-cols-1 md:grid-cols-2 gap-3">
                <div
                  v-for="bank in group.banks"
                  :key="bank.id"
                  :class="`p-4 rounded-xl border transition-colors flex items-center justify-between gap-3 ${
                    getExamUnlockStatus(bank, questionBanks, completedBankIds).isLocked
                      ? 'border-border/70 bg-surface-container-low/30 opacity-85'
                      : 'border-border hover:border-primary bg-surface-container-low/50 hover:bg-surface'
                  }`"
                >
                  <button
                    type="button"
                    class="min-w-0 flex-1 text-left cursor-pointer focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-primary rounded-lg"
                    @click="() => {
                      const unlock = getExamUnlockStatus(bank, questionBanks, completedBankIds);
                      if (unlock.isLocked) {
                        uiStore.addToast({
                          title: 'Đề thi đang bị khóa',
                          description: unlock.lockReason || undefined,
                          variant: 'warning',
                        });
                        return;
                      }
                      selectedBank = bank;
                    }"
                  >
                    <div class="flex items-center gap-2 min-w-0">
                      <Lock
                        v-if="getExamUnlockStatus(bank, questionBanks, completedBankIds).isLocked"
                        class="w-3.5 h-3.5 text-warning shrink-0"
                        aria-hidden="true"
                      />
                      <p class="text-sm font-bold text-text-primary truncate">
                        {{ formatCourseBankTitle(bank) }}
                      </p>
                    </div>
                    <p
                      v-if="
                        getExamUnlockStatus(bank, questionBanks, completedBankIds).isLocked &&
                        getExamUnlockStatus(bank, questionBanks, completedBankIds).lockReason
                      "
                      class="text-[11px] text-warning mt-1 line-clamp-1"
                    >
                      {{ getExamUnlockStatus(bank, questionBanks, completedBankIds).lockReason }}
                    </p>
                    <span
                      v-if="
                        (bank.preset_type === 'chapter_review' || bank.bank_type === 'chapter') &&
                        completedBankIds.has(bank.id)
                      "
                      class="inline-flex items-center gap-1 text-[11px] font-semibold text-success mt-1"
                    >
                      <CheckCircle2 class="w-3 h-3" aria-hidden="true" />
                      <span>Đã hoàn thành</span>
                    </span>
                  </button>
                  <div class="flex items-center gap-2 shrink-0">
                    <Button
                      variant="ghost"
                      size="sm"
                      :disabled="getExamUnlockStatus(bank, questionBanks, completedBankIds).isLocked"
                      :aria-label="`Xuất đề ${formatCourseBankTitle(bank)}`"
                      class="max-sm:min-h-[44px]"
                      @click="
                        exportTargetBank = {
                          id: bank.id,
                          title: formatCourseBankTitle(bank),
                        }
                      "
                    >
                      <template #leftIcon>
                        <Download class="w-3.5 h-3.5" />
                      </template>
                      Xuất đề
                    </Button>
                    <Button
                      :variant="getExamUnlockStatus(bank, questionBanks, completedBankIds).isLocked ? 'ghost' : 'outline'"
                      size="sm"
                      :disabled="getExamUnlockStatus(bank, questionBanks, completedBankIds).isLocked"
                      :title="getExamUnlockStatus(bank, questionBanks, completedBankIds).lockReason || undefined"
                      class="shrink-0 min-w-[96px] max-sm:min-h-[44px]"
                      @click="handleStartPractice(bank)"
                    >
                      <template #leftIcon>
                        <Lock
                          v-if="getExamUnlockStatus(bank, questionBanks, completedBankIds).isLocked"
                          class="w-3.5 h-3.5"
                        />
                        <Play v-else class="w-3.5 h-3.5" />
                      </template>
                      {{ getExamUnlockStatus(bank, questionBanks, completedBankIds).isLocked ? 'Khóa' : 'Làm bài' }}
                    </Button>
                  </div>
                </div>
              </div>
            </div>
          </div>
        </div>
        <p v-else class="text-xs text-text-secondary">
          Môn học chưa có bộ đề luyện tập nào. Hãy bấm &ldquo;Sinh đề luyện tập AI&rdquo; để bắt đầu.
        </p>
      </Card>

      <div class="space-y-4 pt-4 border-t border-border">
        <div>
          <h2 class="text-base font-extrabold text-text-primary flex items-center gap-2">
            <CheckSquare class="w-4.5 h-4.5 text-primary-text" aria-hidden="true" />
            <span>Việc cần làm (Nhiệm vụ &amp; Bài tập học phần)</span>
          </h2>
          <p class="text-xs text-text-secondary">
            Các bài tập lớn, đồ án và hạn nộp được giao cho môn học này
          </p>
        </div>

        <div class="space-y-3">
          <Card
            v-for="as in assignmentsData?.items ?? []"
            :key="as.id"
            hoverable
            class="flex flex-col sm:flex-row sm:items-center justify-between gap-4 cursor-pointer"
            @click="handleOpenAssignmentDetail(as)"
          >
            <div class="min-w-0 flex-1">
              <div class="flex items-center gap-2 mb-1 flex-wrap">
                <Badge
                  :variant="
                    as.priority === 'high' ? 'danger' : as.priority === 'medium' ? 'warning' : 'neutral'
                  "
                >
                  Ưu tiên:
                  {{
                    as.priority === 'high'
                      ? 'Cao'
                      : as.priority === 'medium'
                        ? 'Trung bình'
                        : as.priority === 'low'
                          ? 'Thấp'
                          : as.priority || 'Trung bình'
                  }}
                </Badge>
                <span class="text-xs font-mono text-text-secondary tabular-nums">
                  Hạn: {{ as.due_at ? new Date(as.due_at).toLocaleDateString('vi-VN') : 'Không có' }}
                </span>
              </div>
              <h3 class="text-sm font-bold text-text-primary">
                {{ formatProjectTitle(as.title) }}
              </h3>
              <p v-if="getShortProjectExcerpt(as.description)" class="text-xs text-text-secondary mt-1 line-clamp-2">
                {{ getShortProjectExcerpt(as.description) }}
              </p>
            </div>

            <div class="flex items-center gap-2 self-start sm:self-center shrink-0">
              <Badge
                :variant="
                  as.status === 'completed'
                    ? 'success'
                    : as.status === 'in_progress'
                      ? 'lavender'
                      : 'neutral'
                "
              >
                {{
                  as.status === 'completed'
                    ? 'Hoàn thành'
                    : as.status === 'in_progress'
                      ? 'Đang làm'
                      : 'Chưa làm'
                }}
              </Badge>
              <ChevronRight class="w-4 h-4 text-text-muted" aria-hidden="true" />
            </div>
          </Card>

          <Card v-if="(assignmentsData?.items ?? []).length === 0" class="p-6 text-center text-xs text-text-secondary">
            Không có bài tập nào cần làm cho môn học này.
          </Card>
        </div>
      </div>
    </div>

    <!-- TAB 4: LỊCH THI -->
    <div v-if="activeTab === 'exams'" class="space-y-3">
      <Card
        v-for="ex in examsData?.items ?? []"
        :key="ex.id"
        hoverable
        class="flex flex-col sm:flex-row sm:items-center justify-between gap-4"
      >
        <div class="min-w-0 flex-1 space-y-1.5">
          <div class="flex items-center gap-2 flex-wrap">
            <Badge variant="danger">Kiểm tra đánh giá</Badge>
            <span class="text-xs font-mono text-text-secondary tabular-nums">
              {{ new Date(ex.exam_at).toLocaleDateString('vi-VN') }}
            </span>
          </div>
          <h3 class="text-sm font-bold text-text-primary">{{ ex.title }}</h3>
          <div class="text-xs text-text-secondary">
            <span>Nền tảng: EduSense</span>
          </div>
        </div>

        <Badge variant="neutral" class="self-start sm:self-center shrink-0 whitespace-nowrap">
          EduSense
        </Badge>
      </Card>

      <Card v-if="(examsData?.items ?? []).length === 0" class="p-8 text-center text-xs text-text-secondary">
        Chưa có lịch kiểm tra trực tuyến nào được xếp cho khóa học này.
      </Card>
    </div>

    <!-- MODAL CHI TIẾT BỘ ĐỀ -->
    <Modal
      v-if="selectedBank"
      :is-open="Boolean(selectedBank)"
      title="Chi tiết bài tập trắc nghiệm & tự luận"
      @close="selectedBank = null"
    >
      <div class="space-y-4">
        <div class="bg-surface-container-low p-4 rounded-2xl border border-border">
          <div class="flex items-center justify-between gap-2">
            <Badge variant="lavender">{{ formatCourseBankTitle(selectedBank) }}</Badge>
            <Badge v-if="!latestAttempt" variant="neutral">Chưa làm</Badge>
            <Badge
              v-else-if="latestAttempt.status === 'in_progress' && !latestAttempt.submitted_at && !latestAttempt.graded_at"
              variant="warning"
            >
              Đang làm
            </Badge>
            <Badge
              v-else-if="
                latestAttempt.graded_at === null &&
                (latestAttempt.submitted_at || latestAttempt.status === 'submitted' || latestAttempt.status === 'grading')
              "
              variant="lavender"
            >
              Đang chấm
            </Badge>
            <Badge
              v-else-if="latestAttempt.status === 'graded' || Boolean(latestAttempt.graded_at)"
              variant="success"
            >
              Đã chấm ({{
                latestAttempt.total_score !== null && latestAttempt.total_score !== undefined
                  ? formatScore(latestAttempt.total_score, latestAttempt.max_score)
                  : 0
              }}/10đ)
            </Badge>
            <Badge v-else variant="neutral">{{ latestAttempt.status }}</Badge>
          </div>
        </div>

        <div class="grid grid-cols-2 gap-3 text-xs">
          <div class="p-3 rounded-xl border border-border bg-surface">
            <span class="text-text-secondary block">Số lượng câu hỏi</span>
            <span class="font-bold text-sm text-text-primary tabular-nums">
              {{ selectedBank.questions?.length || 5 }} câu
            </span>
          </div>
          <div class="p-3 rounded-xl border border-border bg-surface">
            <span class="text-text-secondary block">Độ khó đề</span>
            <span class="font-bold text-sm text-primary-text">Trung bình - Khá</span>
          </div>
        </div>

        <div
          v-if="latestAttempt"
          class="p-3 rounded-xl border border-success-border bg-success-container text-xs text-on-success-container flex items-center justify-between"
        >
          <span>Lần làm gần nhất:</span>
          <span class="font-bold font-mono tabular-nums">
            {{
              latestAttempt.total_score != null
                ? `${formatScore(latestAttempt.total_score, latestAttempt.max_score)}/10 điểm`
                : 'Đang làm dở'
            }}
          </span>
        </div>

        <div class="pt-2 flex flex-wrap justify-end gap-2">
          <Button variant="outline" size="md" @click="selectedBank = null">Đóng</Button>
          <Button
            variant="secondary"
            size="md"
            @click="
              exportTargetBank = {
                id: selectedBank.id,
                title: formatCourseBankTitle(selectedBank),
              };
              selectedBank = null;
            "
          >
            <template #leftIcon>
              <Download class="w-3.5 h-3.5" />
            </template>
            Xuất bài ôn tập
          </Button>
          <Button
            variant="primary"
            size="md"
            :is-loading="startAttemptMutation.isPending.value"
            @click="handleStartPractice(selectedBank)"
          >
            <template #leftIcon>
              <Play class="w-3.5 h-3.5" />
            </template>
            Làm bài ngay
          </Button>
        </div>
      </div>
    </Modal>

    <!-- Modal Xuất bài ôn tập (PDF / DOCX) -->
    <ExportExamModal
      :is-open="Boolean(exportTargetBank)"
      export-kind="bank"
      :target-id="exportTargetBank?.id"
      :target-title="exportTargetBank?.title"
      @close="exportTargetBank = null"
    />

    <!-- Modal chi tiết Đồ án -->
    <Modal
      v-if="selectedAssignment"
      :is-open="Boolean(selectedAssignment)"
      :title="formatProjectTitle(selectedAssignment.title)"
      max-width-class="max-w-4xl"
      @close="selectedAssignment = null"
    >
      <div class="space-y-4">
        <div class="flex flex-wrap items-center gap-2 pb-3 border-b border-border">
          <Badge
            :variant="
              selectedAssignment.priority === 'high'
                ? 'danger'
                : selectedAssignment.priority === 'medium'
                  ? 'warning'
                  : 'neutral'
            "
          >
            Ưu tiên:
            {{
              selectedAssignment.priority === 'high'
                ? 'Cao'
                : selectedAssignment.priority === 'medium'
                  ? 'Trung bình'
                  : selectedAssignment.priority === 'low'
                    ? 'Thấp'
                    : selectedAssignment.priority || 'Trung bình'
            }}
          </Badge>
          <Badge
            :variant="
              selectedAssignment.status === 'completed'
                ? 'success'
                : selectedAssignment.status === 'in_progress'
                  ? 'lavender'
                  : 'neutral'
            "
          >
            {{
              selectedAssignment.status === 'completed'
                ? 'Hoàn thành'
                : selectedAssignment.status === 'in_progress'
                  ? 'Đang làm'
                  : 'Chưa làm'
            }}
          </Badge>
          <span class="text-xs font-mono text-text-secondary tabular-nums">
            Hạn:
            {{
              selectedAssignment.due_at
                ? new Date(selectedAssignment.due_at).toLocaleDateString('vi-VN')
                : 'Không có'
            }}
          </span>
        </div>

        <div v-if="selectedAssignment.description" class="text-sm text-text-primary leading-relaxed">
          <AIMarkdown :content="selectedAssignment.description" />
        </div>
        <p v-else class="text-xs text-text-secondary italic">
          Chưa có nội dung mô tả chi tiết cho đồ án này.
        </p>
      </div>

      <template #footer>
        <Button variant="ghost" size="md" @click="selectedAssignment = null">Đóng</Button>
        <RouterLink :to="`/assignments?course_id=${course.id}`">
          <Button variant="primary" size="md">Mở trang Bài tập &amp; Nộp bài</Button>
        </RouterLink>
      </template>
    </Modal>

    <!-- Modal tóm tắt & chỉnh sửa trực tiếp tài liệu -->
    <DocumentSummaryModal
      :is-open="Boolean(summaryModalDoc)"
      :doc="summaryModalDoc"
      @close="summaryModalDoc = null"
    />

    <!-- Modal xác nhận ghi đè tóm tắt đã chỉnh sửa -->
    <ConfirmDialog
      :is-open="isOverwriteConfirmOpen"
      title="Xác nhận tạo lại tóm tắt bằng AI"
      description="Môn học này hiện có nội dung tóm tắt (tổng quan hoặc chương) đã được bạn chỉnh sửa trực tiếp. Nếu tạo lại toàn bộ bằng AI, các chỉnh sửa thủ công trước đó sẽ bị ghi đè."
      confirm-label="Ghi đè &amp; Tóm tắt lại"
      cancel-label="Giữ bản đã sửa"
      :is-danger="true"
      :is-loading="isSubmitting || generateSummaryMutation.isPending.value"
      @close="isOverwriteConfirmOpen = false"
      @confirm="executeGenerateSummary(true, true)"
    />

    <!-- Modal xác nhận xóa tài liệu -->
    <ConfirmDialog
      :is-open="Boolean(docToDelete)"
      title="Xác nhận xóa tài liệu"
      :description="`Bạn có chắc chắn muốn xóa tài liệu &quot;${docToDelete?.title || docToDelete?.original_file_name}&quot; khỏi môn học không? Thao tác này sẽ xóa vĩnh viễn tệp và toàn bộ dữ liệu bóc tách AI liên quan.`"
      confirm-label="Xóa tài liệu"
      cancel-label="Hủy"
      :is-danger="true"
      :is-loading="deleteDocMutation.isPending.value"
      @close="docToDelete = null"
      @confirm="() => { if (docToDelete) deleteDocMutation.mutate(docToDelete.id); }"
    />

    <!-- Modal tải tài liệu lên -->
    <Modal
      :is-open="isUploadModalOpen"
      title="Tải tài liệu học tập lên"
      max-width-class="max-w-2xl"
      @close="isUploadModalOpen = false"
    >
      <DropzoneArea
        :document-role="uploadRole"
        :course-title="course.name"
        @update:document-role="uploadRole = $event"
        @files-selected="handleFilesSelected"
      />
    </Modal>

    <!-- Floating Multi-file Upload Queue Tray -->
    <UploadQueueTray
      :items="uploadQueue.items.value"
      @remove="uploadQueue.removeItem"
      @cancel="uploadQueue.cancelItem"
      @retry="uploadQueue.retryItem"
      @clear-completed="uploadQueue.clearCompleted"
    />
  </div>
</template>
