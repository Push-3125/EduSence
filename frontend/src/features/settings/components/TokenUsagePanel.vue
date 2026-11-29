<script setup lang="ts">
import { computed } from 'vue';
import { useQuery } from '@tanstack/vue-query';
import { Activity, AlertCircle, RotateCw } from 'lucide-vue-next';
import { getUsageSummary } from '../../../api/usage';
import Button from '../../../components/ui/Button.vue';
import Skeleton from '../../../components/ui/Skeleton.vue';
import {
  budgetBarTone,
  computeBudgetPercent,
  formatFeatureLabel,
  formatTokenCount,
  formatUsdCost,
} from '../usageFormat';

// Mounted only when the "Sử dụng AI" tab is active (lazy-load, Audit #45).
const { data, isLoading, isError, refetch, isFetching } = useQuery({
  queryKey: ['usage', 'summary', 30],
  queryFn: () => getUsageSummary(30),
  staleTime: 30_000,
});

const budgetPercent = computed(() =>
  data.value ? computeBudgetPercent(data.value.daily_tokens_used, data.value.daily_token_budget) : 0,
);
const barClass = computed(() => {
  const tone = budgetBarTone(budgetPercent.value);
  return tone === 'error' ? 'bg-error' : tone === 'warning' ? 'bg-warning' : 'bg-success';
});
const isEmpty = computed(() => (data.value?.total_requests ?? 0) === 0);
</script>

<template>
  <div class="space-y-6">
    <div class="flex items-center gap-3 pb-4 border-b border-border">
      <Activity class="w-6 h-6 text-primary-text" aria-hidden="true" />
      <div>
        <h2 class="text-base sm:text-lg font-bold text-text-primary">Sử dụng AI</h2>
        <p class="text-xs text-text-secondary">
          Theo dõi lượng token và chi phí ước tính trong {{ data?.window_days ?? 30 }} ngày gần nhất.
        </p>
      </div>
    </div>

    <div v-if="isLoading" class="space-y-4">
      <Skeleton class-name="h-20 w-full rounded-xl" />
      <Skeleton class-name="h-24 w-full rounded-xl" />
      <Skeleton class-name="h-40 w-full rounded-xl" />
    </div>

    <div v-else-if="isError" role="alert" class="p-6 text-center space-y-3 rounded-xl border border-error-border bg-error-container text-on-error-container">
      <AlertCircle class="w-8 h-8 mx-auto" aria-hidden="true" />
      <p class="text-sm font-semibold">Không thể tải thống kê sử dụng AI.</p>
      <Button variant="outline" size="sm" :is-loading="isFetching" @click="refetch()">
        <template #leftIcon>
          <RotateCw class="w-3.5 h-3.5" />
        </template>
        Thử lại
      </Button>
    </div>

    <template v-else-if="data">
      <!-- Daily budget -->
      <div class="p-4 rounded-xl bg-surface-container-low border border-border space-y-2.5">
        <div class="flex items-center justify-between gap-2 flex-wrap">
          <span class="text-xs font-bold text-text-primary">Token hôm nay</span>
          <span class="text-xs font-mono font-semibold text-text-secondary tabular-nums">
            {{ formatTokenCount(data.daily_tokens_used) }} / {{ formatTokenCount(data.daily_token_budget) }}
            ({{ budgetPercent }}%)
          </span>
        </div>
        <div
          class="h-2.5 w-full rounded-full bg-surface-container overflow-hidden"
          role="progressbar"
          :aria-valuenow="budgetPercent"
          aria-valuemin="0"
          aria-valuemax="100"
          aria-label="Mức sử dụng token trong ngày"
        >
          <div :class="`h-full rounded-full transition-all ${barClass}`" :style="{ width: `${budgetPercent}%` }" />
        </div>
      </div>

      <!-- Totals -->
      <div class="grid grid-cols-1 sm:grid-cols-3 gap-3">
        <div class="p-3.5 rounded-xl border border-border bg-surface">
          <p class="text-[11px] font-mono uppercase tracking-wider text-text-secondary">Lượt gọi</p>
          <p class="text-lg font-extrabold text-text-primary tabular-nums mt-1">{{ formatTokenCount(data.total_requests) }}</p>
        </div>
        <div class="p-3.5 rounded-xl border border-border bg-surface">
          <p class="text-[11px] font-mono uppercase tracking-wider text-text-secondary">
            Tổng token ({{ data.window_days }} ngày)
          </p>
          <p class="text-lg font-extrabold text-text-primary tabular-nums mt-1">{{ formatTokenCount(data.total_tokens) }}</p>
        </div>
        <div class="p-3.5 rounded-xl border border-border bg-surface">
          <p class="text-[11px] font-mono uppercase tracking-wider text-text-secondary">Chi phí ước tính</p>
          <p class="text-lg font-extrabold text-text-primary tabular-nums mt-1">{{ formatUsdCost(data.estimated_cost) }}</p>
        </div>
      </div>

      <p v-if="isEmpty" class="p-6 text-center text-xs text-text-muted rounded-xl border border-dashed border-border">
        Chưa có lượt sử dụng AI nào trong khoảng thời gian này.
      </p>

      <!-- By feature -->
      <div v-else class="space-y-2">
        <h3 class="text-sm font-bold text-text-primary">Theo tính năng</h3>
        <div class="overflow-x-auto rounded-xl border border-border">
          <table class="w-full text-xs">
            <thead class="bg-surface-container-low text-text-secondary">
              <tr>
                <th scope="col" class="text-left font-semibold px-3 py-2">Tính năng</th>
                <th scope="col" class="text-right font-semibold px-3 py-2">Lượt</th>
                <th scope="col" class="text-right font-semibold px-3 py-2">Token</th>
                <th scope="col" class="text-right font-semibold px-3 py-2">Chi phí</th>
              </tr>
            </thead>
            <tbody>
              <tr v-for="row in data.by_feature" :key="row.feature" class="border-t border-border">
                <td class="px-3 py-2 text-text-primary font-medium">{{ formatFeatureLabel(row.feature) }}</td>
                <td class="px-3 py-2 text-right tabular-nums">{{ formatTokenCount(row.total_requests) }}</td>
                <td class="px-3 py-2 text-right tabular-nums">{{ formatTokenCount(row.total_tokens) }}</td>
                <td class="px-3 py-2 text-right tabular-nums">{{ formatUsdCost(row.estimated_cost) }}</td>
              </tr>
            </tbody>
          </table>
        </div>
      </div>
    </template>
  </div>
</template>
