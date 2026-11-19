import { describe, it } from 'node:test';
import assert from 'node:assert/strict';
import fs from 'node:fs';
import path from 'node:path';
import { unwrapBankWithFallback } from '../../api/questionBanks';
import {
  DEFAULT_QUESTION_BANK_FALLBACK_MESSAGE,
  SYSTEM_PRESET_MATRICES,
  filterChaptersBySelectedDocs,
  shouldShowMode2ChapterScope,
  validateCustomQuestionConfig,
  type QuestionBankResponse,
} from '../../types/questionBanks';
import type { ChapterListItemData } from '../../types/courses';

const COURSE_ID = '22222222-2222-4222-8222-222222222221';
const DOC_1_ID = '44444444-4444-4444-8444-444444444441';
const DOC_2_ID = '44444444-4444-4444-8444-444444444442';
const CHAP_1_ID = '33333333-3333-4333-8333-333333333331';
const CHAP_2_ID = '33333333-3333-4333-8333-333333333332';

const SAMPLE_CHAPTERS: ChapterListItemData[] = [
  {
    id: CHAP_1_ID,
    chapter_index: 1,
    title: 'Độ phức tạp thuật toán',
    short_description: 'Big-O và phân tích đệ quy.',
    source_document_id: DOC_1_ID,
    status: 'ready',
    updated_at: '2026-10-01T00:00:00Z',
  },
  {
    id: CHAP_2_ID,
    chapter_index: 2,
    title: 'Cây tìm kiếm nhị phân & AVL',
    short_description: 'Cân bằng cây AVL.',
    source_document_id: DOC_2_ID,
    status: 'ready',
    updated_at: '2026-10-01T00:00:00Z',
  },
];

describe('Task 6.1 Frontend: 2-Mode 4-Step Question Generation, Fallback & 3-Tab Question Bank', () => {
  it('Mode 1 filters chapters by checked documents and validates 3 question type counts', () => {
    const allFiltered = filterChaptersBySelectedDocs(SAMPLE_CHAPTERS, [DOC_1_ID, DOC_2_ID]);
    assert.equal(allFiltered.length, 2);

    // Uncheck DOC_1_ID -> CHAP_1_ID immediately pruned
    const onlyDoc2 = filterChaptersBySelectedDocs(SAMPLE_CHAPTERS, [DOC_2_ID]);
    assert.deepEqual(
      onlyDoc2.map((c) => c.id),
      [CHAP_2_ID]
    );

    assert.equal(filterChaptersBySelectedDocs(SAMPLE_CHAPTERS, []).length, 0);

    assert.equal(
      validateCustomQuestionConfig({
        courseId: COURSE_ID,
        selectedDocIds: [DOC_1_ID],
        numMultipleChoice: 0,
        numShortAnswer: 0,
        numEssay: 0,
      }),
      false,
      'Total 0 questions must fail validation'
    );
    assert.equal(
      validateCustomQuestionConfig({
        courseId: COURSE_ID,
        selectedDocIds: [DOC_1_ID],
        numMultipleChoice: 10,
        numShortAnswer: 2,
        numEssay: 1,
      }),
      true
    );
    assert.equal(
      validateCustomQuestionConfig({
        courseId: COURSE_ID,
        selectedDocIds: [DOC_1_ID],
        numMultipleChoice: 51,
        numShortAnswer: 0,
        numEssay: 0,
      }),
      false,
      'numMultipleChoice > 50 must fail validation'
    );

    // Chapter-based Mode 1 validation
    assert.equal(
      validateCustomQuestionConfig({
        courseId: COURSE_ID,
        selectedChapterIds: [],
        numMultipleChoice: 10,
        numShortAnswer: 2,
        numEssay: 0,
      }),
      false,
      'Empty selectedChapterIds must fail validation'
    );
    assert.equal(
      validateCustomQuestionConfig({
        courseId: COURSE_ID,
        selectedChapterIds: [CHAP_1_ID],
        numMultipleChoice: 10,
        numShortAnswer: 2,
        numEssay: 0,
      }),
      true
    );
    assert.equal(
      validateCustomQuestionConfig({
        courseId: COURSE_ID,
        selectedChapterIds: [CHAP_1_ID],
        numMultipleChoice: 10,
        numShortAnswer: 21,
        numEssay: 0,
      }),
      false,
      'numShortAnswer > 20 must fail validation'
    );
    assert.equal(
      validateCustomQuestionConfig({
        courseId: COURSE_ID,
        selectedChapterIds: [CHAP_1_ID],
        numMultipleChoice: 10,
        numShortAnswer: 2,
        numEssay: 11,
      }),
      false,
      'numEssay > 10 must fail validation'
    );
  });

  it('Mode 2 shows chapter selection ONLY for chapter_review and hides it for midterm/final with exact SYSTEM_PRESET_MATRICES', () => {
    assert.equal(shouldShowMode2ChapterScope('chapter_review'), true);
    assert.equal(shouldShowMode2ChapterScope('midterm'), false);
    assert.equal(shouldShowMode2ChapterScope('final'), false);

    assert.equal(SYSTEM_PRESET_MATRICES.chapter_review.totalQuestions, 12);
    assert.equal(SYSTEM_PRESET_MATRICES.chapter_review.multipleChoice, 10);
    assert.equal(SYSTEM_PRESET_MATRICES.chapter_review.shortAnswer, 2);
    assert.equal(SYSTEM_PRESET_MATRICES.chapter_review.essay, 0);

    assert.equal(SYSTEM_PRESET_MATRICES.midterm.totalQuestions, 25);
    assert.equal(SYSTEM_PRESET_MATRICES.midterm.multipleChoice, 20);
    assert.equal(SYSTEM_PRESET_MATRICES.midterm.shortAnswer, 4);
    assert.equal(SYSTEM_PRESET_MATRICES.midterm.essay, 1);

    assert.equal(SYSTEM_PRESET_MATRICES.final.totalQuestions, 27);
    assert.equal(SYSTEM_PRESET_MATRICES.final.multipleChoice, 20);
    assert.equal(SYSTEM_PRESET_MATRICES.final.shortAnswer, 5);
    assert.equal(SYSTEM_PRESET_MATRICES.final.essay, 2);
  });

  it('unwraps is_fallback and fallback_message from QuestionBankResponse envelope for soft Fallback banner', () => {
    const envelope: QuestionBankResponse = {
      success: true,
      is_fallback: true,
      fallback_message: DEFAULT_QUESTION_BANK_FALLBACK_MESSAGE,
      data: {
        id: '88888888-8888-4888-8888-888888888881',
        user_id: '11111111-1111-4111-8111-111111111111',
        course_id: COURSE_ID,
        name: 'Đề tổng hợp từ Ngân hàng môn học',
        questions: [],
        created_at: '2026-10-01T00:00:00Z',
        updated_at: '2026-10-01T00:00:00Z',
      },
    };

    const unwrapped = unwrapBankWithFallback(envelope);
    assert.equal(unwrapped.is_fallback, true);
    assert.equal(unwrapped.fallback_message, DEFAULT_QUESTION_BANK_FALLBACK_MESSAGE);

    const practiceSource = fs.readFileSync(
      path.resolve(process.cwd(), 'src/features/practice/PracticePage.vue'),
      'utf8'
    );
    assert.ok(
      practiceSource.includes('bg-warning-container border border-warning-border'),
      'PracticePage.vue must render soft warning-container Fallback Banner on is_fallback'
    );
    assert.ok(
      practiceSource.includes('shouldShowMode2ChapterScope(preset)'),
      'PracticePage.vue must gate Mode 2 Step 3 chapter scope strictly via shouldShowMode2ChapterScope'
    );
    assert.ok(
      practiceSource.includes('lg:col-span-8') && practiceSource.includes('lg:col-span-4'),
      'PracticePage.vue Mode 1 must use 2-column asymmetric layout (lg:col-span-8 & lg:col-span-4)'
    );
    assert.ok(
      !practiceSource.includes('Bước 1') &&
        !practiceSource.includes('Bước 2') &&
        !practiceSource.includes('Bước 3') &&
        !practiceSource.includes('Bước 4'),
      'PracticePage.vue must NOT display Bước 1/2/3/4 badges'
    );
    assert.ok(
      !practiceSource.includes('QuestionBankTabs'),
      'PracticePage.vue must NOT embed QuestionBankTabs'
    );
    assert.ok(
      !practiceSource.includes('Lịch sử luyện tập') &&
        !practiceSource.includes('Lịch sử làm bài gần đây'),
      'PracticePage.vue must NOT include Lịch sử luyện tập or Lịch sử làm bài gần đây'
    );

    const courseDetailSource = fs.readFileSync(
      path.resolve(process.cwd(), 'src/features/courses/CourseDetailPage.vue'),
      'utf8'
    );
    assert.ok(
      !courseDetailSource.includes('QuestionBankTabs'),
      'CourseDetailPage.vue must NOT embed QuestionBankTabs'
    );

    const layoutSource = fs.readFileSync(
      path.resolve(process.cwd(), 'src/components/layout/LearnerLayout.vue'),
      'utf8'
    );
    assert.ok(
      layoutSource.includes('to="/question-bank"') && layoutSource.includes('Ngân hàng câu hỏi'),
      'LearnerLayout.vue AI Tools dropdown must include Ngân hàng câu hỏi (/question-bank)'
    );

    const qbPageSource = fs.readFileSync(
      path.resolve(process.cwd(), 'src/features/practice/QuestionBankPage.vue'),
      'utf8'
    );
    assert.ok(
      qbPageSource.includes('lg:col-span-8') &&
        qbPageSource.includes('lg:col-span-4') &&
        qbPageSource.includes('Tạo đề từ câu đã chọn') &&
        qbPageSource.includes('Xóa khỏi ngân hàng của tôi') &&
        qbPageSource.includes('Sinh thêm câu hỏi bằng AI') &&
        qbPageSource.includes('XEM TRƯỚC CÂU ĐANG CHỌN') &&
        qbPageSource.includes('Ẩn đáp án') &&
        qbPageSource.includes('Chọn tất cả trang này'),
      'QuestionBankPage.vue must implement updated 2-column Master-Detail layout matching specification'
    );
  });

  it('renders QuestionBankTabs with 3 independent tabs (Trắc nghiệm, Câu hỏi ngắn, Tự luận) and counts_by_type', () => {
    const qbTabsSource = fs.readFileSync(
      path.resolve(process.cwd(), 'src/features/practice/QuestionBankTabs.vue'),
      'utf8'
    );
    const tabsSource = fs.readFileSync(
      path.resolve(process.cwd(), 'src/components/ui/Tabs.vue'),
      'utf8'
    );

    assert.ok(
      qbTabsSource.includes('role="tablist"') ||
        (qbTabsSource.includes('<Tabs') && tabsSource.includes('role="tablist"')),
      'Must render accessible tablist'
    );
    assert.ok(qbTabsSource.includes('Trắc nghiệm'), 'Must render Trắc nghiệm tab');
    assert.ok(qbTabsSource.includes('Câu hỏi ngắn'), 'Must render Câu hỏi ngắn tab');
    assert.ok(qbTabsSource.includes('Tự luận'), 'Must render Tự luận tab');
    assert.ok(qbTabsSource.includes('counts_by_type'), 'Must display counts_by_type badges');
    assert.ok(qbTabsSource.includes('AIMarkdown'), 'Must render question prompt via AIMarkdown');
  });
});
