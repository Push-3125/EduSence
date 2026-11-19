import test from 'node:test';
import assert from 'node:assert/strict';
import { buildQueryString } from './query';

test('buildQueryString handles empty or undefined params', () => {
  assert.equal(buildQueryString(), '');
  assert.equal(buildQueryString({}), '');
});

test('buildQueryString serializes valid query values and skips null/undefined/empty string', () => {
  const result = buildQueryString({
    page: 1,
    limit: 20,
    search: 'math',
    is_active: true,
    empty: '',
    nullVal: null,
    undefinedVal: undefined,
  });

  assert.equal(result, '?page=1&limit=20&search=math&is_active=true');
});
