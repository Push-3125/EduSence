import { computed, ref } from 'vue'
import { defineStore } from 'pinia'

import { apiRequest } from '@/api/client'
import type { Schemas } from '@/api/schema'
import { clearTokens, getRefreshToken, setTokens } from '@/api/tokens'

export const useAuthStore = defineStore('auth', () => {
  const user = ref<Schemas['UserData'] | null>(null)

  const isAuthenticated = computed(() => user.value !== null)
  // UI convenience only: the backend enforces every permission.
  const isAdmin = computed(() => user.value?.role === 'admin')

  function acceptTokens(data: Schemas['TokenResponseData'], remember = true): void {
    setTokens({ accessToken: data.access_token, refreshToken: data.refresh_token }, remember)
    user.value = data.user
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
    } catch {
      user.value = null
    }
  }

  function clearSession(): void {
    clearTokens()
    user.value = null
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

  return { user, isAuthenticated, isAdmin, acceptTokens, login, restoreSession, clearSession, logout }
})
