<script setup lang="ts">
import { computed, ref, useId, watch } from 'vue';
import { BookOpen, FileText, Layers, ListTree, RotateCw, Sparkles, Trash2 } from 'lucide-vue-next';
import Badge from '../../components/ui/Badge.vue';
import Button from '../../components/ui/Button.vue';
import ConfirmDialog from '../../components/ui/ConfirmDialog.vue';
import InlineSummaryEditor from '../../components/ui/InlineSummaryEditor.vue';
import Modal from '../../components/ui/Modal.vue';
import Skeleton from '../../components/ui/Skeleton.vue';
import { useUIStore } from '../../stores/ui';
import type { DocumentData, SummaryDTO, SummaryScopeMode } from '../../types';
import { useCourseChapters } from '../courses/composables';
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
} from '../courses/progressSummaryUtils';
import {
  useCreateDocumentSummary,
  useDeleteDocumentSummary,
  useDocumentSummaries,
  useUpdateDocumentSummary,
} from './composables';

const props = defineProps<{
  isOpen: boolean;
  doc: DocumentData | null;
}>();

const emit = defineEmits<{
  (e: 'close'): void;
}>();

const uiStore = useUIStore();
const baseId = useId();

const selectedMode = ref<SummaryScopeMode>(DEFAULT_PROGRESS_SCOPE_MODE);
const selectedChapterId = ref<string>('');
const selectedClusterIds = ref<string[]>([]);
const saveError = ref<string | null>(null);
const isOverwriteConfirmOpen = ref(false);
const tabRefs = ref<Array<HTMLButtonElement | null>>([]);

const docId = computed(() => (props.isOpen && props.doc ? props.doc.id : undefined));
const linkedCourseId = computed(() =>
  props.isOpen && props.doc?.course_id ? props.doc.course_id : undefined,
);

const { data: summaries, isLoading } = useDocumentSummaries(docId);
const { data: courseChaptersData } = useCourseChapters(linkedCourseId);

const createMutation = useCreateDocumentSummary();
const updateMutation = useUpdateDocumentSummary();
const deleteMutation = useDeleteDocumentSummary();

const summaryList = computed<SummaryDTO[]>(() => summaries.value ?? []);

const allCourseChapters = computed(() => courseChaptersData.value?.items ?? []);
const docChapters = computed(() => {
  if (!props.doc) return [];
  const exact = allCourseChapters.value.filter((ch) => ch.source_document_id === props.doc!.id);
  return exact.length > 0 ? exact : allCourseChapters.value;
});

watch(
  [() => props.doc?.id, docChapters],
  ([, chapters]) => {
    saveError.value = null;
    isOverwriteConfirmOpen.value = false;
    selectedMode.value = DEFAULT_PROGRESS_SCOPE_MODE;
    if (chapters.length > 0) {
      const pendingFirst = chapters.find((ch) => !isChapterSummarized(ch));
      selectedChapterId.value = (pendingFirst ?? chapters[0]).id;
      const readyIds = chapters.filter((ch) => isChapterSummarized(ch)).map((ch) => ch.id);
      selectedClusterIds.value = readyIds.slice(0, 2);
    } else {
      selectedChapterId.value = '';
      selectedClusterIds.value = [];
    }
  },
  { immediate: true },
);

const activeSummary = computed<SummaryDTO | null>(() => {
  if (selectedMode.value === 'chapter_current') {
    if (selectedChapterId.value) {
      return (
        summaryList.value.find(
          (s) =>
            s.scope_mode === 'chapter_current' &&
            (s.chapter_id === selectedChapterId.value ||
              s.scope_key === `chapter:${selectedChapterId.value}`),
        ) ?? null
      );
    }
    return (
      summaryList.value.find((s) => !s.scope_mode || s.scope_mode === 'chapter_current') ?? null
    );
  }
  if (selectedMode.value === 'chapter_cluster') {
    return findMatchingClusterSummary(summaryList.value, selectedClusterIds.value);
  }
  return findMatchingOutlineSummary(summaryList.value, props.doc?.id ?? null);
});

const selectedCourseChapterObj = computed(
  () => docChapters.value.find((ch) => ch.id === selectedChapterId.value) ?? null,
);

const targetHasManualEdits = computed(
  () =>
    shouldConfirmOverwriteEdited(activeSummary.value) ||
    (selectedMode.value === 'chapter_current' &&
      shouldConfirmOverwriteEdited(selectedCourseChapterObj.value)),
);

const clusterValidation = computed(() =>
  validateClusterSelection(selectedClusterIds.value, allCourseChapters.value),
);

const canTriggerGenerate = computed(() => {
  if (createMutation.isPending.value) return false;
  if (selectedMode.value === 'chapter_cluster') {
    return clusterValidation.value.valid;
  }
  return true;
});

const tabIdFor = (mode: SummaryScopeMode) => `${baseId}-doc-tab-${mode}`;
const panelIdFor = (mode: SummaryScopeMode) => `${baseId}-doc-panel-${mode}`;

const selectMode = (mode: SummaryScopeMode, idx?: number) => {
  selectedMode.value = mode;
  saveError.value = null;
  if (typeof idx === 'number') {
    tabRefs.value[idx]?.focus();
  }
};

const handleTabKeydown = (e: KeyboardEvent, idx: number) => {
  const next = getNextRovingTabIndex(idx, PROGRESS_SCOPE_OPTIONS.length, e.key);
  if (next === null) return;
  e.preventDefault();
  const opt = PROGRESS_SCOPE_OPTIONS[next];
  if (opt) selectMode(opt.value, next);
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

const executeCreateSummary = (overwriteEdited: boolean) => {
  if (!props.doc || !canTriggerGenerate.value) return;
  isOverwriteConfirmOpen.value = false;
  saveError.value = null;
  createMutation.mutate(
    {
      documentId: props.doc.id,
      courseId: props.doc.course_id ?? null,
      params: {
        async_mode: false,
        scope_mode: selectedMode.value,
        chapter_id:
          selectedMode.value === 'chapter_current' && selectedChapterId.value
            ? selectedChapterId.value
            : undefined,
        overwrite_edited: overwriteEdited,
      },
      payload: {
        scope_mode: selectedMode.value,
        chapter_id:
          selectedMode.value === 'chapter_current' && selectedChapterId.value
            ? selectedChapterId.value
            : null,
        chapter_ids:
          selectedMode.value === 'chapter_cluster' ? selectedClusterIds.value : null,
        overwrite_edited: overwriteEdited,
      },
    },
    {
      onSuccess: () => {
        uiStore.addToast({
          title: 'Đã tạo bản tóm tắt theo tiến độ',
          description: `Định dạng cố định Chi tiết • Trọng tâm ôn tập đã sẵn sàng cho "${props.doc?.title}".`,
          variant: 'success',
        });
      },
      onError: (err) => {
        if (err.message.includes('409')) {
          isOverwriteConfirmOpen.value = true;
          return;
        }
        uiStore.addToast({
          title: 'Không thể tạo tóm tắt',
          description: err.message || 'Vui lòng thử lại sau ít phút.',
          variant: 'error',
        });
      },
    },
  );
};

const handleRequestCreate = () => {
  if (targetHasManualEdits.value) {
    isOverwriteConfirmOpen.value = true;
    return;
  }
  executeCreateSummary(false);
};

const handleSaveSummary = (newContent: string) => {
  if (!props.doc || !activeSummary.value) return;
  saveError.value = null;
  updateMutation.mutate(
    {
      summaryId: activeSummary.value.id,
      documentId: props.doc.id,
      content: newContent,
    },
    {
      onSuccess: () => {
        uiStore.addToast({
          title: 'Đã lưu chỉnh sửa tóm tắt',
          description:
            'Nội dung tóm tắt đã được ghi đè trực tiếp và đồng bộ cho các luồng tổng hợp/sinh đề.',
          variant: 'success',
        });
      },
      onError: (err) => {
        saveError.value = err.message || 'Không thể lưu bản tóm tắt. Vui lòng thử lại.';
      },
    },
  );
};

const handleDeleteSummary = () => {
  if (!props.doc || !activeSummary.value || deleteMutation.isPending.value) return;
  deleteMutation.mutate(
    {
      summaryId: activeSummary.value.id,
      documentId: props.doc.id,
    },
    {
      onSuccess: () => {
        uiStore.addToast({
          title: 'Đã xóa bản tóm tắt',
          description: 'Bạn có thể tạo lại bản tóm tắt theo tiến độ bất cứ lúc nào.',
          variant: 'info',
        });
      },
    },
  );
};

const activeModeMeta = computed(
  () =>
    PROGRESS_SCOPE_OPTIONS.find((o) => o.value === selectedMode.value) ??
    PROGRESS_SCOPE_OPTIONS[0],
);
</script>

<template>
  <Modal
    :is-open="isOpen && Boolean(doc)"
    :title="doc ? `Tóm tắt theo tiến độ: ${doc.title}` : 'Tóm tắt theo tiến độ học'"
    max-width-class="max-w-3xl"
    @close="emit('close')"
  >
    <div v-if="doc" class="space-y-4">
      <!-- Fixed Output Format Notice -->
      <div class="flex flex-wrap items-center justify-between gap-2">
        <Badge variant="lavender">{{ FIXED_OUTPUT_FORMAT_LABEL }}</Badge>
        <span class="text-xs text-text-muted">
          Đã tắt tóm tắt toàn bộ tài liệu một lúc để tiết kiệm token
        </span>
      </div>

      <!-- 3 Progress Scope Mode Tabs -->
      <div
        role="tablist"
        aria-label="Chế độ phạm vi tóm tắt tài liệu"
        class="doc-scope-tablist flex items-stretch gap-2 overflow-x-auto pb-1 border-b border-border"
      >
        <button
          v-for="(opt, idx) in PROGRESS_SCOPE_OPTIONS"
          :id="tabIdFor(opt.value)"
          :key="opt.value"
          :ref="(el) => { tabRefs[idx] = el as HTMLButtonElement | null; }"
          type="button"
          role="tab"
          :aria-selected="selectedMode === opt.value ? 'true' : 'false'"
          :tabindex="selectedMode === opt.value ? 0 : -1"
          class="doc-scope-tab flex-none inline-flex items-center gap-1.5 px-3 py-2 min-h-[44px] sm:min-h-[38px] text-xs font-semibold text-text-secondary hover:text-text-primary transition-colors cursor-pointer focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-primary rounded-t-xl"
          @click="selectMode(opt.value, idx)"
          @keydown="handleTabKeydown($event, idx)"
        >
          <BookOpen v-if="opt.value === 'chapter_current'" class="w-3.5 h-3.5 shrink-0" aria-hidden="true" />
          <Layers v-else-if="opt.value === 'chapter_cluster'" class="w-3.5 h-3.5 shrink-0" aria-hidden="true" />
          <ListTree v-else class="w-3.5 h-3.5 shrink-0" aria-hidden="true" />
          <span>{{ opt.label }}</span>
        </button>
      </div>

      <!-- Scope Configuration Panel -->
      <div
        :id="panelIdFor(selectedMode)"
        role="tabpanel"
        :aria-labelledby="tabIdFor(selectedMode)"
      >
        <div class="space-y-4">
          <p class="text-xs text-text-secondary leading-relaxed">
            {{ activeModeMeta.description }}
          </p>

          <!-- Chapter Selector when doc has chapters in chapter_current mode -->
          <div
            v-if="selectedMode === 'chapter_current' && docChapters.length > 0"
            class="p-3.5 rounded-xl bg-surface-container-low border border-border space-y-1.5"
          >
            <label
              :for="`${baseId}-doc-chapter-select`"
              class="block text-xs font-bold text-text-primary"
            >
              Chọn chương cần tóm tắt (1 bản duy nhất / chương)
            </label>
            <select
              :id="`${baseId}-doc-chapter-select`"
              v-model="selectedChapterId"
              class="w-full min-h-[44px] px-3 py-2 rounded-xl bg-surface border border-border text-xs sm:text-sm font-medium text-text-primary focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-primary"
            >
              <option v-for="ch in docChapters" :key="ch.id" :value="ch.id">
                Chương {{ ch.chapter_index }}: {{ ch.title }} — [{{ getChapterProgressBadge(ch).label }}]
              </option>
            </select>
          </div>

          <!-- Multi-chapter selector in chapter_cluster mode -->
          <fieldset
            v-if="selectedMode === 'chapter_cluster'"
            class="p-3.5 rounded-xl bg-surface-container-low border border-border space-y-2"
          >
            <legend class="px-1 text-xs font-bold text-text-primary">
              Chọn tối thiểu 2 chương đã có tóm tắt (0 đọc lại PDF gốc)
            </legend>
            <p v-if="allCourseChapters.length < 2" class="text-xs text-text-secondary py-1">
              Cần tối thiểu 2 chương trong môn học đã được tóm tắt để sử dụng chế độ tổng hợp cụm chương.
            </p>
            <div v-else class="space-y-1.5 max-h-44 overflow-y-auto pr-1">
              <label
                v-for="ch in allCourseChapters"
                :key="ch.id"
                :class="[
                  'min-h-[44px] px-3 py-2 rounded-xl border flex items-center justify-between gap-2',
                  !isChapterSummarized(ch)
                    ? 'opacity-60 cursor-not-allowed border-border bg-surface/60'
                    : 'cursor-pointer border-border bg-surface hover:border-primary',
                ]"
              >
                <span class="inline-flex items-center gap-2.5 min-w-0">
                  <input
                    type="checkbox"
                    class="doc-cluster-checkbox text-primary-text shrink-0"
                    :checked="selectedClusterIds.includes(ch.id)"
                    :disabled="!isChapterSummarized(ch)"
                    @change="toggleClusterChapter(ch.id, ($event.target as HTMLInputElement).checked)"
                  />
                  <span class="text-xs font-semibold text-text-primary truncate">
                    Chương {{ ch.chapter_index }}: {{ ch.title }}
                  </span>
                </span>
                <Badge :variant="getChapterProgressBadge(ch).variant">
                  {{ ch.is_edited ? 'Ưu tiên bản sửa tay' : getChapterProgressBadge(ch).label }}
                </Badge>
              </label>
            </div>
            <p v-if="!clusterValidation.valid" class="text-xs text-warning">
              {{ clusterValidation.reason }}
            </p>
          </fieldset>

          <!-- Action Toolbar when Active Summary Exists -->
          <div v-if="activeSummary" class="flex flex-wrap items-center justify-end gap-2">
            <Button
              variant="outline"
              size="sm"
              :disabled="!canTriggerGenerate"
              :is-loading="createMutation.isPending.value"
              @click="handleRequestCreate"
            >
              <template #leftIcon>
                <RotateCw class="w-3.5 h-3.5 text-primary-text" />
              </template>
              Tóm tắt lại
            </Button>
            <Button
              variant="outline"
              size="sm"
              class="text-error border-error-border hover:bg-error-container"
              :is-loading="deleteMutation.isPending.value"
              @click="handleDeleteSummary"
            >
              <template #leftIcon>
                <Trash2 class="w-3.5 h-3.5 text-error" />
              </template>
              Xóa
            </Button>
          </div>

          <!-- Loading State -->
          <div v-if="isLoading" class="space-y-3">
            <Skeleton class-name="h-6 w-48 rounded-lg" />
            <Skeleton class-name="h-44 w-full rounded-2xl" />
          </div>

          <!-- Existing Summary with InlineSummaryEditor -->
          <InlineSummaryEditor
            v-else-if="activeSummary"
            :content="activeSummary.content"
            :is-edited="Boolean(activeSummary.is_edited)"
            :updated-at="activeSummary.updated_at"
            :is-saving="updateMutation.isPending.value"
            :error-message="saveError"
            :title="activeModeMeta.label"
            :subtitle="FIXED_OUTPUT_FORMAT_LABEL"
            unstyled-container
            @save="handleSaveSummary"
            @cancel="saveError = null"
          />

          <!-- Empty State for Selected Mode -->
          <div
            v-else
            class="p-8 rounded-2xl border border-dashed border-border bg-surface-container-low text-center space-y-4"
          >
            <FileText class="w-10 h-10 text-primary-text mx-auto" aria-hidden="true" />
            <div class="space-y-1 max-w-md mx-auto">
              <h3 class="text-sm sm:text-base font-bold text-text-primary">
                Chưa có bản "{{ activeModeMeta.label }}"
              </h3>
              <p class="text-xs sm:text-sm text-text-secondary leading-relaxed">
                Bấm nút bên dưới để tạo bản tóm tắt cố định chuẩn
                <strong class="text-text-primary">Chi tiết • Trọng tâm ôn tập (Thi, Kiểm tra)</strong>
                cho tệp <strong class="text-text-primary">{{ doc.original_file_name }}</strong>.
              </p>
            </div>
            <div class="flex justify-center">
              <Button
                variant="primary"
                size="md"
                :disabled="!canTriggerGenerate"
                :is-loading="createMutation.isPending.value"
                @click="handleRequestCreate"
              >
                <template #leftIcon>
                  <Sparkles class="w-4 h-4" />
                </template>
                {{
                  selectedMode === 'chapter_cluster'
                    ? 'Tổng hợp cụm chương đã chọn'
                    : selectedMode === 'document_outline'
                      ? 'Dựng khung tổng quan'
                      : 'Tóm tắt chương hiện tại'
                }}
              </Button>
            </div>
          </div>
        </div>
      </div>
    </div>

    <template #footer>
      <Button variant="outline" size="sm" @click="emit('close')">
        Đóng
      </Button>
    </template>
  </Modal>

  <!-- Mandatory Overwrite Confirmation Dialog -->
  <ConfirmDialog
    :is-open="isOverwriteConfirmOpen"
    title="Xác nhận ghi đè bản tóm tắt đã chỉnh sửa"
    description="Bản tóm tắt hiện hành đã được bạn chỉnh sửa thủ công (is_edited = true). Nếu tóm tắt lại bằng AI, toàn bộ chỉnh sửa hiện tại sẽ bị ghi đè và không thể khôi phục."
    confirm-label="Xác nhận ghi đè"
    cancel-label="Giữ bản đã chỉnh sửa"
    :is-danger="true"
    :is-loading="createMutation.isPending.value"
    @close="isOverwriteConfirmOpen = false"
    @confirm="executeCreateSummary(true)"
  />
</template>

<style scoped>
.doc-scope-tab {
  position: relative;
}

.doc-scope-tab[aria-selected='true'] {
  color: var(--color-primary-text, currentColor);
  background-color: color-mix(in srgb, var(--color-primary, currentColor) 8%, transparent);
}

.doc-scope-tab[aria-selected='true']::after {
  content: '';
  position: absolute;
  inset: auto 0 0;
  border-block-end: 3px solid currentColor;
}

.doc-cluster-checkbox {
  --checkbox-size: 1.15em;
  --checkbox-icon-size: 0.68em;
  --icon-check: url("data:image/svg+xml;utf8,<svg xmlns='http://www.w3.org/2000/svg' viewBox='0 0 24 24' fill='none' stroke='black' stroke-width='3.5' stroke-linecap='round' stroke-linejoin='round'><polyline points='20 6 9 17 4 12'></polyline></svg>");
  appearance: none;
  display: inline-grid;
  place-content: center;
  inline-size: var(--checkbox-size);
  aspect-ratio: 1;
  margin: 0;
  border: 2px solid currentColor;
  border-radius: 0.25rem;
  background-color: transparent;
  cursor: pointer;
}

.doc-cluster-checkbox::before {
  content: '';
  inline-size: var(--checkbox-icon-size);
  aspect-ratio: 1;
  background-color: currentColor;
  mask: var(--icon-check) no-repeat center / contain;
  scale: 0;
}

@media (prefers-reduced-motion: no-preference) {
  .doc-cluster-checkbox::before {
    transition: scale 150ms ease;
  }
}

@media (forced-colors: active) {
  .doc-cluster-checkbox::before {
    background-color: CanvasText;
  }
}

.doc-cluster-checkbox:checked::before {
  scale: 1;
}

.doc-cluster-checkbox:focus-visible {
  outline: 2px solid currentColor;
  outline-offset: 2px;
}

.doc-cluster-checkbox:disabled {
  cursor: not-allowed;
  opacity: 0.5;
}
</style>
