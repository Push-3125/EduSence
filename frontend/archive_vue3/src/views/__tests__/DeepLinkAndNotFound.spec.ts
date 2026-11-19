import { flushPromises, mount } from '@vue/test-utils'
import { createPinia, setActivePinia } from 'pinia'
import { ref } from 'vue'
import { beforeEach, describe, expect, it, vi } from 'vitest'
import { createMemoryHistory, createRouter } from 'vue-router'

import AssignmentsView from '@/views/AssignmentsView.vue'
import ExamsView from '@/views/ExamsView.vue'
import NotFoundView from '@/views/NotFoundView.vue'
import AssignmentFormModal from '@/features/academic/components/AssignmentFormModal.vue'
import { resolveAccess } from '@/router/guards'
import { safeRedirect } from '@/utils/navigation'

const apiRequestMock = vi.fn<(path: string, method: string, options?: unknown) => Promise<unknown>>()

vi.mock('@/api/client', async () => {
  const actual = await vi.importActual<typeof import('@/api/client')>('@/api/client')
  return {
    ...actual,
    apiRequest: (path: string, method: string, options?: unknown) => apiRequestMock(path, method, options),
  }
})

const toastErrorMock = vi.fn<(msg: unknown) => void>()
const toastSuccessMock = vi.fn<(msg: unknown) => void>()

vi.mock('@/composables/useToast', () => ({
  useToast: () => ({
    error: (msg: unknown) => toastErrorMock(msg),
    success: (msg: unknown) => toastSuccessMock(msg),
  }),
}))

const mockCoursesList = [
  { id: 'c-1', name: 'Cơ sở dữ liệu', course_code: 'CSDL101' },
]

vi.mock('@/composables/useCourses', () => ({
  invalidateCourses: vi.fn<() => void>(),
  useCourses: () => ({
    courses: ref(mockCoursesList),
    courseName: (id?: string | null) => (id === 'c-1' ? 'Cơ sở dữ liệu' : ''),
    run: vi.fn<() => Promise<unknown>>(),
  }),
}))

function createTestRouter() {
  return createRouter({
    history: createMemoryHistory(),
    routes: [
      { path: '/', component: { template: '<div>Home</div>' } },
      {
        path: '/assignments/:id([0-9a-fA-F]{8}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{12})?',
        name: 'assignments',
        component: AssignmentsView,
        meta: { requiresAuth: true },
      },
      {
        path: '/exams/:id([0-9a-fA-F]{8}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{12})?',
        name: 'exams',
        component: ExamsView,
        meta: { requiresAuth: true },
      },
      {
        path: '/:pathMatch(.*)*',
        name: 'not-found',
        component: NotFoundView,
      },
    ],
  })
}

describe('Deep Link and NotFound Routing (Mục A)', () => {
  beforeEach(() => {
    setActivePinia(createPinia())
    apiRequestMock.mockReset()
    toastErrorMock.mockReset()
    toastSuccessMock.mockReset()
  })

  it('mở /assignments/<id> mở đúng modal khi ID hợp lệ', async () => {
    const targetId = '11111111-2222-3333-4444-555555555555'
    const targetAssignment = {
      id: targetId,
      course_id: 'c-1',
      title: 'Bài tập Đại số tuyến tính',
      description: 'Chương 1 và 2',
      due_at: '2026-11-20T10:00:00Z',
      priority: 'high',
      status: 'pending',
    }

    apiRequestMock.mockImplementation(async (path: string) => {
      if (path === '/api/v1/assignments') {
        return { data: { items: [], total: 0 } }
      }
      if (path === '/api/v1/assignments/{assignment_id}') {
        return { data: targetAssignment }
      }
      return { data: {} }
    })

    const router = createTestRouter()
    await router.push(`/assignments/${targetId}`)
    await router.isReady()

    const wrapper = mount(AssignmentsView, {
      global: {
        plugins: [router],
        stubs: {
          AppIcon: true,
          AsyncState: { template: '<div><slot /></div>' },
          PageHeader: { template: '<div><slot name="actions" /></div>' },
          RowMenu: true,
          ConfirmDialog: true,
        },
      },
    })

    await flushPromises()

    const modal = wrapper.findComponent(AssignmentFormModal)
    expect(modal.exists()).toBe(true)
    expect(modal.props('open')).toBe(true)
    expect(modal.props('editing')).toEqual(targetAssignment)
  })

  it('mở /assignments/<id> với ID sai hoặc không tồn tại (404/403) hiện thông báo và replace về /assignments', async () => {
    const invalidId = '99999999-9999-9999-9999-999999999999'

    apiRequestMock.mockImplementation(async (path: string) => {
      if (path === '/api/v1/assignments') {
        return { data: { items: [], total: 0 } }
      }
      if (path === '/api/v1/assignments/{assignment_id}') {
        throw new Error('Not found')
      }
      return { data: {} }
    })

    const router = createTestRouter()
    await router.push(`/assignments/${invalidId}`)
    await router.isReady()

    mount(AssignmentsView, {
      global: {
        plugins: [router],
        stubs: {
          AppIcon: true,
          AsyncState: { template: '<div><slot /></div>' },
          PageHeader: true,
          RowMenu: true,
          ConfirmDialog: true,
          AssignmentFormModal: true,
        },
      },
    })

    await flushPromises()

    expect(toastErrorMock).toHaveBeenCalledWith('Không tìm thấy bài tập hoặc bạn không có quyền truy cập.')
    expect(router.currentRoute.value.path).toBe('/assignments')
  })

  it('link không tồn tại hiện NotFoundView', async () => {
    const router = createTestRouter()
    await router.push('/duong-dan-khong-ton-tai')
    await router.isReady()

    const wrapper = mount(NotFoundView, {
      global: {
        plugins: [router],
        stubs: {
          AppIcon: true,
          RouterLink: { template: '<a><slot /></a>' },
        },
      },
    })

    expect(wrapper.text()).toContain('Trang không tồn tại')
    expect(wrapper.text()).toContain('404')
  })

  it('auth guard bảo lưu đúng đích /assignments/<uuid> cho người dùng chưa đăng nhập', () => {
    const targetUuid = '11111111-2222-3333-4444-555555555555'
    const targetPath = `/assignments/${targetUuid}`

    // 1. Chưa đăng nhập: resolveAccess điều hướng sang login và kèm query redirect
    const access = resolveAccess(
      { path: targetPath, meta: { requiresAuth: true } },
      { isAuthenticated: false, isAdmin: false },
    )
    expect(access).toEqual({
      name: 'login',
      query: { redirect: targetPath },
    })

    // 2. Sau khi đăng nhập: safeRedirect bảo toàn đường dẫn đích
    const destination = safeRedirect(targetPath)
    expect(destination).toBe(targetPath)

    // 3. Đã đăng nhập: resolveAccess cho phép truy cập
    const allowed = resolveAccess(
      { path: destination, meta: { requiresAuth: true } },
      { isAuthenticated: true, isAdmin: false },
    )
    expect(allowed).toBe(true)
  })
})
