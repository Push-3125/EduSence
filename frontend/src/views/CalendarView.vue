<script setup lang="ts">
import { computed, onMounted, reactive, ref, watch } from 'vue'

import { apiRequest } from '@/api/client'
import type { Schemas } from '@/api/schema'
import AppIcon from '@/components/common/AppIcon.vue'
import AsyncState from '@/components/common/AsyncState.vue'
import ConfirmDialog from '@/components/common/ConfirmDialog.vue'
import ModalDialog from '@/components/common/ModalDialog.vue'
import ProgressRing from '@/components/common/ProgressRing.vue'
import RowMenu from '@/components/common/RowMenu.vue'
import { useAsync } from '@/composables/useAsync'
import { useConfirmAction } from '@/composables/useConfirmAction'
import { useCourses } from '@/composables/useCourses'
import { useToast } from '@/composables/useToast'
import { TIME_SLOTS, findConflicts, workloadHours } from '@/utils/calendar'
import { addDays, dayLabel, formatDate, formatTime, shortDayLabel, startOfWeek, toIsoDate } from '@/utils/format'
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
const WEEK_HEADERS = ['Thứ 2', 'Thứ 3', 'Thứ 4', 'Thứ 5', 'Thứ 6', 'Thứ 7', 'Chủ nhật']
const WORKLOAD_REFERENCE_HOURS = 40
const EVENT_STYLES: Record<string, { card: string; chip: string; icon: string }> = {
  class_session: { card: 'bg-muted', chip: 'chip', icon: 'circle' },
  exam: { card: 'bg-primary-tint', chip: 'chip !bg-primary !text-on-primary', icon: 'alarm' },
  assignment: { card: 'bg-primary-soft/60', chip: 'chip', icon: 'schedule' },
  study_plan_item: { card: 'bg-primary-soft/60', chip: 'chip !bg-primary !text-on-primary', icon: 'auto_awesome' },
}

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

const eventsByDay = computed(() => {
  const map = new Map<string, CalendarEvent[]>()
  for (const event of events.value) {
    const key = toIsoDate(new Date(event.start_time))
    map.set(key, [...(map.get(key) ?? []), event])
  }
  return map
})

function eventsOn(day: Date): CalendarEvent[] {
  return eventsByDay.value.get(toIsoDate(day)) ?? []
}

function eventsIn(day: Date, from: number, to: number): CalendarEvent[] {
  return eventsOn(day).filter((event) => {
    const hour = new Date(event.start_time).getHours()
    return hour >= from && hour < to
  })
}

function styleOf(event: CalendarEvent) {
  return EVENT_STYLES[event.event_type] ?? { card: 'bg-muted', chip: 'chip', icon: 'event' }
}

function isConflict(event: CalendarEvent): boolean {
  return conflictIds.value.has(`${event.event_type}-${event.id}`)
}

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
const schedulesData = schedules.data
const schedulesLoading = schedules.loading
const schedulesError = schedules.error

const formOpen = ref(false)
const saving = ref(false)
const form = reactive({ course_id: '', day_of_week: 0, start_time: '07:30', end_time: '09:30', start_date: '', end_date: '', location: '' })

function openForm(): void {
  const now = new Date()
  Object.assign(form, {
    course_id: courses.value[0]?.id ?? '',
    day_of_week: 0,
    start_time: '07:30',
    end_time: '09:30',
    start_date: toIsoDate(now),
    end_date: toIsoDate(addDays(now, 90)),
    location: '',
  })
  formOpen.value = true
}

async function saveSchedule(): Promise<void> {
  saving.value = true
  try {
    await apiRequest('/api/v1/schedules', 'post', {
      body: { ...form, day_of_week: Number(form.day_of_week), location: form.location || null },
    })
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
  <header class="mb-6 flex flex-wrap items-end justify-between gap-4">
    <div class="min-w-0 max-w-2xl">
      <p class="mb-1 flex flex-wrap items-center gap-2 text-xs text-ink-2">
        <span class="chip font-semibold uppercase">{{ courses.length }} môn học</span>
        <span class="size-1.5 rounded-full bg-primary" />Tổng hợp từ lịch học, bài tập, lịch thi và kế hoạch
      </p>
      <h1 class="text-3xl font-bold">Lịch học & Sự kiện</h1>
      <p class="mt-1 text-ink-2">Theo dõi lịch giảng đường, thi học kỳ và thời hạn bài tập cá nhân hóa.</p>
    </div>
    <div class="flex flex-wrap items-center gap-3">
      <div class="segmented" role="group" aria-label="Chế độ xem lịch">
        <button type="button" :aria-pressed="view === 'week'" @click="view = 'week'">Tuần</button>
        <button type="button" :aria-pressed="view === 'month'" @click="view = 'month'">Tháng</button>
      </div>
      <RowMenu label="Thêm vào lịch" icon="add" text="Thêm">
        <button type="button" :disabled="!courses.length" @click="openForm"><AppIcon name="event_repeat" :size="18" />Lịch học cố định</button>
        <RouterLink to="/assignments"><AppIcon name="assignment" :size="18" />Bài tập</RouterLink>
        <RouterLink to="/exams"><AppIcon name="event_available" :size="18" />Lịch thi</RouterLink>
      </RowMenu>
    </div>
  </header>

  <section class="card mb-6 flex flex-wrap items-center gap-3 !py-4" aria-label="Điều hướng lịch">
    <div class="flex rounded-full bg-muted">
      <button type="button" class="btn-icon" :aria-label="view === 'week' ? 'Tuần trước' : 'Tháng trước'" @click="move(-1)"><AppIcon name="chevron_left" /></button>
      <button type="button" class="btn-icon" :aria-label="view === 'week' ? 'Tuần sau' : 'Tháng sau'" @click="move(1)"><AppIcon name="chevron_right" /></button>
    </div>
    <h2 class="text-lg font-semibold" aria-live="polite">{{ title }}</h2>
    <button type="button" class="btn btn-muted !min-h-9" @click="anchor = new Date()">Hôm nay</button>
    <div class="ml-auto flex flex-wrap gap-1.5" role="group" aria-label="Lọc loại sự kiện">
      <button
        v-for="option in FILTERS"
        :key="option.value"
        type="button"
        class="btn !min-h-8 !px-3 !text-xs"
        :class="filter === option.value ? 'btn-primary !shadow-none' : 'btn-muted'"
        :aria-pressed="filter === option.value"
        @click="filter = option.value"
      >
        {{ option.label }}
      </button>
    </div>
  </section>

  <AsyncState :loading="loading" :error="error" :rows="4" @retry="run">
    <section class="card overflow-x-auto" aria-label="Lịch">
      <div v-if="view === 'week'" class="grid min-w-[900px] grid-cols-[72px_repeat(7,minmax(0,1fr))] gap-2">
        <span class="flex items-center justify-center text-ink-2"><AppIcon name="schedule" /></span>
        <p
          v-for="(day, index) in days"
          :key="day.toISOString()"
          class="rounded-field p-2 text-center"
          :class="toIsoDate(day) === today ? 'bg-primary-tint text-primary' : 'bg-muted'"
          :aria-current="toIsoDate(day) === today ? 'date' : undefined"
        >
          <span class="block text-xs uppercase">{{ WEEK_HEADERS[index] }}<template v-if="toIsoDate(day) === today"> (Hôm nay)</template></span>
          <span class="block text-lg font-semibold">{{ day.getDate() }}</span>
        </p>
        <template v-for="slot in TIME_SLOTS" :key="slot.label">
          <p class="pt-2 text-center text-xs text-ink-2">{{ slot.label }}</p>
          <div v-for="day in days" :key="`${slot.label}-${day.toISOString()}`" class="min-h-24 space-y-1.5 rounded-field bg-muted/40 p-1">
            <button
              v-for="event in eventsIn(day, slot.from, slot.to)"
              :key="`${event.event_type}-${event.id}`"
              type="button"
              class="block w-full cursor-pointer rounded-lg p-2 text-left text-xs hover:ring-2 hover:ring-primary"
              :class="isConflict(event) ? 'bg-danger-soft/70' : styleOf(event).card"
              @click="selected = event"
            >
              <span class="mb-1" :class="isConflict(event) ? 'chip !bg-danger !text-card' : styleOf(event).chip">
                <AppIcon :name="isConflict(event) ? 'warning' : styleOf(event).icon" :size="12" />
                {{ isConflict(event) ? 'Trùng lịch' : (EVENT_TYPE_LABELS[event.event_type] ?? event.event_type) }}
              </span>
              <span class="line-clamp-3 block font-semibold text-ink">{{ event.title }}</span>
              <span class="block text-ink-2">
                {{ formatTime(event.start_time) }}<template v-if="event.end_time"> - {{ formatTime(event.end_time) }}</template>
                <template v-if="event.location"> • {{ event.location }}</template>
              </span>
            </button>
          </div>
        </template>
      </div>

      <div v-else class="grid min-w-[760px] grid-cols-7 gap-2">
        <p v-for="label in WEEKDAYS" :key="label" class="py-1 text-center text-xs font-medium text-ink-2 uppercase">{{ label }}</p>
        <div
          v-for="day in days"
          :key="day.toISOString()"
          class="min-h-28 rounded-field p-2"
          :class="[toIsoDate(day) === today ? 'bg-primary-tint' : 'bg-muted/60', day.getMonth() === anchor.getMonth() ? '' : 'opacity-50']"
        >
          <p class="mb-1.5 text-center text-sm font-semibold" :class="toIsoDate(day) === today ? 'text-primary' : ''">{{ day.getDate() }}</p>
          <button
            v-for="event in eventsOn(day)"
            :key="`${event.event_type}-${event.id}`"
            type="button"
            class="mb-1 block w-full cursor-pointer truncate rounded-md bg-card px-2 py-1 text-left text-xs hover:ring-2 hover:ring-primary"
            :class="isConflict(event) ? '!bg-danger-soft text-danger' : ''"
            @click="selected = event"
          >
            {{ formatTime(event.start_time) }} {{ event.title }}
          </button>
        </div>
      </div>
    </section>

    <section v-if="conflicts[0]" class="card mt-8 ring-1 ring-danger-soft" aria-labelledby="conflict-title">
      <div class="flex flex-wrap items-start gap-4">
        <span class="flex size-12 items-center justify-center rounded-field bg-danger-soft text-danger"><AppIcon name="crisis_alert" /></span>
        <div class="min-w-0 flex-1 basis-72">
          <span class="chip !bg-danger font-semibold !text-card">Cảnh báo xung đột</span>
          <h2 id="conflict-title" class="mt-2 text-xl font-semibold">Phát hiện {{ conflicts.length }} trùng lịch trong khoảng đang xem</h2>
          <ul class="mt-1 space-y-1 text-sm text-ink-2">
            <li v-for="pair in conflicts.slice(0, 3)" :key="`${pair[0].id}-${pair[1].id}`">
              <strong class="font-semibold text-ink">{{ pair[0].title }}</strong> ({{ formatTime(pair[0].start_time) }}, {{ dayLabel(pair[0].start_time) }})
              trùng với <strong class="font-semibold text-ink">{{ pair[1].title }}</strong> ({{ formatTime(pair[1].start_time) }}).
            </li>
          </ul>
        </div>
        <div class="flex flex-col gap-2">
          <RouterLink :to="{ path: '/chat', query: { ask: `Tôi bị trùng lịch giữa ${conflicts[0][0].title} và ${conflicts[0][1].title}. Nên sắp xếp thế nào?` } }" class="btn btn-primary"><AppIcon name="auto_awesome" :size="18" />Hỏi AI cách xử lý</RouterLink>
          <button type="button" class="btn btn-muted" @click="selected = conflicts[0]?.[0] ?? null">Xem buổi học</button>
        </div>
      </div>
    </section>

    <div class="mt-8 grid items-start gap-8 lg:grid-cols-[2fr_1fr]">
      <section class="card" aria-labelledby="upcoming-title">
        <div class="mb-4 flex flex-wrap items-start justify-between gap-2">
          <div>
            <h2 id="upcoming-title" class="text-xl font-semibold">Sự kiện sắp tới (7 ngày tới)</h2>
            <p class="text-sm text-ink-2">Danh sách được sắp xếp theo trình tự thời gian.</p>
          </div>
          <span class="chip py-1">{{ upcoming.length }} sự kiện gần nhất</span>
        </div>
        <p v-if="!upcoming.length" class="py-6 text-center text-sm text-ink-2">Không có sự kiện sắp tới.</p>
        <ul v-else class="space-y-3">
          <li v-for="event in upcoming" :key="`${event.event_type}-${event.id}`" class="flex flex-wrap items-center gap-4 rounded-field bg-muted p-4">
            <span class="flex size-12 shrink-0 flex-col items-center justify-center rounded-lg bg-primary-tint text-primary">
              <span class="text-xs">{{ shortDayLabel(event.start_time) }}</span>
              <span class="text-lg leading-none font-bold">{{ new Date(event.start_time).getDate() }}</span>
            </span>
            <div class="min-w-0 flex-1 basis-56">
              <p class="flex flex-wrap items-center gap-2 text-xs text-ink-2">
                <span class="chip">{{ EVENT_TYPE_LABELS[event.event_type] ?? event.event_type }}</span>
                {{ dayLabel(event.start_time) }}, {{ formatTime(event.start_time) }}
              </p>
              <p class="mt-1 font-semibold">{{ event.title }}</p>
              <p v-if="event.course_name || event.location" class="text-sm text-ink-2">{{ [event.course_name, event.location].filter(Boolean).join(' • ') }}</p>
            </div>
            <button type="button" class="btn btn-muted !min-h-9" @click="selected = event">Chi tiết</button>
          </li>
        </ul>
      </section>

      <div class="space-y-8">
        <section class="card" aria-labelledby="workload-title">
          <div class="mb-4 flex items-center justify-between">
            <h2 id="workload-title" class="text-xl font-semibold">Tải trọng học tập</h2>
            <AppIcon name="query_stats" class="text-primary" />
          </div>
          <div class="flex items-center gap-4">
            <ProgressRing :value="(totalHours / WORKLOAD_REFERENCE_HOURS) * 100" :size="88" label="Tải trọng so với 40 giờ một tuần" />
            <div>
              <p class="font-semibold">Mức độ bận rộn: {{ busyLevel }}</p>
              <p class="text-xs text-ink-2">{{ totalHours.toFixed(1) }} giờ đã xếp lịch, so với mốc {{ WORKLOAD_REFERENCE_HOURS }} giờ/tuần.</p>
            </div>
          </div>
          <ul class="mt-4 space-y-2 border-t border-line pt-4 text-sm">
            <li v-for="(hours, type) in workload" :key="type" class="flex items-center gap-2">
              <span class="size-2 rounded-full bg-primary" />
              <span class="min-w-0 flex-1 text-ink-2">{{ EVENT_TYPE_LABELS[type] ?? type }}</span>
              <span class="font-semibold">{{ hours.toFixed(1) }} giờ</span>
            </li>
            <li v-if="!totalHours" class="text-ink-2">Chưa có sự kiện có thời lượng.</li>
          </ul>
        </section>

        <section class="rounded-card bg-primary-soft p-6" aria-labelledby="ai-title">
          <div class="flex items-center gap-3">
            <span class="flex size-10 items-center justify-center rounded-full bg-primary text-on-primary"><AppIcon name="psychology" /></span>
            <div>
              <h2 id="ai-title" class="font-semibold">Tối ưu hóa lịch học AI</h2>
              <p class="text-xs text-ink-2">Khuyến nghị cá nhân hóa</p>
            </div>
          </div>
          <p class="mt-3 text-sm text-ink-2">Để AI xếp thời gian ôn tập dựa trên hạn nộp bài tập và lịch thi sắp tới của bạn.</p>
          <RouterLink to="/plans" class="btn mt-4 w-full bg-card text-primary-strong">Mở kế hoạch học tập</RouterLink>
        </section>

        <section class="card" aria-labelledby="schedules-title">
          <h2 id="schedules-title" class="font-semibold">Lịch học cố định</h2>
          <p class="mb-3 text-xs text-ink-2">Các buổi học lặp lại hằng tuần sinh ra từ đây.</p>
          <AsyncState
            :loading="schedulesLoading"
            :error="schedulesError"
            :empty="!schedulesData?.length"
            empty-icon="event_repeat"
            empty-title="Chưa có lịch học cố định"
            :rows="2"
            @retry="schedules.run"
          >
            <ul class="space-y-2">
              <li v-for="item in schedulesData" :key="item.id" class="flex items-center gap-2 rounded-field bg-muted p-3 text-sm">
                <div class="min-w-0 flex-1">
                  <p class="truncate font-semibold">{{ courseName(item.course_id) || 'Môn học' }}</p>
                  <p class="text-xs text-ink-2">
                    {{ WEEKDAYS[item.day_of_week] }}, {{ item.start_time.slice(0, 5) }} - {{ item.end_time.slice(0, 5) }}
                    <template v-if="item.location"> • {{ item.location }}</template>
                  </p>
                </div>
                <button type="button" class="btn-icon !size-8" aria-label="Xóa lịch học" @click="deletingSchedule = item"><AppIcon name="delete" :size="18" /></button>
              </li>
            </ul>
          </AsyncState>
        </section>
      </div>
    </div>
  </AsyncState>

  <ModalDialog :open="Boolean(selected)" :title="selected?.title ?? ''" @close="selected = null">
    <template v-if="selected">
      <span class="chip">{{ EVENT_TYPE_LABELS[selected.event_type] ?? selected.event_type }}</span>
      <dl class="mt-4 space-y-2 text-sm">
        <div class="flex gap-2"><dt class="text-ink-2">Thời gian:</dt><dd>{{ formatTime(selected.start_time) }}<template v-if="selected.end_time"> - {{ formatTime(selected.end_time) }}</template>, {{ formatDate(selected.start_time) }}</dd></div>
        <div v-if="selected.course_name" class="flex gap-2"><dt class="text-ink-2">Môn học:</dt><dd>{{ selected.course_name }}</dd></div>
        <div v-if="selected.location" class="flex gap-2"><dt class="text-ink-2">Địa điểm:</dt><dd>{{ selected.location }}</dd></div>
        <div v-if="selected.description"><dt class="text-ink-2">Mô tả:</dt><dd class="whitespace-pre-wrap">{{ selected.description }}</dd></div>
      </dl>
      <div v-if="selected.event_type === 'class_session'" class="mt-5 flex flex-wrap justify-end gap-3">
        <button type="button" class="btn btn-muted" @click="setSessionStatus('cancelled')">Hủy buổi học</button>
        <button type="button" class="btn btn-primary" @click="setSessionStatus('completed')">Đánh dấu đã học</button>
      </div>
    </template>
  </ModalDialog>

  <ModalDialog :open="formOpen" title="Thêm lịch học" @close="formOpen = false">
    <form class="grid gap-4 sm:grid-cols-2" @submit.prevent="saveSchedule">
      <div class="sm:col-span-2">
        <label class="field-label" for="schedule-course">Môn học</label>
        <select id="schedule-course" v-model="form.course_id" class="field-input" required>
          <option v-for="course in courses" :key="course.id" :value="course.id">{{ course.name }}</option>
        </select>
      </div>
      <div class="sm:col-span-2">
        <label class="field-label" for="schedule-day">Thứ trong tuần</label>
        <select id="schedule-day" v-model="form.day_of_week" class="field-input">
          <option v-for="(label, index) in WEEKDAYS" :key="label" :value="index">{{ label }}</option>
        </select>
      </div>
      <div>
        <label class="field-label" for="schedule-start">Giờ bắt đầu</label>
        <input id="schedule-start" v-model="form.start_time" class="field-input" type="time" required />
      </div>
      <div>
        <label class="field-label" for="schedule-end">Giờ kết thúc</label>
        <input id="schedule-end" v-model="form.end_time" class="field-input" type="time" required />
      </div>
      <div>
        <label class="field-label" for="schedule-from">Từ ngày</label>
        <input id="schedule-from" v-model="form.start_date" class="field-input" type="date" required />
      </div>
      <div>
        <label class="field-label" for="schedule-to">Đến ngày</label>
        <input id="schedule-to" v-model="form.end_date" class="field-input" type="date" required />
      </div>
      <div class="sm:col-span-2">
        <label class="field-label" for="schedule-location">Phòng học</label>
        <input id="schedule-location" v-model="form.location" class="field-input" placeholder="Phòng B402" />
      </div>
      <div class="flex justify-end gap-3 sm:col-span-2">
        <button type="button" class="btn btn-muted" @click="formOpen = false">Hủy bỏ</button>
        <button type="submit" class="btn btn-primary" :disabled="saving">{{ saving ? 'Đang lưu...' : 'Lưu lịch học' }}</button>
      </div>
    </form>
  </ModalDialog>

  <ConfirmDialog
    :open="Boolean(deletingSchedule)"
    title="Xóa lịch học"
    message="Xóa lịch học cố định này cùng các buổi học của nó? Thao tác này không thể hoàn tác."
    :busy="deleteBusy"
    @close="deletingSchedule = null"
    @confirm="confirmDeleteSchedule"
  />
</template>
