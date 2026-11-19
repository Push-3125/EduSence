<script setup lang="ts">
import { computed, ref, watch } from 'vue';
import { Save, Sliders, AlertCircle, RefreshCw } from 'lucide-vue-next';
import Card from '../../components/ui/Card.vue';
import Button from '../../components/ui/Button.vue';
import Badge from '../../components/ui/Badge.vue';
import Input from '../../components/ui/Input.vue';
import Skeleton from '../../components/ui/Skeleton.vue';
import { useUIStore } from '../../stores/ui';
import type { QuotaPolicyData } from '../../types/admin';
import {
  useQuotaPolicies,
  useQuotaPoliciesAlias,
  useUpdateQuotaPolicy,
  useUpdateQuotaPolicyAlias,
} from './composables';

const uiStore = useUIStore();

// Nối cả nhóm admin-ai-quotas (/admin/ai/quotas) và admin-quotas (/admin/quotas)
const {
  data: aiQuotas,
  isLoading,
  isError,
  refetch,
} = useQuotaPolicies();
const { data: aliasQuotas } = useQuotaPoliciesAlias();

const updatePolicyMutation = useUpdateQuotaPolicy();
const updateAliasMutation = useUpdateQuotaPolicyAlias();

const drafts = ref<Record<string, QuotaPolicyData>>({});

watch(
  [aiQuotas, aliasQuotas],
  ([aiList, aliasList]) => {
    const source = aiList || aliasList || [];
    const nextDrafts: Record<string, QuotaPolicyData> = {};
    source.forEach((p) => {
      nextDrafts[p.plan_code] = { ...p };
    });
    drafts.value = nextDrafts;
  },
  { immediate: true }
);

const policies = computed(() => Object.values(drafts.value));

const handleFieldChange = (
  planCode: string,
  field: 'request_limit_per_day' | 'token_limit_per_day' | 'warning_threshold_percent',
  rawValue: string | number
) => {
  const current = drafts.value[planCode];
  if (!current) return;
  drafts.value = {
    ...drafts.value,
    [planCode]: {
      ...current,
      [field]: Number(rawValue),
    },
  };
};

const handleSavePolicy = (planCode: string) => {
  const target = drafts.value[planCode];
  if (!target) return;

  const payload = {
    request_limit_per_day: Number(target.request_limit_per_day) || 20,
    token_limit_per_day:
      target.token_limit_per_day != null ? Number(target.token_limit_per_day) : null,
    warning_threshold_percent: Number(target.warning_threshold_percent) || 80,
  };

  updatePolicyMutation.mutate(
    { planCode, payload },
    {
      onSuccess: () => {
        updateAliasMutation.mutate({ planCode, payload });
        uiStore.addToast({
          title: 'Đã lưu chính sách hạn ngạch',
          description: `Hạn ngạch gói ${planCode.toUpperCase()} đã được cập nhật thành ${payload.request_limit_per_day} lượt/ngày.`,
          variant: 'success',
        });
      },
      onError: () => {
        uiStore.addToast({
          title: 'Không thể cập nhật hạn ngạch',
          description: 'Đã xảy ra lỗi khi lưu chính sách hạn mức. Vui lòng thử lại.',
          variant: 'error',
        });
      },
    }
  );
};
</script>

<template>
  <div class="space-y-6">
    <div
      class="bg-white p-6 rounded-2xl border border-[#E5E7EB] shadow-2xs flex flex-col sm:flex-row sm:items-center justify-between gap-4"
    >
      <div>
        <h1 class="text-xl sm:text-2xl font-extrabold text-[#334155]">
          Chính sách Hạn ngạch AI (Quotas)
        </h1>
        <p class="text-xs sm:text-sm text-[#64748B] mt-0.5">
          Quy định số lượt gọi mô hình ngôn ngữ lớn (LLM), giới hạn token hàng ngày và ngưỡng cảnh báo cho từng gói cước.
        </p>
      </div>
      <Badge variant="lavender">Quota Policies</Badge>
    </div>

    <!-- State 1: Loading -->
    <div v-if="isLoading" class="grid grid-cols-1 md:grid-cols-2 gap-6">
      <Card v-for="n in 2" :key="n" class="p-6 space-y-4">
        <div class="flex justify-between">
          <Skeleton class-name="h-5 w-32" />
          <Skeleton class-name="h-5 w-16" />
        </div>
        <Skeleton class-name="h-12 w-full rounded-xl" />
        <Skeleton class-name="h-12 w-full rounded-xl" />
        <Skeleton class-name="h-12 w-full rounded-xl" />
      </Card>
    </div>

    <!-- State 2: Error -->
    <Card
      v-if="isError && !isLoading"
      class="p-8 text-center space-y-3 border-red-200 bg-red-50/40"
    >
      <AlertCircle class="w-10 h-10 text-[#EF4444] mx-auto" />
      <h2 class="text-base font-bold text-[#334155]">
        Không thể tải chính sách hạn ngạch
      </h2>
      <p class="text-xs text-[#64748B]">
        Đã xảy ra lỗi khi tải cấu hình hạn ngạch AI. Vui lòng thử lại.
      </p>
      <div>
        <Button variant="primary" size="sm" @click="refetch()">
          <template #leftIcon>
            <RefreshCw class="w-4 h-4" />
          </template>
          Thử tải lại
        </Button>
      </div>
    </Card>

    <!-- State 3: Empty -->
    <Card
      v-if="!isLoading && !isError && policies.length === 0"
      class="p-10 text-center space-y-3"
    >
      <Sliders class="w-10 h-10 text-[#7C3AED] mx-auto" />
      <h2 class="text-base font-bold text-[#334155]">
        Chưa có cấu hình hạn ngạch nào
      </h2>
      <p class="text-xs text-[#64748B]">
        Hệ thống chưa ghi nhận chính sách hạn mức cho các gói cước.
      </p>
      <div>
        <Button variant="outline" size="sm" @click="refetch()">
          Tải lại dữ liệu
        </Button>
      </div>
    </Card>

    <!-- State 4: Quota Policy Cards -->
    <div
      v-if="!isLoading && !isError && policies.length > 0"
      class="grid grid-cols-1 md:grid-cols-2 gap-6"
    >
      <Card v-for="p in policies" :key="p.id" class="space-y-4">
        <div class="flex items-center justify-between">
          <Badge :variant="p.plan_code === 'pro' ? 'primary' : 'neutral'">
            {{ p.plan_name }}
          </Badge>
          <span class="text-xs font-mono font-bold text-[#7C3AED]">
            {{ p.plan_code.toUpperCase() }}
          </span>
        </div>

        <div class="space-y-3">
          <Input
            label="Số yêu cầu tối đa / ngày (request_limit_per_day)"
            type="number"
            :min="1"
            :model-value="String(p.request_limit_per_day)"
            @update:model-value="
              handleFieldChange(p.plan_code, 'request_limit_per_day', $event)
            "
          />

          <Input
            label="Giới hạn Token / ngày (token_limit_per_day)"
            type="number"
            :min="1000"
            :step="1000"
            :model-value="String(p.token_limit_per_day ?? 0)"
            @update:model-value="
              handleFieldChange(p.plan_code, 'token_limit_per_day', $event)
            "
          />

          <Input
            label="Ngưỡng cảnh báo % (warning_threshold_percent)"
            type="number"
            :min="10"
            :max="100"
            :model-value="String(p.warning_threshold_percent)"
            @update:model-value="
              handleFieldChange(p.plan_code, 'warning_threshold_percent', $event)
            "
          />
        </div>

        <div
          class="pt-2 border-t border-[#E5E7EB] flex items-center justify-between text-xs text-[#94A3B8]"
        >
          <span>
            Cập nhật bởi:
            <strong class="text-[#64748B]">{{ p.updater_email || 'Admin' }}</strong>
          </span>
          <Button
            variant="primary"
            size="sm"
            :is-loading="updatePolicyMutation.isPending.value"
            @click="handleSavePolicy(p.plan_code)"
          >
            <template #leftIcon>
              <Save class="w-4 h-4" />
            </template>
            Cập nhật
          </Button>
        </div>
      </Card>
    </div>
  </div>
</template>
