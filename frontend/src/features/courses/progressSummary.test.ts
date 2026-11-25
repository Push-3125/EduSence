import { describe, it } from 'node:test';
import assert from 'node:assert/strict';
import fs from 'node:fs';
import path from 'node:path';
import {
  DEFAULT_PROGRESS_SCOPE_MODE,
  FIXED_OUTPUT_FORMAT_LABEL,
  PROGRESS_SCOPE_OPTIONS,
  findMatchingClusterSummary,
  findMatchingOutlineSummary,
  getChapterProgressBadge,
  getNextRovingTabIndex,
  isChapterSummarized,
  shouldConfirmOverwriteEdited,
  validateClusterSelection,
} from './progressSummaryUtils';
import { resolveMockRequest } from '../../mocks/handlers';
import type { SummaryDTO } from '../../types';

describe('Progress-Based Summarization (Tùy chọn tóm tắt theo tiến độ học)', () => {
  it('enforces chapter_current default mode, 3 scope modes, and fixed exam-focused output label', () => {
    assert.equal(DEFAULT_PROGRESS_SCOPE_MODE, 'chapter_current');
    assert.deepEqual(
      PROGRESS_SCOPE_OPTIONS.map((o) => o.value),
      ['chapter_current', 'chapter_cluster', 'document_outline'],
    );
    assert.ok(FIXED_OUTPUT_FORMAT_LABEL.includes('Chi tiết'));
    assert.ok(FIXED_OUTPUT_FORMAT_LABEL.includes('Trọng tâm ôn tập'));
  });

  it('classifies chapter status, overwrite guard, roving tabindex, and cluster selection accurately', () => {
    assert.equal(isChapterSummarized({ status: 'pending', detailed_summary: '' }), false);
    assert.equal(isChapterSummarized({ status: 'ready', detailed_summary: '   ' }), false);
    assert.equal(isChapterSummarized({ status: 'ready', detailed_summary: '## Chương 1' }), true);

    assert.deepEqual(getChapterProgressBadge({ status: 'pending', is_edited: false }), {
      label: 'Chưa tóm tắt',
      variant: 'neutral',
    });
    assert.deepEqual(
      getChapterProgressBadge({ status: 'ready', detailed_summary: '## ND', is_edited: false }),
      {
        label: 'Đã tóm tắt',
        variant: 'lavender',
      },
    );
    assert.deepEqual(
      getChapterProgressBadge({ status: 'ready', detailed_summary: '## ND', is_edited: true }),
      {
        label: 'Đã chỉnh sửa',
        variant: 'success',
      },
    );

    assert.equal(shouldConfirmOverwriteEdited({ is_edited: true }), true);
    assert.equal(shouldConfirmOverwriteEdited({ is_edited: false }), false);
    assert.equal(shouldConfirmOverwriteEdited(null), false);

    const sampleChapters = [
      { id: 'c1', status: 'ready', detailed_summary: '## 1' },
      { id: 'c2', status: 'ready', detailed_summary: '## 2' },
      { id: 'c3', status: 'pending', detailed_summary: '' },
    ];
    assert.equal(validateClusterSelection(['c1'], sampleChapters).valid, false);
    assert.equal(validateClusterSelection(['c1', 'c3'], sampleChapters).valid, false);
    assert.equal(validateClusterSelection(['c1', 'c2'], sampleChapters).valid, true);

    assert.equal(getNextRovingTabIndex(0, 3, 'ArrowRight'), 1);
    assert.equal(getNextRovingTabIndex(0, 3, 'ArrowLeft'), 2);
    assert.equal(getNextRovingTabIndex(2, 3, 'Home'), 0);
    assert.equal(getNextRovingTabIndex(0, 3, 'End'), 2);
  });

  it('matches saved cluster and outline summaries deterministically', () => {
    const saved: SummaryDTO[] = [
      {
        id: 'sum-cluster-1',
        user_id: 'u1',
        course_id: 'course-1',
        summary_type: 'detailed',
        scope_mode: 'chapter_cluster',
        chapter_ids: ['ch-b', 'ch-a'],
        scope_key: 'cluster:course:course-1:abc',
        content: '## Cluster',
        is_edited: true,
        created_at: '2026-11-25T00:00:00Z',
        updated_at: '2026-11-25T00:00:00Z',
      },
      {
        id: 'sum-outline-doc',
        user_id: 'u1',
        document_id: 'doc-99',
        course_id: 'course-1',
        summary_type: 'detailed',
        scope_mode: 'document_outline',
        chapter_ids: [],
        scope_key: 'outline:doc:doc-99',
        content: '## Outline',
        is_edited: false,
        created_at: '2026-11-25T00:00:00Z',
        updated_at: '2026-11-25T00:00:00Z',
      },
    ];

    assert.equal(findMatchingClusterSummary(saved, ['ch-a', 'ch-b'])?.id, 'sum-cluster-1');
    assert.equal(findMatchingClusterSummary(saved, ['ch-a', 'ch-c']), null);
    assert.equal(findMatchingOutlineSummary(saved, 'doc-99')?.id, 'sum-outline-doc');
  });

  it('enforces mock API 3-mode contracts, single summary per chapter, and 409 overwrite guard', async () => {
    const courseId = 'course-progress-summary-test';
    const docId = 'doc-progress-summary-test';

    // 1. Discontinued length options ('brief', 'general') are rejected
    await assert.rejects(
      () =>
        resolveMockRequest({
          method: 'POST',
          path: `/api/v1/documents/${docId}/summaries`,
          body: { summary_type: 'brief' },
        }),
      /gỡ bỏ/,
    );

    // 2. Load chapters -> edit chapter 1 -> regenerating without overwrite_edited throws 409
    const chaptersRes = (await resolveMockRequest({
      method: 'GET',
      path: `/api/v1/courses/${courseId}/chapters`,
    })) as { data: { items: Array<{ id: string }> } };
    const ch1Id = chaptersRes.data.items[0].id;
    const ch2Id = chaptersRes.data.items[1].id;
    const initialCount = chaptersRes.data.items.length;

    await resolveMockRequest({
      method: 'PATCH',
      path: `/api/v1/courses/${courseId}/chapters/${ch1Id}/summary`,
      body: { content: '## Chương 1 bản chỉnh sửa tay của học viên' },
    });

    await assert.rejects(
      () =>
        resolveMockRequest({
          method: 'POST',
          path: `/api/v1/courses/${courseId}/chapters/${ch1Id}/summary`,
          body: { overwrite_edited: false },
        }),
      /409/,
    );

    // With overwrite_edited: true -> overwrites single chapter summary and resets is_edited = false
    const overwrittenCh = (await resolveMockRequest({
      method: 'POST',
      path: `/api/v1/courses/${courseId}/chapters/${ch1Id}/summary`,
      body: { overwrite_edited: true },
    })) as { data: { id: string; is_edited: boolean; detailed_summary: string } };
    assert.equal(overwrittenCh.data.id, ch1Id);
    assert.equal(overwrittenCh.data.is_edited, false);
    assert.ok(overwrittenCh.data.detailed_summary.includes('Trọng tâm ôn tập'));

    const afterRegenList = (await resolveMockRequest({
      method: 'GET',
      path: `/api/v1/courses/${courseId}/chapters`,
    })) as { data: { items: Array<{ id: string }> } };
    assert.equal(afterRegenList.data.items.length, initialCount);

    // 3. Chapter cluster synthesis & inline editing + 409 guard
    const clusterRes = (await resolveMockRequest({
      method: 'POST',
      path: `/api/v1/courses/${courseId}/summary`,
      body: { scope_mode: 'chapter_cluster', chapter_ids: [ch1Id, ch2Id] },
    })) as { scoped_summary: SummaryDTO };
    assert.equal(clusterRes.scoped_summary.scope_mode, 'chapter_cluster');

    await resolveMockRequest({
      method: 'PATCH',
      path: `/api/v1/summaries/${clusterRes.scoped_summary.id}`,
      body: { content: '## Cụm chương 1-2 đã hiệu đính' },
    });

    await assert.rejects(
      () =>
        resolveMockRequest({
          method: 'POST',
          path: `/api/v1/courses/${courseId}/summary`,
          body: {
            scope_mode: 'chapter_cluster',
            chapter_ids: [ch1Id, ch2Id],
            overwrite_edited: false,
          },
        }),
      /409/,
    );

    // 4. Document outline upserts single summary per scope_key (no duplicate rows)
    const out1 = (await resolveMockRequest({
      method: 'POST',
      path: `/api/v1/documents/${docId}/summaries`,
      body: { scope_mode: 'document_outline' },
    })) as { data: SummaryDTO };
    const out2 = (await resolveMockRequest({
      method: 'POST',
      path: `/api/v1/documents/${docId}/summaries`,
      body: { scope_mode: 'document_outline' },
    })) as { data: SummaryDTO };
    assert.equal(out1.data.id, out2.data.id);
  });

  it('verifies Vue SFCs remove full-doc/length options, use 0 hex colors, and enforce ConfirmDialog', () => {
    const panelSrc = fs.readFileSync(
      path.resolve(process.cwd(), 'src/features/courses/ProgressSummaryPanel.vue'),
      'utf8',
    );
    const modalSrc = fs.readFileSync(
      path.resolve(process.cwd(), 'src/features/documents/DocumentSummaryModal.vue'),
      'utf8',
    );
    const chapterSrc = fs.readFileSync(
      path.resolve(process.cwd(), 'src/features/courses/ChapterDetailPage.vue'),
      'utf8',
    );
    const courseSrc = fs.readFileSync(
      path.resolve(process.cwd(), 'src/features/courses/CourseDetailPage.vue'),
      'utf8',
    );

    // Zero hard-coded hex colors across all modified/new summary components
    assert.equal(/#[0-9A-Fa-f]{3,8}\b/.test(panelSrc), false);
    assert.equal(/#[0-9A-Fa-f]{3,8}\b/.test(modalSrc), false);
    assert.equal(/#[0-9A-Fa-f]{3,8}\b/.test(chapterSrc), false);

    // Discontinued length options and bulk course button removed
    assert.equal(modalSrc.includes('Ngắn gọn'), false);
    assert.equal(modalSrc.includes('Tổng quát'), false);
    assert.equal(courseSrc.includes('Tóm tắt lại toàn bộ tài liệu môn học'), false);
    assert.ok(courseSrc.includes('ProgressSummaryPanel'));

    // Mandatory ConfirmDialog present on all 3 regeneration surfaces
    assert.ok(panelSrc.includes('ConfirmDialog'));
    assert.ok(modalSrc.includes('ConfirmDialog'));
    assert.ok(chapterSrc.includes('ConfirmDialog'));
  });
});
