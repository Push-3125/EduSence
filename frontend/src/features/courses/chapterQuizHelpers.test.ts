import { describe, it } from 'node:test';
import assert from 'node:assert/strict';
import fs from 'node:fs';
import path from 'node:path';
import {
  buildChapterBankVersionMap,
  formatChapterBankDisplayTitle,
  getChapterExerciseButtonState,
  sanitizeQuestionCount,
} from './chapterQuizHelpers';

function readSrc(relPath: string): string {
  return fs.readFileSync(path.resolve(process.cwd(), 'src', relPath), 'utf8');
}

describe('T-M04 ChapterDetailPage 4-state exercise button lifecycle (BS-10, YC 11, Audit #30)', () => {
  it('State 1 (hidden): hides button when summary is missing, pending, or generating', () => {
    assert.equal(
      getChapterExerciseButtonState({
        hasDetailedSummary: false,
        chapterStatus: 'pending',
        chapterBanks: [],
        attempts: [],
      }).mode,
      'hidden',
    );
    assert.equal(
      getChapterExerciseButtonState({
        hasDetailedSummary: true,
        chapterStatus: 'generating',
        chapterBanks: [],
        attempts: [],
      }).mode,
      'hidden',
    );
    assert.equal(
      getChapterExerciseButtonState({
        hasDetailedSummary: true,
        chapterStatus: 'completed',
        isSummarizing: true,
        chapterBanks: [{ id: 'bank-1' }],
        attempts: [],
      }).mode,
      'hidden',
    );
  });

  it('State 2 (create_first): shows Tạo bài tập when summarized with 0 banks', () => {
    const state = getChapterExerciseButtonState({
      hasDetailedSummary: true,
      chapterStatus: 'completed',
      chapterBanks: [],
      attempts: [],
    });
    assert.equal(state.mode, 'create_first');
    assert.equal(state.label, 'Tạo bài tập');
    assert.equal(state.targetBankId, null);
  });

  it('State 3 (start_now): shows Làm bài ngay when latest bank has 0 attempts', () => {
    const state = getChapterExerciseButtonState({
      hasDetailedSummary: true,
      chapterStatus: 'completed',
      chapterBanks: [
        { id: 'bank-old', created_at: '2026-11-29T01:00:00Z' },
        { id: 'bank-new', created_at: '2026-11-30T01:00:00Z' },
      ],
      attempts: [{ id: 'att-old', bank_id: 'bank-old', status: 'graded' }],
    });
    assert.equal(state.mode, 'start_now');
    assert.equal(state.label, 'Làm bài ngay');
    assert.equal(state.targetBankId, 'bank-new');
    assert.equal(state.existingBanksCount, 2);
  });

  it('State 4 (create_new): transitions to Tạo bài tập mới once latest bank has an attempt and exposes active resumeAttemptId', () => {
    const gradedState = getChapterExerciseButtonState({
      hasDetailedSummary: true,
      chapterStatus: 'completed',
      chapterBanks: [{ id: 'bank-1', created_at: '2026-11-30T01:00:00Z' }],
      attempts: [{ id: 'att-1', bank_id: 'bank-1', status: 'graded' }],
    });
    assert.equal(gradedState.mode, 'create_new');
    assert.equal(gradedState.label, 'Tạo bài tập mới');
    assert.equal(gradedState.resumeAttemptId, null);

    const activeState = getChapterExerciseButtonState({
      hasDetailedSummary: true,
      chapterStatus: 'completed',
      chapterBanks: [{ id: 'bank-1', created_at: '2026-11-30T01:00:00Z' }],
      attempts: [{ id: 'att-active', bank_id: 'bank-1', status: 'in_progress' }],
    });
    assert.equal(activeState.mode, 'create_new');
    assert.equal(activeState.label, 'Tạo bài tập mới');
    assert.equal(activeState.resumeAttemptId, 'att-active');
  });

  it('sanitizes decimal, negative, NaN, and over-limit question counts safely', () => {
    assert.equal(sanitizeQuestionCount(5.8, 30), 5);
    assert.equal(sanitizeQuestionCount(-3, 30), 0);
    assert.equal(sanitizeQuestionCount(Number.NaN, 30), 0);
    assert.equal(sanitizeQuestionCount(45, 30), 30);
  });

  it('assigns concise sequential chapter versions for both legacy and versioned banks', () => {
    const banks = [
      {
        id: 'b1',
        course_id: 'c1',
        bank_type: 'chapter',
        preset_type: 'chapter_review',
        chapter_index: 1,
        name: '[Môn A] Chương 1: Đề cũ 1',
        created_at: '2026-11-29T01:00:00Z',
      },
      {
        id: 'b2',
        course_id: 'c1',
        bank_type: 'chapter',
        preset_type: 'chapter_review',
        chapter_index: 1,
        name: '[Môn A] Chương 1: Đề cũ 2',
        created_at: '2026-11-29T02:00:00Z',
      },
      {
        id: 'b3',
        course_id: 'c1',
        bank_type: 'chapter',
        preset_type: 'chapter_review',
        chapter_index: 1,
        name: 'Chương 1: Phiên bản 3',
        created_at: '2026-11-30T01:00:00Z',
      },
    ];
    const vMap = buildChapterBankVersionMap(banks);
    assert.equal(formatChapterBankDisplayTitle(banks[0], vMap), 'Chương 1: Phiên bản 1');
    assert.equal(formatChapterBankDisplayTitle(banks[1], vMap), 'Chương 1: Phiên bản 2');
    assert.equal(formatChapterBankDisplayTitle(banks[2], vMap), 'Chương 1: Phiên bản 3');
  });

  it('verifies BS-04 (no Bổ sung CLO link) and ChapterQuizConfigModal integration on ChapterDetailPage', () => {
    const chapterPage = readSrc('features/courses/ChapterDetailPage.vue');
    assert.ok(chapterPage.includes('getChapterExerciseButtonState'));
    assert.ok(chapterPage.includes('ChapterQuizConfigModal'));
    assert.ok(!chapterPage.includes('Bổ sung CLO'), 'BS-04: must not render Bổ sung CLO link');
    assert.ok(!chapterPage.includes('Thêm CLO'), 'BS-04: must not render Thêm CLO link');
    assert.ok(!chapterPage.includes('Đã tạo xong:'), 'Must not render redundant green newlyCreatedBank banner');
    assert.ok(!chapterPage.includes('Tiếp tục làm bài'), 'Must not render Tiếp tục làm bài next to Tạo bài tập mới');
  });
});

describe('T-M05 DocumentsPage read-only management compliance (BS-09)', () => {
  it('removes upload dropzone, role upload selector, upload modal, and upload queue tray while preserving management controls', () => {
    const docsPage = readSrc('features/documents/DocumentsPage.vue');
    assert.ok(!docsPage.includes('DropzoneArea'), 'BS-09: must remove DropzoneArea from DocumentsPage');
    assert.ok(!docsPage.includes('UploadQueueTray'), 'BS-09: must remove UploadQueueTray from DocumentsPage');
    assert.ok(!docsPage.includes('useUploadQueue'), 'BS-09: must remove useUploadQueue from DocumentsPage');
    assert.ok(!docsPage.includes('openUploadModal'), 'BS-09: must remove upload modal trigger from DocumentsPage');
    assert.ok(!docsPage.includes('Tải tài liệu mới lên'), 'BS-09: must remove Tải tài liệu mới lên button');
    assert.ok(docsPage.includes('Vào khóa học'), 'BS-09: must preserve Vào khóa học navigation link');
    assert.ok(docsPage.includes('DocumentItemCard'), 'BS-09: must preserve DocumentItemCard management list');
  });
});
