<script setup lang="ts">
import { ShieldAlert } from 'lucide-vue-next';
</script>

<template>
  <div class="min-h-screen bg-[#F3F4F6] flex items-center justify-center p-6">
    <div class="max-w-md w-full text-center bg-surface rounded-2xl border border-border p-6 shadow-[var(--elevation-card)]">
      <ShieldAlert class="w-12 h-12 text-primary-text mx-auto mb-3" :stroke-width="2" aria-hidden="true" />
      <h1 class="text-lg font-bold text-text-primary mb-1">Không tìm thấy trang</h1>
      <p class="text-sm text-text-secondary mb-5">Đường dẫn bạn truy cập không tồn tại hoặc đã được di chuyển.</p>
      <RouterLink
        to="/dashboard"
        class="inline-flex items-center justify-center rounded-xl bg-primary px-4 py-2 text-sm font-semibold text-white"
      >
        Về trang chủ
      </RouterLink>
    </div>
  </div>
</template>
