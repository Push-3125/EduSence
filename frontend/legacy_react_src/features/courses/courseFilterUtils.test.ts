import test from 'node:test';
import assert from 'node:assert/strict';
import { filterDisplayedCourses, getCourseEmptyStateMeta } from './courseFilterUtils';
import type { CourseData } from '../../types';

const SAMPLE_COURSES: CourseData[] = [
  {
    id: 'c1',
    user_id: 'u1',
    course_code: 'CS201',
    name: 'Cấu trúc Dữ liệu và Giải thuật',
    description: 'Mô tả 1',
    instructor: 'Mentor A',
    semester: 'HK1',
    academic_year: '2026-2027',
    status: 'active',
    created_at: '2026-09-01T00:00:00Z',
    updated_at: '2026-09-01T00:00:00Z',
  },
  {
    id: 'c2',
    user_id: 'u1',
    course_code: 'DB301',
    name: 'Hệ Quản trị Cơ sở Dữ liệu',
    description: 'Mô tả 2',
    instructor: 'Mentor B',
    semester: 'HK1',
    academic_year: '2026-2027',
    status: 'archived',
    created_at: '2026-09-01T00:00:00Z',
    updated_at: '2026-09-01T00:00:00Z',
  },
];

test('filterDisplayedCourses strictly returns only archived courses when statusFilter is archived', () => {
  const archivedOnly = filterDisplayedCourses(SAMPLE_COURSES, 'archived', '');
  assert.equal(archivedOnly.length, 1);
  assert.equal(archivedOnly[0].id, 'c2');

  const activeOnly = filterDisplayedCourses(SAMPLE_COURSES, 'active', '');
  assert.equal(activeOnly.length, 1);
  assert.equal(activeOnly[0].id, 'c1');
});

test('getCourseEmptyStateMeta hides create button and shows archive empty message on archived tab', () => {
  const archivedMeta = getCourseEmptyStateMeta('archived', '');
  assert.equal(archivedMeta.isArchivedTab, true);
  assert.equal(archivedMeta.title, 'Kho lưu trữ trống');
  assert.equal(archivedMeta.showCreateButton, false);
  assert.equal(archivedMeta.showClearSearchButton, false);

  const activeMeta = getCourseEmptyStateMeta('active', '');
  assert.equal(activeMeta.isArchivedTab, false);
  assert.equal(activeMeta.showCreateButton, true);
});
