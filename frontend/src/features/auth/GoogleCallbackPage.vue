<script setup lang="ts">
import { onMounted, ref } from 'vue';
import { useRoute, useRouter } from 'vue-router';
import Card from '../../components/ui/Card.vue';
import Skeleton from '../../components/ui/Skeleton.vue';
import { useAuthStore } from '../../stores/auth';
import { useUIStore } from '../../stores/ui';
import * as authApi from '../../api/auth';

const route = useRoute();
const router = useRouter();
const authStore = useAuthStore();
const uiStore = useUIStore();

const error = ref<string | null>(null);
let hasExecuted = false;

onMounted(() => {
  if (hasExecuted) return;

  const errorParam = typeof route.query.error === 'string' ? route.query.error : null;
  const errorDesc = typeof route.query.error_description === 'string' ? route.query.error_description : null;
  const code = typeof route.query.code === 'string' ? route.query.code : null;
  const state = typeof route.query.state === 'string' ? route.query.state : null;

  if (errorParam || errorDesc) {
    error.value = errorDesc || errorParam || 'Xác thực Google bị từ chối hoặc đã xảy ra lỗi.';
    return;
  }

  if (!code) {
    error.value = 'Không nhận được mã ủy quyền (code) từ cổng Google.';
    return;
  }

  hasExecuted = true;

  authApi
    .googleCallback({
      code: code.trim(),
      state: state ? state.trim() : null,
    })
    .then((res) => {
      authStore.setSession(res.user, {
        access_token: res.access_token,
        refresh_token: res.refresh_token,
      });
      uiStore.addToast({
        title: 'Đăng nhập Google thành công',
        description: `Xin chào ${res.user.full_name}!`,
        variant: 'success',
      });
      if (res.user.role === 'admin') {
        void router.replace('/admin/users');
      } else {
        void router.replace('/dashboard');
      }
    })
    .catch((err) => {
      error.value =
        err instanceof Error
          ? err.message
          : 'Xác thực mã Google không thành công. Vui lòng đăng nhập lại.';
    });
});
</script>

<template>
  <Card class="p-8 text-center max-w-md mx-auto">
    <div v-if="error" class="space-y-3">
      <p class="text-sm font-semibold text-[#EF4444]">{{ error }}</p>
      <button
        type="button"
        class="text-xs text-[#7C3AED] hover:underline cursor-pointer font-bold"
        @click="router.push('/login')"
      >
        Quay lại trang Đăng nhập
      </button>
    </div>
    <div v-else class="space-y-3">
      <p class="text-sm font-medium text-[#334155]">Đang hoàn tất đăng nhập Google...</p>
      <Skeleton class-name="h-4 w-40 mx-auto" />
    </div>
  </Card>
</template>
