import React, { useState, useEffect } from 'react';
import { useParams, Link, useNavigate } from 'react-router-dom';
import {
  ArrowLeft,
  BookOpen,
  FileText,
  Sparkles,
  Upload,
  Download,
  AlertCircle,
  Plus,
  RotateCw,
  ChevronRight,
  ChevronDown,
  ChevronUp,
  Folder,
  HelpCircle,
  Layers,
  Play,
  CheckSquare,
  CheckCircle2,
  Lock,
  Trash2,
} from 'lucide-react';
import { useQueryClient, useMutation } from '@tanstack/react-query';
import * as documentsApi from '../../api/documents';
import * as assignmentsApi from '../../api/assignments';
import { ConfirmDialog } from '../../components/ui/ConfirmDialog';
import { Card } from '../../components/ui/Card';
import { Badge } from '../../components/ui/Badge';
import { Button } from '../../components/ui/Button';
import { Tabs } from '../../components/ui/Tabs';
import { Modal } from '../../components/ui/Modal';
import { Skeleton } from '../../components/ui/Skeleton';
import { AIMarkdown } from '../../components/ui/AIMarkdown';
import { useUIStore } from '../../stores/ui';
import { useUploadQueue } from '../documents/useUploadQueue';
import { UploadQueueTray } from '../documents/UploadQueueTray';
import { DropzoneArea } from '../documents/DropzoneArea';
import {
  useCourse,
  useCourseChapters,
  useCourseDocuments,
  useUploadCourseDocument,
  useRetryDocument,
  useCourseSummary,
  useGenerateCourseSummary,
  useCourseQuestionBanks,
  useGenerateChapterQuestionBank,
  useBankAttempts,
  useStartPracticeAttempt,
  useCourseAssignments,
  useCourseExams,
} from './hooks';
import { usePracticeAttempts } from '../practice/hooks';
import { getCompletedBankIds, getExamUnlockStatus } from '../practice/examUnlockUtils';
import {
  DocumentPreviewThumbnail,
  EDUSENSE_3D_ASSETS,
} from '../../components/ui/EduSenseVisuals';
import {
  DOCUMENT_ROLE_OPTIONS,
  groupDocumentsByFolder,
  normalizeCourseChaptersList,
  resolveSyllabusBannerState,
  type DocumentData,
  type DocumentRole,
  type PracticeQuestionBankDTO,
  type AttemptDetailDTO,
  type AssignmentData,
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
  const summaryMatch = description.match(/\*{0,2}Tóm tắt nội dung\s*:\*{0,2}\s*([^\n]+)/i);
  if (summaryMatch?.[1]) {
    return summaryMatch[1].replace(/[#>*`]+/g, '').trim();
  }
  const goalMatch = description.match(/\*{0,2}Mục tiêu\s*:\*{0,2}\s*([^\n]+)/i);
  if (goalMatch?.[1]) {
    return goalMatch[1].replace(/[#>*`]+/g, '').trim();
  }
  return description
    .replace(/```[\s\S]*?```/g, ' ')
    .replace(/^\s*\d+\)\s*[^\n]*$/gm, ' ')
    .replace(/\*{0,2}(Bối cảnh|Mục tiêu)\s*:\*{0,2}/gi, ' ')
    .replace(/[#>*`|_-]+/g, ' ')
    .replace(/\s+/g, ' ')
    .trim();
};

export const CourseDetailPage: React.FC = () => {
  const { id } = useParams<{ id: string }>();
  const navigate = useNavigate();
  const [activeTab, setActiveTab] = useState<'summary' | 'materials' | 'assignments' | 'exams'>('summary');
  const [uploadRole, setUploadRole] = useState<DocumentRole>('lecture');
  const [isUploadModalOpen, setIsUploadModalOpen] = useState(false);
  const [expandedMaterialFolders, setExpandedMaterialFolders] = useState<Record<string, boolean>>({});
  const toggleMaterialFolder = (roleKey: DocumentRole) => {
    setExpandedMaterialFolders((prev) => ({ ...prev, [roleKey]: !prev[roleKey] }));
  };
  const addToast = useUIStore((state) => state.addToast);
  const uploadQueue = useUploadQueue();

  // Selected chapter for exercises tab
  const [selectedChapterIdx, setSelectedChapterIdx] = useState<number | null>(null);
  // Selected bank for detail modal
  const [selectedBank, setSelectedBank] = useState<PracticeQuestionBankDTO | null>(null);
  // Selected assignment/project for detail modal
  const [selectedAssignment, setSelectedAssignment] = useState<AssignmentData | null>(null);

  const handleOpenAssignmentDetail = (as: AssignmentData) => {
    const hasFiles = Boolean(as.files && as.files.length > 0);
    if (as.status === 'pending' && !hasFiles) {
      setSelectedAssignment({ ...as, status: 'in_progress' });
      void assignmentsApi
        .patchAssignment(as.id, { status: 'in_progress' })
        .then(() => {
          void queryClient.invalidateQueries({ queryKey: ['assignments'] });
        })
        .catch(() => undefined);
    } else {
      setSelectedAssignment(as);
    }
  };

  // Polling tracker for summary
  const [pollStartTime, setPollStartTime] = useState<number | null>(null);
  const [pollTimedOut, setPollTimedOut] = useState(false);

  // Modal xác nhận xóa tài liệu
  const [docToDelete, setDocToDelete] = useState<DocumentData | null>(null);
  const queryClient = useQueryClient();

  // Queries
  const {
    data: course,
    isLoading: isCourseLoading,
    isError: isCourseError,
  } = useCourse(id);

  const {
    data: chapterListData,
    isLoading: isChaptersLoading,
  } = useCourseChapters(id);

  const {
    data: documentsData,
  } = useCourseDocuments(id);

  const {
    data: assignmentsData,
  } = useCourseAssignments(id);

  const {
    data: examsData,
  } = useCourseExams(id);

  const documents = documentsData?.items ?? [];
  const readyDocs = documents.filter((d) => d.status === 'embedded');

  // Summary query with conditional polling (status === "generating" hoặc đang kích hoạt sinh tóm tắt)
  const hasReadyDocs = readyDocs.length > 0;

  const {
    data: summary,
  } = useCourseSummary(id, {
    enabled: Boolean(id),
    refetchInterval: (query) => {
      const status = query.state.data?.status;
      if (status === 'generating' && !pollTimedOut) {
        return 5000;
      }
      return false;
    },
  });

  // Mutations
  const uploadDocMutation = useUploadCourseDocument();
  const retryDocMutation = useRetryDocument();
  const deleteDocMutation = useMutation({
    mutationFn: (documentId: string) => documentsApi.deleteDocument(documentId),
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: ['documents'] });
      if (id) {
        queryClient.invalidateQueries({ queryKey: ['courses', id] });
        queryClient.invalidateQueries({ queryKey: ['courses', id, 'summary'] });
      }
      addToast({
        title: 'Xóa tài liệu thành công',
        description: `Tài liệu "${docToDelete?.title || docToDelete?.original_file_name}" đã được xóa khỏi hệ thống.`,
        variant: 'success',
      });
      setDocToDelete(null);
    },
    onError: (err: any) => {
      addToast({
        title: 'Xóa tài liệu thất bại',
        description: err?.message || 'Không thể xóa tài liệu. Vui lòng thử lại.',
        variant: 'error',
      });
    },
  });
  const generateSummaryMutation = useGenerateCourseSummary();
  const generateBankMutation = useGenerateChapterQuestionBank();
  const startAttemptMutation = useStartPracticeAttempt();
  const [isSubmitting, setIsSubmitting] = useState(false);

  const handleGenerateSummary = (forceRefresh = true) => {
    if (!id || isSubmitting || generateSummaryMutation.isPending) return;
    setIsSubmitting(true);
    generateSummaryMutation.mutate(
      {
        courseId: id,
        force_refresh: forceRefresh,
      },
      {
        onSuccess: () => {
          addToast({
            title: 'Đã cập nhật tóm tắt môn học',
            description: 'AI đã tổng hợp xong nội dung các chương mới nhất cho môn học.',
            variant: 'success',
          });
        },
        onError: (err) => {
          addToast({
            title: 'Không thể tóm tắt môn học',
            description:
              err instanceof Error && err.message
                ? err.message
                : 'Hệ thống AI tạm thời quá tải. Vui lòng thử lại sau.',
            variant: 'error',
          });
        },
        onSettled: () => {
          setIsSubmitting(false);
        },
      }
    );
  };

  const isGenerating =
    summary?.status === 'generating' || isSubmitting || generateSummaryMutation.isPending;
  const isCompleted = summary?.status === 'completed' && Boolean(summary?.overview);
  const hasSummary = isCompleted;
  const chapters = summary?.chapters || [];
  const keyConcepts = summary?.key_concepts || [];
  const [showAllConcepts, setShowAllConcepts] = useState(false);
  const visibleConcepts = showAllConcepts ? keyConcepts : keyConcepts.slice(0, 3);

  const cachedChapters = chapterListData?.items ?? [];
  const displayChapters = normalizeCourseChaptersList(cachedChapters, chapters);
  const { hasSyllabus, statusMessage: syllabusStatusMessage } = resolveSyllabusBannerState({
    course,
    chapterList: chapterListData,
    summary,
  });

  // Question Banks query
  const {
    data: questionBanksData,
  } = useCourseQuestionBanks(id);

  const questionBanks = (questionBanksData?.data ?? []).filter((b) => {
    const isActive = !b.status || b.status.toUpperCase() === 'ACTIVE';
    const qCount = b.question_count ?? b.questions?.length ?? 0;
    return isActive && qCount > 0;
  });
  const { data: practiceAttemptsData } = usePracticeAttempts();
  const completedBankIds = getCompletedBankIds(practiceAttemptsData?.data);
  const [expandedPracticeGroup, setExpandedPracticeGroup] = useState<
    'chapter' | 'midterm' | 'final' | 'other' | null
  >(null);

  const formatCourseBankTitle = (bank: PracticeQuestionBankDTO): string => {
    if (
      (bank.preset_type === 'chapter_review' || bank.bank_type === 'chapter') &&
      bank.chapter_index
    ) {
      return `Chương ${bank.chapter_index}`;
    }
    const clean = bank.name
      .replace(/^\[[^\]]+\]\s*/, '')
      .replace(/\s*-\s*Ôn tập theo chương$/i, '')
      .trim();
    return clean || bank.name;
  };

  const chapterBanks = [...questionBanks]
    .filter((b) => b.preset_type === 'chapter_review' || b.bank_type === 'chapter')
    .sort((a, b) => (a.chapter_index ?? 999) - (b.chapter_index ?? 999));
  const midtermBanks = questionBanks.filter((b) => b.preset_type === 'midterm');
  const finalBanks = questionBanks.filter(
    (b) => b.preset_type === 'final' && b.bank_type !== 'consolidated'
  );
  const otherBanks = questionBanks.filter(
    (b) =>
      b.preset_type !== 'chapter_review' &&
      b.bank_type !== 'chapter' &&
      b.preset_type !== 'midterm' &&
      !(b.preset_type === 'final' && b.bank_type !== 'consolidated')
  );

  const practiceGroups: Array<{
    key: 'chapter' | 'midterm' | 'final' | 'other';
    title: string;
    subtitle: string;
    banks: typeof questionBanks;
  }> = [
    {
      key: 'chapter',
      title: 'Bài tập theo chương',
      subtitle: `${chapterBanks.length} bài tập • Ôn tập củng cố từng chương`,
      banks: chapterBanks,
    },
    {
      key: 'midterm',
      title: 'Bài thi Giữa kỳ',
      subtitle: `${midtermBanks.length} đề thi • Kiểm tra kiến thức nửa đầu học phần`,
      banks: midtermBanks,
    },
    {
      key: 'final',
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

  // Attempts for selected bank
  const { data: bankAttemptsData } = useBankAttempts(selectedBank?.id);
  const bankAttempts = bankAttemptsData?.data ?? [];
  const latestAttempt = bankAttempts[0];

  // Monitor polling 2-minute timeout khi đang generating
  useEffect(() => {
    if (isGenerating && !pollTimedOut) {
      if (!pollStartTime) {
        setPollStartTime(Date.now());
      } else if (Date.now() - pollStartTime > 120 * 1000) {
        setPollTimedOut(true);
      }
    } else if (isCompleted) {
      setPollStartTime(null);
      setPollTimedOut(false);
    }
  }, [isGenerating, isCompleted, pollStartTime, pollTimedOut]);

  // Set default selected chapter if available
  useEffect(() => {
    if (chapters.length > 0 && selectedChapterIdx === null) {
      const firstIdx = typeof chapters[0].chapter_index === 'number' ? chapters[0].chapter_index : 1;
      setSelectedChapterIdx(firstIdx);
    }
  }, [chapters, selectedChapterIdx]);

  // Xử lý upload tài liệu kèm phân loại (Hỗ trợ hàng loạt & PPTX)
  const handleFilesSelected = (files: File[]) => {
    if (!files || files.length === 0 || !id) return;
    setIsUploadModalOpen(false);
    setActiveTab('materials');
    uploadQueue.enqueueFiles(files, id, uploadRole);
  };

  const openUploadModal = (role: DocumentRole = uploadRole) => {
    setUploadRole(role);
    setIsUploadModalOpen(true);
  };

  // Helper render attempt status
  const getAttemptStatusBadge = (att?: AttemptDetailDTO) => {
    if (!att) return <Badge variant="neutral">Chưa làm</Badge>;
    if (att.status === 'in_progress' && !att.submitted_at && !att.graded_at) {
      return <Badge variant="warning">Đang làm</Badge>;
    }
    // Hỗ trợ trạng thái chấm nền: submitted hoặc chưa có graded_at sau khi nộp
    if (att.graded_at === null && (att.submitted_at || att.status === 'submitted' || att.status === 'grading')) {
      return <Badge variant="lavender">Đang chấm</Badge>;
    }
    if (att.status === 'graded' || Boolean(att.graded_at)) {
      return (
        <Badge variant="success">
          Đã chấm ({att.total_score !== null && att.total_score !== undefined
            ? (att.max_score && att.max_score !== 10
                ? (att.total_score / att.max_score) * 10
                : att.total_score
              ).toFixed(1)
            : 0}/10đ)
        </Badge>
      );
    }
    return <Badge variant="neutral">{att.status}</Badge>;
  };

  // Handle start practice by bank object or bank ID
  const handleStartPracticeById = (bankId: string) => {
    startAttemptMutation.mutate(bankId, {
      onSuccess: (res) => {
        setSelectedBank(null);
        navigate(`/practice/${bankId}/attempt?attempt_id=${res.attempt_id}`);
      },
      onError: () => {
        setSelectedBank(null);
        navigate(`/practice/${bankId}/attempt`);
      },
    });
  };

  const handleStartPractice = (bank: PracticeQuestionBankDTO) => {
    handleStartPracticeById(bank.id);
  };

  // Handle generate question bank for chapter
  const handleGenerateBankForChapter = (chapIdx: number, chapTitle: string) => {
    if (!id) return;
    generateBankMutation.mutate(
      {
        courseId: id,
        payload: {
          chapter_index: chapIdx,
          chapter_name: chapTitle,
        },
      },
      {
        onSuccess: () => {
          addToast({
            title: 'Tạo bộ câu hỏi thành công',
            description: `Đã sinh bộ câu hỏi AI cho "${chapTitle}".`,
            variant: 'success',
          });
        },
        onError: (err) => {
          addToast({
            title: 'Tạo câu hỏi thất bại',
            description: (err as Error)?.message || 'Vui lòng thử lại.',
            variant: 'error',
          });
        },
      }
    );
  };

  // Loading Skeleton
  if (isCourseLoading) {
    return (
      <div className="space-y-6">
        <Skeleton className="h-4 w-40 rounded-md" />
        <Skeleton className="h-32 rounded-2xl" />
        <Skeleton className="h-12 rounded-xl" />
        <Skeleton className="h-80 rounded-2xl" />
      </div>
    );
  }

  // Course Error State
  if (isCourseError || !course) {
    return (
      <div className="bg-surface rounded-2xl p-10 border border-error-border text-center space-y-4 max-w-md mx-auto mt-8 shadow-[var(--elevation-card)]">
        <AlertCircle className="w-10 h-10 text-error mx-auto" aria-hidden="true" />
        <h2 className="text-base font-bold text-text-primary">Không tìm thấy môn học</h2>
        <p className="text-xs text-text-secondary">Môn học không tồn tại hoặc đã bị gỡ bỏ.</p>
        <Link to="/courses">
          <Button variant="primary" size="sm">
            Quay lại danh sách
          </Button>
        </Link>
      </div>
    );
  }

  const getRoleLabel = (role?: string) => {
    const found = DOCUMENT_ROLE_OPTIONS.find((item) => item.value === role);
    return found ? found.label : 'Bài giảng từng buổi';
  };

  return (
    <div className="space-y-6">
      {/* Navigation Back Link */}
      <div className="flex items-center gap-2 text-xs">
        <Link
          to="/courses"
          className="inline-flex items-center gap-1.5 text-primary-text hover:underline font-semibold py-1"
        >
          <ArrowLeft className="w-3.5 h-3.5" aria-hidden="true" />
          Quay lại Danh sách môn học
        </Link>
      </div>

      {/* Bento Workspace Header Card */}
      <div className="bg-surface p-6 sm:p-7 rounded-2xl border border-border shadow-[var(--elevation-card)] grid grid-cols-1 lg:grid-cols-12 gap-6 items-center">
        <div className="lg:col-span-8 space-y-2">
          <div className="flex items-center gap-2 flex-wrap">
            <Badge variant="lavender">{course.course_code || 'CHUNG'}</Badge>
            <Badge variant="neutral">
              {course.semester} - {course.academic_year}
            </Badge>
            <Badge variant={course.status === 'active' ? 'success' : 'neutral'}>
              {course.status === 'active' ? 'Đang học' : 'Đã lưu trữ'}
            </Badge>
            {hasSyllabus && <Badge variant="success">Có Đề cương</Badge>}
          </div>
          <h1 className="text-xl sm:text-2xl font-extrabold text-text-primary">{course.name}</h1>
          <p className="text-xs sm:text-sm text-text-secondary font-medium">
            Người hướng dẫn / Giảng viên: {course.instructor || 'Tự học trực tuyến'}
          </p>

          <div className="pt-2 flex flex-wrap items-center gap-3 text-xs font-semibold text-text-primary">
            <span className="px-3 py-1 rounded-xl bg-surface-container-low border border-border">
              Tài liệu sẵn sàng:{' '}
              <strong className="text-primary-text">
                {readyDocs.length}/{documents.length}
              </strong>
            </span>
            <span className="px-3 py-1 rounded-xl bg-surface-container-low border border-border">
              Chương trọng tâm:{' '}
              <strong className="text-primary-text">{displayChapters.length}</strong>
            </span>
            <span className="px-3 py-1 rounded-xl bg-surface-container-low border border-border">
              Bộ đề AI: <strong className="text-primary-text">{questionBanks.length}</strong>
            </span>
          </div>
        </div>

        <div className="lg:col-span-4 flex flex-col sm:flex-row lg:flex-col items-stretch sm:items-center lg:items-end justify-between gap-3 bg-primary-container/50 p-4 rounded-2xl border border-primary-border">
          <div className="flex items-center gap-3">
            <img
              src={EDUSENSE_3D_ASSETS.rag}
              alt="Minh họa RAG AI"
              className="w-12 h-12 rounded-xl object-cover border border-primary-border shrink-0"
            />
            <div className="text-left">
              <span className="text-[10px] font-mono font-bold uppercase text-on-primary-container block">
                Trợ lý RAG Môn học
              </span>
              <p className="text-xs font-bold text-text-primary">
                Hỏi đáp trực tiếp trên tài liệu môn này
              </p>
            </div>
          </div>

          <Link to={`/chat?course_id=${course.id}`} className="w-full sm:w-auto lg:w-full">
            <Button
              variant="primary"
              size="sm"
              className="w-full max-sm:min-h-[44px]"
              leftIcon={<Sparkles className="w-4 h-4" />}
            >
              Hỏi đáp AI môn này
            </Button>
          </Link>
        </div>
      </div>

      {/* Syllabus Fallback Banner */}
      {!hasSyllabus && (
        <div
          role="status"
          className="rounded-2xl bg-warning-container border border-warning-border px-4 py-3 text-xs sm:text-sm text-on-warning-container flex items-start sm:items-center gap-2.5"
        >
          <AlertCircle className="w-4.5 h-4.5 shrink-0 mt-0.5 sm:mt-0 text-warning" aria-hidden="true" />
          <p className="font-medium leading-relaxed">
            {syllabusStatusMessage}. Hãy tải lên Đề cương môn học để có đầu ra tóm tắt, bài tập và đồ án tốt nhất.
          </p>
        </div>
      )}

      {/* Tabs Row with "Tải tài liệu" Button on Far Right */}
      <div className="flex flex-col sm:flex-row items-stretch sm:items-center justify-between gap-3">
        <Tabs
          activeId={activeTab}
          onChange={(tab) => setActiveTab(tab as any)}
          items={[
            { id: 'summary', label: 'Tóm tắt môn học (AI)' },
            { id: 'materials', label: 'Tài liệu học tập', badgeCount: documents.length },
            { id: 'assignments', label: 'Bài tập' },
            { id: 'exams', label: 'Lịch thi', badgeCount: examsData?.total },
          ]}
        />

        <Button
          variant="outline"
          size="md"
          isLoading={uploadDocMutation.isPending}
          leftIcon={<Upload className="w-4 h-4 text-primary-text" />}
          onClick={() => openUploadModal(uploadRole)}
          className="font-semibold whitespace-nowrap self-end sm:self-auto"
        >
          Tải tài liệu lên
        </Button>
      </div>

      {/* TAB 1: TÓM TẮT MÔN HỌC (AI) */}
      {activeTab === 'summary' && (
        <div className="space-y-6">
          {/* Trường hợp 1: Đang chuẩn bị tóm tắt (status = "generating" hoặc đang yêu cầu tạo) */}
          {isGenerating && !pollTimedOut && (
            <Card className="w-full p-10 text-center rounded-2xl">
              <div className="max-w-md mx-auto space-y-4">
                <RotateCw
                  className="w-10 h-10 text-primary-text mx-auto animate-spin motion-reduce:animate-none"
                  strokeWidth={2}
                  aria-hidden="true"
                />
                <h2 className="text-base font-extrabold text-text-primary">
                  Đang chuẩn bị tóm tắt...
                </h2>
                <p className="text-xs text-text-secondary leading-relaxed">
                  Hệ thống đang tự động trích xuất nội dung từ tài liệu khóa học. Quá trình này sẽ mất một vài giây.
                </p>
              </div>
            </Card>
          )}

          {/* Trường hợp 2: Chưa có tóm tắt tổng quan (data=null hoặc chưa hoàn tất) */}
          {!isGenerating && !isCompleted && (
            <>
              {!hasReadyDocs ? (
                <Card className="w-full p-10 text-center rounded-2xl">
                  <div className="max-w-md mx-auto space-y-4">
                    <img
                      src={EDUSENSE_3D_ASSETS.rag}
                      alt="Tải tài liệu để AI tóm tắt"
                      className="w-24 h-24 rounded-2xl object-cover mx-auto border border-primary-border shadow-xs"
                    />
                    <h2 className="text-base font-extrabold text-text-primary">
                      Tải tài liệu lên để có thể tóm tắt môn học
                    </h2>
                    <p className="text-xs text-text-secondary leading-relaxed">
                      Sau khi bạn tải lên tài liệu học tập (PDF/DOCX/PPTX) và hệ thống trích xuất xong, bạn có thể bấm nút Tóm tắt để AI tổng hợp toàn bộ môn học.
                    </p>
                    <div className="pt-2 flex justify-center">
                      <Button
                        variant="primary"
                        size="md"
                        leftIcon={<Upload className="w-4 h-4" />}
                        onClick={() => openUploadModal('lecture')}
                      >
                        Tải tài liệu ngay
                      </Button>
                    </div>
                  </div>
                </Card>
              ) : (
                <Card className="w-full p-8 text-center rounded-2xl">
                  <div className="max-w-md mx-auto space-y-4">
                    <AlertCircle className="w-10 h-10 text-warning mx-auto" strokeWidth={2} aria-hidden="true" />
                    <h2 className="text-base font-extrabold text-text-primary">
                      Chưa có tóm tắt tổng quan môn học
                    </h2>
                    <p className="text-xs text-text-secondary leading-relaxed">
                      Môn học đã có {readyDocs.length} tài liệu sẵn sàng. Bạn có thể bấm nút dưới đây để tạo tóm tắt tổng quan cho toàn học phần.
                    </p>
                    <div className="pt-2 flex justify-center">
                      <Button
                        variant="primary"
                        size="md"
                        disabled={isSubmitting || generateSummaryMutation.isPending}
                        isLoading={isSubmitting || generateSummaryMutation.isPending}
                        leftIcon={<Sparkles className="w-4 h-4" />}
                        onClick={() => handleGenerateSummary(true)}
                      >
                        Tạo tóm tắt
                      </Button>
                    </div>
                  </div>
                </Card>
              )}

              {/* Vẫn hiển thị danh sách chương 1 cột nếu đã có chapter cached từ tài liệu */}
              {displayChapters.length > 0 && (
                <Card className="space-y-4 rounded-2xl">
                  <div className="border-b border-border pb-3">
                    <h2 className="text-base font-bold text-text-primary">
                      Cấu trúc các chương trọng tâm ({displayChapters.length})
                    </h2>
                    <p className="text-xs text-text-secondary mt-0.5">
                      Chọn một chương bên dưới để xem tóm tắt chi tiết và khái niệm cốt lõi
                    </p>
                  </div>
                  <div className="flex flex-col gap-4">
                    {displayChapters.map((chap) => (
                      <Link
                        key={chap.linkId}
                        to={`/courses/${course.id}/chapters/${chap.linkId}`}
                        className="group w-full p-4 sm:p-5 rounded-xl border border-border bg-surface hover:border-primary hover:bg-surface-container-low transition-colors flex items-center justify-between gap-4 focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-primary"
                      >
                        <div className="min-w-0 space-y-1.5">
                          <h3 className="text-sm sm:text-base font-semibold text-text-primary group-hover:text-primary-text transition-colors">
                            Chương {chap.chapter_index}:{' '}
                            {chap.title.replace(/^(chương|chapter)\s*\d+\s*[:.\-–—]?\s*/i, '').trim() || chap.title}
                          </h3>
                          {chap.short_description && (
                            <p className="text-xs sm:text-sm text-text-secondary leading-relaxed line-clamp-3">
                              {chap.short_description}
                            </p>
                          )}
                        </div>
                        <ChevronRight
                          className="w-5 h-5 text-text-muted group-hover:text-primary-text shrink-0 transition-transform group-hover:translate-x-0.5 motion-reduce:transform-none"
                          aria-hidden="true"
                        />
                      </Link>
                    ))}
                  </div>
                </Card>
              )}
            </>
          )}

          {/* Trường hợp 3: Đã có bản tóm tắt (status = "completed") */}
          {!isGenerating && hasSummary && summary && (
            <div className="grid grid-cols-1 lg:grid-cols-12 gap-6">
              <Card className="lg:col-span-8 space-y-6 rounded-2xl">
                <div className="flex items-center justify-between gap-3 border-b border-border pb-4">
                  <div>
                    <h2 className="text-base font-extrabold text-text-primary">
                      Tổng quan nội dung học phần
                    </h2>
                    <p className="text-xs text-text-secondary mt-0.5">
                      Bản đồ tri thức và cấu trúc học thuật của môn học
                    </p>
                  </div>
                  <div className="flex items-center gap-2 shrink-0">
                    <Badge variant="lavender">AI Summary</Badge>
                    <button
                      type="button"
                      disabled={isSubmitting || generateSummaryMutation.isPending}
                      onClick={() => handleGenerateSummary(true)}
                      title="Tóm tắt lại toàn bộ tài liệu môn học"
                      className="inline-flex items-center gap-1.5 px-3 py-1.5 min-h-[36px] text-xs font-semibold text-primary-text border border-primary-border bg-primary-container/40 hover:bg-primary-container rounded-lg transition-colors cursor-pointer disabled:opacity-50 disabled:cursor-not-allowed"
                    >
                      <RotateCw
                        className={`w-3.5 h-3.5 ${
                          isSubmitting || generateSummaryMutation.isPending
                            ? 'animate-spin motion-reduce:animate-none'
                            : ''
                        }`}
                        aria-hidden="true"
                      />
                      <span>Tóm tắt lại</span>
                    </button>
                  </div>
                </div>

                <div className="text-sm text-text-primary leading-relaxed bg-surface-container-low p-4.5 rounded-xl border border-border">
                  <AIMarkdown content={summary.overview} />
                </div>

                <div>
                  <div className="flex items-center justify-between gap-2 mb-3">
                    <h3 className="text-sm font-bold text-text-primary uppercase tracking-wider font-mono">
                      Cấu trúc các chương trọng tâm
                    </h3>
                    <span className="text-xs text-text-muted font-medium">
                      {displayChapters.length} chương
                    </span>
                  </div>

                  {isChaptersLoading && displayChapters.length === 0 ? (
                    <div className="flex flex-col gap-4">
                      <Skeleton className="h-24 w-full" />
                      <Skeleton className="h-24 w-full" />
                    </div>
                  ) : displayChapters.length === 0 ? (
                    <p className="text-xs text-text-secondary italic p-3">
                      Chưa có thông tin chương học chi tiết.
                    </p>
                  ) : (
                    <div className="flex flex-col gap-4">
                      {displayChapters.map((chap) => (
                        <Link
                          key={chap.linkId}
                          to={`/courses/${course.id}/chapters/${chap.linkId}`}
                          className="group w-full p-4 sm:p-5 rounded-xl border border-border bg-surface hover:border-primary hover:bg-surface-container-low transition-colors flex items-center justify-between gap-4 focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-primary"
                        >
                          <div className="min-w-0 space-y-1.5">
                            <h4 className="text-sm sm:text-base font-semibold text-text-primary group-hover:text-primary-text transition-colors">
                              Chương {chap.chapter_index}:{' '}
                              {chap.title.replace(/^(chương|chapter)\s*\d+\s*[:.\-–—]?\s*/i, '').trim() || chap.title}
                            </h4>
                            {chap.short_description && (
                              <p className="text-xs sm:text-sm text-text-secondary leading-relaxed line-clamp-3">
                                {chap.short_description}
                              </p>
                            )}
                          </div>
                          <ChevronRight
                            className="w-5 h-5 text-text-muted group-hover:text-primary-text shrink-0 transition-transform group-hover:translate-x-0.5 motion-reduce:transform-none"
                            aria-hidden="true"
                          />
                        </Link>
                      ))}
                    </div>
                  )}
                </div>
              </Card>

              {/* Cột phải: Khái niệm cốt lõi */}
              <Card className="lg:col-span-4 space-y-4 h-fit rounded-2xl">
                <div className="border-b border-border pb-3">
                  <h3 className="text-base font-extrabold text-text-primary">
                    Khái niệm cốt lõi (Key Concepts)
                  </h3>
                  <p className="text-xs text-text-secondary mt-0.5">
                    Các khái niệm chính của môn học
                  </p>
                </div>

                <div className="space-y-2.5">
                  {keyConcepts.length === 0 ? (
                    <p className="text-xs text-text-secondary italic p-3">
                      Chưa có khái niệm cốt lõi nào được bóc tách.
                    </p>
                  ) : (
                    <>
                      {visibleConcepts.map((concept, idx) => {
                        const conceptName = concept.concept || concept.term || 'Khái niệm';
                        return (
                          <div
                            key={idx}
                            className="p-3 rounded-xl bg-primary-container/50 border border-primary-border"
                          >
                            <div className="flex items-center justify-between gap-2">
                              <span className="text-xs font-bold text-on-primary-container block">
                                {conceptName}
                              </span>
                              {concept.chapter_index && (
                                <span className="text-[10px] font-mono font-bold text-primary-text bg-surface px-1.5 py-0.5 rounded shrink-0 whitespace-nowrap">
                                  Chương {concept.chapter_index}
                                </span>
                              )}
                            </div>
                            <div className="text-xs text-text-primary mt-1 block leading-relaxed">
                              <AIMarkdown content={concept.definition || 'Chưa có định nghĩa chi tiết.'} />
                            </div>
                          </div>
                        );
                      })}
                      {keyConcepts.length > 3 && (
                        <button
                          type="button"
                          onClick={() => setShowAllConcepts((prev) => !prev)}
                          aria-expanded={showAllConcepts}
                          className="w-full py-2 px-3 rounded-xl border border-border bg-surface hover:border-primary text-xs font-semibold text-primary-text flex items-center justify-center gap-1.5 transition-colors focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-primary"
                        >
                          <span>
                            {showAllConcepts
                              ? 'Thu gọn'
                              : `Xem tất cả (${keyConcepts.length} khái niệm)`}
                          </span>
                          {showAllConcepts ? (
                            <ChevronUp className="w-4 h-4" aria-hidden="true" />
                          ) : (
                            <ChevronDown className="w-4 h-4" aria-hidden="true" />
                          )}
                        </button>
                      )}
                    </>
                  )}
                </div>

                <div className="pt-4 border-t border-border space-y-2.5 text-xs text-text-secondary">
                  <p>
                    Bạn muốn làm rõ các khái niệm trên? Trợ lý AI đã được nhúng sẵn tài liệu của môn{' '}
                    <strong className="text-text-primary">{course.name}</strong>.
                  </p>
                  <Link to={`/chat?course_id=${course.id}`} className="block pt-1">
                    <Button
                      variant="secondary"
                      size="md"
                      className="w-full"
                      leftIcon={<Sparkles className="w-4 h-4" />}
                    >
                      Thảo luận sâu với AI
                    </Button>
                  </Link>
                </div>
              </Card>
            </div>
          )}
        </div>
      )}

      {/* TAB 2: TÀI LIỆU HỌC TẬP */}
      {activeTab === 'materials' && (
        <div className="space-y-4">
          <DropzoneArea
            onFilesSelected={handleFilesSelected}
            documentRole={uploadRole}
            onDocumentRoleChange={setUploadRole}
            courseTitle={course?.name}
            className="mb-4"
          />

          <div className="space-y-3">
            {groupDocumentsByFolder(documents).map((folder) => {
              const isFolderExpanded = Boolean(expandedMaterialFolders[folder.key]);
              return (
                <div
                  key={folder.key}
                  className="bg-surface rounded-2xl border border-border overflow-hidden shadow-[var(--elevation-card)]"
                >
                  <div
                    role="button"
                    tabIndex={0}
                    aria-expanded={isFolderExpanded}
                    onClick={() => toggleMaterialFolder(folder.key)}
                    onKeyDown={(e) => {
                      if (e.key === 'Enter' || e.key === ' ') {
                        e.preventDefault();
                        toggleMaterialFolder(folder.key);
                      }
                    }}
                    className="flex items-center justify-between gap-3 px-5 py-4 cursor-pointer hover:bg-surface-container-low/60 transition-colors"
                  >
                    <div className="flex items-center gap-3 min-w-0">
                      {isFolderExpanded ? (
                        <ChevronDown className="w-4 h-4 text-text-secondary shrink-0" aria-hidden="true" />
                      ) : (
                        <ChevronRight className="w-4 h-4 text-text-secondary shrink-0" aria-hidden="true" />
                      )}
                      <Folder className="w-5 h-5 text-primary-text shrink-0" strokeWidth={2} aria-hidden="true" />
                      <div className="min-w-0">
                        <h3 className="text-sm sm:text-base font-extrabold text-text-primary truncate">
                          {folder.label}
                        </h3>
                        <span className="text-xs text-text-secondary font-medium">
                          {folder.docs.length} tài liệu
                        </span>
                      </div>
                    </div>
                  </div>

                  {isFolderExpanded && (
                    <div className="p-4 border-t border-border bg-surface-container-low/30">
                      {folder.docs.length > 0 ? (
                        <div className="grid grid-cols-1 md:grid-cols-2 gap-4">
                          {folder.docs.map((doc) => {
                            const isReady = doc.status === 'embedded';
                            return (
                              <Card key={doc.id} hoverable className="space-y-3 rounded-2xl">
                                <DocumentPreviewThumbnail
                                  fileType={doc.file_type}
                                  status={doc.status}
                                  isReady={isReady}
                                  chunksProcessed={doc.chunks_processed}
                                  totalChunks={doc.total_chunks}
                                  pageCount={doc.page_count}
                                  fileSizeBytes={doc.file_size_bytes}
                                  processingErrorCode={doc.processing_error_code}
                                />

                                <div className="flex items-start justify-between gap-2 pt-1">
                                  <div className="flex items-start gap-3 min-w-0">
                                    <FileText
                                      className="w-5 h-5 text-primary-text shrink-0 mt-0.5"
                                      strokeWidth={2.2}
                                      aria-hidden="true"
                                    />
                                    <div className="min-w-0">
                                      <h3 className="text-sm font-bold text-text-primary truncate">{doc.title}</h3>
                                      <p className="text-xs text-text-secondary truncate">{doc.original_file_name}</p>
                                    </div>
                                  </div>
                                  <Badge variant={doc.document_role === 'syllabus' ? 'primary' : 'lavender'} className="shrink-0">
                                    {getRoleLabel(doc.document_role)}
                                  </Badge>
                                </div>

                                {doc.status === 'failed' && (
                                  <div className="rounded-xl bg-error-container border border-error-border p-2.5 text-xs text-on-error-container flex items-start gap-2">
                                    <AlertCircle className="w-4 h-4 shrink-0 mt-0.5 text-error" aria-hidden="true" />
                                    <div className="min-w-0">
                                      <p className="font-bold">
                                        {doc.processing_error_code === 'PAGE_LIMIT_EXCEEDED'
                                          ? 'Vượt quá giới hạn số trang cho phép (tối đa 200 trang).'
                                          : doc.processing_error_code === 'QUOTA_EXCEEDED'
                                          ? 'Hạn mức AI tạm thời bị nghẽn (429 Rate Limit).'
                                          : doc.processing_error_code === 'EMPTY_DOCUMENT'
                                          ? 'Tài liệu không có văn bản có thể trích xuất.'
                                          : doc.processing_error_code === 'CORRUPT_FILE'
                                          ? 'Tệp tin bị hỏng hoặc mã hóa không đọc được.'
                                          : 'Bóc tách tài liệu gặp lỗi trong quá trình xử lý.'}
                                      </p>
                                      <p className="text-[11px] mt-0.5 opacity-90">
                                        {doc.processing_error_code === 'PAGE_LIMIT_EXCEEDED'
                                          ? 'Hệ thống đã nâng giới hạn xử lý lên 200 trang. Hãy bấm Thử lại để AI xử lý.'
                                          : doc.processing_error_code === 'QUOTA_EXCEEDED'
                                          ? 'Hệ thống đã có cơ chế tự động chờ quota. Hãy bấm Thử lại để AI hoàn tất nhúng vector.'
                                          : 'Bạn có thể bấm nút Thử lại để kích hoạt xử lý lại tài liệu này.'}
                                      </p>
                                    </div>
                                  </div>
                                )}

                                <div className="flex items-center justify-between pt-3 border-t border-border text-xs">
                                  <span className="text-[11px] text-text-muted font-mono">
                                    {new Date(doc.created_at).toLocaleDateString('vi-VN')}
                                  </span>
                                  <div className="flex items-center gap-2">
                                    {doc.status === 'failed' && (
                                      <Button
                                        variant="secondary"
                                        size="sm"
                                        isLoading={retryDocMutation.isPending && retryDocMutation.variables === doc.id}
                                        leftIcon={<RotateCw className="w-3.5 h-3.5" />}
                                        onClick={() =>
                                          retryDocMutation.mutate(doc.id, {
                                            onSuccess: () => {
                                              addToast({
                                                title: 'Thử lại bóc tách',
                                                description: `Đang kích hoạt xử lý lại tài liệu "${doc.original_file_name}".`,
                                                variant: 'info',
                                              });
                                            },
                                            onError: (err: any) => {
                                              addToast({
                                                title: 'Thử lại thất bại',
                                                description: err?.message || 'Không thể kích hoạt xử lý lại.',
                                                variant: 'error',
                                              });
                                            },
                                          })
                                        }
                                      >
                                        Thử lại
                                      </Button>
                                    )}
                                    <Button
                                      variant="outline"
                                      size="sm"
                                      leftIcon={<Download className="w-3.5 h-3.5" />}
                                      onClick={() =>
                                        addToast({
                                          title: 'Tải xuống tài liệu',
                                          description: `Đang tải tệp "${doc.original_file_name}".`,
                                          variant: 'info',
                                        })
                                      }
                                    >
                                      Tải về
                                    </Button>
                                    <Button
                                      variant="outline"
                                      size="sm"
                                      className="text-error hover:bg-error-container border-error-border"
                                      leftIcon={<Trash2 className="w-3.5 h-3.5 text-error" />}
                                      onClick={() => setDocToDelete(doc)}
                                    >
                                      Xóa
                                    </Button>
                                  </div>
                                </div>
                              </Card>
                            );
                          })}
                        </div>
                      ) : (
                        <div className="p-4 bg-surface rounded-xl border border-dashed border-border text-center text-xs text-text-muted">
                          Chưa có tài liệu nào trong thư mục này.
                        </div>
                      )}
                    </div>
                  )}
                </div>
              );
            })}
          </div>

          {documents.length === 0 && (
            <Card className="p-8 text-center text-sm text-text-secondary space-y-3 rounded-2xl">
              <FileText className="w-8 h-8 text-text-muted mx-auto" aria-hidden="true" />
              <p>Chưa có tài liệu nào cho môn học này.</p>
              <Button
                variant="primary"
                size="md"
                leftIcon={<Upload className="w-4 h-4" />}
                onClick={() => openUploadModal('lecture')}
              >
                Tải tài liệu lên ngay
              </Button>
            </Card>
          )}
        </div>
      )}

      {/* TAB 3: BÀI TẬP (Bộ đề luyện tập AI & Việc cần làm) */}
      {activeTab === 'assignments' && (
        <div className="space-y-8">
          {/* PHẦN 1: BỘ ĐỀ LUYỆN TẬP AI CỦA MÔN HỌC */}
          <Card className="space-y-5 rounded-2xl">
            <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-3 pb-3 border-b border-border">
              <div>
                <h2 className="text-base font-extrabold text-text-primary flex items-center gap-2">
                  <HelpCircle className="w-4.5 h-4.5 text-primary-text" aria-hidden="true" />
                  <span>Bộ đề Luyện tập AI</span>
                </h2>
                <p className="text-xs text-text-secondary mt-0.5">
                  Các bộ đề luyện tập đã tạo cho môn học này
                </p>
              </div>

              <Link to={`/practice?course_id=${course.id}`} className="shrink-0">
                <Button variant="primary" size="md" leftIcon={<Sparkles className="w-4 h-4" />}>
                  Sinh đề luyện tập AI
                </Button>
              </Link>
            </div>

            {questionBanks.length > 0 ? (
              <div className="space-y-3">
                {practiceGroups.map((group) => {
                  const isExpanded = expandedPracticeGroup === group.key;
                  return (
                    <div
                      key={group.key}
                      className="rounded-2xl border border-border bg-surface-container-low/40 overflow-hidden"
                    >
                      <button
                        type="button"
                        onClick={() =>
                          setExpandedPracticeGroup((prev) =>
                            prev === group.key ? null : group.key
                          )
                        }
                        aria-expanded={isExpanded}
                        className="w-full px-5 py-4 flex items-center gap-3.5 text-left hover:bg-surface-container-low transition-colors cursor-pointer focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-primary"
                      >
                        <ChevronRight
                          className={`w-4 h-4 text-text-secondary shrink-0 transition-transform duration-200 ${
                            isExpanded ? 'rotate-90 text-primary-text' : ''
                          }`}
                          aria-hidden="true"
                        />
                        <Folder
                          className="w-5 h-5 text-primary-text shrink-0"
                          aria-hidden="true"
                        />
                        <div className="min-w-0 flex-1">
                          <p className="text-sm font-bold text-text-primary">{group.title}</p>
                          <p className="text-xs text-text-secondary mt-0.5">{group.subtitle}</p>
                        </div>
                      </button>

                      {isExpanded && (
                        <div className="px-5 pb-4 pt-2 border-t border-border/60 bg-surface/40">
                          {group.banks.length === 0 ? (
                            <p className="text-xs text-text-secondary italic py-2">
                              Chưa có bài tập nào trong mục này.
                            </p>
                          ) : (
                            <div className="grid grid-cols-1 md:grid-cols-2 gap-3">
                              {group.banks.map((bank) => {
                                const unlock = getExamUnlockStatus(
                                  bank,
                                  questionBanks,
                                  completedBankIds
                                );
                                const isChapterDone =
                                  (bank.preset_type === 'chapter_review' ||
                                    bank.bank_type === 'chapter') &&
                                  completedBankIds.has(bank.id);
                                return (
                                  <div
                                    key={bank.id}
                                    className={`p-4 rounded-xl border transition-colors flex items-center justify-between gap-3 ${
                                      unlock.isLocked
                                        ? 'border-border/70 bg-surface-container-low/30 opacity-85'
                                        : 'border-border hover:border-primary bg-surface-container-low/50 hover:bg-surface'
                                    }`}
                                  >
                                    <button
                                      type="button"
                                      onClick={() => {
                                        if (unlock.isLocked) {
                                          addToast({
                                            title: 'Đề thi đang bị khóa',
                                            description: unlock.lockReason || undefined,
                                            variant: 'warning',
                                          });
                                          return;
                                        }
                                        setSelectedBank(bank);
                                      }}
                                      className="min-w-0 flex-1 text-left cursor-pointer focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-primary rounded-lg"
                                    >
                                      <div className="flex items-center gap-2 min-w-0">
                                        {unlock.isLocked && (
                                          <Lock
                                            className="w-3.5 h-3.5 text-warning shrink-0"
                                            aria-hidden="true"
                                          />
                                        )}
                                        <p className="text-sm font-bold text-text-primary truncate">
                                          {formatCourseBankTitle(bank)}
                                        </p>
                                      </div>
                                      {unlock.isLocked && unlock.lockReason && (
                                        <p className="text-[11px] text-warning mt-1 line-clamp-1">
                                          {unlock.lockReason}
                                        </p>
                                      )}
                                      {isChapterDone && (
                                        <span className="inline-flex items-center gap-1 text-[11px] font-semibold text-success mt-1">
                                          <CheckCircle2 className="w-3 h-3" aria-hidden="true" />
                                          <span>Đã hoàn thành</span>
                                        </span>
                                      )}
                                    </button>
                                    <Button
                                      variant={unlock.isLocked ? 'ghost' : 'outline'}
                                      size="sm"
                                      disabled={unlock.isLocked}
                                      title={unlock.lockReason || undefined}
                                      leftIcon={
                                        unlock.isLocked ? (
                                          <Lock className="w-3.5 h-3.5" />
                                        ) : (
                                          <Play className="w-3.5 h-3.5" />
                                        )
                                      }
                                      onClick={() => handleStartPractice(bank)}
                                      className="shrink-0 min-w-[96px] max-sm:min-h-[44px]"
                                    >
                                      {unlock.isLocked ? 'Khóa' : 'Làm bài'}
                                    </Button>
                                  </div>
                                );
                              })}
                            </div>
                          )}
                        </div>
                      )}
                    </div>
                  );
                })}
              </div>
            ) : (
              <p className="text-xs text-text-secondary">
                Môn học chưa có bộ đề luyện tập nào. Hãy bấm &ldquo;Sinh đề luyện tập AI&rdquo; để bắt đầu.
              </p>
            )}
          </Card>

          {/* PHẦN 2: VIỆC CẦN LÀM (BÀI TẬP & NHIỆM VỤ TÁCH BIỆT TỪ GET /assignments) */}
          <div className="space-y-4 pt-4 border-t border-border">
            <div>
              <h2 className="text-base font-extrabold text-text-primary flex items-center gap-2">
                <CheckSquare className="w-4.5 h-4.5 text-primary-text" aria-hidden="true" />
                <span>Việc cần làm (Nhiệm vụ &amp; Bài tập học phần)</span>
              </h2>
              <p className="text-xs text-text-secondary">
                Các bài tập lớn, đồ án và hạn nộp được giao cho môn học này
              </p>
            </div>

            <div className="space-y-3">
              {(assignmentsData?.items ?? []).map((as) => {
                const excerpt = getShortProjectExcerpt(as.description);
                return (
                  <Card
                    key={as.id}
                    hoverable
                    onClick={() => handleOpenAssignmentDetail(as)}
                    className="flex flex-col sm:flex-row sm:items-center justify-between gap-4 cursor-pointer"
                  >
                    <div className="min-w-0 flex-1">
                      <div className="flex items-center gap-2 mb-1 flex-wrap">
                        <Badge
                          variant={
                            as.priority === 'high'
                              ? 'danger'
                              : as.priority === 'medium'
                                ? 'warning'
                                : 'neutral'
                          }
                        >
                          Ưu tiên:{' '}
                          {as.priority === 'high'
                            ? 'Cao'
                            : as.priority === 'medium'
                              ? 'Trung bình'
                              : as.priority === 'low'
                                ? 'Thấp'
                                : as.priority || 'Trung bình'}
                        </Badge>
                        <span className="text-xs font-mono text-text-secondary tabular-nums">
                          Hạn: {as.due_at ? new Date(as.due_at).toLocaleDateString('vi-VN') : 'Không có'}
                        </span>
                      </div>
                      <h3 className="text-sm font-bold text-text-primary">
                        {formatProjectTitle(as.title)}
                      </h3>
                      {excerpt && (
                        <p className="text-xs text-text-secondary mt-1 line-clamp-2">
                          {excerpt}
                        </p>
                      )}
                    </div>

                    <div className="flex items-center gap-2 self-start sm:self-center shrink-0">
                      <Badge
                        variant={
                          as.status === 'completed'
                            ? 'success'
                            : as.status === 'in_progress'
                              ? 'lavender'
                              : 'neutral'
                        }
                      >
                        {as.status === 'completed'
                          ? 'Hoàn thành'
                          : as.status === 'in_progress'
                            ? 'Đang làm'
                            : 'Chưa làm'}
                      </Badge>
                      <ChevronRight className="w-4 h-4 text-text-muted" aria-hidden="true" />
                    </div>
                  </Card>
                );
              })}

              {(assignmentsData?.items ?? []).length === 0 && (
                <Card className="p-6 text-center text-xs text-text-secondary">
                  Không có bài tập nào cần làm cho môn học này.
                </Card>
              )}
            </div>
          </div>
        </div>
      )}

      {/* TAB 4: LỊCH THI */}
      {activeTab === 'exams' && (
        <div className="space-y-3">
          {(examsData?.items ?? []).map((ex) => (
            <Card key={ex.id} hoverable className="flex flex-col sm:flex-row sm:items-center justify-between gap-4">
              <div className="min-w-0 flex-1 space-y-1.5">
                <div className="flex items-center gap-2 flex-wrap">
                  <Badge variant="danger">Kiểm tra đánh giá</Badge>
                  <span className="text-xs font-mono text-text-secondary tabular-nums">
                    {new Date(ex.exam_at).toLocaleDateString('vi-VN')}
                  </span>
                </div>
                <h3 className="text-sm font-bold text-text-primary">{ex.title}</h3>
                <div className="text-xs text-text-secondary">
                  <span>Nền tảng: EduSense</span>
                </div>
              </div>

              <Badge variant="neutral" className="self-start sm:self-center shrink-0 whitespace-nowrap">
                EduSense
              </Badge>
            </Card>
          ))}

          {(examsData?.items ?? []).length === 0 && (
            <Card className="p-8 text-center text-xs text-text-secondary">
              Chưa có lịch kiểm tra trực tuyến nào được xếp cho khóa học này.
            </Card>
          )}
        </div>
      )}

      {/* MODAL CHI TIẾT BỘ ĐỀ & BẮT ĐẦU LÀM BÀI */}
      {selectedBank && (
        <Modal
          isOpen={Boolean(selectedBank)}
          onClose={() => setSelectedBank(null)}
          title="Chi tiết bài tập trắc nghiệm & tự luận"
        >
          <div className="space-y-4">
            <div className="bg-surface-container-low p-4 rounded-2xl border border-border">
              <div className="flex items-center justify-between gap-2">
                <Badge variant="lavender">
                  {formatCourseBankTitle(selectedBank)}
                </Badge>
                {getAttemptStatusBadge(latestAttempt)}
              </div>
            </div>

            <div className="grid grid-cols-2 gap-3 text-xs">
              <div className="p-3 rounded-xl border border-border bg-surface">
                <span className="text-text-secondary block">Số lượng câu hỏi</span>
                <span className="font-bold text-sm text-text-primary tabular-nums">
                  {selectedBank.questions?.length || 5} câu
                </span>
              </div>
              <div className="p-3 rounded-xl border border-border bg-surface">
                <span className="text-text-secondary block">Độ khó đề</span>
                <span className="font-bold text-sm text-primary-text">Trung bình - Khá</span>
              </div>
            </div>

            {latestAttempt && (
              <div className="p-3 rounded-xl border border-success-border bg-success-container text-xs text-on-success-container flex items-center justify-between">
                <span>Lần làm gần nhất:</span>
                <span className="font-bold font-mono tabular-nums">
                  {latestAttempt.total_score != null
                    ? `${(latestAttempt.max_score && latestAttempt.max_score !== 10
                        ? (Number(latestAttempt.total_score) / latestAttempt.max_score) * 10
                        : Number(latestAttempt.total_score)
                      ).toFixed(1)}/10 điểm`
                    : 'Đang làm dở'}
                </span>
              </div>
            )}

            <div className="pt-2 flex justify-end gap-2">
              <Button
                variant="outline"
                size="md"
                onClick={() => setSelectedBank(null)}
              >
                Đóng
              </Button>
              <Button
                variant="primary"
                size="md"
                isLoading={startAttemptMutation.isPending}
                leftIcon={<Play className="w-3.5 h-3.5" />}
                onClick={() => handleStartPractice(selectedBank)}
              >
                Làm bài ngay
              </Button>
            </div>
          </div>
        </Modal>
      )}

      {/* Modal chi tiết Đồ án / Nhiệm vụ học phần */}
      {selectedAssignment && (
        <Modal
          isOpen={Boolean(selectedAssignment)}
          onClose={() => setSelectedAssignment(null)}
          title={formatProjectTitle(selectedAssignment.title)}
          maxWidthClass="max-w-4xl"
          footer={
            <>
              <Button variant="ghost" size="md" onClick={() => setSelectedAssignment(null)}>
                Đóng
              </Button>
              <Link to={`/assignments?course_id=${course.id}`}>
                <Button variant="primary" size="md">
                  Mở trang Bài tập &amp; Nộp bài
                </Button>
              </Link>
            </>
          }
        >
          <div className="space-y-4">
            <div className="flex flex-wrap items-center gap-2 pb-3 border-b border-border">
              <Badge
                variant={
                  selectedAssignment.priority === 'high'
                    ? 'danger'
                    : selectedAssignment.priority === 'medium'
                      ? 'warning'
                      : 'neutral'
                }
              >
                Ưu tiên:{' '}
                {selectedAssignment.priority === 'high'
                  ? 'Cao'
                  : selectedAssignment.priority === 'medium'
                    ? 'Trung bình'
                    : selectedAssignment.priority === 'low'
                      ? 'Thấp'
                      : selectedAssignment.priority || 'Trung bình'}
              </Badge>
              <Badge
                variant={
                  selectedAssignment.status === 'completed'
                    ? 'success'
                    : selectedAssignment.status === 'in_progress'
                      ? 'lavender'
                      : 'neutral'
                }
              >
                {selectedAssignment.status === 'completed'
                  ? 'Hoàn thành'
                  : selectedAssignment.status === 'in_progress'
                    ? 'Đang làm'
                    : 'Chưa làm'}
              </Badge>
              <span className="text-xs font-mono text-text-secondary tabular-nums">
                Hạn: {selectedAssignment.due_at ? new Date(selectedAssignment.due_at).toLocaleDateString('vi-VN') : 'Không có'}
              </span>
            </div>

            {selectedAssignment.description ? (
              <div className="text-sm text-text-primary leading-relaxed">
                <AIMarkdown content={selectedAssignment.description} />
              </div>
            ) : (
              <p className="text-xs text-text-secondary italic">
                Chưa có nội dung mô tả chi tiết cho đồ án này.
              </p>
            )}
          </div>
        </Modal>
      )}

      {/* Modal xác nhận xóa tài liệu học tập */}
      <ConfirmDialog
        isOpen={Boolean(docToDelete)}
        onClose={() => setDocToDelete(null)}
        onConfirm={() => {
          if (docToDelete) {
            deleteDocMutation.mutate(docToDelete.id);
          }
        }}
        title="Xác nhận xóa tài liệu"
        description={`Bạn có chắc chắn muốn xóa tài liệu "${docToDelete?.title || docToDelete?.original_file_name}" khỏi môn học không? Thao tác này sẽ xóa vĩnh viễn tệp và toàn bộ dữ liệu bóc tách AI liên quan.`}
        confirmLabel="Xóa tài liệu"
        cancelLabel="Hủy"
        isDanger={true}
        isLoading={deleteDocMutation.isPending}
      />

      {/* Modal tải tài liệu lên kèm phân loại document_role */}
      <Modal
        isOpen={isUploadModalOpen}
        onClose={() => setIsUploadModalOpen(false)}
        title="Tải tài liệu học tập lên"
        maxWidthClass="max-w-2xl"
      >
        <DropzoneArea
          onFilesSelected={handleFilesSelected}
          documentRole={uploadRole}
          onDocumentRoleChange={setUploadRole}
          courseTitle={course.name}
        />
      </Modal>

      {/* Floating Multi-file Upload Queue Tray */}
      <UploadQueueTray
        items={uploadQueue.items}
        onRemove={uploadQueue.removeItem}
        onCancel={uploadQueue.cancelItem}
        onRetry={uploadQueue.retryItem}
        onClearCompleted={uploadQueue.clearCompleted}
      />
    </div>
  );
};
