<script setup lang="ts">
import { computed, onBeforeUnmount, onMounted, ref, watch } from 'vue'
import { useRoute } from 'vue-router'

import { apiRequest } from '@/api/client'
import type { Schemas } from '@/api/schema'
import AppIcon from '@/components/common/AppIcon.vue'
import AsyncState from '@/components/common/AsyncState.vue'
import ConfirmDialog from '@/components/common/ConfirmDialog.vue'
import PageHeader from '@/components/common/PageHeader.vue'
import PaginationBar from '@/components/common/PaginationBar.vue'
import RowMenu from '@/components/common/RowMenu.vue'
import { useAsync } from '@/composables/useAsync'
import { useConfirmAction } from '@/composables/useConfirmAction'
import { useCourses } from '@/composables/useCourses'
import { useToast } from '@/composables/useToast'
import DocumentTagsModal from '@/features/documents/components/DocumentTagsModal.vue'
import DocumentUploadBar from '@/features/documents/components/DocumentUploadBar.vue'
import { formatBytes, formatDate, formatTime } from '@/utils/format'
import { DOCUMENT_STATUS_LABELS, fileKind } from '@/utils/labels'

type DocumentItem = Schemas['DocumentData']

const PAGE_SIZE = 20
const REFRESH_MS = 4000
const STALLED_PENDING_MS = 30_000

const route = useRoute()
const toast = useToast()
const { courses, courseName, run: loadCourses } = useCourses()

const search = ref(typeof route.query.q === 'string' ? route.query.q : '')
const courseFilter = ref(typeof route.query.course === 'string' ? route.query.course : '')
const sortBy = ref('created_at')
const skip = ref(0)
const searchInput = ref<HTMLInputElement | null>(null)
const uploadBar = ref<InstanceType<typeof DocumentUploadBar> | null>(null)
const uploading = ref(false)
const tagDoc = ref<DocumentItem | null>(null)

function listQuery() {
  return {
    q: search.value.trim() || null,
    course_id: courseFilter.value || null,
    sort_by: sortBy.value,
    sort_order: sortBy.value === 'title' ? 'asc' : 'desc',
    skip: skip.value,
    limit: PAGE_SIZE,
  }
}

const { data, loading, error, run } = useAsync(async (signal) => {
  const response = await apiRequest('/api/v1/documents', 'get', { query: listQuery(), signal })
  return response.data
})

const overview = useAsync(async (signal) => {
  const response = await apiRequest('/api/v1/documents', 'get', { query: { limit: 100 }, signal })
  return response.data
})

const allDocuments = computed(() => overview.data.value?.items ?? [])
const totalDocuments = computed(() => overview.data.value?.total ?? 0)
const documents = computed(() => data.value?.items ?? [])
const readyCount = computed(() => allDocuments.value.filter((doc) => doc.status === 'embedded').length)
const readyPercent = computed(() => (allDocuments.value.length ? Math.round((readyCount.value / allDocuments.value.length) * 100) : 0))
const totalChunks = computed(() => allDocuments.value.reduce((total, doc) => total + (doc.total_chunks ?? 0), 0))
const usedBytes = computed(() => allDocuments.value.reduce((total, doc) => total + doc.file_size_bytes, 0))
const courseTabs = computed(() =>
  courses.value
    .map((course) => ({ id: course.id, name: course.name, count: allDocuments.value.filter((doc) => doc.course_id === course.id).length }))
    .filter((tab) => tab.count > 0 || tab.id === courseFilter.value),
)
const hasFilters = computed(() => Boolean(search.value.trim() || courseFilter.value))
const currentPage = computed(() => Math.floor(skip.value / PAGE_SIZE) + 1)
const totalPages = computed(() => Math.max(1, Math.ceil((data.value?.total ?? 0) / PAGE_SIZE)))

const hasStalledPending = computed(() => {
  const now = Date.now()
  return documents.value.some(
    (doc) => doc.status === 'pending' && now - new Date(doc.created_at).getTime() > STALLED_PENDING_MS,
  )
})

let searchTimer: ReturnType<typeof setTimeout> | undefined
watch(search, () => {
  clearTimeout(searchTimer)
  searchTimer = setTimeout(() => {
    skip.value = 0
    void run()
  }, 300)
})
watch([courseFilter, sortBy], () => {
  skip.value = 0
  void run()
})

function changePage(page: number): void {
  skip.value = (page - 1) * PAGE_SIZE
  void run()
}

async function reload(): Promise<void> {
  await Promise.all([run(), overview.run()])
}

function focusSearch(event: KeyboardEvent): void {
  if ((event.ctrlKey || event.metaKey) && event.key.toLowerCase() === 'k') {
    event.preventDefault()
    searchInput.value?.focus()
  }
}

let refreshTimer: ReturnType<typeof setInterval> | undefined
onMounted(() => {
  void reload()
  void loadCourses()
  window.addEventListener('keydown', focusSearch)
  refreshTimer = setInterval(async () => {
    const activeProcessing = documents.value.filter((doc) => ['pending', 'processing'].includes(doc.status))
    if (document.hidden || !activeProcessing.length) return
    try {
      const response = await apiRequest('/api/v1/documents', 'get', { query: listQuery() })
      const stillProcessing = response.data.items.filter((doc) => ['pending', 'processing'].includes(doc.status))
      data.value = response.data
      if (stillProcessing.length !== activeProcessing.length) {
        void overview.run()
      }
    } catch {
      // Transient polling errors do not replace the visible table.
    }
  }, REFRESH_MS)
})
onBeforeUnmount(() => {
  clearInterval(refreshTimer)
  clearTimeout(searchTimer)
  window.removeEventListener('keydown', focusSearch)
})

async function upload(file: File, courseId: string): Promise<void> {
  uploading.value = true
  try {
    await apiRequest('/api/v1/documents/upload', 'post', {
      form: { file, title: file.name, course_id: courseId || null },
    })
    toast.success('Đã tải lên. Tài liệu đang được xử lý.')
    await reload()
  } catch (caught) {
    toast.error(caught)
  } finally {
    uploading.value = false
  }
}

async function openFile(doc: DocumentItem): Promise<void> {
  try {
    const { data: detail } = await apiRequest('/api/v1/documents/{document_id}', 'get', {
      path: { document_id: doc.id },
    })
    if (detail.download_url) window.open(detail.download_url, '_blank', 'noopener')
  } catch (caught) {
    toast.error(caught)
  }
}

const { target: deleting, busy: deleteBusy, confirm: confirmDelete } = useConfirmAction<DocumentItem>({
  action: (doc) => apiRequest('/api/v1/documents/{document_id}', 'delete', { path: { document_id: doc.id } }),
  after: reload,
  successMessage: 'Đã xóa tài liệu.',
})
</script>

<template>
  <PageHeader
    eyebrow="Thư viện học liệu"
    title="Tài liệu học tập"
    description="Kho lưu trữ bài giảng, giáo trình và tài liệu nghiên cứu được đồng bộ với Trợ lý AI."
  >
    <template #actions>
      <RouterLink to="/summaries" class="btn btn-soft"><AppIcon name="summarize" :size="18" />Tóm tắt AI</RouterLink>
      <button type="button" class="btn btn-primary" :disabled="uploading" @click="uploadBar?.triggerFileSelect()">
        <AppIcon name="upload_file" :size="18" />
        Tải tài liệu lên
      </button>
    </template>
  </PageHeader>

  <DocumentUploadBar
    ref="uploadBar"
    :courses="courses"
    :uploading="uploading"
    :total-documents="totalDocuments"
    :ready-count="readyCount"
    :sampled-count="allDocuments.length"
    :ready-percent="readyPercent"
    :total-chunks="totalChunks"
    :used-bytes="usedBytes"
    @upload="upload"
  />

  <div v-if="hasStalledPending" class="mb-4 flex items-center gap-3 rounded-2xl border-2 border-warning/40 bg-warning-soft p-3.5 text-xs font-bold text-warning" role="status">
    <AppIcon name="hourglass_top" :size="18" />
    <span>Một số tài liệu đang chờ tiến trình xử lý nền (Celery worker) của máy chủ lập chỉ mục. Bạn vẫn có thể mở xem tệp gốc ngay bây giờ.</span>
  </div>

  <div class="mb-5 flex flex-wrap items-center justify-between gap-3">
    <div class="relative min-w-64 flex-1 max-w-md">
      <AppIcon name="search" :size="18" class="absolute top-3 left-4 text-ink-3" />
      <input
        ref="searchInput"
        v-model="search"
        class="field-input rounded-full pr-16 pl-11"
        type="search"
        placeholder="Tìm theo tên tài liệu..."
        aria-label="Tìm tài liệu"
        aria-keyshortcuts="Control+K"
      />
      <span class="chip chip-muted absolute top-2.5 right-3 hidden sm:inline-flex">Ctrl K</span>
    </div>

    <div class="flex flex-wrap items-center gap-2">
      <div class="segmented" role="group" aria-label="Lọc theo môn học">
        <button type="button" :aria-pressed="!courseFilter" @click="courseFilter = ''">Tất cả ({{ totalDocuments }})</button>
        <button v-for="tab in courseTabs" :key="tab.id" type="button" :aria-pressed="courseFilter === tab.id" @click="courseFilter = tab.id">
          {{ tab.name }} ({{ tab.count }})
        </button>
      </div>
      <label class="flex items-center gap-1.5">
        <span class="sr-only">Sắp xếp</span>
        <select v-model="sortBy" class="field-input w-40 rounded-full">
          <option value="created_at">Mới tải lên</option>
          <option value="title">Theo tên</option>
          <option value="file_size_bytes">Theo dung lượng</option>
        </select>
      </label>
    </div>
  </div>

  <AsyncState
    :loading="loading"
    :error="error"
    :empty="!documents.length"
    empty-icon="folder_open"
    :empty-title="hasFilters ? 'Không tìm thấy tài liệu phù hợp' : 'Chưa có tài liệu nào'"
    :empty-hint="hasFilters ? 'Thử đổi từ khóa hoặc bộ lọc.' : 'Tải lên giáo trình hoặc slide để bắt đầu hỏi AI.'"
    :rows="5"
    @retry="run"
  >
    <div class="card overflow-x-auto !p-0">
      <table class="data-table min-w-[760px]">
        <thead>
          <tr>
            <th scope="col">Tên tệp & danh mục</th>
            <th scope="col">Định dạng</th>
            <th scope="col">Ngày tải lên</th>
            <th scope="col">Trạng thái</th>
            <th scope="col" class="text-right">Thao tác</th>
          </tr>
        </thead>
        <tbody>
          <tr v-for="doc in documents" :key="doc.id">
            <td>
              <div class="flex items-center gap-3.5">
                <span class="flex size-10 shrink-0 items-center justify-center rounded-2xl" :class="doc.file_type.includes('pdf') ? 'bg-danger-soft text-danger' : 'bg-primary-soft text-primary'">
                  <AppIcon :name="fileKind(doc.file_type).icon" :size="20" />
                </span>
                <div class="min-w-0">
                  <button type="button" class="max-w-xs cursor-pointer truncate text-left font-extrabold text-ink hover:text-primary hover:underline" @click="openFile(doc)">{{ doc.title }}</button>
                  <div class="mt-1 flex flex-wrap gap-1.5">
                    <span v-if="courseName(doc.course_id)" class="rounded-md bg-primary-soft px-2 py-0.5 text-[10px] font-extrabold tracking-wider text-primary-strong uppercase">{{ courseName(doc.course_id) }}</span>
                    <span v-for="tag in (doc.tags ?? []).slice(0, 2)" :key="tag" class="chip chip-muted">{{ tag }}</span>
                  </div>
                </div>
              </div>
            </td>
            <td class="tabular-nums">
              <p class="font-extrabold text-ink">{{ fileKind(doc.file_type).label }}</p>
              <p class="text-xs font-semibold text-ink-2">{{ formatBytes(doc.file_size_bytes) }}</p>
            </td>
            <td class="tabular-nums">
              <p class="font-bold text-ink">{{ formatDate(doc.created_at) }}</p>
              <p class="text-xs font-semibold text-ink-2">{{ formatTime(doc.created_at) }}</p>
            </td>
            <td>
              <span class="chip" :class="{ 'chip-success': doc.status === 'embedded', 'chip-danger': doc.status === 'failed', 'chip-warning': ['pending', 'processing'].includes(doc.status) }">
                <AppIcon :name="doc.status === 'embedded' ? 'check_circle' : doc.status === 'failed' ? 'error' : 'hourglass_top'" :size="14" />
                {{ DOCUMENT_STATUS_LABELS[doc.status] ?? doc.status }}
              </span>
            </td>
            <td>
              <div class="flex items-center justify-end gap-1.5">
                <RouterLink v-if="doc.status === 'embedded'" :to="{ path: '/chat', query: { document: doc.id } }" class="btn btn-soft btn-sm">
                  <AppIcon name="smart_toy" :size="16" />Hỏi AI
                </RouterLink>
                <RowMenu :label="`Thao tác với ${doc.title}`">
                  <button type="button" @click="openFile(doc)"><AppIcon name="open_in_new" :size="18" />Mở tệp</button>
                  <RouterLink v-if="doc.status === 'embedded'" :to="{ path: '/summaries', query: { document: doc.id } }"><AppIcon name="summarize" :size="18" />Tóm tắt</RouterLink>
                  <button type="button" @click="tagDoc = doc"><AppIcon name="sell" :size="18" />Quản lý thẻ</button>
                  <button type="button" class="text-danger" @click="deleting = doc"><AppIcon name="delete" :size="18" />Xóa tài liệu</button>
                </RowMenu>
              </div>
            </td>
          </tr>
        </tbody>
      </table>
      <PaginationBar v-if="data && data.total > PAGE_SIZE" :page="currentPage" :total-pages="totalPages" :summary="`Tổng số ${data.total} tài liệu`" @change="changePage" />
    </div>
  </AsyncState>

  <DocumentTagsModal :document="tagDoc" @close="tagDoc = null" @updated="run" />

  <ConfirmDialog
    :open="Boolean(deleting)"
    title="Xóa tài liệu"
    :message="`Xóa “${deleting?.title}”? Bản tóm tắt và dữ liệu AI của tài liệu cũng có thể bị xóa.`"
    :busy="deleteBusy"
    @close="deleting = null"
    @confirm="confirmDelete"
  />
</template>
