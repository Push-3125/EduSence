<script setup lang="ts">
import { computed, onMounted, ref, watch } from 'vue'
import { useRoute } from 'vue-router'

import { apiRequest } from '@/api/client'
import type { Schemas } from '@/api/schema'
import AppIcon from '@/components/common/AppIcon.vue'
import AsyncState from '@/components/common/AsyncState.vue'
import ConfirmDialog from '@/components/common/ConfirmDialog.vue'
import PageHeader from '@/components/common/PageHeader.vue'
import ProgressBar from '@/components/common/ProgressBar.vue'
import ProgressRing from '@/components/common/ProgressRing.vue'
import { useAsync } from '@/composables/useAsync'
import { useConfirmAction } from '@/composables/useConfirmAction'
import { useCourses } from '@/composables/useCourses'
import { useJobPolling } from '@/composables/useJobPolling'
import { useToast } from '@/composables/useToast'
import SummariesTable from '@/features/summaries/components/SummariesTable.vue'
import SummaryReaderCard from '@/features/summaries/components/SummaryReaderCard.vue'
import { downloadText } from '@/utils/download'
import { errorMessage, formatBytes } from '@/utils/format'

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

const documentsState = useAsync(async (signal) => {
  const response = await apiRequest('/api/v1/documents', 'get', {
    query: { status: 'embedded', limit: 100 },
    signal,
  })
  return response.data.items
})
const documents = computed(() => documentsState.data.value ?? [])
const documentsLoading = documentsState.loading
const documentsError = documentsState.error

const documentId = ref(typeof route.query.document === 'string' ? route.query.document : '')
const summaryType = ref('general')
const selectedDoc = computed(() => documents.value.find((doc) => doc.id === documentId.value))

const summariesState = useAsync(async (signal) => {
  const scanned = documents.value.slice(0, MAX_DOCUMENTS_SCANNED)
  const targetIds = new Set(scanned.map((d) => d.id))
  if (documentId.value && !targetIds.has(documentId.value)) {
    const extra = documents.value.find((d) => d.id === documentId.value)
    if (extra) scanned.push(extra)
  }
  const lists = await Promise.all(
    scanned.map(async (doc) => {
      const response = await apiRequest('/api/v1/documents/{document_id}/summaries', 'get', {
        path: { document_id: doc.id },
        signal,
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

watch(documents, (list) => {
  if (!documentId.value && list[0]) documentId.value = list[0].id
  void summariesState.run()
})

watch(documentId, (nextId) => {
  const index = documents.value.findIndex((d) => d.id === nextId)
  if (index >= MAX_DOCUMENTS_SCANNED) void summariesState.run()
})

const active = ref<Summary | null>(null)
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
    let createdSummaryId: string | null = null
    if ('status' in data) {
      const job = await jobs.wait(data.id, (update) => {
        jobProgress.value = update.progress_percent ?? 0
      })
      if (job.status === 'failed' || job.status === 'cancelled') {
        generateError.value = 'AI chưa thể tóm tắt tài liệu này. Vui lòng thử lại sau.'
        return
      }
      if (typeof job.result_payload?.summary_id === 'string') {
        createdSummaryId = job.result_payload.summary_id
      }
    } else if ('id' in data) {
      createdSummaryId = data.id
    }
    toast.success('Đã tạo bản tóm tắt.')
    await summariesState.run()
    if (createdSummaryId) {
      const match = summaries.value.find((s) => s.id === createdSummaryId)
      if (match) {
        active.value = match
      } else {
        const { data: fetched } = await apiRequest('/api/v1/summaries/{summary_id}', 'get', {
          path: { summary_id: createdSummaryId },
        })
        active.value = fetched
      }
    } else {
      active.value = summaries.value.find((s) => s.document_id === documentId.value) ?? null
    }
  } catch (caught) {
    generateError.value = errorMessage(caught)
  } finally {
    generating.value = false
  }
}

async function open(summary: Summary): Promise<void> {
  try {
    const { data } = await apiRequest('/api/v1/summaries/{summary_id}', 'get', {
      path: { summary_id: summary.id },
    })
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
  <PageHeader
    eyebrow="Tổng hợp tri thức AI"
    title="Tóm tắt tài liệu"
    description="Trích xuất các ý chính và định nghĩa quan trọng từ giáo trình đã lập chỉ mục."
  >
    <template #actions>
      <RouterLink to="/documents" class="btn btn-muted btn-sm">
        <AppIcon name="folder" :size="16" />Thư viện tài liệu
      </RouterLink>
    </template>
  </PageHeader>

  <AsyncState
    :loading="documentsLoading"
    :error="documentsError"
    :empty="!documents.length"
    empty-icon="summarize"
    empty-title="Chưa có tài liệu sẵn sàng cho AI"
    empty-hint="Tải tài liệu lên và đợi hệ thống lập chỉ mục (trạng thái Sẵn sàng) để tạo bản tóm tắt."
    @retry="documentsState.run"
  >
    <template #empty-action>
      <RouterLink to="/documents" class="btn btn-primary mt-3">Đến Tài liệu</RouterLink>
    </template>

    <div class="grid gap-5 lg:grid-cols-[2fr_1fr]">
      <section class="card">
        <form class="space-y-4" @submit.prevent="generate">
          <div>
            <div class="flex items-center justify-between gap-2">
              <label class="field-label" for="summary-document">Chọn tài liệu học phần</label>
              <RouterLink to="/documents" class="mb-1.5 inline-flex items-center gap-1 text-xs font-extrabold text-primary-strong hover:underline">
                <AppIcon name="upload_file" :size="14" />Tải tệp mới
              </RouterLink>
            </div>
            <select id="summary-document" v-model="documentId" class="field-input" required>
              <option v-for="doc in documents" :key="doc.id" :value="doc.id">{{ doc.title }}</option>
            </select>
          </div>

          <fieldset>
            <legend class="field-label">Định dạng & chiều sâu tóm tắt</legend>
            <div class="grid gap-3 sm:grid-cols-3">
              <label
                v-for="option in TYPES"
                :key="option.value"
                class="flex cursor-pointer items-start gap-2.5 rounded-2xl border p-3.5 text-sm transition-colors shadow-2xs"
                :class="summaryType === option.value ? 'border-primary bg-primary-soft text-primary-strong ring-1 ring-primary' : 'border-line bg-card hover:bg-muted/60'"
              >
                <input v-model="summaryType" type="radio" name="summary-type" :value="option.value" class="mt-0.5 size-4 shrink-0 accent-primary" />
                <span>
                  <span class="block font-extrabold text-ink">{{ option.label }}</span>
                  <span class="text-xs font-medium text-ink-2">{{ option.hint }}</span>
                </span>
              </label>
            </div>
          </fieldset>

          <div v-if="generating" aria-live="polite">
            <p class="mb-1.5 text-xs font-bold text-ink-2">AI đang tóm tắt tài liệu...</p>
            <ProgressBar :value="jobProgress" label="Tiến độ tóm tắt" />
          </div>
          <p v-if="generateError" class="rounded-2xl border-2 border-danger/30 bg-danger-soft p-3 text-sm font-semibold text-danger" role="alert">{{ generateError }}</p>

          <div class="flex flex-wrap items-center justify-between gap-3 border-t border-line pt-3">
            <p class="flex items-center gap-1.5 text-xs font-medium text-ink-2">
              <AppIcon name="info" :size="16" class="text-primary" />Tính vào hạn mức sử dụng AI trong ngày.
            </p>
            <button type="submit" class="btn btn-primary" :disabled="generating || !documentId">
              <AppIcon name="auto_fix_high" :size="18" />
              {{ generating ? 'Đang xử lý...' : 'Tạo bản tóm tắt' }}
            </button>
          </div>
        </form>
      </section>

      <aside class="card flex flex-col justify-between" aria-labelledby="doc-info-title">
        <div>
          <div class="flex items-center justify-between border-b border-line pb-3">
            <h2 id="doc-info-title" class="text-sm font-extrabold text-ink">Thông tin tài liệu</h2>
            <span class="flex size-8 items-center justify-center rounded-full bg-primary-soft text-primary">
              <AppIcon name="query_stats" :size="18" />
            </span>
          </div>
          <template v-if="selectedDoc">
            <div class="mt-4 flex items-center justify-between gap-3">
              <div class="min-w-0 text-xs font-semibold text-ink-2">
                <p>Đoạn đã lập chỉ mục</p>
                <p class="text-xl font-extrabold text-primary tabular-nums">
                  {{ selectedDoc.chunks_processed ?? 0 }}/{{ selectedDoc.total_chunks ?? 0 }}
                </p>
              </div>
              <ProgressRing
                :value="selectedDoc.total_chunks ? ((selectedDoc.chunks_processed ?? 0) / selectedDoc.total_chunks) * 100 : 0"
                label="Đoạn đã lập chỉ mục"
              />
            </div>
            <dl class="mt-4 space-y-1.5 border-t border-line pt-3 text-xs">
              <div class="flex justify-between gap-2"><dt class="font-medium text-ink-2">Số trang</dt><dd class="font-extrabold text-ink tabular-nums">{{ selectedDoc.page_count ?? 'Chưa rõ' }}</dd></div>
              <div class="flex justify-between gap-2"><dt class="font-medium text-ink-2">Dung lượng</dt><dd class="font-extrabold text-ink tabular-nums">{{ formatBytes(selectedDoc.file_size_bytes) }}</dd></div>
              <div v-if="courseName(selectedDoc.course_id)" class="flex justify-between gap-2"><dt class="font-medium text-ink-2">Môn học</dt><dd class="truncate font-extrabold text-ink">{{ courseName(selectedDoc.course_id) }}</dd></div>
            </dl>
          </template>
        </div>
        <p class="mt-4 rounded-2xl border border-line bg-muted/60 p-3 text-xs font-medium text-ink-2">
          Bạn có thể tạo bộ câu hỏi ôn tập từ cùng tài liệu này trong mục <RouterLink to="/questions" class="font-extrabold text-primary-strong hover:underline">Câu hỏi ôn tập</RouterLink>.
        </p>
      </aside>
    </div>

    <section class="mt-8" aria-labelledby="saved-title">
      <div class="mb-4 flex flex-wrap items-center justify-between gap-3">
        <h2 id="saved-title" class="flex items-center gap-2 text-base font-extrabold text-ink">
          Bản tóm tắt đã lưu
          <span class="chip tabular-nums">{{ summaries.length }}</span>
        </h2>
        <div v-if="summaries.length" class="flex flex-wrap items-center gap-2">
          <div class="relative">
            <AppIcon name="search" :size="16" class="absolute top-3 left-3.5 text-ink-3" />
            <input v-model="search" class="field-input w-56 rounded-full pl-9" type="search" placeholder="Tìm theo tên tài liệu..." aria-label="Tìm bản tóm tắt theo tên tài liệu" />
          </div>
          <div class="segmented" role="group" aria-label="Lọc theo loại tóm tắt">
            <button type="button" :aria-pressed="!typeTab" @click="typeTab = ''">Tất cả ({{ summaries.length }})</button>
            <button v-for="option in TYPES" :key="option.value" type="button" :aria-pressed="typeTab === option.value" @click="typeTab = option.value">
              {{ option.label }} ({{ countOf(option.value) }})
            </button>
          </div>
        </div>
      </div>

      <AsyncState
        :loading="summariesLoading"
        :error="summariesError"
        :empty="!summaries.length && !generating"
        empty-icon="description"
        empty-title="Chưa có bản tóm tắt nào"
        empty-hint="Chọn tài liệu ở trên và bấm Tạo bản tóm tắt."
        @retry="summariesState.run"
      >
        <SummariesTable
          :summaries="visibleSummaries"
          :generating="generating"
          :job-progress="jobProgress"
          :selected-doc-title="selectedDoc?.title"
          :summary-type="summaryType"
          :document-of="documentOf"
          :course-name="courseName"
          @open="open"
          @download="download"
          @remove="deleting = $event"
        />
        <p v-if="documents.length > MAX_DOCUMENTS_SCANNED" class="mt-2 text-xs text-ink-2">
          Đang hiển thị bản tóm tắt của {{ MAX_DOCUMENTS_SCANNED }} tài liệu gần nhất (và tài liệu đang chọn).
        </p>
      </AsyncState>
    </section>

    <SummaryReaderCard
      v-if="active"
      :summary="active"
      :document-title="documentOf(active)?.title"
      @copy="copy"
      @download="download"
    />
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
