import type { Schemas } from '@/api/schema'

type CalendarEvent = Schemas['CalendarEventResponse']

/** Pairs of timed events that overlap. Events without an end time are deadlines and never clash. */
export function findConflicts(events: CalendarEvent[]): [CalendarEvent, CalendarEvent][] {
  const timed = events
    .filter((event) => event.end_time)
    .sort((a, b) => new Date(a.start_time).getTime() - new Date(b.start_time).getTime())
  const pairs: [CalendarEvent, CalendarEvent][] = []

  timed.forEach((first, index) => {
    const firstEnd = new Date(first.end_time as string).getTime()
    for (const second of timed.slice(index + 1)) {
      if (new Date(second.start_time).getTime() >= firstEnd) break
      pairs.push([first, second])
    }
  })
  return pairs
}
