<script setup lang="ts">
import { RouterLink, RouterView, useRouter } from 'vue-router';
import { Users, BarChart3, Sliders, LogOut, Shield } from 'lucide-vue-next';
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
  <div class="min-h-screen bg-background flex flex-col font-sans text-text-primary">
    <MockBanner />

    <div class="flex flex-1 relative">
      <!-- Admin Sidebar -->
      <aside
        aria-label="Điều hướng quản trị"
        class="hidden md:flex flex-col w-60 xl:w-64 bg-surface border-r border-border shrink-0 sticky top-0 h-screen overflow-y-auto"
      >
        <div class="h-16 px-6 border-b border-border flex items-center justify-between shrink-0">
          <div class="flex items-center gap-3">
            <Shield class="w-7 h-7 text-primary-text shrink-0" :stroke-width="2.2" />
            <div>
              <span class="text-base font-extrabold text-text-primary tracking-tight block leading-tight">
                EduSense Studio
              </span>
              <span class="text-[10px] font-mono font-bold text-primary-text uppercase tracking-widest block mt-0.5">
                ADMIN CONSOLE
              </span>
            </div>
          </div>
        </div>

        <div class="px-6 pt-5 pb-2">
          <span class="text-[10px] font-mono font-bold uppercase tracking-wider text-text-muted">
            Quản trị vận hành
          </span>
        </div>

        <nav aria-label="Menu quản trị" class="px-4 space-y-1.5 flex-1">
          <RouterLink
            to="/admin/users"
            v-slot="{ isActive }"
            custom
          >
            <a
              href="/admin/users"
              :aria-current="isActive ? 'page' : undefined"
              :class="`flex items-center gap-3 px-3.5 py-2.5 rounded-xl text-sm font-bold transition-all focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-primary ${
                isActive
                  ? 'bg-primary-container text-on-primary-container shadow-2xs'
                  : 'text-text-primary hover:bg-surface-container hover:text-primary-text'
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
              :aria-current="isActive ? 'page' : undefined"
              :class="`flex items-center gap-3 px-3.5 py-2.5 rounded-xl text-sm font-bold transition-all focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-primary ${
                isActive
                  ? 'bg-primary-container text-on-primary-container shadow-2xs'
                  : 'text-text-primary hover:bg-surface-container hover:text-primary-text'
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
              :aria-current="isActive ? 'page' : undefined"
              :class="`flex items-center gap-3 px-3.5 py-2.5 rounded-xl text-sm font-bold transition-all focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-primary ${
                isActive
                  ? 'bg-primary-container text-on-primary-container shadow-2xs'
                  : 'text-text-primary hover:bg-surface-container hover:text-primary-text'
              }`"
              @click.prevent="router.push('/admin/quotas')"
            >
              <Sliders class="w-5 h-5" :stroke-width="2.2" />
              <span>Hạn ngạch AI (Quotas)</span>
            </a>
          </RouterLink>
        </nav>

        <div class="p-4 border-t border-border">
          <button
            type="button"
            class="w-full min-h-[44px] flex items-center justify-center gap-2 text-xs font-bold text-error px-3 py-2.5 rounded-xl hover:bg-error-container transition-colors cursor-pointer border border-transparent hover:border-error-border focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-primary"
            @click="handleLogout"
          >
            <LogOut class="w-4.5 h-4.5" :stroke-width="2.2" />
            <span>Đăng xuất hệ thống</span>
          </button>
        </div>
      </aside>

      <!-- Admin Content Area -->
      <div class="flex-1 flex flex-col min-w-0">
        <header class="bg-surface/95 backdrop-blur-md border-b border-border shrink-0 sticky top-0 z-20 md:h-16">
          <div class="h-14 md:h-full px-4 sm:px-6 flex items-center justify-between">
            <div class="flex items-center gap-2.5 min-w-0">
              <Badge variant="primary">Admin Portal</Badge>
              <span class="text-xs text-border hidden sm:inline">|</span>
              <span class="text-xs text-text-secondary hidden sm:inline truncate">
                Phiên quản trị: <strong class="text-text-primary font-mono">{{ authStore.user?.email }}</strong>
              </span>
            </div>

            <div class="flex items-center gap-3 md:hidden">
              <button
                type="button"
                aria-label="Đăng xuất hệ thống"
                class="min-h-[44px] px-2.5 rounded-xl text-xs font-bold text-error hover:bg-error-container cursor-pointer inline-flex items-center gap-1.5 focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-primary"
                @click="handleLogout"
              >
                <LogOut class="w-4 h-4" :stroke-width="2.2" />
                <span>Đăng xuất</span>
              </button>
            </div>
          </div>

          <!-- Mobile Admin Nav Links -->
          <nav
            aria-label="Điều hướng quản trị trên di động"
            class="flex md:hidden items-center gap-1.5 px-3 pb-2 border-t border-border/60 pt-1.5"
          >
            <RouterLink to="/admin/users" v-slot="{ isActive }" custom>
              <a
                href="/admin/users"
                :aria-current="isActive ? 'page' : undefined"
                :class="`flex-1 min-h-[44px] px-2.5 rounded-xl text-xs font-bold inline-flex items-center justify-center transition-colors focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-primary ${
                  isActive
                    ? 'bg-primary-container text-on-primary-container'
                    : 'text-text-secondary hover:bg-surface-container hover:text-text-primary'
                }`"
                @click.prevent="router.push('/admin/users')"
              >
                Học viên
              </a>
            </RouterLink>
            <RouterLink to="/admin/stats" v-slot="{ isActive }" custom>
              <a
                href="/admin/stats"
                :aria-current="isActive ? 'page' : undefined"
                :class="`flex-1 min-h-[44px] px-2.5 rounded-xl text-xs font-bold inline-flex items-center justify-center transition-colors focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-primary ${
                  isActive
                    ? 'bg-primary-container text-on-primary-container'
                    : 'text-text-secondary hover:bg-surface-container hover:text-text-primary'
                }`"
                @click.prevent="router.push('/admin/stats')"
              >
                Thống kê
              </a>
            </RouterLink>
            <RouterLink to="/admin/quotas" v-slot="{ isActive }" custom>
              <a
                href="/admin/quotas"
                :aria-current="isActive ? 'page' : undefined"
                :class="`flex-1 min-h-[44px] px-2.5 rounded-xl text-xs font-bold inline-flex items-center justify-center transition-colors focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-primary ${
                  isActive
                    ? 'bg-primary-container text-on-primary-container'
                    : 'text-text-secondary hover:bg-surface-container hover:text-text-primary'
                }`"
                @click.prevent="router.push('/admin/quotas')"
              >
                Hạn ngạch
              </a>
            </RouterLink>
          </nav>
        </header>

        <main class="flex-1 px-4 sm:px-6 lg:px-8 py-4 sm:py-5 lg:py-6 max-w-[var(--page-max-width)] w-full mx-auto">
          <RouterView />
        </main>
      </div>
    </div>

    <ToastContainer />
  </div>
</template>
