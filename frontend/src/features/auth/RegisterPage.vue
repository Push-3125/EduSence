<script setup lang="ts">
import { onUnmounted, ref, watch } from 'vue';
import { RouterLink, useRouter } from 'vue-router';
import { UserPlus, User, Mail, Lock, Eye, EyeOff, ShieldCheck } from 'lucide-vue-next';
import Button from '../../components/ui/Button.vue';
import { useUIStore } from '../../stores/ui';
import * as authApi from '../../api/auth';
import { ApiError } from '../../types';

const fullName = ref('');
const email = ref('');
const password = ref('');
const confirmPassword = ref('');
const showPassword = ref(false);
const showConfirmPassword = ref(false);
const agreeTerms = ref(true);
const isLoading = ref(false);
const step = ref<'form' | 'otp'>('form');
const otp = ref('');
const resendCooldown = ref(0);

const uiStore = useUIStore();
const router = useRouter();

let cooldownTimer: ReturnType<typeof setInterval> | null = null;

const clearCooldownTimer = () => {
  if (cooldownTimer !== null) {
    clearInterval(cooldownTimer);
    cooldownTimer = null;
  }
};

watch(resendCooldown, (val) => {
  if (val > 0 && cooldownTimer === null) {
    cooldownTimer = setInterval(() => {
      if (resendCooldown.value > 0) {
        resendCooldown.value -= 1;
      }
      if (resendCooldown.value <= 0) {
        clearCooldownTimer();
      }
    }, 1000);
  } else if (val <= 0) {
    clearCooldownTimer();
  }
});

onUnmounted(() => {
  clearCooldownTimer();
});

const handleOtpInput = (event: Event) => {
  const inputEl = event.target as HTMLInputElement;
  const cleaned = inputEl.value.replace(/\D/g, '').slice(0, 6);
  otp.value = cleaned;
  inputEl.value = cleaned;
};

const handleSubmit = async () => {
  if (!agreeTerms.value) {
    uiStore.addToast({
      title: 'Chưa đồng ý điều khoản',
      description: 'Vui lòng đánh dấu đồng ý với Điều khoản Dịch vụ và Chính sách Bảo mật của EduSense.',
      variant: 'warning',
    });
    return;
  }

  if (password.value.length < 8) {
    uiStore.addToast({
      title: 'Mật khẩu quá ngắn',
      description: 'Mật khẩu phải có tối thiểu 8 ký tự.',
      variant: 'error',
    });
    return;
  }

  if (password.value !== confirmPassword.value) {
    uiStore.addToast({
      title: 'Mật khẩu không khớp',
      description: 'Mật khẩu xác nhận không trùng khớp với mật khẩu đã nhập.',
      variant: 'error',
    });
    return;
  }

  isLoading.value = true;
  try {
    await authApi.register({
      email: email.value,
      password: password.value,
      full_name: fullName.value,
    });
    step.value = 'otp';
    resendCooldown.value = 60;
    uiStore.addToast({
      title: 'Đã gửi mã OTP 6 số',
      description: `Vui lòng kiểm tra email ${email.value} để nhập mã OTP xác thực tài khoản.`,
      variant: 'info',
    });
  } catch (err) {
    const description =
      err instanceof ApiError && err.status === 409
        ? 'Email này đã được đăng ký. Vui lòng đăng nhập hoặc sử dụng email khác.'
        : err instanceof Error && err.message
          ? err.message
          : 'Vui lòng kiểm tra lại thông tin và thử lại.';
    uiStore.addToast({
      title: 'Đăng ký thất bại',
      description,
      variant: 'error',
    });
  } finally {
    isLoading.value = false;
  }
};

const handleVerifyOtp = async () => {
  const cleanOtp = otp.value.trim();
  if (cleanOtp.length !== 6 || !/^\d{6}$/.test(cleanOtp)) {
    uiStore.addToast({
      title: 'Mã OTP không hợp lệ',
      description: 'Vui lòng nhập đầy đủ mã OTP gồm 6 chữ số.',
      variant: 'warning',
    });
    return;
  }
  isLoading.value = true;
  try {
    await authApi.verifyOtp({ email: email.value, otp: cleanOtp });
    uiStore.addToast({
      title: 'Xác thực thành công',
      description: 'Tài khoản của bạn đã được kích hoạt. Vui lòng đăng nhập để bắt đầu tự học!',
      variant: 'success',
    });
    void router.push('/login');
  } catch (err) {
    uiStore.addToast({
      title: 'Xác thực OTP thất bại',
      description:
        err instanceof Error && err.message
          ? err.message
          : 'Mã OTP không đúng hoặc đã hết hạn.',
      variant: 'error',
    });
  } finally {
    isLoading.value = false;
  }
};

const handleResendOtp = async () => {
  if (resendCooldown.value > 0) return;
  isLoading.value = true;
  try {
    await authApi.resendOtp({ email: email.value });
    resendCooldown.value = 60;
    uiStore.addToast({
      title: 'Đã gửi lại mã OTP',
      description: `Mã OTP 6 số mới đã được gửi tới ${email.value}.`,
      variant: 'success',
    });
  } catch {
    uiStore.addToast({
      title: 'Không thể gửi lại mã OTP',
      description: 'Vui lòng thử lại sau ít phút.',
      variant: 'error',
    });
  } finally {
    isLoading.value = false;
  }
};
</script>

<template>
  <div class="w-full bg-white rounded-3xl border border-[#E5E7EB] shadow-xl p-6 sm:p-9 space-y-6">
    <!-- Header icon + Title + Subtitle -->
    <div class="text-center space-y-2">
      <div class="flex justify-center pb-1">
        <ShieldCheck v-if="step === 'otp'" class="w-10 h-10 text-[#6D28D9]" :stroke-width="2.4" />
        <UserPlus v-else class="w-10 h-10 text-[#6D28D9]" :stroke-width="2.4" />
      </div>
      <h1 class="text-2xl sm:text-3xl font-extrabold text-[#334155] tracking-tight">
        {{ step === 'otp' ? 'Xác thực mã OTP' : 'Tạo tài khoản' }}
      </h1>
      <p class="text-xs sm:text-sm text-[#64748B]">
        {{
          step === 'otp'
            ? `Nhập mã OTP 6 số đã được gửi tới ${email}`
            : 'Nền tảng tự học trực tuyến thông minh dành cho mọi người muốn học'
        }}
      </p>
    </div>

    <form v-if="step === 'otp'" class="space-y-4" @submit.prevent="handleVerifyOtp">
      <div class="space-y-1.5">
        <label class="block text-xs font-bold text-[#334155]">Mã OTP 6 chữ số</label>
        <input
          :value="otp"
          type="text"
          inputmode="numeric"
          maxlength="6"
          placeholder="••••••"
          required
          autofocus
          class="w-full px-4 py-3 rounded-xl bg-white border border-[#E5E7EB] focus:border-[#7C3AED] text-center text-2xl font-extrabold font-mono tracking-[0.5em] text-[#334155] placeholder:text-[#CBD5E1] transition-all focus:outline-none focus:ring-2 focus:ring-[#7C3AED]/20"
          @input="handleOtpInput"
        />
      </div>

      <Button
        type="submit"
        tabindex="-1"
        variant="primary"
        size="lg"
        class="w-full font-bold shadow-md hover:shadow-lg shadow-[#7C3AED]/20 cursor-pointer"
        :is-loading="isLoading"
      >
        Xác nhận mã OTP
      </Button>

      <div class="flex items-center justify-between text-xs pt-1">
        <button
          type="button"
          tabindex="-1"
          :disabled="resendCooldown > 0 || isLoading"
          class="font-bold text-[#7C3AED] hover:underline disabled:opacity-50 disabled:cursor-not-allowed cursor-pointer"
          @click="handleResendOtp"
        >
          {{ resendCooldown > 0 ? `Gửi lại mã sau ${resendCooldown}s` : 'Gửi lại mã OTP' }}
        </button>
        <RouterLink
          to="/login"
          tabindex="-1"
          class="font-semibold text-[#64748B] hover:text-[#334155] hover:underline"
        >
          Về trang đăng nhập
        </RouterLink>
      </div>
    </form>

    <form v-else class="space-y-4" @submit.prevent="handleSubmit">
      <div class="space-y-1.5">
        <label class="block text-xs font-bold text-[#334155]">Họ và tên</label>
        <div class="relative flex items-center">
          <User class="w-5 h-5 text-[#6D28D9] absolute left-3.5 pointer-events-none" :stroke-width="2.4" />
          <input
            v-model="fullName"
            type="text"
            placeholder="Nguyễn Văn An"
            required
            class="w-full pl-11 pr-3.5 py-2.5 rounded-xl bg-white hover:bg-[#F8FAFC] focus:bg-white border border-[#E5E7EB] focus:border-[#7C3AED] text-xs sm:text-sm font-medium text-[#334155] placeholder:text-[#94A3B8] transition-all focus:outline-none focus:ring-2 focus:ring-[#7C3AED]/20"
          />
        </div>
      </div>

      <div class="space-y-1.5">
        <label class="block text-xs font-bold text-[#334155]">Địa chỉ Email</label>
        <div class="relative flex items-center">
          <Mail class="w-5 h-5 text-[#6D28D9] absolute left-3.5 pointer-events-none" :stroke-width="2.4" />
          <input
            v-model="email"
            type="email"
            placeholder="ban@example.com hoặc email cơ quan/học viện"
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
            placeholder="Tối thiểu 8 ký tự"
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

      <div class="space-y-1.5">
        <label class="block text-xs font-bold text-[#334155]">Xác nhận mật khẩu</label>
        <div class="relative flex items-center">
          <Lock class="w-5 h-5 text-[#6D28D9] absolute left-3.5 pointer-events-none" :stroke-width="2.4" />
          <input
            v-model="confirmPassword"
            :type="showConfirmPassword ? 'text' : 'password'"
            placeholder="Nhập lại mật khẩu"
            required
            class="w-full pl-11 pr-11 py-2.5 rounded-xl bg-white hover:bg-[#F8FAFC] focus:bg-white border border-[#E5E7EB] focus:border-[#7C3AED] text-xs sm:text-sm font-medium text-[#334155] placeholder:text-[#94A3B8] transition-all focus:outline-none focus:ring-2 focus:ring-[#7C3AED]/20 font-mono"
          />
          <button
            type="button"
            tabindex="-1"
            :aria-label="showConfirmPassword ? 'Ẩn mật khẩu xác nhận' : 'Hiện mật khẩu xác nhận'"
            class="absolute right-3.5 text-[#64748B] hover:text-[#334155] p-1 cursor-pointer"
            @click="showConfirmPassword = !showConfirmPassword"
          >
            <EyeOff v-if="showConfirmPassword" class="w-4.5 h-4.5" :stroke-width="2.2" />
            <Eye v-else class="w-4.5 h-4.5" :stroke-width="2.2" />
          </button>
        </div>
      </div>

      <div class="pt-1">
        <label class="flex items-start gap-2.5 text-xs text-[#475569] leading-relaxed cursor-pointer select-none">
          <input
            v-model="agreeTerms"
            type="checkbox"
            tabindex="-1"
            class="w-4 h-4 mt-0.5 rounded border-[#D1D5DB] text-[#7C3AED] focus:ring-[#7C3AED] cursor-pointer shrink-0"
          />
          <span>
            Tôi đồng ý với
            <a href="#terms" tabindex="-1" class="font-bold text-[#7C3AED] hover:underline" @click.prevent>
              Điều khoản Dịch vụ
            </a>
            và
            <a href="#privacy" tabindex="-1" class="font-bold text-[#7C3AED] hover:underline" @click.prevent>
              Chính sách Bảo mật
            </a>
            của EduSense
          </span>
        </label>
      </div>

      <Button
        type="submit"
        tabindex="-1"
        variant="primary"
        size="lg"
        class="w-full font-bold shadow-md hover:shadow-lg shadow-[#7C3AED]/20 cursor-pointer"
        :is-loading="isLoading"
      >
        Tạo tài khoản miễn phí
      </Button>
    </form>

    <div class="text-center text-xs text-[#64748B] pt-1">
      Đã có tài khoản?
      <RouterLink
        to="/login"
        tabindex="-1"
        class="font-bold text-[#7C3AED] hover:text-[#6D28D9] hover:underline ml-1"
      >
        Đăng nhập ngay
      </RouterLink>
    </div>
  </div>
</template>
