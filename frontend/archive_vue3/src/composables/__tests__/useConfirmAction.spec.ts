import { describe, expect, it, vi } from 'vitest'

import { useConfirmAction } from '../useConfirmAction'

describe('useConfirmAction', () => {
  it('runs the action on the target, closes and refreshes', async () => {
    const action = vi.fn<(id: string) => Promise<void>>().mockResolvedValue()
    const after = vi.fn<() => void>()
    const state = useConfirmAction({ action, after })

    state.target.value = 'a1'
    await state.confirm()

    expect(action).toHaveBeenCalledWith('a1')
    expect(after).toHaveBeenCalledOnce()
    expect(state.target.value).toBeNull()
    expect(state.busy.value).toBe(false)
  })

  it('keeps the dialog open and skips the refresh when the action fails', async () => {
    const action = vi.fn<(id: string) => Promise<void>>().mockRejectedValue(new Error('fail'))
    const after = vi.fn<() => void>()
    const state = useConfirmAction({ action, after })

    state.target.value = 'a1'
    await state.confirm()

    expect(after).not.toHaveBeenCalled()
    expect(state.target.value).toBe('a1')
    expect(state.busy.value).toBe(false)
  })

  it('does nothing without a target', async () => {
    const action = vi.fn<(id: string) => Promise<void>>()
    const state = useConfirmAction({ action, after: vi.fn<() => void>() })

    await state.confirm()

    expect(action).not.toHaveBeenCalled()
  })
})
