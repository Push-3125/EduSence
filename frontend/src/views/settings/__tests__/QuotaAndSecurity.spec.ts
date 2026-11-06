import { flushPromises, mount } from '@vue/test-utils'
import { createPinia, setActivePinia } from 'pinia'
import { beforeEach, describe, expect, it, vi } from 'vitest'
import { createMemoryHistory, createRouter } from 'vue-router'

import QuotaView from '@/views/settings/QuotaView.vue'
import SecurityView from '@/views/settings/SecurityView.vue'

const apiRequestMock = vi.fn<(path: string, method: string, options?: unknown) => Promise<unknown>>()

vi.mock('@/api/client', async () => {
  const actual = await vi.importActual<typeof import('@/api/client')>('@/api/client')
  return {
    ...actual,
    apiRequest: (path: string, method: string, options?: unknown) => apiRequestMock(path, method, options),
  }
})

function makeRouter() {
  return createRouter({
    history: createMemoryHistory(),
    routes: [
      { path: '/', component: { template: '<div />' } },
      { path: '/settings/quota', component: QuotaView },
      { path: '/settings/security', component: SecurityView },
      { path: '/chat', component: { template: '<div />' } },
      { path: '/forgot-password', component: { template: '<div />' } },
      { path: '/login', name: 'login', component: { template: '<div />' } },
    ],
  })
}

describe('Quota & Security Settings views (WP-5)', () => {
  beforeEach(() => {
    setActivePinia(createPinia())
    apiRequestMock.mockReset()
  })

  it('QuotaView initiates VietQR upgrade and displays QR modal', async () => {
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
      if (path === '/api/v1/documents') return { success: true, data: { items: [], total: 130 } }
      if (path === '/api/v1/chat/conversations') return { success: true, data: { items: [], total: 4 } }
      if (path === '/api/v1/question-banks') return { success: true, data: [] }
      if (path === '/api/v1/study-plans') return { success: true, data: [] }
      if (path === '/api/v1/payments/create-qr' && method === 'post') {
        return {
          success: true,
          data: {
            payment_id: 'pay-1',
            qr_url: 'https://img.vietqr.io/test.png',
            amount_vnd: 99000,
            bank_name: 'MB Bank',
            account_number: '0123456789',
            reference_code: 'EDUSENSE99',
            status: 'pending',
          },
        }
      }
      return { success: true, data: {} }
    })

    const router = makeRouter()
    await router.push('/settings/quota')
    await router.isReady()

    const wrapper = mount(QuotaView, { global: { plugins: [router] } })
    await flushPromises()

    expect(wrapper.text()).toContain('tính trên 100 tệp gần nhất')

    const upgradeButton = wrapper.findAll('button').find((btn) => btn.text().includes('Tăng hạn mức'))
    await upgradeButton?.trigger('click')
    await flushPromises()

    expect(wrapper.text()).toContain('Thanh toán gói Pro qua VietQR')
    expect(wrapper.text()).toContain('EDUSENSE99')
    wrapper.unmount()
  })

  it('SecurityView renders active password and session sections without unavailable feature templates', async () => {
    const router = makeRouter()
    await router.push('/settings/security')
    await router.isReady()

    const wrapper = mount(SecurityView, { global: { plugins: [router] } })
    expect(wrapper.text()).toContain('Đổi mật khẩu')
    expect(wrapper.text()).toContain('Phiên đăng nhập hiện tại')
    expect(wrapper.find('details').exists()).toBe(false)
    expect(wrapper.text()).not.toContain('Chưa khả dụng')
  })
})
