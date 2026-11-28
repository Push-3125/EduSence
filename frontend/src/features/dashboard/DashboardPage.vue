<script setup lang="ts">
import { computed, ref, watch } from 'vue';
import { RouterLink } from 'vue-router';
import { useQuery } from '@tanstack/vue-query';
import { getWeaknessAnalysis, syncWeaknessesToStudyPlan } from '../../api/progress';
import {
  BookOpen,
  Calendar as CalendarIcon,
  ChevronRight,
  Target,
  Sparkles,
  Clock,
  CheckCircle,
  AlertCircle,
  Zap,
  ArrowRight,
  RotateCw,
} from 'lucide-vue-next';
import { useAuthStore } from '../../stores/auth';
import { useUIStore } from '../../stores/ui';
import Badge from '../../components/ui/Badge.vue';
import Button from '../../components/ui/Button.vue';
import {
  useDashboardProgress,
  useDashboardCalendar,
  useDashboardSubscription,
} from './composables';
import { getDeadlineUrgency } from './urgencyUtils';
import { EDUSENSE_3D_ASSETS } from '../../components/ui/edusenseAssets';

const authStore = useAuthStore();
const uiStore = useUIStore();

const {
  data: progress,
  isLoading: isProgressLoading,
  isError: isProgressError,
  error: progressError,
  refetch: refetchProgress,
} = useDashboardProgress();

const {
  data: calendarData,
  isLoading: isCalendarLoading,
  isError: isCalendarError,
  refetch: refetchCalendar,
} = useDashboardCalendar();

const { data: subscription } = useDashboardSubscription();

const { data: weaknessData, refetch: refetchWeaknesses } = useQuery({
  queryKey: ['progress', 'weaknesses'],
  queryFn: () => getWeaknessAnalysis(),
  staleTime: 60_000,
});
const isSyncingWeakPlan = ref(false);

const handlePushWeaknessesToPlan = async () => {
  const firstWeak = weaknessData.value?.weak_items?.[0];
  if (!firstWeak || isSyncingWeakPlan.value) return;
  isSyncingWeakPlan.value = true;
  try {
    const res = await syncWeaknessesToStudyPlan(firstWeak.course_id);
    uiStore.addToast({
      title: 'Đã đồng bộ Kế hoạch học tập',
      description:
        res.added_items > 0
          ? `Đã đẩy ${res.added_items} chặng ôn bù ưu tiên lên đầu kế hoạch học tập.`
          : 'Các phần yếu ưu tiên đã có sẵn trong kế hoạch học tập của bạn.',
      variant: 'success',
    });
    void refetchWeaknesses();
  } catch (err: unknown) {
    uiStore.addToast({
      title: 'Không thể cập nhật Kế hoạch học tập',
      description: err instanceof Error ? err.message : 'Vui lòng thử lại sau.',
      variant: 'error',
    });
  } finally {
    isSyncingWeakPlan.value = false;
  }
};

watch([isProgressError, isCalendarError], ([pErr, cErr]) => {
  if (pErr || cErr) {
    uiStore.addToast({
      title: 'Không thể tải dữ liệu trang chủ',
      description:
        (progressError.value as Error)?.message ||
        'Vui lòng kiểm tra kết nối mạng và thử lại.',
      variant: 'error',
    });
  }
});

const isLoading = computed(() => isProgressLoading.value || isCalendarLoading.value);

const displayName = computed(() => {
  const u = authStore.user;
  const customDisplayName = u?.display_name?.trim();
  if (customDisplayName) return customDisplayName;
  if (!u?.full_name) return 'Bạn';
  const parts = u.full_name.trim().split(' ');
  return parts[parts.length - 1] || 'Bạn';
});

const totalCourses = computed(() => progress.value?.total_courses ?? 0);
const overallPercent = computed(() => Math.round(progress.value?.overall_progress_percent ?? 0));
const onTrackCount = computed(() => progress.value?.on_track_count ?? 0);
const atRiskCount = computed(() => progress.value?.at_risk_count ?? 0);
const overdueCount = computed(() => progress.value?.overdue_count ?? 0);
const coursesList = computed(() => progress.value?.courses ?? []);
const upcomingUrgentCount = computed(() =>
  typeof progress.value?.upcoming_urgent_deadlines === 'number'
    ? progress.value.upcoming_urgent_deadlines
    : 0,
);
const calendarEvents = computed(() => calendarData.value?.events ?? []);

const urgentEvents = computed(() =>
  calendarEvents.value.filter((e) => e.event_type === 'assignment' || e.event_type === 'exam'),
);
const upcomingEvents = computed(() => calendarEvents.value.slice(0, 3));

const formatShortDate = (iso: string) =>
  new Date(iso).toLocaleDateString('vi-VN', {
    weekday: 'short',
    day: '2-digit',
    month: '2-digit',
  });
</script>

<template>
  <!-- Loading Skeleton -->
  <div v-if="isLoading" class="space-y-6 animate-pulse" aria-label="Đang tải dữ liệu...">
    <div class="flex flex-col sm:flex-row items-start sm:items-center justify-between gap-4">
      <div class="space-y-2">
        <div class="h-8 w-64 bg-slate-200 rounded-xl" />
        <div class="h-4 w-96 bg-slate-200 rounded-lg" />
      </div>
      <div class="h-10 w-36 bg-slate-200 rounded-xl" />
    </div>
    <div class="h-48 w-full rounded-3xl bg-slate-200" />
    <div class="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-4 gap-4">
      <div v-for="i in 4" :key="i" class="h-24 rounded-2xl bg-slate-200" />
    </div>
    <div class="grid grid-cols-1 lg:grid-cols-12 gap-6">
      <div class="lg:col-span-7 h-80 rounded-2xl bg-slate-200" />
      <div class="lg:col-span-5 h-80 rounded-2xl bg-slate-200" />
    </div>
  </div>

  <!-- Error State -->
  <div
    v-else-if="isProgressError && !progress"
    class="bg-white rounded-3xl p-10 border border-[#E5E7EB] text-center space-y-4 max-w-lg mx-auto mt-8 shadow-xs"
  >
    <div class="flex items-center justify-center mx-auto">
      <AlertCircle class="w-10 h-10 text-red-600" :stroke-width="2" />
    </div>
    <div>
      <h2 class="text-lg font-extrabold text-[#334155]">
        Không thể tải dữ liệu tiến độ học tập
      </h2>
      <p class="text-xs text-[#64748B] mt-1">
        Đã có lỗi xảy ra khi truy vấn dữ liệu từ máy chủ. Vui lòng thử lại.
      </p>
    </div>
    <Button
      variant="primary"
      size="sm"
      @click="() => { refetchProgress(); refetchCalendar(); }"
    >
      <template #leftIcon>
        <RotateCw class="w-4 h-4" />
      </template>
      Tải lại trang
    </Button>
  </div>

  <!-- Empty State -->
  <div
    v-else-if="totalCourses === 0 && calendarEvents.length === 0"
    class="bg-white rounded-3xl p-10 border border-[#E5E7EB] text-center space-y-5 max-w-lg mx-auto mt-8 shadow-xs"
  >
    <div class="w-28 h-28 mx-auto rounded-2xl overflow-hidden border border-[#7C3AED]/20 shadow-xs">
      <img
        :src="EDUSENSE_3D_ASSETS.hero"
        alt="Không gian tự học EduSense"
        class="w-full h-full object-cover"
      />
    </div>
    <div>
      <h2 class="text-xl font-extrabold text-[#334155]">
        Chào mừng {{ displayName }} đến với EduSense!
      </h2>
      <p class="text-xs sm:text-sm text-[#64748B] mt-1.5 leading-relaxed">
        Bạn chưa đăng ký khóa học trực tuyến nào. Hãy khởi tạo khóa học đầu tiên để bắt đầu theo dõi tiến độ tự học và nhận hỗ trợ từ trợ lý AI.
      </p>
    </div>
    <div class="pt-2 flex justify-center gap-3">
      <RouterLink to="/courses">
        <Button variant="primary" size="sm">
          Bắt đầu thêm khóa học
          <template #rightIcon>
            <ArrowRight class="w-4 h-4" />
          </template>
        </Button>
      </RouterLink>
    </div>
  </div>

  <!-- Main Dashboard -->
  <div v-else class="space-y-6">
    <!-- Top Header -->
    <div class="flex flex-col sm:flex-row items-start sm:items-center justify-between gap-4">
      <div>
        <div class="flex items-center gap-2.5 flex-wrap">
          <h1 class="text-2xl sm:text-3xl font-extrabold text-[#334155] tracking-tight">
            Góc tự học của {{ displayName }}
          </h1>
          <Badge v-if="subscription" :variant="subscription.plan_code === 'pro' ? 'primary' : 'lavender'">
            {{ subscription.plan_code === 'pro' ? 'Gói Pro' : 'Gói Miễn phí' }}
            <template v-if="subscription.plan_code === 'pro' && typeof subscription.days_remaining === 'number'">
              • Còn {{ subscription.days_remaining }} ngày
            </template>
          </Badge>
        </div>
        <p class="text-xs sm:text-sm text-[#64748B] mt-1 font-medium">
          Không gian tự học thông minh dành cho mọi người muốn học và phát triển kỹ năng.
        </p>
      </div>

      <div class="flex items-center gap-2.5">
        <RouterLink to="/chat" class="shrink-0">
          <Button variant="primary" size="sm">
            <template #leftIcon>
              <Sparkles class="w-4 h-4" />
            </template>
            Hỏi đáp AI ngay
          </Button>
        </RouterLink>
      </div>
    </div>

    <!-- Hero Bento Banner -->
    <div class="relative overflow-hidden rounded-3xl bg-gradient-to-br from-[#6D28D9] via-[#7C3AED] to-[#5B21B6] p-6 sm:p-8 lg:p-9 text-white shadow-md border border-[#6D28D9]/30">
      <svg
        class="absolute -right-8 -bottom-12 w-64 sm:w-80 h-64 sm:h-80 text-white/10 pointer-events-none"
        viewBox="0 0 200 200"
        fill="currentColor"
        aria-hidden="true"
      >
        <path d="M100 0 C100 55 145 100 200 100 C145 100 100 145 100 200 C100 145 55 100 0 100 C55 100 100 55 100 0 Z" />
      </svg>

      <div class="relative z-10 grid grid-cols-1 lg:grid-cols-12 gap-6 items-center">
        <div class="lg:col-span-8 max-w-2xl">
          <div class="inline-flex items-center gap-1.5 px-3 py-1 rounded-full bg-white/15 backdrop-blur-xs border border-white/20 text-white text-[11px] font-bold tracking-wider uppercase mb-3">
            <Target class="w-4 h-4" :stroke-width="2.2" />
            <span>KHÔNG GIAN TỰ HỌC THÔNG MINH</span>
          </div>

          <h2 class="text-xl sm:text-2xl lg:text-3xl font-extrabold text-white mb-2 leading-tight tracking-tight">
            {{
              overallPercent >= 75
                ? 'Xuất sắc! Bạn đang duy trì nhịp độ tự học rất tốt'
                : overallPercent >= 50
                  ? 'Bạn đã hoàn thành hơn một nửa chặng đường!'
                  : 'Khởi đầu lộ trình tự học với mục tiêu rõ ràng!'
            }}
          </h2>

          <p class="text-xs sm:text-sm text-white/90 mb-5 leading-relaxed max-w-xl">
            Hệ thống đã tổng hợp từ {{ totalCourses }} khóa học đang theo dõi. Có {{ onTrackCount }} khóa học đang đúng tiến độ{{
              atRiskCount > 0 ? `, ${atRiskCount} khóa học cần tăng tốc ôn tập` : ''
            }}{{ overdueCount > 0 ? ` và ${overdueCount} việc quá hạn cần xử lý ngay.` : '.' }}
          </p>

          <div class="flex flex-wrap items-center gap-3">
            <RouterLink
              to="/courses"
              class="hero-cta inline-flex items-center gap-2 px-5 py-2.5 rounded-xl bg-white text-[#5B34E6] font-extrabold text-xs sm:text-sm shadow-sm hover:bg-[#EDE9FE] transition-all cursor-pointer"
            >
              <span>Xem danh sách khóa học</span>
            </RouterLink>
            <RouterLink
              to="/calendar"
              class="inline-flex items-center gap-2 px-5 py-2.5 rounded-xl bg-white/15 hover:bg-white/25 border border-white/25 text-white font-bold text-xs sm:text-sm transition-all cursor-pointer"
            >
              <span>Xem lịch học trực tuyến</span>
            </RouterLink>
          </div>
        </div>

        <div class="hidden lg:flex lg:col-span-4 justify-end">
          <div class="relative w-full max-w-[270px] rounded-2xl overflow-hidden border border-white/25 shadow-lg bg-white/10 backdrop-blur-xs p-2">
            <img
              :src="EDUSENSE_3D_ASSETS.hero"
              alt="Minh họa 3D không gian tri thức EduSense"
              class="w-full h-36 object-cover rounded-xl"
            />
            <div class="mt-2 px-2 py-1.5 rounded-xl bg-white/15 flex items-center justify-between text-[11px] font-semibold text-white">
              <span class="inline-flex items-center gap-1.5">
                <Sparkles class="w-3.5 h-3.5 text-[#EDE9FE]" />
                <span>Hệ sinh thái AI RAG</span>
              </span>
              <span class="font-mono font-bold text-[#EDE9FE]">{{ totalCourses }} môn</span>
            </div>
          </div>
        </div>
      </div>
    </div>

    <!-- 4 Stat Overview Cards -->
    <div class="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-4 gap-4 sm:gap-6">
      <RouterLink
        to="/courses"
        class="bg-white p-5 rounded-2xl border border-[#E5E7EB] hover:border-[#7C3AED] hover:shadow-md transition-all flex items-center justify-between shadow-2xs group cursor-pointer"
      >
        <div class="flex items-center gap-3.5">
          <BookOpen class="w-7 h-7 text-[#7C3AED] shrink-0" :stroke-width="2.2" />
          <div>
            <p class="text-xs text-[#64748B] font-semibold">Khóa học</p>
            <p class="text-lg font-extrabold text-[#334155] mt-0.5 tabular-nums">
              {{ totalCourses }} khóa học
            </p>
          </div>
        </div>
        <ChevronRight class="w-4.5 h-4.5 text-[#94A3B8] group-hover:text-[#7C3AED] group-hover:translate-x-0.5 transition-all" />
      </RouterLink>

      <div class="bg-white p-5 rounded-2xl border border-[#E5E7EB] shadow-2xs flex items-center justify-between">
        <div class="flex items-center gap-3.5">
          <CheckCircle class="w-7 h-7 text-emerald-600 shrink-0" :stroke-width="2.2" />
          <div>
            <p class="text-xs text-[#64748B] font-semibold">Đúng tiến độ</p>
            <p class="text-lg font-extrabold text-[#334155] mt-0.5 tabular-nums">
              {{ onTrackCount }} khóa học
            </p>
          </div>
        </div>
      </div>

      <RouterLink
        to="/calendar"
        class="bg-white p-5 rounded-2xl border border-[#E5E7EB] hover:border-[#7C3AED] hover:shadow-md transition-all flex items-center justify-between shadow-2xs group cursor-pointer"
      >
        <div class="flex items-center gap-3.5">
          <CalendarIcon class="w-7 h-7 text-sky-600 shrink-0" :stroke-width="2.2" />
          <div>
            <p class="text-xs text-[#64748B] font-semibold">Lịch học</p>
            <p class="text-lg font-extrabold text-[#334155] mt-0.5 tabular-nums">
              {{ calendarEvents.length }} sự kiện
            </p>
          </div>
        </div>
        <ChevronRight class="w-4.5 h-4.5 text-[#94A3B8] group-hover:text-[#7C3AED] group-hover:translate-x-0.5 transition-all" />
      </RouterLink>

      <RouterLink
        to="/pricing"
        class="bg-white p-5 rounded-2xl border border-[#E5E7EB] hover:border-[#7C3AED] hover:shadow-md transition-all flex items-center justify-between shadow-2xs group cursor-pointer"
      >
        <div class="flex items-center gap-3.5">
          <Zap class="w-7 h-7 text-[#7C3AED] shrink-0" :stroke-width="2.2" />
          <div>
            <p class="text-xs text-[#64748B] font-semibold">Gói đăng ký</p>
            <p class="text-base font-extrabold text-[#334155] mt-0.5 capitalize truncate">
              {{ subscription?.plan_code === 'pro' ? 'EduSense Pro' : 'Gói Miễn phí' }}
            </p>
          </div>
        </div>
        <ChevronRight class="w-4.5 h-4.5 text-[#94A3B8] group-hover:text-[#7C3AED] group-hover:translate-x-0.5 transition-all" />
      </RouterLink>
    </div>

    <!-- 2-Column Asymmetric Bento -->
    <div
      v-if="weaknessData?.has_weaknesses && weaknessData.weak_items.length > 0"
      class="bg-surface p-6 rounded-2xl border border-warning-border shadow-2xs space-y-4"
    >
      <div class="flex flex-col sm:flex-row sm:items-center justify-between gap-3">
        <div class="space-y-1">
          <div class="flex items-center gap-2">
            <AlertCircle class="w-5 h-5 text-warning shrink-0" aria-hidden="true" />
            <h2 class="text-base font-extrabold text-text-primary">
              Phần kiến thức cần ôn bù ({{ weaknessData.weak_items.length }})
            </h2>
          </div>
          <p class="text-xs text-text-secondary">
            {{
              weaknessData.review_plan?.summary_message ||
              'Các chương/CLO dưới 60% được ưu tiên ôn bù theo lộ trình 70% phần yếu + 30% củng cố.'
            }}
          </p>
        </div>
        <div class="flex flex-wrap items-center gap-2 shrink-0">
          <Button
            variant="outline"
            size="sm"
            :is-loading="isSyncingWeakPlan"
            @click="handlePushWeaknessesToPlan"
          >
            Đẩy lên đầu Kế hoạch học
          </Button>
          <RouterLink
            v-if="weaknessData.review_plan"
            :to="weaknessData.review_plan.practice_url"
          >
            <Button variant="primary" size="sm">
              Ôn bù 70/30 ngay
              <template #rightIcon>
                <ArrowRight class="w-3.5 h-3.5" />
              </template>
            </Button>
          </RouterLink>
        </div>
      </div>

      <div class="grid grid-cols-1 md:grid-cols-2 lg:grid-cols-3 gap-3">
        <div
          v-for="item in weaknessData.weak_items.slice(0, 6)"
          :key="`${item.course_id}-${item.chapter_id || item.clo_id || item.label}`"
          class="p-3.5 rounded-xl border border-border bg-surface-container-low/70 flex flex-col justify-between gap-2"
        >
          <div class="flex items-start justify-between gap-2">
            <p class="text-xs font-bold text-text-primary line-clamp-2">
              #{{ item.priority_rank }} · {{ item.label }}
            </p>
            <Badge variant="danger" class="shrink-0">
              {{ Math.round(item.weighted_percentage) }}%
            </Badge>
          </div>
          <div class="flex items-center justify-between gap-2 text-[11px] text-text-secondary">
            <span>{{ item.questions_answered }} câu đã làm</span>
            <RouterLink
              :to="item.summary_link"
              class="font-semibold text-primary-text hover:underline"
            >
              Xem tóm tắt →
            </RouterLink>
          </div>
        </div>
      </div>
    </div>

    <div class="grid grid-cols-1 lg:grid-cols-12 gap-6 pt-1">
      <!-- Left Column -->
      <div class="lg:col-span-7 bg-white p-6 rounded-3xl border border-[#E5E7EB] shadow-2xs space-y-5 flex flex-col justify-between">
        <div class="space-y-4">
          <div class="flex items-center justify-between">
            <div>
              <h2 class="text-base font-extrabold text-[#334155]">Tiến độ làm chủ môn học</h2>
              <p class="text-xs text-[#64748B]">
                Biểu đồ tiến độ bám sát mục tiêu học tập từng học phần trong kỳ
              </p>
            </div>
            <RouterLink to="/courses" class="text-xs font-bold text-[#7C3AED] hover:underline">
              Tất cả môn học
            </RouterLink>
          </div>

          <div
            v-if="coursesList.length > 0"
            class="p-4 rounded-2xl bg-gradient-to-r from-[#EDE9FE]/60 via-[#F8FAFC] to-[#EDE9FE]/30 dark:from-surface-container dark:via-surface-container-low dark:to-surface-container border border-[#7C3AED]/15 dark:border-border flex flex-col sm:flex-row sm:items-center justify-between gap-3"
          >
            <div class="flex items-center gap-3">
              <img
                :src="EDUSENSE_3D_ASSETS.mastery"
                alt="Minh họa tiến độ"
                class="w-11 h-11 rounded-xl object-cover border border-[#7C3AED]/20 shrink-0"
              />
              <div>
                <p class="text-xs font-extrabold text-[#334155]">
                  Phân bổ nhịp độ học tập ({{ coursesList.length }} học phần)
                </p>
                <p class="text-[11px] text-[#64748B]">
                  {{ onTrackCount }} môn đúng tiến độ • {{ atRiskCount }} môn cần chú ý
                </p>
              </div>
            </div>
            <div class="flex items-center gap-2 text-[11px] font-mono font-bold">
              <span class="px-2.5 py-1 rounded-lg bg-emerald-50 text-emerald-700 border border-emerald-200">
                Ổn định: {{ onTrackCount }}
              </span>
              <span
                v-if="overdueCount > 0"
                class="px-2.5 py-1 rounded-lg bg-rose-50 text-rose-700 border border-rose-200"
              >
                Trễ: {{ overdueCount }}
              </span>
            </div>
          </div>

          <div class="space-y-3">
            <div
              v-if="coursesList.length === 0"
              class="p-8 text-center text-xs text-[#64748B] bg-[#F8FAFC] rounded-2xl border border-[#E5E7EB]"
            >
              Chưa có tiến độ ghi nhận cho môn học nào.
            </div>
            <RouterLink
              v-for="c in coursesList"
              v-else
              :key="c.course_id"
              :to="`/courses/${c.course_id}`"
              class="block p-4 rounded-2xl border border-[#E5E7EB] hover:border-[#7C3AED]/50 bg-[#F8FAFC]/60 hover:bg-white transition-all group"
            >
              <div class="flex items-center justify-between gap-2 mb-2">
                <div class="flex items-center gap-2 min-w-0">
                  <Badge v-if="c.course_code" variant="lavender">{{ c.course_code }}</Badge>
                  <span class="text-xs sm:text-sm font-bold text-[#334155] group-hover:text-[#7C3AED] transition-colors truncate">
                    {{ c.course_name }}
                  </span>
                </div>
                <span class="text-xs font-mono font-extrabold text-[#6D28D9] tabular-nums shrink-0">
                  {{ Math.round(c.progress_percent ?? 0) }}% hoàn thành
                </span>
              </div>
              <div class="w-full h-2.5 bg-[#E5E7EB] rounded-full overflow-hidden">
                <div
                  class="h-full bg-gradient-to-r from-[#6D28D9] to-[#7C3AED] rounded-full transition-all"
                  :style="{ width: `${Math.round(c.progress_percent ?? 0)}%` }"
                />
              </div>
            </RouterLink>
          </div>
        </div>
      </div>

      <!-- Right Column -->
      <div class="lg:col-span-5 space-y-6">
        <div class="bg-white p-6 rounded-3xl border border-[#E5E7EB] shadow-2xs space-y-4">
          <div class="flex items-center justify-between">
            <div>
              <h2 class="text-base font-extrabold text-[#334155]">Việc khẩn cấp &amp; Hạn nộp</h2>
              <p class="text-xs text-[#64748B]">Hạn bài tập và việc cần ưu tiên</p>
            </div>
            <div class="flex items-center gap-1.5">
              <Badge v-if="upcomingUrgentCount > 0" variant="danger">
                {{ upcomingUrgentCount }} khẩn cấp
              </Badge>
              <Badge v-if="overdueCount > 0" variant="warning">{{ overdueCount }} quá hạn</Badge>
            </div>
          </div>

          <div class="space-y-2.5">
            <div
              v-if="urgentEvents.length === 0"
              class="p-5 text-center text-xs text-[#64748B] bg-[#F8FAFC] rounded-xl border border-[#E5E7EB]"
            >
              Không có việc học tập nào cần xử lý khẩn cấp hôm nay.
            </div>
            <RouterLink
              v-for="ev in urgentEvents"
              v-else
              :key="ev.id"
              :to="ev.event_type === 'exam' ? '/exams' : '/assignments'"
              :title="getDeadlineUrgency(ev.start_time, ev.status).label"
              class="flex items-center gap-3.5 p-3.5 rounded-xl border border-[#E5E7EB] hover:border-[#7C3AED]/50 bg-[#F8FAFC]/40 hover:bg-white transition-all group"
            >
              <Clock
                :class="`w-5 h-5 shrink-0 ${getDeadlineUrgency(ev.start_time, ev.status).iconColorClass}`"
                :stroke-width="2.4"
                :aria-label="getDeadlineUrgency(ev.start_time, ev.status).label"
              />
              <div class="min-w-0 flex-1">
                <div class="flex items-center gap-1.5 mb-0.5">
                  <span class="text-[11px] font-mono font-semibold text-[#64748B] tabular-nums">
                    {{ ev.start_time ? new Date(ev.start_time).toLocaleDateString('vi-VN') : 'Sắp tới' }}
                  </span>
                  <span v-if="ev.course_name" class="text-[11px] text-[#94A3B8] truncate">
                    • {{ ev.course_name }}
                  </span>
                </div>
                <p class="text-xs font-bold text-[#334155] group-hover:text-[#7C3AED] transition-colors truncate">
                  {{ ev.title }}
                </p>
              </div>
            </RouterLink>
          </div>
        </div>

        <div class="bg-white p-6 rounded-2xl border border-[#E5E7EB] shadow-2xs space-y-4">
          <div class="flex items-center justify-between">
            <div>
              <h2 class="text-base font-extrabold text-[#334155]">Lịch học &amp; Sự kiện tới</h2>
              <p class="text-xs text-[#64748B]">Theo thời khóa biểu học kỳ</p>
            </div>
            <RouterLink to="/calendar" class="text-xs font-bold text-[#7C3AED] hover:underline">
              Xem lịch đầy đủ
            </RouterLink>
          </div>

          <div class="space-y-2.5">
            <div
              v-if="upcomingEvents.length === 0"
              class="p-5 text-center text-xs text-[#64748B] bg-[#F8FAFC] rounded-xl border border-[#E5E7EB]"
            >
              Chưa có sự kiện nào được xếp trong lịch.
            </div>
            <RouterLink
              v-for="ev in upcomingEvents"
              v-else
              :key="ev.id"
              to="/calendar"
              class="flex items-start justify-between gap-3 p-3 rounded-xl border border-[#E5E7EB] hover:border-[#7C3AED]/40 hover:bg-[#F8FAFC] transition-all group"
            >
              <div class="min-w-0 flex-1">
                <div class="flex items-center gap-1.5 mb-0.5">
                  <span
                    class="w-2 h-2 rounded-full shrink-0"
                    :style="{ backgroundColor: ev.color || '#7C3AED' }"
                  />
                  <span class="text-[11px] font-mono font-medium text-[#64748B]">
                    {{ formatShortDate(ev.start_time) }}
                  </span>
                  <span v-if="ev.course_code" class="text-[10px] font-mono font-bold text-[#7C3AED]">
                    {{ ev.course_code }}
                  </span>
                </div>
                <p class="text-xs font-bold text-[#334155] group-hover:text-[#7C3AED] transition-colors truncate">
                  {{ ev.title }}
                </p>
              </div>
              <Badge
                :variant="ev.event_type === 'exam' ? 'danger' : 'lavender'"
                class="shrink-0 whitespace-nowrap"
              >
                {{
                  ev.event_type === 'class_session'
                    ? 'Lớp'
                    : ev.event_type === 'exam'
                      ? 'Thi'
                      : ev.event_type === 'study_plan_item'
                        ? 'Chặng ôn'
                        : 'Bài tập'
                }}
              </Badge>
            </RouterLink>
          </div>
        </div>
      </div>
    </div>
  </div>
</template>
