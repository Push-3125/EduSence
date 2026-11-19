<script setup lang="ts">
import { ref, watch } from 'vue'

import { apiRequest } from '@/api/client'
import type { Schemas } from '@/api/schema'
import AppIcon from '@/components/common/AppIcon.vue'
import ModalDialog from '@/components/common/ModalDialog.vue'
import ProgressBar from '@/components/common/ProgressBar.vue'
import ProgressRing from '@/components/common/ProgressRing.vue'
import { useToast } from '@/composables/useToast'
import { formatDateTime } from '@/utils/format'
import { RISK_LABELS } from '@/utils/labels'

type Course = Schemas['CourseData']
type Schedule = Schemas['ScheduleData']
type CourseProgress = Schemas['CourseProgressResponseData']

const WEEKDAYS = ['Thứ Hai', 'Thứ Ba', 'Thứ Tư', 'Thứ Năm', 'Thứ Sáu', 'Thứ Bảy', 'Chủ nhật']

const props = defineProps<{
  course: Course | null
  schedule?: Schedule | null
}>()

const emit = defineEmits<{
  close: []
  edit: [course: Course]
  progressUpdated: []
}>()

const toast = useToast()
const progress = ref<CourseProgress | null>(null)
const loading = ref(false)
const recalculating = ref(false)

async function loadProgress(): Promise<void> {
  if (!props.course) return
  loading.value = true
  try {
    const response = await apiRequest('/api/v1/progress/courses/{course_id}', 'get', {
      path: { course_id: props.course.id },
    })
    progress.value = response.data
  } catch {
    progress.value = null
  } finally {
    loading.value = false
  }
}

async function recalculate(): Promise<void> {
  recalculating.value = true
  try {
    await apiRequest('/api/v1/progress/recalculate', 'post')
    toast.success('Đã cập nhật lại tiến độ học phần.')
    await loadProgress()
    emit('progressUpdated')
  } catch (caught) {
    toast.error(caught)
  } finally {
    recalculating.value = false
  }
}

watch(
  () => props.course,
  (c) => {
    progress.value = null
    if (c) void loadProgress()
  },
  { immediate: true },
)
</script>

<template>
  <ModalDialog :open="Boolean(course)" :title="course?.name ?? 'Chi tiết môn học'" size="md" @close="emit('close')">
    <div v-if="course" class="space-y-5">
      <!-- Course Header Info -->
      <div class="flex flex-wrap items-start justify-between gap-3 border-b border-line pb-4">
        <div>
          <div class="flex flex-wrap items-center gap-2">
            <span class="rounded-full bg-primary-soft px-3 py-1 text-xs font-extrabold tracking-wider text-primary-strong uppercase">
              {{ course.course_code || 'HỌC PHẦN' }}
            </span>
            <span v-if="course.semester || course.academic_year" class="chip chip-muted">
              {{ [course.semester, course.academic_year].filter(Boolean).join(' • ') }}
            </span>
            <span class="chip" :class="course.status === 'active' ? 'chip-success' : 'chip-muted'">
              {{ course.status === 'active' ? 'Đang học' : 'Đã lưu trữ' }}
            </span>
          </div>
          <p v-if="course.instructor" class="mt-2 text-xs font-medium text-ink-2">
            Giảng viên: <strong class="font-bold text-ink">{{ course.instructor }}</strong>
          </p>
        </div>
        <button type="button" class="btn btn-muted btn-sm" @click="emit('edit', course)">
          <AppIcon name="edit" :size="16" />Chỉnh sửa
        </button>
      </div>

      <p v-if="course.description" class="text-xs leading-relaxed text-ink-2 whitespace-pre-wrap">
        {{ course.description }}
      </p>

      <!-- Schedule Info Card -->
      <div class="rounded-2xl border border-line bg-muted/40 p-4">
        <h3 class="flex items-center gap-2 text-xs font-extrabold text-ink uppercase tracking-wider">
          <AppIcon name="schedule" :size="16" class="text-primary" />Lịch giảng đường
        </h3>
        <p v-if="schedule" class="mt-2 text-sm font-bold text-ink">
          {{ WEEKDAYS[schedule.day_of_week] }} ({{ schedule.start_time.slice(0, 5) }} - {{ schedule.end_time.slice(0, 5) }})
          <span v-if="schedule.location" class="font-semibold text-ink-2"> tại {{ schedule.location }}</span>
        </p>
        <p v-else class="mt-1 text-xs font-medium text-ink-3">
          Chưa thiết lập thời khóa biểu cố định cho môn học này.
        </p>
      </div>

      <!-- Realtime Course Progress Section -->
      <section class="rounded-2xl border border-line bg-card p-4 shadow-2xs" aria-labelledby="detail-progress-title">
        <div class="flex flex-wrap items-center justify-between gap-2 border-b border-line pb-3">
          <h3 id="detail-progress-title" class="flex items-center gap-2 text-sm font-extrabold text-ink">
            <AppIcon name="trending_up" :size="18" class="text-primary" />Tiến độ & Mức độ an toàn
          </h3>
          <button
            type="button"
            class="btn btn-muted btn-sm text-[11px]"
            :disabled="recalculating || loading"
            @click="recalculate"
          >
            <AppIcon name="refresh" :size="14" />{{ recalculating ? 'Đang tính...' : 'Tính lại tiến độ' }}
          </button>
        </div>

        <div v-if="loading" class="py-6 text-center text-xs font-semibold text-ink-3">
          Đang tải dữ liệu tiến độ...
        </div>

        <div v-else-if="progress" class="mt-4 space-y-4">
          <div class="flex flex-wrap items-center gap-5">
            <ProgressRing
              :value="progress.progress_percent"
              :size="88"
              :tone="progress.risk_status === 'on_track' ? 'primary' : 'danger'"
              :label="`Tiến độ ${course.name}`"
            />
            <div class="min-w-0 flex-1 basis-48">
              <div class="flex items-center gap-2">
                <span
                  class="chip py-0.5 text-xs font-extrabold"
                  :class="progress.risk_status === 'on_track' ? 'chip-success' : 'chip-danger'"
                >
                  <AppIcon :name="progress.risk_status === 'on_track' ? 'verified' : 'warning'" :size="14" />
                  {{ RISK_LABELS[progress.risk_status] ?? progress.risk_status }}
                </span>
                <span class="text-xs font-bold text-ink-3 tabular-nums">
                  {{ Math.round(progress.progress_percent) }}% hoàn thành
                </span>
              </div>
              <p class="mt-1.5 text-xs text-ink-2">
                <template v-if="progress.risk_status === 'on_track'">
                  Tiến độ học tập đạt kỳ vọng. Tiếp tục duy trì nhịp ôn tập đều đặn!
                </template>
                <template v-else>
                  Học phần đang có bài tập quá hạn hoặc nhiệm vụ tồn đọng. Cần ưu tiên xử lý ngay.
                </template>
              </p>
            </div>
          </div>

          <div class="grid gap-3 sm:grid-cols-2 text-xs">
            <div class="rounded-xl border border-line bg-muted/30 p-3">
              <div class="flex justify-between font-bold tabular-nums">
                <span class="text-ink-2">Bài tập</span>
                <span class="text-ink">{{ progress.assignments_completed }} / {{ progress.assignments_total }}</span>
              </div>
              <ProgressBar
                class="mt-2"
                :value="progress.assignments_total ? (progress.assignments_completed / progress.assignments_total) * 100 : 0"
                tone="primary"
                label="Tiến độ bài tập"
              />
            </div>

            <div class="rounded-xl border border-line bg-muted/30 p-3">
              <div class="flex justify-between font-bold tabular-nums">
                <span class="text-ink-2">Kế hoạch ôn tập</span>
                <span class="text-ink">{{ progress.study_items_completed }} / {{ progress.study_items_total }}</span>
              </div>
              <ProgressBar
                class="mt-2"
                :value="progress.study_items_total ? (progress.study_items_completed / progress.study_items_total) * 100 : 0"
                tone="primary"
                label="Tiến độ kế hoạch"
              />
            </div>
          </div>

          <p v-if="progress.last_calculated_at" class="text-[11px] font-medium text-ink-3 tabular-nums text-right">
            Tính toán gần nhất: {{ formatDateTime(progress.last_calculated_at) }}
          </p>
        </div>

        <p v-else class="mt-3 text-xs text-ink-3 text-center">
          Chưa có dữ liệu tiến độ cho môn học này.
        </p>
      </section>

      <!-- Quick Action Navigation Links -->
      <div>
        <h3 class="mb-2.5 text-xs font-extrabold text-ink uppercase tracking-wider">
          Liên kết học tập nhanh
        </h3>
        <div class="grid grid-cols-2 gap-2 sm:grid-cols-3">
          <RouterLink
            :to="{ path: '/documents', query: { course: course.id } }"
            class="flex items-center gap-2 rounded-xl border border-line bg-card p-3 text-xs font-bold text-ink transition-colors hover:border-primary hover:text-primary"
            @click="emit('close')"
          >
            <AppIcon name="folder_open" :size="18" class="text-primary" />
            <span>Tài liệu môn</span>
          </RouterLink>
          <RouterLink
            :to="{ path: '/assignments', query: { course: course.id } }"
            class="flex items-center gap-2 rounded-xl border border-line bg-card p-3 text-xs font-bold text-ink transition-colors hover:border-primary hover:text-primary"
            @click="emit('close')"
          >
            <AppIcon name="assignment" :size="18" class="text-primary" />
            <span>Bài tập</span>
          </RouterLink>
          <RouterLink
            :to="{ path: '/exams', query: { course: course.id } }"
            class="flex items-center gap-2 rounded-xl border border-line bg-card p-3 text-xs font-bold text-ink transition-colors hover:border-primary hover:text-primary"
            @click="emit('close')"
          >
            <AppIcon name="event_available" :size="18" class="text-primary" />
            <span>Lịch thi</span>
          </RouterLink>
          <RouterLink
            :to="{ path: '/questions', query: { course: course.id } }"
            class="flex items-center gap-2 rounded-xl border border-line bg-card p-3 text-xs font-bold text-ink transition-colors hover:border-primary hover:text-primary"
            @click="emit('close')"
          >
            <AppIcon name="quiz" :size="18" class="text-primary" />
            <span>Luyện câu hỏi</span>
          </RouterLink>
          <RouterLink
            :to="{ path: '/chat', query: { course: course.id } }"
            class="flex items-center gap-2 rounded-xl border border-line bg-card p-3 text-xs font-bold text-ink transition-colors hover:border-primary hover:text-primary sm:col-span-2"
            @click="emit('close')"
          >
            <AppIcon name="smart_toy" :size="18" class="text-primary" />
            <span>Hỏi đáp cùng Trợ lý AI</span>
          </RouterLink>
        </div>
      </div>
    </div>
  </ModalDialog>
</template>
