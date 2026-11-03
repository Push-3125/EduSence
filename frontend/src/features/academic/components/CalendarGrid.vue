<script setup lang="ts">
import type { Schemas } from '@/api/schema'
import AppIcon from '@/components/common/AppIcon.vue'
import { TIME_SLOTS } from '@/utils/calendar'
import { formatTime, toIsoDate } from '@/utils/format'
import { EVENT_TYPE_LABELS } from '@/utils/labels'

type CalendarEvent = Schemas['CalendarEventResponse']

const WEEKDAYS = ['Thứ Hai', 'Thứ Ba', 'Thứ Tư', 'Thứ Năm', 'Thứ Sáu', 'Thứ Bảy', 'Chủ nhật']
const WEEK_HEADERS = ['Thứ 2', 'Thứ 3', 'Thứ 4', 'Thứ 5', 'Thứ 6', 'Thứ 7', 'Chủ nhật']
const EVENT_STYLES: Record<string, { card: string; chip: string; icon: string }> = {
  class_session: { card: 'border-2 border-line bg-card', chip: 'chip', icon: 'circle' },
  exam: { card: 'border-2 border-primary/40 bg-primary-soft', chip: 'chip bg-primary text-on-primary', icon: 'alarm' },
  assignment: { card: 'border-2 border-warning/40 bg-warning-soft/70', chip: 'chip chip-warning', icon: 'schedule' },
  study_plan_item: { card: 'border-2 border-success/40 bg-success-soft/70', chip: 'chip chip-success', icon: 'auto_awesome' },
}

const props = defineProps<{
  view: 'week' | 'month'
  days: Date[]
  today: string
  anchorMonth: number
  events: CalendarEvent[]
  conflictIds: Set<string>
}>()

const emit = defineEmits<{
  select: [event: CalendarEvent]
}>()

function eventsOn(day: Date): CalendarEvent[] {
  const key = toIsoDate(day)
  return props.events.filter((event) => toIsoDate(new Date(event.start_time)) === key)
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
  return props.conflictIds.has(`${event.event_type}-${event.id}`)
}
</script>

<template>
  <section class="card overflow-x-auto" aria-label="Lịch">
    <div v-if="view === 'week'" class="grid min-w-[880px] grid-cols-[68px_repeat(7,minmax(0,1fr))] gap-2">
      <span class="flex items-center justify-center text-ink-2"><AppIcon name="schedule" /></span>
      <p
        v-for="(day, index) in days"
        :key="day.toISOString()"
        class="rounded-2xl border-2 p-2.5 text-center"
        :class="toIsoDate(day) === today ? 'border-primary bg-primary-soft text-primary-strong' : 'border-line bg-muted'"
        :aria-current="toIsoDate(day) === today ? 'date' : undefined"
      >
        <span class="block text-[11px] font-bold uppercase">
          {{ WEEK_HEADERS[index] }}<template v-if="toIsoDate(day) === today"> (Hôm nay)</template>
        </span>
        <span class="block text-base font-extrabold tabular-nums">{{ day.getDate() }}</span>
      </p>
      <template v-for="slot in TIME_SLOTS" :key="slot.label">
        <p class="pt-2 text-center text-xs font-bold text-ink-2">{{ slot.label }}</p>
        <div
          v-for="day in days"
          :key="`${slot.label}-${day.toISOString()}`"
          class="min-h-24 space-y-1.5 rounded-2xl border border-line/70 bg-muted/40 p-1.5"
        >
          <button
            v-for="event in eventsIn(day, slot.from, slot.to)"
            :key="`${event.event_type}-${event.id}`"
            type="button"
            class="block w-full cursor-pointer rounded-xl p-2 text-left text-xs transition-colors hover:ring-2 hover:ring-primary"
            :class="isConflict(event) ? 'border-2 border-danger/50 bg-danger-soft/80' : styleOf(event).card"
            @click="emit('select', event)"
          >
            <span class="mb-1" :class="isConflict(event) ? 'chip chip-danger' : styleOf(event).chip">
              <AppIcon :name="isConflict(event) ? 'warning' : styleOf(event).icon" :size="12" />
              {{ isConflict(event) ? 'Trùng lịch' : (EVENT_TYPE_LABELS[event.event_type] ?? event.event_type) }}
            </span>
            <span class="line-clamp-2 block font-extrabold text-ink">{{ event.title }}</span>
            <span class="block font-semibold text-ink-2 tabular-nums">
              {{ formatTime(event.start_time) }}<template v-if="event.end_time"> - {{ formatTime(event.end_time) }}</template>
              <template v-if="event.location"> • {{ event.location }}</template>
            </span>
          </button>
        </div>
      </template>
    </div>

    <div v-else class="grid min-w-[740px] grid-cols-7 gap-2">
      <p v-for="label in WEEKDAYS" :key="label" class="py-1 text-center text-xs font-extrabold text-ink-2 uppercase">
        {{ label }}
      </p>
      <div
        v-for="day in days"
        :key="day.toISOString()"
        class="min-h-24 rounded-2xl border-2 p-2"
        :class="[
          toIsoDate(day) === today ? 'border-primary bg-primary-soft/70' : 'border-line bg-muted/50',
          day.getMonth() === anchorMonth ? '' : 'opacity-50',
        ]"
      >
        <p class="mb-1 text-center text-xs font-extrabold tabular-nums" :class="toIsoDate(day) === today ? 'text-primary' : ''">
          {{ day.getDate() }}
        </p>
        <button
          v-for="event in eventsOn(day)"
          :key="`${event.event_type}-${event.id}`"
          type="button"
          class="mb-1 block w-full cursor-pointer truncate rounded-lg border border-line bg-card px-2 py-1 text-left text-xs font-bold hover:ring-2 hover:ring-primary"
          :class="isConflict(event) ? 'border-danger/50 bg-danger-soft text-danger' : ''"
          @click="emit('select', event)"
        >
          {{ formatTime(event.start_time) }} {{ event.title }}
        </button>
      </div>
    </div>
  </section>
</template>
