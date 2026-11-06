<script setup lang="ts">
import { onMounted, ref } from 'vue'
import { useRoute, useRouter } from 'vue-router'

import { ApiError, apiRequest } from '@/api/client'
import AppIcon from '@/components/common/AppIcon.vue'
import GoogleLogo from '@/components/common/GoogleLogo.vue'
import IconField from '@/components/common/IconField.vue'
import PasswordField from '@/components/common/PasswordField.vue'
import { useAuthStore } from '@/stores/auth'
import { errorMessage, extractFieldErrors } from '@/utils/format'
import { safeRedirect } from '@/utils/navigation'
import { newOAuthState } from '@/utils/oauth'

const route = useRoute()
const router = useRouter()
const auth = useAuthStore()

const email = ref('')
const password = ref('')
const remember = ref(false)
const submitting = ref(false)
const googleBusy = ref(false)
const error = ref('')
const fieldErrors = ref<Record<string, string>>({})

onMounted(() => {
  const queryErr = route.query.error
  if (typeof queryErr === 'string' && queryErr.trim()) {
    if (
      queryErr.toLowerCase().includes('denied') ||
      queryErr.toLowerCase().includes('cancel')
    ) {
      error.value = 'Bạn đã hủy đăng nhập với Google. Vui lòng thử lại.'
    } else {
      error.value = `Lỗi đăng nhập Google: ${queryErr}`
    }
  }
})

async function submit(): Promise<void> {
  submitting.value = true
  error.value = ''
  fieldErrors.value = {}
  try {
    await auth.login(email.value, password.value, remember.value)
    await router.replace(safeRedirect(route.query.redirect))
  } catch (caught) {
    fieldErrors.value = extractFieldErrors(caught)
    if (caught instanceof ApiError && caught.status === 401) {
      error.value = 'Email hoặc mật khẩu không đúng. Bạn kiểm tra lại nhé!'
    } else if (caught instanceof ApiError && caught.status === 403) {
      error.value = 'Tài khoản đã bị khóa. Vui lòng liên hệ quản trị viên.'
    } else {
      error.value = errorMessage(caught)
    }
  } finally {
    submitting.value = false
  }
}

async function loginWithGoogle(): Promise<void> {
  googleBusy.value = true
  error.value = ''
  try {
    const { data } = await apiRequest('/api/v1/auth/google/url', 'get', {
      query: { state: newOAuthState() },
    })
    window.location.assign(data.url)
  } catch (caught) {
    error.value =
      caught instanceof ApiError && caught.status === 400
        ? 'Đăng nhập Google chưa được cấu hình trên máy chủ.'
        : errorMessage(caught)
    googleBusy.value = false
  }
}
</script>

<template>
  <div>
    <!-- Header: Welcoming & Clear focus -->
    <div class="text-center">
      <span class="inline-flex size-11 items-center justify-center rounded-2xl bg-primary-soft text-primary">
        <AppIcon name="lock" :size="22" />
      </span>
      <h1 class="mt-3 text-2xl font-bold tracking-tight text-ink">
        Đăng nhập
      </h1>
      <p class="mt-1.5 text-xs font-normal text-ink-3">
        Chào mừng bạn trở lại góc tự học thông minh EduSense
      </p>
    </div>

    <!-- Social Sign In (Top, matching zip template structure) -->
    <div class="mt-6">
      <button
        type="button"
        class="btn btn-muted w-full justify-center gap-2.5 text-sm"
        :disabled="googleBusy"
        @click="loginWithGoogle"
      >
        <GoogleLogo />
        <span>{{ googleBusy ? 'Đang chuyển hướng...' : 'Tiếp tục với Google' }}</span>
      </button>
    </div>

    <!-- Clean OR Divider -->
    <div class="relative my-6 flex items-center justify-center">
      <span class="absolute inset-0 flex items-center" aria-hidden="true">
        <span class="w-full border-t border-line" />
      </span>
      <span class="relative bg-card px-3 text-xs font-medium text-ink-3 uppercase">
        hoặc qua email
      </span>
    </div>

    <!-- Form -->
    <form class="space-y-4" @submit.prevent="submit">
      <IconField
        id="login-email"
        label="Email sinh viên hoặc giảng viên"
        icon="mail"
        :error="fieldErrors.email"
      >
        <input
          id="login-email"
          v-model="email"
          class="field-input"
          type="email"
          placeholder="name@duytan.edu.vn"
          autocomplete="email"
          required
        />
      </IconField>

      <PasswordField
        id="login-password"
        v-model="password"
        label="Mật khẩu"
        autocomplete="current-password"
        :error="fieldErrors.password"
        auth
      />

      <div class="flex items-center justify-between pt-0.5 text-xs">
        <label class="flex cursor-pointer items-center gap-2 font-normal text-ink-2">
          <input
            v-model="remember"
            type="checkbox"
            class="size-4 rounded border-line accent-primary"
          />
          <span>Ghi nhớ đăng nhập</span>
        </label>
        <RouterLink
          to="/forgot-password"
          class="font-medium text-primary hover:underline transition-colors"
        >
          Quên mật khẩu?
        </RouterLink>
      </div>

      <div v-if="error" class="rounded-field border border-danger/30 bg-danger-soft p-3 text-xs font-medium text-danger" role="alert">
        {{ error }}
      </div>

      <button
        type="submit"
        class="btn btn-primary w-full justify-center mt-2"
        :disabled="submitting"
      >
        <span>{{ submitting ? 'Đang xác thực...' : 'Đăng nhập vào hệ thống' }}</span>
        <AppIcon v-if="!submitting" name="arrow_forward" :size="16" />
      </button>
    </form>

    <!-- Footer Switch -->
    <div class="mt-6 border-t border-line pt-4 text-center text-xs font-normal text-ink-2">
      <span>Chưa có tài khoản EduSense?</span>
      <RouterLink
        to="/register"
        class="ml-1.5 font-semibold text-primary hover:underline transition-colors"
      >
        Đăng ký miễn phí →
      </RouterLink>
    </div>
  </div>
</template>
