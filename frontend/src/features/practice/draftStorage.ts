/**
 * Local draft persistence for in-progress practice attempts (Audit #32).
 *
 * Keyed strictly by `attempt.user_id` + `attemptId` (never 'anonymous') to avoid
 * reload race conditions before authStore finishes hydrating, and prunes drafts > 7 days old.
 */

const DRAFT_PREFIX = 'edusense:practice_draft:';
const MAX_DRAFT_AGE_MS = 7 * 24 * 60 * 60 * 1000; // 7 days

interface StoredDraftPayload {
  answers: Record<string, string>;
  updatedAt: number;
}

export interface StorageLike {
  getItem(key: string): string | null;
  setItem(key: string, value: string): void;
  removeItem(key: string): void;
  readonly length: number;
  key(index: number): string | null;
}

function getDefaultStorage(): StorageLike | null {
  try {
    if (typeof window !== 'undefined' && window.localStorage) {
      return window.localStorage;
    }
  } catch {
    return null;
  }
  return null;
}

export function buildDraftStorageKey(userId: string, attemptId: string): string {
  return `${DRAFT_PREFIX}${userId}:${attemptId}`;
}

export function pruneExpiredDrafts(
  nowMs: number = Date.now(),
  storage: StorageLike | null = getDefaultStorage(),
): number {
  if (!storage) return 0;
  const expiredKeys: string[] = [];
  try {
    for (let i = 0; i < storage.length; i += 1) {
      const key = storage.key(i);
      if (!key || !key.startsWith(DRAFT_PREFIX)) continue;
      const raw = storage.getItem(key);
      if (!raw) {
        expiredKeys.push(key);
        continue;
      }
      try {
        const parsed = JSON.parse(raw) as Partial<StoredDraftPayload>;
        if (
          typeof parsed.updatedAt !== 'number' ||
          nowMs - parsed.updatedAt > MAX_DRAFT_AGE_MS
        ) {
          expiredKeys.push(key);
        }
      } catch {
        expiredKeys.push(key);
      }
    }
    for (const key of expiredKeys) {
      storage.removeItem(key);
    }
  } catch {
    return 0;
  }
  return expiredKeys.length;
}

export function savePracticeDraft(
  userId: string | null | undefined,
  attemptId: string | null | undefined,
  answers: Record<string, string>,
  nowMs: number = Date.now(),
  storage: StorageLike | null = getDefaultStorage(),
): boolean {
  if (!storage || !userId || !attemptId) return false;
  try {
    const payload: StoredDraftPayload = {
      answers,
      updatedAt: nowMs,
    };
    storage.setItem(buildDraftStorageKey(userId, attemptId), JSON.stringify(payload));
    return true;
  } catch {
    return false;
  }
}

export function loadPracticeDraft(
  userId: string | null | undefined,
  attemptId: string | null | undefined,
  nowMs: number = Date.now(),
  storage: StorageLike | null = getDefaultStorage(),
): Record<string, string> | null {
  if (!storage || !userId || !attemptId) return null;
  pruneExpiredDrafts(nowMs, storage);
  const key = buildDraftStorageKey(userId, attemptId);
  try {
    const raw = storage.getItem(key);
    if (!raw) return null;
    const parsed = JSON.parse(raw) as Partial<StoredDraftPayload>;
    if (
      !parsed ||
      typeof parsed.updatedAt !== 'number' ||
      nowMs - parsed.updatedAt > MAX_DRAFT_AGE_MS ||
      !parsed.answers ||
      typeof parsed.answers !== 'object'
    ) {
      storage.removeItem(key);
      return null;
    }
    return { ...parsed.answers };
  } catch {
    return null;
  }
}

export function clearPracticeDraft(
  userId: string | null | undefined,
  attemptId: string | null | undefined,
  storage: StorageLike | null = getDefaultStorage(),
): void {
  if (!storage || !userId || !attemptId) return;
  try {
    storage.removeItem(buildDraftStorageKey(userId, attemptId));
  } catch {
    // Ignore storage quota/security errors
  }
}
