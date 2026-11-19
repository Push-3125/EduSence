<script setup lang="ts">
import { reactive, watch } from 'vue'
import type { Schemas } from '@/api/schema'
import ModalDialog from '@/components/common/ModalDialog.vue'

type Course = Schemas['CourseData']

const props = defineProps<{
  open: boolean
  saving: boolean
  editing: Course | null
}>()

const emit = defineEmits<{
  close: []
  save: [
    payload: {
      name: string
      course_code: string | null
      instructor: string | null
      semester: string | null
      academic_year: string | null
      description: string | null
    },
  ]
}>()

const form = reactive({
  name: '',
  course_code: '',
  instructor: '',
  semester: '',
  academic_year: '',
  description: '',
})

watch(
  () => [props.open, props.editing] as const,
  ([open, course]) => {
    if (!open) return
    Object.assign(form, {
      name: course?.name ?? '',
      course_code: course?.course_code ?? '',
      instructor: course?.instructor ?? '',
      semester: course?.semester ?? '',
      academic_year: course?.academic_year ?? '',
      description: course?.description ?? '',
    })
  },
)

function submit(): void {
  emit('save', {
    name: form.name,
    course_code: form.course_code || null,
    instructor: form.instructor || null,
    semester: form.semester || null,
    academic_year: form.academic_year || null,
    description: form.description || null,
  })
}
</script>

<template>
  <ModalDialog :open="open" :title="editing ? 'Sửa môn học' : 'Thêm môn học'" @close="emit('close')">
    <form class="space-y-4" @submit.prevent="submit">
      <div>
        <label class="field-label" for="course-name">Tên môn học</label>
        <input id="course-name" v-model="form.name" class="field-input" maxlength="255" required />
      </div>
      <div class="grid gap-4 sm:grid-cols-2">
        <div>
          <label class="field-label" for="course-code">Mã môn</label>
          <input id="course-code" v-model="form.course_code" class="field-input" placeholder="CSDL_202" />
        </div>
        <div>
          <label class="field-label" for="course-instructor">Giảng viên</label>
          <input id="course-instructor" v-model="form.instructor" class="field-input" />
        </div>
        <div>
          <label class="field-label" for="course-semester">Học kỳ</label>
          <input id="course-semester" v-model="form.semester" class="field-input" placeholder="HK2" />
        </div>
        <div>
          <label class="field-label" for="course-year">Năm học</label>
          <input id="course-year" v-model="form.academic_year" class="field-input" placeholder="2025-2026" />
        </div>
      </div>
      <div>
        <label class="field-label" for="course-description">Mô tả</label>
        <textarea id="course-description" v-model="form.description" class="field-input" rows="3" />
      </div>
      <div class="flex justify-end gap-2.5">
        <button type="button" class="btn btn-muted" @click="emit('close')">Hủy bỏ</button>
        <button type="submit" class="btn btn-primary" :disabled="saving">{{ saving ? 'Đang lưu...' : 'Lưu môn học' }}</button>
      </div>
    </form>
  </ModalDialog>
</template>
