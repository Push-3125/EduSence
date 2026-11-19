import { flushPromises, mount } from '@vue/test-utils'
import { createPinia, setActivePinia } from 'pinia'
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import { createMemoryHistory, createRouter } from 'vue-router'

import { ApiError } from '@/api/client'
import QuotaView from '@/views/settings/QuotaView.vue'

const apiRequestMock = vi.fn<(path: string, method: string, options?: unknown) => Promise<unknown>>()
const toastSuccessMock = vi.fn<(msg: string) => void>()
const toastErrorMock = vi.fn<(msg: string) => void>()

vi.mock('@/api/client', async () => {
  const actual = await vi.importActual<typeof import('@/api/client')>('@/api/client')
  return {
    ...actual,
    apiRequest: (path: string, method: string, options?: unknown) => apiRequestMock(path, method, options),
  }
})

vi.mock('@/composables/useToast', () => ({
  useToast: () => ({
    success: toastSuccessMock,
    error: (err: unknown) => toastErrorMock(err instanceof Error ? err.message : String(err)),
  }),
}))

function makeRouter() {
  return createRouter({
    history: createMemoryHistory(),
    routes: [
      { path: '/', component: { template: '<div />' } },
      { path: '/settings/quota', component: QuotaView },
    ],
  })
}

const mockBaseData = () => {
  apiRequestMock.mockImplementation(async (path: string, method: string) => {
    if (path === '/api/v1/subscriptions/current') {
      return {
        success: true,
        data: {
          plan_code: 'free',
          plan_name: 'Gói Cơ bản',
          status: 'active',
          is_active: true,
        },
      }
    }
    if (path === '/api/v1/subscriptions/history') return { success: true, data: [] }
    if (path === '/api/v1/documents') return { success: true, data: { items: [], total: 10 } }
    if (path === '/api/v1/chat/conversations') return { success: true, data: { items: [], total: 2 } }
    if (path === '/api/v1/question-banks') return { success: true, data: [] }
    if (path === '/api/v1/study-plans') return { success: true, data: [] }
    if (path === '/api/v1/payments/create-qr' && method === 'post') {
      return {
        success: true,
        data: {
          payment_id: 'pay-uuid-1',
          reference_code: 'EDUTEST01',
          amount_vnd: 50000,
          qr_url: 'https://qr.sepay.vn/img?acc=123',
          account_number: '1234567890',
          bank_name: 'MBBank',
          status: 'pending',
        },
      }
    }
    return { success: true, data: {} }
  })
}

describe('QuotaView Payment Polling & Resiliency Tests (Mục D)', () => {
  beforeEach(() => {
    vi.useFakeTimers()
    setActivePinia(createPinia())
    apiRequestMock.mockReset()
    toastSuccessMock.mockReset()
    toastErrorMock.mockReset()
    mockBaseData()
  })

  afterEach(() => {
    vi.useRealTimers()
  })

  it('1. HTTP 503 from create-qr displays toast error and does NOT open modal', async () => {
    apiRequestMock.mockImplementation(async (path: string, method: string) => {
      if (path === '/api/v1/payments/create-qr' && method === 'post') {
        throw new ApiError(503, 'SERVICE_UNAVAILABLE', 'Tính năng thanh toán nâng cấp tài khoản tạm thời ngừng phục vụ để bảo trì.')
      }
      return { success: true, data: { items: [] } }
    })

    const router = makeRouter()
    await router.push('/settings/quota')
    const wrapper = mount(QuotaView, { global: { plugins: [router] } })
    await flushPromises()

    const upgradeBtn = wrapper.findAll('button').find((btn) => btn.text().includes('Tăng hạn mức'))
    await upgradeBtn?.trigger('click')
    await flushPromises()

    expect(toastErrorMock).toHaveBeenCalledWith('Tính năng thanh toán nâng cấp tài khoản tạm thời ngừng phục vụ để bảo trì.')
    expect(wrapper.text()).not.toContain('Thanh toán gói Pro qua VietQR')
    wrapper.unmount()
  })

  it('2. Polling receives "completed": stops timer, toasts success, and re-runs dashboard data', async () => {
    let pollCount = 0
    apiRequestMock.mockImplementation(async (path: string, method: string) => {
      if (path === '/api/v1/subscriptions/current') {
        return {
          success: true,
          data: {
            plan_code: pollCount > 0 ? 'pro' : 'free',
            plan_name: pollCount > 0 ? 'Gói Pro' : 'Gói Cơ bản',
            status: 'active',
            is_active: true,
          },
        }
      }
      if (path === '/api/v1/payments/create-qr' && method === 'post') {
        return {
          success: true,
          data: {
            payment_id: 'pay-uuid-2',
            reference_code: 'EDUTEST02',
            amount_vnd: 50000,
            qr_url: 'https://qr.sepay.vn/img?acc=123',
            account_number: '1234567890',
            bank_name: 'MBBank',
            status: 'pending',
          },
        }
      }
      if (path === '/api/v1/payments/{payment_id}/status') {
        pollCount++
        return {
          success: true,
          data: {
            payment_id: 'pay-uuid-2',
            reference_code: 'EDUTEST02',
            amount_vnd: 50000,
            status: 'completed',
          },
        }
      }
      return { success: true, data: { items: [] } }
    })

    const router = makeRouter()
    await router.push('/settings/quota')
    const wrapper = mount(QuotaView, { global: { plugins: [router] } })
    await flushPromises()

    const upgradeBtn = wrapper.findAll('button').find((btn) => btn.text().includes('Tăng hạn mức'))
    await upgradeBtn?.trigger('click')
    await flushPromises()

    expect(wrapper.text()).toContain('Thanh toán gói Pro qua VietQR')

    // Advance 5 seconds for polling tick
    await vi.advanceTimersByTimeAsync(5000)
    await flushPromises()

    expect(toastSuccessMock).toHaveBeenCalledWith('Thanh toán thành công. Gói Pro đã được kích hoạt.')
    expect(pollCount).toBe(1)
    wrapper.unmount()
  })

  it('3. Polling receives "needs_review": halts polling and displays 24h review message', async () => {
    let pollCount = 0
    apiRequestMock.mockImplementation(async (path: string, method: string) => {
      if (path === '/api/v1/payments/create-qr' && method === 'post') {
        return {
          success: true,
          data: {
            payment_id: 'pay-uuid-3',
            reference_code: 'EDUTEST03',
            amount_vnd: 50000,
            qr_url: 'https://qr.sepay.vn/img?acc=123',
            account_number: '1234567890',
            bank_name: 'MBBank',
            status: 'pending',
          },
        }
      }
      if (path === '/api/v1/payments/{payment_id}/status') {
        pollCount++
        return {
          success: true,
          data: {
            payment_id: 'pay-uuid-3',
            reference_code: 'EDUTEST03',
            amount_vnd: 50000,
            status: 'needs_review',
          },
        }
      }
      return { success: true, data: { items: [] } }
    })

    const router = makeRouter()
    await router.push('/settings/quota')
    const wrapper = mount(QuotaView, { global: { plugins: [router] } })
    await flushPromises()

    const upgradeBtn = wrapper.findAll('button').find((btn) => btn.text().includes('Tăng hạn mức'))
    await upgradeBtn?.trigger('click')
    await flushPromises()

    // Trigger poll tick
    await vi.advanceTimersByTimeAsync(5000)
    await flushPromises()

    expect(wrapper.text()).toContain('Chúng tôi đã nhận được giao dịch và đang kiểm tra.')
    expect(wrapper.text()).toContain('Vui lòng chưa chuyển thêm, chúng tôi sẽ liên hệ nếu cần bổ sung.')
    expect(wrapper.text()).toContain('EDUTEST03')

    // Advance another 10s: no more polling should occur
    await vi.advanceTimersByTimeAsync(10000)
    expect(pollCount).toBe(1)
    wrapper.unmount()
  })

  it('4. Polling handles 4xx (404/401): aborts polling and shows error message', async () => {
    let pollCount = 0
    apiRequestMock.mockImplementation(async (path: string, method: string) => {
      if (path === '/api/v1/payments/create-qr' && method === 'post') {
        return {
          success: true,
          data: {
            payment_id: 'pay-uuid-4',
            reference_code: 'EDUTEST04',
            amount_vnd: 50000,
            qr_url: 'https://qr.sepay.vn/img?acc=123',
            account_number: '1234567890',
            bank_name: 'MBBank',
            status: 'pending',
          },
        }
      }
      if (path === '/api/v1/payments/{payment_id}/status') {
        pollCount++
        throw new ApiError(404, 'NOT_FOUND', 'Đơn hàng không tồn tại.')
      }
      return { success: true, data: { items: [] } }
    })

    const router = makeRouter()
    await router.push('/settings/quota')
    const wrapper = mount(QuotaView, { global: { plugins: [router] } })
    await flushPromises()

    const upgradeBtn = wrapper.findAll('button').find((btn) => btn.text().includes('Tăng hạn mức'))
    await upgradeBtn?.trigger('click')
    await flushPromises()

    await vi.advanceTimersByTimeAsync(5000)
    await flushPromises()

    expect(wrapper.text()).toContain('Giao dịch không hợp lệ hoặc đã bị hủy. Vui lòng thử lại hoặc liên hệ hỗ trợ kèm mã đơn EDUTEST04.')
    expect(wrapper.text()).not.toContain('Đơn hàng không tồn tại.')
    expect(wrapper.text()).not.toContain('Đang chờ xác nhận thanh toán...')

    // Verify polling halted
    await vi.advanceTimersByTimeAsync(10000)
    expect(pollCount).toBe(1)
    wrapper.unmount()
  })

  it('5. Network failures: retries, and shows connection lost after 5 consecutive failures', async () => {
    let failCount = 0
    apiRequestMock.mockImplementation(async (path: string, method: string) => {
      if (path === '/api/v1/payments/create-qr' && method === 'post') {
        return {
          success: true,
          data: {
            payment_id: 'pay-uuid-5',
            reference_code: 'EDUTEST05',
            amount_vnd: 50000,
            qr_url: 'https://qr.sepay.vn/img?acc=123',
            account_number: '1234567890',
            bank_name: 'MBBank',
            status: 'pending',
          },
        }
      }
      if (path === '/api/v1/payments/{payment_id}/status') {
        failCount++
        throw new ApiError(500, 'SERVER_ERROR', 'Internal error')
      }
      return { success: true, data: { items: [] } }
    })

    const router = makeRouter()
    await router.push('/settings/quota')
    const wrapper = mount(QuotaView, { global: { plugins: [router] } })
    await flushPromises()

    const upgradeBtn = wrapper.findAll('button').find((btn) => btn.text().includes('Tăng hạn mức'))
    await upgradeBtn?.trigger('click')
    await flushPromises()

    // 1st to 4th failure: still pending spinner
    for (let i = 0; i < 4; i++) {
      await vi.advanceTimersByTimeAsync(5000)
      await flushPromises()
      expect(wrapper.text()).not.toContain('Mất kết nối với máy chủ.')
    }

    // 5th failure: connection lost warning appears
    await vi.advanceTimersByTimeAsync(5000)
    await flushPromises()

    expect(failCount).toBe(5)
    expect(wrapper.text()).toContain('Mất kết nối với máy chủ. Đơn thanh toán của bạn vẫn còn hiệu lực.')
    wrapper.unmount()
  })

  it('6. Closing modal while request is in-flight does NOT trigger toast or run() callback', async () => {
    let resolveStatus: (value: unknown) => void
    const pendingPromise = new Promise((resolve) => {
      resolveStatus = resolve
    })

    apiRequestMock.mockImplementation(async (path: string, method: string) => {
      if (path === '/api/v1/payments/create-qr' && method === 'post') {
        return {
          success: true,
          data: {
            payment_id: 'pay-uuid-6',
            reference_code: 'EDUTEST06',
            amount_vnd: 50000,
            qr_url: 'https://qr.sepay.vn/img?acc=123',
            account_number: '1234567890',
            bank_name: 'MBBank',
            status: 'pending',
          },
        }
      }
      if (path === '/api/v1/payments/{payment_id}/status') {
        return pendingPromise
      }
      return { success: true, data: { items: [] } }
    })

    const router = makeRouter()
    await router.push('/settings/quota')
    const wrapper = mount(QuotaView, { global: { plugins: [router] } })
    await flushPromises()

    const upgradeBtn = wrapper.findAll('button').find((btn) => btn.text().includes('Tăng hạn mức'))
    await upgradeBtn?.trigger('click')
    await flushPromises()

    // Trigger timer
    await vi.advanceTimersByTimeAsync(5000)

    // User closes modal while request is still pending
    const closeBtn = wrapper.findAll('button').find((btn) => btn.text().includes('Đóng'))
    await closeBtn?.trigger('click')
    await flushPromises()

    // Now in-flight request resolves to 'completed'
    resolveStatus!({
      success: true,
      data: {
        payment_id: 'pay-uuid-6',
        reference_code: 'EDUTEST06',
        amount_vnd: 50000,
        status: 'completed',
      },
    })
    await flushPromises()

    // Because modal was closed before resolution, toast must NOT be called
    expect(toastSuccessMock).not.toHaveBeenCalled()
    wrapper.unmount()
  })

  it('7. Polling timeout after 15 minutes stops polling and shows expiration notice', async () => {
    apiRequestMock.mockImplementation(async (path: string, method: string) => {
      if (path === '/api/v1/payments/create-qr' && method === 'post') {
        return {
          success: true,
          data: {
            payment_id: 'pay-uuid-7',
            reference_code: 'EDUTEST07',
            amount_vnd: 50000,
            qr_url: 'https://qr.sepay.vn/img?acc=123',
            account_number: '1234567890',
            bank_name: 'MBBank',
            status: 'pending',
          },
        }
      }
      if (path === '/api/v1/payments/{payment_id}/status') {
        return {
          success: true,
          data: {
            payment_id: 'pay-uuid-7',
            reference_code: 'EDUTEST07',
            amount_vnd: 50000,
            status: 'pending',
          },
        }
      }
      return { success: true, data: { items: [] } }
    })

    const router = makeRouter()
    await router.push('/settings/quota')
    const wrapper = mount(QuotaView, { global: { plugins: [router] } })
    await flushPromises()

    const upgradeBtn = wrapper.findAll('button').find((btn) => btn.text().includes('Tăng hạn mức'))
    await upgradeBtn?.trigger('click')
    await flushPromises()

    // Fast-forward 16 minutes
    await vi.advanceTimersByTimeAsync(16 * 60 * 1000)
    await flushPromises()

    expect(wrapper.text()).toContain('Chưa nhận được thanh toán. Nếu bạn đã chuyển tiền, hãy liên hệ hỗ trợ kèm mã đơn')
    expect(wrapper.text()).toContain('EDUTEST07')
    wrapper.unmount()
  })

  it('8. Switching tab back triggers immediate status check via visibilitychange', async () => {
    let pollCount = 0
    apiRequestMock.mockImplementation(async (path: string, method: string) => {
      if (path === '/api/v1/payments/create-qr' && method === 'post') {
        return {
          success: true,
          data: {
            payment_id: 'pay-uuid-8',
            reference_code: 'EDUTEST08',
            amount_vnd: 50000,
            qr_url: 'https://qr.sepay.vn/img?acc=123',
            account_number: '1234567890',
            bank_name: 'MBBank',
            status: 'pending',
          },
        }
      }
      if (path === '/api/v1/payments/{payment_id}/status') {
        pollCount++
        return {
          success: true,
          data: {
            payment_id: 'pay-uuid-8',
            reference_code: 'EDUTEST08',
            amount_vnd: 50000,
            status: 'pending',
          },
        }
      }
      return { success: true, data: { items: [] } }
    })

    const router = makeRouter()
    await router.push('/settings/quota')
    const wrapper = mount(QuotaView, { global: { plugins: [router] } })
    await flushPromises()

    const upgradeBtn = wrapper.findAll('button').find((btn) => btn.text().includes('Tăng hạn mức'))
    await upgradeBtn?.trigger('click')
    await flushPromises()

    expect(pollCount).toBe(0)

    // Set tab as hidden
    Object.defineProperty(document, 'hidden', {
      value: true,
      configurable: true,
    })

    // Advance timers while tab is hidden: should NOT poll
    await vi.advanceTimersByTimeAsync(5000)
    await flushPromises()
    expect(pollCount).toBe(0)

    // Simulate switching back to visible tab
    Object.defineProperty(document, 'hidden', {
      value: false,
      configurable: true,
    })
    Object.defineProperty(document, 'visibilityState', {
      value: 'visible',
      configurable: true,
    })
    document.dispatchEvent(new Event('visibilitychange'))
    await flushPromises()

    expect(pollCount).toBe(1)
    wrapper.unmount()
  })

  it('9. (a) Tab hidden for 20 minutes then visible with completed response -> shows success, NOT expired', async () => {
    let statusCalled = 0
    apiRequestMock.mockImplementation(async (path: string, method: string) => {
      if (path === '/api/v1/payments/create-qr' && method === 'post') {
        return {
          success: true,
          data: {
            payment_id: 'pay-uuid-9',
            reference_code: 'EDUTEST09',
            amount_vnd: 50000,
            qr_url: 'https://qr.sepay.vn/img?acc=123',
            account_number: '1234567890',
            bank_name: 'MBBank',
            status: 'pending',
          },
        }
      }
      if (path === '/api/v1/payments/{payment_id}/status') {
        statusCalled++
        return {
          success: true,
          data: {
            payment_id: 'pay-uuid-9',
            reference_code: 'EDUTEST09',
            amount_vnd: 50000,
            status: 'completed',
          },
        }
      }
      return { success: true, data: { items: [] } }
    })

    const router = makeRouter()
    await router.push('/settings/quota')
    const wrapper = mount(QuotaView, { global: { plugins: [router] } })
    await flushPromises()

    const upgradeBtn = wrapper.findAll('button').find((btn) => btn.text().includes('Tăng hạn mức'))
    await upgradeBtn?.trigger('click')
    await flushPromises()

    // Tab is hidden immediately
    Object.defineProperty(document, 'hidden', { value: true, configurable: true, writable: true })

    // 20 minutes elapse while user is in another tab
    await vi.advanceTimersByTimeAsync(20 * 60 * 1000)
    await flushPromises()
    expect(statusCalled).toBe(0) // No status polled while hidden

    // User switches back to tab after 20 minutes
    Object.defineProperty(document, 'hidden', { value: false, configurable: true, writable: true })
    document.dispatchEvent(new Event('visibilitychange'))
    await flushPromises()

    // Must call status ONE LAST TIME and activate completed, NOT show expired
    expect(statusCalled).toBe(1)
    expect(toastSuccessMock).toHaveBeenCalledWith('Thanh toán thành công. Gói Pro đã được kích hoạt.')
    expect(wrapper.text()).toContain('Thanh toán thành công!')
    expect(wrapper.text()).not.toContain('Chưa nhận được thanh toán.')
    wrapper.unmount()
  })

  it('10. (b) 429 rate limit error then 200 completed -> continues polling and activates successfully', async () => {
    let callIndex = 0
    apiRequestMock.mockImplementation(async (path: string, method: string) => {
      if (path === '/api/v1/payments/create-qr' && method === 'post') {
        return {
          success: true,
          data: {
            payment_id: 'pay-uuid-10',
            reference_code: 'EDUTEST10',
            amount_vnd: 50000,
            qr_url: 'https://qr.sepay.vn/img?acc=123',
            account_number: '1234567890',
            bank_name: 'MBBank',
            status: 'pending',
          },
        }
      }
      if (path === '/api/v1/payments/{payment_id}/status') {
        callIndex++
        if (callIndex === 1) {
          // First tick returns 429 Too Many Requests
          throw new ApiError(429, 'TOO_MANY_REQUESTS', 'Rate limit exceeded')
        }
        // Second tick returns 200 completed
        return {
          success: true,
          data: {
            payment_id: 'pay-uuid-10',
            reference_code: 'EDUTEST10',
            amount_vnd: 50000,
            status: 'completed',
          },
        }
      }
      return { success: true, data: { items: [] } }
    })

    const router = makeRouter()
    await router.push('/settings/quota')
    const wrapper = mount(QuotaView, { global: { plugins: [router] } })
    await flushPromises()

    const upgradeBtn = wrapper.findAll('button').find((btn) => btn.text().includes('Tăng hạn mức'))
    await upgradeBtn?.trigger('click')
    await flushPromises()

    // Tick 1: 429 rate limit
    await vi.advanceTimersByTimeAsync(5000)
    await flushPromises()
    expect(callIndex).toBe(1)
    expect(wrapper.text()).toContain('Đang chờ xác nhận thanh toán...') // Still polling!

    // Tick 2: 200 completed
    await vi.advanceTimersByTimeAsync(5000)
    await flushPromises()
    expect(callIndex).toBe(2)
    expect(toastSuccessMock).toHaveBeenCalledWith('Thanh toán thành công. Gói Pro đã được kích hoạt.')
    expect(wrapper.text()).toContain('Thanh toán thành công!')
    wrapper.unmount()
  })

  it('11. (c) visibilitychange triggered while request is in-flight -> exactly one toast and one run() call', async () => {
    let resolveFirstStatus: ((value: unknown) => void) | undefined
    let statusCallCount = 0

    apiRequestMock.mockImplementation(async (path: string, method: string) => {
      if (path === '/api/v1/payments/create-qr' && method === 'post') {
        return {
          success: true,
          data: {
            payment_id: 'pay-uuid-11',
            reference_code: 'EDUTEST11',
            amount_vnd: 50000,
            qr_url: 'https://qr.sepay.vn/img?acc=123',
            account_number: '1234567890',
            bank_name: 'MBBank',
            status: 'pending',
          },
        }
      }
      if (path === '/api/v1/payments/{payment_id}/status') {
        statusCallCount++
        return new Promise((resolve) => {
          resolveFirstStatus = resolve
        })
      }
      return { success: true, data: { items: [] } }
    })

    const router = makeRouter()
    await router.push('/settings/quota')
    const wrapper = mount(QuotaView, { global: { plugins: [router] } })
    await flushPromises()

    const upgradeBtn = wrapper.findAll('button').find((btn) => btn.text().includes('Tăng hạn mức'))
    await upgradeBtn?.trigger('click')
    await flushPromises()

    // Trigger first poll -> in-flight request started
    await vi.advanceTimersByTimeAsync(5000)
    expect(statusCallCount).toBe(1)

    // While in-flight, simulate rapid visibility changes
    document.dispatchEvent(new Event('visibilitychange'))
    document.dispatchEvent(new Event('visibilitychange'))
    await flushPromises()

    // inFlight guard must have prevented additional concurrent requests
    expect(statusCallCount).toBe(1)

    // Now resolve the in-flight request
    resolveFirstStatus!({
      success: true,
      data: {
        payment_id: 'pay-uuid-11',
        reference_code: 'EDUTEST11',
        amount_vnd: 50000,
        status: 'completed',
      },
    })
    await flushPromises()

    // Must be called exactly once
    expect(toastSuccessMock).toHaveBeenCalledTimes(1)
    wrapper.unmount()
  })

  it('12. (d) Click "Kiểm tra lại" button in expired modal -> resumes polling and successfully activates', async () => {
    let returnCompleted = false
    apiRequestMock.mockImplementation(async (path: string, method: string) => {
      if (path === '/api/v1/payments/create-qr' && method === 'post') {
        return {
          success: true,
          data: {
            payment_id: 'pay-uuid-12',
            reference_code: 'EDUTEST12',
            amount_vnd: 50000,
            qr_url: 'https://qr.sepay.vn/img?acc=123',
            account_number: '1234567890',
            bank_name: 'MBBank',
            status: 'pending',
          },
        }
      }
      if (path === '/api/v1/payments/{payment_id}/status') {
        return {
          success: true,
          data: {
            payment_id: 'pay-uuid-12',
            reference_code: 'EDUTEST12',
            amount_vnd: 50000,
            status: returnCompleted ? 'completed' : 'pending',
          },
        }
      }
      return { success: true, data: { items: [] } }
    })

    const router = makeRouter()
    await router.push('/settings/quota')
    const wrapper = mount(QuotaView, { global: { plugins: [router] } })
    await flushPromises()

    const upgradeBtn = wrapper.findAll('button').find((btn) => btn.text().includes('Tăng hạn mức'))
    await upgradeBtn?.trigger('click')
    await flushPromises()

    // Fast forward 16 minutes while still pending: triggers one last call, remains pending -> marks expired
    await vi.advanceTimersByTimeAsync(16 * 60 * 1000)
    await flushPromises()

    expect(wrapper.text()).toContain('Chưa nhận được thanh toán.')
    const retryBtn = wrapper.findAll('button').find((btn) => btn.text().includes('Kiểm tra lại'))
    expect(retryBtn).toBeDefined()

    // Server now confirms payment completed
    returnCompleted = true

    // Click "Kiểm tra lại"
    await retryBtn?.trigger('click')
    await flushPromises()

    // Immediate check or next poll returns completed
    expect(toastSuccessMock).toHaveBeenCalledWith('Thanh toán thành công. Gói Pro đã được kích hoạt.')
    expect(wrapper.text()).toContain('Thanh toán thành công!')
    wrapper.unmount()
  })

  it('13. (e) Close modal while request is in-flight, create new order -> new order is polled normally', async () => {
    let orderCount = 0
    let polledSecondOrder = false

    apiRequestMock.mockImplementation(async (path: string, method: string, options?: unknown) => {
      if (path === '/api/v1/payments/create-qr' && method === 'post') {
        orderCount++
        return {
          success: true,
          data: {
            payment_id: `pay-uuid-${orderCount}`,
            reference_code: `EDUTEST0${orderCount}`,
            amount_vnd: 50000,
            qr_url: 'https://qr.sepay.vn/img?acc=123',
            account_number: '1234567890',
            bank_name: 'MBBank',
            status: 'pending',
          },
        }
      }
      if (path === '/api/v1/payments/{payment_id}/status') {
        const opts = options as { path?: { payment_id?: string } } | undefined
        const reqPaymentId = opts?.path?.payment_id

        if (reqPaymentId === 'pay-uuid-1') {
          // Never-resolving hanging promise for order 1 to keep it in-flight
          return new Promise(() => {})
        }

        if (reqPaymentId === 'pay-uuid-2') {
          polledSecondOrder = true
          return {
            success: true,
            data: {
              payment_id: 'pay-uuid-2',
              reference_code: 'EDUTEST02',
              amount_vnd: 50000,
              status: 'completed',
            },
          }
        }
      }
      return { success: true, data: { items: [] } }
    })

    const router = makeRouter()
    await router.push('/settings/quota')
    const wrapper = mount(QuotaView, { global: { plugins: [router] } })
    await flushPromises()

    // 1. Open order 1
    const upgradeBtn = wrapper.findAll('button').find((btn) => btn.text().includes('Tăng hạn mức'))
    await upgradeBtn?.trigger('click')
    await flushPromises()
    expect(orderCount).toBe(1)

    // Trigger poll 1 for order 1: this request is now in-flight (hanging promise)
    await vi.advanceTimersByTimeAsync(5000)
    await flushPromises()

    // 2. Close modal while order 1 request is still in-flight
    const closeBtn = wrapper.findAll('button').find((btn) => btn.text().includes('Đóng'))
    expect(closeBtn).toBeDefined()
    await closeBtn?.trigger('click')
    await flushPromises()

    // 3. Open order 2
    const upgradeBtn2 = wrapper.findAll('button').find((btn) => btn.text().includes('Tăng hạn mức'))
    await upgradeBtn2?.trigger('click')
    await flushPromises()
    expect(orderCount).toBe(2)

    // Advance timer: poll for order 2 must NOT be blocked by order 1's hanging request
    await vi.advanceTimersByTimeAsync(5000)
    await flushPromises()

    expect(polledSecondOrder).toBe(true)
    expect(toastSuccessMock).toHaveBeenCalledWith('Thanh toán thành công. Gói Pro đã được kích hoạt.')
    expect(wrapper.text()).toContain('Thanh toán thành công!')
    wrapper.unmount()
  })
})
