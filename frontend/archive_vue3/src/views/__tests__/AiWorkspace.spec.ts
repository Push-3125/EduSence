import { flushPromises, mount } from '@vue/test-utils'
import { createPinia, setActivePinia } from 'pinia'
import { beforeEach, describe, expect, it, vi } from 'vitest'
import { createMemoryHistory, createRouter } from 'vue-router'

import { ApiError, apiRequest } from '@/api/client'
import ChatView from '../ChatView.vue'
import PracticeView from '../PracticeView.vue'
import SummariesView from '../SummariesView.vue'

vi.mock('@/api/client', async (importOriginal) => ({
  ...(await importOriginal<typeof import('@/api/client')>()),
  apiRequest: vi.fn<() => Promise<unknown>>(),
}))

const request = vi.mocked(apiRequest)

function makeRouter(initialPath = '/chat') {
  const router = createRouter({
    history: createMemoryHistory(),
    routes: [
      { path: '/chat', name: 'chat', component: ChatView },
      { path: '/summaries', name: 'summaries', component: SummariesView },
      { path: '/practice/:attemptId', name: 'practice', component: PracticeView },
      { path: '/questions', name: 'questions', component: { template: '<div />' } },
      { path: '/documents', name: 'documents', component: { template: '<div />' } },
    ],
  })
  void router.push(initialPath)
  return router
}

beforeEach(() => {
  request.mockReset()
  setActivePinia(createPinia())
})

describe('ChatView (M1 & M2 fixes)', () => {
  it('treats 404 when sending a message as a deleted conversation and renders backend disclaimer', async () => {
    request.mockImplementation(async (path, method) => {
      if (path === '/api/v1/chat/conversations' && method === 'get') {
        return { data: { items: [], total: 0, skip: 0, limit: 50 } }
      }
      if (path === '/api/v1/documents' && method === 'get') {
        return { data: { items: [], total: 0, skip: 0, limit: 100 } }
      }
      if (path === '/api/v1/chat/conversations' && method === 'post') {
        return {
          data: {
            id: 'conv-1',
            user_id: 'u-1',
            title: 'Test',
            created_at: '2026-11-03T00:00:00Z',
            updated_at: '2026-11-03T00:00:00Z',
          },
        }
      }
      if (path === '/api/v1/chat/conversations/{conversation_id}/messages' && method === 'post') {
        throw new ApiError(404, 'HTTP_404', 'Conversation not found.')
      }
      return { data: {} }
    })

    const router = makeRouter('/chat')
    await router.isReady()
    const wrapper = mount(ChatView, { global: { plugins: [router] } })
    await flushPromises()

    await wrapper.find('#chat-input').setValue('Xin chào AI')
    await wrapper.find('form').trigger('submit')
    await flushPromises()

    expect(wrapper.text()).toContain('Cuộc trò chuyện này không còn tồn tại')
    expect(wrapper.text()).not.toContain('Không tìm thấy thông tin trong phạm vi tài liệu')
  })

  it('displays the backend disclaimer and retrieval refusal widen-scope action on 200', async () => {
    request.mockImplementation(async (path, method) => {
      if (path === '/api/v1/chat/conversations' && method === 'get') {
        return { data: { items: [], total: 0, skip: 0, limit: 50 } }
      }
      if (path === '/api/v1/documents' && method === 'get') {
        return {
          data: {
            items: [
              {
                id: 'doc-1',
                user_id: 'u-1',
                title: 'Giáo trình Giải tích',
                original_file_name: 'gt.pdf',
                storage_object_key: 'k',
                file_type: 'application/pdf',
                file_size_bytes: 1024,
                status: 'embedded',
                created_at: '2026-11-03T00:00:00Z',
                updated_at: '2026-11-03T00:00:00Z',
              },
            ],
            total: 1,
            skip: 0,
            limit: 100,
          },
        }
      }
      if (path === '/api/v1/chat/conversations' && method === 'post') {
        return {
          data: {
            id: 'conv-2',
            user_id: 'u-1',
            title: 'Test',
            created_at: '2026-11-03T00:00:00Z',
            updated_at: '2026-11-03T00:00:00Z',
          },
        }
      }
      if (path === '/api/v1/chat/conversations/{conversation_id}/messages' && method === 'post') {
        return {
          data: {
            disclaimer: 'Lưu ý: Câu trả lời do AI tổng hợp.',
            is_ai_generated: true,
            message: {
              id: 'msg-1',
              conversation_id: 'conv-2',
              role: 'assistant',
              content: 'Không tìm thấy đoạn văn phù hợp.',
              model_name: 'edusense-rag-retrieval',
              created_at: '2026-11-03T00:00:00Z',
            },
          },
        }
      }
      return { data: {} }
    })

    const router = makeRouter('/chat?document=doc-1')
    await router.isReady()
    const wrapper = mount(ChatView, { global: { plugins: [router] } })
    await flushPromises()

    await wrapper.find('#chat-input').setValue('Định lý Cauchy là gì?')
    await wrapper.find('form').trigger('submit')
    await flushPromises()

    expect(wrapper.text()).toContain('Lưu ý: Câu trả lời do AI tổng hợp.')
    expect(wrapper.text()).toContain('Mở rộng phạm vi')
  })
})

describe('PracticeView (M7 rubric breakdown)', () => {
  it('renders rubric_breakdown criteria for graded subjective answers', async () => {
    request.mockImplementation(async (path) => {
      if (path === '/api/v1/practice/attempts/{attempt_id}') {
        return {
          data: {
            id: 'att-1',
            user_id: 'u-1',
            bank_id: 'bank-1',
            bank_name: 'Đề tự luận',
            status: 'completed',
            total_score: 8,
            max_score: 10,
            started_at: '2026-11-03T00:00:00Z',
            results: [
              {
                id: 'res-1',
                attempt_id: 'att-1',
                question_id: 'q-1',
                question_content: 'Phân tích độ phức tạp thuật toán QuickSort',
                answer_text: 'Trung bình O(n log n)',
                score: 8,
                max_score: 10,
                feedback: 'Nêu đúng độ phức tạp trung bình.',
                rubric_breakdown: [
                  {
                    criterion_name: 'Trường hợp trung bình',
                    awarded_points: 5,
                    max_points: 5,
                    comment: 'Chính xác.',
                  },
                  {
                    criterion_name: 'Trường hợp xấu nhất',
                    awarded_points: 3,
                    max_points: 5,
                    comment: 'Chưa giải thích khi mảng đã sắp xếp.',
                  },
                ],
              },
            ],
          },
        }
      }
      if (path === '/api/v1/question-banks/{bank_id}') {
        return {
          data: {
            id: 'bank-1',
            user_id: 'u-1',
            name: 'Đề tự luận',
            created_at: '2026-11-03T00:00:00Z',
            updated_at: '2026-11-03T00:00:00Z',
            questions: [
              {
                id: 'q-1',
                question_bank_id: 'bank-1',
                question_type: 'essay',
                content: 'Phân tích độ phức tạp thuật toán QuickSort',
                created_at: '2026-11-03T00:00:00Z',
                updated_at: '2026-11-03T00:00:00Z',
              },
            ],
          },
        }
      }
      return { data: {} }
    })

    const router = makeRouter('/practice/att-1')
    await router.isReady()
    const wrapper = mount(PracticeView, { global: { plugins: [router] } })
    await flushPromises()

    expect(wrapper.text()).toContain('Chi tiết chấm theo tiêu chí (Rubric)')
    expect(wrapper.text()).toContain('Trường hợp trung bình')
    expect(wrapper.text()).toContain('5/5 điểm')
    expect(wrapper.text()).toContain('Chưa giải thích khi mảng đã sắp xếp.')
  })
})

describe('SummariesView (M4 result_payload.summary_id)', () => {
  it('selects the exact summary_id returned by the completed background job', async () => {
    request.mockImplementation(async (path, method) => {
      if (path === '/api/v1/courses') {
        return { data: { items: [], total: 0, skip: 0, limit: 100 } }
      }
      if (path === '/api/v1/documents') {
        return {
          data: {
            items: [
              {
                id: 'doc-1',
                user_id: 'u-1',
                title: 'Tài liệu A',
                original_file_name: 'a.pdf',
                storage_object_key: 'k',
                file_type: 'application/pdf',
                file_size_bytes: 2048,
                status: 'embedded',
                created_at: '2026-11-03T00:00:00Z',
                updated_at: '2026-11-03T00:00:00Z',
              },
            ],
            total: 1,
            skip: 0,
            limit: 100,
          },
        }
      }
      if (path === '/api/v1/documents/{document_id}/summaries' && method === 'get') {
        return {
          data: [
            {
              id: 'sum-old',
              document_id: 'doc-1',
              user_id: 'u-1',
              summary_type: 'brief',
              content: 'Nội dung cũ',
              created_at: '2026-11-03T01:00:00Z',
              updated_at: '2026-11-03T01:00:00Z',
            },
            {
              id: 'sum-target',
              document_id: 'doc-1',
              user_id: 'u-1',
              summary_type: 'detailed',
              content: 'Nội dung mới vừa tạo từ job',
              created_at: '2026-11-03T00:00:00Z',
              updated_at: '2026-11-03T00:00:00Z',
            },
          ],
        }
      }
      if (path === '/api/v1/documents/{document_id}/summaries' && method === 'post') {
        return {
          data: {
            id: 'job-99',
            status: 'queued',
            progress_percent: 10,
          },
        }
      }
      if (path === '/api/v1/jobs/{job_id}') {
        return {
          data: {
            id: 'job-99',
            status: 'completed',
            progress_percent: 100,
            result_payload: { summary_id: 'sum-target' },
          },
        }
      }
      return { data: {} }
    })

    const router = makeRouter('/summaries')
    await router.isReady()
    const wrapper = mount(SummariesView, { global: { plugins: [router] } })
    await flushPromises()

    await wrapper.find('form').trigger('submit')
    await flushPromises()

    expect(wrapper.text()).toContain('Nội dung mới vừa tạo từ job')
  })
})
