<script setup lang="ts">
import { computed, ref, watch } from 'vue';
import { FileText, Sparkles, Trash2 } from 'lucide-vue-next';
import Badge from '../../components/ui/Badge.vue';
import Button from '../../components/ui/Button.vue';
import InlineSummaryEditor from '../../components/ui/InlineSummaryEditor.vue';
import Modal from '../../components/ui/Modal.vue';
import Skeleton from '../../components/ui/Skeleton.vue';
import { useUIStore } from '../../stores/ui';
import type { DocumentData, SummaryDTO } from '../../types';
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

const SUMMARY_TYPE_OPTIONS = [
  { value: 'general', label: 'Tổng quát' },
  { value: 'brief', label: 'Ngắn gọn' },
  { value: 'detailed', label: 'Chi tiết' },
] as const;

const selectedType = ref<'general' | 'brief' | 'detailed'>('general');
const saveError = ref<string | null>(null);

const docId = computed(() => (props.isOpen && props.doc ? props.doc.id : undefined));
const { data: summaries, isLoading } = useDocumentSummaries(docId);
const createMutation = useCreateDocumentSummary();
const updateMutation = useUpdateDocumentSummary();
const deleteMutation = useDeleteDocumentSummary();

const summaryList = computed<SummaryDTO[]>(() => summaries.value ?? []);

const activeSummary = computed<SummaryDTO | null>(() => {
  const exact = summaryList.value.find((s) => s.summary_type === selectedType.value);
  return exact ?? null;
});

watch(
  [() => props.doc?.id, summaryList],
  ([, list]) => {
    saveError.value = null;
    if (list.length > 0 && !list.some((s) => s.summary_type === selectedType.value)) {
      const firstType = list[0].summary_type;
      if (firstType === 'general' || firstType === 'brief' || firstType === 'detailed') {
        selectedType.value = firstType;
      }
    }
  },
);

const handleCreateSummary = () => {
  if (!props.doc || createMutation.isPending.value) return;
  saveError.value = null;
  createMutation.mutate(
    {
      documentId: props.doc.id,
      params: { summary_type: selectedType.value, async_mode: false },
    },
    {
      onSuccess: () => {
        uiStore.addToast({
          title: 'Đã tạo tóm tắt tài liệu',
          description: `Bản tóm tắt cho "${props.doc?.title}" đã sẵn sàng để đọc và chỉnh sửa trực tiếp.`,
          variant: 'success',
        });
      },
      onError: (err) => {
        uiStore.addToast({
          title: 'Không thể tạo tóm tắt',
          description: err.message || 'Vui lòng thử lại sau ít phút.',
          variant: 'error',
        });
      },
    },
  );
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
          description: 'Nội dung tóm tắt tài liệu đã được cập nhật và đồng bộ cho các luồng tạo câu hỏi.',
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
          description: 'Bạn có thể tạo lại bản tóm tắt mới bất cứ lúc nào.',
          variant: 'info',
        });
      },
    },
  );
};
</script>

<template>
  <Modal
    :is-open="isOpen && Boolean(doc)"
    :title="doc ? `Tóm tắt tài liệu: ${doc.title}` : 'Tóm tắt tài liệu'"
    max-width-class="max-w-3xl"
    @close="emit('close')"
  >
    <div v-if="doc" class="space-y-5">
      <!-- Type Selector Row -->
      <div class="flex flex-wrap items-center justify-between gap-3 pb-3 border-b border-border">
        <div class="flex flex-wrap items-center gap-2" role="tablist" aria-label="Mức độ tóm tắt tài liệu">
          <button
            v-for="opt in SUMMARY_TYPE_OPTIONS"
            :key="opt.value"
            type="button"
            role="tab"
            :aria-selected="selectedType === opt.value"
            :class="[
              'inline-flex items-center gap-1.5 px-3 py-1.5 min-h-[44px] sm:min-h-[36px] rounded-xl text-xs font-semibold border transition-colors cursor-pointer focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-primary',
              selectedType === opt.value
                ? 'bg-primary-container text-on-primary-container border-primary-border'
                : 'bg-surface text-text-secondary border-border hover:border-primary',
            ]"
            @click="selectedType = opt.value"
          >
            <span>{{ opt.label }}</span>
            <Badge
              v-if="summaryList.some((s) => s.summary_type === opt.value && s.is_edited)"
              variant="success"
            >
              Đã sửa
            </Badge>
          </button>
        </div>

        <div class="flex items-center gap-2">
          <Button
            v-if="activeSummary"
            variant="outline"
            size="sm"
            :is-loading="createMutation.isPending.value"
            @click="handleCreateSummary"
          >
            <template #leftIcon>
              <Sparkles class="w-3.5 h-3.5 text-primary-text" />
            </template>
            Tạo bản mới bằng AI
          </Button>
          <Button
            v-if="activeSummary"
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
        :title="`Tóm tắt ${SUMMARY_TYPE_OPTIONS.find((o) => o.value === selectedType)?.label.toLowerCase() ?? ''}`"
        subtitle="Chỉnh sửa trực tiếp nội dung tóm tắt ngay trên khung hiển thị (0 AI token)"
        unstyled-container
        @save="handleSaveSummary"
        @cancel="saveError = null"
      />

      <!-- Empty State for Selected Summary Type -->
      <div
        v-else
        class="p-8 rounded-2xl border border-dashed border-border bg-surface-container-low text-center space-y-4"
      >
        <FileText class="w-10 h-10 text-primary-text mx-auto" aria-hidden="true" />
        <div class="space-y-1 max-w-md mx-auto">
          <h3 class="text-sm sm:text-base font-bold text-text-primary">
            Chưa có bản tóm tắt mức "{{ SUMMARY_TYPE_OPTIONS.find((o) => o.value === selectedType)?.label }}"
          </h3>
          <p class="text-xs sm:text-sm text-text-secondary leading-relaxed">
            Bấm nút bên dưới để AI trích xuất bản tóm tắt cho tệp
            <strong class="text-text-primary">{{ doc.original_file_name }}</strong>, sau đó bạn có thể chỉnh sửa trực tiếp theo ý muốn.
          </p>
        </div>
        <div class="flex justify-center">
          <Button
            variant="primary"
            size="md"
            :is-loading="createMutation.isPending.value"
            @click="handleCreateSummary"
          >
            <template #leftIcon>
              <Sparkles class="w-4 h-4" />
            </template>
            Tạo tóm tắt bằng AI
          </Button>
        </div>
      </div>
    </div>

    <template #footer>
      <Button variant="outline" size="sm" @click="emit('close')">
        Đóng
      </Button>
    </template>
  </Modal>
</template>
