<script setup lang="ts">
import { computed, onMounted, reactive, ref, watch } from 'vue'

import { apiRequest } from '@/api/client'
import type { Schemas } from '@/api/schema'
import AppIcon from '@/components/common/AppIcon.vue'
import AsyncState from '@/components/common/AsyncState.vue'
import PageHeader from '@/components/common/PageHeader.vue'
import PaginationBar from '@/components/common/PaginationBar.vue'
import ProgressBar from '@/components/common/ProgressBar.vue'
import { useAsync } from '@/composables/useAsync'
import { useToast } from '@/composables/useToast'
import { downloadCsv } from '@/utils/csv'
import { formatBytes, formatDateTime, formatNumber } from '@/utils/format'

const RANGES = [
  { days: 7, label: '7 ngày qua' },
  { days: 30, label: '30 ngày qua' },
  { days: 120, label: 'Học kỳ này' },
]

const toast = useToast()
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

const maxFeatureRequests = computed(() => Math.max(1, ...(data.value?.analytics.by_feature ?? []).map((item) => item.total_requests)))
const embeddedPercent = computed(() => {
  const storage = data.value?.storage
  return storage?.total_chunks ? (storage.embedded_chunks / storage.total_chunks) * 100 : 0
})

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

const quotas = useAsync(async () => {
  const response = await apiRequest('/api/v1/admin/ai/quotas', 'get')
  return response.data
})
const quotaList = quotas.data
const quotasLoading = quotas.loading
const quotasError = quotas.error
const quotaForms = reactive<Record<string, { request: number; token: string; warning: number; saving: boolean }>>({})

watch(quotaList, (list) => {
  for (const quota of list ?? []) {
    quotaForms[quota.plan_code] = {
      request: quota.request_limit_per_day,
      token: quota.token_limit_per_day ? String(quota.token_limit_per_day) : '',
      warning: quota.warning_threshold_percent,
      saving: false,
    }
  }
})

async function saveQuota(quota: Schemas['QuotaPolicyData']): Promise<void> {
  const form = quotaForms[quota.plan_code]
  if (!form) return
  form.saving = true
  try {
    await apiRequest('/api/v1/admin/ai/quotas/{plan_code}', 'patch', {
      path: { plan_code: quota.plan_code },
      body: {
        request_limit_per_day: Number(form.request),
        token_limit_per_day: form.token ? Number(form.token) : null,
        warning_threshold_percent: Number(form.warning),
      },
    })
    toast.success(`Đã lưu hạn mức gói ${quota.plan_name}.`)
    await quotas.run()
  } catch (caught) {
    toast.error(caught)
    form.saving = false
  }
}

const logsPage = ref(1)
const logFeature = ref('')
const logStatus = ref('')
const logs = useAsync(async () => {
  return apiRequest('/api/v1/admin/ai/logs', 'get', {
    query: {
      page: logsPage.value,
      page_size: 10,
      feature: logFeature.value || null,
      request_status: logStatus.value || null,
    },
  })
})
const logsData = logs.data
const logsLoading = logs.loading
const logsError = logs.error

watch([logFeature, logStatus], () => {
  logsPage.value = 1
  void logs.run()
})

onMounted(() => {
  void run()
  void quotas.run()
  void logs.run()
})
</script>

<template>
  <PageHeader eyebrow="Giám sát & điều phối hạ tầng" title="Thống kê & hạn mức AI" description="Tổng quan tài nguyên hệ thống, mức độ tiêu thụ AI và điều chỉnh hạn mức.">
    <template #actions>
      <button type="button" class="btn btn-soft" :disabled="!data" @click="exportReport"><AppIcon name="download" :size="18" />Xuất báo cáo</button>
    </template>
  </PageHeader>

  <AsyncState :loading="loading" :error="error" :rows="5" @retry="run">
    <template v-if="data">
      <div class="grid gap-4 md:grid-cols-3">
        <section class="card">
          <AppIcon name="folder_open" :size="32" class="text-primary" />
          <h2 class="mt-4 text-xs font-medium tracking-wide text-ink-2 uppercase">Tài liệu đã tải lên</h2>
          <p class="mt-1 text-4xl font-bold">{{ formatNumber(data.overview.total_documents) }}</p>
          <p class="mt-2 mb-2 text-xs text-ink-2">{{ formatNumber(data.storage.embedded_chunks) }}/{{ formatNumber(data.storage.total_chunks) }} đoạn đã nhúng</p>
          <ProgressBar :value="embeddedPercent" label="Đoạn văn đã nhúng" />
        </section>
        <section class="card">
          <AppIcon name="cloud_done" :size="32" class="text-primary" />
          <h2 class="mt-4 text-xs font-medium tracking-wide text-ink-2 uppercase">Dung lượng lưu trữ đã dùng</h2>
          <p class="mt-1 text-4xl font-bold">{{ formatBytes(data.storage.total_bytes) }}</p>
          <p class="mt-2 text-xs text-ink-2">Trung bình {{ formatBytes(data.storage.average_bytes) }}/tệp</p>
        </section>
        <section class="card">
          <AppIcon name="smart_toy" :size="32" class="text-primary" />
          <h2 class="mt-4 text-xs font-medium tracking-wide text-ink-2 uppercase">Tổng yêu cầu AI đã xử lý</h2>
          <p class="mt-1 text-4xl font-bold">{{ formatNumber(data.overview.total_ai_requests) }}</p>
          <p class="mt-2 text-xs text-ink-2">Phản hồi TB: {{ Math.round(data.analytics.average_latency_ms) }} ms</p>
        </section>
      </div>

      <section class="card mt-6" aria-labelledby="ai-usage">
        <div class="flex flex-wrap items-start justify-between gap-3">
          <div>
            <h2 id="ai-usage" class="text-xl font-semibold">Yêu cầu AI theo tính năng</h2>
            <p class="text-sm text-ink-2">{{ formatNumber(data.analytics.total_requests) }} yêu cầu · {{ formatNumber(data.analytics.total_tokens) }} token · chi phí ước tính ${{ data.analytics.estimated_cost.toFixed(2) }}</p>
          </div>
          <div class="segmented" role="group" aria-label="Khoảng thời gian">
            <button v-for="range in RANGES" :key="range.days" type="button" :aria-pressed="days === range.days" @click="days = range.days">{{ range.label }}</button>
          </div>
        </div>
        <p v-if="!data.analytics.by_feature.length" class="py-8 text-center text-sm text-ink-2">Chưa có dữ liệu trong khoảng này.</p>
        <ul v-else class="mt-5 space-y-3">
          <li v-for="feature in data.analytics.by_feature" :key="feature.feature">
            <div class="mb-1 flex justify-between text-sm"><span class="font-medium">{{ feature.feature }}</span><span class="text-ink-2">{{ formatNumber(feature.total_requests) }} yêu cầu</span></div>
            <ProgressBar :value="(feature.total_requests / maxFeatureRequests) * 100" :label="feature.feature" />
          </li>
        </ul>
      </section>

      <div class="mt-6 grid gap-6 lg:grid-cols-2">
        <section class="card" aria-labelledby="top-ai">
          <h2 id="top-ai" class="mb-4 text-xl font-semibold">Top người dùng sử dụng AI</h2>
          <p v-if="!data.topUsers.length" class="py-6 text-center text-sm text-ink-2">Chưa có dữ liệu.</p>
          <ol v-else>
            <li v-for="(user, index) in data.topUsers" :key="user.user_id" class="flex items-center gap-3 border-b border-line py-3 last:border-0">
              <span class="flex size-7 shrink-0 items-center justify-center rounded-full text-xs font-semibold" :class="index === 0 ? 'bg-primary text-on-primary' : 'bg-muted'">{{ index + 1 }}</span>
              <div class="min-w-0 flex-1"><p class="truncate text-sm font-semibold">{{ user.full_name }}</p><p class="truncate text-xs text-ink-2">{{ user.email }}</p></div>
              <span class="text-sm font-semibold text-primary-strong">{{ formatNumber(user.total_requests) }} lượt</span>
            </li>
          </ol>
        </section>
        <section class="card" aria-labelledby="top-storage">
          <h2 id="top-storage" class="mb-4 text-xl font-semibold">Top người dùng lưu trữ</h2>
          <p v-if="!data.topStorage.length" class="py-6 text-center text-sm text-ink-2">Chưa có dữ liệu.</p>
          <ol v-else>
            <li v-for="(user, index) in data.topStorage" :key="user.user_id" class="flex items-center gap-3 border-b border-line py-3 last:border-0">
              <span class="flex size-7 shrink-0 items-center justify-center rounded-full text-xs font-semibold" :class="index === 0 ? 'bg-primary text-on-primary' : 'bg-muted'">{{ index + 1 }}</span>
              <div class="min-w-0 flex-1"><p class="truncate text-sm font-semibold">{{ user.full_name }}</p><p class="text-xs text-ink-2">{{ user.document_count }} tệp</p></div>
              <span class="text-sm font-semibold">{{ formatBytes(user.total_bytes) }}</span>
            </li>
          </ol>
        </section>
      </div>

      <section class="card mt-6" aria-labelledby="jobs-title">
        <div class="flex flex-wrap items-center justify-between gap-3">
          <h2 id="jobs-title" class="text-xl font-semibold">Tác vụ nền</h2>
          <span class="chip" :class="data.jobs.worker_status === 'healthy' ? 'chip-success' : 'chip-muted'">Worker: {{ data.jobs.worker_status }}</span>
        </div>
        <dl class="mt-4 grid grid-cols-2 gap-3 text-center md:grid-cols-5">
          <div class="rounded-field bg-muted p-3"><dt class="text-xs text-ink-2">Tổng</dt><dd class="text-xl font-bold">{{ data.jobs.total_jobs }}</dd></div>
          <div class="rounded-field bg-muted p-3"><dt class="text-xs text-ink-2">Hoàn thành</dt><dd class="text-xl font-bold">{{ data.jobs.completed_jobs }}</dd></div>
          <div class="rounded-field bg-muted p-3"><dt class="text-xs text-ink-2">Đang chạy</dt><dd class="text-xl font-bold">{{ data.jobs.running_jobs }}</dd></div>
          <div class="rounded-field bg-muted p-3"><dt class="text-xs text-ink-2">Đang chờ</dt><dd class="text-xl font-bold">{{ data.jobs.queued_jobs }}</dd></div>
          <div class="rounded-field bg-muted p-3"><dt class="text-xs text-ink-2">Thất bại</dt><dd class="text-xl font-bold text-danger">{{ data.jobs.failed_jobs }}</dd></div>
        </dl>
      </section>
    </template>
  </AsyncState>

  <section class="card mt-6" aria-labelledby="quota-title">
    <h2 id="quota-title" class="flex items-center gap-2 text-xl font-semibold"><AppIcon name="admin_panel_settings" class="text-primary" />Điều chỉnh hạn mức AI</h2>
    <p class="mb-4 text-sm text-ink-2">Cấu hình hạn mức theo từng gói. Thay đổi áp dụng cho toàn bộ sinh viên của gói.</p>
    <AsyncState :loading="quotasLoading" :error="quotasError" :empty="!quotaList?.length" empty-title="Chưa có chính sách hạn mức" :rows="2" @retry="quotas.run">
      <div class="space-y-4">
        <form v-for="quota in quotaList" :key="quota.id" class="grid items-end gap-3 rounded-field bg-muted p-4 md:grid-cols-[120px_1fr_1fr_1fr_auto]" @submit.prevent="saveQuota(quota)">
          <p class="font-semibold">{{ quota.plan_name }}</p>
          <template v-if="quotaForms[quota.plan_code]">
            <div>
              <label class="field-label !text-xs" :for="`quota-request-${quota.id}`">Câu hỏi / ngày</label>
              <input :id="`quota-request-${quota.id}`" v-model="quotaForms[quota.plan_code]!.request" class="field-input !bg-card" type="number" min="0" required />
            </div>
            <div>
              <label class="field-label !text-xs" :for="`quota-token-${quota.id}`">Token / ngày</label>
              <input :id="`quota-token-${quota.id}`" v-model="quotaForms[quota.plan_code]!.token" class="field-input !bg-card" type="number" min="0" placeholder="Không giới hạn" />
            </div>
            <div>
              <label class="field-label !text-xs" :for="`quota-warning-${quota.id}`">Ngưỡng cảnh báo (%)</label>
              <input :id="`quota-warning-${quota.id}`" v-model="quotaForms[quota.plan_code]!.warning" class="field-input !bg-card" type="number" min="1" max="100" required />
            </div>
            <button type="submit" class="btn btn-primary min-h-12" :disabled="quotaForms[quota.plan_code]!.saving"><AppIcon name="save" :size="18" />Lưu</button>
          </template>
        </form>
      </div>
    </AsyncState>
  </section>

  <section class="card mt-6" aria-labelledby="logs-title">
    <div class="mb-4 flex flex-wrap items-center justify-between gap-3">
      <h2 id="logs-title" class="text-xl font-semibold">Nhật ký yêu cầu AI</h2>
      <div class="flex flex-wrap gap-2">
        <input v-model.lazy="logFeature" class="field-input max-w-44 !min-h-10" placeholder="Tính năng" aria-label="Lọc theo tính năng" />
        <select v-model="logStatus" class="field-input max-w-44 !min-h-10" aria-label="Lọc theo trạng thái">
          <option value="">Mọi trạng thái</option>
          <option value="success">success</option>
          <option value="failed">failed</option>
          <option value="timeout">timeout</option>
          <option value="rejected">rejected</option>
        </select>
      </div>
    </div>
    <AsyncState :loading="logsLoading" :error="logsError" :empty="!logsData?.data.length" empty-icon="receipt_long" empty-title="Chưa có nhật ký" @retry="logs.run">
      <template v-if="logsData">
        <div class="overflow-x-auto">
          <table class="data-table min-w-[700px]">
            <thead>
              <tr><th scope="col">Thời gian</th><th scope="col">Tính năng</th><th scope="col">Model</th><th scope="col">Token</th><th scope="col">Độ trễ</th><th scope="col">Trạng thái</th></tr>
            </thead>
            <tbody>
              <tr v-for="log in logsData.data" :key="log.id">
                <td>{{ formatDateTime(log.created_at) }}</td>
                <td>{{ log.feature }}</td>
                <td>{{ log.model_name }}</td>
                <td>{{ formatNumber(log.total_tokens) }}</td>
                <td>{{ log.latency_ms ?? '-' }} ms</td>
                <td><span class="chip" :class="log.request_status === 'success' ? 'chip-success' : 'chip-danger'">{{ log.request_status }}</span></td>
              </tr>
            </tbody>
          </table>
        </div>
        <PaginationBar :page="logsData.meta.page" :total-pages="logsData.meta.total_pages" :summary="`${formatNumber(logsData.meta.total_count)} bản ghi`" @change="logsPage = $event; logs.run()" />
      </template>
    </AsyncState>
  </section>
</template>
