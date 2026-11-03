<script setup lang="ts">
import { computed, onMounted, ref, watch } from 'vue'

import { apiRequest } from '@/api/client'
import type { Schemas } from '@/api/schema'
import AppIcon from '@/components/common/AppIcon.vue'
import AsyncState from '@/components/common/AsyncState.vue'
import ConfirmDialog from '@/components/common/ConfirmDialog.vue'
import PageHeader from '@/components/common/PageHeader.vue'
import ProgressRing from '@/components/common/ProgressRing.vue'
import RowMenu from '@/components/common/RowMenu.vue'
import { useAsync } from '@/composables/useAsync'
import { useConfirmAction } from '@/composables/useConfirmAction'
import { useCourses } from '@/composables/useCourses'
import { useToast } from '@/composables/useToast'
import CalendarGrid from '@/features/academic/components/CalendarGrid.vue'
import CalendarModals from '@/features/academic/components/CalendarModals.vue'
import { findConflicts, workloadHours } from '@/utils/calendar'
import { addDays, dayLabel, formatTime, shortDayLabel, startOfWeek, toIsoDate } from '@/utils/format'
import { EVENT_TYPE_LABELS } from '@/utils/labels'

type CalendarEvent = Schemas['CalendarEventResponse']

const FILTERS = [
  { value: '', label: 'Tất cả' },
  { value: 'class_session', label: 'Lịch học' },
  { value: 'exam', label: 'Lịch thi' },
  { value: 'assignment', label: 'Hạn nộp' },
  { value: 'study_plan_item', label: 'Kế hoạch' },
]
const WEEKDAYS = ['Thứ Hai', 'Thứ Ba', 'Thứ Tư', 'Thứ Năm', 'Thứ Sáu', 'Thứ Bảy', 'Chủ nhật']
const WORKLOAD_REFERENCE_HOURS = 40

const toast = useToast()
const { courses, courseName, run: loadCourses } = useCourses()

const view = ref<'week' | 'month'>('week')
const anchor = ref(new Date())
const filter = ref('')
const today = computed(() => toIsoDate(new Date()))

const range = computed(() => {
  if (view.value === 'week') {
    const start = startOfWeek(anchor.value)
    return { start, end: addDays(start, 6) }
  }
  const first = new Date(anchor.value.getFullYear(), anchor.value.getMonth(), 1)
  const last = new Date(anchor.value.getFullYear(), anchor.value.getMonth() + 1, 0)
  return { start: startOfWeek(first), end: addDays(startOfWeek(last), 6) }
})
const days = computed(() => {
  const list: Date[] = []
  for (let day = range.value.start; day <= range.value.end; day = addDays(day, 1)) list.push(day)
  return list
})
const title = computed(() => {
  if (view.value === 'month') return `Tháng ${anchor.value.getMonth() + 1}, ${anchor.value.getFullYear()}`
  const { start, end } = range.value
  const isCurrent = toIsoDate(start) === toIsoDate(startOfWeek(new Date()))
  return `${isCurrent ? 'Tuần này' : 'Tuần'}: ${start.getDate()}/${start.getMonth() + 1} - ${end.getDate()}/${end.getMonth() + 1}, ${end.getFullYear()}`
})

const { data, loading, error, run } = useAsync(async () => {
  const now = new Date()
  const [viewed, nextWeek] = await Promise.all([
    apiRequest('/api/v1/calendar', 'get', {
      query: {
        from_date: toIsoDate(range.value.start),
        to_date: toIsoDate(range.value.end),
        event_types: filter.value || null,
      },
    }),
    apiRequest('/api/v1/calendar', 'get', {
      query: { from_date: toIsoDate(now), to_date: toIsoDate(addDays(now, 7)) },
    }),
  ])
  return { events: viewed.data.events, upcoming: nextWeek.data.events }
})

const events = computed(() => data.value?.events ?? [])
const conflicts = computed(() => findConflicts(events.value))
const upcoming = computed(() =>
  (data.value?.upcoming ?? [])
    .filter((event) => new Date(event.start_time).getTime() >= Date.now())
    .sort((a, b) => new Date(a.start_time).getTime() - new Date(b.start_time).getTime())
    .slice(0, 5),
)
const conflictIds = computed(() => new Set(conflicts.value.flat().map((event) => `${event.event_type}-${event.id}`)))
const workload = computed(() => workloadHours(events.value))
const totalHours = computed(() => Object.values(workload.value).reduce((total, hours) => total + hours, 0))
const busyLevel = computed(() => {
  const share = totalHours.value / WORKLOAD_REFERENCE_HOURS
  if (share >= 0.7) return 'Cao'
  return share >= 0.4 ? 'Vừa' : 'Thấp'
})

function move(direction: number): void {
  const next = new Date(anchor.value)
  if (view.value === 'week') next.setDate(next.getDate() + direction * 7)
  else next.setMonth(next.getMonth() + direction, 1)
  anchor.value = next
}

watch([range, filter], () => void run())

const selected = ref<CalendarEvent | null>(null)

async function setSessionStatus(status: string): Promise<void> {
  if (!selected.value) return
  try {
    await apiRequest('/api/v1/schedules/sessions/{session_id}', 'patch', {
      path: { session_id: selected.value.id },
      body: { status },
    })
    toast.success('Đã cập nhật buổi học.')
    selected.value = null
    await run()
  } catch (caught) {
    toast.error(caught)
  }
}

const schedules = useAsync(async () => {
  const response = await apiRequest('/api/v1/schedules', 'get', { query: { limit: 100 } })
  return response.data.items
})

const formOpen = ref(false)
const saving = ref(false)

async function saveSchedule(body: {
  course_id: string
  day_of_week: number
  start_time: string
  end_time: string
  start_date: string
  end_date: string
  location: string | null
}): Promise<void> {
  saving.value = true
  try {
    await apiRequest('/api/v1/schedules', 'post', { body })
    toast.success('Đã thêm lịch học.')
    formOpen.value = false
    await Promise.all([run(), schedules.run()])
  } catch (caught) {
    toast.error(caught)
  } finally {
    saving.value = false
  }
}

const {
  target: deletingSchedule,
  busy: deleteBusy,
  confirm: confirmDeleteSchedule,
} = useConfirmAction<Schemas['ScheduleData']>({
  action: (schedule) => apiRequest('/api/v1/schedules/{schedule_id}', 'delete', { path: { schedule_id: schedule.id } }),
  after: () => Promise.all([run(), schedules.run()]),
  successMessage: 'Đã xóa lịch học.',
})

onMounted(() => {
  void run()
  void schedules.run()
  void loadCourses()
})
</script>

<template>
  <PageHeader
    :eyebrow="`${courses.length} môn học đang theo dõi`"
    title="Lịch học & Sự kiện"
    description="Theo dõi lịch giảng đường, thi học kỳ và thời hạn bài tập cá nhân hóa."
  >
    <template #actions>
      <div class="segmented" role="group" aria-label="Chế độ xem lịch">
        <button type="button" :aria-pressed="view === 'week'" @click="view = 'week'">Tuần</button>
        <button type="button" :aria-pressed="view === 'month'" @click="view = 'month'">Tháng</button>
      </div>
      <RowMenu label="Thêm vào lịch" icon="add" text="Thêm">
        <button type="button" :disabled="!courses.length" @click="formOpen = true">
          <AppIcon name="event_repeat" :size="18" />Lịch học cố định
        </button>
        <RouterLink to="/assignments"><AppIcon name="assignment" :size="18" />Bài tập</RouterLink>
        <RouterLink to="/exams"><AppIcon name="event_available" :size="18" />Lịch thi</RouterLink>
      </RowMenu>
    </template>
  </PageHeader>

  <section class="card mb-6 flex flex-wrap items-center gap-3" aria-label="Điều hướng lịch">
    <div class="flex items-center gap-1 rounded-full border-2 border-line bg-muted p-0.5">
      <button type="button" class="btn-icon btn-icon-sm border-0 bg-transparent" :aria-label="view === 'week' ? 'Tuần trước' : 'Tháng trước'" @click="move(-1)">
        <AppIcon name="chevron_left" />
      </button>
      <button type="button" class="btn-icon btn-icon-sm border-0 bg-transparent" :aria-label="view === 'week' ? 'Tuần sau' : 'Tháng sau'" @click="move(1)">
        <AppIcon name="chevron_right" />
      </button>
    </div>
    <h2 class="text-base font-extrabold text-ink" aria-live="polite">{{ title }}</h2>
    <button type="button" class="btn btn-muted btn-sm" @click="anchor = new Date()">Hôm nay</button>
    <div class="ml-auto flex flex-wrap gap-1.5" role="group" aria-label="Lọc loại sự kiện">
      <button
        v-for="option in FILTERS"
        :key="option.value"
        type="button"
        class="btn btn-sm"
        :class="filter === option.value ? 'btn-primary' : 'btn-muted'"
        :aria-pressed="filter === option.value"
        @click="filter = option.value"
      >
        {{ option.label }}
      </button>
    </div>
  </section>

  <AsyncState :loading="loading" :error="error" :rows="4" @retry="run">
    <CalendarGrid
      :view="view"
      :days="days"
      :today="today"
      :anchor-month="anchor.getMonth()"
      :events="events"
      :conflict-ids="conflictIds"
      @select="selected = $event"
    />

    <section v-if="conflicts[0]" class="card mt-6 border-danger/40 bg-danger-soft/30" aria-labelledby="conflict-title">
      <div class="flex flex-wrap items-start gap-4">
        <span class="flex size-11 items-center justify-center rounded-2xl bg-danger-soft text-danger">
          <AppIcon name="crisis_alert" :size="22" />
        </span>
        <div class="min-w-0 flex-1 basis-72">
          <span class="chip chip-danger font-extrabold">Cảnh báo xung đột</span>
          <h2 id="conflict-title" class="mt-1.5 text-lg font-extrabold text-ink">
            Phát hiện {{ conflicts.length }} trùng lịch trong khoảng đang xem
          </h2>
          <ul class="mt-1.5 space-y-1 text-xs font-medium text-ink-2">
            <li v-for="pair in conflicts.slice(0, 3)" :key="`${pair[0].id}-${pair[1].id}`">
              <strong class="font-extrabold text-ink">{{ pair[0].title }}</strong> ({{ formatTime(pair[0].start_time) }}, {{ dayLabel(pair[0].start_time) }})
              trùng với <strong class="font-extrabold text-ink">{{ pair[1].title }}</strong> ({{ formatTime(pair[1].start_time) }}).
            </li>
          </ul>
        </div>
        <div class="flex flex-wrap gap-2">
          <RouterLink
            :to="{ path: '/chat', query: { ask: `Tôi bị trùng lịch giữa ${conflicts[0][0].title} và ${conflicts[0][1].title}. Nên sắp xếp thế nào?` } }"
            class="btn btn-primary btn-sm"
          >
            <AppIcon name="auto_awesome" :size="16" />Hỏi AI cách xử lý
          </RouterLink>
          <button type="button" class="btn btn-muted btn-sm" @click="selected = conflicts[0]?.[0] ?? null">Xem buổi học</button>
        </div>
      </div>
    </section>

    <div class="mt-6 grid items-start gap-6 lg:grid-cols-[2fr_1fr]">
      <section class="card" aria-labelledby="upcoming-title">
        <div class="mb-4 flex flex-wrap items-start justify-between gap-2">
          <div>
            <h2 id="upcoming-title" class="text-lg font-extrabold text-ink">Sự kiện sắp tới (7 ngày tới)</h2>
            <p class="text-xs font-medium text-ink-2">Danh sách được sắp xếp theo trình tự thời gian.</p>
          </div>
          <span class="chip py-1 tabular-nums">{{ upcoming.length }} sự kiện gần nhất</span>
        </div>
        <p v-if="!upcoming.length" class="py-6 text-center text-sm font-semibold text-ink-2">Không có sự kiện sắp tới.</p>
        <ul v-else class="space-y-3">
          <li
            v-for="event in upcoming"
            :key="`${event.event_type}-${event.id}`"
            class="flex flex-wrap items-center gap-3 rounded-2xl border-2 border-line bg-muted/40 p-3.5 transition-colors hover:border-primary/40"
          >
            <span class="flex size-12 shrink-0 flex-col items-center justify-center rounded-2xl bg-primary-soft text-primary-strong">
              <span class="text-[0.6875rem] font-extrabold">{{ shortDayLabel(event.start_time) }}</span>
              <span class="text-base leading-none font-extrabold tabular-nums">{{ new Date(event.start_time).getDate() }}</span>
            </span>
            <div class="min-w-0 flex-1 basis-56">
              <p class="flex flex-wrap items-center gap-2 text-xs font-semibold text-ink-2">
                <span class="chip">{{ EVENT_TYPE_LABELS[event.event_type] ?? event.event_type }}</span>
                {{ dayLabel(event.start_time) }}, {{ formatTime(event.start_time) }}
              </p>
              <p class="mt-0.5 text-sm font-extrabold text-ink">{{ event.title }}</p>
              <p v-if="event.course_name || event.location" class="text-xs font-medium text-ink-2">
                {{ [event.course_name, event.location].filter(Boolean).join(' • ') }}
              </p>
            </div>
            <button type="button" class="btn btn-muted btn-sm" @click="selected = event">Chi tiết</button>
          </li>
        </ul>
      </section>

      <div class="space-y-6">
        <section class="card" aria-labelledby="workload-title">
          <div class="mb-3 flex items-center justify-between">
            <h2 id="workload-title" class="text-base font-extrabold text-ink">Tải trọng học tập</h2>
            <span class="flex size-8 items-center justify-center rounded-full bg-primary-soft text-primary">
              <AppIcon name="query_stats" :size="18" />
            </span>
          </div>
          <div class="flex items-center gap-4">
            <ProgressRing :value="(totalHours / WORKLOAD_REFERENCE_HOURS) * 100" :size="80" label="Tải trọng so với 40 giờ một tuần" />
            <div>
              <p class="text-sm font-extrabold text-ink">Mức độ bận rộn: {{ busyLevel }}</p>
              <p class="text-xs font-medium text-ink-2">{{ totalHours.toFixed(1) }} giờ đã xếp lịch / {{ WORKLOAD_REFERENCE_HOURS }} giờ tuần.</p>
            </div>
          </div>
          <ul class="mt-3 space-y-1.5 border-t border-line pt-3 text-xs">
            <li v-for="(hours, type) in workload" :key="type" class="flex items-center gap-2">
              <span class="size-2.5 rounded-full bg-primary" />
              <span class="min-w-0 flex-1 font-medium text-ink-2">{{ EVENT_TYPE_LABELS[type] ?? type }}</span>
              <span class="font-extrabold text-ink tabular-nums">{{ hours.toFixed(1) }} giờ</span>
            </li>
            <li v-if="!totalHours" class="font-medium text-ink-2">Chưa có sự kiện có thời lượng.</li>
          </ul>
        </section>

        <section class="card" aria-labelledby="schedules-title">
          <div class="mb-3 flex items-center justify-between gap-2">
            <div>
              <h2 id="schedules-title" class="text-base font-extrabold text-ink">Lịch học cố định</h2>
              <p class="text-xs font-medium text-ink-2">Các buổi học lặp lại hằng tuần</p>
            </div>
            <RouterLink to="/plans" class="text-xs font-extrabold text-primary hover:underline">Mở kế hoạch AI</RouterLink>
          </div>
          <AsyncState
            :loading="schedules.loading.value"
            :error="schedules.error.value"
            :empty="!schedules.data.value?.length"
            empty-icon="event_repeat"
            empty-title="Chưa có lịch học cố định"
            :rows="2"
            @retry="schedules.run"
          >
            <ul class="space-y-2.5">
              <li v-for="item in schedules.data.value" :key="item.id" class="flex items-center gap-2 rounded-2xl border-2 border-line bg-muted/40 p-3 text-xs">
                <div class="min-w-0 flex-1">
                  <p class="truncate font-extrabold text-ink">{{ courseName(item.course_id) || 'Môn học' }}</p>
                  <p class="font-semibold text-ink-2 tabular-nums">
                    {{ WEEKDAYS[item.day_of_week] }}, {{ item.start_time.slice(0, 5) }} - {{ item.end_time.slice(0, 5) }}
                    <template v-if="item.location"> • {{ item.location }}</template>
                  </p>
                </div>
                <button type="button" class="btn-icon btn-icon-sm" aria-label="Xóa lịch học" @click="deletingSchedule = item">
                  <AppIcon name="delete" :size="16" />
                </button>
              </li>
            </ul>
          </AsyncState>
        </section>
      </div>
    </div>
  </AsyncState>

  <CalendarModals
    :selected="selected"
    :form-open="formOpen"
    :saving="saving"
    :courses="courses"
    @close-selected="selected = null"
    @set-session-status="setSessionStatus"
    @close-form="formOpen = false"
    @save-schedule="saveSchedule"
  />

  <ConfirmDialog
    :open="Boolean(deletingSchedule)"
    title="Xóa lịch học"
    message="Xóa lịch học cố định này cùng các buổi học của nó? Thao tác này không thể hoàn tác."
    :busy="deleteBusy"
    @close="deletingSchedule = null"
    @confirm="confirmDeleteSchedule"
  />
</template>
