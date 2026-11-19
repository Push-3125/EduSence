<script setup lang="ts">
import { computed, onMounted, onUnmounted, ref, watch } from 'vue';
import { RouterLink, RouterView, useRoute, useRouter } from 'vue-router';
import { useQuery } from '@tanstack/vue-query';
import {
  Star,
  LayoutGrid,
  BookOpen,
  GitBranch,
  Sparkles,
  ChevronDown,
  Search,
  Bell,
  Menu,
  X,
  LogOut,
  User,
  Zap,
  FileText,
  CheckSquare,
  GraduationCap,
  Calendar,
  HelpCircle,
  Settings,
  Database,
} from 'lucide-vue-next';
import { useAuthStore } from '../../stores/auth';
import { useUIStore } from '../../stores/ui';
import * as notificationsApi from '../../api/notifications';
import * as documentsApi from '../../api/documents';
import { useCourses } from '../../features/courses/composables';
import { useCurrentSubscription } from '../../features/pricing/composables';
import MockBanner from '../MockBanner.vue';
import ToastContainer from '../ui/ToastContainer.vue';
import Badge from '../ui/Badge.vue';
import LearnerBreadcrumb from './LearnerBreadcrumb.vue';

const authStore = useAuthStore();
const uiStore = useUIStore();
const route = useRoute();
const router = useRouter();

const unreadCount = ref(0);
const isProfileMenuOpen = ref(false);
const isAiToolsOpen = ref(false);
const globalSearch = ref('');
const debouncedSearch = ref('');
const isSearchOpen = ref(false);

const profileMenuRef = ref<HTMLElement | null>(null);
const aiToolsRef = ref<HTMLElement | null>(null);
const searchContainerRef = ref<HTMLElement | null>(null);

let searchTimer: ReturnType<typeof setTimeout> | null = null;
watch(globalSearch, (val) => {
  if (searchTimer !== null) clearTimeout(searchTimer);
  searchTimer = setTimeout(() => {
    debouncedSearch.value = val.trim();
  }, 250);
});

const { data: coursesListData } = useCourses();
const { data: searchedDocsData, isFetching: isSearchingDocs } = useQuery({
  queryKey: computed(() => ['global-search-docs', debouncedSearch.value]),
  queryFn: () => documentsApi.listDocuments({ q: debouncedSearch.value, limit: 6 }),
  enabled: computed(() => debouncedSearch.value.length >= 1),
});

const normalizeSearchText = (text: string) =>
  text
    .normalize('NFD')
    .replace(/[\u0300-\u036f]/g, '')
    .toLowerCase();

const matchedCourses = computed(() => {
  const q = globalSearch.value.trim();
  if (!q) return [];
  const normQ = normalizeSearchText(q);
  return (coursesListData.value?.items || [])
    .filter(
      (c) =>
        normalizeSearchText(c.name).includes(normQ) ||
        normalizeSearchText(c.course_code || '').includes(normQ),
    )
    .slice(0, 4);
});

const matchedDocs = computed(() => {
  if (!debouncedSearch.value) return [];
  return (searchedDocsData.value?.items || []).slice(0, 5);
});

const handleGlobalSearchSubmit = () => {
  const q = globalSearch.value.trim();
  if (!q) return;
  isSearchOpen.value = false;
  if (matchedCourses.value.length > 0 && matchedDocs.value.length === 0) {
    void router.push(`/courses?q=${encodeURIComponent(q)}`);
  } else {
    void router.push(`/documents?q=${encodeURIComponent(q)}`);
  }
};

const fetchUnreadCount = async () => {
  try {
    const res = await notificationsApi.getUnreadCount();
    unreadCount.value = typeof res?.unread_count === 'number' ? res.unread_count : 0;
  } catch {
    unreadCount.value = 0;
  }
};

watch(
  () => route.path,
  () => {
    void fetchUnreadCount();
  },
  { immediate: true },
);

watch(
  () => route.fullPath,
  () => {
    uiStore.setMobileDrawerOpen(false);
    isProfileMenuOpen.value = false;
    isAiToolsOpen.value = false;
    isSearchOpen.value = false;
  },
);

const { data: currentSubscription } = useCurrentSubscription();
const isProSubscribed = computed(() =>
  Boolean(
    currentSubscription.value &&
      currentSubscription.value.is_active &&
      currentSubscription.value.plan_code === 'pro' &&
      currentSubscription.value.id,
  ),
);

const handleClickOutside = (e: MouseEvent) => {
  const target = e.target as Node;
  if (profileMenuRef.value && !profileMenuRef.value.contains(target)) {
    isProfileMenuOpen.value = false;
  }
  if (aiToolsRef.value && !aiToolsRef.value.contains(target)) {
    isAiToolsOpen.value = false;
  }
  if (searchContainerRef.value && !searchContainerRef.value.contains(target)) {
    isSearchOpen.value = false;
  }
};

onMounted(() => {
  document.addEventListener('mousedown', handleClickOutside);
});

onUnmounted(() => {
  document.removeEventListener('mousedown', handleClickOutside);
  if (searchTimer !== null) clearTimeout(searchTimer);
});

const handleLogout = async () => {
  await authStore.logoutSession();
  void router.push('/login');
};

const resolvedDisplayName = computed(
  () => authStore.user?.display_name?.trim() || authStore.user?.full_name?.trim() || 'Người muốn học',
);

const userInitial = computed(() => {
  const u = authStore.user;
  if (!u?.display_name?.trim() && !u?.full_name?.trim()) return 'Q';
  const sourceName = (u?.display_name?.trim() || u?.full_name?.trim() || '').trim();
  const parts = sourceName.split(/\s+/).filter(Boolean);
  if (parts.length >= 2) {
    return `${parts[0].charAt(0)}${parts[parts.length - 1].charAt(0)}`.toUpperCase();
  }
  return parts[0]?.charAt(0).toUpperCase() || 'Q';
});

const isAiToolsActive = computed(() =>
  ['/chat', '/documents', '/practice', '/question-bank', '/assignments', '/exams', '/pricing'].some(
    (path) => route.path.startsWith(path),
  ),
);

const isNavActive = (prefix: string) => {
  if (prefix === '/dashboard') {
    return route.path === '/dashboard' || route.path === '/';
  }
  return route.path.startsWith(prefix);
};
</script>

<template>
  <div class="min-h-screen bg-background flex flex-col font-sans text-text-primary">
    <MockBanner />

    <!-- Top Header Navbar -->
    <header class="h-16 bg-surface/95 backdrop-blur-md border-b border-border sticky top-0 z-30 shadow-[var(--elevation-card)]">
      <div class="max-w-7xl mx-auto px-3 sm:px-5 lg:px-6 h-full flex items-center justify-between gap-2 xl:gap-4">
        <!-- Left: Brand Logo & Title -->
        <RouterLink to="/dashboard" class="flex items-center gap-2.5 shrink-0 group">
          <div class="w-9 h-9 rounded-xl bg-[image:var(--gradient-brand)] text-on-primary flex items-center justify-center font-bold shadow-sm group-hover:scale-105 motion-reduce:group-hover:scale-100 transition-transform">
            <Star class="w-4.5 h-4.5 fill-current" aria-hidden="true" />
          </div>
          <div>
            <span class="text-lg font-extrabold text-text-primary tracking-tight block leading-tight">
              EduSense
            </span>
            <span class="text-[9.5px] font-mono font-bold text-primary-text tracking-widest block uppercase leading-none mt-0.5">
              STUDY BUDDY
            </span>
          </div>
        </RouterLink>

        <!-- Center: Navigation Tabs (Desktop) -->
        <nav class="hidden md:flex items-center gap-0.5 xl:gap-1.5 h-full min-w-0" aria-label="Điều hướng chính">
          <RouterLink
            to="/dashboard"
            :class="`h-16 px-2 xl:px-3.5 flex items-center gap-1.5 xl:gap-2 text-xs xl:text-sm font-bold tracking-tight transition-colors border-b-2 whitespace-nowrap ${
              isNavActive('/dashboard')
                ? 'text-primary-text border-primary'
                : 'text-text-secondary hover:text-primary-text border-transparent'
            }`"
          >
            <LayoutGrid class="w-4 h-4 xl:w-5 xl:h-5 shrink-0" :stroke-width="2.2" aria-hidden="true" />
            <span>Trang chủ</span>
          </RouterLink>

          <RouterLink
            to="/courses"
            :class="`h-16 px-2 xl:px-3.5 flex items-center gap-1.5 xl:gap-2 text-xs xl:text-sm font-bold tracking-tight transition-colors border-b-2 whitespace-nowrap ${
              isNavActive('/courses')
                ? 'text-primary-text border-primary'
                : 'text-text-secondary hover:text-primary-text border-transparent'
            }`"
          >
            <BookOpen class="w-4 h-4 xl:w-5 xl:h-5 shrink-0" :stroke-width="2.2" aria-hidden="true" />
            <span>Khóa học</span>
          </RouterLink>

          <RouterLink
            to="/study-plans"
            :class="`h-16 px-2 xl:px-3.5 flex items-center gap-1.5 xl:gap-2 text-xs xl:text-sm font-bold tracking-tight transition-colors border-b-2 whitespace-nowrap ${
              isNavActive('/study-plans')
                ? 'text-primary-text border-primary'
                : 'text-text-secondary hover:text-primary-text border-transparent'
            }`"
          >
            <GitBranch class="w-4 h-4 xl:w-5 xl:h-5 shrink-0" :stroke-width="2.2" aria-hidden="true" />
            <span>Lộ trình học</span>
          </RouterLink>

          <RouterLink
            to="/calendar"
            :class="`hidden xl:flex h-16 px-3 flex items-center gap-2 text-sm font-bold tracking-tight transition-colors border-b-2 whitespace-nowrap ${
              isNavActive('/calendar')
                ? 'text-primary-text border-primary'
                : 'text-text-secondary hover:text-primary-text border-transparent'
            }`"
          >
            <Calendar class="w-5 h-5 shrink-0" :stroke-width="2.2" aria-hidden="true" />
            <span>Thời khóa biểu</span>
          </RouterLink>

          <!-- Công cụ AI Dropdown -->
          <div ref="aiToolsRef" class="relative h-full flex items-center">
            <button
              type="button"
              :aria-expanded="isAiToolsOpen"
              :class="`h-16 px-2 xl:px-3.5 flex items-center gap-1.5 text-xs xl:text-sm font-bold tracking-tight transition-colors border-b-2 whitespace-nowrap cursor-pointer ${
                isAiToolsActive
                  ? 'text-primary-text border-primary'
                  : 'text-text-secondary hover:text-primary-text border-transparent'
              }`"
              @click="isAiToolsOpen = !isAiToolsOpen"
            >
              <Sparkles class="w-4 h-4 xl:w-5 xl:h-5 text-primary-text shrink-0" :stroke-width="2.2" aria-hidden="true" />
              <span>Công cụ AI</span>
              <ChevronDown
                :class="`w-4 h-4 transition-transform duration-200 motion-reduce:transition-none ${
                  isAiToolsOpen ? 'rotate-180 text-primary-text' : ''
                }`"
                aria-hidden="true"
              />
            </button>

            <div
              v-if="isAiToolsOpen"
              class="absolute top-full left-0 w-72 bg-surface-elevated rounded-2xl shadow-[var(--elevation-popover)] border border-border p-2 z-50 animate-in fade-in slide-in-from-top-2 motion-reduce:animate-none"
            >
              <div class="px-3 py-1.5 text-[10px] font-mono font-bold text-text-muted uppercase tracking-wider">
                Không gian Tự học Trực tuyến &amp; AI
              </div>
              <RouterLink
                to="/chat"
                class="flex items-center gap-3 px-3 py-2.5 rounded-xl text-xs font-bold text-text-primary hover:bg-primary-container/60 hover:text-on-primary-container transition-colors"
              >
                <Sparkles class="w-5 h-5 text-primary-text shrink-0" :stroke-width="2.2" aria-hidden="true" />
                <div>
                  <span class="block">Trợ lý AI (Hỏi đáp Tài liệu)</span>
                  <span class="text-[11px] font-normal text-text-secondary">
                    Hỏi đáp trực tuyến bám sát tài liệu học
                  </span>
                </div>
              </RouterLink>
              <RouterLink
                to="/documents"
                class="flex items-center gap-3 px-3 py-2.5 rounded-xl text-xs font-bold text-text-primary hover:bg-primary-container/60 hover:text-on-primary-container transition-colors"
              >
                <FileText class="w-5 h-5 text-primary-text shrink-0" :stroke-width="2.2" aria-hidden="true" />
                <div>
                  <span class="block">Kho tài liệu trực tuyến</span>
                  <span class="text-[11px] font-normal text-text-secondary">
                    Quản lý tài liệu theo từng khóa học
                  </span>
                </div>
              </RouterLink>
              <RouterLink
                to="/practice"
                class="flex items-center gap-3 px-3 py-2.5 rounded-xl text-xs font-bold text-text-primary hover:bg-primary-container/60 hover:text-on-primary-container transition-colors"
              >
                <HelpCircle class="w-5 h-5 text-primary-text shrink-0" :stroke-width="2.2" aria-hidden="true" />
                <div>
                  <span class="block">Luyện đề &amp; Kiểm tra AI</span>
                  <span class="text-[11px] font-normal text-text-secondary">
                    Sinh đề trắc nghiệm &amp; chấm tự luận online
                  </span>
                </div>
              </RouterLink>
              <RouterLink
                to="/question-bank"
                class="flex items-center gap-3 px-3 py-2.5 rounded-xl text-xs font-bold text-text-primary hover:bg-primary-container/60 hover:text-on-primary-container transition-colors"
              >
                <Database class="w-5 h-5 text-primary-text shrink-0" :stroke-width="2.2" aria-hidden="true" />
                <div>
                  <span class="block">Ngân hàng câu hỏi</span>
                  <span class="text-[11px] font-normal text-text-secondary">
                    Quản lý &amp; tạo đề từ câu hỏi đã tạo
                  </span>
                </div>
              </RouterLink>
              <div class="my-1.5 border-t border-border" />
              <RouterLink
                to="/assignments"
                class="flex items-center gap-3 px-3 py-2 rounded-xl text-xs font-semibold text-text-primary hover:bg-surface-container hover:text-primary-text"
              >
                <CheckSquare class="w-5 h-5 text-text-secondary" :stroke-width="2.2" aria-hidden="true" />
                <span>Bài tập &amp; Nhiệm vụ</span>
              </RouterLink>
              <RouterLink
                to="/exams"
                class="flex items-center gap-3 px-3 py-2 rounded-xl text-xs font-semibold text-text-primary hover:bg-surface-container hover:text-primary-text"
              >
                <GraduationCap class="w-5 h-5 text-text-secondary" :stroke-width="2.2" aria-hidden="true" />
                <span>Lịch kiểm tra trực tuyến</span>
              </RouterLink>
              <RouterLink
                to="/calendar"
                class="flex xl:hidden items-center gap-3 px-3 py-2 rounded-xl text-xs font-semibold text-text-primary hover:bg-surface-container hover:text-primary-text"
              >
                <Calendar class="w-5 h-5 text-text-secondary" :stroke-width="2.2" aria-hidden="true" />
                <span>Thời khóa biểu</span>
              </RouterLink>
            </div>
          </div>
        </nav>

        <!-- Right: Search, Notifications & Avatar -->
        <div class="flex items-center gap-2 sm:gap-3 shrink-0">
          <div ref="searchContainerRef" class="relative hidden md:block">
            <form class="relative" @submit.prevent="handleGlobalSearchSubmit">
              <Search
                class="w-4.5 h-4.5 text-text-muted absolute left-3 top-1/2 -translate-y-1/2 pointer-events-none"
                :stroke-width="2.2"
                aria-hidden="true"
              />
              <input
                v-model="globalSearch"
                type="text"
                placeholder="Tìm khóa học, tài liệu..."
                aria-label="Tìm kiếm khóa học hoặc tài liệu"
                class="w-36 lg:w-44 xl:w-52 pl-9.5 pr-7 py-1.5 bg-surface border border-outline rounded-lg text-xs text-text-primary placeholder:text-text-muted transition-all focus:outline-none focus:ring-2 focus:ring-primary focus:border-primary"
                @focus="() => { if (globalSearch.trim()) isSearchOpen = true; }"
                @input="isSearchOpen = Boolean(globalSearch.trim())"
                @keydown.esc="isSearchOpen = false"
              />
              <button
                v-if="globalSearch"
                type="button"
                aria-label="Xóa từ khóa tìm kiếm"
                class="absolute right-2 top-1/2 -translate-y-1/2 text-text-muted hover:text-text-primary cursor-pointer"
                @click="() => { globalSearch = ''; debouncedSearch = ''; isSearchOpen = false; }"
              >
                <X class="w-3.5 h-3.5" />
              </button>
            </form>

            <div
              v-if="isSearchOpen && globalSearch.trim().length > 0"
              class="absolute right-0 top-full mt-2 w-80 sm:w-96 bg-surface-elevated rounded-2xl shadow-[var(--elevation-popover)] border border-border overflow-hidden z-50"
            >
              <div class="max-h-80 overflow-y-auto divide-y divide-border">
                <div v-if="matchedCourses.length > 0" class="p-2">
                  <p class="px-2.5 py-1 text-[10px] font-bold uppercase tracking-wider text-text-muted">
                    Khóa học ({{ matchedCourses.length }})
                  </p>
                  <button
                    v-for="course in matchedCourses"
                    :key="course.id"
                    type="button"
                    class="w-full flex items-center gap-2.5 px-2.5 py-2 rounded-xl text-left hover:bg-surface-container-low transition-colors cursor-pointer"
                    @click="() => { isSearchOpen = false; router.push(`/courses/${course.id}`); }"
                  >
                    <BookOpen class="w-4 h-4 text-primary-text shrink-0" />
                    <div class="min-w-0 flex-1">
                      <p class="text-xs font-bold text-text-primary truncate">{{ course.name }}</p>
                      <p v-if="course.course_code" class="text-[11px] font-mono text-text-secondary truncate">
                        {{ course.course_code }}
                      </p>
                    </div>
                  </button>
                </div>

                <div v-if="matchedDocs.length > 0" class="p-2">
                  <p class="px-2.5 py-1 text-[10px] font-bold uppercase tracking-wider text-text-muted">
                    Tài liệu ({{ matchedDocs.length }})
                  </p>
                  <button
                    v-for="doc in matchedDocs"
                    :key="doc.id"
                    type="button"
                    class="w-full flex items-center gap-2.5 px-2.5 py-2 rounded-xl text-left hover:bg-surface-container-low transition-colors cursor-pointer"
                    @click="() => {
                      isSearchOpen = false;
                      if (doc.course_id) router.push(`/courses/${doc.course_id}`);
                      else router.push(`/documents?q=${encodeURIComponent(doc.title || doc.original_file_name)}`);
                    }"
                  >
                    <FileText class="w-4 h-4 text-primary-text shrink-0" />
                    <div class="min-w-0 flex-1">
                      <p class="text-xs font-semibold text-text-primary truncate">
                        {{ doc.title || doc.original_file_name }}
                      </p>
                      <p class="text-[11px] text-text-secondary truncate">{{ doc.original_file_name }}</p>
                    </div>
                  </button>
                </div>

                <div
                  v-if="matchedCourses.length === 0 && matchedDocs.length === 0"
                  class="px-4 py-5 text-center text-xs text-text-secondary"
                >
                  {{
                    isSearchingDocs
                      ? 'Đang tìm kiếm khóa học và tài liệu...'
                      : `Không tìm thấy kết quả cho "${globalSearch.trim()}".`
                  }}
                </div>
              </div>

              <div class="px-3 py-2 bg-surface-container-low border-t border-border flex items-center justify-between gap-2 text-[11px]">
                <button
                  type="button"
                  class="font-bold text-primary-text hover:underline cursor-pointer"
                  @click="() => { isSearchOpen = false; router.push(`/courses?q=${encodeURIComponent(globalSearch.trim())}`); }"
                >
                  Tìm trong Khóa học
                </button>
                <button
                  type="button"
                  class="font-bold text-primary-text hover:underline cursor-pointer"
                  @click="() => { isSearchOpen = false; router.push(`/documents?q=${encodeURIComponent(globalSearch.trim())}`); }"
                >
                  Tìm trong Tài liệu
                </button>
              </div>
            </div>
          </div>

          <RouterLink
            to="/notifications"
            :aria-label="`Xem thông báo (${unreadCount} chưa đọc)`"
            class="relative p-2 rounded-lg text-text-primary hover:text-primary-text hover:bg-surface-container-low transition-colors after:absolute after:-inset-1.5 sm:after:inset-0"
          >
            <Bell class="w-5 h-5" :stroke-width="2.2" aria-hidden="true" />
            <span
              v-if="unreadCount > 0"
              class="absolute -top-1 -right-1 min-w-[16px] h-4 px-1 rounded-full bg-error text-on-error text-[10px] font-mono font-bold flex items-center justify-center tabular-nums"
            >
              {{ unreadCount > 99 ? '99+' : unreadCount }}
            </span>
          </RouterLink>

          <div ref="profileMenuRef" class="relative">
            <button
              type="button"
              aria-label="Mở menu tài khoản"
              :aria-expanded="isProfileMenuOpen"
              class="relative w-9 h-9 rounded-full bg-primary-container text-on-primary-container border border-primary-border font-extrabold text-xs flex items-center justify-center cursor-pointer hover:ring-2 hover:ring-primary/30 transition-all after:absolute after:-inset-1.5 sm:after:inset-0"
              @click="isProfileMenuOpen = !isProfileMenuOpen"
            >
              {{ userInitial }}
            </button>

            <div
              v-if="isProfileMenuOpen"
              class="absolute right-0 top-full mt-2 w-64 bg-surface-elevated rounded-2xl shadow-[var(--elevation-popover)] border border-border overflow-hidden z-50 animate-in fade-in slide-in-from-top-2 motion-reduce:animate-none"
            >
              <div class="px-4 py-3.5 border-b border-border bg-surface-container-low">
                <p class="text-xs font-extrabold text-text-primary truncate">{{ resolvedDisplayName }}</p>
                <p class="text-[11px] font-mono text-text-secondary truncate mt-0.5">{{ authStore.user?.email }}</p>
                <div class="mt-2">
                  <Badge :variant="isProSubscribed ? 'primary' : 'lavender'">
                    {{ isProSubscribed ? 'Gói Pro' : 'Gói Miễn phí' }}
                  </Badge>
                </div>
              </div>

              <div class="p-1.5 space-y-0.5">
                <RouterLink
                  to="/profile"
                  class="flex items-center gap-2.5 px-3 py-2 rounded-xl text-xs font-bold text-text-primary hover:bg-primary-container/60 hover:text-on-primary-container transition-colors"
                >
                  <User class="w-4 h-4 text-primary-text shrink-0" :stroke-width="2.2" aria-hidden="true" />
                  <span>Hồ sơ cá nhân</span>
                </RouterLink>

                <RouterLink
                  to="/pricing"
                  class="flex items-center gap-2.5 px-3 py-2 rounded-xl text-xs font-bold text-text-primary hover:bg-primary-container/60 hover:text-on-primary-container transition-colors"
                >
                  <Zap class="w-4 h-4 text-primary-text shrink-0" :stroke-width="2.2" aria-hidden="true" />
                  <span>{{ isProSubscribed ? 'Quản lý gói Pro' : 'Nâng cấp gói' }}</span>
                </RouterLink>

                <RouterLink
                  to="/settings"
                  class="flex items-center gap-2.5 px-3 py-2 rounded-xl text-xs font-bold text-text-primary hover:bg-primary-container/60 hover:text-on-primary-container transition-colors"
                >
                  <Settings class="w-4 h-4 text-primary-text shrink-0" :stroke-width="2.2" aria-hidden="true" />
                  <span>Cài đặt</span>
                </RouterLink>
              </div>

              <div class="border-t border-border p-1.5">
                <button
                  type="button"
                  class="w-full flex items-center gap-2.5 px-3 py-2 rounded-xl text-xs font-bold text-error hover:bg-error-container text-left cursor-pointer transition-colors"
                  @click="handleLogout"
                >
                  <LogOut class="w-4 h-4 shrink-0" :stroke-width="2.2" aria-hidden="true" />
                  <span>Đăng xuất</span>
                </button>
              </div>
            </div>
          </div>

          <button
            type="button"
            class="relative md:hidden p-2 rounded-lg text-text-primary hover:bg-surface-container cursor-pointer after:absolute after:-inset-1"
            aria-label="Mở menu điều hướng"
            @click="uiStore.setMobileDrawerOpen(!uiStore.isMobileDrawerOpen)"
          >
            <Menu class="w-5 h-5" :stroke-width="2.2" aria-hidden="true" />
          </button>
        </div>
      </div>
    </header>

    <!-- Mobile Drawer -->
    <div
      v-if="uiStore.isMobileDrawerOpen"
      class="fixed inset-0 z-30 flex md:hidden bg-[var(--scrim)] backdrop-blur-xs animate-in fade-in motion-reduce:animate-none"
    >
      <div class="w-72 bg-surface-elevated h-full p-6 shadow-[var(--elevation-modal)] flex flex-col justify-between overflow-y-auto border-r border-border">
        <div>
          <div class="flex items-center justify-between pb-4 border-b border-border">
            <div class="flex items-center gap-2.5">
              <div class="w-8 h-8 rounded-xl bg-primary text-on-primary flex items-center justify-center font-bold">
                <Star class="w-4 h-4 fill-current" aria-hidden="true" />
              </div>
              <div>
                <span class="font-extrabold text-text-primary text-base">EduSense</span>
                <span class="text-[9px] font-bold text-primary-text block">STUDY BUDDY</span>
              </div>
            </div>
            <button
              type="button"
              aria-label="Đóng menu điều hướng"
              class="relative p-1.5 rounded-lg text-text-muted hover:text-text-primary hover:bg-surface-container after:absolute after:-inset-2 cursor-pointer"
              @click="uiStore.setMobileDrawerOpen(false)"
            >
              <X class="w-5 h-5" aria-hidden="true" />
            </button>
          </div>

          <form
            class="relative pt-4"
            @submit.prevent="() => { handleGlobalSearchSubmit(); uiStore.setMobileDrawerOpen(false); }"
          >
            <Search
              class="w-4 h-4 text-text-muted absolute left-3 top-[calc(50%+0.5rem)] -translate-y-1/2 pointer-events-none"
              :stroke-width="2.2"
              aria-hidden="true"
            />
            <input
              v-model="globalSearch"
              type="text"
              placeholder="Tìm khóa học, tài liệu..."
              aria-label="Tìm kiếm khóa học hoặc tài liệu"
              class="w-full pl-9 pr-3 py-2 bg-surface border border-outline rounded-xl text-xs text-text-primary placeholder:text-text-muted focus:outline-none focus:ring-2 focus:ring-primary"
            />
          </form>

          <nav class="py-4 space-y-1">
            <RouterLink
              to="/dashboard"
              :class="`flex items-center gap-3 px-3.5 py-2.5 rounded-xl text-sm font-semibold transition-colors ${
                isNavActive('/dashboard')
                  ? 'bg-primary-container text-on-primary-container'
                  : 'text-text-primary hover:bg-surface-container'
              }`"
            >
              <LayoutGrid class="w-4 h-4" aria-hidden="true" />
              <span>Trang chủ</span>
            </RouterLink>

            <RouterLink
              to="/courses"
              :class="`flex items-center gap-3 px-3.5 py-2.5 rounded-xl text-sm font-semibold transition-colors ${
                isNavActive('/courses')
                  ? 'bg-primary-container text-on-primary-container'
                  : 'text-text-primary hover:bg-surface-container'
              }`"
            >
              <BookOpen class="w-4 h-4" aria-hidden="true" />
              <span>Khóa học</span>
            </RouterLink>

            <RouterLink
              to="/study-plans"
              :class="`flex items-center gap-3 px-3.5 py-2.5 rounded-xl text-sm font-semibold transition-colors ${
                isNavActive('/study-plans')
                  ? 'bg-primary-container text-on-primary-container'
                  : 'text-text-primary hover:bg-surface-container'
              }`"
            >
              <GitBranch class="w-4 h-4" aria-hidden="true" />
              <span>Lộ trình học</span>
            </RouterLink>

            <div class="pt-2 pb-1 px-3 text-[11px] font-bold text-text-muted uppercase">
              Công cụ học tập &amp; AI
            </div>

            <RouterLink
              to="/chat"
              :class="`flex items-center gap-3 px-3.5 py-2.5 rounded-xl text-xs font-semibold ${
                isNavActive('/chat')
                  ? 'bg-primary-container text-on-primary-container'
                  : 'text-text-primary hover:bg-surface-container'
              }`"
            >
              <Sparkles class="w-4 h-4 text-primary-text" aria-hidden="true" />
              <span>Trợ lý AI</span>
            </RouterLink>

            <RouterLink
              to="/documents"
              :class="`flex items-center gap-3 px-3.5 py-2.5 rounded-xl text-xs font-semibold ${
                isNavActive('/documents')
                  ? 'bg-primary-container text-on-primary-container'
                  : 'text-text-primary hover:bg-surface-container'
              }`"
            >
              <FileText class="w-4 h-4" aria-hidden="true" />
              <span>Kho tài liệu</span>
            </RouterLink>

            <RouterLink
              to="/practice"
              :class="`flex items-center gap-3 px-3.5 py-2.5 rounded-xl text-xs font-semibold ${
                isNavActive('/practice')
                  ? 'bg-primary-container text-on-primary-container'
                  : 'text-text-primary hover:bg-surface-container'
              }`"
            >
              <HelpCircle class="w-4 h-4" aria-hidden="true" />
              <span>Luyện thi &amp; Đề</span>
            </RouterLink>

            <RouterLink
              to="/question-bank"
              :class="`flex items-center gap-3 px-3.5 py-2.5 rounded-xl text-xs font-semibold ${
                isNavActive('/question-bank')
                  ? 'bg-primary-container text-on-primary-container'
                  : 'text-text-primary hover:bg-surface-container'
              }`"
            >
              <Database class="w-4 h-4" aria-hidden="true" />
              <span>Ngân hàng câu hỏi</span>
            </RouterLink>

            <RouterLink
              to="/assignments"
              :class="`flex items-center gap-3 px-3.5 py-2.5 rounded-xl text-xs font-semibold ${
                isNavActive('/assignments')
                  ? 'bg-primary-container text-on-primary-container'
                  : 'text-text-primary hover:bg-surface-container'
              }`"
            >
              <CheckSquare class="w-4 h-4" aria-hidden="true" />
              <span>Bài tập</span>
            </RouterLink>

            <RouterLink
              to="/exams"
              :class="`flex items-center gap-3 px-3.5 py-2.5 rounded-xl text-xs font-semibold ${
                isNavActive('/exams')
                  ? 'bg-primary-container text-on-primary-container'
                  : 'text-text-primary hover:bg-surface-container'
              }`"
            >
              <GraduationCap class="w-4 h-4" aria-hidden="true" />
              <span>Lịch thi</span>
            </RouterLink>

            <RouterLink
              to="/calendar"
              :class="`flex items-center gap-3 px-3.5 py-2.5 rounded-xl text-xs font-semibold ${
                isNavActive('/calendar')
                  ? 'bg-primary-container text-on-primary-container'
                  : 'text-text-primary hover:bg-surface-container'
              }`"
            >
              <Calendar class="w-4 h-4" aria-hidden="true" />
              <span>Thời khóa biểu</span>
            </RouterLink>

            <RouterLink
              to="/pricing"
              :class="`flex items-center gap-3 px-3.5 py-2.5 rounded-xl text-xs font-semibold ${
                isNavActive('/pricing')
                  ? 'bg-primary-container text-on-primary-container'
                  : 'text-text-primary hover:bg-surface-container'
              }`"
            >
              <Zap class="w-4 h-4 text-primary-text" aria-hidden="true" />
              <span>Gói cước Pro</span>
            </RouterLink>
          </nav>
        </div>

        <div class="pt-4 border-t border-border">
          <button
            type="button"
            class="w-full flex items-center gap-2.5 p-2 rounded-xl text-xs font-bold text-error hover:bg-error-container cursor-pointer"
            @click="handleLogout"
          >
            <LogOut class="w-4 h-4" aria-hidden="true" />
            <span>Đăng xuất</span>
          </button>
        </div>
      </div>
      <div class="flex-1" @click="uiStore.setMobileDrawerOpen(false)" />
    </div>

    <!-- Sticky Breadcrumb Row -->
    <LearnerBreadcrumb />

    <!-- Main Content Area -->
    <main class="max-w-7xl mx-auto px-4 sm:px-6 lg:px-8 py-4 w-full flex-1">
      <RouterView />
    </main>

    <ToastContainer />
  </div>
</template>
