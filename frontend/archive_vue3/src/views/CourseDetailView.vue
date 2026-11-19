<script setup lang="ts">
import { computed, nextTick, onMounted, ref, watch } from 'vue'
import { useRoute, useRouter } from 'vue-router'

import { apiRequest } from '@/api/client'
import type { Schemas } from '@/api/schema'
import AppIcon from '@/components/common/AppIcon.vue'
import { useAsync } from '@/composables/useAsync'
import { useToast } from '@/composables/useToast'
import { errorMessage, formatDate, formatBytes } from '@/utils/format'

type Bank = Schemas['PracticeQuestionBankDTO']
type Message = Schemas['MessageData']

const route = useRoute()
const router = useRouter()
const toast = useToast()

const courseId = route.params.id as string
const activeTab = ref<'overview' | 'chapters' | 'ai_practice' | 'banks' | 'documents'>('overview')
const rightTab = ref<'chat' | 'notes'>('chat')
const docSearch = ref('')
const personalNotes = ref(localStorage.getItem(`notes_${courseId}`) || '')

function saveNotes(): void {
  localStorage.setItem(`notes_${courseId}`, personalNotes.value)
  toast.success('Đã lưu ghi chú môn học!')
}

// 1. Fetch Course details
const courseState = useAsync(async (signal) => {
  const res = await apiRequest('/api/v1/courses/{course_id}', 'get', {
    path: { course_id: courseId },
    signal,
  })
  return res.data
})
const course = computed(() => courseState.data.value)

// 2. Fetch Course Documents
const documentsState = useAsync(async (signal) => {
  const res = await apiRequest('/api/v1/documents', 'get', {
    query: { course_id: courseId, limit: 100 },
    signal,
  })
  return res.data.items
})
const documents = computed(() => documentsState.data.value ?? [])
const selectedDocIds = ref<string[]>([])

// Filter documents in Column 1
const filteredDocuments = computed(() => {
  const q = docSearch.value.trim().toLowerCase()
  if (!q) return documents.value
  return documents.value.filter((d) => d.title.toLowerCase().includes(q))
})

// Auto-select all course documents by default
watch(documents, (docs) => {
  if (docs.length && selectedDocIds.value.length === 0) {
    selectedDocIds.value = docs.map((d) => d.id)
  }
})

function toggleAllDocs(): void {
  if (selectedDocIds.value.length === documents.value.length) {
    selectedDocIds.value = []
  } else {
    selectedDocIds.value = documents.value.map((d) => d.id)
  }
}

// Format badges using semantic design tokens
function getFileBadge(fileType: string, filename: string): { label: string; color: string } {
  const lower = (fileType + ' ' + filename).toLowerCase()
  if (lower.includes('pdf')) return { label: 'PDF', color: 'bg-danger text-on-primary' }
  if (lower.includes('word') || lower.includes('doc')) return { label: 'DOC', color: 'bg-info text-on-primary' }
  if (lower.includes('ppt') || lower.includes('presentation')) return { label: 'PPT', color: 'bg-warning text-on-primary' }
  return { label: 'TXT', color: 'bg-success text-on-primary' }
}

// 3. Fetch Course Summary
const summaryState = useAsync(async (signal) => {
  const res = await apiRequest('/api/v1/courses/{course_id}/summary', 'get', {
    path: { course_id: courseId },
    signal,
  })
  return res.data
})
const summary = computed(() => summaryState.data.value)
const summarizing = ref(false)

async function triggerSummary(forceRefresh = false): Promise<void> {
  summarizing.value = true
  try {
    const res = await apiRequest('/api/v1/courses/{course_id}/summary', 'post', {
      path: { course_id: courseId },
      body: { force_refresh: forceRefresh },
    })
    summaryState.data.value = res.data
    toast.success(forceRefresh ? 'Đã cập nhật tóm tắt môn học!' : 'Đã tóm tắt và bóc tách chương môn học thành công!')
  } catch (caught) {
    toast.error(errorMessage(caught))
  } finally {
    summarizing.value = false
  }
}

// 4. Fetch Question Banks of this course
const banksState = useAsync(async (signal) => {
  const [banksRes, attemptsRes] = await Promise.all([
    apiRequest('/api/v1/question-banks', 'get', { query: { course_id: courseId, limit: 100 }, signal }),
    apiRequest('/api/v1/practice/attempts', 'get', { query: { limit: 100 }, signal }),
  ])
  return {
    banks: banksRes.data,
    attempts: attemptsRes.data,
  }
})
const banks = computed(() => banksState.data.value?.banks ?? [])
const attempts = computed(() => banksState.data.value?.attempts ?? [])

const generatingPreset = ref<string | null>(null)

async function generateExamPreset(preset: 'chapter_review' | 'midterm' | 'final', chapterIndex?: number, chapterName?: string): Promise<void> {
  generatingPreset.value = chapterName ? `chapter-${chapterIndex}` : preset
  try {
    const res = await apiRequest('/api/v1/courses/{course_id}/question-banks/generate', 'post', {
      path: { course_id: courseId },
      body: {
        preset,
        chapter_index: chapterIndex ?? null,
        chapter_name: chapterName ?? null,
      },
    })
    toast.success(`Đã tạo ${res.data.name}!`)
    await banksState.run()
    activeTab.value = 'banks'
  } catch (caught) {
    toast.error(errorMessage(caught))
  } finally {
    generatingPreset.value = null
  }
}

const startingBankId = ref<string | null>(null)

async function startPractice(bank: Bank): Promise<void> {
  const unfinished = attempts.value.find((a) => a.bank_id === bank.id && a.status === 'in_progress')
  if (unfinished) {
    await router.push({ name: 'practice', params: { attemptId: unfinished.id } })
    return
  }
  startingBankId.value = bank.id
  try {
    const { data } = await apiRequest('/api/v1/practice/banks/{bank_id}/attempts', 'post', {
      path: { bank_id: bank.id },
    })
    await router.push({ name: 'practice', params: { attemptId: data.attempt_id } })
  } catch (caught) {
    toast.error(errorMessage(caught))
  } finally {
    startingBankId.value = null
  }
}

// 5. Grounded AI Chat for this course
const activeConvId = ref<string | null>(null)
const messages = ref<Message[]>([])
const messagesLoading = ref(false)
const chatDraft = ref('')
const sending = ref(false)
const chatComposer = ref<HTMLInputElement | null>(null)

const convListState = useAsync(async (signal) => {
  const res = await apiRequest('/api/v1/chat/conversations', 'get', {
    query: { course_id: courseId, limit: 1 },
    signal,
  })
  const first = res.data.items[0]
  if (first) {
    activeConvId.value = first.id
    await loadMessages(first.id)
  }
  return res.data.items
})

async function loadMessages(convId: string): Promise<void> {
  messagesLoading.value = true
  try {
    const res = await apiRequest('/api/v1/chat/conversations/{conversation_id}', 'get', {
      path: { conversation_id: convId },
    })
    messages.value = res.data.messages
    await scrollChat()
  } catch (caught) {
    toast.error(errorMessage(caught))
  } finally {
    messagesLoading.value = false
  }
}

async function scrollChat(): Promise<void> {
  await nextTick()
  const el = document.getElementById('chat-scroll-container')
  if (el) el.scrollTop = el.scrollHeight
}

async function sendQuickPrompt(promptText: string): Promise<void> {
  chatDraft.value = promptText
  await sendMessage()
}

async function sendMessage(): Promise<void> {
  const content = chatDraft.value.trim()
  if (!content || sending.value) return
  sending.value = true
  chatDraft.value = ''

  const localMsg: Message = {
    id: `local-${Date.now()}`,
    conversation_id: activeConvId.value ?? '',
    role: 'user',
    content,
    created_at: new Date().toISOString(),
  }
  messages.value.push(localMsg)
  await scrollChat()

  try {
    if (!activeConvId.value) {
      const convRes = await apiRequest('/api/v1/chat/conversations', 'post', {
        body: {
          title: `Hỏi đáp ${course.value?.name || 'môn học'}: ${content.slice(0, 40)}`,
          course_id: courseId,
          conversation_type: 'rag',
        },
      })
      activeConvId.value = convRes.data.id
    }

    const res = await apiRequest('/api/v1/chat/conversations/{conversation_id}/messages', 'post', {
      path: { conversation_id: activeConvId.value },
      body: {
        content,
        document_ids: selectedDocIds.value.length ? selectedDocIds.value : null,
      },
    })
    messages.value.push(res.data.message)
    await scrollChat()
  } catch (caught) {
    messages.value = messages.value.filter((m) => m.id !== localMsg.id)
    chatDraft.value = content
    toast.error(errorMessage(caught))
  } finally {
    sending.value = false
  }
}

// 6. Direct Document Upload into Course
const fileInput = ref<HTMLInputElement | null>(null)
const uploading = ref(false)

function openFileUpload(): void {
  fileInput.value?.click()
}

async function handleFileUpload(e: Event): Promise<void> {
  const target = e.target as HTMLInputElement
  const file = target.files?.[0]
  if (!file) return

  uploading.value = true
  try {
    const formData = new FormData()
    formData.append('file', file)
    formData.append('title', file.name.replace(/\.[^/.]+$/, ''))
    formData.append('course_id', courseId)

    const token = localStorage.getItem('edusense_access_token') || ''
    const response = await fetch('/api/v1/documents', {
      method: 'POST',
      headers: { Authorization: `Bearer ${token}` },
      body: formData,
    })
    if (!response.ok) {
      const err = await response.json()
      throw new Error(err.detail || 'Upload thất bại')
    }
    toast.success('Đã tải tài liệu lên môn học! Đang xử lý embedding ngầm...')
    await documentsState.run()
  } catch (caught) {
    toast.error(errorMessage(caught))
  } finally {
    uploading.value = false
    if (target) target.value = ''
  }
}



onMounted(() => {
  courseState.run()
  documentsState.run()
  summaryState.run()
  banksState.run()
  convListState.run()
})
</script>

<template>
  <div class="space-y-6">
    <!-- Main 3-Column Layout Matching User Screenshot -->
    <div class="grid grid-cols-1 lg:grid-cols-12 gap-5 items-start">
      <!-- ================================================================= -->
      <!-- CỘT 1 (NGOÀI CÙNG BÊN TRÁI): TÀI LIỆU MÔN HỌC                     -->
      <!-- ================================================================= -->
      <aside class="lg:col-span-3 xl:col-span-3 flex flex-col gap-4">
        <div class="bg-card rounded-2xl border border-line p-4 shadow-xs space-y-3.5">
          <!-- Column 1 Header: Title + Badge + Upload Button -->
          <div class="flex items-center justify-between gap-2">
            <div class="flex items-center gap-2 min-w-0">
              <AppIcon name="description" :size="20" class="text-primary shrink-0" />
              <h2 class="text-sm font-bold text-ink truncate">Tài liệu môn học</h2>
              <span class="rounded-full bg-blue-100 text-primary px-2 py-0.5 text-xs font-bold">
                {{ documents.length }}
              </span>
            </div>

            <!-- Upload Button -->
            <button
              type="button"
              class="inline-flex items-center gap-1.5 rounded-xl bg-primary px-3 py-1.5 text-xs font-semibold text-white shadow-xs hover:bg-primary-hover transition-colors cursor-pointer shrink-0"
              :disabled="uploading"
              @click="openFileUpload"
            >
              <AppIcon :name="uploading ? 'sync' : 'upload'" :size="15" :class="{ 'animate-spin': uploading }" />
              <span>{{ uploading ? 'Đang tải...' : 'Tải lên' }}</span>
            </button>
            <input
              ref="fileInput"
              type="file"
              class="hidden"
              accept=".pdf,.docx,.doc,.pptx,.ppt,.txt"
              @change="handleFileUpload"
            />
          </div>

          <!-- Search document box (8px radius per DESIGN.md) -->
          <div class="relative">
            <AppIcon name="search" :size="16" class="pointer-events-none absolute top-2.5 left-3 text-ink-3" />
            <input
              v-model="docSearch"
              type="text"
              placeholder="Tìm kiếm tài liệu..."
              class="h-9 w-full rounded-lg border border-line bg-surface pr-3 pl-8 text-xs text-ink placeholder:text-ink-3 outline-none focus:border-primary focus:bg-card transition-colors"
            />
          </div>

          <!-- Select All Checkbox -->
          <div class="flex items-center justify-between border-b border-line/60 pb-2 text-xs font-semibold text-ink-2">
            <label class="flex items-center gap-2 cursor-pointer select-none">
              <input
                type="checkbox"
                class="size-4 rounded border-line text-primary focus:ring-primary cursor-pointer"
                :checked="selectedDocIds.length === documents.length && documents.length > 0"
                @change="toggleAllDocs"
              />
              <span>Chọn tất cả ({{ documents.length }})</span>
            </label>
          </div>

          <!-- Documents List -->
          <div class="max-h-[460px] overflow-y-auto space-y-2 pr-1">
            <div v-if="!documents.length" class="p-6 text-center text-xs font-medium text-ink-3">
              Chưa có tài liệu nào trong môn học.<br />Nhấn <strong>Tải lên</strong> để thêm file.
            </div>

            <div
              v-for="doc in filteredDocuments"
              :key="doc.id"
              class="group flex items-start gap-2.5 rounded-lg border border-transparent p-2 hover:border-line hover:bg-muted/40 transition-colors"
            >
              <input
                v-model="selectedDocIds"
                type="checkbox"
                :value="doc.id"
                class="mt-1 size-4 rounded border-line text-primary focus:ring-primary cursor-pointer shrink-0"
              />

              <!-- File Badge (PDF, DOC, PPT, TXT) -->
              <span
                class="mt-0.5 rounded px-1.5 py-0.5 text-[10px] font-extrabold uppercase shrink-0"
                :class="getFileBadge(doc.file_type, doc.title).color"
              >
                {{ getFileBadge(doc.file_type, doc.title).label }}
              </span>

              <!-- Doc info -->
              <div class="min-w-0 flex-1">
                <p class="truncate text-xs font-semibold text-ink" :title="doc.title">
                  {{ doc.title }}
                </p>
                <p class="text-[10px] font-normal text-ink-3 mt-0.5">
                  {{ formatBytes(doc.file_size_bytes) }} • {{ formatDate(doc.created_at) }}
                </p>
              </div>

              <!-- Action menu icon -->
              <button
                type="button"
                class="text-ink-3 hover:text-ink p-1 rounded-lg hover:bg-muted opacity-0 group-hover:opacity-100 transition-opacity"
                title="Tùy chọn tài liệu"
              >
                <AppIcon name="more_vert" :size="16" />
              </button>
            </div>
          </div>
        </div>

        <!-- Selection Summary Card (One Hue Family: primary-soft + primary-border) -->
        <div class="rounded-xl border border-primary-border bg-primary-soft p-3.5 flex items-start gap-3">
          <AppIcon name="check_circle" :size="20" class="text-primary mt-0.5 shrink-0" />
          <div class="text-xs">
            <p class="font-bold text-ink">Đã chọn {{ selectedDocIds.length }} tài liệu</p>
            <p class="text-ink-2 text-[11px] mt-0.5 leading-snug">
              Các tài liệu này sẽ được dùng làm ngữ cảnh cho AI.
            </p>
          </div>
        </div>
      </aside>

      <!-- ================================================================= -->
      <!-- CỘT 2 (Ở GIỮA): BANNER MÔN HỌC, TABS & NỘI DUNG STUDIO             -->
      <!-- ================================================================= -->
      <main class="lg:col-span-6 xl:col-span-6 flex flex-col gap-5">
        <!-- 1. Course Banner (Obsidian Black & Deep Violet brand per DESIGN.md) -->
        <div class="relative overflow-hidden rounded-xl bg-gradient-to-r from-[#0B0A12] via-[#14121F] to-[#252238] p-6 text-white shadow-card border border-[#2E2A44]">
          <!-- Background Ambient Violet Glow Effect per DESIGN.md -->
          <div class="pointer-events-none absolute -top-12 -right-12 size-64 rounded-full bg-primary/20 blur-3xl" />
          <div class="pointer-events-none absolute -bottom-10 right-20 size-48 rounded-full bg-tertiary/20 blur-2xl" />

          <div class="relative z-10 flex flex-col sm:flex-row items-start sm:items-center justify-between gap-6">
            <div class="space-y-3 max-w-lg">
              <h1 class="text-2xl sm:text-3xl font-extrabold tracking-tight text-white">
                {{ course?.name || 'Chi tiết môn học' }}
                <span v-if="course?.course_code" class="text-primary-tint">({{ course.course_code }})</span>
              </h1>

              <!-- Badges (100% Real Data) -->
              <div class="flex flex-wrap items-center gap-2 text-xs font-semibold">
                <span v-if="course?.instructor" class="inline-flex items-center gap-1.5 rounded-full bg-white/10 px-3 py-1 backdrop-blur-md">
                  <AppIcon name="person" :size="15" class="text-primary-tint" />
                  <span>GV: {{ course.instructor }}</span>
                </span>
                <span class="inline-flex items-center gap-1.5 rounded-full bg-white/10 px-3 py-1 backdrop-blur-md">
                  <AppIcon name="description" :size="15" class="text-success-soft" />
                  <span>{{ documents.length }} tài liệu</span>
                </span>
                <span v-if="course?.semester || course?.academic_year" class="inline-flex items-center gap-1.5 rounded-full bg-white/10 px-3 py-1 backdrop-blur-md">
                  <AppIcon name="calendar_today" :size="15" class="text-warning-soft" />
                  <span>{{ [course?.semester, course?.academic_year].filter(Boolean).join(' • ') }}</span>
                </span>
                <span class="inline-flex items-center gap-1.5 rounded-full bg-white/10 px-3 py-1 backdrop-blur-md">
                  <span class="size-2 rounded-full" :class="course?.status === 'active' ? 'bg-success' : 'bg-ink-3'" />
                  <span>{{ course?.status === 'active' ? 'Đang học' : 'Lưu trữ' }}</span>
                </span>
              </div>
            </div>

            <!-- Academic Graphic Illustration (Neutral University Cap & Book) -->
            <div class="hidden sm:flex shrink-0 items-center justify-center relative size-36">
              <svg viewBox="0 0 160 160" class="size-full drop-shadow-lg" fill="none">
                <circle cx="80" cy="80" r="70" fill="#14121F" stroke="#3D3466" stroke-width="2" />
                <path d="M80 40 L130 65 L80 90 L30 65 Z" fill="#6842EC" stroke="#9D80FF" stroke-width="2" />
                <path d="M50 75 L50 105 Q80 120 110 105 L110 75" fill="#1E1B2E" stroke="#8B5CF6" stroke-width="2" />
                <path d="M125 65 L125 110 Q125 115 120 115 Q115 115 115 110 L115 65" fill="#C9BEFF" />
                <path d="M45 115 Q80 105 80 125 Q80 105 115 115 L115 130 Q80 120 80 138 Q80 120 45 130 Z" fill="#2E2A44" stroke="#7547E6" stroke-width="1.5" />
              </svg>
            </div>
          </div>
        </div>

        <!-- 2. Content Tabs Bar (Matching Screenshot) -->
        <div class="flex items-center gap-1 border-b border-line bg-card rounded-xl px-2">
          <button
            type="button"
            class="relative flex items-center gap-2 px-4 py-3 text-xs font-bold transition-colors cursor-pointer"
            :class="activeTab === 'overview' ? 'text-primary' : 'text-ink-2 hover:text-ink'"
            @click="activeTab = 'overview'"
          >
            <AppIcon name="home" :size="16" />
            <span>Tổng quan</span>
            <span v-if="activeTab === 'overview'" class="absolute bottom-0 inset-x-2 h-0.5 bg-primary rounded-t-full" />
          </button>

          <button
            type="button"
            class="relative flex items-center gap-2 px-4 py-3 text-xs font-bold transition-colors cursor-pointer"
            :class="activeTab === 'chapters' ? 'text-primary' : 'text-ink-2 hover:text-ink'"
            @click="activeTab = 'chapters'"
          >
            <AppIcon name="format_list_bulleted" :size="16" />
            <span>Chương học</span>
            <span v-if="activeTab === 'chapters'" class="absolute bottom-0 inset-x-2 h-0.5 bg-primary rounded-t-full" />
          </button>

          <button
            type="button"
            class="relative flex items-center gap-2 px-4 py-3 text-xs font-bold transition-colors cursor-pointer"
            :class="activeTab === 'ai_practice' ? 'text-primary' : 'text-ink-2 hover:text-ink'"
            @click="activeTab = 'ai_practice'"
          >
            <AppIcon name="auto_awesome" :size="16" />
            <span>Bài tập AI</span>
            <span v-if="activeTab === 'ai_practice'" class="absolute bottom-0 inset-x-2 h-0.5 bg-primary rounded-t-full" />
          </button>

          <button
            type="button"
            class="relative flex items-center gap-2 px-4 py-3 text-xs font-bold transition-colors cursor-pointer"
            :class="activeTab === 'banks' ? 'text-primary' : 'text-ink-2 hover:text-ink'"
            @click="activeTab = 'banks'"
          >
            <AppIcon name="help_outline" :size="16" />
            <span>Bộ câu hỏi</span>
            <span v-if="activeTab === 'banks'" class="absolute bottom-0 inset-x-2 h-0.5 bg-primary rounded-t-full" />
          </button>

          <button
            type="button"
            class="relative flex items-center gap-2 px-4 py-3 text-xs font-bold transition-colors cursor-pointer"
            :class="activeTab === 'documents' ? 'text-primary' : 'text-ink-2 hover:text-ink'"
            @click="activeTab = 'documents'"
          >
            <AppIcon name="folder_open" :size="16" />
            <span>Tài liệu thêm</span>
            <span v-if="activeTab === 'documents'" class="absolute bottom-0 inset-x-2 h-0.5 bg-primary rounded-t-full" />
          </button>
        </div>

        <!-- TAB 1: TỔNG QUAN (Aligned with docs/DESIGN.md 12px cards & One Hue Family) -->
        <div v-if="activeTab === 'overview'" class="space-y-5">
          <!-- Card 1: Tóm tắt môn học (12px radius rounded-xl per DESIGN.md) -->
          <div class="rounded-xl border border-line bg-card p-5 shadow-xs space-y-3">
            <div class="flex items-center justify-between">
              <div class="flex items-center gap-2">
                <AppIcon name="auto_awesome" :size="18" class="text-primary" />
                <h3 class="text-sm font-bold text-ink">Tóm tắt môn học</h3>
              </div>
              <button
                type="button"
                class="inline-flex items-center gap-1.5 rounded-lg bg-primary-soft text-primary px-3 py-1.5 text-xs font-semibold hover:bg-primary-tint transition-colors cursor-pointer"
                :disabled="summarizing || !documents.length"
                @click="triggerSummary(!!summary)"
              >
                <AppIcon :name="summarizing ? 'sync' : 'auto_awesome'" :size="14" :class="{ 'animate-spin': summarizing }" />
                <span>{{ summarizing ? 'AI đang tóm tắt...' : summary ? 'Cập nhật tóm tắt AI ✨' : 'Tạo bản tóm tắt AI ✨' }}</span>
              </button>
            </div>

            <p v-if="summary?.overview" class="text-xs leading-relaxed text-ink-2 font-medium">
              {{ summary.overview }}
            </p>
            <p v-else class="text-xs text-ink-3 italic">
              {{ documents.length ? 'Chưa có bản tóm tắt AI cho môn học này. Hãy bấm "Tạo bản tóm tắt AI ✨" để hệ thống tự động bóc tách kiến thức trọng tâm từ các tài liệu bạn đã tải lên.' : 'Chưa có tài liệu học tập trong môn này. Vui lòng tải tài liệu (PDF, Word) ở cột bên trái để bắt đầu tạo bản tóm tắt kiến thức.' }}
            </p>
          </div>

          <!-- Card 2: Các chương học (12px radius rounded-xl per DESIGN.md) -->
          <div class="rounded-xl border border-line bg-card p-5 shadow-xs space-y-4">
            <div class="flex items-center justify-between">
              <div class="flex items-center gap-2">
                <AppIcon name="menu_book" :size="18" class="text-primary" />
                <h3 class="text-sm font-bold text-ink">Các chương học</h3>
              </div>
            </div>

            <!-- Chapter items list -->
            <div class="space-y-3">
              <!-- Real extracted chapters -->
              <template v-if="summary?.chapters?.length">
                <div
                  v-for="ch in summary.chapters.slice(0, 4)"
                  :key="ch.chapter_index"
                  class="flex items-center justify-between gap-4 p-3 rounded-lg border border-line/60 bg-surface/50 hover:border-primary/40 transition-colors"
                >
                  <div class="flex items-center gap-3 min-w-0">
                    <span class="flex size-7 shrink-0 items-center justify-center rounded-md bg-primary-soft text-primary font-bold text-xs">
                      {{ ch.chapter_index }}
                    </span>
                    <div class="min-w-0">
                      <p class="truncate text-xs font-bold text-ink">
                        Chương {{ ch.chapter_index }}: {{ ch.title }}
                      </p>
                      <p class="truncate text-[11px] text-ink-3 mt-0.5">
                        {{ ch.description || 'Chủ đề trọng tâm được bóc tách từ tài liệu' }}
                      </p>
                    </div>
                  </div>

                  <div class="flex items-center gap-4 shrink-0">
                    <button
                      type="button"
                      class="inline-flex items-center gap-1 rounded-lg bg-primary-soft text-primary px-2.5 py-1 text-xs font-semibold hover:bg-primary-tint transition-colors cursor-pointer"
                      :disabled="generatingPreset === `chapter-${ch.chapter_index}`"
                      @click="generateExamPreset('chapter_review', ch.chapter_index, ch.title)"
                    >
                      <AppIcon name="play_arrow" :size="14" />
                      <span>{{ generatingPreset === `chapter-${ch.chapter_index}` ? 'Đang tạo...' : 'Tạo bài tập' }}</span>
                    </button>
                  </div>
                </div>
              </template>

              <!-- Empty state when no summary/chapters exist yet (No fake mock chapters) -->
              <template v-else>
                <div class="rounded-lg border border-dashed border-line p-5 text-center space-y-2">
                  <AppIcon name="menu_book" :size="22" class="text-ink-3 mx-auto" />
                  <p class="text-xs font-semibold text-ink">Chưa có danh sách chương mục</p>
                  <p class="text-[11px] text-ink-3 max-w-sm mx-auto">
                    {{ documents.length ? 'AI sẽ tự động phân tích mục lục và cấu trúc chương từ các tài liệu bạn đã tải lên khi bấm "Tạo bản tóm tắt AI ✨".' : 'Hãy tải lên đề cương hoặc tài liệu môn học ở cột bên trái để AI tự động trích xuất các chương mục.' }}
                  </p>
                  <button
                    v-if="documents.length && !summarizing"
                    type="button"
                    class="inline-flex items-center gap-1.5 rounded-lg bg-primary text-white px-3 py-1.5 text-xs font-semibold hover:bg-primary-hover transition-colors cursor-pointer mt-1"
                    @click="triggerSummary(false)"
                  >
                    <AppIcon name="auto_awesome" :size="14" />
                    <span>Tạo bản tóm tắt & Bóc tách chương ✨</span>
                  </button>
                </div>
              </template>
            </div>

            <!-- See all chapters link -->
            <div class="text-center pt-1">
              <button
                type="button"
                class="text-xs font-bold text-primary hover:underline inline-flex items-center gap-1 cursor-pointer"
                @click="activeTab = 'chapters'"
              >
                <span>Xem tất cả chương</span>
                <span>→</span>
              </button>
            </div>
          </div>

          <!-- Card 3: Bộ câu hỏi nổi bật (No rainbow slop: Unified One Hue Family per DESIGN.md) -->
          <div class="rounded-xl border border-line bg-card p-5 shadow-xs space-y-4">
            <div class="flex items-center justify-between">
              <div class="flex items-center gap-2">
                <AppIcon name="content_paste" :size="18" class="text-primary" />
                <h3 class="text-sm font-bold text-ink">Bộ câu hỏi nổi bật</h3>
              </div>
              <button
                type="button"
                class="text-xs font-bold text-primary hover:underline cursor-pointer"
                @click="activeTab = 'banks'"
              >
                Xem tất cả →
              </button>
            </div>

            <!-- 3 Highlight cards (100% Real Question Banks or Course-Level Actions) -->
            <div v-if="banks.length" class="grid grid-cols-1 sm:grid-cols-3 gap-3">
              <div
                v-for="bank in banks.slice(0, 3)"
                :key="bank.id"
                class="rounded-lg border border-line bg-surface/70 hover:border-primary/50 hover:bg-card p-3.5 flex items-center justify-between cursor-pointer transition-all group"
                @click="startPractice(bank)"
              >
                <div class="flex items-center gap-2.5 min-w-0">
                  <span class="flex size-8 shrink-0 items-center justify-center rounded-md bg-primary-soft text-primary group-hover:bg-primary group-hover:text-white transition-colors">
                    <AppIcon :name="bank.preset_type === 'final' ? 'emoji_events' : bank.preset_type === 'midterm' ? 'bolt' : 'list_alt'" :size="17" />
                  </span>
                  <div class="min-w-0">
                    <p class="truncate text-xs font-bold text-ink">{{ bank.name }}</p>
                    <p class="text-[10px] text-ink-3 font-medium mt-0.5">
                      {{ bank.questions?.length || 0 }} câu hỏi • {{ bank.preset_type === 'final' ? '90 phút' : bank.preset_type === 'midterm' ? '60 phút' : '20 phút' }}
                    </p>
                  </div>
                </div>
                <AppIcon name="chevron_right" :size="16" class="text-ink-3 group-hover:text-primary transition-colors shrink-0" />
              </div>
            </div>

            <!-- When no banks created yet: Action generators for THIS course -->
            <div v-else class="grid grid-cols-1 sm:grid-cols-3 gap-3">
              <div
                class="rounded-lg border border-dashed border-line bg-surface/40 hover:border-primary/50 hover:bg-card p-3.5 flex items-center justify-between cursor-pointer transition-all group"
                :class="{ 'opacity-60 pointer-events-none': !documents.length }"
                @click="generateExamPreset('chapter_review')"
              >
                <div class="flex items-center gap-2.5 min-w-0">
                  <span class="flex size-8 shrink-0 items-center justify-center rounded-md bg-primary-soft text-primary">
                    <AppIcon name="list_alt" :size="17" />
                  </span>
                  <div class="min-w-0">
                    <p class="truncate text-xs font-bold text-ink">Tạo đề ôn tập chương</p>
                    <p class="text-[10px] text-ink-3 font-medium mt-0.5">15 câu • Chuẩn trọng tâm</p>
                  </div>
                </div>
                <AppIcon name="add" :size="16" class="text-ink-3 group-hover:text-primary shrink-0" />
              </div>

              <div
                class="rounded-lg border border-dashed border-line bg-surface/40 hover:border-primary/50 hover:bg-card p-3.5 flex items-center justify-between cursor-pointer transition-all group"
                :class="{ 'opacity-60 pointer-events-none': !documents.length }"
                @click="generateExamPreset('midterm')"
              >
                <div class="flex items-center gap-2.5 min-w-0">
                  <span class="flex size-8 shrink-0 items-center justify-center rounded-md bg-primary-soft text-primary">
                    <AppIcon name="bolt" :size="17" />
                  </span>
                  <div class="min-w-0">
                    <p class="truncate text-xs font-bold text-ink">Tạo đề thi giữa kỳ</p>
                    <p class="text-[10px] text-ink-3 font-medium mt-0.5">25 câu • 60 phút</p>
                  </div>
                </div>
                <AppIcon name="add" :size="16" class="text-ink-3 group-hover:text-primary shrink-0" />
              </div>

              <div
                class="rounded-lg border border-dashed border-line bg-surface/40 hover:border-primary/50 hover:bg-card p-3.5 flex items-center justify-between cursor-pointer transition-all group"
                :class="{ 'opacity-60 pointer-events-none': !documents.length }"
                @click="generateExamPreset('final')"
              >
                <div class="flex items-center gap-2.5 min-w-0">
                  <span class="flex size-8 shrink-0 items-center justify-center rounded-md bg-primary-soft text-primary">
                    <AppIcon name="emoji_events" :size="17" />
                  </span>
                  <div class="min-w-0">
                    <p class="truncate text-xs font-bold text-ink">Tạo đề thi cuối kỳ</p>
                    <p class="text-[10px] text-ink-3 font-medium mt-0.5">27 câu • 90 phút</p>
                  </div>
                </div>
                <AppIcon name="add" :size="16" class="text-ink-3 group-hover:text-primary shrink-0" />
              </div>
            </div>
          </div>
        </div>

        <!-- TAB 2: CHƯƠNG HỌC ĐẦY ĐỦ -->
        <div v-else-if="activeTab === 'chapters'" class="space-y-4">
          <div class="flex items-center justify-between">
            <h3 class="text-sm font-bold text-ink">Cây chương mục & Chủ đề trọng tâm</h3>
            <span class="text-xs text-ink-3">Bóc tách từ tài liệu môn học</span>
          </div>

          <div v-if="!summary?.chapters?.length" class="bg-card rounded-2xl border border-line p-8 text-center text-xs text-ink-3">
            Chưa có dữ liệu chương học. Vui lòng bấm "Tạo bản tóm tắt AI ✨" tại tab Tổng quan để hệ thống bóc tách.
          </div>

          <div
            v-for="ch in summary?.chapters"
            :key="ch.chapter_index"
            class="bg-card rounded-2xl border border-line p-5 space-y-3"
          >
            <div class="flex items-start justify-between gap-4">
              <div>
                <span class="rounded bg-primary-soft text-primary px-2 py-0.5 text-[10px] font-bold">
                  CHƯƠNG {{ ch.chapter_index }}
                </span>
                <h4 class="text-base font-bold text-ink mt-1">{{ ch.title }}</h4>
                <p class="text-xs text-ink-2 mt-1">{{ ch.description }}</p>
                <div v-if="ch.key_topics?.length" class="flex flex-wrap gap-1.5 mt-2">
                  <span
                    v-for="tp in ch.key_topics"
                    :key="tp"
                    class="rounded-md bg-muted px-2 py-0.5 text-[10px] font-medium text-ink-2"
                  >
                    # {{ tp }}
                  </span>
                </div>
              </div>

              <button
                type="button"
                class="btn btn-primary btn-sm shrink-0"
                :disabled="generatingPreset === `chapter-${ch.chapter_index}`"
                @click="generateExamPreset('chapter_review', ch.chapter_index, ch.title)"
              >
                <AppIcon name="play_arrow" :size="14" />
                <span>{{ generatingPreset === `chapter-${ch.chapter_index}` ? 'Đang tạo...' : 'Tạo đề luyện tập' }}</span>
              </button>
            </div>
          </div>
        </div>

        <!-- TAB 3: BÀI TẬP AI (PRESET GENERATORS THEO MA TRẬN ĐẠI HỌC) -->
        <div v-else-if="activeTab === 'ai_practice'" class="space-y-5">
          <div class="grid grid-cols-1 md:grid-cols-2 gap-4">
            <!-- Đề giữa kỳ -->
            <div class="rounded-2xl border border-line bg-card p-5 space-y-3">
              <span class="rounded bg-primary-soft text-primary px-2.5 py-0.5 text-[10px] font-bold uppercase">
                Ma trận chuẩn đại học • 60 phút
              </span>
              <h4 class="text-base font-bold text-ink">Đề thi Giữa kỳ (25 câu)</h4>
              <p class="text-xs text-ink-2">
                20 Trắc nghiệm + 4 Câu hỏi ngắn + 1 Tự luận. Bao quát 4 mức độ nhận thức: Nhận biết, Thông hiểu, Vận dụng, Vận dụng cao.
              </p>
              <button
                type="button"
                class="btn btn-primary btn-sm w-full justify-center"
                :disabled="generatingPreset === 'midterm' || !documents.length"
                @click="generateExamPreset('midterm')"
              >
                <AppIcon :name="generatingPreset === 'midterm' ? 'sync' : 'bolt'" :size="16" :class="{ 'animate-spin': generatingPreset === 'midterm' }" />
                <span>{{ generatingPreset === 'midterm' ? 'AI đang tạo đề giữa kỳ...' : 'Tạo đề Giữa kỳ' }}</span>
              </button>
            </div>

            <!-- Đề cuối kỳ -->
            <div class="rounded-2xl border border-line bg-card p-5 space-y-3">
              <span class="rounded bg-success-soft text-success px-2.5 py-0.5 text-[10px] font-bold uppercase">
                Tổng hợp toàn diện • 90 phút
              </span>
              <h4 class="text-base font-bold text-ink">Đề thi Cuối kỳ (27 câu)</h4>
              <p class="text-xs text-ink-2">
                20 Trắc nghiệm + 5 Câu hỏi ngắn + 2 Tự luận. Đầy đủ ma trận kiểm tra năng lực kết thúc học phần môn học.
              </p>
              <button
                type="button"
                class="btn btn-primary btn-sm w-full justify-center"
                :disabled="generatingPreset === 'final' || !documents.length"
                @click="generateExamPreset('final')"
              >
                <AppIcon :name="generatingPreset === 'final' ? 'sync' : 'bolt'" :size="16" :class="{ 'animate-spin': generatingPreset === 'final' }" />
                <span>{{ generatingPreset === 'final' ? 'AI đang tạo đề cuối kỳ...' : 'Tạo đề Cuối kỳ' }}</span>
              </button>
            </div>
          </div>
        </div>

        <!-- TAB 4: BỘ CÂU HỎI (DANH SÁCH ĐỀ ĐÃ TẠO) -->
        <div v-else-if="activeTab === 'banks'" class="space-y-4">
          <div class="flex items-center justify-between">
            <h3 class="text-sm font-bold text-ink">Ngân hàng đề thi của môn học ({{ banks.length }})</h3>
          </div>

          <div v-if="!banks.length" class="bg-card rounded-2xl border border-line p-8 text-center text-xs text-ink-3">
            Chưa có bộ đề nào cho môn học này. Hãy vào tab "Bài tập AI" để sinh đề mới.
          </div>

          <div
            v-for="bank in banks"
            :key="bank.id"
            class="bg-card rounded-2xl border border-line p-4 flex items-center justify-between gap-4"
          >
            <div>
              <div class="flex items-center gap-2 text-xs font-semibold text-ink-3">
                <span class="rounded bg-primary-soft text-primary px-2 py-0.5 text-[10px] font-bold uppercase">
                  {{ bank.bank_type === 'consolidated' ? 'ĐỀ CHUẨN ĐÃ TINH LỌC' : bank.preset_type || 'BÀI TẬP' }}
                </span>
                <span>{{ formatDate(bank.created_at) }}</span>
                <span>• {{ bank.questions?.length || 0 }} câu hỏi</span>
              </div>
              <h4 class="text-base font-bold text-ink mt-1">{{ bank.name }}</h4>
              <p class="text-xs text-ink-2 font-medium">{{ bank.description }}</p>
            </div>

            <button
              type="button"
              class="btn btn-primary btn-sm shrink-0"
              :disabled="startingBankId === bank.id"
              @click="startPractice(bank)"
            >
              <AppIcon name="play_arrow" :size="16" />
              <span>Luyện đề ngay</span>
            </button>
          </div>
        </div>

        <!-- TAB 5: TÀI LIỆU THÊM -->
        <div v-else-if="activeTab === 'documents'" class="space-y-4">
          <div class="bg-card rounded-2xl border border-line p-5">
            <h3 class="text-sm font-bold text-ink mb-3">Tài liệu đính kèm môn học</h3>
            <div class="space-y-2">
              <div
                v-for="doc in documents"
                :key="doc.id"
                class="flex items-center justify-between p-3 rounded-xl border border-line/60 bg-surface/50"
              >
                <div class="flex items-center gap-3">
                  <span class="rounded px-2 py-0.5 text-xs font-bold" :class="getFileBadge(doc.file_type, doc.title).color">
                    {{ getFileBadge(doc.file_type, doc.title).label }}
                  </span>
                  <div>
                    <p class="text-xs font-bold text-ink">{{ doc.title }}</p>
                    <p class="text-[10px] text-ink-3">{{ formatBytes(doc.file_size_bytes) }} • {{ formatDate(doc.created_at) }}</p>
                  </div>
                </div>
                <span class="text-xs text-success font-semibold flex items-center gap-1">
                  <AppIcon name="check_circle" :size="14" /> Đã sẵn sàng
                </span>
              </div>
            </div>
          </div>
        </div>
      </main>

      <!-- ================================================================= -->
      <!-- CỘT 3 (BÊN PHẢI): CHAT VỚI AI & GHI CHÚ CỦA TÔI                   -->
      <!-- ================================================================= -->
      <aside class="lg:col-span-3 xl:col-span-3 bg-card rounded-2xl border border-line shadow-xs flex flex-col h-[740px] overflow-hidden">
        <!-- Top tab bar: Chat với AI | Ghi chú của tôi | Pin icon -->
        <div class="flex items-center justify-between border-b border-line px-3 pt-2 pb-0">
          <div class="flex items-center gap-2">
            <button
              type="button"
              class="relative pb-2.5 pt-1 text-xs font-bold transition-colors cursor-pointer flex items-center gap-1.5"
              :class="rightTab === 'chat' ? 'text-primary' : 'text-ink-3 hover:text-ink'"
              @click="rightTab = 'chat'"
            >
              <AppIcon name="chat" :size="15" />
              <span>Chat với AI</span>
              <span v-if="rightTab === 'chat'" class="absolute bottom-0 inset-x-0 h-0.5 bg-primary rounded-t-full" />
            </button>

            <button
              type="button"
              class="relative pb-2.5 pt-1 text-xs font-bold transition-colors cursor-pointer flex items-center gap-1.5 ml-2"
              :class="rightTab === 'notes' ? 'text-primary' : 'text-ink-3 hover:text-ink'"
              @click="rightTab = 'notes'"
            >
              <AppIcon name="edit_note" :size="16" />
              <span>Ghi chú của tôi</span>
              <span v-if="rightTab === 'notes'" class="absolute bottom-0 inset-x-0 h-0.5 bg-primary rounded-t-full" />
            </button>
          </div>

          <button type="button" class="text-ink-3 hover:text-ink p-1 rounded-md" title="Ghim khung trợ lý">
            <AppIcon name="push_pin" :size="15" />
          </button>
        </div>

        <!-- RIGHT PANEL TAB: CHAT VỚI AI -->
        <div v-if="rightTab === 'chat'" class="flex flex-col flex-1 min-h-0">
          <!-- Chat Body: Mascot & Welcome state or messages list -->
          <div id="chat-scroll-container" class="flex-1 overflow-y-auto p-4 space-y-4">
            <!-- Mascot Robot Welcome State (Matching exact screenshot) -->
            <div v-if="!messages.length" class="flex flex-col items-center text-center py-6 px-2 space-y-4">
              <!-- Academic Mascot Robot SVG (Deep Violet brand palette per DESIGN.md) -->
              <div class="relative size-28 flex items-center justify-center">
                <svg viewBox="0 0 120 120" class="size-full" fill="none">
                  <!-- Antenna -->
                  <circle cx="60" cy="18" r="4" fill="#8B5CF6" />
                  <line x1="60" y1="22" x2="60" y2="30" stroke="#7547E6" stroke-width="3" />
                  <!-- Head -->
                  <rect x="35" y="30" width="50" height="38" rx="14" fill="#EDE8FD" stroke="#5B34E6" stroke-width="2.5" />
                  <!-- Visor -->
                  <rect x="42" y="38" width="36" height="18" rx="8" fill="#0B0A12" />
                  <!-- Glowing Eyes -->
                  <circle cx="52" cy="47" r="3.5" fill="#8B5CF6" />
                  <circle cx="68" cy="47" r="3.5" fill="#8B5CF6" />
                  <ellipse cx="60" cy="53" rx="4" ry="1.5" fill="#9D80FF" opacity="0.7" />
                  <!-- Body -->
                  <path d="M40 70 Q40 68 45 68 L75 68 Q80 68 80 70 L84 94 Q84 96 80 96 L40 96 Q36 96 36 94 Z" fill="#EDE8FD" stroke="#5B34E6" stroke-width="2" />
                  <rect x="50" y="74" width="20" height="12" rx="3" fill="#D6CDFF" />
                  <!-- Book in Hands (Brand Violet) -->
                  <path d="M40 85 L60 88 L60 106 L40 102 Z" fill="#5B34E6" stroke="#4300CF" stroke-width="1.5" />
                  <path d="M60 88 L80 85 L80 102 L60 106 Z" fill="#4E28D4" stroke="#4300CF" stroke-width="1.5" />
                  <line x1="60" y1="88" x2="60" y2="106" stroke="#FFFFFF" stroke-width="2" />
                  <!-- Floating Sparkles -->
                  <path d="M96 32 L98 37 L103 39 L98 41 L96 46 L94 41 L89 39 L94 37 Z" fill="#8B5CF6" />
                  <path d="M22 62 L23 65 L26 66 L23 67 L22 70 L21 67 L18 66 L21 65 Z" fill="#8B5CF6" />
                </svg>
              </div>

              <!-- Greeting & Subtext -->
              <div>
                <h4 class="text-sm font-extrabold text-ink">Xin chào! 👋</h4>
                <p class="text-xs text-ink-3 leading-relaxed mt-1 max-w-[260px]">
                  Tôi là trợ lý AI của môn {{ course?.name || 'môn học' }}. Bạn có thể hỏi tôi bất kỳ câu hỏi nào về bài học này, hoặc yêu cầu giải thích thêm nhé!
                </p>
              </div>

              <!-- Quick Prompt Buttons (Dynamic, subject-agnostic academic questions) -->
              <div class="w-full space-y-2 pt-2">
                <button
                  type="button"
                  class="w-full rounded-lg border border-line bg-surface/80 p-2.5 text-xs font-medium text-ink hover:border-primary/50 hover:bg-primary-soft hover:text-primary transition-colors text-left flex items-center justify-between group cursor-pointer"
                  @click="sendQuickPrompt(`Tóm tắt các nội dung cốt lõi của môn ${course?.name || 'học này'}`)"
                >
                  <span class="truncate">Tóm tắt các nội dung cốt lõi của môn học</span>
                  <AppIcon name="arrow_forward" :size="14" class="text-ink-3 group-hover:text-primary shrink-0 transition-colors" />
                </button>
                <button
                  type="button"
                  class="w-full rounded-lg border border-line bg-surface/80 p-2.5 text-xs font-medium text-ink hover:border-primary/50 hover:bg-primary-soft hover:text-primary transition-colors text-left flex items-center justify-between group cursor-pointer"
                  @click="sendQuickPrompt('Những chủ đề hoặc câu hỏi trọng tâm thường gặp khi ôn thi?')"
                >
                  <span class="truncate">Những chủ đề quan trọng cần chú ý khi thi</span>
                  <AppIcon name="arrow_forward" :size="14" class="text-ink-3 group-hover:text-primary shrink-0 transition-colors" />
                </button>
                <button
                  type="button"
                  class="w-full rounded-lg border border-line bg-surface/80 p-2.5 text-xs font-medium text-ink hover:border-primary/50 hover:bg-primary-soft hover:text-primary transition-colors text-left flex items-center justify-between group cursor-pointer"
                  @click="sendQuickPrompt('Đặt 3 câu hỏi trắc nghiệm tự kiểm tra mức độ hiểu bài của tôi')"
                >
                  <span class="truncate">Đặt 3 câu hỏi tự kiểm tra độ hiểu bài</span>
                  <AppIcon name="arrow_forward" :size="14" class="text-ink-3 group-hover:text-primary shrink-0 transition-colors" />
                </button>
              </div>
            </div>

            <!-- Messages list if chat started -->
            <template v-else>
              <div
                v-for="msg in messages"
                :key="msg.id"
                class="flex flex-col gap-1 text-xs"
                :class="msg.role === 'user' ? 'items-end' : 'items-start'"
              >
                <div
                  class="max-w-[90%] rounded-2xl p-3 leading-relaxed"
                  :class="
                    msg.role === 'user'
                      ? 'bg-primary text-white font-medium rounded-br-xs'
                      : 'bg-muted/70 border border-line text-ink rounded-bl-xs'
                  "
                >
                  <p class="whitespace-pre-line">{{ msg.content }}</p>
                </div>
              </div>
            </template>

            <div v-if="sending" class="flex items-center gap-2 text-xs font-semibold text-ink-3">
              <AppIcon name="sync" :size="14" class="animate-spin text-primary" />
              <span>AI đang tra cứu tài liệu môn học...</span>
            </div>
          </div>

          <!-- Bottom Chat Composer Area (Matching Screenshot) -->
          <div class="border-t border-line p-3 bg-card space-y-2">
            <div class="flex items-center gap-2 rounded-lg border border-line bg-surface px-3 py-1.5 focus-within:border-primary transition-colors">
              <!-- Attachment paperclip icon -->
              <button
                type="button"
                class="text-ink-3 hover:text-ink cursor-pointer"
                title="Đính kèm file vào câu hỏi"
                @click="openFileUpload"
              >
                <AppIcon name="attach_file" :size="18" />
              </button>

              <input
                ref="chatComposer"
                v-model="chatDraft"
                type="text"
                placeholder="Nhập câu hỏi của bạn..."
                class="flex-1 bg-transparent text-xs text-ink placeholder:text-ink-3 outline-none"
                @keydown.enter.prevent="sendMessage"
              />

              <!-- Send button matching blue icon in screenshot -->
              <button
                type="button"
                class="flex size-7 items-center justify-center rounded-md bg-primary text-white hover:bg-primary-hover disabled:opacity-40 transition-colors cursor-pointer shrink-0"
                :disabled="!chatDraft.trim() || sending"
                @click="sendMessage"
              >
                <AppIcon name="send" :size="14" />
              </button>
            </div>

            <!-- Scope guarantee text (Semantic token text-success) -->
            <p class="flex items-center justify-center gap-1.5 text-[10px] text-ink-3 font-medium">
              <AppIcon name="check_circle" :size="12" class="text-success" />
              <span>Dữ liệu được sử dụng chỉ trong phạm vi môn học này</span>
            </p>
          </div>
        </div>

        <!-- RIGHT PANEL TAB: GHI CHÚ CỦA TÔI -->
        <div v-else class="flex flex-col flex-1 p-4 space-y-3">
          <div class="flex items-center justify-between">
            <span class="text-xs font-bold text-ink">Ghi chú cá nhân</span>
            <button
              type="button"
              class="btn btn-primary btn-sm text-xs py-1"
              @click="saveNotes"
            >
              Lưu ghi chú
            </button>
          </div>
          <textarea
            v-model="personalNotes"
            placeholder="Viết ghi chú, nhắc nhở hoặc công thức cần nhớ cho môn học này..."
            class="flex-1 w-full rounded-xl border border-line bg-surface p-3 text-xs text-ink placeholder:text-ink-3 outline-none focus:border-primary resize-none leading-relaxed"
          />
        </div>
      </aside>
    </div>
  </div>
</template>