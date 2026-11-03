import { flushPromises, mount } from '@vue/test-utils'
import { createPinia, setActivePinia } from 'pinia'
import { beforeEach, describe, expect, it, vi } from 'vitest'
import { createMemoryHistory, createRouter } from 'vue-router'

import CoursesView from '@/views/CoursesView.vue'
import PlansView from '@/views/PlansView.vue'

const apiRequestMock = vi.fn<(path: string, method: string, options?: unknown) => Promise<unknown>>()
const invalidateCoursesMock = vi.fn<() => void>()

vi.mock('@/api/client', async () => {
  const actual = await vi.importActual<typeof import('@/api/client')>('@/api/client')
  return {
    ...actual,
    apiRequest: (path: string, method: string, options?: unknown) => apiRequestMock(path, method, options),
  }
})

vi.mock('@/composables/useCourses', () => ({
  invalidateCourses: () => invalidateCoursesMock(),
  useCourses: () => ({
    courses: { value: [] },
    courseName: () => 'Cơ sở dữ liệu',
    run: vi.fn<() => Promise<unknown>>(),
  }),
}))

function makeRouter() {
  return createRouter({
    history: createMemoryHistory(),
    routes: [
      { path: '/', component: { template: '<div />' } },
      { path: '/courses', component: CoursesView },
      { path: '/plans', component: PlansView },
      { path: '/documents', component: { template: '<div />' } },
      { path: '/chat', component: { template: '<div />' } },
    ],
  })
}

describe('Academic & Plans views (WP-4)', () => {
  beforeEach(() => {
    setActivePinia(createPinia())
    apiRequestMock.mockReset()
    invalidateCoursesMock.mockReset()
  })

  it('CoursesView shows total > 100 notice and invalidates course cache on archive', async () => {
    apiRequestMock.mockImplementation(async (path: string, method: string) => {
      if (path === '/api/v1/courses' && method === 'get') {
        return {
          success: true,
          data: {
            items: [
              {
                id: 'c-1',
                user_id: 'u-1',
                name: 'Cơ sở dữ liệu',
                course_code: 'CSDL101',
                instructor: 'TS. Nguyễn Văn A',
                semester: 'HK1',
                academic_year: '2026-2027',
                status: 'active',
                created_at: '2026-01-01T00:00:00Z',
                updated_at: '2026-01-01T00:00:00Z',
              },
            ],
            total: 125,
          },
        }
      }
      if (path === '/api/v1/progress/courses') return { success: true, data: [] }
      if (path === '/api/v1/schedules') return { success: true, data: { items: [], total: 0 } }
      if (path === '/api/v1/courses/{course_id}/archive') return { success: true, data: {} }
      return { success: true, data: {} }
    })

    const router = makeRouter()
    await router.push('/courses')
    await router.isReady()

    const wrapper = mount(CoursesView, { global: { plugins: [router] } })
    await flushPromises()

    expect(wrapper.text()).toContain('Đang hiển thị 100 môn học gần nhất trong tổng số 125 môn học.')

    const menuTrigger = wrapper.find('button[aria-label="Thao tác với Cơ sở dữ liệu"]')
    await menuTrigger.trigger('click')
    const archiveButton = wrapper.findAll('button').find((btn) => btn.text().includes('Lưu trữ') && !btn.attributes('aria-pressed'))
    await archiveButton?.trigger('click')
    await flushPromises()

    expect(invalidateCoursesMock).toHaveBeenCalled()
  })

  it('PlansView renders pending AI items and triggers bulk accept', async () => {
    const nowIso = new Date().toISOString()
    apiRequestMock.mockImplementation(async (path: string, method: string) => {
      if (path === '/api/v1/study-plans' && method === 'get') {
        return {
          success: true,
          data: [
            {
              id: 'plan-1',
              user_id: 'u-1',
              name: 'Kế hoạch ôn thi HK1',
              start_date: '2026-11-01',
              end_date: '2026-11-07',
              generated_by_ai: true,
              status: 'active',
              created_at: nowIso,
              updated_at: nowIso,
            },
          ],
        }
      }
      if (path === '/api/v1/study-plans/{id}' && method === 'get') {
        return {
          success: true,
          data: {
            id: 'plan-1',
            user_id: 'u-1',
            name: 'Kế hoạch ôn thi HK1',
            start_date: '2026-11-01',
            end_date: '2026-11-07',
            generated_by_ai: true,
            status: 'active',
            created_at: nowIso,
            updated_at: nowIso,
            items: [
              {
                id: 'item-1',
                study_plan_id: 'plan-1',
                course_id: 'c-1',
                title: 'Ôn chương 1: Đại số quan hệ',
                scheduled_start: nowIso,
                scheduled_end: nowIso,
                item_type: 'study',
                status: 'pending',
                source_by_ai: true,
                created_at: nowIso,
                updated_at: nowIso,
              },
            ],
          },
        }
      }
      if (path === '/api/v1/study-plans/{plan_id}/items/bulk' && method === 'post') {
        return { success: true, data: { updated_count: 1 } }
      }
      return { success: true, data: {} }
    })

    const router = makeRouter()
    await router.push('/plans')
    await router.isReady()

    const wrapper = mount(PlansView, { global: { plugins: [router] } })
    await flushPromises()

    expect(wrapper.text()).toContain('Có 1 đề xuất mới cho Kế hoạch ôn thi HK1')
    const acceptAllBtn = wrapper.findAll('button').find((btn) => btn.text().includes('Chấp nhận'))
    await acceptAllBtn?.trigger('click')
    await flushPromises()

    expect(apiRequestMock).toHaveBeenCalledWith(
      '/api/v1/study-plans/{plan_id}/items/bulk',
      'post',
      expect.objectContaining({
        path: { plan_id: 'plan-1' },
        body: { action: 'accept', item_ids: ['item-1'] },
      }),
    )
  })
})
