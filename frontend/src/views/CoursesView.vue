<script setup lang="ts">
import { computed, onMounted, ref } from 'vue'
import { useRouter } from 'vue-router'

import { apiRequest } from '@/api/client'
import type { Schemas } from '@/api/schema'
import AppIcon from '@/components/common/AppIcon.vue'
import AsyncState from '@/components/common/AsyncState.vue'
import ConfirmDialog from '@/components/common/ConfirmDialog.vue'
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
  { banner: 'from-[#0f172a] via-[#1e1b4b] to-[#0284c7]', pill: 'bg-primary-soft text-primary-strong', icon: 'code' },
  { banner: 'from-[#064e3b] via-[#047857] to-[#10b981]', pill: 'bg-success-soft text-success', icon: 'terminal' },
  { banner: 'from-[#78350f] via-[#b45309] to-[#f59e0b]', pill: 'bg-warning-soft text-warning', icon: 'analytics' },
  { banner: 'from-[#881337] via-[#be123c] to-[#f43f5e]', pill: 'bg-danger-soft text-danger', icon: 'psychology' },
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
const router = useRouter()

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

const formOpen = ref(false)
const saving = ref(false)
const editingCourse = ref<Course | null>(null)

function openCourseDetail(courseId: string): void {
  router.push(`/courses/${courseId}`)
}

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
  <div class="space-y-6">
    <div class="grid grid-cols-1 lg:grid-cols-12 gap-5 items-start">
      <!-- ================================================================= -->
      <!-- CỘT 1 (NGOÀI CÙNG BÊN TRÁI): BẢNG ĐIỀU KHIỂN & BỘ LỌC MÔN HỌC     -->
      <!-- ================================================================= -->
      <aside class="lg:col-span-3 xl:col-span-3 flex flex-col gap-4">
        <!-- Main Filter Card -->
        <div class="bg-card rounded-2xl border border-line p-4 shadow-xs space-y-4">
          <!-- Header with Add Button -->
          <div class="flex items-center justify-between gap-2">
            <div class="flex items-center gap-2 min-w-0">
              <AppIcon name="menu_book" :size="20" class="text-primary shrink-0" />
              <h2 class="text-sm font-bold text-ink truncate">Môn học của tôi</h2>
              <span class="rounded-full bg-primary-soft text-primary px-2 py-0.5 text-xs font-bold">
                {{ data?.totalCourses || 0 }}
              </span>
            </div>

            <button
              type="button"
              class="inline-flex items-center gap-1 rounded-xl bg-primary px-3 py-1.5 text-xs font-semibold text-white shadow-xs hover:bg-primary-hover transition-colors cursor-pointer shrink-0"
              @click="openForm()"
            >
              <AppIcon name="add" :size="15" />
              <span>Thêm môn</span>
            </button>
          </div>

          <!-- Search Input -->
          <div class="relative">
            <AppIcon name="search" :size="16" class="pointer-events-none absolute top-2.5 left-3 text-ink-3" />
            <input
              v-model="search"
              type="text"
              placeholder="Tìm môn học, giảng viên..."
              class="h-9 w-full rounded-xl border border-line bg-muted/40 pr-3 pl-8 text-xs text-ink placeholder:text-ink-3 outline-none focus:border-primary focus:bg-card transition-colors"
            />
          </div>

          <!-- Academic Quick Stats -->
          <div class="rounded-xl border border-line/60 bg-surface/60 p-3 space-y-2 text-xs">
            <div class="flex items-center justify-between">
              <span class="text-ink-3">Đang theo học:</span>
              <strong class="text-primary font-bold">{{ allActiveCount }} môn</strong>
            </div>
            <div class="flex items-center justify-between">
              <span class="text-ink-3">Tiến độ trung bình:</span>
              <strong class="text-success font-bold">{{ averageProgress }}%</strong>
            </div>
            <div class="flex items-center justify-between">
              <span class="text-ink-3">Học kỳ hiển thị:</span>
              <strong class="text-ink font-bold">{{ semester || 'Tất cả' }}</strong>
            </div>
          </div>

          <!-- Filter by Status -->
          <div class="space-y-2">
            <p class="text-[11px] font-bold uppercase tracking-wider text-ink-3">Trạng thái môn học</p>
            <div class="flex gap-1 bg-muted/60 p-1 rounded-xl">
              <button
                v-for="tab in STATUS_TABS"
                :key="tab.value"
                type="button"
                :aria-pressed="status === tab.value"
                class="flex-1 py-1.5 text-center text-xs font-bold rounded-lg transition-colors cursor-pointer"
                :class="status === tab.value ? 'bg-card text-primary shadow-xs' : 'text-ink-3 hover:text-ink'"
                @click="status = tab.value"
              >
                {{ tab.label }}
              </button>
            </div>
          </div>

          <!-- Filter by Semester -->
          <div class="space-y-2">
            <p class="text-[11px] font-bold uppercase tracking-wider text-ink-3">Chọn học kỳ</p>
            <select
              v-model="semester"
              class="w-full rounded-xl border border-line bg-surface px-3 py-2 text-xs font-semibold text-ink outline-none focus:border-primary cursor-pointer"
            >
              <option value="">Tất cả học kỳ</option>
              <option v-for="item in semesters" :key="item" :value="item">{{ item }}</option>
            </select>
          </div>

          <!-- Recalculate Button -->
          <button
            type="button"
            class="w-full flex items-center justify-center gap-2 rounded-xl border border-line bg-surface py-2 text-xs font-bold text-ink-2 hover:bg-muted transition-colors cursor-pointer"
            :disabled="recalculating"
            @click="recalculate"
          >
            <AppIcon name="refresh" :size="15" :class="{ 'animate-spin': recalculating }" />
            <span>{{ recalculating ? 'Đang tính toán...' : 'Cập nhật tiến độ AI' }}</span>
          </button>
        </div>

        <!-- Tip Box (One Hue Family: primary-soft + primary-border) -->
        <div class="rounded-xl border border-primary-border bg-primary-soft p-3.5 flex items-start gap-3">
          <AppIcon name="lightbulb" :size="20" class="text-primary mt-0.5 shrink-0" />
          <div class="text-xs">
            <p class="font-bold text-ink">NotebookLM Studio</p>
            <p class="text-ink-2 text-[11px] mt-0.5 leading-snug">
              Bấm vào bất kỳ môn học nào để mở phòng học Studio 3 cột: Tài liệu, Tóm tắt & Trợ lý AI.
            </p>
          </div>
        </div>
      </aside>

      <!-- ================================================================= -->
      <!-- CỘT 2 (NỘI DUNG CHÍNH): DANH SÁCH MÔN HỌC & NOTEBOOK CARDS        -->
      <!-- ================================================================= -->
      <main class="lg:col-span-9 xl:col-span-9 flex flex-col gap-5">
        <AsyncState
          :loading="loading"
          :error="error"
          :empty="!data?.courses.length"
          empty-icon="menu_book"
          empty-title="Chưa có môn học nào"
          empty-hint="Thêm môn học để tải tài liệu, bóc tách chương và luyện đề cùng AI."
          :rows="4"
          @retry="run"
        >
          <!-- Active Courses Grid -->
          <section v-if="status !== 'archived'" class="space-y-4">
            <div class="flex items-center justify-between">
              <h2 class="text-base font-bold text-ink flex items-center gap-2">
                <span class="size-2 rounded-full bg-primary" />
                <span>{{ semester ? `Học kỳ: ${semester}` : 'Môn học đang theo dõi' }}</span>
                <span class="text-xs font-normal text-ink-3">({{ active.length }} môn)</span>
              </h2>
            </div>

            <p v-if="(data?.totalCourses ?? 0) > 100" class="mb-4 rounded-xl border border-line bg-muted px-4 py-2 text-xs font-bold text-ink-2">
              Đang hiển thị 100 môn học gần nhất trong tổng số {{ data?.totalCourses }} môn học.
            </p>

            <p v-if="!active.length" class="bg-card rounded-2xl border border-line p-8 text-center text-xs text-ink-3 font-semibold">
              Không tìm thấy môn học nào phù hợp với bộ lọc hiện tại.
            </p>

            <div v-else class="grid grid-cols-1 md:grid-cols-2 xl:grid-cols-3 gap-4">
              <div
                v-for="(course, index) in active"
                :key="course.id"
                class="bg-card rounded-2xl border border-line overflow-hidden shadow-xs hover:shadow-md transition-all duration-200 flex flex-col justify-between group cursor-pointer"
                @click="openCourseDetail(course.id)"
              >
                <!-- Card Banner -->
                <div
                  class="relative h-28 bg-gradient-to-br p-4 text-white flex flex-col justify-between"
                  :class="themeOf(index).banner"
                >
                  <div class="flex items-center justify-between gap-2 relative z-10">
                    <span class="rounded-full bg-white/20 backdrop-blur-md px-2.5 py-0.5 text-[10px] font-extrabold uppercase">
                      {{ course.course_code || 'HỌC PHẦN' }}
                    </span>
                    <span v-if="atRisk(course.id)" class="rounded-full bg-danger/80 backdrop-blur-md px-2 py-0.5 text-[10px] font-bold flex items-center gap-1">
                      <AppIcon name="warning" :size="12" />{{ RISK_LABELS[progressOf(course.id)?.risk_status ?? ''] }}
                    </span>
                  </div>

                  <div class="flex items-end justify-between relative z-10">
                    <span class="flex size-8 items-center justify-center rounded-xl bg-white/20 text-white backdrop-blur-md">
                      <AppIcon :name="themeOf(index).icon" :size="18" />
                    </span>
                    <span v-if="semesterKey(course)" class="text-[10px] font-bold text-white/80">
                      {{ semesterKey(course) }}
                    </span>
                  </div>
                </div>

                <!-- Card Body -->
                <div class="p-4 space-y-3 flex-1 flex flex-col justify-between">
                  <div>
                    <h3 class="text-sm font-bold text-ink group-hover:text-primary transition-colors line-clamp-1">
                      {{ course.name }}
                    </h3>
                    <p class="text-xs text-ink-3 mt-1 flex items-center gap-1.5">
                      <AppIcon name="person" :size="14" />
                      <span>{{ course.instructor ? `GV: ${course.instructor}` : 'Chưa có GV' }}</span>
                    </p>
                    <p class="text-[11px] text-ink-3 mt-1 flex items-center gap-1.5">
                      <AppIcon name="schedule" :size="14" />
                      <span>{{ scheduleText(course.id) }}</span>
                    </p>
                  </div>

                  <!-- Progress & Action -->
                  <div class="pt-2 border-t border-line/60 space-y-2">
                    <div class="flex items-center justify-between text-xs">
                      <span class="text-[11px] text-ink-3">Tiến độ học tập</span>
                      <strong class="font-bold text-ink">{{ progressOf(course.id)?.progress_percent ?? 0 }}%</strong>
                    </div>
                    <ProgressBar :value="progressOf(course.id)?.progress_percent ?? 0" :max="100" />

                    <div class="flex items-center justify-between pt-1">
                      <span class="text-xs font-bold text-primary flex items-center gap-1">
                        <span>Vào Studio môn học</span>
                        <span>→</span>
                      </span>
                      <RowMenu :label="`Thao tác với ${course.name}`">
                        <button type="button" @click="openCourseDetail(course.id)">
                          <AppIcon name="visibility" :size="16" />
                          <span>Chi tiết / Studio</span>
                        </button>
                        <button type="button" @click="openForm(course)">
                          <AppIcon name="edit" :size="16" />
                          <span>Chỉnh sửa</span>
                        </button>
                        <button type="button" @click="archive(course)">
                          <AppIcon name="archive" :size="16" />
                          <span>Lưu trữ</span>
                        </button>
                        <button type="button" class="text-danger" @click="deleting = course">
                          <AppIcon name="delete" :size="16" />
                          <span>Xóa môn học</span>
                        </button>
                      </RowMenu>
                    </div>
                  </div>
                </div>
              </div>
            </div>
          </section>

          <!-- Archived Courses Section -->
          <section v-if="status !== 'active' && archivedGroups.length" class="space-y-4 pt-4">
            <h2 class="text-base font-bold text-ink flex items-center gap-2">
              <span class="size-2 rounded-full bg-ink-3" />
              <span>Môn học đã lưu trữ</span>
            </h2>

            <div v-for="group in archivedGroups" :key="group.title" class="space-y-2">
              <p class="text-xs font-bold text-ink-3 uppercase">{{ group.title }}</p>
              <div class="grid grid-cols-1 md:grid-cols-2 xl:grid-cols-3 gap-3">
                <div
                  v-for="course in group.courses"
                  :key="course.id"
                  class="bg-card rounded-xl border border-line p-3 flex items-center justify-between gap-3 opacity-75 hover:opacity-100 transition-opacity"
                >
                  <div class="min-w-0">
                    <p class="text-xs font-bold text-ink truncate">{{ course.name }}</p>
                    <p class="text-[10px] text-ink-3">{{ course.course_code || 'Lưu trữ' }}</p>
                  </div>
                  <button
                    type="button"
                    class="btn btn-muted btn-sm text-xs py-1"
                    @click="restore(course)"
                  >
                    Khôi phục
                  </button>
                </div>
              </div>
            </div>
          </section>
        </AsyncState>
      </main>
    </div>

    <!-- Modals -->
    <CourseFormModal
      :open="formOpen"
      :editing="editingCourse"
      :saving="saving"
      @close="formOpen = false"
      @save="save"
    />

    <ConfirmDialog
      :open="Boolean(deleting)"
      title="Xác nhận xóa môn học"
      :message="`Bạn có chắc chắn muốn xóa môn '${deleting?.name}'? Dữ liệu bài tập và tài liệu gắn với môn này sẽ bị ảnh hưởng.`"
      :busy="deleteBusy"
      @close="deleting = null"
      @confirm="confirmDelete"
    />
  </div>
</template>