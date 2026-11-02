<script setup lang="ts">
import { computed, onMounted, reactive, ref } from 'vue'

import { apiRequest } from '@/api/client'
import type { Schemas } from '@/api/schema'
import AppIcon from '@/components/common/AppIcon.vue'
import AsyncState from '@/components/common/AsyncState.vue'
import ConfirmDialog from '@/components/common/ConfirmDialog.vue'
import ModalDialog from '@/components/common/ModalDialog.vue'
import PageHeader from '@/components/common/PageHeader.vue'
import ProgressBar from '@/components/common/ProgressBar.vue'
import { useAsync } from '@/composables/useAsync'
import { useToast } from '@/composables/useToast'
import { RISK_LABELS } from '@/utils/labels'

type Course = Schemas['CourseData']

const toast = useToast()
const { data, loading, error, run } = useAsync(async () => {
  const [courses, progress] = await Promise.all([
    apiRequest('/api/v1/courses', 'get', { query: { limit: 100 } }),
    apiRequest('/api/v1/progress/courses', 'get'),
  ])
  return { courses: courses.data.items, progress: progress.data }
})

const search = ref('')
const semester = ref('')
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
const archived = computed(() => visible.value.filter((course) => course.status === 'archived'))

function semesterKey(course: Course): string {
  return [course.semester, course.academic_year].filter(Boolean).join(' · ')
}

function progressOf(id: string) {
  return data.value?.progress.find((item) => item.course_id === id)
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

const deleting = ref<Course | null>(null)
const deleteBusy = ref(false)

async function confirmDelete(): Promise<void> {
  if (!deleting.value) return
  deleteBusy.value = true
  try {
    await apiRequest('/api/v1/courses/{course_id}', 'delete', { path: { course_id: deleting.value.id } })
    toast.success('Đã xóa môn học.')
    deleting.value = null
    await run()
  } catch (caught) {
    toast.error(caught)
  } finally {
    deleteBusy.value = false
  }
}

onMounted(run)
</script>

<template>
  <PageHeader title="Môn học" description="Quản lý học phần, giảng viên và tiến độ học tập theo từng kỳ">
    <template #actions>
      <button type="button" class="btn btn-muted" :disabled="recalculating" @click="recalculate">
        <AppIcon name="refresh" :size="18" />
        {{ recalculating ? 'Đang tính...' : 'Cập nhật tiến độ' }}
      </button>
      <button type="button" class="btn btn-primary" @click="openForm()">
        <AppIcon name="add" :size="20" />
        Thêm môn học
      </button>
    </template>
  </PageHeader>

  <div class="mb-6 flex flex-wrap gap-3">
    <select v-model="semester" class="field-input max-w-xs !min-h-11 !rounded-full !bg-card" aria-label="Lọc theo học kỳ">
      <option value="">Tất cả học kỳ</option>
      <option v-for="item in semesters" :key="item" :value="item">{{ item }}</option>
    </select>
    <input
      v-model="search"
      class="field-input max-w-xs !min-h-11 !rounded-full !bg-card"
      type="search"
      placeholder="Tìm môn học, giảng viên"
      aria-label="Tìm môn học hoặc giảng viên"
    />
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
    <h2 class="mb-3 flex items-center gap-2 text-xl font-semibold">
      <span class="size-2.5 rounded-full bg-primary" aria-hidden="true" />
      Đang học
    </h2>
    <p v-if="!active.length" class="card text-center text-sm text-ink-2">Không có môn học phù hợp.</p>
    <ul v-else class="card !py-2">
      <li
        v-for="course in active"
        :key="course.id"
        class="grid items-center gap-4 border-b border-line py-5 last:border-0 md:grid-cols-[minmax(0,5fr)_minmax(0,4fr)_auto]"
      >
        <div class="flex min-w-0 gap-4">
          <span class="flex size-11 shrink-0 items-center justify-center rounded-field bg-primary-tint text-primary">
            <AppIcon name="menu_book" />
          </span>
          <div class="min-w-0">
            <p class="flex flex-wrap items-center gap-2 font-semibold">
              {{ course.name }}
              <span v-if="course.course_code" class="chip">{{ course.course_code }}</span>
              <span v-if="progressOf(course.id) && progressOf(course.id)?.risk_status !== 'on_track'" class="chip chip-danger">
                {{ RISK_LABELS[progressOf(course.id)?.risk_status ?? ''] }}
              </span>
            </p>
            <p class="mt-0.5 text-xs text-ink-2">
              {{ course.instructor || 'Chưa có giảng viên' }}
              <template v-if="semesterKey(course)"> · {{ semesterKey(course) }}</template>
            </p>
          </div>
        </div>
        <div>
          <div class="mb-1.5 flex justify-between text-xs text-ink-2">
            <span>
              {{ progressOf(course.id)?.assignments_completed ?? 0 }}/{{ progressOf(course.id)?.assignments_total ?? 0 }} bài tập
            </span>
            <span class="font-semibold text-primary">{{ Math.round(progressOf(course.id)?.progress_percent ?? 0) }}%</span>
          </div>
          <ProgressBar
            :value="progressOf(course.id)?.progress_percent ?? 0"
            :tone="progressOf(course.id)?.risk_status === 'on_track' || !progressOf(course.id) ? 'primary' : 'danger'"
            :label="`Tiến độ ${course.name}`"
          />
        </div>
        <div class="flex items-center gap-1">
          <RouterLink :to="{ path: '/documents', query: { course: course.id } }" class="btn-icon" :aria-label="`Tài liệu của ${course.name}`">
            <AppIcon name="folder_open" />
          </RouterLink>
          <RouterLink :to="{ path: '/chat', query: { course: course.id } }" class="btn-icon" :aria-label="`Hỏi AI về ${course.name}`">
            <AppIcon name="smart_toy" />
          </RouterLink>
          <button type="button" class="btn-icon" :aria-label="`Sửa ${course.name}`" @click="openForm(course)">
            <AppIcon name="edit" :size="18" />
          </button>
          <button type="button" class="btn-icon" :aria-label="`Lưu trữ ${course.name}`" @click="archive(course)">
            <AppIcon name="archive" :size="18" />
          </button>
          <button type="button" class="btn-icon" :aria-label="`Xóa ${course.name}`" @click="deleting = course">
            <AppIcon name="delete" :size="18" />
          </button>
        </div>
      </li>
    </ul>

    <template v-if="archived.length">
      <h2 class="mt-8 mb-3 text-xl font-semibold">Môn học đã lưu trữ</h2>
      <ul class="space-y-3">
        <li v-for="course in archived" :key="course.id" class="card flex flex-wrap items-center gap-3 !py-4">
          <AppIcon name="folder" class="text-ink-2" />
          <span class="min-w-0 flex-1 font-medium">{{ course.name }}</span>
          <span v-if="semesterKey(course)" class="chip chip-muted">{{ semesterKey(course) }}</span>
          <button type="button" class="btn btn-muted" @click="restore(course)">Khôi phục</button>
          <button type="button" class="btn-icon" :aria-label="`Xóa ${course.name}`" @click="deleting = course">
            <AppIcon name="delete" :size="18" />
          </button>
        </li>
      </ul>
    </template>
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
