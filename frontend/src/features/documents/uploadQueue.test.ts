import { describe, it } from 'node:test';
import assert from 'node:assert/strict';
import { ApiError, type DocumentData } from '../../types';
import {
  formatFileSize,
  getFileTypeBadge,
  extractRateLimitRetryAfterMs,
  createUploadQueue,
  SUPPORTED_EXTENSIONS,
  MAX_FILE_SIZE_BYTES,
  MAX_CONCURRENT_UPLOADS,
  DEFAULT_RATE_LIMIT_RETRY_MS,
  MAX_RATE_LIMIT_WAIT_MS,
  MAX_RATE_LIMIT_RETRIES,
} from './useUploadQueue';

function makeTxtFile(index: number): File {
  return new File([`Noi dung bai hoc ${index}`], `tai_lieu_${index}.txt`, { type: 'text/plain' });
}

function makeDoc(id: string, title: string): DocumentData {
  return {
    id,
    title,
    file_type: 'txt',
    status: 'embedded',
    created_at: new Date().toISOString(),
  } as DocumentData;
}

async function waitUntil(predicate: () => boolean, timeoutMs = 5000): Promise<void> {
  const deadline = Date.now() + timeoutMs;
  while (Date.now() < deadline) {
    if (predicate()) return;
    await new Promise((resolve) => setTimeout(resolve, 25));
  }
  throw new Error(`Timed out after ${timeoutMs}ms waiting for condition`);
}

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

  it('extracts Retry-After wait duration only for HTTP 429 rate-limit errors', () => {
    const rlErr = new ApiError({
      status: 429,
      code: 'RATE_LIMIT_EXCEEDED',
      message: 'Rate limited',
      details: { policy: 'heavy_io', retry_after: 12 },
    });
    assert.equal(extractRateLimitRetryAfterMs(rlErr), 12_000);

    const missingRetryAfter = new ApiError({
      status: 429,
      code: 'RATE_LIMIT_EXCEEDED',
      message: 'Rate limited',
      details: { retry_after: null },
    });
    assert.equal(extractRateLimitRetryAfterMs(missingRetryAfter), DEFAULT_RATE_LIMIT_RETRY_MS);

    const hugeRetryAfter = new ApiError({
      status: 429,
      code: 'RATE_LIMIT_EXCEEDED',
      message: 'Rate limited',
      details: { retry_after: 9999 },
    });
    assert.equal(extractRateLimitRetryAfterMs(hugeRetryAfter), MAX_RATE_LIMIT_WAIT_MS);

    const nonRateLimit429 = new ApiError({
      status: 429,
      code: 'PLAN_LIMIT_EXCEEDED',
      message: 'Plan limit',
    });
    assert.equal(extractRateLimitRetryAfterMs(nonRateLimit429), null);

    const serverErr = new ApiError({
      status: 500,
      code: 'INTERNAL_SERVER_ERROR',
      message: 'Server error',
    });
    assert.equal(extractRateLimitRetryAfterMs(serverErr), null);
    assert.equal(extractRateLimitRetryAfterMs(new Error('Network error')), null);
  });
});

describe('UploadQueue HTTP 429 heavy_io rate-limit handling', () => {
  it('pauses on 429 Retry-After and completes all 30 files without permanent failures', async () => {
    const WINDOW_LIMIT = 20;
    const RETRY_AFTER_SEC = 1;
    let windowStartMs = Date.now();
    let countInWindow = 0;
    let total429Responses = 0;
    let sawRateLimitedPending = false;
    let maxConcurrentObserved = 0;
    let inFlight = 0;

    const queue = createUploadQueue({
      uploadFn: async (payload) => {
        inFlight += 1;
        maxConcurrentObserved = Math.max(maxConcurrentObserved, inFlight);
        try {
          await new Promise((resolve) => setTimeout(resolve, 5));
          const nowMs = Date.now();
          if (nowMs - windowStartMs >= RETRY_AFTER_SEC * 1000) {
            windowStartMs = nowMs;
            countInWindow = 0;
          }
          countInWindow += 1;
          if (countInWindow > WINDOW_LIMIT) {
            total429Responses += 1;
            throw new ApiError({
              status: 429,
              code: 'RATE_LIMIT_EXCEEDED',
              message: 'Bạn thao tác hơi nhanh, vui lòng thử lại sau 1 giây.',
              details: { policy: 'heavy_io', retry_after: RETRY_AFTER_SEC },
            });
          }
          const title = payload.title || 'untitled.txt';
          return makeDoc(`doc-${title}`, title);
        } finally {
          inFlight -= 1;
        }
      },
      getDocumentFn: async (docId) => makeDoc(docId, docId),
      getPlanCode: () => 'free',
      invalidateQueries: () => {},
      addToast: () => {},
      showUpgradePrompt: () => {},
      enqueueDelayMs: 5,
      nextUploadDelayMs: 5,
      retryBufferMs: 50,
      progressTickMs: 500,
    });

    const files = Array.from({ length: 30 }, (_, idx) => makeTxtFile(idx + 1));
    queue.enqueueFiles(files);

    await waitUntil(() => {
      if (queue.items.value.some((it) => it.status === 'failed')) {
        throw new Error('Unexpected permanently failed item during 429 backoff');
      }
      if (queue.items.value.some((it) => it.status === 'pending' && it.rateLimitUntil !== undefined)) {
        sawRateLimitedPending = true;
      }
      return queue.items.value.length === 30 && queue.items.value.every((it) => it.status === 'completed');
    }, 6000);

    queue.dispose();

    assert.equal(queue.items.value.length, 30);
    assert.equal(queue.items.value.filter((it) => it.status === 'completed').length, 30);
    assert.equal(queue.items.value.filter((it) => it.status === 'failed').length, 0);
    assert.ok(total429Responses >= 1, 'Expected heavy_io 429 to be triggered after 20 files');
    assert.ok(
      total429Responses <= MAX_CONCURRENT_UPLOADS,
      `Queue should pause after hitting 429 (got ${total429Responses} 429s)`,
    );
    assert.ok(sawRateLimitedPending, 'Expected rate-limited items to re-enter pending with wait timestamp');
    assert.ok(maxConcurrentObserved <= MAX_CONCURRENT_UPLOADS);
  });

  it('marks item failed immediately on non-429 server errors', async () => {
    const queue = createUploadQueue({
      uploadFn: async () => {
        throw new ApiError({
          status: 500,
          code: 'INTERNAL_SERVER_ERROR',
          message: 'Lỗi máy chủ nội bộ.',
        });
      },
      getDocumentFn: async (docId) => makeDoc(docId, docId),
      getPlanCode: () => 'free',
      invalidateQueries: () => {},
      addToast: () => {},
      showUpgradePrompt: () => {},
      enqueueDelayMs: 5,
      nextUploadDelayMs: 5,
      retryBufferMs: 0,
    });

    queue.enqueueFiles([makeTxtFile(1)]);

    await waitUntil(() => queue.items.value[0]?.status === 'failed', 2000);
    queue.dispose();

    assert.equal(queue.items.value[0]?.status, 'failed');
    assert.equal(queue.items.value[0]?.error, 'Lỗi máy chủ nội bộ.');
  });

  it('fails gracefully after exceeding maxRateLimitRetries on persistent 429', async () => {
    let attempts = 0;
    const queue = createUploadQueue({
      uploadFn: async () => {
        attempts += 1;
        throw new ApiError({
          status: 429,
          code: 'RATE_LIMIT_EXCEEDED',
          message: 'Quá giới hạn liên tục.',
          details: { retry_after: 1 },
        });
      },
      getDocumentFn: async (docId) => makeDoc(docId, docId),
      getPlanCode: () => 'free',
      invalidateQueries: () => {},
      addToast: () => {},
      showUpgradePrompt: () => {},
      maxRateLimitRetries: 1,
      enqueueDelayMs: 5,
      nextUploadDelayMs: 5,
      retryBufferMs: 0,
    });

    queue.enqueueFiles([makeTxtFile(1)]);

    await waitUntil(() => queue.items.value[0]?.status === 'failed', 3500);
    queue.dispose();

    assert.equal(attempts, 2);
    assert.equal(queue.items.value[0]?.status, 'failed');
    assert.equal(queue.items.value[0]?.error, 'Quá giới hạn liên tục.');
    assert.equal(MAX_RATE_LIMIT_RETRIES, 5);
  });
});
