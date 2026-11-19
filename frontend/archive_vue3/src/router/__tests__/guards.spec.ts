import { describe, expect, it } from 'vitest'

import { resolveAccess } from '../guards'

const signedOut = { isAuthenticated: false, isAdmin: false }
const student = { isAuthenticated: true, isAdmin: false }
const admin = { isAuthenticated: true, isAdmin: true }

describe('resolveAccess', () => {
  it('allows public routes for everyone', () => {
    expect(resolveAccess({ path: '/', meta: {} }, signedOut)).toBe(true)
  })

  it('sends signed-out users to login and remembers the target', () => {
    expect(
      resolveAccess({ path: '/courses?page=2', meta: { requiresAuth: true } }, signedOut),
    ).toEqual({ name: 'login', query: { redirect: '/courses?page=2' } })
  })

  it('lets signed-in users into protected routes', () => {
    expect(resolveAccess({ path: '/courses', meta: { requiresAuth: true } }, student)).toBe(true)
  })

  it('blocks students from admin routes', () => {
    expect(resolveAccess({ path: '/admin', meta: { requiresAdmin: true } }, student)).toEqual({
      name: 'home',
    })
  })

  it('sends signed-out users on admin routes to login', () => {
    expect(resolveAccess({ path: '/admin', meta: { requiresAdmin: true } }, signedOut)).toEqual({
      name: 'login',
      query: { redirect: '/admin' },
    })
  })

  it('lets admins into admin routes', () => {
    expect(resolveAccess({ path: '/admin', meta: { requiresAdmin: true } }, admin)).toBe(true)
  })

  it('keeps signed-in users away from guest-only routes', () => {
    expect(resolveAccess({ path: '/login', meta: { guestOnly: true } }, student)).toEqual({
      name: 'home',
    })
  })
})
