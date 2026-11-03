<script setup lang="ts">
import { computed, ref } from 'vue'
import { useRouter } from 'vue-router'

import { ApiError, apiRequest } from '@/api/client'
import AppIcon from '@/components/common/AppIcon.vue'
import IconField from '@/components/common/IconField.vue'
import PasswordField from '@/components/common/PasswordField.vue'
import PasswordRuleList from '@/components/common/PasswordRuleList.vue'
import { useAuthStore } from '@/stores/auth'
import { errorMessage, extractFieldErrors } from '@/utils/format'
import { isStrongPassword } from '@/utils/password'

const router = useRouter()
const auth = useAuthStore()

const fullName = ref('')
const email = ref('')
const password = ref('')
const confirmPassword = ref('')
const accepted = ref(false)
const submitting = ref(false)
const error = ref('')
const fieldErrors = ref<Record<string, string>>({})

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
  fieldErrors.value = {}
  try {
    await apiRequest('/api/v1/auth/register', 'post', {
      body: { email: email.value, password: password.value, full_name: fullName.value },
    })
    await auth.login(email.value, password.value)
    await router.replace({ name: 'home' })
  } catch (caught) {
    fieldErrors.value = extractFieldErrors(caught)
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
    <span class="mx-auto flex size-11 items-center justify-center rounded-field bg-primary-tint text-primary-strong">
      <AppIcon name="person_add" fill />
    </span>
    <h1 class="mt-3 text-2xl font-bold">Đăng ký tài khoản EduSense</h1>
    <p class="mt-1 text-sm text-ink-2">Bắt đầu hành trình nâng cao hiệu suất học tập với trợ lý AI</p>
  </div>

  <form class="mt-6 space-y-4" @submit.prevent="submit">
    <IconField id="register-name" label="Họ và tên" icon="person" :error="fieldErrors.full_name">
      <input
        id="register-name"
        v-model="fullName"
        class="field-input field-input-auth"
        placeholder="Nguyễn Văn An"
        autocomplete="name"
        maxlength="150"
        required
      />
    </IconField>
    <IconField
      id="register-email"
      label="Email trường hoặc cá nhân"
      icon="mail"
      hint="Duy Tan ID khuyến khích"
      :error="fieldErrors.email"
    >
      <input
        id="register-email"
        v-model="email"
        class="field-input field-input-auth"
        type="email"
        placeholder="sinhvien@duytan.edu.vn"
        autocomplete="email"
        required
      />
    </IconField>
    <PasswordField
      id="register-password"
      v-model="password"
      label="Mật khẩu"
      placeholder="Tối thiểu 8 ký tự"
      autocomplete="new-password"
      :error="fieldErrors.password"
      auth
    />
    <PasswordRuleList v-if="password" :password="password" />
    <PasswordField
      id="register-confirm"
      v-model="confirmPassword"
      label="Xác nhận mật khẩu"
      placeholder="Nhập lại mật khẩu"
      autocomplete="new-password"
      :error="mismatch"
      auth
    />

    <label class="flex cursor-pointer items-start gap-2 text-xs text-ink-2">
      <input v-model="accepted" type="checkbox" class="mt-0.5 size-4 shrink-0 accent-primary" />
      <span>
        Tôi đồng ý với <strong class="font-medium text-primary-strong">Điều khoản Dịch vụ</strong> và
        <strong class="font-medium text-primary-strong">Chính sách Bảo mật</strong> của EduSense
      </span>
    </label>

    <p v-if="error" class="rounded-field bg-danger-soft p-3 text-xs text-danger" role="alert">{{ error }}</p>

    <button type="submit" class="btn btn-primary btn-lg w-full" :disabled="submitting || !canSubmit">
      {{ submitting ? 'Đang tạo tài khoản...' : 'Tạo tài khoản' }}
      <AppIcon v-if="!submitting" name="arrow_forward" :size="18" />
    </button>
  </form>

  <p class="mt-6 text-center text-sm text-ink-2">
    Đã có tài khoản?
    <RouterLink to="/login" class="ml-1 font-semibold text-primary-strong hover:underline">Đăng nhập</RouterLink>
  </p>
</template>
