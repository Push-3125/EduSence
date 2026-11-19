<script setup lang="ts">
import { computed, onMounted, reactive, ref, watch } from 'vue'
import { apiRequest } from '@/api/client'
import type { Schemas } from '@/api/schema'
import AppIcon from '@/components/common/AppIcon.vue'
import AsyncState from '@/components/common/AsyncState.vue'
import PaginationBar from '@/components/common/PaginationBar.vue'
import { useAsync } from '@/composables/useAsync'
import { useToast } from '@/composables/useToast'
import { formatDateTime, formatNumber } from '@/utils/format'

const toast = useToast()

const quotas = useAsync(async () => {
  const response = await apiRequest('/api/v1/admin/ai/quotas', 'get')
  return response.data
})
const quotaList = computed(() => quotas.data.value ?? [])
const quotaForms = reactive<Record<string, { request: number; token: string; warning: number; saving: boolean }>>({})

watch(quotaList, (list) => {
  for (const quota of list) {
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

watch([logFeature, logStatus], () => {
  logsPage.value = 1
  void logs.run()
})

onMounted(() => {
  void quotas.run()
  void logs.run()
})
</script>

<template>
  <section class="card mt-6" aria-labelledby="quota-title">
    <h2 id="quota-title" class="flex items-center gap-2 text-lg font-semibold">
      <AppIcon name="admin_panel_settings" class="text-primary" />Điều chỉnh hạn mức AI
    </h2>
    <p class="mb-4 text-xs text-ink-2">
      Cấu hình phân bổ hạn ngạch theo từng gói. Thay đổi áp dụng cho toàn bộ sinh viên của gói.
    </p>
    <AsyncState
      :loading="quotas.loading.value"
      :error="quotas.error.value"
      :empty="!quotaList.length"
      empty-title="Chưa có chính sách hạn mức"
      :rows="2"
      @retry="quotas.run"
    >
      <div class="space-y-5">
        <form
          v-for="quota in quotaList"
          :key="quota.id"
          class="border-b border-line pb-5 last:border-0 last:pb-0"
          @submit.prevent="saveQuota(quota)"
        >
          <p class="mb-3 text-sm font-semibold">Gói {{ quota.plan_name }}</p>
          <div v-if="quotaForms[quota.plan_code]" class="grid gap-4 md:grid-cols-3">
            <div>
              <label class="field-label" :for="`quota-request-${quota.id}`">Hạn mức câu hỏi Trợ lý AI</label>
              <div class="relative">
                <input
                  :id="`quota-request-${quota.id}`"
                  v-model="quotaForms[quota.plan_code]!.request"
                  class="field-input pr-24 tabular-nums"
                  type="number"
                  min="0"
                  required
                />
                <span class="absolute top-3 right-3.5 text-xs text-ink-2">câu / ngày</span>
              </div>
            </div>
            <div>
              <label class="field-label" :for="`quota-token-${quota.id}`">Hạn mức token</label>
              <div class="relative">
                <input
                  :id="`quota-token-${quota.id}`"
                  v-model="quotaForms[quota.plan_code]!.token"
                  class="field-input pr-24 tabular-nums"
                  type="number"
                  min="0"
                  placeholder="Không giới hạn"
                />
                <span class="absolute top-3 right-3.5 text-xs text-ink-2">token / ngày</span>
              </div>
            </div>
            <div>
              <label class="field-label" :for="`quota-warning-${quota.id}`">Ngưỡng cảnh báo</label>
              <div class="relative">
                <input
                  :id="`quota-warning-${quota.id}`"
                  v-model="quotaForms[quota.plan_code]!.warning"
                  class="field-input pr-10 tabular-nums"
                  type="number"
                  min="1"
                  max="100"
                  required
                />
                <span class="absolute top-3 right-3.5 text-xs text-ink-2">%</span>
              </div>
            </div>
          </div>
          <div class="mt-3.5 flex justify-end">
            <button type="submit" class="btn btn-primary btn-sm" :disabled="quotaForms[quota.plan_code]?.saving">
              <AppIcon name="save" :size="16" />Lưu cấu hình hạn mức
            </button>
          </div>
        </form>
      </div>
    </AsyncState>
  </section>

  <section class="card mt-6 p-0 overflow-hidden" aria-labelledby="logs-title">
    <div class="flex flex-wrap items-center justify-between gap-3 border-b border-line p-5">
      <h2 id="logs-title" class="text-base font-semibold">Nhật ký yêu cầu AI</h2>
      <div class="flex flex-wrap gap-2">
        <input v-model.lazy="logFeature" class="field-input w-40" placeholder="Tính năng" aria-label="Lọc theo tính năng" />
        <select v-model="logStatus" class="field-input w-40" aria-label="Lọc theo trạng thái">
          <option value="">Mọi trạng thái</option>
          <option value="success">success</option>
          <option value="failed">failed</option>
          <option value="timeout">timeout</option>
          <option value="rejected">rejected</option>
        </select>
      </div>
    </div>
    <AsyncState
      :loading="logs.loading.value"
      :error="logs.error.value"
      :empty="!logsData?.data.length"
      empty-icon="receipt_long"
      empty-title="Chưa có nhật ký"
      @retry="logs.run"
    >
      <template v-if="logsData">
        <div class="overflow-x-auto">
          <table class="data-table min-w-[700px]">
            <thead>
              <tr>
                <th scope="col">Thời gian</th>
                <th scope="col">Tính năng</th>
                <th scope="col">Model</th>
                <th scope="col">Token</th>
                <th scope="col">Độ trễ</th>
                <th scope="col">Trạng thái</th>
              </tr>
            </thead>
            <tbody>
              <tr v-for="log in logsData.data" :key="log.id">
                <td class="tabular-nums">{{ formatDateTime(log.created_at) }}</td>
                <td>{{ log.feature }}</td>
                <td>{{ log.model_name }}</td>
                <td class="tabular-nums">{{ formatNumber(log.total_tokens) }}</td>
                <td class="tabular-nums">{{ log.latency_ms ?? '-' }} ms</td>
                <td>
                  <span class="chip" :class="log.request_status === 'success' ? 'chip-success' : 'chip-danger'">
                    {{ log.request_status }}
                  </span>
                </td>
              </tr>
            </tbody>
          </table>
        </div>
        <PaginationBar
          :page="logsData.meta.page"
          :total-pages="logsData.meta.total_pages"
          :summary="`${formatNumber(logsData.meta.total_count)} bản ghi`"
          @change="logsPage = $event; logs.run()"
        />
      </template>
    </AsyncState>
  </section>
</template>
