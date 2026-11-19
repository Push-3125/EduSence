export const VIETNAM_TIMEZONE = 'Asia/Ho_Chi_Minh';
const MS_PER_DAY = 24 * 60 * 60 * 1000;

interface VietnamDateParts {
  year: number;
  month: number;
  day: number;
}

const vnDateFormatter = new Intl.DateTimeFormat('en-US', {
  timeZone: VIETNAM_TIMEZONE,
  year: 'numeric',
  month: '2-digit',
  day: '2-digit',
});

function parseValidDate(input: Date | string | number | null | undefined): Date | null {
  if (input === null || input === undefined || input === '') return null;
  const date = input instanceof Date ? input : new Date(input);
  return Number.isNaN(date.getTime()) ? null : date;
}

/**
 * Extracts calendar (year, month, day) in Asia/Ho_Chi_Minh (UTC+7).
 */
export function getVietnamDateParts(
  input: Date | string | number | null | undefined
): VietnamDateParts | null {
  const date = parseValidDate(input);
  if (!date) return null;

  const parts = vnDateFormatter.formatToParts(date);
  const year = Number(parts.find((p) => p.type === 'year')?.value);
  const month = Number(parts.find((p) => p.type === 'month')?.value);
  const day = Number(parts.find((p) => p.type === 'day')?.value);

  if (!year || !month || !day) return null;
  return { year, month, day };
}

/**
 * Normalizes a date/timestamp to 00:00:00 of its calendar day in Asia/Ho_Chi_Minh,
 * represented as a UTC midnight epoch ms for exact integer day-diff arithmetic.
 */
export function getVietnamDayStartUtcMs(
  input: Date | string | number | null | undefined
): number | null {
  const parts = getVietnamDateParts(input);
  if (!parts) return null;
  return Date.UTC(parts.year, parts.month - 1, parts.day);
}

/**
 * Formats a deadline date as DD/MM/YYYY in Asia/Ho_Chi_Minh.
 */
export function formatDeadlineDateVN(
  deadline: Date | string | number | null | undefined,
  fallback = 'Chưa đặt hạn'
): string {
  const parts = getVietnamDateParts(deadline);
  if (!parts) return fallback;
  const dd = String(parts.day).padStart(2, '0');
  const mm = String(parts.month).padStart(2, '0');
  return `${dd}/${mm}/${parts.year}`;
}

/**
 * Computes remaining whole days until deadline after normalizing both `deadline`
 * and `now` to 00:00:00 in Asia/Ho_Chi_Minh (UTC+7). Clamps past/invalid deadlines to 0.
 */
export function getRemainingDaysToDeadline(
  deadline: Date | string | number | null | undefined,
  now: Date | string | number = new Date()
): number {
  const deadlineStartMs = getVietnamDayStartUtcMs(deadline);
  const nowStartMs = getVietnamDayStartUtcMs(now);
  if (deadlineStartMs === null || nowStartMs === null) return 0;
  return Math.max(0, Math.round((deadlineStartMs - nowStartMs) / MS_PER_DAY));
}

export interface GoalDeadlineInfo {
  daysLeft: number;
  formattedDate: string;
}

/**
 * Derives both the countdown and displayed deadline label from the exact same deadline value.
 */
export function getGoalDeadlineInfo(
  deadline: Date | string | number | null | undefined,
  now: Date | string | number = new Date(),
  fallback = 'Chưa đặt hạn'
): GoalDeadlineInfo {
  return {
    daysLeft: getRemainingDaysToDeadline(deadline, now),
    formattedDate: formatDeadlineDateVN(deadline, fallback),
  };
}
