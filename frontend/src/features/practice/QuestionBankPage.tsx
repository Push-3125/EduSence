import React, { useEffect, useMemo, useState } from 'react';
import { useNavigate } from 'react-router-dom';
import {
  Check,
  Search,
  Sparkles,
  ChevronLeft,
  ChevronRight,
  Trash2,
} from 'lucide-react';
import { Card } from '../../components/ui/Card';
import { Button } from '../../components/ui/Button';
import { Skeleton } from '../../components/ui/Skeleton';
import { AIMarkdown } from '../../components/ui/AIMarkdown';
import { useUIStore } from '../../stores/ui';
import {
  useCourses,
  useCourseChapters,
  usePersonalQuestionBank,
  useSoftDeletePersonalQuestion,
  useCreateQuizFromPersonalBank,
} from './hooks';
import type {
  DifficultyLevel,
  PersonalQuestionBankItemDTO,
  QuestionType,
} from '../../types';

const PAGE_LIMIT = 10;

function formatTypeLabel(qType: string): string {
  switch (qType) {
    case 'multiple_choice':
      return 'Trắc nghiệm';
    case 'short_answer':
      return 'Câu hỏi ngắn';
    case 'essay':
      return 'Tự luận';
    default:
      return qType;
  }
}

function getDifficultyDotClass(diff: string): string {
  switch (diff) {
    case 'easy':
      return 'bg-success';
    case 'hard':
      return 'bg-error';
    default:
      return 'bg-warning';
  }
}

function getDifficultyTitle(diff: string): string {
  switch (diff) {
    case 'easy':
      return 'Dễ';
    case 'hard':
      return 'Khó';
    default:
      return 'Trung bình';
  }
}

function normalizeOptions(options: unknown[] | null | undefined): string[] {
  if (!Array.isArray(options)) return [];
  return options.map((opt) => {
    if (typeof opt === 'string') return opt;
    if (opt && typeof opt === 'object') {
      const rec = opt as Record<string, unknown>;
      return String(rec.text ?? rec.label ?? rec.value ?? JSON.stringify(opt));
    }
    return String(opt ?? '');
  });
}

function isOptionCorrect(
  optionText: string,
  index: number,
  correctAnswer: string | null | undefined
): boolean {
  if (!correctAnswer) return false;
  const normalizedCorrect = correctAnswer.trim().toLowerCase();
  const letter = String.fromCharCode(65 + index).toLowerCase();
  const normalizedOption = optionText.trim().toLowerCase();
  if (normalizedCorrect === letter) return true;
  if (normalizedCorrect === normalizedOption) return true;
  if (normalizedOption.startsWith(`${letter}.`) || normalizedOption.startsWith(`${letter})`)) {
    const stripped = normalizedOption.slice(2).trim();
    if (stripped === normalizedCorrect) return true;
  }
  return false;
}

function buildSelectionSummary(
  selectedIds: string[],
  knownItemsMap: Map<string, PersonalQuestionBankItemDTO>
): string {
  if (selectedIds.length === 0) return '';
  let mc = 0;
  let sa = 0;
  let essay = 0;
  for (const id of selectedIds) {
    const item = knownItemsMap.get(id);
    if (!item) continue;
    if (item.question_type === 'multiple_choice') mc += 1;
    else if (item.question_type === 'short_answer') sa += 1;
    else if (item.question_type === 'essay') essay += 1;
  }
  const totalKnown = mc + sa + essay;
  if (totalKnown === selectedIds.length) {
    if (mc === totalKnown) return `cả ${mc} là trắc nghiệm`;
    if (sa === totalKnown) return `cả ${sa} là câu hỏi ngắn`;
    if (essay === totalKnown) return `cả ${essay} là tự luận`;
  }
  const parts: string[] = [];
  if (mc > 0) parts.push(`${mc} Trắc nghiệm`);
  if (sa > 0) parts.push(`${sa} Câu hỏi ngắn`);
  if (essay > 0) parts.push(`${essay} Tự luận`);
  return parts.join(', ') || 'đã sẵn sàng tạo đề';
}

export const QuestionBankPage: React.FC = () => {
  const navigate = useNavigate();
  const { addToast } = useUIStore();

  // Filter & pagination state
  const [questionType, setQuestionType] = useState<QuestionType | ''>('');
  const [searchInput, setSearchInput] = useState<string>('');
  const [debouncedQuery, setDebouncedQuery] = useState<string>('');
  const [courseId, setCourseId] = useState<string>('');
  const [chapterId, setChapterId] = useState<string>('');
  const [difficulty, setDifficulty] = useState<DifficultyLevel | ''>('');
  const [page, setPage] = useState<number>(1);

  // Selection & Preview state
  const [selectedIds, setSelectedIds] = useState<string[]>([]);
  const [knownItemsMap, setKnownItemsMap] = useState<Map<string, PersonalQuestionBankItemDTO>>(
    () => new Map()
  );
  const [activeId, setActiveId] = useState<string | null>(null);
  const [showAnswer, setShowAnswer] = useState<boolean>(true);

  useEffect(() => {
    const timer = window.setTimeout(() => {
      setDebouncedQuery(searchInput.trim());
      setPage(1);
    }, 250);
    return () => window.clearTimeout(timer);
  }, [searchInput]);

  // Courses & chapters
  const { data: coursesData } = useCourses();
  const courses = coursesData?.items || [];

  const { data: chaptersData } = useCourseChapters(courseId || undefined);
  const chapters = chaptersData?.items || [];

  const { data: bankData, isLoading, isError, refetch } = usePersonalQuestionBank({
    course_id: courseId || undefined,
    chapter_id: chapterId || undefined,
    question_type: (questionType || undefined) as QuestionType | undefined,
    difficulty: (difficulty || undefined) as DifficultyLevel | undefined,
    q: debouncedQuery || undefined,
    page,
    limit: PAGE_LIMIT,
  });

  const items = bankData?.items || [];
  const total = bankData?.total ?? 0;
  const counts = bankData?.counts_by_type || {
    all: total,
    multiple_choice: 0,
    short_answer: 0,
    essay: 0,
  };
  const totalPages = Math.max(1, Math.ceil(total / PAGE_LIMIT));

  // Keep a cache of seen items so selection summary remains accurate across pages
  useEffect(() => {
    if (items.length === 0) return;
    setKnownItemsMap((prev) => {
      const next = new Map(prev);
      for (const item of items) {
        next.set(item.id, item);
      }
      return next;
    });
  }, [items]);

  // Keep activeId valid
  useEffect(() => {
    if (items.length === 0) {
      setActiveId(null);
      return;
    }
    if (!activeId || !items.some((i) => i.id === activeId)) {
      setActiveId(items[0].id);
    }
  }, [items, activeId]);

  const activeIndex = useMemo(
    () => items.findIndex((i) => i.id === activeId),
    [items, activeId]
  );
  const activeQuestion = activeIndex >= 0 ? items[activeIndex] : items[0] || null;

  const softDeleteMutation = useSoftDeletePersonalQuestion();
  const createQuizMutation = useCreateQuizFromPersonalBank();

  const isAllPageSelected =
    items.length > 0 && items.every((item) => selectedIds.includes(item.id));

  const toggleSelectPage = () => {
    const pageIds = items.map((i) => i.id);
    if (isAllPageSelected) {
      setSelectedIds((prev) => prev.filter((id) => !pageIds.includes(id)));
    } else {
      setSelectedIds((prev) => Array.from(new Set([...prev, ...pageIds])));
    }
  };

  const toggleSelectOne = (id: string) => {
    setSelectedIds((prev) =>
      prev.includes(id) ? prev.filter((x) => x !== id) : [...prev, id]
    );
  };

  const handleSoftDelete = async (questionId: string) => {
    try {
      await softDeleteMutation.mutateAsync(questionId);
      setSelectedIds((prev) => prev.filter((id) => id !== questionId));
      addToast({
        title: 'Đã xóa khỏi ngân hàng của bạn',
        description: 'Câu hỏi đã được ẩn khỏi danh sách cá nhân.',
        variant: 'success',
      });
    } catch (err) {
      addToast({
        title: 'Không thể xóa câu hỏi',
        description: err instanceof Error ? err.message : 'Vui lòng thử lại sau.',
        variant: 'error',
      });
    }
  };

  const handleCreateQuiz = async () => {
    if (selectedIds.length === 0) return;
    try {
      const result = await createQuizMutation.mutateAsync({
        question_ids: selectedIds,
      });
      addToast({
        title: 'Đã tạo đề luyện tập',
        description: `Khởi tạo thành công đề từ ${selectedIds.length} câu hỏi đã chọn.`,
        variant: 'success',
      });
      navigate(`/practice/${result.bank.id}/attempt?attempt_id=${result.attempt_id}`);
    } catch (err) {
      addToast({
        title: 'Không thể tạo đề',
        description: err instanceof Error ? err.message : 'Vui lòng thử lại sau.',
        variant: 'error',
      });
    }
  };

  const startNum = total === 0 ? 0 : (page - 1) * PAGE_LIMIT + 1;
  const endNum = Math.min(total, page * PAGE_LIMIT);
  const selectionSummary = useMemo(
    () => buildSelectionSummary(selectedIds, knownItemsMap),
    [selectedIds, knownItemsMap]
  );

  const tabs: Array<{ key: QuestionType | ''; label: string; count: number }> = [
    { key: '', label: 'Tất cả', count: counts.all ?? total },
    { key: 'multiple_choice', label: 'Trắc nghiệm', count: counts.multiple_choice ?? 0 },
    { key: 'short_answer', label: 'Câu hỏi ngắn', count: counts.short_answer ?? 0 },
    { key: 'essay', label: 'Tự luận', count: counts.essay ?? 0 },
  ];

  const activeOptions = activeQuestion ? normalizeOptions(activeQuestion.options) : [];

  return (
    <div className="space-y-5 pb-24">
      {/* Header */}
      <div className="flex flex-col sm:flex-row sm:items-center sm:justify-between gap-3">
        <div>
          <h1 className="text-2xl font-extrabold text-text-primary tracking-tight">
            Ngân hàng câu hỏi
          </h1>
          <p className="text-xs sm:text-sm text-text-secondary mt-0.5">
            Danh sách câu hỏi bạn đã khởi tạo trong quá trình học tập và luyện đề.
          </p>
        </div>

        <Button
          variant="outline"
          size="md"
          leftIcon={<Sparkles className="w-4 h-4 text-primary-text" />}
          onClick={() => navigate('/practice')}
          className="shrink-0 bg-surface"
        >
          Sinh thêm câu hỏi bằng AI
        </Button>
      </div>

      {/* 4 Underline Tabs */}
      <div className="border-b border-border flex items-center gap-6 overflow-x-auto">
        {tabs.map((tab) => {
          const isActive = questionType === tab.key;
          return (
            <button
              key={tab.key || 'all'}
              type="button"
              onClick={() => {
                setQuestionType(tab.key);
                setPage(1);
              }}
              className={`pb-2.5 text-xs sm:text-sm font-bold inline-flex items-center gap-2 border-b-2 transition-colors whitespace-nowrap cursor-pointer ${
                isActive
                  ? 'border-primary text-primary-text'
                  : 'border-transparent text-text-secondary hover:text-text-primary'
              }`}
            >
              <span>{tab.label}</span>
              <span
                className={`px-2 py-0.5 rounded-full text-[11px] font-bold tabular-nums ${
                  isActive
                    ? 'bg-primary-container text-primary-text'
                    : 'bg-surface-container text-text-secondary'
                }`}
              >
                {tab.count}
              </span>
            </button>
          );
        })}
      </div>

      {/* 4-column Filter Bar */}
      <div className="grid grid-cols-1 md:grid-cols-12 gap-3">
        <div className="md:col-span-4 relative">
          <Search
            className="w-4 h-4 text-text-muted absolute left-3.5 top-1/2 -translate-y-1/2 pointer-events-none"
            aria-hidden="true"
          />
          <input
            type="text"
            value={searchInput}
            onChange={(e) => setSearchInput(e.target.value)}
            placeholder="Tìm nội dung câu hỏi..."
            className="w-full pl-9 pr-3.5 py-2.5 rounded-xl border border-border bg-surface text-xs font-medium text-text-primary placeholder:text-text-muted focus:outline-none focus:ring-2 focus:ring-primary/20 focus:border-primary"
          />
        </div>

        <div className="md:col-span-3">
          <select
            value={courseId}
            onChange={(e) => {
              setCourseId(e.target.value);
              setChapterId('');
              setPage(1);
            }}
            aria-label="Lọc theo môn học"
            className="w-full px-3.5 py-2.5 rounded-xl border border-border bg-surface text-xs font-medium text-text-primary focus:outline-none focus:ring-2 focus:ring-primary/20 focus:border-primary"
          >
            <option value="">Môn: Tất cả môn học</option>
            {courses.map((c) => (
              <option key={c.id} value={c.id}>
                Môn: {c.name}
              </option>
            ))}
          </select>
        </div>

        <div className="md:col-span-3">
          <select
            value={chapterId}
            disabled={!courseId}
            onChange={(e) => {
              setChapterId(e.target.value);
              setPage(1);
            }}
            aria-label="Lọc theo chương học"
            className="w-full px-3.5 py-2.5 rounded-xl border border-border bg-surface text-xs font-medium text-text-primary disabled:bg-surface-container-low disabled:text-text-muted disabled:cursor-not-allowed focus:outline-none focus:ring-2 focus:ring-primary/20 focus:border-primary"
          >
            {!courseId ? (
              <option value="">Chương: chọn môn trước</option>
            ) : (
              <>
                <option value="">Chương: Tất cả chương</option>
                {chapters.map((ch, idx) => (
                  <option key={ch.id} value={ch.id}>
                    Chương {ch.chapter_index || idx + 1}: {ch.title}
                  </option>
                ))}
              </>
            )}
          </select>
        </div>

        <div className="md:col-span-2">
          <select
            value={difficulty}
            onChange={(e) => {
              setDifficulty((e.target.value as DifficultyLevel | '') || '');
              setPage(1);
            }}
            aria-label="Lọc theo độ khó"
            className="w-full px-3.5 py-2.5 rounded-xl border border-border bg-surface text-xs font-medium text-text-primary focus:outline-none focus:ring-2 focus:ring-primary/20 focus:border-primary"
          >
            <option value="">Độ khó: Tất cả</option>
            <option value="easy">Độ khó: Dễ</option>
            <option value="medium">Độ khó: Trung bình</option>
            <option value="hard">Độ khó: Khó</option>
          </select>
        </div>
      </div>

      {/* Main Content */}
      {isLoading ? (
        <div className="grid grid-cols-1 lg:grid-cols-12 gap-6">
          <div className="lg:col-span-8 space-y-3">
            <Skeleton className="h-20 rounded-xl" />
            <Skeleton className="h-20 rounded-xl" />
            <Skeleton className="h-20 rounded-xl" />
          </div>
          <div className="lg:col-span-4">
            <Skeleton className="h-96 rounded-2xl" />
          </div>
        </div>
      ) : isError ? (
        <Card className="p-8 text-center space-y-3 rounded-2xl border-error-border">
          <p className="text-sm font-semibold text-error">
            Không thể tải Ngân hàng câu hỏi. Vui lòng thử lại.
          </p>
          <Button variant="outline" onClick={() => refetch()}>
            Thử lại
          </Button>
        </Card>
      ) : items.length === 0 ? (
        <Card className="p-10 text-center space-y-3 rounded-2xl">
          <p className="text-sm font-bold text-text-primary">
            Chưa có câu hỏi nào phù hợp với bộ lọc
          </p>
          <p className="text-xs text-text-secondary max-w-md mx-auto">
            Hãy vào trang Sinh bộ đề luyện tập để tạo câu hỏi mới hoặc xóa bộ lọc hiện tại.
          </p>
          <Button variant="primary" onClick={() => navigate('/practice')}>
            Sinh thêm câu hỏi bằng AI
          </Button>
        </Card>
      ) : (
        <div className="grid grid-cols-1 lg:grid-cols-12 gap-6 items-start">
          {/* Left Column (8 cols): Select all + Legend + List + Pagination */}
          <div className="lg:col-span-8 space-y-3">
            {/* Top Utility Row */}
            <div className="flex flex-wrap items-center justify-between gap-2 px-1 text-xs text-text-secondary">
              <button
                type="button"
                onClick={toggleSelectPage}
                className="inline-flex items-center gap-2 font-medium text-text-primary cursor-pointer"
              >
                <span
                  className={`w-4 h-4 rounded border flex items-center justify-center transition-colors ${
                    isAllPageSelected
                      ? 'bg-primary border-primary text-white'
                      : 'bg-surface border-border-strong'
                  }`}
                >
                  {isAllPageSelected && <Check className="w-3 h-3" strokeWidth={3} />}
                </span>
                <span>Chọn tất cả trang này</span>
              </button>

              <div className="flex flex-wrap items-center gap-3 text-[11px]">
                <span className="inline-flex items-center gap-1">
                  <span className="w-2 h-2 rounded-full bg-error" />
                  Khó
                </span>
                <span className="inline-flex items-center gap-1">
                  <span className="w-2 h-2 rounded-full bg-warning" />
                  Trung bình
                </span>
                <span className="inline-flex items-center gap-1">
                  <span className="w-2 h-2 rounded-full bg-success" />
                  Dễ
                </span>
                <span className="text-text-muted">·</span>
                <span className="font-semibold text-text-secondary tabular-nums">
                  Hiển thị {startNum}-{endNum} / {total} câu hỏi
                </span>
              </div>
            </div>

            {/* Question List */}
            <div className="space-y-2.5">
              {items.map((item) => {
                const isSelected = selectedIds.includes(item.id);
                const isActive = activeQuestion?.id === item.id;
                return (
                  <div
                    key={item.id}
                    onClick={() => setActiveId(item.id)}
                    role="button"
                    tabIndex={0}
                    onKeyDown={(e) => {
                      if (e.key === 'Enter' || e.key === ' ') {
                        e.preventDefault();
                        setActiveId(item.id);
                      }
                    }}
                    className={`rounded-xl border px-4 py-3.5 transition-all cursor-pointer flex items-start justify-between gap-3 ${
                      isSelected
                        ? 'bg-primary-container/45 border-primary-border'
                        : 'bg-surface border-border hover:border-primary-border/80'
                    } ${isActive ? 'ring-1 ring-primary border-primary' : ''}`}
                  >
                    <div className="flex items-start gap-3 min-w-0 flex-1">
                      <button
                        type="button"
                        onClick={(e) => {
                          e.stopPropagation();
                          toggleSelectOne(item.id);
                        }}
                        aria-label={`Chọn câu hỏi ${item.id}`}
                        className={`mt-0.5 w-4.5 h-4.5 rounded border shrink-0 flex items-center justify-center transition-colors cursor-pointer ${
                          isSelected
                            ? 'bg-primary border-primary text-white'
                            : 'bg-surface border-border-strong hover:border-primary'
                        }`}
                      >
                        {isSelected && <Check className="w-3 h-3" strokeWidth={3} />}
                      </button>

                      <div className="min-w-0 space-y-2">
                        <p className="text-xs sm:text-[13px] font-semibold text-text-primary leading-snug line-clamp-2">
                          {item.content}
                        </p>
                        <div className="flex flex-wrap items-center gap-1.5">
                          <span className="px-2 py-0.5 rounded-md bg-surface-container text-[11px] font-medium text-text-secondary">
                            {item.chapter_index
                              ? `Chương ${item.chapter_index}`
                              : item.chapter_name || 'Chưa gán chương'}
                          </span>
                          <span className="px-2 py-0.5 rounded-md bg-surface-container text-[11px] font-medium text-text-secondary">
                            {formatTypeLabel(item.question_type)}
                          </span>
                        </div>
                      </div>
                    </div>

                    <span
                      title={`Độ khó: ${getDifficultyTitle(item.difficulty)}`}
                      className={`w-2.5 h-2.5 rounded-full shrink-0 mt-1.5 ${getDifficultyDotClass(
                        item.difficulty
                      )}`}
                    />
                  </div>
                );
              })}
            </div>

            {/* Pagination */}
            <div className="flex items-center justify-center gap-1.5 pt-2">
              <button
                type="button"
                disabled={page <= 1}
                onClick={() => setPage((p) => Math.max(1, p - 1))}
                aria-label="Trang trước"
                className="w-8 h-8 rounded-lg border border-border bg-surface text-text-secondary flex items-center justify-center disabled:opacity-40 cursor-pointer disabled:cursor-not-allowed hover:bg-surface-container-low"
              >
                <ChevronLeft className="w-4 h-4" />
              </button>

              {Array.from({ length: totalPages }, (_, idx) => idx + 1)
                .filter((p) => p === 1 || p === totalPages || Math.abs(p - page) <= 1)
                .map((p, idx, arr) => {
                  const prevPage = arr[idx - 1];
                  const showEllipsis = prevPage && p - prevPage > 1;
                  return (
                    <React.Fragment key={p}>
                      {showEllipsis && (
                        <span className="px-1.5 text-xs text-text-muted">...</span>
                      )}
                      <button
                        type="button"
                        onClick={() => setPage(p)}
                        className={`w-8 h-8 rounded-lg text-xs font-bold transition-colors cursor-pointer ${
                          p === page
                            ? 'bg-primary text-white shadow-sm'
                            : 'border border-border bg-surface text-text-secondary hover:bg-surface-container-low'
                        }`}
                      >
                        {p}
                      </button>
                    </React.Fragment>
                  );
                })}

              <button
                type="button"
                disabled={page >= totalPages}
                onClick={() => setPage((p) => Math.min(totalPages, p + 1))}
                aria-label="Trang sau"
                className="w-8 h-8 rounded-lg border border-border bg-surface text-text-secondary flex items-center justify-center disabled:opacity-40 cursor-pointer disabled:cursor-not-allowed hover:bg-surface-container-low"
              >
                <ChevronRight className="w-4 h-4" />
              </button>
            </div>
          </div>

          {/* Right Column (4 cols): Question Preview */}
          <div className="lg:col-span-4 lg:sticky lg:top-20">
            {activeQuestion && (
              <Card className="p-5 rounded-2xl border border-border space-y-4">
                <div className="space-y-2.5">
                  <p className="text-[11px] font-bold uppercase tracking-wider text-text-muted">
                    XEM TRƯỚC CÂU ĐANG CHỌN
                  </p>

                  <div className="flex flex-wrap items-center gap-1.5">
                    {activeQuestion.course_name && (
                      <span className="px-2 py-0.5 rounded-md bg-primary-container/60 text-[11px] font-semibold text-primary-text">
                        {activeQuestion.course_name}
                      </span>
                    )}
                    <span className="px-2 py-0.5 rounded-md bg-surface-container text-[11px] font-medium text-text-secondary">
                      {activeQuestion.chapter_index
                        ? `Chương ${activeQuestion.chapter_index}`
                        : activeQuestion.chapter_name || 'Chưa gán chương'}
                    </span>
                    <span className="px-2 py-0.5 rounded-md bg-surface-container text-[11px] font-medium text-text-secondary">
                      {formatTypeLabel(activeQuestion.question_type)}
                    </span>
                    <span
                      title={`Độ khó: ${getDifficultyTitle(activeQuestion.difficulty)}`}
                      className={`w-2.5 h-2.5 rounded-full ml-0.5 ${getDifficultyDotClass(
                        activeQuestion.difficulty
                      )}`}
                    />
                  </div>
                </div>

                {/* Full Question Content */}
                <div className="text-sm font-bold text-text-primary leading-relaxed">
                  <AIMarkdown content={activeQuestion.content} />
                </div>

                {/* Multiple-choice Options */}
                {activeOptions.length > 0 && (
                  <div className="space-y-2">
                    {activeOptions.map((opt, idx) => {
                      const letter = String.fromCharCode(65 + idx);
                      const isCorrect =
                        showAnswer &&
                        isOptionCorrect(opt, idx, activeQuestion.correct_answer);
                      const cleanOpt = opt.replace(/^[A-Da-d][.)]\s*/, '');
                      return (
                        <div
                          key={idx}
                          className={`rounded-xl border px-3 py-2.5 text-xs flex items-start gap-2.5 transition-colors ${
                            isCorrect
                              ? 'border-success bg-success-container/60 text-text-primary font-semibold'
                              : 'border-border bg-surface text-text-secondary'
                          }`}
                        >
                          <span
                            className={`w-5 h-5 rounded-md shrink-0 flex items-center justify-center text-[11px] font-bold ${
                              isCorrect
                                ? 'bg-success text-white'
                                : 'bg-surface-container text-text-secondary'
                            }`}
                          >
                            {isCorrect ? <Check className="w-3.5 h-3.5" strokeWidth={3} /> : letter}
                          </span>
                          <span className="leading-relaxed">{cleanOpt}</span>
                        </div>
                      );
                    })}
                  </div>
                )}

                {/* Non-MC Reference Answer */}
                {showAnswer &&
                  activeOptions.length === 0 &&
                  activeQuestion.correct_answer && (
                    <div className="p-3 rounded-xl bg-success-container/50 border border-success-border space-y-1">
                      <p className="text-[10px] font-extrabold uppercase tracking-wider text-success">
                        ĐÁP ÁN THAM KHẢO
                      </p>
                      <div className="text-xs text-text-primary leading-relaxed">
                        <AIMarkdown content={activeQuestion.correct_answer} />
                      </div>
                    </div>
                  )}

                {/* Explanation Box */}
                {showAnswer && activeQuestion.explanation && (
                  <div className="p-3.5 rounded-xl bg-surface-container-low border border-border space-y-1">
                    <p className="text-[10px] font-extrabold uppercase tracking-wider text-text-muted">
                      GIẢI THÍCH
                    </p>
                    <div className="text-xs text-text-secondary leading-relaxed">
                      <AIMarkdown content={activeQuestion.explanation} />
                    </div>
                  </div>
                )}

                {/* Answer Visibility Toggle Row */}
                <div className="flex items-center justify-between pt-1 border-t border-border/60 text-xs">
                  <span className="text-text-muted">
                    {showAnswer ? 'Đáp án đang hiển thị' : 'Đáp án đang ẩn'}
                  </span>
                  <button
                    type="button"
                    onClick={() => setShowAnswer((v) => !v)}
                    className="px-3 py-1.5 rounded-lg border border-border bg-surface text-xs font-semibold text-text-primary hover:bg-surface-container-low cursor-pointer"
                  >
                    {showAnswer ? 'Ẩn đáp án' : 'Hiện đáp án'}
                  </button>
                </div>

                {/* Prev / Next Navigation */}
                <div className="grid grid-cols-2 gap-2.5">
                  <button
                    type="button"
                    disabled={activeIndex <= 0}
                    onClick={() => {
                      if (activeIndex > 0) setActiveId(items[activeIndex - 1].id);
                    }}
                    className="py-2 px-3 rounded-xl border border-border bg-surface text-xs font-semibold text-text-primary hover:bg-surface-container-low disabled:opacity-40 cursor-pointer disabled:cursor-not-allowed"
                  >
                    ← Câu trước
                  </button>
                  <button
                    type="button"
                    disabled={activeIndex < 0 || activeIndex >= items.length - 1}
                    onClick={() => {
                      if (activeIndex >= 0 && activeIndex < items.length - 1) {
                        setActiveId(items[activeIndex + 1].id);
                      }
                    }}
                    className="py-2 px-3 rounded-xl border border-border bg-surface text-xs font-semibold text-text-primary hover:bg-surface-container-low disabled:opacity-40 cursor-pointer disabled:cursor-not-allowed"
                  >
                    Câu tiếp →
                  </button>
                </div>

                {/* Soft Delete Action */}
                <div className="text-center pt-1">
                  <button
                    type="button"
                    disabled={softDeleteMutation.isPending}
                    onClick={() => handleSoftDelete(activeQuestion.id)}
                    className="inline-flex items-center gap-1.5 text-xs font-semibold text-error underline underline-offset-2 hover:opacity-80 cursor-pointer disabled:opacity-40"
                  >
                    <Trash2 className="w-3.5 h-3.5" aria-hidden="true" />
                    <span>Xóa khỏi ngân hàng của tôi</span>
                  </button>
                </div>
              </Card>
            )}
          </div>
        </div>
      )}

      {/* Floating Dark Selection Bar */}
      {selectedIds.length > 0 && (
        <div className="fixed bottom-5 left-1/2 -translate-x-1/2 z-40 w-[min(92vw,760px)] rounded-2xl bg-slate-900 text-white px-5 py-3.5 shadow-2xl flex flex-wrap items-center justify-between gap-3">
          <div className="text-xs sm:text-sm">
            <span className="font-extrabold">{selectedIds.length} câu đã chọn</span>
            {selectionSummary && (
              <span className="text-slate-300"> · {selectionSummary}</span>
            )}
          </div>

          <div className="flex items-center gap-2.5">
            <button
              type="button"
              onClick={() => setSelectedIds([])}
              className="px-3.5 py-2 rounded-xl border border-slate-600 text-xs font-semibold text-slate-200 hover:bg-slate-800 cursor-pointer"
            >
              Bỏ chọn
            </button>
            <Button
              variant="primary"
              size="md"
              isLoading={createQuizMutation.isPending}
              onClick={handleCreateQuiz}
            >
              Tạo đề từ câu đã chọn
            </Button>
          </div>
        </div>
      )}
    </div>
  );
};
