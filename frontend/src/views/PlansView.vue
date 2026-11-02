<script setup lang="ts">
import { computed, onMounted, reactive, ref, watch } from 'vue'

import { apiRequest } from '@/api/client'
import type { Schemas } from '@/api/schema'
import AppIcon from '@/components/common/AppIcon.vue'
import AsyncState from '@/components/common/AsyncState.vue'
import ConfirmDialog from '@/components/common/ConfirmDialog.vue'
import ModalDialog from '@/components/common/ModalDialog.vue'
import PageHeader from '@/components/common/PageHeader.vue'
import ProgressRing from '@/components/common/ProgressRing.vue'
import { useAsync } from '@/composables/useAsync'
import { useCourses } from '@/composables/useCourses'
import { useToast } from '@/composables/useToast'
import { addDays, dayLabel, formatDate, formatTime, toIsoDate } from '@/utils/format'
import { PLAN_ITEM_STATUS_LABELS } from '@/utils/labels'

type PlanItem = Schemas['StudyPlanItemDTO']

const toast = useToast()
const { courseName, run: loadCourses } = useCourses()

const { data: plans, loading, error, run } = useAsync(async () => {
  const response = await apiRequest('/api/v1/study-plans', 'get', { query: { limit: 100 } })
  return response.data
})

const selectedId = ref('')
const groupBy = ref<'time' | 'course'>('time')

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
const groups = computed(() => {
  const map = new Map<string, { title: string; items: PlanItem[] }>()
  for (const item of items.value) {
    const key = groupBy.value === 'time' ? toIsoDate(new Date(item.scheduled_start)) : (item.course_id ?? 'none')
    const title =
      groupBy.value === 'time'
        ? `${dayLabel(item.scheduled_start)}, ${formatDate(item.scheduled_start)}`
        : courseName(item.course_id) || 'Không gắn môn học'
    if (!map.has(key)) map.set(key, { title, items: [] })
    map.get(key)?.items.push(item)
  }
  return [...map.entries()].map(([key, group]) => ({ key, ...group }))
})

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

const deleteOpen = ref(false)
const deleteBusy = ref(false)

async function confirmDelete(): Promise<void> {
  deleteBusy.value = true
  try {
    await apiRequest('/api/v1/study-plans/{id}', 'delete', { path: { id: selectedId.value } })
    toast.success('Đã xóa kế hoạch.')
    deleteOpen.value = false
    await run()
  } catch (caught) {
    toast.error(caught)
  } finally {
    deleteBusy.value = false
  }
}

onMounted(() => {
  void run()
  void loadCourses()
})
</script>

<template>
  <PageHeader title="Kế hoạch học tập" description="Lộ trình học tập cá nhân hóa được AI đề xuất dựa trên hạn nộp bài tập và lịch thi sắp tới.">
    <template #actions>
      <button type="button" class="btn btn-soft" @click="openForm('ai')"><AppIcon name="auto_awesome" :size="18" />Tạo kế hoạch bằng AI</button>
      <button type="button" class="btn btn-muted" @click="openForm('manual')"><AppIcon name="add" :size="18" />Tạo thủ công</button>
    </template>
  </PageHeader>

  <AsyncState
    :loading="loading"
    :error="error"
    :empty="!plans?.length"
    empty-icon="checklist"
    empty-title="Chưa có kế hoạch học tập"
    empty-hint="Để AI lập kế hoạch từ bài tập và lịch thi của bạn, hoặc tự tạo một kế hoạch."
    @retry="run"
  >
    <div class="mb-6 flex flex-wrap items-center gap-3">
      <select v-model="selectedId" class="field-input max-w-sm !min-h-11 !rounded-full !bg-card" aria-label="Chọn kế hoạch">
        <option v-for="item in plans" :key="item.id" :value="item.id">{{ item.name }}</option>
      </select>
      <button type="button" class="btn btn-muted" @click="deleteOpen = true"><AppIcon name="delete" :size="18" />Xóa kế hoạch</button>
    </div>

    <AsyncState :loading="detailLoading" :error="detailError" @retry="detail.run">
      <template v-if="plan">
        <section v-if="pendingItems.length" class="mb-6 flex flex-wrap items-center gap-4 rounded-card bg-primary-tint p-6">
          <span class="flex size-12 items-center justify-center rounded-field bg-primary text-on-primary"><AppIcon name="smart_toy" /></span>
          <div class="min-w-0 flex-1 basis-64">
            <h2 class="font-semibold">Có {{ pendingItems.length }} đề xuất đang chờ duyệt</h2>
            <p class="text-sm text-ink-2">Xem lại các mục bên dưới, hoặc xử lý tất cả cùng lúc.</p>
          </div>
          <button type="button" class="btn btn-primary" @click="bulk('accept')"><AppIcon name="check_circle" :size="18" />Chấp nhận tất cả</button>
          <button type="button" class="btn bg-card text-primary-strong" @click="bulk('dismiss')">Bỏ qua tất cả</button>
        </section>

        <section class="card mb-6 flex flex-wrap items-center gap-5">
          <ProgressRing :value="completion" label="Hoàn thành kế hoạch" />
          <div class="min-w-0 flex-1 basis-64">
            <h2 class="flex flex-wrap items-center gap-2 text-xl font-semibold">
              {{ plan.name }}
              <span v-if="plan.generated_by_ai" class="chip"><AppIcon name="auto_awesome" :size="14" />AI</span>
            </h2>
            <p class="text-sm text-ink-2">{{ formatDate(plan.start_date) }} - {{ formatDate(plan.end_date) }}</p>
            <p v-if="plan.description" class="mt-1 text-sm text-ink-2">{{ plan.description }}</p>
          </div>
          <div class="segmented" role="group" aria-label="Cách nhóm kế hoạch">
            <button type="button" :aria-pressed="groupBy === 'time'" @click="groupBy = 'time'">Theo dòng thời gian</button>
            <button type="button" :aria-pressed="groupBy === 'course'" @click="groupBy = 'course'">Theo môn học</button>
          </div>
        </section>

        <p v-if="!groups.length" class="card text-center text-sm text-ink-2">Kế hoạch này chưa có nhiệm vụ.</p>
        <section v-for="group in groups" :key="group.key" class="card mb-4" :aria-label="group.title">
          <h3 class="mb-3 font-semibold">{{ group.title }}</h3>
          <ul class="space-y-3">
            <li
              v-for="item in group.items"
              :key="item.id"
              class="flex flex-wrap items-center gap-3 rounded-field bg-muted p-4"
              :class="item.status === 'dismissed' ? 'opacity-60' : ''"
            >
              <button
                type="button"
                class="btn-icon"
                :class="item.status === 'completed' ? 'text-primary' : ''"
                :aria-label="item.status === 'completed' ? `Mở lại: ${item.title}` : `Hoàn thành: ${item.title}`"
                :disabled="item.status === 'dismissed'"
                @click="item.status === 'completed' ? reopen(item) : itemAction(item, 'complete')"
              >
                <AppIcon :name="item.status === 'completed' ? 'check_circle' : 'radio_button_unchecked'" :fill="item.status === 'completed'" />
              </button>
              <div class="min-w-0 flex-1 basis-56">
                <p class="font-medium" :class="item.status === 'completed' ? 'line-through' : ''">{{ item.title }}</p>
                <p class="mt-1 flex flex-wrap items-center gap-2 text-xs text-ink-2">
                  <span v-if="courseName(item.course_id)" class="chip">{{ courseName(item.course_id) }}</span>
                  {{ formatTime(item.scheduled_start) }}<template v-if="item.scheduled_end"> - {{ formatTime(item.scheduled_end) }}</template>
                  · {{ PLAN_ITEM_STATUS_LABELS[item.status ?? 'pending'] }}
                </p>
              </div>
              <template v-if="item.status === 'pending'">
                <button type="button" class="btn btn-soft !min-h-9" @click="itemAction(item, 'accept')">Chấp nhận</button>
                <button type="button" class="btn btn-muted !min-h-9" @click="itemAction(item, 'dismiss')">Bỏ qua</button>
              </template>
            </li>
          </ul>
        </section>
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
    :open="deleteOpen"
    title="Xóa kế hoạch"
    :message="`Xóa kế hoạch “${plan?.name}” và toàn bộ nhiệm vụ của nó? Thao tác này không thể hoàn tác.`"
    :busy="deleteBusy"
    @close="deleteOpen = false"
    @confirm="confirmDelete"
  />
</template>
