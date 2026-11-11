import React, { useState } from 'react';
import { useNavigate } from 'react-router-dom';
import {
  Play,
  Sparkles,
  Layers,
  FileText,
  BookOpen,
  Award,
  Calendar,
  CheckCircle2,
  Clock,
  ArrowRight,
} from 'lucide-react';
import { Card } from '../../components/ui/Card';
import { Button } from '../../components/ui/Button';
import { Badge } from '../../components/ui/Badge';
import { Skeleton } from '../../components/ui/Skeleton';
import { Modal } from '../../components/ui/Modal';
import { useUIStore } from '../../stores/ui';
import {
  useQuestionBanks,
  usePracticeAttempts,
  useGenerateDocQuestions,
  useGenerateCourseQuestions,
  useReadyDocuments,
  useCourses,
  useCourseSummary,
  useStartAttempt,
} from './hooks';
import { EDUSENSE_3D_ASSETS } from '../../components/ui/EduSenseVisuals';
import type { PracticeQuestionBankDTO, CourseChapterItem } from '../../types';
import { mapQuizPresetToBackend, formatQuizPresetLabel } from '../../types/questionBanks';

export const PracticePage: React.FC = () => {
  const navigate = useNavigate();
  const addToast = useUIStore((state) => state.addToast);

  // Modal tạo đề mới
  const [isGenerateModalOpen, setIsGenerateModalOpen] = useState(false);
  const [genMethod, setGenMethod] = useState<'document' | 'course'>('document');

  // Form state cho sinh từ tài liệu
  const [selectedDocId, setSelectedDocId] = useState<string>('');
  const [numQuestions, setNumQuestions] = useState<number>(5);
  const [questionType, setQuestionType] = useState<'multiple_choice' | 'essay' | 'mixed'>(
    'multiple_choice'
  );
  const [difficulty, setDifficulty] = useState<'easy' | 'medium' | 'hard'>('medium');

  // Form state cho sinh từ môn học
  const [selectedCourseId, setSelectedCourseId] = useState<string>('');
  const [preset, setPreset] = useState<string>('chapter_quiz');
  const [selectedChapterIdx, setSelectedChapterIdx] = useState<string>('');

  // Modal hiển thị đề vừa tạo
  const [createdBank, setCreatedBank] = useState<PracticeQuestionBankDTO | null>(null);

  // API Queries & Mutations
  const {
    data: banksData,
    isLoading: isLoadingBanks,
    isError: isBanksError,
    refetch: refetchBanks,
  } = useQuestionBanks();
  const banks = banksData?.data || [];

  const {
    data: attemptsData,
    isLoading: isLoadingAttempts,
  } = usePracticeAttempts();
  const attempts = attemptsData?.data || [];

  const { data: readyDocsData } = useReadyDocuments();
  const readyDocuments = (readyDocsData?.items || []).filter((d) => d.status === 'embedded');

  const { data: coursesData } = useCourses();
  const courses = coursesData?.items || [];

  const { data: summaryData } = useCourseSummary(selectedCourseId || undefined);
  const chapters = (summaryData?.chapters || []) as CourseChapterItem[];

  const generateDocMutation = useGenerateDocQuestions();
  const generateCourseMutation = useGenerateCourseQuestions();
  const startAttemptMutation = useStartAttempt();

  // Bắt đầu làm bài thi
  const handleStartPractice = async (bankId: string) => {
    try {
      const res = await startAttemptMutation.mutateAsync(bankId);
      addToast({
        title: 'Bắt đầu làm bài thi',
        description: `Lượt làm bài đã được khởi tạo. Chúc bạn làm bài tốt!`,
        variant: 'success',
      });
      navigate(`/practice/${bankId}/attempt?attempt_id=${res.attempt_id}`);
    } catch (err) {
      addToast({
        title: 'Lỗi bắt đầu bài thi',
        description: err instanceof Error ? err.message : 'Không thể bắt đầu lượt làm bài.',
        variant: 'error',
      });
    }
  };

  // Submit form sinh đề
  const handleGenerate = async (e: React.FormEvent) => {
    e.preventDefault();

    if (genMethod === 'document') {
      if (!selectedDocId) {
        addToast({
          title: 'Chưa chọn tài liệu',
          description: 'Vui lòng chọn một tài liệu sẵn sàng để sinh câu hỏi.',
          variant: 'error',
        });
        return;
      }

      try {
        const newBank = await generateDocMutation.mutateAsync({
          document_id: selectedDocId,
          num_questions: Number(numQuestions),
          question_type: questionType,
          difficulty: difficulty,
        });

        setIsGenerateModalOpen(false);
        setCreatedBank(newBank);
        addToast({
          title: 'Sinh đề thi thành công',
          description: `Đã tạo bộ đề "${newBank.name}".`,
          variant: 'success',
        });
      } catch (err) {
        addToast({
          title: 'Lỗi sinh đề thi',
          description: err instanceof Error ? err.message : 'Không thể sinh đề thi.',
          variant: 'error',
        });
      }
    } else {
      // Sinh từ môn học
      if (!selectedCourseId) {
        addToast({
          title: 'Chưa chọn môn học',
          description: 'Vui lòng chọn môn học cần sinh đề thi.',
          variant: 'error',
        });
        return;
      }

      let chapterIdx: number | null = null;
      let chapterName: string | null = null;
      if (selectedChapterIdx !== '') {
        const found = chapters.find(
          (c) => String(c.chapter_index) === selectedChapterIdx
        );
        chapterIdx = found?.chapter_index ?? Number(selectedChapterIdx);
        chapterName = found?.title || found?.chapter_name || `Chương ${chapterIdx}`;
      }

      try {
        const newBank = await generateCourseMutation.mutateAsync({
          courseId: selectedCourseId,
          payload: {
            preset: mapQuizPresetToBackend(preset),
            chapter_index: chapterIdx,
            chapter_name: chapterName,
          },
        });

        setIsGenerateModalOpen(false);
        setCreatedBank(newBank);
        addToast({
          title: 'Sinh đề thi thành công',
          description: `Đã tạo bộ đề "${newBank.name}".`,
          variant: 'success',
        });
      } catch (err) {
        addToast({
          title: 'Lỗi sinh đề thi',
          description: err instanceof Error ? err.message : 'Không thể sinh đề thi.',
          variant: 'error',
        });
      }
    }
  };

  // Tính toán thống kê tổng quát
  const totalAttempts = attempts.length;
  const completedAttempts = attempts.filter((a) => a.graded_at || a.status === 'graded');
  const avgScore =
    completedAttempts.length > 0
      ? (
          completedAttempts.reduce((acc, a) => acc + (a.total_score || 0), 0) /
          completedAttempts.length
        ).toFixed(1)
      : '0.0';

  return (
    <div className="space-y-6">
      {/* Top Asymmetric Bento Header */}
      <div className="grid grid-cols-1 lg:grid-cols-12 gap-4 items-stretch">
        <div className="lg:col-span-8 flex flex-col sm:flex-row items-start sm:items-center justify-between gap-4 bg-white p-6 rounded-3xl border border-[#E5E7EB] shadow-2xs">
          <div className="flex items-center gap-4">
            <img
              src={EDUSENSE_3D_ASSETS.quiz}
              alt="Minh họa 3D Luyện thi & Ngân hàng Đề"
              className="hidden sm:block w-16 h-16 rounded-2xl object-cover border border-[#7C3AED]/20 shadow-2xs shrink-0"
            />
            <div>
              <div className="flex items-center gap-2.5 flex-wrap">
                <h1 className="text-xl sm:text-2xl font-extrabold text-[#334155] tracking-tight">
                  Luyện thi & Ngân hàng Đề
                </h1>
                <Badge variant="lavender">{banks.length} bộ đề</Badge>
              </div>
              <p className="text-xs sm:text-sm text-[#64748B] mt-1">
                Tạo bộ đề trắc nghiệm và tự luận bằng AI từ tài liệu môn học, chấm điểm tự động theo Rubric.
              </p>
            </div>
          </div>

          <Button
            variant="primary"
            size="sm"
            leftIcon={<Sparkles className="w-4 h-4" />}
            onClick={() => {
              if (readyDocuments.length > 0 && !selectedDocId) {
                setSelectedDocId(readyDocuments[0].id);
              }
              if (courses.length > 0 && !selectedCourseId) {
                setSelectedCourseId(courses[0].id);
              }
              setIsGenerateModalOpen(true);
            }}
            className="shrink-0"
          >
            Tạo đề mới
          </Button>
        </div>

        {/* Right 4 Cols: Active Recall Highlight Bento */}
        <div className="lg:col-span-4 rounded-3xl bg-gradient-to-br from-[#6D28D9] via-[#7C3AED] to-[#5B21B6] p-5 text-white shadow-xs flex items-center justify-between gap-4">
          <div className="space-y-1">
            <span className="text-[10px] font-mono uppercase tracking-wider text-[#EDE9FE] font-bold">
              Active Recall & Rubric AI
            </span>
            <p className="text-sm font-extrabold leading-snug">
              Phân tích chi tiết từng câu trả lời & chỉ rõ lỗ hổng kiến thức
            </p>
            <p className="text-[11px] text-[#EDE9FE]/90">
              Trắc nghiệm khách quan & Tự luận chuyên sâu
            </p>
          </div>
          <Award className="w-9 h-9 text-[#EDE9FE] shrink-0 opacity-90" strokeWidth={2} />
        </div>
      </div>

      {/* Stats Bento Overview */}
      <div className="grid grid-cols-1 sm:grid-cols-3 gap-4">
        <Card className="p-5 flex items-center gap-3.5 rounded-3xl">
          <Layers className="w-7 h-7 text-[#7C3AED] shrink-0" strokeWidth={2.2} />
          <div>
            <span className="text-[11px] font-bold text-[#64748B] uppercase">Số bộ đề</span>
            <p className="text-xl font-extrabold text-[#334155] tabular-nums">{banks.length}</p>
          </div>
        </Card>

        <Card className="p-5 flex items-center gap-3.5 rounded-3xl">
          <CheckCircle2 className="w-7 h-7 text-emerald-600 shrink-0" strokeWidth={2.2} />
          <div>
            <span className="text-[11px] font-bold text-[#64748B] uppercase">Lượt làm bài</span>
            <p className="text-xl font-extrabold text-[#334155] tabular-nums">{totalAttempts}</p>
          </div>
        </Card>

        <Card className="p-5 flex items-center gap-3.5 rounded-3xl">
          <Award className="w-7 h-7 text-amber-600 shrink-0" strokeWidth={2.2} />
          <div>
            <span className="text-[11px] font-bold text-[#64748B] uppercase">Điểm trung bình</span>
            <p className="text-xl font-extrabold text-[#334155] tabular-nums">{avgScore} / 10</p>
          </div>
        </Card>
      </div>

      {/* Loading Skeletons */}
      {isLoadingBanks && (
        <div className="grid grid-cols-1 md:grid-cols-2 gap-6">
          <Skeleton className="h-44 rounded-3xl" />
          <Skeleton className="h-44 rounded-3xl" />
        </div>
      )}

      {/* Error State */}
      {isBanksError && !isLoadingBanks && (
        <Card className="p-8 text-center space-y-3 rounded-3xl">
          <p className="text-sm font-semibold text-rose-600">
            Không thể tải ngân hàng đề thi từ máy chủ.
          </p>
          <Button variant="outline" size="sm" onClick={() => refetchBanks()}>
            Thử tải lại
          </Button>
        </Card>
      )}

      {/* Danh sách ngân hàng đề thi */}
      {!isLoadingBanks && !isBanksError && (
        <div className="space-y-4">
          <h2 className="text-base font-extrabold text-[#334155]">Danh sách Bộ đề Ôn tập</h2>

          {banks.length > 0 ? (
            <div className="grid grid-cols-1 md:grid-cols-2 gap-6">
              {banks.map((bank) => (
                <Card key={bank.id} hoverable className="space-y-4 flex flex-col justify-between rounded-3xl">
                  <div>
                    <div className="flex items-center justify-between gap-2 mb-3">
                      <Badge variant="lavender" className="uppercase font-mono text-[10px]">
                        {bank.bank_type === 'document_based'
                          ? 'Từ tài liệu'
                          : formatQuizPresetLabel(bank.preset_type)}
                      </Badge>
                      <span className="text-xs font-mono font-bold text-[#6D28D9] tabular-nums">
                        {bank.questions?.length || 0} câu hỏi
                      </span>
                    </div>

                    <h3 className="text-base font-extrabold text-[#334155] mb-2 leading-snug">
                      {bank.name}
                    </h3>
                    <p className="text-xs text-[#64748B] leading-relaxed line-clamp-2">
                      {bank.description || 'Bộ đề luyện tập tự động theo cấu trúc kiến thức giáo trình.'}
                    </p>
                  </div>

                  <div className="pt-4 border-t border-[#E5E7EB] flex items-center justify-between">
                    <div className="flex items-center gap-1.5 text-xs text-[#334155] font-semibold">
                      <CheckCircle2 className="w-4 h-4 text-emerald-600" strokeWidth={2.2} />
                      <span>Trắc nghiệm + Tự luận</span>
                    </div>

                    <Button
                      variant="primary"
                      size="sm"
                      isLoading={startAttemptMutation.isPending}
                      leftIcon={<Play className="w-3.5 h-3.5" />}
                      onClick={() => handleStartPractice(bank.id)}
                    >
                      Làm bài
                    </Button>
                  </div>
                </Card>
              ))}
            </div>
          ) : (
            <Card className="p-8 text-center space-y-3 rounded-3xl">
              <img
                src={EDUSENSE_3D_ASSETS.quiz}
                alt="Chưa có bộ đề nào"
                className="w-20 h-20 rounded-2xl object-cover mx-auto border border-[#7C3AED]/20"
              />
              <p className="text-sm font-bold text-[#334155]">Chưa có bộ đề nào</p>
              <p className="text-xs text-[#64748B]">
                Bấm nút &ldquo;Tạo đề mới&rdquo; để AI tự động trích xuất câu hỏi từ tài liệu hoặc giáo trình của bạn.
              </p>
              <Button
                variant="primary"
                size="sm"
                leftIcon={<Sparkles className="w-4 h-4" />}
                onClick={() => setIsGenerateModalOpen(true)}
              >
                Tạo đề thi đầu tiên
              </Button>
            </Card>
          )}
        </div>
      )}

      {/* Lịch sử các lượt làm bài gần đây */}
      <div className="space-y-4 pt-4">
        <h2 className="text-base font-extrabold text-[#334155]">Lịch sử làm bài gần đây</h2>

        {isLoadingAttempts && <Skeleton className="h-32 rounded-2xl" />}

        {!isLoadingAttempts && attempts.length > 0 ? (
          <div className="bg-white rounded-2xl border border-[#E5E7EB] overflow-hidden shadow-xs">
            <div className="overflow-x-auto">
              <table className="w-full text-left text-xs">
                <thead className="bg-[#F8FAFC] border-b border-[#E5E7EB] text-[#64748B] font-bold uppercase tracking-wider">
                  <tr>
                    <th className="px-4 py-3">Tên bộ đề</th>
                    <th className="px-4 py-3">Thời gian</th>
                    <th className="px-4 py-3">Trạng thái</th>
                    <th className="px-4 py-3">Điểm số</th>
                    <th className="px-4 py-3 text-right">Thao tác</th>
                  </tr>
                </thead>
                <tbody className="divide-y divide-[#E5E7EB]">
                  {attempts.map((att) => {
                    const isGraded = att.status === 'graded' || Boolean(att.graded_at);
                    return (
                      <tr key={att.id} className="hover:bg-[#F8FAFC]/60 transition-colors">
                        <td className="px-4 py-3 font-bold text-[#334155]">
                          {att.bank_name || 'Bài luyện tập trắc nghiệm'}
                        </td>
                        <td className="px-4 py-3 text-[#64748B] font-mono">
                          {new Date(att.started_at).toLocaleDateString('vi-VN')}
                        </td>
                        <td className="px-4 py-3">
                          {isGraded ? (
                            <Badge variant="success">Đã chấm</Badge>
                          ) : (
                            <Badge variant="lavender">Đang làm dở</Badge>
                          )}
                        </td>
                        <td className="px-4 py-3 font-bold font-mono text-[#7C3AED]">
                          {att.total_score !== null && att.total_score !== undefined
                            ? `${att.total_score} / ${att.max_score || 10}`
                            : '—'}
                        </td>
                        <td className="px-4 py-3 text-right">
                          <button
                            type="button"
                            onClick={() =>
                              navigate(`/practice/${att.bank_id}/attempt?attempt_id=${att.id}`)
                            }
                            className="inline-flex items-center gap-1 text-xs font-bold text-[#7C3AED] hover:underline cursor-pointer"
                          >
                            <span>{isGraded ? 'Xem kết quả' : 'Tiếp tục làm'}</span>
                            <ArrowRight className="w-3.5 h-3.5" />
                          </button>
                        </td>
                      </tr>
                    );
                  })}
                </tbody>
              </table>
            </div>
          </div>
        ) : (
          !isLoadingAttempts && (
            <div className="p-4 bg-white rounded-2xl border border-dashed border-[#E5E7EB] text-center text-xs text-[#94A3B8]">
              Bạn chưa có lượt làm bài nào. Hãy chọn một bộ đề ở trên để bắt đầu!
            </div>
          )
        )}
      </div>

      {/* Modal Tạo đề mới */}
      <Modal
        isOpen={isGenerateModalOpen}
        onClose={() => setIsGenerateModalOpen(false)}
        title="Tạo bộ đề thi mới bằng AI"
      >
        <form onSubmit={handleGenerate} className="space-y-4">
          {/* Phương thức sinh */}
          <div className="space-y-1.5">
            <label className="block text-xs font-bold text-[#334155]">Phương thức sinh đề</label>
            <div className="grid grid-cols-2 gap-2">
              <button
                type="button"
                onClick={() => setGenMethod('document')}
                className={`p-3 rounded-xl border text-xs font-bold flex items-center justify-center gap-2 cursor-pointer transition-all ${
                  genMethod === 'document'
                    ? 'bg-[#EDE9FE] text-[#6D28D9] border-[#7C3AED]'
                    : 'bg-[#F8FAFC] text-[#334155] border-[#E5E7EB]'
                }`}
              >
                <FileText className="w-4 h-4" />
                <span>Từ tài liệu học tập</span>
              </button>

              <button
                type="button"
                onClick={() => setGenMethod('course')}
                className={`p-3 rounded-xl border text-xs font-bold flex items-center justify-center gap-2 cursor-pointer transition-all ${
                  genMethod === 'course'
                    ? 'bg-[#EDE9FE] text-[#6D28D9] border-[#7C3AED]'
                    : 'bg-[#F8FAFC] text-[#334155] border-[#E5E7EB]'
                }`}
              >
                <BookOpen className="w-4 h-4" />
                <span>Từ môn học</span>
              </button>
            </div>
          </div>

          {/* Nhánh 1: Từ tài liệu */}
          {genMethod === 'document' && (
            <div className="space-y-3 pt-1">
              <div>
                <label className="block text-xs font-bold text-[#334155] mb-1">
                  Chọn tài liệu (Đã nhúng AI)
                </label>
                <select
                  aria-label="Chọn tài liệu nguồn"
                  value={selectedDocId}
                  onChange={(e) => setSelectedDocId(e.target.value)}
                  className="w-full px-3.5 py-2 rounded-xl bg-[#F8FAFC] border border-[#E5E7EB] text-xs font-bold text-[#334155] focus:outline-none focus:ring-2 focus:ring-[#7C3AED]"
                  required
                >
                  <option value="">-- Chọn tài liệu --</option>
                  {readyDocuments.map((d) => (
                    <option key={d.id} value={d.id}>
                      {d.title}
                    </option>
                  ))}
                </select>
                {readyDocuments.length === 0 && (
                  <p className="text-[11px] text-amber-600 mt-1">
                    Chưa có tài liệu nào ở trạng thái sẵn sàng. Hãy tải tài liệu lên trước.
                  </p>
                )}
              </div>

              <div className="grid grid-cols-2 gap-3">
                <div>
                  <label className="block text-xs font-bold text-[#334155] mb-1">
                    Số câu hỏi (1 - 20)
                  </label>
                  <input
                    type="number"
                    min={1}
                    max={20}
                    value={numQuestions}
                    onChange={(e) => setNumQuestions(Number(e.target.value))}
                    className="w-full px-3 py-2 rounded-xl bg-[#F8FAFC] border border-[#E5E7EB] text-xs font-bold text-[#334155] focus:outline-none focus:ring-2 focus:ring-[#7C3AED]"
                  />
                </div>

                <div>
                  <label className="block text-xs font-bold text-[#334155] mb-1">
                    Loại câu hỏi
                  </label>
                  <select
                    aria-label="Chọn loại câu hỏi"
                    value={questionType}
                    onChange={(e) =>
                      setQuestionType(
                        e.target.value as 'multiple_choice' | 'essay' | 'mixed'
                      )
                    }
                    className="w-full px-3 py-2 rounded-xl bg-[#F8FAFC] border border-[#E5E7EB] text-xs font-bold text-[#334155] focus:outline-none focus:ring-2 focus:ring-[#7C3AED]"
                  >
                    <option value="multiple_choice">Trắc nghiệm</option>
                    <option value="essay">Tự luận</option>
                    <option value="mixed">Hỗn hợp</option>
                  </select>
                </div>
              </div>

              <div>
                <label className="block text-xs font-bold text-[#334155] mb-1">Độ khó</label>
                <div className="grid grid-cols-3 gap-2">
                  {(['easy', 'medium', 'hard'] as const).map((lvl) => (
                    <button
                      key={lvl}
                      type="button"
                      onClick={() => setDifficulty(lvl)}
                      className={`py-2 px-3 rounded-xl border text-xs font-bold uppercase cursor-pointer transition-all ${
                        difficulty === lvl
                          ? 'bg-[#7C3AED] text-white border-[#7C3AED]'
                          : 'bg-[#F8FAFC] text-[#334155] border-[#E5E7EB]'
                      }`}
                    >
                      {lvl === 'easy' ? 'Dễ' : lvl === 'medium' ? 'Vừa' : 'Khó'}
                    </button>
                  ))}
                </div>
              </div>
            </div>
          )}

          {/* Nhánh 2: Từ môn học */}
          {genMethod === 'course' && (
            <div className="space-y-3 pt-1">
              <div>
                <label className="block text-xs font-bold text-[#334155] mb-1">Chọn môn học</label>
                <select
                  aria-label="Chọn môn học nguồn"
                  value={selectedCourseId}
                  onChange={(e) => {
                    setSelectedCourseId(e.target.value);
                    setSelectedChapterIdx('');
                  }}
                  className="w-full px-3.5 py-2 rounded-xl bg-[#F8FAFC] border border-[#E5E7EB] text-xs font-bold text-[#334155] focus:outline-none focus:ring-2 focus:ring-[#7C3AED]"
                  required
                >
                  <option value="">-- Chọn môn học --</option>
                  {courses.map((c) => (
                    <option key={c.id} value={c.id}>
                      {c.course_code ? `${c.course_code} - ` : ''}{c.name}
                    </option>
                  ))}
                </select>
              </div>

              <div>
                <label className="block text-xs font-bold text-[#334155] mb-1">Preset cấu trúc</label>
                <select
                  aria-label="Chọn preset đề thi"
                  value={preset}
                  onChange={(e) => setPreset(e.target.value)}
                  className="w-full px-3 py-2 rounded-xl bg-[#F8FAFC] border border-[#E5E7EB] text-xs font-bold text-[#334155] focus:outline-none focus:ring-2 focus:ring-[#7C3AED]"
                >
                  <option value="chapter_quiz">Bài tập theo chương (Chapter Quiz)</option>
                  <option value="midterm_exam">Đề ôn tập Giữa kỳ (Midterm Exam)</option>
                  <option value="final_exam">Đề thi Cuối kỳ (Final Exam)</option>
                </select>
              </div>

              {preset === 'chapter_quiz' && (
                <div>
                  <label className="block text-xs font-bold text-[#334155] mb-1">
                    Chọn chương học (Tùy chọn)
                  </label>
                  <select
                    aria-label="Chọn chương học"
                    value={selectedChapterIdx}
                    onChange={(e) => setSelectedChapterIdx(e.target.value)}
                    className="w-full px-3 py-2 rounded-xl bg-[#F8FAFC] border border-[#E5E7EB] text-xs font-bold text-[#334155] focus:outline-none focus:ring-2 focus:ring-[#7C3AED]"
                  >
                    <option value="">Toàn bộ các chương</option>
                    {chapters.map((ch, idx) => {
                      const cIdx = ch.chapter_index ?? idx + 1;
                      const cName = ch.title || ch.chapter_name || `Chương ${cIdx}`;
                      return (
                        <option key={idx} value={String(cIdx)}>
                          Chương {cIdx}: {cName}
                        </option>
                      );
                    })}
                  </select>
                </div>
              )}
            </div>
          )}

          <div className="pt-2 flex justify-end gap-2">
            <Button
              variant="outline"
              size="sm"
              onClick={() => setIsGenerateModalOpen(false)}
            >
              Hủy
            </Button>
            <Button
              type="submit"
              variant="primary"
              size="sm"
              disabled={
                (genMethod === 'document' && (!selectedDocId || readyDocuments.length === 0)) ||
                (genMethod === 'course' && !selectedCourseId)
              }
              isLoading={
                generateDocMutation.isPending || generateCourseMutation.isPending
              }
              leftIcon={<Sparkles className="w-4 h-4" />}
            >
              Bắt đầu sinh đề
            </Button>
          </div>
        </form>
      </Modal>

      {/* Modal xem đề vừa tạo kèm nút Làm bài */}
      <Modal
        isOpen={Boolean(createdBank)}
        onClose={() => setCreatedBank(null)}
        title="Đề thi đã sẵn sàng"
      >
        {createdBank && (
          <div className="space-y-4">
            <div className="p-4 rounded-xl bg-[#EDE9FE]/50 border border-[#DDD6FE] space-y-2">
              <Badge variant="lavender">Bộ đề AI mới</Badge>
              <h3 className="text-base font-extrabold text-[#334155]">{createdBank.name}</h3>
              <p className="text-xs text-[#64748B]">{createdBank.description}</p>
              <div className="pt-2 text-xs font-bold text-[#6D28D9]">
                Tổng số câu hỏi: {createdBank.questions?.length || 0} câu
              </div>
            </div>

            <div className="flex justify-end gap-2 pt-2">
              <Button variant="outline" size="sm" onClick={() => setCreatedBank(null)}>
                Để sau
              </Button>
              <Button
                variant="primary"
                size="sm"
                leftIcon={<Play className="w-4 h-4" />}
                onClick={() => {
                  const bId = createdBank.id;
                  setCreatedBank(null);
                  handleStartPractice(bId);
                }}
              >
                Làm bài ngay
              </Button>
            </div>
          </div>
        )}
      </Modal>
    </div>
  );
};
