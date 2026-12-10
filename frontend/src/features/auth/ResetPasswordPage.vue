<script setup lang="ts">
import { ref } from 'vue';
import { RouterLink, useRoute, useRouter } from 'vue-router';
import { Lock, ArrowLeft } from 'lucide-vue-next';
import Card from '../../components/ui/Card.vue';
import Input from '../../components/ui/Input.vue';
import Button from '../../components/ui/Button.vue';
import { useUIStore } from '../../stores/ui';
import * as authApi from '../../api/auth';

const route = useRoute();
const router = useRouter();
const uiStore = useUIStore();

const email = ref(typeof route.query.email === 'string' ? route.query.email : '');
const token = ref(typeof route.query.token === 'string' ? route.query.token : '');
const newPassword = ref('');
const isLoading = ref(false);

const handleTokenUpdate = (val: string | number) => {
  token.value = String(val).replace(/\D/g, '').slice(0, 6);
};

const handleSubmit = async () => {
  isLoading.value = true;
  try {
    await authApi.confirmPasswordReset({
      email: email.value,
      token: token.value,
      new_password: newPassword.value,
    });
    uiStore.addToast({
      title: 'Đặt lại mật khẩu thành công',
      description: 'Bạn có thể đăng nhập với mật khẩu mới ngay bây giờ.',
      variant: 'success',
    });
    void router.push('/login');
  } catch {
    uiStore.addToast({
      title: 'Đặt lại mật khẩu thất bại',
      description: 'Mã OTP không hợp lệ hoặc đã hết hạn.',
      variant: 'error',
    });
  } finally {
    isLoading.value = false;
  }
};
</script>

<template>
  <Card class="p-8">
    <div class="text-center mb-6">
      <Lock class="w-10 h-10 text-[#6D28D9] mx-auto mb-3" :stroke-width="2.2" />
      <h1 class="text-xl font-bold text-[#334155]">Đặt lại mật khẩu</h1>
      <p class="text-xs text-[#94A3B8] mt-1">Thiết lập mật khẩu mới cho tài khoản của bạn.</p>
    </div>

    <form class="space-y-4" @submit.prevent="handleSubmit">
      <Input
        v-model="email"
        label="Địa chỉ Email"
        type="email"
        placeholder="ban@example.com"
        required
      />

      <Input
        :model-value="token"
        label="Mã OTP 6 số"
        placeholder="Nhập mã OTP 6 chữ số"
        inputmode="numeric"
        maxlength="6"
        required
        @update:model-value="handleTokenUpdate"
      />

      <Input
        v-model="newPassword"
        label="Mật khẩu mới"
        type="password"
        placeholder="Tối thiểu 8 ký tự"
        required
      />

      <Button type="submit" variant="primary" class="w-full mt-2" :is-loading="isLoading">
        Xác nhận đổi mật khẩu
      </Button>
    </form>

    <div class="mt-6 text-center text-xs">
      <RouterLink
        to="/login"
        class="inline-flex items-center gap-1.5 text-[#7C3AED] hover:underline font-medium"
      >
        <ArrowLeft class="w-3.5 h-3.5" />
        Quay lại Đăng nhập
      </RouterLink>
    </div>
  </Card>
</template>
