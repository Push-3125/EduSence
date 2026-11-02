const REFRESH_TOKEN_KEY = 'edusense.refresh_token'

// The access token stays in memory only; the refresh token survives page reloads.
let accessToken: string | null = null

export function getAccessToken(): string | null {
  return accessToken
}

export function getRefreshToken(): string | null {
  try {
    return localStorage.getItem(REFRESH_TOKEN_KEY)
  } catch {
    return null
  }
}

export function setAccessToken(token: string | null): void {
  accessToken = token
}

export function setTokens(tokens: { accessToken: string | null; refreshToken: string }): void {
  accessToken = tokens.accessToken
  try {
    localStorage.setItem(REFRESH_TOKEN_KEY, tokens.refreshToken)
  } catch {
    // Storage can be unavailable; the session then lasts until the page reloads.
  }
}

export function clearTokens(): void {
  accessToken = null
  try {
    localStorage.removeItem(REFRESH_TOKEN_KEY)
  } catch {
    // Nothing was stored if storage is unavailable.
  }
}
