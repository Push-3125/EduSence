import type { Paths } from './schema'
import {
  clearTokens,
  getAccessToken,
  getRefreshToken,
  setAccessToken,
} from './tokens'

const BASE_URL: string = import.meta.env.VITE_API_BASE_URL ?? 'http://localhost:8000'
const REFRESH_PATH = '/api/v1/auth/refresh'
// A 401 from these routes means bad credentials, not an expired access token.
const NO_REFRESH_PREFIXES = [
  '/api/v1/auth/login',
  '/api/v1/auth/register',
  '/api/v1/auth/refresh',
  '/api/v1/auth/logout',
  '/api/v1/auth/google',
  '/api/v1/auth/password-reset',
]

export class ApiError extends Error {
  constructor(
    readonly status: number,
    readonly code: string,
    message: string,
    readonly details?: unknown,
    readonly retryAfter?: number,
  ) {
    super(message)
    this.name = 'ApiError'
  }
}

interface Operation {
  path: unknown
  query: unknown
  body: unknown
  form: unknown
  response: unknown
}

type Slot<Name extends string, Value> = [Value] extends [never]
  ? { [K in Name]?: never }
  : object extends Value
    ? { [K in Name]?: Value }
    : { [K in Name]: Value }

type RequestOptions<O extends Operation> = Slot<'path', O['path']> &
  Slot<'query', O['query']> &
  Slot<'body', O['body']> &
  Slot<'form', O['form']>

export type ApiPath = keyof Paths
export type ApiMethod<P extends ApiPath> = keyof Paths[P] & string
export type ApiOperation<P extends ApiPath, M extends ApiMethod<P>> =
  Paths[P][M] extends Operation ? Paths[P][M] : never
export type ApiResponse<P extends ApiPath, M extends ApiMethod<P>> = ApiOperation<P, M>['response']

interface RawOptions {
  path?: Record<string, unknown>
  query?: Record<string, unknown>
  body?: unknown
  form?: Record<string, unknown>
}

let sessionExpiredHandler: (() => void) | null = null
let refreshInFlight: Promise<void> | null = null

export function setSessionExpiredHandler(handler: (() => void) | null): void {
  sessionExpiredHandler = handler
}

function buildUrl(path: string, options: RawOptions): string {
  const resolved = path.replace(/\{(\w+)\}/g, (_, name: string) =>
    encodeURIComponent(String(options.path?.[name])),
  )
  const params = new URLSearchParams()
  for (const [name, value] of Object.entries(options.query ?? {})) {
    if (value !== undefined && value !== null) params.append(name, String(value))
  }
  const query = params.toString()
  return `${BASE_URL}${resolved}${query ? `?${query}` : ''}`
}

function buildFormData(form: Record<string, unknown>): FormData {
  const data = new FormData()
  for (const [name, value] of Object.entries(form)) {
    if (value === undefined || value === null) continue
    data.append(name, value instanceof Blob ? value : String(value))
  }
  return data
}

async function send(url: string, method: string, options: RawOptions): Promise<Response> {
  const headers = new Headers()
  const token = getAccessToken()
  if (token) headers.set('Authorization', `Bearer ${token}`)

  let body: BodyInit | undefined
  if (options.form) {
    body = buildFormData(options.form)
  } else if (options.body !== undefined) {
    headers.set('Content-Type', 'application/json')
    body = JSON.stringify(options.body)
  }

  try {
    return await fetch(url, { method: method.toUpperCase(), headers, body })
  } catch {
    throw new ApiError(0, 'NETWORK_ERROR', 'Không thể kết nối tới máy chủ.')
  }
}

async function readJson(response: Response): Promise<unknown> {
  try {
    const text = await response.text()
    return text ? JSON.parse(text) : undefined
  } catch {
    return undefined
  }
}

async function toApiError(response: Response): Promise<ApiError> {
  const payload = (await readJson(response)) as
    | { error?: { code?: string; message?: string; details?: unknown; retry_after?: number } }
    | undefined
  const error = payload?.error
  const header = Number(response.headers.get('Retry-After'))
  return new ApiError(
    response.status,
    error?.code ?? 'UNKNOWN_ERROR',
    error?.message ?? 'Không thể xử lý yêu cầu. Vui lòng thử lại.',
    error?.details,
    error?.retry_after ?? (header > 0 ? header : undefined),
  )
}

async function performRefresh(refreshToken: string): Promise<void> {
  const response = await send(`${BASE_URL}${REFRESH_PATH}`, 'post', {
    body: { refresh_token: refreshToken },
  })
  if (!response.ok) {
    const error = await toApiError(response)
    // Only a rejected token ends the session; outages must not sign the user out.
    if (error.status === 401 || error.status === 403) {
      clearTokens()
      sessionExpiredHandler?.()
    }
    throw error
  }
  const payload = (await readJson(response)) as { data: { access_token: string } }
  setAccessToken(payload.data.access_token)
}

function refreshAccessToken(refreshToken: string): Promise<void> {
  refreshInFlight ??= performRefresh(refreshToken).finally(() => {
    refreshInFlight = null
  })
  return refreshInFlight
}

export async function apiRequest<P extends ApiPath, M extends ApiMethod<P>>(
  path: P,
  method: M,
  ...args: object extends RequestOptions<ApiOperation<P, M>>
    ? [options?: RequestOptions<ApiOperation<P, M>>]
    : [options: RequestOptions<ApiOperation<P, M>>]
): Promise<ApiResponse<P, M>> {
  const options = (args[0] ?? {}) as RawOptions
  const url = buildUrl(path, options)

  let response = await send(url, method, options)
  const canRefresh = !NO_REFRESH_PREFIXES.some((prefix) => path.startsWith(prefix))
  const refreshToken = getRefreshToken()
  if (response.status === 401 && canRefresh && refreshToken) {
    await refreshAccessToken(refreshToken)
    response = await send(url, method, options)
  }

  if (!response.ok) throw await toApiError(response)
  return (await readJson(response)) as ApiResponse<P, M>
}
