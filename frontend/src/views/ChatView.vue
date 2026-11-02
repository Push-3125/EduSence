<script setup lang="ts">
import { computed, nextTick, onMounted, ref } from 'vue'
import { useRoute } from 'vue-router'

import { ApiError, apiRequest } from '@/api/client'
import type { Schemas } from '@/api/schema'
import AppIcon from '@/components/common/AppIcon.vue'
import AsyncState from '@/components/common/AsyncState.vue'
import ConfirmDialog from '@/components/common/ConfirmDialog.vue'
import ModalDialog from '@/components/common/ModalDialog.vue'
import { useAsync } from '@/composables/useAsync'
import { useConfirmAction } from '@/composables/useConfirmAction'
import { useToast } from '@/composables/useToast'
import { downloadText } from '@/utils/download'
import { errorMessage, formatRelative, formatTime } from '@/utils/format'

type Message = Schemas['MessageData']

const SUGGESTIONS = [
  { icon: 'chat', text: 'Tóm tắt các ý chính trong tài liệu này' },
  { icon: 'quiz', text: 'Gợi ý các câu hỏi ôn tập từ tài liệu' },
  { icon: 'school', text: 'Giải thích khái niệm quan trọng nhất kèm ví dụ' },
]

const route = useRoute()
const toast = useToast()

const courseId = typeof route.query.course === 'string' ? route.query.course : null

const { data: conversationList, loading, error, run } = useAsync(async () => {
  const response = await apiRequest('/api/v1/chat/conversations', 'get', {
    query: { limit: 50, course_id: courseId },
  })
  return response.data.items
})

const documentsState = useAsync(async () => {
  const response = await apiRequest('/api/v1/documents', 'get', { query: { status: 'embedded', limit: 100 } })
  return response.data.items
})
const documents = computed(() => documentsState.data.value ?? [])
const scope = ref<string[]>(typeof route.query.document === 'string' ? [route.query.document] : [])
const scopeOpen = ref(false)
const scopeLabel = computed(() => (scope.value.length ? `${scope.value.length} tài liệu đã chọn` : 'Tất cả tài liệu'))
const scopedDocuments = computed(() => (scope.value.length ? documents.value.filter((doc) => scope.value.includes(doc.id)) : documents.value))
const scopeChip = computed(() => {
  const names = scopedDocuments.value.map((doc) => doc.title)
  if (!scope.value.length) return 'Tất cả tài liệu'
  return names.length > 2 ? `${names.slice(0, 2).join(' & ')} +${names.length - 2}` : names.join(' & ')
})

const activeId = ref<string | null>(null)
const activeTitle = computed(() => conversationList.value?.find((item) => item.id === activeId.value)?.title ?? 'Cuộc trò chuyện')
const messages = ref<Message[]>([])
const messagesLoading = ref(false)
const messagesError = ref('')

const draft = ref(typeof route.query.ask === 'string' ? route.query.ask : '')
const sending = ref(false)
const sendError = ref('')
const failedDraft = ref('')
const notFound = ref(false)
const composer = ref<HTMLElement | null>(null)

async function scrollToEnd(): Promise<void> {
  await nextTick()
  composer.value?.scrollIntoView?.({ block: 'nearest' })
}

async function selectConversation(id: string): Promise<void> {
  activeId.value = id
  messagesLoading.value = true
  messagesError.value = ''
  sendError.value = ''
  try {
    const { data } = await apiRequest('/api/v1/chat/conversations/{conversation_id}', 'get', {
      path: { conversation_id: id },
    })
    messages.value = data.messages
    await scrollToEnd()
  } catch (caught) {
    messagesError.value = errorMessage(caught)
  } finally {
    messagesLoading.value = false
  }
}

function newConversation(): void {
  activeId.value = null
  messages.value = []
  sendError.value = ''
}

async function send(text = draft.value): Promise<void> {
  const content = text.trim()
  if (!content || sending.value) return
  sending.value = true
  sendError.value = ''
  notFound.value = false
  draft.value = ''

  const optimistic: Message = {
    id: `local-${Date.now()}`,
    conversation_id: activeId.value ?? '',
    role: 'user',
    content,
    created_at: new Date().toISOString(),
  }
  messages.value.push(optimistic)
  await scrollToEnd()

  try {
    if (!activeId.value) {
      const { data } = await apiRequest('/api/v1/chat/conversations', 'post', {
        body: { title: content.slice(0, 80), course_id: courseId },
      })
      activeId.value = data.id
      await run()
    }
    const { data } = await apiRequest('/api/v1/chat/conversations/{conversation_id}/messages', 'post', {
      path: { conversation_id: activeId.value },
      body: { content, document_ids: scope.value.length ? scope.value : null },
    })
    messages.value.push(data.message)
    await scrollToEnd()
  } catch (caught) {
    messages.value = messages.value.filter((message) => message.id !== optimistic.id)
    failedDraft.value = content
    draft.value = content
    notFound.value = caught instanceof ApiError && caught.status === 404
    sendError.value = errorMessage(caught)
  } finally {
    sending.value = false
  }
}

function widenScope(): void {
  scope.value = []
  void send(failedDraft.value)
}

function onKeydown(event: KeyboardEvent): void {
  if (event.key === 'Enter' && !event.shiftKey && !event.isComposing) {
    event.preventDefault()
    void send()
  }
}

async function copyMessage(content: string): Promise<void> {
  try {
    await navigator.clipboard.writeText(content)
    toast.success('Đã sao chép câu trả lời.')
  } catch (caught) {
    toast.error(caught)
  }
}

function exportNotes(): void {
  const lines = messages.value.map((message) => `${message.role === 'user' ? 'Bạn' : 'EduSense AI'}:\n${message.content}`)
  downloadText(`ghi-chu-${activeTitle.value}.txt`, lines.join('\n\n'))
}

const renaming = ref<{ id: string; title: string } | null>(null)

async function saveTitle(): Promise<void> {
  if (!renaming.value) return
  try {
    await apiRequest('/api/v1/chat/conversations/{conversation_id}', 'patch', {
      path: { conversation_id: renaming.value.id },
      body: { title: renaming.value.title },
    })
    renaming.value = null
    await run()
  } catch (caught) {
    toast.error(caught)
  }
}

const { target: deletingId, busy: deleteBusy, confirm: confirmDelete } = useConfirmAction<string>({
  action: async (id) => {
    await apiRequest('/api/v1/chat/conversations/{conversation_id}', 'delete', { path: { conversation_id: id } })
    if (activeId.value === id) newConversation()
  },
  after: run,
})

onMounted(() => {
  void run()
  void documentsState.run()
})
</script>

<template>
  <header class="mb-4 flex flex-wrap items-center justify-between gap-4">
    <div class="flex min-w-0 items-center gap-4">
      <span class="flex size-12 shrink-0 items-center justify-center rounded-field bg-primary-tint text-primary"><AppIcon name="smart_toy" /></span>
      <div class="min-w-0">
        <h1 class="text-2xl font-bold">Trợ lý Học tập AI</h1>
        <p class="text-sm text-ink-2">Hỏi đáp thông minh đối chiếu giáo trình đại học</p>
      </div>
    </div>
    <button type="button" class="btn bg-card text-ink shadow-card hover:bg-muted" @click="newConversation"><AppIcon name="add" :size="18" />Cuộc trò chuyện mới</button>
  </header>

  <section class="card mb-5 flex flex-wrap items-center gap-3 !py-3" aria-label="Phạm vi hỏi đáp">
    <button type="button" class="btn btn-soft" @click="scopeOpen = true">
      <AppIcon name="tune" :size="18" />
      Phạm vi học: {{ scopeLabel }}
      <AppIcon name="arrow_drop_down" :size="18" />
    </button>
    <p class="flex items-center gap-2 text-sm text-ink-2"><span class="size-2 rounded-full bg-primary" />Đang liên kết <strong class="font-semibold text-ink">{{ scopedDocuments.length }} tài liệu học phần</strong></p>
    <div class="ml-auto flex flex-wrap gap-2">
      <button type="button" class="btn btn-muted !min-h-9 !text-xs" :disabled="!messages.length" @click="exportNotes"><AppIcon name="download" :size="16" />Xuất ghi chú</button>
      <RouterLink to="/questions" class="btn btn-soft !min-h-9 !text-xs"><AppIcon name="quiz" :size="16" />Câu hỏi ôn tập</RouterLink>
    </div>
  </section>

  <div class="grid items-start gap-5 lg:grid-cols-[minmax(0,1fr)_300px]">
    <div class="min-w-0" aria-label="Cuộc trò chuyện">
      <div class="space-y-4" aria-live="polite">
        <AsyncState :loading="messagesLoading" :error="messagesError || null" @retry="activeId && selectConversation(activeId)">
          <div v-if="!messages.length" class="card flex flex-col items-center justify-center py-12 text-center">
            <span class="flex size-14 items-center justify-center rounded-full bg-primary text-on-primary"><AppIcon name="auto_awesome" :size="28" fill /></span>
            <p class="mt-3 text-lg font-semibold">Bạn muốn hỏi gì hôm nay?</p>
            <p class="mt-1 max-w-md text-sm text-ink-2">Chọn phạm vi tài liệu để câu trả lời bám sát giáo trình của bạn.</p>
          </div>
          <div class="space-y-4">
            <template v-for="message in messages" :key="message.id">
              <div v-if="message.role === 'user'" class="ml-auto w-fit max-w-[85%] rounded-3xl rounded-tr-lg bg-inverse px-5 py-4 text-sm text-on-inverse">
                <p class="whitespace-pre-wrap">{{ message.content }}</p>
                <p class="mt-1 text-right text-xs opacity-70">{{ formatTime(message.created_at) }}</p>
              </div>
              <div v-else class="flex gap-3">
                <span class="flex size-9 shrink-0 items-center justify-center rounded-full bg-primary text-on-primary shadow-cta"><AppIcon name="auto_awesome" :size="18" fill /></span>
                <article class="card min-w-0 flex-1 !p-5">
                  <div class="mb-3 flex flex-wrap items-center gap-2 border-b border-line pb-3">
                    <p class="font-semibold text-primary">EduSense AI</p>
                    <span class="chip chip-muted">{{ scope.length ? `Đối chiếu ${scope.length} tài liệu` : 'Trên tất cả tài liệu' }}</span>
                    <button type="button" class="btn-icon ml-auto !size-8" aria-label="Sao chép câu trả lời" @click="copyMessage(message.content)"><AppIcon name="content_copy" :size="18" /></button>
                  </div>
                  <p class="text-sm whitespace-pre-wrap">{{ message.content }}</p>
                </article>
              </div>
            </template>
          </div>
        </AsyncState>

        <div v-if="sending" class="card flex items-center gap-3 !p-4 text-sm" role="status">
          <span class="flex size-10 items-center justify-center rounded-full bg-primary-soft text-primary"><AppIcon name="sync" class="animate-spin" /></span>
          <div>
            <p class="font-medium">Trợ lý AI đang đọc tài liệu và trích xuất thông tin...</p>
            <p class="text-xs text-ink-2">Đang quét trong phạm vi: {{ scopeChip }}</p>
          </div>
        </div>

        <div v-if="sendError && notFound" class="flex flex-wrap items-center gap-3 rounded-card border border-line bg-muted p-4 text-sm" role="alert">
          <span class="flex size-10 items-center justify-center rounded-full bg-primary-soft text-primary"><AppIcon name="search_off" /></span>
          <div class="min-w-0 flex-1 basis-56">
            <p class="font-semibold">Không tìm thấy thông tin trong phạm vi tài liệu bạn đã tải lên</p>
            <p class="text-xs text-ink-2">Bạn có muốn mở rộng phạm vi tìm kiếm sang toàn bộ giáo trình?</p>
          </div>
          <button type="button" class="btn btn-soft !min-h-9" @click="widenScope">Mở rộng phạm vi</button>
        </div>
        <div v-else-if="sendError" class="flex flex-wrap items-center gap-3 rounded-card bg-danger-soft/60 p-4 text-sm text-danger" role="alert">
          <span class="flex size-10 items-center justify-center rounded-full bg-danger-soft"><AppIcon name="cloud_off" /></span>
          <div class="min-w-0 flex-1 basis-56">
            <p class="font-semibold">Không thể xử lý câu hỏi</p>
            <p class="text-xs">{{ sendError }}</p>
          </div>
          <button type="button" class="btn btn-soft !min-h-9" @click="send(failedDraft)"><AppIcon name="refresh" :size="16" />Thử lại ngay</button>
        </div>
      </div>
    </div>

    <aside class="space-y-5" aria-label="Thông tin bổ sung">
      <section class="card !p-5" aria-labelledby="citation-title">
        <div class="flex items-center gap-3 border-b border-line pb-3">
          <span class="flex size-9 items-center justify-center rounded-full bg-primary-soft text-primary"><AppIcon name="plagiarism" :size="20" /></span>
          <h2 id="citation-title" class="font-semibold">Trích dẫn đối chiếu</h2>
        </div>
        <p class="mt-3 border-l-4 border-primary-tint pl-3 text-xs text-ink-2">Đoạn văn gốc và số trang chưa khả dụng vì máy chủ chưa trả dữ liệu trích dẫn. Hãy đối chiếu với tài liệu bên dưới.</p>
        <p class="mt-4 mb-2 text-xs font-medium tracking-wide text-ink-2 uppercase">Tài liệu trong phạm vi</p>
        <p v-if="!scopedDocuments.length" class="text-sm text-ink-2">
          Chưa có tài liệu sẵn sàng.
          <RouterLink to="/documents" class="font-medium text-primary-strong hover:underline">Tải lên</RouterLink>
        </p>
        <ul class="max-h-48 space-y-1.5 overflow-y-auto">
          <li v-for="doc in scopedDocuments" :key="doc.id" class="flex items-center gap-2 rounded-lg bg-muted p-2 text-xs">
            <AppIcon name="description" :size="16" class="text-primary" />
            <span class="truncate font-medium">{{ doc.title }}</span>
          </li>
        </ul>
      </section>

      <section class="card !p-5" aria-labelledby="history-title">
        <h2 id="history-title" class="mb-3 font-semibold">Lịch sử trò chuyện</h2>
        <AsyncState :loading="loading" :error="error" :empty="!conversationList?.length" empty-icon="forum" empty-title="Chưa có cuộc trò chuyện" :rows="3" @retry="run">
          <ul class="max-h-72 space-y-1 overflow-y-auto">
            <li v-for="item in conversationList" :key="item.id" class="flex items-center rounded-field" :class="activeId === item.id ? 'bg-primary-soft' : 'hover:bg-muted'">
              <button type="button" class="min-w-0 flex-1 cursor-pointer p-2 text-left" :aria-current="activeId === item.id" @click="selectConversation(item.id)">
                <span class="block truncate text-sm font-medium">{{ item.title || 'Cuộc trò chuyện' }}</span>
                <span class="text-xs text-ink-2">{{ formatRelative(item.updated_at) }}</span>
              </button>
              <button type="button" class="btn-icon !size-8" aria-label="Đổi tên cuộc trò chuyện" @click="renaming = { id: item.id, title: item.title ?? '' }"><AppIcon name="edit" :size="16" /></button>
              <button type="button" class="btn-icon !size-8" aria-label="Xóa cuộc trò chuyện" @click="deletingId = item.id"><AppIcon name="delete" :size="16" /></button>
            </li>
          </ul>
        </AsyncState>
      </section>
    </aside>
  </div>

  <section class="mt-6" aria-labelledby="suggest-title">
    <h2 id="suggest-title" class="mb-2 flex items-center gap-1 text-xs font-medium tracking-wide text-ink-2 uppercase"><AppIcon name="lightbulb" :size="16" class="text-primary" />Gợi ý câu hỏi tiếp theo cho buổi học</h2>
    <div class="flex flex-wrap gap-2">
      <button v-for="suggestion in SUGGESTIONS" :key="suggestion.text" type="button" class="btn !min-h-9 border border-line bg-card !whitespace-normal text-ink-2 hover:bg-muted" :disabled="sending" @click="send(suggestion.text)">
        <AppIcon :name="suggestion.icon" :size="16" />{{ suggestion.text }}
      </button>
    </div>
  </section>

  <section ref="composer" class="card sticky bottom-3 z-10 mt-5 !p-4">
    <div class="mb-2 flex flex-wrap items-center justify-between gap-2 text-xs text-ink-2">
      <p class="flex min-w-0 items-center gap-2">
        Đang hỏi trên:
        <span class="chip max-w-72 truncate py-1"><AppIcon name="folder" :size="14" /><span class="truncate">{{ scopeChip }}</span></span>
      </p>
      <button type="button" class="inline-flex cursor-pointer items-center gap-1 hover:text-ink" @click="scopeOpen = true"><AppIcon name="tune" :size="16" />Đổi phạm vi</button>
    </div>
    <form @submit.prevent="send()">
      <div class="flex items-center gap-2 rounded-field border border-line bg-muted p-2">
        <label class="sr-only" for="chat-input">Câu hỏi của bạn</label>
        <textarea
          id="chat-input"
          v-model="draft"
          class="max-h-32 min-h-10 flex-1 resize-none bg-transparent px-2 py-2 text-sm outline-none placeholder:text-ink-3"
          rows="1"
          placeholder="Đặt câu hỏi về bài giảng, giáo trình hoặc yêu cầu tóm tắt..."
          @keydown="onKeydown"
        />
        <button type="submit" class="flex size-10 shrink-0 cursor-pointer items-center justify-center rounded-full bg-primary text-on-primary disabled:cursor-not-allowed disabled:opacity-50" aria-label="Gửi câu hỏi" :disabled="sending || !draft.trim()">
          <AppIcon name="arrow_upward" />
        </button>
      </div>
      <p class="mt-2 flex flex-wrap justify-between gap-2 text-xs text-ink-2">
        <span class="flex items-center gap-1"><AppIcon name="verified" :size="14" class="text-primary" />AI có thể sai. Kiểm tra lại thông tin quan trọng trước kỳ thi.</span>
        <span>Nhấn Enter để gửi • Shift+Enter để xuống dòng</span>
      </p>
    </form>
  </section>

  <ModalDialog :open="scopeOpen" title="Chọn phạm vi tài liệu" @close="scopeOpen = false">
    <p v-if="!documents.length" class="text-sm text-ink-2">Chưa có tài liệu nào sẵn sàng cho AI.</p>
    <ul class="max-h-80 space-y-2 overflow-y-auto">
      <li v-for="doc in documents" :key="doc.id">
        <label class="flex cursor-pointer items-center gap-3 rounded-field bg-muted p-3 text-sm">
          <input v-model="scope" type="checkbox" :value="doc.id" class="size-4 accent-primary" />
          <span class="min-w-0 truncate">{{ doc.title }}</span>
        </label>
      </li>
    </ul>
    <p class="mt-3 text-xs text-ink-2">Không chọn gì để hỏi trên toàn bộ tài liệu của bạn.</p>
    <div class="mt-4 flex justify-end gap-3">
      <button type="button" class="btn btn-muted" @click="scope = []">Bỏ chọn</button>
      <button type="button" class="btn btn-primary" @click="scopeOpen = false">Xong</button>
    </div>
  </ModalDialog>

  <ModalDialog :open="Boolean(renaming)" title="Đổi tên cuộc trò chuyện" @close="renaming = null">
    <form v-if="renaming" class="space-y-4" @submit.prevent="saveTitle">
      <div>
        <label class="field-label" for="conversation-title">Tên mới</label>
        <input id="conversation-title" v-model="renaming.title" class="field-input" maxlength="255" required />
      </div>
      <div class="flex justify-end gap-3">
        <button type="button" class="btn btn-muted" @click="renaming = null">Hủy bỏ</button>
        <button type="submit" class="btn btn-primary">Lưu</button>
      </div>
    </form>
  </ModalDialog>

  <ConfirmDialog
    :open="Boolean(deletingId)"
    title="Xóa cuộc trò chuyện"
    message="Xóa cuộc trò chuyện này và toàn bộ tin nhắn? Thao tác này không thể hoàn tác."
    :busy="deleteBusy"
    @close="deletingId = null"
    @confirm="confirmDelete"
  />
</template>
