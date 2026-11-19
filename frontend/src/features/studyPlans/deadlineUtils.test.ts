import test from 'node:test';
import assert from 'node:assert/strict';
import {
  formatDeadlineDateVN,
  getGoalDeadlineInfo,
  getRemainingDaysToDeadline,
  getVietnamDayStartUtcMs,
} from './deadlineUtils';

test('getVietnamDayStartUtcMs normalizes UTC midnight and UTC+7 boundary timestamps to VN calendar day', () => {
  // 2026-11-20T00:00:00Z is 07:00:00+07:00 on 2026-11-20
  assert.equal(
    getVietnamDayStartUtcMs('2026-11-20T00:00:00Z'),
    Date.UTC(2026, 10, 20)
  );
  // 2026-11-19T17:00:00Z is 00:00:00+07:00 on 2026-11-20
  assert.equal(
    getVietnamDayStartUtcMs('2026-11-19T17:00:00Z'),
    Date.UTC(2026, 10, 20)
  );
  // 2026-11-19T16:59:59Z is 23:59:59+07:00 on 2026-11-19
  assert.equal(
    getVietnamDayStartUtcMs('2026-11-19T16:59:59Z'),
    Date.UTC(2026, 10, 19)
  );
});

test('getRemainingDaysToDeadline handles Asia/Ho_Chi_Minh 23:30 VN vs 00:30 VN boundary without off-by-one', () => {
  const deadline = '2026-11-20T00:00:00Z'; // 20/11/2026 in VN
  const nov18At2330VN = '2026-11-18T16:30:00Z'; // 23:30 VN on 18/11
  const nov19At0030VN = '2026-11-18T17:30:00Z'; // 00:30 VN on 19/11

  assert.equal(getRemainingDaysToDeadline(deadline, nov18At2330VN), 2);
  assert.equal(getRemainingDaysToDeadline(deadline, nov19At0030VN), 1);
});

test('getRemainingDaysToDeadline returns 0 for today deadline regardless of time in VN', () => {
  const deadline = '2026-11-20';
  const morningVN = '2026-11-20T01:00:00Z'; // 08:00 VN on 20/11
  const lateNightVN = '2026-11-20T16:45:00Z'; // 23:45 VN on 20/11

  assert.equal(getRemainingDaysToDeadline(deadline, morningVN), 0);
  assert.equal(getRemainingDaysToDeadline(deadline, lateNightVN), 0);
});

test('getRemainingDaysToDeadline clamps past deadlines to 0 and computes future deadlines accurately', () => {
  const now = '2026-11-18T10:00:00Z'; // 17:00 VN on 18/11

  assert.equal(getRemainingDaysToDeadline('2026-11-15T00:00:00Z', now), 0);
  assert.equal(getRemainingDaysToDeadline('2026-11-25T00:00:00Z', now), 7);
});

test('getGoalDeadlineInfo binds both daysLeft and formattedDate to the same deadline in Asia/Ho_Chi_Minh', () => {
  const now = '2026-11-18T17:30:00Z'; // 00:30 VN on 19/11/2026
  const utcEveningDeadline = '2026-11-19T17:00:00Z'; // 00:00 VN on 20/11/2026

  const info = getGoalDeadlineInfo(utcEveningDeadline, now);
  assert.deepEqual(info, {
    daysLeft: 1,
    formattedDate: '20/11/2026',
  });
});

test('formatDeadlineDateVN and getGoalDeadlineInfo handle missing or invalid deadlines safely', () => {
  assert.equal(formatDeadlineDateVN(null), 'Chưa đặt hạn');
  assert.equal(formatDeadlineDateVN(undefined), 'Chưa đặt hạn');
  assert.equal(formatDeadlineDateVN('not-a-date'), 'Chưa đặt hạn');

  assert.deepEqual(getGoalDeadlineInfo(null, '2026-11-18T00:00:00Z'), {
    daysLeft: 0,
    formattedDate: 'Chưa đặt hạn',
  });
});
