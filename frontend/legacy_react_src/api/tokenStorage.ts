/**
 * File duy nhất quản lý đọc/ghi access_token và refresh_token.
 * - access_token: giữ trong bộ nhớ (in-memory)
 * - refresh_token: lưu tại localStorage (dễ dàng đổi nơi lưu sau này mà không ảnh hưởng toàn hệ thống)
 */

const REFRESH_TOKEN_STORAGE_KEY = 'edusense_refresh_token';

let inMemoryAccessToken: string | null = null;

export const tokenStorage = {
  getAccessToken(): string | null {
    return inMemoryAccessToken;
  },

  setAccessToken(token: string | null): void {
    inMemoryAccessToken = token;
  },

  getRefreshToken(): string | null {
    try {
      if (typeof window === 'undefined' || !window.localStorage) {
        return null;
      }
      return window.localStorage.getItem(REFRESH_TOKEN_STORAGE_KEY);
    } catch {
      return null;
    }
  },

  setRefreshToken(token: string | null): void {
    try {
      if (typeof window === 'undefined' || !window.localStorage) {
        return;
      }
      if (token === null) {
        window.localStorage.removeItem(REFRESH_TOKEN_STORAGE_KEY);
      } else {
        window.localStorage.setItem(REFRESH_TOKEN_STORAGE_KEY, token);
      }
    } catch {
      // Bỏ qua lỗi trong môi trường chặn localStorage
    }
  },

  setTokens(tokens: { access_token: string; refresh_token?: string | null }): void {
    this.setAccessToken(tokens.access_token);
    if (tokens.refresh_token !== undefined && tokens.refresh_token !== null) {
      this.setRefreshToken(tokens.refresh_token);
    }
  },

  clearTokens(): void {
    inMemoryAccessToken = null;
    try {
      if (typeof window !== 'undefined' && window.localStorage) {
        window.localStorage.removeItem(REFRESH_TOKEN_STORAGE_KEY);
      }
    } catch {
      // Bỏ qua lỗi
    }
  },
};
