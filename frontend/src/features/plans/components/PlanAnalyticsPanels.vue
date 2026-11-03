<script setup lang="ts">
import type { Schemas } from '@/api/schema'
import AppIcon from '@/components/common/AppIcon.vue'
import ProgressBar from '@/components/common/ProgressBar.vue'
import ProgressRing from '@/components/common/ProgressRing.vue'
import { addDays, formatDate, toIsoDate } from '@/utils/format'
import { itemHours } from '@/utils/plans'

type PlanItem = Schemas['StudyPlanItemDTO']

defineProps<{
  weekLoad: { name: string; value: number; share: number }[]
  weekHours: number
  completion: number
  activeItems: PlanItem[]
  description?: string | null
  streak: number
  upcomingWeeks: { start: Date; items: PlanItem[]; number: number }[]
}>()

const emit = defineEmits<{
  selectWeek: [weekKey: string]
}>()

function courseCount(list: PlanItem[]): number {
  return new Set(list.map((item) => item.course_id).filter(Boolean)).size
}

function hoursOf(list: PlanItem[]): number {
  return list.reduce((total, item) => total + itemHours(item), 0)
}
</script>

<template>
  <div class="mt-6 grid gap-5 md:grid-cols-3">
    <section class="card" aria-labelledby="load-title">
      <div class="mb-3 flex items-center justify-between">
        <h2 id="load-title" class="text-base font-semibold">Tải trọng tuần này</h2>
        <AppIcon name="donut_large" class="text-ink-2" />
      </div>
      <div class="flex justify-center">
        <ProgressRing :value="weekLoad[0]?.share ?? 0" :size="136" :label="`Tổng ${weekHours.toFixed(1)} giờ, môn nhiều nhất chiếm`">
          <span class="text-xl font-bold tabular-nums">{{ weekHours.toFixed(1) }}h</span>
          <span class="text-xs font-normal text-ink-2">Tổng thời lượng</span>
        </ProgressRing>
      </div>
      <ul class="mt-3 space-y-1.5 text-xs">
        <li v-for="(load, index) in weekLoad" :key="load.name" class="flex items-center gap-2">
          <span
            class="size-2 shrink-0 rounded-full"
            :class="index === 0 ? 'bg-primary' : index === 1 ? 'bg-primary-tint' : 'bg-muted-strong'"
          />
          <span class="min-w-0 flex-1 truncate text-ink-2">{{ load.name }}</span>
          <span class="font-semibold whitespace-nowrap tabular-nums">{{ load.value.toFixed(1) }}h ({{ load.share }}%)</span>
        </li>
      </ul>
    </section>

    <section class="card" aria-labelledby="feasible-title">
      <div class="mb-3 flex flex-wrap items-center justify-between gap-2">
        <h2 id="feasible-title" class="text-base font-semibold">Độ khả thi học tập</h2>
        <span class="text-xs font-semibold text-primary tabular-nums">Hoàn thành {{ Math.round(completion) }}%</span>
      </div>
      <p class="text-xs text-ink-2">
        Trung bình <strong class="font-semibold text-ink tabular-nums">{{ (weekHours / 7).toFixed(1) }} giờ/ngày</strong> trong tuần đang xem.
      </p>
      <div class="mt-3 mb-1.5 flex justify-between text-xs text-ink-2 tabular-nums">
        <span>Nhiệm vụ đã hoàn thành</span>
        <span>{{ activeItems.filter((item) => item.status === 'completed').length }} / {{ activeItems.length }}</span>
      </div>
      <ProgressBar :value="completion" label="Nhiệm vụ đã hoàn thành" />
      <p class="mt-3 flex gap-2 rounded-field bg-primary-soft/60 p-3 text-xs text-ink-2">
        <AppIcon name="lightbulb" :size="16" class="text-primary" />
        {{ description || 'Hoàn thành nhiệm vụ đúng lịch giúp AI đề xuất kế hoạch sát thực tế hơn.' }}
      </p>
    </section>

    <section class="card flex flex-col" aria-labelledby="streak-title">
      <div class="mb-3 flex items-center justify-between">
        <h2 id="streak-title" class="text-base font-semibold">Chuỗi tập trung</h2>
        <AppIcon name="local_fire_department" class="text-primary" />
      </div>
      <div class="flex flex-1 items-center justify-center rounded-field bg-primary-soft/60 py-6">
        <span class="text-4xl font-bold text-primary tabular-nums">{{ streak }}</span>
      </div>
      <p class="mt-3 text-sm font-semibold tabular-nums">{{ streak }} ngày liên tiếp</p>
      <p class="text-xs text-ink-2">
        {{
          streak
            ? 'Bạn đang hoàn thành nhiệm vụ liên tiếp theo kế hoạch. Hãy tiếp tục phát huy.'
            : 'Hoàn thành một nhiệm vụ hôm nay để bắt đầu chuỗi tập trung.'
        }}
      </p>
    </section>
  </div>

  <section v-if="upcomingWeeks.length" class="mt-8" aria-labelledby="weeks-title">
    <h2 id="weeks-title" class="text-lg font-semibold">Các tuần sắp tới</h2>
    <p class="mb-3 text-xs text-ink-2">Lộ trình các tuần tiếp theo trong kế hoạch của bạn.</p>
    <ul class="space-y-2.5">
      <li v-for="week in upcomingWeeks" :key="week.start.toISOString()" class="card flex flex-wrap items-center gap-3.5">
        <span class="flex size-11 flex-col items-center justify-center rounded-field bg-muted text-center">
          <span class="text-[0.6875rem] text-ink-2 uppercase">Tuần</span>
          <span class="leading-none font-bold tabular-nums">{{ week.number }}</span>
        </span>
        <div class="min-w-0 flex-1 basis-64">
          <p class="text-sm font-semibold">
            {{ formatDate(week.start).slice(0, 5) }} - {{ formatDate(addDays(week.start, 6)).slice(0, 5) }}: {{ week.items[0]?.title }}
          </p>
          <p class="mt-0.5 flex flex-wrap gap-x-3 text-xs text-ink-2 tabular-nums">
            <span class="flex items-center gap-1"><AppIcon name="menu_book" :size="13" />{{ courseCount(week.items) }} môn học</span>
            <span class="flex items-center gap-1"><AppIcon name="assignment" :size="13" />{{ week.items.length }} nhiệm vụ</span>
            <span class="flex items-center gap-1"><AppIcon name="schedule" :size="13" />Dự kiến {{ hoursOf(week.items).toFixed(1) }} giờ tự học</span>
          </p>
        </div>
        <button
          type="button"
          class="inline-flex cursor-pointer items-center gap-1 text-xs font-semibold text-primary hover:underline"
          @click="emit('selectWeek', toIsoDate(week.start))"
        >
          Xem chi tiết tuần <AppIcon name="arrow_forward" :size="16" />
        </button>
      </li>
    </ul>
  </section>
</template>
