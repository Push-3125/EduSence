import { ref, shallowRef } from 'vue'

import { useToast } from './useToast'

/** State for a confirm dialog: set `target` to open it, `confirm` runs the action and closes on success. */
export function useConfirmAction<T>(options: {
  action: (target: T) => Promise<unknown>
  after: () => Promise<unknown> | void
  successMessage?: string
}) {
  const toast = useToast()
  const target = shallowRef<T | null>(null)
  const busy = ref(false)

  async function confirm(): Promise<void> {
    if (target.value === null) return
    busy.value = true
    try {
      await options.action(target.value)
      if (options.successMessage) toast.success(options.successMessage)
      target.value = null
      await options.after()
    } catch (caught) {
      toast.error(caught)
    } finally {
      busy.value = false
    }
  }

  return { target, busy, confirm }
}
