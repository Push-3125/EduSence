<script setup lang="ts">
import type { Schemas } from '@/api/schema'
import AppIcon from '@/components/common/AppIcon.vue'
import CardHeader from '@/components/common/CardHeader.vue'
import { formatDate, formatRelative, formatTime, shortDayLabel } from '@/utils/format'
import { fileKind } from '@/utils/labels'

defineProps<{
  todayEvents: Schemas['CalendarEventResponse'][]
  weekBars: { day: Date; count: number; isToday: boolean; height: number }[]
  weekTotal: number
  today: Date
  subscription: {
    plan_code: string
    plan_name: string
    is_active: boolean
    ends_at?: string | null
  }
  isPro: boolean
  documents: Schemas['DocumentData'][]
}>()

const emit = defineEmits<{
  completeAssignment: [id: string]
}>()

function eventIsDone(event: Schemas['CalendarEventResponse']): boolean {
  return event.status === 'completed'
}
</script>

<template>
  <section class="card mt-6" aria-labelledby="today-title">
    <CardHeader icon="today" title="Kế hoạch hôm nay" subtitle="Các nhiệm vụ học tập theo mốc thời gian" heading-id="today-title">
      <RouterLink to="/calendar" class="btn-icon btn-icon-sm bg-muted-strong" aria-label="Thêm vào lịch">
        <AppIcon name="add" />
      </RouterLink>
    </CardHeader>
    <p v-if="!todayEvents.length" class="py-6 text-center text-sm text-ink-2">Hôm nay chưa có nhiệm vụ.</p>
    <ul v-else class="space-y-2.5">
      <li
        v-for="event in todayEvents"
        :key="`${event.event_type}-${event.id}`"
        class="flex flex-wrap items-center gap-3 rounded-field border border-line bg-muted/50 p-3.5 text-sm"
      >
        <button
          v-if="event.event_type === 'assignment' && !eventIsDone(event)"
          type="button"
          class="size-5 shrink-0 cursor-pointer rounded border-2 border-ink-3 bg-card hover:border-primary"
          :aria-label="`Hoàn thành: ${event.title}`"
          @click="emit('completeAssignment', event.id)"
        />
        <span
          v-else
          class="flex size-5 shrink-0 items-center justify-center rounded"
          :class="eventIsDone(event) ? 'bg-primary text-on-primary' : 'border-2 border-line'"
        >
          <AppIcon v-if="eventIsDone(event)" name="check" :size="14" />
        </span>
        <span class="min-w-0 flex-1 basis-48 font-medium">{{ event.title }}</span>
        <span class="chip bg-card py-1 tabular-nums">
          {{ formatTime(event.start_time) }}<template v-if="event.end_time"> - {{ formatTime(event.end_time) }}</template>
        </span>
      </li>
    </ul>
  </section>

  <div class="mt-6 grid gap-6 md:grid-cols-2">
    <section class="card flex flex-col" aria-labelledby="week-title">
      <div class="flex flex-wrap items-center justify-between gap-2">
        <h2 id="week-title" class="text-lg font-semibold">Thống kê tuần</h2>
        <span class="chip py-1 tabular-nums">Tổng: {{ weekTotal }} sự kiện</span>
      </div>
      <p class="text-xs text-ink-2">Số lịch học, hạn nộp, lịch thi và kế hoạch từ Thứ 2 đến Chủ nhật</p>
      <div class="mt-5 grid h-28 grid-cols-7 items-end gap-2" role="img" :aria-label="`Tổng ${weekTotal} sự kiện trong tuần`">
        <div
          v-for="bar in weekBars"
          :key="bar.day.toISOString()"
          class="rounded-t-md"
          :class="bar.isToday ? 'bg-primary' : bar.count ? 'bg-primary-tint' : 'bg-muted-strong'"
          :style="{ height: `${bar.height}%` }"
        />
      </div>
      <div class="mt-2 grid grid-cols-7 gap-2 text-center text-xs text-ink-2">
        <span v-for="bar in weekBars" :key="bar.day.toISOString()" :class="bar.isToday ? 'font-semibold text-ink' : ''">
          {{ shortDayLabel(bar.day) }}
          <span class="block font-semibold text-primary tabular-nums">{{ bar.count }}</span>
        </span>
      </div>
      <p class="mt-auto flex items-center gap-2 border-t border-line pt-3 text-xs text-ink-2">
        <span class="size-2 rounded-full bg-primary" />
        Hôm nay ({{ shortDayLabel(today) }}): {{ todayEvents.length }} sự kiện
      </p>
    </section>

    <section class="card flex flex-col" aria-labelledby="plan-title">
      <div class="flex items-center gap-3">
        <span class="flex size-10 items-center justify-center rounded-field bg-primary-soft text-primary">
          <AppIcon name="psychology" />
        </span>
        <div class="min-w-0 flex-1">
          <h2 id="plan-title" class="text-lg font-semibold">Gói sử dụng AI</h2>
          <p class="text-xs text-ink-2">Giới hạn truy vấn trợ lý học tập</p>
        </div>
        <span class="chip">{{ subscription.plan_name }}</span>
      </div>
      <p class="mt-4 flex-1 text-sm text-ink-2">
        Số lượt đã dùng hôm nay chưa khả dụng từ API. Khi đạt hạn mức trong ngày, các tính năng AI sẽ thông báo rõ và tự khôi phục vào ngày tiếp theo.
      </p>
      <div class="mt-5 flex flex-wrap items-center justify-between gap-2 border-t border-line pt-3 text-xs">
        <span class="flex items-center gap-1 text-ink-2">
          <AppIcon name="sync" :size="14" />
          {{ subscription.ends_at ? `Hết hạn ${formatDate(subscription.ends_at)}` : 'Không giới hạn thời gian' }}
        </span>
        <RouterLink to="/settings/quota" class="font-semibold text-primary hover:underline">
          {{ isPro ? 'Xem hạn mức' : 'Nâng cấp gói Pro' }}
        </RouterLink>
      </div>
    </section>
  </div>

  <section class="card mt-6" aria-labelledby="continue-title">
    <CardHeader icon="history_edu" title="Tiếp tục học" heading-id="continue-title">
      <span class="text-xs text-ink-2">Cập nhật gần đây</span>
    </CardHeader>
    <p v-if="!documents.length" class="py-6 text-center text-sm text-ink-2">
      Chưa có tài liệu.
      <RouterLink to="/documents" class="font-medium text-primary-strong hover:underline">Tải tài liệu lên</RouterLink>
    </p>
    <div v-else class="grid grid-cols-1 gap-4 md:grid-cols-2">
      <article v-for="doc in documents" :key="doc.id" class="min-w-0 rounded-field border border-line bg-muted/40 p-4">
        <span class="flex size-9 items-center justify-center rounded-field bg-primary-tint text-primary">
          <AppIcon :name="fileKind(doc.file_type).icon" :size="18" />
        </span>
        <p class="mt-2.5 truncate font-semibold">{{ doc.title }}</p>
        <p class="text-xs text-ink-2">
          Cập nhật {{ formatRelative(doc.updated_at) }}<template v-if="doc.page_count"> • {{ doc.page_count }} trang</template>
        </p>
        <RouterLink to="/documents" class="mt-2.5 inline-flex items-center gap-1 text-xs font-semibold text-primary hover:underline">
          Mở tài liệu <AppIcon name="north_east" :size="15" />
        </RouterLink>
      </article>
    </div>
  </section>
</template>
