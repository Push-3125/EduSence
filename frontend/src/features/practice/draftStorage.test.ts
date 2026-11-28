import assert from 'node:assert/strict';
import fs from 'node:fs';
import path from 'node:path';
import { afterEach, beforeEach, describe, it } from 'node:test';
import type { AttemptDetailDTO } from '../../types';
import {
  clearPracticeDraft,
  findInProgressAttemptForBank,
  formatBankDisplayTitle,
  getBankChapterScopeLabel,
  getBankPracticeState,
  loadPracticeDraft,
  mergeServerAndLocalAnswers,
  savePracticeDraft,
} from './draftStorage';

class MemoryStorage implements Storage {
  private store = new Map<string, string>();
  get length(): number {
    return this.store.size;
  }
  clear(): void {
    this.store.clear();
  }
  getItem(key: string): string | null {
    return this.store.has(key) ? this.store.get(key)! : null;
  }
  key(index: number): string | null {
    return Array.from(this.store.keys())[index] ?? null;
  }
  removeItem(key: string): void {
    this.store.delete(key);
  }
  setItem(key: string, value: string): void {
    this.store.set(key, value);
  }
}

function makeAttempt(overrides: Partial<AttemptDetailDTO>): AttemptDetailDTO {
  return {
    id: overrides.id ?? 'att-1',
    user_id: overrides.user_id ?? 'user-1',
    bank_id: overrides.bank_id ?? 'bank-1',
    bank_name: overrides.bank_name ?? 'Đề ôn tập',
    status: overrides.status ?? 'in_progress',
    total_score: overrides.total_score ?? null,
    max_score: overrides.max_score ?? 10,
    started_at: overrides.started_at ?? '2026-11-28T08:00:00.000Z',
    updated_at: overrides.updated_at ?? null,
    submitted_at: overrides.submitted_at ?? null,
    graded_at: overrides.graded_at ?? null,
    questions: overrides.questions ?? [],
    results: overrides.results ?? [],
  };
}

describe('Practice draft persistence & bank status priority', () => {
  const originalWindow = globalThis.window;

  beforeEach(() => {
    const storage = new MemoryStorage();
    Object.defineProperty(globalThis, 'window', {
      value: { localStorage: storage },
      configurable: true,
      writable: true,
    });
  });

  afterEach(() => {
    Object.defineProperty(globalThis, 'window', {
      value: originalWindow,
      configurable: true,
      writable: true,
    });
  });

  it('saves, loads, scopes by userId, and clears local practice drafts', () => {
    savePracticeDraft('user-a', 'att-100', { q1: 'A. Stack', q2: 'LIFO' }, 'bank-1');

    const loadedA = loadPracticeDraft('user-a', 'att-100');
    assert.ok(loadedA);
    assert.equal(loadedA.answers.q1, 'A. Stack');
    assert.equal(loadedA.answers.q2, 'LIFO');
    assert.equal(loadedA.bankId, 'bank-1');

    // Tenant isolation in localStorage key
    assert.equal(loadPracticeDraft('user-b', 'att-100'), null);

    clearPracticeDraft('user-a', 'att-100');
    assert.equal(loadPracticeDraft('user-a', 'att-100'), null);
  });

  it('merges server and local answers preferring newer local edits and requesting sync', () => {
    const serverTime = '2026-11-28T08:00:00.000Z';
    const localTime = Date.parse('2026-11-28T08:05:00.000Z');

    const merged = mergeServerAndLocalAnswers({
      serverResults: [
        { id: 'r1', attempt_id: 'att-1', question_id: 'q1', answer_text: 'A. Cũ' },
        { id: 'r2', attempt_id: 'att-1', question_id: 'q2', answer_text: null },
      ],
      serverUpdatedAt: serverTime,
      localDraft: {
        attemptId: 'att-1',
        answers: { q1: 'B. Mới', q2: 'Tự luận đang viết dở' },
        updatedAt: localTime,
      },
    });

    assert.equal(merged.answers.q1, 'B. Mới');
    assert.equal(merged.answers.q2, 'Tự luận đang viết dở');
    assert.equal(merged.needsSync, true);
  });

  it('prefers server answers when server updated_at is strictly newer than stale local draft', () => {
    const merged = mergeServerAndLocalAnswers({
      serverResults: [
        { id: 'r1', attempt_id: 'att-1', question_id: 'q1', answer_text: 'C. Từ thiết bị khác' },
      ],
      serverUpdatedAt: '2026-11-28T09:00:00.000Z',
      localDraft: {
        attemptId: 'att-1',
        answers: { q1: 'A. Cũ trên máy này' },
        updatedAt: Date.parse('2026-11-28T08:00:00.000Z'),
      },
    });

    assert.equal(merged.answers.q1, 'C. Từ thiết bị khác');
    assert.equal(merged.needsSync, false);
  });

  it('classifies bank status and priority order: Tiếp tục (0) -> Làm bài (1) -> Hoàn thành (2)', () => {
    const attempts: AttemptDetailDTO[] = [
      makeAttempt({
        id: 'att-done',
        bank_id: 'bank-completed',
        status: 'graded',
        total_score: 8.5,
        graded_at: '2026-11-28T08:30:00.000Z',
      }),
      makeAttempt({
        id: 'att-wip',
        bank_id: 'bank-continue',
        status: 'in_progress',
        updated_at: '2026-11-28T09:00:00.000Z',
      }),
      // Bank that was completed before, then user started a retake -> must be 'continue' (priority 0)
      makeAttempt({
        id: 'att-old-graded',
        bank_id: 'bank-retake-wip',
        status: 'graded',
        graded_at: '2026-11-28T07:00:00.000Z',
      }),
      makeAttempt({
        id: 'att-new-wip',
        bank_id: 'bank-retake-wip',
        status: 'in_progress',
        started_at: '2026-11-28T09:10:00.000Z',
      }),
    ];

    const stateContinue = getBankPracticeState(attempts, 'bank-continue');
    const stateStart = getBankPracticeState(attempts, 'bank-never-tried');
    const stateCompleted = getBankPracticeState(attempts, 'bank-completed');
    const stateRetakeWip = getBankPracticeState(attempts, 'bank-retake-wip');

    assert.equal(stateContinue.status, 'continue');
    assert.equal(stateContinue.priority, 0);
    assert.equal(findInProgressAttemptForBank(attempts, 'bank-continue')?.id, 'att-wip');

    assert.equal(stateStart.status, 'start');
    assert.equal(stateStart.priority, 1);

    assert.equal(stateCompleted.status, 'completed');
    assert.equal(stateCompleted.priority, 2);
    assert.equal(stateCompleted.latestGradedAttempt?.id, 'att-done');

    assert.equal(stateRetakeWip.status, 'continue');
    assert.equal(stateRetakeWip.priority, 0);
    assert.equal(stateRetakeWip.inProgressAttempt?.id, 'att-new-wip');

    const sorted = [stateCompleted, stateStart, stateContinue].sort(
      (a, b) => a.priority - b.priority
    );
    assert.deepEqual(
      sorted.map((s) => s.status),
      ['continue', 'start', 'completed']
    );
  });

  it('enforces DOCX-only export and answer gating in PracticePage and PracticeAttemptPage templates', () => {
    const practicePage = fs.readFileSync(
      path.resolve(process.cwd(), 'src/features/practice/PracticePage.vue'),
      'utf8'
    );
    const attemptPage = fs.readFileSync(
      path.resolve(process.cwd(), 'src/features/practice/PracticeAttemptPage.vue'),
      'utf8'
    );

    // PracticePage: no PDF export buttons; with_answers gated by completed status
    assert.ok(!practicePage.includes('PDF đề bài'), 'PracticePage modal must remove PDF button');
    assert.ok(!practicePage.includes('DOCX đáp án'), 'PracticePage modal must remove DOCX answers button');
    assert.ok(!practicePage.includes("handleExportBank(row.bank.id, 'pdf'"), 'PracticePage row must remove PDF export');
    assert.ok(
      practicePage.includes("v-if=\"row.practiceState.status === 'completed'\""),
      'PracticePage must gate DOCX with_answers strictly behind completed status'
    );
    assert.ok(
      !practicePage.includes('Đang làm dở'),
      'PracticePage must NOT render inline Đang làm dở status tag next to bank title'
    );
    assert.ok(
      !practicePage.includes('DOCX đề bài') && !practicePage.includes('DOCX có đáp án'),
      'PracticePage export buttons must label Đề bài / Đáp án without DOCX prefix'
    );
    assert.ok(
      practicePage.includes('<span>Đề bài</span>') &&
        practicePage.includes('<span>Đáp án</span>') &&
        practicePage.includes('md:grid-cols-2'),
      'PracticePage must render aligned 2-slot Đề bài / Đáp án export columns'
    );
    assert.ok(
      practicePage.includes("'Tiếp tục'") &&
        practicePage.includes("'Xem kết quả'") &&
        practicePage.includes("'warning'") &&
        practicePage.includes("'success'") &&
        practicePage.includes('!border-black'),
      'PracticePage must display soft-yellow Tiếp tục, green Xem kết quả, and Làm bài with black borders'
    );

    // PracticeAttemptPage: no PDF export; Đề bài while in progress, Đề bài & Đáp án when graded
    assert.ok(!attemptPage.includes('Xuất PDF'), 'PracticeAttemptPage must remove Xuất PDF button');
    assert.ok(
      !attemptPage.includes('Xuất DOCX đề bài') && !attemptPage.includes('Xuất DOCX có đáp án'),
      'PracticeAttemptPage export buttons must label Đề bài / Đáp án without DOCX prefix'
    );
    assert.ok(
      attemptPage.includes('Đề bài') && attemptPage.includes('Đáp án'),
      'PracticeAttemptPage must offer Đề bài and Đáp án export buttons'
    );
    assert.ok(
      attemptPage.includes('savePracticeDraft') && attemptPage.includes('onBeforeRouteLeave'),
      'PracticeAttemptPage must auto-save drafts locally and flush on leave'
    );
  });

  it('appends missing chapter scope to custom bank title while preserving AI titles that already include chapters', () => {
    const bankWithoutChaptersInTitle = {
      name: 'Bộ câu hỏi luyện tập SPQM - Mức độ trung bình',
      bank_type: 'custom',
      chapter_index: null,
      chapter_name: 'Chương 1 & 2',
      questions: [
        { id: 'q1', question_type: 'multiple_choice', content: 'Q1', chapter_index: 1 },
        { id: 'q2', question_type: 'multiple_choice', content: 'Q2', chapter_index: 2 },
      ],
    };

    assert.equal(getBankChapterScopeLabel(bankWithoutChaptersInTitle).label, 'Chương 1 & 2');
    assert.equal(
      formatBankDisplayTitle(bankWithoutChaptersInTitle, 'custom'),
      'Bộ câu hỏi luyện tập SPQM - Mức độ trung bình (Chương 1 & 2)'
    );

    const bankAlreadyHavingChapters = {
      ...bankWithoutChaptersInTitle,
      name: 'Bộ câu hỏi luyện tập SPQM - Chương 1 & 2',
    };
    assert.equal(
      formatBankDisplayTitle(bankAlreadyHavingChapters, 'custom'),
      'Bộ câu hỏi luyện tập SPQM - Chương 1 & 2'
    );

    const bankMissingSecondChapter = {
      ...bankWithoutChaptersInTitle,
      name: 'Đề ôn tập SPQM Chương 1',
    };
    assert.equal(
      formatBankDisplayTitle(bankMissingSecondChapter, 'custom'),
      'Đề ôn tập SPQM Chương 1 (Chương 1 & 2)'
    );
  });
});
