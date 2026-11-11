import test from 'node:test';
import assert from 'node:assert/strict';
import { resolveConversationType } from '../types/chat';
import { mapQuizPresetToBackend, formatQuizPresetLabel } from '../types/questionBanks';

// 1. Kiểm tra Document status contract
test('Document status contract: "embedded" is ready, pending/processing are in-progress', () => {
  const documents = [
    { id: '1', title: 'Doc 1', status: 'embedded' },
    { id: '2', title: 'Doc 2', status: 'processing' },
    { id: '3', title: 'Doc 3', status: 'pending' },
    { id: '4', title: 'Doc 4', status: 'failed' },
  ];

  // Lọc tài liệu sẵn sàng (chỉ embedded)
  const readyDocs = documents.filter((d) => d.status === 'embedded');
  assert.equal(readyDocs.length, 1);
  assert.equal(readyDocs[0].id, '1');

  // Lọc tài liệu đang xử lý (pending hoặc processing)
  const inProgressDocs = documents.filter((d) => d.status === 'processing' || d.status === 'pending');
  assert.equal(inProgressDocs.length, 2);

  // Không dùng chuỗi 'ready'
  const legacyReady = documents.filter((d) => d.status === 'ready');
  assert.equal(legacyReady.length, 0);
});

// 2. Kiểm tra Course Summary contract: null, generating, completed
test('Course Summary contract: data null is absent, generating triggers polling, completed is displayable', () => {
  const handleSummaryStatus = (summary: { status?: string; overview?: string } | null) => {
    if (!summary) {
      return { isPresent: false, isGenerating: false, isCompleted: false, shouldPoll: false };
    }
    if (summary.status === 'generating') {
      return { isPresent: true, isGenerating: true, isCompleted: false, shouldPoll: true };
    }
    if (summary.status === 'completed' && summary.overview) {
      return { isPresent: true, isGenerating: false, isCompleted: true, shouldPoll: false };
    }
    return { isPresent: true, isGenerating: false, isCompleted: false, shouldPoll: false };
  };

  // Case 1: data = null
  const nullCase = handleSummaryStatus(null);
  assert.equal(nullCase.isPresent, false);
  assert.equal(nullCase.isCompleted, false);
  assert.equal(nullCase.shouldPoll, false);

  // Case 2: status = generating
  const generatingCase = handleSummaryStatus({ status: 'generating', overview: '' });
  assert.equal(generatingCase.isPresent, true);
  assert.equal(generatingCase.isGenerating, true);
  assert.equal(generatingCase.isCompleted, false);
  assert.equal(generatingCase.shouldPoll, true);

  // Case 3: status = completed
  const completedCase = handleSummaryStatus({ status: 'completed', overview: 'Tổng quan môn học' });
  assert.equal(completedCase.isPresent, true);
  assert.equal(completedCase.isGenerating, false);
  assert.equal(completedCase.isCompleted, true);
  assert.equal(completedCase.shouldPoll, false);
});

// 3. Kiểm tra Payment status contract & polling termination
test('Payment status contract: polling stops on terminal statuses, completed/paid are success', () => {
  const TERMINAL_PAYMENT_STATUSES = new Set(['completed', 'paid', 'failed', 'cancelled', 'expired']);
  const SUCCESS_PAYMENT_STATUSES = new Set(['completed', 'paid']);

  const shouldContinuePolling = (status: string) => !TERMINAL_PAYMENT_STATUSES.has(status);
  const isPaymentSuccessful = (status: string) => SUCCESS_PAYMENT_STATUSES.has(status);

  // Pending continues polling
  assert.equal(shouldContinuePolling('pending'), true);

  // Terminal statuses stop polling
  assert.equal(shouldContinuePolling('completed'), false);
  assert.equal(shouldContinuePolling('paid'), false);
  assert.equal(shouldContinuePolling('failed'), false);
  assert.equal(shouldContinuePolling('cancelled'), false);
  assert.equal(shouldContinuePolling('expired'), false);

  // Success definition
  assert.equal(isPaymentSuccessful('completed'), true);
  assert.equal(isPaymentSuccessful('paid'), true);
  assert.equal(isPaymentSuccessful('failed'), false);
  assert.equal(isPaymentSuccessful('cancelled'), false);
  assert.equal(isPaymentSuccessful('expired'), false);
});

// 4. Kiểm tra Practice Attempt status & background grading support across all 6 statuses
test('Practice Attempt contract: in_progress, submitted, grading, graded, failed, and grading_failed', () => {
  const evaluateAttempt = (attempt: { status: string; graded_at?: string | null }) => {
    const isGraded = attempt.status === 'graded' || Boolean(attempt.graded_at);
    const isBackgroundGrading = attempt.status === 'grading' || (!isGraded && attempt.graded_at === null && attempt.status === 'submitted');
    const isInProgress = attempt.status === 'in_progress' && !attempt.graded_at;
    const isFailed = attempt.status === 'failed' || attempt.status === 'grading_failed';
    const canRegrade = attempt.status === 'grading_failed' || attempt.status === 'failed';
    return { isGraded, isBackgroundGrading, isInProgress, isFailed, canRegrade };
  };

  // 1. in_progress
  const inProgress = evaluateAttempt({ status: 'in_progress', graded_at: null });
  assert.equal(inProgress.isInProgress, true);
  assert.equal(inProgress.isGraded, false);
  assert.equal(inProgress.canRegrade, false);

  // 2. submitted
  const submitted = evaluateAttempt({ status: 'submitted', graded_at: null });
  assert.equal(submitted.isBackgroundGrading, true);
  assert.equal(submitted.isGraded, false);

  // 3. grading
  const bgGrading = evaluateAttempt({ status: 'grading', graded_at: null });
  assert.equal(bgGrading.isBackgroundGrading, true);
  assert.equal(bgGrading.isGraded, false);
  assert.equal(bgGrading.canRegrade, false);

  // 4. graded
  const graded = evaluateAttempt({ status: 'graded', graded_at: '2026-11-10T12:00:00Z' });
  assert.equal(graded.isGraded, true);
  assert.equal(graded.isBackgroundGrading, false);
  assert.equal(graded.canRegrade, false);

  // 5. grading_failed
  const gradingFailed = evaluateAttempt({ status: 'grading_failed', graded_at: null });
  assert.equal(gradingFailed.isFailed, true);
  assert.equal(gradingFailed.canRegrade, true);
  assert.equal(gradingFailed.isGraded, false);

  // 6. failed
  const failed = evaluateAttempt({ status: 'failed', graded_at: null });
  assert.equal(failed.isFailed, true);
  assert.equal(failed.canRegrade, true);
});

// 5. Kiểm tra Chat conversation_type mapping contract (Bug #1)
test('Chat conversation_type contract: courseId maps to "rag", no course maps to "general", never "course_qa"', () => {
  assert.equal(resolveConversationType(null), 'general');
  assert.equal(resolveConversationType(''), 'general');
  assert.equal(resolveConversationType('all'), 'general');
  assert.equal(resolveConversationType('68237b55-7d23-4df0-ad93-bcf5d5e9bf56'), 'rag');

  // Must only be 'general' or 'rag'
  const validTypes = new Set(['general', 'rag']);
  assert.ok(validTypes.has(resolveConversationType(null)));
  assert.ok(validTypes.has(resolveConversationType('some-uuid')));
  assert.ok(!validTypes.has('course_qa'));
});

// 6. Kiểm tra Quiz preset mapping contract (Bug #2)
test('Quiz preset contract: maps chapter_quiz->chapter_review, midterm_exam->midterm, final_exam->final', () => {
  assert.equal(mapQuizPresetToBackend('chapter_quiz'), 'chapter_review');
  assert.equal(mapQuizPresetToBackend('chapter_review'), 'chapter_review');
  assert.equal(mapQuizPresetToBackend('midterm_exam'), 'midterm');
  assert.equal(mapQuizPresetToBackend('midterm'), 'midterm');
  assert.equal(mapQuizPresetToBackend('final_exam'), 'final');
  assert.equal(mapQuizPresetToBackend('final'), 'final');
  assert.equal(mapQuizPresetToBackend('unknown_preset'), 'midterm');

  // Backend valid patterns strictly: ^(chapter_review|midterm|final)$
  const backendRegex = /^(chapter_review|midterm|final)$/;
  assert.ok(backendRegex.test(mapQuizPresetToBackend('chapter_quiz')));
  assert.ok(backendRegex.test(mapQuizPresetToBackend('midterm_exam')));
  assert.ok(backendRegex.test(mapQuizPresetToBackend('final_exam')));

  // Label formatting
  assert.equal(formatQuizPresetLabel('chapter_review'), 'Ôn tập chương');
  assert.equal(formatQuizPresetLabel('midterm'), 'Giữa kỳ');
  assert.equal(formatQuizPresetLabel('final'), 'Cuối kỳ');
  assert.equal(formatQuizPresetLabel(null), 'Đề tổng hợp');
});
