<script setup lang="ts">
import { onMounted, ref } from 'vue'
import { useRoute, useRouter } from 'vue-router'

import { apiRequest } from '@/api/client'
import { useAuthStore } from '@/stores/auth'
import { errorMessage } from '@/utils/format'
import { consumeOAuthState } from '@/utils/oauth'

const route = useRoute()
const router = useRouter()
const auth = useAuthStore()
const error = ref('')

onMounted(async () => {
  const code = route.query.code
  if (typeof code !== 'string' || !consumeOAuthState(route.query.state)) {
    error.value = 'Phiên đăng nhập Google không hợp lệ. Vui lòng thử lại.'
    return
  }
  try {
    const { data } = await apiRequest('/api/v1/auth/google/callback', 'post', { body: { code } })
    auth.acceptTokens(data)
    await router.replace({ name: 'home' })
  } catch (caught) {
    error.value = errorMessage(caught)
  }
})
</script>

<template>
  <div class="text-center" aria-live="polite">
    <h1 class="text-xl font-bold">Đăng nhập với Google</h1>
    <p v-if="!error" class="mt-3 text-sm text-ink-2">Đang xác thực tài khoản của bạn...</p>
    <template v-else>
      <p class="mt-3 rounded-field bg-danger-soft p-3 text-sm text-danger" role="alert">{{ error }}</p>
      <RouterLink to="/login" class="btn btn-soft mt-4">Quay lại đăng nhập</RouterLink>
    </template>
  </div>
</template>
