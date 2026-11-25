import { describe, it } from 'node:test';
import assert from 'node:assert/strict';
import fs from 'node:fs';
import path from 'node:path';
import {
  applyMarkdownWrap,
  buildSummaryDescribedBy,
  normalizeSummaryDraft,
  shouldBlockImeShortcut,
  validateSummaryDraft,
} from './inlineSummaryEditorUtils';
import { resolveMockRequest } from '../../mocks/handlers';
import { normalizeCourseChaptersList } from '../../types/courses';

describe('InlineSummaryEditor logic, contracts, and accessibility', () => {
  it('validates and normalizes Markdown summary drafts accurately', () => {
    assert.ok(validateSummaryDraft('   \r\n\t  ') !== null);
    assert.equal(validateSummaryDraft('## Mục 1\r\nNội dung hợp lệ'), null);
    assert.ok(validateSummaryDraft('a'.repeat(55), 50) !== null);
    assert.equal(
      normalizeSummaryDraft('  ## Chương 1\r\n- Ý chính 1\r\n  '),
      '## Chương 1\n- Ý chính 1',
    );
  });

  it('links error id in aria-describedby only while error is active', () => {
    assert.equal(buildSummaryDescribedBy('hint-1', 'err-1', false), 'hint-1');
    assert.equal(buildSummaryDescribedBy('hint-1', 'err-1', true), 'hint-1 err-1');
  });

  it('guards keyboard shortcuts during Vietnamese/CJK IME composition and 50ms Safari window', () => {
    assert.equal(
      shouldBlockImeShortcut({
        isComposing: true,
        eventTimeStamp: 1000,
        lastCompositionEndAt: null,
      }),
      true,
    );
    // Within 50ms of compositionend (including inverted Safari timestamp)
    assert.equal(
      shouldBlockImeShortcut({
        isComposing: false,
        eventTimeStamp: 1020,
        lastCompositionEndAt: 1000,
      }),
      true,
    );
    assert.equal(
      shouldBlockImeShortcut({
        isComposing: false,
        eventTimeStamp: 995,
        lastCompositionEndAt: 1000,
      }),
      true,
    );
    // Outside 50ms window -> safe to trigger shortcut
    assert.equal(
      shouldBlockImeShortcut({
        isComposing: false,
        eventTimeStamp: 1100,
        lastCompositionEndAt: 1000,
      }),
      false,
    );
  });

  it('wraps selected or placeholder text with Markdown syntax cleanly', () => {
    const withSelection = applyMarkdownWrap({
      source: 'Thuật toán Raft đảm bảo đồng thuận.',
      selectionStart: 11,
      selectionEnd: 15,
      prefix: '**',
      suffix: '**',
    });
    assert.equal(withSelection.text, 'Thuật toán **Raft** đảm bảo đồng thuận.');
    assert.equal(
      withSelection.text.slice(withSelection.nextSelectionStart, withSelection.nextSelectionEnd),
      'Raft',
    );

    const withPlaceholder = applyMarkdownWrap({
      source: 'Ghi chú: ',
      selectionStart: 9,
      selectionEnd: 9,
      prefix: '`',
      suffix: '`',
      placeholder: 'O(log n)',
    });
    assert.equal(withPlaceholder.text, 'Ghi chú: `O(log n)`');
  });

  it('supports PATCH mock contracts for document summaries, chapter summaries, and course summaries', async () => {
    // 1. Document summary PATCH /api/v1/summaries/:id
    const docId = 'doc-inline-edit-test';
    const listRes = (await resolveMockRequest({
      method: 'GET',
      path: `/api/v1/documents/${docId}/summaries`,
    })) as { data: Array<{ id: string; content: string; is_edited?: boolean }> };
    assert.ok(listRes.data.length > 0);
    const targetSumId = listRes.data[0].id;

    const patchDocRes = (await resolveMockRequest({
      method: 'PATCH',
      path: `/api/v1/summaries/${targetSumId}`,
      body: { content: '## Tóm tắt tài liệu đã chỉnh sửa\n\nNội dung mới nhất.' },
    })) as { data: { id: string; content: string; is_edited?: boolean } };
    assert.equal(patchDocRes.data.id, targetSumId);
    assert.equal(patchDocRes.data.is_edited, true);
    assert.ok(patchDocRes.data.content.includes('đã chỉnh sửa'));

    // 2. Chapter summary PATCH /api/v1/courses/:courseId/chapters/:chapterId/summary
    const courseId = 'course-inline-edit-test';
    const chListRes = (await resolveMockRequest({
      method: 'GET',
      path: `/api/v1/courses/${courseId}/chapters`,
    })) as { data: { items: Array<{ id: string; is_edited?: boolean }> } };
    assert.ok(chListRes.data.items.length > 0);
    const chId = chListRes.data.items[0].id;

    const patchChRes = (await resolveMockRequest({
      method: 'PATCH',
      path: `/api/v1/courses/${courseId}/chapters/${chId}/summary`,
      body: { content: '## Chương 1 đã chỉnh sửa\n\nĐiểm trọng tâm cho đề cuối kỳ.' },
    })) as { data: { detailed_summary: string; content: string; is_edited: boolean } };
    assert.equal(patchChRes.data.is_edited, true);
    assert.equal(patchChRes.data.detailed_summary, patchChRes.data.content);

    // 3. Course overview PATCH /api/v1/courses/:courseId/summary
    const patchCourseRes = (await resolveMockRequest({
      method: 'PATCH',
      path: `/api/v1/courses/${courseId}/summary`,
      body: { content: '### Tổng quan học phần đã chỉnh sửa' },
    })) as { data: { overview: string; is_edited: boolean } };
    assert.equal(patchCourseRes.data.is_edited, true);
    assert.equal(patchCourseRes.data.overview, '### Tổng quan học phần đã chỉnh sửa');

    // 4. normalizeCourseChaptersList propagates is_edited flag
    const updatedChList = (await resolveMockRequest({
      method: 'GET',
      path: `/api/v1/courses/${courseId}/chapters`,
    })) as { data: { items: Parameters<typeof normalizeCourseChaptersList>[0] } };
    const cards = normalizeCourseChaptersList(updatedChList.data.items);
    assert.equal(cards[0].is_edited, true);
  });

  it('enforces design tokens (no hex colors), field-sizing: content, and ARIA attributes in new UI files', () => {
    const editorSrc = fs.readFileSync(
      path.resolve(process.cwd(), 'src/components/ui/InlineSummaryEditor.vue'),
      'utf8',
    );
    const modalSrc = fs.readFileSync(
      path.resolve(process.cwd(), 'src/features/documents/DocumentSummaryModal.vue'),
      'utf8',
    );
    const practiceSrc = fs.readFileSync(
      path.resolve(process.cwd(), 'src/features/practice/PracticeAttemptPage.vue'),
      'utf8',
    );

    // Zero hard-coded hex colors in newly created components
    assert.equal(/#[0-9A-Fa-f]{3,8}\b/.test(editorSrc), false);
    assert.equal(/#[0-9A-Fa-f]{3,8}\b/.test(modalSrc), false);

    // Modern Web Guidance patterns present in InlineSummaryEditor.vue
    assert.ok(editorSrc.includes('field-sizing: content'));
    assert.ok(editorSrc.includes(':aria-invalid="activeError ? \'true\' : \'false\'"'));
    assert.ok(editorSrc.includes(':aria-describedby="describedByAttr"'));
    assert.ok(editorSrc.includes('aria-live="polite"'));
    assert.ok(editorSrc.includes('@compositionend="onCompositionEnd"'));
    assert.ok(editorSrc.includes('type="submit"'));

    // Weak-area revision recommendations integrated on PracticeAttemptPage.vue
    assert.ok(practiceSrc.includes('weak_chapter_recommendations'));
    assert.ok(practiceSrc.includes('Gợi ý ôn tập phần yếu'));
  });
});
