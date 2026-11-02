<script setup lang="ts">
import { computed, onBeforeUnmount, onMounted, ref, watch } from 'vue'
import { useRoute } from 'vue-router'

import { apiRequest } from '@/api/client'
import type { Schemas } from '@/api/schema'
import AppIcon from '@/components/common/AppIcon.vue'
import AsyncState from '@/components/common/AsyncState.vue'
import ConfirmDialog from '@/components/common/ConfirmDialog.vue'
import ModalDialog from '@/components/common/ModalDialog.vue'
import PaginationBar from '@/components/common/PaginationBar.vue'
import RowMenu from '@/components/common/RowMenu.vue'
import { useAsync } from '@/composables/useAsync'
import { useConfirmAction } from '@/composables/useConfirmAction'
import { useCourses } from '@/composables/useCourses'
import { useToast } from '@/composables/useToast'
import { validateUpload } from '@/utils/documents'
import { formatBytes, formatDate, formatNumber, formatTime } from '@/utils/format'
import { DOCUMENT_STATUS_LABELS, fileKind } from '@/utils/labels'

type DocumentItem = Schemas['DocumentData']

const PAGE_SIZE = 20
const REFRESH_MS = 4000

const route = useRoute()
const toast = useToast()
const { courses, courseName, run: loadCourses } = useCourses()

const search = ref(typeof route.query.q === 'string' ? route.query.q : '')
const courseFilter = ref(typeof route.query.course === 'string' ? route.query.course : '')
const sortBy = ref('created_at')
const skip = ref(0)
const searchInput = ref<HTMLInputElement | null>(null)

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

const { data, loading, error, run } = useAsync(async () => {
  const response = await apiRequest('/api/v1/documents', 'get', { query: listQuery() })
  return response.data
})

// Counts for the tabs and the index card must not change with the active filter.
const overview = useAsync(async () => {
  const response = await apiRequest('/api/v1/documents', 'get', { query: { limit: 100 } })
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

// Keep rows fresh while the worker ingests documents, without flashing the skeleton.
let refreshTimer: ReturnType<typeof setInterval> | undefined
onMounted(() => {
  void reload()
  void loadCourses()
  window.addEventListener('keydown', focusSearch)
  refreshTimer = setInterval(async () => {
    if (document.hidden || !documents.value.some((doc) => ['pending', 'processing'].includes(doc.status))) return
    try {
      const response = await apiRequest('/api/v1/documents', 'get', { query: listQuery() })
      data.value = response.data
    } catch {
      // The next tick retries; a page-level error would hide the list for a transient failure.
    }
  }, REFRESH_MS)
})
onBeforeUnmount(() => {
  clearInterval(refreshTimer)
  clearTimeout(searchTimer)
  window.removeEventListener('keydown', focusSearch)
})

const uploadCourse = ref('')
const uploading = ref(false)
const dragging = ref(false)
const uploadError = ref('')
const fileInput = ref<HTMLInputElement | null>(null)

async function upload(files: FileList | null | undefined): Promise<void> {
  const file = files?.[0]
  if (!file) return
  const problem = validateUpload(file)
  if (problem) {
    uploadError.value = problem
    return
  }
  uploadError.value = ''
  uploading.value = true
  try {
    await apiRequest('/api/v1/documents/upload', 'post', {
      form: { file, title: file.name, course_id: uploadCourse.value || null },
    })
    toast.success('Đã tải lên. Tài liệu đang được xử lý.')
    await reload()
  } catch (caught) {
    toast.error(caught)
  } finally {
    uploading.value = false
    if (fileInput.value) fileInput.value.value = ''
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

const tagDoc = ref<DocumentItem | null>(null)
const docTags = ref<Schemas['TagData'][]>([])
const allTags = ref<Schemas['TagData'][]>([])
const newTag = ref('')

async function openTags(doc: DocumentItem): Promise<void> {
  tagDoc.value = doc
  newTag.value = ''
  await loadTags()
}

async function loadTags(): Promise<void> {
  if (!tagDoc.value) return
  try {
    const [mine, all] = await Promise.all([
      apiRequest('/api/v1/documents/{document_id}/tags', 'get', { path: { document_id: tagDoc.value.id } }),
      apiRequest('/api/v1/tags', 'get'),
    ])
    docTags.value = mine.data.items
    allTags.value = all.data.items
  } catch (caught) {
    toast.error(caught)
  }
}

async function addTag(name: string): Promise<void> {
  if (!tagDoc.value || !name.trim()) return
  try {
    await apiRequest('/api/v1/documents/{document_id}/tags', 'post', {
      path: { document_id: tagDoc.value.id },
      body: { name: name.trim() },
    })
    newTag.value = ''
    await Promise.all([loadTags(), run()])
  } catch (caught) {
    toast.error(caught)
  }
}

async function removeTag(tagId: string): Promise<void> {
  if (!tagDoc.value) return
  try {
    await apiRequest('/api/v1/documents/{document_id}/tags/{tag_id}', 'delete', {
      path: { document_id: tagDoc.value.id, tag_id: tagId },
    })
    await Promise.all([loadTags(), run()])
  } catch (caught) {
    toast.error(caught)
  }
}

async function deleteTagEverywhere(tagId: string): Promise<void> {
  try {
    await apiRequest('/api/v1/tags/{tag_id}', 'delete', { path: { tag_id: tagId } })
    await Promise.all([loadTags(), run()])
  } catch (caught) {
    toast.error(caught)
  }
}

const unusedTags = computed(() => allTags.value.filter((tag) => !docTags.value.some((mine) => mine.id === tag.id)))

const { target: deleting, busy: deleteBusy, confirm: confirmDelete } = useConfirmAction<DocumentItem>({
  action: (doc) => apiRequest('/api/v1/documents/{document_id}', 'delete', { path: { document_id: doc.id } }),
  after: reload,
  successMessage: 'Đã xóa tài liệu.',
})
</script>

<template>
  <header class="mb-6 flex flex-wrap items-end justify-between gap-4">
    <div class="min-w-0 max-w-2xl">
      <p class="mb-1 flex flex-wrap items-center gap-2 text-xs text-ink-2">
        <span class="chip py-1 font-semibold uppercase"><AppIcon name="folder_managed" :size="14" />Thư viện tài liệu</span>
        Cập nhật tự động
      </p>
      <h1 class="text-3xl font-bold">Tài liệu học tập</h1>
      <p class="mt-1 text-ink-2">Kho lưu trữ bài giảng, giáo trình và tài liệu nghiên cứu được đồng bộ với Trợ lý AI để tra cứu thông minh.</p>
    </div>
    <button type="button" class="btn btn-primary min-h-12" :disabled="uploading" @click="fileInput?.click()">
      <AppIcon name="upload_file" :size="20" />
      Tải tài liệu lên
    </button>
  </header>

  <div class="relative mb-8">
    <AppIcon name="search" class="absolute top-4 left-5 text-ink-2" />
    <input
      ref="searchInput"
      v-model="search"
      class="field-input min-h-14 !rounded-none !bg-card pr-24 pl-14 shadow-card"
      type="search"
      placeholder="Tìm tài liệu của bạn... (theo tên tệp)"
      aria-label="Tìm tài liệu"
      aria-keyshortcuts="Control+K"
    />
    <span class="chip chip-muted absolute top-4 right-4 hidden sm:inline-flex"><AppIcon name="keyboard" :size="14" />Ctrl K</span>
  </div>

  <div class="mb-10 grid gap-8 lg:grid-cols-[2fr_1fr]">
    <section
      class="flex flex-col items-center justify-center border-2 border-dashed p-8 text-center transition-colors"
      :class="dragging ? 'border-primary bg-primary-soft' : 'border-transparent bg-primary-soft/60'"
      aria-label="Khu vực tải tài liệu"
      @dragover.prevent="dragging = true"
      @dragleave.prevent="dragging = false"
      @drop.prevent="
        dragging = false;
        upload($event.dataTransfer?.files)
      "
    >
      <span class="flex size-16 items-center justify-center rounded-full bg-card text-primary shadow-card"><AppIcon name="cloud_upload" :size="32" /></span>
      <p class="mt-4 text-lg font-semibold">
        <template v-if="uploading">Đang tải lên...</template>
        <template v-else>
          Kéo & thả tài liệu vào đây hoặc
          <button type="button" class="cursor-pointer text-primary underline" @click="fileInput?.click()">chọn từ máy tính</button>
        </template>
      </p>
      <p class="mt-1 text-sm text-ink-2">Hỗ trợ định dạng PDF, DOCX, ảnh (Tối đa 20MB/tệp) • Trợ lý AI tự động trích xuất cấu trúc văn bản</p>
      <p v-if="uploadError" class="field-error" role="alert">{{ uploadError }}</p>
      <div class="mt-4 w-full max-w-xs">
        <label class="sr-only" for="upload-course">Gắn với môn học</label>
        <select id="upload-course" v-model="uploadCourse" class="field-input !min-h-10 !rounded-full !bg-card">
          <option value="">Không gắn môn học</option>
          <option v-for="course in courses" :key="course.id" :value="course.id">{{ course.name }}</option>
        </select>
      </div>
      <input
        ref="fileInput"
        type="file"
        class="sr-only"
        accept=".pdf,.docx,.png,.jpg,.jpeg,.webp"
        aria-label="Chọn tệp tài liệu"
        @change="upload(($event.target as HTMLInputElement).files)"
      />
    </section>

    <section class="bg-card p-6" aria-labelledby="index-title">
      <div class="flex flex-wrap items-center justify-between gap-2">
        <h2 id="index-title" class="max-w-40 text-xs font-semibold tracking-wide text-ink-2 uppercase">Tình trạng lập chỉ mục</h2>
        <span class="flex items-center gap-1 text-xs font-medium text-primary"><AppIcon name="verified" :size="16" />{{ readyPercent }}% hoàn tất</span>
      </div>
      <div class="mt-4 grid grid-cols-3 gap-2">
        <div class="rounded-field bg-muted p-3"><p class="text-2xl font-bold">{{ totalDocuments }}</p><p class="text-xs text-ink-2">Tài liệu</p></div>
        <div class="rounded-field bg-muted p-3"><p class="text-2xl font-bold">{{ courses.length }}</p><p class="text-xs text-ink-2">Môn học</p></div>
        <div class="rounded-field bg-muted p-3"><p class="text-2xl font-bold text-primary">{{ formatNumber(totalChunks) }}</p><p class="text-xs text-ink-2">Đoạn AI</p></div>
      </div>
      <p class="mt-4 flex gap-2 text-xs text-ink-2">
        <AppIcon name="auto_awesome" :size="18" class="text-primary" />
        {{ readyCount }}/{{ allDocuments.length }} tài liệu đã sẵn sàng cho hỏi đáp và tạo đề thi thử
      </p>
    </section>
  </div>

  <div class="mb-6 flex flex-wrap items-center gap-3">
    <div class="flex min-w-0 flex-1 basis-96 flex-wrap gap-1" role="group" aria-label="Lọc theo môn học">
      <button type="button" class="btn !min-h-10" :class="!courseFilter ? 'btn-primary !shadow-none' : 'text-primary hover:bg-primary-soft'" :aria-pressed="!courseFilter" @click="courseFilter = ''">Tất cả ({{ totalDocuments }})</button>
      <button
        v-for="tab in courseTabs"
        :key="tab.id"
        type="button"
        class="btn !min-h-10"
        :class="courseFilter === tab.id ? 'btn-primary !shadow-none' : 'text-primary hover:bg-primary-soft'"
        :aria-pressed="courseFilter === tab.id"
        @click="courseFilter = tab.id"
      >
        {{ tab.name }} ({{ tab.count }})
      </button>
    </div>
    <label class="flex items-center gap-2 rounded-full bg-card py-1 pr-2 pl-4 text-sm shadow-card">
      <AppIcon name="tune" :size="18" class="text-ink-2" />
      <span class="sr-only">Sắp xếp</span>
      <select v-model="sortBy" class="min-h-9 cursor-pointer bg-transparent outline-none">
        <option value="created_at">Mới tải lên</option>
        <option value="title">Theo tên</option>
        <option value="file_size_bytes">Theo dung lượng</option>
      </select>
    </label>
    <RouterLink to="/summaries" class="btn btn-soft"><AppIcon name="summarize" :size="18" />Tóm tắt tài liệu</RouterLink>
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
    <div class="overflow-x-auto bg-card">
      <table class="data-table min-w-[820px]">
        <thead>
          <tr>
            <th scope="col" class="!pl-6">Tên tệp & danh mục</th>
            <th scope="col">Định dạng & dung lượng</th>
            <th scope="col">Ngày tải lên</th>
            <th scope="col" colspan="2" class="!pr-6 text-right">Trạng thái & thao tác</th>
          </tr>
        </thead>
        <tbody>
          <tr v-for="doc in documents" :key="doc.id">
            <td class="!pl-6">
              <div class="flex items-center gap-3">
                <span class="flex size-11 shrink-0 items-center justify-center rounded-field" :class="doc.file_type.includes('pdf') ? 'bg-danger-soft/60 text-danger' : 'bg-primary-soft text-primary'"><AppIcon :name="fileKind(doc.file_type).icon" /></span>
                <div class="min-w-0">
                  <button type="button" class="max-w-xs cursor-pointer truncate text-left font-semibold hover:underline" @click="openFile(doc)">{{ doc.title }}</button>
                  <div class="mt-1 flex flex-wrap gap-1">
                    <span v-if="courseName(doc.course_id)" class="chip">{{ courseName(doc.course_id) }}</span>
                    <span v-for="tag in doc.tags" :key="tag" class="chip chip-muted">{{ tag }}</span>
                  </div>
                </div>
              </div>
            </td>
            <td><p>{{ fileKind(doc.file_type).label }}</p><p class="text-xs text-ink-2">{{ formatBytes(doc.file_size_bytes) }}</p></td>
            <td><p>{{ formatDate(doc.created_at) }}</p><p class="text-xs text-ink-2">{{ formatTime(doc.created_at) }}</p></td>
            <td>
              <span class="flex items-center gap-1 text-xs font-medium" :class="{ 'text-primary': doc.status === 'embedded', 'text-danger': doc.status === 'failed', 'text-ink-2': ['pending', 'processing'].includes(doc.status) }">
                <AppIcon :name="doc.status === 'embedded' ? 'check_circle' : doc.status === 'failed' ? 'error' : 'hourglass_top'" :size="16" />
                {{ DOCUMENT_STATUS_LABELS[doc.status] ?? doc.status }}
              </span>
            </td>
            <td class="!pr-6">
              <div class="flex items-center justify-end gap-1">
                <RouterLink v-if="doc.status === 'embedded'" :to="{ path: '/chat', query: { document: doc.id } }" class="inline-flex items-center gap-1 px-2 text-sm font-medium whitespace-nowrap text-primary-strong hover:underline"><AppIcon name="smart_toy" :size="18" />Hỏi AI</RouterLink>
                <RowMenu :label="`Thao tác với ${doc.title}`">
                  <button type="button" @click="openFile(doc)"><AppIcon name="open_in_new" :size="18" />Mở tệp</button>
                  <RouterLink v-if="doc.status === 'embedded'" :to="{ path: '/summaries', query: { document: doc.id } }"><AppIcon name="summarize" :size="18" />Tóm tắt</RouterLink>
                  <button type="button" @click="openTags(doc)"><AppIcon name="sell" :size="18" />Quản lý thẻ</button>
                  <button type="button" class="text-danger" @click="deleting = doc"><AppIcon name="delete" :size="18" />Xóa tài liệu</button>
                </RowMenu>
              </div>
            </td>
          </tr>
        </tbody>
      </table>
      <PaginationBar v-if="data && data.total > PAGE_SIZE" :page="currentPage" :total-pages="totalPages" :summary="`Tổng số ${data.total} tài liệu`" @change="changePage" />
    </div>

    <section class="mt-8 flex flex-wrap items-center gap-4 bg-muted p-5 text-sm" aria-label="Dung lượng đã dùng">
      <span class="flex size-10 items-center justify-center rounded-full bg-primary-tint text-primary"><AppIcon name="cloud_done" /></span>
      <p class="min-w-0 flex-1 basis-48 font-medium">Dung lượng bộ nhớ đã sử dụng: {{ formatBytes(usedBytes) }}</p>
      <p class="min-w-0 flex-1 basis-48 text-ink-2">Tệp được lưu riêng cho tài khoản của bạn. Hạn mức dung lượng chưa khả dụng.</p>
    </section>
  </AsyncState>

  <ModalDialog :open="Boolean(tagDoc)" :title="`Thẻ của ${tagDoc?.title ?? ''}`" @close="tagDoc = null">
    <p v-if="!docTags.length" class="text-sm text-ink-2">Tài liệu chưa có thẻ.</p>
    <ul class="flex flex-wrap gap-2">
      <li v-for="tag in docTags" :key="tag.id" class="chip">
        {{ tag.name }}
        <button type="button" class="cursor-pointer" :aria-label="`Gỡ thẻ ${tag.name}`" @click="removeTag(tag.id)"><AppIcon name="close" :size="14" /></button>
      </li>
    </ul>
    <form class="mt-4 flex gap-2" @submit.prevent="addTag(newTag)">
      <label class="sr-only" for="new-tag">Thẻ mới</label>
      <input id="new-tag" v-model="newTag" class="field-input" placeholder="Thêm thẻ mới" maxlength="50" />
      <button type="submit" class="btn btn-primary min-h-12">Thêm</button>
    </form>
    <template v-if="unusedTags.length">
      <p class="mt-4 mb-2 text-xs font-medium text-ink-2">Thẻ đã có</p>
      <ul class="flex flex-wrap gap-2">
        <li v-for="tag in unusedTags" :key="tag.id" class="chip chip-muted">
          <button type="button" class="cursor-pointer" @click="addTag(tag.name)">{{ tag.name }}</button>
          <button type="button" class="cursor-pointer" :aria-label="`Xóa hẳn thẻ ${tag.name}`" @click="deleteTagEverywhere(tag.id)"><AppIcon name="close" :size="14" /></button>
        </li>
      </ul>
    </template>
  </ModalDialog>

  <ConfirmDialog
    :open="Boolean(deleting)"
    title="Xóa tài liệu"
    :message="`Xóa “${deleting?.title}”? Bản tóm tắt và dữ liệu AI của tài liệu cũng có thể bị xóa.`"
    :busy="deleteBusy"
    @close="deleting = null"
    @confirm="confirmDelete"
  />
</template>
