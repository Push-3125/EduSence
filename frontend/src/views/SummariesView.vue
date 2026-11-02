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
import { useAsync } from '@/composables/useAsync'
import { useJobPolling } from '@/composables/useJobPolling'
import { useToast } from '@/composables/useToast'
import { errorMessage, formatRelative } from '@/utils/format'
import { SUMMARY_TYPE_LABELS } from '@/utils/labels'

type Summary = Schemas['SummaryDTO']

const TYPES = [
  { value: 'brief', label: 'Ngắn gọn', hint: 'Gạch đầu dòng & ý chính' },
  { value: 'general', label: 'Tổng quát', hint: 'Cân bằng độ dài và nội dung' },
  { value: 'detailed', label: 'Chi tiết', hint: 'Đầy đủ các phần quan trọng' },
]

const route = useRoute()
const toast = useToast()
const jobs = useJobPolling()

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
  if (!documentId.value) return []
  const response = await apiRequest('/api/v1/documents/{document_id}/summaries', 'get', {
    path: { document_id: documentId.value },
  })
  return response.data
})
const summaries = summariesState.data
const summariesLoading = summariesState.loading
const summariesError = summariesState.error

watch(documents, (list) => {
  if (!documentId.value && list[0]) documentId.value = list[0].id
})
watch(documentId, () => {
  active.value = null
  void summariesState.run()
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
    active.value = summaries.value?.[0] ?? null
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

const deleting = ref<Summary | null>(null)
const deleteBusy = ref(false)

async function confirmDelete(): Promise<void> {
  if (!deleting.value) return
  deleteBusy.value = true
  try {
    await apiRequest('/api/v1/summaries/{summary_id}', 'delete', { path: { summary_id: deleting.value.id } })
    if (active.value?.id === deleting.value.id) active.value = null
    deleting.value = null
    toast.success('Đã xóa bản tóm tắt.')
    await summariesState.run()
  } catch (caught) {
    toast.error(caught)
  } finally {
    deleteBusy.value = false
  }
}

onMounted(() => {
  void documentsState.run()
  void summariesState.run()
})
</script>

<template>
  <PageHeader eyebrow="Tài liệu" title="Tóm tắt tài liệu" description="Trích xuất các ý chính và định nghĩa quan trọng từ giáo trình chỉ sau ít phút." />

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

    <section class="card">
      <span class="chip"><AppIcon name="psychology" :size="14" />Bộ tổng hợp tri thức tự động</span>
      <form class="mt-5 space-y-5" @submit.prevent="generate">
        <div>
          <div class="flex items-center justify-between">
            <label class="field-label" for="summary-document">Chọn tài liệu học phần</label>
            <RouterLink to="/documents" class="mb-2 text-xs font-medium text-primary-strong hover:underline">Tải tệp mới lên</RouterLink>
          </div>
          <select id="summary-document" v-model="documentId" class="field-input" required>
            <option v-for="doc in documents" :key="doc.id" :value="doc.id">{{ doc.title }}</option>
          </select>
        </div>
        <fieldset>
          <legend class="field-label">Định dạng & chiều sâu tóm tắt</legend>
          <div class="grid gap-3 md:grid-cols-3">
            <label
              v-for="option in TYPES"
              :key="option.value"
              class="flex cursor-pointer items-center gap-3 rounded-field border p-4"
              :class="summaryType === option.value ? 'border-primary bg-primary-soft/50' : 'border-line'"
            >
              <input v-model="summaryType" type="radio" name="summary-type" :value="option.value" class="size-4 accent-primary" />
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
          <p class="flex items-center gap-1 text-sm text-ink-2"><AppIcon name="info" :size="18" class="text-primary" />Thao tác này tính vào hạn mức AI của bạn.</p>
          <button type="submit" class="btn btn-primary min-h-12" :disabled="generating || !documentId">
            <AppIcon name="auto_fix_high" :size="18" />
            {{ generating ? 'Đang xử lý...' : 'Tóm tắt' }}
          </button>
        </div>
      </form>
    </section>

    <section class="mt-8" aria-labelledby="saved-title">
      <h2 id="saved-title" class="mb-3 flex flex-wrap items-center gap-2 text-xl font-semibold">
        Bản tóm tắt đã lưu
        <span class="chip">{{ summaries?.length ?? 0 }} bản tóm tắt</span>
      </h2>
      <AsyncState
        :loading="summariesLoading"
        :error="summariesError"
        :empty="!summaries?.length"
        empty-icon="description"
        :empty-title="`Chưa có bản tóm tắt cho ${selectedDoc?.title ?? 'tài liệu này'}`"
        @retry="summariesState.run"
      >
        <ul class="card !py-1">
          <li v-for="summary in summaries" :key="summary.id" class="flex flex-wrap items-center gap-3 border-b border-line py-4 last:border-0">
            <span class="flex size-10 items-center justify-center rounded-field border border-line text-primary"><AppIcon name="description" /></span>
            <div class="min-w-0 flex-1 basis-56">
              <p class="truncate font-semibold">{{ selectedDoc?.title }}</p>
              <p class="mt-0.5 flex flex-wrap items-center gap-2 text-xs text-ink-2">
                <span class="chip">{{ SUMMARY_TYPE_LABELS[summary.summary_type] ?? summary.summary_type }}</span>
                Tạo: {{ formatRelative(summary.created_at) }}
              </p>
            </div>
            <button type="button" class="btn btn-soft" @click="open(summary)"><AppIcon name="menu_book" :size="18" />Đọc tóm tắt</button>
            <button type="button" class="btn-icon" aria-label="Xóa bản tóm tắt" @click="deleting = summary"><AppIcon name="delete" :size="18" /></button>
          </li>
        </ul>
      </AsyncState>
    </section>

    <section v-if="active" class="card mt-8" aria-labelledby="summary-preview">
      <div class="flex flex-wrap items-center justify-between gap-3 border-b border-line pb-4">
        <div class="min-w-0">
          <h2 id="summary-preview" class="truncate text-xl font-semibold">{{ selectedDoc?.title }}</h2>
          <p class="text-xs text-ink-2">{{ SUMMARY_TYPE_LABELS[active.summary_type] ?? active.summary_type }} · {{ formatRelative(active.created_at) }}</p>
        </div>
        <button type="button" class="btn btn-muted" @click="copy"><AppIcon name="content_copy" :size="18" />Sao chép văn bản</button>
      </div>
      <div class="mt-5 text-sm whitespace-pre-wrap text-ink-2">{{ active.content }}</div>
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
