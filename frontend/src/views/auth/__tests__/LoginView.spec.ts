import { flushPromises, mount } from '@vue/test-utils'
import { createPinia, setActivePinia } from 'pinia'
import { beforeEach, describe, expect, it, vi } from 'vitest'
import { createMemoryHistory, createRouter } from 'vue-router'

import { ApiError, apiRequest } from '@/api/client'
import { clearTokens } from '@/api/tokens'
import LoginView from '../LoginView.vue'

vi.mock('@/api/client', async (importOriginal) => ({
  ...(await importOriginal<typeof import('@/api/client')>()),
  apiRequest: vi.fn<() => Promise<unknown>>(),
}))

const request = vi.mocked(apiRequest)

async function setup(path = '/login') {
  const stub = { template: '<div />' }
  const router = createRouter({
    history: createMemoryHistory(),
    routes: [
      { path: '/login', name: 'login', component: stub },
      { path: '/dashboard', component: stub },
      { path: '/courses', component: stub },
      { path: '/register', component: stub },
      { path: '/forgot-password', component: stub },
    ],
  })
  await router.push(path)
  const wrapper = mount(LoginView, { global: { plugins: [router] } })
  await wrapper.find('#login-email').setValue('sv@example.com')
  await wrapper.find('#login-password').setValue('secret')
  return { wrapper, router }
}

const success = {
  data: {
    access_token: 'a',
    refresh_token: 'r',
    user: { id: '1', email: 'sv@example.com', full_name: 'SV', role: 'student', current_plan_code: 'free', is_active: true, is_email_verified: false, created_at: '' },
  },
}

beforeEach(() => {
  request.mockReset()
  localStorage.clear()
  clearTokens()
  setActivePinia(createPinia())
})

describe('LoginView', () => {
  it('sends the user to the requested internal page after login', async () => {
    request.mockResolvedValueOnce(success)
    const { wrapper, router } = await setup('/login?redirect=/courses')

    await wrapper.find('form').trigger('submit')
    await flushPromises()

    expect(router.currentRoute.value.path).toBe('/courses')
  })

  it('ignores an external redirect target', async () => {
    request.mockResolvedValueOnce(success)
    const { wrapper, router } = await setup('/login?redirect=//evil.example')

    await wrapper.find('form').trigger('submit')
    await flushPromises()

    expect(router.currentRoute.value.path).toBe('/dashboard')
  })

  it('shows a clear message for wrong credentials', async () => {
    request.mockRejectedValueOnce(new ApiError(401, 'HTTP_401', 'Invalid credentials'))
    const { wrapper, router } = await setup()

    await wrapper.find('form').trigger('submit')
    await flushPromises()

    expect(wrapper.find('[role="alert"]').text()).toContain('không đúng')
    expect(router.currentRoute.value.path).toBe('/login')
  })

  it('tells locked users that the account is disabled', async () => {
    request.mockRejectedValueOnce(new ApiError(403, 'HTTP_403', 'Inactive'))
    const { wrapper } = await setup()

    await wrapper.find('form').trigger('submit')
    await flushPromises()

    expect(wrapper.find('[role="alert"]').text()).toContain('bị khóa')
  })
})
