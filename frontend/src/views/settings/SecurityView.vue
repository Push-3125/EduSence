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
import UnavailableFeaturesCollapsible from '@/features/settings/components/UnavailableFeaturesCollapsible.vue'
import { useAuthStore } from '@/stores/auth'
import { errorMessage, extractFieldErrors, formatDate } from '@/utils/format'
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
const fieldErrors = ref<Record<string, string>>({})
const twoFactor = ref(false)

const strength = computed(() => passwordRules(password.value).filter((rule) => rule.passed).length)
const mismatch = computed(() =>
  confirmPassword.value && confirmPassword.value !== password.value ? 'Mật khẩu xác nhận không khớp.' : '',
)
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
  fieldErrors.value = {}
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
    fieldErrors.value = extractFieldErrors(caught)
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
  <SettingsHeader
    crumb="Bảo mật & mật khẩu"
    title="Bảo mật & mật khẩu"
    description="Quản lý mật khẩu, phương thức xác thực và kiểm soát phiên đăng nhập bảo vệ tài khoản sinh viên"
  />

  <section class="card mb-6" aria-labelledby="password-title">
    <CardHeader
      icon="lock_reset"
      title="Đổi mật khẩu"
      subtitle="Nên sử dụng mật khẩu mạnh và không chia sẻ cho người khác"
      heading-id="password-title"
    >
      <span v-if="codeSent" class="chip chip-success py-1">Đã gửi mã đến email</span>
    </CardHeader>
    <form class="space-y-4" @submit.prevent="changePassword">
      <div>
        <IconField id="security-token" label="Mã xác nhận từ email" icon="pin" :error="fieldErrors.token">
          <input
            id="security-token"
            v-model.trim="token"
            class="field-input"
            autocomplete="one-time-code"
            placeholder="Nhập mã xác nhận"
            required
          />
        </IconField>
        <div class="mt-2 flex flex-wrap items-center gap-3 text-xs text-ink-2">
          <button type="button" class="btn btn-soft btn-sm" :disabled="sending" @click="sendCode">
            {{ sending ? 'Đang gửi...' : codeSent ? 'Gửi lại mã' : 'Gửi mã đến email' }}
          </button>
          Mã được gửi đến {{ auth.user?.email }}
        </div>
      </div>
      <PasswordField
        id="security-password"
        v-model="password"
        label="Mật khẩu mới"
        placeholder="Nhập mật khẩu mới an toàn"
        autocomplete="new-password"
        :error="fieldErrors.new_password"
      />
      <PasswordField
        id="security-confirm"
        v-model="confirmPassword"
        label="Xác nhận mật khẩu mới"
        placeholder="Nhập lại mật khẩu mới"
        autocomplete="new-password"
        :error="mismatch"
      />

      <div class="rounded-2xl border-2 border-line bg-muted/50 p-4">
        <div class="flex flex-wrap items-center justify-between gap-2 text-xs font-extrabold">
          <p>
            Mức độ an toàn:
            <span :class="strength === 4 ? 'text-success' : 'text-ink-2'">{{ STRENGTH_LABELS[strength] }} ({{ strength }}/4)</span>
          </p>
          <span v-if="strength === 4" class="flex items-center gap-1 text-xs font-extrabold text-success">
            <AppIcon name="verified" :size="15" />Đạt chuẩn EduSense
          </span>
        </div>
        <div class="mt-2 grid grid-cols-4 gap-1.5" aria-hidden="true">
          <span v-for="index in 4" :key="index" class="h-2 rounded-full" :class="index <= strength ? 'bg-success' : 'bg-line'" />
        </div>
        <PasswordRuleList class="mt-3" :password="password" />
      </div>

      <p v-if="error" class="rounded-2xl border-2 border-danger/30 bg-danger-soft p-3 text-xs font-semibold text-danger" role="alert">{{ error }}</p>

      <div class="flex flex-wrap items-center justify-between gap-3">
        <button type="submit" class="btn btn-primary" :disabled="saving || !canSave">
          <AppIcon name="check" :size="18" />{{ saving ? 'Đang cập nhật...' : 'Cập nhật mật khẩu' }}
        </button>
        <RouterLink to="/forgot-password" class="text-xs font-extrabold text-primary-strong hover:underline">Quên mật khẩu?</RouterLink>
      </div>
    </form>
  </section>

  <section class="card mb-6" aria-labelledby="session-title">
    <CardHeader
      icon="devices"
      title="Phiên đăng nhập hiện tại"
      subtitle="Thiết bị đang truy cập tài khoản của bạn"
      heading-id="session-title"
    />
    <div class="flex flex-wrap items-center justify-between gap-4 rounded-2xl border-2 border-line bg-muted/40 p-4">
      <div class="flex items-start gap-3">
        <span class="flex size-10 items-center justify-center rounded-2xl bg-primary-soft text-primary">
          <AppIcon name="laptop_mac" :size="20" />
        </span>
        <div class="min-w-0 flex-1 text-sm">
          <p class="flex flex-wrap items-center gap-2 font-extrabold text-ink">
            Trình duyệt này
            <span class="chip chip-success"><span class="size-1.5 rounded-full bg-success" />Thiết bị này</span>
          </p>
          <p class="break-all text-xs font-semibold text-ink-2">
            {{ auth.user?.email }}<template v-if="auth.user"> • Tài khoản tạo ngày {{ formatDate(auth.user.created_at) }}</template>
          </p>
          <p class="text-xs font-bold text-success">Đang hoạt động trực tuyến</p>
        </div>
      </div>
      <button type="button" class="btn btn-muted btn-sm text-danger" @click="logout">
        <AppIcon name="logout" :size="16" />Đăng xuất thiết bị này
      </button>
    </div>
  </section>

  <UnavailableFeaturesCollapsible
    title="Tính năng bảo mật nâng cao (2FA, quản lý thiết bị & xóa tài khoản)"
    subtitle="Xem danh sách các tính năng đang chờ hỗ trợ từ máy chủ"
  >
    <div class="space-y-4">
      <div class="flex flex-wrap items-center justify-between gap-3 border-b border-line pb-4">
        <div>
          <p class="text-sm font-semibold">Quản lý các thiết bị khác</p>
          <p class="text-xs text-ink-2">Danh sách thiết bị khác và đăng xuất từ xa hiện chưa khả dụng.</p>
        </div>
        <button type="button" class="btn btn-muted btn-sm" disabled title="Chưa khả dụng">
          <AppIcon name="logout" :size="15" />Đăng xuất tất cả thiết bị khác
        </button>
      </div>

      <div class="border-b border-line pb-4">
        <div class="mb-3 flex items-center justify-between gap-3">
          <div>
            <p class="text-sm font-semibold">Xác thực hai bước (2FA)</p>
            <p class="text-xs text-ink-2">Bảo vệ bổ sung qua ứng dụng xác thực và mã dự phòng</p>
          </div>
          <ToggleSwitch v-model="twoFactor" label="Bật xác thực hai bước" disabled />
        </div>
        <ul class="space-y-3">
          <li v-for="method in TWO_FACTOR_METHODS" :key="method.title" class="flex items-start gap-3 text-xs">
            <AppIcon :name="method.icon" class="text-primary" :size="18" />
            <div class="min-w-0 flex-1">
              <p class="font-semibold text-ink">{{ method.title }}</p>
              <p class="text-ink-2">{{ method.text }}</p>
            </div>
            <span class="chip chip-muted">Chưa khả dụng</span>
          </li>
        </ul>
      </div>

      <div class="border-b border-line pb-4">
        <p class="text-sm font-semibold">Lịch sử an toàn gần đây</p>
        <p class="text-xs text-ink-2">Chưa khả dụng. Máy chủ chưa cung cấp nhật ký bảo mật cho sinh viên.</p>
      </div>

      <div id="danger" class="flex flex-wrap items-center justify-between gap-3 pt-1">
        <div>
          <p class="text-sm font-semibold text-danger">Xóa tài khoản</p>
          <p class="text-xs text-ink-2">Chưa khả dụng trên tự phục vụ</p>
        </div>
        <button type="button" class="btn btn-danger btn-sm" disabled title="Chưa khả dụng">
          <AppIcon name="delete_forever" :size="15" />Xóa tài khoản
        </button>
      </div>
    </div>
  </UnavailableFeaturesCollapsible>
</template>
