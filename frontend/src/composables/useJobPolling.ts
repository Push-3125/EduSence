import { onBeforeUnmount } from 'vue'

import { apiRequest } from '@/api/client'
import type { Schemas } from '@/api/schema'

const TERMINAL_STATUSES = new Set(['completed', 'succeeded', 'failed', 'cancelled'])
const POLL_INTERVAL_MS = 2000

/** Polls a background job until it finishes; polling stops with the component. */
export function useJobPolling() {
  const timers = new Set<ReturnType<typeof setTimeout>>()
  let stopped = false

  onBeforeUnmount(() => {
    stopped = true
    timers.forEach(clearTimeout)
  })

  function wait(jobId: string, onProgress?: (job: Schemas['JobDTO']) => void) {
    return new Promise<Schemas['JobDTO']>((resolve, reject) => {
      const tick = async () => {
        if (stopped) return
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

  return { wait }
}
