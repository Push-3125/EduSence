const REFRESH_TOKEN_KEY = 'edusense.refresh_token'

// The access token stays in memory only; the refresh token survives page reloads.
let accessToken: string | null = null

function readFrom(storage: () => Storage): string | null {
  try {
    return storage().getItem(REFRESH_TOKEN_KEY)
  } catch {
    return null
  }
}

function removeFrom(storage: () => Storage): void {
  try {
    storage().removeItem(REFRESH_TOKEN_KEY)
  } catch {
    // Nothing was stored if storage is unavailable.
  }
}

export function getAccessToken(): string | null {
  return accessToken
}

export function getRefreshToken(): string | null {
  return readFrom(() => localStorage) ?? readFrom(() => sessionStorage)
}

export function setAccessToken(token: string | null): void {
  accessToken = token
}

/** Without `remember`, the session ends when the browser tab closes. */
export function setTokens(
  tokens: { accessToken: string | null; refreshToken: string },
  remember = true,
): void {
  accessToken = tokens.accessToken
  removeFrom(() => localStorage)
  removeFrom(() => sessionStorage)
  try {
    const storage = remember ? localStorage : sessionStorage
    storage.setItem(REFRESH_TOKEN_KEY, tokens.refreshToken)
  } catch {
    // Storage can be unavailable; the session then lasts until the page reloads.
  }
}

export function clearTokens(): void {
  accessToken = null
  removeFrom(() => localStorage)
  removeFrom(() => sessionStorage)
}
