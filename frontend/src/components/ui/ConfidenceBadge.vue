<script setup lang="ts">
import { computed, onMounted, onUnmounted, ref, useId } from 'vue';
import { ChevronDown, ShieldAlert, ShieldCheck, ShieldQuestion, X } from 'lucide-vue-next';
import {
  getConfidenceBadgeMeta,
  type ConfidenceBreakdown,
  type ConfidenceLevel,
} from '../../utils/confidence';

const props = withDefaults(
  defineProps<{
    score?: number | null;
    level?: ConfidenceLevel | string | null;
    breakdown?: ConfidenceBreakdown | null;
    compact?: boolean;
    interactive?: boolean;
  }>(),
  {
    score: null,
    level: null,
    breakdown: null,
    compact: false,
    interactive: true,
  },
);

const popoverId = useId();
const rootRef = ref<HTMLElement | null>(null);
const isOpen = ref(false);

const meta = computed(() => getConfidenceBadgeMeta(props.score, props.level));

const hasDetails = computed(() => {
  if (!props.interactive || !props.breakdown) return false;
  return (
    typeof props.breakdown.retrieval_score === 'number' ||
    typeof props.breakdown.grounding_score === 'number'
  );
});

const badgeColorClass = computed(() => {
  if (!meta.value) return '';
  if (meta.value.level === 'high') {
    return 'bg-success-container text-on-success-container border-success-border';
  }
  if (meta.value.level === 'medium') {
    return 'bg-warning-container text-on-warning-container border-warning-border';
  }
  return 'bg-error-container text-on-error-container border-error-border';
});

const formatMetric = (val?: number | null) => {
  if (typeof val !== 'number' || Number.isNaN(val)) return '—';
  return `${(val * 100).toFixed(1)}% (${val.toFixed(3)})`;
};

const handleDocumentClick = (e: MouseEvent) => {
  if (isOpen.value && rootRef.value && !rootRef.value.contains(e.target as Node)) {
    isOpen.value = false;
  }
};

const handleKeydown = (e: KeyboardEvent) => {
  if (e.key === 'Escape' && isOpen.value) {
    isOpen.value = false;
  }
};

onMounted(() => {
  document.addEventListener('mousedown', handleDocumentClick);
  document.addEventListener('keydown', handleKeydown);
});

onUnmounted(() => {
  document.removeEventListener('mousedown', handleDocumentClick);
  document.removeEventListener('keydown', handleKeydown);
});
</script>

<template>
  <div v-if="meta" ref="rootRef" class="relative inline-flex items-center">
    <button
      v-if="hasDetails"
      type="button"
      data-testid="confidence-badge"
      :data-confidence-level="meta.level"
      :aria-expanded="isOpen"
      :aria-controls="popoverId"
      :class="`inline-flex items-center gap-1 px-2.5 py-0.5 rounded-full text-[11px] font-bold tracking-tight tabular-nums border cursor-pointer transition-opacity hover:opacity-90 focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-primary ${badgeColorClass}`"
      @click.stop="isOpen = !isOpen"
    >
      <ShieldCheck v-if="meta.level === 'high'" class="w-3 h-3 shrink-0" aria-hidden="true" />
      <ShieldQuestion
        v-else-if="meta.level === 'medium'"
        class="w-3 h-3 shrink-0"
        aria-hidden="true"
      />
      <ShieldAlert v-else class="w-3 h-3 shrink-0" aria-hidden="true" />
      <span>
        {{
          compact
            ? `${meta.shortLabel}${meta.formattedPercent ? ` • ${meta.formattedPercent}` : ''}`
            : meta.label
        }}
      </span>
      <ChevronDown class="w-3 h-3 shrink-0 opacity-80" aria-hidden="true" />
    </button>

    <span
      v-else
      data-testid="confidence-badge"
      :data-confidence-level="meta.level"
      :class="`inline-flex items-center gap-1 px-2.5 py-0.5 rounded-full text-[11px] font-bold tracking-tight tabular-nums border ${badgeColorClass}`"
    >
      <ShieldCheck v-if="meta.level === 'high'" class="w-3 h-3 shrink-0" aria-hidden="true" />
      <ShieldQuestion
        v-else-if="meta.level === 'medium'"
        class="w-3 h-3 shrink-0"
        aria-hidden="true"
      />
      <ShieldAlert v-else class="w-3 h-3 shrink-0" aria-hidden="true" />
      <span>
        {{
          compact
            ? `${meta.shortLabel}${meta.formattedPercent ? ` • ${meta.formattedPercent}` : ''}`
            : meta.label
        }}
      </span>
    </span>

    <div
      v-if="isOpen && breakdown"
      :id="popoverId"
      data-testid="confidence-breakdown-popover"
      role="region"
      aria-label="Chi tiết công thức độ tin cậy Dense Embedding"
      class="absolute left-0 bottom-full mb-1.5 w-72 max-w-[calc(100vw-2rem)] p-3 rounded-xl bg-surface-elevated border border-border shadow-[var(--elevation-popover)] text-xs text-text-primary z-50 space-y-2"
    >
      <div class="flex items-center justify-between gap-2 pb-1.5 border-b border-border">
        <span class="font-bold text-text-primary">Chi tiết Độ tin cậy (Embedding)</span>
        <button
          type="button"
          aria-label="Đóng bảng chi tiết độ tin cậy"
          class="p-1 rounded-md text-text-muted hover:text-text-primary hover:bg-surface-container-low cursor-pointer focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-primary"
          @click="isOpen = false"
        >
          <X class="w-3.5 h-3.5" aria-hidden="true" />
        </button>
      </div>

      <div class="space-y-1.5 font-mono text-[11px]">
        <div class="flex items-center justify-between gap-2">
          <span class="text-text-secondary">Retrieval Score:</span>
          <strong class="text-text-primary tabular-nums">
            {{ formatMetric(breakdown.retrieval_score) }}
          </strong>
        </div>
        <div class="flex items-center justify-between gap-2">
          <span class="text-text-secondary">Grounding Score:</span>
          <strong class="text-text-primary tabular-nums">
            {{ formatMetric(breakdown.grounding_score) }}
          </strong>
        </div>
        <div class="flex items-center justify-between gap-2 pt-1 border-t border-border">
          <span class="text-text-secondary">Tổng hợp:</span>
          <strong class="text-primary-text tabular-nums">
            {{ formatMetric(score) }} ({{ meta.level }})
          </strong>
        </div>
      </div>

      <p class="text-[11px] text-text-muted leading-snug">
        Tính trực tiếp bằng Cosine Similarity từ vector Dense Embedding (không do LLM tự ước lượng).
      </p>
    </div>
  </div>
</template>
