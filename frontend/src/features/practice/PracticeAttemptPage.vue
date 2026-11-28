<script setup lang="ts">
import { computed, onBeforeUnmount, onMounted, ref, watch } from 'vue';
import { onBeforeRouteLeave, RouterLink, useRoute, useRouter } from 'vue-router';
import {
  ArrowLeft,
  CheckCircle2,
  Clock,
  Cloud,
  CloudOff,
  Loader2,
  Sparkles,
  AlertCircle,
  HelpCircle,
  FileCheck,
  RotateCcw,
  Download,
} from 'lucide-vue-next';
import Card from '../../components/ui/Card.vue';
import Button from '../../components/ui/Button.vue';
import Badge from '../../components/ui/Badge.vue';
import Skeleton from '../../components/ui/Skeleton.vue';
import AIMarkdown from '../../components/ui/AIMarkdown.vue';
import { useAuthStore } from '../../stores/auth';
import { useUIStore } from '../../stores/ui';
import { exportPracticeAttempt, saveAttemptDraftKeepalive } from '../../api/practice';
import { exportQuestionBank } from '../../api/questionBanks';
import {
  useAttemptDetail,
  useQuestionBankDetail,
  useRegradeAttempt,
  useSaveAttemptDraft,
  useStartAttempt,
  useSubmitAttempt,
} from './composables';
import { buildAnswerText } from './answerUtils';
import {
  clearPracticeDraft,
  loadPracticeDraft,
  mergeServerAndLocalAnswers,
  savePracticeDraft,
} from './draftStorage';
import type { PracticeQuestionDTO, RubricCriterionGrade } from '../../types';

const route = useRoute();
const router = useRouter();
const authStore = useAuthStore();
const uiStore = useUIStore();

const currentUserId = computed(() => authStore.user?.id ?? null);

const bankId = computed(() =>
  typeof route.params.bankId === 'string' ? route.params.bankId : undefined
);
const attemptIdParam = computed(() =>
  typeof route.query.attempt_id === 'string' ? route.query.attempt_id : null
);

const attemptId = ref<string | null>(attemptIdParam.value);
// Câu trả lời của người dùng: key là question_id, value là chuỗi hoặc option đã chọn
const userAnswers = ref<Record<string, string>>({});
// Trạng thái đang đợi chấm polling
const isWaitingForGrading = ref(false);
const exportingMode = ref<'questions_only' | 'review' | null>(null);
const draftSaveState = ref<'idle' | 'saving' | 'saved' | 'local_only'>('idle');
const lastSavedAt = ref<number | null>(null);
const hydratedAttemptId = ref<string | null>(null);
const hasUnsyncedChanges = ref(false);
let draftDebounceTimer: ReturnType<typeof setTimeout> | null = null;

const clearDraftTimer = () => {
  if (draftDebounceTimer !== null) {
    clearTimeout(draftDebounceTimer);
    draftDebounceTimer = null;
  }
};

const formattedLastSavedTime = computed(() => {
  if (!lastSavedAt.value) return '';
  return new Date(lastSavedAt.value).toLocaleTimeString('vi-VN', {
    hour: '2-digit',
    minute: '2-digit',
  });
});

const handleExportQuestionsOnly = async () => {
  const targetBankId = attemptData.value?.bank_id || bankId.value;
  if (!targetBankId || exportingMode.value) return;
  exportingMode.value = 'questions_only';
  try {
    await exportQuestionBank(targetBankId, 'questions_only');
    uiStore.addToast({
      title: 'Đã xuất đề bài (DOCX)',
      description: 'Tệp đề bài không kèm đáp án đã được tải xuống thiết bị của bạn.',
      variant: 'success',
    });
  } catch (err: unknown) {
    uiStore.addToast({
      title: 'Xuất tệp thất bại',
      description: err instanceof Error ? err.message : 'Không thể xuất đề bài.',
      variant: 'error',
    });
  } finally {
    exportingMode.value = null;
  }
};

const handleExportGradedReview = async () => {
  if (!attemptId.value || exportingMode.value) return;
  exportingMode.value = 'review';
  try {
    await exportPracticeAttempt(attemptId.value);
    uiStore.addToast({
      title: 'Đã xuất bài làm kèm đáp án (DOCX)',
      description:
        'Tệp bản xem lại bài làm cá nhân (kèm điểm số, nhận xét AI và đáp án chuẩn) đã được tải xuống.',
      variant: 'success',
    });
  } catch (err: unknown) {
    uiStore.addToast({
      title: 'Xuất tệp thất bại',
      description: err instanceof Error ? err.message : 'Không thể xuất kết quả bài làm.',
      variant: 'error',
    });
  } finally {
    exportingMode.value = null;
  }
};

const getConfidenceBadgeVariant = (level?: string | null): 'success' | 'warning' | 'danger' => {
  if (level === 'high') return 'success';
  if (level === 'medium') return 'warning';
  return 'danger';
};

const getConfidenceLabel = (level?: string | null, score?: number | null): string => {
  const base = level === 'high' ? 'Cao' : level === 'medium' ? 'Trung bình' : 'Thấp';
  return typeof score === 'number' ? `${base} (${Math.round(score * 100)}%)` : base;
};

// Reset local state when switching bankId on the same route
watch(bankId, (newId, oldId) => {
  if (oldId !== undefined && newId !== oldId) {
    clearDraftTimer();
    userAnswers.value = {};
    isWaitingForGrading.value = false;
    hydratedAttemptId.value = null;
    hasUnsyncedChanges.value = false;
    draftSaveState.value = 'idle';
    lastSavedAt.value = null;
    attemptId.value = attemptIdParam.value;
  }
});

// Cập nhật attemptId khi URL query thay đổi
watch(attemptIdParam, (val) => {
  if (val && val !== attemptId.value) {
    clearDraftTimer();
    hydratedAttemptId.value = null;
    userAnswers.value = {};
    hasUnsyncedChanges.value = false;
    draftSaveState.value = 'idle';
    lastSavedAt.value = null;
    attemptId.value = val;
  }
});

// API Queries & Mutations
const { data: bankData, isLoading: isLoadingBank } = useQuestionBankDetail(bankId);
const startAttemptMutation = useStartAttempt();
const saveDraftMutation = useSaveAttemptDraft();
const submitAttemptMutation = useSubmitAttempt();
const regradeAttemptMutation = useRegradeAttempt();

const {
  data: attemptData,
  isLoading: isLoadingAttempt,
  isError: isAttemptError,
  refetch: refetchAttempt,
} = useAttemptDetail(attemptId, { shouldPoll: isWaitingForGrading });

// Tự động khôi phục hoặc tạo lượt làm bài nếu chưa có attempt_id
watch(
  [attemptId, bankId],
  ([currentAttemptId, currentBankId]) => {
    if (!currentAttemptId && currentBankId && !startAttemptMutation.isPending.value) {
      startAttemptMutation.mutate(
        { bankId: currentBankId, resume: true },
        {
          onSuccess: (data) => {
            attemptId.value = data.attempt_id;
            router.replace({
              query: { ...route.query, attempt_id: data.attempt_id },
            });
          },
        }
      );
    }
  },
  { immediate: true }
);

// Trạng thái hiện tại từ backend
const currentStatus = computed(() => attemptData.value?.status || 'in_progress');
const isGraded = computed(
  () => currentStatus.value === 'graded' || Boolean(attemptData.value?.graded_at)
);
const isPendingRegrade = computed(() => currentStatus.value === 'pending_regrade');
const isGradingFailed = computed(
  () => currentStatus.value === 'grading_failed' || currentStatus.value === 'failed'
);

// Đồng bộ isWaitingForGrading khi attemptData đang ở status grading
watch(
  () => attemptData.value?.status,
  (status) => {
    if (status === 'grading' && !isWaitingForGrading.value) {
      isWaitingForGrading.value = true;
    }
  },
  { immediate: true }
);

// Theo dõi kết quả chấm khi polling
watch(
  [isWaitingForGrading, attemptData],
  ([waiting, data]) => {
    if (waiting && data) {
      if (data.status === 'graded' || data.graded_at) {
        isWaitingForGrading.value = false;
        uiStore.addToast({
          title: 'Bài làm đã được chấm',
          description: `AI đã chấm xong bài thi "${data.bank_name}". Điểm số: ${data.total_score} điểm.`,
          variant: 'success',
        });
      } else if (data.status === 'pending_regrade') {
        isWaitingForGrading.value = false;
        uiStore.addToast({
          title: 'Đang chờ chấm lại tự luận',
          description:
            'Các câu trắc nghiệm và câu ngắn đã được chấm ngay. Câu tự luận đang ở trạng thái Chờ chấm lại do AI tạm gián đoạn.',
          variant: 'warning',
        });
      } else if (data.status === 'grading_failed' || data.status === 'failed') {
        isWaitingForGrading.value = false;
        uiStore.addToast({
          title: 'Chấm bài không thành công',
          description:
            'Hệ thống AI gặp sự cố khi chấm câu tự luận. Bài làm của bạn đã được bảo toàn an toàn.',
          variant: 'error',
        });
      }
    }
  }
);

// Danh sách câu hỏi: ưu tiên từ attemptData, nếu chưa có thì lấy từ bankData
// Sắp xếp cố định theo thứ tự: Trắc nghiệm -> Câu hỏi ngắn -> Tự luận
const questionTypeOrder: Record<string, number> = {
  multiple_choice: 0,
  short_answer: 1,
  essay: 2,
};

const questions = computed(() => {
  const rawQuestions =
    (attemptData.value?.questions && attemptData.value.questions.length > 0
      ? attemptData.value.questions
      : bankData.value?.questions) || [];
  return [...rawQuestions].sort(
    (a, b) =>
      (questionTypeOrder[a.question_type] ?? 99) -
      (questionTypeOrder[b.question_type] ?? 99)
  );
});

const results = computed(() => attemptData.value?.results || []);

const formattedFinalScore = computed(() => {
  const data = attemptData.value;
  if (!data || data.total_score === null || data.total_score === undefined) {
    return '—';
  }
  const normalized =
    data.max_score && data.max_score !== 10
      ? (data.total_score / data.max_score) * 10
      : data.total_score;
  return `${normalized.toFixed(1)} / 10`;
});

// Helper chuẩn hóa xuống dòng cho nhận xét của AI (không dính liền trên 1 dòng)
const getDisplayFeedback = (fb: string | null | undefined): string => {
  if (!fb) return '';
  let text = fb.trim();
  // Tách riêng "Chưa chính xác !" và nội dung đáp án đúng sang 2 dòng riêng biệt
  text = text.replace(/^(Chưa chính xác\s*[!.]?)\s+(Đáp án đúng là)/i, '$1\n\n$2');
  return text;
};

const getQuestionCitation = (currentQ: PracticeQuestionDTO) => {
  const doc = (
    bankData.value as unknown as {
      document?: { original_file_name?: string; title?: string };
    }
  )?.document;
  const bankQ = (bankData.value?.questions as PracticeQuestionDTO[] | undefined)?.find(
    (bq) => bq.id === currentQ.id
  );
  const citationMeta =
    currentQ.citation ??
    currentQ.source_metadata ??
    bankQ?.citation ??
    bankQ?.source_metadata;
  const rawMeta = (currentQ.metadata ?? bankQ?.metadata) as
    | Record<string, unknown>
    | null
    | undefined;

  const documentName =
    currentQ.document_name ||
    citationMeta?.document_name ||
    (typeof rawMeta?.document_name === 'string' ? rawMeta.document_name : null) ||
    bankQ?.document_name ||
    (doc && (doc.original_file_name || doc.title)) ||
    null;

  const rawPage =
    currentQ.page_number ??
    citationMeta?.page_number ??
    rawMeta?.page_number ??
    bankQ?.page_number ??
    null;
  const pageNumber: string | number | null =
    (typeof rawPage === 'string' && rawPage.trim() !== '') ||
    typeof rawPage === 'number'
      ? rawPage
      : null;

  const quoteSnippet =
    currentQ.quote_snippet ||
    citationMeta?.quote_snippet ||
    (typeof rawMeta?.quote_snippet === 'string' ? rawMeta.quote_snippet : null) ||
    bankQ?.quote_snippet ||
    null;

  return {
    documentName,
    pageNumber,
    quoteSnippet,
    bankQ,
  };
};

// Helper trích dẫn nguồn tài liệu và căn cứ lý thuyết
const getDisplayRationale = (
  rItem: (typeof results.value)[number] | undefined,
  currentQ: PracticeQuestionDTO
): string => {
  const rawRationale = rItem?.rationale?.trim() || '';
  const isOldPlaceholder =
    !rawRationale ||
    rawRationale.includes('Chấm điểm tự động cho câu hỏi trắc nghiệm khách quan') ||
    rawRationale === 'Chấm điểm tự động cho câu hỏi trắc nghiệm khách quan.';

  if (!isOldPlaceholder && rawRationale.includes('Nguồn tài liệu')) {
    return rawRationale;
  }

  const { documentName, bankQ } = getQuestionCitation(currentQ);
  const chapterName =
    currentQ.chapter_name ||
    bankData.value?.chapter_name ||
    (currentQ.chapter_index ? `Chương ${currentQ.chapter_index}` : '') ||
    (bankData.value?.chapter_index ? `Chương ${bankData.value.chapter_index}` : '');

  const sourceParts = [documentName, chapterName].filter(Boolean);
  const sourceStr = sourceParts.join(' — ');

  const explanation =
    currentQ.explanation?.trim() ||
    bankQ?.explanation?.trim() ||
    (!isOldPlaceholder ? rawRationale : '') ||
    'Đối chiếu trực tiếp theo nội dung kiến thức được trích xuất từ tài liệu học tập và đáp án chuẩn của bộ câu hỏi.';

  return sourceStr
    ? `**Nguồn tài liệu:** ${sourceStr}\n\n**Căn cứ lý thuyết:**\n${explanation}`
    : `**Căn cứ lý thuyết:**\n${explanation}`;
};

const getOptionDisplayText = (opt: unknown, oIdx: number): string => {
  const optStr = String(opt);
  const letterLabel = String.fromCharCode(65 + oIdx);
  const hasPrefix = /^[A-Da-d][.):-]\s*/.test(optStr);
  return hasPrefix ? optStr : `${letterLabel}. ${optStr}`;
};

const getRubricRows = (
  rubric: unknown
): RubricCriterionGrade[] => {
  if (!rubric || !Array.isArray(rubric)) return [];
  return rubric as RubricCriterionGrade[];
};

const buildDraftAnswersPayload = () => {
  if (questions.value.length > 0) {
    return questions.value
      .filter((q) => Object.prototype.hasOwnProperty.call(userAnswers.value, q.id))
      .map((q) => ({
        question_id: q.id,
        answer_text: buildAnswerText(q.question_type, userAnswers.value[q.id] || ''),
      }));
  }
  return Object.entries(userAnswers.value).map(([question_id, val]) => ({
    question_id,
    answer_text: val.trim(),
  }));
};

const syncDraftToServer = async (options?: { keepalive?: boolean }) => {
  const activeAttemptId = attemptId.value;
  if (
    !activeAttemptId ||
    isGraded.value ||
    isWaitingForGrading.value ||
    currentStatus.value !== 'in_progress'
  ) {
    return;
  }
  clearDraftTimer();
  const answers = buildDraftAnswersPayload();
  if (answers.length === 0) return;

  if (options?.keepalive) {
    saveAttemptDraftKeepalive(activeAttemptId, { answers });
    hasUnsyncedChanges.value = false;
    return;
  }

  draftSaveState.value = 'saving';
  try {
    await saveDraftMutation.mutateAsync({
      attemptId: activeAttemptId,
      payload: { answers },
    });
    hasUnsyncedChanges.value = false;
    draftSaveState.value = 'saved';
    lastSavedAt.value = Date.now();
  } catch {
    draftSaveState.value = 'local_only';
  }
};

const scheduleDraftSync = (questionType?: string | null) => {
  clearDraftTimer();
  const delayMs = questionType === 'multiple_choice' ? 500 : 1500;
  draftDebounceTimer = setTimeout(() => {
    draftDebounceTimer = null;
    void syncDraftToServer();
  }, delayMs);
};

// Khôi phục dữ liệu bài làm từ Backend kết hợp bản nháp localStorage
watch(
  [attemptId, attemptData],
  ([activeId, data]) => {
    if (!activeId || !data || data.id !== activeId) return;

    if (data.status !== 'in_progress' || data.graded_at || data.submitted_at) {
      clearPracticeDraft(currentUserId.value, activeId);
      hydratedAttemptId.value = activeId;
      hasUnsyncedChanges.value = false;
      draftSaveState.value = 'idle';
      return;
    }

    if (hydratedAttemptId.value === activeId) return;

    const localDraft = loadPracticeDraft(currentUserId.value, activeId);
    const merged = mergeServerAndLocalAnswers({
      serverResults: data.results,
      serverUpdatedAt: data.updated_at,
      serverStartedAt: data.started_at,
      localDraft,
    });
    userAnswers.value = merged.answers;
    hydratedAttemptId.value = activeId;

    if (merged.lastSavedAt) {
      lastSavedAt.value = merged.lastSavedAt;
      draftSaveState.value = 'saved';
    }
    if (merged.needsSync) {
      hasUnsyncedChanges.value = true;
      void syncDraftToServer();
    }
  },
  { immediate: true }
);

const flushDraftBeforeLeave = () => {
  if (hasUnsyncedChanges.value || draftDebounceTimer !== null) {
    void syncDraftToServer({ keepalive: true });
  }
};

onBeforeRouteLeave(() => {
  flushDraftBeforeLeave();
});

const handleVisibilityChange = () => {
  if (document.visibilityState === 'hidden') {
    flushDraftBeforeLeave();
  }
};

const handlePageHide = () => {
  flushDraftBeforeLeave();
};

onMounted(() => {
  document.addEventListener('visibilitychange', handleVisibilityChange);
  window.addEventListener('pagehide', handlePageHide);
});

onBeforeUnmount(() => {
  flushDraftBeforeLeave();
  clearDraftTimer();
  document.removeEventListener('visibilitychange', handleVisibilityChange);
  window.removeEventListener('pagehide', handlePageHide);
});

// Xử lý chọn đáp án
const handleAnswerChange = (
  questionId: string,
  val: string,
  questionType?: string | null
) => {
  if (isGraded.value || isWaitingForGrading.value || currentStatus.value !== 'in_progress') {
    return;
  }
  const nextAnswers = { ...userAnswers.value, [questionId]: val };
  userAnswers.value = nextAnswers;
  hasUnsyncedChanges.value = true;

  if (attemptId.value) {
    const rec = savePracticeDraft(
      currentUserId.value,
      attemptId.value,
      nextAnswers,
      bankId.value
    );
    lastSavedAt.value = rec.updatedAt;
  }
  scheduleDraftSync(questionType);
};

// Nộp bài thi (Hỗ trợ HTTP 200, 202, 409)
const handleSubmit = async () => {
  if (!attemptId.value || isGraded.value || isWaitingForGrading.value) return;

  clearDraftTimer();

  // Gom dữ liệu câu trả lời qua hàm buildAnswerText (giữ đủ cả câu đã khôi phục)
  const answersPayload = questions.value.map((q) => {
    const serverFallback = results.value.find((r) => r.question_id === q.id)?.answer_text || '';
    const rawVal = Object.prototype.hasOwnProperty.call(userAnswers.value, q.id)
      ? userAnswers.value[q.id]
      : serverFallback;
    return {
      question_id: q.id,
      answer_text: buildAnswerText(q.question_type, rawVal || ''),
    };
  });

  try {
    const res = await submitAttemptMutation.mutateAsync({
      attemptId: attemptId.value,
      payload: { answers: answersPayload },
    });

    clearPracticeDraft(currentUserId.value, attemptId.value);
    hasUnsyncedChanges.value = false;
    draftSaveState.value = 'idle';

    if (
      res.status === 'grading' ||
      res.graded_at === null ||
      res.graded_at === undefined
    ) {
      // Trường hợp HTTP 202 Accepted: Chấm nền bất đồng bộ qua Celery
      isWaitingForGrading.value = true;
      uiStore.addToast({
        title: 'Đã nộp bài thi (Đang chấm nền)',
        description:
          'Hệ thống đang xếp hàng chấm điểm tự luận bằng AI. Bạn có thể đợi hoặc làm việc khác...',
        variant: 'info',
      });
    } else {
      // Trường hợp HTTP 200 OK: Chấm điểm xong ngay lập tức
      isWaitingForGrading.value = false;
      uiStore.addToast({
        title: 'Đã chấm điểm thành công',
        description: `Kết quả thi: ${res.total_score} / ${res.max_score || 10} điểm.`,
        variant: 'success',
      });
    }
  } catch (err: unknown) {
    const errMsg = err instanceof Error ? err.message : 'Không thể nộp bài thi.';
    const isConflict =
      errMsg.includes('409') ||
      errMsg.toLowerCase().includes('already') ||
      errMsg.toLowerCase().includes('graded again');

    uiStore.addToast({
      title: isConflict ? 'Bài làm đã nộp' : 'Lỗi nộp bài',
      description: isConflict
        ? 'Lượt làm bài này đã được nộp hoặc chấm điểm trước đó, không thể nộp lại.'
        : errMsg,
      variant: isConflict ? 'warning' : 'error',
    });
  }
};

// Yêu cầu Chấm lại bài thi (khi gặp lỗi grading_failed)
const handleRegrade = async () => {
  if (!attemptId.value || regradeAttemptMutation.isPending.value) return;
  try {
    await regradeAttemptMutation.mutateAsync(attemptId.value);
    isWaitingForGrading.value = true;
    uiStore.addToast({
      title: 'Đã gửi yêu cầu chấm lại',
      description: 'Hệ thống đang xếp hàng chấm lại bài thi của bạn...',
      variant: 'info',
    });
  } catch (err: unknown) {
    const errMsg =
      err instanceof Error ? err.message : 'Không thể yêu cầu chấm lại.';
    uiStore.addToast({
      title: 'Lỗi chấm lại',
      description: errMsg,
      variant: 'error',
    });
  }
};

// Làm lại bài thi mới
const handleRetake = async () => {
  if (!bankId.value) return;
  try {
    clearDraftTimer();
    const res = await startAttemptMutation.mutateAsync({
      bankId: bankId.value,
      resume: false,
    });
    userAnswers.value = {};
    hydratedAttemptId.value = null;
    hasUnsyncedChanges.value = false;
    draftSaveState.value = 'idle';
    lastSavedAt.value = null;
    isWaitingForGrading.value = false;
    attemptId.value = res.attempt_id;
    router.push({
      query: { ...route.query, attempt_id: res.attempt_id },
    });
    uiStore.addToast({
      title: 'Bắt đầu lượt làm mới',
      description: 'Chúc bạn đạt điểm cao hơn ở lần thử này!',
      variant: 'success',
    });
  } catch {
    uiStore.addToast({
      title: 'Lỗi khởi tạo lượt mới',
      description: 'Không thể tạo lượt làm bài.',
      variant: 'error',
    });
  }
};

const isLoading = computed(
  () =>
    (Boolean(attemptId.value) && isLoadingAttempt.value && !attemptData.value) ||
    (!attemptId.value && isLoadingBank.value && !bankData.value)
);

const formatDifficultyLabel = (diff?: string | null): string => {
  if (!diff) return '';
  const lower = diff.toLowerCase();
  if (lower === 'easy') return 'Dễ';
  if (lower === 'medium') return 'Trung bình';
  if (lower === 'hard') return 'Khó';
  return diff;
};

const formatBankDescription = (desc?: string | null): string => {
  if (!desc) {
    return 'Hệ thống tự động chấm trắc nghiệm và đánh giá tự luận theo Rubric tiêu chí chuẩn.';
  }
  return desc
    .replace(/mức độ\s+easy\b/gi, 'mức độ Dễ')
    .replace(/mức độ\s+medium\b/gi, 'mức độ Trung bình')
    .replace(/mức độ\s+hard\b/gi, 'mức độ Khó');
};

const questionCards = computed(() =>
  questions.value.map((q, idx) => {
    const resultItem = results.value.find((r) => r.question_id === q.id);
    const userAns = Object.prototype.hasOwnProperty.call(userAnswers.value, q.id)
      ? userAnswers.value[q.id]
      : resultItem?.answer_text || '';
    const options = Array.isArray(q.options) ? q.options : null;
    const isEssay = q.question_type === 'essay';
    const isShortAnswer = q.question_type === 'short_answer';
    const isMultipleChoice =
      q.question_type === 'multiple_choice' || (!isEssay && !isShortAnswer);
    const citation = getQuestionCitation(q);
    const rubricRows = getRubricRows(resultItem?.rubric_breakdown);

    return {
      q,
      idx,
      resultItem,
      userAns,
      options,
      isEssay,
      isShortAnswer,
      isMultipleChoice,
      citation,
      rubricRows,
    };
  })
);
</script>

<template>
  <div class="space-y-6 max-w-4xl mx-auto pb-12 min-w-0 overflow-x-hidden">
    <!-- Top Navigation -->
    <div class="flex items-center justify-between">
      <RouterLink
        to="/practice"
        class="inline-flex items-center gap-1.5 text-xs text-[#7C3AED] hover:underline font-bold"
      >
        <ArrowLeft class="w-3.5 h-3.5" />
        Quay lại Ngân hàng đề
      </RouterLink>

      <div class="flex items-center gap-2 flex-wrap justify-end">
        <div
          v-if="currentStatus === 'in_progress' && draftSaveState !== 'idle'"
          class="inline-flex items-center gap-1.5 px-3 py-1.5 rounded-xl bg-surface border border-border text-[11px] font-medium text-text-secondary"
        >
          <Loader2
            v-if="draftSaveState === 'saving'"
            class="w-3.5 h-3.5 animate-spin text-primary"
          />
          <CloudOff
            v-else-if="draftSaveState === 'local_only'"
            class="w-3.5 h-3.5 text-warning"
          />
          <Cloud v-else class="w-3.5 h-3.5 text-success" />
          <span>
            {{
              draftSaveState === 'saving'
                ? 'Đang lưu nháp...'
                : draftSaveState === 'local_only'
                  ? 'Đã lưu tạm trên máy'
                  : formattedLastSavedTime
                    ? `Đã lưu nháp lúc ${formattedLastSavedTime}`
                    : 'Đã tự động lưu nháp'
            }}
          </span>
        </div>

        <div
          class="flex items-center gap-2 px-3.5 py-1.5 rounded-xl bg-white border border-[#E5E7EB] text-xs font-mono font-bold text-[#6D28D9] tabular-nums shadow-xs"
        >
          <Clock class="w-3.5 h-3.5" />
          <span>
            {{
              isGraded
                ? 'Đã hoàn thành'
                : isWaitingForGrading
                  ? 'Đang chấm điểm'
                  : 'Thời gian: Tự do'
            }}
          </span>
        </div>
      </div>
    </div>

    <!-- Loading Skeleton -->
    <div v-if="isLoading" class="space-y-4">
      <Skeleton class-name="h-28 rounded-2xl" />
      <Skeleton class-name="h-64 rounded-2xl" />
    </div>

    <!-- Error State -->
    <Card v-if="isAttemptError && !isLoading" class="p-8 text-center space-y-3">
      <AlertCircle class="w-10 h-10 text-rose-500 mx-auto" />
      <p class="text-sm font-semibold text-rose-600">
        Không thể tải thông tin lượt làm bài thi.
      </p>
      <Button variant="outline" size="sm" @click="refetchAttempt()">
        Tải lại
      </Button>
    </Card>

    <!-- Header Card -->
    <div
      v-if="!isLoading"
      class="bg-white p-6 rounded-2xl border border-[#E5E7EB] shadow-xs flex flex-col sm:flex-row sm:items-center justify-between gap-4 min-w-0 overflow-hidden"
    >
      <div class="min-w-0 flex-1">
        <div class="flex items-center gap-2 mb-2">
          <Badge v-if="currentStatus === 'graded'" variant="success">
            Đã hoàn thành &amp; Chấm điểm
          </Badge>
          <Badge
            v-else-if="currentStatus === 'grading' || isWaitingForGrading"
            variant="lavender"
            class="animate-pulse"
          >
            Đang chấm bài AI...
          </Badge>
          <Badge v-else-if="currentStatus === 'submitted'" variant="lavender">
            Đã nộp bài
          </Badge>
          <Badge v-else-if="currentStatus === 'pending_regrade'" variant="warning">
            Chờ chấm lại
          </Badge>
          <Badge
            v-else-if="currentStatus === 'grading_failed' || currentStatus === 'failed'"
            variant="danger"
          >
            Chấm bài không thành công
          </Badge>
          <Badge v-else variant="primary">Đang làm bài</Badge>

          <span class="text-xs font-mono text-[#64748B]">
            {{ questions.length }} câu hỏi
          </span>
        </div>

        <h1 class="text-xl font-extrabold text-[#334155] tracking-tight break-words">
          {{ attemptData?.bank_name || bankData?.name || 'Bài Luyện Tập' }}
        </h1>
        <p class="text-xs text-[#64748B] mt-1 break-words">
          {{ formatBankDescription(bankData?.description) }}
        </p>
      </div>

      <!-- Xuất đề bài (DOCX) khi chưa chấm xong, và 2 nút Xuất DOCX (đề bài / bản xem lại có đáp án) khi AI đã chấm xong -->
      <div
        v-if="isGraded"
        class="flex flex-col items-end gap-2 shrink-0"
      >
        <div class="px-5 py-3 rounded-2xl bg-primary-container border border-primary-border text-right">
          <span class="text-[10px] font-mono font-bold uppercase text-primary-text block">
            Điểm tổng kết
          </span>
          <span class="text-2xl font-mono font-extrabold text-primary-text tabular-nums">
            {{ formattedFinalScore }}
          </span>
        </div>
        <div class="flex flex-wrap items-center justify-end gap-1.5">
          <Button
            variant="outline"
            size="sm"
            :is-loading="exportingMode === 'questions_only'"
            :disabled="Boolean(exportingMode)"
            @click="handleExportQuestionsOnly"
          >
            <template #leftIcon>
              <Download class="w-3.5 h-3.5" />
            </template>
            Đề bài
          </Button>
          <Button
            variant="outline"
            size="sm"
            :is-loading="exportingMode === 'review'"
            :disabled="Boolean(exportingMode)"
            @click="handleExportGradedReview"
          >
            <template #leftIcon>
              <Download class="w-3.5 h-3.5" />
            </template>
            Đáp án
          </Button>
        </div>
      </div>
      <div
        v-else
        class="flex items-center justify-end shrink-0"
      >
        <Button
          variant="outline"
          size="sm"
          :is-loading="exportingMode === 'questions_only'"
          :disabled="Boolean(exportingMode) || !(attemptData?.bank_id || bankId)"
          @click="handleExportQuestionsOnly"
        >
          <template #leftIcon>
            <Download class="w-3.5 h-3.5" />
          </template>
          Đề bài
        </Button>
      </div>
    </div>

    <!-- Thông báo Chờ chấm lại (pending_regrade — YC 12 & 13 Tier 4 Graceful Degradation) -->
    <div
      v-if="isPendingRegrade"
      class="p-4 rounded-2xl bg-amber-50 border border-amber-200 flex flex-col sm:flex-row sm:items-center justify-between gap-3 text-amber-950"
    >
      <div class="flex items-start gap-3">
        <AlertCircle class="w-5 h-5 text-amber-600 shrink-0 mt-0.5" />
        <div class="text-xs space-y-1">
          <p class="font-bold">Một số câu tự luận đang ở trạng thái Chờ chấm lại (pending_regrade)</p>
          <p class="text-amber-900">
            Các câu Trắc nghiệm và Câu trả lời ngắn đã được chấm tức thì. Do hệ thống AI tạm gián đoạn, câu tự luận của bạn đã được lưu an toàn — hãy nhấn "Chấm lại" sau ít phút.
          </p>
        </div>
      </div>
      <Button
        variant="primary"
        size="sm"
        :is-loading="regradeAttemptMutation.isPending.value"
        class="shrink-0 text-xs font-bold"
        @click="handleRegrade"
      >
        <template #leftIcon>
          <RotateCcw class="w-3.5 h-3.5" />
        </template>
        Chấm lại
      </Button>
    </div>

    <!-- Thông báo Chấm thất bại (grading_failed) kèm nút Chấm lại -->
    <div
      v-if="isGradingFailed"
      class="p-4 rounded-2xl bg-rose-50 border border-rose-200 flex flex-col sm:flex-row sm:items-center justify-between gap-3 text-rose-900"
    >
      <div class="flex items-start gap-3">
        <AlertCircle class="w-5 h-5 text-rose-600 shrink-0 mt-0.5" />
        <div class="text-xs space-y-1">
          <p class="font-bold">Chấm bài bằng AI không thành công</p>
          <p class="text-rose-800">
            Hệ thống AI gặp sự cố hoặc quá thời gian chờ khi đánh giá bài làm. Toàn bộ câu trả lời của bạn đã được bảo toàn an toàn, bạn có thể bấm "Chấm lại" để hệ thống chấm lại ngay.
          </p>
        </div>
      </div>
      <Button
        variant="danger"
        size="sm"
        :is-loading="regradeAttemptMutation.isPending.value"
        class="shrink-0 text-xs font-bold"
        @click="handleRegrade"
      >
        <template #leftIcon>
          <RotateCcw class="w-3.5 h-3.5" />
        </template>
        Chấm lại
      </Button>
    </div>

    <!-- Thông báo Đang chấm bài (Polling) -->
    <div
      v-if="isWaitingForGrading"
      class="p-4 rounded-2xl bg-amber-50 border border-amber-200 flex items-start justify-between gap-3 text-amber-900"
    >
      <div class="flex items-start gap-3">
        <Sparkles class="w-5 h-5 text-amber-600 shrink-0 mt-0.5 animate-spin" />
        <div class="text-xs space-y-1">
          <p class="font-bold">Đang chấm bài bằng AI...</p>
          <p class="text-amber-800">
            Hệ thống đang tiến hành đối chiếu bài làm của bạn với rubric giáo trình. Bạn có thể đợi ở đây hoặc rời trang làm việc khác; khi có kết quả, thông báo sẽ tự động cập nhật.
          </p>
        </div>
      </div>
      <Button
        variant="outline"
        size="sm"
        class="shrink-0 text-xs"
        @click="refetchAttempt()"
      >
        Làm mới kết quả
      </Button>
    </div>

    <!-- Danh sách các câu hỏi -->
    <div v-if="!isLoading" class="space-y-4">
      <Card
        v-for="item in questionCards"
        :key="item.q.id"
        class="space-y-4 min-w-0 overflow-hidden"
      >
        <!-- Header câu hỏi -->
        <div class="flex items-center justify-between gap-2 flex-wrap">
          <span class="text-xs font-mono font-bold text-[#7C3AED] uppercase">
            Câu 0{{ item.idx + 1 }}{{ item.q.difficulty ? ` • Mức độ: ${formatDifficultyLabel(item.q.difficulty)}` : '' }}
          </span>
          <div class="flex items-center gap-2 flex-wrap shrink-0">
            <Badge
              v-for="cloCode in item.q.clo_codes || []"
              :key="`q-clo-${item.q.id}-${cloCode}`"
              variant="primary"
            >
              [{{ cloCode }}]
            </Badge>
            <Badge variant="neutral">
              {{
                item.isEssay
                  ? 'TỰ LUẬN'
                  : item.isShortAnswer
                    ? 'CÂU HỎI NGẮN'
                    : 'TRẮC NGHIỆM'
              }}
            </Badge>
            <Badge
              v-if="isGraded && item.resultItem?.confidence_level"
              :variant="getConfidenceBadgeVariant(item.resultItem.confidence_level)"
            >
              Độ tin cậy: {{ getConfidenceLabel(item.resultItem.confidence_level, item.resultItem.confidence_score) }}
            </Badge>
            <Badge
              v-if="isGraded && item.resultItem?.needs_review"
              variant="warning"
            >
              Cần xem xét lại
            </Badge>
            <span
              v-if="isGraded && item.resultItem"
              class="text-xs font-mono font-bold text-primary-text"
            >
              {{ item.resultItem.score ?? 0 }} / {{ item.resultItem.max_score ?? (item.isEssay ? 3 : 1) }} điểm
            </span>
          </div>
        </div>

        <!-- Nội dung câu hỏi -->
        <div class="text-sm sm:text-base font-bold text-[#334155] leading-relaxed min-w-0 overflow-hidden break-words">
          <AIMarkdown :content="item.q.content" />
        </div>

        <!-- Khu vực lựa chọn trắc nghiệm -->
        <div
          v-if="item.isMultipleChoice && item.options && item.options.length > 0"
          class="space-y-2.5 pt-1 min-w-0"
        >
          <button
            v-for="(opt, oIdx) in item.options"
            :key="oIdx"
            type="button"
            :disabled="isGraded || isWaitingForGrading"
            :class="[
              'w-full min-w-0 text-left p-3.5 rounded-xl border text-sm transition-all flex items-center gap-3.5 cursor-pointer disabled:cursor-default',
              item.userAns === String(opt)
                ? 'border-primary bg-primary-container/60 text-text-primary font-medium shadow-2xs ring-1 ring-primary/30'
                : 'border-border bg-surface/60 hover:bg-surface-container hover:border-primary/50 text-text-primary',
            ]"
            @click="handleAnswerChange(item.q.id, String(opt), item.q.question_type)"
          >
            <div
              :class="[
                'w-5 h-5 rounded-full border-2 flex items-center justify-center shrink-0 transition-colors',
                item.userAns === String(opt)
                  ? 'border-primary bg-surface'
                  : 'border-border bg-surface',
              ]"
            >
              <div
                v-if="item.userAns === String(opt)"
                class="w-2.5 h-2.5 rounded-full bg-primary"
              />
            </div>
            <div class="flex-1 min-w-0 break-words text-sm font-medium leading-relaxed">
              <AIMarkdown :content="getOptionDisplayText(opt, oIdx)" class="text-inherit" />
            </div>
          </button>
        </div>

        <!-- Ô nhập văn bản trả lời (chỉ hiển thị cho câu tự luận hoặc câu hỏi ngắn) -->
        <div v-if="!item.isMultipleChoice" class="pt-1">
          <textarea
            :rows="item.isEssay ? 4 : 2"
            :disabled="isGraded || isWaitingForGrading"
            :value="item.userAns"
            :placeholder="
              item.isEssay
                ? 'Nhập bài làm tự luận của bạn để AI chấm theo rubric...'
                : 'Nhập câu trả lời ngắn của bạn (từ khóa, định nghĩa, giải thích ngắn)...'
            "
            class="w-full p-3.5 rounded-xl border border-[#E5E7EB] bg-[#F8FAFC] focus:bg-white text-xs sm:text-sm text-[#334155] focus:outline-none focus:ring-2 focus:ring-[#7C3AED] disabled:bg-gray-50 disabled:text-gray-600"
            @input="handleAnswerChange(item.q.id, ($event.target as HTMLTextAreaElement).value, item.q.question_type)"
          />
        </div>

        <!-- Khối hiển thị kết quả sau khi chấm -->
        <div
          v-if="isGraded && item.resultItem"
          class="pt-3 border-t border-[#E5E7EB] space-y-3 min-w-0"
        >
          <!-- Nhận xét & Phản hồi -->
          <div
            v-if="item.resultItem.feedback"
            class="p-3.5 rounded-xl bg-emerald-50/70 border border-emerald-200 text-xs sm:text-sm text-emerald-900 space-y-1.5 min-w-0 overflow-hidden break-words"
          >
            <div class="font-bold flex items-center gap-1.5 text-emerald-800">
              <CheckCircle2 class="w-4 h-4 text-emerald-600 shrink-0" />
              <span>Nhận xét từ AI:</span>
            </div>
            <div class="text-emerald-950 leading-relaxed font-normal min-w-0 break-words">
              <AIMarkdown
                :content="getDisplayFeedback(item.resultItem.feedback)"
                class="text-inherit"
              />
            </div>
          </div>

          <!-- Căn cứ đối chiếu / Rationale & Trích dẫn tài liệu -->
          <div
            class="p-3.5 rounded-xl bg-violet-50/70 border border-violet-200 text-xs sm:text-sm text-violet-900 space-y-2 min-w-0 overflow-hidden break-words"
          >
            <div class="font-bold flex items-center gap-1.5 text-violet-800">
              <HelpCircle class="w-4 h-4 text-violet-600 shrink-0" />
              <span>Căn cứ lý thuyết:</span>
            </div>
            <div
              v-if="
                item.citation.documentName ||
                item.citation.pageNumber !== null ||
                item.citation.quoteSnippet
              "
              class="p-2.5 rounded-lg bg-white/80 border border-violet-200/80 space-y-1 text-xs text-violet-950 min-w-0 break-words"
            >
              <div
                v-if="item.citation.documentName || item.citation.pageNumber !== null"
                class="flex flex-wrap items-center gap-x-2 gap-y-1 font-semibold text-violet-900"
              >
                <span v-if="item.citation.documentName">
                  Tài liệu: {{ item.citation.documentName }}
                </span>
                <span
                  v-if="item.citation.pageNumber !== null"
                  class="font-mono text-[11px] px-1.5 py-0.5 rounded bg-violet-100 text-violet-800"
                >
                  Trang {{ item.citation.pageNumber }}
                </span>
              </div>
              <blockquote
                v-if="item.citation.quoteSnippet"
                class="border-l-2 border-violet-300 pl-2.5 italic text-violet-900/90 break-words"
              >
                &ldquo;{{ item.citation.quoteSnippet }}&rdquo;
              </blockquote>
            </div>
            <div class="text-violet-950 leading-relaxed font-normal min-w-0 break-words">
              <AIMarkdown
                :content="getDisplayRationale(item.resultItem, item.q)"
                class="text-inherit"
              />
            </div>
          </div>

          <!-- Đáp án tham khảo -->
          <div
            v-if="item.resultItem.reference_answer"
            class="p-3.5 rounded-xl bg-slate-50 border border-slate-200 text-xs sm:text-sm text-slate-800 space-y-1.5 min-w-0 overflow-hidden break-words"
          >
            <div class="font-bold flex items-center gap-1.5 text-slate-700">
              <FileCheck class="w-4 h-4 text-slate-600 shrink-0" />
              <span>Đáp án chuẩn tham khảo:</span>
            </div>
            <div class="text-slate-900 leading-relaxed font-medium min-w-0 break-words">
              <AIMarkdown :content="item.resultItem.reference_answer" />
            </div>
          </div>

          <!-- Bảng Rubric Breakdown (cho câu tự luận nếu có) -->
          <div v-if="item.rubricRows.length > 0" class="space-y-1.5 pt-1 min-w-0">
            <span class="text-[11px] font-mono font-bold uppercase text-[#64748B] block">
              Đánh giá chi tiết theo Rubric:
            </span>
            <div class="border border-[#E5E7EB] rounded-xl overflow-x-auto">
              <table class="w-full text-left text-xs">
                <thead class="bg-[#F8FAFC] border-b border-[#E5E7EB] text-[#64748B] font-bold">
                  <tr>
                    <th class="px-3 py-2">Tiêu chí đánh giá</th>
                    <th class="px-3 py-2">Điểm đạt</th>
                    <th class="px-3 py-2">Nhận xét chi tiết</th>
                  </tr>
                </thead>
                <tbody class="divide-y divide-[#E5E7EB]">
                  <tr
                    v-for="(rb, rIdx) in item.rubricRows"
                    :key="rIdx"
                    class="hover:bg-[#F8FAFC]"
                  >
                    <td class="px-3 py-2 font-bold text-[#334155]">
                      {{ rb.criterion_name }}
                    </td>
                    <td class="px-3 py-2 font-mono font-bold text-[#7C3AED]">
                      {{ rb.awarded_points }} / {{ rb.max_points }}
                    </td>
                    <td class="px-3 py-2 text-[#64748B]">
                      {{ rb.comment }}
                    </td>
                  </tr>
                </tbody>
              </table>
            </div>
          </div>
        </div>
      </Card>
    </div>

    <!-- Action Footer -->
    <div v-if="!isLoading" class="flex justify-end gap-3 pt-4">
      <div v-if="isGradingFailed" class="flex items-center gap-3">
        <Button
          variant="danger"
          size="md"
          :is-loading="regradeAttemptMutation.isPending.value"
          @click="handleRegrade"
        >
          <template #leftIcon>
            <RotateCcw class="w-4 h-4" />
          </template>
          Chấm lại bài này
        </Button>
        <Button variant="outline" size="md" @click="handleRetake">
          Làm lượt mới
        </Button>
        <Button variant="outline" size="md" @click="router.push('/practice')">
          Về danh sách đề
        </Button>
      </div>

      <div v-else-if="isGraded" class="flex items-center gap-3">
        <Button variant="outline" size="md" @click="handleRetake">
          <template #leftIcon>
            <RotateCcw class="w-4 h-4" />
          </template>
          Làm lại đề này
        </Button>
        <Button variant="primary" size="md" @click="router.push('/practice')">
          Về danh sách đề
        </Button>
      </div>

      <Button
        v-else-if="!isWaitingForGrading"
        variant="primary"
        size="lg"
        :disabled="submitAttemptMutation.isPending.value"
        :is-loading="submitAttemptMutation.isPending.value"
        @click="handleSubmit"
      >
        <template #leftIcon>
          <CheckCircle2 class="w-4 h-4" />
        </template>
        Nộp bài &amp; Chấm điểm AI
      </Button>
    </div>
  </div>
</template>
