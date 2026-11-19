import { create } from 'zustand';
import * as authApi from '../api/auth';
import { tokenStorage } from '../api/tokenStorage';
import { queryClient } from '../lib/queryClient';
import { isMockEnabled } from '../lib/env';
import type { LoginRequest, UserData } from '../types';

export interface AuthState {
  user: UserData | null;
  isAuthenticated: boolean;
  isInitialized: boolean;
  isLoading: boolean;
  setSession: (user: UserData, tokens?: { access_token: string; refresh_token?: string | null }) => void;
  updateUser: (patch: Partial<UserData>) => void;
  clearSession: () => void;
  restoreSession: () => Promise<UserData | null>;
  loginWithCredentials: (payload: LoginRequest) => Promise<UserData>;
  logoutSession: () => Promise<void>;
  switchMockRole: (role: 'student' | 'admin') => Promise<void>;
}

export const useAuthStore = create<AuthState>((set, get) => ({
  user: null,
  isAuthenticated: false,
  isInitialized: false,
  isLoading: false,

  setSession: (user, tokens) => {
    if (tokens) {
      tokenStorage.setTokens(tokens);
    }
    queryClient.clear();
    set({
      user,
      isAuthenticated: true,
      isInitialized: true,
      isLoading: false,
    });
  },

  updateUser: (patch) => {
    const current = get().user;
    if (!current) return;
    set({ user: { ...current, ...patch } });
  },

  clearSession: () => {
    tokenStorage.clearTokens();
    queryClient.clear();
    set({
      user: null,
      isAuthenticated: false,
      isInitialized: true,
      isLoading: false,
    });
  },

  restoreSession: async () => {
    const hasAccessToken = Boolean(tokenStorage.getAccessToken());
    const savedRefreshToken = tokenStorage.getRefreshToken();

    if (!hasAccessToken && !savedRefreshToken) {
      set({ user: null, isAuthenticated: false, isInitialized: true, isLoading: false });
      return null;
    }

    set({ isLoading: true });
    try {
      const currentToken = tokenStorage.getAccessToken();
      const currentRefresh = tokenStorage.getRefreshToken();
      if (!currentToken && currentRefresh) {
        await authApi.refreshToken({ refresh_token: currentRefresh });
      }
      const me = await authApi.getMe();
      set({
        user: me,
        isAuthenticated: true,
        isInitialized: true,
        isLoading: false,
      });
      return me;
    } catch {
      tokenStorage.clearTokens();
      set({
        user: null,
        isAuthenticated: false,
        isInitialized: true,
        isLoading: false,
      });
      return null;
    }
  },

  loginWithCredentials: async (payload) => {
    set({ isLoading: true });
    try {
      const result = await authApi.login(payload);
      queryClient.clear();
      set({
        user: result.user,
        isAuthenticated: true,
        isInitialized: true,
        isLoading: false,
      });
      return result.user;
    } catch (error) {
      set({ isLoading: false });
      throw error;
    }
  },

  logoutSession: async () => {
    const refresh = tokenStorage.getRefreshToken();
    try {
      if (refresh) {
        await authApi.logout({ refresh_token: refresh });
      }
    } finally {
      tokenStorage.clearTokens();
      queryClient.clear();
      set({
        user: null,
        isAuthenticated: false,
        isInitialized: true,
        isLoading: false,
      });
    }
  },

  switchMockRole: async (role: 'student' | 'admin') => {
    queryClient.clear();
    tokenStorage.setTokens({
      access_token: `mock_access_token_${role}_${Date.now()}`,
      refresh_token: `mock_refresh_token_${role}_${Date.now()}`,
    });
    await get().restoreSession();
  },
}));
