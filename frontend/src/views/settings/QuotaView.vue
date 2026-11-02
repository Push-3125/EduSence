<script setup lang="ts">
import { computed, onBeforeUnmount, onMounted, ref } from 'vue'

import { apiRequest } from '@/api/client'
import type { Schemas } from '@/api/schema'
import AppIcon from '@/components/common/AppIcon.vue'
import AsyncState from '@/components/common/AsyncState.vue'
import ConfirmDialog from '@/components/common/ConfirmDialog.vue'
import ModalDialog from '@/components/common/ModalDialog.vue'
import { useAsync } from '@/composables/useAsync'
import { useToast } from '@/composables/useToast'
import { formatDate, formatNumber } from '@/utils/format'

const POLL_MS = 5000

const toast = useToast()

const { data, loading, error, run } = useAsync(async () => {
  const [current, history] = await Promise.all([
    apiRequest('/api/v1/subscriptions/current', 'get'),
    apiRequest('/api/v1/subscriptions/history', 'get'),
  ])
  return { current: current.data, history: history.data }
})

const isPro = computed(() => data.value?.current.plan_code === 'pro' && data.value.current.is_active)

const payment = ref<Schemas['PaymentQRData'] | null>(null)
const paymentStatus = ref('')
const creating = ref(false)
let pollTimer: ReturnType<typeof setInterval> | undefined

function stopPolling(): void {
  clearInterval(pollTimer)
  pollTimer = undefined
}

async function upgrade(): Promise<void> {
  creating.value = true
  try {
    const response = await apiRequest('/api/v1/payments/create-qr', 'post', { body: { plan_code: 'pro' } })
    payment.value = response.data
    paymentStatus.value = response.data.status
    stopPolling()
    pollTimer = setInterval(checkPayment, POLL_MS)
  } catch (caught) {
    toast.error(caught)
  } finally {
    creating.value = false
  }
}

async function checkPayment(): Promise<void> {
  if (!payment.value) return
  try {
    const { data: status } = await apiRequest('/api/v1/payments/{payment_id}/status', 'get', {
      path: { payment_id: payment.value.payment_id },
    })
    paymentStatus.value = status.status
    if (status.status !== 'pending') {
      stopPolling()
      if (status.status === 'completed') toast.success('Thanh toán thành công. Gói Pro đã được kích hoạt.')
      await run()
    }
  } catch {
    // Polling retries on the next tick; a temporary failure must not close the QR.
  }
}

function closePayment(): void {
  stopPolling()
  payment.value = null
}

const cancelOpen = ref(false)
const cancelling = ref(false)

async function cancelSubscription(): Promise<void> {
  cancelling.value = true
  try {
    await apiRequest('/api/v1/subscriptions/cancel', 'post')
    cancelOpen.value = false
    toast.success('Đã hủy gia hạn gói.')
    await run()
  } catch (caught) {
    toast.error(caught)
  } finally {
    cancelling.value = false
  }
}

onMounted(run)
onBeforeUnmount(stopPolling)
</script>

<template>
  <section class="card mb-6 flex flex-wrap items-center justify-between gap-4 !p-8">
    <div class="max-w-2xl">
      <p class="mb-1 text-xs font-semibold tracking-wide text-ink-2 uppercase">Cài đặt tài khoản › <span class="text-primary">Gói & thanh toán</span></p>
      <h1 class="text-3xl font-bold">Gói & hạn mức sử dụng AI</h1>
      <p class="mt-1 text-ink-2">Theo dõi gói đang dùng, nâng cấp để tăng hạn mức và xem lịch sử gói.</p>
    </div>
    <button v-if="data && !isPro" type="button" class="btn btn-primary" :disabled="creating" @click="upgrade">
      <AppIcon name="upgrade" :size="18" />
      {{ creating ? 'Đang tạo mã...' : 'Nâng cấp gói Pro' }}
    </button>
  </section>

  <AsyncState :loading="loading" :error="error" :rows="3" @retry="run">
    <template v-if="data">
      <section class="card mb-6" aria-labelledby="current-plan">
        <div class="flex flex-wrap items-center justify-between gap-3">
          <div>
            <h2 id="current-plan" class="flex items-center gap-2 text-xl font-semibold">
              <AppIcon name="bolt" class="text-primary" />
              {{ data.current.plan_name }}
            </h2>
            <p class="mt-1 text-sm text-ink-2">
              <template v-if="data.current.ends_at">Hết hạn {{ formatDate(data.current.ends_at) }} (còn {{ data.current.days_remaining ?? 0 }} ngày)</template>
              <template v-else>Không giới hạn thời gian sử dụng</template>
            </p>
          </div>
          <div class="flex items-center gap-3">
            <span class="chip" :class="data.current.is_active ? 'chip-success' : 'chip-muted'">{{ data.current.is_active ? 'Đang hoạt động' : data.current.status }}</span>
            <button v-if="isPro" type="button" class="btn btn-muted" @click="cancelOpen = true">Hủy gói</button>
          </div>
        </div>
        <p class="mt-4 flex items-center gap-2 rounded-field bg-muted p-3 text-sm text-ink-2">
          <AppIcon name="info" :size="18" class="text-primary" />
          Khi vượt hạn mức trong ngày, các tính năng AI sẽ báo lỗi và hoạt động lại vào ngày hôm sau.
        </p>
      </section>

      <section class="card" aria-labelledby="plan-history">
        <h2 id="plan-history" class="mb-4 text-xl font-semibold">Lịch sử gói</h2>
        <p v-if="!data.history.length" class="py-6 text-center text-sm text-ink-2">Chưa có lịch sử gói.</p>
        <div v-else class="overflow-x-auto">
          <table class="data-table min-w-[520px]">
            <thead>
              <tr><th scope="col">Gói</th><th scope="col">Bắt đầu</th><th scope="col">Kết thúc</th><th scope="col">Trạng thái</th></tr>
            </thead>
            <tbody>
              <tr v-for="item in data.history" :key="item.id ?? item.plan_code">
                <td class="font-medium">{{ item.plan_name }}</td>
                <td>{{ item.starts_at ? formatDate(item.starts_at) : '-' }}</td>
                <td>{{ item.ends_at ? formatDate(item.ends_at) : '-' }}</td>
                <td><span class="chip" :class="item.is_active ? 'chip-success' : 'chip-muted'">{{ item.status }}</span></td>
              </tr>
            </tbody>
          </table>
        </div>
      </section>
    </template>
  </AsyncState>

  <ModalDialog :open="Boolean(payment)" title="Thanh toán gói Pro qua VietQR" @close="closePayment">
    <div v-if="payment" class="text-center">
      <img :src="payment.qr_url" alt="Mã QR thanh toán" class="mx-auto size-56 rounded-field border border-line bg-card" />
      <p class="mt-4 text-2xl font-bold">{{ formatNumber(payment.amount_vnd) }} đ</p>
      <dl class="mt-3 space-y-1 text-sm">
        <div><dt class="inline text-ink-2">Ngân hàng: </dt><dd class="inline font-medium">{{ payment.bank_name }}</dd></div>
        <div><dt class="inline text-ink-2">Số tài khoản: </dt><dd class="inline font-medium">{{ payment.account_number }}</dd></div>
        <div><dt class="inline text-ink-2">Nội dung chuyển khoản: </dt><dd class="inline font-mono font-medium">{{ payment.reference_code }}</dd></div>
      </dl>
      <p v-if="paymentStatus === 'pending'" class="mt-4 flex items-center justify-center gap-2 text-sm text-ink-2" role="status">
        <AppIcon name="sync" :size="18" class="animate-spin" />
        Đang chờ thanh toán...
      </p>
      <p v-else-if="paymentStatus === 'completed'" class="mt-4 rounded-field bg-success-soft p-3 text-sm text-success" role="status">Thanh toán thành công!</p>
      <p v-else class="mt-4 rounded-field bg-danger-soft p-3 text-sm text-danger" role="alert">Giao dịch không thành công ({{ paymentStatus }}).</p>
      <button type="button" class="btn btn-muted mt-5" @click="closePayment">Đóng</button>
    </div>
  </ModalDialog>

  <ConfirmDialog
    :open="cancelOpen"
    title="Hủy gói Pro"
    message="Hủy gói Pro hiện tại? Hạn mức AI của bạn sẽ trở về mức của gói miễn phí."
    confirm-label="Hủy gói"
    :busy="cancelling"
    @close="cancelOpen = false"
    @confirm="cancelSubscription"
  />
</template>
