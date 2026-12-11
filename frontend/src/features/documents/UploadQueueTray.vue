<script setup lang="ts">
import { computed, ref } from 'vue';
import {
  ChevronUp,
  ChevronDown,
  X,
  Loader2,
  CheckCircle2,
  AlertCircle,
  RotateCw,
  Ban,
  Layers,
} from 'lucide-vue-next';
import {
  type UploadQueueItem,
  formatFileSize,
  getFileTypeBadge,
} from './useUploadQueue';

const props = defineProps<{
  items: UploadQueueItem[];
}>();

const emit = defineEmits<{
  (e: 'remove', id: string): void;
  (e: 'cancel', id: string): void;
  (e: 'retry', id: string): void;
  (e: 'clear-completed'): void;
}>();

const isExpanded = ref(true);

const completedCount = computed(() => props.items.filter((it) => it.status === 'completed').length);
const activeCount = computed(
  () =>
    props.items.filter(
      (it) => it.status === 'uploading' || it.status === 'processing' || it.status === 'pending',
    ).length,
);
</script>

<template>
  <div
    v-if="items && items.length > 0"
    class="fixed bottom-5 right-5 z-50 w-88 sm:w-96 max-w-[calc(100vw-2rem)] bg-white rounded-2xl shadow-2xl border border-slate-200/90 overflow-hidden transition-all duration-300 animate-in fade-in slide-in-from-bottom-4"
  >
    <!-- Header bar -->
    <div
      class="px-4 py-3 bg-gradient-to-r from-slate-900 to-slate-800 text-white flex items-center justify-between cursor-pointer select-none"
      @click="isExpanded = !isExpanded"
    >
      <div class="flex items-center gap-2.5 min-w-0">
        <div class="relative">
          <Layers class="w-4 h-4 text-[#A78BFA]" />
          <span
            v-if="activeCount > 0"
            class="absolute -top-1 -right-1 w-2 h-2 rounded-full bg-emerald-400 animate-ping"
          />
        </div>
        <div class="min-w-0">
          <h4 class="text-xs font-bold truncate">
            {{
              activeCount > 0
                ? `Đang xử lý ${activeCount} tệp (${completedCount}/${items.length})`
                : `Hoàn tất tải lên (${completedCount}/${items.length})`
            }}
          </h4>
        </div>
      </div>

      <div class="flex items-center gap-1.5 shrink-0" @click.stop>
        <button
          v-if="completedCount > 0"
          type="button"
          class="text-[10px] font-semibold text-slate-300 hover:text-white px-2 py-0.5 rounded hover:bg-slate-700/60 transition-colors cursor-pointer"
          title="Xóa các tệp đã hoàn tất"
          @click="emit('clear-completed')"
        >
          Dọn dẹp
        </button>

        <button
          type="button"
          class="p-1 text-slate-300 hover:text-white rounded hover:bg-slate-700/60 transition-colors cursor-pointer"
          :aria-label="isExpanded ? 'Thu nhỏ' : 'Mở rộng'"
          @click="isExpanded = !isExpanded"
        >
          <ChevronDown v-if="isExpanded" class="w-4 h-4" />
          <ChevronUp v-else class="w-4 h-4" />
        </button>
      </div>
    </div>

    <!-- Expanded items list -->
    <div
      v-if="isExpanded"
      class="max-h-72 overflow-y-auto divide-y divide-slate-100 p-2 space-y-1 bg-white"
    >
      <div
        v-for="item in items"
        :key="item.id"
        class="p-2.5 rounded-xl hover:bg-slate-50 transition-colors space-y-1.5"
      >
        <div class="flex items-start justify-between gap-2">
          <div class="flex items-center gap-2 min-w-0 flex-1">
            <span
              :class="`text-[9px] font-mono font-bold px-1.5 py-0.5 rounded border shrink-0 ${
                getFileTypeBadge(item.file.name).color
              }`"
            >
              {{ getFileTypeBadge(item.file.name).label }}
            </span>
            <span class="text-xs font-semibold text-slate-800 truncate" :title="item.file.name">
              {{ item.file.name }}
            </span>
          </div>

          <div class="flex items-center gap-1 shrink-0">
            <button
              v-if="item.status === 'pending'"
              type="button"
              class="p-1 text-slate-400 hover:text-rose-600 rounded transition-colors cursor-pointer"
              title="Xóa khỏi hàng đợi"
              @click="emit('remove', item.id)"
            >
              <X class="w-3.5 h-3.5" />
            </button>

            <button
              v-if="item.status === 'uploading'"
              type="button"
              class="p-1 text-amber-600 hover:text-rose-600 rounded transition-colors cursor-pointer text-[10px] font-bold flex items-center gap-0.5"
              title="Hủy tải lên"
              @click="emit('cancel', item.id)"
            >
              <Ban class="w-3 h-3" />
              <span>Hủy</span>
            </button>

            <div
              v-if="item.status === 'failed' || item.status === 'aborted'"
              class="flex items-center gap-0.5"
            >
              <button
                type="button"
                class="p-1 text-[#6D28D9] hover:bg-purple-50 rounded transition-colors cursor-pointer"
                title="Thử lại"
                @click="emit('retry', item.id)"
              >
                <RotateCw class="w-3.5 h-3.5" />
              </button>
              <button
                type="button"
                class="p-1 text-slate-400 hover:text-rose-600 rounded transition-colors cursor-pointer"
                title="Bỏ qua"
                @click="emit('remove', item.id)"
              >
                <X class="w-3.5 h-3.5" />
              </button>
            </div>

            <button
              v-if="item.status === 'completed'"
              type="button"
              class="p-1 text-slate-300 hover:text-slate-600 rounded transition-colors cursor-pointer"
              title="Đóng"
              @click="emit('remove', item.id)"
            >
              <X class="w-3 h-3" />
            </button>
          </div>
        </div>

        <div class="space-y-1">
          <div class="flex items-center justify-between text-[11px] text-slate-500">
            <span class="font-mono text-[10px]">{{ formatFileSize(item.file.size) }}</span>

            <span class="font-medium flex items-center gap-1">
              <span
                v-if="item.status === 'pending' && item.rateLimitUntil"
                class="text-amber-600 font-medium"
              >
                Đang chờ giới hạn tải lên...
              </span>
              <span v-else-if="item.status === 'pending'" class="text-slate-400">Đang chờ lượt...</span>

              <span v-else-if="item.status === 'uploading'" class="text-[#6D28D9] font-bold flex items-center gap-1">
                <Loader2 class="w-3 h-3 animate-spin text-[#7C3AED]" />
                Đang tải lên ({{ item.progress }}%)
              </span>

              <span v-else-if="item.status === 'processing'" class="text-indigo-600 font-bold flex items-center gap-1 animate-pulse">
                <Loader2 class="w-3 h-3 animate-spin text-indigo-600" />
                Đang bóc tách &amp; embedding...
              </span>

              <span v-else-if="item.status === 'completed'" class="text-emerald-600 font-bold flex items-center gap-1">
                <CheckCircle2 class="w-3 h-3 text-emerald-600" />
                Đã nhúng RAG thành công
              </span>

              <span v-else-if="item.status === 'failed'" class="text-rose-600 font-bold flex items-center gap-1">
                <AlertCircle class="w-3 h-3 text-rose-600" />
                Lỗi xử lý
              </span>

              <span v-else-if="item.status === 'aborted'" class="text-slate-500 font-medium">Đã hủy</span>
            </span>
          </div>

          <div v-if="item.status === 'uploading'" class="w-full bg-slate-100 rounded-full h-1.5 overflow-hidden">
            <div
              class="bg-[#7C3AED] h-full rounded-full transition-all duration-300"
              :style="{ width: `${item.progress}%` }"
            />
          </div>

          <div v-if="item.status === 'processing'" class="w-full bg-indigo-50 rounded-full h-1.5 overflow-hidden">
            <div class="bg-gradient-to-r from-indigo-500 via-[#7C3AED] to-purple-500 h-full rounded-full w-full animate-pulse" />
          </div>

          <p v-if="item.error" class="text-[10px] text-rose-600 font-medium leading-tight pt-0.5 truncate">
            {{ item.error }}
          </p>
        </div>
      </div>
    </div>
  </div>
</template>
