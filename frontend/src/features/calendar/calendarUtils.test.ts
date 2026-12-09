import test from 'node:test';
import assert from 'node:assert/strict';
import {
  addDays,
  formatWeekRangeLabel,
  getWeekApiBounds,
  getWeekDays,
  getWeekStart,
  isSameWeek,
  matchEventToDayAndSlot,
  parseDateInputValue,
  toLocalDateKey,
} from './calendarUtils';
import type { CalendarEventResponse } from '../../types';

test('getWeekStart returns Monday of the given week including Sunday', () => {
  const wednesday = new Date(2026, 10, 18, 15, 30); // Wed 18/11/2026
  const mondayFromWed = getWeekStart(wednesday);
  assert.equal(toLocalDateKey(mondayFromWed), '2026-11-16');

  const sunday = new Date(2026, 10, 22, 20, 0); // Sun 22/11/2026
  const mondayFromSun = getWeekStart(sunday);
  assert.equal(toLocalDateKey(mondayFromSun), '2026-11-16');
});

test('getWeekDays generates 7 days Monday to Sunday and marks today accurately', () => {
  const weekStart = getWeekStart(new Date(2026, 10, 18));
  const days = getWeekDays(weekStart, new Date(2026, 10, 18));
  assert.equal(days.length, 7);
  assert.equal(days[0].dayName, 'Thứ Hai');
  assert.equal(days[0].dateStr, '16/11');
  assert.equal(days[2].dateKey, '2026-11-18');
  assert.equal(days[2].isToday, true);
  assert.equal(days[6].dayName, 'Chủ Nhật');
  assert.equal(days[6].dateStr, '22/11');
  assert.equal(days[0].isToday, false);
});

test('formatWeekRangeLabel and isSameWeek work across week navigation', () => {
  const today = new Date(2026, 10, 18);
  const currentWeekStart = getWeekStart(today);
  const nextWeekStart = addDays(currentWeekStart, 7);

  assert.equal(isSameWeek(currentWeekStart, today), true);
  assert.equal(isSameWeek(nextWeekStart, today), false);
  assert.match(formatWeekRangeLabel(currentWeekStart), /^Tuần \d+ \(16\/11\/2026 - 22\/11\/2026\)$/);
});

test('matchEventToDayAndSlot filters by exact local date and covers all day slots including 23:59 deadline', () => {
  const evMorning: CalendarEventResponse = {
    id: '1',
    event_type: 'class_session',
    title: 'Buổi sáng',
    start_time: new Date(2026, 10, 18, 8, 0).toISOString(),
  };
  const evLateSession: CalendarEventResponse = {
    id: '2',
    event_type: 'study_plan_item',
    title: 'Ôn tập cuối ngày',
    start_time: new Date(2026, 10, 18, 23, 59).toISOString(),
  };
  const evNextWeek: CalendarEventResponse = {
    id: '3',
    event_type: 'exam',
    title: 'Thi tuần sau',
    start_time: new Date(2026, 10, 25, 8, 0).toISOString(),
  };

  assert.equal(matchEventToDayAndSlot(evMorning, '2026-11-18', 'morning_1'), true);
  assert.equal(matchEventToDayAndSlot(evMorning, '2026-11-18', 'evening'), false);
  assert.equal(matchEventToDayAndSlot(evLateSession, '2026-11-18', 'evening'), true);
  assert.equal(matchEventToDayAndSlot(evNextWeek, '2026-11-18', 'morning_1'), false);
  assert.equal(matchEventToDayAndSlot(evNextWeek, '2026-11-25', 'morning_1'), true);
});

test('parseDateInputValue and getWeekApiBounds handle valid and invalid dates', () => {
  const parsed = parseDateInputValue('2026-12-18');
  assert.ok(parsed);
  assert.equal(toLocalDateKey(parsed), '2026-12-18');
  assert.equal(parseDateInputValue('2026-02-31'), null);

  const bounds = getWeekApiBounds(getWeekStart(parsed));
  assert.ok(new Date(bounds.from_date) < new Date(bounds.to_date));
});
