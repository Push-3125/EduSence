const STATE_KEY = 'edusense.oauth_state'

/** Creates the CSRF state sent to Google and remembers it for the callback. */
export function newOAuthState(): string {
  const state = crypto.randomUUID()
  sessionStorage.setItem(STATE_KEY, state)
  return state
}

/** Verifies the state returned by Google; each state can be used only once. */
export function consumeOAuthState(received: unknown): boolean {
  const expected = sessionStorage.getItem(STATE_KEY)
  sessionStorage.removeItem(STATE_KEY)
  return Boolean(expected) && received === expected
}
