<script setup lang="ts">
import { computed, onMounted, reactive, ref } from 'vue'

import { apiRequest } from '@/api/client'
import type { Schemas } from '@/api/schema'
import AppIcon from '@/components/common/AppIcon.vue'
import AsyncState from '@/components/common/AsyncState.vue'
import ConfirmDialog from '@/components/common/ConfirmDialog.vue'
import ModalDialog from '@/components/common/ModalDialog.vue'
import RowMenu from '@/components/common/RowMenu.vue'
import { useAsync } from '@/composables/useAsync'
import { useConfirmAction } from '@/composables/useConfirmAction'
import { useCourses } from '@/composables/useCourses'
import { useToast } from '@/composables/useToast'
import { groupAssignments } from '@/utils/assignments'
import { addDays, dayLabel, daysUntil, formatDate, formatDateTime, formatTime, toDateTimeInput, toIsoDate } from '@/utils/format'
import { ASSIGNMENT_STATUS_LABELS, PRIORITY_LABELS } from '@/utils/labels'

type Assignment = Schemas['AssignmentData']

const PRIORITY_DOT: Record<string, string> = { high: 'bg-danger', medium: 'bg-primary', low: 'bg-ink-3' }

const toast = useToast()
const { courses, courseName, run: loadCourses } = useCourses()
const { data, loading, error, run } = useAsync(async () => {
  const response = await apiRequest('/api/v1/assignments', 'get', { query: { limit: 100 } })
  return response.data.items
})

const search = ref('')
const courseFilter = ref('')
const priorityFilter = ref('')
const dueBefore = ref('')
const showCompleted = ref(false)

const filtered = computed(() =>
  (data.value ?? []).filter(
    (item) =>
      item.title.toLowerCase().includes(search.value.trim().toLowerCase()) &&
      (!courseFilter.value || item.course_id === courseFilter.value) &&
      (!priorityFilter.value || item.priority === priorityFilter.value) &&
      (!dueBefore.value || (item.due_at && toIsoDate(new Date(item.due_at)) <= dueBefore.value)),
  ),
)
const groups = computed(() => groupAssignments(filtered.value))
const allGroups = computed(() => groupAssignments(data.value ?? []))
const weekNote = computed(() => {
  const now = new Date()
  return `Hạn nộp từ ${formatDate(now).slice(0, 5)} đến ${formatDate(addDays(now, 7)).slice(0, 5)}`
})
const sections = computed(() => [
  { key: 'overdue', title: 'Quá hạn', items: groups.value.overdue, danger: true, note: 'Cần xử lý ngay' },
  { key: 'week', title: 'Tuần này', items: groups.value.thisWeek, danger: false, note: weekNote.value },
  { key: 'upcoming', title: 'Sắp tới', items: groups.value.upcoming, danger: false, note: 'Sau 7 ngày tới' },
])
const openCount = computed(() => (data.value ?? []).filter((item) => item.status !== 'completed').length)
const hasOpenResults = computed(() => sections.value.some((section) => section.items.length))

const formOpen = ref(false)
const saving = ref(false)
const editingId = ref<string | null>(null)
const form = reactive({
  course_id: '',
  title: '',
  description: '',
  due_at: '',
  priority: 'medium',
  status: 'pending',
})

function openForm(item?: Assignment): void {
  editingId.value = item?.id ?? null
  Object.assign(form, {
    course_id: item?.course_id ?? courses.value[0]?.id ?? '',
    title: item?.title ?? '',
    description: item?.description ?? '',
    due_at: item?.due_at ? toDateTimeInput(item.due_at) : '',
    priority: item?.priority ?? 'medium',
    status: item?.status ?? 'pending',
  })
  formOpen.value = true
}

async function save(): Promise<void> {
  saving.value = true
  const body = {
    ...form,
    description: form.description || null,
    due_at: form.due_at ? new Date(form.due_at).toISOString() : null,
  }
  try {
    if (editingId.value) {
      await apiRequest('/api/v1/assignments/{assignment_id}', 'patch', {
        path: { assignment_id: editingId.value },
        body,
      })
    } else {
      await apiRequest('/api/v1/assignments', 'post', { body })
    }
    toast.success('Đã lưu bài tập.')
    formOpen.value = false
    await run()
  } catch (caught) {
    toast.error(caught)
  } finally {
    saving.value = false
  }
}

async function setStatus(item: Assignment, status: string): Promise<void> {
  try {
    await apiRequest('/api/v1/assignments/{assignment_id}', 'patch', {
      path: { assignment_id: item.id },
      body: { status },
    })
    await run()
  } catch (caught) {
    toast.error(caught)
  }
}

const { target: deleting, busy: deleteBusy, confirm: confirmDelete } = useConfirmAction<Assignment>({
  action: (item) => apiRequest('/api/v1/assignments/{assignment_id}', 'delete', { path: { assignment_id: item.id } }),
  after: run,
  successMessage: 'Đã xóa bài tập.',
})

function dueText(item: Assignment): string {
  if (!item.due_at) return 'Không có hạn nộp'
  const days = daysUntil(item.due_at)
  if (days < 0) return `${dayLabel(item.due_at)}, ${formatDateTime(item.due_at)} (Trễ ${-days} ngày)`
  if (days <= 7) return `Hạn nộp: ${dayLabel(item.due_at)}, ${formatTime(item.due_at)}`
  return `Hạn nộp: ${formatDate(item.due_at)} (còn ${days} ngày)`
}

function aiLink(item: Assignment) {
  return { path: '/chat', query: { course: item.course_id, ask: `Gợi ý dàn ý và cách làm bài tập: ${item.title}` } }
}

onMounted(() => {
  void run()
  void loadCourses()
})
</script>

<template>
  <header class="mb-6 flex flex-wrap items-end justify-between gap-4">
    <div class="min-w-0">
      <h1 class="text-3xl font-bold">Bài tập</h1>
      <p class="mt-1 text-ink-2">Theo dõi tiến độ, bài tập lớn và hạn nộp của các môn học đại học</p>
    </div>
    <div class="flex flex-wrap gap-2">
      <span class="flex items-center gap-2 rounded-full bg-muted px-4 py-2 text-sm"><span class="size-2 rounded-full bg-primary" />Đang mở: <strong class="font-medium text-primary">{{ openCount }} bài tập</strong></span>
      <span class="flex items-center gap-2 rounded-full bg-muted px-4 py-2 text-sm"><span class="size-2 rounded-full bg-danger" />Cần nộp gấp: <strong class="font-medium text-danger">{{ allGroups.overdue.length }} bài</strong></span>
    </div>
  </header>

  <section class="card mb-6 !p-3" aria-label="Bộ lọc bài tập">
    <div class="grid gap-3 md:grid-cols-[1.2fr_1.1fr_1fr_auto]">
      <div class="relative">
        <AppIcon name="search" class="absolute top-3.5 left-4 text-ink-2" />
        <input v-model="search" class="field-input pl-12" type="search" placeholder="Tên bài tập" aria-label="Tìm theo tên bài tập" />
      </div>
      <div class="relative">
        <AppIcon name="menu_book" class="pointer-events-none absolute top-3.5 left-4 text-ink-2" />
        <select v-model="courseFilter" class="field-input pl-12" aria-label="Lọc theo môn học">
          <option value="">Chọn môn học</option>
          <option v-for="course in courses" :key="course.id" :value="course.id">{{ course.name }}</option>
        </select>
      </div>
      <div class="relative">
        <AppIcon name="calendar_month" class="pointer-events-none absolute top-3.5 left-4 text-ink-2" />
        <input v-model="dueBefore" class="field-input pl-12" type="date" aria-label="Hạn nộp đến ngày" title="Hạn nộp đến ngày" />
      </div>
      <button type="button" class="btn btn-primary min-h-12 !rounded-field" :disabled="!courses.length" @click="openForm()">
        <AppIcon name="add" :size="20" />
        Thêm bài tập
      </button>
    </div>
    <div class="mt-2 flex flex-wrap items-center gap-1 px-1 text-xs text-ink-2" role="group" aria-label="Lọc theo mức ưu tiên">
      <button
        v-for="(label, value) in PRIORITY_LABELS"
        :key="value"
        type="button"
        class="flex cursor-pointer items-center gap-1 rounded-full px-1.5 py-0.5 hover:bg-muted"
        :class="priorityFilter === value ? 'bg-primary-soft font-medium text-primary-strong' : ''"
        :aria-pressed="priorityFilter === value"
        @click="priorityFilter = priorityFilter === value ? '' : value"
      >
        <span class="size-2 rounded-full" :class="PRIORITY_DOT[value]" />{{ label }}
      </button>
    </div>
    <p v-if="!courses.length" class="mt-2 px-1 text-xs text-ink-2">
      Bạn cần <RouterLink to="/courses" class="font-medium text-primary-strong hover:underline">thêm môn học</RouterLink> trước khi tạo bài tập.
    </p>
  </section>

  <AsyncState
    :loading="loading"
    :error="error"
    :empty="!data?.length"
    empty-icon="assignment"
    empty-title="Chưa có bài tập nào"
    empty-hint="Thêm bài tập đầu tiên để theo dõi hạn nộp."
    :rows="5"
    @retry="run"
  >
    <section class="card divide-y divide-line">
      <template v-for="section in sections" :key="section.key">
        <div v-if="section.items.length" class="py-6 first:pt-0 last:pb-0">
          <div class="mb-3 flex flex-wrap items-center justify-between gap-2">
            <h2 class="flex items-center gap-3 text-xl font-semibold" :class="section.danger ? 'text-danger' : ''">
              {{ section.title }}
              <span class="chip" :class="section.danger ? 'chip-danger' : section.key === 'upcoming' ? 'chip-muted' : ''">{{ section.items.length }} bài tập</span>
            </h2>
            <p class="text-xs" :class="section.danger ? 'text-danger' : 'text-ink-2'">{{ section.note }}</p>
          </div>
          <ul>
            <li v-for="item in section.items" :key="item.id" class="flex flex-wrap items-center gap-3 border-b border-line py-4 last:border-0 last:pb-0">
              <button
                type="button"
                class="size-5 shrink-0 cursor-pointer rounded-full bg-muted-strong hover:ring-2 hover:ring-primary"
                :aria-label="`Đánh dấu hoàn thành: ${item.title}`"
                @click="setStatus(item, 'completed')"
              />
              <span class="size-2 shrink-0 rounded-full" :class="PRIORITY_DOT[item.priority]" :title="`Ưu tiên: ${PRIORITY_LABELS[item.priority]}`" />
              <div class="min-w-0 flex-1 basis-64">
                <p class="flex flex-wrap items-center gap-2 font-medium">
                  {{ item.title }}
                  <span v-if="courseName(item.course_id)" class="chip">{{ courseName(item.course_id) }}</span>
                </p>
                <p class="mt-1 flex flex-wrap items-center gap-x-3 text-xs" :class="section.danger ? 'text-danger' : 'text-ink-2'">
                  <span class="flex items-center gap-1"><AppIcon :name="section.danger ? 'warning' : 'schedule'" :size="14" />{{ dueText(item) }}</span>
                  <span class="text-ink-3">•</span>
                  <span :class="item.status === 'in_progress' ? 'text-primary' : 'text-ink-2'">{{ ASSIGNMENT_STATUS_LABELS[item.status] }}</span>
                </p>
              </div>
              <RouterLink :to="aiLink(item)" class="btn btn-soft !min-h-9"><AppIcon name="auto_awesome" :size="18" />Gợi ý AI</RouterLink>
              <button v-if="item.status === 'in_progress'" type="button" class="btn !min-h-9" :class="section.danger ? 'btn-danger' : 'btn-primary'" @click="setStatus(item, 'completed')">
                <AppIcon name="check_circle" :size="18" />Hoàn thành
              </button>
              <button v-else-if="section.danger" type="button" class="btn btn-danger !min-h-9" @click="setStatus(item, 'in_progress')">Xử lý ngay<AppIcon name="arrow_forward" :size="18" /></button>
              <button v-else-if="section.key === 'week'" type="button" class="btn btn-primary !min-h-9" @click="setStatus(item, 'in_progress')">
                <AppIcon name="play_arrow" :size="18" />Bắt đầu
              </button>
              <button v-else type="button" class="btn btn-muted !min-h-9" @click="openForm(item)">Chi tiết</button>
              <RowMenu :label="`Thao tác với ${item.title}`">
                <button type="button" @click="openForm(item)"><AppIcon name="edit" :size="18" />Sửa bài tập</button>
                <button v-if="item.status === 'pending'" type="button" @click="setStatus(item, 'in_progress')"><AppIcon name="play_arrow" :size="18" />Bắt đầu làm</button>
                <button type="button" class="text-danger" @click="deleting = item"><AppIcon name="delete" :size="18" />Xóa bài tập</button>
              </RowMenu>
            </li>
          </ul>
        </div>
      </template>
      <p v-if="!hasOpenResults" class="py-6 text-center text-sm text-ink-2">Không có bài tập đang mở phù hợp bộ lọc.</p>
    </section>

    <section class="card mt-6">
      <button type="button" class="flex w-full cursor-pointer flex-wrap items-center gap-3 text-left" :aria-expanded="showCompleted" @click="showCompleted = !showCompleted">
        <AppIcon :name="showCompleted ? 'expand_more' : 'chevron_right'" />
        <span class="text-xl font-semibold text-ink-2">Đã hoàn thành</span>
        <span class="chip chip-muted">{{ groups.completed.length }} bài tập</span>
        <span class="ml-auto flex items-center gap-1 text-xs font-medium text-primary">{{ showCompleted ? 'Thu gọn' : 'Xem lịch sử bài tập' }}<AppIcon name="arrow_forward" :size="16" /></span>
      </button>
      <ul v-if="showCompleted" class="mt-3">
        <li v-for="item in groups.completed" :key="item.id" class="flex flex-wrap items-center gap-3 border-b border-line py-3 last:border-0">
          <AppIcon name="check_circle" class="text-success" />
          <span class="min-w-0 flex-1 text-sm">{{ item.title }}</span>
          <button type="button" class="btn btn-muted !min-h-9" @click="setStatus(item, 'in_progress')">Mở lại</button>
          <button type="button" class="btn-icon" :aria-label="`Xóa ${item.title}`" @click="deleting = item"><AppIcon name="delete" :size="18" /></button>
        </li>
        <li v-if="!groups.completed.length" class="py-3 text-center text-sm text-ink-2">Chưa có bài tập hoàn thành.</li>
      </ul>
    </section>

    <section class="mt-6 flex flex-wrap items-center gap-4 rounded-card bg-primary-tint p-5 shadow-card">
      <AppIcon name="psychology" class="text-primary" />
      <div class="min-w-0 flex-1 basis-60">
        <h2 class="font-semibold">Trợ lý học tập AI EduSense</h2>
        <p class="text-sm text-ink-2">Cần gợi ý khung dàn ý, soát lỗi cú pháp hoặc tóm tắt tài liệu trước khi nộp?</p>
      </div>
      <RouterLink to="/chat" class="btn bg-card text-primary-strong">Mở hộp thoại AI <AppIcon name="arrow_forward" :size="18" /></RouterLink>
    </section>
  </AsyncState>

  <ModalDialog :open="formOpen" :title="editingId ? 'Sửa bài tập' : 'Thêm bài tập'" @close="formOpen = false">
    <form class="space-y-4" @submit.prevent="save">
      <div>
        <label class="field-label" for="assignment-title">Tên bài tập</label>
        <input id="assignment-title" v-model="form.title" class="field-input" maxlength="255" required />
      </div>
      <div>
        <label class="field-label" for="assignment-course">Môn học</label>
        <select id="assignment-course" v-model="form.course_id" class="field-input" required>
          <option v-for="course in courses" :key="course.id" :value="course.id">{{ course.name }}</option>
        </select>
      </div>
      <div class="grid gap-4 sm:grid-cols-3">
        <div>
          <label class="field-label" for="assignment-due">Hạn nộp</label>
          <input id="assignment-due" v-model="form.due_at" class="field-input" type="datetime-local" />
        </div>
        <div>
          <label class="field-label" for="assignment-priority">Ưu tiên</label>
          <select id="assignment-priority" v-model="form.priority" class="field-input">
            <option v-for="(label, value) in PRIORITY_LABELS" :key="value" :value="value">{{ label }}</option>
          </select>
        </div>
        <div>
          <label class="field-label" for="assignment-status">Trạng thái</label>
          <select id="assignment-status" v-model="form.status" class="field-input">
            <option v-for="(label, value) in ASSIGNMENT_STATUS_LABELS" :key="value" :value="value">{{ label }}</option>
          </select>
        </div>
      </div>
      <div>
        <label class="field-label" for="assignment-description">Mô tả</label>
        <textarea id="assignment-description" v-model="form.description" class="field-input" rows="3" />
      </div>
      <div class="flex justify-end gap-3">
        <button type="button" class="btn btn-muted" @click="formOpen = false">Hủy bỏ</button>
        <button type="submit" class="btn btn-primary" :disabled="saving">{{ saving ? 'Đang lưu...' : 'Lưu bài tập' }}</button>
      </div>
    </form>
  </ModalDialog>

  <ConfirmDialog
    :open="Boolean(deleting)"
    title="Xóa bài tập"
    :message="`Xóa bài tập “${deleting?.title}”? Thao tác này không thể hoàn tác.`"
    :busy="deleteBusy"
    @close="deleting = null"
    @confirm="confirmDelete"
  />
</template>
