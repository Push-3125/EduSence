import React, { useState, useRef, useEffect } from 'react';
import { useParams, Link, useNavigate } from 'react-router-dom';
import {
  ArrowLeft,
  BookOpen,
  FileText,
  Sparkles,
  Upload,
  Download,
  Calendar,
  AlertCircle,
  Clock,
  Plus,
  RotateCw,
  CheckCircle2,
  ChevronRight,
  HelpCircle,
  Layers,
  Award,
  Play,
  CheckSquare,
  GraduationCap,
  Trash2,
} from 'lucide-react';
import { useQueryClient, useMutation } from '@tanstack/react-query';
import * as documentsApi from '../../api/documents';
import { ConfirmDialog } from '../../components/ui/ConfirmDialog';
import { Card } from '../../components/ui/Card';
import { Badge } from '../../components/ui/Badge';
import { Button } from '../../components/ui/Button';
import { Tabs } from '../../components/ui/Tabs';
import { Modal } from '../../components/ui/Modal';
import { AIMarkdown } from '../../components/ui/AIMarkdown';
import { useUIStore } from '../../stores/ui';
import {
  useCourse,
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
import {
  DocumentPreviewThumbnail,
  EDUSENSE_3D_ASSETS,
} from '../../components/ui/EduSenseVisuals';
import type {
  DocumentData,
  PracticeQuestionBankDTO,
  AttemptDetailDTO,
  CourseChapterItem,
  CourseKeyConceptItem,
} from '../../types';

export const CourseDetailPage: React.FC = () => {
  const { id } = useParams<{ id: string }>();
  const navigate = useNavigate();
  const [activeTab, setActiveTab] = useState<'summary' | 'materials' | 'assignments' | 'exams'>('summary');
  const fileInputRef = useRef<HTMLInputElement>(null);
  const addToast = useUIStore((state) => state.addToast);

  // Selected chapter for exercises tab
  const [selectedChapterIdx, setSelectedChapterIdx] = useState<number | null>(null);
  // Selected bank for detail modal
  const [selectedBank, setSelectedBank] = useState<PracticeQuestionBankDTO | null>(null);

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

  const isGenerating = summary?.status === 'generating' || generateSummaryMutation.isPending;
  const isCompleted = summary?.status === 'completed' && Boolean(summary?.overview);
  const hasSummary = isCompleted;
  const chapters = summary?.chapters || [];
  const keyConcepts = summary?.key_concepts || [];

  // Question Banks query
  const {
    data: questionBanksData,
  } = useCourseQuestionBanks(id);

  const questionBanks = questionBanksData?.data ?? [];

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

  // Xử lý upload tài liệu
  const handleFileChange = (e: React.ChangeEvent<HTMLInputElement>) => {
    const file = e.target.files?.[0];
    if (!file || !id) return;

    const ext = '.' + (file.name.split('.').pop() || '').toLowerCase();
    const ALLOWED_EXTENSIONS = ['.pdf', '.docx', '.txt', '.png', '.jpg', '.jpeg', '.webp'];
    if (!ALLOWED_EXTENSIONS.includes(ext)) {
      addToast({
        title: 'Định dạng không được hỗ trợ',
        description: 'Vui lòng chọn tệp PDF, DOCX, TXT hoặc ảnh hợp lệ (tối đa 20MB).',
        variant: 'error',
      });
      if (fileInputRef.current) fileInputRef.current.value = '';
      return;
    }

    if (file.size > 20 * 1024 * 1024) {
      addToast({
        title: 'Tệp quá kích thước',
        description: 'Tài liệu tải lên không được vượt quá 20MB.',
        variant: 'error',
      });
      if (fileInputRef.current) fileInputRef.current.value = '';
      return;
    }

    uploadDocMutation.mutate(
      {
        file,
        course_id: id,
        title: file.name,
      },
      {
        onSuccess: (newDoc) => {
          setActiveTab('materials');
          addToast({
            title: 'Tải tài liệu lên thành công',
            description: `Tệp "${newDoc.title}" đã được nạp vào hệ thống và đang được xử lý.`,
            variant: 'success',
          });
          if (fileInputRef.current) fileInputRef.current.value = '';
        },
        onError: (err) => {
          addToast({
            title: 'Tải tài liệu thất bại',
            description: (err as Error)?.message || 'Vui lòng thử lại.',
            variant: 'error',
          });
          if (fileInputRef.current) fileInputRef.current.value = '';
        },
      }
    );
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

  // Handle start practice
  const handleStartPractice = (bank: PracticeQuestionBankDTO) => {
    startAttemptMutation.mutate(bank.id, {
      onSuccess: () => {
        setSelectedBank(null);
        navigate(`/practice/${bank.id}/attempt`);
      },
      onError: () => {
        // Fallback navigation
        setSelectedBank(null);
        navigate(`/practice/${bank.id}/attempt`);
      },
    });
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
      <div className="space-y-6 animate-pulse">
        <div className="h-4 w-40 bg-slate-200 rounded-md" />
        <div className="h-28 bg-white rounded-2xl border border-[#E5E7EB] p-6" />
        <div className="h-12 bg-white rounded-xl border border-[#E5E7EB]" />
        <div className="h-96 bg-white rounded-2xl border border-[#E5E7EB]" />
      </div>
    );
  }

  // Course Error State
  if (isCourseError || !course) {
    return (
      <div className="bg-white rounded-3xl p-10 border border-[#E5E7EB] text-center space-y-4 max-w-md mx-auto mt-8 shadow-xs">
        <AlertCircle className="w-10 h-10 text-red-500 mx-auto" />
        <h2 className="text-base font-bold text-[#334155]">Không tìm thấy môn học</h2>
        <p className="text-xs text-[#64748B]">Môn học không tồn tại hoặc đã bị gỡ bỏ.</p>
        <Link to="/courses">
          <Button variant="primary" size="sm">
            Quay lại danh sách
          </Button>
        </Link>
      </div>
    );
  }

  return (
    <div className="space-y-6">
      {/* Hidden File Input for Document Upload */}
      <input
        ref={fileInputRef}
        type="file"
        accept=".pdf,.docx,.txt"
        className="hidden"
        onChange={handleFileChange}
      />

      {/* Navigation Breadcrumb */}
      <div className="flex items-center gap-2 text-xs">
        <Link
          to="/courses"
          className="inline-flex items-center gap-1.5 text-[#7C3AED] hover:underline font-bold"
        >
          <ArrowLeft className="w-3.5 h-3.5" />
          Quay lại Danh sách môn học
        </Link>
      </div>

      {/* Bento Workspace Header Card */}
      <div className="bg-white p-6 sm:p-7 rounded-3xl border border-[#E5E7EB] shadow-2xs grid grid-cols-1 lg:grid-cols-12 gap-6 items-center">
        <div className="lg:col-span-8 space-y-2">
          <div className="flex items-center gap-2 flex-wrap">
            <Badge variant="lavender">{course.course_code || 'CHUNG'}</Badge>
            <Badge variant="neutral">
              {course.semester} - {course.academic_year}
            </Badge>
            <Badge variant={course.status === 'active' ? 'success' : 'neutral'}>
              {course.status === 'active' ? 'Đang học' : 'Đã lưu trữ'}
            </Badge>
          </div>
          <h1 className="text-xl sm:text-2xl font-extrabold text-[#334155]">{course.name}</h1>
          <p className="text-xs sm:text-sm text-[#64748B] font-medium">
            Người hướng dẫn / Giảng viên: {course.instructor || 'Tự học trực tuyến'}
          </p>

          <div className="pt-2 flex flex-wrap items-center gap-3 text-xs font-semibold text-[#334155]">
            <span className="px-3 py-1 rounded-xl bg-[#F8FAFC] border border-[#E5E7EB]">
              Tài liệu sẵn sàng: <strong className="text-[#7C3AED]">{readyDocs.length}/{documents.length}</strong>
            </span>
            <span className="px-3 py-1 rounded-xl bg-[#F8FAFC] border border-[#E5E7EB]">
              Chương trọng tâm: <strong className="text-[#7C3AED]">{chapters.length}</strong>
            </span>
            <span className="px-3 py-1 rounded-xl bg-[#F8FAFC] border border-[#E5E7EB]">
              Bộ đề AI: <strong className="text-[#7C3AED]">{questionBanks.length}</strong>
            </span>
          </div>
        </div>

        <div className="lg:col-span-4 flex flex-col sm:flex-row lg:flex-col items-stretch sm:items-center lg:items-end justify-between gap-3 bg-gradient-to-br from-[#EDE9FE]/70 via-[#F8FAFC] to-[#EDE9FE]/40 p-4 rounded-2xl border border-[#7C3AED]/15">
          <div className="flex items-center gap-3">
            <img
              src={EDUSENSE_3D_ASSETS.rag}
              alt="Minh họa RAG AI"
              className="w-12 h-12 rounded-xl object-cover border border-[#7C3AED]/20 shrink-0"
            />
            <div className="text-left">
              <span className="text-[10px] font-mono font-bold uppercase text-[#6D28D9] block">
                Trợ lý RAG Môn học
              </span>
              <p className="text-xs font-bold text-[#334155]">
                Hỏi đáp trực tiếp trên tài liệu môn này
              </p>
            </div>
          </div>

          <Link to={`/chat?course_id=${course.id}`} className="w-full sm:w-auto lg:w-full">
            <Button variant="primary" size="sm" className="w-full" leftIcon={<Sparkles className="w-4 h-4" />}>
              Hỏi đáp AI môn này
            </Button>
          </Link>
        </div>
      </div>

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

        {/* Nút tải tài liệu bên phải ngoài cùng (POST /documents/upload kèm course_id) */}
        <Button
          variant="outline"
          size="sm"
          isLoading={uploadDocMutation.isPending}
          leftIcon={<Upload className="w-4 h-4 text-[#7C3AED]" />}
          onClick={() => {
            setActiveTab('materials');
            fileInputRef.current?.click();
          }}
          className="shadow-2xs font-bold whitespace-nowrap self-end sm:self-auto hover:border-[#7C3AED] hover:text-[#7C3AED]"
        >
          Tải tài liệu lên
        </Button>
      </div>

      {/* TAB 1: TÓM TẮT MÔN HỌC (AI) */}
      {activeTab === 'summary' && (
        <div>
          {/* Trường hợp 1: Đang chuẩn bị tóm tắt (status = "generating" hoặc đang yêu cầu tạo) */}
          {isGenerating && !pollTimedOut && (
            <Card className="w-full p-10 text-center rounded-3xl">
              <div className="max-w-md mx-auto space-y-4">
                <RotateCw className="w-10 h-10 text-[#7C3AED] mx-auto animate-spin" strokeWidth={2} />
                <h2 className="text-base font-extrabold text-[#334155]">
                  Đang chuẩn bị tóm tắt...
                </h2>
                <p className="text-xs text-[#64748B] leading-relaxed">
                  Hệ thống đang tự động trích xuất nội dung từ tài liệu khóa học. Quá trình này sẽ mất một vài giây.
                </p>
              </div>
            </Card>
          )}

          {/* Trường hợp 2: Chưa có tóm tắt (data=null hoặc chưa hoàn tất) */}
          {!isGenerating && !isCompleted && (
            <>
              {!hasReadyDocs ? (
                <Card className="w-full p-10 text-center rounded-3xl">
                  <div className="max-w-md mx-auto space-y-4">
                    <img
                      src={EDUSENSE_3D_ASSETS.rag}
                      alt="Tải tài liệu để AI tóm tắt"
                      className="w-24 h-24 rounded-2xl object-cover mx-auto border border-[#7C3AED]/20 shadow-xs"
                    />
                    <h2 className="text-base font-extrabold text-[#334155]">
                      Tải tài liệu lên để hệ thống tự tóm tắt
                    </h2>
                    <p className="text-xs text-[#64748B] leading-relaxed">
                      Khi bạn tải lên tài liệu học tập dạng PDF/DOCX, trợ lý AI sẽ tự động phân tích và tạo cấu trúc tóm tắt tổng quan khóa học trực tuyến.
                    </p>
                    <div className="pt-2 flex justify-center">
                      <Button
                        variant="primary"
                        size="sm"
                        leftIcon={<Upload className="w-4 h-4" />}
                        onClick={() => fileInputRef.current?.click()}
                      >
                        Tải tài liệu ngay
                      </Button>
                    </div>
                  </div>
                </Card>
              ) : (
                <Card className="w-full p-10 text-center rounded-3xl">
                  <div className="max-w-md mx-auto space-y-4">
                    <AlertCircle className="w-10 h-10 text-amber-600 mx-auto" strokeWidth={2} />
                    <h2 className="text-base font-extrabold text-[#334155]">
                      Chưa có tóm tắt
                    </h2>
                    <p className="text-xs text-[#64748B] leading-relaxed">
                      Môn học đã có {readyDocs.length} tài liệu sẵn sàng nhưng chưa có bản tóm tắt kiến thức. Bạn có thể bấm nút dưới đây để tạo ngay.
                    </p>
                    <div className="pt-2 flex justify-center">
                      <Button
                        variant="primary"
                        size="sm"
                        isLoading={generateSummaryMutation.isPending}
                        leftIcon={<Sparkles className="w-4 h-4" />}
                        onClick={() =>
                          generateSummaryMutation.mutate({
                            courseId: course.id,
                            force_refresh: false,
                          })
                        }
                      >
                        Tạo tóm tắt
                      </Button>
                    </div>
                  </div>
                </Card>
              )}
            </>
          )}

          {/* Trường hợp 3: Đã có bản tóm tắt (status = "completed") */}
          {hasSummary && summary && (
            <div className="grid grid-cols-1 lg:grid-cols-12 gap-6">
              <Card className="lg:col-span-8 space-y-6 rounded-3xl">
                <div className="flex items-center justify-between border-b border-[#E5E7EB] pb-4">
                  <div>
                    <h2 className="text-base font-extrabold text-[#334155]">
                      Tổng quan nội dung học phần
                    </h2>
                    <p className="text-xs text-[#64748B] mt-0.5">
                      Bản đồ tri thức và cấu trúc học thuật của môn học
                    </p>
                  </div>
                  <div className="flex items-center gap-2">
                    <Badge variant="lavender">AI Summary</Badge>
                    <button
                      type="button"
                      disabled={generateSummaryMutation.isPending}
                      onClick={() =>
                        generateSummaryMutation.mutate({
                          courseId: course.id,
                          force_refresh: true,
                        })
                      }
                      title="Tóm tắt lại tài liệu với dữ liệu mới nhất"
                      className="inline-flex items-center gap-1.5 px-2.5 py-1 text-xs font-bold text-[#7C3AED] hover:bg-[#EDE9FE] rounded-lg transition-colors cursor-pointer disabled:opacity-50"
                    >
                      <RotateCw
                        className={`w-3.5 h-3.5 ${
                          generateSummaryMutation.isPending ? 'animate-spin' : ''
                        }`}
                      />
                      <span>Tóm tắt lại</span>
                    </button>
                  </div>
                </div>

                <div className="text-sm text-[#334155] leading-relaxed bg-[#F8FAFC] p-4.5 rounded-2xl border border-[#E5E7EB]">
                  <AIMarkdown content={summary.overview} />
                </div>

                <div>
                  <h3 className="text-sm font-extrabold text-[#334155] mb-3 uppercase tracking-wider font-mono">
                    Cấu trúc các chương trọng tâm
                  </h3>
                  <div className="grid grid-cols-1 sm:grid-cols-2 gap-4">
                    {chapters.length === 0 ? (
                      <p className="text-xs text-[#64748B] italic p-3 col-span-2">
                        Chưa có thông tin chương học chi tiết.
                      </p>
                    ) : (
                      chapters.map((chap, idx) => {
                        const chapNum = typeof chap.chapter_index === 'number' ? chap.chapter_index : idx + 1;
                        const chapDesc = chap.description || chap.summary || '';
                        return (
                          <div
                            key={chapNum}
                            className="p-4 rounded-2xl border border-[#E5E7EB] bg-white hover:border-[#7C3AED]/50 transition-all space-y-2"
                          >
                            <span className="text-[11px] font-mono font-bold text-[#7C3AED] uppercase">
                              Chương 0{chapNum}
                            </span>
                            <h4 className="text-sm font-bold text-[#334155]">
                              {chap.title || `Chương ${chapNum}`}
                            </h4>
                            {chapDesc && (
                              <div className="text-xs text-[#64748B] leading-relaxed">
                                <AIMarkdown content={chapDesc} />
                              </div>
                            )}
                            {Array.isArray(chap.key_topics) && chap.key_topics.length > 0 && (
                              <div className="flex flex-wrap gap-1.5 pt-1">
                                {chap.key_topics.map((topic, tIdx) => (
                                  <span
                                    key={tIdx}
                                    className="text-[10px] bg-[#F1F5F9] text-[#475569] px-2 py-0.5 rounded-md font-medium"
                                  >
                                    #{topic}
                                  </span>
                                ))}
                              </div>
                            )}
                          </div>
                        );
                      })
                    )}
                  </div>
                </div>
              </Card>

              {/* Cột phải: Khái niệm cốt lõi */}
              <Card className="lg:col-span-4 space-y-4 h-fit rounded-3xl">
                <div className="border-b border-[#E5E7EB] pb-3">
                  <h3 className="text-base font-extrabold text-[#334155]">
                    Khái niệm cốt lõi (Key Concepts)
                  </h3>
                  <p className="text-xs text-[#64748B] mt-0.5">
                    Các khái niệm chính của môn học
                  </p>
                </div>

                <div className="space-y-2.5">
                  {keyConcepts.length === 0 ? (
                    <p className="text-xs text-[#64748B] italic p-3">
                      Chưa có khái niệm cốt lõi nào được bóc tách.
                    </p>
                  ) : (
                    keyConcepts.map((concept, idx) => {
                      const conceptName = concept.concept || concept.term || 'Khái niệm';
                      return (
                        <div
                          key={idx}
                          className="p-3 rounded-xl bg-[#EDE9FE]/50 border border-[#DDD6FE]"
                        >
                          <div className="flex items-center justify-between gap-2">
                            <span className="text-xs font-extrabold text-[#6D28D9] block">
                              {conceptName}
                            </span>
                            {concept.chapter_index && (
                              <span className="text-[10px] font-mono font-bold text-[#7C3AED] bg-white/80 px-1.5 py-0.5 rounded">
                                Chương {concept.chapter_index}
                              </span>
                            )}
                          </div>
                          <div className="text-xs text-[#334155] mt-1 block leading-relaxed">
                            <AIMarkdown content={concept.definition || 'Chưa có định nghĩa chi tiết.'} />
                          </div>
                        </div>
                      );
                    })
                  )}
                </div>

                <div className="pt-4 border-t border-[#E5E7EB] space-y-2.5 text-xs text-[#64748B]">
                  <p>
                    Bạn muốn làm rõ các khái niệm trên? Trợ lý AI đã được nhúng sẵn tài liệu của môn <strong className="text-[#334155]">{course.name}</strong>.
                  </p>
                  <Link to={`/chat?course_id=${course.id}`} className="block pt-1">
                    <Button
                      variant="secondary"
                      size="sm"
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
          <div className="grid grid-cols-1 md:grid-cols-2 gap-4">
            {documents.map((doc) => {
              const isReady = doc.status === 'embedded';
              return (
                <Card key={doc.id} hoverable className="space-y-3 rounded-3xl">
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

                  <div className="flex items-start gap-3 pt-1">
                    <FileText className="w-5 h-5 text-[#7C3AED] shrink-0 mt-0.5" strokeWidth={2.2} />
                    <div className="min-w-0">
                      <h3 className="text-sm font-bold text-[#334155] truncate">{doc.title}</h3>
                      <p className="text-xs text-[#64748B] truncate">{doc.original_file_name}</p>
                    </div>
                  </div>

                  {doc.status === 'failed' && (
                    <div className="rounded-xl bg-rose-50 border border-rose-200/80 p-2.5 text-xs text-rose-700 flex items-start gap-2">
                      <AlertCircle className="w-4 h-4 shrink-0 mt-0.5 text-rose-600" />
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
                        <p className="text-[11px] text-rose-600 mt-0.5">
                          {doc.processing_error_code === 'PAGE_LIMIT_EXCEEDED'
                            ? 'Hệ thống đã nâng giới hạn xử lý lên 200 trang. Hãy bấm Thử lại để AI xử lý.'
                            : doc.processing_error_code === 'QUOTA_EXCEEDED'
                            ? 'Hệ thống đã có cơ chế tự động chờ quota. Hãy bấm Thử lại để AI hoàn tất nhúng vector.'
                            : 'Bạn có thể bấm nút Thử lại để kích hoạt xử lý lại tài liệu này.'}
                        </p>
                      </div>
                    </div>
                  )}

                  <div className="flex items-center justify-between pt-3 border-t border-[#E5E7EB] text-xs">
                    <span className="text-[11px] text-[#94A3B8] font-mono">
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
                        className="text-rose-600 hover:text-rose-700 hover:bg-rose-50 border-rose-200"
                        leftIcon={<Trash2 className="w-3.5 h-3.5 text-rose-500" />}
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

          {documents.length === 0 && (
            <Card className="p-8 text-center text-sm text-[#64748B] space-y-3 rounded-3xl">
              <FileText className="w-8 h-8 text-[#94A3B8] mx-auto" />
              <p>Chưa có tài liệu nào cho môn học này.</p>
              <Button
                variant="primary"
                size="sm"
                leftIcon={<Upload className="w-4 h-4" />}
                onClick={() => fileInputRef.current?.click()}
              >
                Tải tài liệu lên ngay
              </Button>
            </Card>
          )}
        </div>
      )}

      {/* TAB 3: BÀI TẬP (Luyện tập AI theo chương & Việc cần làm) */}
      {activeTab === 'assignments' && (
        <div className="space-y-8">
          {/* PHẦN 1: LUYỆN TẬP AI THEO CHƯƠNG */}
          <div className="space-y-4">
            <div className="flex items-center justify-between">
              <div>
                <h2 className="text-base font-extrabold text-[#334155] flex items-center gap-2">
                  <HelpCircle className="w-4.5 h-4.5 text-[#7C3AED]" />
                  <span>Luyện tập AI theo chương</span>
                </h2>
                <p className="text-xs text-[#64748B]">
                  Bộ đề trắc nghiệm và tự luận được tự động phân tách theo từng chương học phần
                </p>
              </div>
            </div>

            {/* Khi môn chưa có tóm tắt (không có danh sách chương) */}
            {chapters.length === 0 ? (
              <Card className="p-8 text-center space-y-3">
                <Layers className="w-8 h-8 text-[#94A3B8] mx-auto" />
                <h3 className="text-sm font-bold text-[#334155]">
                  Cần có tóm tắt môn học để chia bài tập theo chương
                </h3>
                <p className="text-xs text-[#64748B] max-w-md mx-auto">
                  Hãy tải giáo trình ở tab &quot;Tài liệu học tập&quot; và tạo tóm tắt để AI phân rã nội dung thành các chương bài tập.
                </p>

                {/* Vẫn hiển thị nhóm "Chưa phân chương" nếu có bộ đề */}
                {questionBanks.length > 0 && (
                  <div className="mt-6 text-left border-t border-[#E5E7EB] pt-4 space-y-3">
                    <h4 className="text-xs font-bold text-[#334155] uppercase tracking-wider font-mono">
                      Bộ đề chưa phân chương
                    </h4>
                    <div className="grid grid-cols-1 md:grid-cols-2 gap-3">
                      {questionBanks.map((bank) => (
                        <div
                          key={bank.id}
                          onClick={() => setSelectedBank(bank)}
                          className="p-4 rounded-xl border border-[#E5E7EB] hover:border-[#7C3AED] hover:shadow-xs bg-white cursor-pointer transition-all flex items-center justify-between"
                        >
                          <div>
                            <p className="text-xs font-bold text-[#334155]">{bank.name}</p>
                            <p className="text-[11px] text-[#64748B] line-clamp-1">{bank.description}</p>
                          </div>
                          <ChevronRight className="w-4 h-4 text-[#94A3B8]" />
                        </div>
                      ))}
                    </div>
                  </div>
                )}
              </Card>
            ) : (
              /* Khi đã có danh sách chương từ tóm tắt */
              <div className="grid grid-cols-1 lg:grid-cols-12 gap-6">
                {/* Cột trái 4 cols: Danh sách các chương */}
                <div className="lg:col-span-4 space-y-2">
                  <div className="text-xs font-mono font-bold text-[#94A3B8] uppercase px-1 pb-1">
                    Danh mục chương ({chapters.length})
                  </div>
                  {chapters.map((chap, idx) => {
                    const chapNum = typeof chap.chapter_index === 'number' ? chap.chapter_index : idx + 1;
                    const isSelected = selectedChapterIdx === chapNum;
                    const banksInChap = questionBanks.filter(
                      (b) => b.chapter_index === chapNum
                    );

                    return (
                      <button
                        key={chapNum}
                        type="button"
                        onClick={() => setSelectedChapterIdx(chapNum)}
                        className={`w-full text-left p-3.5 rounded-2xl border transition-all cursor-pointer flex items-center justify-between ${
                          isSelected
                            ? 'bg-[#EDE9FE] border-[#7C3AED] text-[#6D28D9] shadow-2xs'
                            : 'bg-white border-[#E5E7EB] text-[#334155] hover:border-[#7C3AED]/40'
                        }`}
                      >
                        <div className="min-w-0">
                          <span className="text-[10px] font-mono font-bold uppercase tracking-wider block opacity-75">
                            Chương 0{chapNum}
                          </span>
                          <p className="text-xs font-bold truncate mt-0.5">
                            {chap.title || `Chương ${chapNum}`}
                          </p>
                        </div>
                        <Badge variant={banksInChap.length > 0 ? 'lavender' : 'neutral'}>
                          {banksInChap.length} đề
                        </Badge>
                      </button>
                    );
                  })}
                </div>

                {/* Cột phải 8 cols: Các bài tập của chương được chọn */}
                <div className="lg:col-span-8 bg-white p-6 rounded-2xl border border-[#E5E7EB] shadow-2xs space-y-4">
                  {(() => {
                    const currentChap =
                      chapters.find(
                        (c, idx) =>
                          (typeof c.chapter_index === 'number' ? c.chapter_index : idx + 1) ===
                          selectedChapterIdx
                      ) || chapters[0];
                    const chapIdx =
                      typeof currentChap?.chapter_index === 'number'
                        ? currentChap.chapter_index
                        : 1;
                    const chapTitle = currentChap?.title || `Chương ${chapIdx}`;
                    const banksForThisChap = questionBanks.filter(
                      (b) => b.chapter_index === chapIdx
                    );

                    return (
                      <>
                        <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-2 border-b border-[#E5E7EB] pb-3">
                          <div>
                            <span className="text-[11px] font-mono font-bold text-[#7C3AED] uppercase">
                              Chương 0{chapIdx}
                            </span>
                            <h3 className="text-base font-extrabold text-[#334155]">
                              {chapTitle}
                            </h3>
                          </div>

                          {/* Nút Tạo bài tập cho chương này */}
                          <Button
                            variant="outline"
                            size="sm"
                            isLoading={generateBankMutation.isPending}
                            leftIcon={<Plus className="w-3.5 h-3.5 text-[#7C3AED]" />}
                            onClick={() => handleGenerateBankForChapter(chapIdx, chapTitle)}
                          >
                            Tạo bài tập cho chương này
                          </Button>
                        </div>

                        {banksForThisChap.length === 0 ? (
                          <div className="p-8 text-center space-y-3 bg-[#F8FAFC] rounded-xl border border-[#E5E7EB]">
                            <BookOpen className="w-8 h-8 text-[#94A3B8] mx-auto" />
                            <p className="text-xs text-[#64748B]">
                              Chương này chưa có bộ câu hỏi luyện tập.
                            </p>
                            <Button
                              variant="primary"
                              size="sm"
                              isLoading={generateBankMutation.isPending}
                              leftIcon={<Sparkles className="w-3.5 h-3.5" />}
                              onClick={() => handleGenerateBankForChapter(chapIdx, chapTitle)}
                            >
                              Tạo bộ câu hỏi AI ngay
                            </Button>
                          </div>
                        ) : (
                          <div className="space-y-3">
                            {banksForThisChap.map((bank) => (
                              <div
                                key={bank.id}
                                onClick={() => setSelectedBank(bank)}
                                className="p-4 rounded-xl border border-[#E5E7EB] hover:border-[#7C3AED] hover:shadow-xs bg-[#F8FAFC]/50 hover:bg-white cursor-pointer transition-all flex items-center justify-between gap-3 group"
                              >
                                <div className="min-w-0">
                                  <div className="flex items-center gap-2 mb-1">
                                    <Badge variant="lavender">
                                      {bank.questions?.length ?? 5} câu hỏi
                                    </Badge>
                                    <span className="text-[11px] font-mono text-[#64748B]">
                                      {new Date(bank.created_at).toLocaleDateString('vi-VN')}
                                    </span>
                                  </div>
                                  <h4 className="text-sm font-bold text-[#334155] group-hover:text-[#7C3AED] transition-colors truncate">
                                    {bank.name}
                                  </h4>
                                  <p className="text-xs text-[#64748B] line-clamp-1 mt-0.5">
                                    {bank.description || 'Bộ đề luyện tập bám sát kiến thức trọng tâm.'}
                                  </p>
                                </div>

                                <div className="flex items-center gap-2 shrink-0">
                                  <Button
                                    variant="primary"
                                    size="sm"
                                    leftIcon={<Play className="w-3.5 h-3.5" />}
                                    onClick={(e) => {
                                      e.stopPropagation();
                                      handleStartPractice(bank);
                                    }}
                                  >
                                    Làm bài
                                  </Button>
                                </div>
                              </div>
                            ))}
                          </div>
                        )}
                      </>
                    );
                  })()}
                </div>
              </div>
            )}
          </div>

          {/* PHẦN 2: VIỆC CẦN LÀM (BÀI TẬP & NHIỆM VỤ TÁCH BIỆT TỪ GET /assignments) */}
          <div className="space-y-4 pt-4 border-t border-[#E5E7EB]">
            <div>
              <h2 className="text-base font-extrabold text-[#334155] flex items-center gap-2">
                <CheckSquare className="w-4.5 h-4.5 text-[#6D28D9]" />
                <span>Việc cần làm (Nhiệm vụ & Bài tập học phần)</span>
              </h2>
              <p className="text-xs text-[#64748B]">
                Các bài tập lớn, đồ án và hạn nộp được giao cho môn học này
              </p>
            </div>

            <div className="space-y-3">
              {(assignmentsData?.items ?? []).map((as) => (
                <Card key={as.id} hoverable className="flex items-center justify-between gap-4">
                  <div>
                    <div className="flex items-center gap-2 mb-1">
                      <Badge variant={as.priority === 'high' ? 'danger' : 'warning'}>
                        Ưu tiên: {as.priority}
                      </Badge>
                      <span className="text-xs font-mono text-[#64748B] tabular-nums">
                        Hạn: {as.due_at ? new Date(as.due_at).toLocaleDateString('vi-VN') : 'Không có'}
                      </span>
                    </div>
                    <h3 className="text-sm font-bold text-[#334155]">{as.title}</h3>
                    <p className="text-xs text-[#64748B] mt-0.5">{as.description}</p>
                  </div>

                  <Badge variant={as.status === 'completed' ? 'success' : 'lavender'}>
                    {as.status === 'completed' ? 'Hoàn thành' : 'Đang làm'}
                  </Badge>
                </Card>
              ))}

              {(assignmentsData?.items ?? []).length === 0 && (
                <Card className="p-6 text-center text-xs text-[#64748B]">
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
            <Card key={ex.id} hoverable className="flex items-center justify-between gap-4">
              <div>
                <div className="flex items-center gap-2 mb-1">
                  <Badge variant="danger">Kiểm tra đánh giá trực tuyến</Badge>
                  <span className="text-xs font-mono text-[#64748B] tabular-nums">
                    {new Date(ex.exam_at).toLocaleDateString('vi-VN')}
                  </span>
                </div>
                <h3 className="text-sm font-bold text-[#334155]">{ex.title}</h3>
                <div className="flex items-center gap-3 text-xs text-[#64748B] mt-1">
                  <span>Hình thức: {ex.location || 'Làm bài trực tuyến trên EduSense'}</span>
                  {ex.notes && <span>• {ex.notes}</span>}
                </div>
              </div>

              <Badge variant="danger">Trực tuyến</Badge>
            </Card>
          ))}

          {(examsData?.items ?? []).length === 0 && (
            <Card className="p-8 text-center text-xs text-[#64748B]">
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
            <div className="bg-[#F8FAFC] p-4 rounded-2xl border border-[#E5E7EB] space-y-2">
              <div className="flex items-center justify-between">
                <Badge variant="lavender">
                  {selectedBank.chapter_name || `Chương ${selectedBank.chapter_index || 1}`}
                </Badge>
                {getAttemptStatusBadge(latestAttempt)}
              </div>
              <h3 className="text-base font-extrabold text-[#334155]">{selectedBank.name}</h3>
              <p className="text-xs text-[#64748B] leading-relaxed">
                {selectedBank.description || 'Bộ đề kiểm tra củng cố kiến thức.'}
              </p>
            </div>

            <div className="grid grid-cols-2 gap-3 text-xs">
              <div className="p-3 rounded-xl border border-[#E5E7EB] bg-white">
                <span className="text-[#64748B] block">Số lượng câu hỏi</span>
                <span className="font-bold text-sm text-[#334155]">
                  {selectedBank.questions?.length || 5} câu
                </span>
              </div>
              <div className="p-3 rounded-xl border border-[#E5E7EB] bg-white">
                <span className="text-[#64748B] block">Độ khó đề</span>
                <span className="font-bold text-sm text-[#7C3AED]">Trung bình - Khá</span>
              </div>
            </div>

            {latestAttempt && (
              <div className="p-3 rounded-xl border border-emerald-200 bg-emerald-50/50 text-xs text-emerald-800 flex items-center justify-between">
                <span>Lần làm gần nhất:</span>
                <span className="font-bold font-mono">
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
                size="sm"
                onClick={() => setSelectedBank(null)}
              >
                Đóng
              </Button>
              <Button
                variant="primary"
                size="sm"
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
    </div>
  );
};
