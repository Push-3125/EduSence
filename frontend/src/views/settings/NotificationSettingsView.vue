<script setup lang="ts">
import { onMounted } from 'vue'

import { apiRequest } from '@/api/client'
import AppIcon from '@/components/common/AppIcon.vue'
import AsyncState from '@/components/common/AsyncState.vue'
import SectionTitle from '@/components/common/SectionTitle.vue'
import SettingsHeader from '@/components/common/SettingsHeader.vue'
import ToggleSwitch from '@/components/common/ToggleSwitch.vue'
import { useAsync } from '@/composables/useAsync'
import { useAuthStore } from '@/stores/auth'
import { formatRelative } from '@/utils/format'
import { NOTIFICATION_CATEGORY_LABELS } from '@/utils/labels'

const CHANNEL_LABELS: Record<string, string> = { in_app: 'Trong ứng dụng', email: 'Email' }
const CHANNELS = [
  { icon: 'mail', title: 'Email sinh viên', text: 'Nhắc hạn bài tập và lịch thi qua email tài khoản.', on: true, status: 'Đang hoạt động' },
  { icon: 'notifications', title: 'Trong ứng dụng', text: 'Hiển thị tại chuông thông báo khi bạn đang dùng EduSense.', on: true, status: 'Đang hoạt động' },
  { icon: 'desktop_windows', title: 'Web Push Browser', text: 'Thông báo đẩy trên trình duyệt.', on: false, status: 'Chưa hỗ trợ' },
  { icon: 'sms', title: 'SMS / Zalo ZNS', text: 'Tin nhắn qua số điện thoại.', on: false, status: 'Chưa hỗ trợ' },
]
const REMINDERS = [
  { icon: 'timer', title: 'Hạn nộp bài tập & Đồ án môn học', text: 'Tự động quét hạn nộp để gửi nhắc nhở.', on: true },
  { icon: 'event_upcoming', title: 'Lịch thi kết thúc học phần', text: 'Nhắc trước các kỳ thi trong lịch của bạn.', on: true },
  { icon: 'grading', title: 'Điểm số & Nhận xét từ giảng viên', text: 'Chưa hỗ trợ.', on: false },
  { icon: 'menu_book', title: 'Tài liệu & Slide bài giảng mới', text: 'Chưa hỗ trợ.', on: false },
]
const AI_ITEMS = [
  { icon: 'smart_toy', title: 'Cảnh báo hạn mức sử dụng AI', text: 'Chưa hỗ trợ tùy chỉnh.' },
  { icon: 'quiz', title: 'Gợi ý câu hỏi ôn tập & Flashcard', text: 'Chưa hỗ trợ.' },
  { icon: 'event_note', title: 'Tổng kết lộ trình học tập hàng tuần', text: 'Chưa hỗ trợ.' },
]

const auth = useAuthStore()

const { data, loading, error, run } = useAsync(async () => {
  const response = await apiRequest('/api/v1/notifications', 'get', { query: { limit: 5 } })
  return response.data.items
})

onMounted(run)
</script>

<template>
  <SettingsHeader crumb="Thông báo" title="Thông báo" description="Xem các nhắc nhở deadline bài tập, lịch thi và cập nhật từ trợ lý AI mà hệ thống đang gửi.">
    <template #meta>
      <p class="mt-2 flex flex-wrap items-center gap-2 text-sm text-ink-2">
        <AppIcon name="forward_to_inbox" :size="18" class="text-primary" />
        Kênh nhận chính: <strong class="font-semibold text-primary-strong">{{ auth.user?.email }}</strong>
      </p>
    </template>
    <span class="chip chip-muted py-1.5">Tùy chỉnh chưa khả dụng</span>
  </SettingsHeader>

  <SectionTitle title="1. Kênh nhận thông báo học tập" note="2/4 kênh đang kích hoạt" />
  <div class="grid gap-4 sm:grid-cols-2 lg:grid-cols-4">
    <section v-for="channel in CHANNELS" :key="channel.title" class="card flex flex-col !p-5">
      <div class="flex items-center justify-between">
        <AppIcon :name="channel.icon" class="text-primary" />
        <ToggleSwitch :model-value="channel.on" :label="channel.title" disabled />
      </div>
      <h3 class="mt-3 font-semibold">{{ channel.title }}</h3>
      <p class="mt-1 flex-1 text-xs text-ink-2">{{ channel.text }}</p>
      <p class="mt-3 flex items-center gap-1 text-xs font-medium" :class="channel.on ? 'text-primary' : 'text-ink-2'"><span class="size-1.5 rounded-full" :class="channel.on ? 'bg-primary' : 'bg-ink-3'" />{{ channel.status }}</p>
    </section>
  </div>

  <SectionTitle title="2. Nhắc nhở học tập & Deadline đồ án" />
  <section class="card !py-2">
    <ul>
      <li v-for="item in REMINDERS" :key="item.title" class="flex items-start gap-4 border-b border-line py-4 last:border-0">
        <AppIcon :name="item.icon" class="text-primary" />
        <div class="min-w-0 flex-1">
          <p class="font-semibold">{{ item.title }}</p>
          <p class="text-sm text-ink-2">{{ item.text }}</p>
        </div>
        <ToggleSwitch :model-value="item.on" :label="item.title" disabled />
      </li>
    </ul>
  </section>

  <SectionTitle title="3. Trợ lý AI & Lộ trình ôn tập" />
  <section class="card !py-2">
    <ul>
      <li v-for="item in AI_ITEMS" :key="item.title" class="flex items-start gap-4 border-b border-line py-4 last:border-0">
        <AppIcon :name="item.icon" class="text-primary" />
        <div class="min-w-0 flex-1">
          <p class="font-semibold">{{ item.title }}</p>
          <p class="text-sm text-ink-2">{{ item.text }}</p>
        </div>
        <ToggleSwitch :model-value="false" :label="item.title" disabled />
      </li>
    </ul>
  </section>

  <SectionTitle title="4. Khung giờ không làm phiền (Do Not Disturb)" />
  <section class="card space-y-4">
    <div class="flex items-start gap-4">
      <AppIcon name="bedtime" class="text-primary" />
      <div class="min-w-0 flex-1">
        <p class="font-semibold">Khung giờ không làm phiền</p>
        <p class="text-sm text-ink-2">Chưa khả dụng.</p>
      </div>
      <ToggleSwitch :model-value="false" label="Khung giờ không làm phiền" disabled />
    </div>
    <div class="flex items-start gap-4">
      <AppIcon name="school" class="text-primary" />
      <div class="min-w-0 flex-1">
        <p class="font-semibold">Tập trung theo Thời khóa biểu</p>
        <p class="text-sm text-ink-2">Chưa khả dụng.</p>
      </div>
      <ToggleSwitch :model-value="false" label="Tập trung theo Thời khóa biểu" disabled />
    </div>
  </section>

  <div class="mt-8 mb-3 flex flex-wrap items-center justify-between gap-2">
    <h2 class="border-l-4 border-primary pl-2 text-xl font-semibold">5. Lịch sử thông báo hệ thống gần đây</h2>
    <RouterLink to="/notifications" class="btn btn-soft !min-h-9"><AppIcon name="history" :size="18" />Xem tất cả lịch sử</RouterLink>
  </div>
  <section class="card">
    <AsyncState :loading="loading" :error="error" :empty="!data?.length" empty-icon="notifications" empty-title="Chưa có thông báo nào" @retry="run">
      <ul>
        <li v-for="item in data" :key="item.id" class="flex flex-wrap items-start gap-3 border-b border-line py-3 first:pt-0 last:border-0 last:pb-0">
          <AppIcon name="notifications" class="text-primary" />
          <div class="min-w-0 flex-1 basis-60">
            <p class="flex flex-wrap items-center gap-2 text-sm font-semibold">
              {{ item.title }}
              <span class="text-xs font-medium text-primary">{{ CHANNEL_LABELS[item.channel] ?? item.channel }}</span>
              <span class="chip chip-muted">{{ NOTIFICATION_CATEGORY_LABELS[item.category] ?? item.category }}</span>
            </p>
            <p class="text-xs text-ink-2">{{ item.content }}</p>
          </div>
          <span class="flex items-center gap-2 text-xs text-ink-2">
            {{ formatRelative(item.created_at) }}
            <AppIcon :name="item.is_read ? 'done_all' : 'check'" :size="16" :class="item.is_read ? 'text-primary' : ''" />
          </span>
        </li>
      </ul>
    </AsyncState>
  </section>
</template>
