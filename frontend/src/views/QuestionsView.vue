<script setup lang="ts">
import { computed, onMounted, reactive, ref } from 'vue'
import { useRouter } from 'vue-router'

import { apiRequest } from '@/api/client'
import type { Schemas } from '@/api/schema'
import AppIcon from '@/components/common/AppIcon.vue'
import AsyncState from '@/components/common/AsyncState.vue'
import ConfirmDialog from '@/components/common/ConfirmDialog.vue'
import PageHeader from '@/components/common/PageHeader.vue'
import ProgressRing from '@/components/common/ProgressRing.vue'
import RowMenu from '@/components/common/RowMenu.vue'
import { useAsync } from '@/composables/useAsync'
import { useConfirmAction } from '@/composables/useConfirmAction'
import { useCourses } from '@/composables/useCourses'
import { useToast } from '@/composables/useToast'
import QuestionBankModals from '@/features/assessment/components/QuestionBankModals.vue'
import { errorMessage, formatDate } from '@/utils/format'
import { DIFFICULTY_LABELS, QUESTION_TYPE_LABELS } from '@/utils/labels'

type Bank = Schemas['QuestionBankDTO']

const COUNTS = [5, 10, 20]

const router = useRouter()
const toast = useToast()
const { courses, courseName, run: loadCourses } = useCourses()

const { data, loading, error, run } = useAsync(async (signal) => {
  const [banks, attempts] = await Promise.all([
    apiRequest('/api/v1/question-banks', 'get', { query: { limit: 100 }, signal }),
    apiRequest('/api/v1/practice/attempts', 'get', { query: { limit: 100 }, signal }),
  ])
  return { banks: banks.data, attempts: attempts.data }
})

const documentsState = useAsync(async (signal) => {
  const response = await apiRequest('/api/v1/documents', 'get', {
    query: { status: 'embedded', limit: 100 },
    signal,
  })
  return response.data.items
})
const documents = computed(() => documentsState.data.value ?? [])

const banks = computed(() => data.value?.banks ?? [])
const answeredCount = computed(() =>
  (data.value?.attempts ?? []).reduce((total, attempt) => total + (attempt.results?.length ?? 0), 0),
)

const courseFilter = ref('')
const customCount = ref(false)
const visibleBanks = computed(() =>
  banks.value.filter((bank) => !courseFilter.value || bank.course_id === courseFilter.value),
)
const readiness = computed(() => {
  const bankIds = new Set(visibleBanks.value.map((bank) => bank.id))
  const graded = (data.value?.attempts ?? []).filter(
    (attempt) => bankIds.has(attempt.bank_id) && attempt.total_score != null && attempt.max_score,
  )
  const score = graded.reduce((total, attempt) => total + (attempt.total_score ?? 0), 0)
  const max = graded.reduce((total, attempt) => total + (attempt.max_score ?? 0), 0)
  return max ? { score, max, percent: (score / max) * 100, attempts: graded.length } : null
})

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

const generateForm = reactive({
  document_id: '',
  question_type: 'multiple_choice',
  difficulty: 'medium',
  num_questions: 10,
})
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

async function handleDetailRefresh(bank: Bank): Promise<void> {
  await openDetail(bank)
  await run()
}

const { target: deleting, busy: deleteBusy, confirm: confirmDelete } = useConfirmAction<Bank>({
  action: (bank) => apiRequest('/api/v1/question-banks/{bank_id}', 'delete', { path: { bank_id: bank.id } }),
  after: run,
  successMessage: 'Đã xóa bộ câu hỏi.',
})

onMounted(async () => {
  void run()
  void loadCourses()
  await documentsState.run()
  generateForm.document_id = documents.value[0]?.id ?? ''
})
</script>

<template>
  <PageHeader
    eyebrow="Luyện thi & tự đánh giá"
    title="Câu hỏi ôn tập"
    description="Khởi tạo bộ đề trắc nghiệm và câu hỏi tự luận bám sát nội dung giáo trình."
  >
    <template #actions>
      <span class="chip chip-success tabular-nums">
        <AppIcon name="verified" :size="15" />Đã luyện {{ answeredCount }} câu
      </span>
      <button type="button" class="btn btn-muted btn-sm" @click="bankFormOpen = true">
        <AppIcon name="add" :size="16" />Tạo bộ thủ công
      </button>
    </template>
  </PageHeader>

  <section class="card" aria-labelledby="generate-title">
    <div class="mb-4 flex items-center gap-3 border-b border-line pb-3">
      <span class="flex size-11 items-center justify-center rounded-2xl bg-primary-soft text-primary">
        <AppIcon name="psychology" :size="22" />
      </span>
      <div>
        <h2 id="generate-title" class="text-base font-extrabold text-ink">Khởi tạo đề ôn tập bằng AI</h2>
        <p class="text-xs font-medium text-ink-2">AI trích xuất trọng tâm lý thuyết từ tài liệu đã lập chỉ mục</p>
      </div>
    </div>

    <p v-if="!documents.length && !documentsState.loading.value" class="text-sm font-semibold text-ink-2">
      Chưa có tài liệu sẵn sàng.
      <RouterLink to="/documents" class="font-extrabold text-primary-strong hover:underline">Tải tài liệu lên</RouterLink>
      để tạo câu hỏi bằng AI, hoặc bấm <strong>Tạo bộ thủ công</strong> ở góc phải.
    </p>

    <form v-else class="space-y-4" @submit.prevent="generate">
      <div>
        <label class="field-label" for="generate-document">Tài liệu học tập nguồn</label>
        <select id="generate-document" v-model="generateForm.document_id" class="field-input" required>
          <option v-for="doc in documents" :key="doc.id" :value="doc.id">
            {{ courseName(doc.course_id) ? `${courseName(doc.course_id)} - ` : '' }}{{ doc.title }}
          </option>
        </select>
      </div>

      <div class="grid gap-4 lg:grid-cols-3">
        <div>
          <p class="field-label">Hình thức câu hỏi</p>
          <div class="segmented" role="group" aria-label="Hình thức câu hỏi">
            <button
              v-for="(label, value) in QUESTION_TYPE_LABELS"
              :key="value"
              type="button"
              :aria-pressed="generateForm.question_type === value"
              @click="generateForm.question_type = value"
            >
              {{ label }}
            </button>
          </div>
        </div>
        <div>
          <p class="field-label">Mức độ nhận thức</p>
          <div class="segmented" role="group" aria-label="Mức độ nhận thức">
            <button
              v-for="(label, value) in DIFFICULTY_LABELS"
              :key="value"
              type="button"
              :aria-pressed="generateForm.difficulty === value"
              @click="generateForm.difficulty = value"
            >
              {{ label }}
            </button>
          </div>
        </div>
        <div>
          <p class="field-label">Số lượng câu hỏi</p>
          <div class="segmented" role="group" aria-label="Số lượng câu hỏi">
            <button
              v-for="count in COUNTS"
              :key="count"
              type="button"
              :aria-pressed="!customCount && generateForm.num_questions === count"
              @click="
                customCount = false;
                generateForm.num_questions = count
              "
            >
              {{ count }} câu
            </button>
            <button type="button" :aria-pressed="customCount" @click="customCount = true">Tùy chỉnh</button>
          </div>
          <input
            v-if="customCount"
            v-model.number="generateForm.num_questions"
            class="field-input mt-2"
            type="number"
            min="1"
            max="20"
            aria-label="Số câu hỏi tùy chỉnh, từ 1 đến 20"
            required
          />
        </div>
      </div>

      <p v-if="generateError" class="rounded-2xl border-2 border-danger/30 bg-danger-soft p-3 text-sm font-semibold text-danger" role="alert">{{ generateError }}</p>

      <div class="flex flex-wrap items-center justify-between gap-3 border-t border-line pt-3">
        <p class="flex items-center gap-1.5 text-xs font-medium text-ink-2">
          <AppIcon name="info" :size="16" class="text-primary" />Tính vào hạn mức sử dụng AI trong ngày.
        </p>
        <button type="submit" class="btn btn-primary" :disabled="generating">
          <AppIcon name="auto_awesome" :size="18" />
          {{ generating ? 'AI đang tạo câu hỏi...' : 'Tạo câu hỏi' }}
        </button>
      </div>
    </form>
  </section>

  <section class="mt-8" aria-labelledby="banks-title">
    <div class="mb-4 flex flex-wrap items-center justify-between gap-3">
      <h2 id="banks-title" class="flex items-center gap-2 text-lg font-extrabold text-ink">
        Ngân hàng bộ câu hỏi
        <span class="chip tabular-nums">{{ visibleBanks.length }}</span>
      </h2>
      <label class="flex items-center gap-2">
        <span class="sr-only">Lọc theo môn học</span>
        <select v-model="courseFilter" class="field-input w-52 rounded-full">
          <option value="">Tất cả môn học</option>
          <option v-for="course in courses" :key="course.id" :value="course.id">{{ course.name }}</option>
        </select>
      </label>
    </div>

    <AsyncState
      :loading="loading"
      :error="error"
      :empty="!visibleBanks.length"
      empty-icon="quiz"
      :empty-title="courseFilter ? 'Môn này chưa có bộ câu hỏi' : 'Chưa có bộ câu hỏi nào'"
      empty-hint="Tạo bộ đề đầu tiên từ tài liệu hoặc tạo thủ công."
      @retry="run"
    >
      <ul class="space-y-3">
        <li
          v-for="bank in visibleBanks"
          :key="bank.id"
          class="card flex flex-wrap items-center gap-4 p-4 transition-colors hover:border-primary/40"
        >
          <span class="flex size-12 items-center justify-center rounded-2xl bg-primary-soft text-primary">
            <AppIcon name="quiz" :size="22" />
          </span>
          <div class="min-w-0 flex-1 basis-64">
            <div class="flex flex-wrap items-center gap-2 text-xs font-semibold text-ink-2">
              <span v-if="courseName(bank.course_id)" class="rounded-md bg-primary-soft px-2 py-0.5 text-[10px] font-extrabold tracking-wider text-primary-strong uppercase">{{ courseName(bank.course_id) }}</span>
              <span class="tabular-nums">{{ formatDate(bank.created_at) }} • {{ bank.questions?.length ?? 0 }} câu</span>
            </div>
            <p class="mt-1 text-base font-extrabold text-ink">{{ bank.name }}</p>
            <p class="mt-0.5 flex flex-wrap items-center gap-2 text-xs font-semibold text-ink-2 tabular-nums">
              <template v-if="bestScore(bank.id)">
                Điểm cao nhất: <strong class="font-extrabold text-primary">{{ bestScore(bank.id) }}</strong> • Đã luyện {{ attemptsOf(bank.id).length }} lần
              </template>
              <template v-else>
                <span class="chip chip-muted">Chưa làm</span>
              </template>
            </p>
          </div>
          <button
            type="button"
            class="btn btn-primary btn-sm"
            :disabled="startingId === bank.id || !bank.questions?.length"
            @click="practice(bank)"
          >
            {{ unfinishedAttempt(bank.id) ? 'Tiếp tục làm' : 'Bắt đầu ôn tập' }}
            <AppIcon name="arrow_forward" :size="16" />
          </button>
          <RowMenu :label="`Thao tác với ${bank.name}`">
            <button type="button" @click="openDetail(bank)"><AppIcon name="edit" :size="18" />Quản lý câu hỏi</button>
            <button type="button" class="text-danger" @click="deleting = bank"><AppIcon name="delete" :size="18" />Xóa bộ câu hỏi</button>
          </RowMenu>
        </li>
      </ul>
    </AsyncState>
  </section>

  <section v-if="readiness" class="card mt-5 flex flex-wrap items-center gap-4" aria-labelledby="readiness-title">
    <ProgressRing :value="readiness.percent" :size="76" label="Mức độ sẵn sàng thi" />
    <div class="min-w-0 flex-1 basis-64">
      <h2 id="readiness-title" class="text-base font-extrabold text-ink">
        Mức độ sẵn sàng thi{{ courseFilter ? ` môn ${courseName(courseFilter)}` : '' }}
      </h2>
      <p class="text-xs font-semibold text-ink-2 tabular-nums">
        Bạn đã đạt {{ readiness.score }}/{{ readiness.max }} điểm trong {{ readiness.attempts }} lượt làm đã chấm.
      </p>
    </div>
  </section>

  <QuestionBankModals
    :bank-form-open="bankFormOpen"
    :courses="courses"
    :detail-bank="detailBank"
    :detail-stats="detailStats"
    @close-bank-form="bankFormOpen = false"
    @saved-bank="run"
    @close-detail="detailBank = null"
    @refresh-detail="handleDetailRefresh"
  />

  <ConfirmDialog
    :open="Boolean(deleting)"
    title="Xóa bộ câu hỏi"
    :message="`Xóa “${deleting?.name}” và toàn bộ câu hỏi của nó? Thao tác này không thể hoàn tác.`"
    :busy="deleteBusy"
    @close="deleting = null"
    @confirm="confirmDelete"
  />
</template>
