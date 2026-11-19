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

const COMPLETED_ATTEMPT_STATUSES = new Set(['submitted', 'grading', 'graded']);

export function getCompletedBankIds(
  attempts: AttemptLike[] | undefined | null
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

export function getExamUnlockStatus(
  bank: PracticeQuestionBankDTO,
  allBanks: PracticeQuestionBankDTO[],
  completedBankIds: Set<string>
): ExamUnlockStatus {
  const isMidterm = bank.preset_type === 'midterm';
  const isFinal = bank.preset_type === 'final' && bank.bank_type !== 'consolidated';

  if (!bank.course_id || (!isMidterm && !isFinal)) {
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
      (b.preset_type === 'chapter_review' || b.bank_type === 'chapter')
  );
  const totalChapters = chapterBanks.length;
  if (totalChapters === 0) {
    return {
      isLocked: false,
      completedCount: 0,
      requiredCount: 0,
      totalChapters: 0,
      lockReason: null,
    };
  }

  const completedCount = chapterBanks.filter((b) => completedBankIds.has(b.id)).length;
  const requiredCount = isMidterm ? Math.ceil(totalChapters / 2) : totalChapters;
  const isLocked = completedCount < requiredCount;

  const lockReason = isLocked
    ? isMidterm
      ? `Cần hoàn thành ${requiredCount}/${totalChapters} bài tập chương để mở Giữa kỳ (đã xong ${completedCount}/${requiredCount})`
      : `Cần hoàn thành toàn bộ ${totalChapters} bài tập chương để mở Cuối kỳ (đã xong ${completedCount}/${totalChapters})`
    : null;

  return {
    isLocked,
    completedCount,
    requiredCount,
    totalChapters,
    lockReason,
  };
}
