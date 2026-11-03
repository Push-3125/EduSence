<script setup lang="ts">
import { computed, onMounted, reactive, ref } from 'vue'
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

const route = useRoute()
const attemptId = String(route.params.attemptId)

const { data, loading, error, run } = useAsync(async (signal) => {
  const { data: attempt } = await apiRequest('/api/v1/practice/attempts/{attempt_id}', 'get', {
    path: { attempt_id: attemptId },
    signal,
  })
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
const submitError = ref('')
const confirmOpen = ref(false)
const submitted = ref<Schemas['AttemptResultDTO'] | null>(null)

const results = computed<Answer[]>(() => submitted.value?.results ?? data.value?.attempt.results ?? [])
const isFinished = computed(
  () => Boolean(submitted.value) || (data.value ? data.value.attempt.status !== 'in_progress' : false),
)
const unanswered = computed(
  () => (data.value?.questions ?? []).filter((question) => !answers[question.id]?.trim()).length,
)
const score = computed(() => {
  const total = submitted.value?.total_score ?? data.value?.attempt.total_score ?? 0
  const max = submitted.value?.max_score ?? data.value?.attempt.max_score ?? 0
  return { total, max, percent: max ? (total / max) * 100 : 0 }
})

function questionOptions(question: Schemas['PracticeQuestionDTO']): string[] {
  return (question.options ?? []).map(String)
}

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
  } catch (caught) {
    submitError.value = errorMessage(caught)
  } finally {
    submitting.value = false
  }
}

onMounted(run)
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
      :description="isFinished ? 'Kết quả bài luyện tập và nhận xét chi tiết từ AI.' : 'Trả lời các câu hỏi rồi nộp bài để nhận kết quả.'"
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
      <template v-if="isFinished">
        <section class="mb-6 flex flex-wrap items-center gap-5 rounded-[28px] bg-gradient-to-r from-[#6B43F6] via-[#5B34E6] to-[#4A20CA] p-6 text-white shadow-[0_8px_0_0_#3A12A8]">
          <div class="rounded-full bg-white p-1.5 text-ink">
            <ProgressRing :value="score.percent" :size="80" label="Điểm" />
          </div>
          <div>
            <span class="rounded-full bg-white/20 px-2.5 py-0.5 text-[10px] font-extrabold tracking-widest uppercase">KẾT QUẢ BÀI LÀM</span>
            <h2 class="mt-1 text-2xl font-extrabold text-white tabular-nums">Điểm của bạn: {{ score.total }}/{{ score.max }}</h2>
            <p class="mt-0.5 text-xs font-medium text-white/85">
              Câu tự luận được AI chấm theo từng tiêu chí (Rubric); hãy xem chi tiết bên dưới để cải thiện.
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

            <div class="mt-3 space-y-1.5 rounded-2xl border border-line bg-muted/40 p-3.5 text-sm">
              <p><span class="font-bold text-ink-2">Bạn trả lời:</span> <strong class="font-bold text-ink">{{ result.answer_text || '(Bỏ trống)' }}</strong></p>
              <p v-if="result.reference_answer">
                <span class="font-bold text-ink-2">Đáp án tham khảo:</span> <span class="font-semibold text-success">{{ result.reference_answer }}</span>
              </p>
            </div>

            <div v-if="result.feedback" class="mt-3 rounded-2xl border border-primary/30 bg-primary-soft/60 p-3.5 text-sm">
              <p class="mb-1 flex items-center gap-1.5 text-xs font-extrabold text-primary-strong">
                <AppIcon name="auto_awesome" :size="15" />Nhận xét tổng quát
              </p>
              <p class="font-medium whitespace-pre-wrap text-ink-2">{{ result.feedback }}</p>
            </div>

            <RubricBreakdownList :breakdown="result.rubric_breakdown" />

            <p v-if="result.rationale" class="mt-2 text-xs font-medium whitespace-pre-wrap text-ink-2">{{ result.rationale }}</p>
          </li>
        </ol>

        <RouterLink to="/questions" class="btn btn-primary mt-6">Về ngân hàng câu hỏi</RouterLink>
      </template>

      <form v-else-if="data" @submit.prevent="confirmOpen = true">
        <ol class="space-y-4">
          <li v-for="(question, index) in data.questions" :key="question.id" class="card">
            <fieldset>
              <legend class="text-base font-extrabold text-ink">Câu {{ index + 1 }}. {{ question.content }}</legend>
              <div v-if="questionOptions(question).length" class="mt-3.5 space-y-2.5">
                <label
                  v-for="option in questionOptions(question)"
                  :key="option"
                  class="flex cursor-pointer items-center gap-3 rounded-2xl border p-3.5 text-sm font-bold transition-colors shadow-2xs"
                  :class="answers[question.id] === option ? 'border-primary bg-primary-soft text-primary-strong ring-1 ring-primary' : 'border-line bg-muted/40 text-ink hover:border-primary/40'"
                >
                  <input v-model="answers[question.id]" type="radio" :name="question.id" :value="option" class="size-4 accent-primary" />
                  {{ option }}
                </label>
              </div>
              <textarea
                v-else
                v-model="answers[question.id]"
                class="field-input mt-3"
                rows="5"
                placeholder="Nhập câu trả lời tự luận của bạn..."
                :aria-label="`Câu trả lời cho câu ${index + 1}`"
              />
            </fieldset>
          </li>
        </ol>

        <p v-if="submitError" class="mt-4 rounded-2xl border-2 border-danger/30 bg-danger-soft p-3 text-sm font-semibold text-danger" role="alert">{{ submitError }}</p>

        <div class="card sticky bottom-3 mt-6 flex flex-wrap items-center justify-between gap-3">
          <p class="text-sm font-extrabold text-ink-2 tabular-nums">Còn {{ unanswered }} câu chưa trả lời</p>
          <button type="submit" class="btn btn-primary btn-lg" :disabled="submitting">
            {{ submitting ? 'AI đang chấm bài...' : 'Nộp bài' }}
          </button>
        </div>
      </form>
    </AsyncState>

    <ConfirmDialog
      :open="confirmOpen"
      title="Nộp bài"
      :message="unanswered ? `Bạn còn ${unanswered} câu chưa trả lời. Vẫn nộp bài?` : 'Nộp bài và xem kết quả?'"
      confirm-label="Nộp bài"
      @close="confirmOpen = false"
      @confirm="submit"
    />
  </div>
</template>
