<script setup lang="ts">
import { computed, ref, watch } from 'vue';
import { useQueryClient } from '@tanstack/vue-query';
import {
  Zap,
  Check,
  History,
  AlertCircle,
  Loader2,
  XCircle,
  CheckCircle2,
} from 'lucide-vue-next';
import Card from '../../components/ui/Card.vue';
import Button from '../../components/ui/Button.vue';
import Badge from '../../components/ui/Badge.vue';
import Modal from '../../components/ui/Modal.vue';
import Skeleton from '../../components/ui/Skeleton.vue';
import { useUIStore } from '../../stores/ui';
import type { PaymentQRData } from '../../types/payments';
import {
  useSubscriptionPlans,
  useCurrentSubscription,
  useSubscriptionHistory,
  useCancelSubscription,
  useCreatePaymentQr,
  usePaymentStatus,
} from './composables';
import type { SubscriptionPlanData } from '../../types';

const queryClient = useQueryClient();
const uiStore = useUIStore();

const {
  data: plansData,
  isLoading: isPlansLoading,
  isError: isPlansError,
  refetch: refetchPlans,
} = useSubscriptionPlans();
const {
  data: currentSub,
  isLoading: isSubLoading,
  isError: isSubError,
  refetch: refetchSub,
} = useCurrentSubscription();
const {
  data: historyListData,
  isLoading: isHistoryLoading,
} = useSubscriptionHistory();
const historyList = computed(() => historyListData.value ?? []);

const isPageLoading = computed(() => isSubLoading.value || isPlansLoading.value);
const isPageError = computed(() => isSubError.value || isPlansError.value);

const fallbackPlans: SubscriptionPlanData[] = [
  {
    code: 'free',
    name: 'Free',
    price_vnd: 0,
    duration_days: null,
    is_active: true,
    request_limit_per_day: 50,
    token_limit_per_day: 15000,
    question_gen_limit_per_day: 5,
    max_file_mb: 20,
    max_pages: 100,
    max_courses: 5,
    features: {},
  },
  {
    code: 'pro',
    name: 'Pro',
    price_vnd: 99000,
    duration_days: 30,
    is_active: true,
    request_limit_per_day: 300,
    token_limit_per_day: 80000,
    question_gen_limit_per_day: 50,
    max_file_mb: 50,
    max_pages: 500,
    max_courses: null,
    features: {},
  },
];

const freePlan = computed<SubscriptionPlanData>(
  () => plansData.value?.find((p) => p.code === 'free') ?? fallbackPlans[0]
);
const proPlan = computed<SubscriptionPlanData>(
  () => plansData.value?.find((p) => p.code === 'pro') ?? fallbackPlans[1]
);

const formatVnd = (amount: number) => amount.toLocaleString('vi-VN');
const formatCount = (n: number) => n.toLocaleString('vi-VN');

const handleRetryAll = () => {
  void refetchPlans();
  void refetchSub();
};

const cancelMutation = useCancelSubscription();
const createQrMutation = useCreatePaymentQr();

const isQrModalOpen = ref(false);
const qrData = ref<PaymentQRData | null>(null);

const { data: paymentStatusData } = usePaymentStatus(
  () => qrData.value?.payment_id || null,
  () => isQrModalOpen.value && Boolean(qrData.value?.payment_id)
);

const isProActive = computed(
  () =>
    currentSub.value?.plan_code === 'pro' && currentSub.value?.is_active !== false
);

// Khi trạng thái thanh toán hoàn tất hoặc thất bại: dừng polling (xử lý trong composable) và làm mới GET /subscriptions/current
watch([paymentStatusData, isQrModalOpen], ([statusData, modalOpen]) => {
  if (!statusData || !modalOpen) return;
  const status = statusData.status;

  if (status === 'completed' || status === 'paid') {
    uiStore.addToast({
      title: 'Thanh toán VietQR thành công!',
      description: 'Gói Nâng Cao (Pro) đã được kích hoạt cho tài khoản của bạn.',
      variant: 'success',
    });
    isQrModalOpen.value = false;
    qrData.value = null;
    queryClient.invalidateQueries({ queryKey: ['subscriptions', 'current'] });
    queryClient.invalidateQueries({ queryKey: ['subscriptions'] });
    queryClient.invalidateQueries({ queryKey: ['payments'] });
    queryClient.invalidateQueries({ queryKey: ['auth', 'me'] });
  } else if (
    status === 'failed' ||
    status === 'cancelled' ||
    status === 'expired'
  ) {
    uiStore.addToast({
      title: 'Giao dịch không thành công',
      description: 'Thanh toán đã bị hủy hoặc thất bại. Vui lòng tạo lại mã QR.',
      variant: 'error',
    });
  }
});

const handleOpenUpgradeQr = () => {
  createQrMutation.mutate(
    { plan_code: 'pro' },
    {
      onSuccess: (data) => {
        qrData.value = data;
        isQrModalOpen.value = true;
      },
      onError: () => {
        uiStore.addToast({
          title: 'Không thể khởi tạo mã VietQR',
          description: 'Đã xảy ra lỗi khi tạo mã thanh toán. Vui lòng thử lại.',
          variant: 'error',
        });
      },
    }
  );
};

const handleCancelSubscription = () => {
  cancelMutation.mutate(undefined, {
    onSuccess: () => {
      uiStore.addToast({
        title: 'Đã hủy gói Nâng Cao (Pro)',
        description: 'Tài khoản của bạn đã được chuyển về Gói Miễn Phí (Free).',
        variant: 'info',
      });
    },
    onError: () => {
      uiStore.addToast({
        title: 'Không thể hủy gói cước',
        description: 'Vui lòng thử lại sau.',
        variant: 'error',
      });
    },
  });
};
</script>

<template>
  <div class="space-y-6 max-w-6xl mx-auto">
    <!-- Header -->
    <div class="text-center py-4">
      <Badge variant="lavender" class="mb-2">
        Gói cước EduSense
      </Badge>
      <h1 class="text-2xl sm:text-3xl font-extrabold text-[#334155]">
        Nâng tầm trải nghiệm tự học
      </h1>
      <p class="text-xs sm:text-sm text-[#64748B] max-w-lg mx-auto mt-2">
        Mở khóa toàn bộ sức mạnh của trợ lý AI RAG, phân tích tài liệu chuyên sâu và sinh đề ôn thi chuẩn xác.
      </p>
    </div>

    <!-- State 1: Loading -->
    <div v-if="isPageLoading" class="grid grid-cols-1 md:grid-cols-2 gap-6">
      <Card class="p-8 space-y-4">
        <Skeleton class-name="h-6 w-40" />
        <Skeleton class-name="h-8 w-32" />
        <Skeleton class-name="h-24 w-full" />
        <Skeleton class-name="h-10 w-full rounded-xl" />
      </Card>
      <Card class="p-8 space-y-4">
        <Skeleton class-name="h-6 w-40" />
        <Skeleton class-name="h-8 w-32" />
        <Skeleton class-name="h-24 w-full" />
        <Skeleton class-name="h-10 w-full rounded-xl" />
      </Card>
    </div>

    <!-- State 2: Error -->
    <Card
      v-if="isPageError && !isPageLoading"
      class="p-8 text-center space-y-3 border-error-border bg-error-container/40"
    >
      <AlertCircle class="w-10 h-10 text-error mx-auto" />
      <h2 class="text-base font-bold text-text-primary">
        Không thể tải thông tin gói cước
      </h2>
      <p class="text-xs text-text-secondary">
        Đã xảy ra lỗi khi kiểm tra bảng giá và gói thuê bao hiện tại. Vui lòng thử lại.
      </p>
      <div>
        <Button variant="primary" size="sm" @click="handleRetryAll">
          Thử tải lại
        </Button>
      </div>
    </Card>

    <!-- Current Subscription Summary Banner -->
    <Card
      v-if="!isPageLoading && !isPageError && currentSub"
      class="p-5 bg-surface border border-border flex flex-col sm:flex-row sm:items-center justify-between gap-4"
    >
      <div class="space-y-1">
        <div class="flex items-center gap-2">
          <span class="text-xs font-semibold text-text-secondary">
            Gói hiện tại:
          </span>
          <Badge :variant="isProActive ? 'primary' : 'neutral'">
            {{ currentSub.plan_name }}
          </Badge>
          <Badge :variant="currentSub.is_active ? 'success' : 'warning'">
            {{ currentSub.status === 'active' ? 'Đang hoạt động' : currentSub.status }}
          </Badge>
        </div>
        <p class="text-xs text-text-secondary">
          {{
            isProActive
              ? `Còn lại ${currentSub.days_remaining} ngày sử dụng đặc quyền Pro.`
              : 'Bạn đang sử dụng Gói Miễn Phí (Free). Nâng cấp lên Pro bất kỳ lúc nào qua VietQR.'
          }}
        </p>
      </div>

      <Button
        v-if="isProActive"
        variant="outline"
        size="sm"
        :is-loading="cancelMutation.isPending.value"
        class="text-error border-error-border hover:bg-error-container/40"
        @click="handleCancelSubscription"
      >
        <template #leftIcon>
          <XCircle class="w-4 h-4 text-error" />
        </template>
        Hủy gói Pro
      </Button>
    </Card>

    <!-- Pricing Cards (rendered dynamically from GET /api/v1/subscriptions/plans) -->
    <div
      v-if="!isPageLoading && !isPageError"
      class="grid grid-cols-1 md:grid-cols-2 gap-6"
    >
      <!-- Free Plan -->
      <Card class="flex flex-col justify-between p-8">
        <div>
          <span class="text-xs font-semibold text-text-muted uppercase tracking-wider block mb-1">
            Học tập cơ bản
          </span>
          <h2 class="text-xl font-bold text-text-primary mb-2">
            Gói Miễn Phí ({{ freePlan.name }})
          </h2>
          <div class="text-2xl font-extrabold text-text-primary mb-6">
            {{ formatVnd(freePlan.price_vnd) }}
            <span class="text-sm font-normal text-text-muted">VNĐ / Không giới hạn</span>
          </div>

          <ul class="space-y-3 text-xs sm:text-sm text-text-primary mb-8">
            <li class="flex items-center gap-2.5">
              <Check class="w-5 h-5 text-emerald-700 shrink-0" :stroke-width="2.5" />
              <span>
                <strong>{{ formatCount(freePlan.request_limit_per_day) }} lượt</strong> AI mỗi ngày
                ({{ formatCount(freePlan.token_limit_per_day) }} tokens/ngày)
              </span>
            </li>
            <li class="flex items-center gap-2.5">
              <Check class="w-5 h-5 text-emerald-700 shrink-0" :stroke-width="2.5" />
              <span>
                Sinh bộ câu hỏi AI tối đa <strong>{{ freePlan.question_gen_limit_per_day }} lượt</strong>/ngày
              </span>
            </li>
            <li class="flex items-center gap-2.5">
              <Check class="w-5 h-5 text-emerald-700 shrink-0" :stroke-width="2.5" />
              <span>
                Upload tài liệu tối đa <strong>{{ freePlan.max_file_mb }} MB</strong> · {{ freePlan.max_pages }} trang
              </span>
            </li>
            <li class="flex items-center gap-2.5">
              <Check class="w-5 h-5 text-emerald-700 shrink-0" :stroke-width="2.5" />
              <span>
                Tối đa <strong>{{ freePlan.max_courses ?? 'Không giới hạn' }} môn học</strong> đang hoạt động
              </span>
            </li>
          </ul>
        </div>

        <Button variant="outline" class="w-full" disabled>
          {{ !isProActive ? 'Gói hiện tại của bạn' : 'Gói cơ bản' }}
        </Button>
      </Card>

      <!-- Pro Plan -->
      <Card class="flex flex-col justify-between p-8 border-2 border-primary relative shadow-md">
        <div class="absolute -top-3 right-6">
          <Badge variant="primary">Khuyên Dùng</Badge>
        </div>

        <div>
          <span class="text-xs font-semibold text-primary uppercase tracking-wider block mb-1">
            Tối đa hóa hiệu suất
          </span>
          <h2 class="text-xl font-bold text-text-primary mb-2">
            Gói Nâng Cao ({{ proPlan.name }})
          </h2>
          <div class="text-2xl font-extrabold text-primary mb-6">
            {{ formatVnd(proPlan.price_vnd) }}
            <span class="text-sm font-normal text-text-muted">
              VNĐ / {{ proPlan.duration_days ?? 30 }} ngày
            </span>
          </div>

          <ul class="space-y-3 text-xs sm:text-sm text-text-primary mb-8">
            <li class="flex items-center gap-2.5">
              <Check class="w-5 h-5 text-primary shrink-0" :stroke-width="2.5" />
              <span>
                <strong>{{ formatCount(proPlan.request_limit_per_day) }} lượt</strong> AI mỗi ngày
                ({{ formatCount(proPlan.token_limit_per_day) }} tokens/ngày)
              </span>
            </li>
            <li class="flex items-center gap-2.5">
              <Check class="w-5 h-5 text-primary shrink-0" :stroke-width="2.5" />
              <span>
                Sinh bộ câu hỏi AI lên tới <strong>{{ proPlan.question_gen_limit_per_day }} lượt</strong>/ngày
              </span>
            </li>
            <li class="flex items-center gap-2.5">
              <Check class="w-5 h-5 text-primary shrink-0" :stroke-width="2.5" />
              <span>
                Upload tài liệu tối đa <strong>{{ proPlan.max_file_mb }} MB</strong> · {{ proPlan.max_pages }} trang
              </span>
            </li>
            <li class="flex items-center gap-2.5">
              <Check class="w-5 h-5 text-primary shrink-0" :stroke-width="2.5" />
              <span>
                <strong>{{ proPlan.max_courses === null || proPlan.max_courses === undefined ? 'Không giới hạn' : `${proPlan.max_courses}` }}</strong> môn học đang hoạt động
              </span>
            </li>
            <li class="flex items-center gap-2.5">
              <Check class="w-5 h-5 text-primary shrink-0" :stroke-width="2.5" />
              <span>Chấm tự luận AI Rubric chuyên sâu &amp; thanh toán VietQR tự động kích hoạt</span>
            </li>
          </ul>
        </div>

        <Button
          v-if="isProActive"
          variant="secondary"
          class="w-full"
          disabled
        >
          <template #leftIcon>
            <CheckCircle2 class="w-5 h-5 text-emerald-600" />
          </template>
          Đang sử dụng Gói Pro ({{ currentSub?.days_remaining ?? proPlan.duration_days ?? 30 }} ngày còn lại)
        </Button>
        <Button
          v-else
          variant="primary"
          class="w-full"
          :is-loading="createQrMutation.isPending.value"
          @click="handleOpenUpgradeQr"
        >
          <template #leftIcon>
            <Zap class="w-5 h-5" :stroke-width="2.2" />
          </template>
          Nâng cấp ngay ({{ formatVnd(proPlan.price_vnd) }} VNĐ)
        </Button>
      </Card>
    </div>

    <!-- Subscription History -->
    <Card class="p-6 space-y-4">
      <div class="flex items-center gap-2 pb-3 border-b border-[#E5E7EB]">
        <History class="w-5 h-5 text-[#7C3AED]" />
        <h2 class="text-base font-bold text-[#334155]">Lịch sử gói cước</h2>
      </div>

      <div v-if="isHistoryLoading" class="space-y-2">
        <Skeleton class-name="h-10 w-full rounded-xl" />
        <Skeleton class-name="h-10 w-full rounded-xl" />
      </div>
      <p
        v-else-if="historyList.length === 0"
        class="text-xs text-[#64748B] text-center py-4"
      >
        Chưa có lịch sử thay đổi gói cước nào.
      </p>
      <div v-else class="overflow-x-auto">
        <table class="w-full text-left border-collapse text-xs">
          <thead>
            <tr class="border-b border-[#E5E7EB] text-[#64748B]">
              <th class="py-2.5 px-3 font-semibold">Tên gói</th>
              <th class="py-2.5 px-3 font-semibold">Mã gói</th>
              <th class="py-2.5 px-3 font-semibold">Ngày bắt đầu</th>
              <th class="py-2.5 px-3 font-semibold">Ngày kết thúc</th>
              <th class="py-2.5 px-3 font-semibold">Trạng thái</th>
            </tr>
          </thead>
          <tbody class="divide-y divide-[#E5E7EB]">
            <tr
              v-for="item in historyList"
              :key="item.id"
              class="hover:bg-[#F8FAFC]"
            >
              <td class="py-3 px-3 font-bold text-[#334155]">
                {{ item.plan_name }}
              </td>
              <td class="py-3 px-3 font-mono uppercase text-[#6D28D9]">
                {{ item.plan_code }}
              </td>
              <td class="py-3 px-3 font-mono text-[#64748B]">
                {{
                  item.starts_at
                    ? new Date(item.starts_at).toLocaleDateString('vi-VN')
                    : '—'
                }}
              </td>
              <td class="py-3 px-3 font-mono text-[#64748B]">
                {{
                  item.ends_at
                    ? new Date(item.ends_at).toLocaleDateString('vi-VN')
                    : 'Không giới hạn'
                }}
              </td>
              <td class="py-3 px-3">
                <Badge :variant="item.is_active ? 'success' : item.status === 'pending' ? 'warning' : 'neutral'">
                  {{
                    item.status === 'active'
                      ? 'Hoạt động'
                      : item.status === 'pending'
                        ? 'Đang chờ'
                        : item.status === 'cancelled'
                          ? 'Đã hủy'
                          : item.status === 'expired'
                            ? 'Hết hạn'
                            : item.status
                  }}
                </Badge>
              </td>
            </tr>
          </tbody>
        </table>
      </div>
    </Card>

    <!-- Payment QR Modal -->
    <Modal
      :is-open="isQrModalOpen"
      title="Quét mã VietQR để nâng cấp Gói Pro"
      @close="isQrModalOpen = false"
    >
      <div v-if="qrData" class="text-center space-y-4">
        <div class="p-4 bg-white rounded-2xl border border-[#E5E7EB] inline-block shadow-2xs">
          <img
            :src="qrData.qr_url"
            alt="Mã QR thanh toán VietQR"
            class="w-56 h-56 mx-auto object-contain rounded-xl"
          />
        </div>

        <div class="bg-[#F3F4F6] p-4 rounded-xl text-left text-xs space-y-2.5">
          <div class="flex justify-between">
            <span class="text-[#64748B]">Ngân hàng:</span>
            <span class="font-semibold text-[#334155]">{{ qrData.bank_name }}</span>
          </div>
          <div class="flex justify-between">
            <span class="text-[#64748B]">Số tài khoản:</span>
            <span class="font-mono font-semibold text-[#334155]">
              {{ qrData.account_number }}
            </span>
          </div>
          <div class="flex justify-between">
            <span class="text-[#64748B]">Số tiền:</span>
            <span class="font-mono font-bold text-[#7C3AED]">
              {{ qrData.amount_vnd.toLocaleString('vi-VN') }} VNĐ
            </span>
          </div>
          <div class="flex justify-between">
            <span class="text-[#64748B]">Nội dung chuyển khoản:</span>
            <span class="font-mono font-bold text-[#334155]">
              {{ qrData.reference_code }}
            </span>
          </div>
        </div>

        <div
          class="flex items-center justify-center gap-2 text-xs font-medium text-[#7C3AED] bg-[#EDE9FE]/60 py-2.5 px-4 rounded-xl"
        >
          <Loader2 class="w-4 h-4 animate-spin" />
          <span>
            Đang kiểm tra trạng thái giao dịch tự động ({{
              paymentStatusData?.status || qrData.status
            }})...
          </span>
        </div>

        <p class="text-[11px] text-[#64748B]">
          Hệ thống sẽ tự động kích hoạt gói Pro ngay sau khi nhận được xác nhận từ cổng SePay.
        </p>
      </div>
    </Modal>
  </div>
</template>
