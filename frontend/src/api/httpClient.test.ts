import test from 'node:test';
import assert from 'node:assert/strict';
import { normalizeApiError } from './httpClient';
import { shouldRetryQuery } from '../lib/queryClient';

test('normalizeApiError parses RuntimeErrorEnvelope format', () => {
  const payload = {
    success: false,
    error: {
      code: 'COURSE_NOT_FOUND',
      message: 'Môn học không tồn tại trong hệ thống.',
      details: { course_id: '123' },
    },
  };

  const err = normalizeApiError(404, payload);
  assert.equal(err.status, 404);
  assert.equal(err.code, 'COURSE_NOT_FOUND');
  assert.equal(err.message, 'Môn học không tồn tại trong hệ thống.');
});

test('normalizeApiError parses FastAPI HTTPValidationError format (422)', () => {
  const payload = {
    detail: [
      {
        loc: ['body', 'email'],
        msg: 'value is not a valid email address',
        type: 'value_error.email',
      },
    ],
  };

  const err = normalizeApiError(422, payload);
  assert.equal(err.status, 422);
  assert.equal(err.code, 'VALIDATION_ERROR');
  assert.match(err.message, /email/);
});

test('normalizeApiError provides fallback message for generic HTTP 401', () => {
  const err = normalizeApiError(401, null);
  assert.equal(err.status, 401);
  assert.equal(err.code, 'HTTP_401');
  assert.equal(err.message, 'Phiên đăng nhập đã hết hạn.');
});


test('normalizeApiError formats friendly Vietnamese message for HTTP 429 with Retry-After header', () => {
  const payload = {
    success: false,
    error: {
      code: 'RATE_LIMIT_EXCEEDED',
      message: 'Too many requests',
      details: { policy: 'general', retry_after: 25 },
    },
  };

  const err = normalizeApiError(429, payload, '18');
  assert.equal(err.status, 429);
  assert.equal(err.code, 'RATE_LIMIT_EXCEEDED');
  assert.equal(err.message, 'Bạn thao tác hơi nhanh, vui lòng thử lại sau 18 giây.');
});

test('normalizeApiError handles HTTP 429 without JSON body', () => {
  const err = normalizeApiError(429, null, '42');
  assert.equal(err.status, 429);
  assert.equal(err.code, 'RATE_LIMIT_EXCEEDED');
  assert.equal(err.message, 'Bạn thao tác hơi nhanh, vui lòng thử lại sau 42 giây.');
});

test('shouldRetryQuery never retries 429 or auth errors but retries transient errors once', () => {
  const err429 = normalizeApiError(429, null, '10');
  assert.equal(shouldRetryQuery(0, err429), false);
  assert.equal(shouldRetryQuery(0, { status: 401 }), false);
  assert.equal(shouldRetryQuery(0, { status: 503 }), true);
  assert.equal(shouldRetryQuery(1, { status: 503 }), false);
});
