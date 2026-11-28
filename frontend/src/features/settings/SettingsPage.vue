<script setup lang="ts">
import { computed, ref, watch } from 'vue';
import { RouterLink, useRoute, useRouter } from 'vue-router';
import { useQuery } from '@tanstack/vue-query';
import {
  Shield,
  Palette,
  Lock,
  KeyRound,
  Smartphone,
  Mail,
  Sun,
  Moon,
  Monitor,
  Check,
  Save,
  LayoutGrid,
  Type,
  Bell,
  Clock,
  Sparkles,
  Calendar,
  ArrowRight,
  RotateCcw,
  BarChart3,
} from 'lucide-vue-next';
import { getUsageSummary } from '../../api/usage';
import Card from '../../components/ui/Card.vue';
import Input from '../../components/ui/Input.vue';
import Button from '../../components/ui/Button.vue';
import Badge from '../../components/ui/Badge.vue';
import { useUIStore } from '../../stores/ui';
import {
  type AppearanceSettings,
  DEFAULT_APPEARANCE,
  applyAppearance,
  loadAppearance,
  saveAppearance,
} from '../../lib/appearance';
import { useChangePassword } from './composables';

type SettingsSection = 'security' | 'notifications' | 'appearance' | 'usage';

interface NotificationPreferences {
  studyReminderEnabled: boolean;
  reminderLeadMinutes: 15 | 30 | 60 | 1440;
  assignmentDeadlineAlert: boolean;
  aiCompletionAlert: boolean;
  weeklyDigestEmail: boolean;
  quietHoursEnabled: boolean;
}

const DEFAULT_NOTIFICATION_PREFS: NotificationPreferences = {
  studyReminderEnabled: true,
  reminderLeadMinutes: 30,
  assignmentDeadlineAlert: true,
  aiCompletionAlert: true,
  weeklyDigestEmail: false,
  quietHoursEnabled: false,
};

const route = useRoute();
const router = useRouter();
const uiStore = useUIStore();
const changePasswordMutation = useChangePassword();

const isValidSection = (val: unknown): val is SettingsSection =>
  val === 'security' || val === 'notifications' || val === 'appearance' || val === 'usage';

const {
  data: usageSummary,
  isLoading: isUsageLoading,
  refetch: refetchUsageSummary,
} = useQuery({
  queryKey: ['usage', 'summary', 30],
  queryFn: () => getUsageSummary(30),
  staleTime: 0,
  refetchOnMount: 'always',
});

const dailyBudgetPercent = computed(() => {
  const used = usageSummary.value?.daily_tokens_used ?? 0;
  const budget = usageSummary.value?.daily_token_budget ?? 100000;
  if (budget <= 0 || used <= 0) return 0;
  return Number(Math.min(100, (used / budget) * 100).toFixed(1));
});

const dailyBudgetBarWidth = computed(() => {
  const used = usageSummary.value?.daily_tokens_used ?? 0;
  if (used <= 0) return 0;
  return Math.max(1, dailyBudgetPercent.value);
});

const activeSection = ref<SettingsSection>(
  isValidSection(route.query.tab) ? route.query.tab : 'security'
);
const isSaving = ref(false);

watch(
  () => route.query.tab,
  (tabParam) => {
    if (isValidSection(tabParam)) {
      activeSection.value = tabParam;
    }
  }
);

const handleSectionChange = (section: SettingsSection) => {
  activeSection.value = section;
  router.replace({ query: { ...route.query, tab: section } });
  if (section === 'usage') {
    void refetchUsageSummary();
  }
};

// State cho Bảo mật & mật khẩu
const currentPassword = ref('');
const newPassword = ref('');
const confirmPassword = ref('');

const loadSecurityPref = (key: 'twoFactorEnabled' | 'loginAlerts', fallback: boolean): boolean => {
  try {
    const saved = localStorage.getItem('edusense_security_prefs');
    if (!saved) return fallback;
    const parsed = JSON.parse(saved);
    return key === 'loginAlerts'
      ? Boolean(parsed.loginAlerts ?? true)
      : Boolean(parsed.twoFactorEnabled);
  } catch {
    return fallback;
  }
};

const twoFactorEnabled = ref<boolean>(loadSecurityPref('twoFactorEnabled', false));
const loginAlerts = ref<boolean>(loadSecurityPref('loginAlerts', true));

const loadNotificationPrefs = (): NotificationPreferences => {
  try {
    const saved = localStorage.getItem('edusense_notification_settings');
    if (saved) {
      return { ...DEFAULT_NOTIFICATION_PREFS, ...JSON.parse(saved) };
    }
  } catch {
    // ignore
  }
  return { ...DEFAULT_NOTIFICATION_PREFS };
};

const notificationPrefs = ref<NotificationPreferences>(loadNotificationPrefs());
const appearance = ref<AppearanceSettings>(loadAppearance());

const persistSecurityPrefs = (nextTwoFactor: boolean, nextLoginAlerts: boolean) => {
  try {
    localStorage.setItem(
      'edusense_security_prefs',
      JSON.stringify({ twoFactorEnabled: nextTwoFactor, loginAlerts: nextLoginAlerts })
    );
  } catch {
    // ignore
  }
};

const toggleTwoFactor = () => {
  twoFactorEnabled.value = !twoFactorEnabled.value;
  persistSecurityPrefs(twoFactorEnabled.value, loginAlerts.value);
};

const toggleLoginAlerts = () => {
  loginAlerts.value = !loginAlerts.value;
  persistSecurityPrefs(twoFactorEnabled.value, loginAlerts.value);
};

const handleSaveSecurity = async () => {
  const wantsPasswordChange =
    Boolean(currentPassword.value) ||
    Boolean(newPassword.value) ||
    Boolean(confirmPassword.value);

  if (wantsPasswordChange) {
    if (!currentPassword.value) {
      uiStore.addToast({
        title: 'Thiếu mật khẩu hiện tại',
        description: 'Vui lòng nhập mật khẩu hiện tại để xác nhận đổi mật khẩu.',
        variant: 'warning',
      });
      return;
    }
    if (newPassword.value.length < 8) {
      uiStore.addToast({
        title: 'Mật khẩu mới quá ngắn',
        description: 'Mật khẩu mới phải có tối thiểu 8 ký tự.',
        variant: 'error',
      });
      return;
    }
    if (newPassword.value !== confirmPassword.value) {
      uiStore.addToast({
        title: 'Mật khẩu xác nhận không khớp',
        description: 'Vui lòng kiểm tra lại mật khẩu mới và mật khẩu xác nhận.',
        variant: 'error',
      });
      return;
    }
  }

  persistSecurityPrefs(twoFactorEnabled.value, loginAlerts.value);

  if (wantsPasswordChange) {
    isSaving.value = true;
    try {
      await changePasswordMutation.mutateAsync({
        current_password: currentPassword.value,
        new_password: newPassword.value,
      });
      currentPassword.value = '';
      newPassword.value = '';
      confirmPassword.value = '';
      uiStore.addToast({
        title: 'Đổi mật khẩu thành công',
        description: 'Mật khẩu đăng nhập mới của bạn đã có hiệu lực ngay lập tức.',
        variant: 'success',
      });
    } catch (err) {
      uiStore.addToast({
        title: 'Không thể đổi mật khẩu',
        description:
          err instanceof Error && err.message
            ? err.message
            : 'Mật khẩu hiện tại không đúng hoặc mật khẩu mới chưa đạt yêu cầu.',
        variant: 'error',
      });
    } finally {
      isSaving.value = false;
    }
    return;
  }

  uiStore.addToast({
    title: 'Đã lưu cài đặt bảo mật',
    description: 'Cấu hình bảo vệ tài khoản của bạn đã được cập nhật.',
    variant: 'success',
  });
};

const handleSaveNotifications = () => {
  try {
    localStorage.setItem(
      'edusense_notification_settings',
      JSON.stringify(notificationPrefs.value)
    );
  } catch {
    // ignore
  }
  uiStore.addToast({
    title: 'Đã lưu cài đặt thông báo',
    description:
      'Tùy chọn nhắc học, cảnh báo hạn nộp và thông báo hệ thống đã được cập nhật.',
    variant: 'success',
  });
};

const handleResetNotifications = () => {
  notificationPrefs.value = { ...DEFAULT_NOTIFICATION_PREFS };
  try {
    localStorage.setItem(
      'edusense_notification_settings',
      JSON.stringify(DEFAULT_NOTIFICATION_PREFS)
    );
  } catch {
    // ignore
  }
  uiStore.addToast({
    title: 'Đã khôi phục mặc định',
    description: 'Cài đặt thông báo đã được đưa về cấu hình mặc định.',
    variant: 'info',
  });
};

const updateAppearanceLive = (next: AppearanceSettings) => {
  appearance.value = next;
  applyAppearance(next);
};

const handleSaveAppearance = () => {
  saveAppearance(appearance.value);
  uiStore.addToast({
    title: 'Đã lưu cài đặt giao diện',
    description:
      'Chủ đề màu sắc, cỡ chữ và mật độ hiển thị đã được áp dụng cho toàn hệ thống.',
    variant: 'success',
  });
};

const handleResetAppearance = () => {
  appearance.value = { ...DEFAULT_APPEARANCE };
  saveAppearance(DEFAULT_APPEARANCE);
  uiStore.addToast({
    title: 'Đã khôi phục giao diện mặc định',
    description: 'Giao diện đã trở về chế độ Sáng, cỡ chữ 14px và mật độ Tiêu chuẩn.',
    variant: 'info',
  });
};

const menuItems = [
  {
    id: 'security' as const,
    label: 'Bảo mật & mật khẩu',
    description: 'Đổi mật khẩu, xác thực 2 bước & phiên đăng nhập',
    icon: Shield,
  },
  {
    id: 'notifications' as const,
    label: 'Cài đặt thông báo',
    description: 'Nhắc nhở lịch học, hạn bài tập & thông báo AI',
    icon: Bell,
  },
  {
    id: 'appearance' as const,
    label: 'Cài đặt giao diện',
    description: 'Chủ đề màu sắc, cỡ chữ & bố cục hiển thị',
    icon: Palette,
  },
  {
    id: 'usage' as const,
    label: 'Token & Chi phí AI',
    description: 'Thống kê token sử dụng, ngân sách ngày & chi phí ước tính',
    icon: BarChart3,
  },
];

const reminderLeadOptions: ReadonlyArray<{
  value: 15 | 30 | 60 | 1440;
  label: string;
}> = [
  { value: 15, label: '15 phút' },
  { value: 30, label: '30 phút' },
  { value: 60, label: '1 giờ' },
  { value: 1440, label: '1 ngày' },
];

const themeOptions = [
  { id: 'light' as const, label: 'Sáng (Bento Light)', icon: Sun },
  { id: 'dark' as const, label: 'Tối (Dark Mode)', icon: Moon },
  { id: 'system' as const, label: 'Theo hệ thống', icon: Monitor },
];

const densityOptions = [
  {
    id: 'comfortable' as const,
    label: 'Thoải mái (Tiêu chuẩn)',
    desc: 'Khoảng cách rộng rãi, dễ tập trung đọc tài liệu',
  },
  {
    id: 'compact' as const,
    label: 'Thu gọn (Compact)',
    desc: 'Hiển thị nhiều thông tin hơn trên một khung nhìn',
  },
];

const fontSizeOptions = [
  { id: 'small' as const, label: 'Nhỏ (13px)' },
  { id: 'medium' as const, label: 'Vừa (14px - Chuẩn)' },
  { id: 'large' as const, label: 'Lớn (16px)' },
];
</script>

<template>
  <div class="space-y-6">
    <!-- Page Header -->
    <div
      class="bg-white p-6 rounded-2xl border border-[#E5E7EB] shadow-xs flex flex-col sm:flex-row sm:items-center justify-between gap-4"
    >
      <div>
        <h1 class="text-xl sm:text-2xl font-extrabold text-[#334155] tracking-tight">
          Cài đặt hệ thống
        </h1>
        <p class="text-xs sm:text-sm text-[#64748B] mt-1">
          Quản lý bảo mật tài khoản, tùy chỉnh thông báo nhắc học và giao diện cá nhân hóa.
        </p>
      </div>
      <Badge variant="lavender" class="w-fit self-start sm:self-center shrink-0">Tài khoản Học viên</Badge>
    </div>

    <!-- Main Content Layout: Left Sidebar Navigation + Right Panel -->
    <div class="grid grid-cols-1 lg:grid-cols-12 gap-6 items-start">
      <!-- Left Navigation Menu (3 mục cài đặt) -->
      <div class="lg:col-span-4 bg-white p-3 rounded-2xl border border-[#E5E7EB] shadow-xs space-y-1.5">
        <button
          v-for="item in menuItems"
          :key="item.id"
          type="button"
          :class="[
            'w-full flex items-start gap-3.5 p-3.5 rounded-xl text-left transition-all cursor-pointer',
            activeSection === item.id
              ? 'bg-[#EDE9FE] text-[#7C3AED] shadow-2xs'
              : 'text-[#334155] hover:bg-[#F3F4F6]',
          ]"
          @click="handleSectionChange(item.id)"
        >
          <div
            :class="[
              'mt-0.5 shrink-0',
              activeSection === item.id ? 'text-[#7C3AED]' : 'text-[#64748B]',
            ]"
          >
            <component :is="item.icon" class="w-5 h-5" />
          </div>
          <div class="min-w-0 flex-1">
            <p
              :class="[
                'text-sm font-bold',
                activeSection === item.id ? 'text-[#6D28D9]' : 'text-[#334155]',
              ]"
            >
              {{ item.label }}
            </p>
            <p class="text-xs text-[#64748B] mt-0.5 line-clamp-1">
              {{ item.description }}
            </p>
          </div>
        </button>
      </div>

      <!-- Right Detail Panel -->
      <div class="lg:col-span-8">
        <!-- 1. BẢO MẬT & MẬT KHẨU -->
        <Card v-if="activeSection === 'security'" class="space-y-6">
          <div class="flex items-center gap-3 pb-4 border-b border-[#E5E7EB]">
            <Shield class="w-6 h-6 text-[#7C3AED]" />
            <div>
              <h2 class="text-base sm:text-lg font-bold text-[#334155]">
                Bảo mật &amp; mật khẩu
              </h2>
              <p class="text-xs text-[#64748B]">
                Cập nhật mật khẩu định kỳ và bật bảo vệ nâng cao cho tài khoản của bạn.
              </p>
            </div>
          </div>

          <form class="space-y-5" @submit.prevent="handleSaveSecurity">
            <div class="space-y-4">
              <h3
                class="text-xs font-bold uppercase tracking-wider text-[#64748B] flex items-center gap-1.5"
              >
                <KeyRound class="w-3.5 h-3.5 text-[#7C3AED]" />
                <span>Đổi mật khẩu đăng nhập</span>
              </h3>

              <Input
                v-model="currentPassword"
                label="Mật khẩu hiện tại"
                type="password"
                placeholder="Nhập mật khẩu hiện tại..."
              />

              <div class="grid grid-cols-1 sm:grid-cols-2 gap-4">
                <Input
                  v-model="newPassword"
                  label="Mật khẩu mới"
                  type="password"
                  placeholder="Ít nhất 8 ký tự..."
                />
                <Input
                  v-model="confirmPassword"
                  label="Xác nhận mật khẩu mới"
                  type="password"
                  placeholder="Nhập lại mật khẩu mới..."
                />
              </div>
            </div>

            <!-- Tùy chọn bảo mật nâng cao -->
            <div class="pt-4 border-t border-[#E5E7EB] space-y-3">
              <h3
                class="text-xs font-bold uppercase tracking-wider text-[#64748B] flex items-center gap-1.5"
              >
                <Lock class="w-3.5 h-3.5 text-[#7C3AED]" />
                <span>Bảo vệ tài khoản nâng cao</span>
              </h3>

              <div
                class="flex items-center justify-between p-4 rounded-xl bg-[#F3F4F6] border border-[#E5E7EB]"
              >
                <div class="flex items-start gap-3">
                  <Smartphone class="w-5 h-5 text-[#7C3AED] shrink-0 mt-0.5" />
                  <div>
                    <p class="text-sm font-bold text-[#334155]">
                      Xác thực hai yếu tố (2FA)
                    </p>
                    <p class="text-xs text-[#64748B] mt-0.5">
                      Yêu cầu mã xác nhận qua email hoặc ứng dụng Authenticator khi đăng nhập trên thiết bị lạ.
                    </p>
                  </div>
                </div>
                <button
                  type="button"
                  role="switch"
                  :aria-checked="twoFactorEnabled"
                  :class="[
                    'relative inline-flex h-6 w-11 shrink-0 cursor-pointer rounded-full border-2 border-transparent transition-colors duration-200 ease-in-out',
                    twoFactorEnabled ? 'bg-[#7C3AED]' : 'bg-[#CBD5E1]',
                  ]"
                  @click="toggleTwoFactor"
                >
                  <span
                    :class="[
                      'pointer-events-none inline-block h-5 w-5 transform rounded-full bg-white shadow-sm transition duration-200 ease-in-out',
                      twoFactorEnabled ? 'translate-x-5' : 'translate-x-0',
                    ]"
                  />
                </button>
              </div>

              <div
                class="flex items-center justify-between p-4 rounded-xl bg-[#F3F4F6] border border-[#E5E7EB]"
              >
                <div class="flex items-start gap-3">
                  <Mail class="w-5 h-5 text-[#7C3AED] shrink-0 mt-0.5" />
                  <div>
                    <p class="text-sm font-bold text-[#334155]">
                      Cảnh báo đăng nhập mới
                    </p>
                    <p class="text-xs text-[#64748B] mt-0.5">
                      Gửi thông báo ngay khi phát hiện đăng nhập từ trình duyệt hoặc vị trí mới.
                    </p>
                  </div>
                </div>
                <button
                  type="button"
                  role="switch"
                  :aria-checked="loginAlerts"
                  :class="[
                    'relative inline-flex h-6 w-11 shrink-0 cursor-pointer rounded-full border-2 border-transparent transition-colors duration-200 ease-in-out',
                    loginAlerts ? 'bg-[#7C3AED]' : 'bg-[#CBD5E1]',
                  ]"
                  @click="toggleLoginAlerts"
                >
                  <span
                    :class="[
                      'pointer-events-none inline-block h-5 w-5 transform rounded-full bg-white shadow-sm transition duration-200 ease-in-out',
                      loginAlerts ? 'translate-x-5' : 'translate-x-0',
                    ]"
                  />
                </button>
              </div>
            </div>

            <div class="pt-2 flex justify-end">
              <Button
                type="submit"
                variant="primary"
                size="sm"
                :is-loading="isSaving"
              >
                <template #leftIcon>
                  <Save class="w-4 h-4" />
                </template>
                Lưu cài đặt bảo mật
              </Button>
            </div>
          </form>
        </Card>

        <!-- 2. CÀI ĐẶT THÔNG BÁO -->
        <Card v-if="activeSection === 'notifications'" class="space-y-6">
          <div
            class="flex flex-col sm:flex-row sm:items-center justify-between gap-3 pb-4 border-b border-[#E5E7EB]"
          >
            <div class="flex items-center gap-3">
              <Bell class="w-6 h-6 text-[#7C3AED]" />
              <div>
                <h2 class="text-base sm:text-lg font-bold text-[#334155]">
                  Cài đặt thông báo
                </h2>
                <p class="text-xs text-[#64748B]">
                  Tùy chỉnh nhắc nhở lịch học, cảnh báo hạn bài tập và thông báo xử lý AI.
                </p>
              </div>
            </div>
            <RouterLink
              to="/notifications"
              class="inline-flex items-center gap-1 text-xs font-bold text-[#7C3AED] hover:underline shrink-0"
            >
              <span>Mở hộp thư thông báo</span>
              <ArrowRight class="w-3.5 h-3.5" aria-hidden="true" />
            </RouterLink>
          </div>

          <div class="space-y-3">
            <!-- Nhắc lịch học & chọn thời gian nhắc trước -->
            <div class="p-4 rounded-xl bg-[#F3F4F6] border border-[#E5E7EB] space-y-3">
              <div class="flex items-center justify-between gap-3">
                <div class="flex items-start gap-3">
                  <Calendar class="w-5 h-5 text-[#7C3AED] shrink-0 mt-0.5" />
                  <div>
                    <p class="text-sm font-bold text-[#334155]">
                      Nhắc nhở lịch học &amp; ôn tập
                    </p>
                    <p class="text-xs text-[#64748B] mt-0.5">
                      Gửi thông báo nhắc trước khi đến giờ học hoặc phiên ôn tập theo lộ trình.
                    </p>
                  </div>
                </div>
                <button
                  type="button"
                  role="switch"
                  :aria-checked="notificationPrefs.studyReminderEnabled"
                  :class="[
                    'relative inline-flex h-6 w-11 shrink-0 cursor-pointer rounded-full border-2 border-transparent transition-colors duration-200 ease-in-out',
                    notificationPrefs.studyReminderEnabled ? 'bg-[#7C3AED]' : 'bg-[#CBD5E1]',
                  ]"
                  @click="
                    notificationPrefs.studyReminderEnabled =
                      !notificationPrefs.studyReminderEnabled
                  "
                >
                  <span
                    :class="[
                      'pointer-events-none inline-block h-5 w-5 transform rounded-full bg-white shadow-sm transition duration-200 ease-in-out',
                      notificationPrefs.studyReminderEnabled
                        ? 'translate-x-5'
                        : 'translate-x-0',
                    ]"
                  />
                </button>
              </div>

              <div
                v-if="notificationPrefs.studyReminderEnabled"
                class="pt-2 border-t border-[#E5E7EB] flex flex-wrap items-center justify-between gap-2"
              >
                <span class="text-xs font-semibold text-[#475569] inline-flex items-center gap-1.5">
                  <Clock class="w-3.5 h-3.5 text-[#7C3AED]" />
                  Nhắc trước giờ học:
                </span>
                <div class="flex flex-wrap items-center gap-1.5">
                  <button
                    v-for="opt in reminderLeadOptions"
                    :key="opt.value"
                    type="button"
                    :class="[
                      'px-3 py-1 rounded-lg text-xs font-bold border transition-colors cursor-pointer',
                      notificationPrefs.reminderLeadMinutes === opt.value
                        ? 'bg-[#7C3AED] text-white border-[#7C3AED]'
                        : 'bg-white text-[#334155] border-[#E5E7EB] hover:bg-[#EDE9FE]',
                    ]"
                    @click="notificationPrefs.reminderLeadMinutes = opt.value"
                  >
                    {{ opt.label }}
                  </button>
                </div>
              </div>
            </div>

            <!-- Cảnh báo hạn nộp bài tập & lịch thi -->
            <div
              class="flex items-center justify-between p-4 rounded-xl bg-[#F3F4F6] border border-[#E5E7EB] gap-3"
            >
              <div class="flex items-start gap-3">
                <Clock class="w-5 h-5 text-[#7C3AED] shrink-0 mt-0.5" />
                <div>
                  <p class="text-sm font-bold text-[#334155]">
                    Cảnh báo hạn nộp bài tập &amp; lịch kiểm tra
                  </p>
                  <p class="text-xs text-[#64748B] mt-0.5">
                    Nhắc nhở tự động trước hạn nộp bài tập và kỳ thi sắp diễn ra.
                  </p>
                </div>
              </div>
              <button
                type="button"
                role="switch"
                :aria-checked="notificationPrefs.assignmentDeadlineAlert"
                :class="[
                  'relative inline-flex h-6 w-11 shrink-0 cursor-pointer rounded-full border-2 border-transparent transition-colors duration-200 ease-in-out',
                  notificationPrefs.assignmentDeadlineAlert ? 'bg-[#7C3AED]' : 'bg-[#CBD5E1]',
                ]"
                @click="
                  notificationPrefs.assignmentDeadlineAlert =
                    !notificationPrefs.assignmentDeadlineAlert
                "
              >
                <span
                  :class="[
                    'pointer-events-none inline-block h-5 w-5 transform rounded-full bg-white shadow-sm transition duration-200 ease-in-out',
                    notificationPrefs.assignmentDeadlineAlert
                      ? 'translate-x-5'
                      : 'translate-x-0',
                  ]"
                />
              </button>
            </div>

            <!-- Thông báo AI hoàn tất -->
            <div
              class="flex items-center justify-between p-4 rounded-xl bg-[#F3F4F6] border border-[#E5E7EB] gap-3"
            >
              <div class="flex items-start gap-3">
                <Sparkles class="w-5 h-5 text-[#7C3AED] shrink-0 mt-0.5" />
                <div>
                  <p class="text-sm font-bold text-[#334155]">
                    Thông báo kết quả chấm bài &amp; tóm tắt AI
                  </p>
                  <p class="text-xs text-[#64748B] mt-0.5">
                    Báo ngay khi AI xử lý xong tài liệu, sinh bộ đề hoặc hoàn tất chấm bài tự luận.
                  </p>
                </div>
              </div>
              <button
                type="button"
                role="switch"
                :aria-checked="notificationPrefs.aiCompletionAlert"
                :class="[
                  'relative inline-flex h-6 w-11 shrink-0 cursor-pointer rounded-full border-2 border-transparent transition-colors duration-200 ease-in-out',
                  notificationPrefs.aiCompletionAlert ? 'bg-[#7C3AED]' : 'bg-[#CBD5E1]',
                ]"
                @click="
                  notificationPrefs.aiCompletionAlert = !notificationPrefs.aiCompletionAlert
                "
              >
                <span
                  :class="[
                    'pointer-events-none inline-block h-5 w-5 transform rounded-full bg-white shadow-sm transition duration-200 ease-in-out',
                    notificationPrefs.aiCompletionAlert ? 'translate-x-5' : 'translate-x-0',
                  ]"
                />
              </button>
            </div>

            <!-- Email tổng hợp hàng tuần -->
            <div
              class="flex items-center justify-between p-4 rounded-xl bg-[#F3F4F6] border border-[#E5E7EB] gap-3"
            >
              <div class="flex items-start gap-3">
                <Mail class="w-5 h-5 text-[#7C3AED] shrink-0 mt-0.5" />
                <div>
                  <p class="text-sm font-bold text-[#334155]">
                    Email tóm tắt tiến độ hàng tuần
                  </p>
                  <p class="text-xs text-[#64748B] mt-0.5">
                    Nhận báo cáo tổng kết số bài đã luyện, điểm trung bình và mục tiêu tuần tới qua email.
                  </p>
                </div>
              </div>
              <button
                type="button"
                role="switch"
                :aria-checked="notificationPrefs.weeklyDigestEmail"
                :class="[
                  'relative inline-flex h-6 w-11 shrink-0 cursor-pointer rounded-full border-2 border-transparent transition-colors duration-200 ease-in-out',
                  notificationPrefs.weeklyDigestEmail ? 'bg-[#7C3AED]' : 'bg-[#CBD5E1]',
                ]"
                @click="
                  notificationPrefs.weeklyDigestEmail = !notificationPrefs.weeklyDigestEmail
                "
              >
                <span
                  :class="[
                    'pointer-events-none inline-block h-5 w-5 transform rounded-full bg-white shadow-sm transition duration-200 ease-in-out',
                    notificationPrefs.weeklyDigestEmail ? 'translate-x-5' : 'translate-x-0',
                  ]"
                />
              </button>
            </div>

            <!-- Giờ yên tĩnh -->
            <div
              class="flex items-center justify-between p-4 rounded-xl bg-[#F3F4F6] border border-[#E5E7EB] gap-3"
            >
              <div class="flex items-start gap-3">
                <Moon class="w-5 h-5 text-[#7C3AED] shrink-0 mt-0.5" />
                <div>
                  <p class="text-sm font-bold text-[#334155]">
                    Chế độ giờ yên tĩnh (22:00 – 07:00)
                  </p>
                  <p class="text-xs text-[#64748B] mt-0.5">
                    Tạm hoãn thông báo nhắc học vào ban đêm để không làm gián đoạn thời gian nghỉ ngơi.
                  </p>
                </div>
              </div>
              <button
                type="button"
                role="switch"
                :aria-checked="notificationPrefs.quietHoursEnabled"
                :class="[
                  'relative inline-flex h-6 w-11 shrink-0 cursor-pointer rounded-full border-2 border-transparent transition-colors duration-200 ease-in-out',
                  notificationPrefs.quietHoursEnabled ? 'bg-[#7C3AED]' : 'bg-[#CBD5E1]',
                ]"
                @click="
                  notificationPrefs.quietHoursEnabled = !notificationPrefs.quietHoursEnabled
                "
              >
                <span
                  :class="[
                    'pointer-events-none inline-block h-5 w-5 transform rounded-full bg-white shadow-sm transition duration-200 ease-in-out',
                    notificationPrefs.quietHoursEnabled ? 'translate-x-5' : 'translate-x-0',
                  ]"
                />
              </button>
            </div>
          </div>

          <div class="pt-2 flex flex-wrap items-center justify-between gap-2">
            <Button
              type="button"
              variant="outline"
              size="sm"
              @click="handleResetNotifications"
            >
              <template #leftIcon>
                <RotateCcw class="w-3.5 h-3.5" />
              </template>
              Khôi phục mặc định
            </Button>

            <Button
              type="button"
              variant="primary"
              size="sm"
              :is-loading="isSaving"
              @click="handleSaveNotifications"
            >
              <template #leftIcon>
                <Save class="w-4 h-4" />
              </template>
              Lưu cài đặt thông báo
            </Button>
          </div>
        </Card>

        <!-- 3. CÀI ĐẶT GIAO DIỆN -->
        <Card v-if="activeSection === 'appearance'" class="space-y-6">
          <div class="flex items-center gap-3 pb-4 border-b border-[#E5E7EB]">
            <Palette class="w-6 h-6 text-[#7C3AED]" />
            <div>
              <h2 class="text-base sm:text-lg font-bold text-[#334155]">
                Cài đặt giao diện
              </h2>
              <p class="text-xs text-[#64748B]">
                Tùy chỉnh chế độ màu sắc, mật độ hiển thị thẻ Bento và kích thước phông chữ.
              </p>
            </div>
          </div>

          <!-- Chế độ hiển thị (Theme) -->
          <div class="space-y-3">
            <label class="block text-xs font-bold uppercase tracking-wider text-[#64748B]">
              Chế độ màu sắc
            </label>
            <div class="grid grid-cols-1 sm:grid-cols-3 gap-3">
              <button
                v-for="mode in themeOptions"
                :key="mode.id"
                type="button"
                :class="[
                  'flex items-center justify-between p-4 rounded-xl border text-left transition-all cursor-pointer',
                  appearance.theme === mode.id
                    ? 'bg-[#EDE9FE] border-[#7C3AED] text-[#6D28D9] font-bold'
                    : 'bg-[#F3F4F6] border-[#E5E7EB] text-[#334155] hover:bg-white',
                ]"
                @click="updateAppearanceLive({ ...appearance, theme: mode.id })"
              >
                <div class="flex items-center gap-2.5">
                  <span :class="appearance.theme === mode.id ? 'text-[#7C3AED]' : 'text-[#64748B]'">
                    <component :is="mode.icon" class="w-5 h-5" />
                  </span>
                  <span class="text-xs sm:text-sm">{{ mode.label }}</span>
                </div>
                <Check v-if="appearance.theme === mode.id" class="w-4 h-4 text-[#7C3AED]" />
              </button>
            </div>
          </div>

          <!-- Mật độ không gian học tập -->
          <div class="space-y-3 pt-2 border-t border-[#E5E7EB]">
            <label
              class="block text-xs font-bold uppercase tracking-wider text-[#64748B] flex items-center gap-1.5"
            >
              <LayoutGrid class="w-3.5 h-3.5 text-[#7C3AED]" />
              <span>Bố cục thẻ Bento</span>
            </label>
            <div class="grid grid-cols-1 sm:grid-cols-2 gap-3">
              <button
                v-for="item in densityOptions"
                :key="item.id"
                type="button"
                :class="[
                  'p-4 rounded-xl border text-left transition-all cursor-pointer',
                  appearance.density === item.id
                    ? 'bg-[#EDE9FE] border-[#7C3AED]'
                    : 'bg-[#F3F4F6] border-[#E5E7EB] hover:bg-white',
                ]"
                @click="updateAppearanceLive({ ...appearance, density: item.id })"
              >
                <div class="flex items-center justify-between">
                  <span class="text-sm font-bold text-[#334155]">{{ item.label }}</span>
                  <Check v-if="appearance.density === item.id" class="w-4 h-4 text-[#7C3AED]" />
                </div>
                <p class="text-xs text-[#64748B] mt-1">{{ item.desc }}</p>
              </button>
            </div>
          </div>

          <!-- Cỡ chữ hiển thị -->
          <div class="space-y-3 pt-2 border-t border-[#E5E7EB]">
            <label
              class="block text-xs font-bold uppercase tracking-wider text-[#64748B] flex items-center gap-1.5"
            >
              <Type class="w-3.5 h-3.5 text-[#7C3AED]" />
              <span>Cỡ chữ bài giảng &amp; Trợ lý AI</span>
            </label>
            <div class="grid grid-cols-3 gap-3">
              <button
                v-for="size in fontSizeOptions"
                :key="size.id"
                type="button"
                :class="[
                  'py-2.5 px-3 rounded-xl border text-xs sm:text-sm text-center transition-all cursor-pointer',
                  appearance.fontSize === size.id
                    ? 'bg-[#7C3AED] border-[#7C3AED] text-white font-bold'
                    : 'bg-[#F3F4F6] border-[#E5E7EB] text-[#334155] hover:bg-white',
                ]"
                @click="updateAppearanceLive({ ...appearance, fontSize: size.id })"
              >
                {{ size.label }}
              </button>
            </div>
          </div>

          <div class="pt-2 flex flex-wrap items-center justify-between gap-2">
            <Button
              type="button"
              variant="outline"
              size="sm"
              @click="handleResetAppearance"
            >
              <template #leftIcon>
                <RotateCcw class="w-3.5 h-3.5" />
              </template>
              Khôi phục mặc định
            </Button>

            <Button
              type="button"
              variant="primary"
              size="sm"
              :is-loading="isSaving"
              @click="handleSaveAppearance"
            >
              <template #leftIcon>
                <Save class="w-4 h-4" />
              </template>
              Lưu cài đặt giao diện
            </Button>
          </div>
        </Card>

        <!-- 4. THỐNG KÊ TOKEN & CHI PHÍ AI -->
        <Card v-if="activeSection === 'usage'" class="space-y-6">
          <div class="flex items-center justify-between gap-3 pb-4 border-b border-border">
            <div class="flex items-center gap-3">
              <BarChart3 class="w-6 h-6 text-primary-text" />
              <div>
                <h2 class="text-base sm:text-lg font-bold text-text-primary">
                  Thống kê Token &amp; Chi phí AI
                </h2>
                <p class="text-xs text-text-secondary">
                  Theo dõi mức tiêu thụ token 30 ngày gần nhất và ngân sách token theo ngày.
                </p>
              </div>
            </div>
            <Badge variant="lavender">30 ngày gần nhất</Badge>
          </div>

          <div v-if="isUsageLoading" class="text-xs text-text-secondary py-6 text-center">
            Đang tải dữ liệu thống kê AI...
          </div>
          <template v-else-if="usageSummary">
            <!-- Daily Token Budget Bar -->
            <div class="p-4 rounded-xl bg-surface-container-low border border-border space-y-2">
              <div class="flex items-center justify-between text-xs font-bold text-text-primary">
                <span>Ngân sách Token hôm nay</span>
                <span class="font-mono tabular-nums">
                  {{ usageSummary.daily_tokens_used.toLocaleString('vi-VN') }} /
                  {{ usageSummary.daily_token_budget.toLocaleString('vi-VN') }} tokens ({{ dailyBudgetPercent }}%)
                </span>
              </div>
              <div class="w-full h-2.5 rounded-full bg-surface-container overflow-hidden">
                <div
                  class="h-full bg-primary rounded-full transition-all"
                  :style="{ width: `${dailyBudgetBarWidth}%` }"
                />
              </div>
            </div>

            <!-- KPI Summary Row -->
            <div class="grid grid-cols-1 sm:grid-cols-3 gap-3">
              <div class="p-3.5 rounded-xl bg-surface-container-low border border-border">
                <p class="text-[11px] font-semibold text-text-secondary">Tổng lượt gọi AI</p>
                <p class="text-lg font-extrabold text-text-primary font-mono tabular-nums mt-0.5">
                  {{ usageSummary.total_requests.toLocaleString('vi-VN') }}
                </p>
              </div>
              <div class="p-3.5 rounded-xl bg-surface-container-low border border-border">
                <p class="text-[11px] font-semibold text-text-secondary">Tổng Token</p>
                <p class="text-lg font-extrabold text-text-primary font-mono tabular-nums mt-0.5">
                  {{ usageSummary.total_tokens.toLocaleString('vi-VN') }}
                </p>
              </div>
              <div class="p-3.5 rounded-xl bg-surface-container-low border border-border">
                <p class="text-[11px] font-semibold text-text-secondary">Chi phí ước tính</p>
                <p class="text-lg font-extrabold text-primary-text font-mono tabular-nums mt-0.5">
                  ${{ usageSummary.estimated_cost.toFixed(4) }}
                </p>
              </div>
            </div>

            <!-- Compact Breakdown Table by Feature -->
            <div class="space-y-2">
              <h3 class="text-xs font-bold uppercase tracking-wider text-text-secondary">
                Phân bổ theo tính năng
              </h3>
              <div class="overflow-x-auto rounded-xl border border-border">
                <table class="w-full text-xs text-left">
                  <thead class="bg-surface-container-low text-text-secondary font-semibold">
                    <tr>
                      <th class="px-3 py-2">Tính năng</th>
                      <th class="px-3 py-2 text-right">Lượt gọi</th>
                      <th class="px-3 py-2 text-right">Token</th>
                      <th class="px-3 py-2 text-right">Chi phí (USD)</th>
                    </tr>
                  </thead>
                  <tbody class="divide-y divide-border">
                    <tr v-if="usageSummary.by_feature.length === 0">
                      <td colspan="4" class="px-3 py-4 text-center text-text-muted italic">
                        Chưa có dữ liệu sử dụng AI trong 30 ngày qua.
                      </td>
                    </tr>
                    <tr v-for="row in usageSummary.by_feature" :key="row.feature">
                      <td class="px-3 py-2 font-semibold text-text-primary capitalize">{{ row.feature }}</td>
                      <td class="px-3 py-2 text-right font-mono tabular-nums">{{ row.total_requests }}</td>
                      <td class="px-3 py-2 text-right font-mono tabular-nums">{{ row.total_tokens.toLocaleString('vi-VN') }}</td>
                      <td class="px-3 py-2 text-right font-mono tabular-nums">${{ row.estimated_cost.toFixed(4) }}</td>
                    </tr>
                  </tbody>
                </table>
              </div>
            </div>

            <!-- Compact Breakdown Table by Provider -->
            <div class="space-y-2">
              <h3 class="text-xs font-bold uppercase tracking-wider text-text-secondary">
                Phân bổ theo nhà cung cấp (Provider)
              </h3>
              <div class="overflow-x-auto rounded-xl border border-border">
                <table class="w-full text-xs text-left">
                  <thead class="bg-surface-container-low text-text-secondary font-semibold">
                    <tr>
                      <th class="px-3 py-2">Provider</th>
                      <th class="px-3 py-2 text-right">Lượt gọi</th>
                      <th class="px-3 py-2 text-right">Token</th>
                      <th class="px-3 py-2 text-right">Chi phí (USD)</th>
                    </tr>
                  </thead>
                  <tbody class="divide-y divide-border">
                    <tr v-if="usageSummary.by_provider.length === 0">
                      <td colspan="4" class="px-3 py-4 text-center text-text-muted italic">
                        Chưa có dữ liệu provider.
                      </td>
                    </tr>
                    <tr v-for="prov in usageSummary.by_provider" :key="prov.provider">
                      <td class="px-3 py-2 font-semibold text-text-primary capitalize">{{ prov.provider }}</td>
                      <td class="px-3 py-2 text-right font-mono tabular-nums">{{ prov.total_requests }}</td>
                      <td class="px-3 py-2 text-right font-mono tabular-nums">{{ prov.total_tokens.toLocaleString('vi-VN') }}</td>
                      <td class="px-3 py-2 text-right font-mono tabular-nums">${{ prov.estimated_cost.toFixed(4) }}</td>
                    </tr>
                  </tbody>
                </table>
              </div>
            </div>
          </template>
        </Card>
      </div>
    </div>
  </div>
</template>
