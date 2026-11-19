import { describe, it } from 'node:test';
import assert from 'node:assert/strict';
import fs from 'node:fs';
import path from 'node:path';
import React from 'react';
import { renderToStaticMarkup } from 'react-dom/server';
import { MemoryRouter, Route, Routes } from 'react-router-dom';
import { QueryClient, QueryClientProvider } from '@tanstack/react-query';
import { ChapterDetailPage } from './ChapterDetailPage';
import {
  LearnerBreadcrumb,
  buildLearnerBreadcrumbItems,
} from '../../components/layout/LearnerLayout';
import {
  DEFAULT_CONTENT_DRIVEN_SYLLABUS_MESSAGE,
  normalizeCourseChaptersList,
  resolveSyllabusBannerState,
  type ChapterDetailData,
  type CourseChapterListData,
  type CourseData,
} from '../../types/courses';

function createSeededClient() {
  return new QueryClient({
    defaultOptions: {
      queries: {
        retry: false,
        staleTime: Infinity,
      },
    },
  });
}

const COURSE_ID = '22222222-2222-4222-8222-222222222221';
const CHAPTER_ID = '33333333-3333-4333-8333-333333333331';

const MOCK_COURSE_NO_SYLLABUS: CourseData = {
  id: COURSE_ID,
  user_id: '11111111-1111-4111-8111-111111111111',
  course_code: 'CS201',
  name: 'Cấu trúc Dữ liệu và Giải thuật',
  instructor: 'TS. Lê Văn Tùng',
  semester: 'HK1',
  academic_year: '2026-2027',
  status: 'active',
  has_syllabus: false,
  syllabus_clos: [],
  reference_mode: 'content_driven',
  syllabus_status_message: DEFAULT_CONTENT_DRIVEN_SYLLABUS_MESSAGE,
  created_at: '2026-10-01T00:00:00Z',
  updated_at: '2026-10-01T00:00:00Z',
};

const MOCK_CHAPTER_LIST: CourseChapterListData = {
  items: [
    {
      id: CHAPTER_ID,
      chapter_index: 1,
      title: 'Phân tích độ phức tạp thuật toán',
      short_description:
        'Giới thiệu ký hiệu tiệm cận Big-O, Big-Theta và cách đánh giá chi phí thời gian của thuật toán đệ quy.',
      source_document_id: '44444444-4444-4444-8444-444444444441',
      start_page: 1,
      end_page: 18,
      source_mode: 'lecture_1to1',
      status: 'ready',
      updated_at: '2026-10-01T00:00:00Z',
    },
    {
      id: '33333333-3333-4333-8333-333333333332',
      chapter_index: 2,
      title: 'Cây tìm kiếm nhị phân & AVL',
      short_description:
        'Cấu trúc cây cân bằng AVL, hệ số cân bằng và các phép xoay đơn/kép khi chèn hoặc xóa phần tử.',
      source_document_id: '44444444-4444-4444-8444-444444444441',
      start_page: 19,
      end_page: 40,
      source_mode: 'textbook_toc',
      status: 'ready',
      updated_at: '2026-10-01T00:00:00Z',
    },
  ],
  total: 2,
  has_syllabus: false,
  reference_mode: 'content_driven',
  syllabus_status_message: DEFAULT_CONTENT_DRIVEN_SYLLABUS_MESSAGE,
};

const MOCK_CHAPTER_DETAIL: ChapterDetailData = {
  id: CHAPTER_ID,
  course_id: COURSE_ID,
  course_title: 'Cấu trúc Dữ liệu và Giải thuật',
  chapter_index: 1,
  title: 'Phân tích độ phức tạp thuật toán',
  short_description:
    'Giới thiệu ký hiệu tiệm cận Big-O, Big-Theta và cách đánh giá chi phí thời gian của thuật toán đệ quy.',
  detailed_summary:
    '## Tổng quan\nĐộ phức tạp thời gian đo lường tốc độ tăng trưởng của số phép toán cơ bản theo kích thước đầu vào $n$.',
  key_topics: ['Big-O', 'Định lý Master'],
  key_concepts: [
    {
      concept: 'Big-O Notation',
      definition: 'Cận trên tiệm cận biểu diễn trường hợp xấu nhất.',
      chapter_index: 1,
    },
  ],
  source_document_id: '44444444-4444-4444-8444-444444444441',
  start_page: 1,
  end_page: 18,
  source_mode: 'lecture_1to1',
  status: 'ready',
  created_at: '2026-10-01T00:00:00Z',
  updated_at: '2026-10-01T00:00:00Z',
};

describe('Task 6.1 Frontend: Course 1-col chapters, Syllabus banner, ChapterDetailPage & Sticky Breadcrumb', () => {
  it('normalizes 1-col chapter cards and resolves syllabus fallback banner when !has_syllabus', () => {
    const cards = normalizeCourseChaptersList(MOCK_CHAPTER_LIST.items);
    assert.equal(cards.length, 2);
    assert.equal(cards[0].linkId, CHAPTER_ID);
    assert.equal(cards[0].chapter_index, 1);
    assert.equal(cards[0].title, 'Phân tích độ phức tạp thuật toán');
    assert.ok(cards[0].short_description.includes('Big-O'));

    const bannerNoSyllabus = resolveSyllabusBannerState({
      course: MOCK_COURSE_NO_SYLLABUS,
      chapterList: MOCK_CHAPTER_LIST,
    });
    assert.equal(bannerNoSyllabus.hasSyllabus, false);
    assert.equal(
      bannerNoSyllabus.statusMessage,
      'Môn học chưa có Đề cương — nội dung AI đang được tổng hợp trực tiếp từ tài liệu bài giảng'
    );

    const bannerWithSyllabus = resolveSyllabusBannerState({
      course: { has_syllabus: true, syllabus_status_message: null },
    });
    assert.equal(bannerWithSyllabus.hasSyllabus, true);

    // Verify CourseDetailPage source enforces 1-col vertical stack (flex flex-col gap-4) and no sm:grid-cols-2
    const courseDetailSource = fs.readFileSync(
      path.resolve(process.cwd(), 'src/features/courses/CourseDetailPage.tsx'),
      'utf8'
    );
    assert.ok(
      courseDetailSource.includes('flex flex-col gap-4'),
      'CourseDetailPage must use 1-col vertical stack for chapter cards'
    );
    assert.ok(
      !courseDetailSource.includes('sm:grid-cols-2'),
      'CourseDetailPage must NOT contain legacy 2-column chapter grid'
    );
    assert.ok(
      courseDetailSource.includes('to={`/courses/${course.id}/chapters/${chap.linkId}`}'),
      'CourseDetailPage chapter cards must link to /courses/:courseId/chapters/:chapterId'
    );
  });

  it('renders ChapterDetailPage with Focus Reading max-w-[800px], detailed_summary, key_topics, and key_concepts', () => {
    const qc = createSeededClient();
    qc.setQueryData(['courses', COURSE_ID, 'chapters', CHAPTER_ID], MOCK_CHAPTER_DETAIL);
    qc.setQueryData(['courses', COURSE_ID, 'chapters'], MOCK_CHAPTER_LIST);

    const html = renderToStaticMarkup(
      React.createElement(
        QueryClientProvider,
        { client: qc },
        React.createElement(
          MemoryRouter,
          { initialEntries: [`/courses/${COURSE_ID}/chapters/${CHAPTER_ID}`] },
          React.createElement(
            Routes,
            null,
            React.createElement(Route, {
              path: '/courses/:courseId/chapters/:chapterId',
              element: React.createElement(ChapterDetailPage),
            })
          )
        )
      )
    );

    assert.ok(html.includes('max-w-[800px]'), 'Must apply Focus Reading max-w-[800px]');
    assert.ok(html.includes('Phân tích độ phức tạp thuật toán'), 'Must render chapter title');
    assert.ok(html.includes('Độ phức tạp thời gian đo lường'), 'Must render detailed_summary');
    assert.ok(html.includes('#Big-O'), 'Must render key_topics chips');
    assert.ok(html.includes('Big-O Notation'), 'Must render key_concepts');
    assert.ok(html.includes('Trang 1–18'), 'Must render page range badge');
  });

  it('builds and renders sticky breadcrumb path Trang chủ / Khóa học / Chi tiết môn học / Chương ___', () => {
    const segments = buildLearnerBreadcrumbItems(
      `/courses/${COURSE_ID}/chapters/${CHAPTER_ID}`,
      {
        courseId: COURSE_ID,
        courseName: MOCK_COURSE_NO_SYLLABUS.name,
        chapterId: CHAPTER_ID,
        chapterIndex: 1,
        chapterTitle: 'Phân tích độ phức tạp thuật toán',
      }
    );

    assert.equal(segments.length, 4);
    assert.deepEqual(
      segments.map((s) => s.label),
      [
        'Trang chủ',
        'Khóa học',
        'Chi tiết môn học',
        'Chương 1: Phân tích độ phức tạp thuật toán',
      ]
    );
    assert.equal(segments[0].to, '/dashboard');
    assert.equal(segments[1].to, '/courses');
    assert.equal(segments[2].to, `/courses/${COURSE_ID}`);
    assert.equal(segments[3].isCurrent, true);

    const qc = createSeededClient();
    qc.setQueryData(['courses', COURSE_ID], MOCK_COURSE_NO_SYLLABUS);
    qc.setQueryData(['courses', COURSE_ID, 'chapters', CHAPTER_ID], MOCK_CHAPTER_DETAIL);

    const html = renderToStaticMarkup(
      React.createElement(
        QueryClientProvider,
        { client: qc },
        React.createElement(
          MemoryRouter,
          { initialEntries: [`/courses/${COURSE_ID}/chapters/${CHAPTER_ID}`] },
          React.createElement(
            Routes,
            null,
            React.createElement(
              Route,
              {
                path: '/courses/:courseId/chapters/:chapterId',
                element: React.createElement(LearnerBreadcrumb),
              }
            )
          )
        )
      )
    );

    assert.ok(html.includes('aria-label="Breadcrumb"'), 'Must render Breadcrumb nav');
    assert.ok(html.includes('sticky top-16 z-20'), 'Breadcrumb bar must be sticky below header');
    assert.ok(html.includes('Trang chủ'), 'Must include Trang chủ');
    assert.ok(html.includes('Khóa học'), 'Must include Khóa học');
    assert.ok(html.includes('Chi tiết môn học'), 'Must include Chi tiết môn học');
    assert.ok(
      html.includes(`href="/courses/${COURSE_ID}"`),
      'Chi tiết môn học must link back to course detail'
    );
    assert.ok(
      html.includes('aria-current="page"'),
      'Current chapter breadcrumb segment must have aria-current="page"'
    );
  });
});
