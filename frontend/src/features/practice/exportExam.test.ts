import assert from 'node:assert/strict';
import test from 'node:test';
import { parseFilenameFromContentDisposition } from '../../utils/download';
import { buildQueryString } from '../../lib/query';
import { resolveMockRequest } from '../../mocks/handlers';
import { getCompletedBankIds, getExamUnlockStatus } from './examUnlockUtils';
import type { PracticeQuestionBankDTO } from '../../types';

test('parseFilenameFromContentDisposition prefers RFC 5987 UTF-8 filename over ASCII fallback', () => {
  const header =
    "attachment; filename=\"On-tap-Chuong-3_Kem-dap-an.pdf\"; filename*=UTF-8''%C3%94n_t%E1%BA%ADp_Ch%C6%B0%C6%A1ng_3_Kem-dap-an.pdf";
  const parsed = parseFilenameFromContentDisposition(header, 'fallback.pdf');
  assert.equal(parsed, 'Ôn_tập_Chương_3_Kem-dap-an.pdf');
});

test('parseFilenameFromContentDisposition falls back to quoted ASCII filename or default', () => {
  assert.equal(
    parseFilenameFromContentDisposition('attachment; filename="Xem-lai-bai-lam.docx"', 'default.docx'),
    'Xem-lai-bai-lam.docx',
  );
  assert.equal(parseFilenameFromContentDisposition(null, 'default.pdf'), 'default.pdf');
});

test('export query string serializes format and mode cleanly for question bank & attempt', () => {
  const bankQs = buildQueryString({ format: 'docx', mode: 'with_answers' });
  assert.equal(bankQs, '?format=docx&mode=with_answers');

  const attemptQs = buildQueryString({ format: 'pdf' });
  assert.equal(attemptQs, '?format=pdf');
});

test('locked final exam keeps export disabled in sync with getExamUnlockStatus until chapters complete', () => {
  const courseId = 'course-cs201';
  const baseBank: Omit<PracticeQuestionBankDTO, 'id' | 'name'> = {
    user_id: 'u1',
    course_id: courseId,
    created_at: '2026-11-25T00:00:00Z',
    updated_at: '2026-11-25T00:00:00Z',
  };
  const ch1: PracticeQuestionBankDTO = {
    ...baseBank,
    id: 'b-ch1',
    name: 'Chương 1',
    preset_type: 'chapter_review',
    chapter_index: 1,
  };
  const ch2: PracticeQuestionBankDTO = {
    ...baseBank,
    id: 'b-ch2',
    name: 'Chương 2',
    preset_type: 'chapter_review',
    chapter_index: 2,
  };
  const finalBank: PracticeQuestionBankDTO = {
    ...baseBank,
    id: 'b-final',
    name: 'Đề Cuối kỳ',
    preset_type: 'final',
  };
  const allBanks = [ch1, ch2, finalBank];

  const halfDone = getCompletedBankIds([{ bank_id: 'b-ch1', status: 'graded' }]);
  assert.equal(getExamUnlockStatus(finalBank, allBanks, halfDone).isLocked, true);

  const allDone = getCompletedBankIds([
    { bank_id: 'b-ch1', status: 'graded' },
    { bank_id: 'b-ch2', status: 'graded' },
  ]);
  assert.equal(getExamUnlockStatus(finalBank, allBanks, allDone).isLocked, false);
});

test('mock export for midterm CS201 produces valid openable OpenXML .docx archive matching plan layout', async () => {
  const resWithAnswers = (await resolveMockRequest({
    method: 'GET',
    path: '/api/v1/question-banks/77777777-7777-4777-8777-777777777771/export',
    queryString: '?format=docx&mode=with_answers',
  })) as { blob: Blob; filename: string };

  assert.ok(resWithAnswers.blob instanceof Blob);
  assert.ok(resWithAnswers.filename.endsWith('.docx'));

  const bytes = new Uint8Array(await resWithAnswers.blob.arrayBuffer());
  // Must be a real ZIP archive (> 2 KB) starting with PK\x03\x04 and ending with EOCD PK\x05\x06
  assert.ok(bytes.byteLength > 2000, `Expected real .docx ZIP > 2000 bytes, got ${bytes.byteLength}`);
  assert.equal(bytes[0], 0x50);
  assert.equal(bytes[1], 0x4b);
  assert.equal(bytes[2], 0x03);
  assert.equal(bytes[3], 0x04);

  const rawLatin1 = Buffer.from(bytes).toString('latin1');
  assert.ok(rawLatin1.includes('\x50\x4b\x05\x06'), 'Missing ZIP End of Central Directory record');
  assert.ok(rawLatin1.includes('[Content_Types].xml'), 'Missing [Content_Types].xml');
  assert.ok(rawLatin1.includes('word/document.xml'), 'Missing word/document.xml');
  assert.ok(rawLatin1.includes('word/styles.xml'), 'Missing word/styles.xml');

  const rawUtf8 = Buffer.from(bytes).toString('utf8');
  assert.ok(rawUtf8.includes('Đề ôn tập Giữa kỳ Cấu trúc Dữ liệu'), 'Missing Vietnamese midterm title');
  assert.ok(rawUtf8.includes('[CLO1]'), 'Missing [CLO1] tag in with_answers mode');
  assert.ok(rawUtf8.includes('<m:oMath'), 'Missing Word OMML math formula');
  assert.ok(rawUtf8.includes('<w:tbl>'), 'Missing Word table layout');

  // questions_only mode must include student fill-in box and omit answer explanations
  const resQuestionsOnly = (await resolveMockRequest({
    method: 'GET',
    path: '/api/v1/question-banks/77777777-7777-4777-8777-777777777771/export',
    queryString: '?format=docx&mode=questions_only',
  })) as { blob: Blob; filename: string };
  const qOnlyUtf8 = Buffer.from(await resQuestionsOnly.blob.arrayBuffer()).toString('utf8');
  assert.ok(qOnlyUtf8.includes('Họ và tên SV'));
  assert.ok(!qOnlyUtf8.includes('Lời giải thích chi tiết'));

  // Attempt review export (DOCX & PDF) must also produce valid openable files
  const resAttemptDocx = (await resolveMockRequest({
    method: 'GET',
    path: '/api/v1/practice/attempts/78787878-7878-4787-8787-787878787871/export',
    queryString: '?format=docx',
  })) as { blob: Blob; filename: string };
  const attUtf8 = Buffer.from(await resAttemptDocx.blob.arrayBuffer()).toString('utf8');
  assert.ok(attUtf8.includes('Nguyễn Quang Thống'));
  assert.ok(attUtf8.includes('8.5 / 10'));
  assert.ok(attUtf8.includes('Tiêu chí Rubric'));

  const resAttemptPdf = (await resolveMockRequest({
    method: 'GET',
    path: '/api/v1/practice/attempts/78787878-7878-4787-8787-787878787871/export',
    queryString: '?format=pdf',
  })) as { blob: Blob; filename: string };
  const pdfText = Buffer.from(await resAttemptPdf.blob.arrayBuffer()).toString('latin1');
  assert.ok(pdfText.startsWith('%PDF-1.4'));
  assert.ok(pdfText.includes('xref'));
  assert.ok(pdfText.trimEnd().endsWith('%%EOF'));
});
