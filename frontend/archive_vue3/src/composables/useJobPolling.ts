import { getCurrentInstance, onBeforeUnmount } from 'vue'

import { ApiError, apiRequest } from '@/api/client'
import type { Schemas } from '@/api/schema'

const TERMINAL_STATUSES = new Set(['completed', 'succeeded', 'failed', 'cancelled'])
const POLL_INTERVAL_MS = 2000
const DEFAULT_MAX_WAIT_MS = 180_000

/** Polls a background job until it finishes; polling stops with the component or after maxWaitMs. */
export function useJobPolling(maxWaitMs = DEFAULT_MAX_WAIT_MS) {
  const timers = new Set<ReturnType<typeof setTimeout>>()
  let stopped = false

  function stop(): void {
    stopped = true
    timers.forEach(clearTimeout)
    timers.clear()
  }

  if (getCurrentInstance()) {
    onBeforeUnmount(stop)
  }

  function wait(jobId: string, onProgress?: (job: Schemas['JobDTO']) => void) {
    const startedAt = Date.now()
    return new Promise<Schemas['JobDTO']>((resolve, reject) => {
      const tick = async () => {
        if (stopped) return
        if (Date.now() - startedAt > maxWaitMs) {
          reject(
            new ApiError(
              0,
              'TIMEOUT_ERROR',
              'Tác vụ nền xử lý quá thời gian chờ. Vui lòng thử lại sau.',
            ),
          )
          return
        }
        try {
          const { data } = await apiRequest('/api/v1/jobs/{job_id}', 'get', {
            path: { job_id: jobId },
          })
          onProgress?.(data)
          if (TERMINAL_STATUSES.has(data.status)) resolve(data)
          else timers.add(setTimeout(tick, POLL_INTERVAL_MS))
        } catch (caught) {
          reject(caught)
        }
      }
      void tick()
    })
  }

  return { wait, stop }
}
