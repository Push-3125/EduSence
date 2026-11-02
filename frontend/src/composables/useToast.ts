import { ref } from 'vue'

import { errorMessage } from '@/utils/format'

export interface Toast {
  id: number
  kind: 'success' | 'error'
  message: string
}

const toasts = ref<Toast[]>([])
let nextId = 1

function push(kind: Toast['kind'], message: string): void {
  const id = nextId++
  toasts.value.push({ id, kind, message })
  setTimeout(() => dismiss(id), 5000)
}

function dismiss(id: number): void {
  toasts.value = toasts.value.filter((toast) => toast.id !== id)
}

export function useToast() {
  return {
    toasts,
    dismiss,
    success: (message: string) => push('success', message),
    error: (caught: unknown) => push('error', errorMessage(caught)),
  }
}
