<script setup lang="ts">
import { reactive, watch } from 'vue'
import type { Schemas } from '@/api/schema'
import ModalDialog from '@/components/common/ModalDialog.vue'
import { toDateTimeInput } from '@/utils/format'
import { ASSIGNMENT_STATUS_LABELS, PRIORITY_LABELS } from '@/utils/labels'

type Assignment = Schemas['AssignmentData']

const props = defineProps<{
  open: boolean
  saving: boolean
  editing: Assignment | null
  courses: Schemas['CourseData'][]
}>()

const emit = defineEmits<{
  close: []
  save: [
    payload: {
      course_id: string
      title: string
      description: string | null
      due_at: string | null
      priority: string
      status: string
    },
  ]
}>()

const form = reactive({
  course_id: '',
  title: '',
  description: '',
  due_at: '',
  priority: 'medium',
  status: 'pending',
})

watch(
  () => [props.open, props.editing] as const,
  ([open, item]) => {
    if (!open) return
    Object.assign(form, {
      course_id: item?.course_id ?? props.courses[0]?.id ?? '',
      title: item?.title ?? '',
      description: item?.description ?? '',
      due_at: item?.due_at ? toDateTimeInput(item.due_at) : '',
      priority: item?.priority ?? 'medium',
      status: item?.status ?? 'pending',
    })
  },
)

function submit(): void {
  emit('save', {
    ...form,
    description: form.description || null,
    due_at: form.due_at ? new Date(form.due_at).toISOString() : null,
  })
}
</script>

<template>
  <ModalDialog :open="open" :title="editing ? 'Sửa bài tập' : 'Thêm bài tập'" @close="emit('close')">
    <form class="space-y-4" @submit.prevent="submit">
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
      <div class="flex justify-end gap-2.5">
        <button type="button" class="btn btn-muted" @click="emit('close')">Hủy bỏ</button>
        <button type="submit" class="btn btn-primary" :disabled="saving">{{ saving ? 'Đang lưu...' : 'Lưu bài tập' }}</button>
      </div>
    </form>
  </ModalDialog>
</template>
