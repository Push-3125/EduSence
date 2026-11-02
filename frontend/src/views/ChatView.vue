<script setup lang="ts">
import { computed, nextTick, onMounted, ref, watch } from 'vue'
import { useRoute } from 'vue-router'

import { ApiError, apiRequest } from '@/api/client'
import type { Schemas } from '@/api/schema'
import AppIcon from '@/components/common/AppIcon.vue'
import AsyncState from '@/components/common/AsyncState.vue'
import ConfirmDialog from '@/components/common/ConfirmDialog.vue'
import ModalDialog from '@/components/common/ModalDialog.vue'
import PageHeader from '@/components/common/PageHeader.vue'
import { useAsync } from '@/composables/useAsync'
import { useToast } from '@/composables/useToast'
import { errorMessage, formatRelative, formatTime } from '@/utils/format'

type Message = Schemas['MessageData']

const SUGGESTIONS = [
  'Tóm tắt các ý chính trong tài liệu này',
  'Giải thích khái niệm quan trọng nhất kèm ví dụ',
  'Gợi ý các câu hỏi ôn tập từ tài liệu',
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

const activeId = ref<string | null>(null)
const messages = ref<Message[]>([])
const messagesLoading = ref(false)
const messagesError = ref('')

const draft = ref('')
const sending = ref(false)
const sendError = ref('')
const failedDraft = ref('')
const notFound = ref(false)
const thread = ref<HTMLElement | null>(null)

async function scrollToEnd(): Promise<void> {
  await nextTick()
  thread.value?.scrollTo?.({ top: thread.value.scrollHeight })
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

function onKeydown(event: KeyboardEvent): void {
  if (event.key === 'Enter' && !event.shiftKey && !event.isComposing) {
    event.preventDefault()
    void send()
  }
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

const deletingId = ref<string | null>(null)
const deleteBusy = ref(false)

async function confirmDelete(): Promise<void> {
  if (!deletingId.value) return
  deleteBusy.value = true
  try {
    await apiRequest('/api/v1/chat/conversations/{conversation_id}', 'delete', {
      path: { conversation_id: deletingId.value },
    })
    if (activeId.value === deletingId.value) newConversation()
    deletingId.value = null
    await run()
  } catch (caught) {
    toast.error(caught)
  } finally {
    deleteBusy.value = false
  }
}

watch(activeId, (id) => {
  if (!id) messages.value = []
})

onMounted(() => {
  void run()
  void documentsState.run()
})
</script>

<template>
  <PageHeader title="Trợ lý Học tập AI" description="Hỏi đáp thông minh đối chiếu với giáo trình và tài liệu của bạn." />

  <section class="card mb-4 flex flex-wrap items-center gap-3 !py-3" aria-label="Phạm vi hỏi đáp">
    <button type="button" class="btn btn-soft" @click="scopeOpen = true">
      <AppIcon name="tune" :size="18" />
      Phạm vi học: {{ scopeLabel }}
    </button>
    <p class="text-sm text-ink-2">Đang liên kết <strong class="font-semibold text-ink">{{ documents.length }} tài liệu sẵn sàng</strong></p>
    <button type="button" class="btn btn-muted ml-auto" @click="newConversation">
      <AppIcon name="add" :size="18" />
      Cuộc trò chuyện mới
    </button>
  </section>

  <div class="grid gap-4 lg:grid-cols-[1fr_280px]">
    <section class="card flex min-h-[560px] flex-col !p-0" aria-label="Cuộc trò chuyện">
      <div ref="thread" class="max-h-[60vh] flex-1 space-y-4 overflow-y-auto p-5" aria-live="polite">
        <AsyncState :loading="messagesLoading" :error="messagesError || null" @retry="activeId && selectConversation(activeId)">
          <div v-if="!messages.length" class="flex h-full flex-col items-center justify-center py-10 text-center">
            <span class="flex size-14 items-center justify-center rounded-full bg-primary text-on-primary"><AppIcon name="auto_awesome" :size="28" fill /></span>
            <p class="mt-3 font-semibold">Bạn muốn hỏi gì hôm nay?</p>
            <p class="mt-1 max-w-md text-sm text-ink-2">Chọn phạm vi tài liệu để câu trả lời bám sát giáo trình của bạn.</p>
          </div>
          <template v-for="message in messages" :key="message.id">
            <div v-if="message.role === 'user'" class="ml-auto max-w-[85%] rounded-2xl bg-inverse px-5 py-3 text-sm text-on-inverse">
              <p class="whitespace-pre-wrap">{{ message.content }}</p>
              <p class="mt-1 text-right text-xs opacity-70">{{ formatTime(message.created_at) }}</p>
            </div>
            <div v-else class="flex gap-3">
              <span class="flex size-9 shrink-0 items-center justify-center rounded-full bg-primary text-on-primary"><AppIcon name="auto_awesome" :size="18" fill /></span>
              <div class="min-w-0 flex-1 rounded-2xl bg-muted p-4 text-sm">
                <p class="mb-2 font-semibold text-primary">EduSense AI</p>
                <p class="whitespace-pre-wrap text-ink-2">{{ message.content }}</p>
              </div>
            </div>
          </template>
          <div v-if="sending" class="flex items-center gap-3 rounded-field bg-muted p-4 text-sm" role="status">
            <AppIcon name="sync" class="animate-spin text-primary" />
            Trợ lý AI đang đọc tài liệu và trích xuất thông tin...
          </div>
        </AsyncState>
      </div>

      <div v-if="sendError" class="mx-5 mb-3 flex flex-wrap items-center gap-3 rounded-field bg-danger-soft p-3 text-sm text-danger" role="alert">
        <AppIcon name="cloud_off" />
        <span class="min-w-0 flex-1">{{ notFound ? 'Không tìm thấy thông tin trong phạm vi tài liệu đã chọn.' : sendError }}</span>
        <button type="button" class="btn btn-soft !min-h-8" @click="send(failedDraft)">Thử lại ngay</button>
      </div>

      <div v-if="!messages.length" class="flex flex-wrap gap-2 px-5 pb-3">
        <button v-for="suggestion in SUGGESTIONS" :key="suggestion" type="button" class="btn btn-muted !min-h-9 !whitespace-normal !text-xs" @click="send(suggestion)">
          {{ suggestion }}
        </button>
      </div>

      <form class="border-t border-line p-4" @submit.prevent="send()">
        <div class="flex items-end gap-2">
          <label class="sr-only" for="chat-input">Câu hỏi của bạn</label>
          <textarea
            id="chat-input"
            v-model="draft"
            class="field-input resize-none"
            rows="2"
            placeholder="Đặt câu hỏi về bài giảng, giáo trình hoặc yêu cầu tóm tắt..."
            @keydown="onKeydown"
          />
          <button type="submit" class="flex size-11 shrink-0 cursor-pointer items-center justify-center rounded-full bg-primary text-on-primary disabled:cursor-not-allowed disabled:opacity-50" aria-label="Gửi câu hỏi" :disabled="sending || !draft.trim()">
            <AppIcon name="arrow_upward" />
          </button>
        </div>
        <p class="mt-2 flex flex-wrap justify-between gap-2 text-xs text-ink-2">
          <span>AI có thể sai. Kiểm tra lại thông tin quan trọng trước kỳ thi.</span>
          <span>Nhấn Enter để gửi • Shift+Enter để xuống dòng</span>
        </p>
      </form>
    </section>

    <aside class="card !p-4" aria-label="Lịch sử trò chuyện">
      <h2 class="mb-3 font-semibold">Lịch sử trò chuyện</h2>
      <AsyncState :loading="loading" :error="error" :empty="!conversationList?.length" empty-icon="forum" empty-title="Chưa có cuộc trò chuyện" :rows="4" @retry="run">
        <ul class="space-y-1">
          <li v-for="item in conversationList" :key="item.id" class="group flex items-center rounded-field" :class="activeId === item.id ? 'bg-primary-soft' : 'hover:bg-muted'">
            <button type="button" class="min-w-0 flex-1 cursor-pointer p-2 text-left" :aria-current="activeId === item.id" @click="selectConversation(item.id)">
              <span class="block truncate text-sm font-medium">{{ item.title || 'Cuộc trò chuyện' }}</span>
              <span class="text-xs text-ink-2">{{ formatRelative(item.updated_at) }}</span>
            </button>
            <button type="button" class="btn-icon !size-8" aria-label="Đổi tên cuộc trò chuyện" @click="renaming = { id: item.id, title: item.title ?? '' }"><AppIcon name="edit" :size="16" /></button>
            <button type="button" class="btn-icon !size-8" aria-label="Xóa cuộc trò chuyện" @click="deletingId = item.id"><AppIcon name="delete" :size="16" /></button>
          </li>
        </ul>
      </AsyncState>
    </aside>
  </div>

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
