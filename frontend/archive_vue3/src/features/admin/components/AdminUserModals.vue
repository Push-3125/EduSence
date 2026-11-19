<script setup lang="ts">
import { reactive, ref, watch } from 'vue'
import type { Schemas } from '@/api/schema'
import ModalDialog from '@/components/common/ModalDialog.vue'
import { formatDateTime } from '@/utils/format'

type Student = Schemas['StudentListItemData']

const props = defineProps<{
  statusTarget: Student | null
  statusBusy: boolean
  detail: Schemas['StudentDetailData'] | null
  planBusy: boolean
}>()

const emit = defineEmits<{
  closeStatus: []
  saveStatus: [reason: string]
  closeDetail: []
  savePlan: [payload: { plan_code: string; duration_days: number | null; reason: string }]
}>()

const statusReason = ref('')
const planForm = reactive({
  plan_code: 'free',
  duration_days: '',
  reason: '',
})

watch(
  () => props.statusTarget,
  () => {
    statusReason.value = ''
  },
)

watch(
  () => props.detail,
  (next) => {
    if (!next) return
    Object.assign(planForm, {
      plan_code: next.current_plan_code,
      duration_days: '',
      reason: '',
    })
  },
)

function submitPlan(): void {
  emit('savePlan', {
    plan_code: planForm.plan_code,
    duration_days: planForm.duration_days ? Number(planForm.duration_days) : null,
    reason: planForm.reason,
  })
}
</script>

<template>
  <ModalDialog
    :open="Boolean(statusTarget)"
    :title="statusTarget?.is_active ? 'Khóa tài khoản' : 'Mở khóa tài khoản'"
    size="sm"
    @close="emit('closeStatus')"
  >
    <form class="space-y-4" @submit.prevent="emit('saveStatus', statusReason)">
      <p class="text-sm text-ink-2">{{ statusTarget?.full_name }} ({{ statusTarget?.email }})</p>
      <div>
        <label class="field-label" for="status-reason">Lý do (được lưu vào nhật ký kiểm toán)</label>
        <textarea id="status-reason" v-model="statusReason" class="field-input" rows="3" required minlength="3" />
      </div>
      <div class="flex justify-end gap-2.5">
        <button type="button" class="btn btn-muted" @click="emit('closeStatus')">Hủy bỏ</button>
        <button type="submit" class="btn" :class="statusTarget?.is_active ? 'btn-danger' : 'btn-primary'" :disabled="statusBusy">
          Xác nhận
        </button>
      </div>
    </form>
  </ModalDialog>

  <ModalDialog :open="Boolean(detail)" :title="detail?.full_name ?? ''" @close="emit('closeDetail')">
    <template v-if="detail">
      <dl class="grid gap-2 text-sm sm:grid-cols-2">
        <div>
          <dt class="text-ink-2">Email</dt>
          <dd class="font-medium break-all">{{ detail.email }}</dd>
        </div>
        <div>
          <dt class="text-ink-2">Vai trò</dt>
          <dd class="font-medium">{{ detail.roles.join(', ') }}</dd>
        </div>
        <div>
          <dt class="text-ink-2">Đăng nhập gần nhất</dt>
          <dd class="font-medium tabular-nums">{{ detail.last_login_at ? formatDateTime(detail.last_login_at) : 'Chưa có' }}</dd>
        </div>
        <div>
          <dt class="text-ink-2">Trường / Ngành</dt>
          <dd class="font-medium">{{ detail.profile?.university || '-' }} / {{ detail.profile?.major || '-' }}</dd>
        </div>
        <div v-if="detail.subscription">
          <dt class="text-ink-2">Gói hiện tại</dt>
          <dd class="font-medium">{{ detail.subscription.plan_name }} ({{ detail.subscription.status }})</dd>
        </div>
      </dl>
      <form class="mt-5 grid gap-3 border-t border-line pt-4 sm:grid-cols-2" @submit.prevent="submitPlan">
        <h3 class="text-sm font-semibold sm:col-span-2">Đổi gói người dùng</h3>
        <div>
          <label class="field-label" for="plan-code">Gói</label>
          <select id="plan-code" v-model="planForm.plan_code" class="field-input">
            <option value="free">Free</option>
            <option value="pro">Pro</option>
          </select>
        </div>
        <div>
          <label class="field-label" for="plan-days">Số ngày hiệu lực</label>
          <input id="plan-days" v-model="planForm.duration_days" class="field-input" type="number" min="1" max="3650" />
        </div>
        <div class="sm:col-span-2">
          <label class="field-label" for="plan-reason">Lý do</label>
          <input id="plan-reason" v-model="planForm.reason" class="field-input" required />
        </div>
        <div class="flex justify-end sm:col-span-2">
          <button type="submit" class="btn btn-primary" :disabled="planBusy">Lưu gói</button>
        </div>
      </form>
    </template>
  </ModalDialog>
</template>
