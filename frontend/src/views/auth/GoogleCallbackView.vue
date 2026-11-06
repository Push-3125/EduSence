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
  if (route.query.error) {
    const errParam = String(route.query.error_description || route.query.error)
    if (errParam.toLowerCase().includes('denied') || errParam.toLowerCase().includes('cancel')) {
      error.value = 'Bạn đã hủy yêu cầu đăng nhập bằng Google. Vui lòng thử lại.'
    } else {
      error.value = `Đăng nhập Google không thành công: ${errParam}`
    }
    return
  }

  const code = route.query.code
  if (typeof code !== 'string' || !consumeOAuthState(route.query.state)) {
    error.value = 'Phiên đăng nhập Google không hợp lệ hoặc đã hết hạn. Vui lòng thử lại.'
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
      class="mx-auto flex size-12 items-center justify-center rounded-2xl bg-primary-soft text-primary"
    >
      <AppIcon name="verified_user" :size="24" />
    </span>
    <h1 class="mt-3 text-xl font-bold tracking-tight text-ink">Đăng nhập với Google</h1>
    <p v-if="!error" class="mt-2 text-xs font-normal text-ink-3">
      Đang kết nối vào góc tự học của bạn...
    </p>
    <template v-else>
      <p
        class="mt-3 rounded-field border border-danger/30 bg-danger-soft p-3 text-xs font-medium text-danger"
        role="alert"
      >
        {{ error }}
      </p>
      <RouterLink to="/login" class="btn btn-primary mt-4 justify-center">Quay lại đăng nhập</RouterLink>
    </template>
  </div>
</template>
