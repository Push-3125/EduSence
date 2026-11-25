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
  Pencil,
  Check,
  X,
  Plus,
  Tag,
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
import DocumentPreviewThumbnail from '../../components/ui/DocumentPreviewThumbnail.vue';
import { EDUSENSE_3D_ASSETS } from '../../components/ui/edusenseAssets';
import { useUIStore } from '../../stores/ui';
import { useUploadQueue } from '../documents/useUploadQueue';
import UploadQueueTray from '../documents/UploadQueueTray.vue';
import DropzoneArea from '../documents/DropzoneArea.vue';
import {
  useCourse,
  useCourseChapters,
  useCourseCLOs,
  useCreateCourseCLO,
  useUpdateCourseCLO,
  useDeleteCourseCLO,
  useExtractCourseCLOs,
  useCourseDocuments,
  useUploadCourseDocument,
  useRetryDocument,
  useCourseSummary,
  useGenerateCourseSummary,
  useUpdateCourseSummaryInline,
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
  SUMMARY_SCOPE_MODE_OPTIONS,
  groupDocumentsByFolder,
  normalizeCourseChaptersList,
  resolveSyllabusBannerState,
  type AttemptDetailDTO,
  type AssignmentData,
  type CourseCLODTO,
  type DocumentData,
  type DocumentRole,
  type PracticeQuestionBankDTO,
  type SummaryScopeMode,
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

// YC 4: 3-mode progress summary state
const selectedScopeMode = ref<SummaryScopeMode>('chapter_current');
const selectedSummaryChapterId = ref<string>('');
const selectedClusterChapterIds = ref<string[]>([]);
const showOverwriteEditedModal = ref(false);

// YC 1: Inline editor for course summary overview
const isEditingOverview = ref(false);
const draftOverviewContent = ref('');

// YC 5: CLO management modal & form state
const isCLOModalOpen = ref(false);
const editingCLOId = ref<string | null>(null);
const cloFormCode = ref('');
const cloFormDescription = ref('');
const cloFormChapterIds = ref<string[]>([]);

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
  selectedScopeMode.value = 'chapter_current';
  selectedSummaryChapterId.value = '';
  selectedClusterChapterIds.value = [];
  showOverwriteEditedModal.value = false;
  isEditingOverview.value = false;
  draftOverviewContent.value = '';
  isCLOModalOpen.value = false;
  editingCLOId.value = null;
});

const toggleMaterialFolder = (roleKey: DocumentRole) => {
  expandedMaterialFolders.value = {
    ...expandedMaterialFolders.value,
    [roleKey]: !expandedMaterialFolders.value[roleKey],
  };
};

const { data: course, isLoading: isCourseLoading, isError: isCourseError } = useCourse(id);
const { data: chapterListData, isLoading: isChaptersLoading } = useCourseChapters(id);
const { data: cloListData } = useCourseCLOs(id);
const { data: documentsData, isLoading: isDocsLoading } = useCourseDocuments(id);
const { data: assignmentsData } = useCourseAssignments(id);
const { data: examsData } = useCourseExams(id);

const documents = computed(() => documentsData.value?.items ?? []);
const readyDocs = computed(() => documents.value.filter((d) => d.status === 'embedded'));
const hasReadyDocs = computed(() => readyDocs.value.length > 0);
const processingDocs = computed(() =>
  documents.value.filter(
    (d) => d.status === 'pending' || d.status === 'processing' || d.status === 'chunking',
  ),
);
const readyDocIdsKey = computed(() =>
  readyDocs.value
    .map((d) => d.id)
    .sort()
    .join(','),
);

watch(readyDocIdsKey, (nextKey, prevKey) => {
  if (nextKey && prevKey !== undefined && nextKey !== prevKey && id.value) {
    void queryClient.invalidateQueries({ queryKey: ['courses', id.value, 'chapters'] });
    void queryClient.invalidateQueries({ queryKey: ['courses', id.value, 'summary'] });
  }
});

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
const updateOverviewMutation = useUpdateCourseSummaryInline();
const createCLOMutation = useCreateCourseCLO();
const updateCLOMutation = useUpdateCourseCLO();
const deleteCLOMutation = useDeleteCourseCLO();
const extractCLOMutation = useExtractCourseCLOs();
const startAttemptMutation = useStartPracticeAttempt();

const courseCLOs = computed<CourseCLODTO[]>(() => cloListData.value?.items ?? []);
const hasCourseCLOs = computed(
  () => (cloListData.value?.has_clos ?? false) || courseCLOs.value.length > 0,
);
const missingCLOBannerMessage = computed(
  () =>
    cloListData.value?.fallback_banner_message ||
    'Môn học chưa có Chuẩn đầu ra (CLO). Hệ thống đang chạy ở chế độ tiêu chuẩn — hãy tải lên Đề cương hoặc thêm CLO thủ công.',
);
const hasSyllabusDoc = computed(() =>
  readyDocs.value.some((d) => d.document_role === 'syllabus'),
);

const executeGenerateSummary = (confirmOverwrite = false) => {
  if (!id.value || isSubmitting.value || generateSummaryMutation.isPending.value) return;

  const mode: SummaryScopeMode =
    selectedScopeMode.value === 'chapter_current' && cachedChapters.value.length === 0
      ? 'document_outline'
      : selectedScopeMode.value;

  const targetChapterId =
    mode === 'chapter_current'
      ? selectedSummaryChapterId.value || cachedChapters.value[0]?.id || null
      : null;

  const targetClusterIds =
    mode === 'chapter_cluster'
      ? selectedClusterChapterIds.value.length > 0
        ? selectedClusterChapterIds.value
        : cachedChapters.value.map((c) => c.id)
      : null;

  if (mode === 'chapter_cluster' && (!targetClusterIds || targetClusterIds.length === 0)) {
    uiStore.addToast({
      title: 'Chưa có chương để tổng hợp',
      description: 'Vui lòng tạo tổng quan khung tài liệu hoặc tóm tắt ít nhất 1 chương trước.',
      variant: 'warning',
    });
    return;
  }

  isSubmitting.value = true;
  generateSummaryMutation.mutate(
    {
      courseId: id.value,
      force_refresh: true,
      summary_scope_mode: mode,
      chapter_id: targetChapterId,
      chapter_ids: targetClusterIds,
      confirm_overwrite: confirmOverwrite,
    },
    {
      onSuccess: () => {
        showOverwriteEditedModal.value = false;
        isEditingOverview.value = false;
        uiStore.addToast({
          title: 'Đã cập nhật tóm tắt theo tiến độ',
          description: 'Bản tóm tắt chi tiết trọng tâm ôn thi đã được cập nhật thành công.',
          variant: 'success',
        });
      },
      onError: (err) => {
        uiStore.addToast({
          title: 'Không thể tóm tắt',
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

const handleGenerateSummary = () => {
  if (selectedScopeMode.value === 'chapter_current' && cachedChapters.value.length > 0) {
    const targetId = selectedSummaryChapterId.value || cachedChapters.value[0]?.id;
    const targetCh = cachedChapters.value.find((ch) => ch.id === targetId);
    if (targetCh?.is_edited) {
      showOverwriteEditedModal.value = true;
      return;
    }
  }
  executeGenerateSummary(false);
};

const startEditOverview = () => {
  if (!summary.value) return;
  draftOverviewContent.value = summary.value.overview || '';
  isEditingOverview.value = true;
};

const cancelEditOverview = () => {
  isEditingOverview.value = false;
  draftOverviewContent.value = '';
};

const saveEditOverview = async () => {
  if (!id.value) return;
  if (!draftOverviewContent.value.trim()) {
    uiStore.addToast({
      title: 'Nội dung trống',
      description: 'Nội dung tóm tắt không được để trống.',
      variant: 'warning',
    });
    return;
  }
  try {
    await updateOverviewMutation.mutateAsync({
      courseId: id.value,
      content: draftOverviewContent.value,
    });
    isEditingOverview.value = false;
    uiStore.addToast({
      title: 'Đã lưu chỉnh sửa tóm tắt',
      description: 'Nội dung tóm tắt môn học đã được cập nhật.',
      variant: 'success',
    });
  } catch (err) {
    uiStore.addToast({
      title: 'Lưu chỉnh sửa thất bại',
      description: err instanceof Error ? err.message : 'Không thể lưu nội dung tóm tắt.',
      variant: 'error',
    });
  }
};

const toggleClusterChapter = (chId: string) => {
  if (selectedClusterChapterIds.value.includes(chId)) {
    selectedClusterChapterIds.value = selectedClusterChapterIds.value.filter((x) => x !== chId);
  } else {
    selectedClusterChapterIds.value = [...selectedClusterChapterIds.value, chId];
  }
};

const resetCLOForm = () => {
  editingCLOId.value = null;
  cloFormCode.value = `CLO${courseCLOs.value.length + 1}`;
  cloFormDescription.value = '';
  cloFormChapterIds.value = [];
};

const openCLOModal = () => {
  resetCLOForm();
  isCLOModalOpen.value = true;
};

const startEditCLO = (clo: CourseCLODTO) => {
  editingCLOId.value = clo.id;
  cloFormCode.value = clo.code;
  cloFormDescription.value = clo.description;
  cloFormChapterIds.value = [...(clo.chapter_ids || [])];
};

const toggleCLOFormChapter = (chId: string) => {
  if (cloFormChapterIds.value.includes(chId)) {
    cloFormChapterIds.value = cloFormChapterIds.value.filter((x) => x !== chId);
  } else {
    cloFormChapterIds.value = [...cloFormChapterIds.value, chId];
  }
};

const submitCLOForm = async () => {
  if (!id.value) return;
  const code = cloFormCode.value.trim().toUpperCase();
  const description = cloFormDescription.value.trim();
  if (!code || !description) {
    uiStore.addToast({
      title: 'Thiếu thông tin CLO',
      description: 'Vui lòng nhập đầy đủ mã CLO (ví dụ: CLO1) và mô tả chuẩn đầu ra.',
      variant: 'warning',
    });
    return;
  }
  try {
    if (editingCLOId.value) {
      await updateCLOMutation.mutateAsync({
        courseId: id.value,
        cloId: editingCLOId.value,
        payload: { code, description, chapter_ids: cloFormChapterIds.value },
      });
      uiStore.addToast({
        title: 'Đã cập nhật CLO',
        description: `Chuẩn đầu ra ${code} đã được lưu.`,
        variant: 'success',
      });
    } else {
      await createCLOMutation.mutateAsync({
        courseId: id.value,
        payload: { code, description, chapter_ids: cloFormChapterIds.value },
      });
      uiStore.addToast({
        title: 'Đã thêm CLO mới',
        description: `Chuẩn đầu ra ${code} đã được thêm vào môn học.`,
        variant: 'success',
      });
    }
    resetCLOForm();
  } catch (err) {
    uiStore.addToast({
      title: 'Không thể lưu CLO',
      description: err instanceof Error ? err.message : 'Vui lòng thử lại.',
      variant: 'error',
    });
  }
};

const handleDeleteCLO = async (clo: CourseCLODTO) => {
  if (!id.value) return;
  try {
    await deleteCLOMutation.mutateAsync({ courseId: id.value, cloId: clo.id });
    if (editingCLOId.value === clo.id) resetCLOForm();
    uiStore.addToast({
      title: 'Đã xóa CLO',
      description: `Đã xóa ${clo.code} khỏi môn học.`,
      variant: 'success',
    });
  } catch (err) {
    uiStore.addToast({
      title: 'Xóa CLO thất bại',
      description: err instanceof Error ? err.message : 'Vui lòng thử lại.',
      variant: 'error',
    });
  }
};

const handleExtractCLOsFromSyllabus = async () => {
  if (!id.value) return;
  try {
    const res = await extractCLOMutation.mutateAsync({ courseId: id.value });
    uiStore.addToast({
      title: 'Đã trích xuất CLO từ Đề cương',
      description: `Tìm thấy ${res.total} chuẩn đầu ra và tự động ánh xạ vào các chương tương ứng.`,
      variant: 'success',
    });
  } catch (err) {
    uiStore.addToast({
      title: 'Không thể trích xuất CLO',
      description:
        err instanceof Error
          ? err.message
          : 'Vui lòng tải lên tệp Đề cương môn học (Syllabus) trước khi trích xuất.',
      variant: 'error',
    });
  }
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
const unsummarizedChapters = computed(() =>
  cachedChapters.value.filter((ch) => ch.has_summary === false),
);
const unsummarizedStudyDocs = computed(() => {
  if (!summary.value) return [];
  const coveredIds = new Set((summary.value.source_document_ids || []).map((x) => String(x)));
  return readyDocs.value.filter(
    (d) =>
      (d.document_role === 'lecture' || d.document_role === 'textbook' || !d.document_role) &&
      !coveredIds.has(d.id),
  );
});

const handleSummarizeNewDocsOutline = () => {
  selectedScopeMode.value = 'document_outline';
  executeGenerateSummary(false);
};

const handleSummarizeFirstPendingChapter = () => {
  const firstPending = unsummarizedChapters.value[0];
  if (!firstPending) return;
  selectedScopeMode.value = 'chapter_current';
  selectedSummaryChapterId.value = firstPending.id;
  executeGenerateSummary(false);
};

const seenChapterIds = ref<Set<string>>(new Set());

watch(
  cachedChapters,
  (list) => {
    if (list.length > 0) {
      const newlyAdded = list.filter((c) => !seenChapterIds.value.has(c.id));
      const newUnsummarized = newlyAdded.find((c) => c.has_summary === false);
      if (newUnsummarized) {
        selectedSummaryChapterId.value = newUnsummarized.id;
      } else if (
        !selectedSummaryChapterId.value ||
        !list.some((c) => c.id === selectedSummaryChapterId.value)
      ) {
        const firstPending = list.find((c) => c.has_summary === false);
        selectedSummaryChapterId.value = firstPending ? firstPending.id : list[0].id;
      }

      const validIds = new Set(list.map((c) => c.id));
      const summarizedIds = list.filter((c) => c.has_summary !== false).map((c) => c.id);
      if (selectedClusterChapterIds.value.length === 0) {
        selectedClusterChapterIds.value = summarizedIds.length > 0 ? summarizedIds : list.map((c) => c.id);
      } else {
        const kept = selectedClusterChapterIds.value.filter((cid) => validIds.has(cid));
        for (const ch of newlyAdded) {
          if (ch.has_summary !== false && !kept.includes(ch.id)) {
            kept.push(ch.id);
          }
        }
        selectedClusterChapterIds.value = kept;
      }
      seenChapterIds.value = validIds;
    } else if (selectedScopeMode.value === 'chapter_current') {
      selectedScopeMode.value = 'document_outline';
    }
  },
  { immediate: true },
);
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

    <!-- Syllabus / CLO Fallback Banner (YC 5) -->
    <div
      v-if="(!hasSyllabus || !hasCourseCLOs) && !isChaptersLoading && !isSummaryLoading && !isDocsLoading"
      role="status"
      class="rounded-2xl bg-warning-container border border-warning-border px-4 py-3 text-xs sm:text-sm text-on-warning-container flex flex-col sm:flex-row sm:items-center justify-between gap-3"
    >
      <div class="flex items-start sm:items-center gap-2.5">
        <AlertCircle class="w-4.5 h-4.5 shrink-0 mt-0.5 sm:mt-0 text-warning" aria-hidden="true" />
        <p class="font-medium leading-relaxed">
          {{ !hasCourseCLOs ? missingCLOBannerMessage : `${syllabusStatusMessage}. Hãy tải lên Đề cương môn học để có đầu ra tóm tắt, bài tập và đồ án tốt nhất.` }}
        </p>
      </div>
      <div class="flex items-center gap-2 shrink-0">
        <Button variant="outline" size="sm" @click="openCLOModal">
          <template #leftIcon>
            <Tag class="w-3.5 h-3.5" />
          </template>
          Thêm CLO
        </Button>
        <Button variant="secondary" size="sm" @click="openUploadModal('syllabus')">
          <template #leftIcon>
            <Upload class="w-3.5 h-3.5" />
          </template>
          Tải Đề cương
        </Button>
      </div>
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

      <div class="flex items-center gap-2 self-end sm:self-auto">
        <Button
          variant="outline"
          size="md"
          class="font-semibold whitespace-nowrap"
          @click="openCLOModal"
        >
          <template #leftIcon>
            <Tag class="w-4 h-4 text-primary-text" />
          </template>
          Chuẩn đầu ra (CLO{{ courseCLOs.length ? `: ${courseCLOs.length}` : '' }})
        </Button>

        <Button
          variant="outline"
          size="md"
          :is-loading="uploadDocMutation.isPending.value"
          class="font-semibold whitespace-nowrap"
          @click="openUploadModal(uploadRole)"
        >
          <template #leftIcon>
            <Upload class="w-4 h-4 text-primary-text" />
          </template>
          Tải tài liệu lên
        </Button>
      </div>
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

        <Card v-else class="w-full p-6 rounded-2xl space-y-5">
          <div class="flex flex-col sm:flex-row sm:items-center justify-between gap-3 border-b border-border pb-4">
            <div>
              <h2 class="text-base font-extrabold text-text-primary">
                Tóm tắt theo tiến độ học (Chi tiết • Trọng tâm ôn thi)
              </h2>
              <p class="text-xs text-text-secondary mt-0.5">
                Chọn 1 trong 3 chế độ phạm vi phù hợp với tiến độ học của bạn (không tóm tắt tràn lan toàn bộ tài liệu một lúc).
              </p>
            </div>
            <Badge variant="lavender">Chi tiết • Trọng tâm ôn thi</Badge>
          </div>

          <div class="grid grid-cols-1 md:grid-cols-3 gap-3">
            <button
              v-for="opt in SUMMARY_SCOPE_MODE_OPTIONS"
              :key="`empty-${opt.value}`"
              type="button"
              :class="`text-left p-3.5 rounded-xl border transition-colors cursor-pointer ${
                selectedScopeMode === opt.value
                  ? 'border-primary bg-primary-container/50 ring-1 ring-primary'
                  : 'border-border bg-surface hover:border-primary/60'
              }`"
              @click="selectedScopeMode = opt.value"
            >
              <p class="text-xs font-bold text-text-primary">{{ opt.label }}</p>
              <p class="text-[11px] text-text-secondary mt-1 leading-relaxed">{{ opt.description }}</p>
            </button>
          </div>

          <div v-if="selectedScopeMode === 'chapter_current' && cachedChapters.length > 0" class="space-y-1.5">
            <label for="empty-scope-chapter-select" class="block text-xs font-semibold text-text-primary">
              Chọn chương cần tóm tắt:
            </label>
            <select
              id="empty-scope-chapter-select"
              v-model="selectedSummaryChapterId"
              class="w-full max-w-md px-3 py-2 rounded-lg bg-surface border border-outline text-xs font-semibold text-text-primary focus:outline-none focus:ring-2 focus:ring-primary"
            >
              <option v-for="ch in cachedChapters" :key="ch.id" :value="ch.id">
                Chương {{ ch.chapter_index }}: {{ cleanChapterTitle(ch.title) }}{{ ch.is_edited ? ' (Đã chỉnh sửa)' : ch.has_summary === false ? ' (Chưa tóm tắt)' : '' }}
              </option>
            </select>
          </div>

          <div v-if="selectedScopeMode === 'chapter_cluster' && cachedChapters.length > 0" class="space-y-2">
            <p class="text-xs font-semibold text-text-primary">Chọn cụm chương đã học để tổng hợp:</p>
            <div class="flex flex-wrap gap-2">
              <label
                v-for="ch in cachedChapters"
                :key="`empty-cluster-${ch.id}`"
                class="inline-flex items-center gap-1.5 px-3 py-1.5 rounded-lg border border-border bg-surface-container-low text-xs font-medium text-text-primary cursor-pointer"
              >
                <input
                  type="checkbox"
                  :checked="selectedClusterChapterIds.includes(ch.id)"
                  class="rounded border-outline text-primary focus:ring-primary"
                  @change="toggleClusterChapter(ch.id)"
                />
                <span>Chương {{ ch.chapter_index }}</span>
                <Badge v-if="ch.is_edited" variant="success">Đã sửa</Badge>
              </label>
            </div>
          </div>

          <div class="flex justify-end">
            <Button
              variant="primary"
              size="md"
              :disabled="isSubmitting || generateSummaryMutation.isPending.value"
              :is-loading="isSubmitting || generateSummaryMutation.isPending.value"
              @click="handleGenerateSummary()"
            >
              <template #leftIcon>
                <Sparkles class="w-4 h-4" />
              </template>
              Tạo tóm tắt theo tiến độ
            </Button>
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
                <div class="flex flex-wrap items-center gap-1.5">
                  <h3 class="text-sm sm:text-base font-semibold text-text-primary group-hover:text-primary-text transition-colors">
                    Chương {{ chap.chapter_index }}: {{ cleanChapterTitle(chap.title) }}
                  </h3>
                  <Badge v-if="chap.is_edited" variant="success">Đã chỉnh sửa</Badge>
                  <Badge v-else-if="chap.has_summary === false" variant="warning">Chưa tóm tắt</Badge>
                  <Badge
                    v-for="code in chap.clo_codes || []"
                    :key="`e-ch-clo-${chap.linkId}-${code}`"
                    variant="primary"
                  >
                    [{{ code }}]
                  </Badge>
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
        </Card>
      </template>

      <div v-else-if="hasSummary && summary" class="grid grid-cols-1 lg:grid-cols-12 gap-6">
        <Card class="lg:col-span-8 space-y-6 rounded-2xl">
          <!-- New / processing document sync notice -->
          <div
            v-if="unsummarizedStudyDocs.length > 0 || processingDocs.length > 0"
            class="p-3.5 rounded-xl bg-amber-50 dark:bg-amber-950/30 border border-amber-200 dark:border-amber-800 flex flex-col sm:flex-row sm:items-center justify-between gap-3"
          >
            <div class="space-y-1 min-w-0">
              <p v-if="unsummarizedStudyDocs.length > 0" class="text-xs font-bold text-amber-900 dark:text-amber-200">
                Có {{ unsummarizedStudyDocs.length }} tài liệu mới sẵn sàng chưa có trong bản tóm tắt:
                <span class="font-semibold">{{ unsummarizedStudyDocs.map((d) => d.title).join(', ') }}</span>
              </p>
              <p v-if="processingDocs.length > 0" class="text-[11px] text-amber-800 dark:text-amber-300">
                Đang trích xuất {{ processingDocs.length }} tài liệu khác... Chương mới sẽ tự xuất hiện ngay khi hoàn tất.
              </p>
            </div>
            <div v-if="unsummarizedStudyDocs.length > 0" class="flex flex-wrap items-center gap-2 shrink-0">
              <Button
                v-if="unsummarizedChapters.length > 0"
                variant="outline"
                size="sm"
                :disabled="isSubmitting || generateSummaryMutation.isPending.value"
                @click="handleSummarizeFirstPendingChapter"
              >
                Tóm tắt chương mới
              </Button>
              <Button
                variant="primary"
                size="sm"
                :disabled="isSubmitting || generateSummaryMutation.isPending.value"
                @click="handleSummarizeNewDocsOutline"
              >
                Cập nhật tổng quan tất cả tài liệu
              </Button>
            </div>
          </div>

          <!-- YC 4: Progress Scope Selector Bar -->
          <div class="p-4 rounded-xl bg-surface-container-low border border-border space-y-3">
            <div class="flex flex-wrap items-center justify-between gap-2">
              <span class="text-xs font-bold text-text-primary">
                Chế độ tóm tắt theo tiến độ học
              </span>
              <Badge variant="neutral">Chi tiết • Trọng tâm ôn thi</Badge>
            </div>
            <div class="grid grid-cols-1 md:grid-cols-3 gap-2">
              <button
                v-for="opt in SUMMARY_SCOPE_MODE_OPTIONS"
                :key="opt.value"
                type="button"
                :class="`text-left p-2.5 rounded-lg border transition-colors cursor-pointer ${
                  selectedScopeMode === opt.value
                    ? 'border-primary bg-primary-container/50 ring-1 ring-primary'
                    : 'border-border bg-surface hover:border-primary/60'
                }`"
                @click="selectedScopeMode = opt.value"
              >
                <p class="text-xs font-bold text-text-primary">{{ opt.label }}</p>
                <p class="text-[11px] text-text-secondary mt-0.5 line-clamp-2">{{ opt.description }}</p>
              </button>
            </div>

            <div class="flex flex-wrap items-center justify-between gap-3 pt-1">
              <div v-if="selectedScopeMode === 'chapter_current' && cachedChapters.length > 0" class="flex-1 min-w-[200px]">
                <select
                  v-model="selectedSummaryChapterId"
                  aria-label="Chọn chương hiện tại để tóm tắt"
                  class="w-full px-3 py-1.5 rounded-lg bg-surface border border-outline text-xs font-semibold text-text-primary focus:outline-none focus:ring-2 focus:ring-primary"
                >
                  <option v-for="ch in cachedChapters" :key="ch.id" :value="ch.id">
                    Chương {{ ch.chapter_index }}: {{ cleanChapterTitle(ch.title) }}{{ ch.is_edited ? ' (Đã chỉnh sửa)' : ch.has_summary === false ? ' (Chưa tóm tắt)' : '' }}
                  </option>
                </select>
              </div>
              <div v-else-if="selectedScopeMode === 'chapter_cluster' && cachedChapters.length > 0" class="flex flex-wrap gap-1.5 flex-1">
                <label
                  v-for="ch in cachedChapters"
                  :key="`cluster-${ch.id}`"
                  class="inline-flex items-center gap-1.5 px-2.5 py-1 rounded-lg border border-border bg-surface text-xs font-medium text-text-primary cursor-pointer"
                >
                  <input
                    type="checkbox"
                    :checked="selectedClusterChapterIds.includes(ch.id)"
                    class="rounded border-outline text-primary focus:ring-primary"
                    @change="toggleClusterChapter(ch.id)"
                  />
                  <span>Chương {{ ch.chapter_index }}</span>
                </label>
              </div>
              <p v-else class="text-xs text-text-secondary flex-1">
                Chỉ đọc mục lục, tiêu đề &amp; đoạn mở đầu để dựng khung kiến thức.
              </p>

              <button
                type="button"
                :disabled="isSubmitting || generateSummaryMutation.isPending.value"
                class="inline-flex items-center gap-1.5 px-3 py-1.5 min-h-[36px] text-xs font-semibold text-primary-text border border-primary-border bg-primary-container/40 hover:bg-primary-container rounded-lg transition-colors cursor-pointer disabled:opacity-50 disabled:cursor-not-allowed shrink-0"
                @click="handleGenerateSummary()"
              >
                <RotateCw
                  :class="`w-3.5 h-3.5 ${
                    isSubmitting || generateSummaryMutation.isPending.value
                      ? 'animate-spin motion-reduce:animate-none'
                      : ''
                  }`"
                  aria-hidden="true"
                />
                <span>Chạy tóm tắt</span>
              </button>
            </div>
          </div>

          <!-- Overview Header + YC 1 Inline Editor Controls + YC 5 CLO Badges -->
          <div class="flex flex-wrap items-center justify-between gap-3 border-b border-border pb-4">
            <div class="space-y-1">
              <div class="flex flex-wrap items-center gap-2">
                <h2 class="text-base font-extrabold text-text-primary">
                  Tổng quan nội dung học phần
                </h2>
                <Badge v-if="summary.is_edited" variant="success">Đã chỉnh sửa tay</Badge>
                <Badge v-else variant="lavender">Tóm tắt AI</Badge>
                <Badge
                  v-for="cloCode in summary.clo_codes || []"
                  :key="`cs-clo-${cloCode}`"
                  variant="primary"
                >
                  [{{ cloCode }}]
                </Badge>
              </div>
              <p class="text-xs text-text-secondary">
                Bản đồ tri thức và cấu trúc học thuật của môn học
              </p>
            </div>

            <div class="flex items-center gap-2 shrink-0">
              <Button
                v-if="!isEditingOverview"
                variant="outline"
                size="sm"
                @click="startEditOverview"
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
                  :disabled="updateOverviewMutation.isPending.value"
                  @click="cancelEditOverview"
                >
                  <template #leftIcon>
                    <X class="w-3.5 h-3.5" />
                  </template>
                  Hủy
                </Button>
                <Button
                  variant="primary"
                  size="sm"
                  :is-loading="updateOverviewMutation.isPending.value"
                  @click="saveEditOverview"
                >
                  <template #leftIcon>
                    <Check class="w-3.5 h-3.5" />
                  </template>
                  Lưu
                </Button>
              </template>
            </div>
          </div>

          <div v-if="isEditingOverview" class="space-y-2">
            <label for="course-overview-editor" class="sr-only">
              Chỉnh sửa tóm tắt tổng quan môn học
            </label>
            <textarea
              id="course-overview-editor"
              v-model="draftOverviewContent"
              rows="10"
              placeholder="Chỉnh sửa nội dung Markdown..."
              class="w-full rounded-xl border border-outline bg-surface-container-low p-4 text-sm font-mono text-text-primary leading-relaxed focus:outline-none focus:ring-2 focus:ring-primary"
            />
          </div>
          <div v-else class="text-sm text-text-primary leading-relaxed bg-surface-container-low p-4.5 rounded-xl border border-border">
            <AIMarkdown :content="summary.overview" />
          </div>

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
                  <div class="flex flex-wrap items-center gap-1.5">
                    <h4 class="text-sm sm:text-base font-semibold text-text-primary group-hover:text-primary-text transition-colors">
                      Chương {{ chap.chapter_index }}: {{ cleanChapterTitle(chap.title) }}
                    </h4>
                    <Badge v-if="chap.is_edited" variant="success">Đã chỉnh sửa</Badge>
                    <Badge v-else-if="chap.has_summary === false" variant="warning">Chưa tóm tắt</Badge>
                    <Badge
                      v-for="code in chap.clo_codes || []"
                      :key="`ch-clo-${chap.linkId}-${code}`"
                      variant="primary"
                    >
                      [{{ code }}]
                    </Badge>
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
                  <div class="flex items-center gap-2">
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

        <div class="pt-2 flex justify-end gap-2">
          <Button variant="outline" size="md" @click="selectedBank = null">Đóng</Button>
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

    <!-- YC 4: Overwrite Confirmation Dialog for edited chapter summary -->
    <ConfirmDialog
      :is-open="showOverwriteEditedModal"
      title="Cảnh báo ghi đè bản tóm tắt đã chỉnh sửa"
      description="Chương bạn chọn đang có bản tóm tắt đã được chỉnh sửa tay. Nếu tiếp tục tóm tắt lại, nội dung đã chỉnh sửa sẽ bị ghi đè. Bạn có muốn tiếp tục?"
      confirm-label="Xác nhận ghi đè"
      cancel-label="Hủy"
      :is-danger="true"
      :is-loading="isSubmitting || generateSummaryMutation.isPending.value"
      @close="showOverwriteEditedModal = false"
      @confirm="executeGenerateSummary(true)"
    />

    <!-- YC 5: Modal Quản lý Chuẩn đầu ra (CLO) & Ánh xạ Chương -->
    <Modal
      :is-open="isCLOModalOpen"
      title="Quản lý Chuẩn đầu ra môn học (CLO)"
      max-width-class="max-w-2xl"
      @close="isCLOModalOpen = false"
    >
      <div class="space-y-5">
        <div class="flex flex-wrap items-center justify-between gap-2 p-3.5 rounded-xl bg-surface-container-low border border-border">
          <div class="space-y-0.5">
            <p class="text-xs font-bold text-text-primary">Trích xuất CLO tự động từ Đề cương (Syllabus)</p>
            <p class="text-[11px] text-text-secondary">
              AI đọc tệp Đề cương môn học để trích xuất CLO1, CLO2... và tự động ánh xạ vào từng chương.
            </p>
          </div>
          <div class="flex items-center gap-2 shrink-0">
            <Button
              v-if="hasSyllabusDoc"
              variant="secondary"
              size="sm"
              :is-loading="extractCLOMutation.isPending.value"
              @click="handleExtractCLOsFromSyllabus"
            >
              <template #leftIcon>
                <Sparkles class="w-3.5 h-3.5" />
              </template>
              Trích xuất từ Đề cương
            </Button>
            <Button
              v-else
              variant="outline"
              size="sm"
              @click="() => { isCLOModalOpen = false; openUploadModal('syllabus'); }"
            >
              <template #leftIcon>
                <Upload class="w-3.5 h-3.5" />
              </template>
              Tải Đề cương lên
            </Button>
          </div>
        </div>

        <!-- Form thêm / sửa CLO thủ công -->
        <form class="p-4 rounded-xl border border-border bg-surface space-y-3" @submit.prevent="submitCLOForm">
          <div class="flex items-center justify-between">
            <h3 class="text-xs font-bold text-text-primary">
              {{ editingCLOId ? 'Chỉnh sửa Chuẩn đầu ra (CLO)' : 'Thêm Chuẩn đầu ra (CLO) thủ công' }}
            </h3>
            <button
              v-if="editingCLOId"
              type="button"
              class="text-xs font-semibold text-text-secondary hover:underline cursor-pointer"
              @click="resetCLOForm"
            >
              Hủy sửa
            </button>
          </div>

          <div class="grid grid-cols-1 sm:grid-cols-12 gap-3">
            <div class="sm:col-span-3">
              <label for="clo-code-input" class="block text-[11px] font-semibold text-text-secondary mb-1">
                Mã CLO
              </label>
              <input
                id="clo-code-input"
                v-model="cloFormCode"
                type="text"
                placeholder="CLO1"
                class="w-full px-3 py-2 rounded-lg bg-surface border border-outline text-xs font-bold text-text-primary focus:outline-none focus:ring-2 focus:ring-primary"
              />
            </div>
            <div class="sm:col-span-9">
              <label for="clo-desc-input" class="block text-[11px] font-semibold text-text-secondary mb-1">
                Mô tả chuẩn đầu ra
              </label>
              <input
                id="clo-desc-input"
                v-model="cloFormDescription"
                type="text"
                placeholder="Ví dụ: Phân tích và đánh giá độ phức tạp thuật toán..."
                class="w-full px-3 py-2 rounded-lg bg-surface border border-outline text-xs text-text-primary focus:outline-none focus:ring-2 focus:ring-primary"
              />
            </div>
          </div>

          <div v-if="cachedChapters.length > 0" class="space-y-1.5">
            <span class="block text-[11px] font-semibold text-text-secondary">
              Ánh xạ xuống các chương tương ứng:
            </span>
            <div class="flex flex-wrap gap-1.5">
              <label
                v-for="ch in cachedChapters"
                :key="`clo-form-ch-${ch.id}`"
                class="inline-flex items-center gap-1.5 px-2.5 py-1 rounded-lg border border-border bg-surface-container-low text-xs text-text-primary cursor-pointer"
              >
                <input
                  type="checkbox"
                  :checked="cloFormChapterIds.includes(ch.id)"
                  class="rounded border-outline text-primary focus:ring-primary"
                  @change="toggleCLOFormChapter(ch.id)"
                />
                <span>Chương {{ ch.chapter_index }}</span>
              </label>
            </div>
          </div>

          <div class="flex justify-end">
            <Button
              type="submit"
              variant="primary"
              size="sm"
              :is-loading="createCLOMutation.isPending.value || updateCLOMutation.isPending.value"
            >
              <template #leftIcon>
                <Plus v-if="!editingCLOId" class="w-3.5 h-3.5" />
                <Check v-else class="w-3.5 h-3.5" />
              </template>
              {{ editingCLOId ? 'Cập nhật CLO' : 'Thêm CLO' }}
            </Button>
          </div>
        </form>

        <!-- Danh sách CLO hiện có -->
        <div class="space-y-2 max-h-64 overflow-y-auto pr-1">
          <p v-if="courseCLOs.length === 0" class="text-xs text-text-muted italic text-center py-4">
            Chưa có chuẩn đầu ra (CLO) nào được cấu hình cho môn học này.
          </p>
          <div
            v-for="clo in courseCLOs"
            :key="clo.id"
            class="p-3 rounded-xl border border-border bg-surface-container-low flex items-start justify-between gap-3"
          >
            <div class="min-w-0 space-y-1">
              <div class="flex flex-wrap items-center gap-1.5">
                <Badge variant="primary">[{{ clo.code }}]</Badge>
                <Badge variant="neutral">
                  {{ clo.source === 'syllabus_ai' ? 'Đề cương AI' : 'Thủ công' }}
                </Badge>
                <span
                  v-for="chId in clo.chapter_ids"
                  :key="`${clo.id}-${chId}`"
                  class="text-[11px] font-medium px-2 py-0.5 rounded-md bg-surface border border-border text-text-secondary"
                >
                  Chương {{ cachedChapters.find((c) => c.id === chId)?.chapter_index ?? '?' }}
                </span>
              </div>
              <p class="text-xs text-text-primary leading-relaxed">{{ clo.description }}</p>
            </div>

            <div class="flex items-center gap-1 shrink-0">
              <button
                type="button"
                class="p-1.5 rounded-lg text-text-secondary hover:text-primary-text hover:bg-surface cursor-pointer"
                title="Chỉnh sửa CLO"
                @click="startEditCLO(clo)"
              >
                <Pencil class="w-3.5 h-3.5" aria-hidden="true" />
              </button>
              <button
                type="button"
                class="p-1.5 rounded-lg text-text-secondary hover:text-error hover:bg-surface cursor-pointer"
                title="Xóa CLO"
                @click="handleDeleteCLO(clo)"
              >
                <Trash2 class="w-3.5 h-3.5" aria-hidden="true" />
              </button>
            </div>
          </div>
        </div>
      </div>

      <template #footer>
        <Button variant="outline" size="sm" @click="isCLOModalOpen = false">Đóng</Button>
      </template>
    </Modal>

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
