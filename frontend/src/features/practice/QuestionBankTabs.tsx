import React, { useState } from 'react';
import {
  AlertCircle,
  BookOpen,
  ChevronDown,
  ChevronUp,
  Filter,
  HelpCircle,
  Play,
  RotateCw,
} from 'lucide-react';
import { AIMarkdown } from '../../components/ui/AIMarkdown';
import { Badge } from '../../components/ui/Badge';
import { Button } from '../../components/ui/Button';
import { Card } from '../../components/ui/Card';
import { EmptyState } from '../../components/ui/EmptyState';
import { Skeleton } from '../../components/ui/Skeleton';
import { Tabs } from '../../components/ui/Tabs';
import type {
  ChapterListItemData,
  DifficultyLevel,
  PracticeQuestionDTO,
  QuestionType,
} from '../../types';
import { useCourseChapters, useCourseQuestionBank } from './hooks';

export interface QuestionBankTabsProps {
  courseId: string;
  chapters?: ChapterListItemData[];
  onStartPracticeBank?: (bankId: string) => void;
}

const DIFFICULTY_META: Record<string, { label: string; variant: 'success' | 'warning' | 'danger' }> = {
  easy: { label: 'Dễ', variant: 'success' },
  medium: { label: 'Trung bình', variant: 'warning' },
  hard: { label: 'Khó', variant: 'danger' },
};

const TAXONOMY_LABELS: Record<string, string> = {
  recognition: 'Nhận biết',
  comprehension: 'Thông hiểu',
  application: 'Vận dụng',
  advanced_application: 'Vận dụng cao',
};

const TAB_LABELS: Record<QuestionType, string> = {
  multiple_choice: 'Trắc nghiệm',
  short_answer: 'Câu hỏi ngắn',
  essay: 'Tự luận',
};

export const QuestionBankTabs: React.FC<QuestionBankTabsProps> = ({
  courseId,
  chapters: propChapters,
  onStartPracticeBank,
}) => {
  const [activeType, setActiveType] = useState<QuestionType>('multiple_choice');
  const [selectedChapterId, setSelectedChapterId] = useState<string>('');
  const [selectedDifficulty, setSelectedDifficulty] = useState<string>('');
  const [expandedIds, setExpandedIds] = useState<Record<string, boolean>>({});

  const { data: chaptersData } = useCourseChapters(propChapters ? undefined : courseId);
  const chapters = propChapters ?? chaptersData?.items ?? [];

  const {
    data: bankData,
    isLoading,
    isError,
    refetch,
  } = useCourseQuestionBank(courseId, {
    question_type: activeType,
    chapter_id: selectedChapterId || undefined,
    difficulty: (selectedDifficulty || undefined) as DifficultyLevel | undefined,
    limit: 100,
  });

  const counts = bankData?.counts_by_type ?? {
    multiple_choice: 0,
    short_answer: 0,
    essay: 0,
  };
  const questions = bankData?.items ?? [];

  const toggleExpand = (questionId: string) => {
    setExpandedIds((prev) => ({ ...prev, [questionId]: !prev[questionId] }));
  };

  const hasFilters = Boolean(selectedChapterId || selectedDifficulty);

  const renderOptions = (question: PracticeQuestionDTO) => {
    if (!Array.isArray(question.options) || question.options.length === 0) return null;
    const letters = ['A', 'B', 'C', 'D', 'E', 'F'];
    return (
      <ul className="space-y-2 pt-1">
        {question.options.map((opt, idx) => {
          const text = typeof opt === 'string' ? opt : JSON.stringify(opt);
          const alreadyPrefixed = /^[A-F][.):\s]/.test(text.trim());
          return (
            <li
              key={idx}
              className="px-3.5 py-2.5 rounded-lg border border-border bg-surface-container-low text-xs sm:text-sm text-text-primary flex items-start gap-2.5"
            >
              {!alreadyPrefixed && (
                <span className="font-mono font-bold text-primary-text shrink-0">
                  {letters[idx] || idx + 1}.
                </span>
              )}
              <div className="min-w-0 flex-1">
                <AIMarkdown content={text} />
              </div>
            </li>
          );
        })}
      </ul>
    );
  };

  return (
    <div className="space-y-4">
      {/* Header & 3 Tabs */}
      <div className="flex flex-col lg:flex-row lg:items-center justify-between gap-3">
        <Tabs
          activeId={activeType}
          onChange={(id) => setActiveType(id as QuestionType)}
          ariaLabel="Ngân hàng câu hỏi theo dạng"
          items={[
            {
              id: 'multiple_choice',
              label: 'Trắc nghiệm',
              badgeCount: counts.multiple_choice ?? 0,
            },
            {
              id: 'short_answer',
              label: 'Câu hỏi ngắn',
              badgeCount: counts.short_answer ?? 0,
            },
            {
              id: 'essay',
              label: 'Tự luận',
              badgeCount: counts.essay ?? 0,
            },
          ]}
        />

        {/* Chapter & Difficulty Filters */}
        <div className="flex flex-wrap items-center gap-2">
          <div className="flex items-center gap-1.5 text-xs font-semibold text-text-secondary">
            <Filter className="w-3.5 h-3.5 text-primary-text" aria-hidden="true" />
            <span className="hidden sm:inline">Lọc:</span>
          </div>

          <select
            aria-label="Lọc câu hỏi theo chương"
            value={selectedChapterId}
            onChange={(e) => setSelectedChapterId(e.target.value)}
            className="min-h-[38px] max-sm:min-h-[44px] px-3 py-1.5 rounded-lg bg-surface border border-outline text-xs font-medium text-text-primary focus:outline-none focus:ring-2 focus:ring-primary"
          >
            <option value="">Tất cả các chương</option>
            {chapters.map((chap) => (
              <option key={chap.id} value={chap.id}>
                Chương {chap.chapter_index}: {chap.title}
              </option>
            ))}
          </select>

          <select
            aria-label="Lọc câu hỏi theo độ khó"
            value={selectedDifficulty}
            onChange={(e) => setSelectedDifficulty(e.target.value)}
            className="min-h-[38px] max-sm:min-h-[44px] px-3 py-1.5 rounded-lg bg-surface border border-outline text-xs font-medium text-text-primary focus:outline-none focus:ring-2 focus:ring-primary"
          >
            <option value="">Mọi độ khó</option>
            <option value="easy">Dễ</option>
            <option value="medium">Trung bình</option>
            <option value="hard">Khó</option>
          </select>

          {hasFilters && (
            <button
              type="button"
              onClick={() => {
                setSelectedChapterId('');
                setSelectedDifficulty('');
              }}
              className="min-h-[38px] max-sm:min-h-[44px] px-2.5 text-xs font-semibold text-primary-text hover:underline cursor-pointer"
            >
              Đặt lại
            </button>
          )}
        </div>
      </div>

      {/* Loading */}
      {isLoading && (
        <div className="space-y-3">
          <Skeleton className="h-32 w-full" />
          <Skeleton className="h-32 w-full" />
        </div>
      )}

      {/* Error */}
      {isError && !isLoading && (
        <Card className="p-8 text-center space-y-3 border-error-border">
          <AlertCircle className="w-8 h-8 text-error mx-auto" aria-hidden="true" />
          <p className="text-sm font-semibold text-text-primary">
            Không thể tải Ngân hàng câu hỏi của môn học.
          </p>
          <Button
            variant="outline"
            size="md"
            leftIcon={<RotateCw className="w-4 h-4" />}
            onClick={() => refetch()}
          >
            Thử tải lại
          </Button>
        </Card>
      )}

      {/* Empty */}
      {!isLoading && !isError && questions.length === 0 && (
        <EmptyState
          icon={<BookOpen />}
          title={`Chưa có câu hỏi "${TAB_LABELS[activeType]}" nào`}
          description={
            hasFilters
              ? 'Không có câu hỏi nào khớp với bộ lọc chương/độ khó hiện tại. Hãy thử đặt lại bộ lọc.'
              : `Hãy sinh bộ đề AI mới cho môn học này để hệ thống tự động lưu câu hỏi ${TAB_LABELS[activeType].toLowerCase()} vào ngân hàng.`
          }
          actionLabel={hasFilters ? 'Xóa bộ lọc' : undefined}
          onAction={
            hasFilters
              ? () => {
                  setSelectedChapterId('');
                  setSelectedDifficulty('');
                }
              : undefined
          }
        />
      )}

      {/* Data */}
      {!isLoading && !isError && questions.length > 0 && (
        <div className="space-y-3">
          {questions.map((question, idx) => {
            const diffMeta = DIFFICULTY_META[question.difficulty || 'medium'] ?? DIFFICULTY_META.medium;
            const taxonomyLabel = question.taxonomy_level
              ? TAXONOMY_LABELS[question.taxonomy_level] || question.taxonomy_level
              : null;
            const isExpanded = Boolean(expandedIds[question.id]);

            return (
              <Card key={question.id} className="p-4 sm:p-5 space-y-3 rounded-xl">
                <div className="flex flex-wrap items-center justify-between gap-2">
                  <div className="flex flex-wrap items-center gap-1.5">
                    <Badge variant="neutral">Câu {idx + 1}</Badge>
                    <Badge variant={diffMeta.variant}>{diffMeta.label}</Badge>
                    {question.chapter_index && (
                      <Badge variant="lavender">
                        Chương {question.chapter_index}
                        {question.chapter_name ? `: ${question.chapter_name}` : ''}
                      </Badge>
                    )}
                    {taxonomyLabel && <Badge variant="neutral">{taxonomyLabel}</Badge>}
                  </div>

                  {onStartPracticeBank && (
                    <Button
                      variant="outline"
                      size="sm"
                      leftIcon={<Play className="w-3.5 h-3.5" />}
                      onClick={() => onStartPracticeBank(question.question_bank_id)}
                      className="max-sm:min-h-[44px]"
                    >
                      Luyện bộ đề này
                    </Button>
                  )}
                </div>

                <div className="text-sm text-text-primary leading-relaxed">
                  <AIMarkdown content={question.content} />
                </div>

                {activeType === 'multiple_choice' && renderOptions(question)}

                <div className="pt-2 border-t border-border flex items-center justify-between gap-2">
                  <button
                    type="button"
                    aria-expanded={isExpanded}
                    onClick={() => toggleExpand(question.id)}
                    className="inline-flex items-center gap-1.5 min-h-[36px] max-sm:min-h-[44px] px-2 text-xs font-semibold text-primary-text hover:underline cursor-pointer focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-primary rounded-lg"
                  >
                    <HelpCircle className="w-3.5 h-3.5" aria-hidden="true" />
                    <span>{isExpanded ? 'Ẩn chi tiết' : 'Xem thông tin & đáp án'}</span>
                    {isExpanded ? (
                      <ChevronUp className="w-3.5 h-3.5" aria-hidden="true" />
                    ) : (
                      <ChevronDown className="w-3.5 h-3.5" aria-hidden="true" />
                    )}
                  </button>
                </div>

                {isExpanded && (
                  <div className="rounded-xl bg-surface-container-low border border-border p-3.5 space-y-2 text-xs">
                    {question.correct_answer ? (
                      <div>
                        <span className="font-semibold text-on-success-container block mb-0.5">
                          Đáp án tham chiếu:
                        </span>
                        <div className="text-text-primary">
                          <AIMarkdown content={question.correct_answer} />
                        </div>
                      </div>
                    ) : null}

                    {question.explanation ? (
                      <div>
                        <span className="font-semibold text-text-primary block mb-0.5">
                          Giải thích / Gợi ý:
                        </span>
                        <div className="text-text-secondary">
                          <AIMarkdown content={question.explanation} />
                        </div>
                      </div>
                    ) : null}

                    {!question.correct_answer && !question.explanation && (
                      <p className="text-text-secondary leading-relaxed">
                        Đáp án chuẩn và lời giải chi tiết được ẩn khỏi danh sách ngân hàng để đảm bảo tính khách quan khi làm bài, và sẽ hiển thị đầy đủ sau khi bạn nộp bài luyện tập.
                      </p>
                    )}
                  </div>
                )}
              </Card>
            );
          })}
        </div>
      )}
    </div>
  );
};

export default QuestionBankTabs;
