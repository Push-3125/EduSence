<script setup lang="ts">
import { computed, onMounted, reactive, ref } from 'vue'
import { useRouter } from 'vue-router'

import { apiRequest } from '@/api/client'
import type { Schemas } from '@/api/schema'
import AppIcon from '@/components/common/AppIcon.vue'
import AsyncState from '@/components/common/AsyncState.vue'
import ConfirmDialog from '@/components/common/ConfirmDialog.vue'
import ModalDialog from '@/components/common/ModalDialog.vue'
import PageHeader from '@/components/common/PageHeader.vue'
import { useAsync } from '@/composables/useAsync'
import { useCourses } from '@/composables/useCourses'
import { useToast } from '@/composables/useToast'
import { errorMessage, formatDate } from '@/utils/format'
import { DIFFICULTY_LABELS, QUESTION_TYPE_LABELS } from '@/utils/labels'

type Bank = Schemas['QuestionBankDTO']

const COUNTS = [5, 10, 20]

const router = useRouter()
const toast = useToast()
const { courses, courseName, run: loadCourses } = useCourses()

const { data, loading, error, run } = useAsync(async () => {
  const [banks, attempts] = await Promise.all([
    apiRequest('/api/v1/question-banks', 'get', { query: { limit: 100 } }),
    apiRequest('/api/v1/practice/attempts', 'get', { query: { limit: 100 } }),
  ])
  return { banks: banks.data, attempts: attempts.data }
})

const documentsState = useAsync(async () => {
  const response = await apiRequest('/api/v1/documents', 'get', { query: { status: 'embedded', limit: 100 } })
  return response.data.items
})
const documents = computed(() => documentsState.data.value ?? [])

const banks = computed(() => data.value?.banks ?? [])
const answeredCount = computed(() => (data.value?.attempts ?? []).reduce((total, attempt) => total + (attempt.results?.length ?? 0), 0))

function attemptsOf(bankId: string) {
  return (data.value?.attempts ?? []).filter((attempt) => attempt.bank_id === bankId)
}

function bestScore(bankId: string): string | null {
  const scored = attemptsOf(bankId).filter((attempt) => attempt.total_score != null)
  if (!scored.length) return null
  const best = scored.reduce((top, attempt) => ((attempt.total_score ?? 0) > (top.total_score ?? 0) ? attempt : top))
  return `${best.total_score}/${best.max_score}`
}

function unfinishedAttempt(bankId: string) {
  return attemptsOf(bankId).find((attempt) => attempt.status === 'in_progress')
}

const generateForm = reactive({ document_id: '', question_type: 'multiple_choice', difficulty: 'medium', num_questions: 10 })
const generating = ref(false)
const generateError = ref('')

async function generate(): Promise<void> {
  generating.value = true
  generateError.value = ''
  try {
    await apiRequest('/api/v1/question-banks/generate', 'post', {
      body: { ...generateForm, num_questions: Number(generateForm.num_questions) },
    })
    toast.success('Đã tạo bộ câu hỏi.')
    await run()
  } catch (caught) {
    generateError.value = errorMessage(caught)
  } finally {
    generating.value = false
  }
}

const startingId = ref<string | null>(null)

async function practice(bank: Bank): Promise<void> {
  const existing = unfinishedAttempt(bank.id)
  if (existing) {
    await router.push({ name: 'practice', params: { attemptId: existing.id } })
    return
  }
  startingId.value = bank.id
  try {
    const { data: attempt } = await apiRequest('/api/v1/practice/banks/{bank_id}/attempts', 'post', {
      path: { bank_id: bank.id },
    })
    await router.push({ name: 'practice', params: { attemptId: attempt.attempt_id } })
  } catch (caught) {
    toast.error(caught)
  } finally {
    startingId.value = null
  }
}

const bankFormOpen = ref(false)
const bankForm = reactive({ name: '', description: '', course_id: '' })
const savingBank = ref(false)

async function saveBank(): Promise<void> {
  savingBank.value = true
  try {
    await apiRequest('/api/v1/question-banks', 'post', {
      body: { name: bankForm.name, description: bankForm.description || null, course_id: bankForm.course_id || null },
    })
    bankFormOpen.value = false
    Object.assign(bankForm, { name: '', description: '', course_id: '' })
    await run()
  } catch (caught) {
    toast.error(caught)
  } finally {
    savingBank.value = false
  }
}

const detailBank = ref<Bank | null>(null)
const detailStats = ref<Schemas['BankStatisticsDTO'] | null>(null)

async function openDetail(bank: Bank): Promise<void> {
  try {
    const [detail, stats] = await Promise.all([
      apiRequest('/api/v1/question-banks/{bank_id}', 'get', { path: { bank_id: bank.id } }),
      apiRequest('/api/v1/practice/banks/{bank_id}/statistics', 'get', { path: { bank_id: bank.id } }),
    ])
    detailBank.value = detail.data
    detailStats.value = stats.data
  } catch (caught) {
    toast.error(caught)
  }
}

const questionForm = reactive({ question_type: 'multiple_choice', content: '', options: '', correct_answer: '', explanation: '', difficulty: 'medium' })
const addingQuestion = ref(false)

async function addQuestion(): Promise<void> {
  if (!detailBank.value) return
  addingQuestion.value = true
  const options = questionForm.options.split('\n').map((line) => line.trim()).filter(Boolean)
  try {
    await apiRequest('/api/v1/question-banks/{bank_id}/questions', 'post', {
      path: { bank_id: detailBank.value.id },
      body: {
        question_type: questionForm.question_type,
        content: questionForm.content,
        options: questionForm.question_type === 'multiple_choice' ? options : null,
        correct_answer: questionForm.correct_answer || null,
        explanation: questionForm.explanation || null,
        difficulty: questionForm.difficulty,
      },
    })
    Object.assign(questionForm, { content: '', options: '', correct_answer: '', explanation: '' })
    await openDetail(detailBank.value)
    await run()
  } catch (caught) {
    toast.error(caught)
  } finally {
    addingQuestion.value = false
  }
}

async function deleteQuestion(questionId: string): Promise<void> {
  if (!detailBank.value) return
  try {
    await apiRequest('/api/v1/question-banks/{bank_id}/questions/{question_id}', 'delete', {
      path: { bank_id: detailBank.value.id, question_id: questionId },
    })
    await openDetail(detailBank.value)
    await run()
  } catch (caught) {
    toast.error(caught)
  }
}

const deleting = ref<Bank | null>(null)
const deleteBusy = ref(false)

async function confirmDelete(): Promise<void> {
  if (!deleting.value) return
  deleteBusy.value = true
  try {
    await apiRequest('/api/v1/question-banks/{bank_id}', 'delete', { path: { bank_id: deleting.value.id } })
    deleting.value = null
    toast.success('Đã xóa bộ câu hỏi.')
    await run()
  } catch (caught) {
    toast.error(caught)
  } finally {
    deleteBusy.value = false
  }
}

onMounted(async () => {
  void run()
  void loadCourses()
  await documentsState.run()
  generateForm.document_id = documents.value[0]?.id ?? ''
})
</script>

<template>
  <PageHeader eyebrow="Trợ lý AI" title="Câu hỏi ôn tập" description="Khởi tạo bộ đề trắc nghiệm và câu hỏi tự luận bám sát nội dung giáo trình để kiểm tra kiến thức trước kỳ thi.">
    <template #actions>
      <div class="flex items-center gap-3 rounded-full bg-card px-4 py-2 shadow-card">
        <span class="flex size-9 items-center justify-center rounded-full bg-primary-soft text-primary"><AppIcon name="verified" /></span>
        <div>
          <p class="text-xs font-medium text-ink-2 uppercase">Đã hoàn thành</p>
          <p class="text-sm font-semibold">{{ answeredCount }} câu hỏi đã luyện</p>
        </div>
      </div>
    </template>
  </PageHeader>

  <section class="card !p-8" aria-labelledby="generate-title">
    <div class="flex items-center gap-4">
      <AppIcon name="psychology" :size="32" class="text-primary" />
      <div>
        <h2 id="generate-title" class="text-lg font-semibold">Khởi tạo đề trắc nghiệm mới</h2>
        <p class="text-sm text-ink-2">Hệ thống AI sẽ quét tài liệu để trích xuất trọng tâm lý thuyết</p>
      </div>
    </div>

    <p v-if="!documents.length && !documentsState.loading.value" class="mt-5 text-sm text-ink-2">
      Chưa có tài liệu sẵn sàng. <RouterLink to="/documents" class="font-medium text-primary-strong hover:underline">Tải tài liệu lên</RouterLink> để tạo câu hỏi.
    </p>
    <form v-else class="mt-5 space-y-5" @submit.prevent="generate">
      <div>
        <label class="field-label" for="generate-document">Tài liệu học tập nguồn</label>
        <select id="generate-document" v-model="generateForm.document_id" class="field-input" required>
          <option v-for="doc in documents" :key="doc.id" :value="doc.id">{{ doc.title }}</option>
        </select>
      </div>
      <div class="grid gap-5 lg:grid-cols-3">
        <div>
          <p class="field-label">Hình thức câu hỏi</p>
          <div class="segmented" role="group" aria-label="Hình thức câu hỏi">
            <button v-for="(label, value) in QUESTION_TYPE_LABELS" :key="value" type="button" :aria-pressed="generateForm.question_type === value" @click="generateForm.question_type = value">{{ label }}</button>
          </div>
        </div>
        <div>
          <p class="field-label">Mức độ nhận thức</p>
          <div class="segmented" role="group" aria-label="Mức độ nhận thức">
            <button v-for="(label, value) in DIFFICULTY_LABELS" :key="value" type="button" :aria-pressed="generateForm.difficulty === value" @click="generateForm.difficulty = value">{{ label }}</button>
          </div>
        </div>
        <div>
          <p class="field-label">Số lượng câu hỏi</p>
          <div class="segmented" role="group" aria-label="Số lượng câu hỏi">
            <button v-for="count in COUNTS" :key="count" type="button" :aria-pressed="generateForm.num_questions === count" @click="generateForm.num_questions = count">{{ count }} câu</button>
          </div>
        </div>
      </div>
      <p v-if="generateError" class="rounded-field bg-danger-soft p-3 text-sm text-danger" role="alert">{{ generateError }}</p>
      <div class="flex flex-wrap items-center justify-between gap-3">
        <p class="flex items-center gap-1 text-sm text-ink-2"><AppIcon name="info" :size="18" class="text-primary" />Thao tác này tính vào hạn mức AI của bạn.</p>
        <button type="submit" class="btn btn-primary min-h-12" :disabled="generating">
          <AppIcon name="auto_awesome" :size="18" />
          {{ generating ? 'AI đang tạo câu hỏi...' : 'Tạo câu hỏi' }}
        </button>
      </div>
    </form>
  </section>

  <section class="mt-8" aria-labelledby="banks-title">
    <div class="mb-3 flex flex-wrap items-center justify-between gap-3">
      <h2 id="banks-title" class="flex flex-wrap items-center gap-2 text-2xl font-semibold">
        Ngân hàng bộ câu hỏi đã tạo
        <span class="chip">{{ banks.length }} bộ đề đã lưu</span>
      </h2>
      <button type="button" class="btn btn-muted" @click="bankFormOpen = true"><AppIcon name="add" :size="18" />Tạo bộ thủ công</button>
    </div>
    <AsyncState :loading="loading" :error="error" :empty="!banks.length" empty-icon="quiz" empty-title="Chưa có bộ câu hỏi nào" empty-hint="Tạo bộ đề đầu tiên từ tài liệu của bạn." @retry="run">
      <ul class="card !py-1">
        <li v-for="bank in banks" :key="bank.id" class="flex flex-wrap items-center gap-4 border-b border-line py-5 last:border-0">
          <span class="flex size-11 items-center justify-center rounded-field bg-primary-soft text-primary"><AppIcon name="quiz" /></span>
          <div class="min-w-0 flex-1 basis-64">
            <p class="flex flex-wrap items-center gap-2 text-xs text-ink-2">
              <span v-if="courseName(bank.course_id)" class="chip">{{ courseName(bank.course_id) }}</span>
              {{ formatDate(bank.created_at) }} · {{ bank.questions?.length ?? 0 }} câu hỏi
            </p>
            <p class="mt-1 font-semibold">{{ bank.name }}</p>
            <p class="mt-0.5 text-sm text-ink-2">
              <template v-if="bestScore(bank.id)">Điểm cao nhất: <strong class="text-primary-strong">{{ bestScore(bank.id) }}</strong> · Đã luyện {{ attemptsOf(bank.id).length }} lần</template>
              <template v-else>Chưa làm</template>
            </p>
          </div>
          <button type="button" class="btn btn-ghost" :disabled="startingId === bank.id || !bank.questions?.length" @click="practice(bank)">
            {{ unfinishedAttempt(bank.id) ? 'Tiếp tục làm' : 'Bắt đầu ôn tập' }}
            <AppIcon name="arrow_forward" :size="18" />
          </button>
          <button type="button" class="btn-icon" :aria-label="`Quản lý ${bank.name}`" @click="openDetail(bank)"><AppIcon name="edit" :size="18" /></button>
          <button type="button" class="btn-icon" :aria-label="`Xóa ${bank.name}`" @click="deleting = bank"><AppIcon name="delete" :size="18" /></button>
        </li>
      </ul>
    </AsyncState>
  </section>

  <ModalDialog :open="bankFormOpen" title="Tạo bộ câu hỏi" @close="bankFormOpen = false">
    <form class="space-y-4" @submit.prevent="saveBank">
      <div>
        <label class="field-label" for="bank-name">Tên bộ câu hỏi</label>
        <input id="bank-name" v-model="bankForm.name" class="field-input" maxlength="255" required />
      </div>
      <div>
        <label class="field-label" for="bank-course">Môn học</label>
        <select id="bank-course" v-model="bankForm.course_id" class="field-input">
          <option value="">Không gắn môn học</option>
          <option v-for="course in courses" :key="course.id" :value="course.id">{{ course.name }}</option>
        </select>
      </div>
      <div>
        <label class="field-label" for="bank-description">Mô tả</label>
        <textarea id="bank-description" v-model="bankForm.description" class="field-input" rows="2" />
      </div>
      <div class="flex justify-end gap-3">
        <button type="button" class="btn btn-muted" @click="bankFormOpen = false">Hủy bỏ</button>
        <button type="submit" class="btn btn-primary" :disabled="savingBank">Tạo bộ câu hỏi</button>
      </div>
    </form>
  </ModalDialog>

  <ModalDialog :open="Boolean(detailBank)" :title="detailBank?.name ?? ''" @close="detailBank = null">
    <template v-if="detailBank">
      <dl v-if="detailStats" class="grid grid-cols-3 gap-3 text-center">
        <div class="rounded-field bg-muted p-3"><dt class="text-xs text-ink-2">Lượt làm</dt><dd class="font-semibold">{{ detailStats.completed_attempts }}/{{ detailStats.total_attempts }}</dd></div>
        <div class="rounded-field bg-muted p-3"><dt class="text-xs text-ink-2">Điểm TB</dt><dd class="font-semibold">{{ detailStats.average_score.toFixed(1) }}</dd></div>
        <div class="rounded-field bg-muted p-3"><dt class="text-xs text-ink-2">Cao nhất</dt><dd class="font-semibold">{{ detailStats.highest_score }}/{{ detailStats.max_possible_score }}</dd></div>
      </dl>

      <ul class="mt-4 max-h-56 space-y-2 overflow-y-auto">
        <li v-for="question in detailBank.questions" :key="question.id" class="flex items-start gap-2 rounded-field bg-muted p-3 text-sm">
          <div class="min-w-0 flex-1">
            <p>{{ question.content }}</p>
            <p class="mt-1 text-xs text-ink-2">{{ QUESTION_TYPE_LABELS[question.question_type] ?? question.question_type }} · {{ DIFFICULTY_LABELS[question.difficulty ?? ''] ?? question.difficulty }}</p>
          </div>
          <button type="button" class="btn-icon !size-8" aria-label="Xóa câu hỏi" @click="deleteQuestion(question.id)"><AppIcon name="delete" :size="16" /></button>
        </li>
      </ul>

      <form class="mt-4 space-y-3 border-t border-line pt-4" @submit.prevent="addQuestion">
        <h3 class="font-semibold">Thêm câu hỏi</h3>
        <div class="grid gap-3 sm:grid-cols-2">
          <select v-model="questionForm.question_type" class="field-input" aria-label="Loại câu hỏi">
            <option v-for="(label, value) in QUESTION_TYPE_LABELS" :key="value" :value="value">{{ label }}</option>
          </select>
          <select v-model="questionForm.difficulty" class="field-input" aria-label="Mức độ">
            <option v-for="(label, value) in DIFFICULTY_LABELS" :key="value" :value="value">{{ label }}</option>
          </select>
        </div>
        <textarea v-model="questionForm.content" class="field-input" rows="2" placeholder="Nội dung câu hỏi" aria-label="Nội dung câu hỏi" required />
        <textarea v-if="questionForm.question_type === 'multiple_choice'" v-model="questionForm.options" class="field-input" rows="3" placeholder="Mỗi đáp án một dòng" aria-label="Các đáp án" required />
        <input v-model="questionForm.correct_answer" class="field-input" :placeholder="questionForm.question_type === 'multiple_choice' ? 'Đáp án đúng (khớp một dòng ở trên)' : 'Đáp án tham khảo'" aria-label="Đáp án đúng" />
        <input v-model="questionForm.explanation" class="field-input" placeholder="Giải thích (không bắt buộc)" aria-label="Giải thích" />
        <div class="flex justify-end"><button type="submit" class="btn btn-primary" :disabled="addingQuestion">Thêm câu hỏi</button></div>
      </form>
    </template>
  </ModalDialog>

  <ConfirmDialog
    :open="Boolean(deleting)"
    title="Xóa bộ câu hỏi"
    :message="`Xóa “${deleting?.name}” và toàn bộ câu hỏi của nó? Thao tác này không thể hoàn tác.`"
    :busy="deleteBusy"
    @close="deleting = null"
    @confirm="confirmDelete"
  />
</template>
