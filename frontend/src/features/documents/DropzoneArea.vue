<script setup lang="ts">
import { computed, ref } from 'vue';
import { UploadCloud } from 'lucide-vue-next';
import { useAuthStore } from '../../stores/auth';
import { DOCUMENT_ROLE_OPTIONS, type DocumentRole } from '../../types';

const props = withDefaults(
  defineProps<{
    documentRole?: DocumentRole;
    showRoleSelector?: boolean;
    disabled?: boolean;
    className?: string;
    courseTitle?: string | null;
  }>(),
  {
    documentRole: 'lecture',
    showRoleSelector: true,
    disabled: false,
    className: '',
  },
);

const emit = defineEmits<{
  (e: 'files-selected', files: File[]): void;
  (e: 'update:documentRole', role: DocumentRole): void;
}>();

const authStore = useAuthStore();
const isProUser = computed(() => (authStore.user?.current_plan_code || 'free').toLowerCase() === 'pro');
const maxSizeHint = computed(() =>
  isProUser.value ? '(Tối đa 50MB · 500 trang/tệp)' : '(Tối đa 20MB · 100 trang/tệp · Pro 50MB)'
);

const isDragging = ref(false);
const fileInputRef = ref<HTMLInputElement | null>(null);

const selectedRoleMeta = computed(
  () => DOCUMENT_ROLE_OPTIONS.find((opt) => opt.value === props.documentRole) ?? DOCUMENT_ROLE_OPTIONS[0],
);

const handleDragOver = (e: DragEvent) => {
  e.preventDefault();
  e.stopPropagation();
  if (props.disabled) return;
  isDragging.value = true;
};

const handleDragLeave = (e: DragEvent) => {
  e.preventDefault();
  e.stopPropagation();
  isDragging.value = false;
};

const handleDrop = (e: DragEvent) => {
  e.preventDefault();
  e.stopPropagation();
  isDragging.value = false;
  if (props.disabled) return;

  if (e.dataTransfer?.files && e.dataTransfer.files.length > 0) {
    emit('files-selected', Array.from(e.dataTransfer.files));
  }
};

const handleFileInputChange = (e: Event) => {
  const inputEl = e.target as HTMLInputElement;
  if (inputEl.files && inputEl.files.length > 0) {
    emit('files-selected', Array.from(inputEl.files));
  }
  if (fileInputRef.value) {
    fileInputRef.value.value = '';
  }
};

const handleTriggerPicker = () => {
  if (!props.disabled) {
    fileInputRef.value?.click();
  }
};
</script>

<template>
  <div
    :class="`rounded-2xl border border-border bg-surface p-4 sm:p-5 space-y-4 shadow-[var(--elevation-card)] ${className}`"
  >
    <div v-if="showRoleSelector" class="space-y-2" @click.stop>
      <div class="flex flex-wrap items-center justify-between gap-2">
        <span class="text-xs font-semibold text-text-primary">
          Phân loại tài liệu khi tải lên
        </span>
        <span class="text-xs text-text-muted">{{ selectedRoleMeta.description }}</span>
      </div>

      <div
        role="radiogroup"
        aria-label="Chọn loại tài liệu tải lên"
        class="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-4 gap-2"
      >
        <button
          v-for="option in DOCUMENT_ROLE_OPTIONS"
          :key="option.value"
          type="button"
          role="radio"
          :aria-checked="documentRole === option.value"
          :disabled="disabled"
          :class="`min-h-[40px] max-sm:min-h-[44px] px-3 py-2 rounded-lg border text-left text-xs font-medium transition-colors motion-reduce:transition-none focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-primary cursor-pointer ${
            documentRole === option.value
              ? 'bg-primary-container text-on-primary-container border-primary shadow-[inset_0_0_0_1px_var(--primary)]'
              : 'bg-surface text-text-primary border-outline hover:bg-purple-50 dark:hover:bg-surface-elevated hover:border-primary'
          }`"
          @click="emit('update:documentRole', option.value)"
        >
          {{ option.label }}
        </button>
      </div>
    </div>

    <div
      role="button"
      :tabindex="disabled ? -1 : 0"
      :aria-disabled="disabled"
      aria-label="Chọn hoặc kéo thả tài liệu để tải lên"
      :class="`relative group rounded-2xl border-2 border-dashed transition-all duration-200 motion-reduce:transition-none cursor-pointer p-6 sm:p-7 text-center flex flex-col items-center justify-center gap-3 focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-primary ${
        isDragging
          ? 'border-primary bg-primary-container/60 scale-[1.005]'
          : 'border-outline/70 hover:border-primary bg-surface-container-low hover:bg-surface'
      } ${disabled ? 'opacity-50 pointer-events-none' : ''}`"
      @dragover="handleDragOver"
      @dragleave="handleDragLeave"
      @drop="handleDrop"
      @click="handleTriggerPicker"
      @keydown.enter.prevent="handleTriggerPicker"
      @keydown.space.prevent="handleTriggerPicker"
    >
      <input
        ref="fileInputRef"
        type="file"
        multiple
        accept=".pdf,.docx,.pptx,.txt,.png,.jpg,.jpeg,.webp"
        class="hidden"
        @change="handleFileInputChange"
      />

      <div
        aria-hidden="true"
        :class="`w-12 h-12 rounded-xl flex items-center justify-center transition-transform group-hover:scale-105 motion-reduce:transition-none motion-reduce:group-hover:scale-100 duration-200 ${
          isDragging
            ? 'bg-primary text-on-primary'
            : 'bg-primary-container text-on-primary-container border border-primary-border'
        }`"
      >
        <UploadCloud class="w-6 h-6" />
      </div>

      <div class="space-y-1 max-w-md">
        <h3 class="text-sm sm:text-base font-semibold text-text-primary">
          {{
            isDragging
              ? 'Thả tài liệu vào đây để nạp'
              : courseTitle
                ? `Kéo thả hoặc chọn nhiều tệp cho "${courseTitle}"`
                : 'Kéo thả hoặc chọn hàng loạt tài liệu học tập'
          }}
        </h3>
        <p class="text-xs text-text-secondary leading-relaxed">
          Hỗ trợ tải lên nhiều tệp cùng lúc. Hệ thống tự động bóc tách, phân chương và tạo chỉ mục RAG.
        </p>
      </div>

      <div class="flex flex-wrap items-center justify-center gap-1.5 pt-1">
        <span class="text-[11px] font-mono font-semibold px-2.5 py-0.5 rounded-full bg-error-container text-on-error-container border border-error-border">
          PDF
        </span>
        <span class="text-[11px] font-mono font-semibold px-2.5 py-0.5 rounded-full bg-info-container text-on-info-container border border-info-border">
          Word (.docx)
        </span>
        <span class="text-[11px] font-mono font-semibold px-2.5 py-0.5 rounded-full bg-warning-container text-on-warning-container border border-warning-border">
          Slide (.pptx)
        </span>
        <span class="text-[11px] font-mono font-semibold px-2.5 py-0.5 rounded-full bg-primary-container text-on-primary-container border border-primary-border">
          Ảnh (PNG/JPG)
        </span>
        <span class="text-[11px] font-mono font-semibold px-2.5 py-0.5 rounded-full bg-surface-container text-text-secondary border border-border">
          TXT
        </span>
        <span class="text-[11px] text-text-muted font-medium ml-1">{{ maxSizeHint }}</span>
      </div>
    </div>
  </div>
</template>
