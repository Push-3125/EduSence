import type { PracticeQuestionBankDTO } from '../../types';

export interface ExamUnlockStatus {
  isLocked: boolean;
  completedCount: number;
  requiredCount: number;
  totalChapters: number;
  lockReason: string | null;
}

export interface AttemptLike {
  bank_id?: string | null;
  question_bank_id?: string | null;
  status?: string | null;
}

export interface ChapterUnlockLike {
  id?: string;
  chapter_index: number;
  status?: string | null;
  has_summary?: boolean;
}

// Audit #46: include pending_regrade as a completed submission for unlock checks
const COMPLETED_ATTEMPT_STATUSES = new Set([
  'submitted',
  'grading',
  'graded',
  'pending_regrade',
]);

export function getCompletedBankIds(
  attempts: AttemptLike[] | undefined | null,
): Set<string> {
  const ids = new Set<string>();
  if (!Array.isArray(attempts)) return ids;
  for (const attempt of attempts) {
    const bId = attempt?.bank_id ?? attempt?.question_bank_id;
    if (bId && attempt?.status && COMPLETED_ATTEMPT_STATUSES.has(attempt.status)) {
      ids.add(bId);
    }
  }
  return ids;
}

function isChapterSummarized(ch: ChapterUnlockLike): boolean {
  if (ch.has_summary === true) return true;
  return ch.status === 'completed' || ch.status === 'ready';
}

export function getExamUnlockStatus(
  bank: PracticeQuestionBankDTO,
  allBanks: PracticeQuestionBankDTO[],
  completedBankIds: Set<string>,
  chapters?: ChapterUnlockLike[],
): ExamUnlockStatus {
  // QĐ #1 & BS-06: Midterm ("Bài ôn tập") and custom banks are ALWAYS unlocked
  const isFinal = bank.preset_type === 'final' && bank.bank_type !== 'consolidated';

  if (!bank.course_id || !isFinal) {
    return {
      isLocked: false,
      completedCount: 0,
      requiredCount: 0,
      totalChapters: 0,
      lockReason: null,
    };
  }

  const chapterBanks = allBanks.filter(
    (b) =>
      b.course_id === bank.course_id &&
      (b.preset_type === 'chapter_review' || b.bank_type === 'chapter'),
  );

  // QĐ #1 (full check when course chapters metadata is available):
  // 1) 100% of chapters must be summarized (completed/ready/has_summary)
  // 2) At least one chapter exercise for the final chapter (max chapter_index) must be completed
  if (Array.isArray(chapters) && chapters.length > 0) {
    const totalChapters = chapters.length;
    const summarizedCount = chapters.filter(isChapterSummarized).length;

    if (summarizedCount < totalChapters) {
      return {
        isLocked: true,
        completedCount: summarizedCount,
        requiredCount: totalChapters,
        totalChapters,
        lockReason: `Cần tóm tắt đủ toàn bộ ${totalChapters} chương để mở Bài tập tổng kết (đã tóm tắt ${summarizedCount}/${totalChapters})`,
      };
    }

    const lastChapterIndex = Math.max(...chapters.map((c) => c.chapter_index));
    const finalChapterBanks = chapterBanks.filter(
      (b) => b.chapter_index === lastChapterIndex,
    );
    const hasCompletedLastChapter = finalChapterBanks.some((b) =>
      completedBankIds.has(b.id),
    );

    if (!hasCompletedLastChapter) {
      return {
        isLocked: true,
        completedCount: 0,
        requiredCount: 1,
        totalChapters,
        lockReason: `Cần hoàn thành bài tập Chương ${lastChapterIndex} (chương cuối cùng) để mở Bài tập tổng kết`,
      };
    }

    return {
      isLocked: false,
      completedCount: totalChapters,
      requiredCount: totalChapters,
      totalChapters,
      lockReason: null,
    };
  }

  // Fallback for 3-arg callers without chapter metadata: check final chapter bank group
  if (chapterBanks.length === 0) {
    return {
      isLocked: false,
      completedCount: 0,
      requiredCount: 0,
      totalChapters: 0,
      lockReason: null,
    };
  }

  const indexedBanks = chapterBanks.filter((b) => b.chapter_index != null);
  if (indexedBanks.length > 0) {
    const lastChapterIndex = Math.max(
      ...indexedBanks.map((b) => b.chapter_index as number),
    );
    const finalChapterBanks = indexedBanks.filter(
      (b) => b.chapter_index === lastChapterIndex,
    );
    const hasCompletedLastChapter = finalChapterBanks.some((b) =>
      completedBankIds.has(b.id),
    );
    const uniqueIndices = new Set(indexedBanks.map((b) => b.chapter_index));
    return {
      isLocked: !hasCompletedLastChapter,
      completedCount: hasCompletedLastChapter ? uniqueIndices.size : 0,
      requiredCount: uniqueIndices.size,
      totalChapters: uniqueIndices.size,
      lockReason: hasCompletedLastChapter
        ? null
        : `Cần hoàn thành bài tập Chương ${lastChapterIndex} (chương cuối cùng) để mở Bài tập tổng kết`,
    };
  }

  const anyCompleted = chapterBanks.some((b) => completedBankIds.has(b.id));
  return {
    isLocked: !anyCompleted,
    completedCount: anyCompleted ? 1 : 0,
    requiredCount: 1,
    totalChapters: 1,
    lockReason: anyCompleted
      ? null
      : 'Cần hoàn thành bài tập chương cuối cùng để mở Bài tập tổng kết',
  };
}
