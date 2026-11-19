<script setup lang="ts">
import { ShieldAlert } from 'lucide-vue-next';
import { RouterLink } from 'vue-router';
</script>

<template>
  <div class="min-h-screen bg-[#F3F4F6] flex items-center justify-center p-6">
    <div class="max-w-md w-full text-center bg-surface rounded-2xl border border-border p-6 shadow-[var(--elevation-card)]">
      <ShieldAlert class="w-12 h-12 text-red-600 mx-auto mb-4" :stroke-width="2.2" aria-hidden="true" />
      <h2 class="text-lg font-bold text-[#334155] mb-2">Không có quyền truy cập</h2>
      <p class="text-sm text-[#94A3B8] mb-6">
        Phân hệ Quản trị viên chỉ dành cho tài khoản có vai trò <strong>admin</strong>.
      </p>
      <div class="flex flex-col gap-2">
        <RouterLink
          to="/dashboard"
          class="inline-flex items-center justify-center w-full rounded-xl bg-primary px-4 py-2.5 text-sm font-semibold text-white hover:opacity-95 transition-opacity"
        >
          Quay lại Bảng điều khiển người học
        </RouterLink>
      </div>
    </div>
  </div>
</template>
