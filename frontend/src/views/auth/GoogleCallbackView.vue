<script setup lang="ts">
import { onMounted, ref } from 'vue'
import { useRoute, useRouter } from 'vue-router'

import { apiRequest } from '@/api/client'
import AppIcon from '@/components/common/AppIcon.vue'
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
  <div class="py-4 text-center" aria-live="polite">
    <span
      class="mx-auto flex size-14 items-center justify-center rounded-2xl bg-primary-soft text-primary-strong"
    >
      <AppIcon name="verified_user" :size="28" />
    </span>
    <h1 class="mt-3 text-xl font-extrabold text-ink">Đăng nhập với Google</h1>
    <p v-if="!error" class="mt-2 text-sm font-medium text-ink-2">
      Đang kết nối vào góc học tập của bạn...
    </p>
    <template v-else>
      <p
        class="mt-3 rounded-2xl border-2 border-danger/30 bg-danger-soft p-3.5 text-sm font-bold text-danger"
        role="alert"
      >
        {{ error }}
      </p>
      <RouterLink to="/login" class="btn btn-primary mt-5">Quay lại đăng nhập</RouterLink>
    </template>
  </div>
</template>
