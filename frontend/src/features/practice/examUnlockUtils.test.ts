import test from 'node:test';
import assert from 'node:assert/strict';
import {
  getCompletedBankIds,
  getExamUnlockStatus,
  type AttemptLike,
  type ChapterUnlockLike,
} from './examUnlockUtils';
import type { PracticeQuestionBankDTO } from '../../types';

function makeBank(overrides: Partial<PracticeQuestionBankDTO>): PracticeQuestionBankDTO {
  return {
    id: 'b-1',
    user_id: 'user-1',
    name: 'Test Bank',
    course_id: 'course-1',
    bank_type: 'chapter',
    preset_type: 'chapter_review',
    created_at: '2026-11-18T00:00:00Z',
    updated_at: '2026-11-18T00:00:00Z',
    ...overrides,
  };
}

test('QĐ #1 & BS-06: midterm (Bài ôn tập) is always unlocked regardless of chapter progress', () => {
  const chapterBanks = [1, 2, 3].map((idx) =>
    makeBank({ id: `ch-${idx}`, chapter_index: idx }),
  );
  const midterm = makeBank({ id: 'mid', bank_type: 'course_preset', preset_type: 'midterm' });
  const allBanks = [...chapterBanks, midterm];
  const pendingChapters: ChapterUnlockLike[] = [
    { chapter_index: 1, status: 'pending', has_summary: false },
    { chapter_index: 2, status: 'pending', has_summary: false },
    { chapter_index: 3, status: 'pending', has_summary: false },
  ];

  const status = getExamUnlockStatus(midterm, allBanks, new Set(), pendingChapters);
  assert.equal(status.isLocked, false);
  assert.equal(status.lockReason, null);
});

test('QĐ #1: final (Bài tập tổng kết) requires 100% chapters summarized AND final chapter exercise completed', () => {
  const chapterBanks = [1, 2, 3].map((idx) =>
    makeBank({ id: `ch-${idx}`, chapter_index: idx }),
  );
  const finalBank = makeBank({ id: 'fin', bank_type: 'course_preset', preset_type: 'final' });
  const allBanks = [...chapterBanks, finalBank];

  // Case 1: Only 2/3 chapters summarized even if ch-3 exercise done -> locked
  const partialSummary: ChapterUnlockLike[] = [
    { chapter_index: 1, status: 'completed', has_summary: true },
    { chapter_index: 2, status: 'pending', has_summary: false },
    { chapter_index: 3, status: 'completed', has_summary: true },
  ];
  const lockedBySummary = getExamUnlockStatus(finalBank, allBanks, new Set(['ch-3']), partialSummary);
  assert.equal(lockedBySummary.isLocked, true);
  assert.match(lockedBySummary.lockReason ?? '', /tóm tắt đủ toàn bộ 3 chương/i);

  // Case 2: All 3 chapters summarized, but only ch-1 & ch-2 exercises completed (missing ch-3) -> locked
  const allSummarized: ChapterUnlockLike[] = [
    { chapter_index: 1, status: 'completed', has_summary: true },
    { chapter_index: 2, status: 'completed', has_summary: true },
    { chapter_index: 3, status: 'completed', has_summary: true },
  ];
  const lockedByLastChapter = getExamUnlockStatus(
    finalBank,
    allBanks,
    new Set(['ch-1', 'ch-2']),
    allSummarized,
  );
  assert.equal(lockedByLastChapter.isLocked, true);
  assert.match(lockedByLastChapter.lockReason ?? '', /Chương 3/i);

  // Case 3: All 3 chapters summarized AND final chapter (ch-3) exercise completed -> unlocked!
  const unlocked = getExamUnlockStatus(finalBank, allBanks, new Set(['ch-3']), allSummarized);
  assert.equal(unlocked.isLocked, false);
  assert.equal(unlocked.lockReason, null);
});

test('getCompletedBankIds counts submitted, grading, graded, and pending_regrade attempts', () => {
  const attempts: AttemptLike[] = [
    { bank_id: 'ch-1', status: 'in_progress' },
    { bank_id: 'ch-2', status: 'submitted' },
    { bank_id: 'ch-3', status: 'grading' },
    { question_bank_id: 'ch-4', status: 'graded' },
    { bank_id: 'ch-5', status: 'pending_regrade' },
  ];
  const ids = getCompletedBankIds(attempts);
  assert.equal(ids.has('ch-1'), false);
  assert.equal(ids.has('ch-2'), true);
  assert.equal(ids.has('ch-3'), true);
  assert.equal(ids.has('ch-4'), true);
  assert.equal(ids.has('ch-5'), true);
});
