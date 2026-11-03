<script setup lang="ts">
import { ref } from 'vue'

import type { Schemas } from '@/api/schema'
import AppIcon from '@/components/common/AppIcon.vue'
import { validateUpload } from '@/utils/documents'
import { formatBytes, formatNumber } from '@/utils/format'

defineProps<{
  courses: Schemas['CourseData'][]
  uploading: boolean
  totalDocuments: number
  readyCount: number
  sampledCount: number
  readyPercent: number
  totalChunks: number
  usedBytes: number
}>()

const emit = defineEmits<{
  upload: [file: File, courseId: string]
}>()

const uploadCourse = ref('')
const dragging = ref(false)
const uploadError = ref('')
const fileInput = ref<HTMLInputElement | null>(null)

function handleFiles(files: FileList | null | undefined): void {
  const file = files?.[0]
  if (!file) return
  const problem = validateUpload(file)
  if (problem) {
    uploadError.value = problem
    return
  }
  uploadError.value = ''
  emit('upload', file, uploadCourse.value)
  if (fileInput.value) fileInput.value.value = ''
}

function triggerFileSelect(): void {
  fileInput.value?.click()
}

defineExpose({ triggerFileSelect })
</script>

<template>
  <div class="mb-6 grid gap-4 lg:grid-cols-[2fr_1fr]">
    <section
      class="card flex flex-col justify-between gap-4 border-2 border-dashed transition-colors"
      :class="dragging ? 'border-primary bg-primary-soft/60' : 'border-line bg-card'"
      aria-label="Khu vực tải tài liệu"
      @dragover.prevent="dragging = true"
      @dragleave.prevent="dragging = false"
      @drop.prevent="
        dragging = false;
        handleFiles($event.dataTransfer?.files)
      "
    >
      <div class="flex flex-wrap items-center gap-4">
        <span class="flex size-13 shrink-0 items-center justify-center rounded-2xl bg-primary-soft text-primary">
          <AppIcon name="cloud_upload" :size="26" />
        </span>
        <div class="min-w-0 flex-1">
          <p class="text-sm font-extrabold text-ink">
            <template v-if="uploading">Đang tải lên tài liệu...</template>
            <template v-else>
              Kéo & thả tài liệu vào đây hoặc
              <button type="button" class="cursor-pointer font-extrabold text-primary-strong underline" @click="triggerFileSelect">
                chọn tệp từ máy tính
              </button>
            </template>
          </p>
          <p class="mt-0.5 text-xs font-medium text-ink-2">
            Hỗ trợ PDF, DOCX, PNG, JPG, WEBP (tối đa 20MB/tệp). AI sẽ tự động trích xuất và lập chỉ mục văn bản.
          </p>
          <p v-if="uploadError" class="field-error" role="alert">{{ uploadError }}</p>
        </div>
      </div>

      <div class="flex flex-wrap items-center justify-between gap-3 border-t border-line pt-3">
        <div class="flex items-center gap-2">
          <label class="text-xs font-bold text-ink-2" for="upload-course">Học phần:</label>
          <select id="upload-course" v-model="uploadCourse" class="field-input w-56 rounded-full">
            <option value="">Không gắn môn học</option>
            <option v-for="course in courses" :key="course.id" :value="course.id">{{ course.name }}</option>
          </select>
        </div>
        <button type="button" class="btn btn-soft btn-sm" :disabled="uploading" @click="triggerFileSelect">
          <AppIcon name="upload_file" :size="16" />
          Chọn tệp
        </button>
      </div>

      <input
        ref="fileInput"
        type="file"
        class="sr-only"
        accept=".pdf,.docx,.png,.jpg,.jpeg,.webp"
        aria-label="Chọn tệp tài liệu"
        @change="handleFiles(($event.target as HTMLInputElement).files)"
      />
    </section>

    <section class="card flex flex-col justify-between" aria-labelledby="index-title">
      <div class="flex flex-wrap items-center justify-between gap-2">
        <h2 id="index-title" class="text-xs font-extrabold tracking-wider text-ink-2 uppercase">Tình trạng chỉ mục AI</h2>
        <span class="chip chip-success tabular-nums"><AppIcon name="verified" :size="14" />{{ readyPercent }}% sẵn sàng</span>
      </div>
      <div class="mt-3 grid grid-cols-3 gap-2">
        <div class="card-flat text-center">
          <p class="text-lg font-extrabold text-ink tabular-nums">{{ totalDocuments }}</p>
          <p class="text-[11px] font-bold text-ink-2">Tài liệu</p>
        </div>
        <div class="card-flat text-center">
          <p class="text-lg font-extrabold text-primary tabular-nums">{{ formatNumber(totalChunks) }}</p>
          <p class="text-[11px] font-bold text-ink-2">Đoạn AI</p>
        </div>
        <div class="card-flat text-center">
          <p class="text-lg font-extrabold text-ink tabular-nums">{{ formatBytes(usedBytes) }}</p>
          <p class="text-[11px] font-bold text-ink-2">Đã dùng</p>
        </div>
      </div>
      <p class="mt-3 text-xs font-medium text-ink-2">
        <span class="font-extrabold text-ink tabular-nums">{{ readyCount }}/{{ sampledCount }}</span> tài liệu sẵn sàng cho hỏi đáp & tóm tắt
        <span v-if="totalDocuments > sampledCount">(tính trên {{ sampledCount }} mục gần nhất)</span>.
      </p>
    </section>
  </div>
</template>
