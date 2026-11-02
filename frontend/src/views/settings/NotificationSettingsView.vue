<script setup lang="ts">
import { onMounted } from 'vue'

import { apiRequest } from '@/api/client'
import AppIcon from '@/components/common/AppIcon.vue'
import AsyncState from '@/components/common/AsyncState.vue'
import { useAsync } from '@/composables/useAsync'
import { useAuthStore } from '@/stores/auth'
import { formatRelative } from '@/utils/format'
import { NOTIFICATION_CATEGORY_LABELS } from '@/utils/labels'

const CHANNEL_LABELS: Record<string, string> = { in_app: 'Trong ứng dụng', email: 'Email' }
const REMINDERS = [
  { icon: 'timer', title: 'Hạn nộp bài tập', text: 'Hệ thống tự động quét hạn nộp để gửi nhắc nhở.' },
  { icon: 'event', title: 'Lịch thi sắp tới', text: 'Nhắc trước các kỳ thi trong lịch của bạn.' },
]

const auth = useAuthStore()

const { data, loading, error, run } = useAsync(async () => {
  const response = await apiRequest('/api/v1/notifications', 'get', { query: { limit: 5 } })
  return response.data.items
})

onMounted(run)
</script>

<template>
  <section class="card mb-6 !p-8">
    <p class="mb-1 text-xs font-semibold tracking-wide text-ink-2 uppercase">Cài đặt tài khoản › <span class="text-primary">Thông báo</span></p>
    <h1 class="text-3xl font-bold">Thông báo</h1>
    <p class="mt-1 flex items-center gap-2 text-sm text-ink-2">
      <AppIcon name="mail" :size="18" class="text-primary" />
      Kênh nhận chính: <strong class="font-semibold text-primary-strong">{{ auth.user?.email }}</strong>
    </p>
  </section>

  <p class="mb-6 flex items-start gap-3 rounded-field bg-primary-soft p-4 text-sm text-ink-2" role="note">
    <AppIcon name="info" class="text-primary" />
    Tùy chỉnh bật/tắt từng loại thông báo chưa khả dụng. Hiện tại, các nhắc nhở dưới đây luôn được gửi tự động.
  </p>

  <section class="card mb-6" aria-labelledby="reminders-title">
    <h2 id="reminders-title" class="mb-3 text-xl font-semibold">Nhắc nhở học tập & deadline</h2>
    <ul>
      <li v-for="item in REMINDERS" :key="item.title" class="flex items-start gap-4 border-b border-line py-4 last:border-0">
        <AppIcon :name="item.icon" class="text-primary" />
        <div class="min-w-0 flex-1">
          <p class="font-semibold">{{ item.title }}</p>
          <p class="text-sm text-ink-2">{{ item.text }}</p>
        </div>
        <span class="chip chip-success">Đang bật</span>
      </li>
    </ul>
  </section>

  <section class="card" aria-labelledby="history-title">
    <div class="mb-3 flex flex-wrap items-center justify-between gap-2">
      <h2 id="history-title" class="text-xl font-semibold">Lịch sử thông báo gần đây</h2>
      <RouterLink to="/notifications" class="btn btn-ghost"><AppIcon name="history" :size="18" />Xem tất cả lịch sử</RouterLink>
    </div>
    <AsyncState :loading="loading" :error="error" :empty="!data?.length" empty-icon="notifications" empty-title="Chưa có thông báo nào" @retry="run">
      <ul>
        <li v-for="item in data" :key="item.id" class="flex flex-wrap items-start gap-3 border-b border-line py-3 last:border-0">
          <div class="min-w-0 flex-1 basis-60">
            <p class="flex flex-wrap items-center gap-2 text-sm font-semibold">
              {{ item.title }}
              <span class="chip chip-muted">{{ CHANNEL_LABELS[item.channel] ?? item.channel }}</span>
              <span class="chip">{{ NOTIFICATION_CATEGORY_LABELS[item.category] ?? item.category }}</span>
            </p>
            <p class="text-xs text-ink-2">{{ item.content }}</p>
          </div>
          <span class="text-xs text-ink-2">{{ formatRelative(item.created_at) }}</span>
        </li>
      </ul>
    </AsyncState>
  </section>
</template>
