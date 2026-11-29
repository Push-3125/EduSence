<script setup lang="ts">
import { onMounted, ref } from 'vue';
import { RouterLink, useRoute, useRouter } from 'vue-router';
import { Lock, Mail, Eye, EyeOff, ShieldCheck, UserCheck } from 'lucide-vue-next';
import Button from '../../components/ui/Button.vue';
import { useAuthStore } from '../../stores/auth';
import { useUIStore } from '../../stores/ui';
import { isMockEnabled } from '../../lib/env';
import * as authApi from '../../api/auth';

const email = ref('');
const password = ref('');
const showPassword = ref(false);
const rememberMe = ref(true);
const isLoading = ref(false);

const authStore = useAuthStore();
const uiStore = useUIStore();
const route = useRoute();
const router = useRouter();

onMounted(() => {
  const errorParam = route.query.error;
  if (typeof errorParam === 'string' && errorParam) {
    uiStore.addToast({
      title: 'Lỗi đăng nhập Google',
      description: errorParam,
      variant: 'error',
    });
  }
});

const handleSubmit = async () => {
  isLoading.value = true;
  try {
    const loggedInUser = await authStore.loginWithCredentials({
      email: email.value,
      password: password.value,
    });
    uiStore.addToast({
      title: 'Đăng nhập thành công',
      description: 'Chào mừng bạn trở lại với EduSense!',
      variant: 'success',
    });
    if (loggedInUser.role === 'admin') {
      void router.replace('/admin/users');
    } else {
      const redirectUrl = typeof route.query.redirect === 'string' ? route.query.redirect : '/dashboard';
      void router.replace(redirectUrl);
    }
  } catch {
    uiStore.addToast({
      title: 'Đăng nhập thất bại',
      description: 'Vui lòng kiểm tra lại email hoặc mật khẩu.',
      variant: 'error',
    });
  } finally {
    isLoading.value = false;
  }
};

const handleGoogleLogin = async () => {
  if (isMockEnabled()) {
    uiStore.addToast({
      title: 'Đăng nhập Google (Mock)',
      description: 'Đang kết nối tới cổng xác thực Google giả lập...',
      variant: 'info',
    });
    setTimeout(() => {
      void authStore
        .loginWithCredentials({ email: 'student@edusense.vn', password: 'Secret123!' })
        .then(() => {
          void router.replace('/dashboard');
        });
    }, 600);
    return;
  }

  try {
    uiStore.addToast({
      title: 'Đăng nhập Google',
      description: 'Đang chuyển hướng tới cổng xác thực Google...',
      variant: 'info',
    });
    const data = await authApi.getGoogleAuthUrl();
    if (data?.url) {
      window.location.assign(data.url);
    }
  } catch {
    uiStore.addToast({
      title: 'Lỗi khởi tạo đăng nhập Google',
      description: 'Không thể kết nối máy chủ xác thực. Vui lòng thử lại sau.',
      variant: 'error',
    });
  }
};

const fillQuickAccount = (quickEmail: string) => {
  email.value = quickEmail;
  password.value = 'Secret123!';
};
</script>

<template>
  <div class="w-full bg-white rounded-3xl border border-[#E5E7EB] shadow-xl p-6 sm:p-9 space-y-6">
    <!-- Header icon + Title + Subtitle -->
    <div class="text-center space-y-2">
      <div class="flex justify-center pb-1">
        <Lock class="w-10 h-10 text-[#6D28D9]" :stroke-width="2.4" />
      </div>
      <h1 class="text-2xl sm:text-3xl font-extrabold text-[#334155] tracking-tight">
        Đăng nhập
      </h1>
      <p class="text-xs sm:text-sm text-[#64748B]">
        Chào mừng bạn trở lại không gian tự học trực tuyến EduSense
      </p>
    </div>

    <!-- Nút Tiếp tục với Google -->
    <div>
      <button
        type="button"
        tabindex="-1"
        class="w-full py-2.5 px-4 rounded-xl border border-[#E5E7EB] hover:border-[#7C3AED]/40 hover:bg-[#F8FAFC] flex items-center justify-center gap-2.5 text-xs sm:text-sm font-bold text-[#334155] transition-all cursor-pointer shadow-2xs active:scale-[0.99]"
        @click="handleGoogleLogin"
      >
        <svg class="w-4 h-4 shrink-0" viewBox="0 0 24 24">
          <path
            fill="#4285F4"
            d="M22.56 12.25c0-.78-.07-1.53-.2-2.25H12v4.26h5.92c-.26 1.37-1.04 2.53-2.21 3.31v2.77h3.57c2.08-1.92 3.28-4.74 3.28-8.09z"
          />
          <path
            fill="#34A853"
            d="M12 23c2.97 0 5.46-.98 7.28-2.66l-3.57-2.77c-.98.66-2.23 1.06-3.71 1.06-2.86 0-5.29-1.93-6.16-4.53H2.18v2.84C3.99 20.53 7.7 23 12 23z"
          />
          <path
            fill="#FBBC05"
            d="M5.84 14.09c-.22-.66-.35-1.36-.35-2.09s.13-1.43.35-2.09V7.06H2.18C1.43 8.55 1 10.22 1 12s.43 3.45 1.18 4.94l2.85-2.22.81-.63z"
          />
          <path
            fill="#EA4335"
            d="M12 5.38c1.62 0 3.06.56 4.21 1.64l3.15-3.15C17.45 2.09 14.97 1 12 1 7.7 1 3.99 3.47 2.18 7.06l3.66 2.84c.87-2.6 3.3-4.52 6.16-4.52z"
          />
        </svg>
        <span>Tiếp tục với Google</span>
      </button>
    </div>

    <!-- Divider "HOẶC QUA EMAIL" -->
    <div class="relative flex items-center justify-center">
      <div class="w-full border-t border-[#E5E7EB]" />
      <span class="absolute bg-white px-3 text-[11px] font-mono font-bold tracking-wider text-[#94A3B8] uppercase">
        Hoặc qua email
      </span>
    </div>

    <!-- Form đăng nhập -->
    <form class="space-y-4" @submit.prevent="handleSubmit">
      <div class="space-y-1.5">
        <label class="block text-xs font-bold text-[#334155]">Địa chỉ Email</label>
        <div class="relative flex items-center">
          <Mail class="w-5 h-5 text-[#6D28D9] absolute left-3.5 pointer-events-none" :stroke-width="2.4" />
          <input
            v-model="email"
            type="email"
            placeholder="admin@edusense.vn hoặc email cá nhân"
            required
            class="w-full pl-11 pr-3.5 py-2.5 rounded-xl bg-white hover:bg-[#F8FAFC] focus:bg-white border border-[#E5E7EB] focus:border-[#7C3AED] text-xs sm:text-sm font-medium text-[#334155] placeholder:text-[#94A3B8] transition-all focus:outline-none focus:ring-2 focus:ring-[#7C3AED]/20"
          />
        </div>
      </div>

      <div class="space-y-1.5">
        <label class="block text-xs font-bold text-[#334155]">Mật khẩu</label>
        <div class="relative flex items-center">
          <Lock class="w-5 h-5 text-[#6D28D9] absolute left-3.5 pointer-events-none" :stroke-width="2.4" />
          <input
            v-model="password"
            :type="showPassword ? 'text' : 'password'"
            placeholder="••••••••••••"
            required
            class="w-full pl-11 pr-11 py-2.5 rounded-xl bg-white hover:bg-[#F8FAFC] focus:bg-white border border-[#E5E7EB] focus:border-[#7C3AED] text-xs sm:text-sm font-medium text-[#334155] placeholder:text-[#94A3B8] transition-all focus:outline-none focus:ring-2 focus:ring-[#7C3AED]/20 font-mono"
          />
          <button
            type="button"
            tabindex="-1"
            :aria-label="showPassword ? 'Ẩn mật khẩu' : 'Hiện mật khẩu'"
            class="absolute right-3.5 text-[#64748B] hover:text-[#334155] p-1 cursor-pointer"
            @click="showPassword = !showPassword"
          >
            <EyeOff v-if="showPassword" class="w-4.5 h-4.5" :stroke-width="2.2" />
            <Eye v-else class="w-4.5 h-4.5" :stroke-width="2.2" />
          </button>
        </div>
      </div>

      <div class="flex items-center justify-between text-xs pt-1">
        <label class="flex items-center gap-2 text-[#475569] font-medium cursor-pointer select-none">
          <input
            v-model="rememberMe"
            type="checkbox"
            tabindex="-1"
            class="w-4 h-4 rounded border-[#D1D5DB] text-[#7C3AED] focus:ring-[#7C3AED] cursor-pointer"
          />
          <span>Ghi nhớ đăng nhập</span>
        </label>
        <RouterLink
          to="/forgot-password"
          tabindex="-1"
          class="font-bold text-[#7C3AED] hover:text-[#6D28D9] hover:underline"
        >
          Quên mật khẩu?
        </RouterLink>
      </div>

      <Button
        type="submit"
        tabindex="-1"
        variant="primary"
        size="lg"
        class="w-full font-bold shadow-md hover:shadow-lg shadow-[#7C3AED]/20 cursor-pointer"
        :is-loading="isLoading"
      >
        Đăng nhập vào hệ thống
      </Button>
    </form>

    <!-- Demo Quick Account Selector -->
    <div class="pt-3 border-t border-[#E5E7EB]">
      <p class="text-[10px] font-mono font-bold uppercase tracking-wider text-[#94A3B8] mb-2 text-center">
        Tài khoản Demo nhanh
      </p>
      <div class="grid grid-cols-2 gap-2">
        <button
          type="button"
          tabindex="-1"
          class="flex items-center justify-center gap-1.5 px-3 py-1.5 text-xs font-bold rounded-xl bg-[#F8FAFC] border border-[#E5E7EB] text-[#334155] hover:bg-[#EDE9FE] hover:border-[#7C3AED]/40 hover:text-[#6D28D9] transition-all cursor-pointer"
          @click="fillQuickAccount('student@edusense.vn')"
        >
          <UserCheck class="w-4 h-4 text-[#6D28D9]" :stroke-width="2.4" />
          <span>Người muốn học</span>
        </button>
        <button
          type="button"
          tabindex="-1"
          class="flex items-center justify-center gap-1.5 px-3 py-1.5 text-xs font-bold rounded-xl bg-[#F8FAFC] border border-[#E5E7EB] text-[#334155] hover:bg-amber-50 hover:border-amber-300 hover:text-amber-800 transition-all cursor-pointer"
          @click="fillQuickAccount('admin@edusense.vn')"
        >
          <ShieldCheck class="w-4 h-4 text-amber-700" :stroke-width="2.4" />
          <span>Quản trị (Admin)</span>
        </button>
      </div>
    </div>

    <div class="text-center text-xs text-[#64748B] pt-2">
      Chưa có tài khoản EduSense?
      <RouterLink
        to="/register"
        tabindex="-1"
        class="font-bold text-[#7C3AED] hover:text-[#6D28D9] hover:underline ml-1"
      >
        Đăng ký miễn phí
      </RouterLink>
    </div>
  </div>
</template>
