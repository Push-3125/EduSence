<script setup lang="ts">
import { computed, onUnmounted, ref, watch } from 'vue';
import { RouterLink, useRoute } from 'vue-router';
import {
  FileText,
  Upload,
  Folder,
  ChevronRight,
  ChevronDown,
  Trash2,
  Plus,
  X,
  Search,
  Filter,
} from 'lucide-vue-next';
import Card from '../../components/ui/Card.vue';
import Button from '../../components/ui/Button.vue';
import Badge from '../../components/ui/Badge.vue';
import Skeleton from '../../components/ui/Skeleton.vue';
import Modal from '../../components/ui/Modal.vue';
import Input from '../../components/ui/Input.vue';
import { EDUSENSE_3D_ASSETS } from '../../components/ui/edusenseAssets';
import { useUIStore } from '../../stores/ui';
import {
  useDocuments,
  useCourses,
  useDeleteDocument,
  useRetryDocument,
  useAddDocumentTag,
  useRemoveDocumentTag,
} from './composables';
import {
  DOCUMENT_ROLE_OPTIONS,
  groupDocumentsByFolder,
  type DocumentData,
  type DocumentRole,
} from '../../types';
import { useUploadQueue } from './useUploadQueue';
import UploadQueueTray from './UploadQueueTray.vue';
import DropzoneArea from './DropzoneArea.vue';
import DocumentItemCard from './DocumentItemCard.vue';
import DocumentSummaryModal from './DocumentSummaryModal.vue';

const route = useRoute();
const uiStore = useUIStore();

const selectedCourseId = ref(
  typeof route.query.course_id === 'string' ? route.query.course_id : 'all',
);
const selectedStatus = ref('all');
const selectedFileType = ref('all');
const selectedRoleFilter = ref('all');
const uploadRole = ref<DocumentRole>('lecture');
const uploadCourseId = ref(
  typeof route.query.course_id === 'string' ? route.query.course_id : '',
);
const isUploadModalOpen = ref(false);
const searchQuery = ref(typeof route.query.q === 'string' ? route.query.q : '');
const debouncedQuery = ref(searchQuery.value);
const expandedCourseIds = ref<Record<string, boolean>>({});
const expandedFolderKeys = ref<Record<string, boolean>>({});

const tagModalDoc = ref<DocumentData | null>(null);
const newTagName = ref('');
const deletingDoc = ref<DocumentData | null>(null);
const summaryModalDoc = ref<DocumentData | null>(null);

const uploadQueue = useUploadQueue();

let searchDebounceTimer: ReturnType<typeof setTimeout> | null = null;
watch(searchQuery, (val) => {
  if (searchDebounceTimer !== null) clearTimeout(searchDebounceTimer);
  searchDebounceTimer = setTimeout(() => {
    debouncedQuery.value = val;
  }, 300);
});

onUnmounted(() => {
  if (searchDebounceTimer !== null) clearTimeout(searchDebounceTimer);
});

watch(
  () => route.query.q,
  (q) => {
    if (typeof q === 'string' && q !== searchQuery.value) {
      searchQuery.value = q;
      debouncedQuery.value = q;
    }
  },
);

const toggleCourseExpand = (courseId: string) => {
  expandedCourseIds.value = {
    ...expandedCourseIds.value,
    [courseId]: !expandedCourseIds.value[courseId],
  };
};

const toggleFolderExpand = (courseId: string, roleKey: DocumentRole) => {
  const key = `${courseId}:${roleKey}`;
  expandedFolderKeys.value = {
    ...expandedFolderKeys.value,
    [key]: !expandedFolderKeys.value[key],
  };
};

const { data: coursesData, isLoading: isLoadingCourses } = useCourses();
const courses = computed(() => coursesData.value?.items || []);

const documentsQueryParams = computed(() => ({
  course_id: selectedCourseId.value !== 'all' ? selectedCourseId.value : undefined,
  status: selectedStatus.value !== 'all' ? selectedStatus.value : undefined,
  file_type: selectedFileType.value !== 'all' ? selectedFileType.value : undefined,
  document_role:
    selectedRoleFilter.value !== 'all' ? (selectedRoleFilter.value as DocumentRole) : undefined,
  q: debouncedQuery.value.trim() || undefined,
  sort_by: 'created_at' as const,
  sort_order: 'desc' as const,
  skip: 0,
  limit: 100,
}));

const {
  data: documentsData,
  isLoading: isLoadingDocs,
  isError: isDocsError,
  refetch: refetchDocs,
} = useDocuments(documentsQueryParams);
const { data: allDocumentsData } = useDocuments({
  sort_by: 'created_at',
  sort_order: 'desc',
  skip: 0,
  limit: 100,
});

const deleteMutation = useDeleteDocument();
const retryDocMutation = useRetryDocument();
const addTagMutation = useAddDocumentTag();
const removeTagMutation = useRemoveDocumentTag();

const documents = computed(() => {
  const raw = documentsData.value?.items || [];
  const activeCourseIds = new Set(courses.value.map((c) => c.id));
  return raw.filter((doc) => Boolean(doc.course_id) && activeCourseIds.has(doc.course_id as string));
});

const allActiveDocuments = computed(() => {
  const raw = allDocumentsData.value?.items || [];
  const activeCourseIds = new Set(courses.value.map((c) => c.id));
  return raw.filter((doc) => Boolean(doc.course_id) && activeCourseIds.has(doc.course_id as string));
});

const totalDocsForStats = computed(() => allActiveDocuments.value.length);
const readyCount = computed(
  () => allActiveDocuments.value.filter((d) => d.status === 'embedded').length,
);

const isDefaultFolderView = computed(
  () =>
    selectedCourseId.value === 'all' &&
    searchQuery.value.trim() === '' &&
    selectedStatus.value === 'all' &&
    selectedRoleFilter.value === 'all',
);

const hasActiveFilter = computed(
  () =>
    selectedCourseId.value !== 'all' ||
    selectedStatus.value !== 'all' ||
    selectedFileType.value !== 'all' ||
    selectedRoleFilter.value !== 'all' ||
    searchQuery.value.trim() !== '',
);

const resetFilters = () => {
  selectedCourseId.value = 'all';
  selectedStatus.value = 'all';
  selectedFileType.value = 'all';
  selectedRoleFilter.value = 'all';
  searchQuery.value = '';
};

const getCourse = (courseId?: string | null) => {
  if (!courseId) return null;
  return courses.value.find((c) => c.id === courseId) || null;
};

const getCourseDocs = (courseId: string) =>
  documents.value
    .filter((d) => d.course_id === courseId)
    .sort((a, b) =>
      (a.original_file_name || a.title || '').localeCompare(
        b.original_file_name || b.title || '',
        undefined,
        { numeric: true, sensitivity: 'base' },
      ),
    );

const handleRetry = (doc: DocumentData) => {
  retryDocMutation.mutate(doc.id, {
    onSuccess: () => {
      uiStore.addToast({
        title: 'Thử lại bóc tách',
        description: `Đang kích hoạt xử lý lại tài liệu "${doc.original_file_name}".`,
        variant: 'info',
      });
    },
    onError: (err: unknown) => {
      const msg = err instanceof Error ? err.message : undefined;
      uiStore.addToast({
        title: 'Thử lại thất bại',
        description: msg || 'Không thể kích hoạt xử lý lại.',
        variant: 'error',
      });
    },
  });
};

const handleFilesSelected = (files: File[], overrideCourseId?: string) => {
  if (!files || files.length === 0) return;

  const assignedCourseId =
    overrideCourseId ||
    (selectedCourseId.value !== 'all' ? selectedCourseId.value : courses.value[0]?.id);

  if (!assignedCourseId) {
    uiStore.addToast({
      title: 'Chưa có môn học',
      description: 'Vui lòng tạo hoặc chọn một môn học trước khi tải tài liệu lên.',
      variant: 'warning',
    });
    return;
  }

  isUploadModalOpen.value = false;
  uploadQueue.enqueueFiles(files, assignedCourseId, uploadRole.value);
};

const openUploadModal = () => {
  uploadCourseId.value =
    selectedCourseId.value !== 'all' ? selectedCourseId.value : courses.value[0]?.id || '';
  isUploadModalOpen.value = true;
};

const handleDeleteDoc = async () => {
  if (!deletingDoc.value) return;
  try {
    await deleteMutation.mutateAsync(deletingDoc.value.id);
    uiStore.addToast({
      title: 'Đã xóa tài liệu',
      description: `Tài liệu "${deletingDoc.value.title}" đã được xóa khỏi hệ thống.`,
      variant: 'success',
    });
    deletingDoc.value = null;
  } catch (err) {
    uiStore.addToast({
      title: 'Lỗi xóa tài liệu',
      description: err instanceof Error ? err.message : 'Không thể xóa tài liệu.',
      variant: 'error',
    });
  }
};

const handleAddTag = async () => {
  if (!tagModalDoc.value || !newTagName.value.trim()) return;
  const tagName = newTagName.value.trim();

  try {
    await addTagMutation.mutateAsync({
      documentId: tagModalDoc.value.id,
      payload: { name: tagName },
    });
    uiStore.addToast({
      title: 'Đã gắn nhãn',
      description: `Đã gắn nhãn "${tagName}" cho tài liệu.`,
      variant: 'success',
    });
    newTagName.value = '';
    tagModalDoc.value = {
      ...tagModalDoc.value,
      tags: [...(tagModalDoc.value.tags || []), tagName],
    };
  } catch (err) {
    uiStore.addToast({
      title: 'Lỗi gắn nhãn',
      description: err instanceof Error ? err.message : 'Không thể gắn nhãn.',
      variant: 'error',
    });
  }
};

const handleRemoveTag = async (tagName: string) => {
  if (!tagModalDoc.value) return;
  try {
    await removeTagMutation.mutateAsync({
      documentId: tagModalDoc.value.id,
      tagId: tagName,
    });
    uiStore.addToast({
      title: 'Đã gỡ nhãn',
      description: `Đã gỡ nhãn "${tagName}".`,
      variant: 'success',
    });
    tagModalDoc.value = {
      ...tagModalDoc.value,
      tags: (tagModalDoc.value.tags || []).filter((t) => t !== tagName),
    };
  } catch (err) {
    uiStore.addToast({
      title: 'Lỗi gỡ nhãn',
      description: err instanceof Error ? err.message : 'Không thể gỡ nhãn.',
      variant: 'error',
    });
  }
};

const handleDownload = (doc: DocumentData) => {
  if (doc.download_url && doc.download_url !== '#') {
    window.open(doc.download_url, '_blank');
  } else {
    uiStore.addToast({
      title: 'Đang tải xuống',
      description: `Bắt đầu tải về tài liệu "${doc.title}".`,
      variant: 'success',
    });
  }
};
</script>

<template>
  <div class="space-y-6">
    <!-- Top Asymmetric Bento Header -->
    <div class="grid grid-cols-1 lg:grid-cols-12 gap-4 items-stretch">
      <div class="lg:col-span-8 flex flex-col sm:flex-row items-start sm:items-center justify-between gap-4 bg-surface p-6 rounded-2xl border border-border shadow-[var(--elevation-card)]">
        <div class="flex items-center gap-4">
          <img
            :src="EDUSENSE_3D_ASSETS.rag"
            alt="Kho Tài liệu Học tập AI"
            class="hidden sm:block w-16 h-16 rounded-2xl object-cover border border-primary-border shadow-2xs shrink-0"
          />
          <div>
            <div class="flex items-center gap-2 flex-wrap">
              <h1 class="text-xl sm:text-2xl font-extrabold text-text-primary tracking-tight">
                Kho Tài liệu Học tập
              </h1>
              <Badge variant="lavender">{{ documents.length }} tài liệu</Badge>
            </div>
            <p class="text-xs sm:text-sm text-text-secondary mt-1">
              Tổng hợp toàn bộ giáo trình, slide bài giảng và đề cương được phân loại tự động theo từng môn học.
            </p>
          </div>
        </div>
      </div>

      <div class="lg:col-span-4 rounded-2xl bg-primary-container/60 border border-primary-border p-5 flex items-center justify-between gap-4 shadow-[var(--elevation-card)]">
        <div class="space-y-1">
          <span class="text-[10px] font-mono uppercase tracking-wider text-on-primary-container font-bold">
            Trạng thái Vector RAG
          </span>
          <p class="text-lg font-extrabold text-text-primary tabular-nums">
            {{ readyCount }} / {{ totalDocsForStats }} tệp sẵn sàng
          </p>
          <p class="text-xs text-text-secondary">
            Đã phân rã đoạn văn &amp; sẵn sàng đối chiếu AI
          </p>
        </div>
        <FileText class="w-8 h-8 text-primary-text shrink-0" :stroke-width="2.2" aria-hidden="true" />
      </div>
    </div>

    <!-- Drag & Drop Multi-file Upload Zone -->
    <DropzoneArea
      :document-role="uploadRole"
      :course-title="selectedCourseId !== 'all' ? getCourse(selectedCourseId)?.name : null"
      @update:document-role="uploadRole = $event"
      @files-selected="(files) => handleFilesSelected(files)"
    />

    <!-- Filter & Search Bar -->
    <div class="flex flex-col md:flex-row items-stretch md:items-center justify-between gap-3 bg-surface p-4 rounded-2xl border border-border shadow-[var(--elevation-card)]">
      <div class="relative flex-1">
        <Search class="w-4 h-4 absolute left-3.5 top-1/2 -translate-y-1/2 text-text-muted" aria-hidden="true" />
        <input
          v-model="searchQuery"
          type="text"
          placeholder="Tìm tài liệu theo tên, tệp tin hoặc nhãn..."
          aria-label="Tìm tài liệu theo tên, tệp tin hoặc nhãn"
          class="w-full pl-9 pr-4 py-2 rounded-lg bg-surface border border-outline text-xs font-medium text-text-primary placeholder:text-text-muted focus:outline-none focus:ring-2 focus:ring-primary focus:border-primary"
        />
      </div>

      <div class="flex items-center gap-2 overflow-x-auto pb-1 md:pb-0">
        <div class="flex items-center gap-1.5 text-xs text-text-secondary font-bold shrink-0">
          <Filter class="w-3.5 h-3.5 text-primary-text" aria-hidden="true" />
          <span>Lọc:</span>
        </div>
        <select
          v-model="selectedCourseId"
          aria-label="Chọn môn học"
          class="px-3 py-1.5 min-h-[36px] rounded-lg bg-surface border border-outline text-xs font-semibold text-text-primary focus:outline-none focus:ring-2 focus:ring-primary"
        >
          <option value="all">Tất cả môn</option>
          <option v-for="c in courses" :key="c.id" :value="c.id">
            {{ c.course_code ? `${c.course_code} - ` : '' }}{{ c.name }}
          </option>
        </select>

        <select
          v-model="selectedRoleFilter"
          aria-label="Chọn loại tài liệu"
          class="px-3 py-1.5 min-h-[36px] rounded-lg bg-surface border border-outline text-xs font-semibold text-text-primary focus:outline-none focus:ring-2 focus:ring-primary"
        >
          <option value="all">Mọi loại tài liệu</option>
          <option v-for="opt in DOCUMENT_ROLE_OPTIONS" :key="opt.value" :value="opt.value">
            {{ opt.label }}
          </option>
        </select>

        <select
          v-model="selectedStatus"
          aria-label="Chọn trạng thái"
          class="px-3 py-1.5 min-h-[36px] rounded-lg bg-surface border border-outline text-xs font-semibold text-text-primary focus:outline-none focus:ring-2 focus:ring-primary"
        >
          <option value="all">Mọi trạng thái</option>
          <option value="embedded">Sẵn sàng</option>
          <option value="processing">Đang xử lý</option>
        </select>

        <select
          v-model="selectedFileType"
          aria-label="Chọn định dạng"
          class="px-3 py-1.5 min-h-[36px] rounded-lg bg-surface border border-outline text-xs font-semibold text-text-primary focus:outline-none focus:ring-2 focus:ring-primary"
        >
          <option value="all">Mọi định dạng</option>
          <option value="application/pdf">PDF</option>
          <option value="application/vnd.openxmlformats-officedocument.wordprocessingml.document">
            Word (.docx)
          </option>
          <option value="application/vnd.openxmlformats-officedocument.presentationml.presentation">
            Slide (.pptx)
          </option>
          <option value="text/plain">Text (.txt)</option>
        </select>

        <button
          v-if="hasActiveFilter"
          type="button"
          class="text-xs text-primary-text hover:underline font-bold px-2 py-1 shrink-0 cursor-pointer"
          @click="resetFilters"
        >
          Đặt lại
        </button>
      </div>
    </div>

    <!-- Loading Skeleton -->
    <div v-if="isLoadingDocs || isLoadingCourses" class="space-y-6">
      <div class="space-y-3">
        <Skeleton class-name="h-6 w-48 rounded-lg" />
        <div class="grid grid-cols-1 md:grid-cols-2 lg:grid-cols-3 gap-4">
          <Skeleton class-name="h-44 rounded-3xl" />
          <Skeleton class-name="h-44 rounded-3xl" />
          <Skeleton class-name="h-44 rounded-3xl" />
        </div>
      </div>
    </div>

    <!-- Error State -->
    <Card v-else-if="isDocsError" class="p-8 text-center space-y-3 rounded-3xl">
      <p class="text-sm font-semibold text-rose-600">
        Không thể tải danh sách tài liệu từ máy chủ.
      </p>
      <Button variant="outline" size="sm" @click="refetchDocs()">
        Thử tải lại
      </Button>
    </Card>

    <!-- Main Content -->
    <template v-else>
      <!-- Chế độ xem toàn diện theo từng môn & 4 thư mục -->
      <div v-if="isDefaultFolderView" class="space-y-3">
        <div
          v-for="course in courses"
          :key="course.id"
          class="bg-surface rounded-2xl border border-border overflow-hidden shadow-[var(--elevation-card)]"
        >
          <div
            class="flex items-center justify-between gap-3 px-5 py-4 hover:bg-surface-container-low/60 transition-colors"
          >
            <button
              type="button"
              :aria-expanded="Boolean(expandedCourseIds[course.id])"
              class="flex-1 flex items-center gap-3 min-w-0 text-left cursor-pointer focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-primary rounded-lg"
              @click="toggleCourseExpand(course.id)"
            >
              <ChevronDown
                v-if="expandedCourseIds[course.id]"
                class="w-4 h-4 text-text-secondary shrink-0"
                aria-hidden="true"
              />
              <ChevronRight
                v-else
                class="w-4 h-4 text-text-secondary shrink-0"
                aria-hidden="true"
              />
              <Folder class="w-5 h-5 text-primary-text shrink-0" :stroke-width="2" aria-hidden="true" />
              <div class="min-w-0">
                <h2 class="text-sm sm:text-base font-extrabold text-text-primary truncate">
                  {{ course.name }}
                </h2>
                <span class="text-xs text-text-secondary font-medium">
                  Mã khóa học:
                  <strong class="text-primary-text">{{ course.course_code || 'Chung' }}</strong>
                  • {{ getCourseDocs(course.id).length }} tài liệu
                </span>
              </div>
            </button>

            <RouterLink
              :to="`/courses/${course.id}`"
              class="inline-flex items-center gap-1 text-xs font-semibold text-primary-text hover:underline shrink-0"
            >
              <span>Vào khóa học</span>
              <ChevronRight class="w-3.5 h-3.5" aria-hidden="true" />
            </RouterLink>
          </div>

          <div
            v-if="expandedCourseIds[course.id]"
            class="p-4 border-t border-border bg-surface-container-low/30 space-y-2.5"
          >
            <div
              v-for="folder in groupDocumentsByFolder(getCourseDocs(course.id))"
              :key="folder.key"
              class="bg-surface rounded-xl border border-border overflow-hidden"
            >
              <div
                role="button"
                tabindex="0"
                :aria-expanded="Boolean(expandedFolderKeys[`${course.id}:${folder.key}`])"
                class="flex items-center justify-between gap-3 px-4 py-3 cursor-pointer hover:bg-surface-container-low/60 transition-colors"
                @click="toggleFolderExpand(course.id, folder.key)"
                @keydown.enter.prevent="toggleFolderExpand(course.id, folder.key)"
                @keydown.space.prevent="toggleFolderExpand(course.id, folder.key)"
              >
                <div class="flex items-center gap-3 min-w-0">
                  <ChevronDown
                    v-if="expandedFolderKeys[`${course.id}:${folder.key}`]"
                    class="w-4 h-4 text-text-secondary shrink-0"
                    aria-hidden="true"
                  />
                  <ChevronRight
                    v-else
                    class="w-4 h-4 text-text-secondary shrink-0"
                    aria-hidden="true"
                  />
                  <Folder class="w-4 h-4 text-primary-text shrink-0" :stroke-width="2" aria-hidden="true" />
                  <div class="min-w-0">
                    <h3 class="text-sm font-bold text-text-primary truncate">{{ folder.label }}</h3>
                    <span class="text-xs text-text-secondary font-medium">
                      {{ folder.docs.length }} tài liệu
                    </span>
                  </div>
                </div>
              </div>

              <div
                v-if="expandedFolderKeys[`${course.id}:${folder.key}`]"
                class="p-4 border-t border-border bg-surface-container-low/20"
              >
                <div
                  v-if="folder.docs.length > 0"
                  class="grid grid-cols-1 md:grid-cols-2 lg:grid-cols-3 gap-4"
                >
                  <DocumentItemCard
                    v-for="doc in folder.docs"
                    :key="doc.id"
                    :doc="doc"
                    :is-retrying="retryDocMutation.isPending.value && retryDocMutation.variables.value === doc.id"
                    @download="handleDownload(doc)"
                    @manage-tag="tagModalDoc = doc"
                    @delete="deletingDoc = doc"
                    @retry="handleRetry(doc)"
                    @summarize="summaryModalDoc = doc"
                  />
                </div>
                <div
                  v-else
                  class="p-3 bg-surface rounded-lg border border-dashed border-border text-center text-xs text-text-muted"
                >
                  Chưa có tài liệu nào trong thư mục này.
                </div>
              </div>
            </div>
          </div>
        </div>
      </div>

      <!-- Chế độ xem theo kết quả lọc -->
      <div v-else class="space-y-4">
        <div class="flex items-center justify-between text-xs text-text-secondary">
          <span>
            Tìm thấy <strong>{{ documents.length }}</strong> tài liệu phù hợp
          </span>
        </div>

        <div v-if="documents.length > 0" class="grid grid-cols-1 md:grid-cols-2 lg:grid-cols-3 gap-4">
          <DocumentItemCard
            v-for="doc in documents"
            :key="doc.id"
            :doc="doc"
            :course-name="getCourse(doc.course_id)?.name"
            :course-code="getCourse(doc.course_id)?.course_code"
            :is-retrying="retryDocMutation.isPending.value && retryDocMutation.variables.value === doc.id"
            @download="handleDownload(doc)"
            @manage-tag="tagModalDoc = doc"
            @delete="deletingDoc = doc"
            @retry="handleRetry(doc)"
            @summarize="summaryModalDoc = doc"
          />
        </div>

        <Card v-else class="p-8 text-center space-y-3 rounded-2xl">
          <img
            :src="EDUSENSE_3D_ASSETS.rag"
            alt="Không tìm thấy tài liệu"
            class="w-20 h-20 rounded-2xl object-cover mx-auto border border-primary-border"
          />
          <p class="text-sm font-bold text-text-primary">
            Không tìm thấy tài liệu nào phù hợp với bộ lọc
          </p>
          <p class="text-xs text-text-secondary">
            Hãy thử thay đổi từ khóa tìm kiếm hoặc điều chỉnh điều kiện lọc môn học.
          </p>
          <Button variant="primary" size="md" @click="openUploadModal">
            <template #leftIcon>
              <Upload class="w-4 h-4" />
            </template>
            Tải tài liệu mới lên
          </Button>
        </Card>
      </div>
    </template>

    <!-- Modal Quản lý Nhãn -->
    <Modal
      :is-open="Boolean(tagModalDoc)"
      title="Quản lý Nhãn Tài liệu"
      @close="tagModalDoc = null"
    >
      <div v-if="tagModalDoc" class="space-y-4">
        <p class="text-xs text-text-secondary">
          Tài liệu: <strong class="text-text-primary">{{ tagModalDoc.title }}</strong>
        </p>

        <div class="space-y-2">
          <label class="block text-xs font-bold text-text-primary">Các nhãn hiện có:</label>
          <div class="flex flex-wrap gap-1.5 min-h-[36px] p-2 bg-surface-container-low rounded-xl border border-border">
            <template v-if="tagModalDoc.tags && tagModalDoc.tags.length > 0">
              <span
                v-for="tag in tagModalDoc.tags"
                :key="tag"
                class="inline-flex items-center gap-1 px-2.5 py-1 rounded-full bg-primary-container text-on-primary-container border border-primary-border text-xs font-semibold"
              >
                <span>{{ tag }}</span>
                <button
                  type="button"
                  :aria-label="`Gỡ nhãn ${tag}`"
                  class="hover:text-error transition-colors cursor-pointer"
                  title="Gỡ nhãn này"
                  @click="handleRemoveTag(tag)"
                >
                  <X class="w-3 h-3" aria-hidden="true" />
                </button>
              </span>
            </template>
            <span v-else class="text-xs text-text-muted italic">Chưa gắn nhãn nào</span>
          </div>
        </div>

        <form class="flex gap-2" @submit.prevent="handleAddTag">
          <Input
            v-model="newTagName"
            placeholder="Nhập tên nhãn mới..."
            class="flex-1"
          />
          <Button
            type="submit"
            variant="primary"
            size="md"
            :is-loading="addTagMutation.isPending.value"
          >
            <template #leftIcon>
              <Plus class="w-4 h-4" />
            </template>
            Gắn nhãn
          </Button>
        </form>

        <div class="flex justify-end pt-2">
          <Button variant="outline" size="sm" @click="tagModalDoc = null">
            Đóng
          </Button>
        </div>
      </div>
    </Modal>

    <!-- Modal Xác nhận Xóa Tài liệu -->
    <Modal
      :is-open="Boolean(deletingDoc)"
      title="Xác nhận Xóa Tài liệu"
      @close="deletingDoc = null"
    >
      <div v-if="deletingDoc" class="space-y-4">
        <p class="text-sm text-text-primary leading-relaxed">
          Bạn có chắc chắn muốn xóa vĩnh viễn tài liệu <strong>&ldquo;{{ deletingDoc.title }}&rdquo;</strong>? Thao tác này không thể hoàn tác.
        </p>

        <div class="flex justify-end gap-2 pt-2">
          <Button variant="outline" size="sm" @click="deletingDoc = null">
            Hủy
          </Button>
          <Button
            variant="danger"
            size="sm"
            :is-loading="deleteMutation.isPending.value"
            @click="handleDeleteDoc"
          >
            <template #leftIcon>
              <Trash2 class="w-4 h-4" />
            </template>
            Xóa tài liệu
          </Button>
        </div>
      </div>
    </Modal>

    <!-- Modal Tóm tắt & Chỉnh sửa trực tiếp Tài liệu -->
    <DocumentSummaryModal
      :is-open="Boolean(summaryModalDoc)"
      :doc="summaryModalDoc"
      @close="summaryModalDoc = null"
    />

    <!-- Modal Tải tài liệu lên -->
    <Modal
      :is-open="isUploadModalOpen"
      title="Tải tài liệu học tập lên"
      max-width-class="max-w-2xl"
      @close="isUploadModalOpen = false"
    >
      <div class="space-y-4">
        <div class="space-y-1.5">
          <label for="upload-course-select" class="block text-xs font-semibold text-text-primary">
            Gán vào môn học
          </label>
          <select
            id="upload-course-select"
            v-model="uploadCourseId"
            class="w-full min-h-[40px] max-sm:min-h-[44px] px-3 py-2 rounded-lg bg-surface border border-outline text-xs sm:text-sm font-medium text-text-primary focus:outline-none focus:ring-2 focus:ring-primary"
          >
            <option v-if="courses.length === 0" value="">
              Chưa có môn học nào — hãy tạo môn học trước
            </option>
            <option v-for="c in courses" v-else :key="c.id" :value="c.id">
              {{ c.course_code ? `${c.course_code} - ` : '' }}{{ c.name }}
            </option>
          </select>
        </div>

        <DropzoneArea
          :document-role="uploadRole"
          :course-title="getCourse(uploadCourseId)?.name"
          @update:document-role="uploadRole = $event"
          @files-selected="(files) => handleFilesSelected(files, uploadCourseId || undefined)"
        />
      </div>
    </Modal>

    <!-- Floating Multi-file Upload Queue Tray -->
    <UploadQueueTray
      :items="uploadQueue.items.value"
      @remove="uploadQueue.removeItem"
      @cancel="uploadQueue.cancelItem"
      @retry="uploadQueue.retryItem"
      @clear-completed="uploadQueue.clearCompleted"
    />
  </div>
</template>
