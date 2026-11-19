import { defineStore } from 'pinia';
import { ref } from 'vue';
import * as authApi from '../api/auth';
import { tokenStorage } from '../api/tokenStorage';
import { queryClient } from '../lib/queryClient';
import type { LoginRequest, UserData } from '../types';

export const useAuthStore = defineStore('auth', () => {
  const user = ref<UserData | null>(null);
  const isAuthenticated = ref(false);
  const isInitialized = ref(false);
  const isLoading = ref(false);

  let pendingRestore: Promise<UserData | null> | null = null;

  const setSession = (
    nextUser: UserData,
    tokens?: { access_token: string; refresh_token?: string | null },
  ) => {
    if (tokens) {
      tokenStorage.setTokens(tokens);
    }
    queryClient.clear();
    user.value = nextUser;
    isAuthenticated.value = true;
    isInitialized.value = true;
    isLoading.value = false;
  };

  const updateUser = (patch: Partial<UserData>) => {
    if (!user.value) return;
    user.value = { ...user.value, ...patch };
  };

  const clearSession = () => {
    tokenStorage.clearTokens();
    queryClient.clear();
    user.value = null;
    isAuthenticated.value = false;
    isInitialized.value = true;
    isLoading.value = false;
  };

  const restoreSession = async (): Promise<UserData | null> => {
    if (pendingRestore) {
      return pendingRestore;
    }

    const hasAccessToken = Boolean(tokenStorage.getAccessToken());
    const savedRefreshToken = tokenStorage.getRefreshToken();

    if (!hasAccessToken && !savedRefreshToken) {
      user.value = null;
      isAuthenticated.value = false;
      isInitialized.value = true;
      isLoading.value = false;
      return null;
    }

    isLoading.value = true;
    pendingRestore = (async () => {
      try {
        const currentToken = tokenStorage.getAccessToken();
        const currentRefresh = tokenStorage.getRefreshToken();
        if (!currentToken && currentRefresh) {
          await authApi.refreshToken({ refresh_token: currentRefresh });
        }
        const me = await authApi.getMe();
        user.value = me;
        isAuthenticated.value = true;
        isInitialized.value = true;
        isLoading.value = false;
        return me;
      } catch {
        tokenStorage.clearTokens();
        user.value = null;
        isAuthenticated.value = false;
        isInitialized.value = true;
        isLoading.value = false;
        return null;
      } finally {
        pendingRestore = null;
      }
    })();

    return pendingRestore;
  };

  const loginWithCredentials = async (payload: LoginRequest): Promise<UserData> => {
    isLoading.value = true;
    try {
      const result = await authApi.login(payload);
      queryClient.clear();
      user.value = result.user;
      isAuthenticated.value = true;
      isInitialized.value = true;
      isLoading.value = false;
      return result.user;
    } catch (error) {
      isLoading.value = false;
      throw error;
    }
  };

  const logoutSession = async (): Promise<void> => {
    const refresh = tokenStorage.getRefreshToken();
    try {
      if (refresh) {
        await authApi.logout({ refresh_token: refresh });
      }
    } finally {
      tokenStorage.clearTokens();
      queryClient.clear();
      user.value = null;
      isAuthenticated.value = false;
      isInitialized.value = true;
      isLoading.value = false;
    }
  };

  const switchMockRole = async (role: 'student' | 'admin'): Promise<void> => {
    queryClient.clear();
    tokenStorage.setTokens({
      access_token: `mock_access_token_${role}_${Date.now()}`,
      refresh_token: `mock_refresh_token_${role}_${Date.now()}`,
    });
    await restoreSession();
  };

  return {
    user,
    isAuthenticated,
    isInitialized,
    isLoading,
    setSession,
    updateUser,
    clearSession,
    restoreSession,
    loginWithCredentials,
    logoutSession,
    switchMockRole,
  };
});
