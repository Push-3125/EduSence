<script setup lang="ts">
import { computed, onMounted, reactive, ref, watch } from 'vue'
import { useRoute, useRouter } from 'vue-router'

import { apiRequest } from '@/api/client'
import type { Schemas } from '@/api/schema'
import AppIcon from '@/components/common/AppIcon.vue'
import AsyncState from '@/components/common/AsyncState.vue'
import ConfirmDialog from '@/components/common/ConfirmDialog.vue'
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

const route = useRoute()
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
const banksById = computed(() => new Map(banks.value.map((bank) => [bank.id, bank])))
const answeredCount = computed(() =>
  (data.value?.attempts ?? []).reduce((total, attempt) => {
    if (attempt.results?.length) return total + attempt.results.length
    if (attempt.status === 'graded') {
      return total + (banksById.value.get(attempt.bank_id)?.questions?.length ?? 0)
    }
    return total
  }, 0),
)

const courseFilter = ref(typeof route.query.course === 'string' ? route.query.course : '')
const customCount = ref(false)

watch(
  () => route.query.course,
  (c) => {
    if (typeof c === 'string') courseFilter.value = c
  },
)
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

function latestGradedAttempt(bankId: string) {
  return attemptsOf(bankId).find((attempt) => attempt.status === 'graded')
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
  const initialDoc = typeof route.query.document === 'string'
    ? documents.value.find((d) => d.id === route.query.document)
    : null
  generateForm.document_id = initialDoc?.id ?? documents.value[0]?.id ?? ''
})
</script>

<template>
  <div class="space-y-6">
    <div class="grid grid-cols-1 lg:grid-cols-12 gap-5 items-start">
      <!-- ================================================================= -->
      <!-- CỘT 1 (NGOÀI CÙNG BÊN TRÁI): BỘ LỌC ĐỀ THI & CHỈ SỐ LUYỆN TẬP      -->
      <!-- ================================================================= -->
      <aside class="lg:col-span-3 xl:col-span-3 flex flex-col gap-4">
        <div class="bg-card rounded-2xl border border-line p-4 shadow-xs space-y-4">
          <!-- Header with Manual Create Button -->
          <div class="flex items-center justify-between gap-2">
            <div class="flex items-center gap-2 min-w-0">
              <AppIcon name="quiz" :size="20" class="text-primary shrink-0" />
              <h2 class="text-sm font-bold text-ink truncate">Ngân hàng đề thi</h2>
              <span class="rounded-full bg-primary-soft text-primary px-2 py-0.5 text-xs font-bold">
                {{ visibleBanks.length }}
              </span>
            </div>

            <button
              type="button"
              class="inline-flex items-center gap-1 rounded-xl bg-primary px-3 py-1.5 text-xs font-semibold text-white shadow-xs hover:bg-primary-hover transition-colors cursor-pointer shrink-0"
              @click="bankFormOpen = true"
            >
              <AppIcon name="add" :size="15" />
              <span>Tạo bộ</span>
            </button>
          </div>

          <!-- Practice Stats Card -->
          <div class="rounded-xl border border-line/60 bg-surface/60 p-3 space-y-2 text-xs">
            <div class="flex items-center justify-between">
              <span class="text-ink-3">Số câu đã luyện:</span>
              <strong class="text-primary font-bold">{{ answeredCount }} câu</strong>
            </div>
            <div class="flex items-center justify-between">
              <span class="text-ink-3">Lượt làm bài:</span>
              <strong class="text-ink font-bold">{{ data?.attempts?.length ?? 0 }} lượt</strong>
            </div>
          </div>

          <!-- Readiness Progress Ring Card -->
          <div v-if="readiness" class="rounded-xl border border-primary/20 bg-primary-soft/40 p-3 text-center space-y-2">
            <p class="text-[11px] font-bold uppercase tracking-wider text-primary">Mức độ sẵn sàng thi</p>
            <div class="flex justify-center py-1">
              <ProgressRing :value="readiness.percent" :size="64" label="Mức độ sẵn sàng thi" />
            </div>
            <p class="text-[11px] font-semibold text-ink-2">
              {{ readiness.score }}/{{ readiness.max }} điểm • {{ readiness.attempts }} bài đã chấm
            </p>
          </div>

          <!-- Filter by Course -->
          <div class="space-y-2">
            <p class="text-[11px] font-bold uppercase tracking-wider text-ink-3">Lọc theo môn học</p>
            <select
              v-model="courseFilter"
              class="w-full rounded-xl border border-line bg-surface px-3 py-2 text-xs font-semibold text-ink outline-none focus:border-primary cursor-pointer"
            >
              <option value="">Tất cả môn học</option>
              <option v-for="course in courses" :key="course.id" :value="course.id">{{ course.name }}</option>
            </select>
          </div>
        </div>

        <RouterLink
          to="/courses"
          class="rounded-xl border border-primary-border bg-primary-soft p-3.5 flex items-start gap-3 hover:border-primary/50 transition-colors shadow-xs"
        >
          <AppIcon name="auto_awesome" :size="20" class="text-primary mt-0.5 shrink-0" />
          <div class="text-xs">
            <p class="font-bold text-ink">Luyện đề ma trận đại học</p>
            <p class="text-ink-2 text-[11px] mt-0.5 leading-snug">
              Vào trực tiếp từng Môn học để sinh đề Giữa kỳ (25 câu), Cuối kỳ (27 câu) chuẩn Bloom!
            </p>
          </div>
        </RouterLink>
      </aside>

      <!-- ================================================================= -->
      <!-- CỘT 2 (NỘI DUNG CHÍNH): TẠO ĐỀ AI & DANH SÁCH BỘ CÂU HỎI          -->
      <!-- ================================================================= -->
      <main class="lg:col-span-9 xl:col-span-9 flex flex-col gap-5">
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

        <section aria-labelledby="banks-title">
          <div class="mb-4 flex items-center justify-between">
            <h2 id="banks-title" class="text-base font-bold text-ink flex items-center gap-2">
              <span class="size-2 rounded-full bg-primary" />
              <span>Danh sách bộ câu hỏi</span>
              <span class="text-xs text-ink-3">({{ visibleBanks.length }} bộ đề)</span>
            </h2>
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
                <RouterLink
                  v-if="latestGradedAttempt(bank.id)"
                  :to="{ name: 'practice', params: { attemptId: latestGradedAttempt(bank.id)!.id } }"
                  class="btn btn-muted btn-sm"
                >
                  Xem kết quả
                </RouterLink>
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
      </main>
    </div>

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
  </div>
</template>
