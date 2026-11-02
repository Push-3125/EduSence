<script setup lang="ts">
import { computed, onMounted, reactive, ref, watch } from 'vue'

import { apiRequest } from '@/api/client'
import type { Schemas } from '@/api/schema'
import AppIcon from '@/components/common/AppIcon.vue'
import AsyncState from '@/components/common/AsyncState.vue'
import ConfirmDialog from '@/components/common/ConfirmDialog.vue'
import ModalDialog from '@/components/common/ModalDialog.vue'
import PageHeader from '@/components/common/PageHeader.vue'
import { useAsync } from '@/composables/useAsync'
import { useCourses } from '@/composables/useCourses'
import { useToast } from '@/composables/useToast'
import { findConflicts } from '@/utils/calendar'
import { addDays, formatDate, formatTime, shortDayLabel, startOfWeek, toIsoDate } from '@/utils/format'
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
const EVENT_STYLES: Record<string, string> = {
  class_session: 'bg-muted',
  exam: 'bg-primary-tint',
  assignment: 'bg-primary-soft',
  study_plan_item: 'bg-muted-strong',
}

const toast = useToast()
const { courses, courseName, run: loadCourses } = useCourses()

const view = ref<'week' | 'month'>('week')
const anchor = ref(new Date())
const filter = ref('')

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
const title = computed(() =>
  view.value === 'week'
    ? `${formatDate(range.value.start)} - ${formatDate(range.value.end)}`
    : `Tháng ${anchor.value.getMonth() + 1}, ${anchor.value.getFullYear()}`,
)

const { data, loading, error, run } = useAsync(async () => {
  const response = await apiRequest('/api/v1/calendar', 'get', {
    query: {
      from_date: toIsoDate(range.value.start),
      to_date: toIsoDate(range.value.end),
      event_types: filter.value || null,
    },
  })
  return response.data
})

const events = computed(() => data.value?.events ?? [])
const conflicts = computed(() => findConflicts(events.value))
const upcoming = computed(() =>
  events.value
    .filter((event) => new Date(event.start_time).getTime() >= Date.now())
    .sort((a, b) => new Date(a.start_time).getTime() - new Date(b.start_time).getTime())
    .slice(0, 5),
)

function eventsOn(day: Date): CalendarEvent[] {
  const key = toIsoDate(day)
  return events.value.filter((event) => toIsoDate(new Date(event.start_time)) === key)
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
  const today = new Date()
  Object.assign(form, {
    course_id: courses.value[0]?.id ?? '',
    day_of_week: 0,
    start_time: '07:30',
    end_time: '09:30',
    start_date: toIsoDate(today),
    end_date: toIsoDate(addDays(today, 90)),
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

const deletingSchedule = ref<Schemas['ScheduleData'] | null>(null)
const deleteBusy = ref(false)

async function confirmDeleteSchedule(): Promise<void> {
  if (!deletingSchedule.value) return
  deleteBusy.value = true
  try {
    await apiRequest('/api/v1/schedules/{schedule_id}', 'delete', {
      path: { schedule_id: deletingSchedule.value.id },
    })
    toast.success('Đã xóa lịch học.')
    deletingSchedule.value = null
    await Promise.all([run(), schedules.run()])
  } catch (caught) {
    toast.error(caught)
  } finally {
    deleteBusy.value = false
  }
}

onMounted(() => {
  void run()
  void schedules.run()
  void loadCourses()
})
</script>

<template>
  <PageHeader title="Lịch học & Sự kiện" description="Theo dõi lịch giảng đường, thi học kỳ và thời hạn bài tập cá nhân hóa.">
    <template #actions>
      <div class="segmented" role="group" aria-label="Chế độ xem lịch">
        <button type="button" :aria-pressed="view === 'week'" @click="view = 'week'">Tuần</button>
        <button type="button" :aria-pressed="view === 'month'" @click="view = 'month'">Tháng</button>
      </div>
      <button type="button" class="btn btn-primary min-h-12" :disabled="!courses.length" @click="openForm">
        <AppIcon name="add" :size="20" />
        Thêm lịch học
      </button>
    </template>
  </PageHeader>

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
      <div class="grid min-w-[760px] grid-cols-7 gap-2">
        <p v-for="label in WEEKDAYS" :key="label" class="py-1 text-center text-xs font-medium text-ink-2 uppercase">{{ label }}</p>
        <div
          v-for="day in days"
          :key="day.toISOString()"
          class="min-h-28 rounded-field border border-line p-2"
          :class="toIsoDate(day) === toIsoDate(new Date()) ? 'border-primary bg-primary-soft/40' : ''"
        >
          <p class="mb-1.5 text-center text-sm font-semibold" :class="toIsoDate(day) === toIsoDate(new Date()) ? 'text-primary' : ''">{{ day.getDate() }}</p>
          <button
            v-for="event in eventsOn(day)"
            :key="`${event.event_type}-${event.id}`"
            type="button"
            class="mb-1.5 block w-full cursor-pointer rounded-lg p-2 text-left text-xs hover:ring-2 hover:ring-primary"
            :class="EVENT_STYLES[event.event_type] ?? 'bg-muted'"
            @click="selected = event"
          >
            <span class="block font-medium text-primary-strong">{{ EVENT_TYPE_LABELS[event.event_type] ?? event.event_type }}</span>
            <span class="line-clamp-2 block font-semibold text-ink">{{ event.title }}</span>
            <span class="block text-ink-2">{{ formatTime(event.start_time) }}</span>
          </button>
        </div>
      </div>
    </section>

    <section v-if="conflicts.length" class="card mt-6" aria-labelledby="conflict-title">
      <h2 id="conflict-title" class="flex items-center gap-2 text-lg font-semibold text-danger"><AppIcon name="warning" />Phát hiện trùng lịch</h2>
      <ul class="mt-3 space-y-2 text-sm text-ink-2">
        <li v-for="pair in conflicts" :key="`${pair[0].id}-${pair[1].id}`">
          <strong class="font-semibold text-ink">{{ pair[0].title }}</strong> ({{ formatTime(pair[0].start_time) }})
          trùng với <strong class="font-semibold text-ink">{{ pair[1].title }}</strong> ({{ formatTime(pair[1].start_time) }}), ngày {{ formatDate(pair[0].start_time) }}.
        </li>
      </ul>
    </section>

    <div class="mt-6 grid gap-6 lg:grid-cols-2">
      <section class="card" aria-labelledby="upcoming-title">
        <h2 id="upcoming-title" class="text-lg font-semibold">Sự kiện sắp tới</h2>
        <p class="text-sm text-ink-2">Trong khoảng đang xem, sắp xếp theo thời gian.</p>
        <p v-if="!upcoming.length" class="py-6 text-center text-sm text-ink-2">Không có sự kiện sắp tới.</p>
        <ul v-else class="mt-4 space-y-3">
          <li v-for="event in upcoming" :key="`${event.event_type}-${event.id}`" class="flex items-center gap-3 rounded-field bg-muted p-3">
            <span class="flex size-12 shrink-0 flex-col items-center justify-center rounded-lg bg-primary-tint text-primary">
              <span class="text-xs">{{ shortDayLabel(event.start_time) }}</span>
              <span class="leading-none font-bold">{{ new Date(event.start_time).getDate() }}</span>
            </span>
            <div class="min-w-0">
              <span class="chip">{{ EVENT_TYPE_LABELS[event.event_type] ?? event.event_type }}</span>
              <p class="mt-1 truncate text-sm font-semibold">{{ event.title }}</p>
              <p class="text-xs text-ink-2">{{ formatTime(event.start_time) }}<template v-if="event.location"> · {{ event.location }}</template></p>
            </div>
          </li>
        </ul>
      </section>

      <section class="card" aria-labelledby="schedules-title">
        <h2 id="schedules-title" class="text-lg font-semibold">Lịch học cố định</h2>
        <p class="text-sm text-ink-2">Các buổi học lặp lại hằng tuần sinh ra từ đây.</p>
        <div class="mt-4">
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
              <li v-for="item in schedulesData" :key="item.id" class="flex items-center gap-3 rounded-field bg-muted p-3 text-sm">
                <div class="min-w-0 flex-1">
                  <p class="truncate font-semibold">{{ courseName(item.course_id) || 'Môn học' }}</p>
                  <p class="text-xs text-ink-2">
                    {{ WEEKDAYS[item.day_of_week] }}, {{ item.start_time.slice(0, 5) }} - {{ item.end_time.slice(0, 5) }}
                    <template v-if="item.location"> · {{ item.location }}</template>
                  </p>
                </div>
                <button type="button" class="btn-icon" aria-label="Xóa lịch học" @click="deletingSchedule = item"><AppIcon name="delete" :size="18" /></button>
              </li>
            </ul>
          </AsyncState>
        </div>
      </section>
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
