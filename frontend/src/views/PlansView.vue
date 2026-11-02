<script setup lang="ts">
import { computed, onMounted, reactive, ref, watch } from 'vue'

import { apiRequest } from '@/api/client'
import type { Schemas } from '@/api/schema'
import AppIcon from '@/components/common/AppIcon.vue'
import AsyncState from '@/components/common/AsyncState.vue'
import ConfirmDialog from '@/components/common/ConfirmDialog.vue'
import ModalDialog from '@/components/common/ModalDialog.vue'
import ProgressBar from '@/components/common/ProgressBar.vue'
import ProgressRing from '@/components/common/ProgressRing.vue'
import RowMenu from '@/components/common/RowMenu.vue'
import { useAsync } from '@/composables/useAsync'
import { useConfirmAction } from '@/composables/useConfirmAction'
import { useCourses } from '@/composables/useCourses'
import { useToast } from '@/composables/useToast'
import { addDays, dayLabel, formatDate, formatRelative, formatTime, shortDayLabel, startOfWeek, toIsoDate } from '@/utils/format'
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
const detailLoading = detail.loading
const detailError = detail.error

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

// Show the current week when the plan covers it, otherwise the plan's first week.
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

function courseCount(list: PlanItem[]): number {
  return new Set(list.map((item) => item.course_id).filter(Boolean)).size
}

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
const form = reactive({ name: '', start_date: '', end_date: '', notes: '' })

function openForm(mode: 'ai' | 'manual'): void {
  const today = new Date()
  Object.assign(form, { name: '', start_date: toIsoDate(today), end_date: toIsoDate(addDays(today, 7)), notes: '' })
  formMode.value = mode
}

async function savePlan(): Promise<void> {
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
  <header class="mb-6 flex flex-wrap items-end justify-between gap-4">
    <div class="min-w-0 max-w-2xl">
      <p v-if="plan" class="mb-1 flex flex-wrap items-center gap-2 text-xs text-ink-2">
        <span class="chip py-1"><AppIcon name="schedule" :size="14" />{{ formatDate(plan.start_date) }} - {{ formatDate(plan.end_date) }}</span>
        Cập nhật {{ formatRelative(plan.updated_at) }}<template v-if="plan.generated_by_ai"> bởi AI</template>
      </p>
      <h1 class="text-4xl font-bold">Kế hoạch học tập</h1>
      <p class="mt-1 text-ink-2">Lộ trình học tập cá nhân hóa được AI tính toán dựa trên hạn nộp bài tập và lịch thi sắp tới.</p>
    </div>
    <div class="flex flex-wrap items-center gap-3">
      <button type="button" class="btn btn-soft" @click="openForm('ai')"><AppIcon name="auto_awesome" :size="18" />Tạo kế hoạch bằng AI</button>
      <RowMenu label="Tùy chọn kế hoạch" icon="tune" class="rounded-full bg-card shadow-card">
        <button type="button" @click="openForm('manual')"><AppIcon name="add" :size="18" />Tạo thủ công</button>
        <button v-if="plan" type="button" class="text-danger" @click="deleting = plan"><AppIcon name="delete" :size="18" />Xóa kế hoạch này</button>
      </RowMenu>
    </div>
  </header>

  <AsyncState
    :loading="loading"
    :error="error"
    :empty="!plans?.length"
    empty-icon="checklist"
    empty-title="Chưa có kế hoạch học tập"
    empty-hint="Để AI lập kế hoạch từ bài tập và lịch thi của bạn, hoặc tự tạo một kế hoạch."
    @retry="run"
  >
    <div v-if="(plans?.length ?? 0) > 1" class="mb-6">
      <select v-model="selectedId" class="field-input max-w-sm !min-h-11 !rounded-full !bg-card shadow-card" aria-label="Chọn kế hoạch">
        <option v-for="item in plans" :key="item.id" :value="item.id">{{ item.name }}</option>
      </select>
    </div>

    <AsyncState :loading="detailLoading" :error="detailError" @retry="detail.run">
      <template v-if="plan">
        <section v-if="pendingItems.length" class="relative mb-8 flex flex-wrap items-center gap-4 overflow-hidden rounded-card bg-primary-tint p-6">
          <span class="flex size-12 items-center justify-center rounded-field bg-primary text-on-primary shadow-cta"><AppIcon name="smart_toy" /></span>
          <div class="min-w-0 flex-1 basis-64">
            <h2 class="flex flex-wrap items-center gap-2 text-lg font-semibold">
              Có {{ pendingItems.length }} đề xuất mới cho {{ plan.name }}
              <span class="chip !bg-primary text-[0.65rem] !text-on-primary">CHỜ DUYỆT</span>
            </h2>
            <p class="text-sm text-ink-2">Xem lại các nhiệm vụ bên dưới, hoặc xử lý tất cả cùng lúc.</p>
          </div>
          <button type="button" class="btn btn-primary" @click="bulk('accept')"><AppIcon name="check_circle" :size="18" />Chấp nhận</button>
          <button type="button" class="btn bg-card text-primary-strong" @click="bulk('dismiss')"><AppIcon name="close" :size="18" />Bỏ qua</button>
        </section>

        <div class="mb-4 flex flex-wrap items-center justify-between gap-3">
          <h2 class="text-2xl font-semibold">{{ groupBy === 'time' ? weekTitle : plan.name }}</h2>
          <div class="segmented" role="group" aria-label="Cách nhóm kế hoạch">
            <button type="button" :aria-pressed="groupBy === 'time'" @click="groupBy = 'time'">Theo dòng thời gian</button>
            <button type="button" :aria-pressed="groupBy === 'course'" @click="groupBy = 'course'">Theo môn học</button>
          </div>
        </div>

        <p v-if="!activeItems.length" class="card text-center text-sm text-ink-2">Kế hoạch này chưa có nhiệm vụ.</p>

        <template v-else-if="groupBy === 'time'">
          <p v-if="!dayCards.length" class="card mb-4 text-center text-sm text-ink-2">Tuần này chưa có nhiệm vụ.</p>
          <section
            v-for="day in fullDayCards"
            :key="day.key"
            class="card relative mb-4 overflow-hidden !p-5"
            :class="day.key === todayKey ? 'ring-2 ring-primary-tint' : ''"
            :aria-label="`${dayLabel(day.date)}, ${formatDate(day.date)}`"
          >
            <div v-if="day.key === todayKey" class="pointer-events-none absolute -top-10 -right-10 size-32 rounded-full bg-primary-soft" aria-hidden="true" />
            <div class="relative mb-3 flex flex-wrap items-center gap-3">
              <span class="flex size-10 items-center justify-center rounded-full text-sm font-semibold" :class="day.key === todayKey ? 'bg-primary text-on-primary' : 'text-ink-2'">{{ shortDayLabel(day.date) }}</span>
              <div class="min-w-0 flex-1">
                <h3 class="flex flex-wrap items-center gap-2 text-lg font-semibold">
                  {{ dayLabel(day.date) }}, {{ formatDate(day.date).slice(0, 5) }}
                  <span v-if="day.key === todayKey" class="chip !bg-primary-strong !text-card">Hôm nay</span>
                </h3>
                <p class="text-xs text-ink-2">{{ day.items.length }} tác vụ • {{ hoursOf(day.items).toFixed(1) }} giờ</p>
              </div>
              <span v-if="doneInDay(day.items)" class="flex items-center gap-1 text-xs font-medium text-primary"><AppIcon name="check_circle" :size="16" />Đã hoàn thành</span>
            </div>
            <ul class="relative space-y-2.5">
              <PlanItemRow v-for="item in day.items" :key="item.id" :item="item" @complete="itemAction(item, 'complete')" @reopen="reopen(item)" @accept="itemAction(item, 'accept')" @dismiss="itemAction(item, 'dismiss')">
                <span v-if="courseName(item.course_id)" class="chip">{{ courseName(item.course_id) }}</span>
                {{ durationText(item) }}
                <template v-if="item.status === 'pending'"> • {{ PLAN_ITEM_STATUS_LABELS.pending }}</template>
                <template #aside>
                  <RouterLink v-if="item.status !== 'completed'" :to="askAi(item)" class="inline-flex items-center gap-1 text-xs font-medium text-primary hover:underline"><AppIcon name="smart_toy" :size="16" />Hỏi AI gợi ý</RouterLink>
                  <span v-else class="text-xs text-ink-2">{{ formatTime(item.scheduled_start) }}</span>
                </template>
              </PlanItemRow>
            </ul>
          </section>

          <div v-if="futureDayCards.length" class="grid gap-4 md:grid-cols-2">
            <section v-for="day in futureDayCards" :key="day.key" class="card !p-5" :aria-label="`${dayLabel(day.date)}, ${formatDate(day.date)}`">
              <h3 class="mb-3 flex items-center gap-3 text-lg font-semibold"><span class="text-xs font-medium text-ink-2">{{ shortDayLabel(day.date) }}</span>{{ dayLabel(day.date) }}, {{ formatDate(day.date).slice(0, 5) }}</h3>
              <ul class="space-y-2.5">
                <li v-for="item in day.items" :key="item.id" class="rounded-field bg-muted p-3.5">
                  <p class="text-sm font-medium">{{ item.title }}</p>
                  <p class="mt-1 flex flex-wrap items-center gap-1 text-xs text-ink-2">
                    <AppIcon name="schedule" :size="14" />
                    {{ formatTime(item.scheduled_start) }}<template v-if="item.scheduled_end"> - {{ formatTime(item.scheduled_end) }}</template>
                    <template v-if="courseName(item.course_id)"> • {{ courseName(item.course_id) }}</template>
                  </p>
                  <div v-if="item.status === 'pending'" class="mt-2 flex gap-2">
                    <button type="button" class="btn btn-soft !min-h-8 !px-3 !text-xs" @click="itemAction(item, 'accept')">Chấp nhận</button>
                    <button type="button" class="btn btn-muted !min-h-8 !px-3 !text-xs" @click="itemAction(item, 'dismiss')">Bỏ qua</button>
                  </div>
                </li>
              </ul>
            </section>
          </div>
        </template>

        <template v-else>
          <section v-for="group in courseGroups" :key="group.key" class="card mb-4 !p-5" :aria-label="group.title">
            <h3 class="mb-3 text-lg font-semibold">{{ group.title }}</h3>
            <ul class="space-y-2.5">
              <PlanItemRow v-for="item in group.items" :key="item.id" :item="item" @complete="itemAction(item, 'complete')" @reopen="reopen(item)" @accept="itemAction(item, 'accept')" @dismiss="itemAction(item, 'dismiss')">
                {{ dayLabel(item.scheduled_start) }}, {{ formatDate(item.scheduled_start) }} • {{ formatTime(item.scheduled_start) }} • {{ PLAN_ITEM_STATUS_LABELS[item.status ?? 'pending'] }}
              </PlanItemRow>
            </ul>
          </section>
        </template>

        <div class="mt-8 grid gap-6 md:grid-cols-3">
          <section class="card" aria-labelledby="load-title">
            <div class="mb-4 flex items-center justify-between">
              <h2 id="load-title" class="text-lg font-semibold">Tải trọng tuần này</h2>
              <AppIcon name="donut_large" class="text-ink-2" />
            </div>
            <div class="flex justify-center">
              <ProgressRing :value="weekLoad[0]?.share ?? 0" :size="144" :label="`Tổng ${weekHours.toFixed(1)} giờ, môn nhiều nhất chiếm`">
                <span class="text-2xl font-bold">{{ weekHours.toFixed(1) }}h</span>
                <span class="text-xs font-normal text-ink-2">Tổng thời lượng</span>
              </ProgressRing>
            </div>
            <ul class="mt-4 space-y-2 text-sm">
              <li v-for="(load, index) in weekLoad" :key="load.name" class="flex items-center gap-2">
                <span class="size-2.5 shrink-0 rounded-full" :class="index === 0 ? 'bg-primary' : index === 1 ? 'bg-primary-tint' : 'bg-muted-strong'" />
                <span class="min-w-0 flex-1 truncate text-ink-2">{{ load.name }}</span>
                <span class="font-semibold whitespace-nowrap">{{ load.value.toFixed(1) }}h ({{ load.share }}%)</span>
              </li>
            </ul>
          </section>

          <section class="card" aria-labelledby="feasible-title">
            <div class="mb-3 flex flex-wrap items-center justify-between gap-2">
              <h2 id="feasible-title" class="text-lg font-semibold">Độ khả thi học tập</h2>
              <span class="text-xs font-medium text-primary">Hoàn thành {{ Math.round(completion) }}%</span>
            </div>
            <p class="text-sm text-ink-2">Trung bình <strong class="font-semibold text-ink">{{ (weekHours / 7).toFixed(1) }} giờ/ngày</strong> trong tuần đang xem.</p>
            <div class="mt-4 mb-1.5 flex justify-between text-xs text-ink-2"><span>Nhiệm vụ đã hoàn thành</span><span>{{ activeItems.filter((item) => item.status === 'completed').length }} / {{ activeItems.length }}</span></div>
            <ProgressBar :value="completion" label="Nhiệm vụ đã hoàn thành" />
            <p class="mt-4 flex gap-2 rounded-field bg-primary-soft/60 p-3 text-xs text-ink-2">
              <AppIcon name="lightbulb" :size="18" class="text-primary" />
              {{ plan.description || 'Hoàn thành nhiệm vụ đúng lịch giúp AI đề xuất kế hoạch sát thực tế hơn.' }}
            </p>
          </section>

          <section class="card flex flex-col" aria-labelledby="streak-title">
            <div class="mb-4 flex items-center justify-between">
              <h2 id="streak-title" class="text-lg font-semibold">Chuỗi tập trung</h2>
              <AppIcon name="local_fire_department" class="text-primary" />
            </div>
            <div class="flex flex-1 items-center justify-center rounded-field bg-primary-soft/60 py-8">
              <span class="text-5xl font-bold text-primary">{{ streak }}</span>
            </div>
            <p class="mt-4 font-semibold">{{ streak }} ngày liên tiếp</p>
            <p class="text-xs text-ink-2">{{ streak ? 'Bạn đang hoàn thành nhiệm vụ liên tiếp theo kế hoạch. Hãy tiếp tục phát huy.' : 'Hoàn thành một nhiệm vụ hôm nay để bắt đầu chuỗi tập trung.' }}</p>
          </section>
        </div>

        <section v-if="upcomingWeeks.length" class="mt-10" aria-labelledby="weeks-title">
          <h2 id="weeks-title" class="text-2xl font-semibold">Các tuần sắp tới</h2>
          <p class="mb-4 text-sm text-ink-2">Lộ trình các tuần tiếp theo trong kế hoạch của bạn.</p>
          <ul class="space-y-3">
            <li v-for="week in upcomingWeeks" :key="week.start.toISOString()" class="card flex flex-wrap items-center gap-4 !p-5">
              <span class="flex size-12 flex-col items-center justify-center rounded-field bg-muted text-center">
                <span class="text-[0.65rem] text-ink-2 uppercase">Tuần</span>
                <span class="leading-none font-bold">{{ week.number }}</span>
              </span>
              <div class="min-w-0 flex-1 basis-64">
                <p class="text-lg font-semibold">{{ formatDate(week.start).slice(0, 5) }} - {{ formatDate(addDays(week.start, 6)).slice(0, 5) }}: {{ week.items[0]?.title }}</p>
                <p class="mt-1 flex flex-wrap gap-x-4 text-xs text-ink-2">
                  <span class="flex items-center gap-1"><AppIcon name="menu_book" :size="14" />{{ courseCount(week.items) }} môn học</span>
                  <span class="flex items-center gap-1"><AppIcon name="assignment" :size="14" />{{ week.items.length }} nhiệm vụ</span>
                  <span class="flex items-center gap-1"><AppIcon name="schedule" :size="14" />Dự kiến {{ hoursOf(week.items).toFixed(1) }} giờ tự học</span>
                </p>
              </div>
              <button type="button" class="inline-flex cursor-pointer items-center gap-1 text-sm font-medium text-primary hover:underline" @click="weekKey = toIsoDate(week.start)">Xem chi tiết tuần <AppIcon name="arrow_forward" :size="18" /></button>
            </li>
          </ul>
        </section>
        <button v-if="groupBy === 'time' && canReturnToCurrentWeek" type="button" class="btn btn-ghost mt-4" @click="weekKey = currentWeekKey"><AppIcon name="arrow_back" :size="18" />Về tuần này</button>
      </template>
    </AsyncState>
  </AsyncState>

  <ModalDialog :open="Boolean(formMode)" :title="formMode === 'ai' ? 'Tạo kế hoạch bằng AI' : 'Tạo kế hoạch'" @close="formMode = null">
    <form class="space-y-4" @submit.prevent="savePlan">
      <div>
        <label class="field-label" for="plan-name">Tên kế hoạch</label>
        <input id="plan-name" v-model="form.name" class="field-input" maxlength="255" :required="formMode === 'manual'" :placeholder="formMode === 'ai' ? 'Để trống để AI tự đặt tên' : ''" />
      </div>
      <div class="grid gap-4 sm:grid-cols-2">
        <div>
          <label class="field-label" for="plan-start">Từ ngày</label>
          <input id="plan-start" v-model="form.start_date" class="field-input" type="date" required />
        </div>
        <div>
          <label class="field-label" for="plan-end">Đến ngày</label>
          <input id="plan-end" v-model="form.end_date" class="field-input" type="date" required />
        </div>
      </div>
      <div>
        <label class="field-label" for="plan-notes">{{ formMode === 'ai' ? 'Mục tiêu học tập' : 'Mô tả' }}</label>
        <textarea id="plan-notes" v-model="form.notes" class="field-input" rows="3" />
      </div>
      <p v-if="formMode === 'ai'" class="text-xs text-ink-2">AI sẽ dùng bài tập và lịch thi của bạn. Thao tác này tính vào hạn mức AI.</p>
      <div class="flex justify-end gap-3">
        <button type="button" class="btn btn-muted" @click="formMode = null">Hủy bỏ</button>
        <button type="submit" class="btn btn-primary" :disabled="saving">{{ saving ? 'Đang tạo...' : 'Tạo kế hoạch' }}</button>
      </div>
    </form>
  </ModalDialog>

  <ConfirmDialog
    :open="Boolean(deleting)"
    title="Xóa kế hoạch"
    :message="`Xóa kế hoạch “${deleting?.name}” và toàn bộ nhiệm vụ của nó? Thao tác này không thể hoàn tác.`"
    :busy="deleteBusy"
    @close="deleting = null"
    @confirm="confirmDelete"
  />
</template>
