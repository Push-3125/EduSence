import test from 'node:test';
import assert from 'node:assert/strict';
import { buildAnswerText, isQuestionAnswered } from './answerUtils';

test('buildAnswerText formats multiple choice single option correctly', () => {
  const result = buildAnswerText('multiple_choice', 'B. O(log n)');
  assert.equal(result, 'B. O(log n)');
});

test('buildAnswerText maps numeric index to letter for multiple choice', () => {
  assert.equal(buildAnswerText('multiple_choice', 0), 'A');
  assert.equal(buildAnswerText('multiple_choice', 1), 'B');
  assert.equal(buildAnswerText('multiple_choice', 2), 'C');
  assert.equal(buildAnswerText('multiple_choice', 3), 'D');
});

test('buildAnswerText handles array of selected options', () => {
  const result = buildAnswerText('multiple_choice', ['Option A', 'Option C']);
  assert.equal(result, 'Option A, Option C');
});

test('buildAnswerText handles essay text and whitespace trimming', () => {
  const essayInput = '  Đây là bài làm tự luận phân tích thuật toán.   ';
  const result = buildAnswerText('essay', essayInput);
  assert.equal(result, 'Đây là bài làm tự luận phân tích thuật toán.');
});

test('buildAnswerText handles null and undefined safely', () => {
  assert.equal(buildAnswerText('multiple_choice', null), '');
  assert.equal(buildAnswerText('essay', undefined), '');
});

test('isQuestionAnswered verifies answered status', () => {
  assert.equal(isQuestionAnswered('A'), true);
  assert.equal(isQuestionAnswered(''), false);
  assert.equal(isQuestionAnswered('   '), false);
  assert.equal(isQuestionAnswered(null), false);
  assert.equal(isQuestionAnswered([]), false);
  assert.equal(isQuestionAnswered(['A']), true);
});
