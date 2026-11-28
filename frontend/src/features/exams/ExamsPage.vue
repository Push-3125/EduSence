<script setup lang="ts">
import { computed, ref } from 'vue';
import { useRouter } from 'vue-router';
import {
  Plus,
  MapPin,
  Clock,
  Calendar,
  GraduationCap,
  AlertCircle,
  BookOpen,
  Play,
  Lock,
} from 'lucide-vue-next';
import Card from '../../components/ui/Card.vue';
import Button from '../../components/ui/Button.vue';
import Badge from '../../components/ui/Badge.vue';
import Input from '../../components/ui/Input.vue';
import Modal from '../../components/ui/Modal.vue';
import Skeleton from '../../components/ui/Skeleton.vue';
import { useUIStore } from '../../stores/ui';
import type { ExamData } from '../../types/exams';
import type { PracticeQuestionBankDTO } from '../../types';
import { useExams, useExamCourses, useCreateExam } from './composables';
import {
  useQuestionBanks,
  usePracticeAttempts,
  useStartAttempt,
} from '../practice/composables';
import { getCompletedBankIds, getExamUnlockStatus } from '../practice/examUnlockUtils';
import { getBankPracticeState } from '../practice/draftStorage';

function formatShortExamNote(note: string): string {
  return note
    .replace(/^Đề thi (?:Giữa|Cuối) kỳ theo barem hệ thống\s*/i, '')
    .replace(/^\(([^)]+)\)\s*[—-]\s*Phạm vi:\s*/i, '$1 • ')
    .replace(/\.?\s*Làm bài tại mục Luyện tập\s*->\s*(?:Giữa|Cuối) kỳ\.?$/i, '')
    .trim();
}

const router = useRouter();
const uiStore = useUIStore();

const selectedCourseId = ref<string>('all');
const upcomingOnly = ref<boolean>(false);
const startingExamId = ref<string | null>(null);

// Modal state for Add
const isFormOpen = ref(false);
const formCourseId = ref('');
const formTitle = ref('');
const formExamAt = ref('2026-11-25T08:30');
const formDuration = ref<number>(60);
const formLocation = ref('');
const formNotes = ref('');

const queryParams = computed(() => ({
  course_id: selectedCourseId.value !== 'all' ? selectedCourseId.value : undefined,
  upcoming_only: upcomingOnly.value ? true : undefined,
  skip: 0,
  limit: 50,
}));

const { data: examsData, isLoading, isError, refetch } = useExams(queryParams);
const { data: coursesData } = useExamCourses();
const { data: banksData } = useQuestionBanks();
const { data: attemptsData } = usePracticeAttempts();

const createMutation = useCreateExam();
const startAttemptMutation = useStartAttempt();

const exams = computed(() => examsData.value?.items || []);
const courses = computed(() => coursesData.value?.items || []);
const banks = computed(() =>
  (banksData.value?.data || []).filter((b) => {
    const isActive = !b.status || b.status.toUpperCase() === 'ACTIVE';
    const qCount = b.question_count ?? b.questions?.length ?? 0;
    return isActive && qCount > 0;
  })
);
const completedBankIds = computed(() =>
  getCompletedBankIds(attemptsData.value?.data || [])
);

const getCourseLabel = (courseId: string) => {
  const course = courses.value.find((c) => c.id === courseId);
  if (!course) return 'Học phần chung';
  return course.course_code ? `${course.course_code} • ${course.name}` : course.name;
};

const findMatchedBank = (exam: ExamData): PracticeQuestionBankDTO | undefined => {
  const lowerTitle = exam.title.toLowerCase();
  const targetPreset = lowerTitle.includes('giữa kỳ')
    ? 'midterm'
    : lowerTitle.includes('cuối kỳ')
      ? 'final'
      : null;
  if (!targetPreset) return undefined;
  return banks.value.find(
    (b) =>
      b.course_id === exam.course_id &&
      b.preset_type === targetPreset &&
      b.bank_type !== 'consolidated'
  );
};

const examCards = computed(() =>
  exams.value.map((exam) => {
    const matchedBank = findMatchedBank(exam);
    const unlock = matchedBank
      ? getExamUnlockStatus(matchedBank, banks.value, completedBankIds.value)
      : null;
    const practiceState = matchedBank
      ? getBankPracticeState(attemptsData.value?.data, matchedBank.id)
      : null;
    const examMs = new Date(exam.exam_at).getTime();
    const isUrgent = !Number.isNaN(examMs) && (examMs - Date.now()) / (1000 * 60 * 60 * 24) <= 5;
    return {
      exam,
      unlock,
      practiceState,
      isUrgent,
      isStarting: startingExamId.value === exam.id,
      formattedExamAt: new Date(exam.exam_at).toLocaleString('vi-VN', {
        day: '2-digit',
        month: '2-digit',
        year: 'numeric',
        hour: '2-digit',
        minute: '2-digit',
      }),
    };
  })
);

const handleOpenExam = async (exam: ExamData) => {
  if (startingExamId.value) return;
  const matchedBank = findMatchedBank(exam);
  if (!matchedBank) {
    router.push(`/practice?course_id=${exam.course_id}`);
    return;
  }

  const unlock = getExamUnlockStatus(
    matchedBank,
    banks.value,
    completedBankIds.value
  );
  if (unlock.isLocked) {
    uiStore.addToast({
      title: 'Đề thi đang bị khóa',
      description:
        unlock.lockReason ||
        'Bạn cần hoàn thành đủ bài tập chương trước khi làm bài thi này.',
      variant: 'warning',
    });
    return;
  }

  const state = getBankPracticeState(attemptsData.value?.data, matchedBank.id);
  if (state.status === 'continue' && state.inProgressAttempt) {
    router.push(`/practice/${matchedBank.id}/attempt?attempt_id=${state.inProgressAttempt.id}`);
    return;
  }
  if (state.status === 'completed' && state.latestGradedAttempt) {
    router.push(`/practice/${matchedBank.id}/attempt?attempt_id=${state.latestGradedAttempt.id}`);
    return;
  }

  startingExamId.value = exam.id;
  try {
    const res = await startAttemptMutation.mutateAsync({
      bankId: matchedBank.id,
      resume: true,
    });
    router.push(`/practice/${matchedBank.id}/attempt?attempt_id=${res.attempt_id}`);
  } catch (err) {
    uiStore.addToast({
      title: 'Không thể bắt đầu bài thi',
      description: err instanceof Error ? err.message : 'Vui lòng thử lại sau.',
      variant: 'error',
    });
  } finally {
    startingExamId.value = null;
  }
};

const openCreateModal = () => {
  formCourseId.value = courses.value[0]?.id || '';
  formTitle.value = '';
  formExamAt.value = '2026-11-25T08:30';
  formDuration.value = 60;
  formLocation.value = '';
  formNotes.value = '';
  isFormOpen.value = true;
};

const handleSubmitExam = () => {
  if (!formTitle.value.trim() || !formExamAt.value) return;

  const examIso = new Date(formExamAt.value).toISOString();
  const targetCourseId =
    formCourseId.value ||
    courses.value[0]?.id ||
    '22222222-2222-4222-8222-222222222221';

  createMutation.mutate(
    {
      course_id: targetCourseId,
      title: formTitle.value.trim(),
      exam_at: examIso,
      duration_minutes: Number(formDuration.value) || 60,
      location: formLocation.value.trim() || null,
      notes: formNotes.value.trim() || null,
    },
    {
      onSuccess: (created) => {
        isFormOpen.value = false;
        uiStore.addToast({
          title: 'Đã thêm lịch thi mới',
          description: `Kỳ thi "${created.title}" đã được ghi nhận.`,
          variant: 'success',
        });
      },
      onError: () => {
        uiStore.addToast({
          title: 'Không thể thêm lịch thi',
          description: 'Vui lòng kiểm tra thông tin và thử lại.',
          variant: 'error',
        });
      },
    }
  );
};
</script>

<template>
  <div class="space-y-6">
    <!-- Header -->
    <div
      class="flex flex-col sm:flex-row items-start sm:items-center justify-between gap-4 bg-white p-6 rounded-2xl border border-[#E5E7EB] shadow-2xs"
    >
      <div>
        <h1 class="text-xl sm:text-2xl font-extrabold text-[#334155] tracking-tight">
          Lịch kiểm tra &amp; Đánh giá
        </h1>
        <p class="text-xs sm:text-sm text-[#64748B] mt-1">
          Lịch bài kiểm tra đánh giá và ghi chú chuẩn bị cho từng khóa học.
        </p>
      </div>

      <Button variant="primary" size="sm" @click="openCreateModal">
        <template #leftIcon>
          <Plus class="w-4 h-4" />
        </template>
        Thêm lịch thi
      </Button>
    </div>

    <!-- Filters -->
    <div
      class="flex flex-wrap items-center justify-between gap-3 bg-white p-4 rounded-xl border border-[#E5E7EB] shadow-2xs"
    >
      <div class="flex flex-wrap items-center gap-3">
        <select
          v-model="selectedCourseId"
          aria-label="Lọc lịch thi theo môn học"
          class="px-3 py-2 rounded-xl border border-[#E5E7EB] bg-[#F8FAFC] text-xs font-medium text-[#334155] focus:outline-none focus:ring-2 focus:ring-[#7C3AED]"
        >
          <option value="all">Tất cả môn học</option>
          <option v-for="c in courses" :key="c.id" :value="c.id">
            {{ c.course_code ? `${c.course_code} - ${c.name}` : c.name }}
          </option>
        </select>

        <label
          class="inline-flex items-center gap-2 text-xs font-medium text-[#334155] cursor-pointer select-none"
        >
          <input
            v-model="upcomingOnly"
            type="checkbox"
            class="rounded border-[#E5E7EB] text-[#7C3AED] focus:ring-[#7C3AED]"
          />
          <span>Chỉ hiện kỳ thi sắp tới</span>
        </label>
      </div>

      <span class="text-xs font-mono text-[#64748B]">
        Tổng số: <strong>{{ exams.length }}</strong> kỳ thi
      </span>
    </div>

    <!-- State 1: Loading -->
    <div v-if="isLoading" class="grid grid-cols-1 md:grid-cols-2 gap-6">
      <Card v-for="n in 2" :key="n" class="p-6 space-y-4">
        <div class="flex justify-between">
          <Skeleton class-name="h-5 w-28" />
          <Skeleton class-name="h-5 w-20" />
        </div>
        <Skeleton class-name="h-6 w-3/4" />
        <Skeleton class-name="h-20 w-full rounded-xl" />
      </Card>
    </div>

    <!-- State 2: Error -->
    <Card
      v-if="isError && !isLoading"
      class="p-8 text-center space-y-3 border-red-200 bg-red-50/40"
    >
      <AlertCircle class="w-10 h-10 text-[#EF4444] mx-auto" />
      <h2 class="text-base font-bold text-[#334155]">Không thể tải lịch thi</h2>
      <p class="text-xs text-[#64748B]">
        Đã xảy ra lỗi khi tải danh sách kỳ thi. Vui lòng thử lại.
      </p>
      <div>
        <Button variant="primary" size="sm" @click="refetch()">
          Thử tải lại
        </Button>
      </div>
    </Card>

    <!-- State 3: Empty -->
    <Card
      v-if="!isLoading && !isError && exams.length === 0"
      class="p-10 text-center space-y-3"
    >
      <GraduationCap class="w-10 h-10 text-[#7C3AED] mx-auto" :stroke-width="2" />
      <h2 class="text-base font-bold text-[#334155]">
        Chưa có lịch kiểm tra trực tuyến nào
      </h2>
      <p class="text-xs text-[#64748B] max-w-md mx-auto">
        Hãy thêm lịch bài kiểm tra trực tuyến để hệ thống nhắc nhở và đồng bộ với lộ trình tự học.
      </p>
      <div class="pt-1">
        <Button variant="primary" size="sm" @click="openCreateModal">
          <template #leftIcon>
            <Plus class="w-4 h-4" />
          </template>
          Thêm lịch thi đầu tiên
        </Button>
      </div>
    </Card>

    <!-- State 4: Data Grid -->
    <div
      v-if="!isLoading && !isError && exams.length > 0"
      class="grid grid-cols-1 md:grid-cols-2 gap-6"
    >
      <Card
        v-for="item in examCards"
        :key="item.exam.id"
        hoverable
        role="button"
        tabindex="0"
        class="space-y-4 flex flex-col justify-between cursor-pointer focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-[#7C3AED]"
        @click="handleOpenExam(item.exam)"
        @keydown.enter.prevent="handleOpenExam(item.exam)"
        @keydown.space.prevent="handleOpenExam(item.exam)"
      >
        <div class="space-y-3">
          <div class="flex items-start justify-between gap-2">
            <div class="flex flex-wrap items-center gap-2">
              <Badge variant="primary">Kỳ thi</Badge>
              <span
                class="inline-flex items-center gap-1 text-xs font-semibold text-on-primary-container bg-primary-container border border-primary-border/40 px-2.5 py-0.5 rounded-lg"
              >
                <BookOpen class="w-3.5 h-3.5" />
                <span>{{ getCourseLabel(item.exam.course_id) }}</span>
              </span>
            </div>

            <span
              v-if="item.unlock?.isLocked"
              :title="item.unlock.lockReason || undefined"
              class="inline-flex items-center gap-1 text-xs font-semibold text-[#64748B] bg-[#F1F5F9] px-2.5 py-1 rounded-lg shrink-0"
            >
              <Lock class="w-3.5 h-3.5" />
              <span>Đã khóa</span>
            </span>
            <span
              v-else
              :class="[
                'inline-flex items-center gap-1 text-xs font-semibold px-2.5 py-1 rounded-lg shrink-0 border border-black',
                item.practiceState?.status === 'continue'
                  ? 'bg-yellow-100 text-slate-900'
                  : item.practiceState?.status === 'completed'
                    ? 'bg-green-600 text-white'
                    : 'text-[#6D28D9] bg-[#EDE9FE]/60',
              ]"
            >
              <Play class="w-3.5 h-3.5" />
              <span>
                {{
                  item.isStarting
                    ? 'Đang mở...'
                    : item.practiceState?.status === 'continue'
                      ? 'Tiếp tục'
                      : item.practiceState?.status === 'completed'
                        ? 'Xem kết quả'
                        : 'Làm bài'
                }}
              </span>
            </span>
          </div>

          <h2 class="text-base sm:text-lg font-extrabold text-[#334155]">
            {{ item.exam.title }}
          </h2>

          <div
            class="space-y-2 text-xs text-[#334155] bg-[#F8FAFC] p-3.5 rounded-xl border border-[#E5E7EB]"
          >
            <div class="flex items-center gap-2">
              <Calendar class="w-4 h-4 text-[#7C3AED]" :stroke-width="2.2" />
              <span class="font-mono tabular-nums">
                Ngày giờ thi:{{ ' ' }}
                <strong :class="item.isUrgent ? 'text-[#EF4444]' : 'text-[#334155]'">
                  {{ item.formattedExamAt }}
                </strong>
              </span>
            </div>
            <div class="flex items-center gap-2">
              <Clock class="w-4 h-4 text-[#6D28D9]" :stroke-width="2.2" />
              <span class="font-mono tabular-nums">
                Thời gian làm bài: <strong>{{ item.exam.duration_minutes ?? 60 }} phút</strong>
              </span>
            </div>
            <div class="flex items-center gap-2">
              <MapPin class="w-4 h-4 text-[#6D28D9]" :stroke-width="2.2" />
              <span>
                Hình thức / Nền tảng:{{ ' ' }}
                <strong>{{ item.exam.location || 'Làm bài trực tuyến trên EduSense Portal' }}</strong>
              </span>
            </div>
          </div>
        </div>

        <p
          v-if="item.exam.notes"
          class="text-xs text-[#64748B] pt-2 border-t border-[#E5E7EB]"
        >
          {{ formatShortExamNote(item.exam.notes) }}
        </p>
      </Card>
    </div>

    <!-- Modal Thêm Lịch thi -->
    <Modal
      :is-open="isFormOpen"
      title="Thêm Lịch thi mới"
      @close="isFormOpen = false"
    >
      <form class="space-y-4" @submit.prevent="handleSubmitExam">
        <div class="space-y-1.5">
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
          label="Tên kỳ thi *"
          placeholder="VD: Thi cuối kỳ Cấu trúc Dữ liệu & Giải thuật"
          required
        />

        <div class="grid grid-cols-1 sm:grid-cols-2 gap-4">
          <Input
            v-model="formExamAt"
            label="Ngày & Giờ thi *"
            type="datetime-local"
            required
          />
          <Input
            :model-value="String(formDuration)"
            label="Thời lượng (phút)"
            type="number"
            :min="15"
            :max="300"
            @update:model-value="formDuration = Number($event)"
          />
        </div>

        <Input
          v-model="formLocation"
          label="Hình thức / Kênh thi trực tuyến"
          placeholder="VD: Làm bài trực tuyến trên EduSense Portal"
        />

        <Input
          v-model="formNotes"
          label="Ghi chú bài kiểm tra"
          placeholder="VD: Chuẩn bị kết nối mạng ổn định và đăng nhập trước 10 phút..."
        />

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
            :is-loading="createMutation.isPending.value"
          >
            Lưu lịch thi
          </Button>
        </div>
      </form>
    </Modal>
  </div>
</template>
