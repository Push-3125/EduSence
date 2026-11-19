import React from 'react';
import { Link, useNavigate, useParams } from 'react-router-dom';
import {
  AlertCircle,
  ArrowLeft,
  ArrowRight,
  BookOpen,
  FileText,
  Layers,
  RotateCw,
  Sparkles,
} from 'lucide-react';
import { AIMarkdown } from '../../components/ui/AIMarkdown';
import { Badge } from '../../components/ui/Badge';
import { Button } from '../../components/ui/Button';
import { Card } from '../../components/ui/Card';
import { EmptyState } from '../../components/ui/EmptyState';
import { Skeleton } from '../../components/ui/Skeleton';
import { useCourseChapterDetail, useCourseChapters } from './hooks';

export const ChapterDetailPage: React.FC = () => {
  const { courseId, chapterId } = useParams<{ courseId: string; chapterId: string }>();
  const navigate = useNavigate();

  const {
    data: chapter,
    isLoading,
    isError,
    refetch,
  } = useCourseChapterDetail(courseId, chapterId);

  const { data: chapterListData } = useCourseChapters(courseId);
  const chapters = chapterListData?.items ?? [];

  if (isLoading) {
    return (
      <div className="max-w-[800px] mx-auto space-y-6 py-2">
        <Skeleton className="h-6 w-48" />
        <Skeleton className="h-40 w-full rounded-2xl" />
        <Skeleton className="h-72 w-full rounded-2xl" />
        <Skeleton className="h-44 w-full rounded-2xl" />
      </div>
    );
  }

  if (isError || !chapter) {
    return (
      <div className="max-w-[800px] mx-auto py-6">
        <Card className="p-8 text-center space-y-4 border-error-border">
          <AlertCircle className="w-10 h-10 text-error mx-auto" aria-hidden="true" />
          <div className="space-y-1">
            <h1 className="text-lg font-semibold text-text-primary">
              Không thể tải nội dung chương học
            </h1>
            <p className="text-sm text-text-secondary">
              Chương không tồn tại, bạn chưa có quyền truy cập hoặc kết nối tạm thời gián đoạn.
            </p>
          </div>
          <div className="flex flex-wrap items-center justify-center gap-3 pt-2">
            <Button
              variant="outline"
              size="md"
              leftIcon={<RotateCw className="w-4 h-4" />}
              onClick={() => refetch()}
            >
              Thử lại
            </Button>
            <Link to={courseId ? `/courses/${courseId}` : '/courses'}>
              <Button variant="primary" size="md" leftIcon={<ArrowLeft className="w-4 h-4" />}>
                Quay lại môn học
              </Button>
            </Link>
          </div>
        </Card>
      </div>
    );
  }

  const hasDetailedSummary = Boolean(chapter.detailed_summary?.trim());
  const keyTopics = Array.isArray(chapter.key_topics) ? chapter.key_topics : [];
  const keyConcepts = Array.isArray(chapter.key_concepts) ? chapter.key_concepts : [];
  const isEmptyContent = !hasDetailedSummary && keyTopics.length === 0 && keyConcepts.length === 0;

  const currentIdxInList = chapters.findIndex((c) => c.id === chapter.id);
  const prevChapter = currentIdxInList > 0 ? chapters[currentIdxInList - 1] : null;
  const nextChapter =
    currentIdxInList >= 0 && currentIdxInList < chapters.length - 1
      ? chapters[currentIdxInList + 1]
      : null;

  const pageRangeLabel =
    chapter.start_page != null
      ? chapter.end_page != null && chapter.end_page !== chapter.start_page
        ? `Trang ${chapter.start_page}–${chapter.end_page}`
        : `Trang ${chapter.start_page}`
      : null;

  return (
    <article className="max-w-[800px] mx-auto space-y-6 pb-8">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <Link
          to={`/courses/${chapter.course_id}`}
          className="inline-flex items-center gap-2 min-h-[44px] sm:min-h-[36px] text-sm font-medium text-primary-text hover:underline focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-primary rounded-lg px-1"
        >
          <ArrowLeft className="w-4 h-4" aria-hidden="true" />
          <span>Quay lại {chapter.course_title || 'Chi tiết môn học'}</span>
        </Link>

        <Link
          to={`/chat?course_id=${chapter.course_id}&chapter_id=${chapter.id}&chapter_index=${chapter.chapter_index}&chapter_title=${encodeURIComponent(chapter.title)}`}
        >
          <Button variant="secondary" size="sm" leftIcon={<Sparkles className="w-4 h-4" />}>
            Hỏi AI về chương này
          </Button>
        </Link>
      </div>

      {/* Chapter Header */}
      <Card className="space-y-3">
        <div className="flex flex-wrap items-center gap-2">
          <Badge variant="lavender">Chương {chapter.chapter_index}</Badge>
          <Badge variant="neutral">
            {chapter.source_mode === 'textbook_toc' ? 'Mục lục giáo trình' : 'Bài giảng'}
          </Badge>
          {pageRangeLabel && <Badge variant="neutral">{pageRangeLabel}</Badge>}
        </div>

        <h1 className="text-xl sm:text-2xl font-bold text-text-primary leading-snug">
          {chapter.title}
        </h1>

        {chapter.short_description && (
          <p className="text-sm sm:text-base text-text-secondary leading-relaxed">
            {chapter.short_description}
          </p>
        )}
      </Card>

      {isEmptyContent ? (
        <EmptyState
          icon={<BookOpen />}
          title="Chương này chưa có nội dung tóm tắt chi tiết"
          description="Hệ thống chưa hoàn tất bóc tách chi tiết cho chương này hoặc tài liệu đang được cập nhật."
          actionLabel="Quay lại Chi tiết môn học"
          onAction={() => {
            navigate(`/courses/${chapter.course_id}`);
          }}
        />
      ) : (
        <>
          {/* Detailed Summary */}
          {hasDetailedSummary && (
            <Card className="space-y-4">
              <div className="flex items-center justify-between gap-2 pb-3 border-b border-border">
                <div className="flex items-center gap-2">
                  <FileText className="w-5 h-5 text-primary-text shrink-0" aria-hidden="true" />
                  <h2 className="text-base sm:text-lg font-semibold text-text-primary">
                    Tóm tắt chi tiết kiến thức
                  </h2>
                </div>
                <Badge variant="lavender">AI Cached</Badge>
              </div>
              <div className="text-sm sm:text-base leading-relaxed text-text-primary">
                <AIMarkdown content={chapter.detailed_summary} />
              </div>
            </Card>
          )}

          {/* Key Topics */}
          {keyTopics.length > 0 && (
            <Card className="space-y-3">
              <div className="flex items-center gap-2">
                <Layers className="w-5 h-5 text-primary-text shrink-0" aria-hidden="true" />
                <h2 className="text-base font-semibold text-text-primary">
                  Chủ đề trọng tâm ({keyTopics.length})
                </h2>
              </div>
              <div className="flex flex-wrap gap-2">
                {keyTopics.map((topic, idx) => (
                  <span
                    key={`${topic}-${idx}`}
                    className="inline-flex items-center px-3 py-1 rounded-full text-xs font-medium bg-surface-container text-text-secondary border border-border"
                  >
                    #{topic}
                  </span>
                ))}
              </div>
            </Card>
          )}

          {/* Key Concepts */}
          {keyConcepts.length > 0 && (
            <Card className="space-y-4">
              <div className="pb-3 border-b border-border">
                <h2 className="text-base font-semibold text-text-primary">
                  Khái niệm cốt lõi ({keyConcepts.length})
                </h2>
                <p className="text-xs text-text-muted mt-0.5">
                  Định nghĩa và thuật ngữ quan trọng cần ghi nhớ trong chương
                </p>
              </div>
              <div className="space-y-3">
                {keyConcepts.map((item, idx) => {
                  const name = item.concept || item.term || `Khái niệm ${idx + 1}`;
                  return (
                    <div
                      key={`${name}-${idx}`}
                      className="p-4 rounded-xl bg-primary-container/60 border border-primary-border space-y-1.5"
                    >
                      <h3 className="text-sm font-semibold text-on-primary-container">{name}</h3>
                      <div className="text-sm text-text-primary leading-relaxed">
                        <AIMarkdown content={item.definition || 'Chưa có mô tả chi tiết.'} />
                      </div>
                    </div>
                  );
                })}
              </div>
            </Card>
          )}
        </>
      )}

      {/* Previous / Next Chapter Navigation */}
      {(prevChapter || nextChapter) && (
        <nav
          aria-label="Điều hướng chương"
          className="flex items-center justify-between gap-3 pt-2"
        >
          {prevChapter ? (
            <Link
              to={`/courses/${chapter.course_id}/chapters/${prevChapter.id}`}
              className="inline-flex items-center gap-2 px-4 py-2.5 rounded-xl bg-surface border border-border hover:border-primary transition-colors focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-primary"
            >
              <ArrowLeft className="w-4 h-4 text-primary-text shrink-0" aria-hidden="true" />
              <span className="text-sm font-semibold text-text-primary">Chương trước</span>
            </Link>
          ) : (
            <div />
          )}

          {nextChapter ? (
            <Link
              to={`/courses/${chapter.course_id}/chapters/${nextChapter.id}`}
              className="inline-flex items-center gap-2 px-4 py-2.5 rounded-xl bg-surface border border-border hover:border-primary transition-colors focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-primary"
            >
              <span className="text-sm font-semibold text-text-primary">Chương tiếp theo</span>
              <ArrowRight className="w-4 h-4 text-primary-text shrink-0" aria-hidden="true" />
            </Link>
          ) : (
            <div />
          )}
        </nav>
      )}
    </article>
  );
};

export default ChapterDetailPage;
