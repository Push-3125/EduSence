<script setup lang="ts">
import { computed, reactive, ref, watch } from 'vue';
import { RouterLink, useRoute } from 'vue-router';
import {
  BookOpen,
  Plus,
  ExternalLink,
  Search,
  UserCheck,
  Archive,
  Trash2,
  Edit2,
  RotateCw,
  AlertCircle,
} from 'lucide-vue-next';
import Card from '../../components/ui/Card.vue';
import Button from '../../components/ui/Button.vue';
import Badge from '../../components/ui/Badge.vue';
import Tabs from '../../components/ui/Tabs.vue';
import Input from '../../components/ui/Input.vue';
import Modal from '../../components/ui/Modal.vue';
import CourseCoverBanner from '../../components/ui/CourseCoverBanner.vue';
import { EDUSENSE_3D_ASSETS } from '../../components/ui/edusenseAssets';
import { useUIStore } from '../../stores/ui';
import {
  useCourses,
  useCreateCourse,
  useUpdateCourse,
  useArchiveCourse,
  useDeleteCourse,
} from './composables';
import { filterDisplayedCourses, getCourseEmptyStateMeta } from './courseFilterUtils';
import type { CourseData } from '../../types';

const uiStore = useUIStore();
const route = useRoute();

const statusFilter = ref<'all' | 'active' | 'archived'>('active');
const semesterFilter = ref('all');
const yearFilter = ref('all');
const searchQuery = ref(typeof route.query.q === 'string' ? route.query.q : '');

watch(
  () => route.query.q,
  (q) => {
    if (typeof q === 'string' && q !== searchQuery.value) {
      searchQuery.value = q;
    }
  },
);

const isAddModalOpen = ref(false);
const editingCourse = ref<CourseData | null>(null);
const deletingCourseId = ref<string | null>(null);

const formData = reactive({
  name: '',
  course_code: '',
  instructor: '',
  semester: 'HK1',
  academic_year: '2026-2027',
  description: '',
});

const coursesQueryParams = computed(() => ({
  status: statusFilter.value === 'all' ? undefined : statusFilter.value,
  semester: semesterFilter.value === 'all' ? undefined : semesterFilter.value,
  academic_year: yearFilter.value === 'all' ? undefined : yearFilter.value,
  skip: 0,
  limit: 50,
}));

const {
  data: coursesData,
  isLoading,
  isError,
  error,
  refetch,
} = useCourses(coursesQueryParams);

const createMutation = useCreateCourse();
const updateMutation = useUpdateCourse();
const archiveMutation = useArchiveCourse();
const deleteMutation = useDeleteCourse();

watch(isError, (err) => {
  if (err) {
    uiStore.addToast({
      title: 'Lỗi tải danh sách môn học',
      description: (error.value as Error)?.message || 'Vui lòng kiểm tra lại kết nối.',
      variant: 'error',
    });
  }
});

const rawCourses = computed(() => coursesData.value?.items ?? []);
const displayedCourses = computed(() =>
  filterDisplayedCourses(rawCourses.value, statusFilter.value, searchQuery.value),
);
const emptyStateMeta = computed(() =>
  getCourseEmptyStateMeta(statusFilter.value, searchQuery.value),
);

const handleOpenAdd = () => {
  formData.name = '';
  formData.course_code = '';
  formData.instructor = '';
  formData.semester = 'HK1';
  formData.academic_year = '2026-2027';
  formData.description = '';
  isAddModalOpen.value = true;
};

const handleOpenEdit = (course: CourseData) => {
  editingCourse.value = course;
  formData.name = course.name;
  formData.course_code = course.course_code || '';
  formData.instructor = course.instructor || '';
  formData.semester = course.semester || 'HK1';
  formData.academic_year = course.academic_year || '2026-2027';
  formData.description = course.description || '';
};

const handleCreateCourse = () => {
  if (!formData.name.trim()) return;

  createMutation.mutate(
    {
      name: formData.name.trim(),
      course_code: formData.course_code.trim() || undefined,
      instructor: formData.instructor.trim() || undefined,
      semester: formData.semester,
      academic_year: formData.academic_year,
      description: formData.description.trim() || undefined,
    },
    {
      onSuccess: (created) => {
        isAddModalOpen.value = false;
        uiStore.addToast({
          title: 'Thêm môn học thành công',
          description: `Đã khởi tạo môn học "${created.name}".`,
          variant: 'success',
        });
      },
      onError: (err) => {
        uiStore.addToast({
          title: 'Thêm môn học thất bại',
          description: (err as Error)?.message || 'Đã có lỗi xảy ra.',
          variant: 'error',
        });
      },
    },
  );
};

const handleUpdateCourse = () => {
  if (!editingCourse.value || !formData.name.trim()) return;

  updateMutation.mutate(
    {
      courseId: editingCourse.value.id,
      payload: {
        name: formData.name.trim(),
        course_code: formData.course_code.trim() || undefined,
        instructor: formData.instructor.trim() || undefined,
        semester: formData.semester,
        academic_year: formData.academic_year,
        description: formData.description.trim() || undefined,
      },
    },
    {
      onSuccess: (updated) => {
        editingCourse.value = null;
        uiStore.addToast({
          title: 'Cập nhật môn học thành công',
          description: `Đã lưu thay đổi cho môn "${updated.name}".`,
          variant: 'success',
        });
      },
      onError: (err) => {
        uiStore.addToast({
          title: 'Cập nhật thất bại',
          description: (err as Error)?.message || 'Đã có lỗi xảy ra.',
          variant: 'error',
        });
      },
    },
  );
};

const handleToggleArchive = (course: CourseData) => {
  archiveMutation.mutate(course.id, {
    onSuccess: (res) => {
      const isNowArchived = res.status === 'archived';
      uiStore.addToast({
        title: isNowArchived ? 'Đã lưu trữ môn học' : 'Đã khôi phục môn học',
        description: `Môn "${course.name}" đã được chuyển sang trạng thái ${
          isNowArchived ? 'Lưu trữ' : 'Đang học'
        }.`,
        variant: 'success',
      });
    },
    onError: (err) => {
      uiStore.addToast({
        title: 'Thao tác lưu trữ thất bại',
        description: (err as Error)?.message || 'Đã có lỗi xảy ra.',
        variant: 'error',
      });
    },
  });
};

const handleConfirmDelete = () => {
  if (!deletingCourseId.value) return;
  deleteMutation.mutate(deletingCourseId.value, {
    onSuccess: () => {
      deletingCourseId.value = null;
      uiStore.addToast({
        title: 'Đã xóa môn học',
        description: 'Học phần đã được gỡ bỏ hoàn toàn khỏi hệ thống.',
        variant: 'success',
      });
    },
    onError: (err) => {
      uiStore.addToast({
        title: 'Xóa môn học thất bại',
        description: (err as Error)?.message || 'Đã có lỗi xảy ra.',
        variant: 'error',
      });
    },
  });
};
</script>

<template>
  <div class="space-y-6">
    <!-- Top Header -->
    <div class="bg-white p-6 rounded-3xl border border-[#E5E7EB] shadow-2xs flex flex-col sm:flex-row items-start sm:items-center justify-between gap-4">
      <div class="flex items-center gap-4">
        <img
          :src="EDUSENSE_3D_ASSETS.hero"
          alt="Minh họa 3D môn học"
          class="hidden sm:block w-16 h-16 rounded-2xl object-cover border border-[#7C3AED]/20 shadow-2xs shrink-0"
        />
        <div>
          <div class="flex items-center gap-2.5 flex-wrap">
            <h1 class="text-xl sm:text-2xl font-extrabold text-[#334155] tracking-tight">
              Môn học của tôi
            </h1>
            <Badge variant="lavender">{{ displayedCourses.length }} học phần</Badge>
          </div>
          <p class="text-xs sm:text-sm text-[#64748B] mt-1">
            Quản lý danh sách môn học, đề cương, slide bài giảng và tóm tắt kiến thức AI.
          </p>
        </div>
      </div>

      <Button variant="primary" size="sm" class="shrink-0" @click="handleOpenAdd">
        <template #leftIcon>
          <Plus class="w-4 h-4" />
        </template>
        Thêm môn học mới
      </Button>
    </div>

    <!-- Filter Tabs & Server Filters & Search -->
    <div class="flex flex-col lg:flex-row items-stretch lg:items-center justify-between gap-3">
      <Tabs
        :active-id="statusFilter"
        :items="[
          { id: 'active', label: 'Đang học' },
          { id: 'archived', label: 'Đã lưu trữ' },
          { id: 'all', label: 'Tất cả' },
        ]"
        @change="(id) => { statusFilter = id as 'all' | 'active' | 'archived'; }"
      />

      <div class="flex flex-wrap items-center gap-2.5">
        <select
          v-model="semesterFilter"
          aria-label="Lọc theo học kỳ"
          class="px-3 py-2 bg-white border border-[#E5E7EB] rounded-xl text-xs font-semibold text-[#334155] focus:outline-none focus:ring-2 focus:ring-[#7C3AED]"
        >
          <option value="all">Tất cả học kỳ</option>
          <option value="HK1">Học kỳ 1</option>
          <option value="HK2">Học kỳ 2</option>
          <option value="HK3">Học kỳ hè (HK3)</option>
        </select>

        <select
          v-model="yearFilter"
          aria-label="Lọc theo năm học"
          class="px-3 py-2 bg-white border border-[#E5E7EB] rounded-xl text-xs font-semibold text-[#334155] focus:outline-none focus:ring-2 focus:ring-[#7C3AED]"
        >
          <option value="all">Tất cả năm học</option>
          <option value="2026-2027">2026-2027</option>
          <option value="2025-2026">2025-2026</option>
        </select>

        <div class="relative w-full sm:w-60">
          <Search class="w-4 h-4 text-[#64748B] absolute left-3.5 top-1/2 -translate-y-1/2 pointer-events-none" />
          <input
            v-model="searchQuery"
            type="text"
            placeholder="Tìm theo mã môn, tên..."
            aria-label="Tìm kiếm môn học"
            class="w-full pl-9 pr-3.5 py-2 bg-white border border-[#E5E7EB] rounded-xl text-xs text-[#334155] placeholder:text-[#94A3B8] focus:outline-none focus:ring-2 focus:ring-[#7C3AED]"
          />
        </div>
      </div>
    </div>

    <!-- Loading Skeleton -->
    <div v-if="isLoading" class="grid grid-cols-1 md:grid-cols-2 lg:grid-cols-3 gap-6 animate-pulse">
      <div
        v-for="i in 6"
        :key="i"
        class="h-64 bg-white rounded-3xl border border-[#E5E7EB] p-5 space-y-4"
      >
        <div class="h-24 w-full bg-slate-200 rounded-2xl" />
        <div class="h-6 w-3/4 bg-slate-200 rounded-lg" />
        <div class="h-4 w-full bg-slate-200 rounded-md" />
      </div>
    </div>

    <!-- Error State -->
    <div
      v-else-if="isError"
      class="bg-white rounded-2xl p-8 border border-red-200 text-center space-y-3"
    >
      <AlertCircle class="w-8 h-8 text-red-500 mx-auto" />
      <h2 class="text-base font-bold text-[#334155]">Lỗi tải danh sách môn học</h2>
      <p class="text-xs text-[#64748B]">
        {{ (error as Error)?.message || 'Không thể kết nối với máy chủ.' }}
      </p>
      <Button variant="outline" size="sm" @click="refetch()">
        <template #leftIcon>
          <RotateCw class="w-3.5 h-3.5" />
        </template>
        Thử lại
      </Button>
    </div>

    <!-- Grid of Courses -->
    <div v-else-if="displayedCourses.length > 0" class="grid grid-cols-1 md:grid-cols-2 lg:grid-cols-3 gap-6">
      <Card
        v-for="(course, idx) in displayedCourses"
        :key="course.id"
        hoverable
        class="flex flex-col justify-between h-full group rounded-3xl p-5"
      >
        <div>
          <div class="mb-4">
            <CourseCoverBanner
              :course-code="course.course_code"
              :course-name="course.name"
              :status="course.status"
              :semester="course.semester"
              :academic-year="course.academic_year"
              :index="idx"
            />
          </div>

          <RouterLink :to="`/courses/${course.id}`">
            <h2 class="text-base sm:text-lg font-extrabold text-[#334155] group-hover:text-[#7C3AED] transition-colors mb-2 leading-snug">
              {{ course.name }}
            </h2>
          </RouterLink>

          <p class="text-xs text-[#64748B] line-clamp-2 mb-4 leading-relaxed">
            {{ course.description || 'Chưa có mô tả cho môn học này.' }}
          </p>
        </div>

        <div class="pt-4 border-t border-[#E5E7EB] flex flex-col gap-3">
          <div class="flex items-center justify-between text-xs text-[#334155] font-semibold">
            <div class="flex items-center gap-1.5 min-w-0">
              <UserCheck class="w-4 h-4 text-[#6D28D9] shrink-0" />
              <span class="truncate">{{ course.instructor || 'Người hướng dẫn / Tự học' }}</span>
            </div>
          </div>

          <div class="flex items-center justify-between gap-2 pt-1">
            <div class="flex items-center gap-1">
              <button
                type="button"
                title="Chỉnh sửa môn học"
                class="p-1.5 rounded-lg text-[#64748B] hover:text-[#7C3AED] hover:bg-[#EDE9FE]/50 transition-colors cursor-pointer"
                @click="handleOpenEdit(course)"
              >
                <Edit2 class="w-3.5 h-3.5" />
              </button>
              <button
                type="button"
                :title="course.status === 'active' ? 'Lưu trữ môn học' : 'Hủy lưu trữ'"
                class="p-1.5 rounded-lg text-[#64748B] hover:text-[#7C3AED] hover:bg-[#EDE9FE]/50 transition-colors cursor-pointer"
                @click="handleToggleArchive(course)"
              >
                <Archive class="w-3.5 h-3.5" />
              </button>
              <button
                type="button"
                title="Xóa môn học"
                class="p-1.5 rounded-lg text-[#64748B] hover:text-red-600 hover:bg-red-50 transition-colors cursor-pointer"
                @click="deletingCourseId = course.id"
              >
                <Trash2 class="w-3.5 h-3.5" />
              </button>
            </div>

            <RouterLink
              :to="`/courses/${course.id}`"
              class="inline-flex items-center justify-center gap-1.5 rounded-xl font-semibold text-xs px-3 py-1.5 bg-white text-[#334155] border border-[#E5E7EB] hover:bg-[#F3F4F6] hover:border-[#7C3AED]/40 transition-all"
            >
              <span>Chi tiết</span>
              <ExternalLink class="w-3.5 h-3.5" aria-hidden="true" />
            </RouterLink>
          </div>
        </div>
      </Card>
    </div>

    <!-- Empty State -->
    <Card v-else class="p-10 text-center space-y-3 rounded-3xl">
      <Archive v-if="emptyStateMeta.isArchivedTab" class="w-10 h-10 text-[#6D28D9] mx-auto" :stroke-width="2" />
      <BookOpen v-else class="w-10 h-10 text-[#6D28D9] mx-auto" :stroke-width="2" />
      <h2 class="text-sm font-bold text-[#334155]">{{ emptyStateMeta.title }}</h2>
      <p class="text-xs text-[#64748B] max-w-sm mx-auto leading-relaxed">
        {{ emptyStateMeta.description }}
      </p>
      <div
        v-if="emptyStateMeta.showClearSearchButton || emptyStateMeta.showCreateButton"
        class="pt-2 flex justify-center gap-2"
      >
        <Button v-if="emptyStateMeta.showClearSearchButton" variant="outline" size="sm" @click="searchQuery = ''">
          Xóa từ khóa
        </Button>
        <Button v-if="emptyStateMeta.showCreateButton" variant="primary" size="sm" @click="handleOpenAdd">
          <template #leftIcon>
            <Plus class="w-4 h-4" />
          </template>
          Thêm môn học mới
        </Button>
      </div>
    </Card>

    <!-- Modal Thêm môn học mới -->
    <Modal
      :is-open="isAddModalOpen"
      title="Khởi tạo Môn học mới"
      @close="isAddModalOpen = false"
    >
      <form class="space-y-4" @submit.prevent="handleCreateCourse">
        <Input
          v-model="formData.name"
          label="Tên môn học *"
          placeholder="VD: Trí tuệ Nhân tạo & Học sâu"
          required
        />

        <div class="grid grid-cols-1 sm:grid-cols-2 gap-4">
          <Input
            v-model="formData.course_code"
            label="Mã học phần"
            placeholder="VD: IT4060"
          />
          <Input
            v-model="formData.instructor"
            label="Giảng viên phụ trách"
            placeholder="VD: PGS.TS Lê Minh Hoàng"
          />
        </div>

        <div class="grid grid-cols-1 sm:grid-cols-2 gap-4">
          <div class="space-y-1">
            <label class="text-xs font-semibold text-[#334155]">Học kỳ</label>
            <select
              v-model="formData.semester"
              class="w-full px-3 py-2 bg-white border border-[#E5E7EB] rounded-xl text-xs text-[#334155] focus:outline-none focus:ring-2 focus:ring-[#7C3AED]"
            >
              <option value="HK1">Học kỳ 1</option>
              <option value="HK2">Học kỳ 2</option>
              <option value="HK3">Học kỳ 3 (Hè)</option>
            </select>
          </div>

          <div class="space-y-1">
            <label class="text-xs font-semibold text-[#334155]">Năm học</label>
            <select
              v-model="formData.academic_year"
              class="w-full px-3 py-2 bg-white border border-[#E5E7EB] rounded-xl text-xs text-[#334155] focus:outline-none focus:ring-2 focus:ring-[#7C3AED]"
            >
              <option value="2026-2027">2026-2027</option>
              <option value="2025-2026">2025-2026</option>
            </select>
          </div>
        </div>

        <Input
          v-model="formData.description"
          label="Mô tả tóm tắt đề cương"
          placeholder="Nội dung trọng tâm của học phần..."
        />

        <div class="pt-2 flex justify-end gap-2">
          <Button type="button" variant="outline" size="sm" @click="isAddModalOpen = false">
            Hủy
          </Button>
          <Button type="submit" variant="primary" size="sm" :is-loading="createMutation.isPending.value">
            Tạo môn học
          </Button>
        </div>
      </form>
    </Modal>

    <!-- Modal Chỉnh sửa môn học -->
    <Modal
      v-if="editingCourse"
      :is-open="Boolean(editingCourse)"
      :title="`Chỉnh sửa: ${editingCourse.name}`"
      @close="editingCourse = null"
    >
      <form class="space-y-4" @submit.prevent="handleUpdateCourse">
        <Input v-model="formData.name" label="Tên môn học *" required />

        <div class="grid grid-cols-1 sm:grid-cols-2 gap-4">
          <Input v-model="formData.course_code" label="Mã học phần" />
          <Input v-model="formData.instructor" label="Giảng viên phụ trách" />
        </div>

        <div class="grid grid-cols-1 sm:grid-cols-2 gap-4">
          <div class="space-y-1">
            <label class="text-xs font-semibold text-[#334155]">Học kỳ</label>
            <select
              v-model="formData.semester"
              class="w-full px-3 py-2 bg-white border border-[#E5E7EB] rounded-xl text-xs text-[#334155] focus:outline-none focus:ring-2 focus:ring-[#7C3AED]"
            >
              <option value="HK1">Học kỳ 1</option>
              <option value="HK2">Học kỳ 2</option>
              <option value="HK3">Học kỳ 3 (Hè)</option>
            </select>
          </div>

          <div class="space-y-1">
            <label class="text-xs font-semibold text-[#334155]">Năm học</label>
            <select
              v-model="formData.academic_year"
              class="w-full px-3 py-2 bg-white border border-[#E5E7EB] rounded-xl text-xs text-[#334155] focus:outline-none focus:ring-2 focus:ring-[#7C3AED]"
            >
              <option value="2026-2027">2026-2027</option>
              <option value="2025-2026">2025-2026</option>
            </select>
          </div>
        </div>

        <Input v-model="formData.description" label="Mô tả tóm tắt" />

        <div class="pt-2 flex justify-end gap-2">
          <Button type="button" variant="outline" size="sm" @click="editingCourse = null">
            Hủy
          </Button>
          <Button type="submit" variant="primary" size="sm" :is-loading="updateMutation.isPending.value">
            Lưu thay đổi
          </Button>
        </div>
      </form>
    </Modal>

    <!-- Modal Xác nhận Xóa môn học -->
    <Modal
      v-if="deletingCourseId"
      :is-open="Boolean(deletingCourseId)"
      title="Xác nhận xóa môn học"
      @close="deletingCourseId = null"
    >
      <div class="space-y-4">
        <p class="text-xs text-[#64748B] leading-relaxed">
          Bạn có chắc chắn muốn xóa môn học này không? Toàn bộ tài liệu, đề cương và bài tập liên quan sẽ không thể phục hồi.
        </p>
        <div class="pt-2 flex justify-end gap-2">
          <Button variant="outline" size="sm" @click="deletingCourseId = null">
            Hủy
          </Button>
          <Button
            variant="danger"
            size="sm"
            :is-loading="deleteMutation.isPending.value"
            @click="handleConfirmDelete"
          >
            Xóa môn học
          </Button>
        </div>
      </div>
    </Modal>
  </div>
</template>
