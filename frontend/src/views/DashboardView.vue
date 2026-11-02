<script setup lang="ts">
import { computed, onMounted } from 'vue'

import { apiRequest } from '@/api/client'
import AppIcon from '@/components/common/AppIcon.vue'
import AsyncState from '@/components/common/AsyncState.vue'
import ProgressBar from '@/components/common/ProgressBar.vue'
import { useAsync } from '@/composables/useAsync'
import { useAuthStore } from '@/stores/auth'
import { groupAssignments } from '@/utils/assignments'
import { addDays, daysUntil, formatDateTime, formatRelative, formatTime, toIsoDate } from '@/utils/format'
import { RISK_LABELS, fileKind } from '@/utils/labels'

const auth = useAuthStore()

const { data, loading, error, run } = useAsync(async () => {
  const today = new Date()
  const [progress, assignments, calendar, documents] = await Promise.all([
    apiRequest('/api/v1/progress/dashboard', 'get'),
    apiRequest('/api/v1/assignments', 'get', { query: { limit: 100 } }),
    apiRequest('/api/v1/calendar', 'get', {
      query: { from_date: toIsoDate(today), to_date: toIsoDate(addDays(today, 1)) },
    }),
    apiRequest('/api/v1/documents', 'get', {
      query: { limit: 2, sort_by: 'updated_at', sort_order: 'desc' },
    }),
  ])
  return {
    progress: progress.data,
    assignments: assignments.data.items,
    todayEvents: calendar.data.events.filter((event) => daysUntil(event.start_time) === 0),
    documents: documents.data.items,
  }
})

const firstName = computed(() => auth.user?.full_name.trim().split(/\s+/).pop() ?? '')
const nextDeadlines = computed(() => {
  const groups = groupAssignments(data.value?.assignments ?? [])
  return [...groups.overdue, ...groups.thisWeek, ...groups.upcoming].slice(0, 3)
})
const atRiskCourses = computed(() =>
  (data.value?.progress.courses ?? []).filter((course) => course.risk_status !== 'on_track'),
)
const todayCount = computed(() => data.value?.todayEvents.length ?? 0)

function deadlineChip(dueAt?: string | null): { label: string; danger: boolean } {
  if (!dueAt) return { label: 'Không có hạn', danger: false }
  const days = daysUntil(dueAt)
  if (days < 0) return { label: `Trễ ${-days} ngày`, danger: true }
  if (days === 0) return { label: 'Hôm nay', danger: true }
  return { label: `Còn ${days} ngày`, danger: false }
}

onMounted(run)
</script>

<template>
  <header class="mb-6">
    <h1 class="text-3xl font-bold">Xin chào, {{ firstName }}!</h1>
    <p v-if="data" class="mt-1 text-sm text-ink-2">{{ data.progress.total_courses }} môn đang theo dõi</p>
  </header>

  <AsyncState :loading="loading" :error="error" :rows="5" @retry="run">
    <template v-if="data">
      <section class="rounded-card bg-primary p-8 text-on-primary shadow-cta">
        <h2 class="text-3xl font-bold sm:text-4xl">
          {{ todayCount ? `Hôm nay bạn có ${todayCount} việc cần làm` : 'Hôm nay bạn chưa có lịch nào' }}
        </h2>
        <p class="mt-3 opacity-90">
          {{ data.progress.upcoming_urgent_deadlines }} hạn nộp gấp · Tiến độ chung
          {{ Math.round(data.progress.overall_progress_percent) }}%
        </p>
        <div class="mt-6 flex flex-wrap gap-3">
          <RouterLink to="/chat" class="btn bg-inverse text-on-inverse hover:opacity-90">
            <AppIcon name="arrow_circle_right" :size="20" />
            Hỏi trợ lý AI
          </RouterLink>
          <RouterLink to="/calendar" class="btn text-on-primary hover:bg-card/15">
            <AppIcon name="checklist" :size="20" />
            Xem lịch trình
          </RouterLink>
        </div>
      </section>

      <section class="card mt-6" aria-labelledby="deadline-title">
        <div class="flex flex-wrap items-center justify-between gap-3 border-b border-line pb-4">
          <h2 id="deadline-title" class="flex items-center gap-2 text-xl font-semibold">
            <span class="size-2.5 rounded-full bg-primary" aria-hidden="true" />
            Hạn nộp gần nhất
          </h2>
          <RouterLink to="/assignments" class="text-sm font-medium text-primary-strong hover:underline">
            Xem tất cả bài tập
          </RouterLink>
        </div>
        <p v-if="!nextDeadlines.length" class="py-8 text-center text-sm text-ink-2">
          Chưa có bài tập nào sắp đến hạn.
        </p>
        <ul v-else>
          <li
            v-for="item in nextDeadlines"
            :key="item.id"
            class="flex flex-wrap items-center justify-between gap-3 border-b border-line py-4 last:border-0"
          >
            <div class="min-w-0">
              <p class="text-xs text-ink-2">{{ item.due_at ? `Hạn nộp: ${formatDateTime(item.due_at)}` : 'Không có hạn nộp' }}</p>
              <p class="font-semibold">{{ item.title }}</p>
            </div>
            <span class="chip" :class="deadlineChip(item.due_at).danger ? 'chip-danger' : ''">
              {{ deadlineChip(item.due_at).label }}
            </span>
          </li>
        </ul>
      </section>

      <section class="card mt-6" aria-labelledby="progress-title">
        <div class="border-b border-line pb-4">
          <h2 id="progress-title" class="text-xl font-semibold">Tiến độ các môn</h2>
          <p class="text-sm text-ink-2">Tính từ bài tập và kế hoạch học tập của bạn</p>
        </div>
        <p v-if="atRiskCourses.length" class="mt-4 flex items-center gap-3 rounded-field bg-danger-soft p-4 text-sm text-danger">
          <AppIcon name="warning" />
          <span><strong class="font-semibold">Cảnh báo:</strong> {{ atRiskCourses.length }} môn đang cần chú ý về tiến độ.</span>
        </p>
        <p v-if="!data.progress.courses.length" class="py-8 text-center text-sm text-ink-2">
          Thêm môn học để theo dõi tiến độ.
          <RouterLink to="/courses" class="font-medium text-primary-strong hover:underline">Thêm môn học</RouterLink>
        </p>
        <ul class="mt-4 space-y-4">
          <li v-for="course in data.progress.courses" :key="course.course_id">
            <div class="mb-2 flex items-center justify-between gap-3">
              <span class="font-medium">
                {{ course.course_name }}
                <span v-if="course.risk_status !== 'on_track'" class="chip chip-danger ml-1">{{ RISK_LABELS[course.risk_status] }}</span>
              </span>
              <span class="font-semibold" :class="course.risk_status === 'on_track' ? 'text-primary' : 'text-danger'">
                {{ Math.round(course.progress_percent) }}%
              </span>
            </div>
            <ProgressBar
              :value="course.progress_percent"
              :tone="course.risk_status === 'on_track' ? 'primary' : 'danger'"
              :label="`Tiến độ ${course.course_name}`"
            />
          </li>
        </ul>
      </section>

      <section class="card mt-6" aria-labelledby="today-title">
        <div class="flex items-center gap-3 border-b border-line pb-4">
          <AppIcon name="today" class="text-primary" />
          <div>
            <h2 id="today-title" class="text-xl font-semibold">Kế hoạch hôm nay</h2>
            <p class="text-sm text-ink-2">Các lịch học, bài tập và nhiệm vụ theo mốc thời gian</p>
          </div>
        </div>
        <p v-if="!data.todayEvents.length" class="py-8 text-center text-sm text-ink-2">Hôm nay chưa có nhiệm vụ.</p>
        <ul v-else class="mt-4 space-y-3">
          <li
            v-for="event in data.todayEvents"
            :key="`${event.event_type}-${event.id}`"
            class="flex flex-wrap items-center justify-between gap-3 rounded-field bg-muted p-4 text-sm"
          >
            <span class="font-medium">{{ event.title }}</span>
            <span class="chip bg-card">
              {{ formatTime(event.start_time) }}<template v-if="event.end_time"> - {{ formatTime(event.end_time) }}</template>
            </span>
          </li>
        </ul>
      </section>

      <section v-if="data.documents.length" class="card mt-6" aria-labelledby="continue-title">
        <h2 id="continue-title" class="border-b border-line pb-4 text-xl font-semibold">Tiếp tục học</h2>
        <div class="mt-4 grid gap-4 md:grid-cols-2">
          <article v-for="doc in data.documents" :key="doc.id" class="rounded-field bg-muted p-5">
            <span class="flex size-10 items-center justify-center rounded-lg bg-primary-tint text-primary">
              <AppIcon :name="fileKind(doc.file_type).icon" />
            </span>
            <p class="mt-3 truncate font-semibold">{{ doc.title }}</p>
            <p class="text-xs text-ink-2">Cập nhật {{ formatRelative(doc.updated_at) }}</p>
            <RouterLink to="/documents" class="mt-3 inline-block text-sm font-medium text-primary-strong hover:underline">
              Mở tài liệu
            </RouterLink>
          </article>
        </div>
      </section>
    </template>
  </AsyncState>
</template>
