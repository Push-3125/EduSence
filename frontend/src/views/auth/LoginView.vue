<script setup lang="ts">
import { ref } from 'vue'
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
    <div class="flex items-center gap-3">
      <span class="flex size-13 items-center justify-center rounded-2xl border-2 border-primary/25 bg-primary-soft text-2xl">
        👋
      </span>
      <div>
        <span class="chip">Chào mừng trở lại</span>
        <h1 class="mt-1 text-2xl font-extrabold text-ink sm:text-3xl">Đăng nhập EduSense</h1>
      </div>
    </div>
    <p class="mt-2.5 text-sm font-medium text-ink-2">
      Sẵn sàng tiếp tục mục tiêu học tập hôm nay cùng trợ lý AI của bạn chưa?
    </p>
  </div>

  <form class="mt-6 space-y-4" @submit.prevent="submit">
    <IconField id="login-email" label="Email trường hoặc cá nhân" icon="mail" :error="fieldErrors.email">
      <input
        id="login-email"
        v-model="email"
        class="field-input field-input-auth"
        type="email"
        placeholder="sinhvien@duytan.edu.vn"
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

    <div class="flex flex-wrap items-center justify-between gap-2 text-xs font-semibold">
      <label class="flex cursor-pointer items-center gap-2 text-ink-2">
        <input v-model="remember" type="checkbox" class="size-4 rounded accent-primary" />
        Ghi nhớ đăng nhập
      </label>
      <RouterLink to="/forgot-password" class="font-bold text-primary hover:underline">Quên mật khẩu?</RouterLink>
    </div>

    <p v-if="error" class="rounded-field border-2 border-danger/30 bg-danger-soft p-3.5 text-xs font-bold text-danger" role="alert">
      {{ error }}
    </p>

    <button type="submit" class="btn btn-primary btn-lg w-full" :disabled="submitting">
      {{ submitting ? 'Đang mở góc học tập...' : 'Bắt đầu học ngay' }}
      <AppIcon v-if="!submitting" name="arrow_forward" :size="18" />
    </button>
  </form>

  <div class="my-5 flex items-center gap-3 text-xs font-bold text-ink-3 uppercase">
    <span class="h-0.5 flex-1 bg-line" />
    Hoặc đăng nhập nhanh
    <span class="h-0.5 flex-1 bg-line" />
  </div>

  <button
    type="button"
    class="btn btn-lg w-full border-2 border-line bg-card text-ink hover:bg-muted"
    :disabled="googleBusy"
    @click="loginWithGoogle"
  >
    <GoogleLogo />
    {{ googleBusy ? 'Đang chuyển hướng...' : 'Tiếp tục với Google' }}
  </button>

  <p class="mt-6 rounded-2xl bg-muted p-3.5 text-center text-sm font-medium text-ink-2">
    Bạn mới biết đến EduSense?
    <RouterLink to="/register" class="ml-1 font-extrabold text-primary hover:underline">Tạo tài khoản miễn phí →</RouterLink>
  </p>
</template>
