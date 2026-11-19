<script setup lang="ts">
import { reactive, watch } from 'vue'
import type { Schemas } from '@/api/schema'
import ModalDialog from '@/components/common/ModalDialog.vue'
import { addDays, formatDate, formatTime, toIsoDate } from '@/utils/format'
import { EVENT_TYPE_LABELS } from '@/utils/labels'

type CalendarEvent = Schemas['CalendarEventResponse']

const WEEKDAYS = ['Thứ Hai', 'Thứ Ba', 'Thứ Tư', 'Thứ Năm', 'Thứ Sáu', 'Thứ Bảy', 'Chủ nhật']

const props = defineProps<{
  selected: CalendarEvent | null
  formOpen: boolean
  saving: boolean
  courses: Schemas['CourseData'][]
}>()

const emit = defineEmits<{
  closeSelected: []
  setSessionStatus: [status: string]
  closeForm: []
  saveSchedule: [
    payload: {
      course_id: string
      day_of_week: number
      start_time: string
      end_time: string
      start_date: string
      end_date: string
      location: string | null
    },
  ]
}>()

const form = reactive({
  course_id: '',
  day_of_week: 0,
  start_time: '07:30',
  end_time: '09:30',
  start_date: '',
  end_date: '',
  location: '',
})

watch(
  () => props.formOpen,
  (open) => {
    if (!open) return
    const now = new Date()
    Object.assign(form, {
      course_id: props.courses[0]?.id ?? '',
      day_of_week: 0,
      start_time: '07:30',
      end_time: '09:30',
      start_date: toIsoDate(now),
      end_date: toIsoDate(addDays(now, 90)),
      location: '',
    })
  },
)

function submit(): void {
  emit('saveSchedule', {
    ...form,
    day_of_week: Number(form.day_of_week),
    location: form.location || null,
  })
}
</script>

<template>
  <ModalDialog :open="Boolean(selected)" :title="selected?.title ?? ''" size="sm" @close="emit('closeSelected')">
    <template v-if="selected">
      <div class="flex flex-wrap items-center gap-2">
        <span class="chip">{{ EVENT_TYPE_LABELS[selected.event_type] ?? selected.event_type }}</span>
        <span v-if="selected.status === 'completed'" class="chip chip-success">Đã hoàn thành</span>
        <span v-else-if="selected.status === 'cancelled'" class="chip chip-danger">Đã hủy</span>
        <span v-else-if="selected.status === 'scheduled'" class="chip chip-muted">Đã lên lịch</span>
      </div>
      <dl class="mt-4 space-y-2 text-sm">
        <div class="flex gap-2">
          <dt class="text-ink-2">Thời gian:</dt>
          <dd>
            {{ formatTime(selected.start_time) }}<template v-if="selected.end_time"> - {{ formatTime(selected.end_time) }}</template>,
            {{ formatDate(selected.start_time) }}
          </dd>
        </div>
        <div v-if="selected.course_name" class="flex gap-2">
          <dt class="text-ink-2">Môn học:</dt>
          <dd>{{ selected.course_name }}</dd>
        </div>
        <div v-if="selected.location" class="flex gap-2">
          <dt class="text-ink-2">Địa điểm:</dt>
          <dd>{{ selected.location }}</dd>
        </div>
        <div v-if="selected.description">
          <dt class="text-ink-2">Mô tả:</dt>
          <dd class="whitespace-pre-wrap">{{ selected.description }}</dd>
        </div>
      </dl>
      <div v-if="selected.event_type === 'class_session'" class="mt-5 flex flex-wrap justify-end gap-2.5">
        <button
          v-if="selected.status && selected.status !== 'scheduled'"
          type="button"
          class="btn btn-muted"
          @click="emit('setSessionStatus', 'scheduled')"
        >
          Đặt lại: Chưa học
        </button>
        <button
          v-if="selected.status !== 'cancelled'"
          type="button"
          class="btn btn-muted text-danger"
          @click="emit('setSessionStatus', 'cancelled')"
        >
          Hủy buổi học
        </button>
        <button
          v-if="selected.status !== 'completed'"
          type="button"
          class="btn btn-primary"
          @click="emit('setSessionStatus', 'completed')"
        >
          Đánh dấu đã học
        </button>
      </div>
    </template>
  </ModalDialog>

  <ModalDialog :open="formOpen" title="Thêm lịch học" @close="emit('closeForm')">
    <form class="grid gap-4 sm:grid-cols-2" @submit.prevent="submit">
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
      <div class="flex justify-end gap-2.5 sm:col-span-2">
        <button type="button" class="btn btn-muted" @click="emit('closeForm')">Hủy bỏ</button>
        <button type="submit" class="btn btn-primary" :disabled="saving">{{ saving ? 'Đang lưu...' : 'Lưu lịch học' }}</button>
      </div>
    </form>
  </ModalDialog>
</template>
