import { describe, expect, it } from 'vitest'

import { ApiError } from '@/api/client'
import type { Schemas } from '@/api/schema'
import { groupAssignments } from '../assignments'
import {
  daysUntil,
  errorMessage,
  extractFieldErrors,
  formatBytes,
  formatRelative,
  initials,
  startOfWeek,
  toIsoDate,
} from '../format'
import { safeRedirect } from '../navigation'
import { isStrongPassword, passwordRules } from '../password'

function assignment(overrides: Partial<Schemas['AssignmentData']>): Schemas['AssignmentData'] {
  return {
    id: 'id',
    course_id: 'course',
    title: 'Bài tập',
    priority: 'medium',
    status: 'pending',
    created_at: '2026-01-01T00:00:00Z',
    updated_at: '2026-01-01T00:00:00Z',
    ...overrides,
  }
}

describe('safeRedirect', () => {
  it('keeps internal paths', () => {
    expect(safeRedirect('/courses?page=2')).toBe('/courses?page=2')
  })

  it.each(['https://evil.example', '//evil.example', '/\\evil.example', '', undefined, ['/x']])(
    'rejects %s',
    (value) => {
      expect(safeRedirect(value)).toBe('/dashboard')
    },
  )
})

describe('groupAssignments', () => {
  const now = new Date('2026-03-20T12:00:00Z')

  it('separates overdue, this week, upcoming and completed work', () => {
    const groups = groupAssignments(
      [
        assignment({ id: 'overdue', due_at: '2026-03-19T00:00:00Z' }),
        assignment({ id: 'week', due_at: '2026-03-25T00:00:00Z' }),
        assignment({ id: 'later', due_at: '2026-04-20T00:00:00Z' }),
        assignment({ id: 'none', due_at: null }),
        assignment({ id: 'done', due_at: '2026-03-01T00:00:00Z', status: 'completed' }),
      ],
      now,
    )

    expect(groups.overdue.map((item) => item.id)).toEqual(['overdue'])
    expect(groups.thisWeek.map((item) => item.id)).toEqual(['week'])
    expect(groups.upcoming.map((item) => item.id)).toEqual(['later', 'none'])
    expect(groups.completed.map((item) => item.id)).toEqual(['done'])
  })

  it('sorts by the nearest deadline', () => {
    const { thisWeek } = groupAssignments(
      [
        assignment({ id: 'b', due_at: '2026-03-26T00:00:00Z' }),
        assignment({ id: 'a', due_at: '2026-03-21T00:00:00Z' }),
      ],
      now,
    )
    expect(thisWeek.map((item) => item.id)).toEqual(['a', 'b'])
  })
})

describe('passwordRules', () => {
  it('accepts a password that satisfies the backend policy', () => {
    expect(isStrongPassword('Sm0ke!Test')).toBe(true)
  })

  it.each([
    ['short', 'Aa1!'],
    ['no uppercase', 'sm0ke!test'],
    ['no digit', 'Smoke!Test'],
    ['no special character', 'Sm0keTest1'],
  ])('rejects a password with %s', (_, password) => {
    expect(isStrongPassword(password)).toBe(false)
  })

  it('reports each rule separately', () => {
    expect(passwordRules('abc').filter((rule) => rule.passed)).toHaveLength(0)
  })
})

describe('format helpers', () => {
  it('formats bytes with the matching unit', () => {
    expect(formatBytes(512)).toBe('512 B')
    expect(formatBytes(1536)).toBe('1.5 KB')
    expect(formatBytes(5 * 1024 * 1024)).toBe('5.0 MB')
  })

  it('starts the week on Monday', () => {
    expect(toIsoDate(startOfWeek(new Date(2026, 2, 22)))).toBe('2026-03-16')
    expect(toIsoDate(startOfWeek(new Date(2026, 2, 16)))).toBe('2026-03-16')
  })

  it('counts calendar days to a deadline', () => {
    expect(daysUntil(new Date(2026, 2, 21, 1), new Date(2026, 2, 20, 23))).toBe(1)
    expect(daysUntil(new Date(2026, 2, 19), new Date(2026, 2, 20))).toBe(-1)
  })

  it('describes elapsed time', () => {
    const now = new Date('2026-03-20T12:00:00Z')
    expect(formatRelative('2026-03-20T11:50:00Z', now)).toBe('10 phút trước')
    expect(formatRelative('2026-03-20T10:00:00Z', now)).toBe('2 giờ trước')
  })

  it('builds initials from the last two words of a name', () => {
    expect(initials('Nguyễn Minh Quân')).toBe('MQ')
    expect(initials('An')).toBe('A')
  })
})

describe('errorMessage', () => {
  it('never exposes server details for 5xx responses', () => {
    const message = errorMessage(new ApiError(500, 'INTERNAL', 'stack trace at db.py'))
    expect(message).not.toContain('stack trace')
  })

  it('includes retry time for rate limits', () => {
    expect(errorMessage(new ApiError(429, 'RATE', 'x', null, 60))).toContain('60 giây')
  })

  it('uses a safe message for unknown errors', () => {
    expect(errorMessage(new Error('secret'))).not.toContain('secret')
  })

  it('extracts field errors from FastAPI 422 validation details', () => {
    const err = new ApiError(422, 'VALIDATION_ERROR', 'Request input validation failed.', [
      { loc: ['body', 'email'], msg: 'value is not a valid email address', type: 'value_error' },
      { loc: ['body', 'password'], msg: 'String should have at least 8 characters', type: 'string_too_short' },
    ])
    const fields = extractFieldErrors(err)
    expect(fields.email).toContain('Email')
    expect(fields.password).toContain('8')
    expect(errorMessage(err)).toContain('Email')
  })
})
