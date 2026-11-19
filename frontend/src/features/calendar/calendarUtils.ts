import type { CalendarEventResponse } from '../../types';

export interface TimeSlot {
  id: 'morning_1' | 'morning_2' | 'afternoon_1' | 'afternoon_2' | 'evening';
  label: string;
  period: string;
  startTime: string;
  endTime: string;
}

export const TIME_SLOTS: TimeSlot[] = [
  { id: 'morning_1', label: 'Sáng (Ca 1)', period: 'Sáng', startTime: '07:30', endTime: '09:30' },
  { id: 'morning_2', label: 'Sáng (Ca 2)', period: 'Sáng', startTime: '09:45', endTime: '11:45' },
  { id: 'afternoon_1', label: 'Chiều (Ca 1)', period: 'Chiều', startTime: '13:30', endTime: '15:30' },
  { id: 'afternoon_2', label: 'Chiều (Ca 2)', period: 'Chiều', startTime: '15:45', endTime: '17:45' },
  { id: 'evening', label: 'Buổi tối', period: 'Tối', startTime: '18:00', endTime: '20:30' },
];

export interface DayColumn {
  dayOfWeek: number; // 1 = Thứ 2, ..., 6 = Thứ 7, 0 = Chủ nhật
  dayName: string;
  dateStr: string; // dd/MM
  dateKey: string; // YYYY-MM-DD (local)
  date: Date;
  isToday: boolean;
}

const DAY_NAMES: Record<number, string> = {
  1: 'Thứ Hai',
  2: 'Thứ Ba',
  3: 'Thứ Tư',
  4: 'Thứ Năm',
  5: 'Thứ Sáu',
  6: 'Thứ Bảy',
  0: 'Chủ Nhật',
};

export function toLocalDateKey(date: Date): string {
  const y = date.getFullYear();
  const m = String(date.getMonth() + 1).padStart(2, '0');
  const d = String(date.getDate()).padStart(2, '0');
  return `${y}-${m}-${d}`;
}

export function formatShortDate(date: Date): string {
  const d = String(date.getDate()).padStart(2, '0');
  const m = String(date.getMonth() + 1).padStart(2, '0');
  return `${d}/${m}`;
}

export function formatFullDate(date: Date): string {
  const d = String(date.getDate()).padStart(2, '0');
  const m = String(date.getMonth() + 1).padStart(2, '0');
  const y = date.getFullYear();
  return `${d}/${m}/${y}`;
}

/**
 * Trả về ngày Thứ Hai (00:00:00 local) của tuần chứa `date`.
 */
export function getWeekStart(date: Date): Date {
  const d = new Date(date.getFullYear(), date.getMonth(), date.getDate(), 0, 0, 0, 0);
  const day = d.getDay(); // 0 (CN) .. 6 (T7)
  const diffToMonday = day === 0 ? -6 : 1 - day;
  d.setDate(d.getDate() + diffToMonday);
  return d;
}

export function addDays(date: Date, days: number): Date {
  const next = new Date(date.getFullYear(), date.getMonth(), date.getDate(), 0, 0, 0, 0);
  next.setDate(next.getDate() + days);
  return next;
}

export function getIsoWeekNumber(date: Date): number {
  const target = new Date(Date.UTC(date.getFullYear(), date.getMonth(), date.getDate()));
  const dayNum = target.getUTCDay() || 7;
  target.setUTCDate(target.getUTCDate() + 4 - dayNum);
  const yearStart = new Date(Date.UTC(target.getUTCFullYear(), 0, 1));
  return Math.ceil(((target.getTime() - yearStart.getTime()) / 86400000 + 1) / 7);
}

export function isSameWeek(a: Date, b: Date): boolean {
  return toLocalDateKey(getWeekStart(a)) === toLocalDateKey(getWeekStart(b));
}

export function formatWeekRangeLabel(weekStart: Date): string {
  const weekEnd = addDays(weekStart, 6);
  const weekNum = getIsoWeekNumber(weekStart);
  return `Tuần ${weekNum} (${formatFullDate(weekStart)} - ${formatFullDate(weekEnd)})`;
}

export function getWeekDays(weekStart: Date, today: Date = new Date()): DayColumn[] {
  const todayKey = toLocalDateKey(today);
  const cols: DayColumn[] = [];
  for (let i = 0; i < 7; i += 1) {
    const d = addDays(weekStart, i);
    const dayOfWeek = d.getDay();
    const dateKey = toLocalDateKey(d);
    cols.push({
      dayOfWeek,
      dayName: DAY_NAMES[dayOfWeek],
      dateStr: formatShortDate(d),
      dateKey,
      date: d,
      isToday: dateKey === todayKey,
    });
  }
  return cols;
}

export function getWeekApiBounds(weekStart: Date): { from_date: string; to_date: string } {
  const start = new Date(
    weekStart.getFullYear(),
    weekStart.getMonth(),
    weekStart.getDate(),
    0,
    0,
    0,
    0
  );
  const endDate = addDays(weekStart, 6);
  const end = new Date(
    endDate.getFullYear(),
    endDate.getMonth(),
    endDate.getDate(),
    23,
    59,
    59,
    999
  );
  return {
    from_date: start.toISOString(),
    to_date: end.toISOString(),
  };
}

export function resolveSlotIdForDate(date: Date): TimeSlot['id'] {
  const totalMinutes = date.getHours() * 60 + date.getMinutes();
  if (totalMinutes < 9 * 60 + 45) return 'morning_1';
  if (totalMinutes < 13 * 60) return 'morning_2';
  if (totalMinutes < 15 * 60 + 45) return 'afternoon_1';
  if (totalMinutes < 18 * 60) return 'afternoon_2';
  return 'evening';
}

export function matchEventToDayAndSlot(
  ev: CalendarEventResponse,
  dayDateKey: string,
  slotId: TimeSlot['id']
): boolean {
  const evDate = new Date(ev.start_time);
  if (Number.isNaN(evDate.getTime())) return false;
  if (toLocalDateKey(evDate) !== dayDateKey) return false;
  return resolveSlotIdForDate(evDate) === slotId;
}

export function parseDateInputValue(value: string): Date | null {
  if (!/^\d{4}-\d{2}-\d{2}$/.test(value)) return null;
  const [y, m, d] = value.split('-').map(Number);
  const parsed = new Date(y, m - 1, d, 0, 0, 0, 0);
  if (
    parsed.getFullYear() !== y ||
    parsed.getMonth() !== m - 1 ||
    parsed.getDate() !== d
  ) {
    return null;
  }
  return parsed;
}
