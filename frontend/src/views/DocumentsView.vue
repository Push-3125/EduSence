<script setup lang="ts">
import { computed, onBeforeUnmount, onMounted, ref, watch } from 'vue'
import { useRoute } from 'vue-router'

import { apiRequest } from '@/api/client'
import type { Schemas } from '@/api/schema'
import AppIcon from '@/components/common/AppIcon.vue'
import AsyncState from '@/components/common/AsyncState.vue'
import ConfirmDialog from '@/components/common/ConfirmDialog.vue'
import ModalDialog from '@/components/common/ModalDialog.vue'
import PageHeader from '@/components/common/PageHeader.vue'
import ProgressBar from '@/components/common/ProgressBar.vue'
import { useAsync } from '@/composables/useAsync'
import { useCourses } from '@/composables/useCourses'
import { useToast } from '@/composables/useToast'
import { validateUpload } from '@/utils/documents'
import { formatBytes, formatDate, formatTime } from '@/utils/format'
import { DOCUMENT_STATUS_LABELS, fileKind } from '@/utils/labels'

type DocumentItem = Schemas['DocumentData']

const PAGE_SIZE = 20
const REFRESH_MS = 4000

const route = useRoute()
const toast = useToast()
const { courses, courseName, run: loadCourses } = useCourses()

const search = ref('')
const courseFilter = ref(typeof route.query.course === 'string' ? route.query.course : '')
const sortBy = ref('created_at')
const skip = ref(0)

const { data, loading, error, run } = useAsync(async () => {
  const response = await apiRequest('/api/v1/documents', 'get', {
    query: {
      q: search.value.trim() || null,
      course_id: courseFilter.value || null,
      sort_by: sortBy.value,
      sort_order: sortBy.value === 'title' ? 'asc' : 'desc',
      skip: skip.value,
      limit: PAGE_SIZE,
    },
  })
  return response.data
})

const documents = computed(() => data.value?.items ?? [])
const readyCount = computed(() => documents.value.filter((doc) => doc.status === 'embedded').length)
const hasFilters = computed(() => Boolean(search.value.trim() || courseFilter.value))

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

// Keep rows fresh while the worker ingests documents, without flashing the skeleton.
let refreshTimer: ReturnType<typeof setInterval> | undefined
onMounted(() => {
  void run()
  void loadCourses()
  refreshTimer = setInterval(async () => {
    if (!documents.value.some((doc) => ['pending', 'processing'].includes(doc.status))) return
    try {
      const response = await apiRequest('/api/v1/documents', 'get', {
        query: {
          q: search.value.trim() || null,
          course_id: courseFilter.value || null,
          sort_by: sortBy.value,
          sort_order: sortBy.value === 'title' ? 'asc' : 'desc',
          skip: skip.value,
          limit: PAGE_SIZE,
        },
      })
      data.value = response.data
    } catch {
      // The next tick retries; a page-level error would hide the list for a transient failure.
    }
  }, REFRESH_MS)
})
onBeforeUnmount(() => {
  clearInterval(refreshTimer)
  clearTimeout(searchTimer)
})

const uploadCourse = ref('')
const uploading = ref(false)
const dragging = ref(false)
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
    await run()
  } catch (caught) {
    toast.error(caught)
  } finally {
    uploading.value = false
    if (fileInput.value) fileInput.value.value = ''
  }
}
const uploadError = ref('')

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

const deleting = ref<DocumentItem | null>(null)
const deleteBusy = ref(false)

async function confirmDelete(): Promise<void> {
  if (!deleting.value) return
  deleteBusy.value = true
  try {
    await apiRequest('/api/v1/documents/{document_id}', 'delete', { path: { document_id: deleting.value.id } })
    toast.success('Đã xóa tài liệu.')
    deleting.value = null
    await run()
  } catch (caught) {
    toast.error(caught)
  } finally {
    deleteBusy.value = false
  }
}
</script>

<template>
  <PageHeader title="Tài liệu học tập" description="Kho lưu trữ bài giảng, giáo trình và tài liệu được đồng bộ với Trợ lý AI để tra cứu.">
    <template #actions>
      <button type="button" class="btn btn-primary min-h-12" :disabled="uploading" @click="fileInput?.click()">
        <AppIcon name="upload_file" :size="20" />
        Tải tài liệu lên
      </button>
    </template>
  </PageHeader>

  <div class="relative mb-6">
    <AppIcon name="search" class="absolute top-3.5 left-4 text-ink-2" />
    <input
      v-model="search"
      class="field-input !bg-card pl-12 shadow-card"
      type="search"
      placeholder="Tìm tài liệu của bạn theo tên tệp..."
      aria-label="Tìm tài liệu"
    />
  </div>

  <div class="mb-8 grid gap-6 lg:grid-cols-[2fr_1fr]">
    <section
      class="flex flex-col items-center justify-center rounded-card border-2 border-dashed p-8 text-center transition-colors"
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
      <p class="mt-1 text-sm text-ink-2">Hỗ trợ PDF, DOCX, ảnh (tối đa 20MB/tệp). Trợ lý AI tự động trích xuất văn bản.</p>
      <p v-if="uploadError" class="field-error" role="alert">{{ uploadError }}</p>
      <div class="mt-4 w-full max-w-xs">
        <label class="sr-only" for="upload-course">Gắn với môn học</label>
        <select id="upload-course" v-model="uploadCourse" class="field-input !min-h-10 !bg-card">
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

    <section class="card" aria-labelledby="index-title">
      <h2 id="index-title" class="text-xs font-semibold tracking-wide text-ink-2 uppercase">Tình trạng lập chỉ mục</h2>
      <div class="mt-4 grid grid-cols-2 gap-3">
        <div class="rounded-field bg-muted p-3"><p class="text-2xl font-bold">{{ data?.total ?? 0 }}</p><p class="text-xs text-ink-2">Tài liệu</p></div>
        <div class="rounded-field bg-muted p-3"><p class="text-2xl font-bold">{{ courses.length }}</p><p class="text-xs text-ink-2">Môn học</p></div>
      </div>
      <p class="mt-4 mb-2 text-xs text-ink-2">Trang này: {{ readyCount }}/{{ documents.length }} tài liệu AI sẵn sàng</p>
      <ProgressBar :value="documents.length ? (readyCount / documents.length) * 100 : 0" label="Tài liệu đã lập chỉ mục" />
    </section>
  </div>

  <div class="mb-4 flex flex-wrap items-center gap-3">
    <select v-model="courseFilter" class="field-input max-w-xs !min-h-10 !rounded-full !bg-card" aria-label="Lọc theo môn học">
      <option value="">Tất cả môn học</option>
      <option v-for="course in courses" :key="course.id" :value="course.id">{{ course.name }}</option>
    </select>
    <select v-model="sortBy" class="field-input max-w-xs !min-h-10 !rounded-full !bg-card" aria-label="Sắp xếp">
      <option value="created_at">Mới tải lên</option>
      <option value="title">Theo tên</option>
      <option value="file_size_bytes">Theo dung lượng</option>
    </select>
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
    <div class="overflow-x-auto rounded-card bg-card shadow-card">
      <table class="data-table min-w-[820px]">
        <thead>
          <tr>
            <th scope="col">Tên tệp & danh mục</th>
            <th scope="col">Định dạng & dung lượng</th>
            <th scope="col">Ngày tải lên</th>
            <th scope="col">Trạng thái</th>
            <th scope="col"><span class="sr-only">Thao tác</span></th>
          </tr>
        </thead>
        <tbody>
          <tr v-for="doc in documents" :key="doc.id">
            <td>
              <div class="flex items-center gap-3">
                <span class="flex size-11 shrink-0 items-center justify-center rounded-field bg-primary-soft text-primary"><AppIcon :name="fileKind(doc.file_type).icon" /></span>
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
              <span class="chip" :class="{ 'chip-success': doc.status === 'embedded', 'chip-danger': doc.status === 'failed', 'chip-muted': doc.status === 'pending' }">
                {{ DOCUMENT_STATUS_LABELS[doc.status] ?? doc.status }}
              </span>
            </td>
            <td>
              <div class="flex items-center justify-end gap-1">
                <RouterLink v-if="doc.status === 'embedded'" :to="{ path: '/chat', query: { document: doc.id } }" class="btn btn-ghost !px-3"><AppIcon name="smart_toy" :size="18" />Hỏi AI</RouterLink>
                <RouterLink v-if="doc.status === 'embedded'" :to="{ path: '/summaries', query: { document: doc.id } }" class="btn-icon" :aria-label="`Tóm tắt ${doc.title}`"><AppIcon name="summarize" :size="18" /></RouterLink>
                <button type="button" class="btn-icon" :aria-label="`Quản lý thẻ của ${doc.title}`" @click="openTags(doc)"><AppIcon name="sell" :size="18" /></button>
                <button type="button" class="btn-icon" :aria-label="`Xóa ${doc.title}`" @click="deleting = doc"><AppIcon name="delete" :size="18" /></button>
              </div>
            </td>
          </tr>
        </tbody>
      </table>
    </div>
    <div v-if="data && data.total > PAGE_SIZE" class="mt-4 flex justify-end gap-2">
      <button type="button" class="btn btn-muted" :disabled="skip === 0" @click="skip -= PAGE_SIZE; run()">Trang trước</button>
      <button type="button" class="btn btn-muted" :disabled="skip + PAGE_SIZE >= data.total" @click="skip += PAGE_SIZE; run()">Trang sau</button>
    </div>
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
