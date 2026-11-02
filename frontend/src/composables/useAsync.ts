import { ref, shallowRef } from 'vue'

import { errorMessage } from '@/utils/format'

/** Tracks loading, error and data for a page load; the latest run wins. */
export function useAsync<T>(loader: () => Promise<T>) {
  const data = shallowRef<T | null>(null)
  const loading = ref(false)
  const error = ref<string | null>(null)
  let latestRun = 0

  async function run(): Promise<void> {
    const currentRun = ++latestRun
    loading.value = true
    error.value = null
    try {
      const result = await loader()
      if (currentRun === latestRun) data.value = result
    } catch (caught) {
      if (currentRun === latestRun) error.value = errorMessage(caught)
    } finally {
      if (currentRun === latestRun) loading.value = false
    }
  }

  return { data, loading, error, run }
}
