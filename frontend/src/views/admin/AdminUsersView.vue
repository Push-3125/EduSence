<script setup lang="ts">
import { computed, onBeforeUnmount, onMounted, reactive, ref, watch } from 'vue'

import { apiRequest } from '@/api/client'
import type { Schemas } from '@/api/schema'
import AppIcon from '@/components/common/AppIcon.vue'
import AsyncState from '@/components/common/AsyncState.vue'
import ModalDialog from '@/components/common/ModalDialog.vue'
import PageHeader from '@/components/common/PageHeader.vue'
import PaginationBar from '@/components/common/PaginationBar.vue'
import { useAsync } from '@/composables/useAsync'
import { useToast } from '@/composables/useToast'
import { useAuthStore } from '@/stores/auth'
import { downloadCsv } from '@/utils/csv'
import { formatDate, formatDateTime, formatNumber, initials } from '@/utils/format'

type Student = Schemas['StudentListItemData']

const toast = useToast()
const auth = useAuthStore()

const search = ref('')
const activeFilter = ref('')
const planFilter = ref('')
const page = ref(1)

const { data, loading, error, run } = useAsync(async () => {
  const [users, overview] = await Promise.all([
    apiRequest('/api/v1/admin/users', 'get', {
      query: {
        page: page.value,
        page_size: 20,
        search: search.value.trim() || null,
        is_active: activeFilter.value === '' ? null : activeFilter.value === 'true',
        plan_code: planFilter.value || null,
      },
    }),
    apiRequest('/api/v1/admin/system/overview', 'get'),
  ])
  return { users: users.data, meta: users.meta, overview: overview.data }
})

const hasFilters = computed(() => Boolean(search.value.trim() || activeFilter.value || planFilter.value))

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
  <PageHeader eyebrow="Quản trị hệ thống" title="Quản lý người dùng" description="Tra cứu tài khoản sinh viên, trạng thái hoạt động và gói sử dụng.">
    <template #actions>
      <div v-if="data" class="flex flex-col gap-2 text-sm">
        <span class="chip bg-card py-1.5 shadow-card">Tổng tài khoản: <strong class="font-semibold">{{ formatNumber(data.overview.total_users) }}</strong></span>
        <span class="chip bg-card py-1.5 shadow-card">Đang hoạt động: <strong class="font-semibold">{{ formatNumber(data.overview.active_users) }}</strong></span>
      </div>
    </template>
  </PageHeader>

  <section class="card mb-6" aria-label="Bộ lọc người dùng">
    <input v-model="search" class="field-input !rounded-full" type="search" placeholder="Tìm kiếm theo tên hoặc email..." aria-label="Tìm người dùng" />
    <div class="mt-3 flex flex-wrap items-center gap-3">
      <select v-model="activeFilter" class="field-input max-w-48 !min-h-10 !rounded-full" aria-label="Lọc theo trạng thái">
        <option value="">Tất cả trạng thái</option>
        <option value="true">Đang hoạt động</option>
        <option value="false">Đã khóa</option>
      </select>
      <select v-model="planFilter" class="field-input max-w-48 !min-h-10 !rounded-full" aria-label="Lọc theo gói">
        <option value="">Tất cả gói</option>
        <option value="free">Free</option>
        <option value="pro">Pro</option>
      </select>
      <button type="button" class="btn btn-ghost !min-h-9" :disabled="!hasFilters" @click="resetFilters"><AppIcon name="restart_alt" :size="18" />Đặt lại</button>
      <button type="button" class="btn btn-soft ml-auto" :disabled="!data?.users.length" @click="exportCsv"><AppIcon name="download" :size="18" />Xuất trang này (CSV)</button>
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
      <div class="overflow-x-auto">
        <table class="data-table min-w-[820px]">
          <thead>
            <tr>
              <th scope="col">Người dùng</th>
              <th scope="col">Gói</th>
              <th scope="col">Trạng thái</th>
              <th scope="col">Ngày tạo</th>
              <th scope="col" class="text-right">Thao tác</th>
            </tr>
          </thead>
          <tbody>
            <tr v-for="user in data.users" :key="user.id">
              <td>
                <div class="flex items-center gap-3">
                  <span class="flex size-10 shrink-0 items-center justify-center rounded-full bg-primary-tint text-sm font-semibold text-primary-strong">{{ initials(user.full_name) }}</span>
                  <div class="min-w-0">
                    <button type="button" class="cursor-pointer font-semibold hover:underline" @click="openDetail(user)">{{ user.full_name }}</button>
                    <p class="truncate text-xs text-ink-2">{{ user.email }}</p>
                  </div>
                </div>
              </td>
              <td><span class="chip chip-muted uppercase">{{ user.current_plan_code }}</span></td>
              <td>
                <span class="chip" :class="user.is_active ? '' : 'chip-danger'">
                  <span class="size-1.5 rounded-full" :class="user.is_active ? 'bg-primary' : 'bg-danger'" />
                  {{ user.is_active ? 'Đang hoạt động' : 'Đã khóa' }}
                </span>
              </td>
              <td>{{ formatDate(user.created_at) }}</td>
              <td class="text-right">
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
      <PaginationBar
        :page="data.meta.page"
        :total-pages="data.meta.total_pages"
        :summary="`Tổng số ${formatNumber(data.meta.total_count)} người dùng`"
        @change="changePage"
      />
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
