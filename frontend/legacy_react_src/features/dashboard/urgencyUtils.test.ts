import test from 'node:test';
import assert from 'node:assert/strict';
import { getDeadlineUrgency } from './urgencyUtils';

const BASE_NOW = new Date('2026-11-09T08:00:00Z').getTime();

test('getDeadlineUrgency returns danger (red) when overdue or within 24 hours', () => {
  const overdue = getDeadlineUrgency('2026-11-07T08:00:00Z', 'pending', BASE_NOW);
  assert.equal(overdue.level, 'danger');
  assert.equal(overdue.iconColorClass, 'text-red-600');

  const urgent20h = getDeadlineUrgency('2026-11-10T04:00:00Z', 'in_progress', BASE_NOW);
  assert.equal(urgent20h.level, 'danger');
  assert.equal(urgent20h.iconColorClass, 'text-red-600');
});

test('getDeadlineUrgency returns warning (yellow/amber) when due within 1 to 5 days', () => {
  const in3Days = getDeadlineUrgency('2026-11-12T16:59:00Z', 'in_progress', BASE_NOW);
  assert.equal(in3Days.level, 'warning');
  assert.equal(in3Days.iconColorClass, 'text-amber-500');
});

test('getDeadlineUrgency returns safe (green) when more than 5 days away or completed', () => {
  const in11Days = getDeadlineUrgency('2026-11-20T08:00:00Z', 'scheduled', BASE_NOW);
  assert.equal(in11Days.level, 'safe');
  assert.equal(in11Days.iconColorClass, 'text-emerald-600');

  const completed = getDeadlineUrgency('2026-11-08T08:00:00Z', 'completed', BASE_NOW);
  assert.equal(completed.level, 'safe');
  assert.equal(completed.iconColorClass, 'text-emerald-600');
});
