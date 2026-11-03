<script setup lang="ts">
import { computed, onBeforeUnmount, onMounted, ref, watch } from 'vue'

import { apiRequest } from '@/api/client'
import type { Schemas } from '@/api/schema'
import AppIcon from '@/components/common/AppIcon.vue'
import AsyncState from '@/components/common/AsyncState.vue'
import PageHeader from '@/components/common/PageHeader.vue'
import PaginationBar from '@/components/common/PaginationBar.vue'
import { useAsync } from '@/composables/useAsync'
import { useToast } from '@/composables/useToast'
import AdminUserModals from '@/features/admin/components/AdminUserModals.vue'
import { useAuthStore } from '@/stores/auth'
import { downloadCsv } from '@/utils/csv'
import { formatDate, formatNumber, initials } from '@/utils/format'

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
const statusBusy = ref(false)

async function saveStatus(reason: string): Promise<void> {
  if (!statusTarget.value) return
  statusBusy.value = true
  try {
    await apiRequest('/api/v1/admin/users/{user_id}/status', 'patch', {
      path: { user_id: statusTarget.value.id },
      body: { is_active: !statusTarget.value.is_active, reason },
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
const planBusy = ref(false)

async function openDetail(user: Student): Promise<void> {
  try {
    const response = await apiRequest('/api/v1/admin/users/{user_id}', 'get', { path: { user_id: user.id } })
    detail.value = response.data
  } catch (caught) {
    toast.error(caught)
  }
}

async function savePlan(body: { plan_code: string; duration_days: number | null; reason: string }): Promise<void> {
  if (!detail.value) return
  planBusy.value = true
  try {
    const response = await apiRequest('/api/v1/admin/users/{user_id}/plan', 'patch', {
      path: { user_id: detail.value.id },
      body,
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
  <PageHeader
    eyebrow="Quản trị hệ thống"
    title="Quản lý người dùng"
    description="Tra cứu tài khoản sinh viên, trạng thái hoạt động và gói sử dụng."
  >
    <template #actions>
      <template v-if="data">
        <span class="chip py-1.5 tabular-nums">
          <span class="size-2 rounded-full bg-primary-strong" />
          Tổng tài khoản: <strong class="font-semibold">{{ formatNumber(data.overview.total_users) }}</strong>
        </span>
        <span class="chip py-1.5 tabular-nums">
          <AppIcon name="bolt" :size="15" class="text-primary" />
          Tổng lượt hỏi AI: <strong class="font-semibold">{{ formatNumber(data.overview.total_ai_requests) }}</strong>
        </span>
      </template>
    </template>
  </PageHeader>

  <section class="mb-6 space-y-3" aria-label="Bộ lọc người dùng">
    <div class="relative">
      <AppIcon name="search" class="pointer-events-none absolute top-3 left-4 text-ink-3" />
      <input
        v-model="search"
        class="field-input rounded-full pl-11"
        type="search"
        placeholder="Tìm kiếm theo tên sinh viên, email hoặc chuyên ngành..."
        aria-label="Tìm người dùng"
      />
    </div>
    <div class="mt-3.5 flex flex-wrap items-center gap-2.5">
      <select v-model="planFilter" class="field-input max-w-44 rounded-full" aria-label="Lọc theo gói">
        <option value="">Tất cả gói</option>
        <option value="free">Free</option>
        <option value="pro">Pro</option>
      </select>
      <select v-model="activeFilter" class="field-input max-w-44 rounded-full" aria-label="Lọc theo trạng thái">
        <option value="">Tất cả trạng thái</option>
        <option value="true">Đang hoạt động</option>
        <option value="false">Đã khóa</option>
      </select>
      <button
        type="button"
        class="btn btn-muted btn-sm"
        :disabled="!hasFilters"
        @click="resetFilters"
      >
        <AppIcon name="restart_alt" :size="16" />Đặt lại
      </button>
      <button type="button" class="btn btn-soft btn-sm ml-auto" :disabled="!data?.users.length" @click="exportCsv">
        <AppIcon name="download" :size="16" />Xuất danh sách CSV
      </button>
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
    <section v-if="data" class="card overflow-hidden p-0">
      <p v-if="quotaSummary" class="flex flex-wrap items-center gap-2 border-b border-line bg-muted/60 px-5 py-2.5 text-xs font-semibold text-ink-2">
        <AppIcon name="verified_user" :size="15" class="text-primary" />
        Hạn mức chuẩn: {{ quotaSummary }}
      </p>
      <div class="overflow-x-auto">
        <table class="data-table min-w-[820px]">
          <thead>
            <tr>
              <th scope="col" class="pl-5">Người dùng</th>
              <th scope="col">Chuyên ngành</th>
              <th scope="col">Trạng thái</th>
              <th scope="col">Ngày tạo</th>
              <th scope="col" class="pr-5 text-right">Thao tác</th>
            </tr>
          </thead>
          <tbody>
            <tr v-for="user in data.users" :key="user.id">
              <td class="pl-5">
                <div class="flex items-center gap-3">
                  <span
                    class="flex size-10 shrink-0 items-center justify-center rounded-full text-xs font-extrabold"
                    :class="user.is_active ? 'bg-primary-soft text-primary-strong' : 'bg-muted-strong text-ink-2'"
                  >
                    {{ initials(user.full_name) }}
                  </span>
                  <div class="min-w-0">
                    <button type="button" class="flex cursor-pointer items-center gap-1.5 font-extrabold text-ink hover:text-primary hover:underline" @click="openDetail(user)">
                      {{ user.full_name }}
                      <AppIcon v-if="!user.is_active" name="lock" :size="15" class="text-danger" />
                      <span class="chip chip-muted uppercase">{{ user.current_plan_code }}</span>
                    </button>
                    <p class="truncate text-xs font-medium text-ink-2">{{ user.email }}</p>
                  </div>
                </div>
              </td>
              <td class="font-semibold">{{ user.major || 'Chưa cập nhật' }}</td>
              <td>
                <span class="chip py-1" :class="user.is_active ? 'chip-success' : 'chip-danger'">
                  <span class="size-1.5 rounded-full" :class="user.is_active ? 'bg-success' : 'bg-danger'" />
                  {{ user.is_active ? 'Đang hoạt động' : 'Đã khóa' }}
                </span>
              </td>
              <td class="font-semibold tabular-nums">{{ formatDate(user.created_at) }}</td>
              <td class="pr-5 text-right">
                <button
                  type="button"
                  class="btn btn-sm"
                  :class="user.is_active ? 'btn-muted' : 'btn-danger'"
                  :disabled="user.id === auth.user?.id"
                  :title="user.id === auth.user?.id ? 'Không thể khóa tài khoản của chính bạn' : undefined"
                  @click="statusTarget = user"
                >
                  <AppIcon :name="user.is_active ? 'lock' : 'lock_open'" :size="15" />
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

  <AdminUserModals
    :status-target="statusTarget"
    :status-busy="statusBusy"
    :detail="detail"
    :plan-busy="planBusy"
    @close-status="statusTarget = null"
    @save-status="saveStatus"
    @close-detail="detail = null"
    @save-plan="savePlan"
  />
</template>
