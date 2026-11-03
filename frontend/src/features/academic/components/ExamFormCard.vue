<script setup lang="ts">
import { computed, reactive, watch } from 'vue'
import type { Schemas } from '@/api/schema'
import AppIcon from '@/components/common/AppIcon.vue'
import { EXAM_SHIFTS, examDateInput, examInstant, findShift, shiftEnd } from '@/utils/exams'
import { formatTime } from '@/utils/format'

type Exam = Schemas['ExamData']

const CUSTOM_SHIFT = 'custom'

const props = defineProps<{
  courses: Schemas['CourseData'][]
  editing: Exam | null
  saving: boolean
}>()

const emit = defineEmits<{
  cancel: []
  save: [
    payload: {
      course_id: string
      title: string
      exam_at: string
      duration_minutes: number | null
      location: string | null
      notes: string | null
    },
  ]
}>()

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
  const course = props.courses.find((item) => item.id === form.course_id)
  return [course?.semester, course?.academic_year].filter(Boolean).join(' • ')
})

function reset(): void {
  Object.assign(form, {
    course_id: props.courses[0]?.id ?? '',
    title: '',
    date: '',
    shift: EXAM_SHIFTS[0]?.id ?? CUSTOM_SHIFT,
    start: '07:30',
    duration: '',
    location: '',
    notes: '',
  })
}

watch(
  () => [props.editing, props.courses] as const,
  ([exam]) => {
    if (!exam) {
      reset()
      return
    }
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
  },
  { immediate: true },
)

function submit(): void {
  const shift = EXAM_SHIFTS.find((item) => item.id === form.shift)
  emit('save', {
    course_id: form.course_id,
    title: form.title,
    exam_at: examInstant(form.date, shift?.start ?? form.start),
    duration_minutes: shift?.minutes ?? (form.duration ? Number(form.duration) : null),
    location: form.location || null,
    notes: form.notes || null,
  })
}
</script>

<template>
  <section class="card mt-8 scroll-mt-20" aria-labelledby="exam-form-title">
    <div class="flex flex-wrap items-center justify-between gap-3 border-b border-line pb-4">
      <div class="flex items-center gap-3">
        <span class="flex size-11 items-center justify-center rounded-2xl bg-primary-soft text-primary">
          <AppIcon name="edit_calendar" :size="22" />
        </span>
        <div>
          <h2 id="exam-form-title" class="text-base font-extrabold text-ink">{{ editing ? 'Sửa lịch thi' : 'Thêm lịch thi mới' }}</h2>
          <p class="text-xs font-medium text-ink-2">Nhập thông tin học phần để thêm vào kế hoạch thi cử</p>
        </div>
      </div>
      <span v-if="formSemester" class="chip chip-muted py-1">{{ formSemester }}</span>
    </div>
    <p v-if="!courses.length" class="mt-4 text-sm font-semibold text-ink-2">
      Bạn cần <RouterLink to="/courses" class="font-extrabold text-primary-strong hover:underline">thêm môn học</RouterLink> trước khi tạo lịch thi.
    </p>
    <form v-else class="mt-5 grid gap-4 md:grid-cols-6" @submit.prevent="submit">
      <div class="md:col-span-3">
        <label class="field-label" for="exam-course">Tên môn học / Mã môn học</label>
        <select id="exam-course" v-model="form.course_id" class="field-input" required>
          <option v-for="course in courses" :key="course.id" :value="course.id">
            {{ course.name }}<template v-if="course.course_code"> - {{ course.course_code }}</template>
          </option>
        </select>
      </div>
      <div class="md:col-span-3">
        <label class="field-label" for="exam-title">Kỳ thi</label>
        <input id="exam-title" v-model="form.title" class="field-input" list="exam-titles" placeholder="Giữa kỳ" maxlength="255" required />
        <datalist id="exam-titles">
          <option value="Giữa kỳ" />
          <option value="Cuối kỳ" />
        </datalist>
      </div>
      <div class="md:col-span-2">
        <label class="field-label" for="exam-date">Ngày thi</label>
        <input id="exam-date" v-model="form.date" class="field-input" type="date" required />
      </div>
      <div class="md:col-span-2">
        <label class="field-label" for="exam-shift">Ca thi & khung giờ</label>
        <select id="exam-shift" v-model="form.shift" class="field-input">
          <option v-for="shift in EXAM_SHIFTS" :key="shift.id" :value="shift.id">
            {{ shift.label }} ({{ shift.start }} - {{ shiftEnd(shift) }})
          </option>
          <option :value="CUSTOM_SHIFT">Giờ khác</option>
        </select>
      </div>
      <div class="md:col-span-2">
        <label class="field-label" for="exam-location">Phòng thi / giảng đường</label>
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
      <div class="flex justify-end gap-2.5 md:col-span-6">
        <button type="button" class="btn btn-muted" @click="emit('cancel')">Hủy bỏ</button>
        <button type="submit" class="btn btn-primary" :disabled="saving">
          <AppIcon name="check" :size="18" />{{ saving ? 'Đang lưu...' : 'Lưu lịch thi' }}
        </button>
      </div>
    </form>
  </section>
</template>
