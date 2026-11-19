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

const STEPS = ['Nhập email', 'Mã xác thực', 'Mật khẩu mới']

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

const canReset = computed(
  () => isStrongPassword(password.value) && password.value === confirmPassword.value,
)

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
  <div>
    <!-- Header: Welcoming & Centered -->
    <div class="text-center">
      <span class="inline-flex size-11 items-center justify-center rounded-2xl bg-primary-soft text-primary">
        <AppIcon name="lock_reset" :size="22" />
      </span>
      <h1 class="mt-3 text-2xl font-bold tracking-tight text-ink">
        Khôi phục mật khẩu
      </h1>
      <p v-if="!done" class="mt-1 text-xs font-normal text-ink-3">
        Nhận mã xác thực qua email để đặt lại mật khẩu mới
      </p>
    </div>

    <!-- Done State -->
    <div v-if="done" class="mt-6 text-center" role="status">
      <div class="rounded-field border border-success/30 bg-success-soft p-4 text-xs font-medium text-success">
        🎉 Mật khẩu đã được đặt lại thành công! Bạn có thể đăng nhập ngay.
      </div>
      <RouterLink to="/login" class="btn btn-primary w-full justify-center mt-5">
        Đăng nhập vào hệ thống
      </RouterLink>
    </div>

    <template v-else>
      <!-- Step Indicator -->
      <ol class="mt-5 flex items-center justify-center gap-2 border-b border-line pb-4">
        <li
          v-for="(label, index) in STEPS"
          :key="label"
          class="flex items-center gap-1.5 text-xs font-medium"
          :class="step === index + 1 ? 'text-primary font-semibold' : 'text-ink-3'"
        >
          <span
            class="flex size-5 items-center justify-center rounded-full text-[10px] font-bold"
            :class="
              step === index + 1
                ? 'bg-primary text-white'
                : step > index + 1
                  ? 'bg-success text-white'
                  : 'bg-muted text-ink-3'
            "
          >
            {{ step > index + 1 ? '✓' : index + 1 }}
          </span>
          <span class="hidden sm:inline">{{ label }}</span>
          <span v-if="index < STEPS.length - 1" class="text-line mx-1">›</span>
        </li>
      </ol>

      <!-- Step 1: Request code -->
      <form v-if="step === 1" class="mt-5 space-y-4" @submit.prevent="requestCode">
        <IconField
          id="reset-email"
          label="Email đã đăng ký"
          icon="mail"
          hint="Mã xác thực gồm 6 chữ số sẽ được gửi vào hộp thư này."
          :error="fieldErrors.email"
        >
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

        <div
          v-if="error"
          class="rounded-field border border-danger/30 bg-danger-soft p-3 text-xs font-medium text-danger"
          role="alert"
        >
          {{ error }}
        </div>

        <button
          type="submit"
          class="btn btn-primary w-full justify-center mt-2"
          :disabled="busy || !email"
        >
          <span>{{ busy ? 'Đang gửi mã xác thực...' : 'Gửi mã xác thực' }}</span>
          <AppIcon v-if="!busy" name="send" :size="15" />
        </button>
      </form>

      <!-- Step 2: Enter code & new password -->
      <form v-else class="mt-5 space-y-4" @submit.prevent="resetPassword">
        <IconField
          id="reset-token"
          label="Mã xác thực từ email"
          icon="key"
          hint="Kiểm tra hòm thư chính và thư mục Spam."
          :error="fieldErrors.token"
        >
          <input
            id="reset-token"
            v-model="token"
            class="field-input text-center tracking-widest font-mono text-base"
            placeholder="Mã xác thực"
            required
          />
        </IconField>

        <PasswordField
          id="reset-password"
          v-model="password"
          label="Mật khẩu mới"
          placeholder="Tối thiểu 8 ký tự"
          autocomplete="new-password"
          :error="fieldErrors.password"
          auth
        />

        <PasswordRuleList v-if="password" :password="password" />

        <PasswordField
          id="reset-confirm"
          v-model="confirmPassword"
          label="Xác nhận mật khẩu mới"
          placeholder="Nhập lại mật khẩu mới"
          autocomplete="new-password"
          auth
        />

        <div
          v-if="error"
          class="rounded-field border border-danger/30 bg-danger-soft p-3 text-xs font-medium text-danger"
          role="alert"
        >
          {{ error }}
        </div>

        <div class="flex items-center gap-3 mt-2">
          <button
            type="button"
            class="btn btn-muted w-1/3 justify-center"
            @click="step = 1"
          >
            Quay lại
          </button>
          <button
            type="submit"
            class="btn btn-primary flex-1 justify-center"
            :disabled="busy || !canReset"
          >
            <span>{{ busy ? 'Đang cập nhật...' : 'Đổi mật khẩu' }}</span>
          </button>
        </div>
      </form>
    </template>

    <!-- Footer Switch -->
    <div class="mt-6 border-t border-line pt-4 text-center text-xs font-normal text-ink-2">
      <RouterLink
        to="/login"
        class="font-semibold text-primary hover:underline transition-colors"
      >
        ← Quay lại trang Đăng nhập
      </RouterLink>
    </div>
  </div>
</template>
