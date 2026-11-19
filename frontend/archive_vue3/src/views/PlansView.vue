<script setup lang="ts">
import { computed, onMounted, ref, watch } from 'vue'

import { apiRequest } from '@/api/client'
import type { Schemas } from '@/api/schema'
import AppIcon from '@/components/common/AppIcon.vue'
import AsyncState from '@/components/common/AsyncState.vue'
import ConfirmDialog from '@/components/common/ConfirmDialog.vue'
import { useAsync } from '@/composables/useAsync'
import { useConfirmAction } from '@/composables/useConfirmAction'
import { useCourses } from '@/composables/useCourses'
import { useToast } from '@/composables/useToast'
import PlanAnalyticsPanels from '@/features/plans/components/PlanAnalyticsPanels.vue'
import PlanCreateModal from '@/features/plans/components/PlanCreateModal.vue'
import { addDays, dayLabel, formatDate, formatTime, shortDayLabel, startOfWeek, toIsoDate } from '@/utils/format'
import { PLAN_ITEM_STATUS_LABELS } from '@/utils/labels'
import { completionStreak, groupByWeek, itemHours } from '@/utils/plans'
import PlanItemRow from './plans/PlanItemRow.vue'

type PlanItem = Schemas['StudyPlanItemDTO']

const toast = useToast()
const { courseName, run: loadCourses } = useCourses()

const { data: plans, loading, error, run } = useAsync(async () => {
  const response = await apiRequest('/api/v1/study-plans', 'get', { query: { limit: 100 } })
  return response.data
})

const selectedId = ref('')
const groupBy = ref<'time' | 'course'>('time')
const currentWeekKey = toIsoDate(startOfWeek(new Date()))
const weekKey = ref(currentWeekKey)
const todayKey = toIsoDate(new Date())

const detail = useAsync(async () => {
  if (!selectedId.value) return null
  const response = await apiRequest('/api/v1/study-plans/{id}', 'get', { path: { id: selectedId.value } })
  return response.data
})
const plan = detail.data

watch(plans, (list) => {
  if (list?.length && !list.some((item) => item.id === selectedId.value)) selectedId.value = list[0]?.id ?? ''
  if (!list?.length) selectedId.value = ''
})
watch(selectedId, () => void detail.run())

const items = computed(() =>
  [...(plan.value?.items ?? [])].sort(
    (a, b) => new Date(a.scheduled_start).getTime() - new Date(b.scheduled_start).getTime(),
  ),
)
const pendingItems = computed(() => items.value.filter((item) => item.status === 'pending'))
const activeItems = computed(() => items.value.filter((item) => item.status !== 'dismissed'))
const completion = computed(() => {
  if (!activeItems.value.length) return 0
  return (activeItems.value.filter((item) => item.status === 'completed').length / activeItems.value.length) * 100
})
const weeks = computed(() => groupByWeek(activeItems.value))

watch(weeks, (list) => {
  if (!list.length) return
  if (list.some((week) => toIsoDate(week.start) === weekKey.value)) return
  const fallback = list.find((week) => toIsoDate(week.start) === currentWeekKey) ?? list[0]
  if (fallback) weekKey.value = toIsoDate(fallback.start)
})

const viewedWeek = computed(() => weeks.value.find((week) => toIsoDate(week.start) === weekKey.value))
const weekItems = computed(() => viewedWeek.value?.items ?? [])
const weekTitle = computed(() => {
  const start = viewedWeek.value?.start ?? startOfWeek(new Date())
  const range = `${formatDate(start).slice(0, 5)} - ${formatDate(addDays(start, 6))}`
  return `${toIsoDate(start) === currentWeekKey ? 'Tuần này' : 'Tuần'} (${range})`
})
const dayCards = computed(() => {
  const map = new Map<string, { key: string; date: Date; items: PlanItem[] }>()
  for (const item of weekItems.value) {
    const date = new Date(item.scheduled_start)
    const key = toIsoDate(date)
    if (!map.has(key)) map.set(key, { key, date, items: [] })
    map.get(key)?.items.push(item)
  }
  return [...map.values()]
})
const fullDayCards = computed(() => dayCards.value.filter((day) => day.key <= todayKey))
const futureDayCards = computed(() => dayCards.value.filter((day) => day.key > todayKey))
const courseGroups = computed(() => {
  const map = new Map<string, { key: string; title: string; items: PlanItem[] }>()
  for (const item of items.value) {
    const key = item.course_id ?? 'none'
    if (!map.has(key)) map.set(key, { key, title: courseName(item.course_id) || 'Không gắn môn học', items: [] })
    map.get(key)?.items.push(item)
  }
  return [...map.values()]
})
const upcomingWeeks = computed(() =>
  weeks.value
    .map((week, index) => ({ ...week, number: index + 1 }))
    .filter((week) => toIsoDate(week.start) > weekKey.value)
    .slice(0, 4),
)
const weekHours = computed(() => weekItems.value.reduce((total, item) => total + itemHours(item), 0))
const weekLoad = computed(() => {
  const hours = new Map<string, number>()
  for (const item of weekItems.value) {
    const name = courseName(item.course_id) || 'Không gắn môn học'
    hours.set(name, (hours.get(name) ?? 0) + itemHours(item))
  }
  return [...hours.entries()]
    .map(([name, value]) => ({ name, value, share: weekHours.value ? Math.round((value / weekHours.value) * 100) : 0 }))
    .sort((a, b) => b.value - a.value)
    .slice(0, 3)
})
const streak = computed(() => completionStreak(items.value))
const canReturnToCurrentWeek = computed(
  () => weekKey.value !== currentWeekKey && weeks.value.some((week) => toIsoDate(week.start) === currentWeekKey),
)

function hoursOf(list: PlanItem[]): number {
  return list.reduce((total, item) => total + itemHours(item), 0)
}

function durationText(item: PlanItem): string {
  const hours = itemHours(item)
  if (!hours) return formatTime(item.scheduled_start)
  return hours >= 1 ? `${hours.toFixed(1)} giờ` : `${Math.round(hours * 60)} phút`
}

function doneInDay(list: PlanItem[]): boolean {
  return list.length > 0 && list.every((item) => item.status === 'completed')
}

function askAi(item: PlanItem) {
  return { path: '/chat', query: { ...(item.course_id ? { course: item.course_id } : {}), ask: `Gợi ý cách thực hiện nhiệm vụ: ${item.title}` } }
}

async function itemAction(item: PlanItem, action: 'accept' | 'dismiss' | 'complete'): Promise<void> {
  const path = { plan_id: item.study_plan_id, item_id: item.id }
  try {
    if (action === 'accept') await apiRequest('/api/v1/study-plans/{plan_id}/items/{item_id}/accept', 'post', { path })
    if (action === 'dismiss') await apiRequest('/api/v1/study-plans/{plan_id}/items/{item_id}/dismiss', 'post', { path })
    if (action === 'complete') await apiRequest('/api/v1/study-plans/{plan_id}/items/{item_id}/complete', 'post', { path })
    await detail.run()
  } catch (caught) {
    toast.error(caught)
  }
}

async function reopen(item: PlanItem): Promise<void> {
  try {
    await apiRequest('/api/v1/study-plans/{id}/items/{item_id}', 'patch', {
      path: { id: item.study_plan_id, item_id: item.id },
      body: { status: 'in_progress' },
    })
    await detail.run()
  } catch (caught) {
    toast.error(caught)
  }
}

async function bulk(action: 'accept' | 'dismiss'): Promise<void> {
  if (!selectedId.value) return
  try {
    const { data } = await apiRequest('/api/v1/study-plans/{plan_id}/items/bulk', 'post', {
      path: { plan_id: selectedId.value },
      body: { action, item_ids: pendingItems.value.map((item) => item.id) },
    })
    toast.success(`Đã cập nhật ${data.updated_count} mục.`)
    await detail.run()
  } catch (caught) {
    toast.error(caught)
  }
}

const formMode = ref<'ai' | 'manual' | null>(null)
const saving = ref(false)

async function savePlan(form: { name: string; start_date: string; end_date: string; notes: string }): Promise<void> {
  saving.value = true
  try {
    const response =
      formMode.value === 'ai'
        ? await apiRequest('/api/v1/study-plans/generate', 'post', {
            body: {
              name: form.name || null,
              start_date: form.start_date,
              end_date: form.end_date,
              target_goals: form.notes || null,
            },
          })
        : await apiRequest('/api/v1/study-plans', 'post', {
            body: {
              name: form.name,
              start_date: form.start_date,
              end_date: form.end_date,
              description: form.notes || null,
            },
          })
    toast.success('Đã tạo kế hoạch.')
    formMode.value = null
    await run()
    selectedId.value = response.data.id
  } catch (caught) {
    toast.error(caught)
  } finally {
    saving.value = false
  }
}

const { target: deleting, busy: deleteBusy, confirm: confirmDelete } = useConfirmAction<Schemas['StudyPlanDTO']>({
  action: (target) => apiRequest('/api/v1/study-plans/{id}', 'delete', { path: { id: target.id } }),
  after: run,
  successMessage: 'Đã xóa kế hoạch.',
})

onMounted(() => {
  void run()
  void loadCourses()
})
</script>

<template>
  <div class="space-y-6">
    <div class="grid grid-cols-1 lg:grid-cols-12 gap-5 items-start">
      <!-- ================================================================= -->
      <!-- CỘT 1 (NGOÀI CÙNG BÊN TRÁI): KẾ HOẠCH & MỤC TIÊU                  -->
      <!-- ================================================================= -->
      <aside class="lg:col-span-3 xl:col-span-3 flex flex-col gap-4">
        <div class="bg-card rounded-2xl border border-line p-4 shadow-xs space-y-4">
          <!-- Header with AI Action -->
          <div class="flex items-center justify-between gap-2">
            <div class="flex items-center gap-2 min-w-0">
              <AppIcon name="insights" :size="20" class="text-primary shrink-0" />
              <h2 class="text-sm font-bold text-ink truncate">Lộ trình học</h2>
              <span class="rounded-full bg-primary-soft text-primary px-2 py-0.5 text-xs font-bold">
                {{ plans?.length || 0 }}
              </span>
            </div>

            <button
              type="button"
              class="inline-flex items-center gap-1 rounded-xl bg-primary px-3 py-1.5 text-xs font-semibold text-white shadow-xs hover:bg-primary-hover transition-colors cursor-pointer shrink-0"
              @click="formMode = 'ai'"
            >
              <AppIcon name="auto_awesome" :size="15" />
              <span>Tạo AI</span>
            </button>
          </div>

          <!-- Progress summary -->
          <div v-if="plan" class="rounded-xl border border-line/60 bg-surface/60 p-3 space-y-2 text-xs">
            <div class="flex items-center justify-between">
              <span class="text-ink-3">Tiến độ hoàn thành:</span>
              <strong class="text-primary font-bold">{{ Math.round(completion) }}%</strong>
            </div>
            <div class="h-2 w-full rounded-full bg-muted overflow-hidden">
              <div
                class="h-full bg-primary rounded-full transition-all duration-300"
                :style="{ width: `${Math.round(completion)}%` }"
              />
            </div>
            <p class="text-[10px] text-ink-3">
              {{ activeItems.filter((i) => i.status === 'completed').length }}/{{ activeItems.length }} nhiệm vụ đã hoàn tất
            </p>
          </div>

          <!-- Select Plan dropdown / list -->
          <div v-if="plans?.length" class="space-y-2">
            <p class="text-[11px] font-bold uppercase tracking-wider text-ink-3">Kế hoạch đang xem</p>
            <div class="space-y-1">
              <button
                v-for="item in plans"
                :key="item.id"
                type="button"
                class="w-full flex items-center justify-between p-2 rounded-xl text-xs font-bold transition-colors cursor-pointer text-left"
                :class="selectedId === item.id ? 'bg-primary-soft text-primary' : 'text-ink hover:bg-muted'"
                @click="selectedId = item.id"
              >
                <span class="truncate pr-2">{{ item.name }}</span>
                <AppIcon v-if="selectedId === item.id" name="check" :size="15" />
              </button>
            </div>
          </div>

          <!-- Group By Switch -->
          <div class="space-y-2 pt-2 border-t border-line/60">
            <p class="text-[11px] font-bold uppercase tracking-wider text-ink-3">Cách xem nhiệm vụ</p>
            <div class="flex gap-1 bg-muted/60 p-1 rounded-xl">
              <button
                type="button"
                class="flex-1 py-1 text-center text-xs font-bold rounded-lg transition-colors cursor-pointer"
                :class="groupBy === 'time' ? 'bg-card text-primary shadow-xs' : 'text-ink-3 hover:text-ink'"
                @click="groupBy = 'time'"
              >
                Dòng thời gian
              </button>
              <button
                type="button"
                class="flex-1 py-1 text-center text-xs font-bold rounded-lg transition-colors cursor-pointer"
                :class="groupBy === 'course' ? 'bg-card text-primary shadow-xs' : 'text-ink-3 hover:text-ink'"
                @click="groupBy = 'course'"
              >
                Theo môn học
              </button>
            </div>
          </div>

          <!-- Secondary Actions -->
          <div class="flex items-center justify-between pt-1">
            <button
              type="button"
              class="text-xs font-semibold text-ink-3 hover:text-ink cursor-pointer"
              @click="formMode = 'manual'"
            >
              + Tạo thủ công
            </button>
            <button
              v-if="plan"
              type="button"
              class="text-xs font-semibold text-danger hover:underline cursor-pointer"
              @click="deleting = plan"
            >
              Xóa kế hoạch
            </button>
          </div>
        </div>
      </aside>

      <!-- ================================================================= -->
      <!-- CỘT 2 (NỘI DUNG CHÍNH): TIMELINE & CHECKLIST NHIỆM VỤ             -->
      <!-- ================================================================= -->
      <main class="lg:col-span-9 xl:col-span-9 flex flex-col gap-4">
        <AsyncState
          :loading="loading"
          :error="error"
          :empty="!plans?.length"
          empty-icon="checklist"
          empty-title="Chưa có kế hoạch học tập"
          empty-hint="Để AI lập kế hoạch từ bài tập và lịch thi của bạn, hoặc tự tạo một kế hoạch."
          @retry="run"
        >
          <AsyncState :loading="detail.loading.value" :error="detail.error.value" @retry="detail.run">
            <template v-if="plan">
        <section
          v-if="pendingItems.length"
          class="mb-6 flex flex-wrap items-center gap-4 rounded-[28px] bg-gradient-to-r from-[#6B43F6] via-[#5B34E6] to-[#4A20CA] p-5 text-white shadow-[0_6px_0_0_#3A12A8]"
        >
          <span class="flex size-11 items-center justify-center rounded-2xl bg-white/20 text-white backdrop-blur-xs">
            <AppIcon name="smart_toy" :size="22" />
          </span>
          <div class="min-w-0 flex-1 basis-64">
            <h2 class="flex flex-wrap items-center gap-2 text-base font-extrabold text-white">
              Có {{ pendingItems.length }} đề xuất mới cho {{ plan.name }}
              <span class="rounded-full bg-white px-2.5 py-0.5 text-[11px] font-extrabold text-primary-strong">CHỜ DUYỆT</span>
            </h2>
            <p class="mt-0.5 text-xs font-medium text-white/85">Xem lại các nhiệm vụ bên dưới, hoặc xử lý tất cả cùng lúc.</p>
          </div>
          <button type="button" class="btn btn-sm border-white bg-white font-extrabold text-primary-strong hover:bg-primary-soft" @click="bulk('accept')">
            <AppIcon name="check_circle" :size="16" />Chấp nhận
          </button>
          <button type="button" class="btn btn-sm border-white/30 bg-white/15 text-white hover:bg-white/25" @click="bulk('dismiss')">
            <AppIcon name="close" :size="16" />Bỏ qua
          </button>
        </section>

        <div class="mb-5 flex flex-wrap items-center justify-between gap-3">
          <h2 class="text-lg font-extrabold text-ink">{{ groupBy === 'time' ? weekTitle : plan.name }}</h2>
          <div class="segmented" role="group" aria-label="Cách nhóm kế hoạch">
            <button type="button" :aria-pressed="groupBy === 'time'" @click="groupBy = 'time'">Theo dòng thời gian</button>
            <button type="button" :aria-pressed="groupBy === 'course'" @click="groupBy = 'course'">Theo môn học</button>
          </div>
        </div>

        <p v-if="!activeItems.length" class="card text-center text-sm font-semibold text-ink-2">Kế hoạch này chưa có nhiệm vụ.</p>

        <template v-else-if="groupBy === 'time'">
          <p v-if="!dayCards.length" class="card mb-4 text-center text-sm font-semibold text-ink-2">Tuần này chưa có nhiệm vụ.</p>
          <section
            v-for="day in fullDayCards"
            :key="day.key"
            class="card mb-4"
            :class="day.key === todayKey ? 'border-primary ring-2 ring-primary-soft' : ''"
            :aria-label="`${dayLabel(day.date)}, ${formatDate(day.date)}`"
          >
            <div class="mb-3.5 flex flex-wrap items-center gap-3 border-b border-line pb-3">
              <span
                class="flex size-10 items-center justify-center rounded-2xl text-xs font-extrabold"
                :class="day.key === todayKey ? 'bg-primary text-on-primary' : 'bg-muted text-ink'"
              >
                {{ shortDayLabel(day.date) }}
              </span>
              <div class="min-w-0 flex-1">
                <h3 class="flex flex-wrap items-center gap-2 text-base font-extrabold text-ink">
                  {{ dayLabel(day.date) }}, {{ formatDate(day.date).slice(0, 5) }}
                  <span v-if="day.key === todayKey" class="chip bg-primary-strong text-card">Hôm nay</span>
                </h3>
                <p class="text-xs font-semibold text-ink-2 tabular-nums">{{ day.items.length }} tác vụ • {{ hoursOf(day.items).toFixed(1) }} giờ</p>
              </div>
              <span v-if="doneInDay(day.items)" class="chip chip-success">
                <AppIcon name="check_circle" :size="15" />Đã hoàn thành
              </span>
            </div>
            <ul class="space-y-2.5">
              <PlanItemRow
                v-for="item in day.items"
                :key="item.id"
                :item="item"
                @complete="itemAction(item, 'complete')"
                @reopen="reopen(item)"
                @accept="itemAction(item, 'accept')"
                @dismiss="itemAction(item, 'dismiss')"
              >
                <span v-if="courseName(item.course_id)" class="chip">{{ courseName(item.course_id) }}</span>
                {{ durationText(item) }}
                <template v-if="item.status === 'pending'"> • {{ PLAN_ITEM_STATUS_LABELS.pending }}</template>
                <template #aside>
                  <RouterLink
                    v-if="item.status !== 'completed'"
                    :to="askAi(item)"
                    class="btn btn-soft btn-sm"
                  >
                    <AppIcon name="smart_toy" :size="15" />Hỏi AI gợi ý
                  </RouterLink>
                  <span v-else class="text-xs font-bold text-ink-2 tabular-nums">{{ formatTime(item.scheduled_start) }}</span>
                </template>
              </PlanItemRow>
            </ul>
          </section>

          <div v-if="futureDayCards.length" class="grid gap-4 md:grid-cols-2">
            <section v-for="day in futureDayCards" :key="day.key" class="card" :aria-label="`${dayLabel(day.date)}, ${formatDate(day.date)}`">
              <h3 class="mb-3 flex items-center gap-2.5 text-base font-extrabold text-ink">
                <span class="rounded-lg bg-primary-soft px-2 py-0.5 text-xs font-extrabold text-primary-strong">{{ shortDayLabel(day.date) }}</span>
                {{ dayLabel(day.date) }}, {{ formatDate(day.date).slice(0, 5) }}
              </h3>
              <ul class="space-y-2.5">
                <li v-for="item in day.items" :key="item.id" class="rounded-2xl border-2 border-line bg-muted/40 p-3.5">
                  <p class="text-sm font-extrabold text-ink">{{ item.title }}</p>
                  <p class="mt-0.5 flex flex-wrap items-center gap-1 text-xs font-semibold text-ink-2 tabular-nums">
                    <AppIcon name="schedule" :size="13" />
                    {{ formatTime(item.scheduled_start) }}<template v-if="item.scheduled_end"> - {{ formatTime(item.scheduled_end) }}</template>
                    <template v-if="courseName(item.course_id)"> • {{ courseName(item.course_id) }}</template>
                  </p>
                  <div v-if="item.status === 'pending'" class="mt-2.5 flex gap-2">
                    <button type="button" class="btn btn-soft btn-sm" @click="itemAction(item, 'accept')">Chấp nhận</button>
                    <button type="button" class="btn btn-muted btn-sm" @click="itemAction(item, 'dismiss')">Bỏ qua</button>
                  </div>
                </li>
              </ul>
            </section>
          </div>
        </template>

        <template v-else>
          <section v-for="group in courseGroups" :key="group.key" class="card mb-4" :aria-label="group.title">
            <h3 class="mb-3 text-base font-extrabold text-ink">{{ group.title }}</h3>
            <ul class="space-y-2.5">
              <PlanItemRow
                v-for="item in group.items"
                :key="item.id"
                :item="item"
                @complete="itemAction(item, 'complete')"
                @reopen="reopen(item)"
                @accept="itemAction(item, 'accept')"
                @dismiss="itemAction(item, 'dismiss')"
              >
                {{ dayLabel(item.scheduled_start) }}, {{ formatDate(item.scheduled_start) }} • {{ formatTime(item.scheduled_start) }} •
                {{ PLAN_ITEM_STATUS_LABELS[item.status ?? 'pending'] }}
              </PlanItemRow>
            </ul>
          </section>
        </template>

        <PlanAnalyticsPanels
          :week-load="weekLoad"
          :week-hours="weekHours"
          :completion="completion"
          :active-items="activeItems"
          :description="plan.description"
          :streak="streak"
          :upcoming-weeks="upcomingWeeks"
          @select-week="weekKey = $event"
        />

        <button
          v-if="groupBy === 'time' && canReturnToCurrentWeek"
          type="button"
          class="btn btn-ghost btn-sm mt-4"
          @click="weekKey = currentWeekKey"
        >
          <AppIcon name="arrow_back" :size="16" />Về tuần này
        </button>
      </template>
    </AsyncState>
  </AsyncState>
      </main>
    </div>

    <PlanCreateModal :mode="formMode" :saving="saving" @close="formMode = null" @save="savePlan" />

    <ConfirmDialog
      :open="Boolean(deleting)"
      title="Xóa kế hoạch"
      :message="`Xóa kế hoạch “${deleting?.name}” và toàn bộ nhiệm vụ của nó? Thao tác này không thể hoàn tác.`"
      :busy="deleteBusy"
      @close="deleting = null"
      @confirm="confirmDelete"
    />
  </div>
</template>
