import { getCurrentInstance, onBeforeUnmount, ref, shallowRef } from 'vue'

import { isAbortedError } from '@/api/client'
import { errorMessage } from '@/utils/format'

/** Tracks loading, error and data for a page load; the latest run wins and cancels in-flight runs. */
export function useAsync<T>(loader: (signal: AbortSignal) => Promise<T>) {
  const data = shallowRef<T | null>(null)
  const loading = ref(false)
  const error = ref<string | null>(null)
  let latestRun = 0
  let activeController: AbortController | null = null

  function cancel(): void {
    activeController?.abort()
    activeController = null
  }

  if (getCurrentInstance()) {
    onBeforeUnmount(cancel)
  }

  async function run(): Promise<void> {
    cancel()
    const controller = new AbortController()
    activeController = controller
    const currentRun = ++latestRun
    loading.value = true
    error.value = null
    try {
      const result = await loader(controller.signal)
      if (currentRun === latestRun) data.value = result
    } catch (caught) {
      if (currentRun === latestRun && !isAbortedError(caught)) {
        error.value = errorMessage(caught)
      }
    } finally {
      if (currentRun === latestRun) loading.value = false
    }
  }

  return { data, loading, error, run, cancel }
}
