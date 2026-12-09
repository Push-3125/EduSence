<script setup lang="ts">
import { ref, watch } from 'vue';
import { Check, Eye, FileText, Pencil, RotateCw, X } from 'lucide-vue-next';
import AIMarkdown from '../../../components/ui/AIMarkdown.vue';
import Badge from '../../../components/ui/Badge.vue';
import Button from '../../../components/ui/Button.vue';
import ConfirmDialog from '../../../components/ui/ConfirmDialog.vue';

const props = withDefaults(
  defineProps<{
    content: string;
    title?: string;
    subtitle?: string;
    variant?: 'default' | 'notebook';
    isEdited?: boolean;
    isSaving?: boolean;
    isRegenerating?: boolean;
    canRegenerate?: boolean;
    regenerateLabel?: string;
    regenerateTitle?: string;
    placeholder?: string;
    confirmOverwriteExternal?: boolean;
  }>(),
  {
    title: 'Tóm tắt chi tiết kiến thức',
    subtitle: '',
    variant: 'default',
    isEdited: false,
    isSaving: false,
    isRegenerating: false,
    canRegenerate: true,
    regenerateLabel: 'Tóm tắt lại',
    regenerateTitle: 'Tóm tắt lại nội dung bằng AI',
    placeholder: 'Nhập hoặc chỉnh sửa nội dung tóm tắt bằng Markdown...',
    confirmOverwriteExternal: false,
  },
);

const emit = defineEmits<{
  (e: 'save', content: string): void;
  (e: 'regenerate', confirmOverwrite: boolean): void;
  (e: 'dismiss-overwrite'): void;
}>();

const isEditing = ref(false);
const showPreview = ref(false);
const draft = ref(props.content);
const isOverwriteDialogOpen = ref(false);

watch(
  () => props.content,
  (val) => {
    if (!isEditing.value) {
      draft.value = val;
    }
  },
);

watch(
  () => props.confirmOverwriteExternal,
  (val) => {
    if (val) {
      isOverwriteDialogOpen.value = true;
    }
  },
);

const startEditing = () => {
  draft.value = props.content;
  showPreview.value = false;
  isEditing.value = true;
};

const cancelEditing = () => {
  draft.value = props.content;
  showPreview.value = false;
  isEditing.value = false;
};

const handleSave = () => {
  const trimmed = draft.value.trim();
  if (!trimmed || props.isSaving) return;
  emit('save', trimmed);
  isEditing.value = false;
  showPreview.value = false;
};

const handleRegenerateClick = () => {
  if (props.isRegenerating) return;
  if (props.isEdited) {
    isOverwriteDialogOpen.value = true;
    return;
  }
  emit('regenerate', false);
};

const handleConfirmOverwrite = () => {
  isOverwriteDialogOpen.value = false;
  emit('dismiss-overwrite');
  emit('regenerate', true);
};

const handleCloseOverwrite = () => {
  isOverwriteDialogOpen.value = false;
  emit('dismiss-overwrite');
};
</script>

<template>
  <div class="space-y-4">
    <!-- Header & Action Controls -->
    <div
      :class="
        variant === 'notebook'
          ? 'flex flex-col sm:flex-row sm:items-start justify-between gap-3 pb-3 border-b border-border/70'
          : 'flex flex-wrap items-center justify-between gap-3 pb-3 border-b border-border'
      "
    >
      <div class="min-w-0 flex-1">
        <template v-if="variant === 'notebook'">
          <h2 class="text-xl sm:text-2xl font-extrabold text-text-primary tracking-tight leading-snug">
            {{ title }}
          </h2>
          <div class="flex items-center gap-2 flex-wrap mt-1.5">
            <p v-if="subtitle" class="text-xs sm:text-sm font-medium text-text-secondary">
              {{ subtitle }}
            </p>
            <Badge v-if="isEdited" variant="warning">Đã chỉnh sửa</Badge>
          </div>
        </template>
        <template v-else>
          <div class="flex items-center gap-2 flex-wrap">
            <FileText class="w-4.5 h-4.5 text-primary-text shrink-0" aria-hidden="true" />
            <h2 class="text-base sm:text-lg font-bold text-text-primary">
              {{ title }}
            </h2>
            <Badge v-if="isEdited" variant="warning">Đã chỉnh sửa</Badge>
            <Badge v-else variant="lavender">Tóm tắt AI</Badge>
          </div>
          <p v-if="subtitle" class="text-xs text-text-secondary mt-0.5">
            {{ subtitle }}
          </p>
        </template>
      </div>

      <div class="flex flex-wrap items-center gap-2 shrink-0">
        <slot name="extra-actions" />

        <Button
          v-if="!isEditing"
          variant="outline"
          size="sm"
          :disabled="isRegenerating"
          @click="startEditing"
        >
          <template #leftIcon>
            <Pencil class="w-3.5 h-3.5" />
          </template>
          Chỉnh sửa
        </Button>

        <Button
          v-if="canRegenerate && !isEditing"
          variant="outline"
          size="sm"
          :is-loading="isRegenerating"
          :disabled="isSaving || isRegenerating"
          :title="regenerateTitle"
          @click="handleRegenerateClick"
        >
          <template #leftIcon>
            <RotateCw
              :class="`w-3.5 h-3.5 ${isRegenerating ? 'animate-spin motion-reduce:animate-none' : ''}`"
            />
          </template>
          {{ regenerateLabel }}
        </Button>
      </div>
    </div>

    <!-- Inline Editor Mode (YC 1) -->
    <div v-if="isEditing" class="space-y-3">
      <div class="flex items-center justify-between gap-2 text-xs text-text-secondary">
        <span>Hỗ trợ Markdown, danh sách, bảng và công thức toán ($...$).</span>
        <button
          type="button"
          class="inline-flex items-center gap-1 font-semibold text-primary-text hover:underline cursor-pointer"
          @click="showPreview = !showPreview"
        >
          <Eye class="w-3.5 h-3.5" aria-hidden="true" />
          <span>{{ showPreview ? 'Quay lại chỉnh sửa' : 'Xem trước' }}</span>
        </button>
      </div>

      <div
        v-if="showPreview"
        class="p-4 rounded-xl border border-border bg-surface-container-low text-sm sm:text-base leading-relaxed text-text-primary min-h-[220px]"
      >
        <AIMarkdown :content="draft" />
      </div>
      <textarea
        v-else
        v-model="draft"
        rows="12"
        :placeholder="placeholder"
        aria-label="Nội dung tóm tắt"
        class="w-full rounded-xl border border-border bg-surface px-4 py-3 text-sm text-text-primary leading-relaxed font-sans focus:outline-none focus:ring-2 focus:ring-primary focus:border-primary resize-y"
      />

      <div class="flex flex-wrap items-center justify-end gap-2">
        <Button variant="outline" size="sm" :disabled="isSaving" @click="cancelEditing">
          <template #leftIcon>
            <X class="w-3.5 h-3.5" />
          </template>
          Hủy
        </Button>
        <Button
          variant="primary"
          size="sm"
          :disabled="!draft.trim() || isSaving"
          :is-loading="isSaving"
          @click="handleSave"
        >
          <template #leftIcon>
            <Check class="w-3.5 h-3.5" />
          </template>
          Lưu thay đổi
        </Button>
      </div>
    </div>

    <!-- Rendered Read Mode -->
    <div
      v-else
      :class="
        variant === 'notebook'
          ? 'text-sm sm:text-[15px] leading-relaxed text-text-primary'
          : 'text-sm sm:text-base leading-relaxed text-text-primary bg-surface-container-low/70 p-4 rounded-xl border border-border'
      "
    >
      <AIMarkdown :content="content" />
    </div>

    <!-- Overwrite Guard Dialog (YC 4) -->
    <ConfirmDialog
      :is-open="isOverwriteDialogOpen"
      title="Ghi đè bản tóm tắt đã chỉnh sửa?"
      description="Bản tóm tắt này đã được bạn chỉnh sửa thủ công. Nếu chạy tóm tắt lại bằng AI, toàn bộ chỉnh sửa hiện tại sẽ bị ghi đè. Bạn có muốn tiếp tục không?"
      confirm-label="Vẫn tóm tắt lại"
      cancel-label="Giữ bản đã sửa"
      :is-danger="true"
      :is-loading="isRegenerating"
      @close="handleCloseOverwrite"
      @confirm="handleConfirmOverwrite"
    />
  </div>
</template>
