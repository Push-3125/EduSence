import type { Schemas } from '@/api/schema'

type CalendarEvent = Schemas['CalendarEventResponse']

export const TIME_SLOTS = [
  { label: '07:00', from: 0, to: 10 },
  { label: '10:00', from: 10, to: 13 },
  { label: '13:00', from: 13, to: 16 },
  { label: '16:00', from: 16, to: 19 },
  { label: '19:00', from: 19, to: 24 },
]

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

/** Scheduled hours per event type; events without an end time take no time. */
export function workloadHours(events: CalendarEvent[]): Record<string, number> {
  const hours: Record<string, number> = {}
  for (const event of events) {
    if (!event.end_time) continue
    const duration = (new Date(event.end_time).getTime() - new Date(event.start_time).getTime()) / 3_600_000
    hours[event.event_type] = (hours[event.event_type] ?? 0) + Math.max(duration, 0)
  }
  return hours
}
