<script setup lang="ts">
import { onBeforeUnmount, ref } from 'vue'

import type { Schemas } from '@/api/schema'
import AppIcon from '@/components/common/AppIcon.vue'
import ModalDialog from '@/components/common/ModalDialog.vue'
import { formatNumber } from '@/utils/format'

const props = withDefaults(
  defineProps<{
    payment: Schemas['PaymentQRData'] | null
    status: string
    connectionLost?: boolean
    isExpired?: boolean
    errorMessage?: string
  }>(),
  {
    connectionLost: false,
    isExpired: false,
    errorMessage: '',
  },
)

const emit = defineEmits<{
  close: []
  retry: []
}>()

const copied = ref(false)
const copyError = ref(false)
const codeElem = ref<HTMLElement | null>(null)
let copyTimer: ReturnType<typeof setTimeout> | undefined

function selectCodeText(): void {
  if (typeof window !== 'undefined' && codeElem.value) {
    const selection = window.getSelection()
    if (selection) {
      const range = document.createRange()
      range.selectNodeContents(codeElem.value)
      selection.removeAllRanges()
      selection.addRange(range)
    }
  }
}

async function copyReferenceCode(): Promise<void> {
  if (!props.payment?.reference_code) return
  copyError.value = false
  try {
    if (typeof navigator !== 'undefined' && navigator.clipboard?.writeText) {
      await navigator.clipboard.writeText(props.payment.reference_code)
      copied.value = true
      copyError.value = false
      if (copyTimer !== undefined) clearTimeout(copyTimer)
      copyTimer = setTimeout(() => {
        copied.value = false
      }, 2000)
    } else {
      selectCodeText()
      copyError.value = true
      copied.value = false
    }
  } catch {
    selectCodeText()
    copyError.value = true
    copied.value = false
  }
}

onBeforeUnmount(() => {
  if (copyTimer !== undefined) {
    clearTimeout(copyTimer)
    copyTimer = undefined
  }
})
</script>

<template>
  <ModalDialog :open="Boolean(payment)" title="Thanh toán gói Pro qua VietQR" size="sm" @close="emit('close')">
    <div v-if="payment" class="text-center">
      <img
        :src="payment.qr_url"
        alt="Mã QR thanh toán VietQR"
        width="224"
        height="224"
        class="mx-auto size-56 rounded-field border border-line bg-card object-contain"
      />
      <p class="mt-4 text-2xl font-bold tabular-nums">{{ formatNumber(payment.amount_vnd) }} đ</p>
      <dl class="mt-3 space-y-1.5 text-sm">
        <div>
          <dt class="inline text-ink-2">Ngân hàng: </dt>
          <dd class="inline font-medium">{{ payment.bank_name }}</dd>
        </div>
        <div>
          <dt class="inline text-ink-2">Số tài khoản: </dt>
          <dd class="inline font-medium tabular-nums">{{ payment.account_number }}</dd>
        </div>
        <div class="flex items-center justify-center gap-1.5 pt-1">
          <dt class="text-ink-2">Nội dung chuyển khoản: </dt>
          <dd ref="codeElem" class="font-mono font-bold text-primary select-all">{{ payment.reference_code }}</dd>
          <button
            type="button"
            class="inline-flex items-center gap-1 rounded bg-muted px-2 py-0.5 text-xs font-medium text-ink-2 hover:text-ink transition-colors cursor-pointer"
            :title="copied ? 'Đã sao chép' : copyError ? 'Không thể tự chép - vui lòng bôi đen sao chép' : 'Sao chép mã đơn'"
            @click="copyReferenceCode"
          >
            <AppIcon :name="copied ? 'check' : copyError ? 'error_outline' : 'content_copy'" :size="14" />
            <span>{{ copied ? 'Đã chép' : copyError ? 'Lỗi sao chép' : 'Sao chép' }}</span>
          </button>
        </div>
      </dl>

      <!-- Status Alerts & Feedback -->
      <!-- 1. Connection Lost Warning -->
      <div v-if="connectionLost && status === 'pending' && !isExpired" class="mt-4 rounded-field bg-amber-500/10 p-3 text-left text-xs text-amber-700 dark:text-amber-300" role="alert">
        <div class="flex items-start gap-2">
          <AppIcon name="warning" :size="16" class="mt-0.5 shrink-0 text-amber-600 dark:text-amber-400" />
          <p>
            Mất kết nối với máy chủ. Đơn thanh toán của bạn vẫn còn hiệu lực. Hệ thống sẽ tự động thử lại khi có kết nối.
          </p>
        </div>
      </div>

      <!-- 2. Expired Polling Warning -->
      <div v-else-if="isExpired || status === 'expired'" class="mt-4 rounded-field bg-amber-500/10 p-3 text-left text-xs text-amber-700 dark:text-amber-300" role="alert">
        <div class="flex items-start gap-2">
          <AppIcon name="warning" :size="16" class="mt-0.5 shrink-0 text-amber-600 dark:text-amber-400" />
          <div class="flex-1">
            <p>
              Chưa nhận được thanh toán. Nếu bạn đã chuyển tiền, hãy liên hệ hỗ trợ kèm mã đơn <span class="font-mono font-bold">{{ payment.reference_code }}</span>.
            </p>
            <button
              type="button"
              class="mt-2 inline-flex items-center gap-1 rounded bg-amber-600 px-2.5 py-1 text-xs font-medium text-white hover:bg-amber-700 transition-colors cursor-pointer"
              @click="emit('retry')"
            >
              <AppIcon name="sync" :size="14" />
              <span>Kiểm tra lại</span>
            </button>
          </div>
        </div>
      </div>

      <!-- 3. Pending Spinner -->
      <p v-else-if="status === 'pending'" class="mt-4 flex items-center justify-center gap-2 text-xs text-ink-2" role="status">
        <AppIcon name="sync" :size="16" class="animate-spin text-primary" />
        Đang chờ xác nhận thanh toán...
      </p>

      <!-- 4. Completed Success -->
      <p v-else-if="status === 'completed'" class="mt-4 rounded-field bg-success-soft p-3 text-sm text-success font-medium" role="status">
        Thanh toán thành công!
      </p>

      <!-- 5. Needs Review Notice -->
      <div v-else-if="status === 'needs_review'" class="mt-4 rounded-field bg-primary-soft p-3 text-left text-xs text-ink" role="alert">
        <p>
          Chúng tôi đã nhận được giao dịch và đang kiểm tra. Vui lòng chưa chuyển thêm, chúng tôi sẽ liên hệ nếu cần bổ sung.
        </p>
      </div>

      <!-- 6. Other Final States / Errors (neutral message, never empty, no internal details) -->
      <div v-else class="mt-4 rounded-field bg-danger-soft p-3 text-left text-xs text-danger" role="alert">
        <p>
          {{ errorMessage || `Chưa xác nhận được thanh toán. Nếu bạn đã chuyển tiền, hãy liên hệ hỗ trợ kèm mã đơn ${payment.reference_code}.` }}
        </p>
      </div>

      <button type="button" class="btn btn-muted mt-5 w-full cursor-pointer" @click="emit('close')">Đóng</button>
    </div>
  </ModalDialog>
</template>
