import { describe, expect, it } from 'vitest'

import type { Schemas } from '@/api/schema'
import { findConflicts } from '../calendar'

function event(id: string, start: string, end?: string): Schemas['CalendarEventResponse'] {
  return { id, event_type: 'class_session', title: id, start_time: start, end_time: end ?? null }
}

describe('findConflicts', () => {
  it('reports overlapping events', () => {
    const pairs = findConflicts([
      event('a', '2026-03-18T14:00:00Z', '2026-03-18T16:30:00Z'),
      event('b', '2026-03-18T15:00:00Z', '2026-03-18T17:00:00Z'),
    ])
    expect(pairs.map(([first, second]) => [first.id, second.id])).toEqual([['a', 'b']])
  })

  it('does not treat back-to-back events as a conflict', () => {
    expect(
      findConflicts([
        event('a', '2026-03-18T07:00:00Z', '2026-03-18T09:00:00Z'),
        event('b', '2026-03-18T09:00:00Z', '2026-03-18T11:00:00Z'),
      ]),
    ).toEqual([])
  })

  it('ignores deadlines that have no end time', () => {
    expect(
      findConflicts([
        event('a', '2026-03-18T07:00:00Z', '2026-03-18T09:00:00Z'),
        event('deadline', '2026-03-18T08:00:00Z'),
      ]),
    ).toEqual([])
  })
})
