import test from 'node:test';
import assert from 'node:assert/strict';
import { normalizeApiError } from './httpClient';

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
