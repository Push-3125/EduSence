<script setup lang="ts">
import { computed, ref } from 'vue'
import { useRouter } from 'vue-router'

import { apiRequest } from '@/api/client'
import AppIcon from '@/components/common/AppIcon.vue'
import CardHeader from '@/components/common/CardHeader.vue'
import IconField from '@/components/common/IconField.vue'
import PasswordField from '@/components/common/PasswordField.vue'
import PasswordRuleList from '@/components/common/PasswordRuleList.vue'
import SettingsHeader from '@/components/common/SettingsHeader.vue'
import ToggleSwitch from '@/components/common/ToggleSwitch.vue'
import { useToast } from '@/composables/useToast'
import { useAuthStore } from '@/stores/auth'
import { errorMessage, formatDate } from '@/utils/format'
import { isStrongPassword, passwordRules } from '@/utils/password'

const STRENGTH_LABELS = ['Yếu', 'Yếu', 'Trung bình', 'Mạnh', 'Rất mạnh']
const TWO_FACTOR_METHODS = [
  { icon: 'phonelink_lock', title: 'Ứng dụng xác thực', text: 'Google Authenticator / Microsoft Authenticator' },
  { icon: 'pin', title: 'Mã dự phòng (Backup Codes)', text: 'Sử dụng khi mất điện thoại hoặc không có sóng' },
]

const router = useRouter()
const auth = useAuthStore()
const toast = useToast()

const token = ref('')
const password = ref('')
const confirmPassword = ref('')
const sending = ref(false)
const codeSent = ref(false)
const saving = ref(false)
const error = ref('')
const twoFactor = ref(false)

const strength = computed(() => passwordRules(password.value).filter((rule) => rule.passed).length)
const mismatch = computed(() => (confirmPassword.value && confirmPassword.value !== password.value ? 'Mật khẩu xác nhận không khớp.' : ''))
const canSave = computed(() => Boolean(token.value) && isStrongPassword(password.value) && password.value === confirmPassword.value)

async function sendCode(): Promise<void> {
  if (!auth.user) return
  sending.value = true
  error.value = ''
  try {
    await apiRequest('/api/v1/auth/password-reset/request', 'post', { body: { email: auth.user.email } })
    codeSent.value = true
    toast.success('Đã gửi mã xác nhận đến email của bạn.')
  } catch (caught) {
    error.value = errorMessage(caught)
  } finally {
    sending.value = false
  }
}

async function changePassword(): Promise<void> {
  if (!canSave.value) return
  saving.value = true
  error.value = ''
  try {
    await apiRequest('/api/v1/auth/password-reset/confirm', 'post', {
      body: { token: token.value, new_password: password.value },
    })
    token.value = ''
    password.value = ''
    confirmPassword.value = ''
    codeSent.value = false
    toast.success('Đã cập nhật mật khẩu.')
  } catch (caught) {
    error.value = errorMessage(caught)
  } finally {
    saving.value = false
  }
}

async function logout(): Promise<void> {
  await auth.logout()
  await router.push({ name: 'login' })
}
</script>

<template>
  <SettingsHeader crumb="Bảo mật & mật khẩu" title="Bảo mật & mật khẩu" description="Quản lý mật khẩu, phương thức xác thực và kiểm soát phiên đăng nhập bảo vệ tài khoản sinh viên" />

  <section class="card mb-8 !p-8" aria-labelledby="password-title">
    <CardHeader icon="lock_reset" title="Đổi mật khẩu" subtitle="Nên sử dụng mật khẩu mạnh và không chia sẻ cho người khác" heading-id="password-title">
      <span v-if="codeSent" class="chip chip-success py-1">Đã gửi mã đến email</span>
    </CardHeader>
    <form class="space-y-4" @submit.prevent="changePassword">
      <div>
        <IconField id="security-token" label="Mã xác nhận từ email" icon="pin">
          <input id="security-token" v-model.trim="token" class="field-input" autocomplete="one-time-code" placeholder="Nhập mã xác nhận" required />
        </IconField>
        <div class="mt-2 flex flex-wrap items-center gap-3 text-xs text-ink-2">
          <button type="button" class="btn btn-soft !min-h-8" :disabled="sending" @click="sendCode">{{ sending ? 'Đang gửi...' : codeSent ? 'Gửi lại mã' : 'Gửi mã đến email' }}</button>
          Mã được gửi đến {{ auth.user?.email }}
        </div>
      </div>
      <PasswordField id="security-password" v-model="password" label="Mật khẩu mới" placeholder="Nhập mật khẩu mới an toàn" autocomplete="new-password" />
      <PasswordField id="security-confirm" v-model="confirmPassword" label="Xác nhận mật khẩu mới" placeholder="Nhập lại mật khẩu mới" autocomplete="new-password" :error="mismatch" />

      <div class="rounded-field bg-muted p-4">
        <div class="flex flex-wrap items-center justify-between gap-2 text-sm font-medium">
          <p>Mức độ an toàn: <span :class="strength === 4 ? 'text-success' : 'text-ink-2'">{{ STRENGTH_LABELS[strength] }} ({{ strength }}/4)</span></p>
          <span v-if="strength === 4" class="flex items-center gap-1 text-xs text-success"><AppIcon name="verified" :size="16" />Đạt chuẩn EduSense</span>
        </div>
        <div class="mt-2 grid grid-cols-4 gap-1.5" aria-hidden="true">
          <span v-for="index in 4" :key="index" class="h-1.5 rounded-full" :class="index <= strength ? 'bg-success' : 'bg-line'" />
        </div>
        <PasswordRuleList class="mt-3" :password="password" />
      </div>

      <p v-if="error" class="rounded-field bg-danger-soft p-3 text-sm text-danger" role="alert">{{ error }}</p>

      <div class="flex flex-wrap items-center justify-between gap-3">
        <button type="submit" class="btn btn-primary min-h-11" :disabled="saving || !canSave">
          <AppIcon name="check" :size="18" />
          {{ saving ? 'Đang cập nhật...' : 'Cập nhật mật khẩu' }}
        </button>
        <RouterLink to="/forgot-password" class="text-sm font-medium text-primary-strong hover:underline">Quên mật khẩu?</RouterLink>
      </div>
    </form>
  </section>

  <section class="card mb-8 !p-8" aria-labelledby="session-title">
    <CardHeader icon="devices" title="Phiên đăng nhập & Thiết bị" subtitle="Quản lý các thiết bị được cấp quyền truy cập tài khoản" heading-id="session-title">
      <button type="button" class="btn !min-h-8 border border-line !text-xs text-ink-2" disabled title="Chưa khả dụng"><AppIcon name="logout" :size="16" />Đăng xuất tất cả thiết bị khác</button>
    </CardHeader>
    <div class="flex items-start gap-4">
      <AppIcon name="laptop_mac" class="text-primary" />
      <div class="min-w-0 flex-1 text-sm">
        <p class="flex flex-wrap items-center gap-2 font-semibold">Trình duyệt này <span class="chip chip-success"><span class="size-1.5 rounded-full bg-success" />Thiết bị này</span></p>
        <p class="break-all text-xs text-ink-2">{{ auth.user?.email }}<template v-if="auth.user"> • Tài khoản tạo ngày {{ formatDate(auth.user.created_at) }}</template></p>
        <p class="text-xs font-medium text-success">Đang hoạt động trực tuyến</p>
      </div>
    </div>
    <p class="mt-4 rounded-field bg-muted p-3 text-xs text-ink-2">Danh sách các thiết bị khác chưa khả dụng.</p>
  </section>

  <section class="card mb-8 border border-line !p-8" aria-labelledby="twofa-title">
    <CardHeader icon="shield" title="Xác thực hai bước (2FA)" subtitle="Chưa khả dụng" heading-id="twofa-title">
      <ToggleSwitch v-model="twoFactor" label="Bật xác thực hai bước" disabled />
    </CardHeader>
    <ul class="space-y-5">
      <li v-for="method in TWO_FACTOR_METHODS" :key="method.title" class="flex items-start gap-4">
        <AppIcon :name="method.icon" class="text-primary" />
        <div class="min-w-0 flex-1 text-sm">
          <p class="font-semibold">{{ method.title }}</p>
          <p class="text-xs text-ink-2">{{ method.text }}</p>
        </div>
        <span class="chip chip-muted">Chưa khả dụng</span>
      </li>
      <li class="flex items-start gap-4">
        <AppIcon name="mail" class="text-primary" />
        <div class="min-w-0 flex-1 text-sm">
          <p class="font-semibold">Email khôi phục tài khoản</p>
          <p class="text-xs break-all text-ink-2">{{ auth.user?.email }}</p>
        </div>
        <span class="chip" :class="auth.user?.is_email_verified ? 'chip-success' : 'chip-muted'">{{ auth.user?.is_email_verified ? 'Đã xác minh' : 'Chưa xác minh' }}</span>
      </li>
    </ul>
  </section>

  <section class="card mb-8 !p-8" aria-labelledby="history-title">
    <CardHeader icon="history_edu" title="Lịch sử an toàn gần đây" heading-id="history-title" />
    <p class="py-4 text-center text-sm text-ink-2">Chưa khả dụng. Máy chủ chưa cung cấp nhật ký bảo mật cho sinh viên.</p>
  </section>

  <section id="danger" class="card scroll-mt-24 border border-danger-soft !p-8" aria-labelledby="danger-title">
    <CardHeader icon="warning" title="Vùng nguy hiểm" subtitle="Các thao tác ảnh hưởng trực tiếp đến tài khoản của bạn" heading-id="danger-title" />
    <div class="flex flex-wrap items-center gap-3 border-b border-line pb-4">
      <p class="min-w-0 flex-1 basis-56 text-sm">Đăng xuất khỏi thiết bị này</p>
      <button type="button" class="btn btn-muted !text-danger" @click="logout"><AppIcon name="logout" :size="18" />Đăng xuất</button>
    </div>
    <div class="flex flex-wrap items-center gap-3 pt-4">
      <div class="min-w-0 flex-1 basis-56 text-sm">
        <p>Xóa tài khoản</p>
        <p class="text-xs text-ink-2">Chưa khả dụng</p>
      </div>
      <button type="button" class="btn btn-danger" disabled title="Chưa khả dụng"><AppIcon name="delete_forever" :size="18" />Xóa tài khoản</button>
    </div>
  </section>
</template>
