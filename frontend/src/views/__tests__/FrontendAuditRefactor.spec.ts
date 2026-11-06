import { flushPromises, mount } from '@vue/test-utils'
import { createPinia, setActivePinia } from 'pinia'
import { ref } from 'vue'
import { beforeEach, describe, expect, it, vi } from 'vitest'
import { createMemoryHistory, createRouter } from 'vue-router'

import CourseDetailModal from '@/features/academic/components/CourseDetailModal.vue'
import CalendarModals from '@/features/academic/components/CalendarModals.vue'
import AppLayout from '@/layouts/AppLayout.vue'
import AssignmentsView from '@/views/AssignmentsView.vue'
import DashboardView from '@/views/DashboardView.vue'
import ExamsView from '@/views/ExamsView.vue'

const apiRequestMock = vi.fn<(path: string, method: string, options?: unknown) => Promise<unknown>>()

vi.mock('@/api/client', async () => {
  const actual = await vi.importActual<typeof import('@/api/client')>('@/api/client')
  return {
    ...actual,
    apiRequest: (path: string, method: string, options?: unknown) => apiRequestMock(path, method, options),
  }
})

const mockCoursesList = [
  { id: 'c-1', name: 'Cơ sở dữ liệu', course_code: 'CSDL101' },
  { id: 'c-2', name: 'Trí tuệ nhân tạo', course_code: 'AI102' },
]

vi.mock('@/composables/useCourses', () => ({
  invalidateCourses: vi.fn<() => void>(),
  useCourses: () => ({
    courses: ref(mockCoursesList),
    courseName: (id?: string | null) => (id === 'c-1' ? 'Cơ sở dữ liệu' : id === 'c-2' ? 'Trí tuệ nhân tạo' : ''),
    run: vi.fn<() => Promise<unknown>>(),
  }),
}))

function makeRouter() {
  return createRouter({
    history: createMemoryHistory(),
    routes: [
      { path: '/', component: { template: '<div />' } },
      { path: '/dashboard', component: DashboardView },
      { path: '/assignments', component: AssignmentsView },
      { path: '/exams', component: ExamsView },
      { path: '/courses', component: { template: '<div />' } },
      { path: '/documents', component: { template: '<div />' } },
      { path: '/chat', component: { template: '<div />' } },
      { path: '/questions', component: { template: '<div />' } },
    ],
  })
}

describe('Frontend Audit & Refactoring Features', () => {
  beforeEach(() => {
    setActivePinia(createPinia())
    apiRequestMock.mockReset()
  })

  it('AssignmentsView respects route.query.course on mount', async () => {
    apiRequestMock.mockImplementation(async (path: string, method: string) => {
      if (path === '/api/v1/assignments' && method === 'get') {
        return {
          success: true,
          data: {
            items: [
              {
                id: 'a-1',
                course_id: 'c-1',
                title: 'Bài tập 1 CSDL',
                priority: 'high',
                status: 'pending',
                due_at: '2026-11-20T00:00:00Z',
                created_at: '2026-11-01T00:00:00Z',
                updated_at: '2026-11-01T00:00:00Z',
              },
              {
                id: 'a-2',
                course_id: 'c-2',
                title: 'Bài tập 2 AI',
                priority: 'medium',
                status: 'pending',
                due_at: '2026-11-25T00:00:00Z',
                created_at: '2026-11-01T00:00:00Z',
                updated_at: '2026-11-01T00:00:00Z',
              },
            ],
            total: 2,
          },
        }
      }
      return { success: true, data: {} }
    })

    const router = makeRouter()
    await router.push('/assignments?course=c-1')
    await router.isReady()

    const wrapper = mount(AssignmentsView, { global: { plugins: [router] } })
    await flushPromises()

    expect(wrapper.text()).toContain('Bài tập 1 CSDL')
    expect(wrapper.text()).not.toContain('Bài tập 2 AI')
  })

  it('ExamsView filters by search and course query param', async () => {
    apiRequestMock.mockImplementation(async (path: string, method: string) => {
      if (path === '/api/v1/exams' && method === 'get') {
        return {
          success: true,
          data: {
            items: [
              {
                id: 'e-1',
                course_id: 'c-1',
                title: 'Thi cuối kỳ CSDL',
                exam_at: '2026-12-10T08:00:00Z',
                duration_minutes: 90,
                location: 'Phòng A101',
                created_at: '2026-11-01T00:00:00Z',
                updated_at: '2026-11-01T00:00:00Z',
              },
              {
                id: 'e-2',
                course_id: 'c-2',
                title: 'Thi giữa kỳ AI',
                exam_at: '2026-12-15T08:00:00Z',
                duration_minutes: 60,
                location: 'Phòng B202',
                created_at: '2026-11-01T00:00:00Z',
                updated_at: '2026-11-01T00:00:00Z',
              },
            ],
            total: 2,
          },
        }
      }
      return { success: true, data: {} }
    })

    const router = makeRouter()
    await router.push('/exams?course=c-2')
    await router.isReady()

    const wrapper = mount(ExamsView, { global: { plugins: [router] } })
    await flushPromises()

    expect(wrapper.text()).toContain('Thi giữa kỳ AI')
    expect(wrapper.text()).not.toContain('Thi cuối kỳ CSDL')
  })

  it('CourseDetailModal fetches specific course progress and displays metrics', async () => {
    apiRequestMock.mockImplementation(async (path: string, method: string) => {
      if (path === '/api/v1/progress/courses/{course_id}' && method === 'get') {
        return {
          success: true,
          data: {
            course_id: 'c-1',
            course_name: 'Cơ sở dữ liệu',
            course_code: 'CSDL101',
            assignments_total: 4,
            assignments_completed: 3,
            study_items_total: 8,
            study_items_completed: 6,
            progress_percent: 75,
            risk_status: 'on_track',
            last_calculated_at: '2026-11-05T08:00:00Z',
          },
        }
      }
      return { success: true, data: {} }
    })

    const router = makeRouter()
    const wrapper = mount(CourseDetailModal, {
      global: { plugins: [router] },
      props: {
        course: {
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
        schedule: {
          id: 's-1',
          course_id: 'c-1',
          day_of_week: 0,
          start_time: '07:30:00',
          end_time: '09:30:00',
          location: 'Phòng B102',
          start_date: '2026-09-01',
          end_date: '2026-12-31',
          created_at: '2026-01-01T00:00:00Z',
          updated_at: '2026-01-01T00:00:00Z',
        },
      },
    })
    await flushPromises()

    expect(wrapper.text()).toContain('Cơ sở dữ liệu')
    expect(wrapper.text()).toContain('Phòng B102')
    expect(wrapper.text()).toContain('3 / 4')
    expect(wrapper.text()).toContain('6 / 8')
    expect(wrapper.text()).toContain('75% hoàn thành')
  })

  it('CalendarModals allows resetting session status back to scheduled', async () => {
    const wrapper = mount(CalendarModals, {
      props: {
        selected: {
          id: 'session-1',
          event_type: 'class_session',
          title: 'Buổi học Cơ sở dữ liệu',
          start_time: '2026-11-09T07:30:00Z',
          end_time: '2026-11-09T09:30:00Z',
          status: 'completed',
        },
        formOpen: false,
        saving: false,
        courses: [],
      },
    })

    expect(wrapper.text()).toContain('Đã hoàn thành')
    const resetBtn = wrapper.findAll('button').find((btn) => btn.text().includes('Đặt lại: Chưa học'))
    expect(resetBtn).toBeDefined()
    await resetBtn?.trigger('click')

    expect(wrapper.emitted('setSessionStatus')?.[0]).toEqual(['scheduled'])
  })

  it('AppLayout shows search input on dashboard and hides it on other pages, includes Cài đặt in avatar popup', async () => {
    apiRequestMock.mockResolvedValue({ success: true, data: { unread_count: 0 } })
    const router = createRouter({
      history: createMemoryHistory(),
      routes: [
        { path: '/dashboard', component: { template: '<div>Home</div>' } },
        { path: '/courses', component: { template: '<div>Courses</div>' } },
        { path: '/settings/security', component: { template: '<div>Security</div>' } },
      ],
    })
    await router.push('/dashboard')
    await router.isReady()

    const wrapper = mount(AppLayout, { global: { plugins: [router] } })
    await flushPromises()

    // On dashboard, header search is present
    expect(wrapper.find('form[role="search"]').exists()).toBe(true)

    // Open avatar menu
    const avatarBtn = wrapper.find('button[aria-label="Menu tài khoản"]')
    await avatarBtn.trigger('click')
    expect(wrapper.text()).toContain('Cài đặt')
    expect(wrapper.text()).toContain('Hồ sơ cá nhân')

    // Navigate to /courses
    await router.push('/courses')
    await flushPromises()
    // On courses page, header search is hidden
    expect(wrapper.find('form[role="search"]').exists()).toBe(false)
  })

  it('DashboardView renders full learning stream without Hồ sơ của bạn or Thu gọn hồ sơ button', async () => {
    apiRequestMock.mockImplementation(async (path: string) => {
      if (path === '/api/v1/progress/dashboard') {
        return {
          success: true,
          data: {
            overall_progress_percent: 65,
            total_courses: 2,
            courses: [
              {
                course_id: 'c-1',
                course_name: 'Cơ sở dữ liệu',
                progress_percent: 70,
                assignments_completed: 4,
                assignments_total: 6,
              },
            ],
          },
        }
      }
      if (path === '/api/v1/assignments') return { success: true, data: { items: [], total: 0 } }
      if (path === '/api/v1/calendar') return { success: true, data: { events: [] } }
      if (path === '/api/v1/documents') return { success: true, data: { items: [], total: 0 } }
      if (path === '/api/v1/subscriptions/current') return { success: true, data: { plan_name: 'Pro' } }
      if (path === '/api/v1/courses') return { success: true, data: { items: mockCoursesList } }
      return { success: true, data: {} }
    })

    const router = makeRouter()
    await router.push('/dashboard')
    await router.isReady()

    const wrapper = mount(DashboardView, { global: { plugins: [router] } })
    await flushPromises()

    expect(wrapper.text()).not.toContain('HỒ SƠ CỦA BẠN')
    expect(wrapper.text()).not.toContain('Thu gọn hồ sơ')
    expect(wrapper.text()).toContain('MỤC TIÊU HỌC TẬP HÔM NAY')
    expect(wrapper.text()).toContain('Tiến độ môn học')
  })
})
