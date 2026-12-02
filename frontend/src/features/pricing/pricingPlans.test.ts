import { describe, it } from 'node:test';
import assert from 'node:assert/strict';
import fs from 'node:fs';
import path from 'node:path';
import {
  MAX_FILE_SIZE_BYTES,
  PRO_MAX_FILE_SIZE_BYTES,
  getMaxFileSizeBytesForPlan,
} from '../documents/useUploadQueue';
import { MOCK_PAYMENT_QR, MOCK_QUOTA_POLICIES, MOCK_SUBSCRIPTION_PLANS } from '../../mocks/data';
import { resolveMockRequest } from '../../mocks/handlers';

describe('Pro 99k pricing & plan-aware upload caps (P99-07)', () => {
  it('resolves 20MB for Free and 50MB for Pro upload limits', () => {
    assert.equal(getMaxFileSizeBytesForPlan('free'), MAX_FILE_SIZE_BYTES);
    assert.equal(getMaxFileSizeBytesForPlan(undefined), MAX_FILE_SIZE_BYTES);
    assert.equal(getMaxFileSizeBytesForPlan('pro'), PRO_MAX_FILE_SIZE_BYTES);
    assert.equal(getMaxFileSizeBytesForPlan('PRO'), 50 * 1024 * 1024);
  });

  it('serves dynamic Free (50 req / 15k tok) and Pro (99,000đ / 300 req / 80k tok) via mock /plans', async () => {
    const res = (await resolveMockRequest({
      method: 'GET',
      path: '/api/v1/subscriptions/plans',
    })) as { success: boolean; data: typeof MOCK_SUBSCRIPTION_PLANS };
    assert.equal(res.success, true);
    const free = res.data.find((p) => p.code === 'free');
    const pro = res.data.find((p) => p.code === 'pro');
    assert.ok(free && pro);
    assert.equal(free.price_vnd, 0);
    assert.equal(free.request_limit_per_day, 50);
    assert.equal(free.token_limit_per_day, 15000);
    assert.equal(free.max_file_mb, 20);
    assert.equal(free.max_pages, 100);
    assert.equal(free.max_courses, 5);

    assert.equal(pro.price_vnd, 99000);
    assert.equal(pro.duration_days, 30);
    assert.equal(pro.request_limit_per_day, 300);
    assert.equal(pro.token_limit_per_day, 80000);
    assert.equal(pro.max_file_mb, 50);
    assert.equal(pro.max_pages, 500);
    assert.equal(pro.max_courses, null);

    assert.equal(MOCK_PAYMENT_QR.amount_vnd, 99000);
    assert.ok(MOCK_PAYMENT_QR.qr_url.includes('amount=99000'));
    assert.equal(MOCK_QUOTA_POLICIES[0].request_limit_per_day, 50);
    assert.equal(MOCK_QUOTA_POLICIES[1].request_limit_per_day, 300);
  });

  it('removes legacy hardcoded 50.000 / 20 lượt / 200 lượt strings from PricingPage.vue', () => {
    const pricingSrc = fs.readFileSync(
      path.resolve(process.cwd(), 'src/features/pricing/PricingPage.vue'),
      'utf-8'
    );
    assert.equal(pricingSrc.includes('50.000'), false);
    assert.equal(pricingSrc.includes('20 lượt'), false);
    assert.equal(pricingSrc.includes('200 lượt'), false);
    assert.equal(pricingSrc.includes('useSubscriptionPlans'), true);
  });
});
