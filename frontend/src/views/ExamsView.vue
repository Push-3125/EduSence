<script setup lang="ts">
import { computed, nextTick, onMounted, reactive, ref } from 'vue'

import { apiRequest } from '@/api/client'
import type { Schemas } from '@/api/schema'
import AppIcon from '@/components/common/AppIcon.vue'
import AsyncState from '@/components/common/AsyncState.vue'
import ConfirmDialog from '@/components/common/ConfirmDialog.vue'
import { useAsync } from '@/composables/useAsync'
import { useConfirmAction } from '@/composables/useConfirmAction'
import { useCourses } from '@/composables/useCourses'
import { useToast } from '@/composables/useToast'
import { EXAM_SHIFTS, examDateInput, examInstant, findShift, shiftEnd } from '@/utils/exams'
import { dayLabel, daysUntil, formatDate, formatTime, shortDayLabel } from '@/utils/format'

type Exam = Schemas['ExamData']

const CUSTOM_SHIFT = 'custom'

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

function courseOf(id: string) {
  return courses.value.find((course) => course.id === id)
}

function examDocuments(exam: Exam) {
  return { path: '/documents', query: { course: exam.course_id } }
}

const formSection = ref<HTMLElement | null>(null)
const saving = ref(false)
const editingId = ref<string | null>(null)
const form = reactive({
  course_id: '',
  title: '',
  date: '',
  shift: EXAM_SHIFTS[0]?.id ?? CUSTOM_SHIFT,
  start: '07:30',
  duration: '',
  location: '',
  notes: '',
})
const formSemester = computed(() => {
  const course = courseOf(form.course_id)
  return [course?.semester, course?.academic_year].filter(Boolean).join(' • ')
})

function resetForm(): void {
  editingId.value = null
  Object.assign(form, {
    course_id: courses.value[0]?.id ?? '',
    title: '',
    date: '',
    shift: EXAM_SHIFTS[0]?.id ?? CUSTOM_SHIFT,
    start: '07:30',
    duration: '',
    location: '',
    notes: '',
  })
}

async function edit(exam?: Exam | null): Promise<void> {
  resetForm()
  if (exam) {
    editingId.value = exam.id
    Object.assign(form, {
      course_id: exam.course_id,
      title: exam.title,
      date: examDateInput(exam.exam_at),
      shift: findShift(exam.exam_at, exam.duration_minutes)?.id ?? CUSTOM_SHIFT,
      start: formatTime(exam.exam_at),
      duration: exam.duration_minutes ? String(exam.duration_minutes) : '',
      location: exam.location ?? '',
      notes: exam.notes ?? '',
    })
  }
  await nextTick()
  formSection.value?.scrollIntoView?.({ behavior: 'smooth' })
}

async function save(): Promise<void> {
  saving.value = true
  const shift = EXAM_SHIFTS.find((item) => item.id === form.shift)
  const body = {
    course_id: form.course_id,
    title: form.title,
    exam_at: examInstant(form.date, shift?.start ?? form.start),
    duration_minutes: shift?.minutes ?? (form.duration ? Number(form.duration) : null),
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

const { target: deleting, busy: deleteBusy, confirm: confirmDelete } = useConfirmAction<Exam>({
  action: (exam) => apiRequest('/api/v1/exams/{exam_id}', 'delete', { path: { exam_id: exam.id } }),
  after: run,
  successMessage: 'Đã xóa lịch thi.',
})

onMounted(async () => {
  void run()
  await loadCourses()
  resetForm()
})
</script>

<template>
  <header class="mb-6 flex flex-wrap items-end justify-between gap-4">
    <div class="min-w-0">
      <h1 class="text-4xl font-bold">Lịch thi</h1>
      <p class="mt-1 text-ink-2">Lịch thi giữa kỳ, cuối kỳ và phòng thi của bạn.</p>
    </div>
    <button type="button" class="btn btn-primary min-h-12" @click="edit()">
      <AppIcon name="add" :size="20" />
      Thêm lịch thi
    </button>
  </header>

  <AsyncState
    :loading="loading"
    :error="error"
    :empty="!data?.length"
    empty-icon="event_available"
    empty-title="Chưa có lịch thi sắp tới"
    empty-hint="Thêm lịch thi để nhận nhắc nhở và theo dõi trên lịch."
    @retry="run"
  >
    <section v-if="nextExam" class="card relative overflow-hidden !p-8" aria-labelledby="next-exam">
      <div class="pointer-events-none absolute -top-16 -right-16 size-64 rounded-full bg-primary-soft/70 blur-3xl" aria-hidden="true" />
      <div class="relative">
        <div class="flex flex-wrap items-center justify-between gap-3">
          <div class="flex flex-wrap items-center gap-2">
            <span class="chip !bg-primary py-1 font-semibold !text-on-primary">SẮP DIỄN RA</span>
            <span v-if="courseOf(nextExam.course_id)?.course_code" class="chip chip-muted py-1">Mã môn: {{ courseOf(nextExam.course_id)?.course_code }}</span>
          </div>
          <div class="flex flex-wrap items-center gap-2">
            <button type="button" class="btn btn-muted !min-h-8 !px-3 !text-xs" @click="edit(nextExam)"><AppIcon name="edit" :size="16" />Sửa</button>
            <button type="button" class="btn btn-muted !min-h-8 !px-3 !text-xs" @click="deleting = nextExam"><AppIcon name="delete" :size="16" />Xóa</button>
            <span class="chip !bg-primary py-1.5 !text-on-primary"><AppIcon name="timer" :size="16" />
              {{ daysUntil(nextExam.exam_at) === 0 ? 'Hôm nay' : `Còn ${daysUntil(nextExam.exam_at)} ngày nữa` }}
            </span>
          </div>
        </div>
        <p class="mt-6 text-xs font-medium tracking-wide text-ink-2 uppercase">{{ courseName(nextExam.course_id) }}</p>
        <h2 id="next-exam" class="mt-1 text-3xl font-bold">{{ nextExam.title }}</h2>
        <div class="mt-6 grid gap-3 md:grid-cols-3">
          <div class="rounded-field border border-line bg-muted p-4">
            <p class="flex items-center gap-1 text-xs text-ink-2"><AppIcon name="calendar_today" :size="16" class="text-primary" />Ngày thi</p>
            <p class="mt-1 font-semibold">{{ dayLabel(nextExam.exam_at) }}</p>
            <p class="text-sm text-ink-2">{{ formatDate(nextExam.exam_at) }}</p>
          </div>
          <div class="rounded-field border border-line bg-muted p-4">
            <p class="flex items-center gap-1 text-xs text-ink-2"><AppIcon name="schedule" :size="16" class="text-primary" />Ca thi & Giờ thi</p>
            <p class="mt-1 font-semibold">{{ findShift(nextExam.exam_at, nextExam.duration_minutes)?.label ?? 'Giờ thi' }}</p>
            <p class="text-sm text-ink-2">{{ timeRange(nextExam) }}</p>
          </div>
          <div class="rounded-field border border-line bg-muted p-4">
            <p class="flex items-center gap-1 text-xs text-ink-2"><AppIcon name="meeting_room" :size="16" class="text-primary" />Phòng thi</p>
            <p class="mt-1 font-semibold">{{ nextExam.location || 'Chưa cập nhật' }}</p>
          </div>
        </div>
        <div class="mt-5 flex flex-wrap items-center gap-4 rounded-field border border-line bg-muted p-4">
          <span class="flex size-10 items-center justify-center rounded-full bg-primary-soft text-primary"><AppIcon name="auto_awesome" /></span>
          <div class="min-w-0 flex-1 basis-56 text-sm">
            <p class="font-semibold">Ôn tập cùng Trợ lý AI</p>
            <p class="text-xs text-ink-2">{{ nextExam.notes || 'Tạo bộ câu hỏi từ tài liệu của môn này để kiểm tra kiến thức trước ngày thi.' }}</p>
          </div>
          <RouterLink to="/questions" class="btn btn-primary"><AppIcon name="school" :size="18" />Ôn tập đề cương AI</RouterLink>
          <RouterLink :to="examDocuments(nextExam)" class="btn btn-muted"><AppIcon name="folder_open" :size="18" />Mở tài liệu ôn tập</RouterLink>
        </div>
      </div>
    </section>

    <section v-if="laterExams.length" class="mt-10" aria-labelledby="later-exams">
      <div class="mb-3 flex flex-wrap items-end justify-between gap-2">
        <div>
          <h2 id="later-exams" class="text-2xl font-semibold">Các môn thi tiếp theo</h2>
          <p class="text-sm text-ink-2">Danh sách được sắp xếp theo trình tự thời gian dự thi</p>
        </div>
        <p class="text-xs text-ink-2">Tổng số: <strong class="font-semibold text-ink">{{ laterExams.length }} kỳ thi</strong></p>
      </div>
      <ul class="card !py-1">
        <li v-for="exam in laterExams" :key="exam.id" class="flex flex-wrap items-center gap-4 border-b border-line py-4 last:border-0">
          <span class="flex size-14 flex-col items-center justify-center rounded-field bg-muted text-center">
            <span class="text-xs font-medium text-ink-2">{{ shortDayLabel(exam.exam_at) }}</span>
            <span class="text-lg leading-none font-bold text-primary">{{ String(new Date(exam.exam_at).getDate()).padStart(2, '0') }}</span>
          </span>
          <div class="min-w-0 flex-1 basis-64">
            <p class="flex flex-wrap items-center gap-2 text-lg font-semibold">{{ courseName(exam.course_id) || exam.title }} <span class="chip">{{ exam.title }}</span></p>
            <p class="mt-1 flex flex-wrap gap-x-4 text-xs text-ink-2">
              <span class="flex items-center gap-1"><AppIcon name="calendar_today" :size="14" />{{ formatDate(exam.exam_at) }} ({{ dayLabel(exam.exam_at) }})</span>
              <span class="flex items-center gap-1"><AppIcon name="schedule" :size="14" />{{ timeRange(exam) }}</span>
              <span v-if="exam.location" class="flex items-center gap-1"><AppIcon name="meeting_room" :size="14" />{{ exam.location }}</span>
            </p>
          </div>
          <RouterLink :to="examDocuments(exam)" class="inline-flex items-center gap-1 text-sm font-medium text-primary hover:underline"><AppIcon name="menu_book" :size="18" />Chi tiết & Đề cương</RouterLink>
          <button type="button" class="btn-icon" :aria-label="`Sửa ${exam.title}`" @click="edit(exam)"><AppIcon name="edit" :size="18" /></button>
          <button type="button" class="btn-icon" :aria-label="`Xóa ${exam.title}`" @click="deleting = exam"><AppIcon name="delete" :size="18" /></button>
        </li>
      </ul>
    </section>
  </AsyncState>

  <section ref="formSection" class="card mt-10 scroll-mt-20 border border-line !p-8" aria-labelledby="exam-form-title">
    <div class="flex flex-wrap items-center justify-between gap-3 border-b border-line pb-4">
      <div class="flex items-center gap-3">
        <span class="flex size-10 items-center justify-center rounded-full bg-primary-soft text-primary"><AppIcon name="edit_calendar" /></span>
        <div>
          <h2 id="exam-form-title" class="text-lg font-semibold">{{ editingId ? 'Sửa lịch thi' : 'Thêm lịch thi mới' }}</h2>
          <p class="text-sm text-ink-2">Nhập thông tin học phần để thêm vào kế hoạch thi cử</p>
        </div>
      </div>
      <span v-if="formSemester" class="chip chip-muted py-1">{{ formSemester }}</span>
    </div>
    <p v-if="!courses.length" class="mt-4 text-sm text-ink-2">
      Bạn cần <RouterLink to="/courses" class="font-medium text-primary-strong hover:underline">thêm môn học</RouterLink> trước khi tạo lịch thi.
    </p>
    <form v-else class="mt-5 grid gap-4 md:grid-cols-6" @submit.prevent="save">
      <div class="md:col-span-3">
        <label class="mb-2 flex items-center gap-1 text-xs font-medium tracking-wide text-ink-2 uppercase" for="exam-course"><AppIcon name="menu_book" :size="16" class="text-primary" />Tên môn học / Mã môn học</label>
        <select id="exam-course" v-model="form.course_id" class="field-input" required>
          <option v-for="course in courses" :key="course.id" :value="course.id">{{ course.name }}<template v-if="course.course_code"> - {{ course.course_code }}</template></option>
        </select>
      </div>
      <div class="md:col-span-3">
        <label class="mb-2 flex items-center gap-1 text-xs font-medium tracking-wide text-ink-2 uppercase" for="exam-title"><AppIcon name="assignment" :size="16" class="text-primary" />Kỳ thi</label>
        <input id="exam-title" v-model="form.title" class="field-input" list="exam-titles" placeholder="Giữa kỳ" maxlength="255" required />
        <datalist id="exam-titles">
          <option value="Giữa kỳ" />
          <option value="Cuối kỳ" />
        </datalist>
      </div>
      <div class="md:col-span-2">
        <label class="mb-2 flex items-center gap-1 text-xs font-medium tracking-wide text-ink-2 uppercase" for="exam-date"><AppIcon name="calendar_today" :size="16" class="text-primary" />Ngày thi</label>
        <input id="exam-date" v-model="form.date" class="field-input" type="date" required />
      </div>
      <div class="md:col-span-2">
        <label class="mb-2 flex items-center gap-1 text-xs font-medium tracking-wide text-ink-2 uppercase" for="exam-shift"><AppIcon name="schedule" :size="16" class="text-primary" />Ca thi & khung giờ</label>
        <select id="exam-shift" v-model="form.shift" class="field-input">
          <option v-for="shift in EXAM_SHIFTS" :key="shift.id" :value="shift.id">{{ shift.label }} ({{ shift.start }} - {{ shiftEnd(shift) }})</option>
          <option :value="CUSTOM_SHIFT">Giờ khác</option>
        </select>
      </div>
      <div class="md:col-span-2">
        <label class="mb-2 flex items-center gap-1 text-xs font-medium tracking-wide text-ink-2 uppercase" for="exam-location"><AppIcon name="meeting_room" :size="16" class="text-primary" />Phòng thi / giảng đường</label>
        <input id="exam-location" v-model="form.location" class="field-input" placeholder="VD: P.502 - Giảng đường A1" />
      </div>
      <template v-if="form.shift === CUSTOM_SHIFT">
        <div class="md:col-span-3">
          <label class="field-label" for="exam-start">Giờ bắt đầu</label>
          <input id="exam-start" v-model="form.start" class="field-input" type="time" required />
        </div>
        <div class="md:col-span-3">
          <label class="field-label" for="exam-duration">Thời lượng (phút)</label>
          <input id="exam-duration" v-model="form.duration" class="field-input" type="number" min="1" />
        </div>
      </template>
      <div class="md:col-span-6">
        <label class="field-label" for="exam-notes">Ghi chú</label>
        <textarea id="exam-notes" v-model="form.notes" class="field-input" rows="2" />
      </div>
      <div class="flex justify-end gap-3 md:col-span-6">
        <button type="button" class="btn border border-line text-ink-2 hover:bg-muted" @click="resetForm">Hủy bỏ</button>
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
