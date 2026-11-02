import { formatTime, toIsoDate } from './format'

export interface ExamShift {
  id: string
  label: string
  start: string
  minutes: number
}

export const EXAM_SHIFTS: ExamShift[] = [
  { id: 'ca1', label: 'Ca 1', start: '07:30', minutes: 120 },
  { id: 'ca2', label: 'Ca 2', start: '09:30', minutes: 90 },
  { id: 'ca3', label: 'Ca 3', start: '13:30', minutes: 90 },
  { id: 'ca4', label: 'Ca 4', start: '15:30', minutes: 90 },
]

/** The named shift matching an exam's start and duration, if any. */
export function findShift(examAt: string | Date, minutes?: number | null): ExamShift | undefined {
  const start = formatTime(examAt)
  return EXAM_SHIFTS.find((shift) => shift.start === start && shift.minutes === minutes)
}

export function shiftEnd(shift: Pick<ExamShift, 'start' | 'minutes'>): string {
  const [hours = 0, minutes = 0] = shift.start.split(':').map(Number)
  return formatTime(new Date(2000, 0, 1, hours, minutes + shift.minutes))
}

/** Combines the form's local date and time into the ISO instant the API stores. */
export function examInstant(date: string, time: string): string {
  return new Date(`${date}T${time}`).toISOString()
}

export function examDateInput(examAt: string): string {
  return toIsoDate(new Date(examAt))
}
