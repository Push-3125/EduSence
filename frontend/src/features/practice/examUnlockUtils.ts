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
  if (chapterBanks.length === 0) {
    return {
      isLocked: false,
      completedCount: 0,
      requiredCount: 0,
      totalChapters: 0,
      lockReason: null,
    };
  }

  // Group chapter banks by unique chapter (avoid double-counting when a chapter has multiple banks
  // or when a whole-course chapter_review bank has no chapter_index/chapter_id)
  const indexedBanks = chapterBanks.filter(
    (b) => b.chapter_index != null || Boolean(b.chapter_name)
  );
  const effectiveBanks = indexedBanks.length > 0 ? indexedBanks : chapterBanks;
  const chapterGroups = new Map<string, PracticeQuestionBankDTO[]>();
  for (const cb of effectiveBanks) {
    const key =
      cb.chapter_index != null
        ? `idx:${cb.chapter_index}`
        : cb.chapter_name
          ? `name:${cb.chapter_name.trim().toLowerCase()}`
          : `id:${cb.id}`;
    const list = chapterGroups.get(key) || [];
    list.push(cb);
    chapterGroups.set(key, list);
  }

  const totalChapters = chapterGroups.size;
  let completedCount = 0;
  for (const group of chapterGroups.values()) {
    if (group.some((b) => completedBankIds.has(b.id))) {
      completedCount += 1;
    }
  }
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
