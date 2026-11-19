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
    <!-- Header: Welcoming & Centered -->
    <div class="text-center">
      <span class="inline-flex size-11 items-center justify-center rounded-2xl bg-primary-soft text-primary">
        <AppIcon name="person_add" :size="22" />
      </span>
      <h1 class="mt-3 text-2xl font-bold tracking-tight text-ink">
        Tạo tài khoản
      </h1>
      <p class="mt-1 text-xs font-normal text-ink-3">
        Không gian tự học đại học thông minh bám sát giáo trình
      </p>
    </div>

    <!-- Register Form -->
    <form class="mt-6 space-y-4" @submit.prevent="submit">
      <IconField
        id="register-name"
        label="Họ và tên"
        icon="person"
        :error="fieldErrors.full_name"
      >
        <input
          id="register-name"
          v-model="fullName"
          class="field-input"
          placeholder="Nguyễn Văn An"
          autocomplete="name"
          maxlength="150"
          required
        />
      </IconField>

      <IconField
        id="register-email"
        label="Email sinh viên hoặc cá nhân"
        icon="mail"
        hint="Khuyến khích email .edu.vn"
        :error="fieldErrors.email"
      >
        <input
          id="register-email"
          v-model="email"
          class="field-input"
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

      <label class="flex cursor-pointer items-start gap-2.5 text-xs font-normal text-ink-2 pt-1">
        <input
          v-model="accepted"
          type="checkbox"
          class="mt-0.5 size-4 shrink-0 rounded border-line accent-primary"
        />
        <span>
          Tôi đồng ý với <strong class="font-semibold text-primary">Điều khoản Dịch vụ</strong> và
          <strong class="font-semibold text-primary">Chính sách Bảo mật</strong> của EduSense
        </span>
      </label>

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
        :disabled="submitting || !canSubmit"
      >
        <span>{{ submitting ? 'Đang tạo tài khoản...' : 'Tạo tài khoản miễn phí' }}</span>
        <AppIcon v-if="!submitting" name="arrow_forward" :size="16" />
      </button>
    </form>

    <!-- Footer Switch -->
    <div class="mt-6 border-t border-line pt-4 text-center text-xs font-normal text-ink-2">
      <span>Đã có tài khoản?</span>
      <RouterLink
        to="/login"
        class="ml-1.5 font-semibold text-primary hover:underline transition-colors"
      >
        Đăng nhập ngay →
      </RouterLink>
    </div>
  </div>
</template>
