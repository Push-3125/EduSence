import { QueryClient } from '@tanstack/vue-query';

/**
 * Determine whether a failed TanStack query should auto-retry.
 * Never retry HTTP 429 (RATE_LIMIT_EXCEEDED) or auth/permission/not-found errors
 * so clients never amplify rate-limited traffic.
 */
export function shouldRetryQuery(failureCount: number, error: unknown): boolean {
  if (error && typeof error === 'object') {
    const status = (error as { status?: unknown }).status;
    const code = (error as { code?: unknown }).code;
    if (
      status === 429 ||
      code === 'RATE_LIMIT_EXCEEDED' ||
      status === 401 ||
      status === 403 ||
      status === 404
    ) {
      return false;
    }
  }
  return failureCount < 1;
}

export const queryClient = new QueryClient({
  defaultOptions: {
    queries: {
      refetchOnWindowFocus: false,
      retry: shouldRetryQuery,
    },
    mutations: {
      retry: false,
    },
  },
});
