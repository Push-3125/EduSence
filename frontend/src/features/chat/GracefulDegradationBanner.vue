<script setup lang="ts">
import { computed } from 'vue';
import { RouterLink } from 'vue-router';
import { BookOpen, Info, RefreshCw, X } from 'lucide-vue-next';
import { getDegradationBannerMeta, type DegradationNoticeState } from './chatPresentationUtils';

const props = defineProps<{
  notice: DegradationNoticeState;
}>();

const emit = defineEmits<{
  (e: 'dismiss'): void;
}>();

const meta = computed(() => getDegradationBannerMeta(props.notice));
</script>

<template>
  <div
    role="status"
    aria-live="polite"
    :class="`px-4 py-3 border-t flex flex-col sm:flex-row sm:items-center justify-between gap-3 text-xs ${meta.containerClassName}`"
  >
    <div class="flex items-start gap-2.5 min-w-0">
      <RefreshCw
        v-if="meta.isSyncing"
        class="w-4 h-4 shrink-0 mt-0.5 animate-spin motion-reduce:animate-none"
        aria-hidden="true"
      />
      <Info v-else class="w-4 h-4 shrink-0 mt-0.5" aria-hidden="true" />
      <div class="space-y-0.5 min-w-0">
        <p class="font-bold">{{ meta.title }}</p>
        <p class="leading-relaxed">{{ notice.message }}</p>
      </div>
    </div>

    <div class="flex items-center gap-2 shrink-0 self-end sm:self-center">
      <RouterLink
        v-if="meta.showSummaryCta"
        :to="meta.summaryCtaPath"
        class="inline-flex items-center gap-1.5 min-h-[44px] sm:min-h-[36px] px-3 py-1.5 rounded-lg bg-surface border border-warning-border text-text-primary hover:bg-surface-container-low text-xs font-semibold transition-colors whitespace-nowrap focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-primary"
      >
        <BookOpen class="w-3.5 h-3.5 text-primary-text" aria-hidden="true" />
        <span>Tóm tắt chương</span>
      </RouterLink>
      <button
        type="button"
        aria-label="Đóng thông báo trạng thái"
        class="min-w-[44px] min-h-[44px] sm:min-w-[32px] sm:min-h-[32px] flex items-center justify-center rounded-lg hover:bg-surface/60 transition-colors cursor-pointer focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-primary"
        @click="emit('dismiss')"
      >
        <X class="w-4 h-4" aria-hidden="true" />
      </button>
    </div>
  </div>
</template>
