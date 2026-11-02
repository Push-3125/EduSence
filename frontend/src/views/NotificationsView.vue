<script setup lang="ts">
import { computed, onMounted, ref, watch } from 'vue'
import { useRouter } from 'vue-router'

import { apiRequest } from '@/api/client'
import type { Schemas } from '@/api/schema'
import AppIcon from '@/components/common/AppIcon.vue'
import AsyncState from '@/components/common/AsyncState.vue'
import PageHeader from '@/components/common/PageHeader.vue'
import { useAsync } from '@/composables/useAsync'
import { useToast } from '@/composables/useToast'
import { useNotificationStore } from '@/stores/notifications'
import { daysUntil, formatRelative } from '@/utils/format'
import { NOTIFICATION_CATEGORY_LABELS } from '@/utils/labels'
import { safeRedirect } from '@/utils/navigation'

type NotificationItem = Schemas['NotificationData']

const CATEGORY_ICONS: Record<string, string> = {
  assignments: 'assignment_late',
  exams: 'event',
  progress: 'trending_down',
  study_plans: 'checklist',
  ai: 'auto_awesome',
}

const router = useRouter()
const toast = useToast()
const store = useNotificationStore()

const category = ref('')

const { data, loading, error, run } = useAsync(async () => {
  const response = await apiRequest('/api/v1/notifications', 'get', {
    query: { category: category.value || null, limit: 100 },
  })
  return response.data
})

watch(category, () => void run())

const items = computed(() => data.value?.items ?? [])
const groups = computed(() => {
  const today: NotificationItem[] = []
  const yesterday: NotificationItem[] = []
  const earlier: NotificationItem[] = []
  for (const item of items.value) {
    const age = -daysUntil(item.created_at)
    if (age <= 0) today.push(item)
    else if (age === 1) yesterday.push(item)
    else earlier.push(item)
  }
  return [
    { title: 'Hôm nay', items: today },
    { title: 'Hôm qua', items: yesterday },
    { title: 'Trước đó', items: earlier },
  ].filter((group) => group.items.length)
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
  <PageHeader title="Thông báo" description="Cập nhật bài tập, nhắc nhở lịch thi, tiến độ học tập và gợi ý cá nhân hóa từ trợ lý AI EduSense.">
    <template #actions>
      <span class="chip py-1.5">{{ store.unreadCount }} chưa đọc</span>
      <button type="button" class="btn btn-soft" :disabled="!store.unreadCount" @click="markAll">
        <AppIcon name="done_all" :size="18" />
        Đánh dấu tất cả đã đọc
      </button>
    </template>
  </PageHeader>

  <div class="mb-5 flex flex-wrap gap-2" role="group" aria-label="Lọc theo loại thông báo">
    <button type="button" class="btn !min-h-9" :class="!category ? 'btn-primary !shadow-none' : 'btn-muted'" :aria-pressed="!category" @click="category = ''">Tất cả</button>
    <button
      v-for="(label, value) in NOTIFICATION_CATEGORY_LABELS"
      :key="value"
      type="button"
      class="btn !min-h-9"
      :class="category === value ? 'btn-primary !shadow-none' : 'btn-muted'"
      :aria-pressed="category === value"
      @click="category = value"
    >
      {{ label }}
    </button>
  </div>

  <AsyncState :loading="loading" :error="error" :empty="!items.length" empty-icon="notifications" empty-title="Chưa có thông báo" empty-hint="Nhắc nhở bài tập và lịch thi sẽ xuất hiện tại đây." :rows="5" @retry="run">
    <section class="overflow-hidden rounded-card bg-card shadow-card">
      <template v-for="group in groups" :key="group.title">
        <h2 class="flex items-center justify-between px-6 py-3 text-xs font-semibold tracking-wide text-ink-2 uppercase">
          {{ group.title }}
          <span class="font-normal normal-case">{{ group.items.length }} thông báo</span>
        </h2>
        <ul>
          <li v-for="item in group.items" :key="item.id" class="flex items-start gap-3 border-t border-line px-6 py-4" :class="item.is_read ? '' : 'bg-primary-soft/40'">
            <span class="mt-5 size-2 shrink-0 rounded-full" :class="item.is_read ? 'bg-transparent' : 'bg-primary'" aria-hidden="true" />
            <span class="flex size-11 shrink-0 items-center justify-center rounded-full bg-card text-primary shadow-card"><AppIcon :name="CATEGORY_ICONS[item.category] ?? 'notifications'" /></span>
            <button type="button" class="min-w-0 flex-1 cursor-pointer text-left" @click="openItem(item)">
              <span class="chip" :class="item.is_read ? 'chip-muted' : ''">{{ NOTIFICATION_CATEGORY_LABELS[item.category] ?? item.category }}</span>
              <span class="mt-1 block font-medium">{{ item.title }}</span>
              <span class="block text-sm text-ink-2">{{ item.content }}</span>
              <span class="mt-1 flex items-center gap-1 text-xs text-ink-2"><AppIcon name="schedule" :size="14" />{{ formatRelative(item.created_at) }}<template v-if="!item.is_read"><span class="sr-only">, chưa đọc</span></template></span>
            </button>
            <button type="button" class="btn-icon" :aria-label="`Xóa thông báo ${item.title}`" @click="remove(item)"><AppIcon name="delete" :size="18" /></button>
          </li>
        </ul>
      </template>
    </section>

    <section class="card mt-6 flex flex-wrap items-center gap-4">
      <span class="flex size-11 items-center justify-center rounded-full bg-muted-strong"><AppIcon name="tune" /></span>
      <div class="min-w-0 flex-1 basis-60">
        <h2 class="font-semibold">Kênh nhận thông báo</h2>
        <p class="text-sm text-ink-2">Xem kênh đang dùng và email nhận nhắc nhở.</p>
      </div>
      <RouterLink to="/settings/notifications" class="btn btn-ghost">Tùy chỉnh thông báo <AppIcon name="arrow_forward" :size="18" /></RouterLink>
    </section>
  </AsyncState>
</template>
