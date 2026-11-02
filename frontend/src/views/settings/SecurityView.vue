<script setup lang="ts">
import { useRouter } from 'vue-router'

import AppIcon from '@/components/common/AppIcon.vue'
import { useAuthStore } from '@/stores/auth'
import { formatDate } from '@/utils/format'
import { passwordRules } from '@/utils/password'

const router = useRouter()
const auth = useAuthStore()

const POLICY = passwordRules('').map((rule) => rule.label)

async function logout(): Promise<void> {
  await auth.logout()
  await router.push({ name: 'login' })
}
</script>

<template>
  <section class="card mb-6 !p-8">
    <p class="mb-1 text-xs font-semibold tracking-wide text-ink-2 uppercase">Cài đặt tài khoản › <span class="text-primary">Bảo mật & mật khẩu</span></p>
    <h1 class="text-3xl font-bold">Bảo mật & mật khẩu</h1>
    <p class="mt-1 text-ink-2">Quản lý mật khẩu và phiên đăng nhập bảo vệ tài khoản sinh viên.</p>
  </section>

  <section class="card mb-6 !p-8" aria-labelledby="password-title">
    <div class="flex items-center gap-3 border-b border-line pb-4">
      <AppIcon name="lock_reset" class="text-primary" />
      <div>
        <h2 id="password-title" class="text-lg font-semibold">Đổi mật khẩu</h2>
        <p class="text-sm text-ink-2">Nhận mã xác nhận qua email rồi đặt mật khẩu mới.</p>
      </div>
    </div>
    <ul class="mt-4 grid gap-2 rounded-field bg-muted p-4 text-sm text-ink-2 sm:grid-cols-2">
      <li v-for="rule in POLICY" :key="rule" class="flex items-center gap-2"><AppIcon name="check_circle" :size="16" class="text-success" />{{ rule }}</li>
    </ul>
    <RouterLink to="/forgot-password" class="btn btn-primary mt-5 min-h-12">
      <AppIcon name="mail" :size="18" />
      Gửi mã đổi mật khẩu
    </RouterLink>
  </section>

  <section class="card !p-8" aria-labelledby="session-title">
    <div class="flex items-center gap-3 border-b border-line pb-4">
      <AppIcon name="devices" class="text-primary" />
      <div>
        <h2 id="session-title" class="text-lg font-semibold">Tài khoản & phiên đăng nhập</h2>
        <p class="text-sm text-ink-2">Thông tin tài khoản hiện tại trên thiết bị này.</p>
      </div>
    </div>
    <dl class="mt-4 space-y-3 text-sm">
      <div class="flex flex-wrap justify-between gap-2"><dt class="text-ink-2">Email</dt><dd class="font-medium">{{ auth.user?.email }}</dd></div>
      <div class="flex flex-wrap justify-between gap-2">
        <dt class="text-ink-2">Xác thực email</dt>
        <dd><span class="chip" :class="auth.user?.is_email_verified ? 'chip-success' : 'chip-muted'">{{ auth.user?.is_email_verified ? 'Đã xác minh' : 'Chưa xác minh' }}</span></dd>
      </div>
      <div v-if="auth.user" class="flex flex-wrap justify-between gap-2"><dt class="text-ink-2">Ngày tạo tài khoản</dt><dd class="font-medium">{{ formatDate(auth.user.created_at) }}</dd></div>
    </dl>
    <button type="button" class="btn btn-muted mt-5 !text-danger" @click="logout">
      <AppIcon name="logout" :size="18" />
      Đăng xuất khỏi thiết bị này
    </button>
  </section>
</template>
