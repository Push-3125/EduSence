<script setup lang="ts">
import { useRoute } from 'vue-router'

import AppIcon from '@/components/common/AppIcon.vue'
import AppLogo from '@/components/common/AppLogo.vue'

const route = useRoute()
</script>

<template>
  <div class="flex min-h-screen flex-col justify-between bg-surface text-ink px-4 py-6 sm:px-6">
    <!-- Minimal Clean Header -->
    <header class="mx-auto flex w-full max-w-5xl items-center justify-between pb-4">
      <AppLogo to="/" />
      <RouterLink
        to="/"
        class="inline-flex items-center gap-1.5 rounded-full border border-line bg-card px-3.5 py-1.5 text-xs font-semibold text-ink-2 shadow-xs transition-colors hover:border-primary/40 hover:text-primary"
      >
        <AppIcon name="arrow_back" :size="16" />
        <span>Trang chủ</span>
      </RouterLink>
    </header>

    <!-- Centered Distraction-Free Auth Card (max-w-[440px] per DESIGN.md & zip template) -->
    <main class="my-auto flex w-full flex-col items-center justify-center py-6">
      <div class="w-full max-w-[440px]">
        <div class="card p-6 shadow-card sm:p-8">
          <RouterView />
        </div>

        <p
          v-if="route.name === 'forgot-password'"
          class="mx-auto mt-4 flex w-fit items-center gap-2 rounded-full border border-line bg-card px-4 py-1.5 text-xs font-medium text-ink-3 shadow-xs"
        >
          <AppIcon name="shield" :size="15" class="text-primary" />
          <span>Mã xác nhận bảo mật gửi về email</span>
        </p>
      </div>
    </main>

    <!-- Minimal Clean Footer -->
    <footer class="mx-auto flex w-full max-w-5xl flex-wrap items-center justify-between gap-3 pt-4 text-xs font-medium text-ink-3">
      <span>© Duy Tan University • Capstone 1 (2026)</span>
      <div class="flex items-center gap-4">
        <RouterLink :to="{ path: '/', hash: '#faq' }" class="hover:text-primary transition-colors">
          Trợ giúp & FAQ
        </RouterLink>
        <span class="text-line">•</span>
        <span class="inline-flex items-center gap-1">
          <AppIcon name="verified_user" :size="14" class="text-primary" />
          Bảo mật sinh viên
        </span>
      </div>
    </footer>
  </div>
</template>
