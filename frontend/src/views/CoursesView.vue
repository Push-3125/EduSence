<script setup lang="ts">
import { computed, onMounted, reactive, ref } from 'vue'

import { apiRequest } from '@/api/client'
import type { Schemas } from '@/api/schema'
import AppIcon from '@/components/common/AppIcon.vue'
import AsyncState from '@/components/common/AsyncState.vue'
import ConfirmDialog from '@/components/common/ConfirmDialog.vue'
import ModalDialog from '@/components/common/ModalDialog.vue'
import ProgressBar from '@/components/common/ProgressBar.vue'
import RowMenu from '@/components/common/RowMenu.vue'
import { useAsync } from '@/composables/useAsync'
import { useConfirmAction } from '@/composables/useConfirmAction'
import { useToast } from '@/composables/useToast'
import { RISK_LABELS } from '@/utils/labels'

type Course = Schemas['CourseData']

const WEEKDAYS = ['Thứ Hai', 'Thứ Ba', 'Thứ Tư', 'Thứ Năm', 'Thứ Sáu', 'Thứ Bảy', 'Chủ nhật']
const STATUS_TABS = [
  { value: 'all', label: 'Tất cả' },
  { value: 'active', label: 'Đang học' },
  { value: 'archived', label: 'Lưu trữ' },
] as const

const toast = useToast()
const { data, loading, error, run } = useAsync(async () => {
  const [courses, progress, schedules] = await Promise.all([
    apiRequest('/api/v1/courses', 'get', { query: { limit: 100 } }),
    apiRequest('/api/v1/progress/courses', 'get'),
    apiRequest('/api/v1/schedules', 'get', { query: { limit: 100 } }),
  ])
  return { courses: courses.data.items, progress: progress.data, schedules: schedules.data.items }
})

const search = ref('')
const semester = ref('')
const status = ref<'all' | 'active' | 'archived'>('all')
const recalculating = ref(false)
const openSemester = ref('')

const semesters = computed(() => {
  const keys = (data.value?.courses ?? []).map(semesterKey).filter(Boolean)
  return [...new Set(keys)]
})
const visible = computed(() => {
  const query = search.value.trim().toLowerCase()
  return (data.value?.courses ?? []).filter(
    (course) =>
      (!semester.value || semesterKey(course) === semester.value) &&
      `${course.name} ${course.instructor ?? ''} ${course.course_code ?? ''}`.toLowerCase().includes(query),
  )
})
const active = computed(() => visible.value.filter((course) => course.status === 'active'))
const allActiveCount = computed(() => (data.value?.courses ?? []).filter((course) => course.status === 'active').length)
const averageProgress = computed(() => {
  const list = data.value?.progress ?? []
  return list.length ? Math.round(list.reduce((total, item) => total + item.progress_percent, 0) / list.length) : 0
})
const archivedGroups = computed(() => {
  const groups = new Map<string, Course[]>()
  for (const course of visible.value.filter((item) => item.status === 'archived')) {
    const key = semesterKey(course) || 'Chưa gắn học kỳ'
    groups.set(key, [...(groups.get(key) ?? []), course])
  }
  return [...groups.entries()].map(([title, courses]) => ({ title, courses }))
})

function semesterKey(course: Course): string {
  return [course.semester, course.academic_year].filter(Boolean).join(' - ')
}

const progressById = computed(() => new Map((data.value?.progress ?? []).map((item) => [item.course_id, item])))
// A course can have several weekly schedules; its row shows the first one.
const scheduleById = computed(() => new Map([...(data.value?.schedules ?? [])].reverse().map((item) => [item.course_id, item])))

function progressOf(id: string) {
  return progressById.value.get(id)
}

function atRisk(id: string): boolean {
  const risk = progressOf(id)?.risk_status
  return Boolean(risk) && risk !== 'on_track'
}

function scheduleText(id: string): string {
  const item = scheduleById.value.get(id)
  if (!item) return 'Chưa có lịch học'
  return `${WEEKDAYS[item.day_of_week]} (${item.start_time.slice(0, 5)} - ${item.end_time.slice(0, 5)})`
}

function locationOf(id: string): string {
  return scheduleById.value.get(id)?.location ?? ''
}

const formOpen = ref(false)
const saving = ref(false)
const editingId = ref<string | null>(null)
const form = reactive({ name: '', course_code: '', instructor: '', semester: '', academic_year: '', description: '' })

function openForm(course?: Course): void {
  editingId.value = course?.id ?? null
  Object.assign(form, {
    name: course?.name ?? '',
    course_code: course?.course_code ?? '',
    instructor: course?.instructor ?? '',
    semester: course?.semester ?? '',
    academic_year: course?.academic_year ?? '',
    description: course?.description ?? '',
  })
  formOpen.value = true
}

async function save(): Promise<void> {
  saving.value = true
  const body = {
    name: form.name,
    course_code: form.course_code || null,
    instructor: form.instructor || null,
    semester: form.semester || null,
    academic_year: form.academic_year || null,
    description: form.description || null,
  }
  try {
    if (editingId.value) {
      await apiRequest('/api/v1/courses/{course_id}', 'patch', { path: { course_id: editingId.value }, body })
    } else {
      await apiRequest('/api/v1/courses', 'post', { body })
    }
    toast.success('Đã lưu môn học.')
    formOpen.value = false
    await run()
  } catch (caught) {
    toast.error(caught)
  } finally {
    saving.value = false
  }
}

async function archive(course: Course): Promise<void> {
  try {
    await apiRequest('/api/v1/courses/{course_id}/archive', 'post', { path: { course_id: course.id } })
    toast.success('Đã lưu trữ môn học.')
    await run()
  } catch (caught) {
    toast.error(caught)
  }
}

async function restore(course: Course): Promise<void> {
  try {
    await apiRequest('/api/v1/courses/{course_id}', 'patch', {
      path: { course_id: course.id },
      body: { status: 'active' },
    })
    await run()
  } catch (caught) {
    toast.error(caught)
  }
}

async function recalculate(): Promise<void> {
  recalculating.value = true
  try {
    await apiRequest('/api/v1/progress/recalculate', 'post')
    toast.success('Đã cập nhật tiến độ.')
    await run()
  } catch (caught) {
    toast.error(caught)
  } finally {
    recalculating.value = false
  }
}

const { target: deleting, busy: deleteBusy, confirm: confirmDelete } = useConfirmAction<Course>({
  action: (course) => apiRequest('/api/v1/courses/{course_id}', 'delete', { path: { course_id: course.id } }),
  after: run,
  successMessage: 'Đã xóa môn học.',
})

onMounted(run)
</script>

<template>
  <header class="mb-6 flex flex-wrap items-end justify-between gap-4 border-b border-line pb-6">
    <div class="min-w-0">
      <h1 class="text-3xl font-bold">Môn học</h1>
      <p class="mt-1 text-ink-2">Quản lý học phần, giảng viên và tiến độ học tập theo từng kỳ</p>
    </div>
    <div v-if="data" class="flex flex-wrap items-center gap-3 rounded-full bg-muted px-4 py-2 text-sm">
      <AppIcon name="verified" :size="18" class="text-primary" />
      Đang học: <strong class="text-lg font-semibold text-primary-strong">{{ allActiveCount }}</strong> môn
      <span class="h-4 w-px bg-line" />
      <span class="flex items-center gap-1 text-xs font-medium text-ink-2"><span class="size-2 rounded-full bg-success" />Tiến độ TB: {{ averageProgress }}%</span>
    </div>
  </header>

  <div class="mb-6 flex flex-wrap items-center justify-between gap-3">
    <div class="flex flex-col items-start gap-3">
      <label class="relative flex items-center gap-2 rounded-full bg-card py-1 pr-2 pl-4 shadow-card">
        <AppIcon name="calendar_month" :size="20" class="text-primary" />
        <span class="sr-only">Lọc theo học kỳ</span>
        <select v-model="semester" class="min-h-9 cursor-pointer bg-transparent pr-2 text-sm font-medium outline-none">
          <option value="">Tất cả học kỳ</option>
          <option v-for="item in semesters" :key="item" :value="item">{{ item }}</option>
        </select>
        <span class="chip">{{ active.length }} môn đang học</span>
      </label>
      <div class="segmented bg-card! shadow-card" role="group" aria-label="Lọc theo trạng thái">
        <button
          v-for="tab in STATUS_TABS"
          :key="tab.value"
          type="button"
          :class="status === tab.value ? '!bg-primary !text-on-primary' : ''"
          :aria-pressed="status === tab.value"
          @click="status = tab.value"
        >
          {{ tab.label }}
        </button>
      </div>
    </div>
    <div class="flex flex-wrap items-center gap-3">
      <div class="relative">
        <AppIcon name="search" class="absolute top-3 left-4 text-ink-2" />
        <input v-model="search" class="field-input !rounded-full !bg-card pl-12 shadow-card" type="search" placeholder="Tìm môn học, giảng viên" aria-label="Tìm môn học hoặc giảng viên" />
      </div>
      <button type="button" class="btn btn-primary min-h-12" @click="openForm()">
        <AppIcon name="add" :size="20" />
        Thêm môn học
      </button>
    </div>
  </div>

  <AsyncState
    :loading="loading"
    :error="error"
    :empty="!data?.courses.length"
    empty-icon="menu_book"
    empty-title="Chưa có môn học nào"
    empty-hint="Thêm môn học để gắn bài tập, tài liệu và lịch thi."
    :rows="4"
    @retry="run"
  >
    <section v-if="status !== 'archived'" aria-labelledby="active-title">
      <div class="mb-3 flex flex-wrap items-center justify-between gap-2">
        <h2 id="active-title" class="flex items-center gap-2 text-xl font-semibold">
          <span class="size-2.5 rounded-full bg-primary" aria-hidden="true" />
          {{ semester ? `Học kỳ: ${semester}` : 'Môn học đang theo dõi' }}
        </h2>
        <button type="button" class="inline-flex cursor-pointer items-center gap-1 text-xs text-ink-2 hover:text-ink disabled:opacity-50" :disabled="recalculating" @click="recalculate">
          <AppIcon name="refresh" :size="16" />
          {{ recalculating ? 'Đang tính...' : 'Cập nhật tiến độ' }}
        </button>
      </div>
      <p v-if="!active.length" class="card text-center text-sm text-ink-2">Không có môn học phù hợp.</p>
      <ul v-else class="card !py-2">
        <li
          v-for="course in active"
          :key="course.id"
          class="grid items-center gap-4 border-b border-line py-5 last:border-0 lg:grid-cols-[minmax(0,5fr)_minmax(0,4fr)_minmax(0,4fr)_auto]"
        >
          <div class="flex min-w-0 gap-4">
            <span class="flex size-11 shrink-0 items-center justify-center rounded-field bg-primary-tint text-primary"><AppIcon name="menu_book" /></span>
            <div class="min-w-0">
              <p class="flex flex-wrap items-center gap-2 text-lg font-semibold">
                {{ course.name }}
                <span v-if="course.course_code" class="chip">{{ course.course_code }}</span>
                <span v-if="atRisk(course.id)" class="chip chip-danger"><AppIcon name="warning" :size="14" />{{ RISK_LABELS[progressOf(course.id)?.risk_status ?? ''] }}</span>
              </p>
              <p class="mt-0.5 text-xs text-ink-2">
                {{ semesterKey(course) || 'Chưa gắn học kỳ' }}<template v-if="locationOf(course.id)"> • {{ locationOf(course.id) }}</template>
              </p>
            </div>
          </div>
          <div class="min-w-0 space-y-1 text-sm">
            <p class="flex items-center gap-2"><AppIcon name="account_circle" :size="18" class="text-ink-2" /><span class="truncate font-medium">{{ course.instructor || 'Chưa có giảng viên' }}</span></p>
            <p class="flex items-center gap-2 text-ink-2"><AppIcon name="schedule" :size="18" /><span class="truncate">{{ scheduleText(course.id) }}</span></p>
          </div>
          <div>
            <div class="mb-1.5 flex justify-between gap-2 text-xs text-ink-2">
              <span>{{ progressOf(course.id)?.assignments_completed ?? 0 }}/{{ progressOf(course.id)?.assignments_total ?? 0 }} bài tập</span>
              <span class="font-semibold" :class="atRisk(course.id) ? 'text-danger' : 'text-primary'">{{ Math.round(progressOf(course.id)?.progress_percent ?? 0) }}%</span>
            </div>
            <ProgressBar :value="progressOf(course.id)?.progress_percent ?? 0" :tone="atRisk(course.id) ? 'danger' : 'primary'" :label="`Tiến độ ${course.name}`" />
          </div>
          <div class="flex items-center">
            <RouterLink :to="{ path: '/documents', query: { course: course.id } }" class="btn-icon" :aria-label="`Tài liệu của ${course.name}`"><AppIcon name="folder_open" /></RouterLink>
            <RouterLink :to="{ path: '/chat', query: { course: course.id } }" class="btn-icon" :aria-label="`Hỏi AI về ${course.name}`"><AppIcon name="smart_toy" /></RouterLink>
            <RowMenu :label="`Thao tác với ${course.name}`">
              <button type="button" @click="openForm(course)"><AppIcon name="edit" :size="18" />Sửa môn học</button>
              <button type="button" @click="archive(course)"><AppIcon name="archive" :size="18" />Lưu trữ</button>
              <button type="button" class="text-danger" @click="deleting = course"><AppIcon name="delete" :size="18" />Xóa môn học</button>
            </RowMenu>
          </div>
        </li>
      </ul>
    </section>

    <section v-if="status !== 'active'" :class="status === 'all' ? 'mt-10' : ''" aria-labelledby="past-title">
      <h2 id="past-title" class="text-xl font-semibold">Các học kỳ trước</h2>
      <p class="mb-3 text-sm text-ink-2">Các môn học đã lưu trữ, nhóm theo học kỳ</p>
      <p v-if="!archivedGroups.length" class="card text-center text-sm text-ink-2">Chưa có môn học nào được lưu trữ.</p>
      <div v-for="group in archivedGroups" :key="group.title" class="card mb-3 !py-4">
        <button type="button" class="flex w-full cursor-pointer flex-wrap items-center gap-3 text-left" :aria-expanded="openSemester === group.title" @click="openSemester = openSemester === group.title ? '' : group.title">
          <AppIcon name="folder" class="text-ink-2" />
          <span class="text-lg font-semibold">{{ group.title }}</span>
          <span class="chip chip-muted py-1">{{ group.courses.length }} môn học • Đã lưu trữ</span>
          <AppIcon :name="openSemester === group.title ? 'expand_less' : 'expand_more'" class="ml-auto text-ink-2" />
        </button>
        <ul v-if="openSemester === group.title" class="mt-3 border-t border-line">
          <li v-for="course in group.courses" :key="course.id" class="flex flex-wrap items-center gap-3 border-b border-line py-3 last:border-0">
            <span class="min-w-0 flex-1 basis-48 font-medium">{{ course.name }}</span>
            <span v-if="course.instructor" class="text-sm text-ink-2">{{ course.instructor }}</span>
            <button type="button" class="btn btn-muted !min-h-9" @click="restore(course)">Khôi phục</button>
            <button type="button" class="btn-icon" :aria-label="`Xóa ${course.name}`" @click="deleting = course"><AppIcon name="delete" :size="18" /></button>
          </li>
        </ul>
      </div>
    </section>
  </AsyncState>

  <ModalDialog :open="formOpen" :title="editingId ? 'Sửa môn học' : 'Thêm môn học'" @close="formOpen = false">
    <form class="space-y-4" @submit.prevent="save">
      <div>
        <label class="field-label" for="course-name">Tên môn học</label>
        <input id="course-name" v-model="form.name" class="field-input" maxlength="255" required />
      </div>
      <div class="grid gap-4 sm:grid-cols-2">
        <div>
          <label class="field-label" for="course-code">Mã môn</label>
          <input id="course-code" v-model="form.course_code" class="field-input" placeholder="CSDL_202" />
        </div>
        <div>
          <label class="field-label" for="course-instructor">Giảng viên</label>
          <input id="course-instructor" v-model="form.instructor" class="field-input" />
        </div>
        <div>
          <label class="field-label" for="course-semester">Học kỳ</label>
          <input id="course-semester" v-model="form.semester" class="field-input" placeholder="HK2" />
        </div>
        <div>
          <label class="field-label" for="course-year">Năm học</label>
          <input id="course-year" v-model="form.academic_year" class="field-input" placeholder="2025-2026" />
        </div>
      </div>
      <div>
        <label class="field-label" for="course-description">Mô tả</label>
        <textarea id="course-description" v-model="form.description" class="field-input" rows="3" />
      </div>
      <div class="flex justify-end gap-3">
        <button type="button" class="btn btn-muted" @click="formOpen = false">Hủy bỏ</button>
        <button type="submit" class="btn btn-primary" :disabled="saving">{{ saving ? 'Đang lưu...' : 'Lưu môn học' }}</button>
      </div>
    </form>
  </ModalDialog>

  <ConfirmDialog
    :open="Boolean(deleting)"
    title="Xóa môn học"
    :message="`Xóa môn “${deleting?.name}”? Dữ liệu liên quan có thể bị ảnh hưởng và không thể hoàn tác.`"
    :busy="deleteBusy"
    @close="deleting = null"
    @confirm="confirmDelete"
  />
</template>
