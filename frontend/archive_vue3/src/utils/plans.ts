import type { Schemas } from '@/api/schema'
import { addDays, startOfWeek, toIsoDate } from './format'

type PlanItem = Schemas['StudyPlanItemDTO']

export function itemHours(item: PlanItem): number {
  if (!item.scheduled_end) return 0
  const duration = new Date(item.scheduled_end).getTime() - new Date(item.scheduled_start).getTime()
  return Math.max(duration, 0) / 3_600_000
}

/** Consecutive days, ending today or yesterday, with at least one completed item. */
export function completionStreak(items: PlanItem[], now: Date = new Date()): number {
  const days = new Set(items.flatMap((item) => (item.completed_at ? [toIsoDate(new Date(item.completed_at))] : [])))
  let day = days.has(toIsoDate(now)) ? now : addDays(now, -1)
  let streak = 0
  while (days.has(toIsoDate(day))) {
    streak += 1
    day = addDays(day, -1)
  }
  return streak
}

export interface PlanWeek {
  start: Date
  items: PlanItem[]
}

/** Groups items by Monday-based week, oldest first. */
export function groupByWeek(items: PlanItem[]): PlanWeek[] {
  const weeks = new Map<string, PlanWeek>()
  for (const item of items) {
    const start = startOfWeek(new Date(item.scheduled_start))
    const key = toIsoDate(start)
    if (!weeks.has(key)) weeks.set(key, { start, items: [] })
    weeks.get(key)?.items.push(item)
  }
  return [...weeks.values()].sort((a, b) => a.start.getTime() - b.start.getTime())
}
