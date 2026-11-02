<script setup lang="ts">
import { computed, onMounted, ref, watch } from 'vue'
import { useRoute } from 'vue-router'

import { apiRequest } from '@/api/client'
import type { Schemas } from '@/api/schema'
import AppIcon from '@/components/common/AppIcon.vue'
import AsyncState from '@/components/common/AsyncState.vue'
import ConfirmDialog from '@/components/common/ConfirmDialog.vue'
import ProgressBar from '@/components/common/ProgressBar.vue'
import ProgressRing from '@/components/common/ProgressRing.vue'
import RowMenu from '@/components/common/RowMenu.vue'
import { useAsync } from '@/composables/useAsync'
import { useConfirmAction } from '@/composables/useConfirmAction'
import { useCourses } from '@/composables/useCourses'
import { useJobPolling } from '@/composables/useJobPolling'
import { useToast } from '@/composables/useToast'
import { downloadText } from '@/utils/download'
import { errorMessage, formatBytes, formatRelative, formatTime } from '@/utils/format'
import { SUMMARY_TYPE_LABELS } from '@/utils/labels'
import { parseSummary } from '@/utils/summary'

type Summary = Schemas['SummaryDTO']

const MAX_DOCUMENTS_SCANNED = 30
const TYPES = [
  { value: 'brief', label: 'Ngắn gọn', hint: 'Gạch đầu dòng & ý chính' },
  { value: 'general', label: 'Tổng quát', hint: 'Cân bằng độ dài và nội dung' },
  { value: 'detailed', label: 'Chi tiết', hint: 'Đầy đủ các phần quan trọng' },
]

const route = useRoute()
const toast = useToast()
const jobs = useJobPolling()
const { courseName, run: loadCourses } = useCourses()

const documentsState = useAsync(async () => {
  const response = await apiRequest('/api/v1/documents', 'get', { query: { status: 'embedded', limit: 100 } })
  return response.data.items
})
const documents = computed(() => documentsState.data.value ?? [])
const documentsLoading = documentsState.loading
const documentsError = documentsState.error

const documentId = ref(typeof route.query.document === 'string' ? route.query.document : '')
const summaryType = ref('general')
const selectedDoc = computed(() => documents.value.find((doc) => doc.id === documentId.value))

const summariesState = useAsync(async () => {
  const lists = await Promise.all(
    documents.value.slice(0, MAX_DOCUMENTS_SCANNED).map(async (doc) => {
      const response = await apiRequest('/api/v1/documents/{document_id}/summaries', 'get', {
        path: { document_id: doc.id },
      })
      return response.data
    }),
  )
  return lists.flat().sort((a, b) => new Date(b.created_at).getTime() - new Date(a.created_at).getTime())
})
const summaries = computed(() => summariesState.data.value ?? [])
const summariesLoading = summariesState.loading
const summariesError = summariesState.error

const search = ref('')
const typeTab = ref('')
const visibleSummaries = computed(() => {
  const query = search.value.trim().toLowerCase()
  return summaries.value.filter(
    (summary) =>
      (!typeTab.value || summary.summary_type === typeTab.value) &&
      documentOf(summary)?.title.toLowerCase().includes(query),
  )
})

function documentOf(summary: Summary) {
  return documents.value.find((doc) => doc.id === summary.document_id)
}

function countOf(type: string): number {
  return summaries.value.filter((summary) => summary.summary_type === type).length
}

function wordCount(content: string): number {
  return content.trim().split(/\s+/).filter(Boolean).length
}

watch(documents, (list) => {
  if (!documentId.value && list[0]) documentId.value = list[0].id
  void summariesState.run()
})

const active = ref<Summary | null>(null)
const activeBlocks = computed(() => parseSummary(active.value?.content ?? ''))
const generating = ref(false)
const jobProgress = ref(0)
const generateError = ref('')

async function generate(): Promise<void> {
  generating.value = true
  generateError.value = ''
  jobProgress.value = 0
  try {
    const { data } = await apiRequest('/api/v1/documents/{document_id}/summaries', 'post', {
      path: { document_id: documentId.value },
      query: { async_mode: true },
      body: { summary_type: summaryType.value },
    })
    if ('status' in data) {
      const job = await jobs.wait(data.id, (update) => {
        jobProgress.value = update.progress_percent ?? 0
      })
      if (job.status === 'failed' || job.status === 'cancelled') {
        generateError.value = 'AI chưa thể tóm tắt tài liệu này. Vui lòng thử lại sau.'
        return
      }
    }
    toast.success('Đã tạo bản tóm tắt.')
    await summariesState.run()
    active.value = summaries.value.find((summary) => summary.document_id === documentId.value) ?? null
  } catch (caught) {
    generateError.value = errorMessage(caught)
  } finally {
    generating.value = false
  }
}

async function open(summary: Summary): Promise<void> {
  try {
    const { data } = await apiRequest('/api/v1/summaries/{summary_id}', 'get', { path: { summary_id: summary.id } })
    active.value = data
  } catch (caught) {
    toast.error(caught)
  }
}

async function copy(): Promise<void> {
  if (!active.value) return
  try {
    await navigator.clipboard.writeText(active.value.content)
    toast.success('Đã sao chép bản tóm tắt.')
  } catch (caught) {
    toast.error(caught)
  }
}

function download(summary: Summary): void {
  downloadText(`tom-tat-${documentOf(summary)?.title ?? summary.id}.txt`, summary.content)
}

const { target: deleting, busy: deleteBusy, confirm: confirmDelete } = useConfirmAction<Summary>({
  action: async (summary) => {
    await apiRequest('/api/v1/summaries/{summary_id}', 'delete', { path: { summary_id: summary.id } })
    if (active.value?.id === summary.id) active.value = null
  },
  after: summariesState.run,
  successMessage: 'Đã xóa bản tóm tắt.',
})

onMounted(() => {
  void documentsState.run()
  void loadCourses()
})
</script>

<template>
  <header class="mb-6">
    <p class="mb-1 flex items-center gap-1 text-xs text-ink-2">
      <RouterLink to="/documents" class="hover:text-ink">Tài liệu</RouterLink>
      <AppIcon name="chevron_right" :size="14" />
      <span class="font-medium text-primary">Tóm tắt tài liệu thông minh bằng AI</span>
    </p>
    <h1 class="text-3xl font-bold">Tóm tắt tài liệu</h1>
    <p class="mt-1 max-w-xl text-ink-2">Trích xuất các ý chính và định nghĩa quan trọng từ giáo trình chỉ sau ít phút.</p>
  </header>

  <AsyncState
    :loading="documentsLoading"
    :error="documentsError"
    :empty="!documents.length"
    empty-icon="summarize"
    empty-title="Chưa có tài liệu sẵn sàng"
    empty-hint="Tải tài liệu lên và đợi AI xử lý xong để tạo tóm tắt."
    @retry="documentsState.run"
  >
    <template #empty-action>
      <RouterLink to="/documents" class="btn btn-primary mt-3">Đến Tài liệu</RouterLink>
    </template>

    <div class="grid gap-8 lg:grid-cols-[2fr_1fr]">
      <section class="card">
        <span class="chip border border-line !bg-transparent py-1 font-medium uppercase"><AppIcon name="psychology" :size="14" />Bộ tổng hợp tri thức tự động</span>
        <form class="mt-5 space-y-5" @submit.prevent="generate">
          <div>
            <div class="flex items-center justify-between gap-2">
              <label class="field-label" for="summary-document">Chọn tài liệu học phần</label>
              <RouterLink to="/documents" class="mb-2 inline-flex items-center gap-1 text-xs font-medium text-primary-strong hover:underline"><AppIcon name="upload_file" :size="14" />Tải tệp mới lên</RouterLink>
            </div>
            <div class="relative">
              <AppIcon name="description" class="pointer-events-none absolute top-3.5 left-4 text-primary" />
              <select id="summary-document" v-model="documentId" class="field-input pl-12" required>
                <option v-for="doc in documents" :key="doc.id" :value="doc.id">{{ doc.title }}</option>
              </select>
            </div>
          </div>
          <fieldset>
            <legend class="field-label">Định dạng & Chiều sâu tóm tắt</legend>
            <div class="grid gap-3 md:grid-cols-3">
              <label
                v-for="option in TYPES"
                :key="option.value"
                class="flex cursor-pointer items-center gap-3 rounded-field border p-4"
                :class="summaryType === option.value ? 'border-primary bg-primary-soft/40' : 'border-line'"
              >
                <input v-model="summaryType" type="radio" name="summary-type" :value="option.value" class="size-4 shrink-0 accent-primary" />
                <span><span class="block font-medium">{{ option.label }}</span><span class="text-xs text-ink-2">{{ option.hint }}</span></span>
              </label>
            </div>
          </fieldset>

          <div v-if="generating" aria-live="polite">
            <p class="mb-2 text-sm text-ink-2">AI đang tóm tắt tài liệu...</p>
            <ProgressBar :value="jobProgress" label="Tiến độ tóm tắt" />
          </div>
          <p v-if="generateError" class="rounded-field bg-danger-soft p-3 text-sm text-danger" role="alert">{{ generateError }}</p>

          <div class="flex flex-wrap items-center justify-between gap-3">
            <p class="flex min-w-0 flex-1 basis-56 items-center gap-1 text-sm text-ink-2"><AppIcon name="info" :size="18" class="text-primary" />Thao tác này tính vào hạn mức AI của bạn.</p>
            <button type="submit" class="btn btn-primary min-h-12" :disabled="generating || !documentId">
              <AppIcon name="auto_fix_high" :size="18" />
              {{ generating ? 'Đang xử lý...' : 'Tóm tắt' }}
            </button>
          </div>
        </form>
      </section>

      <aside class="card flex flex-col" aria-labelledby="doc-info-title">
        <div class="flex items-center justify-between">
          <h2 id="doc-info-title" class="font-semibold">Thông tin tài liệu</h2>
          <AppIcon name="query_stats" class="text-ink-2" />
        </div>
        <template v-if="selectedDoc">
          <div class="mt-5 flex items-center justify-between gap-3">
            <div class="min-w-0 text-xs text-ink-2">
              <p>Đoạn đã lập chỉ mục</p>
              <p class="text-xl font-bold text-primary">{{ selectedDoc.chunks_processed ?? 0 }}/{{ selectedDoc.total_chunks ?? 0 }}</p>
            </div>
            <ProgressRing :value="selectedDoc.total_chunks ? ((selectedDoc.chunks_processed ?? 0) / selectedDoc.total_chunks) * 100 : 0" label="Đoạn đã lập chỉ mục" />
          </div>
          <dl class="mt-5 space-y-2 border-t border-line pt-4 text-sm">
            <div class="flex justify-between gap-2"><dt class="text-ink-2">Số trang</dt><dd class="font-medium">{{ selectedDoc.page_count ?? 'Chưa rõ' }}</dd></div>
            <div class="flex justify-between gap-2"><dt class="text-ink-2">Dung lượng</dt><dd class="font-medium">{{ formatBytes(selectedDoc.file_size_bytes) }}</dd></div>
            <div v-if="courseName(selectedDoc.course_id)" class="flex justify-between gap-2"><dt class="text-ink-2">Môn học</dt><dd class="truncate font-medium">{{ courseName(selectedDoc.course_id) }}</dd></div>
          </dl>
        </template>
        <p class="mt-auto flex gap-2 rounded-field border border-line p-3 pt-3 text-xs text-ink-2">
          <AppIcon name="lightbulb" :size="18" class="text-primary" />
          <span><strong class="font-semibold text-ink">Mẹo:</strong> Bạn có thể tạo bộ câu hỏi ôn tập từ cùng tài liệu này trong mục Trợ lý AI.</span>
        </p>
      </aside>
    </div>

    <section class="mt-10" aria-labelledby="saved-title">
      <div class="mb-4 flex flex-wrap items-center justify-between gap-3">
        <h2 id="saved-title" class="flex flex-wrap items-center gap-2 text-2xl font-semibold">
          Bản tóm tắt đã lưu
          <span class="chip border border-line !bg-transparent">{{ summaries.length }} bản tóm tắt</span>
        </h2>
        <div class="flex flex-wrap items-center gap-2">
          <div class="relative">
            <AppIcon name="search" :size="18" class="absolute top-3 left-4 text-ink-2" />
            <input v-model="search" class="field-input !min-h-10 !rounded-full !bg-card pl-10 shadow-card" type="search" placeholder="Tìm kiếm tài liệu đã tóm tắt..." aria-label="Tìm bản tóm tắt theo tên tài liệu" />
          </div>
          <div class="segmented" role="group" aria-label="Lọc theo loại tóm tắt">
            <button type="button" :aria-pressed="!typeTab" @click="typeTab = ''">Tất cả ({{ summaries.length }})</button>
            <button v-for="option in TYPES" :key="option.value" type="button" :aria-pressed="typeTab === option.value" @click="typeTab = option.value">{{ option.label }} ({{ countOf(option.value) }})</button>
          </div>
        </div>
      </div>
      <AsyncState
        :loading="summariesLoading"
        :error="summariesError"
        :empty="!summaries.length && !generating"
        empty-icon="description"
        empty-title="Chưa có bản tóm tắt nào"
        empty-hint="Chọn tài liệu ở trên và bấm Tóm tắt để tạo bản đầu tiên."
        @retry="summariesState.run"
      >
        <div class="overflow-x-auto rounded-card bg-card shadow-card">
          <table class="data-table min-w-[820px]">
            <thead>
              <tr>
                <th scope="col" class="!pl-6">Tên tài liệu & học phần</th>
                <th scope="col">Khối lượng</th>
                <th scope="col">Trạng thái</th>
                <th scope="col" class="!pr-6 text-right">Thao tác</th>
              </tr>
            </thead>
            <tbody>
              <tr v-if="generating">
                <td class="!pl-6">
                  <p class="font-semibold">{{ selectedDoc?.title }}</p>
                  <p class="text-xs text-ink-2">{{ SUMMARY_TYPE_LABELS[summaryType] }}</p>
                </td>
                <td><p class="mb-1 text-primary">Đang trích xuất...</p><ProgressBar :value="jobProgress" label="Tiến độ tóm tắt" /></td>
                <td><span class="chip border border-primary !bg-transparent py-1"><span class="size-1.5 rounded-full bg-primary" />Đang xử lý...</span></td>
                <td class="!pr-6" />
              </tr>
              <tr v-for="summary in visibleSummaries" :key="summary.id">
                <td class="!pl-6">
                  <div class="flex items-center gap-3">
                    <span class="flex size-10 shrink-0 items-center justify-center rounded-field border border-line text-primary"><AppIcon name="description" /></span>
                    <div class="min-w-0">
                      <p class="max-w-xs truncate font-semibold">{{ documentOf(summary)?.title }}</p>
                      <p class="mt-0.5 flex flex-wrap items-center gap-2 text-xs text-ink-2">
                        <span v-if="courseName(documentOf(summary)?.course_id)" class="chip border border-line !bg-transparent">{{ courseName(documentOf(summary)?.course_id) }}</span>
                        Tạo: {{ formatRelative(summary.created_at) }}
                      </p>
                    </div>
                  </div>
                </td>
                <td><p class="font-medium">{{ wordCount(summary.content) }} từ</p><p class="text-xs text-ink-2">{{ SUMMARY_TYPE_LABELS[summary.summary_type] ?? summary.summary_type }}</p></td>
                <td><span class="chip border border-line !bg-transparent py-1 !text-ink"><span class="size-1.5 rounded-full bg-success" />Đã hoàn thành</span></td>
                <td class="!pr-6">
                  <div class="flex items-center justify-end gap-1">
                    <button type="button" class="btn !min-h-9 border border-primary text-primary-strong hover:bg-primary-soft" @click="open(summary)"><AppIcon name="menu_book" :size="18" />Đọc tóm tắt</button>
                    <button type="button" class="btn-icon border border-line" :aria-label="`Tải bản tóm tắt ${documentOf(summary)?.title ?? ''}`" @click="download(summary)"><AppIcon name="download" :size="18" /></button>
                    <RowMenu :label="`Thao tác với bản tóm tắt ${documentOf(summary)?.title ?? ''}`">
                      <button type="button" class="text-danger" @click="deleting = summary"><AppIcon name="delete" :size="18" />Xóa bản tóm tắt</button>
                    </RowMenu>
                  </div>
                </td>
              </tr>
              <tr v-if="!visibleSummaries.length && !generating"><td colspan="4" class="text-center text-ink-2">Không có bản tóm tắt phù hợp.</td></tr>
            </tbody>
          </table>
        </div>
        <p v-if="documents.length > MAX_DOCUMENTS_SCANNED" class="mt-2 text-xs text-ink-2">Đang hiển thị bản tóm tắt của {{ MAX_DOCUMENTS_SCANNED }} tài liệu đầu tiên.</p>
      </AsyncState>
    </section>

    <section v-if="active" class="card mt-10 !p-8" aria-labelledby="summary-preview">
      <div class="flex flex-wrap items-center justify-between gap-3 border-b border-line pb-5">
        <div class="flex min-w-0 items-center gap-3">
          <span class="flex size-11 shrink-0 items-center justify-center rounded-full border border-line text-ink-2"><AppIcon name="description" /></span>
          <div class="min-w-0">
            <h2 id="summary-preview" class="flex flex-wrap items-center gap-2 text-xl font-semibold">
              <span class="truncate">{{ documentOf(active)?.title }}</span>
              <span class="chip border border-line !bg-transparent">Bản xem trước</span>
            </h2>
            <p class="text-xs text-ink-2">Hoàn thành lúc {{ formatTime(active.created_at) }} • {{ SUMMARY_TYPE_LABELS[active.summary_type] ?? active.summary_type }}</p>
          </div>
        </div>
        <div class="flex flex-wrap gap-2">
          <button type="button" class="btn btn-muted" @click="copy"><AppIcon name="content_copy" :size="18" />Sao chép văn bản</button>
          <button type="button" class="btn btn-primary !shadow-none" @click="download(active)"><AppIcon name="download" :size="18" />Tải bản tóm tắt</button>
        </div>
      </div>
      <div class="mt-6 space-y-3 rounded-card border border-line p-6 text-sm">
        <template v-for="(block, index) in activeBlocks" :key="index">
          <h3 v-if="block.kind === 'heading'" class="flex items-center gap-2 pt-3 font-semibold tracking-wide uppercase first:pt-0"><AppIcon name="checklist" :size="20" class="text-primary" />{{ block.text }}</h3>
          <p v-else-if="block.kind === 'bullet'" class="flex gap-3 text-ink-2"><span class="mt-2 size-1.5 shrink-0 rounded-full bg-primary" aria-hidden="true" />{{ block.text }}</p>
          <p v-else class="text-ink-2">{{ block.text }}</p>
        </template>
      </div>
    </section>
  </AsyncState>

  <ConfirmDialog
    :open="Boolean(deleting)"
    title="Xóa bản tóm tắt"
    message="Xóa bản tóm tắt này? Thao tác này không thể hoàn tác."
    :busy="deleteBusy"
    @close="deleting = null"
    @confirm="confirmDelete"
  />
</template>
