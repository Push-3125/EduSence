<script setup lang="ts">
import { computed, onMounted, ref, watch } from 'vue'

import { apiRequest } from '@/api/client'
import AppIcon from '@/components/common/AppIcon.vue'
import AsyncState from '@/components/common/AsyncState.vue'
import PageHeader from '@/components/common/PageHeader.vue'
import ProgressBar from '@/components/common/ProgressBar.vue'
import { useAsync } from '@/composables/useAsync'
import AdminQuotasAndLogs from '@/features/admin/components/AdminQuotasAndLogs.vue'
import { downloadCsv } from '@/utils/csv'
import { formatBytes, formatNumber } from '@/utils/format'

const RANGES = [
  { days: 7, label: '7 ngày qua' },
  { days: 30, label: '30 ngày qua' },
  { days: 120, label: 'Học kỳ này' },
]

const days = ref(7)

const { data, loading, error, run } = useAsync(async () => {
  const [overview, storage, analytics, topUsers, topStorage, jobs] = await Promise.all([
    apiRequest('/api/v1/admin/system/overview', 'get'),
    apiRequest('/api/v1/admin/system/storage', 'get'),
    apiRequest('/api/v1/admin/ai/analytics', 'get', { query: { days: days.value } }),
    apiRequest('/api/v1/admin/ai/top-users', 'get', { query: { limit: 5, days: days.value } }),
    apiRequest('/api/v1/admin/system/storage/top-users', 'get', { query: { limit: 5 } }),
    apiRequest('/api/v1/admin/system/jobs', 'get', { query: { days: days.value } }),
  ])
  return {
    overview: overview.data,
    storage: storage.data,
    analytics: analytics.data,
    topUsers: topUsers.data,
    topStorage: topStorage.data,
    jobs: jobs.data,
  }
})

watch(days, () => void run())

const featureBars = computed(() => {
  const list = [...(data.value?.analytics.by_feature ?? [])].sort((a, b) => b.total_requests - a.total_requests)
  const max = Math.max(1, ...list.map((item) => item.total_requests))
  const total = list.reduce((sum, item) => sum + item.total_requests, 0)
  return list.map((item) => ({
    ...item,
    height: Math.max(6, (item.total_requests / max) * 100),
    share: total ? Math.round((item.total_requests / total) * 100) : 0,
  }))
})
const peakFeature = computed(() => featureBars.value[0])
const embeddedPercent = computed(() => {
  const storage = data.value?.storage
  return storage?.total_chunks ? (storage.embedded_chunks / storage.total_chunks) * 100 : 0
})

function storageOf(userId: string) {
  return data.value?.topStorage.find((user) => user.user_id === userId)
}

function exportReport(): void {
  if (!data.value) return
  const { overview, analytics } = data.value
  downloadCsv(`bao-cao-he-thong-${days.value}-ngay.csv`, [
    ['Chỉ số', 'Giá trị'],
    ['Tổng người dùng', overview.total_users],
    ['Người dùng hoạt động', overview.active_users],
    ['Tài liệu', overview.total_documents],
    ['Dung lượng (bytes)', overview.total_bytes],
    ['Yêu cầu AI trong kỳ', analytics.total_requests],
    ['Tổng token trong kỳ', analytics.total_tokens],
    ['Chi phí ước tính', analytics.estimated_cost],
  ])
}

onMounted(run)
</script>

<template>
  <PageHeader
    eyebrow="Giám sát & điều phối hạ tầng"
    title="Thống kê & hạn mức AI"
    description="Tổng quan tài nguyên hệ thống, mức độ tiêu thụ AI và điều chỉnh hạn mức sinh viên"
  >
    <template #actions>
      <button type="button" class="btn btn-soft btn-sm" :disabled="!data" @click="exportReport">
        <AppIcon name="download" :size="16" />Xuất báo cáo
      </button>
    </template>
  </PageHeader>

  <AsyncState :loading="loading" :error="error" :rows="5" @retry="run">
    <template v-if="data">
      <div class="grid gap-5 md:grid-cols-3">
        <section class="card flex flex-col">
          <div class="flex items-start justify-between gap-2">
            <span class="flex size-11 items-center justify-center rounded-2xl bg-primary-soft text-primary">
              <AppIcon name="folder_open" :size="24" />
            </span>
            <span class="chip py-1 tabular-nums">
              {{ formatNumber(data.storage.embedded_chunks) }}/{{ formatNumber(data.storage.total_chunks) }} đoạn
            </span>
          </div>
          <h2 class="mt-4 text-xs font-extrabold tracking-wide text-ink-2 uppercase">Tài liệu đã tải lên</h2>
          <p class="mt-1 text-3xl font-extrabold text-ink tabular-nums">
            {{ formatNumber(data.overview.total_documents) }}
            <span class="text-xs font-semibold text-ink-2">giáo trình & slide</span>
          </p>
          <div class="mt-auto pt-3"><ProgressBar :value="embeddedPercent" label="Đoạn văn đã nhúng" /></div>
        </section>

        <section class="card flex flex-col">
          <div class="flex items-start justify-between gap-2">
            <span class="flex size-11 items-center justify-center rounded-2xl bg-primary-soft text-primary">
              <AppIcon name="cloud_done" :size="24" />
            </span>
            <span class="chip chip-muted py-1 tabular-nums">TB {{ formatBytes(data.storage.average_bytes) }}/tệp</span>
          </div>
          <h2 class="mt-4 text-xs font-extrabold tracking-wide text-ink-2 uppercase">Dung lượng lưu trữ đã dùng</h2>
          <p class="mt-1 text-3xl font-extrabold text-ink tabular-nums">{{ formatBytes(data.storage.total_bytes) }}</p>
          <p class="mt-auto pt-3 text-xs font-semibold text-ink-2 tabular-nums">
            {{ formatNumber(data.overview.total_documents) }} tệp đang lưu trữ
          </p>
        </section>

        <section class="card flex flex-col">
          <div class="flex items-start justify-between gap-2">
            <span class="flex size-11 items-center justify-center rounded-2xl bg-primary-soft text-primary">
              <AppIcon name="smart_toy" :size="24" />
            </span>
            <span class="chip chip-muted py-1 tabular-nums">
              <AppIcon name="speed" :size="13" />Phản hồi TB: {{ Math.round(data.analytics.average_latency_ms) }} ms
            </span>
          </div>
          <h2 class="mt-4 text-xs font-extrabold tracking-wide text-ink-2 uppercase">Tổng yêu cầu AI đã xử lý</h2>
          <p class="mt-1 text-3xl font-extrabold text-primary tabular-nums">{{ formatNumber(data.overview.total_ai_requests) }}</p>
          <p class="mt-auto flex gap-1.5 pt-3 text-xs font-semibold text-ink-2 tabular-nums">
            <AppIcon name="query_stats" :size="15" class="text-primary" />
            {{ formatNumber(data.analytics.total_requests) }} yêu cầu trong khoảng đang xem
          </p>
        </section>
      </div>

      <section class="card mt-6" aria-labelledby="ai-usage">
        <div class="flex flex-wrap items-start justify-between gap-3">
          <div>
            <h2 id="ai-usage" class="text-lg font-extrabold text-ink">Yêu cầu AI theo tính năng</h2>
            <p class="text-xs font-semibold text-ink-2 tabular-nums">
              {{ formatNumber(data.analytics.total_tokens) }} token • chi phí ước tính ${{ data.analytics.estimated_cost.toFixed(2) }}
            </p>
          </div>
          <div class="segmented" role="group" aria-label="Khoảng thời gian">
            <button v-for="range in RANGES" :key="range.days" type="button" :aria-pressed="days === range.days" @click="days = range.days">
              {{ range.label }}
            </button>
          </div>
        </div>
        <p v-if="peakFeature" class="mt-4 flex w-fit flex-wrap items-center gap-2 rounded-full border-2 border-primary/25 bg-primary-soft px-4 py-1.5 text-xs font-semibold text-ink-2">
          <AppIcon name="bolt" :size="16" class="text-primary" />
          Nhiều nhất: <strong class="font-extrabold text-primary tabular-nums">{{ formatNumber(peakFeature.total_requests) }} yêu cầu</strong> ở tính năng {{ peakFeature.feature }}.
        </p>
        <p v-if="!featureBars.length" class="py-6 text-center text-sm font-semibold text-ink-2">Chưa có dữ liệu trong khoảng này.</p>
        <template v-else>
          <div class="mt-6 flex h-44 items-end gap-4 border-b border-line" role="img" :aria-label="`Biểu đồ yêu cầu AI theo ${featureBars.length} tính năng`">
            <div v-for="(bar, index) in featureBars" :key="bar.feature" class="mx-auto flex h-full max-w-20 flex-1 flex-col items-center justify-end">
              <span v-if="index === 0" class="chip mb-2 bg-primary-strong text-card tabular-nums">
                <AppIcon name="star" :size="12" />{{ formatNumber(bar.total_requests) }}
              </span>
              <span class="w-full rounded-t-xl" :class="index === 0 ? 'bg-primary' : 'bg-primary-tint'" :style="{ height: `${bar.height}%` }" />
            </div>
          </div>
          <div class="mt-2 flex gap-4 text-center text-xs font-semibold text-ink-2">
            <span v-for="(bar, index) in featureBars" :key="bar.feature" class="mx-auto max-w-20 flex-1 break-words" :class="index === 0 ? 'font-extrabold text-primary' : ''">
              {{ bar.feature }}
            </span>
          </div>
          <p class="mt-3 flex flex-wrap gap-x-4 gap-y-1 border-t border-line pt-3 text-xs font-semibold text-ink-2 tabular-nums">
            <span v-for="(bar, index) in featureBars" :key="bar.feature" class="flex items-center gap-1.5">
              <span class="size-2.5 rounded-full" :class="index === 0 ? 'bg-primary' : 'bg-primary-tint'" />{{ bar.feature }} ({{ bar.share }}%)
            </span>
          </p>
        </template>
      </section>

      <section class="card mt-6" aria-labelledby="top-ai">
        <div class="mb-3 flex items-start justify-between gap-3">
          <div>
            <h2 id="top-ai" class="text-lg font-semibold">Top người dùng sử dụng AI nhiều nhất</h2>
            <p class="text-xs text-ink-2">Sinh viên có tần suất sử dụng AI cao nhất trong khoảng đang xem</p>
          </div>
          <AppIcon name="military_tech" class="text-primary" />
        </div>
        <p v-if="!data.topUsers.length" class="py-6 text-center text-sm text-ink-2">Chưa có dữ liệu.</p>
        <div v-else class="overflow-x-auto">
          <table class="data-table min-w-[680px]">
            <thead>
              <tr>
                <th scope="col">Hạng</th>
                <th scope="col">Sinh viên</th>
                <th scope="col" class="text-right">Số yêu cầu AI</th>
                <th scope="col" class="text-right">Token</th>
                <th scope="col" class="text-right">Tài liệu</th>
              </tr>
            </thead>
            <tbody>
              <tr v-for="(user, index) in data.topUsers" :key="user.user_id">
                <td>
                  <span class="flex size-6 items-center justify-center rounded-full text-xs font-semibold tabular-nums" :class="index === 0 ? 'bg-primary text-on-primary' : 'bg-muted'">
                    {{ index + 1 }}
                  </span>
                </td>
                <td>
                  <p class="font-semibold">{{ user.full_name }}</p>
                  <p class="text-xs text-ink-2">{{ user.email }}</p>
                </td>
                <td class="text-right tabular-nums">
                  <span class="font-semibold text-primary">{{ formatNumber(user.total_requests) }}</span>
                  <span class="block text-xs text-ink-2">lượt</span>
                </td>
                <td class="text-right tabular-nums">{{ formatNumber(user.total_tokens) }}</td>
                <td class="text-right tabular-nums">
                  {{ storageOf(user.user_id) ? `${storageOf(user.user_id)?.document_count} tệp` : '-' }}
                </td>
              </tr>
            </tbody>
          </table>
        </div>
        <RouterLink to="/admin/users" class="mt-3 flex items-center justify-end gap-1 text-xs font-semibold text-primary hover:underline">
          Xem danh sách đầy đủ <AppIcon name="chevron_right" :size="16" />
        </RouterLink>
      </section>

      <div class="mt-6 grid items-start gap-6 lg:grid-cols-2">
        <section class="card" aria-labelledby="top-storage">
          <h2 id="top-storage" class="mb-3 text-base font-semibold">Top người dùng lưu trữ</h2>
          <p v-if="!data.topStorage.length" class="py-6 text-center text-sm text-ink-2">Chưa có dữ liệu.</p>
          <ol v-else class="divide-y divide-line">
            <li v-for="(user, index) in data.topStorage" :key="user.user_id" class="flex items-center gap-3 py-2.5 first:pt-0 last:pb-0">
              <span class="flex size-6 shrink-0 items-center justify-center rounded-full text-xs font-semibold tabular-nums" :class="index === 0 ? 'bg-primary text-on-primary' : 'bg-muted'">
                {{ index + 1 }}
              </span>
              <div class="min-w-0 flex-1">
                <p class="truncate text-sm font-semibold">{{ user.full_name }}</p>
                <p class="text-xs text-ink-2 tabular-nums">{{ user.document_count }} tệp</p>
              </div>
              <span class="text-xs font-semibold tabular-nums">{{ formatBytes(user.total_bytes) }}</span>
            </li>
          </ol>
        </section>

        <section class="card" aria-labelledby="jobs-title">
          <div class="flex flex-wrap items-center justify-between gap-3">
            <h2 id="jobs-title" class="text-base font-semibold">Tác vụ nền</h2>
            <span class="chip" :class="data.jobs.worker_status === 'healthy' ? 'chip-success' : 'chip-muted'">
              Worker: {{ data.jobs.worker_status }}
            </span>
          </div>
          <dl class="mt-4 grid grid-cols-2 gap-3 text-center sm:grid-cols-3">
            <div class="rounded-field border border-line bg-muted/50 p-3">
              <dt class="text-xs text-ink-2">Tổng</dt>
              <dd class="text-lg font-bold tabular-nums">{{ data.jobs.total_jobs }}</dd>
            </div>
            <div class="rounded-field border border-line bg-muted/50 p-3">
              <dt class="text-xs text-ink-2">Hoàn thành</dt>
              <dd class="text-lg font-bold tabular-nums">{{ data.jobs.completed_jobs }}</dd>
            </div>
            <div class="rounded-field border border-line bg-muted/50 p-3">
              <dt class="text-xs text-ink-2">Đang chạy</dt>
              <dd class="text-lg font-bold tabular-nums">{{ data.jobs.running_jobs }}</dd>
            </div>
            <div class="rounded-field border border-line bg-muted/50 p-3">
              <dt class="text-xs text-ink-2">Đang chờ</dt>
              <dd class="text-lg font-bold tabular-nums">{{ data.jobs.queued_jobs }}</dd>
            </div>
            <div class="rounded-field border border-line bg-muted/50 p-3">
              <dt class="text-xs text-ink-2">Thất bại</dt>
              <dd class="text-lg font-bold text-danger tabular-nums">{{ data.jobs.failed_jobs }}</dd>
            </div>
          </dl>
        </section>
      </div>
    </template>
  </AsyncState>

  <AdminQuotasAndLogs />
</template>
