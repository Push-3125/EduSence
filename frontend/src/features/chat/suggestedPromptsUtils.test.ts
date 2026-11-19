import { describe, it } from 'node:test';
import assert from 'node:assert';
import { buildSuggestedPrompts, cleanDocumentTitle } from './suggestedPromptsUtils';
import type { CourseData, CourseSummaryData, DocumentData } from '../../types';

describe('suggestedPromptsUtils Tests', () => {
  it('cleanDocumentTitle correctly strips extensions and whitespace', () => {
    assert.strictEqual(cleanDocumentTitle('POS361_Bai gianG.pdf'), 'POS361_Bai gianG');
    assert.strictEqual(cleanDocumentTitle('GiaoTrinh_TinHoc.docx'), 'GiaoTrinh_TinHoc');
    assert.strictEqual(cleanDocumentTitle('TaiLieu.TXT'), 'TaiLieu');
    assert.strictEqual(cleanDocumentTitle('BaiTap'), 'BaiTap');
    assert.strictEqual(cleanDocumentTitle(null), '');
    assert.strictEqual(cleanDocumentTitle(undefined), '');
  });

  it('generates course-specific prompts from summary key concepts and chapters for Tư tưởng Hồ Chí Minh', () => {
    const course: CourseData = {
      id: 'course-hcm',
      user_id: 'user-1',
      name: 'Tư tưởng Hồ Chí Minh',
      course_code: 'POS 361',
      status: 'active',
      created_at: '2026-01-01T00:00:00Z',
      updated_at: '2026-01-01T00:00:00Z',
    };

    const summary: CourseSummaryData = {
      id: 'sum-1',
      course_id: 'course-hcm',
      overview: 'Tổng quan tư tưởng...',
      status: 'completed',
      source_document_ids: ['doc-1'],
      created_at: '2026-01-01T00:00:00Z',
      updated_at: '2026-01-01T00:00:00Z',
      chapters: [
        {
          chapter_index: 1,
          title: 'Chương 1: Cơ sở, quá trình hình thành tư tưởng',
        },
        {
          chapter_index: 2,
          title: 'Chương 2: Độc lập dân tộc và Chủ nghĩa xã hội',
        },
      ],
      key_concepts: [
        {
          concept: 'Độc lập dân tộc gắn liền với Chủ nghĩa xã hội',
          definition: 'Sợi chỉ đỏ xuyên suốt...',
        },
        {
          concept: 'Quyền dân tộc cơ bản',
          definition: 'Quyền độc lập chủ quyền...',
        },
      ],
    };

    const documents: DocumentData[] = [
      {
        id: 'doc-1',
        user_id: 'user-1',
        course_id: 'course-hcm',
        title: 'POS361_Bai gianG.pdf',
        original_file_name: 'POS361_Bai gianG.pdf',
        storage_object_key: 'key-1',
        file_type: 'application/pdf',
        file_size_bytes: 1024,
        status: 'embedded',
        total_chunks: 10,
        chunks_processed: 10,
        created_at: '2026-01-01T00:00:00Z',
        updated_at: '2026-01-01T00:00:00Z',
      },
    ];

    const prompts = buildSuggestedPrompts({
      selectedCourse: course,
      summary,
      documents,
    });

    assert.ok(prompts.length >= 3, 'Must generate at least 3 suggested prompts');
    // Must contain Ho Chi Minh ideology concepts, not AVL tree
    assert.ok(
      prompts.some((p) => p.includes('Độc lập dân tộc gắn liền với Chủ nghĩa xã hội')),
      'Must contain key concept prompt'
    );
    assert.ok(
      prompts.some((p) => p.includes('Chương 1: Cơ sở, quá trình hình thành tư tưởng')),
      'Must contain chapter prompt'
    );
    assert.ok(
      prompts.some((p) => p.includes('POS361_Bai gianG')),
      'Must contain document prompt'
    );
    assert.ok(
      !prompts.some((p) => p.toLowerCase().includes('avl')),
      'Must NOT contain AVL tree in Ho Chi Minh course'
    );
    assert.ok(
      !prompts.some((p) => p.toLowerCase().includes('quicksort')),
      'Must NOT contain QuickSort in Ho Chi Minh course'
    );
  });

  it('generates document-based prompts if course summary is not yet generated', () => {
    const course: CourseData = {
      id: 'course-chemistry',
      user_id: 'user-1',
      name: 'Hóa học đại cương',
      status: 'active',
      created_at: '2026-01-01T00:00:00Z',
      updated_at: '2026-01-01T00:00:00Z',
    };

    const documents: DocumentData[] = [
      {
        id: 'doc-chem-1',
        user_id: 'user-1',
        course_id: 'course-chemistry',
        title: '01_Cau_tao_nguyen_tu.pdf',
        original_file_name: '01_Cau_tao_nguyen_tu.pdf',
        storage_object_key: 'key-chem',
        file_type: 'application/pdf',
        file_size_bytes: 2048,
        status: 'embedded',
        total_chunks: 5,
        chunks_processed: 5,
        created_at: '2026-01-01T00:00:00Z',
        updated_at: '2026-01-01T00:00:00Z',
      },
    ];

    const prompts = buildSuggestedPrompts({
      selectedCourse: course,
      summary: null,
      documents,
    });

    assert.ok(prompts.length >= 3);
    assert.ok(prompts.some((p) => p.includes('01_Cau_tao_nguyen_tu')));
    assert.ok(prompts.some((p) => p.includes('Hóa học đại cương')));
    assert.ok(!prompts.some((p) => p.toLowerCase().includes('avl')));
  });

  it('generates cross-course prompts when all courses scope is selected', () => {
    const courses: CourseData[] = [
      {
        id: 'c-1',
        user_id: 'u-1',
        name: 'Tư tưởng Hồ Chí Minh',
        status: 'active',
        created_at: '2026-01-01T00:00:00Z',
        updated_at: '2026-01-01T00:00:00Z',
      },
      {
        id: 'c-2',
        user_id: 'u-1',
        name: 'Hóa học đại cương',
        status: 'active',
        created_at: '2026-01-01T00:00:00Z',
        updated_at: '2026-01-01T00:00:00Z',
      },
    ];

    const prompts = buildSuggestedPrompts({
      selectedCourse: null,
      courses,
    });

    assert.ok(prompts.length >= 2);
    assert.ok(prompts.some((p) => p.includes('Tư tưởng Hồ Chí Minh')));
    assert.ok(prompts.some((p) => p.includes('Hóa học đại cương')));
  });
});
