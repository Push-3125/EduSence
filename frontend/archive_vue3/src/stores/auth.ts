import { computed, ref } from 'vue'
import { defineStore } from 'pinia'

import { ApiError, apiRequest } from '@/api/client'
import type { Schemas } from '@/api/schema'
import { clearTokens, getRefreshToken, setTokens } from '@/api/tokens'
import { invalidateCourses } from '@/composables/useCourses'
import { errorMessage } from '@/utils/format'

export const useAuthStore = defineStore('auth', () => {
  const user = ref<Schemas['UserData'] | null>(null)
  const sessionRestoreError = ref<string | null>(null)

  const isAuthenticated = computed(() => user.value !== null)
  // UI convenience only: the backend enforces every permission (case-insensitive role match).
  const isAdmin = computed(() => user.value?.role?.toLowerCase() === 'admin')

  function acceptTokens(data: Schemas['TokenResponseData'], remember = true): void {
    setTokens({ accessToken: data.access_token, refreshToken: data.refresh_token }, remember)
    user.value = data.user
    sessionRestoreError.value = null
  }

  async function login(email: string, password: string, remember = true): Promise<void> {
    const { data } = await apiRequest('/api/v1/auth/login', 'post', {
      body: { email, password },
    })
    acceptTokens(data, remember)
  }

  async function restoreSession(): Promise<void> {
    if (!getRefreshToken()) return
    try {
      const { data } = await apiRequest('/api/v1/auth/me', 'get')
      user.value = data
      sessionRestoreError.value = null
    } catch (caught) {
      user.value = null
      // Only a rejected token ends the session; transient outages keep the refresh token intact.
      if (caught instanceof ApiError && (caught.status === 401 || caught.status === 403)) {
        clearTokens()
        sessionRestoreError.value = null
      } else {
        sessionRestoreError.value = errorMessage(caught)
      }
    }
  }

  function clearSession(): void {
    clearTokens()
    invalidateCourses()
    user.value = null
    sessionRestoreError.value = null
  }

  async function logout(): Promise<void> {
    const refreshToken = getRefreshToken()
    try {
      if (refreshToken) {
        await apiRequest('/api/v1/auth/logout', 'post', {
          body: { refresh_token: refreshToken },
        })
      }
    } catch {
      // The local session still ends; the server token expires on its own.
    } finally {
      clearSession()
    }
  }

  return {
    user,
    sessionRestoreError,
    isAuthenticated,
    isAdmin,
    acceptTokens,
    login,
    restoreSession,
    clearSession,
    logout,
  }
})
