import type { PracticeQuestionBankDTO } from '../../types';

/**
 * Find the latest active chapter exercise bank belonging to a specific chapter.
 * Matches banks classified under "Bài tập theo chương" (preset_type === 'chapter_review' or bank_type === 'chapter').
 */
export function findChapterExerciseBank(
  banks: readonly PracticeQuestionBankDTO[] | null | undefined,
  chapter: { id?: string | null; chapter_index?: number | null } | null | undefined,
): PracticeQuestionBankDTO | null {
  if (!banks || !chapter || chapter.chapter_index == null) {
    return null;
  }

  const targetIndex = chapter.chapter_index;
  const targetId = chapter.id ?? null;

  const matching = banks.filter((bank) => {
    const isActive = !bank.status || bank.status.toUpperCase() === 'ACTIVE';
    const qCount = bank.question_count ?? bank.questions?.length ?? 0;
    if (!isActive || qCount <= 0) return false;

    const isChapterBank =
      bank.preset_type === 'chapter_review' || bank.bank_type === 'chapter';
    if (!isChapterBank) return false;

    if (bank.chapter_index != null) {
      return bank.chapter_index === targetIndex;
    }

    if (targetId && Array.isArray(bank.questions) && bank.questions.length > 0) {
      return bank.questions.some(
        (q) => q.chapter_id === targetId || q.chapter_index === targetIndex,
      );
    }

    return false;
  });

  if (matching.length === 0) return null;

  matching.sort((a, b) => {
    const tA = Date.parse(a.created_at || '') || 0;
    const tB = Date.parse(b.created_at || '') || 0;
    return tB - tA;
  });

  return matching[0] ?? null;
}

/**
 * Determine which exercise action button should be displayed for a chapter.
 * - 'hidden': chapter not summarized yet or currently summarizing
 * - 'create': chapter summarized, no exercise bank exists yet -> show "Tạo bài tập"
 * - 'practice': chapter summarized, exercise bank exists -> show "Làm bài ngay"
 */
export type ChapterExerciseButtonState = 'hidden' | 'create' | 'practice';

export function getChapterExerciseButtonState(params: {
  hasDetailedSummary: boolean;
  isSummarizing: boolean;
  existingBank: PracticeQuestionBankDTO | null;
}): ChapterExerciseButtonState {
  if (!params.hasDetailedSummary || params.isSummarizing) {
    return 'hidden';
  }
  if (params.existingBank) {
    return 'practice';
  }
  return 'create';
}
