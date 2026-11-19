<script setup lang="ts">
import { RouterLink } from 'vue-router';
import { Compass, Home } from 'lucide-vue-next';
import Card from '../../components/ui/Card.vue';
import Button from '../../components/ui/Button.vue';
</script>

<template>
  <div class="min-h-screen bg-[#F3F4F6] flex items-center justify-center p-6">
    <Card class="max-w-md w-full text-center p-8">
      <Compass class="w-16 h-16 text-[#6D28D9] mx-auto mb-4" :stroke-width="1.8" />
      <h1 class="text-3xl font-extrabold text-[#334155] mb-2">404</h1>
      <h2 class="text-base font-bold text-[#334155] mb-2">Không tìm thấy trang</h2>
      <p class="text-xs sm:text-sm text-[#94A3B8] mb-6">
        Đường dẫn bạn yêu cầu không tồn tại hoặc đã được thay đổi trong hệ thống EduSense.
      </p>
      <RouterLink to="/dashboard">
        <Button variant="primary" class="w-full">
          <template #leftIcon>
            <Home class="w-4 h-4" />
          </template>
          Quay về Bảng điều khiển
        </Button>
      </RouterLink>
    </Card>
  </div>
</template>
