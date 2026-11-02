<script setup lang="ts">
import { computed, ref } from 'vue'

import { apiRequest } from '@/api/client'
import AppIcon from '@/components/common/AppIcon.vue'
import PasswordField from '@/components/common/PasswordField.vue'
import { useAuthStore } from '@/stores/auth'
import { errorMessage } from '@/utils/format'
import { isStrongPassword, passwordRules } from '@/utils/password'

const STEPS = ['Nhập email', 'Xác thực mã', 'Mật khẩu mới']

const auth = useAuthStore()

const step = ref(1)
const email = ref(auth.user?.email ?? '')
const token = ref('')
const password = ref('')
const confirmPassword = ref('')
const busy = ref(false)
const error = ref('')
const done = ref(false)

const rules = computed(() => passwordRules(password.value))
const canReset = computed(() => isStrongPassword(password.value) && password.value === confirmPassword.value)

async function requestCode(): Promise<void> {
  busy.value = true
  error.value = ''
  try {
    await apiRequest('/api/v1/auth/password-reset/request', 'post', { body: { email: email.value } })
    step.value = 2
  } catch (caught) {
    error.value = errorMessage(caught)
  } finally {
    busy.value = false
  }
}

async function resetPassword(): Promise<void> {
  if (!canReset.value) return
  busy.value = true
  error.value = ''
  try {
    await apiRequest('/api/v1/auth/password-reset/confirm', 'post', {
      body: { token: token.value, new_password: password.value },
    })
    done.value = true
  } catch (caught) {
    error.value = errorMessage(caught)
    step.value = 2
  } finally {
    busy.value = false
  }
}
</script>

<template>
  <div class="text-center">
    <span class="mx-auto flex size-12 items-center justify-center rounded-full bg-primary-tint text-primary-strong">
      <AppIcon name="lock_reset" />
    </span>
    <h1 class="mt-4 text-2xl font-bold">Khôi phục mật khẩu</h1>
    <p v-if="!done" class="mt-1 text-sm text-ink-2">Nhập email học tập của bạn để nhận mã xác minh khôi phục.</p>
  </div>

  <div v-if="done" class="mt-6 text-center" role="status">
    <p class="rounded-field bg-success-soft p-3 text-sm text-success">Mật khẩu đã được đặt lại thành công.</p>
    <RouterLink to="/login" class="btn btn-primary mt-5 min-h-12 w-full">Đăng nhập ngay</RouterLink>
  </div>

  <template v-else>
    <ol class="mt-6 flex justify-between gap-2">
      <li v-for="(label, index) in STEPS" :key="label" class="flex flex-col items-center gap-1 text-center">
        <span
          class="flex size-8 items-center justify-center rounded-full text-sm"
          :class="index + 1 <= step ? 'bg-primary text-on-primary' : 'bg-muted-strong text-ink-2'"
          :aria-current="index + 1 === step ? 'step' : undefined"
        >
          {{ index + 1 }}
        </span>
        <span class="text-xs" :class="index + 1 === step ? 'font-semibold text-primary' : 'text-ink-2'">
          {{ label }}
        </span>
      </li>
    </ol>

    <form v-if="step === 1" class="mt-6 space-y-4" @submit.prevent="requestCode">
      <div>
        <label class="field-label" for="reset-email">Email tài khoản</label>
        <input
          id="reset-email"
          v-model="email"
          class="field-input"
          type="email"
          placeholder="sinhvien@duytan.edu.vn"
          autocomplete="email"
          required
        />
        <p class="mt-2 flex items-center gap-1 text-xs text-ink-2">
          <AppIcon name="info" :size="14" />
          Nếu email tồn tại, chúng tôi sẽ gửi mã xác nhận đến hộp thư này.
        </p>
      </div>
      <p v-if="error" class="rounded-field bg-danger-soft p-3 text-sm text-danger" role="alert">{{ error }}</p>
      <button type="submit" class="btn btn-primary min-h-12 w-full" :disabled="busy">
        {{ busy ? 'Đang gửi...' : 'Gửi mã xác thực' }}
      </button>
    </form>

    <form v-else-if="step === 2" class="mt-6 space-y-4" @submit.prevent="step = 3">
      <div>
        <label class="field-label" for="reset-token">Mã xác nhận từ email</label>
        <input id="reset-token" v-model.trim="token" class="field-input" autocomplete="one-time-code" required />
      </div>
      <p v-if="error" class="rounded-field bg-danger-soft p-3 text-sm text-danger" role="alert">{{ error }}</p>
      <button type="submit" class="btn btn-primary min-h-12 w-full">Tiếp tục</button>
      <button type="button" class="btn btn-ghost w-full" :disabled="busy" @click="requestCode">Gửi lại mã</button>
    </form>

    <form v-else class="mt-6 space-y-4" @submit.prevent="resetPassword">
      <PasswordField id="reset-password" v-model="password" label="Mật khẩu mới" autocomplete="new-password" />
      <ul class="grid gap-1 text-xs sm:grid-cols-2">
        <li
          v-for="rule in rules"
          :key="rule.label"
          class="flex items-center gap-1"
          :class="rule.passed ? 'text-success' : 'text-ink-2'"
        >
          <AppIcon :name="rule.passed ? 'check_circle' : 'radio_button_unchecked'" :size="14" />
          {{ rule.label }}
        </li>
      </ul>
      <PasswordField
        id="reset-confirm"
        v-model="confirmPassword"
        label="Xác nhận mật khẩu mới"
        autocomplete="new-password"
        :error="confirmPassword && confirmPassword !== password ? 'Mật khẩu xác nhận không khớp.' : ''"
      />
      <button type="submit" class="btn btn-primary min-h-12 w-full" :disabled="busy || !canReset">
        {{ busy ? 'Đang cập nhật...' : 'Đặt lại mật khẩu' }}
      </button>
    </form>

    <div class="mt-5 border-t border-line pt-4 text-center">
      <RouterLink to="/login" class="inline-flex items-center gap-2 text-sm font-medium text-ink-2 hover:text-ink">
        <AppIcon name="arrow_back" :size="18" />
        Quay lại Đăng nhập
      </RouterLink>
    </div>
  </template>
</template>
