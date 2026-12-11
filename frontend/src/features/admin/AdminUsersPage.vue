<script setup lang="ts">
import { computed, onUnmounted, ref } from 'vue';
import {
  Search,
  Eye,
  Lock,
  Unlock,
  Crown,
  Users,
  AlertCircle,
  ChevronLeft,
  ChevronRight,
  RotateCcw,
} from 'lucide-vue-next';
import Card from '../../components/ui/Card.vue';
import Button from '../../components/ui/Button.vue';
import Badge from '../../components/ui/Badge.vue';
import Input from '../../components/ui/Input.vue';
import Modal from '../../components/ui/Modal.vue';
import Skeleton from '../../components/ui/Skeleton.vue';
import { useUIStore } from '../../stores/ui';
import type { StudentListItemData } from '../../types/admin';
import {
  useAdminStudents,
  useAdminStudentDetail,
  useUpdateStudentStatus,
  useOverrideStudentPlan,
} from './composables';

const uiStore = useUIStore();

// Query filters for GET /admin/users
const page = ref<number>(1);
const pageSize = ref<number>(10);
const searchInput = ref<string>('');
const searchTerm = ref<string>('');
const activeFilter = ref<'all' | 'active' | 'locked'>('all');
const planFilter = ref<'all' | 'free' | 'pro'>('all');
let searchDebounceTimer: ReturnType<typeof setTimeout> | null = null;

// Detail Modal state
const detailUserId = ref<string | null>(null);

// Status Update Modal state
const statusTarget = ref<StudentListItemData | null>(null);
const statusReason = ref<string>('');

// Plan Override Modal state
const planTarget = ref<StudentListItemData | null>(null);
const overridePlanCode = ref<string>('pro');
const overrideDurationDays = ref<number>(30);
const overrideReason = ref<string>('');

const queryParams = computed(() => ({
  page: page.value,
  page_size: pageSize.value,
  search: searchTerm.value.trim() ? searchTerm.value.trim() : null,
  is_active:
    activeFilter.value === 'active'
      ? true
      : activeFilter.value === 'locked'
        ? false
        : null,
  plan_code: planFilter.value !== 'all' ? planFilter.value : null,
}));

const {
  data: studentsResult,
  isLoading,
  isError,
  refetch,
} = useAdminStudents(queryParams);

const {
  data: studentDetail,
  isLoading: isDetailLoading,
} = useAdminStudentDetail(detailUserId);

const updateStatusMutation = useUpdateStudentStatus();
const overridePlanMutation = useOverrideStudentPlan();

const students = computed(() => studentsResult.value?.data || []);
const meta = computed(
  () =>
    studentsResult.value?.meta || {
      page: page.value,
      page_size: pageSize.value,
      total_count: students.value.length,
      total_pages: 1,
    }
);

const hasActiveFilters = computed(
  () =>
    Boolean(searchInput.value.trim()) ||
    activeFilter.value !== 'all' ||
    planFilter.value !== 'all'
);

const handleSearchUpdate = (val: string | number) => {
  const nextVal = String(val);
  searchInput.value = nextVal;
  if (searchDebounceTimer) clearTimeout(searchDebounceTimer);
  searchDebounceTimer = setTimeout(() => {
    searchTerm.value = nextVal;
    page.value = 1;
  }, 300);
};

onUnmounted(() => {
  if (searchDebounceTimer) clearTimeout(searchDebounceTimer);
});

const handleActiveFilterChange = (event: Event) => {
  activeFilter.value = (event.target as HTMLSelectElement).value as
    | 'all'
    | 'active'
    | 'locked';
  page.value = 1;
};

const handlePlanFilterChange = (event: Event) => {
  planFilter.value = (event.target as HTMLSelectElement).value as
    | 'all'
    | 'free'
    | 'pro';
  page.value = 1;
};

const handlePageSizeChange = (event: Event) => {
  pageSize.value = Number((event.target as HTMLSelectElement).value);
  page.value = 1;
};

const openStatusModal = (student: StudentListItemData) => {
  statusTarget.value = student;
  statusReason.value = student.is_active
    ? 'Tạm khóa theo yêu cầu kiểm tra quản trị'
    : 'Kích hoạt lại tài khoản học viên';
};

const handleConfirmStatusUpdate = () => {
  if (!statusTarget.value || !statusReason.value.trim()) return;
  const target = statusTarget.value;
  const nextActive = !target.is_active;

  updateStatusMutation.mutate(
    {
      userId: target.id,
      payload: {
        is_active: nextActive,
        reason: statusReason.value.trim(),
      },
    },
    {
      onSuccess: () => {
        statusTarget.value = null;
        statusReason.value = '';
        uiStore.addToast({
          title: nextActive ? 'Đã mở khóa tài khoản' : 'Đã khóa tài khoản',
          description: `Tài khoản ${target.email} đã được cập nhật trạng thái.`,
          variant: nextActive ? 'success' : 'warning',
        });
      },
      onError: () => {
        uiStore.addToast({
          title: 'Lỗi cập nhật trạng thái',
          description: 'Không thể cập nhật trạng thái tài khoản lúc này.',
          variant: 'error',
        });
      },
    }
  );
};

const openPlanModal = (student: StudentListItemData) => {
  planTarget.value = student;
  overridePlanCode.value = student.current_plan_code === 'pro' ? 'free' : 'pro';
  overrideDurationDays.value = 30;
  overrideReason.value = 'Nâng cấp / điều chỉnh gói dịch vụ bởi Quản trị viên';
};

const handleConfirmPlanOverride = () => {
  if (!planTarget.value) return;
  const target = planTarget.value;

  overridePlanMutation.mutate(
    {
      userId: target.id,
      payload: {
        plan_code: overridePlanCode.value,
        duration_days:
          overridePlanCode.value === 'pro'
            ? Number(overrideDurationDays.value) || 30
            : null,
        reason: overrideReason.value.trim() || undefined,
      },
    },
    {
      onSuccess: () => {
        planTarget.value = null;
        uiStore.addToast({
          title: 'Đã đổi gói dịch vụ thành công',
          description: `Tài khoản ${target.email} đã chuyển sang gói ${overridePlanCode.value.toUpperCase()}.`,
          variant: 'success',
        });
      },
      onError: () => {
        uiStore.addToast({
          title: 'Không thể đổi gói dịch vụ',
          description: 'Đã xảy ra lỗi khi cập nhật gói dịch vụ.',
          variant: 'error',
        });
      },
    }
  );
};

const handleResetFilters = () => {
  if (searchDebounceTimer) {
    clearTimeout(searchDebounceTimer);
    searchDebounceTimer = null;
  }
  searchInput.value = '';
  searchTerm.value = '';
  activeFilter.value = 'all';
  planFilter.value = 'all';
  page.value = 1;
};
</script>

<template>
  <div class="space-y-6">
    <!-- Header & Filters -->
    <div class="bg-surface p-6 rounded-2xl border border-border shadow-[var(--elevation-card)] space-y-4">
      <div class="flex flex-col sm:flex-row items-start sm:items-center justify-between gap-4">
        <div>
          <div class="flex items-center gap-2.5">
            <h1 class="text-xl sm:text-2xl font-extrabold text-text-primary tracking-tight">
              Quản lý Người học
            </h1>
            <Badge variant="lavender">{{ meta.total_count }} tài khoản</Badge>
          </div>
          <p class="text-xs sm:text-sm text-text-secondary mt-1">
            Danh sách tài khoản học viên, xem chi tiết hồ sơ, khóa/mở khóa và đổi gói dịch vụ thủ công.
          </p>
        </div>

        <div class="w-full sm:w-72">
          <Input
            placeholder="Tìm theo tên hoặc email..."
            :model-value="searchInput"
            @update:model-value="handleSearchUpdate"
          >
            <template #leftIcon>
              <Search class="w-4 h-4" />
            </template>
          </Input>
        </div>
      </div>

      <!-- Filter Bar -->
      <div class="flex flex-wrap items-center justify-between gap-3 pt-3 border-t border-border">
        <div class="flex flex-wrap items-center gap-2.5">
          <select
            aria-label="Lọc theo trạng thái tài khoản"
            :value="activeFilter"
            class="min-h-[38px] max-sm:min-h-[44px] px-3 py-1.5 rounded-xl border border-outline bg-surface-container-low text-xs font-medium text-text-primary focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-primary focus-visible:border-primary"
            @change="handleActiveFilterChange"
          >
            <option value="all">Tất cả trạng thái</option>
            <option value="active">Đang hoạt động</option>
            <option value="locked">Đã khóa</option>
          </select>

          <select
            aria-label="Lọc theo gói dịch vụ"
            :value="planFilter"
            class="min-h-[38px] max-sm:min-h-[44px] px-3 py-1.5 rounded-xl border border-outline bg-surface-container-low text-xs font-medium text-text-primary focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-primary focus-visible:border-primary"
            @change="handlePlanFilterChange"
          >
            <option value="all">Tất cả gói dịch vụ</option>
            <option value="free">Gói Free</option>
            <option value="pro">Gói Pro</option>
          </select>

          <select
            aria-label="Số dòng mỗi trang"
            :value="pageSize"
            class="min-h-[38px] max-sm:min-h-[44px] px-3 py-1.5 rounded-xl border border-outline bg-surface-container-low text-xs font-medium text-text-primary focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-primary focus-visible:border-primary"
            @change="handlePageSizeChange"
          >
            <option :value="10">10 / trang</option>
            <option :value="20">20 / trang</option>
            <option :value="50">50 / trang</option>
          </select>

          <Button
            v-if="hasActiveFilters"
            variant="ghost"
            size="sm"
            @click="handleResetFilters"
          >
            <template #leftIcon>
              <RotateCcw class="w-3.5 h-3.5" />
            </template>
            Đặt lại bộ lọc
          </Button>
        </div>

        <span class="text-xs font-mono tabular-nums text-text-secondary">
          Trang <strong>{{ meta.page }}</strong> / {{ meta.total_pages }} ({{ meta.total_count }} kết quả)
        </span>
      </div>
    </div>

    <!-- State 1: Loading -->
    <template v-if="isLoading">
      <Card no-padding class="hidden lg:block overflow-hidden">
        <div class="p-4 space-y-3">
          <Skeleton v-for="n in 6" :key="n" class-name="h-12 w-full rounded-xl" />
        </div>
      </Card>
      <div class="lg:hidden space-y-3">
        <Card v-for="n in 4" :key="n" class="p-4 space-y-3">
          <div class="flex justify-between">
            <Skeleton class-name="h-5 w-40" />
            <Skeleton class-name="h-5 w-20" />
          </div>
          <Skeleton class-name="h-12 w-full rounded-xl" />
          <div class="flex justify-end gap-2">
            <Skeleton class-name="h-8 w-24 rounded-xl" />
            <Skeleton class-name="h-8 w-24 rounded-xl" />
          </div>
        </Card>
      </div>
    </template>

    <!-- State 2: Error -->
    <Card
      v-if="isError && !isLoading"
      class="p-8 text-center space-y-3 border-error-border bg-error-container/50"
    >
      <AlertCircle class="w-10 h-10 text-error mx-auto" />
      <h2 class="text-base font-bold text-text-primary">
        Không thể tải danh sách người học
      </h2>
      <p class="text-xs text-text-secondary">
        Đã xảy ra lỗi khi truy vấn danh sách tài khoản học viên. Vui lòng thử lại.
      </p>
      <div>
        <Button variant="primary" size="sm" @click="refetch()">
          Thử tải lại
        </Button>
      </div>
    </Card>

    <!-- State 3: Empty -->
    <Card
      v-if="!isLoading && !isError && students.length === 0"
      class="p-10 text-center space-y-3"
    >
      <Users class="w-10 h-10 text-primary-text mx-auto" />
      <h2 class="text-base font-bold text-text-primary">
        Không tìm thấy tài khoản phù hợp
      </h2>
      <p class="text-xs text-text-secondary max-w-md mx-auto">
        Không có học viên nào khớp với từ khóa hoặc bộ lọc hiện tại.
      </p>
      <div class="pt-1">
        <Button variant="outline" size="sm" @click="handleResetFilters">
          <template #leftIcon>
            <RotateCcw class="w-4 h-4" />
          </template>
          Đặt lại bộ lọc
        </Button>
      </div>
    </Card>

    <!-- State 4: Desktop Data Table + Mobile Flat Cards -->
    <template v-if="!isLoading && !isError && students.length > 0">
      <!-- Desktop Data Table -->
      <Card no-padding class="hidden lg:block overflow-hidden">
        <table class="table-fixed w-full border-collapse text-xs">
          <colgroup>
            <col class="w-[27%]" />
            <col class="w-[10%]" />
            <col class="w-[10%]" />
            <col class="w-[12%]" />
            <col class="w-[14%]" />
            <col class="w-[27%]" />
          </colgroup>
          <thead>
            <tr class="border-b border-border bg-surface-container-low text-text-secondary">
              <th scope="col" class="py-3 px-2.5 xl:px-3.5 text-center font-semibold whitespace-nowrap">Người học</th>
              <th scope="col" class="py-3 px-2.5 xl:px-3.5 text-center font-semibold whitespace-nowrap">Vai trò</th>
              <th scope="col" class="py-3 px-2.5 xl:px-3.5 text-center font-semibold whitespace-nowrap">Gói dịch vụ</th>
              <th scope="col" class="py-3 px-2.5 xl:px-3.5 text-center font-semibold whitespace-nowrap">Trạng thái</th>
              <th scope="col" class="py-3 px-2.5 xl:px-3.5 text-center font-semibold whitespace-nowrap">Đăng nhập gần nhất</th>
              <th scope="col" class="py-3 px-2.5 xl:px-3.5 text-center font-semibold whitespace-nowrap">Thao tác</th>
            </tr>
          </thead>
          <tbody class="divide-y divide-border">
            <tr
              v-for="s in students"
              :key="s.id"
              class="hover:bg-surface-container-low/70 transition-colors"
            >
              <td class="py-3.5 px-2.5 xl:px-3.5 text-left align-middle">
                <p class="font-bold text-sm text-text-primary truncate" :title="s.full_name">
                  {{ s.full_name }}
                </p>
                <p class="text-xs font-mono text-text-secondary truncate" :title="s.email">
                  {{ s.email }}
                </p>
                <p
                  v-if="s.university || s.major"
                  class="text-[11px] text-text-muted mt-0.5 truncate"
                  :title="[s.university, s.major].filter(Boolean).join(' • ')"
                >
                  {{ [s.university, s.major].filter(Boolean).join(' • ') }}
                </p>
              </td>
              <td class="py-3.5 px-2.5 xl:px-3.5 text-center align-middle whitespace-nowrap">
                <Badge :variant="s.roles.includes('admin') ? 'primary' : 'neutral'">
                  {{ s.roles.includes('admin') ? 'Quản trị' : 'Học viên' }}
                </Badge>
              </td>
              <td class="py-3.5 px-2.5 xl:px-3.5 text-center align-middle whitespace-nowrap">
                <Badge :variant="s.current_plan_code === 'pro' ? 'lavender' : 'neutral'">
                  {{ s.current_plan_code.toUpperCase() }}
                </Badge>
              </td>
              <td class="py-3.5 px-2.5 xl:px-3.5 text-center align-middle whitespace-nowrap">
                <Badge :variant="s.is_active ? 'success' : 'danger'">
                  {{ s.is_active ? 'Hoạt động' : 'Đã khóa' }}
                </Badge>
              </td>
              <td class="py-3.5 px-2.5 xl:px-3.5 text-center align-middle whitespace-nowrap font-mono tabular-nums text-text-secondary">
                {{
                  s.last_login_at
                    ? new Date(s.last_login_at).toLocaleDateString('vi-VN')
                    : 'Chưa ghi nhận'
                }}
              </td>
              <td class="py-3.5 px-2.5 xl:px-3.5 text-center align-middle whitespace-nowrap">
                <div class="flex flex-wrap xl:flex-nowrap items-center justify-center gap-1.5">
                  <Button
                    variant="outline"
                    size="sm"
                    class="!px-2.5"
                    :aria-label="`Chi tiết ${s.email}`"
                    @click="detailUserId = s.id"
                  >
                    <template #leftIcon>
                      <Eye class="w-3.5 h-3.5" />
                    </template>
                    Chi tiết
                  </Button>
                  <Button
                    variant="secondary"
                    size="sm"
                    class="!px-2.5"
                    :aria-label="`Đổi gói ${s.email}`"
                    @click="openPlanModal(s)"
                  >
                    <template #leftIcon>
                      <Crown class="w-3.5 h-3.5 text-primary-text" />
                    </template>
                    Đổi gói
                  </Button>
                  <Button
                    :variant="s.is_active ? 'outline' : 'primary'"
                    size="sm"
                    class="!px-2.5"
                    :aria-label="`${s.is_active ? 'Khóa tài khoản' : 'Mở khóa'} ${s.email}`"
                    @click="openStatusModal(s)"
                  >
                    <template #leftIcon>
                      <Lock v-if="s.is_active" class="w-3.5 h-3.5 text-error" />
                      <Unlock v-else class="w-3.5 h-3.5" />
                    </template>
                    {{ s.is_active ? 'Khóa' : 'Mở khóa' }}
                  </Button>
                </div>
              </td>
            </tr>
          </tbody>
        </table>
      </Card>

      <!-- Mobile & Tablet Flat Cards (no nested bordered boxes) -->
      <div class="lg:hidden space-y-3">
        <Card
          v-for="s in students"
          :key="`mobile-${s.id}`"
          class="p-4 space-y-3"
        >
          <div class="flex items-start justify-between gap-2">
            <div class="min-w-0">
              <div class="flex flex-wrap items-center gap-1.5 mb-0.5">
                <h2 class="text-sm font-extrabold text-text-primary truncate">
                  {{ s.full_name }}
                </h2>
                <Badge :variant="s.roles.includes('admin') ? 'primary' : 'neutral'">
                  {{ s.roles.includes('admin') ? 'Quản trị' : 'Học viên' }}
                </Badge>
              </div>
              <p class="text-xs font-mono text-text-secondary truncate">{{ s.email }}</p>
            </div>

            <Badge :variant="s.is_active ? 'success' : 'danger'">
              {{ s.is_active ? 'Hoạt động' : 'Đã khóa' }}
            </Badge>
          </div>

          <dl class="grid grid-cols-2 gap-x-3 gap-y-1.5 pt-2.5 border-t border-border text-xs">
            <div>
              <dt class="text-text-muted">Gói dịch vụ</dt>
              <dd class="font-mono font-bold text-primary-text uppercase mt-0.5">
                {{ s.current_plan_code }}
              </dd>
            </div>
            <div>
              <dt class="text-text-muted">Đăng nhập gần nhất</dt>
              <dd class="font-mono tabular-nums text-text-secondary mt-0.5">
                {{
                  s.last_login_at
                    ? new Date(s.last_login_at).toLocaleDateString('vi-VN')
                    : 'Chưa ghi nhận'
                }}
              </dd>
            </div>
            <div v-if="s.university">
              <dt class="text-text-muted">Đơn vị / Nền tảng</dt>
              <dd class="font-medium text-text-primary truncate mt-0.5">{{ s.university }}</dd>
            </div>
            <div v-if="s.major">
              <dt class="text-text-muted">Chuyên ngành</dt>
              <dd class="font-medium text-text-primary truncate mt-0.5">{{ s.major }}</dd>
            </div>
          </dl>

          <div class="pt-2 border-t border-border flex flex-wrap items-center justify-end gap-2">
            <Button
              variant="outline"
              size="sm"
              class="min-h-[44px]"
              @click="detailUserId = s.id"
            >
              <template #leftIcon>
                <Eye class="w-3.5 h-3.5" />
              </template>
              Chi tiết
            </Button>
            <Button
              variant="secondary"
              size="sm"
              class="min-h-[44px]"
              @click="openPlanModal(s)"
            >
              <template #leftIcon>
                <Crown class="w-3.5 h-3.5 text-primary-text" />
              </template>
              Đổi gói
            </Button>
            <Button
              :variant="s.is_active ? 'outline' : 'primary'"
              size="sm"
              class="min-h-[44px]"
              @click="openStatusModal(s)"
            >
              <template #leftIcon>
                <Lock v-if="s.is_active" class="w-3.5 h-3.5 text-error" />
                <Unlock v-else class="w-3.5 h-3.5" />
              </template>
              {{ s.is_active ? 'Khóa tài khoản' : 'Mở khóa' }}
            </Button>
          </div>
        </Card>
      </div>

      <!-- Pagination -->
      <div
        class="bg-surface p-4 rounded-xl border border-border flex flex-col sm:flex-row items-center justify-between gap-3"
      >
        <span class="text-xs text-text-secondary">
          Hiển thị trang <strong>{{ meta.page }}</strong> trên tổng số{{ ' ' }}
          <strong>{{ meta.total_pages }}</strong> trang ({{ meta.total_count }} tài khoản)
        </span>
        <div class="flex items-center gap-2">
          <Button
            variant="outline"
            size="sm"
            :disabled="meta.page <= 1"
            @click="page = Math.max(1, page - 1)"
          >
            <template #leftIcon>
              <ChevronLeft class="w-4 h-4" />
            </template>
            Trang trước
          </Button>
          <Button
            variant="outline"
            size="sm"
            :disabled="meta.page >= meta.total_pages"
            @click="page = Math.min(meta.total_pages, page + 1)"
          >
            Trang sau
            <template #rightIcon>
              <ChevronRight class="w-4 h-4" />
            </template>
          </Button>
        </div>
      </div>
    </template>

    <!-- Modal 1: Chi tiết người dùng -->
    <Modal
      :is-open="Boolean(detailUserId)"
      title="Chi tiết tài khoản Người học"
      @close="detailUserId = null"
    >
      <div v-if="isDetailLoading || !studentDetail" class="space-y-3">
        <Skeleton class-name="h-6 w-1/2" />
        <Skeleton class-name="h-28 w-full rounded-xl" />
        <Skeleton class-name="h-24 w-full rounded-xl" />
      </div>
      <div v-else class="space-y-4 text-xs text-text-primary">
        <div class="flex items-center justify-between pb-3 border-b border-border">
          <div>
            <h3 class="text-base font-extrabold text-text-primary">
              {{ studentDetail.full_name }}
            </h3>
            <p class="font-mono text-text-secondary">{{ studentDetail.email }}</p>
          </div>
          <div class="flex items-center gap-1.5">
            <Badge :variant="studentDetail.is_active ? 'success' : 'danger'">
              {{ studentDetail.is_active ? 'Hoạt động' : 'Đã khóa' }}
            </Badge>
            <Badge variant="primary">
              {{ studentDetail.current_plan_code.toUpperCase() }}
            </Badge>
          </div>
        </div>

        <div class="bg-surface-container-low p-4 rounded-xl border border-border space-y-2">
          <p class="font-bold text-primary-text uppercase tracking-wider text-[11px]">
            Hồ sơ cá nhân (Profile)
          </p>
          <div class="grid grid-cols-2 gap-2">
            <div>
              <span class="text-text-secondary block">Tên hiển thị:</span>
              <strong>{{
                studentDetail.profile?.display_name || studentDetail.display_name || '—'
              }}</strong>
            </div>
            <div>
              <span class="text-text-secondary block">Số điện thoại:</span>
              <strong>{{ studentDetail.profile?.phone_number || '—' }}</strong>
            </div>
            <div>
              <span class="text-text-secondary block">Đơn vị / Nền tảng học:</span>
              <strong>{{ studentDetail.profile?.university || '—' }}</strong>
            </div>
            <div>
              <span class="text-text-secondary block">Lĩnh vực / Cấp độ:</span>
              <strong>
                {{ studentDetail.profile?.major || '—' }}{{ ' ' }}
                {{
                  studentDetail.profile?.academic_year
                    ? `(Cấp độ ${studentDetail.profile.academic_year})`
                    : ''
                }}
              </strong>
            </div>
          </div>
        </div>

        <div
          v-if="studentDetail.subscription"
          class="bg-surface-container-low p-4 rounded-xl border border-border space-y-2"
        >
          <p class="font-bold text-primary-text uppercase tracking-wider text-[11px]">
            Thuê bao hiện tại (Subscription)
          </p>
          <div class="grid grid-cols-2 gap-2">
            <div>
              <span class="text-text-secondary block">Tên gói:</span>
              <strong>{{ studentDetail.subscription.plan_name }}</strong>
            </div>
            <div>
              <span class="text-text-secondary block">Trạng thái:</span>
              <strong>{{ studentDetail.subscription.status }}</strong>
            </div>
            <div>
              <span class="text-text-secondary block">Số ngày còn lại:</span>
              <strong>{{ studentDetail.subscription.days_remaining ?? 0 }} ngày</strong>
            </div>
            <div>
              <span class="text-text-secondary block">Xác thực Email:</span>
              <strong>{{
                studentDetail.is_email_verified ? 'Đã xác thực' : 'Chưa xác thực'
              }}</strong>
            </div>
          </div>
        </div>

        <div class="flex justify-end pt-2">
          <Button variant="outline" size="sm" @click="detailUserId = null">
            Đóng
          </Button>
        </div>
      </div>
    </Modal>

    <!-- Modal 2: Khóa hoặc Mở khóa tài khoản -->
    <Modal
      :is-open="Boolean(statusTarget)"
      :title="
        statusTarget?.is_active
          ? 'Khóa tài khoản người học'
          : 'Mở khóa tài khoản người học'
      "
      @close="statusTarget = null"
    >
      <form
        v-if="statusTarget"
        class="space-y-4"
        @submit.prevent="handleConfirmStatusUpdate"
      >
        <p class="text-xs text-text-secondary">
          Bạn đang thực hiện{{ ' ' }}
          <strong>{{ statusTarget.is_active ? 'khóa' : 'mở khóa' }}</strong> tài khoản{{ ' ' }}
          <strong class="text-text-primary">{{ statusTarget.email }}</strong>.
        </p>

        <Input
          v-model="statusReason"
          label="Lý do thực hiện *"
          placeholder="Nhập lý do khóa / mở khóa tài khoản..."
          required
        />

        <div class="pt-2 flex justify-end gap-2">
          <Button
            type="button"
            variant="outline"
            size="sm"
            @click="statusTarget = null"
          >
            Hủy
          </Button>
          <Button
            type="submit"
            :variant="statusTarget.is_active ? 'danger' : 'primary'"
            size="sm"
            :is-loading="updateStatusMutation.isPending.value"
          >
            Xác nhận {{ statusTarget.is_active ? 'khóa' : 'mở khóa' }}
          </Button>
        </div>
      </form>
    </Modal>

    <!-- Modal 3: Đổi gói thủ công -->
    <Modal
      :is-open="Boolean(planTarget)"
      title="Đổi gói dịch vụ thủ công"
      @close="planTarget = null"
    >
      <form
        v-if="planTarget"
        class="space-y-4"
        @submit.prevent="handleConfirmPlanOverride"
      >
        <p class="text-xs text-text-secondary">
          Cập nhật gói cước cho học viên{{ ' ' }}
          <strong class="text-text-primary">{{ planTarget.full_name }}</strong> ({{
            planTarget.email
          }}).
        </p>

        <div class="space-y-1.5">
          <label for="override-plan-select" class="block text-sm font-medium text-text-primary">
            Gói dịch vụ mục tiêu *
          </label>
          <select
            id="override-plan-select"
            v-model="overridePlanCode"
            class="w-full min-h-[42px] px-3.5 py-2 rounded-xl border border-outline bg-surface text-xs sm:text-sm text-text-primary focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-primary focus-visible:border-primary"
          >
            <option value="free">Gói Miễn Phí (free)</option>
            <option value="pro">Gói Nâng Cao (pro)</option>
          </select>
        </div>

        <Input
          v-if="overridePlanCode === 'pro'"
          :model-value="String(overrideDurationDays)"
          label="Số ngày hiệu lực"
          type="number"
          :min="1"
          :max="365"
          required
          @update:model-value="overrideDurationDays = Number($event)"
        />

        <Input
          v-model="overrideReason"
          label="Ghi chú / Lý do"
          placeholder="VD: Cấp học bổng trải nghiệm gói Pro 30 ngày"
        />

        <div class="pt-2 flex justify-end gap-2">
          <Button
            type="button"
            variant="outline"
            size="sm"
            @click="planTarget = null"
          >
            Hủy
          </Button>
          <Button
            type="submit"
            variant="primary"
            size="sm"
            :is-loading="overridePlanMutation.isPending.value"
          >
            Lưu gói dịch vụ
          </Button>
        </div>
      </form>
    </Modal>
  </div>
</template>
