<script setup lang="ts">
import { computed, ref } from 'vue';
import {
  ChevronDown,
  ChevronRight,
  Link2,
  Pencil,
  Plus,
  Sparkles,
  Target,
  Trash2,
  X,
} from 'lucide-vue-next';
import Badge from '../../../components/ui/Badge.vue';
import Button from '../../../components/ui/Button.vue';
import Card from '../../../components/ui/Card.vue';
import ConfirmDialog from '../../../components/ui/ConfirmDialog.vue';
import { useUIStore } from '../../../stores/ui';
import type { CLOData, DisplayChapterCardItem, DocumentData } from '../../../types';
import {
  useAutoMapCourseCLOs,
  useCourseCLOs,
  useCreateCourseCLO,
  useDeleteCourseCLO,
  useExtractCourseCLOs,
  useUpdateCourseCLO,
} from '../composables';

const props = defineProps<{
  courseId: string;
  documents: DocumentData[];
  chapters: DisplayChapterCardItem[];
}>();

const uiStore = useUIStore();
const courseIdRef = computed(() => props.courseId);

const { data: closData, isLoading: isClosLoading } = useCourseCLOs(courseIdRef);
const clos = computed(() => closData.value ?? []);

const createCloMutation = useCreateCourseCLO();
const updateCloMutation = useUpdateCourseCLO();
const deleteCloMutation = useDeleteCourseCLO();
const extractCloMutation = useExtractCourseCLOs();
const autoMapMutation = useAutoMapCourseCLOs();

const isExpanded = ref(false);
const isAdding = ref(false);
const newCode = ref('');
const newDescription = ref('');

const editingId = ref<string | null>(null);
const editCode = ref('');
const editDescription = ref('');

const cloToDelete = ref<CLOData | null>(null);

const readySyllabusDoc = computed(() =>
  props.documents.find((d) => d.status === 'embedded' && d.document_role === 'syllabus'),
);
const hasAnyReadyDoc = computed(() => props.documents.some((d) => d.status === 'embedded'));

const handleCreate = () => {
  const code = newCode.value.trim();
  const description = newDescription.value.trim();
  if (!code || !description || createCloMutation.isPending.value) return;

  createCloMutation.mutate(
    { courseId: props.courseId, payload: { code, description } },
    {
      onSuccess: () => {
        newCode.value = '';
        newDescription.value = '';
        isAdding.value = false;
        uiStore.addToast({
          title: 'Đã thêm CLO mới',
          description: `Chuẩn đầu ra [${code}] đã được lưu cho môn học.`,
          variant: 'success',
        });
      },
      onError: (err) => {
        uiStore.addToast({
          title: 'Không thể thêm CLO',
          description: err instanceof Error ? err.message : 'Mã CLO có thể đã tồn tại.',
          variant: 'error',
        });
      },
    },
  );
};

const startEdit = (clo: CLOData) => {
  editingId.value = clo.id;
  editCode.value = clo.code;
  editDescription.value = clo.description;
};

const cancelEdit = () => {
  editingId.value = null;
  editCode.value = '';
  editDescription.value = '';
};

const handleUpdate = () => {
  if (!editingId.value || updateCloMutation.isPending.value) return;
  const code = editCode.value.trim();
  const description = editDescription.value.trim();
  if (!code || !description) return;

  updateCloMutation.mutate(
    {
      courseId: props.courseId,
      cloId: editingId.value,
      payload: { code, description },
    },
    {
      onSuccess: () => {
        cancelEdit();
        uiStore.addToast({
          title: 'Đã cập nhật CLO',
          variant: 'success',
        });
      },
      onError: (err) => {
        uiStore.addToast({
          title: 'Cập nhật CLO thất bại',
          description: err instanceof Error ? err.message : 'Vui lòng thử lại.',
          variant: 'error',
        });
      },
    },
  );
};

const handleConfirmDelete = () => {
  if (!cloToDelete.value) return;
  const target = cloToDelete.value;
  deleteCloMutation.mutate(
    { courseId: props.courseId, cloId: target.id },
    {
      onSuccess: () => {
        cloToDelete.value = null;
        uiStore.addToast({
          title: 'Đã xóa CLO',
          description: `Chuẩn đầu ra [${target.code}] đã được gỡ khỏi môn học.`,
          variant: 'success',
        });
      },
      onError: (err) => {
        uiStore.addToast({
          title: 'Xóa CLO thất bại',
          description: err instanceof Error ? err.message : 'Vui lòng thử lại.',
          variant: 'error',
        });
      },
    },
  );
};

const handleExtractFromSyllabus = () => {
  if (extractCloMutation.isPending.value) return;
  extractCloMutation.mutate(
    { courseId: props.courseId, documentId: readySyllabusDoc.value?.id },
    {
      onSuccess: (items) => {
        isExpanded.value = true;
        uiStore.addToast({
          title: 'Trích xuất CLO thành công',
          description: `Đã nhận diện ${items.length} chuẩn đầu ra (CLO) từ tài liệu môn học.`,
          variant: 'success',
        });
      },
      onError: (err) => {
        uiStore.addToast({
          title: 'Không thể trích xuất CLO',
          description:
            err instanceof Error
              ? err.message
              : 'Hãy tải lên tài liệu Đề cương môn học trước khi trích xuất.',
          variant: 'error',
        });
      },
    },
  );
};

const handleAutoMap = () => {
  if (autoMapMutation.isPending.value) return;
  autoMapMutation.mutate(props.courseId, {
    onSuccess: () => {
      uiStore.addToast({
        title: 'Đã ánh xạ CLO vào các chương',
        description: 'AI đã gắn chuẩn đầu ra tương ứng cho từng chương trong môn học.',
        variant: 'success',
      });
    },
    onError: (err) => {
      uiStore.addToast({
        title: 'Không thể ánh xạ CLO tự động',
        description: err instanceof Error ? err.message : 'Vui lòng thử lại sau.',
        variant: 'error',
      });
    },
  });
};
</script>

<template>
  <Card class="rounded-2xl space-y-4">
    <div class="flex flex-wrap items-center justify-between gap-3">
      <button
        type="button"
        :aria-expanded="isExpanded"
        class="flex items-center gap-2.5 text-left cursor-pointer focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-primary rounded-lg"
        @click="isExpanded = !isExpanded"
      >
        <ChevronDown v-if="isExpanded" class="w-4 h-4 text-text-secondary shrink-0" aria-hidden="true" />
        <ChevronRight v-else class="w-4 h-4 text-text-secondary shrink-0" aria-hidden="true" />
        <Target class="w-4.5 h-4.5 text-primary-text shrink-0" aria-hidden="true" />
        <div>
          <div class="flex items-center gap-2 flex-wrap">
            <h2 class="text-sm sm:text-base font-bold text-text-primary">
              Chuẩn đầu ra môn học (CLO)
            </h2>
            <Badge variant="lavender">{{ isClosLoading ? '...' : `${clos.length} CLO` }}</Badge>
          </div>
          <p class="text-xs text-text-secondary mt-0.5">
            Định hướng tóm tắt chương và sinh câu hỏi sát chuẩn đầu ra
          </p>
        </div>
      </button>

      <div class="flex flex-wrap items-center gap-2">
        <Button
          v-if="hasAnyReadyDoc"
          variant="outline"
          size="sm"
          :is-loading="extractCloMutation.isPending.value"
          @click="handleExtractFromSyllabus"
        >
          <template #leftIcon>
            <Sparkles class="w-3.5 h-3.5 text-primary-text" />
          </template>
          Trích xuất từ Đề cương
        </Button>

        <Button
          v-if="clos.length > 0 && chapters.length > 0"
          variant="outline"
          size="sm"
          :is-loading="autoMapMutation.isPending.value"
          @click="handleAutoMap"
        >
          <template #leftIcon>
            <Link2 class="w-3.5 h-3.5 text-primary-text" />
          </template>
          Ánh xạ vào chương
        </Button>

        <Button
          variant="secondary"
          size="sm"
          @click="() => { isExpanded = true; isAdding = !isAdding; }"
        >
          <template #leftIcon>
            <Plus class="w-3.5 h-3.5" />
          </template>
          Thêm CLO
        </Button>
      </div>
    </div>

    <div v-if="isExpanded" class="space-y-3 pt-3 border-t border-border">
      <!-- Add Form -->
      <form
        v-if="isAdding"
        class="p-4 rounded-xl border border-primary-border bg-primary-container/25 space-y-3"
        @submit.prevent="handleCreate"
      >
        <div class="grid grid-cols-1 sm:grid-cols-12 gap-3">
          <div class="sm:col-span-3">
            <label class="block text-xs font-semibold text-text-primary mb-1" for="new-clo-code">
              Mã CLO
            </label>
            <input
              id="new-clo-code"
              v-model="newCode"
              type="text"
              maxlength="50"
              placeholder="VD: CLO1"
              class="w-full rounded-lg border border-border bg-surface px-3 py-2 text-sm text-text-primary focus:outline-none focus:ring-2 focus:ring-primary"
            />
          </div>
          <div class="sm:col-span-9">
            <label class="block text-xs font-semibold text-text-primary mb-1" for="new-clo-desc">
              Mô tả chuẩn đầu ra
            </label>
            <input
              id="new-clo-desc"
              v-model="newDescription"
              type="text"
              maxlength="2000"
              placeholder="VD: Phân tích được độ phức tạp thời gian của thuật toán..."
              class="w-full rounded-lg border border-border bg-surface px-3 py-2 text-sm text-text-primary focus:outline-none focus:ring-2 focus:ring-primary"
            />
          </div>
        </div>
        <div class="flex justify-end gap-2">
          <Button variant="outline" size="sm" type="button" @click="isAdding = false">
            Hủy
          </Button>
          <Button
            variant="primary"
            size="sm"
            type="submit"
            :disabled="!newCode.trim() || !newDescription.trim()"
            :is-loading="createCloMutation.isPending.value"
          >
            Lưu CLO
          </Button>
        </div>
      </form>

      <!-- CLO List -->
      <p v-if="clos.length === 0 && !isAdding" class="text-xs text-text-secondary italic py-2">
        Chưa có chuẩn đầu ra (CLO) nào. Bạn có thể thêm thủ công hoặc bấm &ldquo;Trích xuất từ Đề cương&rdquo;.
      </p>

      <div v-else class="space-y-2">
        <div
          v-for="clo in clos"
          :key="clo.id"
          class="p-3.5 rounded-xl border border-border bg-surface-container-low/50 flex flex-col sm:flex-row sm:items-start justify-between gap-3"
        >
          <div v-if="editingId === clo.id" class="flex-1 space-y-2">
            <div class="grid grid-cols-1 sm:grid-cols-12 gap-2">
              <input
                v-model="editCode"
                type="text"
                maxlength="50"
                aria-label="Mã CLO"
                class="sm:col-span-3 rounded-lg border border-border bg-surface px-2.5 py-1.5 text-xs font-semibold text-text-primary focus:outline-none focus:ring-2 focus:ring-primary"
              />
              <input
                v-model="editDescription"
                type="text"
                maxlength="2000"
                aria-label="Mô tả CLO"
                class="sm:col-span-9 rounded-lg border border-border bg-surface px-2.5 py-1.5 text-xs text-text-primary focus:outline-none focus:ring-2 focus:ring-primary"
              />
            </div>
            <div class="flex justify-end gap-2">
              <Button variant="outline" size="sm" @click="cancelEdit">
                <template #leftIcon><X class="w-3.5 h-3.5" /></template>
                Hủy
              </Button>
              <Button
                variant="primary"
                size="sm"
                :is-loading="updateCloMutation.isPending.value"
                @click="handleUpdate"
              >
                Lưu
              </Button>
            </div>
          </div>

          <template v-else>
            <div class="min-w-0 flex-1 space-y-1">
              <div class="flex items-center gap-2 flex-wrap">
                <Badge variant="primary">{{ clo.code }}</Badge>
                <Badge variant="neutral">
                  {{ clo.source === 'syllabus_ai' ? 'Từ Đề cương AI' : 'Thủ công' }}
                </Badge>
              </div>
              <p class="text-xs sm:text-sm text-text-primary leading-relaxed">
                {{ clo.description }}
              </p>
            </div>
            <div class="flex items-center gap-1.5 shrink-0">
              <Button variant="ghost" size="sm" aria-label="Sửa CLO" @click="startEdit(clo)">
                <Pencil class="w-3.5 h-3.5" />
              </Button>
              <Button
                variant="ghost"
                size="sm"
                aria-label="Xóa CLO"
                class="text-error hover:bg-error-container"
                @click="cloToDelete = clo"
              >
                <Trash2 class="w-3.5 h-3.5 text-error" />
              </Button>
            </div>
          </template>
        </div>
      </div>
    </div>

    <ConfirmDialog
      :is-open="Boolean(cloToDelete)"
      title="Xác nhận xóa CLO"
      :description="`Bạn có chắc chắn muốn xóa chuẩn đầu ra [${cloToDelete?.code ?? ''}] khỏi môn học không?`"
      confirm-label="Xóa CLO"
      cancel-label="Hủy"
      :is-danger="true"
      :is-loading="deleteCloMutation.isPending.value"
      @close="cloToDelete = null"
      @confirm="handleConfirmDelete"
    />
  </Card>
</template>
