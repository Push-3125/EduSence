<script setup lang="ts">
import { computed, onMounted, ref, watch } from 'vue'
import { useRoute, useRouter } from 'vue-router'

import AppIcon from '@/components/common/AppIcon.vue'
import AppLogo from '@/components/common/AppLogo.vue'
import ToastHost from '@/components/common/ToastHost.vue'
import { useAuthStore } from '@/stores/auth'
import { useNotificationStore } from '@/stores/notifications'

interface NavItem {
  to: string
  label: string
  icon: string
  matchPrefixes?: string[]
}

const PRIMARY_NAV_ITEMS: NavItem[] = [
  { to: '/dashboard', label: 'Trang chủ', icon: 'dashboard', matchPrefixes: ['/dashboard'] },
  { to: '/courses', label: 'Khóa học', icon: 'menu_book', matchPrefixes: ['/courses'] },
  { to: '/plans', label: 'Lộ trình học', icon: 'insights', matchPrefixes: ['/plans', '/calendar'] },
]

const AI_TOOL_ITEMS: NavItem[] = [
  { to: '/chat', label: 'Hỏi đáp AI (RAG)', icon: 'smart_toy', matchPrefixes: ['/chat'] },
  { to: '/documents', label: 'Kho tài liệu giáo trình', icon: 'folder', matchPrefixes: ['/documents'] },
  { to: '/questions', label: 'Luyện đề & Chấm bài', icon: 'quiz', matchPrefixes: ['/questions', '/practice'] },
  { to: '/summaries', label: 'Tóm tắt chuyên sâu', icon: 'auto_awesome', matchPrefixes: ['/summaries'] },
]

const route = useRoute()
const router = useRouter()
const auth = useAuthStore()
const notifications = useNotificationStore()

const drawerOpen = ref(false)
const menuOpen = ref(false)
const aiMenuOpen = ref(false)
const searchText = ref('')

const isDashboard = computed(() => route.path === '/dashboard' || route.name === 'home' || route.path === '/')
const isCourseDetail = computed(() => route.name === 'course-detail' || /^\/courses\/[^/]+$/.test(route.path))

const currentBreadcrumb = computed(() => {
  if (isCourseDetail.value) {
    return {
      backTo: '/courses',
      label: 'Quay lại',
      current: 'Chi tiết môn học',
    }
  }
  if (route.path.startsWith('/courses')) return { current: 'Môn học' }
  if (route.path.startsWith('/dashboard')) return { current: 'Trang chủ' }
  if (route.path.startsWith('/plans')) return { current: 'Lộ trình học' }
  if (route.path.startsWith('/calendar')) return { current: 'Lịch học' }
  if (route.path.startsWith('/chat')) return { current: 'Hỏi đáp AI' }
  if (route.path.startsWith('/documents')) return { current: 'Kho tài liệu' }
  if (route.path.startsWith('/questions') || route.path.startsWith('/practice')) return { current: 'Luyện đề & Bài tập' }
  if (route.path.startsWith('/assignments')) return { current: 'Bài tập môn học' }
  if (route.path.startsWith('/exams')) return { current: 'Lịch thi' }
  if (route.path.startsWith('/settings')) return { current: 'Cài đặt hệ thống' }
  if (route.path.startsWith('/admin')) return { current: 'Quản trị hệ thống' }
  return { current: 'Tổng quan' }
})

const isAiActive = computed(() => {
  return AI_TOOL_ITEMS.some((tool) => tool.matchPrefixes?.some((prefix) => route.path.startsWith(prefix)))
})

function isNavItemActive(item: NavItem): boolean {
  return (item.matchPrefixes ?? [item.to]).some((prefix) => route.path.startsWith(prefix))
}

function search(): void {
  const q = searchText.value.trim()
  if (q) {
    if (route.path.startsWith('/courses')) {
      // In courses page
      void router.push({ path: '/courses', query: { q } })
    } else {
      void router.push({ path: '/documents', query: { q } })
    }
  }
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
    aiMenuOpen.value = false
    void notifications.refreshUnread()
  },
)
</script>

<template>
  <div class="min-h-screen bg-surface text-ink flex flex-col">
    <a
      href="#main-content"
      class="sr-only focus:not-sr-only focus:fixed focus:top-3 focus:left-3 focus:z-50 focus:rounded-full focus:bg-primary focus:px-4 focus:py-2 focus:font-semibold focus:text-on-primary focus:shadow-cta"
    >
      Đi tới nội dung chính
    </a>

    <!-- Top Navigation Bar (Matching uploaded screenshot) -->
    <header class="sticky top-0 z-30 w-full border-b border-line bg-card/95 backdrop-blur-md">
      <div class="mx-auto flex h-16 max-w-[1600px] items-center justify-between px-4 sm:px-6 lg:px-8 gap-4">
        <!-- Left: Logo & Mobile Hamburger -->
        <div class="flex items-center gap-4">
          <button
            type="button"
            class="btn-icon btn-icon-sm lg:hidden"
            aria-label="Mở menu"
            @click="drawerOpen = !drawerOpen"
          >
            <AppIcon name="menu" :size="20" />
          </button>
          <AppLogo to="/dashboard" />
        </div>

        <!-- Center: Primary Navigation Tabs (Horizontal) -->
        <nav class="hidden lg:flex items-center gap-1 h-full" aria-label="Điều hướng chính">
          <RouterLink
            v-for="item in PRIMARY_NAV_ITEMS"
            :key="item.to"
            :to="item.to"
            class="relative flex items-center gap-2 px-4 h-full text-sm font-medium transition-colors hover:text-primary"
            :class="isNavItemActive(item) ? 'text-primary font-semibold' : 'text-ink-2'"
          >
            <AppIcon :name="item.icon" :size="19" :class="isNavItemActive(item) ? 'text-primary' : 'text-ink-3'" />
            <span>{{ item.label }}</span>
            <!-- Active Bottom Indicator Line -->
            <span
              v-if="isNavItemActive(item)"
              class="absolute bottom-0 inset-x-2 h-0.5 bg-primary rounded-t-full"
            />
          </RouterLink>

          <!-- Dropdown: Công cụ AI -->
          <div class="relative h-full flex items-center">
            <button
              type="button"
              class="flex items-center gap-2 px-4 h-full text-sm font-medium transition-colors hover:text-primary"
              :class="isAiActive ? 'text-primary font-semibold' : 'text-ink-2'"
              @click="aiMenuOpen = !aiMenuOpen"
            >
              <AppIcon name="auto_awesome" :size="19" :class="isAiActive ? 'text-primary' : 'text-ink-3'" />
              <span>Công cụ AI</span>
              <AppIcon name="expand_more" :size="16" class="transition-transform duration-150" :class="aiMenuOpen ? 'rotate-180' : ''" />
              <span
                v-if="isAiActive"
                class="absolute bottom-0 inset-x-2 h-0.5 bg-primary rounded-t-full"
              />
            </button>

            <!-- Dropdown Menu for AI Tools -->
            <div
              v-if="aiMenuOpen"
              class="absolute top-14 left-0 z-50 w-64 rounded-2xl border border-line bg-card p-2 shadow-card"
              @keydown.esc="aiMenuOpen = false"
            >
              <RouterLink
                v-for="tool in AI_TOOL_ITEMS"
                :key="tool.to"
                :to="tool.to"
                class="flex items-center gap-3 rounded-xl px-3 py-2.5 text-xs font-medium text-ink-2 hover:bg-muted hover:text-ink transition-colors"
                :class="isNavItemActive(tool) ? 'bg-primary-soft text-primary font-semibold' : ''"
                @click="aiMenuOpen = false"
              >
                <AppIcon :name="tool.icon" :size="18" :class="isNavItemActive(tool) ? 'text-primary' : 'text-ink-3'" />
                <span>{{ tool.label }}</span>
              </RouterLink>
            </div>
          </div>
        </nav>

        <!-- Right: Search, Notifications & User Avatar -->
        <div class="flex items-center gap-3">
          <!-- Search input (Chỉ duy nhất trang chủ có thanh tìm kiếm ở trên header) -->
          <form
            v-if="isDashboard"
            class="relative hidden sm:block w-48 md:w-64"
            role="search"
            @submit.prevent="search"
          >
            <AppIcon
              name="search"
              :size="18"
              class="pointer-events-none absolute top-2.5 left-3 text-ink-3"
            />
            <input
              v-model="searchText"
              class="h-9.5 w-full rounded-lg border border-line bg-muted/50 pr-4 pl-9 text-xs font-normal text-ink outline-none transition-colors placeholder:text-ink-3 focus:border-primary focus:bg-card focus:ring-2 focus:ring-primary/15"
              type="search"
              placeholder="Tìm kiếm môn học, tài liệu..."
              aria-label="Tìm kiếm"
            />
          </form>

          <!-- Notifications -->
          <RouterLink
            to="/notifications"
            class="btn-icon btn-icon-sm relative"
            :aria-label="`Thông báo, ${notifications.unreadCount} chưa đọc`"
          >
            <AppIcon name="notifications" :size="19" />
            <span
              v-if="notifications.unreadCount > 0"
              class="absolute -top-0.5 -right-0.5 flex size-4 items-center justify-center rounded-full bg-danger text-[9px] font-bold text-white"
            >
              {{ notifications.unreadCount > 9 ? '9+' : notifications.unreadCount }}
            </span>
          </RouterLink>

          <!-- User Avatar & Dropdown -->
          <div class="relative">
            <button
              type="button"
              class="flex size-9 cursor-pointer items-center justify-center overflow-hidden rounded-full border border-line bg-primary-soft font-semibold text-primary text-sm hover:border-primary transition-colors focus:outline-none"
              aria-label="Menu tài khoản"
              @click="menuOpen = !menuOpen"
            >
              <img
                v-if="auth.user?.avatar_url"
                :src="auth.user.avatar_url"
                alt=""
                class="size-full object-cover"
              />
              <span v-else>{{ (auth.user?.full_name || 'H').slice(0, 1).toUpperCase() }}</span>
            </button>

            <!-- Profile Dropdown -->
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
                @click="menuOpen = false"
              >
                <AppIcon name="person" :size="17" class="text-ink-3" />
                <span>Hồ sơ cá nhân</span>
              </RouterLink>
              <RouterLink
                to="/settings/security"
                class="flex items-center gap-2.5 rounded-xl px-3 py-2 text-xs font-medium text-ink-2 hover:bg-muted hover:text-ink transition-colors"
                @click="menuOpen = false"
              >
                <AppIcon name="settings" :size="17" class="text-ink-3" />
                <span>Cài đặt</span>
              </RouterLink>
              <RouterLink
                to="/settings/quota"
                class="flex items-center gap-2.5 rounded-xl px-3 py-2 text-xs font-medium text-ink-2 hover:bg-muted hover:text-ink transition-colors"
                @click="menuOpen = false"
              >
                <AppIcon name="smart_toy" :size="17" class="text-ink-3" />
                <span>Hạn mức AI</span>
              </RouterLink>
              <RouterLink
                to="/settings/appearance"
                class="flex items-center gap-2.5 rounded-xl px-3 py-2 text-xs font-medium text-ink-2 hover:bg-muted hover:text-ink transition-colors"
                @click="menuOpen = false"
              >
                <AppIcon name="palette" :size="17" class="text-ink-3" />
                <span>Tùy chỉnh giao diện</span>
              </RouterLink>

              <div v-if="auth.isAdmin" class="border-t border-line mt-1 pt-1">
                <RouterLink
                  to="/admin/users"
                  class="flex items-center gap-2.5 rounded-xl px-3 py-2 text-xs font-medium text-ink-2 hover:bg-muted hover:text-ink transition-colors"
                  @click="menuOpen = false"
                >
                  <AppIcon name="admin_panel_settings" :size="17" class="text-ink-3" />
                  <span>Quản trị viên</span>
                </RouterLink>
              </div>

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

    <!-- Sub-header Breadcrumb Bar (Matching screenshot "← Quay lại / Chi tiết môn học") -->
    <div class="border-b border-line/60 bg-surface/50">
      <div class="mx-auto flex max-w-[1600px] items-center justify-between px-4 sm:px-6 lg:px-8 py-2.5">
        <div class="flex items-center gap-2 text-xs font-medium text-ink-2">
          <template v-if="isCourseDetail">
            <button
              type="button"
              class="flex items-center gap-1.5 text-ink hover:text-primary transition-colors cursor-pointer"
              @click="router.push('/courses')"
            >
              <AppIcon name="arrow_back" :size="15" />
              <span class="font-semibold">Quay lại</span>
            </button>
            <span class="text-ink-3">/</span>
            <span class="text-ink-3">Chi tiết môn học</span>
          </template>
          <template v-else>
            <RouterLink to="/dashboard" class="text-ink-3 hover:text-ink transition-colors">Trang chủ</RouterLink>
            <span class="text-ink-3">/</span>
            <span class="font-semibold text-ink">{{ currentBreadcrumb.current }}</span>
          </template>
        </div>
      </div>
    </div>

    <!-- Mobile Drawer -->
    <div
      v-if="drawerOpen"
      class="fixed inset-0 z-40 bg-ink/30 backdrop-blur-xs lg:hidden"
      aria-hidden="true"
      @click="drawerOpen = false"
    />
    <aside
      class="fixed inset-y-0 left-0 z-50 flex w-72 flex-col justify-between overflow-y-auto border-r border-line bg-card p-5 transition-transform duration-200 ease-out lg:hidden"
      :class="drawerOpen ? 'translate-x-0' : '-translate-x-full'"
    >
      <div>
        <div class="flex items-center justify-between">
          <AppLogo to="/dashboard" />
          <button type="button" class="btn-icon btn-icon-sm" @click="drawerOpen = false">
            <AppIcon name="close" :size="18" />
          </button>
        </div>

        <nav class="mt-6 space-y-4">
          <p class="px-2 text-[10px] font-bold uppercase tracking-wider text-ink-3">Học tập</p>
          <div class="space-y-1">
            <RouterLink
              v-for="item in PRIMARY_NAV_ITEMS"
              :key="item.to"
              :to="item.to"
              class="flex items-center gap-3 rounded-xl px-3 py-2 text-sm font-medium transition-colors"
              :class="isNavItemActive(item) ? 'bg-primary-soft text-primary font-semibold' : 'text-ink-2 hover:bg-muted'"
              @click="drawerOpen = false"
            >
              <AppIcon :name="item.icon" :size="18" />
              <span>{{ item.label }}</span>
            </RouterLink>
          </div>

          <p class="px-2 pt-2 text-[10px] font-bold uppercase tracking-wider text-ink-3">Công cụ AI</p>
          <div class="space-y-1">
            <RouterLink
              v-for="tool in AI_TOOL_ITEMS"
              :key="tool.to"
              :to="tool.to"
              class="flex items-center gap-3 rounded-xl px-3 py-2 text-sm font-medium transition-colors"
              :class="isNavItemActive(tool) ? 'bg-primary-soft text-primary font-semibold' : 'text-ink-2 hover:bg-muted'"
              @click="drawerOpen = false"
            >
              <AppIcon :name="tool.icon" :size="18" />
              <span>{{ tool.label }}</span>
            </RouterLink>
          </div>

          <p class="px-2 pt-2 text-[10px] font-bold uppercase tracking-wider text-ink-3">Cài đặt & Tài khoản</p>
          <div class="space-y-1">
            <RouterLink
              to="/settings/profile"
              class="flex items-center gap-3 rounded-xl px-3 py-2 text-sm font-medium text-ink-2 hover:bg-muted transition-colors"
              @click="drawerOpen = false"
            >
              <AppIcon name="person" :size="18" />
              <span>Hồ sơ cá nhân</span>
            </RouterLink>
            <RouterLink
              to="/settings/security"
              class="flex items-center gap-3 rounded-xl px-3 py-2 text-sm font-medium text-ink-2 hover:bg-muted transition-colors"
              @click="drawerOpen = false"
            >
              <AppIcon name="settings" :size="18" />
              <span>Cài đặt bảo mật</span>
            </RouterLink>
            <RouterLink
              to="/settings/quota"
              class="flex items-center gap-3 rounded-xl px-3 py-2 text-sm font-medium text-ink-2 hover:bg-muted transition-colors"
              @click="drawerOpen = false"
            >
              <AppIcon name="smart_toy" :size="18" />
              <span>Hạn mức AI</span>
            </RouterLink>
            <RouterLink
              to="/settings/appearance"
              class="flex items-center gap-3 rounded-xl px-3 py-2 text-sm font-medium text-ink-2 hover:bg-muted transition-colors"
              @click="drawerOpen = false"
            >
              <AppIcon name="palette" :size="18" />
              <span>Tùy chỉnh giao diện</span>
            </RouterLink>
          </div>
        </nav>
      </div>

      <div class="border-t border-line pt-4">
        <button
          type="button"
          class="flex w-full items-center gap-3 rounded-xl px-3 py-2 text-sm font-medium text-danger hover:bg-danger-soft transition-colors"
          @click="logout"
        >
          <AppIcon name="logout" :size="18" />
          <span>Đăng xuất</span>
        </button>
      </div>
    </aside>

    <!-- Main Content Area -->
    <main id="main-content" class="flex-1 mx-auto w-full max-w-[1600px] px-4 sm:px-6 lg:px-8 py-6">
      <RouterView />
    </main>

    <ToastHost />
  </div>
</template>