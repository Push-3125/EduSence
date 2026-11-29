/**
 * Helpers for ChapterDetailPage exercise button lifecycle (BS-10, Mục 3.1, YC 11, Audit #30).
 *
 * 4 states:
 * 1. 'hidden'       — Chapter has no detailed summary yet or is currently generating.
 * 2. 'create_first' — Summary completed, no chapter quiz bank exists -> "Tạo bài tập".
 * 3. 'start_now'    — Latest chapter quiz bank has 0 attempts yet -> "Làm bài ngay".
 * 4. 'create_new'   — Latest chapter quiz bank already has >= 1 attempt -> "Tạo bài tập mới".
 */

export type ChapterExerciseButtonMode =
  | 'hidden'
  | 'create_first'
  | 'start_now'
  | 'create_new';

export interface ChapterBankSummary {
  id: string;
  name?: string | null;
  course_id?: string | null;
  bank_type?: string | null;
  preset_type?: string | null;
  chapter_index?: number | null;
  created_at?: string;
}

export function extractBankVersionNumber(name?: string | null): number | null {
  if (!name) return null;
  const match = name.match(/phiên\s*bản\s*(\d+)/i);
  if (!match) return null;
  const parsed = Number.parseInt(match[1], 10);
  return Number.isFinite(parsed) && parsed > 0 ? parsed : null;
}

/**
 * Compute sequential version numbers per (course_id, chapter_index) for chapter quiz banks.
 * Preserves explicit "Phiên bản N" labels from backend and assigns 1, 2, ... chronologically
 * for legacy chapter banks that were created before versioning was added.
 */
export function buildChapterBankVersionMap(
  banks: ChapterBankSummary[],
): Map<string, number> {
  const versionMap = new Map<string, number>();
  const groups = new Map<string, ChapterBankSummary[]>();

  for (const bank of banks) {
    const isChapter = bank.preset_type === 'chapter_review' || bank.bank_type === 'chapter';
    if (!isChapter || !bank.chapter_index) continue;
    const key = `${bank.course_id ?? ''}:${bank.chapter_index}`;
    const list = groups.get(key) ?? [];
    list.push(bank);
    groups.set(key, list);
  }

  for (const group of groups.values()) {
    const sorted = [...group].sort((a, b) => {
      const tA = a.created_at ? new Date(a.created_at).getTime() : 0;
      const tB = b.created_at ? new Date(b.created_at).getTime() : 0;
      return tA - tB;
    });
    const used = new Set<number>();
    for (const bank of sorted) {
      const explicit = extractBankVersionNumber(bank.name);
      if (explicit !== null) {
        versionMap.set(bank.id, explicit);
        used.add(explicit);
      }
    }
    let nextVer = 1;
    for (const bank of sorted) {
      if (versionMap.has(bank.id)) continue;
      while (used.has(nextVer)) nextVer += 1;
      versionMap.set(bank.id, nextVer);
      used.add(nextVer);
      nextVer += 1;
    }
  }

  return versionMap;
}

export function formatChapterBankDisplayTitle(
  bank: ChapterBankSummary,
  versionMap?: Map<string, number>,
): string | null {
  const isChapter = bank.preset_type === 'chapter_review' || bank.bank_type === 'chapter';
  if (!isChapter || !bank.chapter_index) return null;
  const ver = versionMap?.get(bank.id) ?? extractBankVersionNumber(bank.name) ?? 1;
  return `Chương ${bank.chapter_index}: Phiên bản ${ver}`;
}

export interface ChapterAttemptSummary {
  id: string;
  bank_id: string;
  status: string;
}

export interface ChapterExerciseButtonState {
  mode: ChapterExerciseButtonMode;
  label: string;
  targetBankId: string | null;
  resumeAttemptId: string | null;
  existingBanksCount: number;
}

export interface GetChapterExerciseButtonStateParams {
  hasDetailedSummary: boolean;
  chapterStatus?: string | null;
  isSummarizing?: boolean;
  chapterBanks: ChapterBankSummary[];
  attempts: ChapterAttemptSummary[];
  newlyCreatedBankId?: string | null;
}

export function sanitizeQuestionCount(raw: number, max: number): number {
  if (!Number.isFinite(raw)) return 0;
  return Math.max(0, Math.min(max, Math.floor(raw)));
}

export function getChapterExerciseButtonState(
  params: GetChapterExerciseButtonStateParams,
): ChapterExerciseButtonState {
  const {
    hasDetailedSummary,
    chapterStatus,
    isSummarizing = false,
    chapterBanks,
    attempts,
    newlyCreatedBankId = null,
  } = params;

  const isPendingOrGenerating =
    isSummarizing || chapterStatus === 'pending' || chapterStatus === 'generating';

  if (!hasDetailedSummary || isPendingOrGenerating) {
    return {
      mode: 'hidden',
      label: '',
      targetBankId: null,
      resumeAttemptId: null,
      existingBanksCount: 0,
    };
  }

  const orderedBanks = [...chapterBanks].sort((a, b) => {
    const tA = a.created_at ? new Date(a.created_at).getTime() : 0;
    const tB = b.created_at ? new Date(b.created_at).getTime() : 0;
    return tB - tA;
  });

  const latestBankId = newlyCreatedBankId || orderedBanks[0]?.id || null;
  if (!latestBankId) {
    return {
      mode: 'create_first',
      label: 'Tạo bài tập',
      targetBankId: null,
      resumeAttemptId: null,
      existingBanksCount: 0,
    };
  }

  const latestAttempts = attempts.filter((a) => a.bank_id === latestBankId);
  const existingBanksCount = orderedBanks.some((b) => b.id === latestBankId)
    ? orderedBanks.length
    : orderedBanks.length + 1;

  if (latestAttempts.length === 0) {
    return {
      mode: 'start_now',
      label: 'Làm bài ngay',
      targetBankId: latestBankId,
      resumeAttemptId: null,
      existingBanksCount,
    };
  }

  const activeAttempt = latestAttempts.find(
    (a) => a.status === 'in_progress' || a.status === 'grading',
  );

  return {
    mode: 'create_new',
    label: 'Tạo bài tập mới',
    targetBankId: latestBankId,
    resumeAttemptId: activeAttempt?.id ?? null,
    existingBanksCount,
  };
}
