import { getApiBaseUrl } from '../lib/env';
import { ApiError } from '../types';
import { normalizeApiError } from './httpClient';
import { tokenStorage } from './tokenStorage';

export interface DownloadBlobOptions {
  fallbackFilename?: string;
  query?: Record<string, string | number | boolean | null | undefined>;
}

/**
 * Extract UTF-8 filename from Content-Disposition (RFC 5987 filename*=UTF-8''... preferred,
 * falling back to ASCII filename="...").
 */
export function parseContentDispositionFilename(
  headerValue: string | null | undefined,
  fallback = 'edusense-export',
): string {
  if (!headerValue) return fallback;

  const utf8Match = headerValue.match(/filename\*\s*=\s*UTF-8''([^;]+)/i);
  if (utf8Match && utf8Match[1]) {
    try {
      const decoded = decodeURIComponent(utf8Match[1].trim().replace(/^"|"$/g, ''));
      if (decoded) return decoded;
    } catch {
      // Fall back to ASCII filename
    }
  }

  const asciiMatch = headerValue.match(/filename\s*=\s*"?([^";]+)"?/i);
  if (asciiMatch && asciiMatch[1]) {
    const cleaned = asciiMatch[1].trim();
    if (cleaned) return cleaned;
  }

  return fallback;
}

async function refreshAccessTokenForDownload(): Promise<string | null> {
  const refreshToken = tokenStorage.getRefreshToken();
  if (!refreshToken) return null;

  const base = getApiBaseUrl().replace(/\/$/, '');
  const resp = await fetch(`${base}/api/v1/auth/refresh`, {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ refresh_token: refreshToken }),
  });
  if (!resp.ok) return null;

  const json = (await resp.json().catch(() => null)) as {
    data?: { access_token?: string; refresh_token?: string };
  } | null;
  const newAccess = json?.data?.access_token;
  if (!newAccess) return null;

  tokenStorage.setTokens({
    access_token: newAccess,
    refresh_token: json?.data?.refresh_token ?? refreshToken,
  });
  return newAccess;
}

function buildUrl(
  path: string,
  query?: Record<string, string | number | boolean | null | undefined>,
): string {
  const base = getApiBaseUrl().replace(/\/$/, '');
  const normalizedPath = path.startsWith('/') ? path : `/${path}`;
  const params = new URLSearchParams();
  if (query) {
    for (const [k, v] of Object.entries(query)) {
      if (v !== undefined && v !== null && v !== '') {
        params.set(k, String(v));
      }
    }
  }
  const qs = params.toString();
  return `${base}${normalizedPath}${qs ? `?${qs}` : ''}`;
}

async function extractErrorFromFailedResponse(response: Response): Promise<ApiError> {
  const contentType = response.headers.get('content-type') || '';
  if (contentType.includes('application/json')) {
    const payload = (await response.json().catch(() => null)) as Record<string, unknown> | null;
    if (payload && typeof payload.detail === 'string' && payload.detail.trim()) {
      return new ApiError({
        status: response.status,
        code: `HTTP_${response.status}`,
        message: payload.detail.trim(),
        details: payload,
      });
    }
    return normalizeApiError(response.status, payload, response.headers.get('retry-after'));
  }
  if (response.status === 429) {
    return normalizeApiError(response.status, null, response.headers.get('retry-after'));
  }
  const text = (await response.text().catch(() => '')).trim();
  return new ApiError({
    status: response.status,
    code: `HTTP_${response.status}`,
    message: text || `Tải tệp thất bại (HTTP ${response.status}).`,
  });
}

/**
 * Download an authenticated binary file with automatic JWT 401 refresh,
 * detailed server error propagation, RFC 5987 filename decoding, and deferred revokeObjectURL (Audit #32).
 */
export async function downloadAuthenticatedBlob(
  path: string,
  options: DownloadBlobOptions = {},
): Promise<{ filename: string; size: number }> {
  const url = buildUrl(path, options.query);
  const doFetch = async (token: string | null) =>
    fetch(url, {
      method: 'GET',
      headers: token ? { Authorization: `Bearer ${token}` } : {},
    });

  let response = await doFetch(tokenStorage.getAccessToken());
  if (response.status === 401) {
    const refreshed = await refreshAccessTokenForDownload();
    if (refreshed) {
      response = await doFetch(refreshed);
    }
  }

  if (!response.ok) {
    throw await extractErrorFromFailedResponse(response);
  }

  const blob = await response.blob();
  const filename = parseContentDispositionFilename(
    response.headers.get('content-disposition'),
    options.fallbackFilename || 'edusense-export',
  );

  if (typeof window !== 'undefined' && typeof document !== 'undefined') {
    const objectUrl = URL.createObjectURL(blob);
    const link = document.createElement('a');
    link.href = objectUrl;
    link.download = filename;
    document.body.appendChild(link);
    link.click();
    document.body.removeChild(link);
    // Defer revokeObjectURL so Firefox/Safari finish reading the blob before release
    window.setTimeout(() => URL.revokeObjectURL(objectUrl), 1000);
  }

  return { filename, size: blob.size };
}
