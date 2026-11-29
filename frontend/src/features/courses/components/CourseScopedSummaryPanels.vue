<script setup lang="ts">
import { computed, onMounted, onUnmounted, ref, watch } from 'vue';
import { RouterLink } from 'vue-router';
import {
  ArrowRight,
  BookOpen,
  Check,
  ChevronDown,
  Layers,
  Sparkles,
  X,
} from 'lucide-vue-next';
import * as coursesApi from '../../../api/courses';
import { ApiError, type CourseSummaryData } from '../../../types';
import AIMarkdown from '../../../components/ui/AIMarkdown.vue';
import Badge from '../../../components/ui/Badge.vue';
import Button from '../../../components/ui/Button.vue';
import Card from '../../../components/ui/Card.vue';
import Skeleton from '../../../components/ui/Skeleton.vue';
import { useUIStore } from '../../../stores/ui';
import {
  useCourseChapterDetail,
  useEditChapterSummary,
  useSummarizeChapter,
} from '../composables';
import InlineSummaryEditor from './InlineSummaryEditor.vue';

export interface ScopedChapterOption {
  linkId: string;
  chapter_index: number;
  title: string;
  status?: string;
  is_edited?: boolean;
  has_summary?: boolean;
}

const props = defineProps<{
  courseId: string;
  mode: 'chapter_current' | 'chapter_cluster';
  chapters: ScopedChapterOption[];
}>();

const uiStore = useUIStore();

const cleanTitle = (title: string): string =>
  title
    .replace(/\.(pdf|docx?|pptx?)$/i, '')
    .replace(/^[A-Z]{2,6}\d{2,4}[_\-\s]+/i, '')
    .replace(/^(chương|chapter|ch\.?)\s*\d+\s*[:.\-–—_]?\s*/i, '')
    .replace(/_/g, ' ')
    .trim() || title;

const isChapterReady = (ch: ScopedChapterOption): boolean =>
  Boolean(ch.has_summary || ch.status === 'completed' || ch.status === 'ready');

// ---- Tab 2: chapter_current ----
const selectedChapterId = ref<string>(props.chapters[0]?.linkId ?? '');
const confirmChapterOverwrite = ref(false);

watch(
  () => props.courseId,
  () => {
    selectedChapterId.value = props.chapters[0]?.linkId ?? '';
    confirmChapterOverwrite.value = false;
    selectedClusterIds.value = [];
    isClusterDropdownOpen.value = false;
    clusterResult.value = null;
  },
);

watch(
  () => props.chapters,
  (list) => {
    if (!list.length) {
      selectedChapterId.value = '';
      return;
    }
    if (!selectedChapterId.value || !list.some((c) => c.linkId === selectedChapterId.value)) {
      selectedChapterId.value = list[0].linkId;
    }
  },
  { immediate: true },
);

watch(selectedChapterId, () => {
  confirmChapterOverwrite.value = false;
});

const activeCourseIdRef = computed(() => props.courseId);
const activeChapterIdRef = computed(() =>
  props.mode === 'chapter_current' && selectedChapterId.value ? selectedChapterId.value : undefined,
);

const {
  data: chapterDetail,
  isLoading: isChapterDetailLoading,
} = useCourseChapterDetail(activeCourseIdRef, activeChapterIdRef);

const summarizeChapterMutation = useSummarizeChapter();
const editChapterSummaryMutation = useEditChapterSummary();

const hasChapterSummary = computed(() =>
  Boolean(chapterDetail.value?.detailed_summary?.trim()),
);
const isChapterSummarizing = computed(
  () =>
    chapterDetail.value?.status === 'generating' ||
    summarizeChapterMutation.isPending.value,
);

const handleSummarizeCurrentChapter = (confirmOverwrite = false) => {
  if (!selectedChapterId.value || isChapterSummarizing.value) return;
  summarizeChapterMutation.mutate(
    {
      courseId: props.courseId,
      chapterId: selectedChapterId.value,
      confirm_overwrite: confirmOverwrite,
    },
    {
      onSuccess: () => {
        confirmChapterOverwrite.value = false;
        uiStore.addToast({
          title: 'Đã tóm tắt chương thành công',
          variant: 'success',
        });
      },
      onError: (err) => {
        if (err instanceof ApiError && err.status === 409) {
          confirmChapterOverwrite.value = true;
          return;
        }
        uiStore.addToast({
          title: 'Không thể tóm tắt chương',
          description: err instanceof Error ? err.message : 'Vui lòng thử lại sau.',
          variant: 'error',
        });
      },
    },
  );
};

const handleSaveCurrentChapterSummary = (newSummary: string) => {
  if (!selectedChapterId.value || editChapterSummaryMutation.isPending.value) return;
  editChapterSummaryMutation.mutate(
    {
      courseId: props.courseId,
      chapterId: selectedChapterId.value,
      payload: { detailed_summary: newSummary },
    },
    {
      onSuccess: () => {
        uiStore.addToast({
          title: 'Đã lưu chỉnh sửa tóm tắt chương',
          variant: 'success',
        });
      },
      onError: (err) => {
        uiStore.addToast({
          title: 'Lưu chỉnh sửa thất bại',
          description: err instanceof Error ? err.message : 'Vui lòng thử lại.',
          variant: 'error',
        });
      },
    },
  );
};

// ---- Tab 3: chapter_cluster ----
const selectedClusterIds = ref<string[]>([]);
const isClusterDropdownOpen = ref(false);
const clusterDropdownRef = ref<HTMLElement | null>(null);
const isSynthesizingCluster = ref(false);
const clusterResult = ref<CourseSummaryData | null>(null);

const summarizedChaptersCount = computed(
  () => props.chapters.filter((ch) => isChapterReady(ch)).length,
);

const selectedClusterChapters = computed(() =>
  props.chapters.filter((ch) => selectedClusterIds.value.includes(ch.linkId)),
);

const toggleClusterChapter = (chapterId: string) => {
  if (selectedClusterIds.value.includes(chapterId)) {
    selectedClusterIds.value = selectedClusterIds.value.filter((id) => id !== chapterId);
  } else {
    selectedClusterIds.value = [...selectedClusterIds.value, chapterId];
  }
};

const handleSynthesizeCluster = async () => {
  if (selectedClusterIds.value.length < 2 || isSynthesizingCluster.value) return;
  isClusterDropdownOpen.value = false;
  isSynthesizingCluster.value = true;
  try {
    // Audit #40: calls chapter_cluster directly without invalidating Tab 1 document_outline cache
    const res = await coursesApi.generateCourseSummary(props.courseId, {
      force_refresh: true,
      summary_scope_mode: 'chapter_cluster',
      chapter_ids: selectedClusterIds.value,
    });
    if (res) {
      clusterResult.value = res;
      uiStore.addToast({
        title: 'Đã tổng hợp cụm chương thành công',
        description: `Liên kết kiến thức từ ${selectedClusterIds.value.length} chương đã chọn.`,
        variant: 'success',
      });
    }
  } catch (err) {
    uiStore.addToast({
      title: 'Không thể tổng hợp cụm chương',
      description: err instanceof Error ? err.message : 'Vui lòng thử lại sau.',
      variant: 'error',
    });
  } finally {
    isSynthesizingCluster.value = false;
  }
};

const handleDocumentClick = (e: MouseEvent) => {
  if (clusterDropdownRef.value && !clusterDropdownRef.value.contains(e.target as Node)) {
    isClusterDropdownOpen.value = false;
  }
};

const handleKeyDown = (e: KeyboardEvent) => {
  if (e.key === 'Escape') {
    isClusterDropdownOpen.value = false;
  }
};

onMounted(() => {
  document.addEventListener('mousedown', handleDocumentClick);
  document.addEventListener('keydown', handleKeyDown);
});

onUnmounted(() => {
  document.removeEventListener('mousedown', handleDocumentClick);
  document.removeEventListener('keydown', handleKeyDown);
});
</script>

<template>
  <!-- TAB 2: TÓM TẮT CHƯƠNG HIỆN TẠI (chapter_current) -->
  <Card v-if="mode === 'chapter_current'" class="space-y-5 rounded-2xl">
    <div class="flex flex-col sm:flex-row sm:items-center justify-between gap-3 border-b border-border pb-4">
      <div class="space-y-1 min-w-0">
        <h2 class="text-base font-bold text-text-primary">Tóm tắt chương hiện tại</h2>
        <p class="text-xs text-text-secondary">
          Chọn nhanh một chương để xem, tóm tắt theo nhu cầu hoặc chỉnh sửa trực tiếp.
        </p>
      </div>

      <div class="flex flex-wrap items-center gap-2 shrink-0">
        <select
          v-model="selectedChapterId"
          aria-label="Chọn chương để xem tóm tắt"
          class="min-h-[38px] max-w-xs px-3 py-1.5 rounded-xl bg-surface-container-low border border-outline text-xs font-semibold text-text-primary focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-primary"
        >
          <option v-if="chapters.length === 0" value="">Chưa có chương nào</option>
          <option v-for="ch in chapters" :key="ch.linkId" :value="ch.linkId">
            Chương {{ ch.chapter_index }}: {{ cleanTitle(ch.title) }}
          </option>
        </select>

        <RouterLink
          v-if="selectedChapterId"
          :to="`/courses/${courseId}/chapters/${selectedChapterId}`"
          class="inline-flex items-center gap-1.5 px-3 py-2 rounded-xl border border-border bg-surface hover:border-primary text-xs font-semibold text-primary-text transition-colors whitespace-nowrap"
        >
          <span>Mở chi tiết chương</span>
          <ArrowRight class="w-3.5 h-3.5" aria-hidden="true" />
        </RouterLink>
      </div>
    </div>

    <div v-if="chapters.length === 0" class="py-8 text-center text-xs text-text-secondary">
      Chưa có cấu trúc chương cho môn học này.
    </div>

    <div v-else-if="isChapterDetailLoading" class="space-y-3">
      <Skeleton class-name="h-6 w-1/3" />
      <Skeleton class-name="h-36 w-full rounded-xl" />
    </div>

    <div
      v-else-if="!hasChapterSummary"
      class="py-8 px-4 text-center space-y-4 rounded-xl bg-surface-container-low/60 border border-border"
    >
      <BookOpen class="w-9 h-9 text-primary-text mx-auto" aria-hidden="true" />
      <div class="space-y-1 max-w-md mx-auto">
        <p class="text-sm font-bold text-text-primary">
          Chương {{ chapterDetail?.chapter_index }} chưa được tóm tắt chi tiết
        </p>
        <p class="text-xs text-text-secondary leading-relaxed">
          Bấm nút bên dưới để AI trích xuất tóm tắt chi tiết riêng cho chương này (tiết kiệm token, chỉ xử lý đúng phạm vi chương).
        </p>
      </div>
      <div class="flex justify-center">
        <Button
          variant="primary"
          size="md"
          :is-loading="isChapterSummarizing"
          :disabled="isChapterSummarizing"
          @click="handleSummarizeCurrentChapter(false)"
        >
          <template #leftIcon>
            <Sparkles class="w-4 h-4" />
          </template>
          {{ isChapterSummarizing ? 'Đang tóm tắt chương...' : 'Tóm tắt chương này' }}
        </Button>
      </div>
    </div>

    <div v-else-if="chapterDetail" class="space-y-4">
      <InlineSummaryEditor
        :content="chapterDetail.detailed_summary"
        :title="`Chương ${chapterDetail.chapter_index}: ${cleanTitle(chapterDetail.title)}`"
        :is-edited="Boolean(chapterDetail.is_edited)"
        :is-saving="editChapterSummaryMutation.isPending.value"
        :is-regenerating="isChapterSummarizing"
        :confirm-overwrite-external="confirmChapterOverwrite"
        regenerate-label="Tóm tắt lại"
        @save="handleSaveCurrentChapterSummary"
        @regenerate="handleSummarizeCurrentChapter"
        @dismiss-overwrite="confirmChapterOverwrite = false"
      />
    </div>
  </Card>

  <!-- TAB 3: TỔNG HỢP CỤM CHƯƠNG ĐÃ HỌC (chapter_cluster) -->
  <Card v-else class="space-y-5 rounded-2xl">
    <div class="flex flex-col sm:flex-row sm:items-center justify-between gap-3 border-b border-border pb-4">
      <div class="space-y-1 min-w-0">
        <h2 class="text-base font-bold text-text-primary">Tổng hợp cụm chương đã học</h2>
        <p class="text-xs text-text-secondary">
          Chọn từ 2 chương đã tóm tắt trở lên để AI liên kết kiến thức từ các bản tóm tắt sẵn có (không đọc lại toàn bộ PDF).
        </p>
      </div>

      <div class="flex flex-wrap items-center gap-2 shrink-0">
        <!-- Multi-select Dropdown: "Chọn chương" -->
        <div ref="clusterDropdownRef" class="relative">
          <button
            type="button"
            :aria-expanded="isClusterDropdownOpen"
            class="inline-flex items-center justify-between gap-2 min-h-[38px] px-3.5 py-1.5 rounded-xl bg-surface-container-low border border-outline hover:border-primary text-xs font-semibold text-text-primary cursor-pointer transition-colors focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-primary"
            @click="isClusterDropdownOpen = !isClusterDropdownOpen"
          >
            <span>
              {{
                selectedClusterIds.length > 0
                  ? `Chọn chương (${selectedClusterIds.length})`
                  : 'Chọn chương'
              }}
            </span>
            <ChevronDown
              :class="`w-4 h-4 text-text-secondary transition-transform ${isClusterDropdownOpen ? 'rotate-180' : ''}`"
              aria-hidden="true"
            />
          </button>

          <div
            v-if="isClusterDropdownOpen"
            class="absolute left-0 sm:left-auto sm:right-0 top-full mt-1.5 w-80 max-w-[calc(100vw-2rem)] rounded-2xl bg-surface-elevated border border-border shadow-[var(--elevation-popover)] p-2 z-50 space-y-1 max-h-72 overflow-y-auto"
          >
            <div class="flex items-center justify-between px-2 py-1.5 text-[11px] font-bold text-text-secondary border-b border-border">
              <span>Đã tóm tắt {{ summarizedChaptersCount }}/{{ chapters.length }} chương</span>
              <button
                v-if="selectedClusterIds.length > 0"
                type="button"
                class="text-primary-text hover:underline cursor-pointer"
                @click="selectedClusterIds = []"
              >
                Bỏ chọn hết
              </button>
            </div>

            <template v-if="chapters.length > 0">
              <button
                v-for="ch in chapters"
                :key="ch.linkId"
                type="button"
                :disabled="!isChapterReady(ch)"
                :class="`w-full flex items-center justify-between gap-2 px-2.5 py-2 rounded-xl text-left text-xs transition-colors ${
                  !isChapterReady(ch)
                    ? 'opacity-55 cursor-not-allowed text-text-muted'
                    : selectedClusterIds.includes(ch.linkId)
                      ? 'bg-primary-container text-on-primary-container font-semibold cursor-pointer'
                      : 'hover:bg-surface-container-low text-text-primary cursor-pointer'
                }`"
                @click="isChapterReady(ch) && toggleClusterChapter(ch.linkId)"
              >
                <span class="min-w-0 truncate">
                  Chương {{ ch.chapter_index }}: {{ cleanTitle(ch.title) }}
                </span>
                <span class="shrink-0 flex items-center gap-1.5">
                  <Badge v-if="!isChapterReady(ch)" variant="neutral">Chờ tóm tắt</Badge>
                  <Check
                    v-else-if="selectedClusterIds.includes(ch.linkId)"
                    class="w-3.5 h-3.5 text-primary-text"
                    aria-hidden="true"
                  />
                </span>
              </button>
            </template>
            <p v-else class="p-3 text-xs text-text-muted text-center">
              Chưa có chương nào trong môn học.
            </p>
          </div>
        </div>

        <Button
          variant="primary"
          size="sm"
          :disabled="selectedClusterIds.length < 2 || isSynthesizingCluster"
          :is-loading="isSynthesizingCluster"
          @click="handleSynthesizeCluster"
        >
          <template #leftIcon>
            <Layers class="w-4 h-4" />
          </template>
          Tổng hợp cụm chương
        </Button>
      </div>
    </div>

    <!-- Selected cluster chapter chips -->
    <div v-if="selectedClusterChapters.length > 0" class="flex flex-wrap items-center gap-1.5">
      <span
        v-for="ch in selectedClusterChapters"
        :key="ch.linkId"
        class="inline-flex items-center gap-1.5 px-2.5 py-1 rounded-full bg-primary-container text-on-primary-container border border-primary-border text-xs font-semibold"
      >
        <span>Chương {{ ch.chapter_index }}</span>
        <button
          type="button"
          :aria-label="`Bỏ chọn Chương ${ch.chapter_index}`"
          class="hover:text-error cursor-pointer"
          @click="toggleClusterChapter(ch.linkId)"
        >
          <X class="w-3 h-3" aria-hidden="true" />
        </button>
      </span>
    </div>

    <!-- Result / Empty State -->
    <div v-if="isSynthesizingCluster" class="space-y-3 py-2">
      <Skeleton class-name="h-5 w-1/3" />
      <Skeleton class-name="h-32 w-full rounded-xl" />
    </div>

    <div v-else-if="clusterResult" class="space-y-4">
      <div class="p-4 sm:p-5 rounded-xl bg-surface-container-low/60 border border-border space-y-2">
        <div class="flex items-center justify-between gap-2 flex-wrap">
          <h3 class="text-sm font-bold text-text-primary">
            Tổng hợp liên kết cụm chương
          </h3>
          <Badge variant="lavender">Không ảnh hưởng Tổng quan Tab 1</Badge>
        </div>
        <div class="text-sm text-text-primary leading-relaxed">
          <AIMarkdown :content="clusterResult.overview" />
        </div>
      </div>

      <div
        v-if="clusterResult.key_concepts && clusterResult.key_concepts.length > 0"
        class="space-y-2"
      >
        <h3 class="text-xs font-mono font-bold uppercase tracking-wider text-text-secondary">
          Khái niệm giao thoa trong cụm chương ({{ clusterResult.key_concepts.length }})
        </h3>
        <div class="grid grid-cols-1 md:grid-cols-2 gap-3">
          <div
            v-for="(concept, idx) in clusterResult.key_concepts"
            :key="idx"
            class="p-3 rounded-xl bg-surface-container-low border border-border"
          >
            <p class="text-xs font-bold text-primary-text">
              {{ concept.concept || concept.term || `Khái niệm ${idx + 1}` }}
            </p>
            <div class="text-xs text-text-primary mt-1 leading-relaxed">
              <AIMarkdown :content="concept.definition || 'Chưa có mô tả chi tiết.'" />
            </div>
          </div>
        </div>
      </div>
    </div>

    <div
      v-else
      class="py-8 px-4 text-center space-y-2 rounded-xl bg-surface-container-low/50 border border-dashed border-border"
    >
      <Layers class="w-8 h-8 text-text-muted mx-auto" aria-hidden="true" />
      <p class="text-sm font-semibold text-text-primary">
        {{
          summarizedChaptersCount < 2
            ? 'Cần ít nhất 2 chương đã tóm tắt để tổng hợp cụm chương'
            : 'Mở danh sách "Chọn chương" phía trên và tích chọn từ 2 chương trở lên'
        }}
      </p>
      <p class="text-xs text-text-secondary max-w-md mx-auto">
        {{
          summarizedChaptersCount < 2
            ? `Hiện mới có ${summarizedChaptersCount} chương đã tóm tắt. Bạn có thể chuyển sang tab "Tóm tắt chương hiện tại" để tóm tắt nhanh từng chương.`
            : 'Kết quả tổng hợp cụm chương hiển thị độc lập tại tab này, không ghi đè bản Tổng quan khung tài liệu.'
        }}
      </p>
    </div>
  </Card>
</template>
