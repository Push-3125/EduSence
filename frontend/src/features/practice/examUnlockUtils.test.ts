import test from 'node:test';
import assert from 'node:assert/strict';
import { getCompletedBankIds, getExamUnlockStatus, type AttemptLike } from './examUnlockUtils';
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

test('odd 5 chapters: midterm unlocks after 3 completed chapter exercises, final after 5', () => {
  const chapters = [1, 2, 3, 4, 5].map((idx) =>
    makeBank({ id: `ch-${idx}`, chapter_index: idx })
  );
  const midterm = makeBank({ id: 'mid', bank_type: 'course_preset', preset_type: 'midterm' });
  const finalBank = makeBank({ id: 'fin', bank_type: 'course_preset', preset_type: 'final' });
  const allBanks = [...chapters, midterm, finalBank];

  // 2 completed -> midterm locked (needs 3), final locked (needs 5)
  const twoDone = new Set(['ch-1', 'ch-2']);
  const mid2 = getExamUnlockStatus(midterm, allBanks, twoDone);
  assert.equal(mid2.isLocked, true);
  assert.equal(mid2.requiredCount, 3);
  assert.equal(mid2.completedCount, 2);

  // 3 completed -> midterm unlocked, final still locked
  const threeDone = new Set(['ch-1', 'ch-2', 'ch-3']);
  const mid3 = getExamUnlockStatus(midterm, allBanks, threeDone);
  assert.equal(mid3.isLocked, false);
  const fin3 = getExamUnlockStatus(finalBank, allBanks, threeDone);
  assert.equal(fin3.isLocked, true);
  assert.equal(fin3.requiredCount, 5);

  // 5 completed -> final unlocked
  const fiveDone = new Set(['ch-1', 'ch-2', 'ch-3', 'ch-4', 'ch-5']);
  const fin5 = getExamUnlockStatus(finalBank, allBanks, fiveDone);
  assert.equal(fin5.isLocked, false);
});

test('getCompletedBankIds counts submitted, grading, and graded attempts only', () => {
  const attempts: AttemptLike[] = [
    { bank_id: 'ch-1', status: 'in_progress' },
    { bank_id: 'ch-2', status: 'submitted' },
    { bank_id: 'ch-3', status: 'grading' },
    { question_bank_id: 'ch-4', status: 'graded' },
  ];
  const ids = getCompletedBankIds(attempts);
  assert.equal(ids.has('ch-1'), false);
  assert.equal(ids.has('ch-2'), true);
  assert.equal(ids.has('ch-3'), true);
  assert.equal(ids.has('ch-4'), true);
});
