<script setup lang="ts">
import { RouterLink, RouterView, useRouter } from 'vue-router';
import { Users, BarChart3, Sliders, LogOut, Shield, Activity } from 'lucide-vue-next';
import { useAuthStore } from '../../stores/auth';
import MockBanner from '../MockBanner.vue';
import ToastContainer from '../ui/ToastContainer.vue';
import Badge from '../ui/Badge.vue';

const authStore = useAuthStore();
const router = useRouter();

const handleLogout = async () => {
  await authStore.logoutSession();
  void router.push('/login');
};
</script>

<template>
  <div class="min-h-screen bg-[#F3F4F6] flex flex-col font-sans text-[#334155]">
    <MockBanner />

    <div class="flex flex-1 relative">
      <!-- Admin Sidebar -->
      <aside
        aria-label="Điều hướng quản trị"
        class="hidden md:flex flex-col w-68 bg-white border-r border-[#E5E7EB] shrink-0 sticky top-0 h-[calc(100vh-33px)] overflow-y-auto"
      >
        <div class="p-6 border-b border-[#E5E7EB] flex items-center justify-between">
          <div class="flex items-center gap-3">
            <Shield class="w-7 h-7 text-[#6D28D9] shrink-0" :stroke-width="2.2" />
            <div>
              <span class="text-base font-extrabold text-[#334155] tracking-tight block leading-tight">
                EduSense Studio
              </span>
              <span class="text-[10px] font-mono font-bold text-[#7C3AED] uppercase tracking-widest block mt-0.5">
                ADMIN CONSOLE
              </span>
            </div>
          </div>
        </div>

        <div class="px-6 pt-5 pb-2">
          <span class="text-[10px] font-mono font-bold uppercase tracking-wider text-[#94A3B8]">
            Quản trị vận hành
          </span>
        </div>

        <nav class="px-4 space-y-1.5 flex-1">
          <RouterLink
            to="/admin/users"
            v-slot="{ isActive }"
            custom
          >
            <a
              href="/admin/users"
              :class="`flex items-center gap-3 px-3.5 py-2.5 rounded-xl text-sm font-bold transition-all ${
                isActive
                  ? 'bg-[#EDE9FE] text-[#6D28D9] shadow-2xs'
                  : 'text-[#334155] hover:bg-[#F3F4F6] hover:text-[#6D28D9]'
              }`"
              @click.prevent="router.push('/admin/users')"
            >
              <Users class="w-5 h-5" :stroke-width="2.2" />
              <span>Quản lý Người học</span>
            </a>
          </RouterLink>

          <RouterLink
            to="/admin/stats"
            v-slot="{ isActive }"
            custom
          >
            <a
              href="/admin/stats"
              :class="`flex items-center gap-3 px-3.5 py-2.5 rounded-xl text-sm font-bold transition-all ${
                isActive
                  ? 'bg-[#EDE9FE] text-[#6D28D9] shadow-2xs'
                  : 'text-[#334155] hover:bg-[#F3F4F6] hover:text-[#6D28D9]'
              }`"
              @click.prevent="router.push('/admin/stats')"
            >
              <BarChart3 class="w-5 h-5" :stroke-width="2.2" />
              <span>Thống kê AI & Hệ thống</span>
            </a>
          </RouterLink>

          <RouterLink
            to="/admin/quotas"
            v-slot="{ isActive }"
            custom
          >
            <a
              href="/admin/quotas"
              :class="`flex items-center gap-3 px-3.5 py-2.5 rounded-xl text-sm font-bold transition-all ${
                isActive
                  ? 'bg-[#EDE9FE] text-[#6D28D9] shadow-2xs'
                  : 'text-[#334155] hover:bg-[#F3F4F6] hover:text-[#6D28D9]'
              }`"
              @click.prevent="router.push('/admin/quotas')"
            >
              <Sliders class="w-5 h-5" :stroke-width="2.2" />
              <span>Hạn ngạch AI (Quotas)</span>
            </a>
          </RouterLink>
        </nav>

        <div class="p-4 border-t border-[#E5E7EB] space-y-3">
          <div class="px-3 py-2.5 rounded-xl bg-[#F8FAFC] border border-[#E5E7EB] flex items-center justify-between text-xs">
            <span class="text-[#64748B] font-medium flex items-center gap-1.5">
              <Activity class="w-3.5 h-3.5 text-emerald-600" :stroke-width="2.2" />
              API Gateway
            </span>
            <span class="font-mono font-bold text-emerald-700 text-[11px]">● ONLINE</span>
          </div>

          <button
            type="button"
            class="w-full flex items-center justify-center gap-2 text-xs font-bold text-red-600 p-2.5 rounded-xl hover:bg-red-50 transition-colors cursor-pointer border border-transparent hover:border-red-200"
            @click="handleLogout"
          >
            <LogOut class="w-4.5 h-4.5" :stroke-width="2.2" />
            <span>Đăng xuất hệ thống</span>
          </button>
        </div>
      </aside>

      <!-- Admin Content Area -->
      <div class="flex-1 flex flex-col min-w-0">
        <header class="h-16 bg-white/95 backdrop-blur-md border-b border-[#E5E7EB] px-4 sm:px-6 flex items-center justify-between shrink-0 sticky top-0 z-20">
          <div class="flex items-center gap-2.5">
            <Badge variant="primary">Admin Portal</Badge>
            <span class="text-xs text-[#E5E7EB] hidden sm:inline">|</span>
            <span class="text-xs text-[#64748B] hidden sm:inline">
              Phiên quản trị: <strong class="text-[#334155] font-mono">{{ authStore.user?.email }}</strong>
            </span>
          </div>

          <!-- Mobile Admin Nav Links -->
          <div class="flex md:hidden items-center gap-1">
            <RouterLink
              to="/admin/users"
              class="px-2.5 py-1.5 rounded-lg text-xs font-bold text-[#64748B]"
              active-class="bg-[#EDE9FE] !text-[#6D28D9]"
            >
              Học viên
            </RouterLink>
            <RouterLink
              to="/admin/stats"
              class="px-2.5 py-1.5 rounded-lg text-xs font-bold text-[#64748B]"
              active-class="bg-[#EDE9FE] !text-[#6D28D9]"
            >
              Thống kê
            </RouterLink>
            <RouterLink
              to="/admin/quotas"
              class="px-2.5 py-1.5 rounded-lg text-xs font-bold text-[#64748B]"
              active-class="bg-[#EDE9FE] !text-[#6D28D9]"
            >
              Quotas
            </RouterLink>
          </div>

          <div class="flex items-center gap-3">
            <button
              type="button"
              class="text-xs font-bold text-[#EF4444] hover:underline cursor-pointer flex items-center gap-1.5"
              @click="handleLogout"
            >
              <LogOut class="w-3.5 h-3.5" :stroke-width="2.2" />
              <span class="hidden sm:inline">Đăng xuất</span>
            </button>
          </div>
        </header>

        <main class="flex-1 px-4 sm:px-7 lg:px-[4.5rem] py-4 sm:py-5 lg:py-6 max-w-[var(--page-max-width)] w-full mx-auto">
          <RouterView />
        </main>
      </div>
    </div>

    <ToastContainer />
  </div>
</template>
