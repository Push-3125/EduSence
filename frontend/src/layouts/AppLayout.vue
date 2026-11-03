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
    title: 'TỔNG QUAN',
    items: [
      { to: '/dashboard', label: 'Trang chủ', icon: 'home' },
      { to: '/calendar', label: 'Lịch trình', icon: 'calendar_today' },
      { to: '/courses', label: 'Môn học', icon: 'menu_book' },
      { to: '/documents', label: 'Tài liệu', icon: 'folder', also: ['/summaries'] },
      { to: '/chat', label: 'Trợ lý AI', icon: 'smart_toy', also: ['/questions', '/practice'] },
      { to: '/plans', label: 'Kế hoạch', icon: 'checklist' },
      { to: '/assignments', label: 'Bài tập', icon: 'assignment' },
      { to: '/exams', label: 'Lịch thi', icon: 'event_available' },
    ],
  },
  settings: {
    title: 'CÀI ĐẶT & HỒ SƠ',
    items: [
      { to: '/settings/profile', label: 'Hồ sơ cá nhân', icon: 'person' },
      { to: '/settings/quota', label: 'Hạn mức sử dụng AI', icon: 'smart_toy' },
      { to: '/settings/security', label: 'Bảo mật & mật khẩu', icon: 'lock' },
      { to: '/settings/notifications', label: 'Thông báo', icon: 'notifications' },
      { to: '/settings/appearance', label: 'Cài đặt giao diện', icon: 'palette' },
    ],
  },
  admin: {
    title: 'QUẢN TRỊ HỆ THỐNG',
    items: [
      { to: '/admin/users', label: 'Người dùng', icon: 'group' },
      { to: '/admin/stats', label: 'Thống kê & hạn mức AI', icon: 'query_stats' },
    ],
  },
}

const AI_QUICK_MODES = [
  {
    to: '/chat',
    name: 'Hỏi đáp giáo trình',
    role: 'Trợ lý RAG trích dẫn nguồn',
    icon: 'smart_toy',
    badge: 'bg-primary-soft text-primary-strong',
  },
  {
    to: '/summaries',
    name: 'Tóm tắt trọng tâm',
    role: 'Cô đọng chương & bài giảng',
    icon: 'auto_stories',
    badge: 'bg-success-soft text-success',
  },
  {
    to: '/questions',
    name: 'Luyện đề & Chấm bài',
    role: 'Trắc nghiệm & Tự luận Rubric',
    icon: 'quiz',
    badge: 'bg-warning-soft text-warning',
  },
]

const MOBILE_BOTTOM_TABS: NavItem[] = [
  { to: '/dashboard', label: 'Trang chủ', icon: 'home' },
  { to: '/courses', label: 'Môn học', icon: 'menu_book' },
  { to: '/documents', label: 'Tài liệu', icon: 'folder', also: ['/summaries'] },
  { to: '/chat', label: 'Trợ lý AI', icon: 'smart_toy', also: ['/questions', '/practice'] },
  { to: '/assignments', label: 'Bài tập', icon: 'assignment' },
]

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
  <div class="min-h-screen bg-surface pb-24 lg:pb-8" :class="zenActive ? '' : 'lg:pl-[276px]'">
    <a
      href="#main-content"
      class="sr-only focus:not-sr-only focus:fixed focus:top-3 focus:left-3 focus:z-50 focus:rounded-full focus:bg-primary focus:px-5 focus:py-2.5 focus:font-bold focus:text-on-primary focus:shadow-cta"
    >
      Đi tới nội dung chính
    </a>

    <!-- Mobile Backdrop -->
    <div
      v-if="drawerOpen"
      class="fixed inset-0 z-30 bg-inverse/45 backdrop-blur-xs lg:hidden"
      aria-hidden="true"
      @click="drawerOpen = false"
    />

    <!-- Left Floating Card Sidebar (Exact Coursue Reference Proportions) -->
    <aside
      v-if="!zenActive"
      class="fixed inset-y-0 left-0 z-40 flex w-[264px] flex-col overflow-y-auto overscroll-contain border-r-2 border-line bg-card p-5 transition-transform duration-200 ease-out lg:inset-y-4 lg:left-4 lg:w-[248px] lg:rounded-[28px] lg:border-2 lg:shadow-card lg:translate-x-0"
      :class="drawerOpen ? 'translate-x-0' : '-translate-x-full'"
    >
      <div class="flex items-center justify-between gap-2 px-1">
        <AppLogo to="/dashboard" />
        <span v-if="area === 'admin'" class="chip">Quản trị</span>
        <button
          type="button"
          class="btn-icon btn-icon-sm lg:hidden"
          aria-label="Đóng menu"
          @click="drawerOpen = false"
        >
          <AppIcon name="close" :size="16" />
        </button>
      </div>

      <!-- Primary Navigation ("OVERVIEW" in Reference Image) -->
      <nav class="mt-6" :aria-label="section.title">
        <p class="mb-2.5 px-3 text-[11px] font-extrabold tracking-widest text-ink-3 uppercase">
          {{ section.title }}
        </p>
        <ul class="space-y-1">
          <li v-for="item in section.items" :key="item.to">
            <RouterLink
              :to="item.to"
              class="flex items-center gap-3 rounded-2xl px-3.5 py-2.5 text-sm font-bold transition-colors duration-150"
              :class="
                isActive(item)
                  ? 'bg-primary-soft text-primary-strong'
                  : 'text-ink-2 hover:bg-muted hover:text-ink'
              "
              :aria-current="isActive(item) ? 'page' : undefined"
            >
              <AppIcon
                :name="item.icon"
                :size="20"
                :fill="isActive(item)"
                :class="isActive(item) ? 'text-primary' : 'text-ink-2'"
              />
              {{ item.label }}
            </RouterLink>
          </li>
          <li v-if="area === 'settings'" class="pt-1.5">
            <RouterLink
              :to="{ path: '/settings/security', hash: '#danger' }"
              class="flex items-center gap-3 rounded-2xl px-3.5 py-2.5 text-sm font-bold text-danger hover:bg-danger-soft"
            >
              <AppIcon name="warning" :size="20" />
              Vùng nguy hiểm
            </RouterLink>
          </li>
        </ul>
      </nav>

      <!-- Middle Companion Section ("FRIENDS" in Reference Image -> AI Study Modes) -->
      <div v-if="area === 'student'" class="mt-6 border-t border-line pt-5">
        <p class="mb-2.5 px-3 text-[11px] font-extrabold tracking-widest text-ink-3 uppercase">
          GÓC TỰ HỌC AI
        </p>
        <ul class="space-y-2">
          <li v-for="mode in AI_QUICK_MODES" :key="mode.to">
            <RouterLink
              :to="mode.to"
              class="flex items-center gap-2.5 rounded-2xl px-2.5 py-2 transition-colors hover:bg-muted"
            >
              <span
                class="flex size-8 shrink-0 items-center justify-center rounded-full"
                :class="mode.badge"
              >
                <AppIcon :name="mode.icon" :size="16" />
              </span>
              <span class="min-w-0 flex-1">
                <span class="block truncate text-xs font-extrabold text-ink">{{ mode.name }}</span>
                <span class="block truncate text-[11px] font-medium text-ink-3">{{
                  mode.role
                }}</span>
              </span>
            </RouterLink>
          </li>
        </ul>
      </div>

      <!-- Bottom Settings & Logout ("SETTINGS" in Reference Image) -->
      <div class="mt-auto border-t border-line pt-5">
        <p class="mb-2 px-3 text-[11px] font-extrabold tracking-widest text-ink-3 uppercase">
          CÀI ĐẶT
        </p>
        <div class="space-y-1">
          <template v-if="area === 'student'">
            <RouterLink
              to="/settings/profile"
              class="flex items-center gap-3 rounded-2xl px-3.5 py-2 text-sm font-bold text-ink-2 hover:bg-muted hover:text-ink"
            >
              <AppIcon name="settings" :size="19" />
              Cài đặt
            </RouterLink>
          </template>
          <RouterLink
            v-else
            to="/dashboard"
            class="flex items-center gap-3 rounded-2xl px-3.5 py-2 text-sm font-bold text-ink-2 hover:bg-muted hover:text-ink"
          >
            <AppIcon name="school" :size="19" />
            Về góc học tập
          </RouterLink>
          <RouterLink
            v-if="auth.isAdmin && area !== 'admin'"
            to="/admin/users"
            class="flex items-center gap-3 rounded-2xl px-3.5 py-2 text-sm font-bold text-ink-2 hover:bg-muted hover:text-ink"
          >
            <AppIcon name="admin_panel_settings" :size="19" />
            Quản trị viên
          </RouterLink>
          <button
            type="button"
            class="flex w-full cursor-pointer items-center gap-3 rounded-2xl px-3.5 py-2 text-sm font-bold text-danger hover:bg-danger-soft"
            @click="logout"
          >
            <AppIcon name="logout" :size="19" />
            Đăng xuất
          </button>
        </div>
      </div>
    </aside>

    <!-- Top Search & Filter Bar (Matching Reference Top Pill Search + Filter Icon) -->
    <header
      class="mx-auto flex max-w-[1420px] items-center justify-between gap-3 px-4 pt-4 pb-2 sm:px-6 lg:px-8"
    >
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
        <RouterLink v-else to="/questions" class="btn btn-soft btn-sm">
          <AppIcon name="arrow_back" :size="16" />Thoát chế độ tập trung
        </RouterLink>

        <form class="relative flex flex-1 items-center gap-2.5 max-w-2xl" role="search" @submit.prevent="search">
          <div class="relative flex-1">
            <AppIcon
              name="search"
              :size="19"
              class="pointer-events-none absolute top-3.5 left-4 text-ink-3"
            />
            <input
              v-model="searchText"
              class="h-12 w-full rounded-full border-2 border-line bg-card pr-4 pl-11 text-sm font-medium text-ink outline-none transition-colors placeholder:text-ink-3 focus:border-primary focus:ring-4 focus:ring-primary/15"
              type="search"
              placeholder="Tìm kiếm môn học, giáo trình của bạn tại đây..."
              aria-label="Tìm kiếm tài liệu"
            />
          </div>
          <RouterLink
            to="/documents"
            class="btn-icon shrink-0"
            aria-label="Bộ lọc tài liệu"
            title="Bộ lọc tài liệu"
          >
            <AppIcon name="filter_alt" :size="20" />
          </RouterLink>
        </form>
      </div>

      <div class="flex items-center gap-2.5">
        <RouterLink
          to="/notifications"
          class="btn-icon relative"
          :aria-label="`Thông báo, ${notifications.unreadCount} chưa đọc`"
        >
          <AppIcon name="notifications" />
          <span
            v-if="notifications.unreadCount > 0"
            class="absolute -top-0.5 -right-0.5 flex size-4 items-center justify-center rounded-full bg-danger text-[10px] font-extrabold text-card"
            aria-hidden="true"
          >
            {{ notifications.unreadCount > 9 ? '9+' : notifications.unreadCount }}
          </span>
        </RouterLink>

        <div class="relative">
          <button
            type="button"
            class="flex size-10 cursor-pointer items-center justify-center overflow-hidden rounded-full border-2 border-primary bg-primary-soft font-extrabold text-primary-strong transition-transform duration-150 ease-out enabled:active:scale-[0.96] focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-primary"
            aria-label="Mở menu tài khoản"
            aria-haspopup="true"
            :aria-expanded="menuOpen"
            @click="menuOpen = !menuOpen"
          >
            <img
              v-if="auth.user?.avatar_url"
              :src="auth.user.avatar_url"
              alt=""
              class="size-full object-cover"
            />
            <span v-else>{{ (auth.user?.full_name || 'SV').slice(0, 1).toUpperCase() }}</span>
          </button>
          <div
            v-if="menuOpen"
            class="absolute top-12 right-0 z-50 w-64 rounded-3xl border-2 border-line bg-card p-3 shadow-card"
            @keydown.esc="menuOpen = false"
          >
            <p class="truncate px-3 pt-1 text-sm font-extrabold text-ink">
              {{ auth.user?.full_name }}
            </p>
            <p class="truncate px-3 pb-2 text-xs font-medium text-ink-2">{{ auth.user?.email }}</p>
            <div class="border-t-2 border-line pt-2 space-y-1">
              <RouterLink
                to="/settings/profile"
                class="block rounded-2xl px-3 py-2 text-sm font-bold hover:bg-muted"
              >
                Hồ sơ cá nhân
              </RouterLink>
              <RouterLink
                to="/settings/appearance"
                class="block rounded-2xl px-3 py-2 text-sm font-bold hover:bg-muted"
              >
                Tùy chỉnh giao diện
              </RouterLink>
              <button
                type="button"
                class="w-full cursor-pointer rounded-2xl px-3 py-2 text-left text-sm font-bold text-danger hover:bg-danger-soft"
                @click="logout"
              >
                Đăng xuất
              </button>
            </div>
          </div>
        </div>
      </div>
    </header>

    <main id="main-content" class="mx-auto max-w-[1420px] px-4 py-4 sm:px-6 lg:px-8">
      <RouterView />
    </main>

    <!-- Mobile Bottom Tab Bar -->
    <nav
      v-if="!zenActive && area === 'student'"
      aria-label="Điều hướng nhanh trên di động"
      class="fixed inset-x-3 bottom-3 z-30 flex items-center justify-around rounded-full border-2 border-line bg-card/95 px-2 py-1.5 shadow-card backdrop-blur lg:hidden"
    >
      <RouterLink
        v-for="tab in MOBILE_BOTTOM_TABS"
        :key="tab.to"
        :to="tab.to"
        class="flex flex-col items-center gap-0.5 rounded-full px-3 py-1 text-[11px] font-bold transition-colors"
        :class="isActive(tab) ? 'bg-primary text-on-primary' : 'text-ink-2'"
      >
        <AppIcon :name="tab.icon" :size="18" />
        <span>{{ tab.label }}</span>
      </RouterLink>
    </nav>

    <ToastHost />
  </div>
</template>
