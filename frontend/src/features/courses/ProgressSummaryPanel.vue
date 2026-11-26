<script setup lang="ts">
import { computed, ref, useId, watch } from 'vue';
import { RouterLink } from 'vue-router';
import {
  BookOpen,
  CheckCircle2,
  ExternalLink,
  FileText,
  Layers,
  ListTree,
  RotateCw,
  Sparkles,
} from 'lucide-vue-next';
import Badge from '../../components/ui/Badge.vue';
import Button from '../../components/ui/Button.vue';
import Card from '../../components/ui/Card.vue';
import ConfidenceBadge from '../../components/ui/ConfidenceBadge.vue';
import ConfirmDialog from '../../components/ui/ConfirmDialog.vue';
import InlineSummaryEditor from '../../components/ui/InlineSummaryEditor.vue';
import Skeleton from '../../components/ui/Skeleton.vue';
import { useUIStore } from '../../stores/ui';
import type {
  ChapterListItemData,
  DocumentData,
  SummaryDTO,
  SummaryScopeMode,
} from '../../types';
import {
  useCourseChapterDetail,
  useCourseScopedSummaries,
  useGenerateChapterSummary,
  useGenerateCourseSummary,
  useUpdateChapterSummary,
  useUpdateScopedSummary,
} from './composables';
import {
  DEFAULT_PROGRESS_SCOPE_MODE,
  FIXED_OUTPUT_FORMAT_LABEL,
  PROGRESS_SCOPE_OPTIONS,
  findMatchingClusterSummary,
  findMatchingOutlineSummary,
  getChapterProgressBadge,
  getNextRovingTabIndex,
  isChapterSummarized,
  shouldConfirmOverwriteEdited,
  validateClusterSelection,
} from './progressSummaryUtils';

const props = defineProps<{
  courseId: string;
  chapters: ChapterListItemData[];
  readyDocuments: DocumentData[];
}>();

const uiStore = useUIStore();
const baseId = useId();

const selectedMode = ref<SummaryScopeMode>(DEFAULT_PROGRESS_SCOPE_MODE);
const selectedChapterId = ref<string>('');
const selectedClusterIds = ref<string[]>([]);
const selectedOutlineDocId = ref<string>('');
const inlineSaveError = ref<string | null>(null);
const pendingOverwriteAction = ref<'chapter_current' | 'chapter_cluster' | 'document_outline' | null>(
  null,
);
const tabButtonRefs = ref<Array<HTMLButtonElement | null>>([]);

const tabIdFor = (mode: SummaryScopeMode) => `${baseId}-tab-${mode}`;
const panelIdFor = (mode: SummaryScopeMode) => `${baseId}-panel-${mode}`;

// Default chapter selection: prefer first pending chapter in study progression, else first chapter
watch(
  () => props.chapters,
  (list) => {
    if (list.length === 0) {
      selectedChapterId.value = '';
      return;
    }
    if (!selectedChapterId.value || !list.some((c) => c.id === selectedChapterId.value)) {
      const firstPending = list.find((c) => !isChapterSummarized(c));
      selectedChapterId.value = (firstPending ?? list[0]).id;
    }
    // Keep cluster selection valid; preselect first 2 ready chapters if empty
    const validReadyIds = new Set(list.filter((c) => isChapterSummarized(c)).map((c) => c.id));
    const filtered = selectedClusterIds.value.filter((cid) => validReadyIds.has(cid));
    if (filtered.length >= 2) {
      selectedClusterIds.value = filtered;
    } else if (filtered.length === 0 && validReadyIds.size >= 2) {
      selectedClusterIds.value = Array.from(validReadyIds).slice(0, 2);
    } else {
      selectedClusterIds.value = filtered;
    }
  },
  { immediate: true },
);

const activeChapterMeta = computed<ChapterListItemData | null>(
  () => props.chapters.find((c) => c.id === selectedChapterId.value) ?? null,
);

const { data: selectedChapterDetail, isLoading: isChapterDetailLoading } = useCourseChapterDetail(
  computed(() => props.courseId),
  computed(() => selectedChapterId.value || undefined),
);

const { data: scopedSummariesData, isLoading: isScopedLoading } = useCourseScopedSummaries(
  computed(() => props.courseId),
);

const scopedSummaries = computed<SummaryDTO[]>(() => scopedSummariesData.value ?? []);

const generateChapterMutation = useGenerateChapterSummary();
const generateCourseScopedMutation = useGenerateCourseSummary();
const updateChapterMutation = useUpdateChapterSummary();
const updateScopedMutation = useUpdateScopedSummary();

const currentChapterContent = computed(() => {
  const detail = selectedChapterDetail.value;
  if (!detail) return '';
  return (detail.detailed_summary ?? detail.content ?? '').trim();
});

const isCurrentChapterReady = computed(() => {
  if (selectedChapterDetail.value) {
    return (
      isChapterSummarized(selectedChapterDetail.value) && currentChapterContent.value.length > 0
    );
  }
  return isChapterSummarized(activeChapterMeta.value);
});

const isCurrentChapterEdited = computed(() =>
  Boolean(selectedChapterDetail.value?.is_edited ?? activeChapterMeta.value?.is_edited),
);

const readyChaptersCount = computed(
  () => props.chapters.filter((ch) => isChapterSummarized(ch)).length,
);

const clusterValidation = computed(() =>
  validateClusterSelection(selectedClusterIds.value, props.chapters),
);

const activeClusterSummary = computed<SummaryDTO | null>(() =>
  findMatchingClusterSummary(scopedSummaries.value, selectedClusterIds.value),
);

const activeOutlineSummary = computed<SummaryDTO | null>(() =>
  findMatchingOutlineSummary(scopedSummaries.value, selectedOutlineDocId.value || null),
);

const isBusyGenerating = computed(
  () => generateChapterMutation.isPending.value || generateCourseScopedMutation.isPending.value,
);

const selectTab = (mode: SummaryScopeMode, index?: number) => {
  selectedMode.value = mode;
  inlineSaveError.value = null;
  if (typeof index === 'number') {
    const btn = tabButtonRefs.value[index];
    btn?.focus();
    btn?.scrollIntoView({ block: 'nearest', inline: 'nearest' });
  }
};

const handleTabKeydown = (event: KeyboardEvent, currentIndex: number) => {
  const nextIndex = getNextRovingTabIndex(
    currentIndex,
    PROGRESS_SCOPE_OPTIONS.length,
    event.key,
  );
  if (nextIndex === null) return;
  event.preventDefault();
  const nextOpt = PROGRESS_SCOPE_OPTIONS[nextIndex];
  if (nextOpt) {
    selectTab(nextOpt.value, nextIndex);
  }
};

const toggleClusterChapter = (chapterId: string, checked: boolean) => {
  if (checked) {
    if (!selectedClusterIds.value.includes(chapterId)) {
      selectedClusterIds.value = [...selectedClusterIds.value, chapterId];
    }
  } else {
    selectedClusterIds.value = selectedClusterIds.value.filter((id) => id !== chapterId);
  }
};

const runChapterCurrentGeneration = (overwriteEdited: boolean) => {
  if (!selectedChapterId.value || isBusyGenerating.value) return;
  pendingOverwriteAction.value = null;
  inlineSaveError.value = null;
  generateChapterMutation.mutate(
    {
      courseId: props.courseId,
      chapterId: selectedChapterId.value,
      overwrite_edited: overwriteEdited,
    },
    {
      onSuccess: (updated) => {
        uiStore.addToast({
          title: 'Đã tạo tóm tắt chương hiện tại',
          description: `Chương ${updated.chapter_index}: "${updated.title}" đã sẵn sàng ở định dạng trọng tâm ôn tập.`,
          variant: 'success',
        });
      },
      onError: (err) => {
        if (err.message.includes('409')) {
          pendingOverwriteAction.value = 'chapter_current';
          return;
        }
        uiStore.addToast({
          title: 'Không thể tóm tắt chương',
          description: err.message || 'Vui lòng thử lại sau ít phút.',
          variant: 'error',
        });
      },
    },
  );
};

const runClusterGeneration = (overwriteEdited: boolean) => {
  if (!clusterValidation.value.valid || isBusyGenerating.value) return;
  pendingOverwriteAction.value = null;
  inlineSaveError.value = null;
  generateCourseScopedMutation.mutate(
    {
      courseId: props.courseId,
      scope_mode: 'chapter_cluster',
      chapter_ids: selectedClusterIds.value,
      overwrite_edited: overwriteEdited,
      force_refresh: true,
    },
    {
      onSuccess: () => {
        uiStore.addToast({
          title: 'Đã tổng hợp cụm chương đã học',
          description:
            'Bản tổng hợp liên kết kiến thức đã được tạo trực tiếp từ các tóm tắt chương sẵn có (0 đọc lại PDF gốc).',
          variant: 'success',
        });
      },
      onError: (err) => {
        if (err.message.includes('409')) {
          pendingOverwriteAction.value = 'chapter_cluster';
          return;
        }
        uiStore.addToast({
          title: 'Không thể tổng hợp cụm chương',
          description: err.message || 'Vui lòng thử lại sau.',
          variant: 'error',
        });
      },
    },
  );
};

const runOutlineGeneration = (overwriteEdited: boolean) => {
  if (isBusyGenerating.value) return;
  pendingOverwriteAction.value = null;
  inlineSaveError.value = null;
  generateCourseScopedMutation.mutate(
    {
      courseId: props.courseId,
      scope_mode: 'document_outline',
      document_id: selectedOutlineDocId.value || null,
      overwrite_edited: overwriteEdited,
      force_refresh: true,
    },
    {
      onSuccess: () => {
        uiStore.addToast({
          title: 'Đã dựng khung tổng quan tài liệu',
          description:
            'Khung kiến thức đã được trích lọc từ mục lục, tiêu đề lớn và đoạn mở đầu.',
          variant: 'success',
        });
      },
      onError: (err) => {
        if (err.message.includes('409')) {
          pendingOverwriteAction.value = 'document_outline';
          return;
        }
        uiStore.addToast({
          title: 'Không thể dựng khung tổng quan',
          description: err.message || 'Vui lòng thử lại sau.',
          variant: 'error',
        });
      },
    },
  );
};

const requestChapterCurrentSummary = () => {
  if (shouldConfirmOverwriteEdited({ is_edited: isCurrentChapterEdited.value })) {
    pendingOverwriteAction.value = 'chapter_current';
    return;
  }
  runChapterCurrentGeneration(false);
};

const requestClusterSummary = () => {
  if (shouldConfirmOverwriteEdited(activeClusterSummary.value)) {
    pendingOverwriteAction.value = 'chapter_cluster';
    return;
  }
  runClusterGeneration(false);
};

const requestOutlineSummary = () => {
  if (shouldConfirmOverwriteEdited(activeOutlineSummary.value)) {
    pendingOverwriteAction.value = 'document_outline';
    return;
  }
  runOutlineGeneration(false);
};

const confirmOverwriteRegeneration = () => {
  const action = pendingOverwriteAction.value;
  if (action === 'chapter_current') {
    runChapterCurrentGeneration(true);
  } else if (action === 'chapter_cluster') {
    runClusterGeneration(true);
  } else if (action === 'document_outline') {
    runOutlineGeneration(true);
  }
};

const handleSaveCurrentChapterInline = (nextContent: string) => {
  if (!selectedChapterId.value) return;
  inlineSaveError.value = null;
  updateChapterMutation.mutate(
    {
      courseId: props.courseId,
      chapterId: selectedChapterId.value,
      content: nextContent,
    },
    {
      onSuccess: () => {
        uiStore.addToast({
          title: 'Đã lưu chỉnh sửa tóm tắt chương',
          description:
            'Bản chỉnh sửa sẽ được ưu tiên sử dụng khi tổng hợp cụm chương và sinh câu hỏi ôn tập.',
          variant: 'success',
        });
      },
      onError: (err) => {
        inlineSaveError.value = err.message || 'Không thể lưu chỉnh sửa chương.';
      },
    },
  );
};

const handleSaveScopedSummaryInline = (summary: SummaryDTO, nextContent: string) => {
  inlineSaveError.value = null;
  updateScopedMutation.mutate(
    {
      summaryId: summary.id,
      courseId: props.courseId,
      documentId: summary.document_id ?? null,
      content: nextContent,
    },
    {
      onSuccess: () => {
        uiStore.addToast({
          title: 'Đã lưu chỉnh sửa bản tóm tắt',
          description: 'Nội dung đã được cập nhật trực tiếp với 0 AI token.',
          variant: 'success',
        });
      },
      onError: (err) => {
        inlineSaveError.value = err.message || 'Không thể lưu bản chỉnh sửa.';
      },
    },
  );
};

const cleanTitle = (raw: string) =>
  raw.replace(/^(chương|chapter)\s*\d+\s*[:.\-–—]?\s*/i, '').trim() || raw;
</script>

<template>
  <Card class="rounded-2xl space-y-5">
    <!-- Top Header + Fixed Format Badge -->
    <div class="flex flex-col sm:flex-row sm:items-center justify-between gap-3 pb-4 border-b border-border">
      <div class="space-y-1">
        <div class="flex flex-wrap items-center gap-2">
          <h2 class="text-base sm:text-lg font-extrabold text-text-primary">
            Tóm tắt theo tiến độ học
          </h2>
          <Badge variant="lavender">{{ FIXED_OUTPUT_FORMAT_LABEL }}</Badge>
        </div>
        <p class="text-xs text-text-secondary leading-relaxed">
          Học tới đâu tóm tắt tới đó — tiết kiệm tối đa AI token, không đọc lặp toàn bộ tài liệu một lúc.
        </p>
      </div>

      <div class="text-xs font-semibold text-text-secondary shrink-0">
        Tiến độ chương:
        <strong class="text-primary-text tabular-nums">
          {{ readyChaptersCount }}/{{ chapters.length }}
        </strong>
        đã tóm tắt
      </div>
    </div>

    <!-- Single-row Accessible Scope Mode Tablist -->
    <div
      role="tablist"
      aria-label="Chế độ phạm vi tóm tắt theo tiến độ học"
      class="scope-tablist flex items-stretch gap-2 overflow-x-auto pb-1 border-b border-border"
    >
      <button
        v-for="(opt, idx) in PROGRESS_SCOPE_OPTIONS"
        :id="tabIdFor(opt.value)"
        :key="opt.value"
        :ref="(el) => { tabButtonRefs[idx] = el as HTMLButtonElement | null; }"
        type="button"
        role="tab"
        :aria-selected="selectedMode === opt.value ? 'true' : 'false'"
        :tabindex="selectedMode === opt.value ? 0 : -1"
        class="scope-tab flex-none inline-flex items-center gap-2 px-3.5 py-2.5 min-h-[44px] text-xs sm:text-sm font-semibold text-text-secondary hover:text-text-primary transition-colors cursor-pointer focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-primary rounded-t-xl"
        @click="selectTab(opt.value, idx)"
        @keydown="handleTabKeydown($event, idx)"
      >
        <BookOpen v-if="opt.value === 'chapter_current'" class="w-4 h-4 shrink-0" aria-hidden="true" />
        <Layers v-else-if="opt.value === 'chapter_cluster'" class="w-4 h-4 shrink-0" aria-hidden="true" />
        <ListTree v-else class="w-4 h-4 shrink-0" aria-hidden="true" />
        <span>{{ opt.label }}</span>
        <span class="px-2 py-0.5 rounded-full text-[10px] font-mono bg-surface-container text-text-muted border border-border">
          {{ opt.badge }}
        </span>
      </button>
    </div>

    <!-- PANEL 1: chapter_current (Default) -->
    <div
      :id="panelIdFor('chapter_current')"
      role="tabpanel"
      :aria-labelledby="tabIdFor('chapter_current')"
      :hidden="selectedMode !== 'chapter_current' ? true : undefined"
    >
      <div class="space-y-4">
        <p class="text-xs text-text-secondary leading-relaxed">
          {{ PROGRESS_SCOPE_OPTIONS[0].description }}
        </p>

        <div v-if="chapters.length === 0" class="p-6 rounded-xl border border-dashed border-border bg-surface-container-low text-center space-y-2">
          <FileText class="w-8 h-8 text-text-muted mx-auto" aria-hidden="true" />
          <p class="text-xs sm:text-sm text-text-secondary">
            Chưa có khung chương nào. Hãy tải lên bài giảng hoặc giáo trình đã trích xuất để chọn chương cần học.
          </p>
        </div>

        <template v-else>
          <!-- Chapter Selector -->
          <div class="flex flex-col sm:flex-row sm:items-end justify-between gap-3 p-4 rounded-xl bg-surface-container-low border border-border">
            <div class="flex-1 space-y-1.5">
              <label
                :for="`${baseId}-chapter-select`"
                class="block text-xs font-bold text-text-primary"
              >
                Chọn chương đang học
              </label>
              <select
                :id="`${baseId}-chapter-select`"
                v-model="selectedChapterId"
                class="w-full min-h-[44px] px-3 py-2 rounded-xl bg-surface border border-border text-xs sm:text-sm font-medium text-text-primary focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-primary"
              >
                <option
                  v-for="ch in chapters"
                  :key="ch.id"
                  :value="ch.id"
                >
                  Chương {{ ch.chapter_index }}: {{ cleanTitle(ch.title) }} — [{{ getChapterProgressBadge(ch).label }}]
                </option>
              </select>
            </div>

            <div class="flex flex-wrap items-center gap-2 shrink-0">
              <Badge v-if="activeChapterMeta" :variant="getChapterProgressBadge(activeChapterMeta).variant">
                {{ getChapterProgressBadge(activeChapterMeta).label }}
              </Badge>
              <ConfidenceBadge
                v-if="
                  !isCurrentChapterEdited &&
                  (selectedChapterDetail?.confidence_score != null ||
                    selectedChapterDetail?.confidence_level ||
                    activeChapterMeta?.confidence_score != null ||
                    activeChapterMeta?.confidence_level)
                "
                :score="selectedChapterDetail?.confidence_score ?? activeChapterMeta?.confidence_score"
                :level="selectedChapterDetail?.confidence_level ?? activeChapterMeta?.confidence_level"
                :breakdown="selectedChapterDetail?.confidence_breakdown ?? activeChapterMeta?.confidence_breakdown"
                compact
              />
              <RouterLink
                v-if="selectedChapterId"
                :to="`/courses/${courseId}/chapters/${selectedChapterId}`"
                class="inline-flex items-center gap-1.5 min-h-[44px] sm:min-h-[38px] px-3 py-1.5 rounded-xl border border-border bg-surface hover:border-primary text-xs font-semibold text-primary-text transition-colors focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-primary"
              >
                <span>Mở trang chương</span>
                <ExternalLink class="w-3.5 h-3.5" aria-hidden="true" />
              </RouterLink>
            </div>
          </div>

          <div v-if="isChapterDetailLoading" class="space-y-3">
            <Skeleton class-name="h-6 w-48 rounded-lg" />
            <Skeleton class-name="h-36 w-full rounded-xl" />
          </div>

          <!-- Active Single Summary of Selected Chapter -->
          <InlineSummaryEditor
            v-else-if="isCurrentChapterReady"
            :content="currentChapterContent"
            :is-edited="isCurrentChapterEdited"
            :updated-at="selectedChapterDetail?.updated_at ?? activeChapterMeta?.updated_at"
            :is-saving="updateChapterMutation.isPending.value"
            :error-message="inlineSaveError"
            :title="`Bản tóm tắt hiện hành — Chương ${activeChapterMeta?.chapter_index ?? ''}`"
            subtitle="Định dạng cố định: Chi tiết • Trọng tâm ôn tập (Thi, Kiểm tra)"
            @save="handleSaveCurrentChapterInline"
            @cancel="inlineSaveError = null"
          >
            <template #headerActions>
              <Button
                variant="outline"
                size="sm"
                :is-loading="generateChapterMutation.isPending.value"
                :disabled="isBusyGenerating"
                @click="requestChapterCurrentSummary"
              >
                <template #leftIcon>
                  <RotateCw class="w-3.5 h-3.5 text-primary-text" />
                </template>
                Tóm tắt lại chương
              </Button>
            </template>
          </InlineSummaryEditor>

          <!-- Pending Chapter Empty State -->
          <div
            v-else
            class="p-6 sm:p-8 rounded-2xl border border-dashed border-border bg-surface-container-low text-center space-y-4"
          >
            <Sparkles class="w-9 h-9 text-primary-text mx-auto" aria-hidden="true" />
            <div class="max-w-md mx-auto space-y-1">
              <h3 class="text-sm sm:text-base font-bold text-text-primary">
                Chương {{ activeChapterMeta?.chapter_index }}: {{ cleanTitle(activeChapterMeta?.title ?? '') }} chưa có bản tóm tắt
              </h3>
              <p class="text-xs sm:text-sm text-text-secondary leading-relaxed">
                AI sẽ chỉ đọc các đoạn văn bản thuộc riêng chương này để tạo bản tóm tắt chi tiết kèm trọng tâm ôn thi &amp; kiểm tra.
              </p>
            </div>
            <div class="flex justify-center">
              <Button
                variant="primary"
                size="md"
                :is-loading="generateChapterMutation.isPending.value"
                :disabled="isBusyGenerating"
                @click="requestChapterCurrentSummary"
              >
                <template #leftIcon>
                  <Sparkles class="w-4 h-4" />
                </template>
                Tạo tóm tắt chương này
              </Button>
            </div>
          </div>
        </template>
      </div>
    </div>

    <!-- PANEL 2: chapter_cluster -->
    <div
      :id="panelIdFor('chapter_cluster')"
      role="tabpanel"
      :aria-labelledby="tabIdFor('chapter_cluster')"
      :hidden="selectedMode !== 'chapter_cluster' ? true : undefined"
    >
      <div class="space-y-4">
        <div class="flex flex-wrap items-center justify-between gap-2">
          <p class="text-xs text-text-secondary leading-relaxed">
            {{ PROGRESS_SCOPE_OPTIONS[1].description }}
          </p>
          <Badge variant="success">Không đọc lại PDF gốc (0 Raw PDF)</Badge>
        </div>

        <fieldset class="space-y-2.5 p-4 rounded-xl bg-surface-container-low border border-border">
          <legend class="px-1 text-xs font-bold text-text-primary">
            Tích chọn các chương đã học để tổng hợp liên kết (tối thiểu 2 chương đã tóm tắt)
          </legend>

          <div v-if="chapters.length === 0" class="text-xs text-text-secondary italic py-2">
            Môn học chưa có chương nào để chọn.
          </div>

          <div v-else class="grid grid-cols-1 gap-2">
            <label
              v-for="ch in chapters"
              :key="ch.id"
              :class="[
                'min-h-[44px] px-3.5 py-2.5 rounded-xl border flex items-center justify-between gap-3 transition-colors',
                !isChapterSummarized(ch)
                  ? 'bg-surface/60 border-border opacity-60 cursor-not-allowed'
                  : selectedClusterIds.includes(ch.id)
                    ? 'bg-primary-container/40 border-primary-border cursor-pointer'
                    : 'bg-surface border-border hover:border-primary cursor-pointer',
              ]"
            >
              <span class="inline-flex items-center gap-3 min-w-0">
                <input
                  type="checkbox"
                  class="cluster-checkbox text-primary-text shrink-0"
                  :checked="selectedClusterIds.includes(ch.id)"
                  :disabled="!isChapterSummarized(ch)"
                  @change="toggleClusterChapter(ch.id, ($event.target as HTMLInputElement).checked)"
                />
                <span class="text-xs sm:text-sm font-semibold text-text-primary truncate">
                  Chương {{ ch.chapter_index }}: {{ cleanTitle(ch.title) }}
                </span>
              </span>

              <span class="flex items-center gap-1.5 shrink-0">
                <Badge v-if="ch.is_edited" variant="success">
                  Ưu tiên bản đã chỉnh sửa
                </Badge>
                <Badge v-else-if="isChapterSummarized(ch)" variant="lavender">
                  Đã tóm tắt
                </Badge>
                <Badge v-else variant="neutral">
                  Cần tóm tắt chương trước
                </Badge>
              </span>
            </label>
          </div>

          <div class="pt-2 flex flex-col sm:flex-row sm:items-center justify-between gap-3">
            <p
              class="text-xs"
              :class="clusterValidation.valid ? 'text-text-secondary' : 'text-warning'"
              role="status"
            >
              <template v-if="clusterValidation.valid">
                <CheckCircle2 class="w-3.5 h-3.5 inline-block mr-1 text-success" aria-hidden="true" />
                Đã chọn {{ selectedClusterIds.length }} chương hợp lệ để tổng hợp liên chương.
              </template>
              <template v-else>
                {{ clusterValidation.reason }}
              </template>
            </p>

            <Button
              variant="primary"
              size="sm"
              :disabled="!clusterValidation.valid || isBusyGenerating"
              :is-loading="generateCourseScopedMutation.isPending.value && selectedMode === 'chapter_cluster'"
              @click="requestClusterSummary"
            >
              <template #leftIcon>
                <Layers class="w-4 h-4" />
              </template>
              {{ activeClusterSummary ? 'Tổng hợp lại cụm chương' : 'Tổng hợp cụm chương đã chọn' }}
            </Button>
          </div>
        </fieldset>

        <div v-if="isScopedLoading" class="space-y-2">
          <Skeleton class-name="h-32 w-full rounded-xl" />
        </div>

        <InlineSummaryEditor
          v-else-if="activeClusterSummary"
          :content="activeClusterSummary.content"
          :is-edited="Boolean(activeClusterSummary.is_edited)"
          :updated-at="activeClusterSummary.updated_at"
          :is-saving="updateScopedMutation.isPending.value"
          :error-message="inlineSaveError"
          title="Bản tổng hợp liên kết cụm chương đã học"
          subtitle="Tổng hợp trực tiếp từ các bản tóm tắt chương (ưu tiên bản chỉnh sửa thủ công)"
          @save="(txt) => activeClusterSummary && handleSaveScopedSummaryInline(activeClusterSummary, txt)"
          @cancel="inlineSaveError = null"
        >
          <template #headerActions>
            <ConfidenceBadge
              v-if="
                !activeClusterSummary.is_edited &&
                (activeClusterSummary.confidence_score != null ||
                  activeClusterSummary.confidence_level)
              "
              :score="activeClusterSummary.confidence_score"
              :level="activeClusterSummary.confidence_level"
              :breakdown="activeClusterSummary.confidence_breakdown"
              compact
            />
          </template>
        </InlineSummaryEditor>
      </div>
    </div>

    <!-- PANEL 3: document_outline -->
    <div
      :id="panelIdFor('document_outline')"
      role="tabpanel"
      :aria-labelledby="tabIdFor('document_outline')"
      :hidden="selectedMode !== 'document_outline' ? true : undefined"
    >
      <div class="space-y-4">
        <p class="text-xs text-text-secondary leading-relaxed">
          {{ PROGRESS_SCOPE_OPTIONS[2].description }}
        </p>

        <div class="flex flex-col sm:flex-row sm:items-end justify-between gap-3 p-4 rounded-xl bg-surface-container-low border border-border">
          <div class="flex-1 space-y-1.5">
            <label
              :for="`${baseId}-outline-doc-select`"
              class="block text-xs font-bold text-text-primary"
            >
              Phạm vi trích lọc mục lục &amp; mở đầu
            </label>
            <select
              :id="`${baseId}-outline-doc-select`"
              v-model="selectedOutlineDocId"
              class="w-full min-h-[44px] px-3 py-2 rounded-xl bg-surface border border-border text-xs sm:text-sm font-medium text-text-primary focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-primary"
            >
              <option value="">
                Toàn bộ tài liệu sẵn sàng của môn học ({{ readyDocuments.length }} tệp)
              </option>
              <option
                v-for="doc in readyDocuments"
                :key="doc.id"
                :value="doc.id"
              >
                {{ doc.title || doc.original_file_name }}
              </option>
            </select>
          </div>

          <Button
            variant="primary"
            size="md"
            :disabled="readyDocuments.length === 0 || isBusyGenerating"
            :is-loading="generateCourseScopedMutation.isPending.value && selectedMode === 'document_outline'"
            @click="requestOutlineSummary"
          >
            <template #leftIcon>
              <ListTree class="w-4 h-4" />
            </template>
            {{ activeOutlineSummary ? 'Dựng lại khung tổng quan' : 'Dựng khung tổng quan' }}
          </Button>
        </div>

        <InlineSummaryEditor
          v-if="activeOutlineSummary"
          :content="activeOutlineSummary.content"
          :is-edited="Boolean(activeOutlineSummary.is_edited)"
          :updated-at="activeOutlineSummary.updated_at"
          :is-saving="updateScopedMutation.isPending.value"
          :error-message="inlineSaveError"
          title="Khung kiến thức tổng quan"
          subtitle="Trích lọc gọn từ mục lục, hệ thống tiêu đề lớn và đoạn mở đầu"
          @save="(txt) => activeOutlineSummary && handleSaveScopedSummaryInline(activeOutlineSummary, txt)"
          @cancel="inlineSaveError = null"
        >
          <template #headerActions>
            <ConfidenceBadge
              v-if="
                !activeOutlineSummary.is_edited &&
                (activeOutlineSummary.confidence_score != null ||
                  activeOutlineSummary.confidence_level)
              "
              :score="activeOutlineSummary.confidence_score"
              :level="activeOutlineSummary.confidence_level"
              :breakdown="activeOutlineSummary.confidence_breakdown"
              compact
            />
          </template>
        </InlineSummaryEditor>
      </div>
    </div>

    <!-- Mandatory Overwrite Warning Dialog when target summary has is_edited === true -->
    <ConfirmDialog
      :is-open="pendingOverwriteAction !== null"
      title="Xác nhận ghi đè bản tóm tắt đã chỉnh sửa"
      description="Nội dung tóm tắt hiện hành đã được bạn chỉnh sửa thủ công (is_edited = true). Nếu yêu cầu AI tóm tắt lại, bản chỉnh sửa hiện tại sẽ bị ghi đè hoàn toàn và không thể hoàn tác."
      confirm-label="Xác nhận ghi đè"
      cancel-label="Giữ bản đã chỉnh sửa"
      :is-danger="true"
      :is-loading="isBusyGenerating"
      @close="pendingOverwriteAction = null"
      @confirm="confirmOverwriteRegeneration"
    />
  </Card>
</template>

<style scoped>
.scope-tablist {
  scrollbar-width: thin;
}

.scope-tab {
  position: relative;
}

.scope-tab[aria-selected='true'] {
  color: var(--color-primary-text, currentColor);
  background-color: color-mix(in srgb, var(--color-primary, currentColor) 8%, transparent);
}

.scope-tab[aria-selected='true']::after {
  content: '';
  position: absolute;
  inset: auto 0 0;
  border-block-end: 3px solid currentColor;
}

.cluster-checkbox {
  --checkbox-size: 1.25em;
  --checkbox-icon-size: 0.72em;
  --icon-check: url("data:image/svg+xml;utf8,<svg xmlns='http://www.w3.org/2000/svg' viewBox='0 0 24 24' fill='none' stroke='black' stroke-width='3.5' stroke-linecap='round' stroke-linejoin='round'><polyline points='20 6 9 17 4 12'></polyline></svg>");
  appearance: none;
  display: inline-grid;
  place-content: center;
  inline-size: var(--checkbox-size);
  aspect-ratio: 1;
  margin: 0;
  border: 2px solid currentColor;
  border-radius: 0.3rem;
  background-color: transparent;
  cursor: pointer;
}

.cluster-checkbox::before {
  content: '';
  inline-size: var(--checkbox-icon-size);
  aspect-ratio: 1;
  background-color: currentColor;
  mask: var(--icon-check) no-repeat center / contain;
  scale: 0;
}

@media (prefers-reduced-motion: no-preference) {
  .cluster-checkbox::before {
    transition: scale 150ms ease;
  }
}

@media (forced-colors: active) {
  .cluster-checkbox::before {
    background-color: CanvasText;
  }
}

.cluster-checkbox:checked::before {
  scale: 1;
}

.cluster-checkbox:focus-visible {
  outline: 2px solid currentColor;
  outline-offset: 2px;
}

.cluster-checkbox:disabled {
  cursor: not-allowed;
  opacity: 0.5;
}
</style>
