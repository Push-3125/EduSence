import { describe, expect, it } from 'vitest'

import type { Schemas } from '@/api/schema'
import { workloadHours } from '../calendar'
import { findShift, shiftEnd } from '../exams'
import { completionStreak, groupByWeek, itemHours } from '../plans'
import { parseSummary } from '../summary'

function item(overrides: Partial<Schemas['StudyPlanItemDTO']>): Schemas['StudyPlanItemDTO'] {
  return {
    id: 'i',
    study_plan_id: 'p',
    title: 'Mục',
    scheduled_start: '2026-03-18T07:00:00Z',
    created_at: '2026-03-01T00:00:00Z',
    updated_at: '2026-03-01T00:00:00Z',
    ...overrides,
  }
}

describe('plan helpers', () => {
  it('computes item duration and ignores items without an end', () => {
    expect(itemHours(item({ scheduled_end: '2026-03-18T08:30:00Z' }))).toBe(1.5)
    expect(itemHours(item({ scheduled_end: null }))).toBe(0)
  })

  it('counts consecutive completed days up to yesterday', () => {
    const now = new Date(2026, 2, 20, 12)
    const streak = completionStreak(
      [
        item({ completed_at: new Date(2026, 2, 19, 9).toISOString() }),
        item({ completed_at: new Date(2026, 2, 18, 9).toISOString() }),
        item({ completed_at: new Date(2026, 2, 15, 9).toISOString() }),
      ],
      now,
    )
    expect(streak).toBe(2)
  })

  it('returns zero when nothing was completed recently', () => {
    expect(completionStreak([item({ completed_at: new Date(2026, 2, 1).toISOString() })], new Date(2026, 2, 20))).toBe(0)
  })

  it('groups items into Monday-based weeks in order', () => {
    const weeks = groupByWeek([
      item({ id: 'later', scheduled_start: new Date(2026, 2, 24, 8).toISOString() }),
      item({ id: 'a', scheduled_start: new Date(2026, 2, 16, 8).toISOString() }),
      item({ id: 'b', scheduled_start: new Date(2026, 2, 22, 8).toISOString() }),
    ])
    expect(weeks.map((week) => week.items.map((entry) => entry.id))).toEqual([['a', 'b'], ['later']])
  })
})

describe('workloadHours', () => {
  it('sums durations by event type and skips deadlines', () => {
    const hours = workloadHours([
      { id: '1', event_type: 'exam', title: 'a', start_time: '2026-03-18T07:00:00Z', end_time: '2026-03-18T09:00:00Z' },
      { id: '2', event_type: 'exam', title: 'b', start_time: '2026-03-19T07:00:00Z', end_time: '2026-03-19T08:00:00Z' },
      { id: '3', event_type: 'assignment', title: 'c', start_time: '2026-03-19T07:00:00Z' },
    ])
    expect(hours).toEqual({ exam: 3 })
  })
})

describe('exam shifts', () => {
  it('recognises a named shift only when start and duration both match', () => {
    const start = new Date(2026, 2, 23, 9, 30)
    expect(findShift(start, 90)?.label).toBe('Ca 2')
    expect(findShift(start, 60)).toBeUndefined()
  })

  it('computes the end time of a shift', () => {
    expect(shiftEnd({ start: '07:30', minutes: 120 })).toBe('09:30')
  })
})

describe('parseSummary', () => {
  it('splits headings, bullets and paragraphs and strips bold markers', () => {
    expect(parseSummary('## Ý chính\n- **Chỉ mục**: B-Tree\n\nKết luận')).toEqual([
      { kind: 'heading', text: 'Ý chính' },
      { kind: 'bullet', text: 'Chỉ mục: B-Tree' },
      { kind: 'text', text: 'Kết luận' },
    ])
  })

  it('keeps markup as literal text', () => {
    expect(parseSummary('<img src=x onerror=alert(1)>')[0]?.text).toContain('<img')
  })
})
