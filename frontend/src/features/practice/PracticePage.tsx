import React, { useEffect, useMemo, useState } from 'react';
import { useNavigate, useSearchParams } from 'react-router-dom';
import {
  Play,
  Sparkles,
  Layers,
  Award,
  CheckCircle2,
  Info,
  AlertCircle,
  Check,
  Lock,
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
  useGenerateCustomQuestions,
  useGenerateCourseQuestions,
  useCourses,
  useCourseChapters,
  useStartAttempt,
} from './hooks';
import { getCompletedBankIds, getExamUnlockStatus } from './examUnlockUtils';
import { EDUSENSE_3D_ASSETS } from '../../components/ui/EduSenseVisuals';
import {
  DEFAULT_QUESTION_BANK_FALLBACK_MESSAGE,
  SYSTEM_PRESET_MATRICES,
  formatQuizPresetLabel,
  shouldShowMode2ChapterScope,
  validateCustomQuestionConfig,
  type BackendQuizPreset,
  type DifficultyLevel,
  type PracticeQuestionBankDTO,
} from '../../types';

type GeneratorMode = 'custom' | 'preset';

export const PracticePage: React.FC = () => {
  const navigate = useNavigate();
  const [searchParams] = useSearchParams();
  const addToast = useUIStore((state) => state.addToast);

  const initialCourseParam = searchParams.get('course_id') || '';
  const initialModeParam = searchParams.get('mode') === 'preset' ? 'preset' : 'custom';

  // 2 independent generator modes
  const [generatorMode, setGeneratorMode] = useState<GeneratorMode>(initialModeParam);
  const [selectedCourseId, setSelectedCourseId] = useState<string>(initialCourseParam);

  // Mode 1 (Custom) state
  const [selectedChapterIds, setSelectedChapterIds] = useState<string[]>([]);
  const [numMultipleChoice, setNumMultipleChoice] = useState<number>(10);
  const [numShortAnswer, setNumShortAnswer] = useState<number>(2);
  const [numEssay, setNumEssay] = useState<number>(0);
  const [difficulty, setDifficulty] = useState<DifficultyLevel>('medium');

  // Mode 2 (Preset 4-step) state
  const [preset, setPreset] = useState<BackendQuizPreset>('chapter_review');
  const [presetChapterId, setPresetChapterId] = useState<string>('');

  // Fallback status, created bank modal & bank list filter
  const [fallbackNotice, setFallbackNotice] = useState<string | null>(null);
  const [createdBank, setCreatedBank] = useState<PracticeQuestionBankDTO | null>(null);
  const [regeneratingBankId, setRegeneratingBankId] = useState<string | null>(null);
  const [bankFilter, setBankFilter] = useState<
    'all' | 'chapter_review' | 'midterm' | 'final' | 'custom'
  >('all');

  // Queries & Mutations
  const {
    data: banksData,
    isLoading: isLoadingBanks,
    isError: isBanksError,
    refetch: refetchBanks,
  } = useQuestionBanks();
  const banks = useMemo(
    () =>
      (banksData?.data || []).filter((b) => {
        const isActive = !b.status || b.status.toUpperCase() === 'ACTIVE';
        const qCount = b.question_count ?? b.questions?.length ?? 0;
        return isActive && qCount > 0;
      }),
    [banksData]
  );

  const { data: attemptsData, isLoading: isLoadingAttempts } = usePracticeAttempts();
  const attempts = attemptsData?.data || [];

  const { data: coursesData } = useCourses();
  const courses = coursesData?.items || [];

  // Default selectedCourseId when courses load
  useEffect(() => {
    if (!selectedCourseId && courses.length > 0) {
      setSelectedCourseId(courses[0].id);
    }
  }, [courses, selectedCourseId]);

  const { data: courseChaptersData, isLoading: isLoadingCourseChapters } =
    useCourseChapters(selectedCourseId || undefined);
  const courseChapters = useMemo(
    () => courseChaptersData?.items || [],
    [courseChaptersData]
  );

  // Reset selected chapters and preset chapter when switching courses
  useEffect(() => {
    setSelectedChapterIds([]);
    setPresetChapterId('');
  }, [selectedCourseId]);

  const handleToggleChapter = (chapterId: string) => {
    setSelectedChapterIds((prev) =>
      prev.includes(chapterId)
        ? prev.filter((id) => id !== chapterId)
        : [...prev, chapterId]
    );
  };

  const generateCustomMutation = useGenerateCustomQuestions();
  const generateCourseMutation = useGenerateCourseQuestions();
  const startAttemptMutation = useStartAttempt();

  const totalCustomQuestions =
    (Number.isFinite(numMultipleChoice) ? numMultipleChoice : 0) +
    (Number.isFinite(numShortAnswer) ? numShortAnswer : 0) +
    (Number.isFinite(numEssay) ? numEssay : 0);

  const isCustomValid = validateCustomQuestionConfig({
    courseId: selectedCourseId,
    selectedChapterIds,
    numMultipleChoice,
    numShortAnswer,
    numEssay,
  });

  const activePresetMatrix = SYSTEM_PRESET_MATRICES[preset];

  const handleStartPractice = async (bankId: string) => {
    try {
      const res = await startAttemptMutation.mutateAsync(bankId);
      addToast({
        title: 'Bắt đầu làm bài thi',
        description: 'Lượt làm bài đã được khởi tạo. Chúc bạn làm bài tốt!',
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

  const handleBankCreated = (newBank: PracticeQuestionBankDTO) => {
    setCreatedBank(newBank);
    if (newBank.is_fallback) {
      const msg =
        newBank.fallback_message || DEFAULT_QUESTION_BANK_FALLBACK_MESSAGE;
      setFallbackNotice(msg);
    } else {
      setFallbackNotice(null);
      addToast({
        title: 'Sinh đề thi thành công',
        description: `Đã tạo bộ đề "${newBank.name}".`,
        variant: 'success',
      });
    }
  };

  const handleGenerateCustom = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!selectedCourseId) {
      addToast({
        title: 'Chưa chọn môn học',
        description: 'Vui lòng chọn môn học trước khi sinh đề.',
        variant: 'warning',
      });
      return;
    }
    if (selectedChapterIds.length === 0) {
      addToast({
        title: 'Chưa chọn chương học',
        description: 'Vui lòng chọn ít nhất 1 chương học.',
        variant: 'warning',
      });
      return;
    }
    if (!isCustomValid) {
      addToast({
        title: 'Cấu hình câu hỏi không hợp lệ',
        description: 'Tổng số câu hỏi phải từ 1 trở lên và không vượt quá giới hạn từng dạng.',
        variant: 'warning',
      });
      return;
    }

    try {
      const newBank = await generateCustomMutation.mutateAsync({
        course_id: selectedCourseId,
        chapter_ids: selectedChapterIds,
        num_multiple_choice: numMultipleChoice,
        num_short_answer: numShortAnswer,
        num_essay: numEssay,
        difficulty,
        ...(regeneratingBankId ? { quiz_set_id: regeneratingBankId } : {}),
      });
      setRegeneratingBankId(null);
      handleBankCreated(newBank);
    } catch (err) {
      addToast({
        title: 'Không thể tạo bộ đề',
        description: err instanceof Error ? err.message : 'Vui lòng thử lại sau.',
        variant: 'error',
      });
    }
  };

  const handleGeneratePreset = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!selectedCourseId) {
      addToast({
        title: 'Chưa chọn môn học',
        description: 'Vui lòng chọn môn học.',
        variant: 'warning',
      });
      return;
    }

    const chosenChapter =
      preset === 'chapter_review' && presetChapterId
        ? courseChapters.find((c) => c.id === presetChapterId)
        : undefined;

    try {
      const newBank = await generateCourseMutation.mutateAsync({
        courseId: selectedCourseId,
        payload: {
          preset,
          chapter_id: chosenChapter?.id ?? null,
          chapter_index: chosenChapter?.chapter_index ?? null,
          chapter_name: chosenChapter?.title ?? null,
          ...(regeneratingBankId ? { quiz_set_id: regeneratingBankId } : {}),
        },
      });
      setRegeneratingBankId(null);
      handleBankCreated(newBank);
    } catch (err) {
      addToast({
        title: 'Không thể tạo bộ đề',
        description: err instanceof Error ? err.message : 'Vui lòng thử lại sau.',
        variant: 'error',
      });
    }
  };

  const totalAttempts = attempts.length;
  const completedAttempts = attempts.filter((a) => a.graded_at || a.status === 'graded');
  const avgScore =
    completedAttempts.length > 0
      ? (
          completedAttempts.reduce((acc, a) => {
            const raw = a.total_score || 0;
            const max = a.max_score || 10;
            const normalized = max > 0 && max !== 10 ? (raw / max) * 10 : raw;
            return acc + normalized;
          }, 0) / completedAttempts.length
        ).toFixed(1)
      : '0.0';

  return (
    <div className="space-y-6 min-w-0">
      {/* Top Asymmetric Bento Header */}
      <div className="grid grid-cols-1 lg:grid-cols-12 gap-4 items-stretch">
        <div className="lg:col-span-8 flex flex-col sm:flex-row items-start sm:items-center justify-between gap-4 bg-surface p-6 rounded-2xl border border-border shadow-[var(--elevation-card)] min-w-0">
          <div className="flex items-center gap-4 min-w-0">
            <img
              src={EDUSENSE_3D_ASSETS.quiz}
              alt="Minh họa 3D Luyện thi & Ngân hàng Đề"
              className="hidden sm:block w-16 h-16 rounded-2xl object-cover border border-primary-border shadow-2xs shrink-0"
            />
            <div className="min-w-0">
              <div className="flex items-center gap-2.5 flex-wrap">
                <h1 className="text-xl sm:text-2xl font-extrabold text-text-primary tracking-tight">
                  Luyện thi &amp; Ngân hàng Đề
                </h1>
                {isLoadingBanks ? (
                  <Skeleton className="h-5 w-16 rounded-full" />
                ) : (
                  <Badge variant="lavender">{banks.length} bộ đề</Badge>
                )}
              </div>
              <p className="text-xs sm:text-sm text-text-secondary mt-1">
                Sinh đề luyện tập theo 2 chế độ độc lập (Tự định nghĩa hoặc Theo Barem hệ thống) và quản lý ngân hàng câu hỏi 3 dạng.
              </p>
            </div>
          </div>
        </div>

        {/* Right 4 Cols: Active Recall Highlight Bento */}
        <div className="lg:col-span-4 rounded-2xl bg-[image:var(--gradient-brand)] p-5 text-on-primary shadow-[var(--elevation-card)] flex items-center justify-between gap-4">
          <div className="space-y-1">
            <span className="text-[10px] font-mono uppercase tracking-wider text-purple-100 font-bold">
              Active Recall &amp; Rubric AI
            </span>
            <p className="text-sm font-extrabold leading-snug">
              Phân tích chi tiết từng câu trả lời &amp; chỉ rõ lỗ hổng kiến thức
            </p>
            <p className="text-[11px] text-purple-100">
              Trắc nghiệm · Câu hỏi ngắn · Tự luận
            </p>
          </div>
          <Award className="w-9 h-9 text-purple-100 shrink-0 opacity-90" strokeWidth={2} aria-hidden="true" />
        </div>
      </div>

      {/* Fallback Banner (soft warning/info — NOT red error) */}
      {fallbackNotice && (
        <div
          role="status"
          className="rounded-2xl bg-warning-container border border-warning-border px-4 py-3 text-xs sm:text-sm text-on-warning-container flex items-start justify-between gap-3"
        >
          <div className="flex items-start gap-2.5">
            <Info className="w-4.5 h-4.5 text-warning shrink-0 mt-0.5" aria-hidden="true" />
            <p className="font-medium leading-relaxed">{fallbackNotice}</p>
          </div>
          <button
            type="button"
            onClick={() => setFallbackNotice(null)}
            className="text-xs font-semibold underline shrink-0 cursor-pointer"
          >
            Ẩn
          </button>
        </div>
      )}

      {/* Stats Bento Overview */}
      <div className="grid grid-cols-1 sm:grid-cols-3 gap-4">
        <Card className="p-5 flex items-center gap-3.5 rounded-2xl">
          <Layers className="w-7 h-7 text-primary-text shrink-0" strokeWidth={2.2} aria-hidden="true" />
          <div>
            <span className="text-[11px] font-bold text-text-secondary uppercase">Số bộ đề</span>
            {isLoadingBanks ? (
              <Skeleton className="h-7 w-12 mt-1 rounded-lg" />
            ) : (
              <p className="text-xl font-extrabold text-text-primary tabular-nums">{banks.length}</p>
            )}
          </div>
        </Card>

        <Card className="p-5 flex items-center gap-3.5 rounded-2xl">
          <CheckCircle2 className="w-7 h-7 text-success shrink-0" strokeWidth={2.2} aria-hidden="true" />
          <div>
            <span className="text-[11px] font-bold text-text-secondary uppercase">Lượt làm bài</span>
            {isLoadingAttempts ? (
              <Skeleton className="h-7 w-12 mt-1 rounded-lg" />
            ) : (
              <p className="text-xl font-extrabold text-text-primary tabular-nums">{totalAttempts}</p>
            )}
          </div>
        </Card>

        <Card className="p-5 flex items-center gap-3.5 rounded-2xl">
          <Award className="w-7 h-7 text-warning shrink-0" strokeWidth={2.2} aria-hidden="true" />
          <div>
            <span className="text-[11px] font-bold text-text-secondary uppercase">Điểm trung bình</span>
            {isLoadingAttempts ? (
              <Skeleton className="h-7 w-20 mt-1 rounded-lg" />
            ) : (
              <p className="text-xl font-extrabold text-text-primary tabular-nums">{avgScore} / 10</p>
            )}
          </div>
        </Card>
      </div>

      {/* 2-MODE QUESTION GENERATOR WORKSPACE */}
      <Card className="rounded-2xl space-y-6">
        {/* Page Header */}
        <div className="flex flex-col md:flex-row md:items-center justify-between gap-4 pb-4 border-b border-border">
          <div>
            <h2 className="text-lg sm:text-xl font-extrabold text-text-primary">
              Sinh bộ đề luyện tập AI
            </h2>
            <p className="text-xs sm:text-sm text-text-secondary mt-0.5">
              Chọn 1 trong 2 chế độ dưới đây để cấu hình đề luyện tập theo nhu cầu hoặc theo barem chuẩn
            </p>
          </div>

          {/* Mode Switcher */}
          <div
            role="tablist"
            aria-label="Chọn chế độ sinh đề"
            className="grid grid-cols-2 gap-2 shrink-0"
          >
            <button
              type="button"
              role="tab"
              aria-selected={generatorMode === 'custom'}
              onClick={() => setGeneratorMode('custom')}
              className={`min-h-[40px] max-sm:min-h-[44px] px-4 py-2 rounded-lg text-xs sm:text-sm font-semibold flex items-center justify-center transition-colors cursor-pointer focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-primary ${
                generatorMode === 'custom'
                  ? 'bg-primary text-on-primary shadow-xs'
                  : 'bg-surface border border-outline text-text-primary hover:bg-surface-container-low'
              }`}
            >
              Tự định nghĩa
            </button>

            <button
              type="button"
              role="tab"
              aria-selected={generatorMode === 'preset'}
              onClick={() => setGeneratorMode('preset')}
              className={`min-h-[40px] max-sm:min-h-[44px] px-4 py-2 rounded-lg text-xs sm:text-sm font-semibold flex items-center justify-center transition-colors cursor-pointer focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-primary ${
                generatorMode === 'preset'
                  ? 'bg-primary text-on-primary shadow-xs'
                  : 'bg-surface border border-outline text-text-primary hover:bg-surface-container-low'
              }`}
            >
              Theo Barem
            </button>
          </div>
        </div>

        {/* MODE 1: CUSTOM 2-COLUMN ASYMMETRIC LAYOUT (65% Left - 35% Right) */}
        {generatorMode === 'custom' && (
          <form
            onSubmit={handleGenerateCustom}
            className="grid grid-cols-1 lg:grid-cols-12 gap-6 items-start"
          >
            {/* Left Column (~65%): Course & Chapters Selection */}
            <div className="lg:col-span-8 space-y-5">
              {/* 1. Select Course */}
              <div className="space-y-2">
                <label
                  htmlFor="custom-course-select"
                  className="flex items-center gap-2 text-sm font-bold text-text-primary"
                >
                  <span className="w-5 h-5 rounded-full bg-primary text-on-primary text-[11px] font-bold inline-flex items-center justify-center shrink-0">
                    1
                  </span>
                  <span>Môn học</span>
                </label>
                <select
                  id="custom-course-select"
                  value={selectedCourseId}
                  onChange={(e) => setSelectedCourseId(e.target.value)}
                  className="w-full min-h-[42px] px-3.5 py-2 rounded-xl bg-surface border border-border text-sm font-medium text-text-primary focus:outline-none focus:ring-2 focus:ring-primary/25 focus:border-primary"
                >
                  <option value="">-- Chọn môn học --</option>
                  {courses.map((c) => (
                    <option key={c.id} value={c.id}>
                      {c.course_code ? `${c.course_code} - ` : ''}{c.name}
                    </option>
                  ))}
                </select>
              </div>

              {/* 2. Select Chapters */}
              <div className="space-y-2.5">
                <div className="flex flex-wrap items-center justify-between gap-2">
                  <div className="flex items-center gap-2 text-sm font-bold text-text-primary">
                    <span className="w-5 h-5 rounded-full bg-primary text-on-primary text-[11px] font-bold inline-flex items-center justify-center shrink-0">
                      2
                    </span>
                    <span>
                      Chọn chương học (Đã chọn {selectedChapterIds.length}/{courseChapters.length} chương)
                    </span>
                  </div>
                  {courseChapters.length > 0 && (
                    <div className="flex items-center gap-2 text-xs">
                      <button
                        type="button"
                        onClick={() => setSelectedChapterIds(courseChapters.map((c) => c.id))}
                        className="font-semibold text-primary-text hover:underline cursor-pointer"
                      >
                        Chọn tất cả
                      </button>
                      <span className="text-text-muted" aria-hidden="true">•</span>
                      <button
                        type="button"
                        onClick={() => setSelectedChapterIds([])}
                        className="font-semibold text-text-secondary hover:text-text-primary hover:underline cursor-pointer"
                      >
                        Bỏ chọn
                      </button>
                    </div>
                  )}
                </div>

                {/* Chapter List Scrollbox */}
                {isLoadingCourseChapters ? (
                  <div className="border border-border rounded-xl p-2.5 space-y-2 bg-surface">
                    <Skeleton className="h-11 rounded-lg" />
                    <Skeleton className="h-11 rounded-lg" />
                    <Skeleton className="h-11 rounded-lg" />
                  </div>
                ) : courseChapters.length === 0 ? (
                  <div className="p-4 rounded-xl border border-dashed border-border-strong bg-surface-container-low/40 flex items-start gap-2.5 text-xs text-text-secondary leading-relaxed">
                    <Info className="w-4 h-4 text-primary-text shrink-0 mt-0.5" aria-hidden="true" />
                    <p>
                      Môn học này chưa có danh sách chương tách sẵn. Hãy tải tài liệu lên và chạy tóm tắt môn học trước khi chọn chương.{' '}
                      {selectedCourseId && (
                        <button
                          type="button"
                          onClick={() => navigate(`/courses/${selectedCourseId}`)}
                          className="font-semibold text-primary-text underline underline-offset-2 hover:opacity-80 cursor-pointer"
                        >
                          Đi tới môn học để tải tài liệu
                        </button>
                      )}
                    </p>
                  </div>
                ) : (
                  <div className="border border-border rounded-xl p-2.5 max-h-[380px] overflow-y-auto space-y-2 bg-surface">
                    {courseChapters.map((chap) => {
                      const checked = selectedChapterIds.includes(chap.id);
                      return (
                        <button
                          key={chap.id}
                          type="button"
                          role="checkbox"
                          aria-checked={checked}
                          onClick={() => handleToggleChapter(chap.id)}
                          className={`w-full min-h-[44px] px-3.5 py-2.5 rounded-xl border flex items-center gap-3 text-left transition-colors cursor-pointer focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-primary ${
                            checked
                              ? 'bg-primary text-on-primary border-primary'
                              : 'bg-surface-container-low/60 border-border text-text-primary hover:bg-surface-container'
                          }`}
                        >
                          {checked ? (
                            <Check
                              className="w-4 h-4 text-on-primary shrink-0"
                              strokeWidth={2.5}
                              aria-hidden="true"
                            />
                          ) : (
                            <span
                              className="w-4 h-4 rounded border border-border-strong bg-surface shrink-0"
                              aria-hidden="true"
                            />
                          )}
                          <span className="text-xs sm:text-sm font-medium truncate">
                            Chương {chap.chapter_index}: {chap.title}
                          </span>
                        </button>
                      );
                    })}
                  </div>
                )}
              </div>
            </div>

            {/* Right Column (~35%): Custom Matrix & Difficulty Card */}
            <div className="lg:col-span-4 rounded-2xl border border-border bg-surface p-5 shadow-[var(--elevation-card)] space-y-4">
              <div className="space-y-1.5">
                <p className="text-[11px] font-bold uppercase tracking-wider text-text-muted">
                  CẤU HÌNH ĐỀ TỰ ĐỊNH NGHĨA
                </p>
                <div className="flex items-baseline gap-2">
                  <span className="text-3xl font-extrabold text-text-primary tabular-nums">
                    {Math.max(0, totalCustomQuestions)}
                  </span>
                  <span className="text-xs font-semibold text-text-secondary">
                    câu · Tự định nghĩa
                  </span>
                </div>
              </div>

              {/* Stacked Bar */}
              <div className="h-2.5 w-full rounded-full overflow-hidden flex bg-surface-container">
                {totalCustomQuestions > 0 && (
                  <>
                    {numMultipleChoice > 0 && (
                      <div
                        className="bg-primary h-full transition-all"
                        style={{
                          width: `${(numMultipleChoice / totalCustomQuestions) * 100}%`,
                        }}
                      />
                    )}
                    {numShortAnswer > 0 && (
                      <div
                        className="bg-emerald-500 h-full transition-all"
                        style={{
                          width: `${(numShortAnswer / totalCustomQuestions) * 100}%`,
                        }}
                      />
                    )}
                    {numEssay > 0 && (
                      <div
                        className="bg-slate-400 h-full transition-all"
                        style={{
                          width: `${(numEssay / totalCustomQuestions) * 100}%`,
                        }}
                      />
                    )}
                  </>
                )}
              </div>

              {/* 3 Numeric Inputs Aligned with Color Dots */}
              <div className="space-y-2.5">
                <div className="flex items-center justify-between gap-3">
                  <label
                    htmlFor="custom-mc-count"
                    className="inline-flex items-center gap-2 text-xs font-semibold text-text-secondary"
                  >
                    <span className="w-2.5 h-2.5 rounded-sm bg-primary shrink-0" />
                    <span>Trắc nghiệm (0–50)</span>
                  </label>
                  <input
                    id="custom-mc-count"
                    type="number"
                    min={0}
                    max={50}
                    value={numMultipleChoice}
                    onChange={(e) => {
                      const val = e.target.value === '' ? 0 : Number(e.target.value);
                      setNumMultipleChoice(Number.isNaN(val) ? 0 : val);
                    }}
                    className="w-20 min-h-[36px] px-2.5 py-1 rounded-lg bg-surface border border-border text-sm font-bold text-right text-text-primary tabular-nums focus:outline-none focus:ring-2 focus:ring-primary/25 focus:border-primary"
                  />
                </div>

                <div className="flex items-center justify-between gap-3">
                  <label
                    htmlFor="custom-sa-count"
                    className="inline-flex items-center gap-2 text-xs font-semibold text-text-secondary"
                  >
                    <span className="w-2.5 h-2.5 rounded-sm bg-emerald-500 shrink-0" />
                    <span>Câu hỏi ngắn (0–20)</span>
                  </label>
                  <input
                    id="custom-sa-count"
                    type="number"
                    min={0}
                    max={20}
                    value={numShortAnswer}
                    onChange={(e) => {
                      const val = e.target.value === '' ? 0 : Number(e.target.value);
                      setNumShortAnswer(Number.isNaN(val) ? 0 : val);
                    }}
                    className="w-20 min-h-[36px] px-2.5 py-1 rounded-lg bg-surface border border-border text-sm font-bold text-right text-text-primary tabular-nums focus:outline-none focus:ring-2 focus:ring-primary/25 focus:border-primary"
                  />
                </div>

                <div className="flex items-center justify-between gap-3">
                  <label
                    htmlFor="custom-essay-count"
                    className="inline-flex items-center gap-2 text-xs font-semibold text-text-secondary"
                  >
                    <span className="w-2.5 h-2.5 rounded-sm bg-slate-400 shrink-0" />
                    <span>Tự luận (0–10)</span>
                  </label>
                  <input
                    id="custom-essay-count"
                    type="number"
                    min={0}
                    max={10}
                    value={numEssay}
                    onChange={(e) => {
                      const val = e.target.value === '' ? 0 : Number(e.target.value);
                      setNumEssay(Number.isNaN(val) ? 0 : val);
                    }}
                    className="w-20 min-h-[36px] px-2.5 py-1 rounded-lg bg-surface border border-border text-sm font-bold text-right text-text-primary tabular-nums focus:outline-none focus:ring-2 focus:ring-primary/25 focus:border-primary"
                  />
                </div>
              </div>

              {(totalCustomQuestions < 1 ||
                numMultipleChoice < 0 ||
                numMultipleChoice > 50 ||
                numShortAnswer < 0 ||
                numShortAnswer > 20 ||
                numEssay < 0 ||
                numEssay > 10) && (
                <p className="text-xs font-medium text-error flex items-center gap-1.5">
                  <AlertCircle className="w-3.5 h-3.5 shrink-0" aria-hidden="true" />
                  <span>
                    {totalCustomQuestions < 1
                      ? 'Tổng số câu hỏi của 3 dạng phải đạt tối thiểu 1 câu.'
                      : 'Số lượng câu hỏi vượt quá giới hạn cho phép (0–50, 0–20, 0–10).'}
                  </span>
                </p>
              )}

              {/* Difficulty & Scope */}
              <div className="border-t border-border pt-3 space-y-2.5">
                <div className="flex items-center justify-between text-xs">
                  <span className="font-bold text-text-primary">Độ khó đề</span>
                  <span className="text-text-muted tabular-nums">
                    Phạm vi: {selectedChapterIds.length}/{courseChapters.length} chương
                  </span>
                </div>
                <div
                  role="radiogroup"
                  aria-label="Chọn độ khó"
                  className="grid grid-cols-3 gap-2"
                >
                  {(
                    [
                      { value: 'easy', label: 'Dễ' },
                      { value: 'medium', label: 'Trung bình' },
                      { value: 'hard', label: 'Khó' },
                    ] as const
                  ).map((opt) => {
                    const active = difficulty === opt.value;
                    return (
                      <button
                        key={opt.value}
                        type="button"
                        role="radio"
                        aria-checked={active}
                        onClick={() => setDifficulty(opt.value)}
                        className={`min-h-[36px] px-2.5 py-1.5 rounded-lg border text-xs font-semibold transition-colors cursor-pointer ${
                          active
                            ? 'bg-primary text-on-primary border-primary'
                            : 'bg-surface text-text-primary border-border hover:bg-surface-container-low'
                        }`}
                      >
                        {opt.label}
                      </button>
                    );
                  })}
                </div>
              </div>

              {/* Generate Button */}
              <Button
                type="submit"
                variant="primary"
                size="md"
                disabled={!isCustomValid}
                isLoading={generateCustomMutation.isPending}
                className="w-full"
              >
                Sinh đề
              </Button>
            </div>
          </form>
        )}

        {/* MODE 2: SYSTEM PRESET MATRIX FLOW */}
        {generatorMode === 'preset' && (
          <form onSubmit={handleGeneratePreset}>
            <div className="grid grid-cols-1 lg:grid-cols-12 gap-6 items-start">
              {/* Left Column (~65%): Course, Exam Structure, Chapter Scope */}
              <div className="lg:col-span-8 space-y-5">
                {/* 1. Course Scope */}
                <div className="space-y-2">
                  <label
                    htmlFor="preset-course-select"
                    className="flex items-center gap-2 text-sm font-bold text-text-primary"
                  >
                    <span className="w-5 h-5 rounded-full bg-primary text-on-primary text-[11px] font-bold inline-flex items-center justify-center shrink-0">
                      1
                    </span>
                    <span>Môn học</span>
                  </label>
                  <select
                    id="preset-course-select"
                    value={selectedCourseId}
                    onChange={(e) => setSelectedCourseId(e.target.value)}
                    className="w-full min-h-[42px] px-3.5 py-2 rounded-xl bg-surface border border-border text-sm font-medium text-text-primary focus:outline-none focus:ring-2 focus:ring-primary/25 focus:border-primary"
                  >
                    <option value="">-- Chọn môn học --</option>
                    {courses.map((c) => (
                      <option key={c.id} value={c.id}>
                        {c.course_code ? `${c.course_code} - ` : ''}
                        {c.name}
                      </option>
                    ))}
                  </select>
                </div>

                {/* 2. System Exam Structure */}
                <div className="space-y-2.5">
                  <div className="flex items-center gap-2 text-sm font-bold text-text-primary">
                    <span className="w-5 h-5 rounded-full bg-primary text-on-primary text-[11px] font-bold inline-flex items-center justify-center shrink-0">
                      2
                    </span>
                    <span>Cấu trúc bài kiểm tra</span>
                  </div>

                  <div
                    role="radiogroup"
                    aria-label="Chọn cấu trúc bài kiểm tra"
                    className="grid grid-cols-1 md:grid-cols-3 gap-3"
                  >
                    {(['chapter_review', 'midterm', 'final'] as const).map((presetKey) => {
                      const cfg = SYSTEM_PRESET_MATRICES[presetKey];
                      const active = preset === presetKey;
                      return (
                        <button
                          key={presetKey}
                          type="button"
                          role="radio"
                          aria-checked={active}
                          onClick={() => {
                            setPreset(presetKey);
                            if (presetKey !== 'chapter_review') {
                              setPresetChapterId('');
                            }
                          }}
                          className={`p-4 rounded-xl border text-left space-y-2 transition-all cursor-pointer focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-primary ${
                            active
                              ? 'bg-primary-container/50 text-text-primary border-primary ring-1 ring-primary'
                              : 'bg-surface text-text-primary border-border hover:border-primary-border'
                          }`}
                        >
                          <div className="flex items-center justify-between gap-2">
                            <span className="text-sm font-bold">{cfg.label}</span>
                            <span
                              className={`px-2 py-0.5 rounded-full text-[11px] font-bold tabular-nums shrink-0 ${
                                active
                                  ? 'bg-primary text-on-primary'
                                  : 'bg-surface-container text-text-secondary'
                              }`}
                            >
                              {cfg.totalQuestions} câu
                            </span>
                          </div>
                          <p className="text-xs text-text-secondary leading-relaxed">
                            {cfg.subtitle}
                          </p>
                        </button>
                      );
                    })}
                  </div>
                </div>

                {/* 3. Chapter Scope */}
                <div className="space-y-2.5">
                  <div className="flex items-center gap-2 text-sm font-bold text-text-primary">
                    <span className="w-5 h-5 rounded-full bg-primary text-on-primary text-[11px] font-bold inline-flex items-center justify-center shrink-0">
                      3
                    </span>
                    <span>Phạm vi chương</span>
                  </div>

                  {!shouldShowMode2ChapterScope(preset) ? (
                    <div className="p-4 rounded-xl border border-dashed border-border-strong bg-surface-container-low/40 flex items-start gap-2.5 text-xs text-text-secondary leading-relaxed">
                      <Info className="w-4 h-4 text-primary-text shrink-0 mt-0.5" aria-hidden="true" />
                      <p>
                        Cấu trúc <strong className="text-text-primary">{activePresetMatrix.label}</strong>{' '}
                        tự động tổng hợp theo barem chuẩn trên phạm vi:{' '}
                        <strong className="text-text-primary">{activePresetMatrix.chapterWeighting}</strong>.
                      </p>
                    </div>
                  ) : courseChapters.length === 0 ? (
                    <div className="p-4 rounded-xl border border-dashed border-border-strong bg-surface-container-low/40 flex items-start gap-2.5 text-xs text-text-secondary leading-relaxed">
                      <Info className="w-4 h-4 text-primary-text shrink-0 mt-0.5" aria-hidden="true" />
                      <p>
                        Môn học chưa có danh sách chương tách sẵn, nên đề sẽ ôn tập trên{' '}
                        <strong className="text-text-primary">toàn bộ tài liệu</strong> của môn.{' '}
                        {selectedCourseId && (
                          <button
                            type="button"
                            onClick={() => navigate(`/courses/${selectedCourseId}`)}
                            className="font-semibold text-primary-text underline underline-offset-2 hover:opacity-80 cursor-pointer"
                          >
                            Tải thêm tài liệu để tách chương
                          </button>
                        )}
                      </p>
                    </div>
                  ) : (
                    <div className="grid grid-cols-1 md:grid-cols-2 gap-2.5 max-h-[260px] overflow-y-auto pr-1">
                      <button
                        type="button"
                        onClick={() => setPresetChapterId('')}
                        className={`min-h-[42px] px-3.5 py-2 rounded-xl border text-left text-xs font-semibold transition-colors cursor-pointer ${
                          presetChapterId === ''
                            ? 'bg-primary text-on-primary border-primary'
                            : 'bg-surface text-text-primary border-border hover:bg-surface-container-low'
                        }`}
                      >
                        Tất cả các chương trọng tâm
                      </button>
                      {courseChapters.map((chap) => {
                        const active = presetChapterId === chap.id;
                        return (
                          <button
                            key={chap.id}
                            type="button"
                            onClick={() => setPresetChapterId(chap.id)}
                            className={`min-h-[42px] px-3.5 py-2 rounded-xl border text-left text-xs font-semibold transition-colors cursor-pointer truncate ${
                              active
                                ? 'bg-primary text-on-primary border-primary'
                                : 'bg-surface text-text-primary border-border hover:bg-surface-container-low'
                            }`}
                          >
                            Chương {chap.chapter_index}: {chap.title}
                          </button>
                        );
                      })}
                    </div>
                  )}
                </div>
              </div>

              {/* Right Column (~35%): Standard Matrix Summary Card */}
              <div className="lg:col-span-4 rounded-2xl border border-border bg-surface p-5 shadow-[var(--elevation-card)] space-y-4">
                <div className="space-y-1.5">
                  <p className="text-[11px] font-bold uppercase tracking-wider text-text-muted">
                    MA TRẬN ĐỀ CHUẨN
                  </p>
                  <div className="flex items-baseline gap-2">
                    <span className="text-3xl font-extrabold text-text-primary tabular-nums">
                      {activePresetMatrix.totalQuestions}
                    </span>
                    <span className="text-xs font-semibold text-text-secondary">
                      câu · {activePresetMatrix.label}
                    </span>
                  </div>
                </div>

                {/* Stacked Bar */}
                {activePresetMatrix.totalQuestions > 0 && (
                  <div className="h-2.5 w-full rounded-full overflow-hidden flex bg-surface-container">
                    {activePresetMatrix.multipleChoice > 0 && (
                      <div
                        className="bg-primary h-full transition-all"
                        style={{
                          width: `${
                            (activePresetMatrix.multipleChoice / activePresetMatrix.totalQuestions) * 100
                          }%`,
                        }}
                      />
                    )}
                    {activePresetMatrix.shortAnswer > 0 && (
                      <div
                        className="bg-emerald-500 h-full transition-all"
                        style={{
                          width: `${
                            (activePresetMatrix.shortAnswer / activePresetMatrix.totalQuestions) * 100
                          }%`,
                        }}
                      />
                    )}
                    {activePresetMatrix.essay > 0 && (
                      <div
                        className="bg-slate-400 h-full transition-all"
                        style={{
                          width: `${
                            (activePresetMatrix.essay / activePresetMatrix.totalQuestions) * 100
                          }%`,
                        }}
                      />
                    )}
                  </div>
                )}

                {/* Question Type Breakdown */}
                <div className="space-y-2 text-xs">
                  <div className="flex items-center justify-between">
                    <span className="inline-flex items-center gap-2 text-text-secondary font-medium">
                      <span className="w-2.5 h-2.5 rounded-sm bg-primary shrink-0" />
                      Trắc nghiệm
                    </span>
                    <span className="font-bold text-text-primary tabular-nums">
                      {activePresetMatrix.multipleChoice}
                    </span>
                  </div>
                  <div className="flex items-center justify-between">
                    <span className="inline-flex items-center gap-2 text-text-secondary font-medium">
                      <span className="w-2.5 h-2.5 rounded-sm bg-emerald-500 shrink-0" />
                      Câu hỏi ngắn
                    </span>
                    <span className="font-bold text-text-primary tabular-nums">
                      {activePresetMatrix.shortAnswer}
                    </span>
                  </div>
                  <div className="flex items-center justify-between">
                    <span className="inline-flex items-center gap-2 text-text-secondary font-medium">
                      <span className="w-2.5 h-2.5 rounded-sm bg-slate-400 shrink-0" />
                      Tự luận
                    </span>
                    <span className="font-bold text-text-primary tabular-nums">
                      {activePresetMatrix.essay}
                    </span>
                  </div>
                </div>

                {/* Difficulty & Scope Metadata */}
                <div className="border-t border-border pt-3 space-y-1.5 text-xs text-text-secondary leading-relaxed">
                  <p>
                    <strong className="text-text-primary">Độ khó:</strong>{' '}
                    {activePresetMatrix.difficultySummary}
                  </p>
                  <p>
                    <strong className="text-text-primary">Phạm vi:</strong>{' '}
                    {activePresetMatrix.chapterWeighting}
                  </p>
                </div>

                {/* Submit Button */}
                <Button
                  type="submit"
                  variant="primary"
                  size="md"
                  disabled={!selectedCourseId}
                  isLoading={generateCourseMutation.isPending}
                  className="w-full"
                >
                  Sinh đề theo Barem
                </Button>
              </div>
            </div>
          </form>
        )}
      </Card>

      {/* Loading Skeletons */}
      {isLoadingBanks && (
        <div className="grid grid-cols-1 md:grid-cols-2 gap-6">
          <Skeleton className="h-44 rounded-2xl" />
          <Skeleton className="h-44 rounded-2xl" />
        </div>
      )}

      {/* Error State */}
      {isBanksError && !isLoadingBanks && (
        <Card className="p-8 text-center space-y-3 rounded-2xl border-error-border">
          <p className="text-sm font-semibold text-error">
            Không thể tải danh sách bộ đề luyện tập từ máy chủ.
          </p>
          <Button variant="outline" size="md" onClick={() => refetchBanks()}>
            Thử tải lại
          </Button>
        </Card>
      )}

      {/* Danh sách bộ đề của bạn */}
      {!isLoadingBanks && !isBanksError && (() => {
        const courseNameById = new Map(courses.map((c) => [c.id, c.name]));
        const getBankCategory = (bank: PracticeQuestionBankDTO) => {
          if (bank.preset_type === 'chapter_review') return 'chapter_review';
          if (bank.preset_type === 'midterm') return 'midterm';
          if (bank.preset_type === 'final' && bank.bank_type !== 'consolidated') return 'final';
          return 'custom';
        };
        const counts = {
          all: banks.length,
          chapter_review: banks.filter((b) => getBankCategory(b) === 'chapter_review').length,
          midterm: banks.filter((b) => getBankCategory(b) === 'midterm').length,
          final: banks.filter((b) => getBankCategory(b) === 'final').length,
          custom: banks.filter((b) => getBankCategory(b) === 'custom').length,
        };
        const filteredBanks =
          bankFilter === 'all'
            ? banks
            : banks.filter((b) => getBankCategory(b) === bankFilter);

        const filterPills: Array<{
          key: 'all' | 'chapter_review' | 'midterm' | 'final' | 'custom';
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

        return (
          <div className="space-y-4">
            <div className="flex flex-col sm:flex-row sm:items-center sm:justify-between gap-3">
              <h2 className="text-base sm:text-lg font-extrabold text-text-primary">
                Bộ đề của bạn
              </h2>

              <div className="flex flex-wrap items-center gap-2">
                {filterPills
                  .filter((p) => !p.hideIfZero || p.count > 0)
                  .map((pill) => {
                    const active = bankFilter === pill.key;
                    return (
                      <button
                        key={pill.key}
                        type="button"
                        onClick={() => setBankFilter(pill.key)}
                        className={`px-3.5 py-1.5 rounded-full text-xs font-bold inline-flex items-center gap-1.5 transition-colors cursor-pointer ${
                          active
                            ? 'bg-primary text-on-primary shadow-sm'
                            : 'bg-surface border border-border text-text-secondary hover:bg-surface-container-low hover:text-text-primary'
                        }`}
                      >
                        <span>{pill.label}</span>
                        <span className="tabular-nums opacity-90">{pill.count}</span>
                      </button>
                    );
                  })}
              </div>
            </div>

            {filteredBanks.length > 0 ? (
              <div className="bg-surface rounded-2xl border border-border overflow-hidden divide-y divide-border shadow-[var(--elevation-card)]">
                {filteredBanks.map((bank) => {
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
                    (bank.course_id ? courseNameById.get(bank.course_id) : undefined) ||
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

                  const unlock = getExamUnlockStatus(
                    bank,
                    banks,
                    getCompletedBankIds(attempts)
                  );

                  return (
                    <div
                      key={bank.id}
                      className={`flex flex-col md:flex-row md:items-center gap-3 md:gap-4 px-5 py-3.5 transition-colors min-w-0 ${
                        qCount === 0
                          ? 'bg-error-container/25 hover:bg-error-container/35'
                          : unlock.isLocked
                            ? 'bg-surface-container-low/30 opacity-85'
                            : 'hover:bg-surface-container-low/60'
                      }`}
                    >
                      {/* Badge */}
                      <div className="md:w-[116px] shrink-0">
                        <span
                          className={`inline-flex items-center justify-center px-3 py-1 rounded-lg text-[11px] font-bold whitespace-nowrap ${badgeMeta.cls}`}
                        >
                          {badgeMeta.label}
                        </span>
                      </div>

                      {/* Title & Course Name */}
                      <div className="flex-1 min-w-0">
                        <div className="flex items-center gap-1.5 min-w-0">
                          {unlock.isLocked && (
                            <Lock className="w-3.5 h-3.5 text-warning shrink-0" aria-hidden="true" />
                          )}
                          <p className="text-sm font-bold text-text-primary truncate">
                            {(category === 'chapter_review' || bank.bank_type === 'chapter') &&
                            bank.chapter_index
                              ? `Chương ${bank.chapter_index}`
                              : bank.name}
                          </p>
                        </div>
                        <p className="text-xs text-text-secondary truncate mt-0.5">{courseTitle}</p>
                        {unlock.isLocked && unlock.lockReason && (
                          <p className="text-[11px] text-warning truncate mt-0.5">
                            {unlock.lockReason}
                          </p>
                        )}
                      </div>

                      {/* Question Count */}
                      <div className="md:w-16 shrink-0">
                        <span
                          className={`text-xs font-extrabold tabular-nums whitespace-nowrap ${
                            qCount === 0 ? 'text-error' : 'text-text-primary'
                          }`}
                        >
                          {qCount} câu
                        </span>
                      </div>

                      {/* Breakdown or Warning */}
                      <div className="md:w-56 shrink-0 min-w-0">
                        <p
                          className={`text-xs truncate ${
                            qCount === 0 ? 'text-error font-medium' : 'text-text-secondary'
                          }`}
                        >
                          {qCount === 0 ? 'Chưa có câu hỏi, cần sinh lại' : breakdownText}
                        </p>
                      </div>

                      {/* Action Button */}
                      <div className="shrink-0 flex md:justify-end">
                        {qCount === 0 ? (
                          <Button
                            type="button"
                            variant="outline"
                            size="sm"
                            onClick={() => {
                              setRegeneratingBankId(bank.id);
                              if (bank.course_id) setSelectedCourseId(bank.course_id);
                              if (
                                category === 'chapter_review' ||
                                category === 'midterm' ||
                                category === 'final'
                              ) {
                                setGeneratorMode('preset');
                                setPreset(category);
                              } else {
                                setGeneratorMode('custom');
                              }
                              window.scrollTo({ top: 0, behavior: 'smooth' });
                            }}
                            className="min-w-[96px]"
                          >
                            Sinh lại
                          </Button>
                        ) : (
                          <Button
                            type="button"
                            variant={unlock.isLocked ? 'ghost' : 'primary'}
                            size="sm"
                            disabled={unlock.isLocked}
                            title={unlock.lockReason || undefined}
                            leftIcon={unlock.isLocked ? <Lock className="w-3.5 h-3.5" /> : undefined}
                            isLoading={startAttemptMutation.isPending}
                            onClick={() => handleStartPractice(bank.id)}
                            className="min-w-[96px]"
                          >
                            {unlock.isLocked ? 'Khóa' : 'Làm bài'}
                          </Button>
                        )}
                      </div>
                    </div>
                  );
                })}
              </div>
            ) : (
              <Card className="p-8 text-center space-y-3 rounded-2xl">
                <img
                  src={EDUSENSE_3D_ASSETS.quiz}
                  alt="Chưa có bộ đề nào"
                  className="w-20 h-20 rounded-2xl object-cover mx-auto border border-primary-border"
                />
                <p className="text-sm font-bold text-text-primary">
                  {banks.length === 0
                    ? 'Chưa có bộ đề nào'
                    : 'Không có bộ đề nào thuộc nhóm đã chọn'}
                </p>
                <p className="text-xs text-text-secondary">
                  {banks.length === 0
                    ? 'Hãy dùng trình sinh đề phía trên để tạo bộ đề luyện tập đầu tiên cho môn học của bạn.'
                    : 'Hãy chọn tab khác hoặc sinh thêm bộ đề mới ở phía trên.'}
                </p>
              </Card>
            )}
          </div>
        );
      })()}

      {/* Modal xem đề vừa tạo kèm nút Làm bài */}
      <Modal
        isOpen={Boolean(createdBank)}
        onClose={() => setCreatedBank(null)}
        title="Đề thi đã sẵn sàng"
      >
        {createdBank && (
          <div className="space-y-4">
            {createdBank.is_fallback && (
              <div
                role="status"
                className="rounded-xl bg-warning-container border border-warning-border p-3 text-xs text-on-warning-container flex items-start gap-2"
              >
                <Info className="w-4 h-4 text-warning shrink-0 mt-0.5" aria-hidden="true" />
                <p className="leading-relaxed font-medium">
                  {createdBank.fallback_message ||
                    'Hệ thống AI đang chạm hạn mức xử lý. Đề luyện tập đã được tổng hợp tự động từ Ngân hàng câu hỏi của môn học.'}
                </p>
              </div>
            )}

            <div className="p-4 rounded-xl bg-primary-container/60 border border-primary-border space-y-2">
              <Badge variant={createdBank.is_fallback ? 'warning' : 'lavender'}>
                {createdBank.is_fallback ? 'Tổng hợp từ Ngân hàng đề' : 'Bộ đề AI mới'}
              </Badge>
              <h3 className="text-base font-extrabold text-text-primary">{createdBank.name}</h3>
              <p className="text-xs text-text-secondary">{createdBank.description}</p>
              <div className="pt-2 text-xs font-bold text-on-primary-container tabular-nums">
                Tổng số câu hỏi: {createdBank.questions?.length || 0} câu
              </div>
            </div>

            <div className="flex justify-end gap-2 pt-2">
              <Button variant="outline" size="md" onClick={() => setCreatedBank(null)}>
                Để sau
              </Button>
              <Button
                variant="primary"
                size="md"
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
