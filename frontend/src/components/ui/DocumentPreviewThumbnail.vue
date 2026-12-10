<script setup lang="ts">
import { computed } from 'vue';
import { FileText, Sparkles, CheckCircle2, Clock, AlertCircle } from 'lucide-vue-next';

const props = withDefaults(
  defineProps<{
    fileType?: string | null;
    status?: string | null;
    isReady?: boolean;
    chunksProcessed?: number | null;
    totalChunks?: number | null;
    pageCount?: number | null;
    fileSizeBytes?: number | null;
    processingErrorCode?: string | null;
  }>(),
  {
    chunksProcessed: 0,
    totalChunks: 1,
  },
);

const lowerType = computed(() => (props.fileType || '').toLowerCase());
const isPptx = computed(
  () =>
    lowerType.value.includes('presentation') ||
    lowerType.value.includes('powerpoint') ||
    lowerType.value.includes('pptx'),
);
const isPdf = computed(() => lowerType.value.includes('pdf'));
const isDocx = computed(() => lowerType.value.includes('word') || lowerType.value.includes('doc'));
const isImage = computed(() => lowerType.value.includes('image'));

const formatLabel = computed(() =>
  isPptx.value ? 'PPTX' : isPdf.value ? 'PDF' : isDocx.value ? 'DOCX' : isImage.value ? 'IMG' : 'TXT',
);

const sizeMb = computed(() =>
  props.fileSizeBytes ? (props.fileSizeBytes / (1024 * 1024)).toFixed(1) : '1.2',
);

const isEmbedded = computed(() => (props.status ? props.status === 'embedded' : Boolean(props.isReady)));
const isFailed = computed(() => props.status === 'failed');
const isProcessing = computed(
  () => props.status === 'processing' || props.status === 'pending' || (!isEmbedded.value && !isFailed.value),
);

const progressPercent = computed(() =>
  props.totalChunks && props.totalChunks > 0
    ? Math.min(100, Math.round(((props.chunksProcessed || 0) / props.totalChunks) * 100))
    : 0,
);

const failedTitle = computed(() => {
  if (props.processingErrorCode === 'SCANNED_PDF_NOT_SUPPORTED') {
    return 'Tài liệu dạng ảnh scan chưa được hỗ trợ. Vui lòng dùng PDF có thể chọn/copy được chữ.';
  }
  if (props.processingErrorCode === 'PAGE_LIMIT_EXCEEDED') {
    return 'Tài liệu vượt quá giới hạn số trang cho phép';
  }
  if (props.processingErrorCode === 'QUOTA_EXCEEDED') {
    return 'Hạn mức AI tạm thời bị quá tải (429 Rate Limit), vui lòng thử lại sau';
  }
  if (props.processingErrorCode === 'EMPTY_DOCUMENT') {
    return 'Tài liệu rỗng hoặc không có văn bản có thể trích xuất';
  }
  if (props.processingErrorCode === 'CORRUPT_FILE') {
    return 'Tệp tin bị hỏng hoặc không thể đọc';
  }
  return 'Lỗi bóc tách tài liệu';
});
</script>

<template>
  <div class="relative rounded-2xl bg-gradient-to-br from-[#EDE9FE]/80 via-[#F3F4F6] to-[#EDE9FE]/40 dark:from-surface-container dark:via-surface-container-low dark:to-surface-container border border-[#7C3AED]/15 dark:border-border p-3.5 flex items-center justify-between gap-3 overflow-hidden">
    <!-- Left: Mini 3D-styled Document Page Sheet Mockup -->
    <div class="flex items-center gap-3 min-w-0">
      <div class="w-11 h-14 rounded-xl bg-white border border-[#7C3AED]/25 shadow-2xs p-2 flex flex-col justify-between shrink-0 relative">
        <div class="flex items-center justify-between">
          <span
            :class="`px-1.5 py-0.2 rounded text-white text-[8px] font-mono font-extrabold ${
              isPptx
                ? 'bg-amber-600'
                : isPdf
                  ? 'bg-rose-600'
                  : isDocx
                    ? 'bg-blue-600'
                    : 'bg-[#7C3AED]'
            }`"
          >
            {{ formatLabel }}
          </span>
          <FileText class="w-3 h-3 text-[#7C3AED]" />
        </div>
        <div class="space-y-1">
          <div class="h-1 w-full rounded-full bg-[#EDE9FE]" />
          <div class="h-1 w-4/5 rounded-full bg-slate-200" />
          <div class="h-1 w-3/5 rounded-full bg-slate-200" />
        </div>
      </div>

      <div class="min-w-0 space-y-1">
        <div class="flex items-center gap-1.5 flex-wrap">
          <span
            v-if="isEmbedded"
            class="inline-flex items-center gap-1 px-2 py-0.5 rounded-md bg-emerald-50 border border-emerald-200/80 text-emerald-700 dark:bg-emerald-950/60 dark:border-emerald-700/60 dark:text-emerald-300 text-[10px] font-bold"
          >
            <CheckCircle2 class="w-3 h-3" />
            <span>Đã nhúng AI</span>
          </span>
          <span
            v-else-if="isFailed"
            class="inline-flex items-center gap-1 px-2 py-0.5 rounded-md bg-rose-50 border border-rose-200/80 text-rose-700 dark:bg-rose-950/60 dark:border-rose-700/60 dark:text-rose-300 text-[10px] font-bold"
            :title="failedTitle"
          >
            <AlertCircle class="w-3 h-3" />
            <span>
              {{
                processingErrorCode === 'PAGE_LIMIT_EXCEEDED'
                  ? 'Quá số trang'
                  : processingErrorCode === 'QUOTA_EXCEEDED'
                    ? 'Quá tải AI'
                    : 'Lỗi bóc tách'
              }}
            </span>
          </span>
          <span
            v-else
            class="inline-flex items-center gap-1 px-2 py-0.5 rounded-md bg-amber-50 border border-amber-200/80 text-amber-700 dark:bg-amber-950/60 dark:border-amber-700/60 dark:text-amber-300 text-[10px] font-bold"
          >
            <Clock class="w-3 h-3" />
            <span>
              {{ status === 'pending' ? 'Đang tải lên...' : `Xử lý ${chunksProcessed || 0}/${totalChunks || 1}` }}
            </span>
          </span>
        </div>

        <div v-if="isProcessing" class="w-full bg-slate-200/80 h-1.5 rounded-full overflow-hidden mt-1">
          <div
            class="bg-amber-500 h-full rounded-full transition-all duration-300"
            :style="{ width: `${progressPercent}%` }"
          />
        </div>

        <p class="text-[11px] font-mono text-[#64748B] tabular-nums">
          {{ sizeMb }} MB {{ pageCount ? `• ${pageCount} ${isPptx ? 'slide' : 'trang'}` : '' }}
        </p>
      </div>
    </div>

    <!-- Right: Subtle AI Vector Badge -->
    <div class="hidden sm:flex flex-col items-end text-right shrink-0">
      <span class="inline-flex items-center gap-1 text-[10px] font-mono font-bold text-[#6D28D9] bg-white/90 dark:bg-surface-container-high px-2 py-1 rounded-lg border border-[#7C3AED]/15 dark:border-border">
        <Sparkles class="w-3 h-3 text-[#7C3AED]" />
        <span>RAG Vector</span>
      </span>
    </div>
  </div>
</template>
