import type { Schemas } from '@/api/schema'

type Assignment = Schemas['AssignmentData']

export interface AssignmentGroups {
  overdue: Assignment[]
  thisWeek: Assignment[]
  upcoming: Assignment[]
  completed: Assignment[]
}

function dueTime(item: Assignment): number {
  return item.due_at ? new Date(item.due_at).getTime() : Number.POSITIVE_INFINITY
}

/** Splits assignments into the sections of the Bài tập screen, soonest deadline first. */
export function groupAssignments(items: Assignment[], now: Date = new Date()): AssignmentGroups {
  const nowTime = now.getTime()
  const weekEnd = nowTime + 7 * 86_400_000
  const groups: AssignmentGroups = { overdue: [], thisWeek: [], upcoming: [], completed: [] }

  for (const item of items) {
    const due = dueTime(item)
    if (item.status === 'completed') groups.completed.push(item)
    else if (due < nowTime) groups.overdue.push(item)
    else if (due <= weekEnd) groups.thisWeek.push(item)
    else groups.upcoming.push(item)
  }
  for (const group of [groups.overdue, groups.thisWeek, groups.upcoming]) {
    group.sort((a, b) => dueTime(a) - dueTime(b))
  }
  return groups
}
