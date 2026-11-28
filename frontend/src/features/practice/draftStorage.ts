import type { AnswerResultDTO, AttemptDetailDTO, PracticeQuestionBankDTO } from '../../types';

const PRACTICE_DRAFT_PREFIX = 'edusense:practice_draft';

export interface PracticeDraftRecord {
  attemptId: string;
  bankId?: string;
  answers: Record<string, string>;
  updatedAt: number;
}

export type BankPracticeStatus = 'continue' | 'start' | 'completed';

export interface BankPracticeState {
  status: BankPracticeStatus;
  /** Sort order: 0 = Tiếp tục, 1 = Làm bài, 2 = Hoàn thành */
  priority: number;
  inProgressAttempt: AttemptDetailDTO | null;
  latestGradedAttempt: AttemptDetailDTO | null;
  latestGradingAttempt: AttemptDetailDTO | null;
}

export function getDraftStorageKey(
  userId: string | null | undefined,
  attemptId: string
): string {
  const safeUser = userId && userId.trim() ? userId.trim() : 'anonymous';
  return `${PRACTICE_DRAFT_PREFIX}:${safeUser}:${attemptId}`;
}

export function loadPracticeDraft(
  userId: string | null | undefined,
  attemptId: string
): PracticeDraftRecord | null {
  if (typeof window === 'undefined' || !window.localStorage || !attemptId) {
    return null;
  }
  try {
    const raw = window.localStorage.getItem(getDraftStorageKey(userId, attemptId));
    if (!raw) return null;
    const parsed = JSON.parse(raw) as Partial<PracticeDraftRecord>;
    if (
      !parsed ||
      typeof parsed !== 'object' ||
      !parsed.answers ||
      typeof parsed.answers !== 'object'
    ) {
      return null;
    }
    const cleanAnswers: Record<string, string> = {};
    for (const [qId, val] of Object.entries(parsed.answers)) {
      if (typeof val === 'string') {
        cleanAnswers[qId] = val;
      }
    }
    return {
      attemptId: typeof parsed.attemptId === 'string' ? parsed.attemptId : attemptId,
      bankId: typeof parsed.bankId === 'string' ? parsed.bankId : undefined,
      answers: cleanAnswers,
      updatedAt: typeof parsed.updatedAt === 'number' ? parsed.updatedAt : 0,
    };
  } catch {
    return null;
  }
}

export function savePracticeDraft(
  userId: string | null | undefined,
  attemptId: string,
  answers: Record<string, string>,
  bankId?: string
): PracticeDraftRecord {
  const record: PracticeDraftRecord = {
    attemptId,
    bankId,
    answers: { ...answers },
    updatedAt: Date.now(),
  };
  if (typeof window !== 'undefined' && window.localStorage && attemptId) {
    try {
      window.localStorage.setItem(
        getDraftStorageKey(userId, attemptId),
        JSON.stringify(record)
      );
    } catch {
      // Ignore storage quota or private-mode restrictions
    }
  }
  return record;
}

export function clearPracticeDraft(
  userId: string | null | undefined,
  attemptId: string
): void {
  if (typeof window === 'undefined' || !window.localStorage || !attemptId) {
    return;
  }
  try {
    window.localStorage.removeItem(getDraftStorageKey(userId, attemptId));
  } catch {
    // Ignore storage errors
  }
}

function parseTimestampMs(iso?: string | null): number {
  if (!iso) return 0;
  const ms = Date.parse(iso);
  return Number.isNaN(ms) ? 0 : ms;
}

export function mergeServerAndLocalAnswers(params: {
  serverResults?: AnswerResultDTO[] | null;
  serverUpdatedAt?: string | null;
  serverStartedAt?: string | null;
  localDraft: PracticeDraftRecord | null;
}): {
  answers: Record<string, string>;
  needsSync: boolean;
  lastSavedAt: number | null;
} {
  const serverAnswers: Record<string, string> = {};
  for (const r of params.serverResults || []) {
    if (typeof r.answer_text === 'string' && r.answer_text.length > 0) {
      serverAnswers[r.question_id] = r.answer_text;
    }
  }

  const serverTs = parseTimestampMs(params.serverUpdatedAt || params.serverStartedAt);
  const hasServerAnswers = Object.keys(serverAnswers).length > 0;
  const local = params.localDraft;

  if (!local) {
    return {
      answers: serverAnswers,
      needsSync: false,
      lastSavedAt: hasServerAnswers ? serverTs || null : null,
    };
  }

  const hasLocalAnswers = Object.values(local.answers).some((v) => v.trim().length > 0);
  const preferLocal =
    local.updatedAt >= serverTs || (!hasServerAnswers && hasLocalAnswers);

  if (!preferLocal) {
    return {
      answers: serverAnswers,
      needsSync: false,
      lastSavedAt: serverTs || local.updatedAt || null,
    };
  }

  const merged: Record<string, string> = {
    ...serverAnswers,
    ...local.answers,
  };
  const allKeys = new Set([...Object.keys(serverAnswers), ...Object.keys(merged)]);
  let needsSync = false;
  for (const key of allKeys) {
    if ((merged[key] ?? '') !== (serverAnswers[key] ?? '')) {
      needsSync = true;
      break;
    }
  }

  return {
    answers: merged,
    needsSync,
    lastSavedAt: local.updatedAt || serverTs || null,
  };
}

export function isAttemptInProgress(attempt: AttemptDetailDTO): boolean {
  return (
    attempt.status === 'in_progress' &&
    !attempt.submitted_at &&
    !attempt.graded_at
  );
}

export function isAttemptGraded(attempt: AttemptDetailDTO): boolean {
  return attempt.status === 'graded' || Boolean(attempt.graded_at);
}

export function isAttemptGrading(attempt: AttemptDetailDTO): boolean {
  return (
    !isAttemptGraded(attempt) &&
    (attempt.status === 'grading' ||
      attempt.status === 'submitted' ||
      Boolean(attempt.submitted_at))
  );
}

function getAttemptSortTimestamp(attempt: AttemptDetailDTO): number {
  return (
    parseTimestampMs(attempt.updated_at) ||
    parseTimestampMs(attempt.graded_at) ||
    parseTimestampMs(attempt.submitted_at) ||
    parseTimestampMs(attempt.started_at)
  );
}

export function getBankPracticeState(
  attempts: readonly AttemptDetailDTO[] | null | undefined,
  bankId: string
): BankPracticeState {
  const bankAttempts = (attempts || [])
    .filter((a) => a.bank_id === bankId)
    .sort((a, b) => getAttemptSortTimestamp(b) - getAttemptSortTimestamp(a));

  const inProgressAttempt = bankAttempts.find(isAttemptInProgress) ?? null;
  const latestGradedAttempt = bankAttempts.find(isAttemptGraded) ?? null;
  const latestGradingAttempt = bankAttempts.find(isAttemptGrading) ?? null;

  if (inProgressAttempt) {
    return {
      status: 'continue',
      priority: 0,
      inProgressAttempt,
      latestGradedAttempt,
      latestGradingAttempt,
    };
  }

  if (latestGradedAttempt) {
    return {
      status: 'completed',
      priority: 2,
      inProgressAttempt: null,
      latestGradedAttempt,
      latestGradingAttempt,
    };
  }

  return {
    status: 'start',
    priority: 1,
    inProgressAttempt: null,
    latestGradedAttempt: null,
    latestGradingAttempt,
  };
}

export function findInProgressAttemptForBank(
  attempts: readonly AttemptDetailDTO[] | null | undefined,
  bankId: string
): AttemptDetailDTO | null {
  return getBankPracticeState(attempts, bankId).inProgressAttempt;
}

export interface ChapterScopeBankLike {
  chapter_index?: number | null;
  chapter_name?: string | null;
  questions?: ReadonlyArray<{ chapter_index?: number | null }> | null;
}

export function getBankChapterScopeLabel(
  bank: ChapterScopeBankLike
): { label: string | null; indices: number[] } {
  const indexSet = new Set<number>();
  for (const q of bank.questions || []) {
    if (typeof q.chapter_index === 'number' && Number.isFinite(q.chapter_index)) {
      indexSet.add(q.chapter_index);
    }
  }
  if (
    indexSet.size === 0 &&
    typeof bank.chapter_index === 'number' &&
    Number.isFinite(bank.chapter_index)
  ) {
    indexSet.add(bank.chapter_index);
  }

  const indices = Array.from(indexSet).sort((a, b) => a - b);
  if (indices.length === 1) {
    return { label: `Chương ${indices[0]}`, indices };
  }
  if (indices.length === 2) {
    return { label: `Chương ${indices[0]} & ${indices[1]}`, indices };
  }
  if (indices.length >= 3 && indices.length <= 5) {
    return { label: `Chương ${indices.join(', ')}`, indices };
  }
  if (indices.length > 5) {
    const isContiguous = indices[indices.length - 1] - indices[0] + 1 === indices.length;
    return {
      label: isContiguous
        ? `Chương ${indices[0]}–${indices[indices.length - 1]}`
        : `Chương ${indices.slice(0, 4).join(', ')}... (${indices.length} chương)`,
      indices,
    };
  }

  if (bank.chapter_name && /chương|chapter/i.test(bank.chapter_name)) {
    return { label: bank.chapter_name.trim(), indices: [] };
  }
  return { label: null, indices: [] };
}

export function formatBankDisplayTitle(
  bank: ChapterScopeBankLike & Pick<PracticeQuestionBankDTO, 'name' | 'bank_type'>,
  category: 'chapter_review' | 'midterm' | 'final' | 'custom'
): string {
  if (
    (category === 'chapter_review' || bank.bank_type === 'chapter') &&
    bank.chapter_index
  ) {
    return `Chương ${bank.chapter_index}`;
  }

  const baseName = (bank.name || '').trim();
  if (category !== 'custom') {
    return baseName;
  }

  const { label, indices } = getBankChapterScopeLabel(bank);
  if (!label) {
    return baseName;
  }

  const hasChapterWord = /chương|chapter/i.test(baseName);
  const hasAllIndices =
    indices.length > 0
      ? indices.every((idx) => new RegExp(`(?<!\\d)${idx}(?!\\d)`).test(baseName))
      : baseName.toLowerCase().includes(label.toLowerCase());

  if (hasChapterWord && hasAllIndices) {
    return baseName;
  }
  return `${baseName} (${label})`;
}

