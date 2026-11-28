import test from 'node:test';
import assert from 'node:assert/strict';
import type { PracticeQuestionBankDTO } from '../../types';
import {
  findChapterExerciseBank,
  getChapterExerciseButtonState,
} from './chapterQuizHelpers';

function makeBank(overrides: Partial<PracticeQuestionBankDTO> = {}): PracticeQuestionBankDTO {
  return {
    id: 'bank-1',
    user_id: 'user-1',
    course_id: 'course-1',
    name: 'Chương 1',
    bank_type: 'chapter',
    preset_type: 'chapter_review',
    status: 'ACTIVE',
    question_count: 12,
    chapter_index: 1,
    chapter_name: 'Giới thiệu',
    created_at: '2026-11-28T10:00:00Z',
    updated_at: '2026-11-28T10:00:00Z',
    ...overrides,
  };
}

test('findChapterExerciseBank matches active chapter_review bank by chapter_index', () => {
  const ch1 = makeBank({ id: 'b-ch1', chapter_index: 1, created_at: '2026-11-28T10:00:00Z' });
  const ch2 = makeBank({ id: 'b-ch2', chapter_index: 2, created_at: '2026-11-28T11:00:00Z' });
  const midterm = makeBank({
    id: 'b-mid',
    bank_type: 'course',
    preset_type: 'midterm',
    chapter_index: 1,
  });

  const found = findChapterExerciseBank([midterm, ch2, ch1], { id: 'c1', chapter_index: 1 });
  assert.equal(found?.id, 'b-ch1');
});

test('findChapterExerciseBank ignores empty or inactive banks and returns latest matching bank', () => {
  const emptyBank = makeBank({ id: 'b-empty', question_count: 0, questions: [] });
  const olderBank = makeBank({ id: 'b-old', created_at: '2026-11-28T09:00:00Z' });
  const newerBank = makeBank({ id: 'b-new', created_at: '2026-11-28T12:00:00Z' });

  const found = findChapterExerciseBank([emptyBank, olderBank, newerBank], {
    id: 'c1',
    chapter_index: 1,
  });
  assert.equal(found?.id, 'b-new');
});

test('getChapterExerciseButtonState hides button when unsummarized or summarizing', () => {
  assert.equal(
    getChapterExerciseButtonState({
      hasDetailedSummary: false,
      isSummarizing: false,
      existingBank: null,
    }),
    'hidden',
  );
  assert.equal(
    getChapterExerciseButtonState({
      hasDetailedSummary: true,
      isSummarizing: true,
      existingBank: makeBank(),
    }),
    'hidden',
  );
});

test('getChapterExerciseButtonState transitions from create to practice once exercise exists', () => {
  assert.equal(
    getChapterExerciseButtonState({
      hasDetailedSummary: true,
      isSummarizing: false,
      existingBank: null,
    }),
    'create',
  );
  assert.equal(
    getChapterExerciseButtonState({
      hasDetailedSummary: true,
      isSummarizing: false,
      existingBank: makeBank(),
    }),
    'practice',
  );
});
