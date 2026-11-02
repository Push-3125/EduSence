<script setup lang="ts">
import { computed, onMounted, reactive, ref } from 'vue'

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
import { groupAssignments } from '@/utils/assignments'
import { dayLabel, daysUntil, formatDateTime, toDateTimeInput } from '@/utils/format'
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
const showCompleted = ref(false)

const filtered = computed(() =>
  (data.value ?? []).filter(
    (item) =>
      item.title.toLowerCase().includes(search.value.trim().toLowerCase()) &&
      (!courseFilter.value || item.course_id === courseFilter.value) &&
      (!priorityFilter.value || item.priority === priorityFilter.value),
  ),
)
const groups = computed(() => groupAssignments(filtered.value))
const sections = computed(() => [
  { key: 'overdue', title: 'Quá hạn', items: groups.value.overdue, danger: true },
  { key: 'week', title: 'Tuần này', items: groups.value.thisWeek, danger: false },
  { key: 'upcoming', title: 'Sắp tới', items: groups.value.upcoming, danger: false },
])
const openCount = computed(() => (data.value ?? []).filter((item) => item.status !== 'completed').length)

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

const deleting = ref<Assignment | null>(null)
const deleteBusy = ref(false)

async function confirmDelete(): Promise<void> {
  if (!deleting.value) return
  deleteBusy.value = true
  try {
    await apiRequest('/api/v1/assignments/{assignment_id}', 'delete', {
      path: { assignment_id: deleting.value.id },
    })
    toast.success('Đã xóa bài tập.')
    deleting.value = null
    await run()
  } catch (caught) {
    toast.error(caught)
  } finally {
    deleteBusy.value = false
  }
}

function dueText(item: Assignment): string {
  if (!item.due_at) return 'Không có hạn nộp'
  const days = daysUntil(item.due_at)
  const base = `${dayLabel(item.due_at)}, ${formatDateTime(item.due_at)}`
  return days < 0 ? `${base} (trễ ${-days} ngày)` : `Hạn nộp: ${base}`
}

onMounted(() => {
  void run()
  void loadCourses()
})
</script>

<template>
  <PageHeader title="Bài tập" description="Theo dõi tiến độ, bài tập lớn và hạn nộp của các môn học đại học">
    <template #actions>
      <span class="chip chip-muted py-1.5"><span class="size-2 rounded-full bg-primary" />Đang mở: {{ openCount }} bài tập</span>
      <span class="chip chip-muted py-1.5"><span class="size-2 rounded-full bg-danger" />Quá hạn: {{ groups.overdue.length }} bài</span>
    </template>
  </PageHeader>

  <section class="card mb-6 !p-3" aria-label="Bộ lọc bài tập">
    <div class="grid gap-3 md:grid-cols-[1fr_1fr_1fr_auto]">
      <input v-model="search" class="field-input" type="search" placeholder="Tên bài tập" aria-label="Tìm theo tên bài tập" />
      <select v-model="courseFilter" class="field-input" aria-label="Lọc theo môn học">
        <option value="">Tất cả môn học</option>
        <option v-for="course in courses" :key="course.id" :value="course.id">{{ course.name }}</option>
      </select>
      <select v-model="priorityFilter" class="field-input" aria-label="Lọc theo mức ưu tiên">
        <option value="">Tất cả mức ưu tiên</option>
        <option v-for="(label, value) in PRIORITY_LABELS" :key="value" :value="value">{{ label }}</option>
      </select>
      <button type="button" class="btn btn-primary min-h-12" :disabled="!courses.length" @click="openForm()">
        <AppIcon name="add" :size="20" />
        Thêm bài tập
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
    <section class="card">
      <template v-for="section in sections" :key="section.key">
        <div v-if="section.items.length" class="mb-6 last:mb-0">
          <h2 class="mb-2 flex items-center gap-3 text-xl font-semibold" :class="section.danger ? 'text-danger' : ''">
            {{ section.title }}
            <span class="chip" :class="section.danger ? 'chip-danger' : ''">{{ section.items.length }} bài tập</span>
          </h2>
          <ul>
            <li
              v-for="item in section.items"
              :key="item.id"
              class="flex flex-wrap items-center gap-3 border-b border-line py-4 last:border-0"
            >
              <input
                type="checkbox"
                class="size-5 accent-primary"
                :aria-label="`Đánh dấu hoàn thành: ${item.title}`"
                @change="setStatus(item, 'completed')"
              />
              <span class="size-2.5 rounded-full" :class="PRIORITY_DOT[item.priority]" :title="`Ưu tiên: ${PRIORITY_LABELS[item.priority]}`" />
              <div class="min-w-0 flex-1 basis-64">
                <p class="flex flex-wrap items-center gap-2 font-medium">
                  {{ item.title }}
                  <span v-if="courseName(item.course_id)" class="chip">{{ courseName(item.course_id) }}</span>
                </p>
                <p class="mt-0.5 text-xs" :class="section.danger ? 'text-danger' : 'text-ink-2'">
                  {{ dueText(item) }} · {{ ASSIGNMENT_STATUS_LABELS[item.status] }}
                </p>
              </div>
              <RouterLink to="/chat" class="btn btn-soft"><AppIcon name="auto_awesome" :size="18" />Gợi ý AI</RouterLink>
              <button v-if="item.status === 'pending'" type="button" class="btn btn-primary" @click="setStatus(item, 'in_progress')">
                <AppIcon name="play_arrow" :size="18" />Bắt đầu
              </button>
              <button type="button" class="btn-icon" :aria-label="`Sửa ${item.title}`" @click="openForm(item)">
                <AppIcon name="edit" :size="18" />
              </button>
              <button type="button" class="btn-icon" :aria-label="`Xóa ${item.title}`" @click="deleting = item">
                <AppIcon name="delete" :size="18" />
              </button>
            </li>
          </ul>
        </div>
      </template>
      <p v-if="!groups.overdue.length && !groups.thisWeek.length && !groups.upcoming.length" class="py-6 text-center text-sm text-ink-2">
        Không có bài tập đang mở phù hợp bộ lọc.
      </p>
    </section>

    <section class="card mt-6">
      <button type="button" class="flex w-full cursor-pointer items-center gap-3 text-left" :aria-expanded="showCompleted" @click="showCompleted = !showCompleted">
        <AppIcon :name="showCompleted ? 'expand_more' : 'chevron_right'" />
        <span class="text-xl font-semibold text-ink-2">Đã hoàn thành</span>
        <span class="chip chip-muted">{{ groups.completed.length }} bài tập</span>
      </button>
      <ul v-if="showCompleted" class="mt-3">
        <li v-for="item in groups.completed" :key="item.id" class="flex flex-wrap items-center gap-3 border-b border-line py-3 last:border-0">
          <AppIcon name="check_circle" class="text-success" />
          <span class="min-w-0 flex-1 text-sm">{{ item.title }}</span>
          <button type="button" class="btn btn-muted" @click="setStatus(item, 'in_progress')">Mở lại</button>
          <button type="button" class="btn-icon" :aria-label="`Xóa ${item.title}`" @click="deleting = item">
            <AppIcon name="delete" :size="18" />
          </button>
        </li>
      </ul>
    </section>

    <section class="mt-6 flex flex-wrap items-center gap-4 rounded-card bg-primary-tint p-6">
      <AppIcon name="psychology" class="text-primary" />
      <div class="min-w-0 flex-1">
        <h2 class="font-semibold">Trợ lý học tập AI EduSense</h2>
        <p class="text-sm text-ink-2">Cần gợi ý khung dàn ý, soát lỗi hoặc tóm tắt tài liệu trước khi nộp?</p>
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
