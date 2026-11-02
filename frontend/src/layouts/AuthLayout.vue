<script setup lang="ts">
import { useRoute } from 'vue-router'

import AppIcon from '@/components/common/AppIcon.vue'
import AppLogo from '@/components/common/AppLogo.vue'

const route = useRoute()
</script>

<template>
  <div class="relative flex min-h-screen flex-col overflow-hidden bg-surface">
    <div class="pointer-events-none absolute top-20 -left-24 size-[28rem] rounded-full bg-primary-soft blur-3xl" aria-hidden="true" />
    <div class="pointer-events-none absolute -right-24 bottom-0 size-[28rem] rounded-full bg-primary-soft blur-3xl" aria-hidden="true" />

    <header class="relative flex flex-wrap items-center justify-between gap-4 p-6 sm:px-8">
      <AppLogo to="/" />
      <div class="flex items-center gap-4">
        <RouterLink to="/" class="inline-flex items-center gap-1 text-sm font-medium text-ink-2 hover:text-ink">
          <AppIcon name="arrow_back" :size="18" />
          Về trang giới thiệu
        </RouterLink>
        <span class="chip chip-muted py-1.5"><AppIcon name="language" :size="16" />VIE</span>
      </div>
    </header>

    <main class="relative flex flex-1 items-center justify-center p-4">
      <div class="w-full max-w-[460px]">
        <div class="rounded-card bg-card p-8 shadow-card sm:p-12">
          <RouterView />
        </div>
        <p v-if="route.name === 'forgot-password'" class="mx-auto mt-6 flex w-fit items-center gap-2 rounded-full bg-muted px-4 py-1.5 text-xs text-ink-2">
          <AppIcon name="shield" :size="16" class="text-primary" />
          Mã xác nhận chỉ dùng được một lần
        </p>
      </div>
    </main>

    <footer class="relative flex flex-wrap justify-between gap-2 p-6 text-xs text-ink-2 sm:px-8">
      <span>© Duy Tan University, Capstone 1 - 2026</span>
      <span class="flex gap-4">
        <RouterLink :to="{ path: '/', hash: '#faq' }" class="hover:text-ink">Trợ giúp</RouterLink>
        <RouterLink to="/" class="hover:text-ink">Quy chế bảo mật</RouterLink>
      </span>
    </footer>
  </div>
</template>
