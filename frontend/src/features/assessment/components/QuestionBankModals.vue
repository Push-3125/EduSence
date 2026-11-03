<script setup lang="ts">
import { reactive, ref } from 'vue'

import { apiRequest } from '@/api/client'
import type { Schemas } from '@/api/schema'
import AppIcon from '@/components/common/AppIcon.vue'
import ModalDialog from '@/components/common/ModalDialog.vue'
import { useToast } from '@/composables/useToast'
import { DIFFICULTY_LABELS, QUESTION_TYPE_LABELS } from '@/utils/labels'

const props = defineProps<{
  bankFormOpen: boolean
  courses: Schemas['CourseData'][]
  detailBank: Schemas['QuestionBankDTO'] | null
  detailStats: Schemas['BankStatisticsDTO'] | null
}>()

const emit = defineEmits<{
  closeBankForm: []
  savedBank: []
  closeDetail: []
  refreshDetail: [bank: Schemas['QuestionBankDTO']]
}>()

const toast = useToast()

const bankForm = reactive({ name: '', description: '', course_id: '' })
const savingBank = ref(false)

async function saveBank(): Promise<void> {
  savingBank.value = true
  try {
    await apiRequest('/api/v1/question-banks', 'post', {
      body: {
        name: bankForm.name,
        description: bankForm.description || null,
        course_id: bankForm.course_id || null,
      },
    })
    Object.assign(bankForm, { name: '', description: '', course_id: '' })
    emit('closeBankForm')
    emit('savedBank')
  } catch (caught) {
    toast.error(caught)
  } finally {
    savingBank.value = false
  }
}

const questionForm = reactive({
  question_type: 'multiple_choice',
  content: '',
  options: '',
  correct_answer: '',
  explanation: '',
  difficulty: 'medium',
})
const addingQuestion = ref(false)

async function addQuestion(): Promise<void> {
  if (!props.detailBank) return
  addingQuestion.value = true
  const options = questionForm.options
    .split('\n')
    .map((line) => line.trim())
    .filter(Boolean)
  try {
    await apiRequest('/api/v1/question-banks/{bank_id}/questions', 'post', {
      path: { bank_id: props.detailBank.id },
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
    emit('refreshDetail', props.detailBank)
  } catch (caught) {
    toast.error(caught)
  } finally {
    addingQuestion.value = false
  }
}

async function deleteQuestion(questionId: string): Promise<void> {
  if (!props.detailBank) return
  try {
    await apiRequest('/api/v1/question-banks/{bank_id}/questions/{question_id}', 'delete', {
      path: { bank_id: props.detailBank.id, question_id: questionId },
    })
    emit('refreshDetail', props.detailBank)
  } catch (caught) {
    toast.error(caught)
  }
}
</script>

<template>
  <ModalDialog :open="bankFormOpen" title="Tạo bộ câu hỏi thủ công" size="sm" @close="emit('closeBankForm')">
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
      <div class="flex justify-end gap-2.5">
        <button type="button" class="btn btn-muted" @click="emit('closeBankForm')">Hủy bỏ</button>
        <button type="submit" class="btn btn-primary" :disabled="savingBank">Tạo bộ câu hỏi</button>
      </div>
    </form>
  </ModalDialog>

  <ModalDialog :open="Boolean(detailBank)" :title="detailBank?.name ?? ''" size="lg" @close="emit('closeDetail')">
    <template v-if="detailBank">
      <dl v-if="detailStats" class="grid grid-cols-3 gap-2.5 text-center tabular-nums">
        <div class="card-flat">
          <dt class="text-xs text-ink-2">Lượt làm</dt>
          <dd class="font-semibold">{{ detailStats.completed_attempts }}/{{ detailStats.total_attempts }}</dd>
        </div>
        <div class="card-flat">
          <dt class="text-xs text-ink-2">Điểm TB</dt>
          <dd class="font-semibold">{{ detailStats.average_score.toFixed(1) }}</dd>
        </div>
        <div class="card-flat">
          <dt class="text-xs text-ink-2">Cao nhất</dt>
          <dd class="font-semibold">{{ detailStats.highest_score }}/{{ detailStats.max_possible_score }}</dd>
        </div>
      </dl>

      <ul class="mt-4 max-h-56 space-y-2 overflow-y-auto">
        <li
          v-for="question in detailBank.questions"
          :key="question.id"
          class="flex items-start gap-2 rounded-field border border-line bg-muted/50 p-3 text-sm"
        >
          <div class="min-w-0 flex-1">
            <p class="font-medium">{{ question.content }}</p>
            <p class="mt-1 text-xs text-ink-2">
              {{ QUESTION_TYPE_LABELS[question.question_type] ?? question.question_type }} ·
              {{ DIFFICULTY_LABELS[question.difficulty ?? ''] ?? question.difficulty }}
            </p>
          </div>
          <button
            type="button"
            class="btn-icon btn-icon-sm"
            aria-label="Xóa câu hỏi"
            @click="deleteQuestion(question.id)"
          >
            <AppIcon name="delete" :size="16" />
          </button>
        </li>
      </ul>

      <form class="mt-4 space-y-3 border-t border-line pt-4" @submit.prevent="addQuestion">
        <h3 class="text-sm font-semibold">Thêm câu hỏi mới</h3>
        <div class="grid gap-3 sm:grid-cols-2">
          <select v-model="questionForm.question_type" class="field-input" aria-label="Loại câu hỏi">
            <option v-for="(label, value) in QUESTION_TYPE_LABELS" :key="value" :value="value">{{ label }}</option>
          </select>
          <select v-model="questionForm.difficulty" class="field-input" aria-label="Mức độ">
            <option v-for="(label, value) in DIFFICULTY_LABELS" :key="value" :value="value">{{ label }}</option>
          </select>
        </div>
        <textarea
          v-model="questionForm.content"
          class="field-input"
          rows="2"
          placeholder="Nội dung câu hỏi"
          aria-label="Nội dung câu hỏi"
          required
        />
        <textarea
          v-if="questionForm.question_type === 'multiple_choice'"
          v-model="questionForm.options"
          class="field-input"
          rows="3"
          placeholder="Mỗi đáp án một dòng"
          aria-label="Các đáp án"
          required
        />
        <input
          v-model="questionForm.correct_answer"
          class="field-input"
          :placeholder="questionForm.question_type === 'multiple_choice' ? 'Đáp án đúng (khớp một dòng ở trên)' : 'Đáp án tham khảo'"
          aria-label="Đáp án đúng"
        />
        <input
          v-model="questionForm.explanation"
          class="field-input"
          placeholder="Giải thích (không bắt buộc)"
          aria-label="Giải thích"
        />
        <div class="flex justify-end">
          <button type="submit" class="btn btn-primary btn-sm" :disabled="addingQuestion">Thêm câu hỏi</button>
        </div>
      </form>
    </template>
  </ModalDialog>
</template>
