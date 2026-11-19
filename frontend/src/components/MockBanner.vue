<script setup lang="ts">
import { useRouter } from 'vue-router';
import { Database, ShieldCheck, UserCheck } from 'lucide-vue-next';
import { isMockEnabled } from '../lib/env';
import { useAuthStore } from '../stores/auth';

const authStore = useAuthStore();
const router = useRouter();
const mockEnabled = isMockEnabled();

const handleRoleToggle = async () => {
  const nextRole = authStore.user?.role === 'admin' ? 'student' : 'admin';
  await authStore.switchMockRole(nextRole);
  if (nextRole === 'admin') {
    void router.push('/admin/users');
  } else {
    void router.push('/dashboard');
  }
};
</script>

<template>
  <aside
    v-if="mockEnabled"
    aria-label="Thông báo chế độ dữ liệu"
    class="bg-[#EDE9FE] border-b border-[#DDD6FE] text-[#6D28D9] px-4 py-1.5 text-xs font-medium flex items-center justify-between flex-wrap gap-2 sticky top-0 z-40"
  >
    <div class="flex items-center gap-2">
      <Database class="w-3.5 h-3.5 shrink-0" aria-hidden="true" />
      <span>Đang dùng dữ liệu mô phỏng (Mock Mode: VITE_USE_MOCK=true)</span>
    </div>

    <div class="flex items-center gap-2 text-xs">
      <span class="text-[#6D28D9]/80 hidden sm:inline">
        Đang xem với vai trò:
        <strong>{{ authStore.user?.role === 'admin' ? 'Quản trị viên (Admin)' : 'Người học (Student)' }}</strong>
      </span>
      <button
        type="button"
        class="inline-flex items-center gap-1 px-2 py-0.5 rounded-md bg-white border border-[#DDD6FE] text-[#7C3AED] hover:bg-[#F5F3FF] transition-colors cursor-pointer text-xs font-semibold shadow-xs"
        @click="handleRoleToggle"
      >
        <template v-if="authStore.user?.role === 'admin'">
          <UserCheck class="w-3 h-3" />
          Chuyển sang Student
        </template>
        <template v-else>
          <ShieldCheck class="w-3 h-3" />
          Chuyển sang Admin
        </template>
      </button>
    </div>
  </aside>
</template>
