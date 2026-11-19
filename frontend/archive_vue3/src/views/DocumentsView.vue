<script setup lang="ts">
import { computed, onBeforeUnmount, onMounted, ref, watch } from 'vue'
import { useRoute } from 'vue-router'

import { apiRequest } from '@/api/client'
import type { Schemas } from '@/api/schema'
import AppIcon from '@/components/common/AppIcon.vue'
import AsyncState from '@/components/common/AsyncState.vue'
import ConfirmDialog from '@/components/common/ConfirmDialog.vue'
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
const tagFilter = ref('')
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
    tag_id: tagFilter.value || null,
    sort_by: sortBy.value,
    sort_order: sortBy.value === 'title' ? 'asc' : 'desc',
    skip: skip.value,
    limit: PAGE_SIZE,
  }
}

const tagsState = useAsync(async (signal) => {
  const response = await apiRequest('/api/v1/tags', 'get', { signal })
  return response.data.items
})
const allTags = computed(() => tagsState.data.value ?? [])

function filterByTagName(tagName: string): void {
  const match = allTags.value.find((t) => t.name.toLowerCase() === tagName.toLowerCase())
  if (match) {
    tagFilter.value = match.id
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
const hasFilters = computed(() => Boolean(search.value.trim() || courseFilter.value || tagFilter.value))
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
watch([courseFilter, sortBy, tagFilter], () => {
  skip.value = 0
  void run()
})

function changePage(page: number): void {
  skip.value = (page - 1) * PAGE_SIZE
  void run()
}

async function reload(): Promise<void> {
  await Promise.all([run(), overview.run(), tagsState.run()])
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
  <div class="space-y-6">
    <div class="grid grid-cols-1 lg:grid-cols-12 gap-5 items-start">
      <!-- ================================================================= -->
      <!-- CỘT 1 (NGOÀI CÙNG BÊN TRÁI): KHO TÀI LIỆU & BỘ LỌC PHÂN LOẠI      -->
      <!-- ================================================================= -->
      <aside class="lg:col-span-3 xl:col-span-3 flex flex-col gap-4">
        <div class="bg-card rounded-2xl border border-line p-4 shadow-xs space-y-4">
          <!-- Header with Upload trigger -->
          <div class="flex items-center justify-between gap-2">
            <div class="flex items-center gap-2 min-w-0">
              <AppIcon name="folder_open" :size="20" class="text-primary shrink-0" />
              <h2 class="text-sm font-bold text-ink truncate">Kho tài liệu</h2>
              <span class="rounded-full bg-primary-soft text-primary px-2 py-0.5 text-xs font-bold">
                {{ totalDocuments }}
              </span>
            </div>

            <button
              type="button"
              class="inline-flex items-center gap-1.5 rounded-xl bg-primary px-3 py-1.5 text-xs font-semibold text-white shadow-xs hover:bg-primary-hover transition-colors cursor-pointer shrink-0"
              :disabled="uploading"
              @click="uploadBar?.triggerFileSelect()"
            >
              <AppIcon name="upload_file" :size="15" />
              <span>Tải lên</span>
            </button>
          </div>

          <!-- Search Input -->
          <div class="relative">
            <AppIcon name="search" :size="16" class="pointer-events-none absolute top-2.5 left-3 text-ink-3" />
            <input
              ref="searchInput"
              v-model="search"
              type="search"
              placeholder="Tìm theo tên tài liệu..."
              class="h-9 w-full rounded-xl border border-line bg-muted/40 pr-3 pl-8 text-xs text-ink placeholder:text-ink-3 outline-none focus:border-primary focus:bg-card transition-colors"
            />
          </div>

          <!-- Storage Usage Card (MinIO Object Storage) -->
          <div class="rounded-xl border border-line/60 bg-surface/60 p-3 space-y-2 text-xs">
            <div class="flex items-center justify-between font-semibold">
              <span class="text-ink-3">Dung lượng đã dùng:</span>
              <strong class="text-ink font-bold">{{ formatBytes(usedBytes) }}</strong>
            </div>
            <div class="h-2 w-full rounded-full bg-muted overflow-hidden">
              <div
                class="h-full bg-primary rounded-full transition-all duration-300"
                :style="{ width: `${Math.min(100, Math.round((usedBytes / (5 * 1024 * 1024 * 1024)) * 100))}%` }"
              />
            </div>
            <p class="text-[10px] text-ink-3">Giới hạn lưu trữ cá nhân: 5.0 GB</p>
          </div>

          <!-- AI Grounding Readiness (Semantic success tokens per DESIGN.md) -->
          <div class="rounded-xl border border-success/30 bg-success-soft/60 p-3 text-xs space-y-1">
            <div class="flex items-center justify-between font-bold text-success">
              <span class="flex items-center gap-1.5">
                <AppIcon name="check_circle" :size="14" class="text-success" />
                <span>Sẵn sàng cho AI:</span>
              </span>
              <span>{{ readyPercent }}%</span>
            </div>
            <p class="text-[11px] text-ink-2">
              {{ readyCount }}/{{ allDocuments.length }} tài liệu đã hoàn tất phân tích vector embedding.
            </p>
          </div>

          <!-- Filter by Course -->
          <div class="space-y-2">
            <p class="text-[11px] font-bold uppercase tracking-wider text-ink-3">Lọc theo môn học</p>
            <div class="max-h-48 overflow-y-auto space-y-1 pr-1 text-xs">
              <button
                type="button"
                class="w-full flex items-center justify-between px-2.5 py-1.5 rounded-lg font-medium transition-colors cursor-pointer text-left"
                :class="!courseFilter ? 'bg-primary-soft text-primary font-bold' : 'text-ink-2 hover:bg-muted'"
                @click="courseFilter = ''"
              >
                <span>Tất cả tài liệu</span>
                <span class="text-ink-3 font-semibold">{{ totalDocuments }}</span>
              </button>
              <button
                v-for="tab in courseTabs"
                :key="tab.id"
                type="button"
                class="w-full flex items-center justify-between px-2.5 py-1.5 rounded-lg font-medium transition-colors cursor-pointer text-left"
                :class="courseFilter === tab.id ? 'bg-primary-soft text-primary font-bold' : 'text-ink-2 hover:bg-muted'"
                @click="courseFilter = tab.id"
              >
                <span class="truncate pr-2">{{ tab.name }}</span>
                <span class="text-ink-3 font-semibold shrink-0">{{ tab.count }}</span>
              </button>
            </div>
          </div>

          <!-- Sort options -->
          <div class="space-y-1 pt-2 border-t border-line/60">
            <p class="text-[11px] font-bold uppercase tracking-wider text-ink-3">Sắp xếp tài liệu</p>
            <select
              v-model="sortBy"
              class="w-full rounded-xl border border-line bg-surface px-3 py-1.5 text-xs font-semibold text-ink outline-none focus:border-primary cursor-pointer"
            >
              <option value="created_at">Mới tải lên nhất</option>
              <option value="title">Theo tên A - Z</option>
              <option value="file_size_bytes">Theo dung lượng tệp</option>
            </select>
          </div>
        </div>

        <RouterLink
          to="/summaries"
          class="rounded-2xl border border-line bg-card p-3.5 flex items-center justify-between hover:border-primary/40 transition-colors shadow-xs"
        >
          <div class="flex items-center gap-2.5 text-xs font-bold text-ink">
            <AppIcon name="auto_awesome" :size="18" class="text-primary" />
            <span>Xem tóm tắt AI chuyên sâu</span>
          </div>
          <AppIcon name="arrow_forward" :size="16" class="text-ink-3" />
        </RouterLink>
      </aside>

      <!-- ================================================================= -->
      <!-- CỘT 2 (NỘI DUNG CHÍNH): THANH TẢI LÊN & BẢNG TÀI LIỆU             -->
      <!-- ================================================================= -->
      <main class="lg:col-span-9 xl:col-span-9 flex flex-col gap-4">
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

        <div v-if="hasStalledPending" class="flex items-center gap-3 rounded-2xl border-2 border-warning/40 bg-warning-soft p-3.5 text-xs font-bold text-warning" role="status">
          <AppIcon name="hourglass_top" :size="18" />
          <span>Một số tài liệu đang chờ tiến trình xử lý nền (Celery worker) của máy chủ lập chỉ mục. Bạn vẫn có thể mở xem tệp gốc ngay bây giờ.</span>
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
                          <button
                            v-for="tag in (doc.tags ?? []).slice(0, 3)"
                            :key="tag"
                            type="button"
                            class="chip chip-muted cursor-pointer transition-colors hover:border-primary hover:text-primary"
                            :title="`Lọc tài liệu theo thẻ ${tag}`"
                            @click.stop="filterByTagName(tag)"
                          >
                            {{ tag }}
                          </button>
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
      </main>
    </div>

    <DocumentTagsModal :document="tagDoc" @close="tagDoc = null" @updated="run" />

    <ConfirmDialog
      :open="Boolean(deleting)"
      title="Xóa tài liệu"
      :message="`Xóa “${deleting?.title}”? Bản tóm tắt và dữ liệu AI của tài liệu cũng có thể bị xóa.`"
      :busy="deleteBusy"
      @close="deleting = null"
      @confirm="confirmDelete"
    />
  </div>
</template>
