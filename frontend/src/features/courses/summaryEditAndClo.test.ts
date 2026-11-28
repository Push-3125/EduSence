import { describe, it } from 'node:test';
import assert from 'node:assert/strict';
import fs from 'node:fs';
import path from 'node:path';
import {
  SUMMARY_SCOPE_MODE_OPTIONS,
  normalizeCourseChaptersList,
} from '../../types/courses';

describe('YC 1, YC 4, YC 5 Frontend Contracts: Inline Edit, 3-Scope Progress Summary, and CLO Badges', () => {
  it('YC 4: provides exactly 3 progress summary scope modes and removes full_document', () => {
    const values = SUMMARY_SCOPE_MODE_OPTIONS.map((o) => o.value);
    assert.deepEqual(values, ['chapter_current', 'chapter_cluster', 'document_outline']);
    assert.ok(!values.includes('full_document' as never));
  });

  it('YC 1 & YC 4: ChapterDetailPage renders inline Markdown editor, Lưu/Hủy, and overwrite ConfirmDialog', () => {
    const src = fs.readFileSync(
      path.resolve(process.cwd(), 'src/features/courses/ChapterDetailPage.vue'),
      'utf8',
    );
    assert.ok(src.includes('id="chapter-summary-editor"'), 'Must render inline textarea editor');
    assert.ok(src.includes('saveInlineEdit'), 'Must provide Save action for inline edit');
    assert.ok(src.includes('cancelInlineEdit'), 'Must provide Cancel action for inline edit');
    assert.ok(src.includes('ConfirmDialog'), 'Must render ConfirmDialog before overwriting edited summary');
    assert.ok(src.includes('chapter.is_edited'), 'Must guard re-summarize when chapter.is_edited is true');
    assert.ok(src.includes('Chi tiết • Trọng tâm ôn thi'), 'Must display fixed exam-review mode');
    assert.ok(src.includes('[{{ cloCode }}]'), 'Must display [CLO] badges on chapter summary');
  });

  it('YC 1, YC 4 & YC 5: CourseDetailPage supports 3 scope modes, inline overview edit, CLO CRUD modal, and fallback banner', () => {
    const src = fs.readFileSync(
      path.resolve(process.cwd(), 'src/features/courses/CourseDetailPage.vue'),
      'utf8',
    );
    assert.ok(src.includes('SUMMARY_SCOPE_MODE_OPTIONS'), 'Must render 3 progress summary scope modes');
    assert.ok(src.includes('id="course-overview-editor"'), 'Must render inline overview editor');
    assert.ok(src.includes('showOverwriteEditedModal'), 'Must confirm overwrite when chapter is_edited');
    assert.ok(src.includes('Quản lý Chuẩn đầu ra môn học (CLO)'), 'Must provide CLO management modal');
    assert.ok(src.includes('handleExtractCLOsFromSyllabus'), 'Must support AI CLO extraction from syllabus');
    assert.ok(src.includes('missingCLOBannerMessage'), 'Must render fallback banner when CLOs are missing');
    assert.ok(!src.includes('Tóm tắt lại toàn bộ tài liệu môn học'), 'Must not expose full-document summarization');
    assert.ok(!src.includes('Tạo phiên tóm tắt theo phạm vi tài liệu'), 'Must remove document-scope session builder');
    assert.ok(!src.includes('Các phiên tóm tắt'), 'Must remove multi-session switcher');
    assert.ok(src.includes('Tóm tắt tài liệu học tập bằng AI'), 'Must render single AI summarize button');
    assert.ok(src.includes('Tóm tắt lại'), 'Must render single re-summarize button above 3 horizontal tabs');
    assert.ok(
      src.includes('Bạn có muốn sử dụng lại nội dung chương cũ đã tóm tắt không?'),
      'Must prompt reuse existing chapters choice on re-summarize',
    );
    assert.ok(src.includes('handleConfirmResummarize(true)'), 'Must support Có (reuse old chapters)');
    assert.ok(src.includes('handleConfirmResummarize(false)'), 'Must support Không (reset old chapters)');
    assert.ok(src.includes('id="tab-chapter-summary-editor"'), 'Must support inline chapter summary editor in Tab 2');
    assert.ok(src.includes('id="cluster-summary-editor"'), 'Must support inline cluster summary editor in Tab 3');
    assert.ok(src.includes('isClusterDropdownOpen'), 'Tab 3 chapter selector must be a multi-select dropdown');
    assert.ok(!src.includes('cơ sở dữ liệu'), 'Re-summarize modal copy must avoid technical jargon');
    assert.ok(
      src.includes('Sử dụng lại nội dung những chương đã tóm tắt trước đó.'),
      'Có option must use plain description',
    );
    assert.ok(src.includes('Tóm tắt lại từ đầu.'), 'Không option must use plain description');
    assert.ok(
      !src.includes('Đang tổng hợp nội dung tóm tắt theo định dạng trọng tâm ôn thi...'),
      'Must not render a large loading banner card above the 3 horizontal tabs',
    );

    const normalized = normalizeCourseChaptersList([
      {
        id: 'ch-1',
        chapter_index: 1,
        title: 'Chương 1',
        short_description: 'Desc',
        is_edited: true,
        clo_codes: ['CLO1', 'CLO2'],
        updated_at: '2026-11-25T00:00:00Z',
      },
    ]);
    assert.equal(normalized[0].is_edited, true);
    assert.deepEqual(normalized[0].clo_codes, ['CLO1', 'CLO2']);
  });

  it('YC 5: Question views render [CLO] badges directly on questions', () => {
    for (const relPath of [
      'src/features/practice/PracticeAttemptPage.vue',
      'src/features/practice/QuestionBankTabs.vue',
      'src/features/practice/QuestionBankPage.vue',
    ]) {
      const src = fs.readFileSync(path.resolve(process.cwd(), relPath), 'utf8');
      assert.ok(src.includes('clo_codes'), `${relPath} must bind question clo_codes`);
      assert.ok(src.includes('[{{ cloCode }}]'), `${relPath} must display [CLOx] badge`);
    }
  });
});
