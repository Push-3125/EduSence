import { createPinia, setActivePinia } from 'pinia'
import { beforeEach, describe, expect, it, vi } from 'vitest'

import { ApiError, apiRequest } from '@/api/client'
import { clearTokens, getAccessToken, getRefreshToken, setTokens } from '@/api/tokens'
import { useAuthStore } from '../auth'

vi.mock('@/api/client', async (importOriginal) => ({
  ...(await importOriginal<typeof import('@/api/client')>()),
  apiRequest: vi.fn<() => Promise<unknown>>(),
}))

const request = vi.mocked(apiRequest)

const student = {
  id: 'user-1',
  email: 'student@example.com',
  full_name: 'Student',
  role: 'student',
  current_plan_code: 'free',
  is_active: true,
  is_email_verified: false,
  created_at: '2026-11-02T00:00:00Z',
}

beforeEach(() => {
  request.mockReset()
  localStorage.clear()
  clearTokens()
  setActivePinia(createPinia())
})

describe('auth store', () => {
  it('stores tokens and user after login', async () => {
    request.mockResolvedValueOnce({
      data: { access_token: 'access', refresh_token: 'refresh', user: student },
    })

    const auth = useAuthStore()
    await auth.login('student@example.com', 'secret')

    expect(getAccessToken()).toBe('access')
    expect(getRefreshToken()).toBe('refresh')
    expect(auth.isAuthenticated).toBe(true)
    expect(auth.isAdmin).toBe(false)
  })

  it('keeps the refresh token only for this tab when remember is off', async () => {
    request.mockResolvedValueOnce({
      data: { access_token: 'access', refresh_token: 'refresh', user: student },
    })

    await useAuthStore().login('student@example.com', 'secret', false)

    expect(localStorage.getItem('edusense.refresh_token')).toBeNull()
    expect(sessionStorage.getItem('edusense.refresh_token')).toBe('refresh')
    expect(getRefreshToken()).toBe('refresh')
  })

  it('stays signed out and surfaces the error when login fails', async () => {
    request.mockRejectedValueOnce(new ApiError(401, 'HTTP_401', 'Invalid credentials'))

    const auth = useAuthStore()

    await expect(auth.login('student@example.com', 'wrong')).rejects.toBeInstanceOf(ApiError)
    expect(auth.isAuthenticated).toBe(false)
    expect(getAccessToken()).toBeNull()
  })

  it('recognizes the admin role returned by the backend (case-insensitive)', async () => {
    request.mockResolvedValueOnce({
      data: {
        access_token: 'access',
        refresh_token: 'refresh',
        user: { ...student, role: 'Admin' },
      },
    })

    const auth = useAuthStore()
    await auth.login('admin@example.com', 'secret')

    expect(auth.isAdmin).toBe(true)
  })

  it('clears the refresh token when restoreSession receives 401', async () => {
    setTokens({ accessToken: null, refreshToken: 'refresh' })
    request.mockRejectedValueOnce(new ApiError(401, 'HTTP_401', 'Expired'))

    const auth = useAuthStore()
    await auth.restoreSession()

    expect(auth.isAuthenticated).toBe(false)
    expect(getRefreshToken()).toBeNull()
    expect(auth.sessionRestoreError).toBeNull()
  })

  it('preserves the refresh token and sets sessionRestoreError on 500 during restoreSession', async () => {
    setTokens({ accessToken: null, refreshToken: 'refresh' })
    request.mockRejectedValueOnce(new ApiError(500, 'INTERNAL_SERVER_ERROR', 'boom'))

    const auth = useAuthStore()
    await auth.restoreSession()

    expect(auth.isAuthenticated).toBe(false)
    expect(getRefreshToken()).toBe('refresh')
    expect(auth.sessionRestoreError).toBeTruthy()
  })

  it('restores the user when a stored refresh token exists', async () => {
    setTokens({ accessToken: null, refreshToken: 'refresh' })
    request.mockResolvedValueOnce({ data: student })

    const auth = useAuthStore()
    await auth.restoreSession()

    expect(request).toHaveBeenCalledWith('/api/v1/auth/me', 'get')
    expect(auth.user?.email).toBe('student@example.com')
  })

  it('does not call the API on restore without a stored session', async () => {
    const auth = useAuthStore()
    await auth.restoreSession()

    expect(request).not.toHaveBeenCalled()
    expect(auth.isAuthenticated).toBe(false)
  })

  it('stays signed out when restoring the session fails', async () => {
    setTokens({ accessToken: null, refreshToken: 'refresh' })
    request.mockRejectedValueOnce(new ApiError(0, 'NETWORK_ERROR', 'offline'))

    const auth = useAuthStore()
    await auth.restoreSession()

    expect(auth.isAuthenticated).toBe(false)
    expect(getRefreshToken()).toBe('refresh')
  })

  it('clears the local session even when the logout request fails', async () => {
    setTokens({ accessToken: 'access', refreshToken: 'refresh' })
    request.mockRejectedValueOnce(new ApiError(0, 'NETWORK_ERROR', 'offline'))

    const auth = useAuthStore()
    auth.user = student
    await auth.logout()

    expect(request).toHaveBeenCalledWith('/api/v1/auth/logout', 'post', {
      body: { refresh_token: 'refresh' },
    })
    expect(auth.user).toBeNull()
    expect(getAccessToken()).toBeNull()
    expect(getRefreshToken()).toBeNull()
  })
})
