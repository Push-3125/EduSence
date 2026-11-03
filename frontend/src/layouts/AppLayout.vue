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

interface NavGroup {
  title: string
  items: NavItem[]
}

const STUDENT_GROUPS: NavGroup[] = [
  {
    title: 'TỔNG QUAN HỌC TẬP',
    items: [
      { to: '/dashboard', label: 'Trang chủ', icon: 'dashboard' },
      { to: '/calendar', label: 'Lịch học', icon: 'calendar_today' },
      { to: '/courses', label: 'Môn học', icon: 'menu_book' },
      { to: '/assignments', label: 'Bài tập', icon: 'assignment' },
      { to: '/exams', label: 'Lịch thi', icon: 'event_available' },
      { to: '/plans', label: 'Kế hoạch', icon: 'checklist' },
    ],
  },
  {
    title: 'TRỢ LÝ AI & TỰ HỌC',
    items: [
      { to: '/chat', label: 'Hỏi đáp AI (RAG)', icon: 'smart_toy' },
      { to: '/documents', label: 'Tài liệu giáo trình', icon: 'folder', also: ['/summaries'] },
      { to: '/questions', label: 'Luyện đề & Chấm bài', icon: 'quiz', also: ['/practice'] },
    ],
  },
]

const SETTINGS_GROUP: NavGroup = {
  title: 'CÀI ĐẶT & HỒ SƠ',
  items: [
    { to: '/settings/profile', label: 'Hồ sơ cá nhân', icon: 'person' },
    { to: '/settings/quota', label: 'Hạn mức AI', icon: 'smart_toy' },
    { to: '/settings/security', label: 'Bảo mật & mật khẩu', icon: 'lock' },
    { to: '/settings/notifications', label: 'Cấu hình thông báo', icon: 'notifications' },
    { to: '/settings/appearance', label: 'Giao diện & màu sắc', icon: 'palette' },
  ],
}

const ADMIN_GROUP: NavGroup = {
  title: 'QUẢN TRỊ HỆ THỐNG',
  items: [
    { to: '/admin/users', label: 'Người dùng & phân quyền', icon: 'group' },
    { to: '/admin/stats', label: 'Thống kê & hạn mức AI', icon: 'query_stats' },
  ],
}

const MOBILE_BOTTOM_TABS: NavItem[] = [
  { to: '/dashboard', label: 'Trang chủ', icon: 'dashboard' },
  { to: '/courses', label: 'Môn học', icon: 'menu_book' },
  { to: '/chat', label: 'Trợ lý AI', icon: 'smart_toy', also: ['/questions', '/practice'] },
  { to: '/documents', label: 'Tài liệu', icon: 'folder', also: ['/summaries'] },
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

const area = computed<'student' | 'settings' | 'admin'>(() => {
  if (route.path.startsWith('/admin')) return 'admin'
  if (route.path.startsWith('/settings')) return 'settings'
  return 'student'
})

const activeGroups = computed<NavGroup[]>(() => {
  if (area.value === 'admin') return [ADMIN_GROUP]
  if (area.value === 'settings') return [SETTINGS_GROUP]
  return STUDENT_GROUPS
})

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
  <div class="min-h-screen bg-surface text-ink pb-20 lg:pb-6" :class="zenActive ? '' : 'lg:pl-[264px]'">
    <a
      href="#main-content"
      class="sr-only focus:not-sr-only focus:fixed focus:top-3 focus:left-3 focus:z-50 focus:rounded-full focus:bg-primary focus:px-4 focus:py-2 focus:font-semibold focus:text-on-primary focus:shadow-cta"
    >
      Đi tới nội dung chính
    </a>

    <!-- Mobile Drawer Backdrop -->
    <div
      v-if="drawerOpen"
      class="fixed inset-0 z-40 bg-ink/30 backdrop-blur-xs lg:hidden"
      aria-hidden="true"
      @click="drawerOpen = false"
    />

    <!-- Left Fixed Sidebar (Layout matching screen.png: Overview, Items, Settings & Logout at bottom) -->
    <aside
      v-if="!zenActive"
      class="fixed inset-y-0 left-0 z-50 flex w-[260px] flex-col justify-between overflow-y-auto overscroll-contain border-r border-line bg-card p-5 transition-transform duration-200 ease-out lg:z-30 lg:translate-x-0"
      :class="drawerOpen ? 'translate-x-0' : '-translate-x-full'"
    >
      <div>
        <!-- Top Logo -->
        <div class="flex items-center justify-between px-1">
          <AppLogo to="/dashboard" />
          <button
            type="button"
            class="btn-icon btn-icon-sm lg:hidden"
            aria-label="Đóng menu"
            @click="drawerOpen = false"
          >
            <AppIcon name="close" :size="16" />
          </button>
        </div>

        <!-- Navigation Groups -->
        <nav class="mt-6 space-y-6" aria-label="Điều hướng hệ thống">
          <div v-for="group in activeGroups" :key="group.title">
            <p class="mb-2 px-3 text-[11px] font-semibold tracking-wider text-ink-3 uppercase">
              {{ group.title }}
            </p>
            <ul class="space-y-1">
              <li v-for="item in group.items" :key="item.to">
                <RouterLink
                  :to="item.to"
                  class="flex items-center gap-3 rounded-full px-3.5 py-2.5 text-sm font-medium transition-colors duration-150"
                  :class="
                    isActive(item)
                      ? 'bg-primary-soft text-primary font-semibold'
                      : 'text-ink-2 hover:bg-muted hover:text-ink'
                  "
                  :aria-current="isActive(item) ? 'page' : undefined"
                >
                  <AppIcon
                    :name="item.icon"
                    :size="20"
                    :fill="isActive(item)"
                    :class="isActive(item) ? 'text-primary' : 'text-ink-3'"
                  />
                  <span>{{ item.label }}</span>
                </RouterLink>
              </li>
            </ul>
          </div>
        </nav>
      </div>

      <!-- Bottom Pinned Section: Settings & Logout (Exact structure from screen.png) -->
      <div class="border-t border-line pt-4 mt-6">
        <p class="mb-2 px-3 text-[11px] font-semibold tracking-wider text-ink-3 uppercase">
          TÀI KHOẢN
        </p>
        <div class="space-y-1">
          <template v-if="area === 'student'">
            <RouterLink
              to="/settings/profile"
              class="flex items-center gap-3 rounded-full px-3.5 py-2 text-sm font-medium text-ink-2 hover:bg-muted hover:text-ink transition-colors"
            >
              <AppIcon name="settings" :size="19" class="text-ink-3" />
              <span>Cài đặt</span>
            </RouterLink>
          </template>
          <RouterLink
            v-else
            to="/dashboard"
            class="flex items-center gap-3 rounded-full px-3.5 py-2 text-sm font-medium text-ink-2 hover:bg-muted hover:text-ink transition-colors"
          >
            <AppIcon name="school" :size="19" class="text-primary" />
            <span>Về góc học tập</span>
          </RouterLink>

          <RouterLink
            v-if="auth.isAdmin && area !== 'admin'"
            to="/admin/users"
            class="flex items-center gap-3 rounded-full px-3.5 py-2 text-sm font-medium text-ink-2 hover:bg-muted hover:text-ink transition-colors"
          >
            <AppIcon name="admin_panel_settings" :size="19" class="text-ink-3" />
            <span>Quản trị viên</span>
          </RouterLink>

          <button
            type="button"
            class="flex w-full cursor-pointer items-center gap-3 rounded-full px-3.5 py-2 text-sm font-medium text-danger hover:bg-danger-soft transition-colors"
            @click="logout"
          >
            <AppIcon name="logout" :size="19" />
            <span>Đăng xuất</span>
          </button>
        </div>
      </div>
    </aside>

    <!-- Top Bar: Search Input, Quick Filter, Notifications, User Avatar -->
    <header class="sticky top-0 z-20 border-b border-line/60 bg-surface/90 px-4 py-3 backdrop-blur-md sm:px-6 lg:px-8">
      <div class="mx-auto flex max-w-[1400px] items-center justify-between gap-3">
        <!-- Left: Drawer Toggle (Mobile) + Real Search Bar (with document query) -->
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
            <AppIcon name="arrow_back" :size="16" />
            <span>Thoát tập trung</span>
          </RouterLink>

          <!-- Real Search input redirecting to /documents?q=... -->
          <form class="relative flex flex-1 items-center gap-2 max-w-xl" role="search" @submit.prevent="search">
            <div class="relative flex-1">
              <AppIcon
                name="search"
                :size="18"
                class="pointer-events-none absolute top-3 left-3.5 text-ink-3"
              />
              <input
                v-model="searchText"
                class="h-10 w-full rounded-full border border-line bg-card pr-4 pl-10 text-sm font-normal text-ink outline-none transition-colors placeholder:text-ink-3 focus:border-primary focus:ring-4 focus:ring-primary/15"
                type="search"
                placeholder="Tìm kiếm tài liệu, giáo trình, bài giảng..."
                aria-label="Tìm kiếm tài liệu"
              />
            </div>
            <RouterLink
              to="/documents"
              class="btn-icon btn-icon-sm shrink-0"
              aria-label="Bộ lọc tài liệu"
              title="Bộ lọc tài liệu"
            >
              <AppIcon name="filter_alt" :size="18" />
            </RouterLink>
          </form>
        </div>

        <!-- Right: Notifications & User Profile Menu -->
        <div class="flex items-center gap-2.5">
          <RouterLink
            to="/notifications"
            class="btn-icon relative"
            :aria-label="`Thông báo, ${notifications.unreadCount} chưa đọc`"
          >
            <AppIcon name="notifications" :size="20" />
            <span
              v-if="notifications.unreadCount > 0"
              class="absolute -top-0.5 -right-0.5 flex size-4 items-center justify-center rounded-full bg-danger text-[10px] font-bold text-card"
              aria-hidden="true"
            >
              {{ notifications.unreadCount > 9 ? '9+' : notifications.unreadCount }}
            </span>
          </RouterLink>

          <div class="relative">
            <button
              type="button"
              class="flex size-10 cursor-pointer items-center justify-center overflow-hidden rounded-full border border-line bg-primary-soft font-semibold text-primary transition-transform duration-150 ease-out hover:border-primary focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-primary"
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

            <!-- Dropdown Menu -->
            <div
              v-if="menuOpen"
              class="absolute top-12 right-0 z-50 w-60 rounded-2xl border border-line bg-card p-2.5 shadow-card"
              @keydown.esc="menuOpen = false"
            >
              <div class="px-3 py-2 border-b border-line mb-1">
                <p class="truncate text-sm font-semibold text-ink">
                  {{ auth.user?.full_name }}
                </p>
                <p class="truncate text-xs font-normal text-ink-3">{{ auth.user?.email }}</p>
              </div>

              <RouterLink
                to="/settings/profile"
                class="flex items-center gap-2.5 rounded-xl px-3 py-2 text-xs font-medium text-ink-2 hover:bg-muted hover:text-ink transition-colors"
              >
                <AppIcon name="person" :size="17" class="text-ink-3" />
                <span>Hồ sơ cá nhân</span>
              </RouterLink>
              <RouterLink
                to="/settings/appearance"
                class="flex items-center gap-2.5 rounded-xl px-3 py-2 text-xs font-medium text-ink-2 hover:bg-muted hover:text-ink transition-colors"
              >
                <AppIcon name="palette" :size="17" class="text-ink-3" />
                <span>Tùy chỉnh giao diện</span>
              </RouterLink>
              <RouterLink
                to="/settings/quota"
                class="flex items-center gap-2.5 rounded-xl px-3 py-2 text-xs font-medium text-ink-2 hover:bg-muted hover:text-ink transition-colors"
              >
                <AppIcon name="smart_toy" :size="17" class="text-ink-3" />
                <span>Hạn mức AI</span>
              </RouterLink>

              <div class="border-t border-line mt-1 pt-1">
                <button
                  type="button"
                  class="flex w-full cursor-pointer items-center gap-2.5 rounded-xl px-3 py-2 text-left text-xs font-semibold text-danger hover:bg-danger-soft transition-colors"
                  @click="logout"
                >
                  <AppIcon name="logout" :size="17" />
                  <span>Đăng xuất</span>
                </button>
              </div>
            </div>
          </div>
        </div>
      </div>
    </header>

    <!-- Main Content Area -->
    <main id="main-content" class="mx-auto max-w-[1400px] px-4 py-6 sm:px-6 lg:px-8">
      <RouterView />
    </main>

    <!-- Mobile Bottom Tab Navigation -->
    <nav
      v-if="!zenActive && area === 'student'"
      aria-label="Điều hướng nhanh trên di động"
      class="fixed inset-x-3 bottom-3 z-30 flex items-center justify-around rounded-full border border-line bg-card/95 px-2 py-1.5 shadow-card backdrop-blur-md lg:hidden"
    >
      <RouterLink
        v-for="tab in MOBILE_BOTTOM_TABS"
        :key="tab.to"
        :to="tab.to"
        class="flex flex-col items-center gap-0.5 rounded-full px-3 py-1 text-[10px] font-medium transition-colors"
        :class="isActive(tab) ? 'bg-primary text-on-primary font-semibold' : 'text-ink-3'"
      >
        <AppIcon :name="tab.icon" :size="18" />
        <span>{{ tab.label }}</span>
      </RouterLink>
    </nav>

    <ToastHost />
  </div>
</template>
