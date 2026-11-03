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
  <PageHeader eyebrow="Kế hoạch thi cử" title="Lịch thi" description="Lịch thi giữa kỳ, cuối kỳ và phòng thi của bạn.">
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
    <section
      v-if="nextExam"
      class="relative overflow-hidden rounded-[28px] bg-gradient-to-r from-[#6B43F6] via-[#5B34E6] to-[#4A20CA] p-6 text-white shadow-[0_8px_0_0_#3A12A8] sm:p-8"
      aria-labelledby="next-exam"
    >
      <svg
        class="pointer-events-none absolute -top-6 right-12 size-44 text-white/15"
        viewBox="0 0 100 100"
        fill="currentColor"
        aria-hidden="true"
      >
        <path d="M50 0 C54 36 64 46 100 50 C64 54 54 64 50 100 C46 64 36 54 0 50 C36 46 46 36 50 0 Z" />
      </svg>
      <div class="relative z-10 flex flex-wrap items-center justify-between gap-3">
        <div class="flex flex-wrap items-center gap-2">
          <span class="rounded-full bg-white px-3 py-1 text-xs font-extrabold tracking-wider text-primary-strong uppercase">
            SẮP DIỄN RA
          </span>
          <span v-if="courseOf(nextExam.course_id)?.course_code" class="rounded-full bg-white/20 px-3 py-1 text-xs font-extrabold text-white backdrop-blur-xs">
            Mã môn: {{ courseOf(nextExam.course_id)?.course_code }}
          </span>
        </div>
        <div class="flex flex-wrap items-center gap-2">
          <button type="button" class="btn btn-sm border-white/30 bg-white/15 text-white hover:bg-white/25" @click="edit(nextExam)">
            <AppIcon name="edit" :size="15" />Sửa
          </button>
          <button type="button" class="btn btn-sm border-white/30 bg-white/15 text-white hover:bg-white/25" @click="deleting = nextExam">
            <AppIcon name="delete" :size="15" />Xóa
          </button>
          <span class="inline-flex items-center gap-1.5 rounded-full bg-black/35 px-3.5 py-1 text-xs font-extrabold text-white tabular-nums">
            <AppIcon name="timer" :size="14" />
            {{ daysUntil(nextExam.exam_at) === 0 ? 'Hôm nay' : `Còn ${daysUntil(nextExam.exam_at)} ngày nữa` }}
          </span>
        </div>
      </div>

      <p class="relative z-10 mt-5 text-xs font-extrabold tracking-widest text-white/80 uppercase">{{ courseName(nextExam.course_id) }}</p>
      <h2 id="next-exam" class="relative z-10 mt-1 text-2xl font-extrabold text-white sm:text-3xl">{{ nextExam.title }}</h2>

      <div class="relative z-10 mt-5 grid gap-3 md:grid-cols-3">
        <div class="rounded-2xl border border-white/25 bg-white/15 p-4 backdrop-blur-xs">
          <p class="flex items-center gap-1.5 text-xs font-bold text-white/85">
            <AppIcon name="calendar_today" :size="15" />Ngày thi
          </p>
          <p class="mt-1 text-sm font-extrabold text-white">{{ dayLabel(nextExam.exam_at) }}</p>
          <p class="text-xs font-semibold text-white/85 tabular-nums">{{ formatDate(nextExam.exam_at) }}</p>
        </div>
        <div class="rounded-2xl border border-white/25 bg-white/15 p-4 backdrop-blur-xs">
          <p class="flex items-center gap-1.5 text-xs font-bold text-white/85">
            <AppIcon name="schedule" :size="15" />Ca thi & Giờ thi
          </p>
          <p class="mt-1 text-sm font-extrabold text-white">{{ findShift(nextExam.exam_at, nextExam.duration_minutes)?.label ?? 'Giờ thi' }}</p>
          <p class="text-xs font-semibold text-white/85 tabular-nums">{{ timeRange(nextExam) }}</p>
        </div>
        <div class="rounded-2xl border border-white/25 bg-white/15 p-4 backdrop-blur-xs">
          <p class="flex items-center gap-1.5 text-xs font-bold text-white/85">
            <AppIcon name="meeting_room" :size="15" />Phòng thi
          </p>
          <p class="mt-1 text-sm font-extrabold text-white">{{ nextExam.location || 'Chưa cập nhật' }}</p>
        </div>
      </div>

      <div class="relative z-10 mt-5 flex flex-wrap items-center gap-3 rounded-2xl bg-white p-4 text-ink shadow-sm">
        <span class="flex size-10 items-center justify-center rounded-full bg-primary-soft text-primary">
          <AppIcon name="auto_awesome" :size="20" />
        </span>
        <div class="min-w-0 flex-1 basis-56 text-xs">
          <p class="font-extrabold text-ink">Ôn tập cùng Trợ lý AI</p>
          <p class="font-medium text-ink-2">{{ nextExam.notes || 'Tạo bộ câu hỏi từ tài liệu của môn này để kiểm tra kiến thức trước ngày thi.' }}</p>
        </div>
        <RouterLink to="/questions" class="btn btn-primary btn-sm"><AppIcon name="school" :size="16" />Ôn tập đề cương AI</RouterLink>
        <RouterLink :to="examDocuments(nextExam)" class="btn btn-muted btn-sm">
          <AppIcon name="folder_open" :size="16" />Mở tài liệu ôn tập
        </RouterLink>
      </div>
    </section>

    <section v-if="laterExams.length" class="mt-8" aria-labelledby="later-exams">
      <div class="mb-4 flex flex-wrap items-end justify-between gap-2">
        <div>
          <h2 id="later-exams" class="text-lg font-extrabold text-ink">Các môn thi tiếp theo</h2>
          <p class="text-xs font-medium text-ink-2">Danh sách được sắp xếp theo trình tự thời gian dự thi</p>
        </div>
        <p class="text-xs font-semibold text-ink-2 tabular-nums">
          Tổng số: <strong class="font-extrabold text-ink">{{ laterExams.length }} kỳ thi</strong>
        </p>
      </div>
      <ul class="space-y-3">
        <li
          v-for="exam in laterExams"
          :key="exam.id"
          class="card flex flex-wrap items-center gap-4 p-4 transition-colors hover:border-primary/40"
        >
          <span class="flex size-13 flex-col items-center justify-center rounded-2xl border-2 border-line bg-primary-soft text-center">
            <span class="text-[0.6875rem] font-extrabold text-primary-strong">{{ shortDayLabel(exam.exam_at) }}</span>
            <span class="text-base leading-none font-extrabold text-primary tabular-nums">
              {{ String(new Date(exam.exam_at).getDate()).padStart(2, '0') }}
            </span>
          </span>
          <div class="min-w-0 flex-1 basis-64">
            <p class="flex flex-wrap items-center gap-2 text-sm font-extrabold text-ink">
              {{ courseName(exam.course_id) || exam.title }} <span class="chip">{{ exam.title }}</span>
            </p>
            <p class="mt-1 flex flex-wrap gap-x-3 text-xs font-semibold text-ink-2 tabular-nums">
              <span class="flex items-center gap-1"><AppIcon name="calendar_today" :size="13" />{{ formatDate(exam.exam_at) }} ({{ dayLabel(exam.exam_at) }})</span>
              <span class="flex items-center gap-1"><AppIcon name="schedule" :size="13" />{{ timeRange(exam) }}</span>
              <span v-if="exam.location" class="flex items-center gap-1"><AppIcon name="meeting_room" :size="13" />{{ exam.location }}</span>
            </p>
          </div>
          <RouterLink :to="examDocuments(exam)" class="btn btn-soft btn-sm">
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
