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
} from 'lucide-vue-next';
import Card from '../../components/ui/Card.vue';
import Badge from '../../components/ui/Badge.vue';
import Button from '../../components/ui/Button.vue';
import Input from '../../components/ui/Input.vue';
import Skeleton from '../../components/ui/Skeleton.vue';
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

const handleLogUserIdUpdate = (val: string) => {
  logUserId.value = val;
  logPage.value = 1;
};

const getFeaturePct = (featureTokens: number) =>
  Math.min(100, Math.round((featureTokens / (ai.value?.total_tokens || 1)) * 100));
</script>

<template>
  <div class="space-y-6">
    <!-- Header & Period Filter -->
    <div
      class="bg-white p-6 rounded-2xl border border-[#E5E7EB] shadow-2xs flex flex-col sm:flex-row sm:items-center justify-between gap-4"
    >
      <div>
        <h1 class="text-xl sm:text-2xl font-extrabold text-[#334155] tracking-tight">
          Thống kê AI &amp; Hệ thống
        </h1>
        <p class="text-xs sm:text-sm text-[#64748B] mt-1">
          Giám sát tổng quan hệ thống, dung lượng lưu trữ, tác vụ nền, phân tích AI và nhật ký truy vấn.
        </p>
      </div>

      <div class="flex flex-wrap items-center gap-2.5">
        <select
          v-model.number="days"
          aria-label="Khoảng thời gian thống kê (days)"
          class="px-3 py-2 rounded-xl border border-[#E5E7EB] bg-[#F8FAFC] text-xs font-semibold text-[#334155] focus:outline-none focus:ring-2 focus:ring-[#7C3AED]"
        >
          <option :value="7">7 ngày qua</option>
          <option :value="30">30 ngày qua</option>
          <option :value="90">90 ngày qua</option>
        </select>

        <select
          v-model.number="topLimit"
          aria-label="Số lượng Top Users (limit)"
          class="px-3 py-2 rounded-xl border border-[#E5E7EB] bg-[#F8FAFC] text-xs font-semibold text-[#334155] focus:outline-none focus:ring-2 focus:ring-[#7C3AED]"
        >
          <option :value="5">Top 5 người dùng</option>
          <option :value="10">Top 10 người dùng</option>
          <option :value="20">Top 20 người dùng</option>
        </select>

        <Badge :variant="systemStatusBadge.variant">{{ systemStatusBadge.text }}</Badge>
      </div>
    </div>

    <!-- Overview error banner (does not hide other sections) -->
    <Card
      v-if="isOverviewError && !isOverviewLoading"
      class="p-4 flex flex-col sm:flex-row sm:items-center justify-between gap-3 border-red-200 bg-red-50/40"
    >
      <div class="flex items-center gap-3">
        <AlertCircle class="w-5 h-5 text-[#EF4444] shrink-0" />
        <div>
          <p class="text-sm font-bold text-[#334155]">Không thể tải số liệu tổng quan người dùng</p>
          <p class="text-xs text-[#64748B]">Các biểu đồ khác vẫn hiển thị bình thường.</p>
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
      <Card v-else-if="isAiError" class="border-red-200 bg-red-50/40 space-y-2">
        <p class="text-xs font-bold text-[#334155]">Lỗi tải yêu cầu AI</p>
        <Button variant="outline" size="sm" @click="refetchAi()">Thử lại</Button>
      </Card>
      <Card v-else-if="ai" class="flex items-center justify-between">
        <div>
          <p class="text-xs text-[#64748B] font-semibold">
            Tổng yêu cầu AI ({{ days }} ngày)
          </p>
          <p class="text-2xl font-mono font-extrabold text-[#334155] mt-1 tabular-nums">
            {{ ai.total_requests.toLocaleString() }}
          </p>
          <p class="text-[11px] text-[#94A3B8] mt-0.5">
            Người dùng hoạt động: {{ overview ? `${overview.active_users}/${overview.total_users}` : '—' }}
          </p>
        </div>
        <Cpu class="w-8 h-8 text-[#6D28D9] shrink-0" :stroke-width="2.2" />
      </Card>

      <Card v-if="isAiLoading" class="space-y-2">
        <Skeleton class-name="h-4 w-32" />
        <Skeleton class-name="h-8 w-24" />
        <Skeleton class-name="h-3 w-28" />
      </Card>
      <Card v-else-if="isAiError" class="border-red-200 bg-red-50/40 space-y-2">
        <p class="text-xs font-bold text-[#334155]">Lỗi tải lượng Tokens</p>
        <Button variant="outline" size="sm" @click="refetchAi()">Thử lại</Button>
      </Card>
      <Card v-else-if="ai" class="flex items-center justify-between">
        <div>
          <p class="text-xs text-[#64748B] font-semibold">Tổng Tokens tiêu thụ</p>
          <p class="text-2xl font-mono font-extrabold text-[#334155] mt-1 tabular-nums">
            {{ (ai.total_tokens / 1000).toFixed(0) }}k
          </p>
          <p class="text-[11px] text-[#94A3B8] mt-0.5">
            Độ trễ TB: {{ ai.average_latency_ms }}ms
          </p>
        </div>
        <Activity class="w-8 h-8 text-indigo-700 shrink-0" :stroke-width="2.2" />
      </Card>

      <Card v-if="isAiLoading" class="space-y-2">
        <Skeleton class-name="h-4 w-32" />
        <Skeleton class-name="h-8 w-24" />
        <Skeleton class-name="h-3 w-28" />
      </Card>
      <Card v-else-if="isAiError" class="border-red-200 bg-red-50/40 space-y-2">
        <p class="text-xs font-bold text-[#334155]">Lỗi tải chi phí AI</p>
        <Button variant="outline" size="sm" @click="refetchAi()">Thử lại</Button>
      </Card>
      <Card v-else-if="ai" class="flex items-center justify-between">
        <div>
          <p class="text-xs text-[#64748B] font-semibold">Chi phí ước tính</p>
          <p class="text-2xl font-mono font-extrabold text-emerald-600 mt-1 tabular-nums">
            ${{ ai.estimated_cost }}
          </p>
          <p class="text-[11px] text-[#94A3B8] mt-0.5">
            Chunks đã nhúng: {{ overview ? `${overview.embedded_chunks}/${overview.total_chunks}` : '—' }}
          </p>
        </div>
        <DollarSign class="w-8 h-8 text-emerald-700 shrink-0" :stroke-width="2.2" />
      </Card>

      <Card v-if="isStorageLoading" class="space-y-2">
        <Skeleton class-name="h-4 w-32" />
        <Skeleton class-name="h-8 w-24" />
        <Skeleton class-name="h-3 w-28" />
      </Card>
      <Card v-else-if="isStorageError" class="border-red-200 bg-red-50/40 space-y-2">
        <p class="text-xs font-bold text-[#334155]">Lỗi tải dung lượng</p>
        <Button variant="outline" size="sm" @click="refetchStorage()">Thử lại</Button>
      </Card>
      <Card v-else-if="storage" class="flex items-center justify-between">
        <div>
          <p class="text-xs text-[#64748B] font-semibold">Dung lượng lưu trữ</p>
          <p class="text-2xl font-mono font-extrabold text-[#334155] mt-1 tabular-nums">
            {{ (storage.total_bytes / (1024 * 1024)).toFixed(0) }} MB
          </p>
          <p class="text-[11px] text-[#94A3B8] mt-0.5">
            Tổng tài liệu: {{ storage.total_documents }}
          </p>
        </div>
        <Database class="w-8 h-8 text-amber-700 shrink-0" :stroke-width="2.2" />
      </Card>
    </div>

    <!-- Feature Breakdown & System Jobs Bento Cards -->
    <div class="grid grid-cols-1 lg:grid-cols-2 gap-6">
      <Card class="space-y-4">
        <h2 class="text-base font-extrabold text-[#334155] flex items-center gap-2">
          <BarChart3 class="w-5 h-5 text-[#6D28D9]" :stroke-width="2.2" />
          Mức tiêu thụ AI theo tính năng &amp; mô hình
        </h2>

        <div v-if="isAiLoading" class="space-y-3">
          <Skeleton v-for="n in 3" :key="n" class-name="h-16 w-full rounded-xl" />
        </div>
        <div
          v-else-if="isAiError"
          class="p-6 text-center space-y-2.5 rounded-xl border border-red-200 bg-red-50/40"
        >
          <AlertCircle class="w-7 h-7 text-[#EF4444] mx-auto" />
          <p class="text-xs font-bold text-[#334155]">Không thể tải phân tích tiêu thụ AI</p>
          <Button variant="outline" size="sm" @click="refetchAi()">Thử tải lại</Button>
        </div>
        <p v-else-if="!ai || ai.by_feature.length === 0" class="text-xs text-[#64748B] py-4 text-center">
          Chưa có dữ liệu tiêu thụ AI trong khoảng thời gian đã chọn.
        </p>
        <template v-else>
          <div class="space-y-3">
            <div
              v-for="f in ai.by_feature"
              :key="f.feature"
              class="p-3.5 rounded-xl border border-[#E5E7EB] space-y-2"
            >
              <div class="flex justify-between items-center text-xs">
                <span class="font-mono font-bold text-[#334155] uppercase">
                  {{ f.feature }}
                </span>
                <Badge variant="lavender">{{ f.total_requests }} requests</Badge>
              </div>
              <div class="w-full h-1.5 bg-[#E5E7EB] rounded-full overflow-hidden">
                <div
                  class="h-full bg-[#7C3AED] rounded-full"
                  :style="{ width: `${getFeaturePct(f.total_tokens)}%` }"
                />
              </div>
              <div class="flex justify-between items-center text-xs font-mono text-[#64748B] tabular-nums">
                <span>
                  {{ f.total_tokens.toLocaleString() }} tokens ({{ getFeaturePct(f.total_tokens) }}%) • ${{ f.estimated_cost }}
                </span>
                <span>Độ trễ TB: {{ f.average_latency_ms }}ms</span>
              </div>
            </div>
          </div>

          <div
            v-if="ai.by_model.length > 0"
            class="pt-2 border-t border-[#E5E7EB] flex flex-wrap items-center justify-between gap-2 text-xs text-[#64748B]"
          >
            <span>
              Mô hình chính:
              <strong class="font-mono text-[#334155]">{{ ai.by_model[0].model_name }}</strong>
            </span>
            <span>
              Tỷ lệ thành công:{{ ' ' }}
              <strong class="text-emerald-600">{{ successRequestsCount }}</strong>{{ ' ' }}
              / {{ ai.total_requests }}
            </span>
          </div>
        </template>
      </Card>

      <Card class="space-y-4">
        <h2 class="text-base font-extrabold text-[#334155] flex items-center gap-2">
          <Server class="w-5 h-5 text-[#6D28D9]" :stroke-width="2.2" />
          Tác vụ nền &amp; Lưu trữ hệ thống
        </h2>

        <div v-if="isJobsLoading" class="space-y-2">
          <Skeleton class-name="h-28 w-full rounded-xl" />
        </div>
        <div
          v-else-if="isJobsError"
          class="p-5 text-center space-y-2 rounded-xl border border-red-200 bg-red-50/40"
        >
          <p class="text-xs font-bold text-[#334155]">Không thể tải thông số tác vụ nền</p>
          <Button variant="outline" size="sm" @click="refetchJobs()">Thử tải lại</Button>
        </div>
        <div
          v-else-if="jobs"
          class="bg-[#F8FAFC] border border-[#E5E7EB] p-4 rounded-xl space-y-2.5 text-xs text-[#334155]"
        >
          <div class="flex justify-between items-center">
            <span class="text-[#64748B]">Trạng thái Worker:</span>
            <Badge variant="success">{{ jobs.worker_status }}</Badge>
          </div>
          <div class="flex justify-between font-mono tabular-nums">
            <span class="text-[#64748B] font-sans">Tổng công việc ({{ jobs.days }} ngày):</span>
            <span class="font-bold">{{ jobs.total_jobs }}</span>
          </div>
          <div class="flex justify-between font-mono tabular-nums">
            <span class="text-[#64748B] font-sans">Hoàn thành / Đang chạy / Hàng đợi:</span>
            <span class="font-bold text-emerald-600">
              {{ jobs.completed_jobs }} / {{ jobs.running_jobs }} / {{ jobs.queued_jobs }}
            </span>
          </div>
          <div class="flex justify-between font-mono tabular-nums">
            <span class="text-[#64748B] font-sans">Thất bại (Tỷ lệ lỗi):</span>
            <span class="font-bold text-red-600">
              {{ jobs.failed_jobs }} ({{ jobs.failure_rate }}%)
            </span>
          </div>
        </div>

        <!-- Storage breakdown by status -->
        <div v-if="isStorageLoading" class="grid grid-cols-3 gap-2 pt-1">
          <Skeleton v-for="n in 3" :key="n" class-name="h-14 w-full rounded-xl" />
        </div>
        <div
          v-else-if="isStorageError"
          class="p-4 text-center space-y-2 rounded-xl border border-red-200 bg-red-50/40"
        >
          <p class="text-xs font-bold text-[#334155]">Không thể tải phân bổ trạng thái lưu trữ</p>
          <Button variant="outline" size="sm" @click="refetchStorage()">Thử tải lại</Button>
        </div>
        <div v-else-if="storage" class="grid grid-cols-3 gap-2 pt-1">
          <div
            v-for="st in storage.by_status"
            :key="st.status"
            class="p-2.5 rounded-xl bg-[#F8FAFC] border border-[#E5E7EB] text-center"
          >
            <span class="text-[11px] font-mono uppercase text-[#64748B] block">
              {{ st.status }}
            </span>
            <span class="text-sm font-extrabold text-[#334155] font-mono">
              {{ st.count }} tài liệu
            </span>
          </div>
        </div>
      </Card>
    </div>

    <!-- Top AI Users & Top Storage Users -->
    <div class="grid grid-cols-1 lg:grid-cols-2 gap-6">
      <Card class="space-y-3">
        <h2 class="text-sm sm:text-base font-extrabold text-[#334155] flex items-center gap-2">
          <Users class="w-4.5 h-4.5 text-[#7C3AED]" />
          Người dùng sử dụng AI nhiều nhất
        </h2>
        <div v-if="isTopAiLoading" class="space-y-2">
          <Skeleton v-for="n in 3" :key="n" class-name="h-12 w-full rounded-xl" />
        </div>
        <div
          v-else-if="isTopAiError"
          class="p-4 text-center space-y-2 rounded-xl border border-red-200 bg-red-50/40"
        >
          <p class="text-xs font-bold text-[#334155]">Không thể tải danh sách người dùng AI</p>
          <Button variant="outline" size="sm" @click="refetchTopAi()">Thử tải lại</Button>
        </div>
        <p v-else-if="topAiUsers.length === 0" class="text-xs text-[#64748B] py-4 text-center">
          Chưa có dữ liệu sử dụng AI trong khoảng thời gian này.
        </p>
        <div v-else class="space-y-2">
          <div
            v-for="u in topAiUsers"
            :key="u.user_id"
            class="p-3 rounded-xl bg-[#F8FAFC] border border-[#E5E7EB] flex items-center justify-between text-xs"
          >
            <div>
              <p class="font-bold text-[#334155]">{{ u.full_name }}</p>
              <p class="font-mono text-[#64748B]">{{ u.email }}</p>
            </div>
            <div class="text-right font-mono">
              <span class="font-bold text-[#7C3AED] block">
                {{ u.total_requests }} requests ({{ u.total_tokens.toLocaleString() }} tokens)
              </span>
              <span class="text-[#64748B]">${{ u.estimated_cost }}</span>
            </div>
          </div>
        </div>
      </Card>

      <Card class="space-y-3">
        <h2 class="text-sm sm:text-base font-extrabold text-[#334155] flex items-center gap-2">
          <FileText class="w-4.5 h-4.5 text-[#7C3AED]" />
          Người dùng lưu trữ nhiều nhất
        </h2>
        <div v-if="isTopStorageLoading" class="space-y-2">
          <Skeleton v-for="n in 3" :key="n" class-name="h-12 w-full rounded-xl" />
        </div>
        <div
          v-else-if="isTopStorageError"
          class="p-4 text-center space-y-2 rounded-xl border border-red-200 bg-red-50/40"
        >
          <p class="text-xs font-bold text-[#334155]">Không thể tải danh sách lưu trữ</p>
          <Button variant="outline" size="sm" @click="refetchTopStorage()">Thử tải lại</Button>
        </div>
        <p v-else-if="topStorageUsers.length === 0" class="text-xs text-[#64748B] py-4 text-center">
          Chưa có người dùng nào lưu trữ tài liệu.
        </p>
        <div v-else class="space-y-2">
          <div
            v-for="u in topStorageUsers"
            :key="u.user_id"
            class="p-3 rounded-xl bg-[#F8FAFC] border border-[#E5E7EB] flex items-center justify-between text-xs"
          >
            <div>
              <p class="font-bold text-[#334155]">{{ u.full_name }}</p>
              <p class="font-mono text-[#64748B]">{{ u.email }}</p>
            </div>
            <div class="text-right font-mono">
              <span class="font-bold text-[#334155] block">
                {{ (u.total_bytes / (1024 * 1024)).toFixed(1) }} MB
              </span>
              <span class="text-[#64748B]">{{ u.document_count }} tài liệu</span>
            </div>
          </div>
        </div>
      </Card>
    </div>

    <!-- AI Telemetry Logs Table -->
    <Card class="space-y-4">
      <div
        class="flex flex-col lg:flex-row lg:items-center justify-between gap-3 pb-3 border-b border-[#E5E7EB]"
      >
        <div>
          <h2 class="text-base font-extrabold text-[#334155]">
            Nhật ký truy vấn AI (Telemetry Logs)
          </h2>
          <p class="text-xs text-[#64748B]">
            Lịch sử chi tiết các lệnh gọi LLM, độ trễ và trạng thái xử lý.
          </p>
        </div>

        <div class="flex flex-wrap items-center gap-2">
          <select
            aria-label="Lọc nhật ký theo tính năng"
            :value="logFeature"
            class="px-3 py-1.5 rounded-xl border border-[#E5E7EB] bg-[#F8FAFC] text-xs font-medium text-[#334155]"
            @change="handleLogFeatureChange"
          >
            <option value="">Mọi tính năng</option>
            <option value="rag_chat">rag_chat</option>
            <option value="question_generation">question_generation</option>
            <option value="document_summarization">document_summarization</option>
          </select>

          <select
            aria-label="Lọc nhật ký theo trạng thái"
            :value="logStatus"
            class="px-3 py-1.5 rounded-xl border border-[#E5E7EB] bg-[#F8FAFC] text-xs font-medium text-[#334155]"
            @change="handleLogStatusChange"
          >
            <option value="">Mọi trạng thái</option>
            <option value="success">Thành công (success)</option>
            <option value="failed">Thất bại (failed)</option>
          </select>

          <div class="w-44">
            <Input
              placeholder="Lọc theo user_id..."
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
        class="p-6 text-center space-y-2 rounded-xl border border-red-200 bg-red-50/40"
      >
        <p class="text-xs font-bold text-[#334155]">Không thể tải nhật ký truy vấn AI</p>
        <Button variant="outline" size="sm" @click="refetchLogs()">Thử tải lại</Button>
      </div>
      <p
        v-else-if="logs.length === 0"
        class="text-xs text-[#64748B] text-center py-6"
      >
        Không có bản ghi nhật ký AI nào khớp với bộ lọc hiện tại.
      </p>
      <template v-else>
        <div class="overflow-x-auto">
          <table class="w-full text-left border-collapse text-xs">
            <thead>
              <tr class="border-b border-[#E5E7EB] text-[#64748B]">
                <th class="py-2.5 px-3 font-semibold">Thời gian</th>
                <th class="py-2.5 px-3 font-semibold">Tính năng</th>
                <th class="py-2.5 px-3 font-semibold">Mô hình</th>
                <th class="py-2.5 px-3 font-semibold">Tokens</th>
                <th class="py-2.5 px-3 font-semibold">Độ trễ</th>
                <th class="py-2.5 px-3 font-semibold">Chi phí</th>
                <th class="py-2.5 px-3 font-semibold">Trạng thái</th>
              </tr>
            </thead>
            <tbody class="divide-y divide-[#E5E7EB]">
              <tr v-for="log in logs" :key="log.id" class="hover:bg-[#F8FAFC]">
                <td class="py-2.5 px-3 font-mono text-[#64748B]">
                  {{ new Date(log.created_at).toLocaleString('vi-VN') }}
                </td>
                <td class="py-2.5 px-3 font-mono font-bold text-[#334155]">
                  {{ log.feature }}
                </td>
                <td class="py-2.5 px-3 font-mono text-[#6D28D9]">
                  {{ log.model_name }}
                </td>
                <td class="py-2.5 px-3 font-mono">
                  {{ log.total_tokens }} ({{ log.prompt_tokens }}/{{ log.completion_tokens }})
                </td>
                <td class="py-2.5 px-3 font-mono">
                  {{ log.latency_ms ?? 0 }}ms
                </td>
                <td class="py-2.5 px-3 font-mono text-emerald-600">
                  ${{ log.estimated_cost }}
                </td>
                <td class="py-2.5 px-3">
                  <Badge :variant="log.request_status === 'success' ? 'success' : 'danger'">
                    {{ log.request_status }}
                  </Badge>
                </td>
              </tr>
            </tbody>
          </table>
        </div>

        <div class="pt-2 flex items-center justify-between text-xs text-[#64748B]">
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
