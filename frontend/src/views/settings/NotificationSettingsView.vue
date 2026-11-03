<script setup lang="ts">
import { onMounted } from 'vue'

import { apiRequest } from '@/api/client'
import AppIcon from '@/components/common/AppIcon.vue'
import AsyncState from '@/components/common/AsyncState.vue'
import SectionTitle from '@/components/common/SectionTitle.vue'
import SettingsHeader from '@/components/common/SettingsHeader.vue'
import ToggleSwitch from '@/components/common/ToggleSwitch.vue'
import { useAsync } from '@/composables/useAsync'
import UnavailableFeaturesCollapsible from '@/features/settings/components/UnavailableFeaturesCollapsible.vue'
import { useAuthStore } from '@/stores/auth'
import { formatRelative } from '@/utils/format'
import { NOTIFICATION_CATEGORY_LABELS } from '@/utils/labels'

const CHANNEL_LABELS: Record<string, string> = { in_app: 'Trong ứng dụng', email: 'Email' }
const ACTIVE_CHANNELS = [
  { icon: 'mail', title: 'Email sinh viên', text: 'Nhắc hạn bài tập và lịch thi qua email tài khoản.', on: true, status: 'Đang hoạt động' },
  { icon: 'notifications', title: 'Trong ứng dụng', text: 'Hiển thị tại chuông thông báo khi bạn đang dùng EduSense.', on: true, status: 'Đang hoạt động' },
]
const ACTIVE_REMINDERS = [
  { icon: 'timer', title: 'Hạn nộp bài tập & Đồ án môn học', text: 'Tự động quét hạn nộp để gửi nhắc nhở.', on: true },
  { icon: 'event_upcoming', title: 'Lịch thi kết thúc học phần', text: 'Nhắc trước các kỳ thi trong lịch của bạn.', on: true },
]
const UNAVAILABLE_ITEMS = [
  { icon: 'desktop_windows', title: 'Web Push Browser & SMS / Zalo ZNS', text: 'Thông báo đẩy trình duyệt và tin nhắn qua số điện thoại hiện chưa hỗ trợ.' },
  { icon: 'grading', title: 'Điểm số, Slide mới & Cảnh báo hạn mức AI', text: 'Các loại thông báo tùy chỉnh bổ sung đang chờ hỗ trợ từ máy chủ.' },
  { icon: 'bedtime', title: 'Khung giờ không làm phiền (Do Not Disturb)', text: 'Tự động tắt thông báo theo giờ ngủ hoặc Thời khóa biểu chưa khả dụng.' },
]

const auth = useAuthStore()

const { data, loading, error, run } = useAsync(async () => {
  const response = await apiRequest('/api/v1/notifications', 'get', { query: { limit: 5 } })
  return response.data.items
})

onMounted(run)
</script>

<template>
  <SettingsHeader
    crumb="Thông báo"
    title="Thông báo"
    description="Xem các nhắc nhở deadline bài tập, lịch thi và cập nhật từ trợ lý AI mà hệ thống đang gửi."
  >
    <template #meta>
      <p class="mt-1.5 flex flex-wrap items-center gap-2 text-xs text-ink-2">
        <AppIcon name="forward_to_inbox" :size="16" class="text-primary" />
        Kênh nhận chính: <strong class="font-semibold text-primary-strong">{{ auth.user?.email }}</strong>
      </p>
    </template>
    <span class="chip chip-muted py-1">Tùy chỉnh chưa khả dụng</span>
  </SettingsHeader>

  <SectionTitle title="1. Kênh nhận thông báo đang hoạt động" note="2 kênh mặc định" />
  <div class="grid gap-4 sm:grid-cols-2">
    <section v-for="channel in ACTIVE_CHANNELS" :key="channel.title" class="card flex flex-col">
      <div class="flex items-center justify-between">
        <span class="flex size-10 items-center justify-center rounded-2xl bg-primary-soft text-primary">
          <AppIcon :name="channel.icon" :size="20" />
        </span>
        <ToggleSwitch :model-value="channel.on" :label="channel.title" disabled />
      </div>
      <h3 class="mt-3 text-sm font-extrabold text-ink">{{ channel.title }}</h3>
      <p class="mt-1 flex-1 text-xs font-medium text-ink-2">{{ channel.text }}</p>
      <p class="mt-3 flex items-center gap-1.5 text-xs font-bold text-primary">
        <span class="size-2 rounded-full bg-primary" />{{ channel.status }}
      </p>
    </section>
  </div>

  <SectionTitle title="2. Nhắc nhở học tập tự động" />
  <section class="card divide-y divide-line">
    <div v-for="item in ACTIVE_REMINDERS" :key="item.title" class="flex items-start gap-3.5 py-3.5 first:pt-0 last:pb-0">
      <span class="flex size-10 shrink-0 items-center justify-center rounded-2xl bg-primary-soft text-primary">
        <AppIcon :name="item.icon" :size="20" />
      </span>
      <div class="min-w-0 flex-1">
        <p class="text-sm font-extrabold text-ink">{{ item.title }}</p>
        <p class="text-xs font-medium text-ink-2">{{ item.text }}</p>
      </div>
      <ToggleSwitch :model-value="item.on" :label="item.title" disabled />
    </div>
  </section>

  <div class="mt-6 mb-3 flex flex-wrap items-center justify-between gap-2">
    <h2 class="text-base font-semibold">3. Lịch sử thông báo hệ thống gần đây</h2>
    <RouterLink to="/notifications" class="btn btn-soft btn-sm">
      <AppIcon name="history" :size="16" />Xem tất cả lịch sử
    </RouterLink>
  </div>
  <section class="card">
    <AsyncState :loading="loading" :error="error" :empty="!data?.length" empty-icon="notifications" empty-title="Chưa có thông báo nào" @retry="run">
      <ul class="divide-y divide-line">
        <li v-for="item in data" :key="item.id" class="flex flex-wrap items-start gap-3 py-3 first:pt-0 last:pb-0">
          <AppIcon name="notifications" class="text-primary" :size="18" />
          <div class="min-w-0 flex-1 basis-60">
            <p class="flex flex-wrap items-center gap-2 text-sm font-semibold">
              {{ item.title }}
              <span class="text-xs font-medium text-primary">{{ CHANNEL_LABELS[item.channel] ?? item.channel }}</span>
              <span class="chip chip-muted">{{ NOTIFICATION_CATEGORY_LABELS[item.category] ?? item.category }}</span>
            </p>
            <p class="text-xs text-ink-2">{{ item.content }}</p>
          </div>
          <span class="flex items-center gap-1.5 text-xs text-ink-2">
            {{ formatRelative(item.created_at) }}
            <AppIcon :name="item.is_read ? 'done_all' : 'check'" :size="15" :class="item.is_read ? 'text-primary' : ''" />
          </span>
        </li>
      </ul>
    </AsyncState>
  </section>

  <UnavailableFeaturesCollapsible
    title="Tùy chỉnh kênh nâng cao & Khung giờ không làm phiền"
    subtitle="Các kênh Web Push, SMS/Zalo và Do Not Disturb hiện chưa khả dụng"
  >
    <ul class="space-y-3">
      <li v-for="item in UNAVAILABLE_ITEMS" :key="item.title" class="flex items-start gap-3">
        <AppIcon :name="item.icon" class="text-ink-2" :size="18" />
        <div class="min-w-0 flex-1 text-xs">
          <p class="font-semibold text-ink">{{ item.title }}</p>
          <p class="text-ink-2">{{ item.text }}</p>
        </div>
        <ToggleSwitch :model-value="false" :label="item.title" disabled />
      </li>
    </ul>
  </UnavailableFeaturesCollapsible>
</template>
