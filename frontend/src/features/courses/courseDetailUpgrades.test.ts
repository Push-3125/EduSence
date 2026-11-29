import { describe, it } from 'node:test';
import assert from 'node:assert/strict';
import fs from 'node:fs';
import path from 'node:path';

function readSrc(relPath: string): string {
  return fs.readFileSync(path.resolve(process.cwd(), 'src', relPath), 'utf8');
}

describe('T-H11 CourseDetailPage & ChapterDetailPage UI/UX compliance (Mục 3, BS-03..BS-06, QĐ #1,#3,#5,#8)', () => {
  const courseDetail = readSrc('features/courses/CourseDetailPage.vue');
  const chapterDetail = readSrc('features/courses/ChapterDetailPage.vue');
  const composables = readSrc('features/courses/composables.ts');

  it('BS-03 (QĐ #3): removes Lịch thi tab from CourseDetailPage', () => {
    assert.ok(!courseDetail.includes("id: 'exams'"), 'CourseDetailPage must not have exams tab');
    assert.ok(!courseDetail.includes('useCourseExams'), 'CourseDetailPage must not fetch exams tab data');
  });

  it('BS-04 (QĐ #5): missing-syllabus warning banner has no Thêm CLO or Tải Đề cương buttons', () => {
    const bannerStart = courseDetail.indexOf('<!-- Syllabus Fallback Banner');
    const bannerEnd = courseDetail.indexOf('<!-- Tabs Row');
    assert.ok(bannerStart !== -1 && bannerEnd > bannerStart);
    const bannerBlock = courseDetail.slice(bannerStart, bannerEnd);
    assert.ok(!bannerBlock.includes('Thêm CLO'), 'Banner must not include Thêm CLO button');
    assert.ok(!bannerBlock.includes('Tải Đề cương'), 'Banner must not include Tải Đề cương button');
  });

  it('BS-05 & BS-06 (Mục 3.2): removes forbidden Sinh đề luyện tập AI button, renames groups, syncs badge', () => {
    assert.ok(
      !courseDetail.includes('Sinh đề luyện tập AI'),
      'CourseDetailPage must not contain forbidden Sinh đề luyện tập AI button',
    );
    assert.ok(courseDetail.includes("title: 'Bài ôn tập'"), 'Must rename midterm group to Bài ôn tập');
    assert.ok(
      courseDetail.includes("title: 'Bài tập tổng kết'"),
      'Must rename final group to Bài tập tổng kết',
    );
    assert.ok(
      courseDetail.includes('totalPracticeBanksCount'),
      'Tab badge count must sync with totalPracticeBanksCount',
    );
    assert.ok(
      !courseDetail.includes('questions?.length || 5'),
      'Must not use hardcoded 5 câu fallback',
    );
  });

  it('QĐ #8 Phương án A & Mục 3.1: ChapterDetailPage supports on-demand summarize, inline edit, and unlimited quiz creation', () => {
    assert.ok(
      chapterDetail.includes('Tóm tắt chương này'),
      'ChapterDetailPage must offer on-demand summarize button for pending chapters',
    );
    assert.ok(
      chapterDetail.includes('InlineSummaryEditor'),
      'ChapterDetailPage must mount InlineSummaryEditor',
    );
    assert.ok(
      chapterDetail.includes('Tạo bài tập'),
      'ChapterDetailPage must keep Entry Point 1 Tạo bài tập button',
    );
    assert.ok(
      chapterDetail.includes('FinalExamPromptModal'),
      'ChapterDetailPage must mount FinalExamPromptModal',
    );
  });

  it('Audit #43: useCourseDocuments stops 3s polling once documents reach terminal state', () => {
    assert.ok(
      !composables.includes('refetchInterval: 3000,'),
      'useCourseDocuments must not hardcode unconditional 3000ms refetchInterval',
    );
    assert.ok(
      composables.includes('TERMINAL_DOC_STATUSES'),
      'useCourseDocuments must check terminal document statuses before polling',
    );
  });
});
