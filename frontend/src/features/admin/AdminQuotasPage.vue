<script setup lang="ts">
import { computed, ref, watch } from 'vue';
import { Save, Sliders, AlertCircle, RefreshCw, RotateCcw } from 'lucide-vue-next';
import Card from '../../components/ui/Card.vue';
import Button from '../../components/ui/Button.vue';
import Badge from '../../components/ui/Badge.vue';
import Input from '../../components/ui/Input.vue';
import Skeleton from '../../components/ui/Skeleton.vue';
import { useUIStore } from '../../stores/ui';
import type { QuotaPolicyData } from '../../types/admin';
import {
  isQuotaDraftDirty,
  toQuotaDraftStrings,
  validateQuotaDraft,
  type QuotaDraftStrings,
} from './adminUtils';
import { useQuotaPolicies, useUpdateQuotaPolicy } from './composables';

const uiStore = useUIStore();

const {
  data: aiQuotas,
  isLoading,
  isError,
  refetch,
} = useQuotaPolicies();

const updatePolicyMutation = useUpdateQuotaPolicy();

const originals = ref<Record<string, QuotaPolicyData>>({});
const drafts = ref<Record<string, QuotaDraftStrings>>({});
const savingPlanCode = ref<string | null>(null);

watch(
  aiQuotas,
  (aiList) => {
    const source = aiList || [];
    const nextOriginals: Record<string, QuotaPolicyData> = {};
    const nextDrafts: Record<string, QuotaDraftStrings> = {};
    source.forEach((p) => {
      nextOriginals[p.plan_code] = p;
      nextDrafts[p.plan_code] = toQuotaDraftStrings(p);
    });
    originals.value = nextOriginals;
    drafts.value = nextDrafts;
  },
  { immediate: true },
);

const policies = computed(() => Object.values(originals.value));

const getDraft = (planCode: string): QuotaDraftStrings =>
  drafts.value[planCode] ?? {
    request_limit_per_day: '',
    token_limit_per_day: '',
    warning_threshold_percent: '',
  };

const validationsByPlan = computed(() => {
  const map: Record<string, ReturnType<typeof validateQuotaDraft>> = {};
  for (const policy of policies.value) {
    map[policy.plan_code] = validateQuotaDraft(getDraft(policy.plan_code));
  }
  return map;
});

const handleFieldChange = (
  planCode: string,
  field: keyof QuotaDraftStrings,
  rawValue: string | number,
) => {
  const current = getDraft(planCode);
  drafts.value = {
    ...drafts.value,
    [planCode]: {
      ...current,
      [field]: String(rawValue),
    },
  };
};

const handleResetDraft = (planCode: string) => {
  const original = originals.value[planCode];
  if (!original) return;
  drafts.value = {
    ...drafts.value,
    [planCode]: toQuotaDraftStrings(original),
  };
};

const handleSavePolicy = (planCode: string) => {
  const validation = validationsByPlan.value[planCode];
  if (!validation || !validation.valid || !validation.payload) return;

  const payload = validation.payload;
  savingPlanCode.value = planCode;

  updatePolicyMutation.mutate(
    { planCode, payload },
    {
      onSuccess: () => {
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
      onSettled: () => {
        if (savingPlanCode.value === planCode) {
          savingPlanCode.value = null;
        }
      },
    },
  );
};
</script>

<template>
  <div class="space-y-6">
    <div
      class="bg-surface p-6 rounded-2xl border border-border shadow-[var(--elevation-card)] flex flex-col sm:flex-row sm:items-center justify-between gap-4"
    >
      <div>
        <h1 class="text-xl sm:text-2xl font-extrabold text-text-primary">
          Chính sách Hạn ngạch AI
        </h1>
        <p class="text-xs sm:text-sm text-text-secondary mt-0.5">
          Quy định số lượt gọi mô hình ngôn ngữ lớn (LLM), giới hạn token hàng ngày và ngưỡng cảnh báo cho từng gói cước.
        </p>
      </div>
      <Badge variant="lavender">{{ policies.length }} gói dịch vụ</Badge>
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
      class="p-8 text-center space-y-3 border-error-border bg-error-container/50"
    >
      <AlertCircle class="w-10 h-10 text-error mx-auto" />
      <h2 class="text-base font-bold text-text-primary">
        Không thể tải chính sách hạn ngạch
      </h2>
      <p class="text-xs text-text-secondary">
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
      <Sliders class="w-10 h-10 text-primary-text mx-auto" />
      <h2 class="text-base font-bold text-text-primary">
        Chưa có cấu hình hạn ngạch nào
      </h2>
      <p class="text-xs text-text-secondary">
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
        <div class="flex items-center justify-between gap-2">
          <div class="flex items-center gap-2">
            <Badge :variant="p.plan_code === 'pro' ? 'primary' : 'neutral'">
              {{ p.plan_name }}
            </Badge>
            <Badge
              v-if="isQuotaDraftDirty(drafts[p.plan_code], p)"
              variant="warning"
            >
              Chưa lưu
            </Badge>
          </div>
          <span class="text-xs font-mono font-bold text-primary-text">
            {{ p.plan_code.toUpperCase() }}
          </span>
        </div>

        <div class="space-y-3">
          <Input
            label="Số lượt yêu cầu AI tối đa mỗi ngày"
            type="number"
            :min="1"
            :model-value="getDraft(p.plan_code).request_limit_per_day"
            :error="validationsByPlan[p.plan_code]?.errors.request_limit_per_day"
            @update:model-value="
              handleFieldChange(p.plan_code, 'request_limit_per_day', $event)
            "
          />

          <Input
            label="Giới hạn Token mỗi ngày"
            type="number"
            placeholder="Để trống nếu không giới hạn"
            helper-text="Để trống để áp dụng mức không giới hạn token theo ngày."
            :min="1000"
            :step="1000"
            :model-value="getDraft(p.plan_code).token_limit_per_day"
            :error="validationsByPlan[p.plan_code]?.errors.token_limit_per_day"
            @update:model-value="
              handleFieldChange(p.plan_code, 'token_limit_per_day', $event)
            "
          />

          <Input
            label="Ngưỡng cảnh báo sắp hết hạn mức (%)"
            type="number"
            :min="10"
            :max="100"
            :model-value="getDraft(p.plan_code).warning_threshold_percent"
            :error="validationsByPlan[p.plan_code]?.errors.warning_threshold_percent"
            @update:model-value="
              handleFieldChange(p.plan_code, 'warning_threshold_percent', $event)
            "
          />
        </div>

        <div
          class="pt-3 border-t border-border flex flex-wrap items-center justify-between gap-2 text-xs text-text-muted"
        >
          <span>
            Cập nhật bởi:
            <strong class="text-text-secondary">{{ p.updater_email || 'Admin' }}</strong>
          </span>

          <div class="flex items-center gap-2">
            <Button
              v-if="isQuotaDraftDirty(drafts[p.plan_code], p)"
              variant="ghost"
              size="sm"
              :disabled="savingPlanCode === p.plan_code"
              @click="handleResetDraft(p.plan_code)"
            >
              <template #leftIcon>
                <RotateCcw class="w-3.5 h-3.5" />
              </template>
              Hủy
            </Button>

            <Button
              variant="primary"
              size="sm"
              :disabled="
                !isQuotaDraftDirty(drafts[p.plan_code], p) ||
                !validationsByPlan[p.plan_code]?.valid ||
                (savingPlanCode !== null && savingPlanCode !== p.plan_code)
              "
              :is-loading="savingPlanCode === p.plan_code"
              @click="handleSavePolicy(p.plan_code)"
            >
              <template #leftIcon>
                <Save class="w-4 h-4" />
              </template>
              Lưu thay đổi
            </Button>
          </div>
        </div>
      </Card>
    </div>
  </div>
</template>
