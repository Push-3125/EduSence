<script setup lang="ts">
import { computed, nextTick, onMounted, ref } from 'vue'
import { useRoute } from 'vue-router'

import { ApiError, apiRequest } from '@/api/client'
import type { Schemas } from '@/api/schema'
import AppIcon from '@/components/common/AppIcon.vue'
import AsyncState from '@/components/common/AsyncState.vue'
import ConfirmDialog from '@/components/common/ConfirmDialog.vue'
import PageHeader from '@/components/common/PageHeader.vue'
import { useAsync } from '@/composables/useAsync'
import { useConfirmAction } from '@/composables/useConfirmAction'
import { useToast } from '@/composables/useToast'
import ChatModals from '@/features/chat/components/ChatModals.vue'
import ChatSidebar from '@/features/chat/components/ChatSidebar.vue'
import { downloadText } from '@/utils/download'
import { errorMessage, formatTime } from '@/utils/format'

type Message = Schemas['MessageData']

const DEFAULT_DISCLAIMER = 'AI có thể sai. Kiểm tra lại thông tin quan trọng trước kỳ thi.'
const SUGGESTIONS = [
  { icon: 'chat', text: 'Tóm tắt các ý chính trong tài liệu này' },
  { icon: 'quiz', text: 'Gợi ý các câu hỏi ôn tập từ tài liệu' },
  { icon: 'school', text: 'Giải thích khái niệm quan trọng nhất kèm ví dụ' },
]

const route = useRoute()
const toast = useToast()

const courseId = typeof route.query.course === 'string' ? route.query.course : null

const { data: conversationList, loading, error, run } = useAsync(async (signal) => {
  const response = await apiRequest('/api/v1/chat/conversations', 'get', {
    query: { limit: 50, course_id: courseId },
    signal,
  })
  return response.data.items
})

const documentsState = useAsync(async (signal) => {
  const response = await apiRequest('/api/v1/documents', 'get', {
    query: { status: 'embedded', limit: 100 },
    signal,
  })
  return response.data.items
})
const documents = computed(() => documentsState.data.value ?? [])
const scope = ref<string[]>(typeof route.query.document === 'string' ? [route.query.document] : [])
const scopeOpen = ref(false)
const scopedDocuments = computed(() =>
  scope.value.length ? documents.value.filter((doc) => scope.value.includes(doc.id)) : documents.value,
)
const scopeChip = computed(() => {
  const names = scopedDocuments.value.map((doc) => doc.title)
  if (!scope.value.length) return 'Tất cả tài liệu'
  return names.length > 2 ? `${names.slice(0, 2).join(' & ')} +${names.length - 2}` : names.join(' & ')
})

const activeId = ref<string | null>(null)
const activeTitle = computed(
  () => conversationList.value?.find((item) => item.id === activeId.value)?.title ?? 'Cuộc trò chuyện',
)
const messages = ref<Message[]>([])
const messagesLoading = ref(false)
const messagesError = ref('')

const draft = ref(typeof route.query.ask === 'string' ? route.query.ask : '')
const sending = ref(false)
const sendError = ref('')
const failedDraft = ref('')
const lastUserPrompt = ref('')
const disclaimerText = ref(DEFAULT_DISCLAIMER)
const composer = ref<HTMLElement | null>(null)
const renaming = ref<{ id: string; title: string } | null>(null)

function isRetrievalRefusal(message: Message): boolean {
  return message.role === 'assistant' && message.model_name === 'edusense-rag-retrieval'
}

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
  lastUserPrompt.value = content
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
    if (data.disclaimer) disclaimerText.value = data.disclaimer
    messages.value.push(data.message)
    await scrollToEnd()
  } catch (caught) {
    messages.value = messages.value.filter((message) => message.id !== optimistic.id)
    failedDraft.value = content
    draft.value = content
    // A 404 from the messages endpoint means the conversation record no longer exists.
    if (caught instanceof ApiError && caught.status === 404) {
      activeId.value = null
      void run()
      sendError.value = 'Cuộc trò chuyện này không còn tồn tại. Hãy gửi lại để bắt đầu cuộc trò chuyện mới.'
    } else {
      sendError.value = errorMessage(caught)
    }
  } finally {
    sending.value = false
  }
}

function widenScope(): void {
  scope.value = []
  if (lastUserPrompt.value) void send(lastUserPrompt.value)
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
  const lines = messages.value.map(
    (message) => `${message.role === 'user' ? 'Bạn' : 'EduSense AI'}:\n${message.content}`,
  )
  downloadText(`ghi-chu-${activeTitle.value}.txt`, lines.join('\n\n'))
}

async function saveTitle(title: string): Promise<void> {
  if (!renaming.value) return
  try {
    await apiRequest('/api/v1/chat/conversations/{conversation_id}', 'patch', {
      path: { conversation_id: renaming.value.id },
      body: { title },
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
  <PageHeader
    eyebrow="Hỏi đáp RAG theo học liệu"
    title="Trợ lý Học tập AI"
    description="Hỏi đáp thông minh đối chiếu giáo trình đại học đã lập chỉ mục."
  >
    <template #actions>
      <button type="button" class="btn btn-muted btn-sm" :disabled="!messages.length" @click="exportNotes">
        <AppIcon name="download" :size="16" />Xuất ghi chú
      </button>
      <RouterLink to="/questions" class="btn btn-soft btn-sm"><AppIcon name="quiz" :size="16" />Câu hỏi ôn tập</RouterLink>
      <button type="button" class="btn btn-primary btn-sm" @click="newConversation">
        <AppIcon name="add" :size="16" />Cuộc trò chuyện mới
      </button>
    </template>
  </PageHeader>

  <div class="grid items-start gap-5 lg:grid-cols-[300px_minmax(0,1fr)]">
    <!-- CỘT 1 (NGOÀI CÙNG BÊN TRÁI): LỊCH SỬ HỘI THOẠI & PHẠM VI TÀI LIỆU -->
    <ChatSidebar
      :scoped-documents="scopedDocuments"
      :conversations="conversationList"
      :active-id="activeId"
      :loading="loading"
      :error="error"
      @select="selectConversation"
      @rename="renaming = $event"
      @remove="deletingId = $event"
      @retry="run"
    />

    <!-- CỘT 2: KHUNG TRÒ CHUYỆN & TIN NHẮN STREAMING -->
    <div class="min-w-0" aria-label="Cuộc trò chuyện">
      <div class="space-y-4" aria-live="polite">
        <AsyncState :loading="messagesLoading" :error="messagesError || null" @retry="activeId && selectConversation(activeId)">
          <div v-if="!messages.length" class="card flex flex-col items-center justify-center py-12 text-center">
            <span class="flex size-16 items-center justify-center rounded-2xl bg-primary text-on-primary shadow-[0_4px_0_0_#3A12A8]">
              <AppIcon name="auto_awesome" :size="30" fill />
            </span>
            <p class="mt-4 text-xl font-extrabold text-ink">Bạn muốn hỏi gì hôm nay?</p>
            <p class="mt-1.5 max-w-md text-xs font-medium text-ink-2">
              Chọn phạm vi tài liệu ở thanh nhập bên dưới để câu trả lời bám sát đúng giáo trình của bạn.
            </p>
            <div class="mt-6 flex flex-wrap justify-center gap-2.5">
              <button
                v-for="suggestion in SUGGESTIONS"
                :key="suggestion.text"
                type="button"
                class="btn btn-muted btn-sm"
                :disabled="sending"
                @click="send(suggestion.text)"
              >
                <AppIcon :name="suggestion.icon" :size="15" />{{ suggestion.text }}
              </button>
            </div>
          </div>

          <div v-else class="space-y-4">
            <template v-for="message in messages" :key="message.id">
              <div
                v-if="message.role === 'user'"
                class="ml-auto w-fit max-w-[85%] rounded-[24px] rounded-tr-xs bg-primary px-5 py-3.5 text-sm font-semibold text-on-primary shadow-xs"
              >
                <p class="whitespace-pre-wrap">{{ message.content }}</p>
                <p class="mt-1 text-right text-[11px] font-bold opacity-80 tabular-nums">{{ formatTime(message.created_at) }}</p>
              </div>
              <div v-else class="flex gap-3.5">
                <span class="flex size-9 shrink-0 items-center justify-center rounded-full bg-primary text-on-primary shadow-sm">
                  <AppIcon name="auto_awesome" :size="17" fill />
                </span>
                <article class="card min-w-0 flex-1">
                  <div class="mb-2.5 flex flex-wrap items-center gap-2 border-b border-line pb-2.5">
                    <p class="text-sm font-extrabold text-primary">EduSense AI</p>
                    <span class="chip chip-muted">
                      {{ scope.length ? `Đối chiếu ${scope.length} tài liệu` : 'Trên tất cả tài liệu' }}
                    </span>
                    <button
                      type="button"
                      class="btn-icon btn-icon-sm ml-auto"
                      aria-label="Sao chép câu trả lời"
                      @click="copyMessage(message.content)"
                    >
                      <AppIcon name="content_copy" :size="16" />
                    </button>
                  </div>
                  <p class="text-sm leading-relaxed font-medium whitespace-pre-wrap text-ink">{{ message.content }}</p>
                  <div
                    v-if="isRetrievalRefusal(message) && scope.length"
                    class="mt-3 flex flex-wrap items-center justify-between gap-2 rounded-2xl border-2 border-line bg-muted p-3 text-xs font-semibold"
                  >
                    <span class="text-ink-2">Bạn đang giới hạn {{ scope.length }} tài liệu. Mở rộng sang toàn bộ tài liệu?</span>
                    <button type="button" class="btn btn-soft btn-sm" @click="widenScope">Mở rộng phạm vi</button>
                  </div>
                </article>
              </div>
            </template>
          </div>
        </AsyncState>

        <div v-if="sending" class="card flex items-center gap-3 text-sm" role="status">
          <span class="flex size-10 items-center justify-center rounded-full bg-primary-soft text-primary">
            <AppIcon name="sync" class="animate-spin" />
          </span>
          <div>
            <p class="font-extrabold text-ink">Trợ lý AI đang đọc tài liệu và tổng hợp câu trả lời...</p>
            <p class="text-xs font-semibold text-ink-2">Phạm vi: {{ scopeChip }}</p>
          </div>
        </div>

        <div
          v-if="sendError"
          class="flex flex-wrap items-center gap-3 rounded-card border-2 border-danger/40 bg-danger-soft/70 p-4 text-sm text-danger"
          role="alert"
        >
          <span class="flex size-10 items-center justify-center rounded-full bg-danger-soft"><AppIcon name="cloud_off" /></span>
          <div class="min-w-0 flex-1 basis-56">
            <p class="font-extrabold">Không thể xử lý câu hỏi</p>
            <p class="text-xs font-semibold">{{ sendError }}</p>
          </div>
          <button type="button" class="btn btn-soft btn-sm" @click="send(failedDraft)">
            <AppIcon name="refresh" :size="16" />Thử lại ngay
          </button>
        </div>
      </div>

      <section ref="composer" class="card sticky bottom-3 z-10 mt-5">
        <div class="mb-2.5 flex flex-wrap items-center justify-between gap-2 text-xs font-semibold text-ink-2">
          <p class="flex min-w-0 items-center gap-2">
            Phạm vi học liệu:
            <span class="chip max-w-64 truncate"><AppIcon name="folder" :size="14" /><span class="truncate">{{ scopeChip }}</span></span>
          </p>
          <button type="button" class="btn btn-ghost btn-sm" @click="scopeOpen = true">
            <AppIcon name="tune" :size="15" />Đổi phạm vi ({{ scopedDocuments.length }})
          </button>
        </div>
        <form @submit.prevent="send()">
          <div class="flex items-center gap-2 rounded-full border border-line bg-muted/60 px-3 py-1.5 focus-within:border-primary shadow-2xs">
            <label class="sr-only" for="chat-input">Câu hỏi của bạn</label>
            <textarea
              id="chat-input"
              v-model="draft"
              class="max-h-32 min-h-10 flex-1 resize-none bg-transparent px-2 py-2 text-sm font-medium outline-none placeholder:text-ink-3"
              rows="1"
              placeholder="Đặt câu hỏi về bài giảng, giáo trình hoặc yêu cầu tóm tắt..."
              @keydown="onKeydown"
            />
            <button
              type="submit"
              class="flex size-10 shrink-0 cursor-pointer items-center justify-center rounded-full bg-primary text-on-primary shadow-xs transition-transform enabled:active:scale-95 disabled:cursor-not-allowed disabled:opacity-50"
              aria-label="Gửi câu hỏi"
              :disabled="sending || !draft.trim()"
            >
              <AppIcon name="arrow_upward" :size="18" />
            </button>
          </div>
          <p class="mt-2 flex flex-wrap justify-between gap-2 text-xs font-semibold text-ink-2">
            <span class="flex items-center gap-1">
              <AppIcon name="verified" :size="14" class="text-primary" />{{ disclaimerText }}
            </span>
            <span>Enter để gửi • Shift+Enter xuống dòng</span>
          </p>
        </form>
      </section>
    </div>
  </div>

  <ChatModals
    :open="scopeOpen"
    :documents="documents"
    :scope="scope"
    :renaming="renaming"
    @close-scope="scopeOpen = false"
    @update-scope="scope = $event"
    @close-rename="renaming = null"
    @save-rename="saveTitle"
  />

  <ConfirmDialog
    :open="Boolean(deletingId)"
    title="Xóa cuộc trò chuyện"
    message="Xóa cuộc trò chuyện này và toàn bộ tin nhắn? Thao tác này không thể hoàn tác."
    :busy="deleteBusy"
    @close="deletingId = null"
    @confirm="confirmDelete"
  />
</template>
