<script setup lang="ts">
import { computed, onBeforeUnmount, onMounted, ref } from 'vue'

import { ApiError, apiRequest } from '@/api/client'
import type { Schemas } from '@/api/schema'
import AppIcon from '@/components/common/AppIcon.vue'
import AsyncState from '@/components/common/AsyncState.vue'
import CardHeader from '@/components/common/CardHeader.vue'
import ConfirmDialog from '@/components/common/ConfirmDialog.vue'
import ProgressBar from '@/components/common/ProgressBar.vue'
import SettingsHeader from '@/components/common/SettingsHeader.vue'
import { useAsync } from '@/composables/useAsync'
import { useToast } from '@/composables/useToast'
import PaymentQrModal from '@/features/settings/components/PaymentQrModal.vue'
import { formatBytes, formatDate, formatRelative } from '@/utils/format'

const POLL_INTERVAL_MS = 5000
const MAX_POLL_DURATION_MS = 15 * 60 * 1000 // 15 minutes timeout
const MAX_CONSECUTIVE_FAILURES = 5

const toast = useToast()

const { data, loading, error, run } = useAsync(async () => {
  const [current, history, documents, conversations, banks, plans] = await Promise.all([
    apiRequest('/api/v1/subscriptions/current', 'get'),
    apiRequest('/api/v1/subscriptions/history', 'get'),
    apiRequest('/api/v1/documents', 'get', { query: { limit: 100 } }),
    apiRequest('/api/v1/chat/conversations', 'get', { query: { limit: 100 } }),
    apiRequest('/api/v1/question-banks', 'get', { query: { limit: 100 } }),
    apiRequest('/api/v1/study-plans', 'get', { query: { limit: 100 } }),
  ])
  return {
    current: current.data,
    history: history.data,
    documents: documents.data,
    conversations: conversations.data,
    banks: banks.data,
    plans: plans.data,
  }
})

const isPro = computed(() => data.value?.current.plan_code === 'pro' && data.value.current.is_active)
const usedBytes = computed(() => (data.value?.documents.items ?? []).reduce((total, doc) => total + doc.file_size_bytes, 0))
const readyDocuments = computed(() => (data.value?.documents.items ?? []).filter((doc) => doc.status === 'embedded').length)
const features = computed(() => {
  const value = data.value
  const items = [
    { icon: 'chat', title: 'Trợ lý giải bài & Hỏi đáp', text: 'Các cuộc trò chuyện với trợ lý AI', count: value?.conversations.total ?? 0, unit: 'cuộc trò chuyện' },
    { icon: 'quiz', title: 'Sinh câu hỏi ôn thi', text: 'Bộ câu hỏi đã lưu trong ngân hàng', count: value?.banks.length ?? 0, unit: 'bộ câu hỏi' },
    { icon: 'menu_book', title: 'Tài liệu cho AI', text: 'Tài liệu đã sẵn sàng để hỏi và tóm tắt', count: readyDocuments.value, unit: 'tài liệu' },
    { icon: 'event_note', title: 'Lập kế hoạch học tập', text: 'Kế hoạch học tập đã tạo', count: value?.plans.length ?? 0, unit: 'kế hoạch' },
  ]
  const max = Math.max(1, ...items.map((item) => item.count))
  return items.map((item) => ({ ...item, share: (item.count / max) * 100 }))
})
const recentConversations = computed(() => data.value?.conversations.items.slice(0, 4) ?? [])

const payment = ref<Schemas['PaymentQRData'] | null>(null)
const paymentStatus = ref('')
const creating = ref(false)
const connectionLost = ref(false)
const isExpired = ref(false)
const pollingError = ref('')

let activePaymentId: string | null = null
let pollTimeoutId: ReturnType<typeof setTimeout> | undefined
const inFlightPaymentIds = new Set<string>()
let consecutiveFailures = 0
let pollStartTime = 0

function stopPolling(): void {
  if (pollTimeoutId !== undefined) {
    clearTimeout(pollTimeoutId)
    pollTimeoutId = undefined
  }
}

function scheduleNextPoll(delayMs: number): void {
  stopPolling()
  if (!payment.value || paymentStatus.value !== 'pending' || isExpired.value) {
    return
  }
  pollTimeoutId = setTimeout(checkPayment, delayMs)
}

async function upgrade(): Promise<void> {
  creating.value = true
  try {
    const response = await apiRequest('/api/v1/payments/create-qr', 'post', { body: { plan_code: 'pro' } })
    stopPolling()
    payment.value = response.data
    paymentStatus.value = response.data.status || 'pending'
    connectionLost.value = false
    isExpired.value = false
    pollingError.value = ''
    consecutiveFailures = 0
    pollStartTime = Date.now()
    activePaymentId = response.data.payment_id

    scheduleNextPoll(POLL_INTERVAL_MS)
  } catch (caught) {
    toast.error(caught)
  } finally {
    creating.value = false
  }
}

async function checkPayment(): Promise<void> {
  const currentId = activePaymentId
  // Concurrency guard: if modal was closed or payment changed, do nothing
  if (!payment.value || payment.value.payment_id !== currentId) {
    return
  }

  // Skip starting a new request if one is already in-flight for this payment
  if (inFlightPaymentIds.has(currentId)) {
    return
  }

  // Do not poll if the browser tab is hidden
  if (typeof document !== 'undefined' && document.hidden) {
    return
  }

  inFlightPaymentIds.add(currentId)
  try {
    const response = await apiRequest('/api/v1/payments/{payment_id}/status', 'get', {
      path: { payment_id: currentId },
      timeoutMs: 10000,
    })

    // Re-verify guard after await
    if (!payment.value || payment.value.payment_id !== currentId) {
      return
    }

    consecutiveFailures = 0
    connectionLost.value = false

    const newStatus = response.data.status

    if (newStatus === 'completed') {
      stopPolling()
      paymentStatus.value = 'completed'
      isExpired.value = false
      toast.success('Thanh toán thành công. Gói Pro đã được kích hoạt.')
      await run()
      return
    }

    if (newStatus === 'needs_review' || newStatus === 'failed' || newStatus === 'refunded') {
      stopPolling()
      paymentStatus.value = newStatus
      isExpired.value = false
      return
    }

    // Still pending
    paymentStatus.value = newStatus

    // Polling duration limit (15 minutes): checked AFTER the status call (one final check)
    if (Date.now() - pollStartTime >= MAX_POLL_DURATION_MS) {
      isExpired.value = true
      // Keep isExpired separate from paymentStatus; do NOT set paymentStatus.value = 'expired'
      stopPolling()
      return
    }

    // Still pending and within duration limit: schedule next poll
    scheduleNextPoll(POLL_INTERVAL_MS)
  } catch (caught: unknown) {
    if (!payment.value || payment.value.payment_id !== currentId) {
      return
    }

    const errStatus = caught instanceof ApiError
      ? caught.status
      : (typeof caught === 'object' && caught !== null && 'status' in caught
        ? Number((caught as { status: unknown }).status)
        : undefined)

    const isTerminal4xx = errStatus === 401 || errStatus === 403 || errStatus === 404

    if (isTerminal4xx) {
      // Terminal 4xx (401/403/404): abort polling, show fixed message with reference_code, DO NOT expose caught.message
      stopPolling()
      const refCode = payment.value?.reference_code || ''
      pollingError.value = refCode
        ? `Giao dịch không hợp lệ hoặc đã bị hủy. Vui lòng thử lại hoặc liên hệ hỗ trợ kèm mã đơn ${refCode}.`
        : 'Giao dịch không hợp lệ hoặc đã bị hủy. Vui lòng thử lại hoặc liên hệ hỗ trợ.'
      paymentStatus.value = 'error'
      return
    }

    // 408, 429, 5xx, or network errors: retry
    consecutiveFailures++
    if (consecutiveFailures >= MAX_CONSECUTIVE_FAILURES) {
      connectionLost.value = true
    }
    scheduleNextPoll(POLL_INTERVAL_MS)
  } finally {
    inFlightPaymentIds.delete(currentId)
  }
}

function handleVisibilityChange(): void {
  if (typeof document === 'undefined') return
  // If a request is already in-flight for the active payment, ignore visibilitychange
  if (activePaymentId && inFlightPaymentIds.has(activePaymentId)) return
  if (!document.hidden && payment.value && paymentStatus.value === 'pending' && !isExpired.value) {
    // Immediate status check when user switches back to tab
    checkPayment()
  }
}

function retryPolling(): void {
  if (!payment.value) return
  stopPolling()
  pollStartTime = Date.now()
  isExpired.value = false
  connectionLost.value = false
  consecutiveFailures = 0
  pollingError.value = ''
  paymentStatus.value = 'pending'
  checkPayment()
}

function closePayment(): void {
  stopPolling()
  payment.value = null
  paymentStatus.value = ''
  activePaymentId = null
  connectionLost.value = false
  isExpired.value = false
  pollingError.value = ''
  consecutiveFailures = 0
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

onMounted(() => {
  run()
  if (typeof document !== 'undefined') {
    document.addEventListener('visibilitychange', handleVisibilityChange)
  }
})

onBeforeUnmount(() => {
  stopPolling()
  if (typeof document !== 'undefined') {
    document.removeEventListener('visibilitychange', handleVisibilityChange)
  }
})
</script>

<template>
  <SettingsHeader
    crumb="Hạn mức sử dụng AI"
    title="Hạn mức sử dụng AI"
    description="Theo dõi gói đang dùng, dung lượng tài liệu và lịch sử sử dụng trợ lý học tập"
  >
    <template v-if="data">
      <span class="chip py-1.5"><AppIcon name="bolt" :size="15" />{{ data.current.plan_name }}</span>
      <button v-if="!isPro" type="button" class="btn btn-primary" :disabled="creating" @click="upgrade">
        <AppIcon name="upload" :size="18" />{{ creating ? 'Đang tạo mã...' : 'Tăng hạn mức' }}
      </button>
      <button v-else type="button" class="btn btn-muted" @click="cancelOpen = true">Hủy gói</button>
    </template>
  </SettingsHeader>

  <AsyncState :loading="loading" :error="error" :rows="3" @retry="run">
    <template v-if="data">
      <div class="grid gap-5 md:grid-cols-2">
        <section class="card flex flex-col" aria-labelledby="stat-plan">
          <div class="flex items-start gap-2.5">
            <span class="flex size-10 items-center justify-center rounded-2xl bg-primary-soft text-primary">
              <AppIcon name="calendar_month" :size="20" />
            </span>
            <div class="min-w-0 flex-1">
              <h2 id="stat-plan" class="text-base font-extrabold text-ink">Gói hiện tại</h2>
              <p class="text-xs font-medium text-ink-2">Thời hạn sử dụng</p>
            </div>
            <span class="chip" :class="data.current.is_active ? 'chip-success' : 'chip-muted'">
              {{ data.current.is_active ? 'Hoạt động' : data.current.status }}
            </span>
          </div>
          <p class="mt-4 text-2xl font-extrabold text-primary">{{ data.current.plan_name }}</p>
          <p class="mt-auto flex items-center gap-1 pt-2 text-xs font-semibold text-ink-2 tabular-nums">
            <AppIcon name="event_repeat" :size="14" />
            <template v-if="data.current.ends_at">
              Đến {{ formatDate(data.current.ends_at) }} (còn {{ data.current.days_remaining ?? 0 }} ngày)
            </template>
            <template v-else>Không giới hạn thời gian</template>
          </p>
        </section>

        <section class="card flex flex-col" aria-labelledby="stat-storage">
          <div class="flex items-start gap-2.5">
            <span class="flex size-10 items-center justify-center rounded-2xl bg-primary-soft text-primary">
              <AppIcon name="cloud_upload" :size="20" />
            </span>
            <div class="min-w-0 flex-1">
              <h2 id="stat-storage" class="text-base font-extrabold text-ink">Tải tài liệu</h2>
              <p class="text-xs font-medium text-ink-2">Dung lượng đã dùng</p>
            </div>
          </div>
          <p class="mt-4 text-2xl font-extrabold text-ink tabular-nums">{{ formatBytes(usedBytes) }}</p>
          <p class="mt-auto flex items-center gap-1 pt-2 text-xs font-semibold text-ink-2 tabular-nums">
            <AppIcon name="verified" :size="14" />
            {{ data.documents.total }} tệp • Hỗ trợ PDF, DOCX, ảnh
            <template v-if="data.documents.total > 100">(tính trên 100 tệp gần nhất)</template>
          </p>
        </section>
      </div>

      <section class="card mt-6" aria-labelledby="distribution-title">
        <CardHeader
          icon="pie_chart"
          title="Tài nguyên học tập đã tạo"
          subtitle="Thống kê dữ liệu thực tế bạn đã tạo với từng dịch vụ học tập"
          heading-id="distribution-title"
        />
        <div class="grid gap-x-8 gap-y-5 md:grid-cols-2">
          <div v-for="feature in features" :key="feature.title">
            <div class="mb-2 flex items-start gap-3">
              <AppIcon :name="feature.icon" class="text-primary" />
              <div class="min-w-0 flex-1">
                <p class="text-sm font-semibold">{{ feature.title }}</p>
                <p class="text-xs text-ink-2">{{ feature.text }}</p>
              </div>
              <p class="text-right text-xs font-semibold text-primary-strong tabular-nums">
                {{ feature.count }} {{ feature.unit }}
              </p>
            </div>
            <ProgressBar :value="feature.share" :label="feature.title" />
          </div>
        </div>
      </section>

      <div class="mt-6 grid items-start gap-6 lg:grid-cols-2">
        <section class="card" aria-labelledby="recent-title">
          <CardHeader
            icon="history"
            title="Lịch sử phiên AI gần nhất"
            subtitle="Các cuộc trò chuyện với trợ lý học tập"
            heading-id="recent-title"
          >
            <RouterLink to="/chat" class="inline-flex items-center gap-1 text-xs font-semibold text-primary hover:underline">
              Xem toàn bộ <AppIcon name="arrow_forward" :size="15" />
            </RouterLink>
          </CardHeader>
          <p v-if="!recentConversations.length" class="py-6 text-center text-sm text-ink-2">Chưa có phiên AI nào.</p>
          <ul v-else class="space-y-2">
            <li
              v-for="conversation in recentConversations"
              :key="conversation.id"
              class="flex items-center gap-3 rounded-field border border-line bg-muted/50 p-3"
            >
              <AppIcon name="chat_bubble" class="text-primary" :size="18" />
              <div class="min-w-0 flex-1">
                <p class="truncate text-sm font-semibold">{{ conversation.title || 'Cuộc trò chuyện' }}</p>
                <p class="text-xs text-ink-2 tabular-nums">
                  {{ formatRelative(conversation.updated_at) }} • {{ conversation.message_count ?? 0 }} tin nhắn
                </p>
              </div>
            </li>
          </ul>
          <p class="mt-4 flex items-center gap-1 text-xs text-ink-2">
            <AppIcon name="sync" :size="14" class="text-primary" />Hạn mức AI được tính lại theo ngày trên máy chủ
          </p>
        </section>

        <section class="card" aria-labelledby="plan-history">
          <CardHeader icon="receipt_long" title="Lịch sử gói" heading-id="plan-history" />
          <p v-if="!data.history.length" class="py-6 text-center text-sm text-ink-2">Chưa có lịch sử gói.</p>
          <div v-else class="overflow-x-auto">
            <table class="data-table min-w-[440px]">
              <thead>
                <tr>
                  <th scope="col">Gói</th>
                  <th scope="col">Bắt đầu</th>
                  <th scope="col">Kết thúc</th>
                  <th scope="col">Trạng thái</th>
                </tr>
              </thead>
              <tbody>
                <tr v-for="item in data.history" :key="item.id ?? item.plan_code">
                  <td class="font-medium">{{ item.plan_name }}</td>
                  <td class="tabular-nums">{{ item.starts_at ? formatDate(item.starts_at) : '-' }}</td>
                  <td class="tabular-nums">{{ item.ends_at ? formatDate(item.ends_at) : '-' }}</td>
                  <td>
                    <span class="chip" :class="item.is_active ? 'chip-success' : 'chip-muted'">{{ item.status }}</span>
                  </td>
                </tr>
              </tbody>
            </table>
          </div>
        </section>
      </div>
    </template>
  </AsyncState>

  <PaymentQrModal
    :payment="payment"
    :status="paymentStatus"
    :connection-lost="connectionLost"
    :is-expired="isExpired"
    :error-message="pollingError"
    @close="closePayment"
    @retry="retryPolling"
  />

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
