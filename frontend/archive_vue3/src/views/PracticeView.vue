<script setup lang="ts">
import { computed, onMounted, onUnmounted, reactive, ref } from 'vue'
import { useRoute } from 'vue-router'

import { apiRequest } from '@/api/client'
import type { Schemas } from '@/api/schema'
import AppIcon from '@/components/common/AppIcon.vue'
import AsyncState from '@/components/common/AsyncState.vue'
import ConfirmDialog from '@/components/common/ConfirmDialog.vue'
import PageHeader from '@/components/common/PageHeader.vue'
import ProgressRing from '@/components/common/ProgressRing.vue'
import { useAsync } from '@/composables/useAsync'
import RubricBreakdownList from '@/features/assessment/components/RubricBreakdownList.vue'
import { errorMessage } from '@/utils/format'

type Answer = Schemas['AnswerResultDTO']
type AttemptFile = Schemas['AttemptFileDTO']

const route = useRoute()
const attemptId = String(route.params.attemptId)

// Quản lý file đính kèm theo question_id
const questionFiles = reactive<Record<string, AttemptFile[]>>({})
const uploadingFile = reactive<Record<string, boolean>>({})
const deletingFile = reactive<Record<string, boolean>>({})

const { data, loading, error, run } = useAsync(async (signal) => {
  const { data: attempt } = await apiRequest('/api/v1/practice/attempts/{attempt_id}', 'get', {
    path: { attempt_id: attemptId },
    signal,
  })

  // Nạp danh sách file từ attempt nếu có
  if (attempt.files?.length) {
    for (const f of attempt.files) {
      const list = questionFiles[f.question_id] ?? []
      if (!list.some((existing) => existing.id === f.id)) {
        list.push(f)
      }
      questionFiles[f.question_id] = list
    }
  }

  if (attempt.questions?.length) {
    return { attempt, questions: attempt.questions }
  }
  const { data: bank } = await apiRequest('/api/v1/question-banks/{bank_id}', 'get', {
    path: { bank_id: attempt.bank_id },
    signal,
  })
  return { attempt, questions: bank.questions ?? [] }
})

const answers = reactive<Record<string, string>>({})
const submitting = ref(false)
const regrading = ref(false)
const submitError = ref('')
const confirmOpen = ref(false)
const submitted = ref<Schemas['AttemptResultDTO'] | null>(null)
let pollTimer: ReturnType<typeof setInterval> | null = null

const currentStatus = computed(() => {
  if (submitted.value) return submitted.value.status
  return data.value?.attempt.status ?? 'in_progress'
})

const results = computed<Answer[]>(() => submitted.value?.results ?? data.value?.attempt.results ?? [])
const isGrading = computed(() => currentStatus.value === 'grading')
const isFinished = computed(() => {
  if (isGrading.value) return false
  if (submitted.value) return submitted.value.status !== 'grading'
  return data.value ? data.value.attempt.status !== 'in_progress' : false
})

const unanswered = computed(() => {
  return (data.value?.questions ?? []).filter((q) => {
    const hasText = Boolean(answers[q.id]?.trim())
    const hasFiles = Boolean(questionFiles[q.id]?.length)
    return !hasText && !hasFiles
  }).length
})

const score = computed(() => {
  const total = submitted.value?.total_score ?? data.value?.attempt.total_score ?? 0
  const max = submitted.value?.max_score ?? data.value?.attempt.max_score ?? 0
  return { total, max, percent: max ? (total / max) * 100 : 0 }
})

function questionOptions(question: Schemas['PracticeQuestionDTO']): string[] {
  return (question.options ?? []).map(String)
}

function getOptionLabel(index: number): string {
  return ['A', 'B', 'C', 'D', 'E', 'F'][index] ?? String(index + 1)
}

// Xử lý nộp bài
async function submit(): Promise<void> {
  confirmOpen.value = false
  submitting.value = true
  submitError.value = ''
  try {
    const { data: result } = await apiRequest('/api/v1/practice/attempts/{attempt_id}/submit', 'post', {
      path: { attempt_id: attemptId },
      body: {
        answers: (data.value?.questions ?? []).map((question) => ({
          question_id: question.id,
          answer_text: answers[question.id] ?? '',
        })),
      },
    })
    submitted.value = result
    window.scrollTo({ top: 0 })

    if (result.status === 'grading') {
      startPolling()
    }
  } catch (caught) {
    submitError.value = errorMessage(caught)
  } finally {
    submitting.value = false
  }
}

// Chấm lại khi gặp lỗi grading_failed
async function regrade(): Promise<void> {
  regrading.value = true
  submitError.value = ''
  try {
    const { data: result } = await apiRequest('/api/v1/practice/attempts/{attempt_id}/regrade', 'post', {
      path: { attempt_id: attemptId },
    })
    submitted.value = result
    startPolling()
  } catch (caught) {
    submitError.value = errorMessage(caught)
  } finally {
    regrading.value = false
  }
}

// Polling định kỳ kiểm tra tiến trình chấm AI
function startPolling(): void {
  stopPolling()
  pollTimer = setInterval(async () => {
    try {
      const { data: attempt } = await apiRequest('/api/v1/practice/attempts/{attempt_id}', 'get', {
        path: { attempt_id: attemptId },
      })
      if (data.value) {
        data.value.attempt = attempt
      }
      if (attempt.status === 'graded' || attempt.status === 'grading_failed' || attempt.status === 'failed') {
        stopPolling()
      }
    } catch {
      // Bỏ qua lỗi mạng ngắt quãng khi polling
    }
  }, 3000)
}

function stopPolling(): void {
  if (pollTimer) {
    clearInterval(pollTimer)
    pollTimer = null
  }
}

// Upload file đính kèm câu hỏi (NR-04)
async function onFileSelected(questionId: string, event: Event): Promise<void> {
  const target = event.target as HTMLInputElement
  const file = target.files?.[0]
  if (!file) return

  if (file.size > 20 * 1024 * 1024) {
    submitError.value = `Tệp ${file.name} vượt quá giới hạn 20 MB.`
    target.value = ''
    return
  }

  const currentCount = questionFiles[questionId]?.length ?? 0
  if (currentCount >= 3) {
    submitError.value = 'Mỗi câu hỏi chỉ được đính kèm tối đa 3 tệp.'
    target.value = ''
    return
  }

  uploadingFile[questionId] = true
  submitError.value = ''
  try {
    const formData = new FormData()
    formData.append('question_id', questionId)
    formData.append('file', file)

    const response = await fetch(`/api/v1/practice/attempts/${attemptId}/files`, {
      method: 'POST',
      headers: {
        Authorization: `Bearer ${localStorage.getItem('edusense.access_token') || ''}`,
      },
      body: formData,
    })

    if (!response.ok) {
      const errJson = await response.json().catch(() => ({}))
      throw new Error(errJson?.error?.message || errJson?.detail || 'Tải tệp lên thất bại.')
    }

    const resJson = await response.json()
    const newFile: AttemptFile = resJson.data
    const list = questionFiles[questionId] ?? []
    list.push(newFile)
    questionFiles[questionId] = list
    target.value = ''
  } catch (caught) {
    submitError.value = errorMessage(caught)
  } finally {
    uploadingFile[questionId] = false
  }
}

// Xóa file đính kèm
async function removeFile(questionId: string, fileId: string): Promise<void> {
  deletingFile[fileId] = true
  submitError.value = ''
  try {
    await apiRequest('/api/v1/practice/attempts/{attempt_id}/files/{file_id}', 'delete', {
      path: { attempt_id: attemptId, file_id: fileId },
    })
    const list = questionFiles[questionId]
    if (list) {
      questionFiles[questionId] = list.filter((f) => f.id !== fileId)
    }
  } catch (caught) {
    submitError.value = errorMessage(caught)
  } finally {
    deletingFile[fileId] = false
  }
}

function formatBytes(bytes: number): string {
  if (bytes < 1024) return `${bytes} B`
  if (bytes < 1024 * 1024) return `${(bytes / 1024).toFixed(1)} KB`
  return `${(bytes / (1024 * 1024)).toFixed(1)} MB`
}

onMounted(() => {
  void run().then(() => {
    if (currentStatus.value === 'grading') {
      startPolling()
    }
  })
})

onUnmounted(stopPolling)
</script>

<template>
  <div class="mx-auto max-w-3xl">
    <RouterLink to="/questions" class="mb-3 inline-flex items-center gap-1 text-sm font-extrabold text-primary hover:underline">
      <AppIcon name="arrow_back" :size="18" />
      Câu hỏi ôn tập
    </RouterLink>
    <PageHeader
      eyebrow="Không gian luyện đề"
      :title="data?.attempt.bank_name ?? 'Luyện tập'"
      :description="isFinished ? 'Kết quả bài luyện tập và nhận xét chi tiết từ AI.' : isGrading ? 'AI đang thực hiện chấm điểm tự luận theo Rubric...' : 'Trả lời các câu hỏi hoặc đính kèm bài làm rồi nộp bài.'"
    />

    <AsyncState
      :loading="loading"
      :error="error"
      :empty="!data?.questions.length"
      empty-icon="quiz"
      empty-title="Bộ đề chưa có câu hỏi"
      :rows="5"
      @retry="run"
    >
      <!-- TRẠNG THÁI 1: ĐANG CHẤM AI (status: grading) -->
      <section v-if="isGrading" class="mb-6 rounded-[28px] border border-primary/30 bg-primary-soft/80 p-6 text-ink shadow-sm">
        <div class="flex items-center gap-4">
          <div class="flex size-12 shrink-0 items-center justify-center rounded-2xl bg-primary text-white shadow-md animate-pulse">
            <AppIcon name="auto_awesome" :size="24" />
          </div>
          <div>
            <span class="rounded-full bg-primary/20 px-2.5 py-0.5 text-[10px] font-extrabold tracking-widest uppercase text-primary-strong">
              ĐANG XỬ LÝ
            </span>
            <h2 class="mt-1 text-xl font-extrabold text-ink">AI đang chấm bài tự luận &amp; tài liệu...</h2>
            <p class="mt-0.5 text-xs font-medium text-ink-2">
              Các câu tự luận và tệp đính kèm đang được AI đọc, phân tích theo tiêu chí Rubric và đối chiếu với giáo trình. Kết quả sẽ tự động hiển thị trong giây lát.
            </p>
          </div>
        </div>
      </section>

      <!-- TRẠNG THÁI 2: CHẤM LỖI (status: grading_failed) -->
      <section v-else-if="currentStatus === 'grading_failed'" class="mb-6 rounded-[28px] border-2 border-danger/40 bg-danger-soft/80 p-6 text-ink shadow-sm">
        <div class="flex flex-wrap items-center justify-between gap-4">
          <div class="flex items-center gap-3">
            <div class="flex size-12 shrink-0 items-center justify-center rounded-2xl bg-danger text-white shadow-md">
              <AppIcon name="error_outline" :size="24" />
            </div>
            <div>
              <span class="rounded-full bg-danger/20 px-2.5 py-0.5 text-[10px] font-extrabold tracking-widest uppercase text-danger">
                CHẤM LỖI
              </span>
              <h2 class="mt-1 text-xl font-extrabold text-danger">Quá trình chấm bài tự luận gặp gián đoạn</h2>
              <p class="mt-0.5 text-xs font-medium text-ink-2">
                Bài làm của bạn vẫn được lưu giữ an toàn. Vui lòng bấm "Chấm lại" để hệ thống yêu cầu AI chấm lại bài nộp này.
              </p>
            </div>
          </div>
          <button type="button" class="btn btn-primary" :disabled="regrading" @click="regrade">
            {{ regrading ? 'Đang gửi yêu cầu...' : 'Chấm lại' }}
          </button>
        </div>
      </section>

      <!-- TRẠNG THÁI 3: ĐÃ CHẤM XONG (status: graded / completed) -->
      <template v-if="isFinished && currentStatus !== 'grading_failed'">
        <section class="mb-6 flex flex-wrap items-center gap-5 rounded-[28px] bg-gradient-to-r from-[#6B43F6] via-[#5B34E6] to-[#4A20CA] p-6 text-white shadow-[0_8px_0_0_#3A12A8]">
          <div class="rounded-full bg-white p-1.5 text-ink">
            <ProgressRing :value="score.percent" :size="80" label="Điểm" />
          </div>
          <div>
            <span class="rounded-full bg-white/20 px-2.5 py-0.5 text-[10px] font-extrabold tracking-widest uppercase">KẾT QUẢ BÀI LÀM</span>
            <h2 class="mt-1 text-2xl font-extrabold text-white tabular-nums">Điểm của bạn: {{ score.total }}/{{ score.max }}</h2>
            <p class="mt-0.5 text-xs font-medium text-white/85">
              Câu tự luận và tệp bài làm được AI chấm theo từng tiêu chí Rubric; hãy xem chi tiết bên dưới để cải thiện.
            </p>
          </div>
        </section>

        <ol class="space-y-4">
          <li v-for="(result, index) in results" :key="result.id" class="card">
            <div class="flex flex-wrap items-start justify-between gap-3">
              <p class="min-w-0 flex-1 text-sm font-extrabold text-ink">Câu {{ index + 1 }}. {{ result.question_content }}</p>
              <span
                v-if="result.score != null"
                class="chip tabular-nums"
                :class="result.score === result.max_score ? 'chip-success' : 'chip-muted'"
              >
                {{ result.score }}/{{ result.max_score }}
              </span>
              <span v-else class="chip chip-warning">Đang chấm</span>
            </div>

            <!-- Câu trả lời của học viên -->
            <div class="mt-3 space-y-1.5 rounded-2xl border border-line bg-muted/40 p-3.5 text-sm">
              <p>
                <span class="font-bold text-ink-2">Bạn trả lời:</span>
                <strong class="ml-1 font-bold text-ink">{{ result.answer_text || (result.files?.length ? '(Nộp qua tệp đính kèm)' : '(Bỏ trống)') }}</strong>
              </p>
              <!-- Danh sách file đã nộp cho câu này -->
              <div v-if="result.files?.length" class="mt-2 flex flex-wrap gap-2">
                <a
                  v-for="file in result.files"
                  :key="file.id"
                  :href="`/api/v1/practice/attempts/${attemptId}/files/${file.id}/download`"
                  target="_blank"
                  class="inline-flex items-center gap-1.5 rounded-xl border border-line bg-white px-2.5 py-1 text-xs font-semibold text-primary hover:border-primary"
                >
                  <AppIcon name="attach_file" :size="14" />
                  {{ file.file_name }} ({{ formatBytes(file.file_size_bytes) }})
                </a>
              </div>
              <p v-if="result.reference_answer">
                <span class="font-bold text-ink-2">Đáp án tham khảo:</span> <span class="font-semibold text-success">{{ result.reference_answer }}</span>
              </p>
            </div>

            <!-- Nhận xét AI -->
            <div v-if="result.feedback" class="mt-3 rounded-2xl border border-primary/30 bg-primary-soft/60 p-3.5 text-sm">
              <p class="mb-1 flex items-center gap-1.5 text-xs font-extrabold text-primary-strong">
                <AppIcon name="auto_awesome" :size="15" />Nhận xét chi tiết
              </p>
              <p class="font-medium whitespace-pre-wrap text-ink-2">{{ result.feedback }}</p>
            </div>

            <RubricBreakdownList :breakdown="result.rubric_breakdown" />

            <p v-if="result.rationale" class="mt-2 text-xs font-medium whitespace-pre-wrap text-ink-2">{{ result.rationale }}</p>
          </li>
        </ol>

        <RouterLink to="/questions" class="btn btn-primary mt-6">Về ngân hàng câu hỏi</RouterLink>
      </template>

      <!-- TRẠNG THÁI 4: ĐANG LÀM BÀI (in_progress) -->
      <form v-else-if="data && !isFinished" @submit.prevent="confirmOpen = true">
        <ol class="space-y-4">
          <li v-for="(question, index) in data.questions" :key="question.id" class="card">
            <fieldset>
              <legend class="text-base font-extrabold text-ink">
                Câu {{ index + 1 }}. {{ question.content }}
                <span v-if="question.question_type === 'essay'" class="ml-2 chip chip-info text-[10px]">Tự luận</span>
                <span v-else class="ml-2 chip chip-muted text-[10px]">Trắc nghiệm</span>
              </legend>

              <!-- TRẮC NGHIỆM -->
              <div v-if="questionOptions(question).length" class="mt-3.5 space-y-2.5">
                <label
                  v-for="(option, optIdx) in questionOptions(question)"
                  :key="option"
                  class="flex cursor-pointer items-center gap-3 rounded-2xl border p-3.5 text-sm font-bold transition-colors shadow-2xs"
                  :class="answers[question.id] === option ? 'border-primary bg-primary-soft text-primary-strong ring-1 ring-primary' : 'border-line bg-muted/40 text-ink hover:border-primary/40'"
                >
                  <input
                    v-model="answers[question.id]"
                    type="radio"
                    :name="question.id"
                    :value="option"
                    class="size-4 accent-primary"
                  />
                  <span class="flex size-6 shrink-0 items-center justify-center rounded-full bg-muted font-extrabold text-xs text-ink-2">
                    {{ getOptionLabel(optIdx) }}
                  </span>
                  <span>{{ option }}</span>
                </label>
              </div>

              <!-- TỰ LUẬN: TEXTAREA & TỆP ĐÍNH KÈM (NR-04) -->
              <div v-else class="mt-3 space-y-3">
                <textarea
                  v-model="answers[question.id]"
                  class="field-input"
                  rows="4"
                  placeholder="Nhập câu trả lời tự luận của bạn (hoặc đính kèm tệp bên dưới)..."
                  :aria-label="`Câu trả lời cho câu ${index + 1}`"
                />

                <!-- KHU VỰC ĐÍNH KÈM FILE NỘP BÀI (NR-04) -->
                <div class="rounded-2xl border border-dashed border-line bg-surface/50 p-3.5">
                  <div class="flex flex-wrap items-center justify-between gap-2">
                    <span class="text-xs font-bold text-ink-2 flex items-center gap-1.5">
                      <AppIcon name="attach_file" :size="16" class="text-primary" />
                      Tệp đính kèm bài làm (PDF, ảnh, docx, mã nguồn; tối đa 3 tệp, &le; 20 MB/tệp):
                    </span>
                    <label class="cursor-pointer inline-flex items-center gap-1 text-xs font-extrabold text-primary hover:underline">
                      <input
                        type="file"
                        class="hidden"
                        accept=".pdf,.png,.jpg,.jpeg,.txt,.md,.docx,.py,.js,.ts,.java,.cpp,.c,.cs,.html,.css,.json,.sql"
                        :disabled="uploadingFile[question.id] || (questionFiles[question.id]?.length ?? 0) >= 3"
                        @change="(e) => onFileSelected(question.id, e)"
                      />
                      <AppIcon name="upload" :size="15" />
                      {{ uploadingFile[question.id] ? 'Đang tải lên...' : '+ Thêm tệp' }}
                    </label>
                  </div>

                  <!-- Danh sách tệp đã thêm -->
                  <div v-if="questionFiles[question.id]?.length" class="mt-2.5 space-y-1.5">
                    <div
                      v-for="file in questionFiles[question.id]"
                      :key="file.id"
                      class="flex items-center justify-between rounded-xl border border-line bg-white px-3 py-1.5 text-xs"
                    >
                      <div class="flex items-center gap-2 min-w-0">
                        <AppIcon name="description" :size="15" class="text-primary shrink-0" />
                        <span class="truncate font-semibold text-ink">{{ file.file_name }}</span>
                        <span class="text-[11px] text-ink-3">({{ formatBytes(file.file_size_bytes) }})</span>
                      </div>
                      <button
                        type="button"
                        class="text-danger hover:underline font-bold text-[11px] ml-2 shrink-0"
                        :disabled="deletingFile[file.id]"
                        @click="removeFile(question.id, file.id)"
                      >
                        {{ deletingFile[file.id] ? 'Đang xóa...' : 'Gỡ tệp' }}
                      </button>
                    </div>
                  </div>
                </div>
              </div>
            </fieldset>
          </li>
        </ol>

        <p v-if="submitError" class="mt-4 rounded-2xl border-2 border-danger/30 bg-danger-soft p-3 text-sm font-semibold text-danger" role="alert">
          {{ submitError }}
        </p>

        <div class="card sticky bottom-3 mt-6 flex flex-wrap items-center justify-between gap-3">
          <p class="text-sm font-extrabold text-ink-2 tabular-nums">Còn {{ unanswered }} câu chưa hoàn thành</p>
          <button type="submit" class="btn btn-primary btn-lg" :disabled="submitting">
            {{ submitting ? 'Đang nộp bài...' : 'Nộp bài' }}
          </button>
        </div>
      </form>
    </AsyncState>

    <ConfirmDialog
      :open="confirmOpen"
      title="Nộp bài"
      :message="unanswered ? `Bạn còn ${unanswered} câu chưa trả lời hoặc chưa đính kèm tệp. Vẫn nộp bài?` : 'Nộp bài và nhận nhận xét từ AI?'"
      confirm-label="Nộp bài"
      @close="confirmOpen = false"
      @confirm="submit"
    />
  </div>
</template>
