<script setup lang="ts">
import { computed, ref } from 'vue';
import {
  Plus,
  CheckCircle2,
  ClipboardList,
  Pencil,
  Trash2,
  AlertCircle,
  BookOpen,
  Clock,
  Upload,
  FileText,
  Sparkles,
  Loader2,
  X,
} from 'lucide-vue-next';
import Card from '../../components/ui/Card.vue';
import Button from '../../components/ui/Button.vue';
import Badge from '../../components/ui/Badge.vue';
import Tabs from '../../components/ui/Tabs.vue';
import Input from '../../components/ui/Input.vue';
import Modal from '../../components/ui/Modal.vue';
import Skeleton from '../../components/ui/Skeleton.vue';
import AIMarkdown from '../../components/ui/AIMarkdown.vue';
import { useUIStore } from '../../stores/ui';
import type { AssignmentData } from '../../types/assignments';
import {
  useAssignments,
  useAssignmentCourses,
  useCreateAssignment,
  useUpdateAssignment,
  usePatchAssignment,
  useDeleteAssignment,
  useUploadAssignmentFile,
  useDeleteAssignmentFile,
  useTriggerAssignmentAIReview,
} from './composables';

const isSystemProject = (item: AssignmentData): boolean =>
  Boolean(item.is_system_generated) || /^đồ\s*án(\s+môn\s+học)?:/i.test(item.title.trim());

const formatProjectTitle = (title: string): string => {
  const cleaned = title
    .trim()
    .replace(/^đồ\s*án(?:\s+(?:môn\s*học|cá\s*nhân|học\s*phần))?\s*[:\-–]?\s*/i, '')
    .trim();
  return cleaned ? `Đồ án: ${cleaned}` : 'Đồ án cá nhân';
};

const getShortProjectExcerpt = (description?: string | null): string => {
  if (!description) return '';
  const summaryMatch = description.match(/\*{0,2}Tóm tắt nội dung\s*:\*{0,2}\s*([^\n]+)/i);
  if (summaryMatch?.[1]) {
    return summaryMatch[1].replace(/[#>*`]+/g, '').trim();
  }
  const goalMatch = description.match(/\*{0,2}Mục tiêu\s*:\*{0,2}\s*([^\n]+)/i);
  if (goalMatch?.[1]) {
    return goalMatch[1].replace(/[#>*`]+/g, '').trim();
  }
  return description
    .replace(/```[\s\S]*?```/g, ' ')
    .replace(/^\s*\d+\)\s*[^\n]*$/gm, ' ')
    .replace(/\*{0,2}(Bối cảnh|Mục tiêu)\s*:\*{0,2}/gi, ' ')
    .replace(/[#>*`|_-]+/g, ' ')
    .replace(/\s+/g, ' ')
    .trim();
};

const activeTab = ref<string>('all');
const selectedCourseId = ref<string>('all');
const selectedPriority = ref<string>('all');

// Create / Edit Modal state
const isFormOpen = ref(false);
const editingAssignment = ref<AssignmentData | null>(null);
const formTitle = ref('');
const formDesc = ref('');
const formCourseId = ref('');
const formDueAt = ref('');
const formPriority = ref<'low' | 'medium' | 'high'>('medium');
const formStatus = ref<'pending' | 'in_progress' | 'completed'>('pending');
const detailAssignment = ref<AssignmentData | null>(null);

const uiStore = useUIStore();

// Query parameters sent to GET /assignments
const queryParams = computed(() => ({
  course_id: selectedCourseId.value !== 'all' ? selectedCourseId.value : undefined,
  status: activeTab.value !== 'all' ? activeTab.value : undefined,
  priority: selectedPriority.value !== 'all' ? selectedPriority.value : undefined,
  skip: 0,
  limit: 50,
}));

const {
  data: assignmentsData,
  isLoading,
  isError,
  refetch,
} = useAssignments(queryParams);
const { data: allAssignmentsData } = useAssignments({ skip: 0, limit: 100 });
const { data: coursesData } = useAssignmentCourses();

const createMutation = useCreateAssignment();
const updateMutation = useUpdateAssignment();
const patchMutation = usePatchAssignment();
const deleteMutation = useDeleteAssignment();
const uploadFileMutation = useUploadAssignmentFile();
const deleteFileMutation = useDeleteAssignmentFile();
const aiReviewMutation = useTriggerAssignmentAIReview();

const fileInputRef = ref<HTMLInputElement | null>(null);
const uploadTargetAssignmentId = ref<string | null>(null);
const reviewModalAssignment = ref<AssignmentData | null>(null);

const assignments = computed(() => assignmentsData.value?.items || []);
const allAssignments = computed(
  () => allAssignmentsData.value?.items || assignments.value
);
const courses = computed(() => coursesData.value?.items || []);

const tabItems = computed(() => [
  { id: 'all', label: 'Tất cả', badgeCount: allAssignments.value.length },
  {
    id: 'pending',
    label: 'Chưa làm',
    badgeCount: allAssignments.value.filter((a) => a.status === 'pending').length,
  },
  {
    id: 'in_progress',
    label: 'Đang làm',
    badgeCount: allAssignments.value.filter((a) => a.status === 'in_progress').length,
  },
  {
    id: 'completed',
    label: 'Đã hoàn thành',
    badgeCount: allAssignments.value.filter((a) => a.status === 'completed').length,
  },
]);

const getCourseLabel = (courseId: string) => {
  const course = courses.value.find((c) => c.id === courseId);
  if (!course) return 'Học phần chung';
  return course.course_code ? `${course.course_code} • ${course.name}` : course.name;
};

const openCreateModal = () => {
  editingAssignment.value = null;
  formTitle.value = '';
  formDesc.value = '';
  formCourseId.value = courses.value[0]?.id || '';
  formDueAt.value = '2026-11-20T16:59';
  formPriority.value = 'medium';
  formStatus.value = 'pending';
  isFormOpen.value = true;
};

const handleOpenProjectDetail = (item: AssignmentData) => {
  detailAssignment.value = item;
  const hasFiles = Boolean(item.files && item.files.length > 0);
  if (item.status === 'pending' && !hasFiles) {
    patchMutation.mutate({ id: item.id, payload: { status: 'in_progress' } });
  }
};

const openEditModal = (item: AssignmentData) => {
  editingAssignment.value = item;
  formTitle.value = item.title;
  formDesc.value = item.description || '';
  formCourseId.value = item.course_id;
  formDueAt.value = item.due_at ? item.due_at.slice(0, 16) : '';
  formPriority.value = (item.priority as 'low' | 'medium' | 'high') || 'medium';
  formStatus.value = (item.status as 'pending' | 'in_progress' | 'completed') || 'pending';
  isFormOpen.value = true;
};

const handleSubmitForm = () => {
  if (!formTitle.value.trim()) return;

  const targetCourseId =
    formCourseId.value ||
    courses.value[0]?.id ||
    '22222222-2222-4222-8222-222222222221';
  const dueIso = formDueAt.value ? new Date(formDueAt.value).toISOString() : null;

  if (editingAssignment.value) {
    updateMutation.mutate(
      {
        id: editingAssignment.value.id,
        payload: {
          title: formTitle.value.trim(),
          description: formDesc.value.trim() || null,
          due_at: dueIso,
          priority: formPriority.value,
          status: formStatus.value,
        },
      },
      {
        onSuccess: () => {
          isFormOpen.value = false;
          uiStore.addToast({
            title: 'Đã cập nhật bài tập',
            description: `Bài tập "${formTitle.value.trim()}" đã được lưu thành công.`,
            variant: 'success',
          });
        },
        onError: () => {
          uiStore.addToast({
            title: 'Không thể cập nhật bài tập',
            description: 'Đã xảy ra lỗi khi lưu bài tập. Vui lòng thử lại.',
            variant: 'error',
          });
        },
      }
    );
  } else {
    createMutation.mutate(
      {
        course_id: targetCourseId,
        title: formTitle.value.trim(),
        description: formDesc.value.trim() || null,
        due_at: dueIso,
        priority: formPriority.value,
        status: formStatus.value,
      },
      {
        onSuccess: (created) => {
          isFormOpen.value = false;
          uiStore.addToast({
            title: 'Đã thêm bài tập mới',
            description: `Nhiệm vụ "${created.title}" đã được thêm vào danh sách.`,
            variant: 'success',
          });
        },
        onError: () => {
          uiStore.addToast({
            title: 'Không thể tạo bài tập',
            description: 'Vui lòng kiểm tra lại thông tin và thử lại.',
            variant: 'error',
          });
        },
      }
    );
  }
};

const isDueSoonOrOverdue = (dueAt?: string | null): boolean => {
  if (!dueAt) return false;
  const dueMs = new Date(dueAt).getTime();
  if (Number.isNaN(dueMs)) return false;
  const diffDays = (dueMs - Date.now()) / (1000 * 60 * 60 * 24);
  return diffDays <= 5;
};

const handleStatusChange = (
  item: AssignmentData,
  nextStatus: 'pending' | 'in_progress' | 'completed'
) => {
  patchMutation.mutate(
    { id: item.id, payload: { status: nextStatus } },
    {
      onSuccess: () => {
        const statusLabel =
          nextStatus === 'completed'
            ? 'Đã hoàn thành'
            : nextStatus === 'in_progress'
              ? 'Đang làm'
              : 'Chưa làm';
        uiStore.addToast({
          title: 'Đã đổi trạng thái bài tập',
          description: `"${item.title}" chuyển sang trạng thái: ${statusLabel}.`,
          variant: 'success',
        });
      },
      onError: () => {
        uiStore.addToast({
          title: 'Lỗi cập nhật trạng thái',
          description: 'Không thể cập nhật trạng thái bài tập lúc này.',
          variant: 'error',
        });
      },
    }
  );
};

const handleDelete = (item: AssignmentData) => {
  deleteMutation.mutate(item.id, {
    onSuccess: () => {
      uiStore.addToast({
        title: 'Đã xóa bài tập',
        description: `Đã xóa "${item.title}" khỏi danh sách nhiệm vụ.`,
        variant: 'info',
      });
    },
    onError: () => {
      uiStore.addToast({
        title: 'Không thể xóa bài tập',
        description: 'Đã xảy ra lỗi khi xóa bài tập.',
        variant: 'error',
      });
    },
  });
};

const handleDeleteFile = (assignmentId: string, fileId: string) => {
  deleteFileMutation.mutate(
    { assignmentId, fileId },
    {
      onSuccess: () =>
        uiStore.addToast({
          title: 'Đã xóa tệp bài làm',
          variant: 'info',
        }),
      onError: (err) =>
        uiStore.addToast({
          title: 'Không thể xóa tệp',
          description: err instanceof Error ? err.message : undefined,
          variant: 'error',
        }),
    }
  );
};

const handleTriggerUpload = (assignmentId: string) => {
  uploadTargetAssignmentId.value = assignmentId;
  fileInputRef.value?.click();
};

const handleFileSelected = (event: Event) => {
  const input = event.target as HTMLInputElement;
  const selectedFile = input.files?.[0];
  const targetId = uploadTargetAssignmentId.value;
  input.value = '';
  if (!selectedFile || !targetId) return;
  uploadFileMutation.mutate(
    { assignmentId: targetId, file: selectedFile },
    {
      onSuccess: (uploaded) =>
        uiStore.addToast({
          title: 'Đã nộp file bài làm',
          description: `Tệp "${uploaded.file_name}" đã được lưu thành công.`,
          variant: 'success',
        }),
      onError: (err) =>
        uiStore.addToast({
          title: 'Tải file lên thất bại',
          description:
            err instanceof Error
              ? err.message
              : 'Vui lòng kiểm tra định dạng/dung lượng tệp.',
          variant: 'error',
        }),
    }
  );
};

const handleTriggerAIReview = (assignmentId: string) => {
  aiReviewMutation.mutate(assignmentId, {
    onSuccess: () =>
      uiStore.addToast({
        title: 'Đã gửi AI chấm bài tập lớn',
        description: 'Hệ thống đang phân tích tệp bài làm của bạn.',
        variant: 'success',
      }),
    onError: (err) =>
      uiStore.addToast({
        title: 'Không thể chấm AI',
        description: err instanceof Error ? err.message : 'Vui lòng thử lại.',
        variant: 'error',
      }),
  });
};

const getPriorityVariant = (priority?: string | null) =>
  priority === 'high' ? 'danger' : priority === 'medium' ? 'warning' : 'neutral';

const getPriorityLabel = (priority?: string | null) =>
  priority === 'high'
    ? 'Ưu tiên: Cao'
    : priority === 'medium'
      ? 'Ưu tiên: Trung bình'
      : 'Ưu tiên: Thấp';
</script>

<template>
  <div class="space-y-6">
    <!-- Header -->
    <div
      class="flex flex-col sm:flex-row items-start sm:items-center justify-between gap-4 bg-white p-6 rounded-2xl border border-[#E5E7EB] shadow-2xs"
    >
      <div>
        <h1 class="text-xl sm:text-2xl font-extrabold text-[#334155] tracking-tight">
          Bài tập &amp; Nhiệm vụ
        </h1>
        <p class="text-xs sm:text-sm text-[#64748B] mt-1">
          Theo dõi hạn nộp bài tập lớn, deadline bài tập tuần và trạng thái hoàn thành.
        </p>
      </div>

      <Button variant="primary" size="sm" @click="openCreateModal">
        <template #leftIcon>
          <Plus class="w-4 h-4" />
        </template>
        Thêm bài tập
      </Button>
    </div>

    <!-- Filters & Status Tabs -->
    <div class="flex flex-col lg:flex-row lg:items-center justify-between gap-4">
      <Tabs
        :active-id="activeTab"
        :items="tabItems"
        @change="activeTab = $event"
      />

      <div class="flex flex-wrap items-center gap-2.5">
        <select
          v-model="selectedCourseId"
          aria-label="Lọc theo môn học"
          class="px-3 py-2 rounded-xl border border-[#E5E7EB] bg-white text-xs font-medium text-[#334155] focus:outline-none focus:ring-2 focus:ring-[#7C3AED]"
        >
          <option value="all">Tất cả môn học</option>
          <option v-for="c in courses" :key="c.id" :value="c.id">
            {{ c.course_code ? `${c.course_code} - ${c.name}` : c.name }}
          </option>
        </select>

        <select
          v-model="selectedPriority"
          aria-label="Lọc theo mức ưu tiên"
          class="px-3 py-2 rounded-xl border border-[#E5E7EB] bg-white text-xs font-medium text-[#334155] focus:outline-none focus:ring-2 focus:ring-[#7C3AED]"
        >
          <option value="all">Mọi độ ưu tiên</option>
          <option value="high">Ưu tiên cao</option>
          <option value="medium">Ưu tiên vừa</option>
          <option value="low">Ưu tiên thấp</option>
        </select>
      </div>
    </div>

    <!-- State 1: Loading -->
    <div v-if="isLoading" class="space-y-4">
      <Card v-for="n in 3" :key="n" class="p-5 space-y-3">
        <div class="flex items-center justify-between">
          <Skeleton class-name="h-5 w-40" />
          <Skeleton class-name="h-5 w-24" />
        </div>
        <Skeleton class-name="h-6 w-2/3" />
        <Skeleton class-name="h-4 w-1/2" />
      </Card>
    </div>

    <!-- State 2: Error -->
    <Card
      v-if="isError && !isLoading"
      class="p-8 text-center space-y-3 border-red-200 bg-red-50/40"
    >
      <AlertCircle class="w-10 h-10 text-[#EF4444] mx-auto" />
      <h2 class="text-base font-bold text-[#334155]">Không thể tải danh sách bài tập</h2>
      <p class="text-xs text-[#64748B]">
        Đã xảy ra sự cố kết nối khi lấy dữ liệu bài tập. Vui lòng thử lại.
      </p>
      <div>
        <Button variant="primary" size="sm" @click="refetch()">
          Thử tải lại
        </Button>
      </div>
    </Card>

    <!-- State 3: Empty -->
    <Card
      v-if="!isLoading && !isError && assignments.length === 0"
      class="p-10 text-center space-y-3"
    >
      <ClipboardList class="w-10 h-10 text-[#7C3AED] mx-auto" :stroke-width="2" />
      <h2 class="text-base font-bold text-[#334155]">Chưa có bài tập nào trong mục này</h2>
      <p class="text-xs text-[#64748B] max-w-md mx-auto">
        Hãy thêm bài tập mới hoặc điều chỉnh bộ lọc để theo dõi hạn nộp trực tuyến và tiến độ hoàn thành.
      </p>
      <div class="pt-1">
        <Button variant="primary" size="sm" @click="openCreateModal">
          <template #leftIcon>
            <Plus class="w-4 h-4" />
          </template>
          Thêm bài tập đầu tiên
        </Button>
      </div>
    </Card>

    <!-- State 4: Data List -->
    <div v-if="!isLoading && !isError && assignments.length > 0" class="space-y-4">
      <Card
        v-for="item in assignments"
        :key="item.id"
        hoverable
        class="flex flex-col lg:flex-row lg:items-center justify-between gap-4"
      >
        <div class="space-y-2 min-w-0 flex-1">
          <div class="flex flex-wrap items-center gap-2">
            <Badge :variant="getPriorityVariant(item.priority)">
              {{ getPriorityLabel(item.priority) }}
            </Badge>
            <Badge
              :variant="
                item.status === 'completed'
                  ? 'success'
                  : item.status === 'in_progress'
                    ? 'lavender'
                    : 'neutral'
              "
            >
              {{
                item.status === 'completed'
                  ? 'Đã hoàn thành'
                  : item.status === 'in_progress'
                    ? 'Đang làm'
                    : 'Chưa làm'
              }}
            </Badge>
            <span
              class="inline-flex items-center gap-1 text-xs font-semibold text-on-primary-container bg-primary-container border border-primary-border/40 px-2.5 py-0.5 rounded-lg"
            >
              <BookOpen class="w-3.5 h-3.5" />
              <span>{{ getCourseLabel(item.course_id) }}</span>
            </span>
          </div>

          <button
            type="button"
            class="block w-full text-left group cursor-pointer focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-primary rounded-lg"
            @click="handleOpenProjectDetail(item)"
          >
            <h2
              :class="[
                'text-base font-bold group-hover:text-primary transition-colors',
                item.status === 'completed' ? 'text-[#94A3B8] line-through' : 'text-[#334155]',
              ]"
            >
              {{ formatProjectTitle(item.title) }}
            </h2>
            <p
              v-if="item.description"
              class="text-xs text-[#64748B] leading-relaxed line-clamp-2 mt-1"
            >
              {{ getShortProjectExcerpt(item.description) }}
            </p>
          </button>

          <!-- Submitted Files & AI Review Status for Projects / Major Assignments -->
          <div class="pt-2 space-y-2">
            <div v-if="item.files && item.files.length > 0" class="flex flex-wrap gap-2">
              <span
                v-for="f in item.files"
                :key="f.id"
                class="inline-flex items-center gap-1.5 px-2.5 py-1 rounded-lg bg-surface-container-low border border-border text-xs font-medium text-text-primary"
              >
                <FileText class="w-3.5 h-3.5 text-primary-text shrink-0" />
                <span class="max-w-[180px] truncate">{{ f.file_name }}</span>
                <span class="text-[10px] text-text-muted">
                  ({{ Math.max(1, Math.round(f.file_size_bytes / 1024)) }} KB)
                </span>
                <button
                  type="button"
                  :aria-label="`Xóa tệp ${f.file_name}`"
                  class="text-text-muted hover:text-error cursor-pointer"
                  @click="handleDeleteFile(item.id, f.id)"
                >
                  <X class="w-3.5 h-3.5" />
                </button>
              </span>
            </div>

            <div class="flex flex-wrap items-center gap-2">
              <Button
                v-if="item.status !== 'completed'"
                type="button"
                variant="outline"
                size="sm"
                :is-loading="
                  uploadFileMutation.isPending.value && uploadTargetAssignmentId === item.id
                "
                @click="handleTriggerUpload(item.id)"
              >
                <template #leftIcon>
                  <Upload class="w-3.5 h-3.5" />
                </template>
                Nộp file bài làm
              </Button>

              <Button
                v-if="item.files && item.files.length > 0"
                type="button"
                variant="secondary"
                size="sm"
                :disabled="item.ai_review_status === 'grading'"
                @click="handleTriggerAIReview(item.id)"
              >
                <template #leftIcon>
                  <Loader2
                    v-if="item.ai_review_status === 'grading'"
                    class="w-3.5 h-3.5 animate-spin"
                  />
                  <Sparkles v-else class="w-3.5 h-3.5" />
                </template>
                {{
                  item.ai_review_status === 'grading'
                    ? 'AI đang chấm...'
                    : item.ai_review_status === 'graded'
                      ? 'Chấm lại bằng AI'
                      : 'Chấm & Nhận xét AI'
                }}
              </Button>

              <button
                v-if="item.ai_review_status === 'graded' && item.ai_score != null"
                type="button"
                class="inline-flex items-center gap-1.5 px-3 py-1 rounded-lg bg-success-container text-on-success-container border border-success-border text-xs font-bold hover:opacity-90 cursor-pointer"
                @click="reviewModalAssignment = item"
              >
                <span>
                  Điểm AI: {{ item.ai_score }}/{{ item.ai_max_score ?? 10 }}
                </span>
                <span class="underline">Xem nhận xét</span>
              </button>

              <button
                v-if="item.ai_review_status === 'grading_failed'"
                type="button"
                class="inline-flex items-center gap-1.5 px-3 py-1 rounded-lg bg-error-container text-on-error-container border border-error-border text-xs font-semibold cursor-pointer"
                @click="reviewModalAssignment = item"
              >
                <span>Lỗi chấm AI — Xem chi tiết</span>
              </button>
            </div>
          </div>
        </div>

        <div
          class="flex flex-wrap items-center justify-between lg:justify-end gap-3 shrink-0 pt-3 lg:pt-0 border-t lg:border-t-0 border-[#E5E7EB]"
        >
          <div class="text-left lg:text-right text-xs">
            <span class="text-[#64748B] inline-flex items-center gap-1">
              <Clock class="w-3.5 h-3.5 text-[#7C3AED]" />
              Hạn nộp:
            </span>
            <span
              :class="[
                'font-mono font-bold tabular-nums block',
                item.status === 'completed'
                  ? 'text-emerald-600'
                  : isDueSoonOrOverdue(item.due_at)
                    ? 'text-[#EF4444]'
                    : 'text-[#334155]',
              ]"
            >
              {{
                item.due_at
                  ? new Date(item.due_at).toLocaleDateString('vi-VN')
                  : 'Không thời hạn'
              }}
            </span>
          </div>

          <template v-if="!isSystemProject(item)">
            <!-- Quick status selector -->
            <select
              :aria-label="`Trạng thái của ${item.title}`"
              :value="item.status"
              class="px-2.5 py-1.5 rounded-xl border border-[#E5E7EB] bg-[#F8FAFC] text-xs font-semibold text-[#334155] focus:outline-none focus:ring-2 focus:ring-[#7C3AED]"
              @change="
                handleStatusChange(
                  item,
                  ($event.target as HTMLSelectElement).value as
                    | 'pending'
                    | 'in_progress'
                    | 'completed'
                )
              "
            >
              <option value="pending">Chưa làm</option>
              <option value="in_progress">Đang làm</option>
              <option value="completed">Đã hoàn thành</option>
            </select>

            <Button
              :variant="item.status === 'completed' ? 'outline' : 'secondary'"
              size="sm"
              @click="
                handleStatusChange(
                  item,
                  item.status === 'completed' ? 'in_progress' : 'completed'
                )
              "
            >
              <template #leftIcon>
                <CheckCircle2 class="w-4 h-4" />
              </template>
              {{ item.status === 'completed' ? 'Hoàn tác' : 'Hoàn thành' }}
            </Button>

            <div class="flex items-center gap-1">
              <button
                type="button"
                :aria-label="`Sửa ${item.title}`"
                class="p-2 rounded-xl text-[#64748B] hover:text-[#7C3AED] hover:bg-[#EDE9FE]/50 transition-colors cursor-pointer"
                @click="openEditModal(item)"
              >
                <Pencil class="w-4 h-4" />
              </button>
              <button
                type="button"
                :aria-label="`Xóa ${item.title}`"
                class="p-2 rounded-xl text-[#64748B] hover:text-[#EF4444] hover:bg-red-50 transition-colors cursor-pointer"
                @click="handleDelete(item)"
              >
                <Trash2 class="w-4 h-4" />
              </button>
            </div>
          </template>
        </div>
      </Card>
    </div>

    <!-- Hidden file input for project / assignment file submission -->
    <input
      ref="fileInputRef"
      type="file"
      accept=".pdf,.docx,.pptx,.png,.jpg,.jpeg,.txt,.md,.py,.js,.ts,.java,.cpp,.c,.cs,.html,.css,.json,.sql"
      class="hidden"
      @change="handleFileSelected"
    />

    <!-- AI Review Result Modal -->
    <Modal
      :is-open="Boolean(reviewModalAssignment)"
      :title="
        reviewModalAssignment
          ? `Đánh giá AI: ${reviewModalAssignment.title}`
          : 'Đánh giá AI'
      "
      max-width-class="max-w-2xl"
      @close="reviewModalAssignment = null"
    >
      <div v-if="reviewModalAssignment" class="space-y-4">
        <div
          v-if="reviewModalAssignment.ai_score != null"
          class="p-4 rounded-xl bg-primary-container/50 border border-primary-border flex items-center justify-between"
        >
          <span class="text-sm font-bold text-text-primary">
            Điểm đánh giá tham khảo
          </span>
          <span class="text-xl font-extrabold text-primary-text tabular-nums">
            {{ reviewModalAssignment.ai_score }} / {{ reviewModalAssignment.ai_max_score ?? 10 }}
          </span>
        </div>

        <div
          v-if="
            reviewModalAssignment.ai_rubric_breakdown &&
            reviewModalAssignment.ai_rubric_breakdown.length > 0
          "
          class="space-y-2"
        >
          <h3 class="text-xs font-bold uppercase tracking-wider text-text-secondary">
            Chi tiết Rubric
          </h3>
          <div class="space-y-2">
            <div
              v-for="(crit, idx) in reviewModalAssignment.ai_rubric_breakdown"
              :key="idx"
              class="p-3 rounded-xl bg-surface-container-low border border-border space-y-1"
            >
              <div class="flex items-center justify-between gap-2 text-xs font-bold text-text-primary">
                <span>{{ crit.criterion }}</span>
                <span class="text-primary-text tabular-nums">
                  {{ crit.score }} / {{ crit.max_score }}
                </span>
              </div>
              <p class="text-xs text-text-secondary leading-relaxed">
                {{ crit.comment }}
              </p>
            </div>
          </div>
        </div>

        <div v-if="reviewModalAssignment.ai_feedback" class="space-y-1.5">
          <h3 class="text-xs font-bold uppercase tracking-wider text-text-secondary">
            Nhận xét chi tiết
          </h3>
          <div class="p-4 rounded-xl bg-surface border border-border">
            <AIMarkdown :content="reviewModalAssignment.ai_feedback" />
          </div>
        </div>
      </div>
    </Modal>

    <!-- Modal Chi tiết nội dung Đồ án / Bài tập -->
    <Modal
      :is-open="Boolean(detailAssignment)"
      :title="detailAssignment ? formatProjectTitle(detailAssignment.title) : 'Chi tiết đồ án'"
      max-width-class="max-w-4xl"
      @close="detailAssignment = null"
    >
      <div v-if="detailAssignment" class="space-y-4">
        <div class="flex flex-wrap items-center gap-2 pb-3 border-b border-border">
          <Badge :variant="getPriorityVariant(detailAssignment.priority)">
            Ưu tiên:{{ ' ' }}
            {{
              detailAssignment.priority === 'high'
                ? 'Cao'
                : detailAssignment.priority === 'medium'
                  ? 'Trung bình'
                  : detailAssignment.priority === 'low'
                    ? 'Thấp'
                    : detailAssignment.priority || 'Trung bình'
            }}
          </Badge>
          <Badge :variant="detailAssignment.status === 'completed' ? 'success' : 'lavender'">
            {{
              detailAssignment.status === 'completed'
                ? 'Đã hoàn thành'
                : detailAssignment.status === 'in_progress'
                  ? 'Đang làm'
                  : 'Chưa làm'
            }}
          </Badge>
          <span class="text-xs font-mono text-text-secondary tabular-nums">
            Hạn:{{ ' ' }}
            {{
              detailAssignment.due_at
                ? new Date(detailAssignment.due_at).toLocaleDateString('vi-VN')
                : 'Không có'
            }}
          </span>
        </div>

        <div
          v-if="detailAssignment.description"
          class="text-sm text-text-primary leading-relaxed"
        >
          <AIMarkdown :content="detailAssignment.description" />
        </div>
        <p v-else class="text-xs text-text-secondary italic">
          Chưa có nội dung mô tả chi tiết cho đồ án này.
        </p>
      </div>

      <template #footer>
        <Button variant="ghost" size="md" @click="detailAssignment = null">
          Đóng
        </Button>
      </template>
    </Modal>

    <!-- Modal Thêm / Chỉnh sửa Bài tập -->
    <Modal
      :is-open="isFormOpen"
      :title="editingAssignment ? 'Chỉnh sửa Bài tập' : 'Thêm Bài tập mới'"
      @close="isFormOpen = false"
    >
      <form class="space-y-4" @submit.prevent="handleSubmitForm">
        <div v-if="!editingAssignment" class="space-y-1.5">
          <label class="block text-sm font-medium text-[#334155]">
            Môn học *
          </label>
          <select
            v-model="formCourseId"
            required
            class="w-full px-3.5 py-2.5 rounded-xl border border-[#E5E7EB] bg-white text-xs sm:text-sm text-[#334155] focus:outline-none focus:ring-2 focus:ring-[#7C3AED]"
          >
            <option v-for="c in courses" :key="c.id" :value="c.id">
              {{ c.course_code ? `[${c.course_code}] ${c.name}` : c.name }}
            </option>
          </select>
        </div>

        <Input
          v-model="formTitle"
          label="Tiêu đề bài tập *"
          placeholder="VD: Bài tập lớn cài đặt thuật toán Dijkstra"
          required
        />

        <Input
          v-model="formDesc"
          label="Mô tả yêu cầu"
          placeholder="Ghi chú chi tiết về yêu cầu nộp bài..."
        />

        <div class="grid grid-cols-1 sm:grid-cols-3 gap-3">
          <Input
            v-model="formDueAt"
            label="Hạn nộp"
            type="datetime-local"
          />

          <div class="space-y-1.5">
            <label class="block text-sm font-medium text-[#334155]">
              Độ ưu tiên
            </label>
            <select
              v-model="formPriority"
              class="w-full px-3.5 py-2.5 rounded-xl border border-[#E5E7EB] bg-white text-xs sm:text-sm text-[#334155] focus:outline-none focus:ring-2 focus:ring-[#7C3AED]"
            >
              <option value="low">Ưu tiên thấp</option>
              <option value="medium">Ưu tiên vừa</option>
              <option value="high">Ưu tiên cao</option>
            </select>
          </div>

          <div class="space-y-1.5">
            <label class="block text-sm font-medium text-[#334155]">
              Trạng thái
            </label>
            <select
              v-model="formStatus"
              class="w-full px-3.5 py-2.5 rounded-xl border border-[#E5E7EB] bg-white text-xs sm:text-sm text-[#334155] focus:outline-none focus:ring-2 focus:ring-[#7C3AED]"
            >
              <option value="pending">Chưa làm</option>
              <option value="in_progress">Đang làm</option>
              <option value="completed">Đã hoàn thành</option>
            </select>
          </div>
        </div>

        <div class="pt-2 flex justify-end gap-2">
          <Button
            type="button"
            variant="outline"
            size="sm"
            @click="isFormOpen = false"
          >
            Hủy
          </Button>
          <Button
            type="submit"
            variant="primary"
            size="sm"
            :is-loading="createMutation.isPending.value || updateMutation.isPending.value"
          >
            {{ editingAssignment ? 'Cập nhật bài tập' : 'Lưu bài tập' }}
          </Button>
        </div>
      </form>
    </Modal>
  </div>
</template>
