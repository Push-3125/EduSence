import { beforeEach, describe, expect, it, vi } from 'vitest'

import { ApiError, apiRequest, setSessionExpiredHandler } from '../client'
import { clearTokens, getAccessToken, getRefreshToken, setTokens } from '../tokens'

const fetchMock = vi.fn<typeof fetch>()

function json(status: number, body: unknown, headers: Record<string, string> = {}): Response {
  return new Response(JSON.stringify(body), { status, headers })
}

function failure(status: number, code = `HTTP_${status}`, message = 'Failed'): Response {
  return json(status, { success: false, error: { code, message, details: null } })
}

function calledUrl(index = 0): string {
  return String(fetchMock.mock.calls[index]?.[0])
}

function calledInit(index = 0): RequestInit {
  return fetchMock.mock.calls[index]?.[1] ?? {}
}

function calledAuthorization(index = 0): string | null {
  return new Headers(calledInit(index).headers).get('Authorization')
}

beforeEach(() => {
  fetchMock.mockReset()
  vi.stubGlobal('fetch', fetchMock)
  localStorage.clear()
  clearTokens()
  setSessionExpiredHandler(null)
})

describe('apiRequest', () => {
  it('sends the bearer token, encoded path params and defined query params', async () => {
    setTokens({ accessToken: 'access-1', refreshToken: 'refresh-1' })
    fetchMock.mockResolvedValueOnce(json(200, { success: true, data: {} }))

    await apiRequest('/api/v1/courses/{course_id}', 'get', { path: { course_id: 'a/b' } })
    expect(calledUrl()).toMatch(/\/api\/v1\/courses\/a%2Fb$/)
    expect(calledAuthorization()).toBe('Bearer access-1')

    fetchMock.mockResolvedValueOnce(json(200, { success: true, data: [] }))
    await apiRequest('/api/v1/courses', 'get', { query: { skip: 0, limit: 5, status: null } })
    expect(calledUrl(1)).toMatch(/\/api\/v1\/courses\?skip=0&limit=5$/)
  })

  it('sends JSON bodies with a JSON content type', async () => {
    fetchMock.mockResolvedValueOnce(json(200, { success: true, data: {} }))

    await apiRequest('/api/v1/auth/login', 'post', {
      body: { email: 'a@example.com', password: 'secret' },
    })

    expect(calledInit().method).toBe('POST')
    expect(calledInit().body).toBe(JSON.stringify({ email: 'a@example.com', password: 'secret' }))
    expect(new Headers(calledInit().headers).get('Content-Type')).toBe('application/json')
  })

  it('sends uploads as multipart and leaves the boundary to the browser', async () => {
    fetchMock.mockResolvedValueOnce(json(201, { success: true, data: {} }))

    await apiRequest('/api/v1/documents/upload', 'post', {
      form: { file: new Blob(['pdf']), title: 'Notes', course_id: null },
    })

    const body = calledInit().body as FormData
    expect(body).toBeInstanceOf(FormData)
    expect(body.get('title')).toBe('Notes')
    expect(body.has('course_id')).toBe(false)
    expect(new Headers(calledInit().headers).has('Content-Type')).toBe(false)
  })

  it('maps the backend error envelope to ApiError', async () => {
    fetchMock.mockResolvedValueOnce(failure(403, 'HTTP_403', 'Forbidden'))

    const error = await apiRequest('/api/v1/admin/users', 'get').catch((caught) => caught)

    expect(error).toBeInstanceOf(ApiError)
    expect(error).toMatchObject({ status: 403, code: 'HTTP_403', message: 'Forbidden' })
  })

  it('exposes retry_after from rate limit errors', async () => {
    fetchMock.mockResolvedValueOnce(
      json(429, {
        success: false,
        error: { code: 'RATE_LIMIT_EXCEEDED', message: 'Too many', retry_after: 60 },
      }),
    )

    const error = await apiRequest('/api/v1/auth/login', 'post', {
      body: { email: 'a@example.com', password: 'x' },
    }).catch((caught) => caught)

    expect(error).toMatchObject({ status: 429, code: 'RATE_LIMIT_EXCEEDED', retryAfter: 60 })
  })

  it('does not expose non-envelope error bodies', async () => {
    fetchMock.mockResolvedValueOnce(new Response('<html>stack trace</html>', { status: 502 }))

    const error = await apiRequest('/api/v1/courses', 'get').catch((caught) => caught)

    expect(error).toMatchObject({ status: 502, code: 'UNKNOWN_ERROR' })
    expect(error.message).not.toContain('stack trace')
  })

  it('reports network failures as ApiError', async () => {
    fetchMock.mockRejectedValueOnce(new TypeError('Failed to fetch'))

    const error = await apiRequest('/api/v1/courses', 'get').catch((caught) => caught)

    expect(error).toMatchObject({ status: 0, code: 'NETWORK_ERROR' })
  })

  it('aborts with ABORTED when caller AbortSignal is triggered', async () => {
    const controller = new AbortController()
    controller.abort()

    const error = await apiRequest('/api/v1/courses', 'get', {
      signal: controller.signal,
    }).catch((caught) => caught)

    expect(error).toMatchObject({ status: 0, code: 'ABORTED' })
  })

  it('aborts with TIMEOUT_ERROR when request exceeds timeoutMs', async () => {
    vi.useFakeTimers()
    try {
      fetchMock.mockImplementationOnce(
        (_input, init) =>
          new Promise((_resolve, reject) => {
            init?.signal?.addEventListener('abort', () => reject(new DOMException('Aborted', 'AbortError')))
          }),
      )

      const promise = apiRequest('/api/v1/courses', 'get', { timeoutMs: 50 }).catch((caught) => caught)
      await vi.advanceTimersByTimeAsync(60)
      const error = await promise

      expect(error).toMatchObject({ status: 0, code: 'TIMEOUT_ERROR' })
    } finally {
      vi.useRealTimers()
    }
  })
})

describe('token refresh', () => {
  it('refreshes once for concurrent 401s, retries, and keeps the refresh token', async () => {
    setTokens({ accessToken: 'expired', refreshToken: 'refresh-1' })
    fetchMock.mockImplementation(async (input, init) => {
      if (String(input).endsWith('/api/v1/auth/refresh')) {
        return json(200, { success: true, data: { access_token: 'fresh', refresh_token: null } })
      }
      const authorization = new Headers(init?.headers).get('Authorization')
      return authorization === 'Bearer fresh'
        ? json(200, { success: true, data: [] })
        : failure(401)
    })

    await Promise.all([
      apiRequest('/api/v1/courses', 'get'),
      apiRequest('/api/v1/exams', 'get'),
    ])

    const refreshCalls = fetchMock.mock.calls.filter(([url]) =>
      String(url).endsWith('/api/v1/auth/refresh'),
    )
    expect(refreshCalls).toHaveLength(1)
    expect(getAccessToken()).toBe('fresh')
    expect(getRefreshToken()).toBe('refresh-1')
  })

  it('ends the session when the refresh token is rejected', async () => {
    const onExpired = vi.fn<() => void>()
    setSessionExpiredHandler(onExpired)
    setTokens({ accessToken: 'expired', refreshToken: 'revoked' })
    fetchMock.mockResolvedValueOnce(failure(401)).mockResolvedValueOnce(failure(401))

    const error = await apiRequest('/api/v1/courses', 'get').catch((caught) => caught)

    expect(error).toMatchObject({ status: 401 })
    expect(getAccessToken()).toBeNull()
    expect(getRefreshToken()).toBeNull()
    expect(onExpired).toHaveBeenCalledOnce()
  })

  it('keeps the session when refresh fails because the network is down', async () => {
    const onExpired = vi.fn<() => void>()
    setSessionExpiredHandler(onExpired)
    setTokens({ accessToken: 'expired', refreshToken: 'refresh-1' })
    fetchMock.mockResolvedValueOnce(failure(401)).mockRejectedValueOnce(new TypeError('offline'))

    const error = await apiRequest('/api/v1/courses', 'get').catch((caught) => caught)

    expect(error).toMatchObject({ code: 'NETWORK_ERROR' })
    expect(getRefreshToken()).toBe('refresh-1')
    expect(onExpired).not.toHaveBeenCalled()
  })

  it('does not retry forever when the retried request is still unauthorized', async () => {
    setTokens({ accessToken: 'expired', refreshToken: 'refresh-1' })
    fetchMock
      .mockResolvedValueOnce(failure(401))
      .mockResolvedValueOnce(json(200, { success: true, data: { access_token: 'fresh' } }))
      .mockResolvedValueOnce(failure(401))

    const error = await apiRequest('/api/v1/courses', 'get').catch((caught) => caught)

    expect(error).toMatchObject({ status: 401 })
    expect(fetchMock).toHaveBeenCalledTimes(3)
  })

  it('does not attempt a refresh when wrong credentials fail login', async () => {
    setTokens({ accessToken: 'old', refreshToken: 'refresh-1' })
    fetchMock.mockResolvedValueOnce(failure(401, 'HTTP_401', 'Invalid credentials'))

    const error = await apiRequest('/api/v1/auth/login', 'post', {
      body: { email: 'a@example.com', password: 'wrong' },
    }).catch((caught) => caught)

    expect(error).toMatchObject({ status: 401, message: 'Invalid credentials' })
    expect(fetchMock).toHaveBeenCalledOnce()
    expect(getRefreshToken()).toBe('refresh-1')
  })
})
