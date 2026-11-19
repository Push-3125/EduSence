import { describe, it } from 'node:test';
import assert from 'node:assert/strict';
import {
  formatFileSize,
  getFileTypeBadge,
  SUPPORTED_EXTENSIONS,
  MAX_FILE_SIZE_BYTES,
  MAX_CONCURRENT_UPLOADS,
} from './useUploadQueue';

describe('UploadQueue helper and constants unit tests', () => {
  it('correctly formats file sizes into human-readable units', () => {
    assert.equal(formatFileSize(0), '0 B');
    assert.equal(formatFileSize(512), '512 B');
    assert.equal(formatFileSize(1024), '1.0 KB');
    assert.equal(formatFileSize(1.5 * 1024 * 1024), '1.5 MB');
    assert.equal(formatFileSize(20 * 1024 * 1024), '20.0 MB');
  });

  it('provides matching badges for supported file types including PPTX', () => {
    const pptxBadge = getFileTypeBadge('bai_giang_tuan_1.pptx');
    assert.equal(pptxBadge.label, 'Slide');
    assert.ok(pptxBadge.color.includes('amber'));

    const pdfBadge = getFileTypeBadge('giao_trinh_toan.pdf');
    assert.equal(pdfBadge.label, 'PDF');
    assert.ok(pdfBadge.color.includes('rose'));

    const docxBadge = getFileTypeBadge('de_cuong_chi_tiet.docx');
    assert.equal(docxBadge.label, 'Word');
    assert.ok(docxBadge.color.includes('blue'));

    const imgBadge = getFileTypeBadge('so_do_cay_avl.png');
    assert.equal(imgBadge.label, 'Ảnh');
    assert.ok(imgBadge.color.includes('purple'));

    const txtBadge = getFileTypeBadge('ghi_chu.txt');
    assert.equal(txtBadge.label, 'Text');
    assert.ok(txtBadge.color.includes('slate'));
  });

  it('guarantees required extensions and size constraints', () => {
    assert.ok(SUPPORTED_EXTENSIONS.includes('.pptx'));
    assert.ok(SUPPORTED_EXTENSIONS.includes('.pdf'));
    assert.ok(SUPPORTED_EXTENSIONS.includes('.docx'));
    assert.ok(SUPPORTED_EXTENSIONS.includes('.txt'));
    assert.ok(SUPPORTED_EXTENSIONS.includes('.png'));

    assert.equal(MAX_FILE_SIZE_BYTES, 20 * 1024 * 1024);
    assert.equal(MAX_CONCURRENT_UPLOADS, 2);
  });
});
