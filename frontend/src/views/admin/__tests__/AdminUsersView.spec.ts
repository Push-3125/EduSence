import { flushPromises, mount } from '@vue/test-utils'
import { createPinia, setActivePinia } from 'pinia'
import { beforeEach, describe, expect, it, vi } from 'vitest'

import { useAuthStore } from '@/stores/auth'
import AdminUsersView from '@/views/admin/AdminUsersView.vue'

const apiRequestMock = vi.fn<(path: string, method: string, options?: unknown) => Promise<unknown>>()

vi.mock('@/api/client', async () => {
  const actual = await vi.importActual<typeof import('@/api/client')>('@/api/client')
  return {
    ...actual,
    apiRequest: (path: string, method: string, options?: unknown) => apiRequestMock(path, method, options),
  }
})

describe('AdminUsersView (WP-6)', () => {
  beforeEach(() => {
    setActivePinia(createPinia())
    apiRequestMock.mockReset()
  })

  it('prevents locking own admin account and submits audit reason when locking another user', async () => {
    const auth = useAuthStore()
    auth.user = {
      id: 'admin-1',
      email: 'admin@duytan.edu.vn',
      full_name: 'Quản trị viên',
      role: 'admin',
      current_plan_code: 'pro',
      is_active: true,
      is_email_verified: true,
      created_at: '2026-01-01T00:00:00Z',
    }

    apiRequestMock.mockImplementation(async (path: string, method: string) => {
      if (path === '/api/v1/admin/users' && method === 'get') {
        return {
          success: true,
          data: [
            {
              id: 'admin-1',
              email: 'admin@duytan.edu.vn',
              full_name: 'Quản trị viên',
              role: 'admin',
              is_active: true,
              is_email_verified: true,
              current_plan_code: 'pro',
              major: 'CNTT',
              created_at: '2026-01-01T00:00:00Z',
            },
            {
              id: 'student-2',
              email: 'sv2@duytan.edu.vn',
              full_name: 'Nguyễn Văn B',
              role: 'student',
              is_active: true,
              is_email_verified: true,
              current_plan_code: 'free',
              major: 'KTPM',
              created_at: '2026-01-02T00:00:00Z',
            },
          ],
          meta: { page: 1, page_size: 20, total_count: 2, total_pages: 1 },
        }
      }
      if (path === '/api/v1/admin/system/overview') {
        return {
          success: true,
          data: {
            total_users: 2,
            active_users: 2,
            total_documents: 10,
            total_bytes: 1024,
            total_ai_requests: 42,
          },
        }
      }
      if (path === '/api/v1/admin/ai/quotas') {
        return {
          success: true,
          data: [
            {
              id: 'q-1',
              plan_code: 'free',
              plan_name: 'Free',
              request_limit_per_day: 20,
              warning_threshold_percent: 80,
            },
          ],
        }
      }
      if (path === '/api/v1/admin/users/{user_id}/status' && method === 'patch') {
        return { success: true, data: {} }
      }
      return { success: true, data: {} }
    })

    const wrapper = mount(AdminUsersView)
    await flushPromises()

    const lockButtons = wrapper.findAll('button').filter((btn) => btn.text().includes('Khóa tài khoản'))
    expect(lockButtons).toHaveLength(2)
    expect(lockButtons[0]?.attributes('disabled')).toBeDefined()
    expect(lockButtons[1]?.attributes('disabled')).toBeUndefined()

    await lockButtons[1]?.trigger('click')
    await flushPromises()

    const reasonInput = wrapper.find('#status-reason')
    await reasonInput.setValue('Vi phạm quy định sử dụng AI')
    await wrapper.find('form').trigger('submit')
    await flushPromises()

    expect(apiRequestMock).toHaveBeenCalledWith(
      '/api/v1/admin/users/{user_id}/status',
      'patch',
      expect.objectContaining({
        path: { user_id: 'student-2' },
        body: { is_active: false, reason: 'Vi phạm quy định sử dụng AI' },
      }),
    )
  })
})
