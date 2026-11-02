<script setup lang="ts">
import { computed, onMounted } from 'vue'

import { apiRequest } from '@/api/client'
import type { Schemas } from '@/api/schema'
import AppIcon from '@/components/common/AppIcon.vue'
import AsyncState from '@/components/common/AsyncState.vue'
import CardHeader from '@/components/common/CardHeader.vue'
import ProgressBar from '@/components/common/ProgressBar.vue'
import { useAsync } from '@/composables/useAsync'
import { useToast } from '@/composables/useToast'
import { useAuthStore } from '@/stores/auth'
import { groupAssignments } from '@/utils/assignments'
import { addDays, dayLabel, daysUntil, formatDate, formatDateTime, formatRelative, formatTime, shortDayLabel, startOfWeek, toIsoDate } from '@/utils/format'
import { fileKind } from '@/utils/labels'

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

function eventIsDone(event: Schemas['CalendarEventResponse']): boolean {
  return event.status === 'completed'
}

onMounted(run)
</script>

<template>
  <header class="mb-6 flex flex-wrap items-end justify-between gap-3">
    <div>
      <p class="text-xs font-medium tracking-wide text-ink-2 uppercase">{{ dayLabel(today) }}, {{ formatDate(today) }}</p>
      <h1 class="mt-1 text-3xl font-bold">Xin chào, {{ firstName }}!</h1>
    </div>
    <span v-if="data" class="chip py-1.5"><span class="size-1.5 rounded-full bg-primary" />{{ data.progress.total_courses }} môn đang theo dõi</span>
  </header>

  <AsyncState :loading="loading" :error="error" :rows="5" @retry="run">
    <template v-if="data">
      <section class="rounded-card bg-primary p-8 text-on-primary shadow-cta sm:p-10">
        <h2 class="text-3xl font-bold sm:text-4xl">
          {{ todayEvents.length ? `Hôm nay bạn có ${todayEvents.length} việc cần làm` : 'Hôm nay bạn chưa có lịch nào' }}
        </h2>
        <p class="mt-3 opacity-90">{{ heroText }}</p>
        <div class="mt-6 flex flex-wrap gap-3">
          <RouterLink to="/chat" class="btn min-h-12 bg-inverse text-on-inverse hover:opacity-90">
            <AppIcon name="arrow_circle_right" :size="20" />
            Hỏi trợ lý AI
          </RouterLink>
          <RouterLink to="/calendar" class="btn min-h-12 text-on-primary hover:bg-card/15">
            <AppIcon name="checklist" :size="20" />
            Xem lịch trình ngày
          </RouterLink>
        </div>
      </section>

      <section class="card mt-8" aria-labelledby="deadline-title">
        <div class="mb-1 flex flex-wrap items-center justify-between gap-3 border-b border-line pb-4">
          <h2 id="deadline-title" class="flex items-center gap-3 text-2xl font-semibold">
            <span class="size-2.5 rounded-full bg-primary" aria-hidden="true" />
            Hạn nộp gần nhất
          </h2>
          <RouterLink to="/assignments" class="inline-flex items-center text-sm font-medium text-primary hover:underline">
            Xem tất cả bài tập <AppIcon name="chevron_right" :size="18" />
          </RouterLink>
        </div>
        <p v-if="!nextDeadlines.length" class="py-8 text-center text-sm text-ink-2">Chưa có bài tập nào sắp đến hạn.</p>
        <ul v-else>
          <li v-for="item in nextDeadlines" :key="item.id" class="flex flex-wrap items-center gap-3 border-b border-line py-4 last:border-0">
            <button
              type="button"
              class="flex size-6 shrink-0 cursor-pointer items-center justify-center rounded-md bg-muted-strong text-ink-3 hover:bg-primary hover:text-on-primary"
              :aria-label="`Đánh dấu hoàn thành: ${item.title}`"
              @click="complete(item.id)"
            >
              <AppIcon name="check" :size="16" />
            </button>
            <div class="min-w-0 flex-1 basis-56">
              <p class="flex flex-wrap items-center gap-2 text-xs text-ink-2">
                <span v-if="courseLabel(item.course_id)" class="chip uppercase">{{ courseLabel(item.course_id) }}</span>
                {{ item.due_at ? `Hạn nộp: ${formatDateTime(item.due_at)}` : 'Không có hạn nộp' }}
              </p>
              <p class="mt-1 font-semibold">{{ item.title }}</p>
            </div>
            <span class="chip py-1" :class="deadlineChip(item.due_at).danger ? 'chip-danger' : ''">
              <AppIcon :name="deadlineChip(item.due_at).icon" :size="14" />{{ deadlineChip(item.due_at).label }}
            </span>
            <RouterLink to="/assignments" class="btn btn-muted !min-h-9">Chi tiết</RouterLink>
          </li>
        </ul>
      </section>

      <section class="card mt-8" aria-labelledby="progress-title">
        <div class="flex flex-wrap items-start justify-between gap-3 border-b border-line pb-4">
          <div>
            <h2 id="progress-title" class="text-2xl font-semibold">Tiến độ các môn</h2>
            <p class="text-sm text-ink-2">Cập nhật theo bài tập và kế hoạch học tập của bạn</p>
          </div>
          <span class="chip chip-muted py-1">TRUNG BÌNH {{ Math.round(data.progress.overall_progress_percent) }}%</span>
        </div>
        <div v-if="atRiskCourses[0]" class="mt-5 flex flex-wrap items-center gap-3 rounded-field bg-danger-soft/60 p-4 text-sm">
          <span class="flex size-8 items-center justify-center rounded-full bg-danger-soft text-danger"><AppIcon name="warning" :size="18" /></span>
          <p class="min-w-0 flex-1 basis-56">
            <strong class="font-semibold text-danger">Cảnh báo:</strong>
            Môn {{ atRiskCourses[0].course_name }} đang cần chú ý
            <strong class="font-semibold">(Tiến độ: {{ Math.round(atRiskCourses[0].progress_percent) }}%)</strong>
            <template v-if="atRiskCourses.length > 1"> và {{ atRiskCourses.length - 1 }} môn khác</template>.
          </p>
          <RouterLink to="/assignments" class="text-xs font-semibold text-danger hover:underline">Xem bài cần bù →</RouterLink>
        </div>
        <p v-if="!data.progress.courses.length" class="py-8 text-center text-sm text-ink-2">
          Thêm môn học để theo dõi tiến độ.
          <RouterLink to="/courses" class="font-medium text-primary-strong hover:underline">Thêm môn học</RouterLink>
        </p>
        <ul class="mt-5 space-y-5">
          <li v-for="course in data.progress.courses" :key="course.course_id">
            <div class="mb-2 flex items-center justify-between gap-3">
              <span class="flex min-w-0 flex-wrap items-center gap-2 font-medium">
                {{ course.course_name }}
                <span class="chip chip-muted">{{ course.assignments_completed }}/{{ course.assignments_total }} bài tập</span>
              </span>
              <span class="font-semibold" :class="course.risk_status === 'on_track' ? 'text-primary' : 'text-danger'">{{ Math.round(course.progress_percent) }}%</span>
            </div>
            <ProgressBar :value="course.progress_percent" :tone="course.risk_status === 'on_track' ? 'primary' : 'danger'" :label="`Tiến độ ${course.course_name}`" />
          </li>
        </ul>
      </section>

      <section class="card mt-8" aria-labelledby="today-title">
        <CardHeader icon="today" title="Kế hoạch hôm nay" subtitle="Các nhiệm vụ học tập theo mốc thời gian" heading-id="today-title">
          <RouterLink to="/calendar" class="btn-icon bg-muted-strong" aria-label="Thêm vào lịch"><AppIcon name="add" /></RouterLink>
        </CardHeader>
        <p v-if="!todayEvents.length" class="py-6 text-center text-sm text-ink-2">Hôm nay chưa có nhiệm vụ.</p>
        <ul v-else class="space-y-3">
          <li v-for="event in todayEvents" :key="`${event.event_type}-${event.id}`" class="flex flex-wrap items-center gap-3 rounded-field bg-muted p-4 text-sm">
            <button
              v-if="event.event_type === 'assignment' && !eventIsDone(event)"
              type="button"
              class="size-5 shrink-0 cursor-pointer rounded border-2 border-ink-3 bg-card hover:border-primary"
              :aria-label="`Hoàn thành: ${event.title}`"
              @click="complete(event.id)"
            />
            <span v-else class="flex size-5 shrink-0 items-center justify-center rounded" :class="eventIsDone(event) ? 'bg-primary text-on-primary' : 'border-2 border-line'">
              <AppIcon v-if="eventIsDone(event)" name="check" :size="14" />
            </span>
            <span class="min-w-0 flex-1 basis-48 font-medium">{{ event.title }}</span>
            <span class="chip bg-card py-1">{{ formatTime(event.start_time) }}<template v-if="event.end_time"> - {{ formatTime(event.end_time) }}</template></span>
          </li>
        </ul>
      </section>

      <div class="mt-8 grid gap-8 md:grid-cols-2">
        <section class="card flex flex-col" aria-labelledby="week-title">
          <div class="flex flex-wrap items-center justify-between gap-2">
            <h2 id="week-title" class="text-2xl font-semibold">Thống kê tuần</h2>
            <span class="chip py-1">Tổng: {{ weekTotal }} sự kiện</span>
          </div>
          <p class="text-xs text-ink-2">Số lịch học, hạn nộp, lịch thi và kế hoạch từ Thứ 2 đến Chủ nhật</p>
          <div class="mt-5 grid h-32 grid-cols-7 items-end gap-2" role="img" :aria-label="`Tổng ${weekTotal} sự kiện trong tuần`">
            <div v-for="bar in weekBars" :key="bar.day.toISOString()" class="rounded-t-lg" :class="bar.isToday ? 'bg-primary' : bar.count ? 'bg-primary-tint' : 'bg-muted-strong'" :style="{ height: `${bar.height}%` }" />
          </div>
          <div class="mt-2 grid grid-cols-7 gap-2 text-center text-xs text-ink-2">
            <span v-for="bar in weekBars" :key="bar.day.toISOString()" :class="bar.isToday ? 'font-semibold text-ink' : ''">
              {{ shortDayLabel(bar.day) }}
              <span class="block font-semibold text-primary">{{ bar.count }}</span>
            </span>
          </div>
          <p class="mt-auto flex items-center gap-2 border-t border-line pt-3 text-xs text-ink-2">
            <span class="size-2 rounded-full bg-primary" />
            Hôm nay ({{ shortDayLabel(today) }}): {{ todayEvents.length }} sự kiện
          </p>
        </section>

        <section class="card flex flex-col" aria-labelledby="plan-title">
          <div class="flex items-center gap-3">
            <span class="flex size-11 items-center justify-center rounded-full bg-primary-soft text-primary"><AppIcon name="psychology" /></span>
            <div class="min-w-0 flex-1">
              <h2 id="plan-title" class="text-lg font-semibold">Gói sử dụng AI</h2>
              <p class="text-xs text-ink-2">Giới hạn truy vấn trợ lý học tập</p>
            </div>
            <span class="font-semibold text-primary-strong">{{ data.subscription.plan_name }}</span>
          </div>
          <p class="mt-5 flex-1 text-sm text-ink-2">
            Số lượt đã dùng hôm nay chưa khả dụng. Khi hết hạn mức trong ngày, các tính năng AI sẽ báo lỗi và hoạt động lại vào ngày hôm sau.
          </p>
          <div class="mt-6 flex flex-wrap items-center justify-between gap-2 border-t border-line pt-3 text-xs">
            <span class="flex items-center gap-1 text-ink-2">
              <AppIcon name="sync" :size="14" />
              {{ data.subscription.ends_at ? `Hết hạn ${formatDate(data.subscription.ends_at)}` : 'Không giới hạn thời gian' }}
            </span>
            <RouterLink to="/settings/quota" class="font-semibold text-primary hover:underline">{{ isPro ? 'Xem hạn mức' : 'Nâng cấp gói Pro' }}</RouterLink>
          </div>
        </section>
      </div>

      <section class="card mt-8" aria-labelledby="continue-title">
        <CardHeader icon="history_edu" title="Tiếp tục học" heading-id="continue-title">
          <span class="text-xs text-ink-2">Cập nhật gần đây</span>
        </CardHeader>
        <p v-if="!data.documents.length" class="py-6 text-center text-sm text-ink-2">
          Chưa có tài liệu.
          <RouterLink to="/documents" class="font-medium text-primary-strong hover:underline">Tải tài liệu lên</RouterLink>
        </p>
        <div v-else class="grid grid-cols-1 gap-4 md:grid-cols-2">
          <article v-for="doc in data.documents" :key="doc.id" class="min-w-0 rounded-field bg-muted p-5">
            <span class="flex size-10 items-center justify-center rounded-lg bg-primary-tint text-primary"><AppIcon :name="fileKind(doc.file_type).icon" /></span>
            <p class="mt-3 truncate text-lg font-semibold">{{ doc.title }}</p>
            <p class="text-xs text-ink-2">Cập nhật {{ formatRelative(doc.updated_at) }}<template v-if="doc.page_count"> • {{ doc.page_count }} trang</template></p>
            <RouterLink to="/documents" class="mt-3 inline-flex items-center gap-1 text-sm font-medium text-primary hover:underline">
              Mở tài liệu <AppIcon name="north_east" :size="16" />
            </RouterLink>
          </article>
        </div>
      </section>
    </template>
  </AsyncState>
</template>
