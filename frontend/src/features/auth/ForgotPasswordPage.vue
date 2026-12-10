<script setup lang="ts">
import { ref } from 'vue';
import { RouterLink, useRouter } from 'vue-router';
import { KeyRound, ArrowLeft } from 'lucide-vue-next';
import Card from '../../components/ui/Card.vue';
import Input from '../../components/ui/Input.vue';
import Button from '../../components/ui/Button.vue';
import { useUIStore } from '../../stores/ui';
import * as authApi from '../../api/auth';

const email = ref('');
const isLoading = ref(false);
const uiStore = useUIStore();
const router = useRouter();

const handleSubmit = async () => {
  isLoading.value = true;
  try {
    const res = await authApi.requestPasswordReset({ email: email.value });
    uiStore.addToast({
      title: 'Đã gửi mã OTP',
      description: res.message || 'Vui lòng kiểm tra hộp thư email của bạn để lấy mã OTP 6 số.',
      variant: 'success',
    });
    void router.push({ path: '/reset-password', query: { email: email.value } });
  } catch {
    uiStore.addToast({
      title: 'Có lỗi xảy ra',
      description: 'Không thể gửi yêu cầu đặt lại mật khẩu.',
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
      <KeyRound class="w-10 h-10 text-[#6D28D9] mx-auto mb-3" :stroke-width="2.2" />
      <h1 class="text-xl font-bold text-[#334155]">Quên mật khẩu</h1>
      <p class="text-xs text-[#94A3B8] mt-1">
        Nhập email đăng ký của bạn để nhận mã OTP 6 số khôi phục mật khẩu.
      </p>
    </div>

    <form class="space-y-4" @submit.prevent="handleSubmit">
      <Input
        v-model="email"
        label="Địa chỉ Email"
        type="email"
        placeholder="ban@example.com"
        required
      />

      <Button type="submit" variant="primary" class="w-full mt-2" :is-loading="isLoading">
        Gửi yêu cầu khôi phục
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
