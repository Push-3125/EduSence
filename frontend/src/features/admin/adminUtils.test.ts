import { describe, it } from 'node:test';
import assert from 'node:assert/strict';
import fs from 'node:fs';
import path from 'node:path';
import {
  formatBytes,
  formatFeatureLabel,
  formatLatency,
  formatLogStatusLabel,
  formatStorageStatusLabel,
  formatTokens,
  formatUsdCost,
  isQuotaDraftDirty,
  toQuotaDraftStrings,
  validateQuotaDraft,
} from './adminUtils';
import type { QuotaPolicyData } from '../../types/admin';

function readSrc(rel: string): string {
  return fs.readFileSync(path.resolve(process.cwd(), 'src', rel), 'utf8');
}

const samplePolicy: QuotaPolicyData = {
  id: 'p-1',
  plan_id: 'plan-free',
  plan_code: 'free',
  plan_name: 'Gói Miễn Phí',
  request_limit_per_day: 20,
  token_limit_per_day: 15000,
  warning_threshold_percent: 80,
  updated_by: null,
  updater_email: 'admin@edusense.vn',
  created_at: '2026-01-01T00:00:00Z',
  updated_at: '2026-01-01T00:00:00Z',
};

describe('Admin UI formatting, validation, and API guards', () => {
  it('formats token counts across small, thousand, and million ranges', () => {
    assert.equal(formatTokens(0), '0');
    assert.equal(formatTokens(-10), '0');
    assert.equal(formatTokens(450), '450');
    assert.equal(formatTokens(1500), '1.5k');
    assert.equal(formatTokens(12000), '12k');
    assert.equal(formatTokens(1_250_000), '1.25M');
  });

  it('formats storage sizes in B, KB, MB, and GB', () => {
    assert.equal(formatBytes(0), '0 B');
    assert.equal(formatBytes(512), '512 B');
    assert.equal(formatBytes(1536), '1.5 KB');
    assert.equal(formatBytes(2 * 1024 * 1024), '2.0 MB');
    assert.equal(formatBytes(1.5 * 1024 * 1024 * 1024), '1.50 GB');
  });

  it('maps AI feature keys, storage statuses, and log statuses to Vietnamese labels', () => {
    assert.equal(formatFeatureLabel('rag_chat'), 'Hỏi đáp tài liệu (RAG)');
    assert.equal(formatFeatureLabel('question_generation_course'), 'Tạo câu hỏi theo môn');
    assert.equal(formatFeatureLabel('course_summary'), 'Tóm tắt môn học');
    assert.equal(formatFeatureLabel('chapter_summary_cache'), 'Tóm tắt chương (cache)');
    assert.equal(formatFeatureLabel('grading'), 'Chấm bài tự luận AI');
    assert.equal(formatFeatureLabel('chat'), 'Trò chuyện AI chung');
    assert.equal(formatFeatureLabel('assignment_gen'), 'Tạo bài tập (cũ)');
    assert.equal(formatFeatureLabel('assignment_ai_review'), 'Đánh giá bài tập (cũ)');
    assert.equal(formatFeatureLabel('custom_task'), 'custom task');
    assert.equal(formatStorageStatusLabel('embedded'), 'Đã nhúng');
    assert.equal(formatStorageStatusLabel('pending'), 'Đang chờ');
    assert.equal(formatStorageStatusLabel('failed'), 'Lỗi');
    assert.equal(formatLogStatusLabel('success'), 'Thành công');
    assert.equal(formatLogStatusLabel('failed'), 'Thất bại');
  });

  it('formats latencies across ms, seconds, and minutes with 60s carry', () => {
    assert.equal(formatLatency(null), '0ms');
    assert.equal(formatLatency(0), '0ms');
    assert.equal(formatLatency(420), '420ms');
    assert.equal(formatLatency(43030.43), '43.0s');
    assert.equal(formatLatency(59950), '1p');
    assert.equal(formatLatency(60000), '1p');
    assert.equal(formatLatency(293301.43), '4p 53s');
  });

  it('formats USD costs cleanly across micro and macro ranges', () => {
    assert.equal(formatUsdCost(0), '$0.00');
    assert.equal(formatUsdCost(0.00005), '< $0.0001');
    assert.equal(formatUsdCost(0.000488), '$0.0005');
    assert.equal(formatUsdCost(0.069904), '$0.070');
    assert.equal(formatUsdCost(12.345), '$12.35');
  });

  it('treats blank token_limit_per_day as unlimited (null) and validates bounds', () => {
    const unlimited = validateQuotaDraft({
      request_limit_per_day: '25',
      token_limit_per_day: '',
      warning_threshold_percent: '80',
    });
    assert.equal(unlimited.valid, true);
    assert.deepEqual(unlimited.payload, {
      request_limit_per_day: 25,
      token_limit_per_day: null,
      warning_threshold_percent: 80,
    });

    const invalid = validateQuotaDraft({
      request_limit_per_day: '0',
      token_limit_per_day: '500',
      warning_threshold_percent: '120',
    });
    assert.equal(invalid.valid, false);
    assert.ok(invalid.errors.request_limit_per_day);
    assert.ok(invalid.errors.token_limit_per_day);
    assert.ok(invalid.errors.warning_threshold_percent);
  });

  it('detects dirty state accurately against original QuotaPolicyData', () => {
    const initial = toQuotaDraftStrings(samplePolicy);
    assert.equal(isQuotaDraftDirty(initial, samplePolicy), false);

    assert.equal(
      isQuotaDraftDirty({ ...initial, token_limit_per_day: '' }, samplePolicy),
      true,
    );
  });

  it('ensures AdminQuotasPage calls only /api/v1/admin/ai/quotas (no alias calls)', () => {
    const adminApiSrc = readSrc('api/admin.ts');
    const quotasPageSrc = readSrc('features/admin/AdminQuotasPage.vue');
    assert.ok(!adminApiSrc.includes("'/api/v1/admin/quotas"));
    assert.ok(!quotasPageSrc.includes('Alias'));
  });
});
