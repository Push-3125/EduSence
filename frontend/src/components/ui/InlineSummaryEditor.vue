<script setup lang="ts">
import { computed, nextTick, onUnmounted, ref, useId, watch } from 'vue';
import {
  AlertCircle,
  Bold,
  Check,
  CheckCircle2,
  Code,
  Eye,
  FileText,
  Heading2,
  Italic,
  List,
  Pencil,
  X,
} from 'lucide-vue-next';
import AIMarkdown from './AIMarkdown.vue';
import Badge from './Badge.vue';
import Button from './Button.vue';
import {
  applyMarkdownWrap,
  buildSummaryDescribedBy,
  DEFAULT_MAX_SUMMARY_CHARS,
  normalizeSummaryDraft,
  shouldBlockImeShortcut,
  validateSummaryDraft,
} from './inlineSummaryEditorUtils';

const props = withDefaults(
  defineProps<{
    content: string;
    isEdited?: boolean;
    updatedAt?: string | null;
    isSaving?: boolean;
    errorMessage?: string | null;
    title?: string;
    subtitle?: string | null;
    aiBadgeLabel?: string;
    editedBadgeLabel?: string;
    emptyPlaceholder?: string;
    allowEditWhenEmpty?: boolean;
    editorLabel?: string;
    maxChars?: number;
    unstyledContainer?: boolean;
  }>(),
  {
    isEdited: false,
    updatedAt: null,
    isSaving: false,
    errorMessage: null,
    title: 'Nội dung tóm tắt',
    subtitle: null,
    aiBadgeLabel: 'Tóm tắt AI',
    editedBadgeLabel: 'Đã chỉnh sửa',
    emptyPlaceholder:
      'Chưa có nội dung tóm tắt. Bấm "Chỉnh sửa" để bổ sung ghi chú Markdown của bạn.',
    allowEditWhenEmpty: true,
    editorLabel: 'Nội dung tóm tắt Markdown',
    maxChars: DEFAULT_MAX_SUMMARY_CHARS,
    unstyledContainer: false,
  },
);

const emit = defineEmits<{
  (e: 'save', content: string): void;
  (e: 'cancel'): void;
}>();

const uid = useId();
const textareaId = `inline-summary-editor-${uid}`;
const hintId = `inline-summary-hint-${uid}`;
const errorId = `inline-summary-error-${uid}`;

const isEditing = ref(false);
const activeTab = ref<'write' | 'preview'>('write');
const draftContent = ref(props.content ?? '');
const localValidationError = ref<string | null>(null);
const pendingSave = ref(false);
const lastSubmittedContent = ref<string | null>(null);
const textareaRef = ref<HTMLTextAreaElement | null>(null);

// IME safety timestamp tracking (event.timeStamp per modern-web-guidance)
const lastCompositionEndAt = ref<number | null>(null);

// Polite live-region announcement for blur/change validation errors
const politeAnnouncement = ref('');
let announceTimer: ReturnType<typeof setTimeout> | null = null;

onUnmounted(() => {
  if (announceTimer !== null) {
    clearTimeout(announceTimer);
  }
});

const activeError = computed<string | null>(
  () => localValidationError.value || props.errorMessage || null,
);

const describedByAttr = computed<string>(() =>
  buildSummaryDescribedBy(hintId, errorId, Boolean(activeError.value)),
);

const hasContent = computed(() => Boolean(props.content?.trim()));
const canEdit = computed(() => hasContent.value || props.allowEditWhenEmpty);

const formattedUpdatedAt = computed<string | null>(() => {
  if (!props.updatedAt) return null;
  const parsed = new Date(props.updatedAt);
  if (Number.isNaN(parsed.getTime())) return null;
  return parsed.toLocaleString('vi-VN', {
    hour: '2-digit',
    minute: '2-digit',
    day: '2-digit',
    month: '2-digit',
    year: 'numeric',
  });
});

watch(
  () => props.content,
  (nextVal) => {
    if (!isEditing.value) {
      draftContent.value = nextVal ?? '';
      return;
    }
    if (
      pendingSave.value &&
      !props.isSaving &&
      !props.errorMessage &&
      lastSubmittedContent.value !== null &&
      (nextVal ?? '').trim() === lastSubmittedContent.value
    ) {
      isEditing.value = false;
      pendingSave.value = false;
      lastSubmittedContent.value = null;
      localValidationError.value = null;
      draftContent.value = nextVal ?? '';
    }
  },
);

watch(
  () => props.isSaving,
  (nowSaving, wasSaving) => {
    if (wasSaving && !nowSaving && pendingSave.value) {
      pendingSave.value = false;
      if (!props.errorMessage) {
        isEditing.value = false;
        lastSubmittedContent.value = null;
        localValidationError.value = null;
      } else {
        activeTab.value = 'write';
        void nextTick(() => {
          textareaRef.value?.focus();
        });
      }
    }
  },
);

const validateDraft = (raw: string): string | null =>
  validateSummaryDraft(raw, props.maxChars);

const schedulePoliteErrorAnnouncement = (errMsg: string) => {
  if (announceTimer !== null) {
    clearTimeout(announceTimer);
  }
  politeAnnouncement.value = '';
  announceTimer = setTimeout(() => {
    politeAnnouncement.value = `${props.editorLabel}: ${errMsg}`;
  }, 400);
};

const clearPoliteErrorAnnouncement = () => {
  if (announceTimer !== null) {
    clearTimeout(announceTimer);
  }
  politeAnnouncement.value = '';
};

const startEditing = async () => {
  draftContent.value = props.content ?? '';
  localValidationError.value = null;
  pendingSave.value = false;
  activeTab.value = 'write';
  isEditing.value = true;
  await nextTick();
  textareaRef.value?.focus();
};

const handleCancel = () => {
  if (props.isSaving) return;
  draftContent.value = props.content ?? '';
  localValidationError.value = null;
  pendingSave.value = false;
  lastSubmittedContent.value = null;
  clearPoliteErrorAnnouncement();
  isEditing.value = false;
  emit('cancel');
};

const handleInput = () => {
  if (localValidationError.value) {
    const nextErr = validateDraft(draftContent.value);
    localValidationError.value = nextErr;
    if (!nextErr) {
      clearPoliteErrorAnnouncement();
    }
  }
};

const handleBlur = () => {
  if (!isEditing.value) return;
  const err = validateDraft(draftContent.value);
  if (err) {
    localValidationError.value = err;
    schedulePoliteErrorAnnouncement(err);
  }
};

const handleSave = async () => {
  if (props.isSaving) return;
  const validationErr = validateDraft(draftContent.value);
  if (validationErr) {
    localValidationError.value = validationErr;
    activeTab.value = 'write';
    await nextTick();
    textareaRef.value?.focus();
    return;
  }

  localValidationError.value = null;
  clearPoliteErrorAnnouncement();
  const normalized = normalizeSummaryDraft(draftContent.value);

  // If content is identical to current saved version, exit edit mode without network call
  if (normalized === normalizeSummaryDraft(props.content ?? '')) {
    isEditing.value = false;
    return;
  }

  pendingSave.value = true;
  lastSubmittedContent.value = normalized;
  emit('save', normalized);
};

const onCompositionEnd = (event: CompositionEvent) => {
  lastCompositionEndAt.value = event.timeStamp;
};

const isImeComposing = (event: KeyboardEvent): boolean =>
  shouldBlockImeShortcut({
    isComposing: event.isComposing,
    eventTimeStamp: event.timeStamp,
    lastCompositionEndAt: lastCompositionEndAt.value,
  });

const handleKeydown = (event: KeyboardEvent) => {
  if ((event.ctrlKey || event.metaKey) && event.key.toLowerCase() === 's') {
    event.preventDefault();
    if (isImeComposing(event)) return;
    void handleSave();
    return;
  }

  if ((event.ctrlKey || event.metaKey) && event.key === 'Enter') {
    event.preventDefault();
    if (isImeComposing(event)) return;
    void handleSave();
    return;
  }

  if (event.key === 'Escape') {
    if (isImeComposing(event)) return;
    event.preventDefault();
    event.stopPropagation();
    handleCancel();
  }
};

const insertMarkdownSnippet = async (prefix: string, suffix = '', placeholder = 'văn bản') => {
  activeTab.value = 'write';
  await nextTick();
  const el = textareaRef.value;
  if (!el) return;

  const wrapped = applyMarkdownWrap({
    source: draftContent.value,
    selectionStart: el.selectionStart ?? draftContent.value.length,
    selectionEnd: el.selectionEnd ?? draftContent.value.length,
    prefix,
    suffix,
    placeholder,
  });

  draftContent.value = wrapped.text;
  handleInput();

  await nextTick();
  el.focus();
  el.setSelectionRange(wrapped.nextSelectionStart, wrapped.nextSelectionEnd);
};

defineExpose({
  startEditing,
  closeEditor: () => {
    isEditing.value = false;
    pendingSave.value = false;
  },
});
</script>

<template>
  <section
    :class="
      unstyledContainer
        ? 'space-y-4'
        : 'bg-surface p-5 sm:p-6 rounded-2xl border border-border shadow-[var(--elevation-card)] space-y-4'
    "
  >
    <!-- Header Bar -->
    <div class="flex flex-wrap items-start sm:items-center justify-between gap-3 pb-3 border-b border-border">
      <div class="min-w-0 space-y-0.5">
        <div class="flex flex-wrap items-center gap-2">
          <FileText class="w-5 h-5 text-primary-text shrink-0" aria-hidden="true" />
          <h2 class="text-base sm:text-lg font-bold text-text-primary leading-snug">
            {{ title }}
          </h2>
          <Badge v-if="isEdited" variant="success">
            <CheckCircle2 class="w-3 h-3" aria-hidden="true" />
            <span>{{ editedBadgeLabel }}</span>
          </Badge>
          <Badge v-else variant="lavender">
            {{ aiBadgeLabel }}
          </Badge>
        </div>
        <p v-if="subtitle" class="text-xs text-text-secondary">
          {{ subtitle }}
        </p>
        <p v-if="isEdited && formattedUpdatedAt" class="text-[11px] font-mono text-text-muted tabular-nums">
          Cập nhật lần cuối: {{ formattedUpdatedAt }}
        </p>
      </div>

      <div v-if="!isEditing" class="flex flex-wrap items-center gap-2 shrink-0">
        <Button
          v-if="canEdit"
          variant="outline"
          size="sm"
          class="max-sm:min-h-[44px]"
          data-testid="inline-summary-edit-btn"
          @click="startEditing"
        >
          <template #leftIcon>
            <Pencil class="w-3.5 h-3.5 text-primary-text" />
          </template>
          Chỉnh sửa
        </Button>
        <slot name="headerActions" />
      </div>
    </div>

    <!-- Polite live region for screen-reader blur announcements -->
    <div class="sr-only" aria-live="polite">
      {{ politeAnnouncement }}
    </div>

    <!-- READ MODE -->
    <div v-if="!isEditing">
      <div
        v-if="hasContent"
        class="text-sm sm:text-base leading-relaxed text-text-primary bg-surface-container-low p-4 sm:p-5 rounded-xl border border-border"
        data-testid="inline-summary-read-content"
      >
        <AIMarkdown :content="content" />
      </div>
      <div
        v-else
        class="p-5 rounded-xl border border-dashed border-border bg-surface-container-low text-center space-y-3"
      >
        <p class="text-xs sm:text-sm text-text-secondary">
          {{ emptyPlaceholder }}
        </p>
        <div v-if="allowEditWhenEmpty" class="flex justify-center">
          <Button variant="secondary" size="sm" @click="startEditing">
            <template #leftIcon>
              <Pencil class="w-3.5 h-3.5" />
            </template>
            Biên soạn tóm tắt ngay
          </Button>
        </div>
      </div>
    </div>

    <!-- INLINE EDIT MODE -->
    <form v-else novalidate class="space-y-3" @submit.prevent="handleSave">
      <!-- Editor Toolbar & Mode Toggle -->
      <div class="flex flex-wrap items-center justify-between gap-2 bg-surface-container-low p-2 rounded-xl border border-border">
        <div class="inline-flex items-center rounded-lg bg-surface p-0.5 border border-border" role="tablist" aria-label="Chế độ trình soạn thảo">
          <button
            type="button"
            role="tab"
            :aria-selected="activeTab === 'write'"
            :class="[
              'inline-flex items-center gap-1.5 px-3 py-1.5 min-h-[44px] sm:min-h-[34px] rounded-md text-xs font-semibold transition-colors cursor-pointer focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-primary',
              activeTab === 'write'
                ? 'bg-primary-container text-on-primary-container'
                : 'text-text-secondary hover:text-text-primary',
            ]"
            data-testid="inline-summary-tab-write"
            @click="activeTab = 'write'"
          >
            <Pencil class="w-3.5 h-3.5" aria-hidden="true" />
            <span>Soạn Markdown</span>
          </button>
          <button
            type="button"
            role="tab"
            :aria-selected="activeTab === 'preview'"
            :class="[
              'inline-flex items-center gap-1.5 px-3 py-1.5 min-h-[44px] sm:min-h-[34px] rounded-md text-xs font-semibold transition-colors cursor-pointer focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-primary',
              activeTab === 'preview'
                ? 'bg-primary-container text-on-primary-container'
                : 'text-text-secondary hover:text-text-primary',
            ]"
            data-testid="inline-summary-tab-preview"
            @click="activeTab = 'preview'"
          >
            <Eye class="w-3.5 h-3.5" aria-hidden="true" />
            <span>Xem trước</span>
          </button>
        </div>

        <div v-if="activeTab === 'write'" class="flex items-center gap-1" role="toolbar" aria-label="Định dạng Markdown nhanh">
          <button
            type="button"
            title="In đậm"
            aria-label="Chèn chữ in đậm"
            class="w-11 h-11 sm:w-8 sm:h-8 inline-flex items-center justify-center rounded-lg text-text-secondary hover:text-text-primary hover:bg-surface transition-colors cursor-pointer focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-primary"
            @click="insertMarkdownSnippet('**', '**', 'từ khóa')"
          >
            <Bold class="w-4 h-4" aria-hidden="true" />
          </button>
          <button
            type="button"
            title="In nghiêng"
            aria-label="Chèn chữ in nghiêng"
            class="w-11 h-11 sm:w-8 sm:h-8 inline-flex items-center justify-center rounded-lg text-text-secondary hover:text-text-primary hover:bg-surface transition-colors cursor-pointer focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-primary"
            @click="insertMarkdownSnippet('*', '*', 'nhấn mạnh')"
          >
            <Italic class="w-4 h-4" aria-hidden="true" />
          </button>
          <button
            type="button"
            title="Tiêu đề mục"
            aria-label="Chèn tiêu đề mục"
            class="w-11 h-11 sm:w-8 sm:h-8 inline-flex items-center justify-center rounded-lg text-text-secondary hover:text-text-primary hover:bg-surface transition-colors cursor-pointer focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-primary"
            @click="insertMarkdownSnippet('\n## ', '\n', 'Tiêu đề mục')"
          >
            <Heading2 class="w-4 h-4" aria-hidden="true" />
          </button>
          <button
            type="button"
            title="Danh sách gạch đầu dòng"
            aria-label="Chèn danh sách gạch đầu dòng"
            class="w-11 h-11 sm:w-8 sm:h-8 inline-flex items-center justify-center rounded-lg text-text-secondary hover:text-text-primary hover:bg-surface transition-colors cursor-pointer focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-primary"
            @click="insertMarkdownSnippet('\n- ', '', 'Ý chính cần nhớ')"
          >
            <List class="w-4 h-4" aria-hidden="true" />
          </button>
          <button
            type="button"
            title="Mã nguồn / Công thức"
            aria-label="Chèn mã inline"
            class="w-11 h-11 sm:w-8 sm:h-8 inline-flex items-center justify-center rounded-lg text-text-secondary hover:text-text-primary hover:bg-surface transition-colors cursor-pointer focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-primary"
            @click="insertMarkdownSnippet('`', '`', 'công thức')"
          >
            <Code class="w-4 h-4" aria-hidden="true" />
          </button>
        </div>
      </div>

      <!-- Write Panel -->
      <div v-show="activeTab === 'write'" class="space-y-1.5">
        <label :for="textareaId" class="sr-only">
          {{ editorLabel }}
        </label>
        <textarea
          :id="textareaId"
          ref="textareaRef"
          v-model="draftContent"
          :disabled="isSaving"
          :aria-invalid="activeError ? 'true' : 'false'"
          :aria-describedby="describedByAttr"
          placeholder="Nhập nội dung tóm tắt bằng Markdown hoặc văn bản thuần..."
          :class="[
            'inline-summary-textarea p-4 rounded-xl bg-surface text-sm sm:text-base text-text-primary leading-relaxed font-sans overflow-y-auto transition-colors focus:outline-none focus:ring-2 disabled:opacity-60',
            activeError
              ? 'border-2 border-error focus:ring-error'
              : 'border border-primary focus:ring-primary',
          ]"
          data-testid="inline-summary-textarea"
          @input="handleInput"
          @blur="handleBlur"
          @compositionend="onCompositionEnd"
          @keydown="handleKeydown"
        />
      </div>

      <!-- Preview Panel -->
      <div
        v-if="activeTab === 'preview'"
        class="min-h-[10rem] p-4 sm:p-5 rounded-xl border border-border bg-surface-container-low text-sm sm:text-base leading-relaxed text-text-primary"
        data-testid="inline-summary-preview"
      >
        <AIMarkdown v-if="draftContent.trim()" :content="draftContent" />
        <p v-else class="text-xs sm:text-sm text-text-muted italic">
          Chưa có nội dung để xem trước.
        </p>
      </div>

      <!-- Inline Validation / API Error Banner (draft preserved) -->
      <div
        v-if="activeError"
        :id="errorId"
        class="rounded-xl bg-error-container border border-error-border p-3 text-xs sm:text-sm text-on-error-container flex items-start gap-2"
        data-testid="inline-summary-error"
      >
        <AlertCircle class="w-4 h-4 text-error shrink-0 mt-0.5" aria-hidden="true" />
        <span>{{ activeError }}</span>
      </div>

      <!-- Footer Meta & Save/Cancel Controls -->
      <div class="flex flex-col sm:flex-row sm:items-center justify-between gap-3 pt-1">
        <p :id="hintId" class="text-xs text-text-muted">
          <span class="font-mono tabular-nums font-semibold text-text-secondary">
            {{ draftContent.length.toLocaleString('vi-VN') }}
          </span>
          ký tự • Hỗ trợ Markdown • <kbd class="px-1.5 py-0.5 rounded bg-surface-container border border-border font-mono text-[11px]">Ctrl + S</kbd> để lưu,
          <kbd class="px-1.5 py-0.5 rounded bg-surface-container border border-border font-mono text-[11px]">Esc</kbd> để hủy. Các bài tập, đề thi và gợi ý ôn phần yếu sẽ tự động đồng bộ theo bản lưu mới nhất.
        </p>

        <div class="flex items-center justify-end gap-2.5 shrink-0">
          <Button
            type="button"
            variant="outline"
            size="sm"
            class="max-sm:min-h-[44px]"
            :disabled="isSaving"
            data-testid="inline-summary-cancel-btn"
            @click="handleCancel"
          >
            <template #leftIcon>
              <X class="w-4 h-4" />
            </template>
            Hủy
          </Button>
          <Button
            type="submit"
            variant="primary"
            size="sm"
            class="max-sm:min-h-[44px]"
            :is-loading="isSaving"
            data-testid="inline-summary-save-btn"
          >
            <template #leftIcon>
              <Check class="w-4 h-4" />
            </template>
            Lưu
          </Button>
        </div>
      </div>
    </form>
  </section>
</template>

<style scoped>
.inline-summary-textarea {
  field-sizing: content;
  height: auto;
  width: 100%;
  min-block-size: 8lh;
  max-block-size: 22lh;
}
</style>
