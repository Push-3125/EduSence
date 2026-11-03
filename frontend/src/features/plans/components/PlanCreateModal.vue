<script setup lang="ts">
import { reactive, watch } from 'vue'
import ModalDialog from '@/components/common/ModalDialog.vue'
import { addDays, toIsoDate } from '@/utils/format'

const props = defineProps<{
  mode: 'ai' | 'manual' | null
  saving: boolean
}>()

const emit = defineEmits<{
  close: []
  save: [payload: { name: string; start_date: string; end_date: string; notes: string }]
}>()

const form = reactive({
  name: '',
  start_date: '',
  end_date: '',
  notes: '',
})

watch(
  () => props.mode,
  (mode) => {
    if (!mode) return
    const today = new Date()
    Object.assign(form, {
      name: '',
      start_date: toIsoDate(today),
      end_date: toIsoDate(addDays(today, 7)),
      notes: '',
    })
  },
)
</script>

<template>
  <ModalDialog :open="Boolean(mode)" :title="mode === 'ai' ? 'Tạo kế hoạch bằng AI' : 'Tạo kế hoạch'" @close="emit('close')">
    <form class="space-y-4" @submit.prevent="emit('save', { ...form })">
      <div>
        <label class="field-label" for="plan-name">Tên kế hoạch</label>
        <input
          id="plan-name"
          v-model="form.name"
          class="field-input"
          maxlength="255"
          :required="mode === 'manual'"
          :placeholder="mode === 'ai' ? 'Để trống để AI tự đặt tên' : ''"
        />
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
        <label class="field-label" for="plan-notes">{{ mode === 'ai' ? 'Mục tiêu học tập' : 'Mô tả' }}</label>
        <textarea id="plan-notes" v-model="form.notes" class="field-input" rows="3" />
      </div>
      <p v-if="mode === 'ai'" class="text-xs text-ink-2">
        AI sẽ dùng bài tập và lịch thi của bạn. Thao tác này tính vào hạn mức AI.
      </p>
      <div class="flex justify-end gap-2.5">
        <button type="button" class="btn btn-muted" @click="emit('close')">Hủy bỏ</button>
        <button type="submit" class="btn btn-primary" :disabled="saving">{{ saving ? 'Đang tạo...' : 'Tạo kế hoạch' }}</button>
      </div>
    </form>
  </ModalDialog>
</template>
