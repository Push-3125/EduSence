<script setup lang="ts">
import { computed, onMounted } from 'vue'

import { apiRequest } from '@/api/client'
import AppIcon from '@/components/common/AppIcon.vue'
import AsyncState from '@/components/common/AsyncState.vue'
import PageHeader from '@/components/common/PageHeader.vue'
import ProgressBar from '@/components/common/ProgressBar.vue'
import { useAsync } from '@/composables/useAsync'
import { useToast } from '@/composables/useToast'
import DashboardBottomPanels from '@/features/dashboard/components/DashboardBottomPanels.vue'
import { useAuthStore } from '@/stores/auth'
import { groupAssignments } from '@/utils/assignments'
import { addDays, dayLabel, daysUntil, formatDate, formatDateTime, startOfWeek, toIsoDate } from '@/utils/format'

const auth = useAuthStore()
const toast = useToast()

const { data, loading, error, run } = useAsync(async () => {
  const weekStart = startOfWeek(new Date())
  const [progress, assignments, calendar, documents, subscription, courses] = await Promise.all([
    apiRequest('/api/v1/progress/dashboard', 'get'),
    apiRequest('/api/v1/assignments', 'get', { query: { limit: 100 } }),
    apiRequest('/api/v1/calendar', 'get', {
      query: { from_date: toIsoDate(weekStart), to_date: toIsoDate(addDays(weekStart, 6)) },
    }),
    apiRequest('/api/v1/documents', 'get', {
      query: { limit: 2, sort_by: 'updated_at', sort_order: 'desc' },
    }),
    apiRequest('/api/v1/subscriptions/current', 'get'),
    apiRequest('/api/v1/courses', 'get', { query: { limit: 100 } }),
  ])
  return {
    progress: progress.data,
    assignments: assignments.data.items,
    weekEvents: calendar.data.events,
    documents: documents.data.items,
    subscription: subscription.data,
    courses: courses.data.items,
    weekStart,
  }
})

const firstName = computed(() => auth.user?.full_name.trim().split(/\s+/).pop() ?? '')
const today = new Date()
const todayEvents = computed(() =>
  (data.value?.weekEvents ?? [])
    .filter((event) => daysUntil(event.start_time) === 0)
    .sort((a, b) => new Date(a.start_time).getTime() - new Date(b.start_time).getTime()),
)
const nextDeadlines = computed(() => {
  const groups = groupAssignments(data.value?.assignments ?? [])
  return [...groups.overdue, ...groups.thisWeek, ...groups.upcoming].slice(0, 3)
})
const atRiskCourses = computed(() =>
  (data.value?.progress.courses ?? []).filter((course) => course.risk_status !== 'on_track'),
)
const heroText = computed(() => {
  const titles = todayEvents.value.slice(0, 2).map((event) => event.title)
  if (titles.length) return titles.join(' và ')
  return 'Dành thời gian ôn lại tài liệu hoặc hỏi trợ lý AI về phần bạn còn băn khoăn.'
})
const weekBars = computed(() => {
  const start = data.value?.weekStart ?? startOfWeek(today)
  const counts = Array.from({ length: 7 }, (_, index) => {
    const day = addDays(start, index)
    const count = (data.value?.weekEvents ?? []).filter((event) => toIsoDate(new Date(event.start_time)) === toIsoDate(day)).length
    return { day, count, isToday: toIsoDate(day) === toIsoDate(today) }
  })
  const max = Math.max(1, ...counts.map((item) => item.count))
  return counts.map((item) => ({ ...item, height: item.count ? Math.max(14, (item.count / max) * 100) : 6 }))
})
const weekTotal = computed(() => weekBars.value.reduce((total, bar) => total + bar.count, 0))
const isPro = computed(() => data.value?.subscription.plan_code === 'pro' && data.value.subscription.is_active)

function courseLabel(id: string): string {
  return data.value?.courses.find((course) => course.id === id)?.name ?? ''
}

function deadlineChip(dueAt?: string | null): { label: string; danger: boolean; icon: string } {
  if (!dueAt) return { label: 'Không có hạn', danger: false, icon: 'event_busy' }
  const days = daysUntil(dueAt)
  if (days < 0) return { label: `Trễ ${-days} ngày`, danger: true, icon: 'warning' }
  if (days === 0) return { label: 'Hôm nay', danger: true, icon: 'schedule' }
  return { label: `Còn ${days} ngày`, danger: false, icon: 'schedule' }
}

async function complete(id: string): Promise<void> {
  try {
    await apiRequest('/api/v1/assignments/{assignment_id}', 'patch', {
      path: { assignment_id: id },
      body: { status: 'completed' },
    })
    toast.success('Đã đánh dấu hoàn thành.')
    await run()
  } catch (caught) {
    toast.error(caught)
  }
}

onMounted(run)
</script>

<template>
  <PageHeader :eyebrow="`${dayLabel(today)}, ${formatDate(today)}`" :title="`Xin chào, ${firstName}!`">
    <template #actions>
      <span v-if="data" class="chip py-1.5">
        <span class="size-1.5 rounded-full bg-primary" />{{ data.progress.total_courses }} môn đang theo dõi
      </span>
    </template>
  </PageHeader>

  <AsyncState :loading="loading" :error="error" :rows="5" @retry="run">
    <template v-if="data">
      <section class="rounded-card bg-primary p-6 text-on-primary shadow-cta sm:p-8">
        <h2 class="text-2xl font-bold sm:text-3xl">
          {{ todayEvents.length ? `Hôm nay bạn có ${todayEvents.length} việc cần làm` : 'Hôm nay bạn chưa có lịch nào' }}
        </h2>
        <p class="mt-2 text-sm opacity-90">{{ heroText }}</p>
        <div class="mt-5 flex flex-wrap gap-2.5">
          <RouterLink to="/chat" class="btn bg-inverse text-on-inverse hover:opacity-90">
            <AppIcon name="arrow_circle_right" :size="18" />Hỏi trợ lý AI
          </RouterLink>
          <RouterLink to="/calendar" class="btn text-on-primary hover:bg-card/15">
            <AppIcon name="checklist" :size="18" />Xem lịch trình ngày
          </RouterLink>
        </div>
      </section>

      <section class="card mt-6" aria-labelledby="deadline-title">
        <div class="mb-2 flex flex-wrap items-center justify-between gap-3 border-b border-line pb-3">
          <h2 id="deadline-title" class="flex items-center gap-2.5 text-lg font-semibold">
            <span class="size-2 rounded-full bg-primary" aria-hidden="true" />Hạn nộp gần nhất
          </h2>
          <RouterLink to="/assignments" class="inline-flex items-center text-xs font-semibold text-primary hover:underline">
            Xem tất cả bài tập <AppIcon name="chevron_right" :size="16" />
          </RouterLink>
        </div>
        <p v-if="!nextDeadlines.length" class="py-6 text-center text-sm text-ink-2">Chưa có bài tập nào sắp đến hạn.</p>
        <ul v-else>
          <li v-for="item in nextDeadlines" :key="item.id" class="flex flex-wrap items-center gap-3 border-b border-line py-3.5 last:border-0">
            <button
              type="button"
              class="flex size-6 shrink-0 cursor-pointer items-center justify-center rounded-md bg-muted-strong text-ink-3 hover:bg-primary hover:text-on-primary"
              :aria-label="`Đánh dấu hoàn thành: ${item.title}`"
              @click="complete(item.id)"
            >
              <AppIcon name="check" :size="15" />
            </button>
            <div class="min-w-0 flex-1 basis-56">
              <p class="flex flex-wrap items-center gap-2 text-xs text-ink-2">
                <span v-if="courseLabel(item.course_id)" class="chip uppercase">{{ courseLabel(item.course_id) }}</span>
                {{ item.due_at ? `Hạn nộp: ${formatDateTime(item.due_at)}` : 'Không có hạn nộp' }}
              </p>
              <p class="mt-0.5 text-sm font-semibold">{{ item.title }}</p>
            </div>
            <span class="chip py-1" :class="deadlineChip(item.due_at).danger ? 'chip-danger' : ''">
              <AppIcon :name="deadlineChip(item.due_at).icon" :size="14" />{{ deadlineChip(item.due_at).label }}
            </span>
            <RouterLink to="/assignments" class="btn btn-muted btn-sm">Chi tiết</RouterLink>
          </li>
        </ul>
      </section>

      <section class="card mt-6" aria-labelledby="progress-title">
        <div class="flex flex-wrap items-start justify-between gap-3 border-b border-line pb-3">
          <div>
            <h2 id="progress-title" class="text-lg font-semibold">Tiến độ các môn</h2>
            <p class="text-xs text-ink-2">Cập nhật theo bài tập và kế hoạch học tập của bạn</p>
          </div>
          <span class="chip chip-muted py-1 tabular-nums">TRUNG BÌNH {{ Math.round(data.progress.overall_progress_percent) }}%</span>
        </div>
        <div v-if="atRiskCourses[0]" class="mt-4 flex flex-wrap items-center gap-3 rounded-field bg-danger-soft/60 p-3.5 text-xs">
          <span class="flex size-7 items-center justify-center rounded-full bg-danger-soft text-danger">
            <AppIcon name="warning" :size="16" />
          </span>
          <p class="min-w-0 flex-1 basis-56">
            <strong class="font-semibold text-danger">Cảnh báo:</strong>
            Môn {{ atRiskCourses[0].course_name }} đang cần chú ý
            <strong class="font-semibold">(Tiến độ: {{ Math.round(atRiskCourses[0].progress_percent) }}%)</strong>
            <template v-if="atRiskCourses.length > 1"> và {{ atRiskCourses.length - 1 }} môn khác</template>.
          </p>
          <RouterLink to="/assignments" class="font-semibold text-danger hover:underline">Xem bài cần bù →</RouterLink>
        </div>
        <p v-if="!data.progress.courses.length" class="py-6 text-center text-sm text-ink-2">
          Thêm môn học để theo dõi tiến độ.
          <RouterLink to="/courses" class="font-medium text-primary-strong hover:underline">Thêm môn học</RouterLink>
        </p>
        <ul class="mt-4 space-y-4">
          <li v-for="course in data.progress.courses" :key="course.course_id">
            <div class="mb-1.5 flex items-center justify-between gap-3 text-sm">
              <span class="flex min-w-0 flex-wrap items-center gap-2 font-medium">
                {{ course.course_name }}
                <span class="chip chip-muted">{{ course.assignments_completed }}/{{ course.assignments_total }} bài tập</span>
              </span>
              <span class="font-semibold tabular-nums" :class="course.risk_status === 'on_track' ? 'text-primary' : 'text-danger'">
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

      <DashboardBottomPanels
        :today-events="todayEvents"
        :week-bars="weekBars"
        :week-total="weekTotal"
        :today="today"
        :subscription="data.subscription"
        :is-pro="isPro"
        :documents="data.documents"
        @complete-assignment="complete"
      />
    </template>
  </AsyncState>
</template>
