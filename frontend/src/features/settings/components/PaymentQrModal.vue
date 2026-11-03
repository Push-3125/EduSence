<script setup lang="ts">
import type { Schemas } from '@/api/schema'
import AppIcon from '@/components/common/AppIcon.vue'
import ModalDialog from '@/components/common/ModalDialog.vue'
import { formatNumber } from '@/utils/format'

defineProps<{
  payment: Schemas['PaymentQRData'] | null
  status: string
}>()

const emit = defineEmits<{
  close: []
}>()
</script>

<template>
  <ModalDialog :open="Boolean(payment)" title="Thanh toán gói Pro qua VietQR" size="sm" @close="emit('close')">
    <div v-if="payment" class="text-center">
      <img
        :src="payment.qr_url"
        alt="Mã QR thanh toán"
        width="224"
        height="224"
        class="mx-auto size-56 rounded-field border border-line bg-card object-contain"
      />
      <p class="mt-4 text-2xl font-bold tabular-nums">{{ formatNumber(payment.amount_vnd) }} đ</p>
      <dl class="mt-3 space-y-1 text-sm">
        <div>
          <dt class="inline text-ink-2">Ngân hàng: </dt>
          <dd class="inline font-medium">{{ payment.bank_name }}</dd>
        </div>
        <div>
          <dt class="inline text-ink-2">Số tài khoản: </dt>
          <dd class="inline font-medium tabular-nums">{{ payment.account_number }}</dd>
        </div>
        <div>
          <dt class="inline text-ink-2">Nội dung chuyển khoản: </dt>
          <dd class="inline font-mono font-medium">{{ payment.reference_code }}</dd>
        </div>
      </dl>
      <p v-if="status === 'pending'" class="mt-4 flex items-center justify-center gap-2 text-xs text-ink-2" role="status">
        <AppIcon name="sync" :size="16" class="animate-spin text-primary" />
        Đang chờ xác nhận thanh toán...
      </p>
      <p v-else-if="status === 'completed'" class="mt-4 rounded-field bg-success-soft p-3 text-sm text-success" role="status">
        Thanh toán thành công!
      </p>
      <p v-else class="mt-4 rounded-field bg-danger-soft p-3 text-sm text-danger" role="alert">
        Giao dịch không thành công ({{ status }}).
      </p>
      <button type="button" class="btn btn-muted mt-5 w-full" @click="emit('close')">Đóng</button>
    </div>
  </ModalDialog>
</template>
