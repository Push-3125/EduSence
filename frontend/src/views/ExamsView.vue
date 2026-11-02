<script setup lang="ts">
import { computed, nextTick, onMounted, reactive, ref } from 'vue'

import { apiRequest } from '@/api/client'
import type { Schemas } from '@/api/schema'
import AppIcon from '@/components/common/AppIcon.vue'
import AsyncState from '@/components/common/AsyncState.vue'
import ConfirmDialog from '@/components/common/ConfirmDialog.vue'
import PageHeader from '@/components/common/PageHeader.vue'
import { useAsync } from '@/composables/useAsync'
import { useCourses } from '@/composables/useCourses'
import { useToast } from '@/composables/useToast'
import { dayLabel, daysUntil, formatDate, formatTime, shortDayLabel, toDateTimeInput } from '@/utils/format'

type Exam = Schemas['ExamData']

const toast = useToast()
const { courses, courseName, run: loadCourses } = useCourses()
const { data, loading, error, run } = useAsync(async () => {
  const { data: exams } = await apiRequest('/api/v1/exams', 'get', {
    query: { upcoming_only: true, limit: 100 },
  })
  return [...exams.items].sort((a, b) => new Date(a.exam_at).getTime() - new Date(b.exam_at).getTime())
})

const nextExam = computed(() => data.value?.[0] ?? null)
const laterExams = computed(() => data.value?.slice(1) ?? [])

function timeRange(exam: Exam): string {
  if (!exam.duration_minutes) return formatTime(exam.exam_at)
  const end = new Date(new Date(exam.exam_at).getTime() + exam.duration_minutes * 60_000)
  return `${formatTime(exam.exam_at)} - ${formatTime(end)}`
}

const formSection = ref<HTMLElement | null>(null)
const saving = ref(false)
const editingId = ref<string | null>(null)
const form = reactive({ course_id: '', title: '', exam_at: '', duration_minutes: '', location: '', notes: '' })

function resetForm(): void {
  editingId.value = null
  Object.assign(form, { course_id: courses.value[0]?.id ?? '', title: '', exam_at: '', duration_minutes: '', location: '', notes: '' })
}

async function edit(exam?: Exam): Promise<void> {
  resetForm()
  if (exam) {
    editingId.value = exam.id
    Object.assign(form, {
      course_id: exam.course_id,
      title: exam.title,
      exam_at: toDateTimeInput(exam.exam_at),
      duration_minutes: exam.duration_minutes ? String(exam.duration_minutes) : '',
      location: exam.location ?? '',
      notes: exam.notes ?? '',
    })
  }
  await nextTick()
  formSection.value?.scrollIntoView({ behavior: 'smooth' })
}

async function save(): Promise<void> {
  saving.value = true
  const body = {
    course_id: form.course_id,
    title: form.title,
    exam_at: new Date(form.exam_at).toISOString(),
    duration_minutes: form.duration_minutes ? Number(form.duration_minutes) : null,
    location: form.location || null,
    notes: form.notes || null,
  }
  try {
    if (editingId.value) {
      await apiRequest('/api/v1/exams/{exam_id}', 'patch', { path: { exam_id: editingId.value }, body })
    } else {
      await apiRequest('/api/v1/exams', 'post', { body })
    }
    toast.success('Đã lưu lịch thi.')
    resetForm()
    await run()
  } catch (caught) {
    toast.error(caught)
  } finally {
    saving.value = false
  }
}

const deleting = ref<Exam | null>(null)
const deleteBusy = ref(false)

async function confirmDelete(): Promise<void> {
  if (!deleting.value) return
  deleteBusy.value = true
  try {
    await apiRequest('/api/v1/exams/{exam_id}', 'delete', { path: { exam_id: deleting.value.id } })
    toast.success('Đã xóa lịch thi.')
    deleting.value = null
    await run()
  } catch (caught) {
    toast.error(caught)
  } finally {
    deleteBusy.value = false
  }
}

onMounted(async () => {
  void run()
  await loadCourses()
  resetForm()
})
</script>

<template>
  <PageHeader title="Lịch thi" description="Lịch thi giữa kỳ, cuối kỳ và phòng thi của bạn.">
    <template #actions>
      <button type="button" class="btn btn-primary min-h-12" @click="edit()">
        <AppIcon name="add" :size="20" />
        Thêm lịch thi
      </button>
    </template>
  </PageHeader>

  <AsyncState
    :loading="loading"
    :error="error"
    :empty="!data?.length"
    empty-icon="event_available"
    empty-title="Chưa có lịch thi sắp tới"
    empty-hint="Thêm lịch thi để nhận nhắc nhở và theo dõi trên lịch."
    @retry="run"
  >
    <section v-if="nextExam" class="card !p-8">
      <div class="flex flex-wrap items-center justify-between gap-3">
        <span class="chip !bg-primary py-1 font-semibold !text-on-primary">SẮP DIỄN RA</span>
        <div class="flex flex-wrap items-center gap-2">
          <button type="button" class="btn btn-muted !min-h-9" @click="edit(nextExam ?? undefined)"><AppIcon name="edit" :size="16" />Sửa</button>
          <button type="button" class="btn btn-muted !min-h-9" @click="deleting = nextExam"><AppIcon name="delete" :size="16" />Xóa</button>
          <span class="chip py-1.5"><AppIcon name="timer" :size="16" />
            {{ daysUntil(nextExam.exam_at) === 0 ? 'Hôm nay' : `Còn ${daysUntil(nextExam.exam_at)} ngày nữa` }}
          </span>
        </div>
      </div>
      <p class="mt-5 text-xs font-medium tracking-wide text-ink-2 uppercase">{{ courseName(nextExam.course_id) }}</p>
      <h2 class="mt-1 text-2xl font-bold">{{ nextExam.title }}</h2>
      <div class="mt-5 grid gap-4 md:grid-cols-3">
        <div class="rounded-field bg-muted p-4">
          <p class="flex items-center gap-1 text-xs text-ink-2"><AppIcon name="calendar_today" :size="16" class="text-primary" />Ngày thi</p>
          <p class="mt-1 font-semibold">{{ dayLabel(nextExam.exam_at) }}</p>
          <p class="text-sm text-ink-2">{{ formatDate(nextExam.exam_at) }}</p>
        </div>
        <div class="rounded-field bg-muted p-4">
          <p class="flex items-center gap-1 text-xs text-ink-2"><AppIcon name="schedule" :size="16" class="text-primary" />Giờ thi</p>
          <p class="mt-1 font-semibold">{{ timeRange(nextExam) }}</p>
          <p v-if="nextExam.duration_minutes" class="text-sm text-ink-2">{{ nextExam.duration_minutes }} phút</p>
        </div>
        <div class="rounded-field bg-muted p-4">
          <p class="flex items-center gap-1 text-xs text-ink-2"><AppIcon name="meeting_room" :size="16" class="text-primary" />Phòng thi</p>
          <p class="mt-1 font-semibold">{{ nextExam.location || 'Chưa cập nhật' }}</p>
        </div>
      </div>
      <div class="mt-5 flex flex-wrap items-center gap-4 rounded-field bg-muted p-4">
        <span class="flex size-10 items-center justify-center rounded-full bg-primary-soft text-primary"><AppIcon name="auto_awesome" /></span>
        <p class="min-w-0 flex-1 basis-56 text-sm text-ink-2">
          <template v-if="nextExam.notes">{{ nextExam.notes }}</template>
          <template v-else>Ôn tập cùng trợ lý AI hoặc tạo bộ câu hỏi từ tài liệu của môn này.</template>
        </p>
        <RouterLink to="/questions" class="btn btn-primary"><AppIcon name="school" :size="18" />Ôn tập cùng AI</RouterLink>
      </div>
    </section>

    <section v-if="laterExams.length" class="mt-8">
      <div class="mb-3 flex flex-wrap items-end justify-between gap-2">
        <h2 class="text-xl font-semibold">Các môn thi tiếp theo</h2>
        <p class="text-xs text-ink-2">Tổng số: <strong class="font-semibold text-ink">{{ laterExams.length }} kỳ thi</strong></p>
      </div>
      <ul class="card !py-1">
        <li v-for="exam in laterExams" :key="exam.id" class="flex flex-wrap items-center gap-4 border-b border-line py-4 last:border-0">
          <span class="flex size-14 flex-col items-center justify-center rounded-field bg-muted text-center">
            <span class="text-xs font-medium text-ink-2">{{ shortDayLabel(exam.exam_at) }}</span>
            <span class="text-lg leading-none font-bold text-primary">{{ new Date(exam.exam_at).getDate() }}</span>
          </span>
          <div class="min-w-0 flex-1 basis-64">
            <p class="flex flex-wrap items-center gap-2 font-semibold">{{ exam.title }} <span class="chip">{{ courseName(exam.course_id) }}</span></p>
            <p class="mt-1 flex flex-wrap gap-x-4 text-xs text-ink-2">
              <span>{{ formatDate(exam.exam_at) }}</span>
              <span>{{ timeRange(exam) }}</span>
              <span v-if="exam.location">{{ exam.location }}</span>
            </p>
          </div>
          <button type="button" class="btn-icon" :aria-label="`Sửa ${exam.title}`" @click="edit(exam)"><AppIcon name="edit" :size="18" /></button>
          <button type="button" class="btn-icon" :aria-label="`Xóa ${exam.title}`" @click="deleting = exam"><AppIcon name="delete" :size="18" /></button>
        </li>
      </ul>
    </section>
  </AsyncState>

  <section ref="formSection" class="card mt-8 scroll-mt-20 !p-8">
    <div class="flex items-center gap-3 border-b border-line pb-4">
      <span class="flex size-10 items-center justify-center rounded-full bg-primary-soft text-primary"><AppIcon name="edit_calendar" /></span>
      <div>
        <h2 class="font-semibold">{{ editingId ? 'Sửa lịch thi' : 'Thêm lịch thi mới' }}</h2>
        <p class="text-sm text-ink-2">Nhập thông tin học phần để thêm vào kế hoạch thi cử</p>
      </div>
    </div>
    <p v-if="!courses.length" class="mt-4 text-sm text-ink-2">
      Bạn cần <RouterLink to="/courses" class="font-medium text-primary-strong hover:underline">thêm môn học</RouterLink> trước khi tạo lịch thi.
    </p>
    <form v-else class="mt-5 grid gap-4 md:grid-cols-6" @submit.prevent="save">
      <div class="md:col-span-3">
        <label class="field-label" for="exam-course">Môn học</label>
        <select id="exam-course" v-model="form.course_id" class="field-input" required>
          <option v-for="course in courses" :key="course.id" :value="course.id">{{ course.name }}</option>
        </select>
      </div>
      <div class="md:col-span-3">
        <label class="field-label" for="exam-title">Kỳ thi</label>
        <input id="exam-title" v-model="form.title" class="field-input" placeholder="Thi giữa kỳ" maxlength="255" required />
      </div>
      <div class="md:col-span-2">
        <label class="field-label" for="exam-at">Ngày & giờ thi</label>
        <input id="exam-at" v-model="form.exam_at" class="field-input" type="datetime-local" required />
      </div>
      <div class="md:col-span-2">
        <label class="field-label" for="exam-duration">Thời lượng (phút)</label>
        <input id="exam-duration" v-model="form.duration_minutes" class="field-input" type="number" min="1" />
      </div>
      <div class="md:col-span-2">
        <label class="field-label" for="exam-location">Phòng thi / giảng đường</label>
        <input id="exam-location" v-model="form.location" class="field-input" placeholder="P.502 - Giảng đường A1" />
      </div>
      <div class="md:col-span-6">
        <label class="field-label" for="exam-notes">Ghi chú</label>
        <textarea id="exam-notes" v-model="form.notes" class="field-input" rows="2" />
      </div>
      <div class="flex justify-end gap-3 md:col-span-6">
        <button type="button" class="btn btn-muted" @click="resetForm">Hủy bỏ</button>
        <button type="submit" class="btn btn-primary" :disabled="saving">
          <AppIcon name="check" :size="18" />
          {{ saving ? 'Đang lưu...' : 'Lưu lịch thi' }}
        </button>
      </div>
    </form>
  </section>

  <ConfirmDialog
    :open="Boolean(deleting)"
    title="Xóa lịch thi"
    :message="`Xóa lịch thi “${deleting?.title}”? Thao tác này không thể hoàn tác.`"
    :busy="deleteBusy"
    @close="deleting = null"
    @confirm="confirmDelete"
  />
</template>
