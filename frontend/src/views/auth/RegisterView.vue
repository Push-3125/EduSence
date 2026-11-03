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
  confirmPassword.value && confirmPassword.value !== password.value
    ? 'Mật khẩu xác nhận chưa khớp. Bạn kiểm tra lại nhé!'
    : '',
)
const canSubmit = computed(
  () =>
    accepted.value &&
    isStrongPassword(password.value) &&
    password.value === confirmPassword.value,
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
  <div>
    <div class="flex items-center gap-3">
      <span
        class="flex size-13 items-center justify-center rounded-2xl border-2 border-primary/25 bg-primary-soft text-2xl"
      >
        🚀
      </span>
      <div>
        <span class="chip">Tài khoản sinh viên</span>
        <h1 class="mt-1 text-2xl font-extrabold text-ink sm:text-3xl">Tạo góc học tập mới</h1>
      </div>
    </div>
    <p class="mt-2.5 text-sm font-medium text-ink-2">
      Khởi tạo không gian tự học AI miễn phí, quản lý môn học và luyện đề thông minh.
    </p>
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
      hint="Khuyến khích email .edu.vn"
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

    <label class="flex cursor-pointer items-start gap-2.5 text-xs font-semibold text-ink-2">
      <input v-model="accepted" type="checkbox" class="mt-0.5 size-4 shrink-0 rounded accent-primary" />
      <span>
        Tôi đồng ý với <strong class="font-bold text-primary-strong">Điều khoản Dịch vụ</strong> và
        <strong class="font-bold text-primary-strong">Chính sách Bảo mật</strong> của EduSense
      </span>
    </label>

    <p
      v-if="error"
      class="rounded-field border-2 border-danger/30 bg-danger-soft p-3.5 text-xs font-bold text-danger"
      role="alert"
    >
      {{ error }}
    </p>

    <button
      type="submit"
      class="btn btn-primary btn-lg w-full"
      :disabled="submitting || !canSubmit"
    >
      {{ submitting ? 'Đang tạo tài khoản...' : 'Tạo tài khoản ngay' }}
      <AppIcon v-if="!submitting" name="arrow_forward" :size="18" />
    </button>
  </form>

  <p class="mt-6 rounded-2xl bg-muted p-3.5 text-center text-sm font-medium text-ink-2">
    Đã có tài khoản?
    <RouterLink to="/login" class="ml-1 font-extrabold text-primary hover:underline">
      Đăng nhập →
    </RouterLink>
  </p>
</template>
