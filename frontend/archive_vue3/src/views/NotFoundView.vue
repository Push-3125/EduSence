<script setup lang="ts">
import { useRouter } from 'vue-router'
import AppIcon from '@/components/common/AppIcon.vue'

const router = useRouter()
</script>

<template>
  <div class="flex min-h-[60vh] flex-col items-center justify-center px-4 py-12 text-center" role="main" aria-labelledby="not-found-title">
    <div class="mb-5 flex size-20 items-center justify-center rounded-3xl bg-primary-soft text-primary shadow-sm">
      <AppIcon name="search_off" :size="40" />
    </div>
    <span class="text-xs font-bold tracking-wider uppercase text-primary">Lỗi 404</span>
    <h1 id="not-found-title" class="mt-2 text-2xl font-bold tracking-tight text-ink sm:text-3xl">
      Trang không tồn tại
    </h1>
    <p class="mt-2 max-w-md text-sm font-normal text-ink-3">
      Đường dẫn bạn yêu cầu không tồn tại, đã bị xóa hoặc đã được chuyển sang địa chỉ khác.
    </p>
    <div class="mt-6 flex flex-wrap items-center justify-center gap-3">
      <button
        type="button"
        class="btn btn-muted gap-2 text-sm"
        @click="router.back()"
      >
        <AppIcon name="arrow_back" :size="18" />
        Quay lại
      </button>
      <RouterLink
        to="/dashboard"
        class="btn btn-primary gap-2 text-sm"
      >
        <AppIcon name="home" :size="18" />
        Về bảng điều khiển
      </RouterLink>
    </div>
  </div>
</template>
