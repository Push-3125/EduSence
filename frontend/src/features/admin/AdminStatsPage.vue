<script setup lang="ts">
import { computed, ref } from 'vue';
import {
  BarChart3,
  Cpu,
  Database,
  Server,
  DollarSign,
  Activity,
  Users,
  FileText,
  AlertCircle,
  ChevronLeft,
  ChevronRight,
  RefreshCw,
} from 'lucide-vue-next';
import Card from '../../components/ui/Card.vue';
import Badge from '../../components/ui/Badge.vue';
import Button from '../../components/ui/Button.vue';
import Input from '../../components/ui/Input.vue';
import Skeleton from '../../components/ui/Skeleton.vue';
import {
  formatBytes,
  formatFeatureLabel,
  formatLatency,
  formatLogStatusLabel,
  formatStorageStatusLabel,
  formatTokens,
  formatUsdCost,
} from './adminUtils';
import {
  useSystemOverview,
  useSystemStorage,
  useTopStorageUsers,
  useSystemJobs,
  useAiAnalytics,
  useTopAiUsers,
  useAiTelemetryLogs,
} from './composables';

// Query parameters for analytics, jobs, top users, and telemetry logs
const days = ref<number>(30);
const topLimit = ref<number>(10);
const showAllFeatures = ref<boolean>(false);

// Query parameters for GET /admin/ai/logs
const logPage = ref<number>(1);
const logPageSize = 20;
const logFeature = ref<string>('');
const logStatus = ref<string>('');
const logUserId = ref<string>('');

const {
  data: overview,
  isLoading: isOverviewLoading,
  isError: isOverviewError,
  refetch: refetchOverview,
} = useSystemOverview();

const {
  data: storage,
  isLoading: isStorageLoading,
  isError: isStorageError,
  refetch: refetchStorage,
} = useSystemStorage();
const {
  data: topStorageUsersData,
  isLoading: isTopStorageLoading,
  isError: isTopStorageError,
  refetch: refetchTopStorage,
} = useTopStorageUsers(
  computed(() => ({ limit: topLimit.value }))
);
const {
  data: jobs,
  isLoading: isJobsLoading,
  isError: isJobsError,
  refetch: refetchJobs,
} = useSystemJobs(
  computed(() => ({ days: days.value }))
);
const {
  data: ai,
  isLoading: isAiLoading,
  isError: isAiError,
  refetch: refetchAi,
} = useAiAnalytics(
  computed(() => ({ days: days.value }))
);
const {
  data: topAiUsersData,
  isLoading: isTopAiLoading,
  isError: isTopAiError,
  refetch: refetchTopAi,
} = useTopAiUsers(
  computed(() => ({ days: days.value, limit: topLimit.value }))
);

const logsParams = computed(() => ({
  page: logPage.value,
  page_size: logPageSize,
  feature: logFeature.value || null,
  status: logStatus.value || null,
  request_status: logStatus.value || null,
  user_id: logUserId.value.trim() || null,
}));

const {
  data: logsResult,
  isLoading: isLogsLoading,
  isError: isLogsError,
  refetch: refetchLogs,
} = useAiTelemetryLogs(logsParams);

const topStorageUsers = computed(() => topStorageUsersData.value ?? []);
const topAiUsers = computed(() => topAiUsersData.value ?? []);
const logs = computed(() => logsResult.value?.data || []);
const logsMeta = computed(
  () =>
    logsResult.value?.meta || {
      page: logPage.value,
      page_size: logPageSize,
      total_count: logs.value.length,
      total_pages: 1,
    }
);

const successRequestsCount = computed(
  () =>
    ai.value?.by_status.find((s) => s.request_status === 'success')
      ?.total_requests ?? 0
);

const systemStatusBadge = computed<{
  variant: 'neutral' | 'success' | 'warning' | 'danger';
  text: string;
}>(() => {
  if (isOverviewLoading.value || isJobsLoading.value) {
    return { variant: 'neutral', text: 'Đang kiểm tra trạng thái' };
  }
  if (isOverviewError.value || isJobsError.value) {
    return { variant: 'danger', text: 'Lỗi kết nối dịch vụ' };
  }
  const workerStatus = jobs.value?.worker_status?.toLowerCase() ?? '';
  if (workerStatus && !['online', 'healthy', 'active', 'running', 'ok'].includes(workerStatus)) {
    return { variant: 'warning', text: `Worker: ${jobs.value?.worker_status}` };
  }
  if ((jobs.value?.failure_rate ?? 0) > 5) {
    return { variant: 'warning', text: `Tỷ lệ lỗi ${jobs.value?.failure_rate}%` };
  }
  return { variant: 'success', text: 'Hệ thống hoạt động' };
});

const handleLogFeatureChange = (event: Event) => {
  logFeature.value = (event.target as HTMLSelectElement).value;
  logPage.value = 1;
};

const handleLogStatusChange = (event: Event) => {
  logStatus.value = (event.target as HTMLSelectElement).value;
  logPage.value = 1;
};

const handleLogUserIdUpdate = (val: string | number) => {
  logUserId.value = String(val);
  logPage.value = 1;
};

const handleRefreshAll = () => {
  refetchOverview();
  refetchStorage();
  refetchTopStorage();
  refetchJobs();
  refetchAi();
  refetchTopAi();
  refetchLogs();
};

const getFeaturePct = (featureTokens: number) =>
  Math.min(100, Math.round((featureTokens / (ai.value?.total_tokens || 1)) * 100));

const visibleFeatures = computed(() => {
  const list = ai.value?.by_feature ?? [];
  return showAllFeatures.value ? list : list.slice(0, 5);
});

const avgCostPerRequest = computed(() => {
  if (!ai.value || !ai.value.total_requests) return 0;
  return ai.value.estimated_cost / ai.value.total_requests;
});

const FALLBACK_FEATURE_KEYS = [
  'rag_chat',
  'question_generation_course',
  'course_summary',
  'study_plan',
  'grading',
];

const featureFilterOptions = computed(() => {
  const keys = ai.value?.by_feature?.length
    ? ai.value.by_feature.map((item) => item.feature)
    : FALLBACK_FEATURE_KEYS;
  const seen = new Set<string>();
  return keys
    .filter((key) => {
      if (!key || seen.has(key)) return false;
      seen.add(key);
      return true;
    })
    .map((key) => ({
      value: key,
      label: formatFeatureLabel(key),
    }));
});
</script>

<template>
  <div class="space-y-6">
    <!-- Header & Period Filter -->
    <div
      class="bg-surface p-6 rounded-2xl border border-border shadow-[var(--elevation-card)] flex flex-col lg:flex-row lg:items-center justify-between gap-4"
    >
      <div class="min-w-0">
        <div class="flex flex-wrap items-center gap-2.5">
          <h1 class="text-xl sm:text-2xl font-extrabold text-text-primary tracking-tight">
            Thống kê AI &amp; Hệ thống
          </h1>
          <Badge :variant="systemStatusBadge.variant">{{ systemStatusBadge.text }}</Badge>
        </div>
        <p class="text-xs sm:text-sm text-text-secondary mt-1">
          Giám sát tổng quan hệ thống, dung lượng lưu trữ, tác vụ nền, phân tích AI và nhật ký truy vấn.
        </p>
      </div>

      <div class="flex flex-wrap sm:flex-nowrap items-center gap-2 shrink-0">
        <select
          v-model.number="days"
          aria-label="Khoảng thời gian thống kê"
          class="min-h-[38px] max-sm:min-h-[44px] px-3 py-1.5 rounded-xl border border-outline bg-surface-container-low text-xs font-semibold text-text-primary focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-primary focus-visible:border-primary"
        >
          <option :value="7">7 ngày qua</option>
          <option :value="30">30 ngày qua</option>
          <option :value="90">90 ngày qua</option>
        </select>

        <select
          v-model.number="topLimit"
          aria-label="Số lượng người dùng hiển thị"
          class="min-h-[38px] max-sm:min-h-[44px] px-3 py-1.5 rounded-xl border border-outline bg-surface-container-low text-xs font-semibold text-text-primary focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-primary focus-visible:border-primary"
        >
          <option :value="5">Top 5 người dùng</option>
          <option :value="10">Top 10 người dùng</option>
          <option :value="20">Top 20 người dùng</option>
        </select>

        <Button
          variant="outline"
          size="sm"
          class="min-h-[38px] max-sm:min-h-[44px] rounded-xl whitespace-nowrap"
          @click="handleRefreshAll"
        >
          <template #leftIcon>
            <RefreshCw class="w-3.5 h-3.5" />
          </template>
          Làm mới
        </Button>
      </div>
    </div>

    <!-- Overview error banner (does not hide other sections) -->
    <Card
      v-if="isOverviewError && !isOverviewLoading"
      class="p-4 flex flex-col sm:flex-row sm:items-center justify-between gap-3 border-error-border bg-error-container/50"
    >
      <div class="flex items-center gap-3">
        <AlertCircle class="w-5 h-5 text-error shrink-0" />
        <div>
          <p class="text-sm font-bold text-text-primary">Không thể tải số liệu tổng quan người dùng</p>
          <p class="text-xs text-text-secondary">Các biểu đồ khác vẫn hiển thị bình thường.</p>
        </div>
      </div>
      <Button variant="outline" size="sm" @click="refetchOverview()">
        Thử tải lại
      </Button>
    </Card>

    <!-- Metric Bento Cards (each data source handles its own loading/error) -->
    <div class="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-4 gap-4">
      <Card v-if="isAiLoading" class="space-y-2">
        <Skeleton class-name="h-4 w-32" />
        <Skeleton class-name="h-8 w-24" />
        <Skeleton class-name="h-3 w-28" />
      </Card>
      <Card v-else-if="isAiError" class="border-error-border bg-error-container/50 space-y-2">
        <p class="text-xs font-bold text-text-primary">Lỗi tải yêu cầu AI</p>
        <Button variant="outline" size="sm" @click="refetchAi()">Thử lại</Button>
      </Card>
      <Card v-else-if="ai" class="flex items-center justify-between gap-3">
        <div>
          <p class="text-xs text-text-secondary font-semibold">
            Tổng yêu cầu AI ({{ days }} ngày)
          </p>
          <p class="text-2xl font-mono font-extrabold text-text-primary mt-1 tabular-nums">
            {{ ai.total_requests.toLocaleString('vi-VN') }}
          </p>
          <p class="text-[11px] text-text-muted mt-0.5 tabular-nums">
            Thành công: {{ successRequestsCount.toLocaleString('vi-VN') }}/{{ ai.total_requests.toLocaleString('vi-VN') }}
          </p>
        </div>
        <Cpu class="w-8 h-8 text-primary-text shrink-0" :stroke-width="2.2" />
      </Card>

      <Card v-if="isAiLoading" class="space-y-2">
        <Skeleton class-name="h-4 w-32" />
        <Skeleton class-name="h-8 w-24" />
        <Skeleton class-name="h-3 w-28" />
      </Card>
      <Card v-else-if="isAiError" class="border-error-border bg-error-container/50 space-y-2">
        <p class="text-xs font-bold text-text-primary">Lỗi tải lượng token</p>
        <Button variant="outline" size="sm" @click="refetchAi()">Thử lại</Button>
      </Card>
      <Card v-else-if="ai" class="flex items-center justify-between gap-3">
        <div>
          <p class="text-xs text-text-secondary font-semibold">Tổng token tiêu thụ</p>
          <p class="text-2xl font-mono font-extrabold text-text-primary mt-1 tabular-nums">
            {{ formatTokens(ai.total_tokens) }}
          </p>
          <p class="text-[11px] text-text-muted mt-0.5 tabular-nums">
            Độ trễ TB: {{ formatLatency(ai.average_latency_ms) }}
          </p>
        </div>
        <Activity class="w-8 h-8 text-primary-text shrink-0" :stroke-width="2.2" />
      </Card>

      <Card v-if="isAiLoading" class="space-y-2">
        <Skeleton class-name="h-4 w-32" />
        <Skeleton class-name="h-8 w-24" />
        <Skeleton class-name="h-3 w-28" />
      </Card>
      <Card v-else-if="isAiError" class="border-error-border bg-error-container/50 space-y-2">
        <p class="text-xs font-bold text-text-primary">Lỗi tải chi phí AI</p>
        <Button variant="outline" size="sm" @click="refetchAi()">Thử lại</Button>
      </Card>
      <Card v-else-if="ai" class="flex items-center justify-between gap-3">
        <div>
          <p class="text-xs text-text-secondary font-semibold">Chi phí ước tính</p>
          <p class="text-2xl font-mono font-extrabold text-success mt-1 tabular-nums">
            {{ formatUsdCost(ai.estimated_cost) }}
          </p>
          <p class="text-[11px] text-text-muted mt-0.5 tabular-nums">
            TB {{ formatUsdCost(avgCostPerRequest) }} / lượt
          </p>
        </div>
        <DollarSign class="w-8 h-8 text-success shrink-0" :stroke-width="2.2" />
      </Card>

      <Card v-if="isStorageLoading" class="space-y-2">
        <Skeleton class-name="h-4 w-32" />
        <Skeleton class-name="h-8 w-24" />
        <Skeleton class-name="h-3 w-28" />
      </Card>
      <Card v-else-if="isStorageError" class="border-error-border bg-error-container/50 space-y-2">
        <p class="text-xs font-bold text-text-primary">Lỗi tải dung lượng</p>
        <Button variant="outline" size="sm" @click="refetchStorage()">Thử lại</Button>
      </Card>
      <Card v-else-if="storage" class="flex items-center justify-between gap-3">
        <div>
          <p class="text-xs text-text-secondary font-semibold">Dung lượng lưu trữ</p>
          <p class="text-2xl font-mono font-extrabold text-text-primary mt-1 tabular-nums">
            {{ formatBytes(storage.total_bytes) }}
          </p>
          <p class="text-[11px] text-text-muted mt-0.5 tabular-nums">
            {{ storage.total_documents }} tài liệu • {{ overview ? `${overview.embedded_chunks}/${overview.total_chunks} đoạn nhúng` : '—' }}
          </p>
        </div>
        <Database class="w-8 h-8 text-text-secondary shrink-0" :stroke-width="2.2" />
      </Card>
    </div>

    <!-- Feature Breakdown & System Jobs Bento Cards -->
    <div class="grid grid-cols-1 lg:grid-cols-2 gap-6">
      <Card class="space-y-4">
        <h2 class="text-base font-extrabold text-text-primary flex items-center gap-2">
          <BarChart3 class="w-5 h-5 text-primary-text" :stroke-width="2.2" />
          Mức tiêu thụ AI theo tính năng &amp; mô hình
        </h2>

        <div v-if="isAiLoading" class="space-y-3">
          <Skeleton v-for="n in 3" :key="n" class-name="h-16 w-full rounded-xl" />
        </div>
        <div
          v-else-if="isAiError"
          class="p-6 text-center space-y-2.5 rounded-xl border border-error-border bg-error-container/50"
        >
          <AlertCircle class="w-7 h-7 text-error mx-auto" />
          <p class="text-xs font-bold text-text-primary">Không thể tải phân tích tiêu thụ AI</p>
          <Button variant="outline" size="sm" @click="refetchAi()">Thử tải lại</Button>
        </div>
        <p v-else-if="!ai || ai.by_feature.length === 0" class="text-xs text-text-secondary py-4 text-center">
          Chưa có dữ liệu tiêu thụ AI trong khoảng thời gian đã chọn.
        </p>
        <template v-else>
          <div class="space-y-3">
            <div
              v-for="f in visibleFeatures"
              :key="f.feature"
              class="p-3.5 rounded-xl border border-border space-y-2"
            >
              <div class="flex justify-between items-center text-xs">
                <span class="font-semibold text-text-primary">
                  {{ formatFeatureLabel(f.feature) }}
                </span>
                <Badge variant="lavender">{{ f.total_requests }} lượt gọi</Badge>
              </div>
              <div class="w-full h-1.5 bg-surface-container-high rounded-full overflow-hidden">
                <div
                  class="h-full bg-primary rounded-full"
                  :style="{ width: `${getFeaturePct(f.total_tokens)}%` }"
                />
              </div>
              <div class="flex justify-between items-center text-xs font-mono text-text-secondary tabular-nums">
                <span>
                  {{ f.total_tokens.toLocaleString('vi-VN') }} tokens ({{ getFeaturePct(f.total_tokens) }}%) • {{ formatUsdCost(f.estimated_cost) }}
                </span>
                <span>Độ trễ TB: {{ formatLatency(f.average_latency_ms) }}</span>
              </div>
            </div>
          </div>

          <div v-if="ai.by_feature.length > 5" class="flex justify-center pt-1">
            <Button
              variant="ghost"
              size="sm"
              @click="showAllFeatures = !showAllFeatures"
            >
              {{ showAllFeatures ? 'Thu gọn' : `Xem tất cả (${ai.by_feature.length} tính năng)` }}
            </Button>
          </div>

          <div
            v-if="ai.by_model.length > 0"
            class="pt-2 border-t border-border flex flex-wrap items-center justify-between gap-2 text-xs text-text-secondary"
          >
            <span>
              Mô hình chính:
              <strong class="font-mono text-text-primary">{{ ai.by_model[0].model_name }}</strong>
            </span>
            <span>
              Tỷ lệ thành công:{{ ' ' }}
              <strong class="text-success">{{ successRequestsCount }}</strong>{{ ' ' }}
              / {{ ai.total_requests }}
            </span>
          </div>
        </template>
      </Card>

      <Card class="space-y-4">
        <h2 class="text-base font-extrabold text-text-primary flex items-center gap-2">
          <Server class="w-5 h-5 text-primary-text" :stroke-width="2.2" />
          Tác vụ nền &amp; Lưu trữ hệ thống
        </h2>

        <div v-if="isJobsLoading" class="space-y-2">
          <Skeleton class-name="h-28 w-full rounded-xl" />
        </div>
        <div
          v-else-if="isJobsError"
          class="p-5 text-center space-y-2 rounded-xl border border-error-border bg-error-container/50"
        >
          <p class="text-xs font-bold text-text-primary">Không thể tải thông số tác vụ nền</p>
          <Button variant="outline" size="sm" @click="refetchJobs()">Thử tải lại</Button>
        </div>
        <div v-else-if="jobs" class="space-y-3 text-xs text-text-primary">
          <div class="bg-surface-container-low border border-border p-3.5 rounded-xl flex flex-wrap items-center justify-between gap-2">
            <div class="flex items-center gap-2">
              <span class="text-text-secondary">Trạng thái Worker:</span>
              <Badge :variant="jobs.worker_status.toLowerCase() === 'healthy' ? 'success' : 'warning'">
                {{ jobs.worker_status }}
              </Badge>
            </div>
            <div class="flex items-center gap-3 font-mono tabular-nums text-text-secondary">
              <span>Tổng việc ({{ jobs.days }}n): <strong class="text-text-primary">{{ jobs.total_jobs }}</strong></span>
              <span v-if="overview">• Tài khoản hoạt động: <strong class="text-text-primary">{{ overview.active_users }}/{{ overview.total_users }}</strong></span>
            </div>
          </div>

          <div class="grid grid-cols-2 sm:grid-cols-4 gap-2">
            <div class="p-2.5 rounded-xl bg-success-container/60 border border-success-border text-center">
              <span class="text-[11px] font-medium text-on-success-container block">Hoàn thành</span>
              <span class="text-sm font-extrabold font-mono tabular-nums text-success">
                {{ jobs.completed_jobs }}
              </span>
            </div>
            <div class="p-2.5 rounded-xl bg-info-container/60 border border-info-border text-center">
              <span class="text-[11px] font-medium text-on-info-container block">Đang chạy</span>
              <span class="text-sm font-extrabold font-mono tabular-nums text-info">
                {{ jobs.running_jobs }}
              </span>
            </div>
            <div class="p-2.5 rounded-xl bg-warning-container/60 border border-warning-border text-center">
              <span class="text-[11px] font-medium text-on-warning-container block">Hàng đợi</span>
              <span class="text-sm font-extrabold font-mono tabular-nums text-warning">
                {{ jobs.queued_jobs }}
              </span>
            </div>
            <div class="p-2.5 rounded-xl bg-error-container/60 border border-error-border text-center">
              <span class="text-[11px] font-medium text-on-error-container block">Thất bại ({{ jobs.failure_rate }}%)</span>
              <span class="text-sm font-extrabold font-mono tabular-nums text-error">
                {{ jobs.failed_jobs }}
              </span>
            </div>
          </div>
        </div>

        <!-- Storage breakdown by status -->
        <div v-if="isStorageLoading" class="grid grid-cols-3 gap-2 pt-1">
          <Skeleton v-for="n in 3" :key="n" class-name="h-14 w-full rounded-xl" />
        </div>
        <div
          v-else-if="isStorageError"
          class="p-4 text-center space-y-2 rounded-xl border border-error-border bg-error-container/50"
        >
          <p class="text-xs font-bold text-text-primary">Không thể tải phân bổ trạng thái lưu trữ</p>
          <Button variant="outline" size="sm" @click="refetchStorage()">Thử tải lại</Button>
        </div>
        <div v-else-if="storage" class="space-y-2 pt-1">
          <p class="text-[11px] font-semibold text-text-secondary">
            Trạng thái xử lý tài liệu
          </p>
          <div class="grid grid-cols-3 gap-2">
            <div
              v-for="st in storage.by_status"
              :key="st.status"
              class="p-2.5 rounded-xl bg-surface-container-low border border-border text-center"
            >
              <span class="text-[11px] font-semibold text-text-secondary block">
                {{ formatStorageStatusLabel(st.status) }}
              </span>
              <span class="text-sm font-extrabold text-text-primary font-mono tabular-nums">
                {{ st.count }} tài liệu
              </span>
            </div>
          </div>
        </div>
      </Card>
    </div>

    <!-- Top AI Users & Top Storage Users -->
    <div class="grid grid-cols-1 lg:grid-cols-2 gap-6">
      <Card class="space-y-3">
        <h2 class="text-sm sm:text-base font-extrabold text-text-primary flex items-center gap-2">
          <Users class="w-4.5 h-4.5 text-primary-text" />
          Người dùng sử dụng AI nhiều nhất
        </h2>
        <div v-if="isTopAiLoading" class="space-y-2">
          <Skeleton v-for="n in 3" :key="n" class-name="h-12 w-full rounded-xl" />
        </div>
        <div
          v-else-if="isTopAiError"
          class="p-4 text-center space-y-2 rounded-xl border border-error-border bg-error-container/50"
        >
          <p class="text-xs font-bold text-text-primary">Không thể tải danh sách người dùng AI</p>
          <Button variant="outline" size="sm" @click="refetchTopAi()">Thử tải lại</Button>
        </div>
        <p v-else-if="topAiUsers.length === 0" class="text-xs text-text-secondary py-4 text-center">
          Chưa có dữ liệu sử dụng AI trong khoảng thời gian này.
        </p>
        <div v-else class="space-y-2">
          <div
            v-for="u in topAiUsers"
            :key="u.user_id"
            class="p-3 rounded-xl bg-surface-container-low border border-border flex items-center justify-between text-xs"
          >
            <div>
              <p class="font-bold text-text-primary">{{ u.full_name }}</p>
              <p class="font-mono text-text-secondary">{{ u.email }}</p>
            </div>
            <div class="text-right font-mono tabular-nums">
              <span class="font-bold text-primary-text block">
                {{ u.total_requests }} lượt ({{ formatTokens(u.total_tokens) }} token)
              </span>
              <span class="text-text-secondary">{{ formatUsdCost(u.estimated_cost) }}</span>
            </div>
          </div>
        </div>
      </Card>

      <Card class="space-y-3">
        <h2 class="text-sm sm:text-base font-extrabold text-text-primary flex items-center gap-2">
          <FileText class="w-4.5 h-4.5 text-primary-text" />
          Người dùng lưu trữ nhiều nhất
        </h2>
        <div v-if="isTopStorageLoading" class="space-y-2">
          <Skeleton v-for="n in 3" :key="n" class-name="h-12 w-full rounded-xl" />
        </div>
        <div
          v-else-if="isTopStorageError"
          class="p-4 text-center space-y-2 rounded-xl border border-error-border bg-error-container/50"
        >
          <p class="text-xs font-bold text-text-primary">Không thể tải danh sách lưu trữ</p>
          <Button variant="outline" size="sm" @click="refetchTopStorage()">Thử tải lại</Button>
        </div>
        <p v-else-if="topStorageUsers.length === 0" class="text-xs text-text-secondary py-4 text-center">
          Chưa có người dùng nào lưu trữ tài liệu.
        </p>
        <div v-else class="space-y-2">
          <div
            v-for="u in topStorageUsers"
            :key="u.user_id"
            class="p-3 rounded-xl bg-surface-container-low border border-border flex items-center justify-between text-xs"
          >
            <div>
              <p class="font-bold text-text-primary">{{ u.full_name }}</p>
              <p class="font-mono text-text-secondary">{{ u.email }}</p>
            </div>
            <div class="text-right font-mono tabular-nums">
              <span class="font-bold text-text-primary block">
                {{ formatBytes(u.total_bytes) }}
              </span>
              <span class="text-text-secondary">{{ u.document_count }} tài liệu</span>
            </div>
          </div>
        </div>
      </Card>
    </div>

    <!-- AI Telemetry Logs Table -->
    <Card class="space-y-4">
      <div
        class="flex flex-col lg:flex-row lg:items-center justify-between gap-3 pb-3 border-b border-border"
      >
        <div>
          <div class="flex flex-wrap items-center gap-2">
            <h2 class="text-base font-extrabold text-text-primary">
              Nhật ký truy vấn AI
            </h2>
            <Badge variant="neutral">Toàn bộ lịch sử</Badge>
          </div>
          <p class="text-xs text-text-secondary mt-0.5">
            Lịch sử chi tiết các lệnh gọi mô hình ngôn ngữ lớn, độ trễ và trạng thái xử lý.
          </p>
        </div>

        <div class="flex flex-wrap items-center gap-2">
          <select
            aria-label="Lọc nhật ký theo tính năng"
            :value="logFeature"
            class="min-h-[38px] max-sm:min-h-[44px] px-3 py-1.5 rounded-xl border border-outline bg-surface-container-low text-xs font-medium text-text-primary focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-primary focus-visible:border-primary"
            @change="handleLogFeatureChange"
          >
            <option value="">Mọi tính năng</option>
            <option
              v-for="opt in featureFilterOptions"
              :key="opt.value"
              :value="opt.value"
            >
              {{ opt.label }}
            </option>
          </select>

          <select
            aria-label="Lọc nhật ký theo trạng thái"
            :value="logStatus"
            class="min-h-[38px] max-sm:min-h-[44px] px-3 py-1.5 rounded-xl border border-outline bg-surface-container-low text-xs font-medium text-text-primary focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-primary focus-visible:border-primary"
            @change="handleLogStatusChange"
          >
            <option value="">Mọi trạng thái</option>
            <option value="success">Thành công</option>
            <option value="failed">Thất bại</option>
          </select>

          <div class="w-48">
            <Input
              placeholder="Lọc theo mã người dùng..."
              :model-value="logUserId"
              @update:model-value="handleLogUserIdUpdate"
            />
          </div>
        </div>
      </div>

      <div v-if="isLogsLoading" class="space-y-2">
        <Skeleton class-name="h-10 w-full rounded-xl" />
        <Skeleton class-name="h-10 w-full rounded-xl" />
      </div>
      <div
        v-else-if="isLogsError"
        class="p-6 text-center space-y-2 rounded-xl border border-error-border bg-error-container/50"
      >
        <p class="text-xs font-bold text-text-primary">Không thể tải nhật ký truy vấn AI</p>
        <Button variant="outline" size="sm" @click="refetchLogs()">Thử tải lại</Button>
      </div>
      <p
        v-else-if="logs.length === 0"
        class="text-xs text-text-secondary text-center py-6"
      >
        Không có bản ghi nhật ký AI nào khớp với bộ lọc hiện tại.
      </p>
      <template v-else>
        <div class="overflow-x-auto">
          <table class="w-full text-left border-collapse text-xs">
            <thead>
              <tr class="border-b border-border text-text-secondary">
                <th class="py-2.5 px-3 font-semibold">Thời gian</th>
                <th class="py-2.5 px-3 font-semibold">Tính năng</th>
                <th class="py-2.5 px-3 font-semibold">Mô hình</th>
                <th class="py-2.5 px-3 font-semibold">Tokens</th>
                <th class="py-2.5 px-3 font-semibold">Độ trễ</th>
                <th class="py-2.5 px-3 font-semibold">Chi phí</th>
                <th class="py-2.5 px-3 font-semibold">Trạng thái</th>
              </tr>
            </thead>
            <tbody class="divide-y divide-border">
              <tr v-for="log in logs" :key="log.id" class="hover:bg-surface-container-low">
                <td class="py-2.5 px-3 font-mono tabular-nums text-text-secondary whitespace-nowrap">
                  {{ new Date(log.created_at).toLocaleString('vi-VN') }}
                </td>
                <td class="py-2.5 px-3 font-semibold text-text-primary">
                  {{ formatFeatureLabel(log.feature) }}
                </td>
                <td class="py-2.5 px-3 font-mono text-primary-text">
                  {{ log.model_name }}
                </td>
                <td class="py-2.5 px-3 font-mono tabular-nums whitespace-nowrap">
                  {{ log.total_tokens }} ({{ log.prompt_tokens }}/{{ log.completion_tokens }})
                </td>
                <td class="py-2.5 px-3 font-mono tabular-nums whitespace-nowrap">
                  {{ formatLatency(log.latency_ms) }}
                </td>
                <td class="py-2.5 px-3 font-mono text-success tabular-nums whitespace-nowrap">
                  {{ formatUsdCost(log.estimated_cost) }}
                </td>
                <td class="py-2.5 px-3 whitespace-nowrap">
                  <Badge :variant="log.request_status === 'success' ? 'success' : 'danger'">
                    {{ formatLogStatusLabel(log.request_status) }}
                  </Badge>
                </td>
              </tr>
            </tbody>
          </table>
        </div>

        <div class="pt-2 flex items-center justify-between text-xs text-text-secondary">
          <span>
            Trang <strong>{{ logsMeta.page }}</strong> / {{ logsMeta.total_pages }} ({{
              logsMeta.total_count
            }}
            bản ghi)
          </span>
          <div class="flex items-center gap-2">
            <Button
              variant="outline"
              size="sm"
              :disabled="logsMeta.page <= 1"
              @click="logPage = Math.max(1, logPage - 1)"
            >
              <template #leftIcon>
                <ChevronLeft class="w-3.5 h-3.5" />
              </template>
              Trước
            </Button>
            <Button
              variant="outline"
              size="sm"
              :disabled="logsMeta.page >= logsMeta.total_pages"
              @click="logPage = Math.min(logsMeta.total_pages, logPage + 1)"
            >
              Sau
              <template #rightIcon>
                <ChevronRight class="w-3.5 h-3.5" />
              </template>
            </Button>
          </div>
        </div>
      </template>
    </Card>
  </div>
</template>
