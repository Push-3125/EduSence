<script setup lang="ts">
import AppIcon from '@/components/common/AppIcon.vue'
import AppLogo from '@/components/common/AppLogo.vue'
</script>

<template>
  <div class="relative flex min-h-screen flex-col overflow-hidden bg-surface">
    <div
      class="pointer-events-none absolute -top-24 -left-24 size-96 rounded-full bg-primary-soft blur-3xl"
      aria-hidden="true"
    />
    <div
      class="pointer-events-none absolute -right-24 -bottom-24 size-96 rounded-full bg-primary-soft blur-3xl"
      aria-hidden="true"
    />

    <header class="relative flex items-center justify-between gap-4 p-6 sm:px-8">
      <AppLogo to="/" />
      <RouterLink to="/" class="btn btn-ghost">
        <AppIcon name="arrow_back" :size="18" />
        Về trang giới thiệu
      </RouterLink>
    </header>

    <main class="relative flex flex-1 items-center justify-center p-4">
      <div class="w-full max-w-[460px] rounded-card bg-card p-8 shadow-card sm:p-12">
        <RouterView />
      </div>
    </main>

    <footer class="relative p-6 text-center text-xs text-ink-2 sm:px-8 sm:text-left">
      © Duy Tan University, Capstone 1 - 2026
    </footer>
  </div>
</template>
