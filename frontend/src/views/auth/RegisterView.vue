<script setup lang="ts">
import { computed, ref } from 'vue'
import { useRouter } from 'vue-router'

import { ApiError, apiRequest } from '@/api/client'
import AppIcon from '@/components/common/AppIcon.vue'
import PasswordField from '@/components/common/PasswordField.vue'
import { useAuthStore } from '@/stores/auth'
import { errorMessage } from '@/utils/format'
import { isStrongPassword, passwordRules } from '@/utils/password'

const router = useRouter()
const auth = useAuthStore()

const fullName = ref('')
const email = ref('')
const password = ref('')
const confirmPassword = ref('')
const accepted = ref(false)
const submitting = ref(false)
const error = ref('')

const rules = computed(() => passwordRules(password.value))
const mismatch = computed(() =>
  confirmPassword.value && confirmPassword.value !== password.value ? 'Mật khẩu xác nhận không khớp.' : '',
)
const canSubmit = computed(
  () => accepted.value && isStrongPassword(password.value) && password.value === confirmPassword.value,
)

async function submit(): Promise<void> {
  if (!canSubmit.value) return
  submitting.value = true
  error.value = ''
  try {
    await apiRequest('/api/v1/auth/register', 'post', {
      body: { email: email.value, password: password.value, full_name: fullName.value },
    })
    await auth.login(email.value, password.value)
    await router.replace({ name: 'home' })
  } catch (caught) {
    error.value =
      caught instanceof ApiError && caught.status === 409
        ? 'Email này đã được đăng ký. Vui lòng đăng nhập.'
        : errorMessage(caught)
  } finally {
    submitting.value = false
  }
}
</script>

<template>
  <div class="text-center">
    <span class="mx-auto flex size-12 items-center justify-center rounded-full bg-primary-tint text-primary-strong">
      <AppIcon name="person_add" fill />
    </span>
    <h1 class="mt-4 text-2xl font-bold">Đăng ký tài khoản EduSense</h1>
    <p class="mt-1 text-sm text-ink-2">Bắt đầu hành trình nâng cao hiệu suất học tập với trợ lý AI</p>
  </div>

  <form class="mt-7 space-y-4" @submit.prevent="submit">
    <div>
      <label class="field-label" for="register-name">Họ và tên</label>
      <input
        id="register-name"
        v-model="fullName"
        class="field-input"
        placeholder="Nguyễn Văn An"
        autocomplete="name"
        maxlength="150"
        required
      />
    </div>
    <div>
      <label class="field-label" for="register-email">Email trường hoặc cá nhân</label>
      <input
        id="register-email"
        v-model="email"
        class="field-input"
        type="email"
        placeholder="sinhvien@duytan.edu.vn"
        autocomplete="email"
        required
      />
    </div>
    <PasswordField
      id="register-password"
      v-model="password"
      label="Mật khẩu"
      placeholder="Tối thiểu 8 ký tự"
      autocomplete="new-password"
    />
    <ul v-if="password" class="grid gap-1 text-xs sm:grid-cols-2">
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
      id="register-confirm"
      v-model="confirmPassword"
      label="Xác nhận mật khẩu"
      placeholder="Nhập lại mật khẩu"
      autocomplete="new-password"
      :error="mismatch"
    />

    <label class="flex items-start gap-2 text-sm text-ink-2">
      <input v-model="accepted" type="checkbox" class="mt-1 size-4 accent-primary" />
      Tôi đồng ý với Điều khoản Dịch vụ và Chính sách Bảo mật của EduSense
    </label>

    <p v-if="error" class="rounded-field bg-danger-soft p-3 text-sm text-danger" role="alert">{{ error }}</p>

    <button type="submit" class="btn btn-primary min-h-12 w-full" :disabled="submitting || !canSubmit">
      {{ submitting ? 'Đang tạo tài khoản...' : 'Tạo tài khoản' }}
      <AppIcon v-if="!submitting" name="arrow_forward" :size="18" />
    </button>
  </form>

  <p class="mt-6 text-center text-sm text-ink-2">
    Đã có tài khoản?
    <RouterLink to="/login" class="font-semibold text-primary-strong hover:underline">Đăng nhập</RouterLink>
  </p>
</template>
