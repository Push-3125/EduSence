<script setup lang="ts">
import { computed, ref } from 'vue'

import { apiRequest } from '@/api/client'
import AppIcon from '@/components/common/AppIcon.vue'
import IconField from '@/components/common/IconField.vue'
import PasswordField from '@/components/common/PasswordField.vue'
import PasswordRuleList from '@/components/common/PasswordRuleList.vue'
import { useAuthStore } from '@/stores/auth'
import { errorMessage, extractFieldErrors } from '@/utils/format'
import { isStrongPassword } from '@/utils/password'

const STEPS = ['Nhập email', 'Xác thực mã', 'Mật khẩu mới']

const auth = useAuthStore()

const step = ref(1)
const email = ref(auth.user?.email ?? '')
const token = ref('')
const password = ref('')
const confirmPassword = ref('')
const busy = ref(false)
const error = ref('')
const fieldErrors = ref<Record<string, string>>({})
const done = ref(false)

const canReset = computed(() => isStrongPassword(password.value) && password.value === confirmPassword.value)

async function requestCode(): Promise<void> {
  busy.value = true
  error.value = ''
  fieldErrors.value = {}
  try {
    await apiRequest('/api/v1/auth/password-reset/request', 'post', { body: { email: email.value } })
    step.value = 2
  } catch (caught) {
    fieldErrors.value = extractFieldErrors(caught)
    error.value = errorMessage(caught)
  } finally {
    busy.value = false
  }
}

async function resetPassword(): Promise<void> {
  if (!canReset.value) return
  busy.value = true
  error.value = ''
  fieldErrors.value = {}
  try {
    await apiRequest('/api/v1/auth/password-reset/confirm', 'post', {
      body: { token: token.value, new_password: password.value },
    })
    done.value = true
  } catch (caught) {
    fieldErrors.value = extractFieldErrors(caught)
    error.value = errorMessage(caught)
    step.value = 2
  } finally {
    busy.value = false
  }
}
</script>

<template>
  <div class="text-center">
    <span class="mx-auto flex size-11 items-center justify-center rounded-field bg-primary-tint text-primary">
      <AppIcon name="lock_reset" />
    </span>
    <h1 class="mt-3 text-2xl font-bold">Khôi phục mật khẩu</h1>
    <p v-if="!done" class="mt-1 text-sm text-ink-2">Nhập email học tập của bạn để nhận mã xác minh khôi phục.</p>
  </div>

  <div v-if="done" class="mt-6 text-center" role="status">
    <p class="rounded-field bg-success-soft p-3 text-sm text-success">Mật khẩu đã được đặt lại thành công.</p>
    <RouterLink to="/login" class="btn btn-primary btn-lg mt-5 w-full">Đăng nhập ngay</RouterLink>
  </div>

  <template v-else>
    <ol class="mt-6 flex items-start">
      <li v-for="(label, index) in STEPS" :key="label" class="relative flex flex-1 flex-col items-center gap-1 text-center">
        <span
          v-if="index > 0"
          class="absolute top-3.5 right-1/2 h-0.5 w-[calc(100%-2.25rem)] -translate-x-4 bg-line"
          aria-hidden="true"
        />
        <span
          class="relative flex size-7 items-center justify-center rounded-full text-xs font-semibold tabular-nums"
          :class="index + 1 <= step ? 'bg-primary text-on-primary' : 'bg-muted-strong text-ink-2'"
          :aria-current="index + 1 === step ? 'step' : undefined"
        >
          {{ index + 1 }}
        </span>
        <span class="text-xs" :class="index + 1 === step ? 'font-semibold text-primary' : 'text-ink-2'">{{ label }}</span>
      </li>
    </ol>

    <form v-if="step === 1" class="mt-6 space-y-4" @submit.prevent="requestCode">
      <div>
        <IconField id="reset-email" label="Email tài khoản" icon="mail" :error="fieldErrors.email">
          <input
            id="reset-email"
            v-model="email"
            class="field-input"
            type="email"
            placeholder="sinhvien@duytan.edu.vn"
            autocomplete="email"
            required
          />
        </IconField>
        <p class="mt-1.5 flex items-center gap-1 text-xs text-ink-2">
          <AppIcon name="info" :size="14" />
          Nếu email tồn tại, chúng tôi sẽ gửi mã xác nhận đến hộp thư này.
        </p>
      </div>
      <p v-if="error" class="rounded-field bg-danger-soft p-3 text-xs text-danger" role="alert">{{ error }}</p>
      <button type="submit" class="btn btn-primary btn-lg w-full" :disabled="busy">
        {{ busy ? 'Đang gửi...' : 'Gửi mã xác thực' }}
        <AppIcon v-if="!busy" name="arrow_forward" :size="18" />
      </button>
    </form>

    <form v-else-if="step === 2" class="mt-6 space-y-4" @submit.prevent="step = 3">
      <IconField id="reset-token" label="Mã xác nhận từ email" icon="pin" :error="fieldErrors.token">
        <input id="reset-token" v-model.trim="token" class="field-input" autocomplete="one-time-code" required />
      </IconField>
      <p v-if="error" class="rounded-field bg-danger-soft p-3 text-xs text-danger" role="alert">{{ error }}</p>
      <button type="submit" class="btn btn-primary btn-lg w-full">Tiếp tục <AppIcon name="arrow_forward" :size="18" /></button>
      <button type="button" class="btn btn-ghost w-full" :disabled="busy" @click="requestCode">Gửi lại mã</button>
    </form>

    <form v-else class="mt-6 space-y-4" @submit.prevent="resetPassword">
      <PasswordField
        id="reset-password"
        v-model="password"
        label="Mật khẩu mới"
        autocomplete="new-password"
        :error="fieldErrors.new_password"
      />
      <PasswordRuleList :password="password" />
      <PasswordField
        id="reset-confirm"
        v-model="confirmPassword"
        label="Xác nhận mật khẩu mới"
        autocomplete="new-password"
        :error="confirmPassword && confirmPassword !== password ? 'Mật khẩu xác nhận không khớp.' : ''"
      />
      <button type="submit" class="btn btn-primary btn-lg w-full" :disabled="busy || !canReset">
        {{ busy ? 'Đang cập nhật...' : 'Đặt lại mật khẩu' }}
      </button>
    </form>

    <div class="mt-5 border-t border-line pt-4 text-center">
      <RouterLink to="/login" class="inline-flex items-center gap-2 text-xs font-medium text-ink-2 hover:text-ink">
        <AppIcon name="arrow_back" :size="16" />Quay lại Đăng nhập
      </RouterLink>
    </div>
  </template>
</template>
