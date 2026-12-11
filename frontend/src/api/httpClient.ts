import { getApiBaseUrl, isMockEnabled } from '../lib/env';
import { buildQueryString, type QueryValue } from '../lib/query';
import { resolveMockRequest } from '../mocks/handlers';
import {
  ApiError,
  type ApiSuccessEnvelope,
  type HTTPValidationError,
  type PaginatedResult,
  type RefreshTokenData,
  type RuntimeErrorEnvelope,
} from '../types';
import { tokenStorage } from './tokenStorage';

export interface RequestOptions {
  method?: 'GET' | 'POST' | 'PUT' | 'PATCH' | 'DELETE';
  query?: Record<string, QueryValue>;
  body?: unknown;
  headers?: Record<string, string>;
  requiresAuth?: boolean;
  skipAuthRefresh?: boolean;
  signal?: AbortSignal;
  timeoutMs?: number;
  credentials?: RequestCredentials;
}

let isRefreshing = false;
let failedQueue: Array<{
  resolve: (newAccessToken: string) => void;
  reject: (err: unknown) => void;
}> = [];

function processQueue(error: unknown, token: string | null = null): void {
  failedQueue.forEach((pending) => {
    if (error || !token) {
      pending.reject(error);
    } else {
      pending.resolve(token);
    }
  });
  failedQueue = [];
}

function redirectToLoginOnAuthFailure(): void {
  tokenStorage.clearTokens();
  if (typeof window !== 'undefined' && window.location.pathname !== '/login') {
    window.location.assign('/login');
  }
}

let lastRateLimitToastAt = 0;
const RATE_LIMIT_TOAST_COOLDOWN_MS = 2000;

export function parseRetryAfterSeconds(
  retryAfterHeader?: string | null,
  payload?: unknown,
): number | null {
  if (retryAfterHeader) {
    const trimmed = retryAfterHeader.trim();
    const numeric = Number(trimmed);
    if (Number.isFinite(numeric) && numeric > 0) {
      return Math.ceil(numeric);
    }
    const parsedDate = Date.parse(trimmed);
    if (!Number.isNaN(parsedDate)) {
      const diffSec = Math.ceil((parsedDate - Date.now()) / 1000);
      if (diffSec > 0) {
        return diffSec;
      }
    }
  }

  if (payload && typeof payload === 'object') {
    const errObj = (payload as { error?: Record<string, unknown> }).error;
    if (errObj && typeof errObj === 'object') {
      const direct = errObj.retry_after;
      if (typeof direct === 'number' && Number.isFinite(direct) && direct > 0) {
        return Math.ceil(direct);
      }
      const details = errObj.details;
      if (details && typeof details === 'object') {
        const nested = (details as Record<string, unknown>).retry_after;
        if (typeof nested === 'number' && Number.isFinite(nested) && nested > 0) {
          return Math.ceil(nested);
        }
      }
    }
  }

  return null;
}

export function formatRateLimitMessage(retryAfterSeconds: number | null): string {
  if (retryAfterSeconds !== null && retryAfterSeconds > 0) {
    return `Bạn thao tác hơi nhanh, vui lòng thử lại sau ${retryAfterSeconds} giây.`;
  }
  return 'Bạn thao tác hơi nhanh, vui lòng thử lại sau ít giây.';
}

export function normalizeApiError(
  status: number,
  payload: unknown,
  retryAfterHeader?: string | null,
): ApiError {
  const retryAfterSeconds = status === 429 ? parseRetryAfterSeconds(retryAfterHeader, payload) : null;

  if (payload && typeof payload === 'object') {
    const maybeRuntime = payload as Partial<RuntimeErrorEnvelope>;
    if (maybeRuntime.error && typeof maybeRuntime.error === 'object') {
      const code = maybeRuntime.error.code || (status === 429 ? 'RATE_LIMIT_EXCEEDED' : `HTTP_${status}`);
      const isRateLimit = status === 429 && (code === 'RATE_LIMIT_EXCEEDED' || code === 'HTTP_429');
      const existingDetails =
        maybeRuntime.error.details && typeof maybeRuntime.error.details === 'object'
          ? (maybeRuntime.error.details as Record<string, unknown>)
          : undefined;
      return new ApiError({
        status,
        code,
        message: isRateLimit
          ? formatRateLimitMessage(retryAfterSeconds)
          : maybeRuntime.error.message || 'Đã xảy ra lỗi khi xử lý yêu cầu.',
        details: isRateLimit
          ? { ...(existingDetails ?? {}), retry_after: retryAfterSeconds }
          : maybeRuntime.error.details,
      });
    }

    const maybeValidation = payload as Partial<HTTPValidationError>;
    if (Array.isArray(maybeValidation.detail) && maybeValidation.detail.length > 0) {
      const messages = maybeValidation.detail
        .map((item) => {
          const field = Array.isArray(item.loc) ? item.loc.slice(1).join('.') : '';
          return field ? `${field}: ${item.msg}` : item.msg;
        })
        .join('; ');
      return new ApiError({
        status,
        code: 'VALIDATION_ERROR',
        message: messages || 'Dữ liệu đầu vào không hợp lệ (HTTP 422).',
        details: maybeValidation.detail,
      });
    }
  }

  if (status === 429) {
    return new ApiError({
      status,
      code: 'RATE_LIMIT_EXCEEDED',
      message: formatRateLimitMessage(retryAfterSeconds),
      details: { retry_after: retryAfterSeconds },
    });
  }

  return new ApiError({
    status,
    code: `HTTP_${status}`,
    message: status === 401 ? 'Phiên đăng nhập đã hết hạn.' : 'Yêu cầu thất bại, vui lòng thử lại.',
    details: payload,
  });
}

async function performTokenRefresh(): Promise<string> {
  const currentRefreshToken = tokenStorage.getRefreshToken();
  if (!currentRefreshToken) {
    throw new ApiError({
      status: 401,
      code: 'NO_REFRESH_TOKEN',
      message: 'Không tìm thấy phiên làm mới.',
    });
  }

  if (isMockEnabled()) {
    const mockRaw = (await resolveMockRequest({
      method: 'POST',
      path: '/api/v1/auth/refresh',
      body: { refresh_token: currentRefreshToken },
    })) as ApiSuccessEnvelope<RefreshTokenData>;
    tokenStorage.setTokens({
      access_token: mockRaw.data.access_token,
      refresh_token: mockRaw.data.refresh_token ?? currentRefreshToken,
    });
    return mockRaw.data.access_token;
  }

  const response = await fetch(`${getApiBaseUrl()}/api/v1/auth/refresh`, {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ refresh_token: currentRefreshToken }),
  });

  const json = (await response.json().catch(() => null)) as ApiSuccessEnvelope<RefreshTokenData> | null;
  if (!response.ok || !json || !json.data?.access_token) {
    throw normalizeApiError(response.status, json);
  }

  tokenStorage.setTokens({
    access_token: json.data.access_token,
    refresh_token: json.data.refresh_token ?? currentRefreshToken,
  });

  return json.data.access_token;
}

async function executeRawRequest(
  path: string,
  options: RequestOptions = {},
  overrideAccessToken?: string
): Promise<unknown> {
  const method = options.method ?? 'GET';
  const queryString = buildQueryString(options.query);
  const fullPath = `${path}${queryString}`;

  if (isMockEnabled()) {
    return resolveMockRequest({
      method,
      path,
      queryString,
      body: options.body,
    });
  }

  const headers: Record<string, string> = {
    ...(options.headers ?? {}),
  };

  const isFormData = typeof FormData !== 'undefined' && options.body instanceof FormData;
  if (!isFormData && options.body !== undefined && !headers['Content-Type']) {
    headers['Content-Type'] = 'application/json';
  }

  if (options.requiresAuth !== false) {
    const token = overrideAccessToken ?? tokenStorage.getAccessToken();
    if (token) {
      headers['Authorization'] = `Bearer ${token}`;
    }
  }

  const timeoutMs = options.timeoutMs;
  const controller = timeoutMs && timeoutMs > 0 ? new AbortController() : null;
  let timedOut = false;
  let timeoutId: ReturnType<typeof setTimeout> | null = null;
  let onExternalAbort: (() => void) | null = null;

  if (controller) {
    timeoutId = setTimeout(() => {
      timedOut = true;
      controller.abort();
    }, timeoutMs);

    if (options.signal) {
      if (options.signal.aborted) {
        controller.abort();
      } else {
        onExternalAbort = () => controller.abort();
        options.signal.addEventListener('abort', onExternalAbort, { once: true });
      }
    }
  }

  let response: Response;
  try {
    response = await fetch(`${getApiBaseUrl()}${fullPath}`, {
      method,
      headers,
      credentials: options.credentials,
      signal: controller ? controller.signal : options.signal,
      body:
        options.body === undefined
          ? undefined
          : isFormData
            ? (options.body as FormData)
            : JSON.stringify(options.body),
    });
  } catch (err) {
    if (timedOut) {
      throw new ApiError({
        status: 408,
        code: 'REQUEST_TIMEOUT',
        message: 'Yêu cầu xử lý quá thời gian chờ. Vui lòng thử lại.',
      });
    }
    throw err;
  } finally {
    if (timeoutId !== null) {
      clearTimeout(timeoutId);
    }
    if (options.signal && onExternalAbort) {
      options.signal.removeEventListener('abort', onExternalAbort);
    }
  }

  const payload = await response.json().catch(() => null);

  if (response.status === 401 && !options.skipAuthRefresh && options.requiresAuth !== false) {
    if (isRefreshing) {
      return new Promise<string>((resolve, reject) => {
        failedQueue.push({ resolve, reject });
      }).then((newToken) => executeRawRequest(path, { ...options, skipAuthRefresh: true }, newToken));
    }

    isRefreshing = true;
    try {
      const newAccessToken = await performTokenRefresh();
      processQueue(null, newAccessToken);
      return await executeRawRequest(path, { ...options, skipAuthRefresh: true }, newAccessToken);
    } catch (refreshError) {
      processQueue(refreshError, null);
      redirectToLoginOnAuthFailure();
      throw refreshError;
    } finally {
      isRefreshing = false;
    }
  }

  if (!response.ok) {
    const retryAfterHeader = response.headers.get('retry-after');
    const apiErr = normalizeApiError(response.status, payload, retryAfterHeader);
    if (typeof window !== 'undefined') {
      const errDetails =
        apiErr.details && typeof apiErr.details === 'object'
          ? (apiErr.details as Record<string, unknown>)
          : null;
      if (apiErr.status === 429 && apiErr.code === 'RATE_LIMIT_EXCEEDED') {
        const now = Date.now();
        if (now - lastRateLimitToastAt >= RATE_LIMIT_TOAST_COOLDOWN_MS) {
          lastRateLimitToastAt = now;
          window.dispatchEvent(
            new CustomEvent('edusense:rate-limited', {
              detail: {
                title: 'Thao tác quá nhanh',
                message: apiErr.message,
                retryAfter: typeof errDetails?.retry_after === 'number' ? errDetails.retry_after : null,
              },
            })
          );
        }
      } else if (apiErr.code === 'PLAN_LIMIT_EXCEEDED') {
        window.dispatchEvent(
          new CustomEvent('edusense:upgrade-prompt', {
            detail: {
              title: 'Đã đạt giới hạn gói hiện tại',
              message: apiErr.message,
              limitType: typeof errDetails?.limit_type === 'string' ? errDetails.limit_type : null,
              ctaLabel: 'Nâng cấp gói Pro',
            },
          })
        );
      } else if (apiErr.code === 'TOKEN_BUDGET_EXCEEDED' && errDetails?.upgrade_url) {
        window.dispatchEvent(
          new CustomEvent('edusense:upgrade-prompt', {
            detail: {
              title: 'Đã hết hạn mức token AI hôm nay',
              message: apiErr.message,
              limitType: 'token_budget',
              ctaLabel: 'Xem gói Pro',
            },
          })
        );
      }
    }
    throw apiErr;
  }

  return payload;
}

export async function requestData<T>(path: string, options: RequestOptions = {}): Promise<T> {
  const raw = await executeRawRequest(path, options);
  if (raw && typeof raw === 'object' && 'data' in (raw as Record<string, unknown>)) {
    return (raw as ApiSuccessEnvelope<T>).data;
  }
  return raw as T;
}

export async function requestDataWithMeta<T, M = Record<string, unknown> | null>(
  path: string,
  options: RequestOptions = {}
): Promise<PaginatedResult<T, M>> {
  const raw = (await executeRawRequest(path, options)) as ApiSuccessEnvelope<T, M>;
  return {
    data: raw.data,
    meta: (raw.meta ?? null) as M,
    message: raw.message,
  };
}

export async function requestEnvelope<T>(path: string, options: RequestOptions = {}): Promise<T> {
  const raw = await executeRawRequest(path, options);
  return raw as T;
}
