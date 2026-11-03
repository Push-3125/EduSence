<script setup lang="ts">
import { computed, onMounted, ref } from 'vue'

import { apiRequest } from '@/api/client'
import type { Schemas } from '@/api/schema'
import AppIcon from '@/components/common/AppIcon.vue'
import AsyncState from '@/components/common/AsyncState.vue'
import ConfirmDialog from '@/components/common/ConfirmDialog.vue'
import PageHeader from '@/components/common/PageHeader.vue'
import ProgressBar from '@/components/common/ProgressBar.vue'
import RowMenu from '@/components/common/RowMenu.vue'
import { useAsync } from '@/composables/useAsync'
import { useConfirmAction } from '@/composables/useConfirmAction'
import { invalidateCourses } from '@/composables/useCourses'
import { useToast } from '@/composables/useToast'
import CourseFormModal from '@/features/academic/components/CourseFormModal.vue'
import { RISK_LABELS } from '@/utils/labels'

type Course = Schemas['CourseData']

const WEEKDAYS = ['Thứ Hai', 'Thứ Ba', 'Thứ Tư', 'Thứ Năm', 'Thứ Sáu', 'Thứ Bảy', 'Chủ nhật']
const COURSE_THEMES = [
  { banner: 'from-[#6B43F6] via-[#5B34E6] to-[#3A12A8]', pill: 'bg-primary-soft text-primary-strong', icon: 'code' },
  { banner: 'from-[#10B981] via-[#059669] to-[#047857]', pill: 'bg-success-soft text-success', icon: 'terminal' },
  { banner: 'from-[#F59E0B] via-[#D97706] to-[#B45309]', pill: 'bg-warning-soft text-warning', icon: 'analytics' },
  { banner: 'from-[#F43F5E] via-[#E11D48] to-[#BE123C]', pill: 'bg-danger-soft text-danger', icon: 'psychology' },
] as const
const STATUS_TABS = [
  { value: 'all', label: 'Tất cả' },
  { value: 'active', label: 'Đang học' },
  { value: 'archived', label: 'Lưu trữ' },
] as const

function themeOf(index: number) {
  return COURSE_THEMES[index % COURSE_THEMES.length] ?? COURSE_THEMES[0]
}

const toast = useToast()
const { data, loading, error, run } = useAsync(async () => {
  const [courses, progress, schedules] = await Promise.all([
    apiRequest('/api/v1/courses', 'get', { query: { limit: 100 } }),
    apiRequest('/api/v1/progress/courses', 'get'),
    apiRequest('/api/v1/schedules', 'get', { query: { limit: 100 } }),
  ])
  return {
    courses: courses.data.items,
    totalCourses: courses.data.total,
    progress: progress.data,
    schedules: schedules.data.items,
  }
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
const editingCourse = ref<Course | null>(null)

function openForm(course?: Course): void {
  editingCourse.value = course ?? null
  formOpen.value = true
}

async function refreshAll(): Promise<void> {
  invalidateCourses()
  await run()
}

async function save(body: {
  name: string
  course_code: string | null
  instructor: string | null
  semester: string | null
  academic_year: string | null
  description: string | null
}): Promise<void> {
  saving.value = true
  try {
    if (editingCourse.value) {
      await apiRequest('/api/v1/courses/{course_id}', 'patch', { path: { course_id: editingCourse.value.id }, body })
    } else {
      await apiRequest('/api/v1/courses', 'post', { body })
    }
    toast.success('Đã lưu môn học.')
    formOpen.value = false
    await refreshAll()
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
    await refreshAll()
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
    await refreshAll()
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
  after: refreshAll,
  successMessage: 'Đã xóa môn học.',
})

onMounted(run)
</script>

<template>
  <PageHeader eyebrow="Học phần đại học" title="Môn học" description="Quản lý học phần, giảng viên và tiến độ học tập theo từng kỳ">
    <template #actions>
      <div v-if="data" class="flex flex-wrap items-center gap-3 rounded-full border-2 border-line bg-card px-4 py-2 text-xs shadow-sm">
        <AppIcon name="verified" :size="16" class="text-primary" />
        <span>Đang học: <strong class="font-extrabold text-primary-strong tabular-nums">{{ allActiveCount }}</strong> môn</span>
        <span class="h-3.5 w-0.5 bg-line" />
        <span class="flex items-center gap-1.5 font-bold text-ink-2 tabular-nums">
          <span class="size-2.5 rounded-full bg-success" />Tiến độ TB: {{ averageProgress }}%
        </span>
      </div>
      <button type="button" class="btn btn-primary" @click="openForm()">
        <AppIcon name="add" :size="18" />Thêm môn học
      </button>
    </template>
  </PageHeader>

  <div class="mb-6 flex flex-wrap items-center justify-between gap-3">
    <div class="flex flex-wrap items-center gap-3">
      <label class="flex items-center gap-2 rounded-full border-2 border-line bg-card px-4 py-1.5 shadow-sm">
        <AppIcon name="calendar_month" :size="18" class="text-primary" />
        <span class="sr-only">Lọc theo học kỳ</span>
        <select v-model="semester" class="min-h-8 cursor-pointer bg-transparent pr-2 text-xs font-extrabold outline-none">
          <option value="">Tất cả học kỳ</option>
          <option v-for="item in semesters" :key="item" :value="item">{{ item }}</option>
        </select>
        <span class="chip tabular-nums">{{ active.length }} môn đang học</span>
      </label>
      <div class="segmented" role="group" aria-label="Lọc theo trạng thái">
        <button
          v-for="tab in STATUS_TABS"
          :key="tab.value"
          type="button"
          :aria-pressed="status === tab.value"
          @click="status = tab.value"
        >
          {{ tab.label }}
        </button>
      </div>
    </div>
    <div class="relative w-full sm:w-72">
      <AppIcon name="search" class="pointer-events-none absolute top-3 left-4 text-ink-3" />
      <input
        v-model="search"
        class="field-input rounded-full pl-11"
        type="search"
        placeholder="Tìm môn học, giảng viên..."
        aria-label="Tìm môn học hoặc giảng viên"
      />
    </div>
  </div>

  <p v-if="(data?.totalCourses ?? 0) > 100" class="mb-4 rounded-field border-2 border-line bg-muted px-4 py-2 text-xs font-bold text-ink-2">
    Đang hiển thị 100 môn học gần nhất trong tổng số {{ data?.totalCourses }} môn học.
  </p>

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
      <div class="mb-4 flex flex-wrap items-center justify-between gap-2">
        <h2 id="active-title" class="flex items-center gap-2.5 text-lg font-extrabold tracking-tight text-ink">
          <span class="size-2.5 rounded-full bg-primary" aria-hidden="true" />
          {{ semester ? `Học kỳ: ${semester}` : 'Môn học đang theo dõi' }}
        </h2>
        <button
          type="button"
          class="btn btn-muted btn-sm"
          :disabled="recalculating"
          @click="recalculate"
        >
          <AppIcon name="refresh" :size="15" />{{ recalculating ? 'Đang tính...' : 'Cập nhật tiến độ' }}
        </button>
      </div>
      <p v-if="!active.length" class="card text-center text-sm font-semibold text-ink-2">Không có môn học phù hợp.</p>
      <ul v-else class="grid gap-4 sm:grid-cols-2 xl:grid-cols-3">
        <li
          v-for="(course, index) in active"
          :key="course.id"
          class="card group flex flex-col justify-between p-4 transition-transform duration-200 hover:-translate-y-0.5"
        >
          <div>
            <!-- Concentric Banner Header (outer 24px - p-4 16px => inner rounded-xl) -->
            <div
              class="relative mb-3.5 flex h-28 flex-col justify-between overflow-hidden rounded-xl bg-gradient-to-br p-3.5 text-white"
              :class="themeOf(index).banner"
            >
              <svg
                class="pointer-events-none absolute -top-3 -right-3 size-24 text-white/15"
                viewBox="0 0 100 100"
                fill="currentColor"
                aria-hidden="true"
              >
                <path d="M50 0 C54 36 64 46 100 50 C64 54 54 64 50 100 C46 64 36 54 0 50 C36 46 46 36 50 0 Z" />
              </svg>
              <div class="relative z-10 flex items-center justify-between gap-2">
                <span class="rounded-full bg-black/25 px-2.5 py-0.5 text-[10px] font-extrabold tracking-wider text-white uppercase backdrop-blur-xs">
                  {{ course.course_code || 'HỌC PHẦN' }}
                </span>
                <span v-if="atRisk(course.id)" class="chip chip-danger py-0.5 text-[10px]">
                  <AppIcon name="warning" :size="12" />{{ RISK_LABELS[progressOf(course.id)?.risk_status ?? ''] }}
                </span>
              </div>
              <div class="relative z-10 flex items-end justify-between gap-2">
                <span class="flex size-9 items-center justify-center rounded-xl bg-white/20 text-white backdrop-blur-xs">
                  <AppIcon :name="themeOf(index).icon" :size="20" />
                </span>
                <span class="text-[11px] font-bold text-white/90">
                  {{ semesterKey(course) || 'Chưa gắn học kỳ' }}
                </span>
              </div>
            </div>

            <span class="inline-block rounded-md px-2 py-0.5 text-[10px] font-extrabold tracking-wider uppercase" :class="themeOf(index).pill">
              {{ locationOf(course.id) || 'Lớp tiêu chuẩn' }}
            </span>

            <h3 class="mt-1.5 line-clamp-2 text-base font-extrabold text-ink">
              {{ course.name }}
            </h3>

            <div class="mt-2.5 space-y-1 text-xs font-medium text-ink-2">
              <p class="flex items-center gap-1.5">
                <AppIcon name="schedule" :size="15" class="text-primary" />
                <span class="truncate">{{ scheduleText(course.id) }}</span>
              </p>
            </div>
          </div>

          <div class="mt-4 pt-3 border-t border-line">
            <div class="mb-1.5 flex justify-between gap-2 text-xs font-bold text-ink-2 tabular-nums">
              <span>{{ progressOf(course.id)?.assignments_completed ?? 0 }}/{{ progressOf(course.id)?.assignments_total ?? 0 }} bài tập</span>
              <span :class="atRisk(course.id) ? 'text-danger' : 'text-primary'">
                {{ Math.round(progressOf(course.id)?.progress_percent ?? 0) }}%
              </span>
            </div>
            <ProgressBar
              :value="progressOf(course.id)?.progress_percent ?? 0"
              :tone="atRisk(course.id) ? 'danger' : 'primary'"
              :label="`Tiến độ ${course.name}`"
            />

            <!-- Coursue bottom instructor + action row -->
            <div class="mt-3.5 flex items-center justify-between gap-2">
              <div class="flex min-w-0 items-center gap-2">
                <span class="flex size-7 shrink-0 items-center justify-center rounded-full bg-primary-soft text-[11px] font-extrabold text-primary-strong">
                  {{ (course.instructor || course.name).slice(0, 1).toUpperCase() }}
                </span>
                <div class="min-w-0 leading-tight">
                  <p class="truncate text-xs font-extrabold text-ink">{{ course.instructor || 'Chưa có giảng viên' }}</p>
                  <p class="truncate text-[10px] font-semibold text-ink-3">Giảng viên phụ trách</p>
                </div>
              </div>
              <div class="flex shrink-0 items-center gap-1">
                <RouterLink :to="{ path: '/documents', query: { course: course.id } }" class="btn-icon btn-icon-sm" :aria-label="`Tài liệu của ${course.name}`">
                  <AppIcon name="folder_open" :size="17" />
                </RouterLink>
                <RouterLink :to="{ path: '/chat', query: { course: course.id } }" class="btn-icon btn-icon-sm" :aria-label="`Hỏi AI về ${course.name}`">
                  <AppIcon name="smart_toy" :size="17" />
                </RouterLink>
                <RowMenu :label="`Thao tác với ${course.name}`">
                  <button type="button" @click="openForm(course)"><AppIcon name="edit" :size="18" />Sửa môn học</button>
                  <button type="button" @click="archive(course)"><AppIcon name="archive" :size="18" />Lưu trữ</button>
                  <button type="button" class="text-danger" @click="deleting = course"><AppIcon name="delete" :size="18" />Xóa môn học</button>
                </RowMenu>
              </div>
            </div>
          </div>
        </li>
      </ul>
    </section>

    <section v-if="status !== 'active'" :class="status === 'all' ? 'mt-8' : ''" aria-labelledby="past-title">
      <h2 id="past-title" class="text-lg font-extrabold text-ink">Các học kỳ trước</h2>
      <p class="mb-3 text-xs font-medium text-ink-2">Các môn học đã lưu trữ, nhóm theo học kỳ</p>
      <p v-if="!archivedGroups.length" class="card text-center text-sm font-semibold text-ink-2">Chưa có môn học nào được lưu trữ.</p>
      <div v-for="group in archivedGroups" :key="group.title" class="card mb-3">
        <button
          type="button"
          class="flex w-full cursor-pointer flex-wrap items-center gap-3 text-left"
          :aria-expanded="openSemester === group.title"
          @click="openSemester = openSemester === group.title ? '' : group.title"
        >
          <span class="flex size-9 items-center justify-center rounded-xl bg-muted text-primary">
            <AppIcon name="folder" :size="18" />
          </span>
          <span class="text-base font-extrabold text-ink">{{ group.title }}</span>
          <span class="chip chip-muted py-1">{{ group.courses.length }} môn học • Đã lưu trữ</span>
          <AppIcon :name="openSemester === group.title ? 'expand_less' : 'expand_more'" class="ml-auto text-ink-2" />
        </button>
        <ul v-if="openSemester === group.title" class="mt-3 border-t border-line">
          <li v-for="course in group.courses" :key="course.id" class="flex flex-wrap items-center gap-3 border-b border-line py-3 last:border-0">
            <span class="min-w-0 flex-1 basis-48 text-sm font-bold text-ink">{{ course.name }}</span>
            <span v-if="course.instructor" class="text-xs font-semibold text-ink-2">{{ course.instructor }}</span>
            <button type="button" class="btn btn-muted btn-sm" @click="restore(course)">Khôi phục</button>
            <button type="button" class="btn-icon btn-icon-sm" :aria-label="`Xóa ${course.name}`" @click="deleting = course">
              <AppIcon name="delete" :size="16" />
            </button>
          </li>
        </ul>
      </div>
    </section>
  </AsyncState>

  <CourseFormModal :open="formOpen" :saving="saving" :editing="editingCourse" @close="formOpen = false" @save="save" />

  <ConfirmDialog
    :open="Boolean(deleting)"
    title="Xóa môn học"
    :message="`Xóa môn “${deleting?.name}”? Dữ liệu liên quan có thể bị ảnh hưởng và không thể hoàn tác.`"
    :busy="deleteBusy"
    @close="deleting = null"
    @confirm="confirmDelete"
  />
</template>
