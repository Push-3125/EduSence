<script setup lang="ts">
import { computed, onMounted, ref, watch } from 'vue'
import { useRoute, useRouter } from 'vue-router'

import AppIcon from '@/components/common/AppIcon.vue'
import AppLogo from '@/components/common/AppLogo.vue'
import ToastHost from '@/components/common/ToastHost.vue'
import { useAppearanceStore } from '@/stores/appearance'
import { useAuthStore } from '@/stores/auth'
import { useNotificationStore } from '@/stores/notifications'

interface NavItem {
  to: string
  label: string
  icon: string
  danger?: boolean
  also?: string[]
}

const NAV_SECTIONS: Record<'student' | 'settings' | 'admin', { title: string; items: NavItem[] }> = {
  student: {
    title: 'Tổng quan',
    items: [
      { to: '/dashboard', label: 'Trang chủ', icon: 'home' },
      { to: '/calendar', label: 'Lịch', icon: 'calendar_today' },
      { to: '/courses', label: 'Môn học', icon: 'menu_book' },
      { to: '/documents', label: 'Tài liệu', icon: 'folder', also: ['/summaries'] },
      { to: '/chat', label: 'Trợ lý AI', icon: 'smart_toy', also: ['/questions', '/practice'] },
      { to: '/plans', label: 'Kế hoạch', icon: 'checklist' },
      { to: '/assignments', label: 'Bài tập', icon: 'assignment' },
      { to: '/exams', label: 'Lịch thi', icon: 'event_available' },
    ],
  },
  settings: {
    title: 'Cài đặt & Hồ sơ',
    items: [
      { to: '/settings/profile', label: 'Hồ sơ cá nhân', icon: 'person' },
      { to: '/settings/quota', label: 'Hạn mức sử dụng AI', icon: 'smart_toy' },
      { to: '/settings/security', label: 'Bảo mật & mật khẩu', icon: 'lock' },
      { to: '/settings/notifications', label: 'Thông báo', icon: 'notifications' },
      { to: '/settings/appearance', label: 'Cài đặt giao diện', icon: 'palette' },
    ],
  },
  admin: {
    title: 'Hệ thống',
    items: [
      { to: '/admin/users', label: 'Người dùng', icon: 'group' },
      { to: '/admin/stats', label: 'Thống kê & hạn mức AI', icon: 'query_stats' },
    ],
  },
}

const route = useRoute()
const router = useRouter()
const auth = useAuthStore()
const appearance = useAppearanceStore()
const notifications = useNotificationStore()

const drawerOpen = ref(false)
const menuOpen = ref(false)
const searchText = ref('')

const area = computed(() => {
  if (route.path.startsWith('/admin')) return 'admin'
  if (route.path.startsWith('/settings')) return 'settings'
  return 'student'
})
const section = computed(() => NAV_SECTIONS[area.value])
const zenActive = computed(() => appearance.saved.zenFocus && route.path.startsWith('/practice'))

function isActive(item: NavItem): boolean {
  return [item.to, ...(item.also ?? [])].some((path) => route.path.startsWith(path))
}

function search(): void {
  const q = searchText.value.trim()
  if (q) void router.push({ path: '/documents', query: { q } })
}

async function logout(): Promise<void> {
  await auth.logout()
  await router.push({ name: 'login' })
}

onMounted(() => void notifications.refreshUnread())

watch(
  () => route.fullPath,
  () => {
    drawerOpen.value = false
    menuOpen.value = false
    void notifications.refreshUnread()
  },
)
</script>

<template>
  <div class="min-h-screen bg-surface" :class="zenActive ? '' : 'lg:pl-[264px]'">
    <a
      href="#main-content"
      class="sr-only focus:not-sr-only focus:fixed focus:top-2 focus:left-2 focus:z-50 focus:rounded-full focus:bg-card focus:px-4 focus:py-2"
    >
      Đi tới nội dung chính
    </a>

    <div v-if="drawerOpen" class="fixed inset-0 z-30 bg-inverse/40 lg:hidden" aria-hidden="true" @click="drawerOpen = false" />

    <aside
      v-if="!zenActive"
      class="fixed inset-y-0 left-0 z-40 flex w-[264px] flex-col overflow-y-auto bg-card p-6 shadow-card transition-transform lg:translate-x-0"
      :class="drawerOpen ? 'translate-x-0' : '-translate-x-full'"
    >
      <AppLogo to="/dashboard" />
      <span v-if="area === 'admin'" class="chip mt-2 self-start">Quản trị viên</span>

      <nav class="mt-7 flex-1" :aria-label="section.title">
        <p class="mb-3 px-3 text-xs font-medium tracking-wide text-ink-2 uppercase">{{ section.title }}</p>
        <ul class="space-y-1">
          <li v-for="item in section.items" :key="item.to">
            <RouterLink
              :to="item.to"
              class="flex items-center gap-3 rounded-field px-3 py-2.5 text-sm transition-colors"
              :class="isActive(item) ? 'bg-primary-tint font-medium text-primary' : 'text-ink-2 hover:bg-muted'"
              :aria-current="isActive(item) ? 'page' : undefined"
            >
              <AppIcon :name="item.icon" />
              {{ item.label }}
            </RouterLink>
          </li>
          <li v-if="area === 'settings'" class="pt-3">
            <RouterLink
              :to="{ path: '/settings/security', hash: '#danger' }"
              class="flex items-center gap-3 rounded-field px-3 py-2.5 text-sm text-danger hover:bg-danger-soft"
            >
              <AppIcon name="warning" />
              Vùng nguy hiểm
            </RouterLink>
          </li>
        </ul>
      </nav>

      <div class="mt-6 space-y-1">
        <template v-if="area === 'student'">
          <p class="mb-3 px-3 text-xs font-medium tracking-wide text-ink-2 uppercase">Cài đặt</p>
          <RouterLink to="/settings/profile" class="flex items-center gap-3 rounded-field px-3 py-2.5 text-sm text-ink-2 hover:bg-muted">
            <AppIcon name="settings" />
            Cài đặt
          </RouterLink>
        </template>
        <RouterLink v-else to="/dashboard" class="flex items-center gap-3 rounded-field px-3 py-2.5 text-sm text-ink-2 hover:bg-muted">
          <AppIcon name="school" />
          Về trang sinh viên
        </RouterLink>
        <RouterLink
          v-if="auth.isAdmin && area !== 'admin'"
          to="/admin/users"
          class="flex items-center gap-3 rounded-field px-3 py-2.5 text-sm text-ink-2 hover:bg-muted"
        >
          <AppIcon name="admin_panel_settings" />
          Quản trị hệ thống
        </RouterLink>
        <button
          type="button"
          class="flex w-full cursor-pointer items-center gap-3 rounded-field px-3 py-2.5 text-sm text-danger hover:bg-danger-soft"
          @click="logout"
        >
          <AppIcon name="logout" />
          Đăng xuất
        </button>
      </div>
    </aside>

    <header class="sticky top-0 z-20 flex h-[68px] items-center justify-between gap-3 bg-card/80 px-4 backdrop-blur sm:px-8">
      <div class="flex min-w-0 flex-1 items-center gap-3">
        <button
          v-if="!zenActive"
          type="button"
          class="btn-icon lg:hidden"
          aria-label="Mở menu điều hướng"
          :aria-expanded="drawerOpen"
          @click="drawerOpen = true"
        >
          <AppIcon name="menu" />
        </button>
        <RouterLink v-else to="/questions" class="btn btn-ghost"><AppIcon name="arrow_back" :size="18" />Thoát chế độ tập trung</RouterLink>
        <form v-if="route.path === '/dashboard'" class="relative hidden w-full max-w-md sm:block" role="search" @submit.prevent="search">
          <AppIcon name="search" class="absolute top-2.5 left-4 text-ink-2" />
          <input
            v-model="searchText"
            class="field-input !min-h-11 !rounded-full pl-12"
            type="search"
            placeholder="Tìm kiếm tài liệu..."
            aria-label="Tìm kiếm tài liệu"
          />
        </form>
      </div>

      <div class="flex items-center gap-3">
        <RouterLink to="/notifications" class="btn-icon relative" :aria-label="`Thông báo, ${notifications.unreadCount} chưa đọc`">
          <AppIcon name="notifications" />
          <span v-if="notifications.unreadCount > 0" class="absolute top-1.5 right-1.5 size-2.5 rounded-full bg-primary" aria-hidden="true" />
        </RouterLink>

        <div class="relative">
          <button
            type="button"
            class="flex size-10 cursor-pointer items-center justify-center overflow-hidden rounded-full bg-primary-strong text-card focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-primary"
            aria-label="Mở menu tài khoản"
            aria-haspopup="true"
            :aria-expanded="menuOpen"
            @click="menuOpen = !menuOpen"
          >
            <img v-if="auth.user?.avatar_url" :src="auth.user.avatar_url" alt="" class="size-full object-cover" />
            <AppIcon v-else name="person" />
          </button>
          <div v-if="menuOpen" class="absolute top-12 right-0 w-64 rounded-field bg-card p-2 shadow-card" @keydown.esc="menuOpen = false">
            <p class="truncate px-3 pt-2 text-sm font-semibold">{{ auth.user?.full_name }}</p>
            <p class="truncate px-3 pb-2 text-xs text-ink-2">{{ auth.user?.email }}</p>
            <RouterLink to="/settings/profile" class="block rounded-lg px-3 py-2 text-sm hover:bg-muted">Hồ sơ cá nhân</RouterLink>
            <button type="button" class="w-full cursor-pointer rounded-lg px-3 py-2 text-left text-sm text-danger hover:bg-danger-soft" @click="logout">
              Đăng xuất
            </button>
          </div>
        </div>
      </div>
    </header>

    <main id="main-content" class="mx-auto max-w-[1024px] p-4 pb-12 sm:px-8">
      <RouterView />
    </main>

    <ToastHost />
  </div>
</template>
