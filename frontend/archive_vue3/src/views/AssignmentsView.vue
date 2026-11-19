<script setup lang="ts">
import { computed, onMounted, ref, watch } from 'vue'
import { useRoute, useRouter } from 'vue-router'

import { apiRequest } from '@/api/client'
import type { Schemas } from '@/api/schema'
import AppIcon from '@/components/common/AppIcon.vue'
import AsyncState from '@/components/common/AsyncState.vue'
import ConfirmDialog from '@/components/common/ConfirmDialog.vue'
import PageHeader from '@/components/common/PageHeader.vue'
import RowMenu from '@/components/common/RowMenu.vue'
import { useAsync } from '@/composables/useAsync'
import { useConfirmAction } from '@/composables/useConfirmAction'
import { useCourses } from '@/composables/useCourses'
import { useToast } from '@/composables/useToast'
import AssignmentFormModal from '@/features/academic/components/AssignmentFormModal.vue'
import { groupAssignments } from '@/utils/assignments'
import { addDays, dayLabel, daysUntil, formatDate, formatDateTime, formatTime, toIsoDate } from '@/utils/format'
import { ASSIGNMENT_STATUS_LABELS, PRIORITY_LABELS } from '@/utils/labels'

type Assignment = Schemas['AssignmentData']

const PRIORITY_DOT: Record<string, string> = { high: 'bg-danger', medium: 'bg-primary', low: 'bg-ink-3' }

const route = useRoute()
const router = useRouter()
const toast = useToast()
const { courses, courseName, run: loadCourses } = useCourses()
const { data, loading, error, run } = useAsync(async () => {
  const response = await apiRequest('/api/v1/assignments', 'get', { query: { limit: 100 } })
  return { items: response.data.items, total: response.data.total }
})

const search = ref('')
const courseFilter = ref(typeof route.query.course === 'string' ? route.query.course : '')
const priorityFilter = ref('')
const dueBefore = ref('')
const showCompleted = ref(false)

watch(
  () => route.query.course,
  (c) => {
    if (typeof c === 'string') courseFilter.value = c
  },
)

const filtered = computed(() =>
  (data.value?.items ?? []).filter(
    (item) =>
      item.title.toLowerCase().includes(search.value.trim().toLowerCase()) &&
      (!courseFilter.value || item.course_id === courseFilter.value) &&
      (!priorityFilter.value || item.priority === priorityFilter.value) &&
      (!dueBefore.value || (item.due_at && toIsoDate(new Date(item.due_at)) <= dueBefore.value)),
  ),
)
const groups = computed(() => groupAssignments(filtered.value))
const allGroups = computed(() => groupAssignments(data.value?.items ?? []))
const weekNote = computed(() => {
  const now = new Date()
  return `Hạn nộp từ ${formatDate(now).slice(0, 5)} đến ${formatDate(addDays(now, 7)).slice(0, 5)}`
})
const sections = computed(() => [
  { key: 'overdue', title: 'Quá hạn', items: groups.value.overdue, danger: true, note: 'Cần xử lý ngay' },
  { key: 'week', title: 'Tuần này', items: groups.value.thisWeek, danger: false, note: weekNote.value },
  { key: 'upcoming', title: 'Sắp tới', items: groups.value.upcoming, danger: false, note: 'Sau 7 ngày tới' },
])
const openCount = computed(() => (data.value?.items ?? []).filter((item) => item.status !== 'completed').length)
const hasOpenResults = computed(() => sections.value.some((section) => section.items.length))

const formOpen = ref(false)
const saving = ref(false)
const editingAssignment = ref<Assignment | null>(null)
const fetchingRouteItem = ref(false)

function openForm(item?: Assignment): void {
  editingAssignment.value = item ?? null
  formOpen.value = true
}

function closeForm(): void {
  formOpen.value = false
  editingAssignment.value = null
  if (route.params.id) {
    void router.replace({ name: 'assignments' })
  }
}

async function fetchSingleAssignment(id: string): Promise<void> {
  if (fetchingRouteItem.value) return
  fetchingRouteItem.value = true
  try {
    const { data: item } = await apiRequest('/api/v1/assignments/{assignment_id}', 'get', {
      path: { assignment_id: id },
    })
    if (item) {
      openForm(item)
    }
  } catch {
    toast.error('Không tìm thấy bài tập hoặc bạn không có quyền truy cập.')
    await router.replace({ name: 'assignments' })
  } finally {
    fetchingRouteItem.value = false
  }
}

watch(
  [() => route.params.id, () => data.value?.items],
  ([id, items]) => {
    if (typeof id === 'string' && id.trim()) {
      if (editingAssignment.value?.id === id && formOpen.value) return
      const found = items?.find((item) => item.id === id)
      if (found) {
        openForm(found)
      } else if (!loading.value) {
        void fetchSingleAssignment(id)
      }
    } else if (!id && formOpen.value && editingAssignment.value) {
      formOpen.value = false
      editingAssignment.value = null
    }
  },
  { immediate: true },
)

async function save(body: {
  course_id: string
  title: string
  description: string | null
  due_at: string | null
  priority: string
  status: string
}): Promise<void> {
  saving.value = true
  try {
    if (editingAssignment.value) {
      await apiRequest('/api/v1/assignments/{assignment_id}', 'patch', {
        path: { assignment_id: editingAssignment.value.id },
        body,
      })
    } else {
      await apiRequest('/api/v1/assignments', 'post', { body })
    }
    toast.success('Đã lưu bài tập.')
    closeForm()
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
  <PageHeader eyebrow="Theo dõi hạn nộp" title="Bài tập" description="Theo dõi tiến độ, bài tập lớn và hạn nộp của các môn học đại học">
    <template #actions>
      <span class="chip py-1.5 tabular-nums">
        <span class="size-2.5 rounded-full bg-primary" />Đang mở: <strong class="font-extrabold">{{ openCount }} bài tập</strong>
      </span>
      <span class="chip chip-danger py-1.5 tabular-nums">
        <span class="size-2.5 rounded-full bg-danger" />Cần nộp gấp: <strong class="font-extrabold">{{ allGroups.overdue.length }} bài</strong>
      </span>
      <button type="button" class="btn btn-primary" :disabled="!courses.length" @click="openForm()">
        <AppIcon name="add" :size="18" />Thêm bài tập
      </button>
    </template>
  </PageHeader>

  <section class="mb-6 space-y-3" aria-label="Bộ lọc bài tập">
    <div class="grid gap-3 md:grid-cols-3">
      <div class="relative">
        <AppIcon name="search" class="pointer-events-none absolute top-3 left-4 text-ink-3" />
        <input v-model="search" class="field-input rounded-full pl-11" type="search" placeholder="Tên bài tập..." aria-label="Tìm theo tên bài tập" />
      </div>
      <div class="relative">
        <AppIcon name="menu_book" class="pointer-events-none absolute top-3 left-4 text-ink-3" />
        <select v-model="courseFilter" class="field-input rounded-full pl-11" aria-label="Lọc theo môn học">
          <option value="">Tất cả môn học</option>
          <option v-for="course in courses" :key="course.id" :value="course.id">{{ course.name }}</option>
        </select>
      </div>
      <div class="relative">
        <AppIcon name="calendar_month" class="pointer-events-none absolute top-3 left-4 text-ink-3" />
        <input v-model="dueBefore" class="field-input rounded-full pl-11" type="date" aria-label="Hạn nộp đến ngày" title="Hạn nộp đến ngày" />
      </div>
    </div>
    <div class="flex flex-wrap items-center gap-2 text-xs text-ink-2" role="group" aria-label="Lọc theo mức ưu tiên">
      <span class="font-extrabold text-ink">Mức ưu tiên:</span>
      <button
        v-for="(label, value) in PRIORITY_LABELS"
        :key="value"
        type="button"
        class="flex cursor-pointer items-center gap-1.5 rounded-full border border-line bg-card px-3.5 py-1 font-bold transition-colors shadow-2xs hover:border-primary/40"
        :class="priorityFilter === value ? 'border-primary bg-primary-soft text-primary-strong ring-1 ring-primary' : 'text-ink-2'"
        :aria-pressed="priorityFilter === value"
        @click="priorityFilter = priorityFilter === value ? '' : value"
      >
        <span class="size-2 rounded-full" :class="PRIORITY_DOT[value]" />{{ label }}
      </button>
    </div>
    <p v-if="!courses.length" class="text-xs font-semibold text-ink-2">
      Bạn cần <RouterLink to="/courses" class="font-extrabold text-primary-strong hover:underline">thêm môn học</RouterLink> trước khi tạo bài tập.
    </p>
  </section>

  <p v-if="(data?.total ?? 0) > 100" class="mb-4 rounded-field border border-line bg-muted px-4 py-2 text-xs font-bold text-ink-2">
    Đang hiển thị 100 bài tập gần nhất trong tổng số {{ data?.total }} bài tập.
  </p>

  <AsyncState
    :loading="loading"
    :error="error"
    :empty="!data?.items.length"
    empty-icon="assignment"
    empty-title="Chưa có bài tập nào"
    empty-hint="Thêm bài tập đầu tiên để theo dõi hạn nộp."
    :rows="5"
    @retry="run"
  >
    <div class="space-y-6">
      <template v-for="section in sections" :key="section.key">
        <section v-if="section.items.length" class="space-y-3">
          <div class="flex flex-wrap items-center justify-between gap-2 px-1">
            <h2 class="flex items-center gap-2.5 text-base font-extrabold" :class="section.danger ? 'text-danger' : 'text-ink'">
              <span class="size-2.5 rounded-full" :class="section.danger ? 'bg-danger' : 'bg-primary'" aria-hidden="true" />
              {{ section.title }}
              <span class="chip tabular-nums" :class="section.danger ? 'chip-danger' : section.key === 'upcoming' ? 'chip-muted' : ''">
                {{ section.items.length }} bài tập
              </span>
            </h2>
            <p class="text-xs font-bold" :class="section.danger ? 'text-danger' : 'text-ink-2'">{{ section.note }}</p>
          </div>
          <ul class="space-y-3">
            <li
              v-for="item in section.items"
              :key="item.id"
              class="card group flex flex-wrap items-center gap-3 p-4 transition-all duration-200 hover:-translate-y-0.5"
              :class="section.danger ? 'border-danger/40 bg-danger-soft/10 hover:border-danger' : 'hover:border-primary/40'"
            >
              <button
                type="button"
                class="flex size-8 shrink-0 cursor-pointer items-center justify-center rounded-full border border-line bg-muted text-transparent transition-colors hover:border-success hover:bg-success-soft hover:text-success"
                :aria-label="`Đánh dấu hoàn thành: ${item.title}`"
                @click="setStatus(item, 'completed')"
              >
                <AppIcon name="check" :size="16" />
              </button>
              <span class="size-2 shrink-0 rounded-full" :class="PRIORITY_DOT[item.priority]" :title="`Ưu tiên: ${PRIORITY_LABELS[item.priority]}`" />
              <div class="min-w-0 flex-1 basis-64">
                <p class="flex flex-wrap items-center gap-2 text-sm font-extrabold text-ink">
                  {{ item.title }}
                  <span v-if="courseName(item.course_id)" class="rounded-md bg-primary-soft px-2 py-0.5 text-[10px] font-extrabold tracking-wider text-primary-strong uppercase">
                    {{ courseName(item.course_id) }}
                  </span>
                </p>
                <p class="mt-1 flex flex-wrap items-center gap-x-2 text-xs font-semibold" :class="section.danger ? 'text-danger' : 'text-ink-2'">
                  <span class="flex items-center gap-1"><AppIcon :name="section.danger ? 'warning' : 'schedule'" :size="14" />{{ dueText(item) }}</span>
                  <span class="text-ink-3">•</span>
                  <span class="font-bold" :class="item.status === 'in_progress' ? 'text-primary' : 'text-ink-2'">{{ ASSIGNMENT_STATUS_LABELS[item.status] }}</span>
                </p>
              </div>
              <RouterLink :to="aiLink(item)" class="btn btn-soft btn-sm"><AppIcon name="auto_awesome" :size="15" />Gợi ý AI</RouterLink>
              <button v-if="item.status === 'in_progress'" type="button" class="btn btn-sm" :class="section.danger ? 'btn-danger' : 'btn-primary'" @click="setStatus(item, 'completed')">
                <AppIcon name="check_circle" :size="15" />Hoàn thành
              </button>
              <button v-else-if="section.danger" type="button" class="btn btn-danger btn-sm" @click="setStatus(item, 'in_progress')">
                Xử lý ngay<AppIcon name="arrow_forward" :size="15" />
              </button>
              <button v-else-if="section.key === 'week'" type="button" class="btn btn-primary btn-sm" @click="setStatus(item, 'in_progress')">
                <AppIcon name="play_arrow" :size="15" />Bắt đầu
              </button>
              <button v-else type="button" class="btn btn-muted btn-sm" @click="openForm(item)">Chi tiết</button>
              <RowMenu :label="`Thao tác với ${item.title}`">
                <button type="button" @click="openForm(item)"><AppIcon name="edit" :size="18" />Sửa bài tập</button>
                <button v-if="item.status === 'pending'" type="button" @click="setStatus(item, 'in_progress')"><AppIcon name="play_arrow" :size="18" />Bắt đầu làm</button>
                <button type="button" class="text-danger" @click="deleting = item"><AppIcon name="delete" :size="18" />Xóa bài tập</button>
              </RowMenu>
            </li>
          </ul>
        </section>
      </template>
      <p v-if="!hasOpenResults" class="card py-8 text-center text-sm font-semibold text-ink-2">Không có bài tập đang mở phù hợp bộ lọc.</p>
    </div>

    <section class="card mt-5">
      <button
        type="button"
        class="flex w-full cursor-pointer flex-wrap items-center gap-3 text-left"
        :aria-expanded="showCompleted"
        @click="showCompleted = !showCompleted"
      >
        <span class="flex size-8 items-center justify-center rounded-full bg-success-soft text-success">
          <AppIcon :name="showCompleted ? 'expand_more' : 'done_all'" :size="18" />
        </span>
        <span class="text-base font-extrabold text-ink">Đã hoàn thành</span>
        <span class="chip chip-success tabular-nums">{{ groups.completed.length }} bài tập</span>
        <span class="ml-auto flex items-center gap-1 text-xs font-extrabold text-primary">
          {{ showCompleted ? 'Thu gọn' : 'Xem lịch sử bài tập' }}<AppIcon name="arrow_forward" :size="15" />
        </span>
      </button>
      <ul v-if="showCompleted" class="mt-3 border-t border-line pt-2">
        <li v-for="item in groups.completed" :key="item.id" class="flex flex-wrap items-center gap-3 border-b border-line py-2.5 last:border-0">
          <AppIcon name="check_circle" class="text-success" />
          <span class="min-w-0 flex-1 text-sm font-semibold text-ink-2 line-through">{{ item.title }}</span>
          <button type="button" class="btn btn-muted btn-sm" @click="setStatus(item, 'in_progress')">Mở lại</button>
          <button type="button" class="btn-icon btn-icon-sm" :aria-label="`Xóa ${item.title}`" @click="deleting = item">
            <AppIcon name="delete" :size="16" />
          </button>
        </li>
        <li v-if="!groups.completed.length" class="py-3 text-center text-sm font-semibold text-ink-2">Chưa có bài tập hoàn thành.</li>
      </ul>
    </section>
  </AsyncState>

  <AssignmentFormModal
    :open="formOpen"
    :saving="saving"
    :editing="editingAssignment"
    :courses="courses"
    @close="closeForm"
    @save="save"
  />

  <ConfirmDialog
    :open="Boolean(deleting)"
    title="Xóa bài tập"
    :message="`Xóa bài tập “${deleting?.title}”? Thao tác này không thể hoàn tác.`"
    :busy="deleteBusy"
    @close="deleting = null"
    @confirm="confirmDelete"
  />
</template>
