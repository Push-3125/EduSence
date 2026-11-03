<script setup lang="ts">
import { computed, nextTick, onMounted, ref } from 'vue'

import { apiRequest } from '@/api/client'
import type { Schemas } from '@/api/schema'
import AppIcon from '@/components/common/AppIcon.vue'
import AsyncState from '@/components/common/AsyncState.vue'
import ConfirmDialog from '@/components/common/ConfirmDialog.vue'
import PageHeader from '@/components/common/PageHeader.vue'
import { useAsync } from '@/composables/useAsync'
import { useConfirmAction } from '@/composables/useConfirmAction'
import { useCourses } from '@/composables/useCourses'
import { useToast } from '@/composables/useToast'
import ExamFormCard from '@/features/academic/components/ExamFormCard.vue'
import { findShift } from '@/utils/exams'
import { dayLabel, daysUntil, formatDate, formatTime, shortDayLabel } from '@/utils/format'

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

function courseOf(id: string) {
  return courses.value.find((course) => course.id === id)
}

function examDocuments(exam: Exam) {
  return { path: '/documents', query: { course: exam.course_id } }
}

const formAnchor = ref<HTMLElement | null>(null)
const saving = ref(false)
const editingExam = ref<Exam | null>(null)

async function edit(exam?: Exam | null): Promise<void> {
  editingExam.value = exam ?? null
  await nextTick()
  formAnchor.value?.scrollIntoView?.({ behavior: 'smooth' })
}

async function save(body: {
  course_id: string
  title: string
  exam_at: string
  duration_minutes: number | null
  location: string | null
  notes: string | null
}): Promise<void> {
  saving.value = true
  try {
    if (editingExam.value) {
      await apiRequest('/api/v1/exams/{exam_id}', 'patch', { path: { exam_id: editingExam.value.id }, body })
    } else {
      await apiRequest('/api/v1/exams', 'post', { body })
    }
    toast.success('Đã lưu lịch thi.')
    editingExam.value = null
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

onMounted(() => {
  void run()
  void loadCourses()
})
</script>

<template>
  <PageHeader title="Lịch thi" description="Lịch thi giữa kỳ, cuối kỳ và phòng thi của bạn.">
    <template #actions>
      <button type="button" class="btn btn-primary" @click="edit(null)">
        <AppIcon name="add" :size="18" />Thêm lịch thi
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
    <section v-if="nextExam" class="card relative overflow-hidden" aria-labelledby="next-exam">
      <div class="flex flex-wrap items-center justify-between gap-3">
        <div class="flex flex-wrap items-center gap-2">
          <span class="chip bg-primary py-1 font-semibold text-on-primary">SẮP DIỄN RA</span>
          <span v-if="courseOf(nextExam.course_id)?.course_code" class="chip chip-muted py-1">
            Mã môn: {{ courseOf(nextExam.course_id)?.course_code }}
          </span>
        </div>
        <div class="flex flex-wrap items-center gap-2">
          <button type="button" class="btn btn-muted btn-sm" @click="edit(nextExam)">
            <AppIcon name="edit" :size="15" />Sửa
          </button>
          <button type="button" class="btn btn-muted btn-sm" @click="deleting = nextExam">
            <AppIcon name="delete" :size="15" />Xóa
          </button>
          <span class="chip py-1 tabular-nums">
            <AppIcon name="timer" :size="14" />
            {{ daysUntil(nextExam.exam_at) === 0 ? 'Hôm nay' : `Còn ${daysUntil(nextExam.exam_at)} ngày nữa` }}
          </span>
        </div>
      </div>
      <p class="mt-4 text-xs font-semibold tracking-wide text-ink-2 uppercase">{{ courseName(nextExam.course_id) }}</p>
      <h2 id="next-exam" class="mt-0.5 text-2xl font-bold">{{ nextExam.title }}</h2>
      <div class="mt-4 grid gap-3 md:grid-cols-3">
        <div class="rounded-field border border-line bg-muted/50 p-3.5">
          <p class="flex items-center gap-1 text-xs text-ink-2">
            <AppIcon name="calendar_today" :size="15" class="text-primary" />Ngày thi
          </p>
          <p class="mt-1 text-sm font-semibold">{{ dayLabel(nextExam.exam_at) }}</p>
          <p class="text-xs text-ink-2 tabular-nums">{{ formatDate(nextExam.exam_at) }}</p>
        </div>
        <div class="rounded-field border border-line bg-muted/50 p-3.5">
          <p class="flex items-center gap-1 text-xs text-ink-2">
            <AppIcon name="schedule" :size="15" class="text-primary" />Ca thi & Giờ thi
          </p>
          <p class="mt-1 text-sm font-semibold">{{ findShift(nextExam.exam_at, nextExam.duration_minutes)?.label ?? 'Giờ thi' }}</p>
          <p class="text-xs text-ink-2 tabular-nums">{{ timeRange(nextExam) }}</p>
        </div>
        <div class="rounded-field border border-line bg-muted/50 p-3.5">
          <p class="flex items-center gap-1 text-xs text-ink-2">
            <AppIcon name="meeting_room" :size="15" class="text-primary" />Phòng thi
          </p>
          <p class="mt-1 text-sm font-semibold">{{ nextExam.location || 'Chưa cập nhật' }}</p>
        </div>
      </div>
      <div class="mt-4 flex flex-wrap items-center gap-3 rounded-field border border-line bg-muted/40 p-3.5">
        <span class="flex size-9 items-center justify-center rounded-full bg-primary-soft text-primary">
          <AppIcon name="auto_awesome" :size="18" />
        </span>
        <div class="min-w-0 flex-1 basis-56 text-xs">
          <p class="font-semibold text-ink">Ôn tập cùng Trợ lý AI</p>
          <p class="text-ink-2">{{ nextExam.notes || 'Tạo bộ câu hỏi từ tài liệu của môn này để kiểm tra kiến thức trước ngày thi.' }}</p>
        </div>
        <RouterLink to="/questions" class="btn btn-primary btn-sm"><AppIcon name="school" :size="16" />Ôn tập đề cương AI</RouterLink>
        <RouterLink :to="examDocuments(nextExam)" class="btn btn-muted btn-sm">
          <AppIcon name="folder_open" :size="16" />Mở tài liệu ôn tập
        </RouterLink>
      </div>
    </section>

    <section v-if="laterExams.length" class="mt-8" aria-labelledby="later-exams">
      <div class="mb-3 flex flex-wrap items-end justify-between gap-2">
        <div>
          <h2 id="later-exams" class="text-lg font-semibold">Các môn thi tiếp theo</h2>
          <p class="text-xs text-ink-2">Danh sách được sắp xếp theo trình tự thời gian dự thi</p>
        </div>
        <p class="text-xs text-ink-2 tabular-nums">
          Tổng số: <strong class="font-semibold text-ink">{{ laterExams.length }} kỳ thi</strong>
        </p>
      </div>
      <ul class="card divide-y divide-line">
        <li v-for="exam in laterExams" :key="exam.id" class="flex flex-wrap items-center gap-3.5 py-3.5 first:pt-0 last:pb-0">
          <span class="flex size-12 flex-col items-center justify-center rounded-field bg-muted text-center">
            <span class="text-[0.6875rem] font-medium text-ink-2">{{ shortDayLabel(exam.exam_at) }}</span>
            <span class="text-base leading-none font-bold text-primary tabular-nums">
              {{ String(new Date(exam.exam_at).getDate()).padStart(2, '0') }}
            </span>
          </span>
          <div class="min-w-0 flex-1 basis-64">
            <p class="flex flex-wrap items-center gap-2 text-sm font-semibold">
              {{ courseName(exam.course_id) || exam.title }} <span class="chip">{{ exam.title }}</span>
            </p>
            <p class="mt-0.5 flex flex-wrap gap-x-3 text-xs text-ink-2 tabular-nums">
              <span class="flex items-center gap-1"><AppIcon name="calendar_today" :size="13" />{{ formatDate(exam.exam_at) }} ({{ dayLabel(exam.exam_at) }})</span>
              <span class="flex items-center gap-1"><AppIcon name="schedule" :size="13" />{{ timeRange(exam) }}</span>
              <span v-if="exam.location" class="flex items-center gap-1"><AppIcon name="meeting_room" :size="13" />{{ exam.location }}</span>
            </p>
          </div>
          <RouterLink :to="examDocuments(exam)" class="inline-flex items-center gap-1 text-xs font-semibold text-primary hover:underline">
            <AppIcon name="menu_book" :size="16" />Chi tiết & Đề cương
          </RouterLink>
          <button type="button" class="btn-icon btn-icon-sm" :aria-label="`Sửa ${exam.title}`" @click="edit(exam)">
            <AppIcon name="edit" :size="16" />
          </button>
          <button type="button" class="btn-icon btn-icon-sm" :aria-label="`Xóa ${exam.title}`" @click="deleting = exam">
            <AppIcon name="delete" :size="16" />
          </button>
        </li>
      </ul>
    </section>
  </AsyncState>

  <div ref="formAnchor">
    <ExamFormCard :courses="courses" :editing="editingExam" :saving="saving" @cancel="editingExam = null" @save="save" />
  </div>

  <ConfirmDialog
    :open="Boolean(deleting)"
    title="Xóa lịch thi"
    :message="`Xóa lịch thi “${deleting?.title}”? Thao tác này không thể hoàn tác.`"
    :busy="deleteBusy"
    @close="deleting = null"
    @confirm="confirmDelete"
  />
</template>
