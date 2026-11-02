<script setup lang="ts">
import { computed, onMounted, ref } from 'vue'
import { useRouter } from 'vue-router'

import { apiRequest } from '@/api/client'
import type { Schemas } from '@/api/schema'
import AppIcon from '@/components/common/AppIcon.vue'
import AsyncState from '@/components/common/AsyncState.vue'
import { useAsync } from '@/composables/useAsync'
import { useToast } from '@/composables/useToast'
import { useNotificationStore } from '@/stores/notifications'
import { daysUntil, formatRelative } from '@/utils/format'
import { NOTIFICATION_CATEGORY_LABELS } from '@/utils/labels'
import { safeRedirect } from '@/utils/navigation'

type NotificationItem = Schemas['NotificationData']

const CATEGORY_ICONS: Record<string, string> = {
  assignments: 'assignment_late',
  exams: 'edit_calendar',
  progress: 'trending_down',
  study_plans: 'checklist',
  ai: 'auto_awesome',
}

const router = useRouter()
const toast = useToast()
const store = useNotificationStore()

const category = ref('')

const { data, loading, error, run } = useAsync(async () => {
  const response = await apiRequest('/api/v1/notifications', 'get', { query: { limit: 100 } })
  return response.data
})

const allItems = computed(() => data.value?.items ?? [])
const items = computed(() => allItems.value.filter((item) => !category.value || item.category === category.value))
const tabs = computed(() =>
  Object.entries(NOTIFICATION_CATEGORY_LABELS).map(([value, label]) => ({
    value,
    label,
    unread: allItems.value.filter((item) => item.category === value && !item.is_read).length,
  })),
)
const groups = computed(() => {
  const sections: { title: string; items: NotificationItem[] }[] = [
    { title: 'Hôm nay', items: [] },
    { title: 'Hôm qua', items: [] },
    { title: 'Tuần này', items: [] },
    { title: 'Trước đó', items: [] },
  ]
  for (const item of items.value) {
    const age = -daysUntil(item.created_at)
    const index = age <= 0 ? 0 : age === 1 ? 1 : age < 7 ? 2 : 3
    sections[index]?.items.push(item)
  }
  return sections.filter((group) => group.items.length)
})

async function markRead(item: NotificationItem): Promise<void> {
  if (item.is_read) return
  await apiRequest('/api/v1/notifications/{id}/read', 'patch', { path: { id: item.id } })
  item.is_read = true
  await store.refreshUnread()
}

async function openItem(item: NotificationItem): Promise<void> {
  try {
    await markRead(item)
    data.value = data.value ? { ...data.value } : null
    if (item.target_url) await router.push(safeRedirect(item.target_url))
  } catch (caught) {
    toast.error(caught)
  }
}

async function markAll(): Promise<void> {
  try {
    await apiRequest('/api/v1/notifications/mark-all-read', 'post')
    await Promise.all([run(), store.refreshUnread()])
  } catch (caught) {
    toast.error(caught)
  }
}

async function remove(item: NotificationItem): Promise<void> {
  try {
    await apiRequest('/api/v1/notifications/{id}', 'delete', { path: { id: item.id } })
    await Promise.all([run(), store.refreshUnread()])
  } catch (caught) {
    toast.error(caught)
  }
}

onMounted(run)
</script>

<template>
  <header class="mb-6 flex flex-wrap items-end justify-between gap-4">
    <div class="min-w-0 flex-1 basis-80">
      <h1 class="flex flex-wrap items-center gap-3 text-3xl font-bold">Thông báo <span class="chip py-1">{{ store.unreadCount }} chưa đọc</span></h1>
      <p class="mt-1 text-ink-2">Cập nhật bài tập, nhắc nhở lịch thi, tiến độ học tập và gợi ý cá nhân hóa từ trợ lý AI EduSense.</p>
    </div>
    <button type="button" class="btn btn-soft min-h-11" :disabled="!store.unreadCount" @click="markAll">
      <AppIcon name="done_all" :size="18" />
      Đánh dấu tất cả đã đọc
    </button>
  </header>

  <div class="mb-6 flex flex-wrap gap-2" role="group" aria-label="Lọc theo loại thông báo">
    <button type="button" class="btn" :class="!category ? 'btn-primary !shadow-none' : 'btn-muted'" :aria-pressed="!category" @click="category = ''">
      Tất cả
      <span class="rounded-full px-2 text-xs" :class="!category ? 'bg-card/25' : 'bg-line'">{{ store.unreadCount }}</span>
    </button>
    <button v-for="tab in tabs" :key="tab.value" type="button" class="btn" :class="category === tab.value ? 'btn-primary !shadow-none' : 'btn-muted'" :aria-pressed="category === tab.value" @click="category = tab.value">
      {{ tab.label }}
      <span class="rounded-full px-2 text-xs" :class="category === tab.value ? 'bg-card/25' : 'bg-line'">{{ tab.unread }}</span>
    </button>
  </div>

  <AsyncState :loading="loading" :error="error" :empty="!items.length" empty-icon="notifications" empty-title="Chưa có thông báo" empty-hint="Nhắc nhở bài tập và lịch thi sẽ xuất hiện tại đây." :rows="5" @retry="run">
    <section class="overflow-hidden rounded-card bg-card shadow-card">
      <template v-for="(group, groupIndex) in groups" :key="group.title">
        <h2 class="flex items-center justify-between px-6 py-3 text-xs font-semibold tracking-wide text-ink-2 uppercase">
          <span class="flex items-center gap-2"><span class="size-1.5 rounded-full" :class="groupIndex === 0 ? 'bg-primary' : 'bg-ink-3'" />{{ group.title }}</span>
          <span class="font-normal normal-case">{{ group.items.length }} thông báo</span>
        </h2>
        <ul>
          <li v-for="item in group.items" :key="item.id" class="group flex items-start gap-4 border-t border-line px-6 py-4" :class="item.is_read ? '' : 'bg-primary-soft/40'">
            <span class="mt-5 size-2 shrink-0 rounded-full" :class="item.is_read ? 'bg-transparent' : 'bg-primary'" aria-hidden="true" />
            <span class="flex size-11 shrink-0 items-center justify-center rounded-full" :class="item.is_read ? 'bg-muted-strong text-ink-2' : 'bg-card text-primary shadow-card'"><AppIcon :name="CATEGORY_ICONS[item.category] ?? 'notifications'" /></span>
            <button type="button" class="min-w-0 flex-1 cursor-pointer text-left" @click="openItem(item)">
              <span class="chip uppercase" :class="item.is_read ? 'chip-muted' : ''">{{ NOTIFICATION_CATEGORY_LABELS[item.category] ?? item.category }}</span>
              <span class="mt-1 block font-medium">{{ item.title }}</span>
              <span class="block text-sm text-ink-2">{{ item.content }}</span>
              <span class="mt-1 flex items-center gap-1 text-xs text-ink-2"><AppIcon name="schedule" :size="14" />{{ formatRelative(item.created_at) }}<template v-if="!item.is_read"><span class="sr-only">, chưa đọc</span></template></span>
            </button>
            <div class="flex items-center">
              <button type="button" class="btn-icon" :aria-label="`Xóa thông báo ${item.title}`" @click="remove(item)"><AppIcon name="delete" :size="18" /></button>
              <AppIcon v-if="item.target_url" name="chevron_right" class="text-ink-3" />
            </div>
          </li>
        </ul>
      </template>
    </section>
  </AsyncState>

  <div class="mt-10 grid gap-8 lg:grid-cols-[2fr_1fr]">
    <section class="flex flex-wrap items-center gap-5 rounded-card bg-primary-soft p-6" aria-labelledby="plan-link-title">
      <span class="flex size-12 items-center justify-center rounded-field bg-primary text-on-primary"><AppIcon name="query_stats" /></span>
      <div class="min-w-0 flex-1 basis-56">
        <h2 id="plan-link-title" class="font-semibold">Theo dõi tiến độ học tập</h2>
        <p class="text-sm text-ink-2">Xem hạn nộp, tiến độ từng môn và lịch hôm nay để không bỏ lỡ các nhắc nhở quan trọng.</p>
      </div>
      <RouterLink to="/dashboard" class="btn bg-card text-primary-strong">Xem thống kê</RouterLink>
    </section>
    <section class="card" aria-labelledby="channel-title">
      <div class="flex items-start justify-between">
        <span class="flex size-11 items-center justify-center rounded-full bg-muted-strong"><AppIcon name="tune" /></span>
        <AppIcon name="forward_to_inbox" class="text-ink-2" />
      </div>
      <h2 id="channel-title" class="mt-4 font-semibold">Kênh nhận thông báo</h2>
      <p class="mt-1 text-sm text-ink-2">Đang gửi trong ứng dụng và qua email tài khoản.</p>
      <RouterLink to="/settings/notifications" class="mt-3 inline-flex items-center gap-1 text-sm font-medium text-primary-strong hover:underline">Tùy chỉnh thông báo <AppIcon name="arrow_forward" :size="18" /></RouterLink>
    </section>
  </div>
</template>
