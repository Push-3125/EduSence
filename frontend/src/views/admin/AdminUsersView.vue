<script setup lang="ts">
import { computed, onBeforeUnmount, onMounted, reactive, ref, watch } from 'vue'

import { apiRequest } from '@/api/client'
import type { Schemas } from '@/api/schema'
import AppIcon from '@/components/common/AppIcon.vue'
import AsyncState from '@/components/common/AsyncState.vue'
import ModalDialog from '@/components/common/ModalDialog.vue'
import PaginationBar from '@/components/common/PaginationBar.vue'
import { useAsync } from '@/composables/useAsync'
import { useToast } from '@/composables/useToast'
import { useAuthStore } from '@/stores/auth'
import { downloadCsv } from '@/utils/csv'
import { formatDate, formatDateTime, formatNumber, initials } from '@/utils/format'

type Student = Schemas['StudentListItemData']

const PAGE_SIZE = 20

const toast = useToast()
const auth = useAuthStore()

const search = ref('')
const activeFilter = ref('')
const planFilter = ref('')
const page = ref(1)

const { data, loading, error, run } = useAsync(async () => {
  const [users, overview, quotas] = await Promise.all([
    apiRequest('/api/v1/admin/users', 'get', {
      query: {
        page: page.value,
        page_size: PAGE_SIZE,
        search: search.value.trim() || null,
        is_active: activeFilter.value === '' ? null : activeFilter.value === 'true',
        plan_code: planFilter.value || null,
      },
    }),
    apiRequest('/api/v1/admin/system/overview', 'get'),
    apiRequest('/api/v1/admin/ai/quotas', 'get'),
  ])
  return { users: users.data, meta: users.meta, overview: overview.data, quotas: quotas.data }
})

const hasFilters = computed(() => Boolean(search.value.trim() || activeFilter.value || planFilter.value))
const quotaSummary = computed(() =>
  (data.value?.quotas ?? []).map((quota) => `${quota.plan_name}: ${formatNumber(quota.request_limit_per_day)} lượt/ngày`).join(' • '),
)
const rangeText = computed(() => {
  const meta = data.value?.meta
  if (!meta || !data.value?.users.length) return ''
  const start = (meta.page - 1) * PAGE_SIZE + 1
  return `Hiển thị ${start} - ${start + data.value.users.length - 1} trên tổng số ${formatNumber(meta.total_count)} người dùng`
})

let searchTimer: ReturnType<typeof setTimeout> | undefined
watch(search, () => {
  clearTimeout(searchTimer)
  searchTimer = setTimeout(() => {
    page.value = 1
    void run()
  }, 300)
})
watch([activeFilter, planFilter], () => {
  page.value = 1
  void run()
})
onBeforeUnmount(() => clearTimeout(searchTimer))

function resetFilters(): void {
  search.value = ''
  activeFilter.value = ''
  planFilter.value = ''
}

function changePage(next: number): void {
  page.value = next
  void run()
}

function exportCsv(): void {
  const rows = (data.value?.users ?? []).map((user) => [
    user.full_name,
    user.email,
    user.current_plan_code,
    user.is_active ? 'Đang hoạt động' : 'Đã khóa',
    user.major,
    formatDate(user.created_at),
  ])
  downloadCsv(`nguoi-dung-trang-${page.value}.csv`, [['Họ tên', 'Email', 'Gói', 'Trạng thái', 'Chuyên ngành', 'Ngày tạo'], ...rows])
}

const statusTarget = ref<Student | null>(null)
const statusReason = ref('')
const statusBusy = ref(false)

function askStatus(user: Student): void {
  statusTarget.value = user
  statusReason.value = ''
}

async function saveStatus(): Promise<void> {
  if (!statusTarget.value) return
  statusBusy.value = true
  try {
    await apiRequest('/api/v1/admin/users/{user_id}/status', 'patch', {
      path: { user_id: statusTarget.value.id },
      body: { is_active: !statusTarget.value.is_active, reason: statusReason.value },
    })
    toast.success('Đã cập nhật trạng thái tài khoản.')
    statusTarget.value = null
    await run()
  } catch (caught) {
    toast.error(caught)
  } finally {
    statusBusy.value = false
  }
}

const detail = ref<Schemas['StudentDetailData'] | null>(null)
const planForm = reactive({ plan_code: 'free', duration_days: '', reason: '' })
const planBusy = ref(false)

async function openDetail(user: Student): Promise<void> {
  try {
    const response = await apiRequest('/api/v1/admin/users/{user_id}', 'get', { path: { user_id: user.id } })
    detail.value = response.data
    Object.assign(planForm, { plan_code: response.data.current_plan_code, duration_days: '', reason: '' })
  } catch (caught) {
    toast.error(caught)
  }
}

async function savePlan(): Promise<void> {
  if (!detail.value) return
  planBusy.value = true
  try {
    const response = await apiRequest('/api/v1/admin/users/{user_id}/plan', 'patch', {
      path: { user_id: detail.value.id },
      body: {
        plan_code: planForm.plan_code,
        duration_days: planForm.duration_days ? Number(planForm.duration_days) : null,
        reason: planForm.reason,
      },
    })
    detail.value = response.data
    toast.success('Đã đổi gói người dùng.')
    await run()
  } catch (caught) {
    toast.error(caught)
  } finally {
    planBusy.value = false
  }
}

onMounted(run)
</script>

<template>
  <header class="mb-6 flex flex-wrap items-end justify-between gap-4">
    <div class="min-w-0 max-w-2xl">
      <p class="mb-1 text-xs font-semibold tracking-wide text-primary-strong uppercase">Quản trị hệ thống</p>
      <h1 class="text-3xl font-bold">Quản lý người dùng</h1>
      <p class="mt-1 text-ink-2">Tra cứu tài khoản sinh viên, trạng thái hoạt động và gói sử dụng.</p>
    </div>
    <div v-if="data" class="flex flex-col items-start gap-2 text-sm">
      <span class="flex items-center gap-2 rounded-full bg-card px-4 py-1.5 shadow-card"><span class="size-2 rounded-full bg-primary-strong" />Tổng tài khoản: <strong class="font-semibold">{{ formatNumber(data.overview.total_users) }}</strong></span>
      <span class="flex items-center gap-2 rounded-full bg-card px-4 py-1.5 shadow-card"><AppIcon name="bolt" :size="16" class="text-primary" />Tổng lượt hỏi AI: <strong class="font-semibold text-primary-strong">{{ formatNumber(data.overview.total_ai_requests) }}</strong></span>
    </div>
  </header>

  <section class="card mb-8" aria-label="Bộ lọc người dùng">
    <div class="relative">
      <AppIcon name="search" class="absolute top-3.5 left-5 text-ink-2" />
      <input v-model="search" class="field-input !rounded-full pl-14" type="search" placeholder="Tìm kiếm theo tên sinh viên, email hoặc chuyên ngành..." aria-label="Tìm người dùng" />
    </div>
    <div class="mt-4 flex flex-wrap items-center gap-3">
      <select v-model="planFilter" class="field-input max-w-48 !min-h-10 !rounded-full" aria-label="Lọc theo gói">
        <option value="">Tất cả gói</option>
        <option value="free">Free</option>
        <option value="pro">Pro</option>
      </select>
      <select v-model="activeFilter" class="field-input max-w-48 !min-h-10 !rounded-full" aria-label="Lọc theo trạng thái">
        <option value="">Tất cả trạng thái</option>
        <option value="true">Đang hoạt động</option>
        <option value="false">Đã khóa</option>
      </select>
      <button type="button" class="inline-flex cursor-pointer items-center gap-1 text-sm text-ink-2 hover:text-ink disabled:cursor-not-allowed disabled:opacity-50" :disabled="!hasFilters" @click="resetFilters"><AppIcon name="restart_alt" :size="18" />Đặt lại</button>
      <button type="button" class="btn btn-soft ml-auto" :disabled="!data?.users.length" @click="exportCsv"><AppIcon name="download" :size="18" />Xuất danh sách CSV</button>
    </div>
  </section>

  <AsyncState
    :loading="loading"
    :error="error"
    :empty="!data?.users.length"
    empty-icon="group"
    :empty-title="hasFilters ? 'Không tìm thấy người dùng phù hợp' : 'Chưa có người dùng'"
    :rows="6"
    @retry="run"
  >
    <section v-if="data" class="overflow-hidden rounded-card bg-card shadow-card">
      <p v-if="quotaSummary" class="flex flex-wrap items-center gap-2 bg-muted px-6 py-2 text-xs text-ink-2">
        <AppIcon name="verified_user" :size="16" class="text-primary" />
        Hạn mức chuẩn: {{ quotaSummary }}
      </p>
      <div class="overflow-x-auto">
        <table class="data-table min-w-[860px]">
          <thead>
            <tr>
              <th scope="col" class="!pl-6">Người dùng</th>
              <th scope="col">Chuyên ngành</th>
              <th scope="col">Trạng thái</th>
              <th scope="col">Ngày tạo</th>
              <th scope="col" class="!pr-6 text-right">Thao tác</th>
            </tr>
          </thead>
          <tbody>
            <tr v-for="user in data.users" :key="user.id">
              <td class="!pl-6">
                <div class="flex items-center gap-3">
                  <span class="flex size-10 shrink-0 items-center justify-center rounded-full text-sm font-semibold" :class="user.is_active ? 'bg-primary-tint text-primary-strong' : 'bg-muted-strong text-ink-2'">{{ initials(user.full_name) }}</span>
                  <div class="min-w-0">
                    <button type="button" class="flex cursor-pointer items-center gap-1 font-semibold hover:underline" @click="openDetail(user)">
                      {{ user.full_name }}
                      <AppIcon v-if="!user.is_active" name="lock" :size="16" class="text-danger" />
                      <span class="chip chip-muted uppercase">{{ user.current_plan_code }}</span>
                    </button>
                    <p class="truncate text-xs text-ink-2">{{ user.email }}</p>
                  </div>
                </div>
              </td>
              <td>{{ user.major || 'Chưa cập nhật' }}</td>
              <td>
                <span class="chip py-1" :class="user.is_active ? '' : 'chip-danger'">
                  <span class="size-1.5 rounded-full" :class="user.is_active ? 'bg-primary' : 'bg-danger'" />
                  {{ user.is_active ? 'Đang hoạt động' : 'Đã khóa' }}
                </span>
              </td>
              <td>{{ formatDate(user.created_at) }}</td>
              <td class="!pr-6 text-right">
                <button
                  type="button"
                  class="btn !min-h-9"
                  :class="user.is_active ? 'btn-muted' : 'btn-danger'"
                  :disabled="user.id === auth.user?.id"
                  :title="user.id === auth.user?.id ? 'Không thể khóa tài khoản của chính bạn' : undefined"
                  @click="askStatus(user)"
                >
                  <AppIcon :name="user.is_active ? 'lock' : 'lock_open'" :size="16" />
                  {{ user.is_active ? 'Khóa tài khoản' : 'Mở tài khoản' }}
                </button>
              </td>
            </tr>
          </tbody>
        </table>
      </div>
      <PaginationBar :page="data.meta.page" :total-pages="data.meta.total_pages" :summary="rangeText" @change="changePage" />
    </section>
  </AsyncState>

  <ModalDialog :open="Boolean(statusTarget)" :title="statusTarget?.is_active ? 'Khóa tài khoản' : 'Mở khóa tài khoản'" @close="statusTarget = null">
    <form class="space-y-4" @submit.prevent="saveStatus">
      <p class="text-sm text-ink-2">{{ statusTarget?.full_name }} ({{ statusTarget?.email }})</p>
      <div>
        <label class="field-label" for="status-reason">Lý do (được lưu vào nhật ký kiểm toán)</label>
        <textarea id="status-reason" v-model="statusReason" class="field-input" rows="3" required minlength="3" />
      </div>
      <div class="flex justify-end gap-3">
        <button type="button" class="btn btn-muted" @click="statusTarget = null">Hủy bỏ</button>
        <button type="submit" class="btn" :class="statusTarget?.is_active ? 'btn-danger' : 'btn-primary'" :disabled="statusBusy">Xác nhận</button>
      </div>
    </form>
  </ModalDialog>

  <ModalDialog :open="Boolean(detail)" :title="detail?.full_name ?? ''" @close="detail = null">
    <template v-if="detail">
      <dl class="grid gap-2 text-sm sm:grid-cols-2">
        <div><dt class="text-ink-2">Email</dt><dd class="font-medium break-all">{{ detail.email }}</dd></div>
        <div><dt class="text-ink-2">Vai trò</dt><dd class="font-medium">{{ detail.roles.join(', ') }}</dd></div>
        <div><dt class="text-ink-2">Đăng nhập gần nhất</dt><dd class="font-medium">{{ detail.last_login_at ? formatDateTime(detail.last_login_at) : 'Chưa có' }}</dd></div>
        <div><dt class="text-ink-2">Trường / Ngành</dt><dd class="font-medium">{{ detail.profile?.university || '-' }} / {{ detail.profile?.major || '-' }}</dd></div>
        <div v-if="detail.subscription"><dt class="text-ink-2">Gói hiện tại</dt><dd class="font-medium">{{ detail.subscription.plan_name }} ({{ detail.subscription.status }})</dd></div>
      </dl>
      <form class="mt-5 grid gap-3 border-t border-line pt-4 sm:grid-cols-2" @submit.prevent="savePlan">
        <h3 class="font-semibold sm:col-span-2">Đổi gói người dùng</h3>
        <div>
          <label class="field-label" for="plan-code">Gói</label>
          <select id="plan-code" v-model="planForm.plan_code" class="field-input">
            <option value="free">Free</option>
            <option value="pro">Pro</option>
          </select>
        </div>
        <div>
          <label class="field-label" for="plan-days">Số ngày hiệu lực</label>
          <input id="plan-days" v-model="planForm.duration_days" class="field-input" type="number" min="1" max="3650" />
        </div>
        <div class="sm:col-span-2">
          <label class="field-label" for="plan-reason">Lý do</label>
          <input id="plan-reason" v-model="planForm.reason" class="field-input" required />
        </div>
        <div class="flex justify-end sm:col-span-2">
          <button type="submit" class="btn btn-primary" :disabled="planBusy">Lưu gói</button>
        </div>
      </form>
    </template>
  </ModalDialog>
</template>
