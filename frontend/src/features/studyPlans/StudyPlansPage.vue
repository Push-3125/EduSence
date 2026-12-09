<script setup lang="ts">
import { computed, onUnmounted, ref, watch } from 'vue';
import { useQueryClient } from '@tanstack/vue-query';
import * as studyPlansApi from '../../api/studyPlans';
import { getJobStatus } from '../../api/jobs';
import {
  Sparkles,
  CheckCircle2,
  Calendar,
  Clock,
  Plus,
  BookOpen,
  X,
  CheckCheck,
  Target,
  GraduationCap,
  Layers,
  ChevronRight,
  ListTodo,
  Trash2,
  AlertCircle,
} from 'lucide-vue-next';
import Card from '../../components/ui/Card.vue';
import Button from '../../components/ui/Button.vue';
import Badge from '../../components/ui/Badge.vue';
import Input from '../../components/ui/Input.vue';
import Modal from '../../components/ui/Modal.vue';
import Skeleton from '../../components/ui/Skeleton.vue';
import AIMarkdown from '../../components/ui/AIMarkdown.vue';
import { useUIStore } from '../../stores/ui';
import {
  useStudyPlans,
  useStudyPlanDetail,
  useStudyPlanCourses,
  useGenerateStudyPlan,
  useDeleteStudyPlan,
  useAcceptStudyPlanItem,
  useDismissStudyPlanItem,
  useCompleteStudyPlanItem,
  useUpdateStudyPlanItemStatus,
  useBulkStudyPlanItemsAction,
} from './composables';
import { formatDeadlineDateVN, getGoalDeadlineInfo } from './deadlineUtils';
import WeaknessRemediationCard from '../practice/components/WeaknessRemediationCard.vue';
import { EDUSENSE_3D_ASSETS } from '../../components/ui/edusenseAssets';

function getLocalDateOffsetISO(daysOffset = 0): string {
  const d = new Date();
  d.setDate(d.getDate() + daysOffset);
  const y = d.getFullYear();
  const m = String(d.getMonth() + 1).padStart(2, '0');
  const day = String(d.getDate()).padStart(2, '0');
  return `${y}-${m}-${day}`;
}

function formatPlanDescriptionMarkdown(raw?: string | null): string {
  if (!raw) return '';
  const trimmed = raw.trim();
  if (!trimmed) return '';
  if (trimmed.includes('\n')) return trimmed;

  return trimmed
    .replace(/\s*(Lộ trình chia làm\s+\d+\s+giai đoạn\s*:)/gi, '\n\n**$1**')
    .replace(/\s*\((\d+)\)\s+/g, '\n- **Giai đoạn $1:** ')
    .replace(/\s+(Mỗi ngày\s+)/g, '\n\n$1')
    .replace(/\s+(Các phiên ôn tập\s+)/g, '\n\n$1')
    .trim();
}

const { data: plansData, isLoading, isError, refetch } = useStudyPlans();
const plans = computed(() => plansData.value ?? []);

const { data: coursesData } = useStudyPlanCourses();
const courses = computed(() => coursesData.value?.items || []);

const selectedPlanId = ref<string>('');

watch(
  plans,
  (list) => {
    if (!selectedPlanId.value && list.length > 0) {
      selectedPlanId.value = list[0].id;
    } else if (
      selectedPlanId.value &&
      list.length > 0 &&
      !list.some((p) => p.id === selectedPlanId.value)
    ) {
      selectedPlanId.value = list[0].id;
    }
  },
  { immediate: true }
);

const { data: planDetail } = useStudyPlanDetail(() => selectedPlanId.value || null);

const activePlan = computed(() => {
  if (planDetail.value && planDetail.value.id === selectedPlanId.value) {
    return planDetail.value;
  }
  return plans.value.find((p) => p.id === selectedPlanId.value) || plans.value[0] || null;
});

// Modal tạo kế hoạch mới bằng AI
const isModalOpen = ref(false);
const formName = ref('');
const formStartDate = ref(getLocalDateOffsetISO(0));
const formEndDate = ref(getLocalDateOffsetISO(10));
const formGoals = ref('');

const uiStore = useUIStore();
const queryClient = useQueryClient();

const isGeneratingPlan = ref(false);
const generationProgress = ref(0);
let isMounted = true;
let pollTimer: ReturnType<typeof setTimeout> | null = null;

onUnmounted(() => {
  isMounted = false;
  if (pollTimer) {
    clearTimeout(pollTimer);
    pollTimer = null;
  }
});

const generateMutation = useGenerateStudyPlan();
const deleteMutation = useDeleteStudyPlan();
const acceptItemMutation = useAcceptStudyPlanItem();
const dismissItemMutation = useDismissStudyPlanItem();
const completeItemMutation = useCompleteStudyPlanItem();
const updateStatusMutation = useUpdateStudyPlanItemStatus();
const bulkActionMutation = useBulkStudyPlanItemsAction();

// Tính toán số liệu thống kê tổng thể từ kế hoạch hiện tại
const stats = computed(() => {
  const plan = activePlan.value;
  if (!plan || !plan.items) {
    return {
      total: 0,
      completed: 0,
      accepted: 0,
      pending: 0,
      percent: 0,
      totalHours: 0,
      daysLeft: 0,
      deadlineLabel: 'Chưa đặt hạn',
    };
  }
  const total = plan.items.length;
  const completed = plan.items.filter((it) => it.status === 'completed').length;
  const accepted = plan.items.filter((it) => it.status === 'accepted').length;
  const pending = plan.items.filter((it) => it.status === 'pending').length;
  const percent = total > 0 ? Math.round((completed / total) * 100) : 0;

  let totalMinutes = 0;
  plan.items.forEach((item) => {
    if (item.scheduled_start && item.scheduled_end) {
      const start = new Date(item.scheduled_start).getTime();
      const end = new Date(item.scheduled_end).getTime();
      const diffMins = Math.max(0, Math.round((end - start) / (1000 * 60)));
      totalMinutes += diffMins;
    } else {
      totalMinutes += 90;
    }
  });
  const totalHours = Math.round((totalMinutes / 60) * 10) / 10;

  const deadlineInfo = getGoalDeadlineInfo(plan.end_date);

  return {
    total,
    completed,
    accepted,
    pending,
    percent,
    totalHours,
    daysLeft: deadlineInfo.daysLeft,
    deadlineLabel: deadlineInfo.formattedDate,
  };
});

// Chấp nhận chặng
const handleAcceptItem = (itemId: string) => {
  if (!activePlan.value) return;
  acceptItemMutation.mutate(
    { planId: activePlan.value.id, itemId },
    {
      onSuccess: () => {
        uiStore.addToast({
          title: 'Đã chấp nhận chặng học',
          description: 'Chặng học đã được đồng bộ vào lịch học cá nhân của bạn.',
          variant: 'success',
        });
      },
      onError: () => {
        uiStore.addToast({
          title: 'Lỗi cập nhật chặng',
          description: 'Không thể chấp nhận chặng học lúc này.',
          variant: 'error',
        });
      },
    }
  );
};

// Bỏ qua chặng
const handleDismissItem = (itemId: string) => {
  if (!activePlan.value) return;
  dismissItemMutation.mutate(
    { planId: activePlan.value.id, itemId },
    {
      onSuccess: () => {
        uiStore.addToast({
          title: 'Đã bỏ qua chặng học',
          description: 'Chặng học đã được chuyển sang trạng thái bỏ qua.',
          variant: 'info',
        });
      },
      onError: () => {
        uiStore.addToast({
          title: 'Lỗi cập nhật chặng',
          description: 'Không thể bỏ qua chặng học lúc này.',
          variant: 'error',
        });
      },
    }
  );
};

// Hoàn thành chặng
const handleCompleteItem = (itemId: string) => {
  if (!activePlan.value) return;
  completeItemMutation.mutate(
    { planId: activePlan.value.id, itemId },
    {
      onSuccess: () => {
        uiStore.addToast({
          title: 'Hoàn thành chặng ôn tập',
          description: 'Tiến độ lộ trình học tập của bạn đã được cập nhật.',
          variant: 'success',
        });
      },
      onError: () => {
        uiStore.addToast({
          title: 'Lỗi cập nhật chặng',
          description: 'Không thể đánh dấu hoàn thành chặng học lúc này.',
          variant: 'error',
        });
      },
    }
  );
};

// Đổi trạng thái trực tiếp
const handleRestoreItem = (itemId: string, status: string) => {
  if (!activePlan.value) return;
  updateStatusMutation.mutate(
    { planId: activePlan.value.id, itemId, payload: { status } },
    {
      onSuccess: () => {
        uiStore.addToast({
          title: 'Đã cập nhật chặng học',
          description: 'Trạng thái chặng ôn tập đã được khôi phục.',
          variant: 'info',
        });
      },
    }
  );
};

// Nút "Chấp nhận tất cả"
const handleAcceptAll = () => {
  if (!activePlan.value || !activePlan.value.items) return;
  const pendingItems = activePlan.value.items.filter((it) => it.status === 'pending');
  if (pendingItems.length === 0) {
    uiStore.addToast({
      title: 'Không có chặng nào chờ duyệt',
      description: 'Tất cả các chặng học trong lộ trình đã được xử lý.',
      variant: 'info',
    });
    return;
  }

  bulkActionMutation.mutate(
    {
      planId: activePlan.value.id,
      payload: {
        action: 'accept',
        item_ids: pendingItems.map((it) => it.id),
      },
    },
    {
      onSuccess: (res) => {
        uiStore.addToast({
          title: 'Đã chấp nhận toàn bộ lộ trình',
          description: `Đã đồng bộ ${res.updated_count} chặng học vào thời khóa biểu cá nhân.`,
          variant: 'success',
        });
      },
      onError: () => {
        uiStore.addToast({
          title: 'Lỗi thao tác hàng loạt',
          description: 'Không thể chấp nhận tất cả chặng học lúc này.',
          variant: 'error',
        });
      },
    }
  );
};

// Xóa kế hoạch
const handleDeletePlan = (planId: string, planName: string) => {
  deleteMutation.mutate(planId, {
    onSuccess: () => {
      uiStore.addToast({
        title: 'Đã xóa kế hoạch ôn tập',
        description: `Lộ trình "${planName}" đã được xóa.`,
        variant: 'info',
      });
    },
    onError: () => {
      uiStore.addToast({
        title: 'Không thể xóa kế hoạch',
        description: 'Đã xảy ra lỗi khi xóa kế hoạch ôn tập.',
        variant: 'error',
      });
    },
  });
};

// Tạo kế hoạch AI (POST /study-plans/generate với hỗ trợ bất đồng bộ)
const handleGeneratePlan = async () => {
  if (!formStartDate.value || !formEndDate.value) return;

  if (new Date(formStartDate.value) > new Date(formEndDate.value)) {
    uiStore.addToast({
      title: 'Khoảng thời gian không hợp lệ',
      description: 'Ngày kết thúc phải lớn hơn hoặc bằng ngày bắt đầu.',
      variant: 'error',
    });
    return;
  }

  isGeneratingPlan.value = true;
  generationProgress.value = 15;

  try {
    const res = await studyPlansApi.generateStudyPlan({
      name: formName.value.trim() || null,
      start_date: formStartDate.value,
      end_date: formEndDate.value,
      target_goals: formGoals.value.trim() || null,
    });

    // Trường hợp phản hồi đồng bộ (201 Created)
    if ('id' in res && !('job_id' in res)) {
      selectedPlanId.value = res.id;
      isModalOpen.value = false;
      formName.value = '';
      formGoals.value = '';
      queryClient.invalidateQueries({ queryKey: ['study-plans'] });
      queryClient.invalidateQueries({ queryKey: ['calendar'] });
      queryClient.invalidateQueries({ queryKey: ['progress'] });
      uiStore.addToast({
        title: 'Khởi tạo lộ trình AI thành công',
        description: `Kế hoạch "${res.name}" đã được AI phân tích và lập lịch.`,
        variant: 'success',
      });
      return;
    }

    // Trường hợp phản hồi bất đồng bộ (202 Accepted)
    const jobId = (res as { job_id: string }).job_id;
    if (!jobId) {
      throw new Error('Máy chủ không trả về mã tiến trình xử lý.');
    }

    uiStore.addToast({
      title: 'Đang khởi tạo lộ trình AI...',
      description:
        'Hệ thống đang phân tích thời khóa biểu và tạo các chặng học tối ưu.',
      variant: 'info',
    });

    const startTime = Date.now();
    const maxWaitMs = 120000; // 2 phút tối đa

    const poll = async (): Promise<void> => {
      if (!isMounted) return;
      if (Date.now() - startTime > maxWaitMs) {
        throw new Error(
          'Quá thời gian chờ phản hồi từ AI. Lộ trình vẫn đang được xử lý ngầm, vui lòng làm mới trang sau.'
        );
      }

      const job = await getJobStatus(jobId);
      if (job.progress_percent) {
        generationProgress.value = Math.max(15, job.progress_percent);
      }

      if (job.status === 'completed' || job.status === 'succeeded') {
        queryClient.invalidateQueries({ queryKey: ['study-plans'] });
        queryClient.invalidateQueries({ queryKey: ['calendar'] });
        queryClient.invalidateQueries({ queryKey: ['progress'] });
        const planId = (job.result_payload?.plan_id as string) || null;
        if (planId) {
          selectedPlanId.value = planId;
        }
        isModalOpen.value = false;
        formName.value = '';
        formGoals.value = '';
        uiStore.addToast({
          title: 'Khởi tạo lộ trình AI thành công',
          description:
            'Kế hoạch học tập đã được AI lập lịch chi tiết theo thời khóa biểu của bạn.',
          variant: 'success',
        });
        return;
      }

      if (job.status === 'failed') {
        throw new Error(
          job.error_message || 'Có lỗi xảy ra khi tạo kế hoạch bằng AI.'
        );
      }

      await new Promise<void>((resolve) => {
        pollTimer = setTimeout(resolve, 2000);
      });
      return poll();
    };

    await poll();
  } catch (err: unknown) {
    const errorMsg =
      err instanceof Error
        ? err.message
        : 'Không thể sinh lộ trình AI. Vui lòng kiểm tra lại ngày và thử lại.';
    uiStore.addToast({
      title: 'Lỗi sinh lộ trình AI',
      description: errorMsg,
      variant: 'error',
    });
  } finally {
    if (isMounted) {
      isGeneratingPlan.value = false;
      generationProgress.value = 0;
    }
  }
};

// Helper tính thời gian hiển thị cho chặng
const formatTimeSlot = (startIso: string, endIso?: string | null) => {
  try {
    const startDate = new Date(startIso);
    const startH = String(startDate.getUTCHours()).padStart(2, '0');
    const startM = String(startDate.getUTCMinutes()).padStart(2, '0');

    let endText = '';
    let durationMins = 90;

    if (endIso) {
      const endDate = new Date(endIso);
      const endH = String(endDate.getUTCHours()).padStart(2, '0');
      const endM = String(endDate.getUTCMinutes()).padStart(2, '0');
      endText = ` - ${endH}:${endM}`;
      durationMins = Math.max(
        15,
        Math.round((endDate.getTime() - startDate.getTime()) / (1000 * 60))
      );
    }

    return {
      dateStr: startDate.toLocaleDateString('vi-VN', {
        day: '2-digit',
        month: '2-digit',
        year: 'numeric',
      }),
      timeStr: `${startH}:${startM}${endText}`,
      durationMins,
    };
  } catch {
    return {
      dateStr: 'Sắp xếp linh hoạt',
      timeStr: '08:00 - 09:30',
      durationMins: 90,
    };
  }
};

// Helper lấy thông tin môn học
const getCourseInfo = (courseId?: string | null) => {
  if (!courseId) return { name: 'Môn học chung', code: 'CHUNG' };
  const found = courses.value.find((c) => c.id === courseId);
  if (!found) return { name: 'Học phần chuyên ngành', code: 'HP' };
  return { name: found.name, code: found.course_code || 'HP' };
};

const activePlanItems = computed(() =>
  (activePlan.value?.items || []).map((item, idx) => ({
    item,
    idx,
    isCompleted: item.status === 'completed',
    isAccepted: item.status === 'accepted',
    isDismissed: item.status === 'dismissed',
    timeInfo: formatTimeSlot(item.scheduled_start, item.scheduled_end),
    courseInfo: getCourseInfo(item.course_id),
  }))
);

const closeModalIfIdle = () => {
  if (!isGeneratingPlan.value) {
    isModalOpen.value = false;
  }
};
</script>

<template>
  <div class="space-y-6">
    <!-- 1. Bento Header & Nút hành động -->
    <div
      class="flex flex-col sm:flex-row items-start sm:items-center justify-between gap-4 bg-white p-6 rounded-3xl border border-[#E5E7EB] shadow-2xs"
    >
      <div class="flex items-center gap-4">
        <img
          :src="EDUSENSE_3D_ASSETS.mastery"
          alt="Minh họa 3D Lộ trình học tập thông minh"
          class="hidden sm:block w-16 h-16 rounded-2xl object-cover border border-[#7C3AED]/20 shadow-2xs shrink-0"
        />
        <div>
          <div class="flex items-center gap-2.5 flex-wrap">
            <h1 class="text-xl sm:text-2xl font-extrabold text-[#334155] tracking-tight">
              Lộ trình học tập thông minh
            </h1>
            <Badge variant="lavender">Lộ trình AI</Badge>
          </div>
          <p class="text-xs sm:text-sm text-[#64748B] mt-1">
            Hệ thống tự động phân bổ khối lượng kiến thức theo từng chặng, bám sát hạn nộp và mục tiêu kỳ thi.
          </p>
        </div>
      </div>

      <Button
        variant="primary"
        size="sm"
        class="shadow-xs cursor-pointer font-bold shrink-0"
        @click="isModalOpen = true"
      >
        <template #leftIcon>
          <Sparkles class="w-4 h-4" :stroke-width="2.2" />
        </template>
        Đề xuất kế hoạch mới
      </Button>
    </div>

    <!-- 2. Bento Stats Overview -->
    <div class="grid grid-cols-1 md:grid-cols-3 gap-4 sm:gap-5">
      <!-- Card 1: Tiến độ tổng thể -->
      <Card
        class="p-5 flex flex-col justify-between space-y-3 bg-white border border-[#E5E7EB] rounded-3xl shadow-2xs"
      >
        <div class="flex items-center justify-between gap-2">
          <div class="flex items-center gap-3 min-w-0">
            <Target class="w-7 h-7 text-[#7C3AED] shrink-0" :stroke-width="2.2" />
            <div class="min-w-0">
              <p class="text-xs font-semibold text-[#64748B]">Tiến độ lộ trình</p>
              <p class="text-base xl:text-lg font-extrabold text-[#334155] tabular-nums whitespace-nowrap">
                {{ stats.completed }} / {{ stats.total }} chặng xong
              </p>
            </div>
          </div>
          <span class="text-xl font-mono font-extrabold text-[#7C3AED] tabular-nums shrink-0">
            {{ stats.percent }}%
          </span>
        </div>

        <div class="space-y-1.5 pt-1">
          <div class="w-full h-2.5 bg-[#E5E7EB] rounded-full overflow-hidden">
            <div
              class="h-full bg-[#7C3AED] rounded-full transition-all duration-500"
              :style="{ width: `${stats.percent}%` }"
            />
          </div>
          <div class="flex justify-between text-[11px] text-[#64748B] font-medium">
            <span>Đã nhận lịch: {{ stats.accepted }}</span>
            <span>Đang chờ duyệt: {{ stats.pending }}</span>
          </div>
        </div>
      </Card>

      <!-- Card 2: Đếm ngược số ngày đến kỳ thi -->
      <Card
        class="p-5 flex items-center gap-4 bg-white border border-[#E5E7EB] rounded-3xl shadow-2xs"
      >
        <GraduationCap class="w-7 h-7 text-amber-600 shrink-0" :stroke-width="2.2" />
        <div class="min-w-0">
          <p class="text-xs font-semibold text-[#64748B]">Đếm ngược mục tiêu</p>
          <div class="flex items-baseline gap-1.5 mt-0.5">
            <span class="text-2xl font-extrabold text-[#334155] font-mono tabular-nums">
              {{ stats.daysLeft }}
            </span>
            <span class="text-xs font-bold text-[#64748B]">ngày còn lại</span>
          </div>
          <p class="text-[11px] text-[#94A3B8] truncate mt-0.5">
            Hạn chót: {{ stats.deadlineLabel }}
          </p>
        </div>
      </Card>

      <!-- Card 3: Tổng số giờ ôn tập -->
      <Card
        class="p-5 flex items-center gap-4 bg-white border border-[#E5E7EB] rounded-3xl shadow-2xs"
      >
        <Clock class="w-7 h-7 text-[#6D28D9] shrink-0" :stroke-width="2.2" />
        <div class="min-w-0">
          <p class="text-xs font-semibold text-[#64748B]">Tổng thời lượng tự học</p>
          <div class="flex items-baseline gap-1.5 mt-0.5">
            <span class="text-2xl font-extrabold text-[#7C3AED] font-mono tabular-nums">
              {{ stats.totalHours }}
            </span>
            <span class="text-xs font-bold text-[#64748B]">giờ ôn luyện</span>
          </div>
          <p class="text-[11px] text-[#94A3B8] mt-0.5 leading-snug">
            Phân bổ đều qua các khung giờ học trực tuyến
          </p>
        </div>
      </Card>
    </div>

    <!-- State 1: Loading -->
    <div v-if="isLoading" class="grid grid-cols-1 lg:grid-cols-12 gap-6">
      <div class="lg:col-span-4">
        <Card class="p-4 space-y-3 rounded-3xl">
          <Skeleton class-name="h-5 w-40" />
          <Skeleton class-name="h-24 w-full rounded-xl" />
          <Skeleton class-name="h-24 w-full rounded-xl" />
        </Card>
      </div>
      <div class="lg:col-span-8">
        <Card class="p-6 space-y-4 rounded-3xl">
          <Skeleton class-name="h-7 w-2/3" />
          <Skeleton class-name="h-32 w-full rounded-xl" />
          <Skeleton class-name="h-32 w-full rounded-xl" />
        </Card>
      </div>
    </div>

    <!-- State 2: Error -->
    <Card
      v-if="isError && !isLoading"
      class="p-8 text-center space-y-3 border-red-200 bg-red-50/40 rounded-3xl"
    >
      <AlertCircle class="w-10 h-10 text-[#EF4444] mx-auto" />
      <h2 class="text-base font-bold text-[#334155]">Không thể tải lộ trình học tập</h2>
      <p class="text-xs text-[#64748B]">
        Đã xảy ra sự cố kết nối khi lấy danh sách kế hoạch ôn tập. Vui lòng thử lại.
      </p>
      <div>
        <Button variant="primary" size="sm" @click="refetch()">
          Thử tải lại
        </Button>
      </div>
    </Card>

    <!-- State 3: Empty -->
    <Card
      v-if="!isLoading && !isError && plans.length === 0"
      class="p-10 text-center space-y-3 rounded-3xl"
    >
      <img
        :src="EDUSENSE_3D_ASSETS.mastery"
        alt="Chưa có kế hoạch ôn tập"
        class="w-24 h-24 rounded-2xl object-cover mx-auto border border-[#7C3AED]/20 shadow-xs"
      />
      <h2 class="text-base font-bold text-[#334155]">Chưa có kế hoạch ôn tập nào</h2>
      <p class="text-xs text-[#64748B] max-w-md mx-auto">
        Bấm nút bên dưới để AI tự động thiết lập lộ trình tự học trực tuyến theo mục tiêu của bạn.
      </p>
      <div class="pt-1">
        <Button variant="primary" size="sm" @click="isModalOpen = true">
          <template #leftIcon>
            <Sparkles class="w-4 h-4" />
          </template>
          Tạo kế hoạch AI đầu tiên
        </Button>
      </div>
    </Card>

    <!-- YC 9: Gợi ý ôn bù phần yếu & nút đồng bộ lên đầu kế hoạch (mọi môn, Audit #45) -->
    <WeaknessRemediationCard compact />

    <!-- State 4: Layout 2 cột Bento -->
    <div
      v-if="!isLoading && !isError && plans.length > 0"
      class="grid grid-cols-1 lg:grid-cols-12 gap-6 items-start"
    >
      <!-- CỘT TRÁI (30% - lg:col-span-4): Danh sách kế hoạch ôn tập -->
      <div class="lg:col-span-4 space-y-4">
        <Card
          class="p-5 bg-white border border-[#E5E7EB] rounded-3xl shadow-2xs space-y-3"
        >
          <div class="flex items-center justify-between pb-2 border-b border-[#E5E7EB]">
            <div class="flex items-center gap-2">
              <Layers class="w-4 h-4 text-[#7C3AED]" :stroke-width="2.2" />
              <h2
                class="text-xs font-mono font-bold uppercase tracking-wider text-[#334155]"
              >
                Kế hoạch ôn tập ({{ plans.length }})
              </h2>
            </div>
          </div>

          <div class="space-y-2.5">
            <div
              v-for="p in plans"
              :key="p.id"
              role="button"
              tabindex="0"
              :class="[
                'w-full text-left p-3.5 rounded-xl border transition-all cursor-pointer flex flex-col justify-between gap-2.5',
                p.id === activePlan?.id
                  ? 'border-[#7C3AED] bg-[#EDE9FE]/40 dark:bg-primary-container/50 dark:border-primary shadow-xs'
                  : 'border-[#E5E7EB] bg-white hover:border-[#7C3AED]/50 hover:bg-[#F8FAFC]',
              ]"
              @click="selectedPlanId = p.id"
              @keydown.enter.prevent="selectedPlanId = p.id"
              @keydown.space.prevent="selectedPlanId = p.id"
            >
              <div class="flex items-start justify-between gap-2">
                <Badge
                  :variant="p.id === activePlan?.id ? 'lavender' : 'neutral'"
                  class="text-[10px]"
                >
                  {{ p.generated_by_ai ? 'AI Lập lịch' : 'Tự tạo' }}
                </Badge>
                <div class="flex items-center gap-1.5">
                  <span
                    class="text-[11px] font-mono text-[#64748B] tabular-nums font-semibold"
                  >
                    {{ (p.items || []).filter((i) => i.status === 'completed').length }}/{{
                      (p.items || []).length
                    }}
                    xong
                  </span>
                  <button
                    type="button"
                    :aria-label="`Xóa kế hoạch ${p.name}`"
                    class="p-1 rounded-md text-[#94A3B8] hover:text-[#EF4444] hover:bg-red-50 transition-colors"
                    @click.stop="handleDeletePlan(p.id, p.name)"
                  >
                    <Trash2 class="w-3.5 h-3.5" />
                  </button>
                </div>
              </div>

              <div>
                <h3
                  :class="[
                    'text-xs sm:text-sm font-bold line-clamp-2',
                    p.id === activePlan?.id ? 'text-[#6D28D9]' : 'text-[#334155]',
                  ]"
                >
                  {{ p.name }}
                </h3>
                <p class="text-[11px] text-[#64748B] line-clamp-1 mt-1">
                  {{ p.description || 'Chưa có mô tả mục tiêu.' }}
                </p>
              </div>

              <div
                class="pt-2 border-t border-[#E5E7EB]/70 flex items-center justify-between text-[11px] text-[#94A3B8]"
              >
                <span>
                  Hạn: {{ formatDeadlineDateVN(p.end_date, 'Chưa đặt hạn') }}
                </span>
                <ChevronRight
                  :class="[
                    'w-3.5 h-3.5 transition-transform',
                    p.id === activePlan?.id
                      ? 'text-[#7C3AED] translate-x-0.5'
                      : 'text-[#94A3B8]',
                  ]"
                />
              </div>
            </div>
          </div>

          <!-- Nút + Tạo kế hoạch mới ở cột trái -->
          <Button
            variant="outline"
            size="sm"
            class="w-full mt-2 font-bold cursor-pointer border-dashed border-[#7C3AED]/40 hover:border-[#7C3AED] hover:bg-[#EDE9FE]/30 text-[#7C3AED]"
            @click="isModalOpen = true"
          >
            <template #leftIcon>
              <Plus class="w-4 h-4 text-[#7C3AED]" />
            </template>
            Tạo kế hoạch mới
          </Button>
        </Card>
      </div>

      <!-- CỘT PHẢI (70% - lg:col-span-8): Timeline chi tiết các chặng -->
      <div class="lg:col-span-8 space-y-4">
        <Card
          class="p-5 sm:p-6 bg-white border border-[#E5E7EB] rounded-xl shadow-xs space-y-5"
        >
          <!-- Header của Kế hoạch đang chọn & Nút Chấp nhận tất cả -->
          <div
            class="flex flex-col sm:flex-row sm:items-center justify-between gap-4 pb-4 border-b border-[#E5E7EB]"
          >
            <div>
              <div class="flex items-center gap-2 mb-1">
                <Badge variant="lavender">
                  {{ activePlan?.name || 'Kế hoạch học tập' }}
                </Badge>
                <span class="text-xs font-mono text-[#64748B]">
                  {{ activePlan?.items?.length || 0 }} chặng ôn luyện
                </span>
              </div>
              <h2 class="text-base sm:text-lg font-extrabold text-[#334155]">
                {{ activePlan?.name }}
              </h2>
              <div class="text-xs sm:text-sm text-[#64748B] mt-2 leading-relaxed">
                <AIMarkdown
                  :content="formatPlanDescriptionMarkdown(activePlan?.description)"
                />
              </div>
            </div>

            <!-- Nút "Chấp nhận tất cả" ở đầu danh sách chặng -->
            <div class="shrink-0 flex items-center gap-2">
              <Button
                variant="primary"
                size="sm"
                :is-loading="bulkActionMutation.isPending.value"
                class="cursor-pointer font-bold whitespace-nowrap shadow-xs"
                @click="handleAcceptAll"
              >
                <template #leftIcon>
                  <CheckCheck class="w-4 h-4" :stroke-width="2.2" />
                </template>
                Chấp nhận tất cả
              </Button>
            </div>
          </div>

          <!-- Danh sách các chặng dạng Timeline -->
          <div class="space-y-4">
            <div
              v-if="activePlanItems.length === 0"
              class="p-8 text-center space-y-2 border border-dashed border-[#E5E7EB] rounded-xl"
            >
              <ListTodo class="w-8 h-8 text-[#94A3B8] mx-auto" />
              <p class="text-xs font-bold text-[#334155]">
                Kế hoạch này chưa có chặng học nào.
              </p>
              <p class="text-[11px] text-[#64748B]">
                Hãy bấm &quot;Đề xuất kế hoạch mới&quot; để AI phân tích và tự động tạo chặng.
              </p>
            </div>

            <div
              v-for="entry in activePlanItems"
              :key="entry.item.id"
              :class="[
                'p-4 sm:p-5 rounded-xl border transition-all flex flex-col justify-between gap-4',
                entry.isCompleted
                  ? 'bg-emerald-50/40 border-emerald-200 dark:bg-emerald-950/30 dark:border-emerald-800/60'
                  : entry.isAccepted
                    ? 'bg-white border-[#E5E7EB] hover:border-[#7C3AED]/40 shadow-xs'
                    : entry.isDismissed
                      ? 'bg-[#F3F4F6]/60 border-[#E5E7EB] opacity-60'
                      : 'bg-[#F8FAFC] border-[#E5E7EB] hover:border-[#7C3AED]/50 hover:bg-white shadow-2xs',
              ]"
            >
              <!-- Top Row: Thứ tự chặng, Thẻ tên môn học, Khung giờ & Thời lượng -->
              <div class="flex flex-wrap items-center justify-between gap-2.5">
                <div class="flex flex-wrap items-center gap-2">
                  <span
                    class="text-xs font-mono font-bold text-[#6D28D9] uppercase tracking-wider"
                  >
                    Chặng 0{{ entry.idx + 1 }}
                  </span>

                  <!-- Thẻ tên môn học -->
                  <span
                    class="inline-flex items-center gap-1 px-2.5 py-0.5 rounded-lg bg-[#EDE9FE] border border-[#DDD6FE] text-[#6D28D9] text-[11px] font-bold"
                  >
                    <BookOpen class="w-3 h-3 text-[#7C3AED]" :stroke-width="2.2" />
                    <span>{{ entry.courseInfo.code }}</span>
                    <span class="hidden sm:inline font-medium text-[#4B5563]">
                      • {{ entry.courseInfo.name }}
                    </span>
                  </span>

                  <!-- Badge trạng thái -->
                  <Badge
                    :variant="
                      entry.isCompleted
                        ? 'success'
                        : entry.isAccepted
                          ? 'primary'
                          : entry.isDismissed
                            ? 'neutral'
                            : 'warning'
                    "
                    class="text-[10px]"
                  >
                    {{
                      entry.isCompleted
                        ? 'Đã hoàn thành'
                        : entry.isAccepted
                          ? 'Đã vào lịch'
                          : entry.isDismissed
                            ? 'Đã bỏ qua'
                            : 'Đề xuất mới'
                    }}
                  </Badge>
                </div>

                <!-- Khung giờ & thời lượng -->
                <div
                  class="flex items-center gap-2 text-xs font-mono text-[#64748B] tabular-nums font-medium"
                >
                  <span class="inline-flex items-center gap-1">
                    <Calendar class="w-3.5 h-3.5 text-[#7C3AED]" :stroke-width="2.2" />
                    <span>{{ entry.timeInfo.dateStr }}</span>
                  </span>
                  <span>•</span>
                  <span class="inline-flex items-center gap-1 text-[#334155] font-bold">
                    <Clock class="w-3.5 h-3.5 text-[#6D28D9]" :stroke-width="2.2" />
                    <span>{{ entry.timeInfo.timeStr }}</span>
                  </span>
                  <span
                    class="px-2 py-0.5 rounded-md bg-[#F3F4F6] text-[10px] font-bold text-[#4B5563] border border-[#E5E7EB]"
                  >
                    ⏱ {{ entry.timeInfo.durationMins }} phút
                  </span>
                </div>
              </div>

              <!-- Middle: Tiêu đề & Mô tả nhiệm vụ -->
              <div class="space-y-1">
                <h3
                  :class="[
                    'text-sm sm:text-base font-extrabold',
                    entry.isCompleted
                      ? 'text-emerald-950 dark:text-emerald-300 line-through'
                      : 'text-[#334155]',
                  ]"
                >
                  {{ entry.item.title }}
                </h3>
                <div class="text-xs text-[#64748B] leading-relaxed">
                  <AIMarkdown
                    :content="
                      entry.item.description || 'Chưa có ghi chú cụ thể cho chặng này.'
                    "
                  />
                </div>
              </div>

              <!-- Bottom: Action Buttons -->
              <div
                class="pt-3 border-t border-[#E5E7EB] flex flex-wrap items-center justify-between gap-3"
              >
                <div class="text-[11px] text-[#94A3B8] font-mono">
                  {{
                    entry.item.accepted_at
                      ? `Đã xác nhận: ${new Date(entry.item.accepted_at).toLocaleDateString('vi-VN')}`
                      : 'Gợi ý tự động bởi AI'
                  }}
                </div>

                <div class="flex items-center gap-2">
                  <!-- Nếu chặng chưa duyệt (pending) -->
                  <template
                    v-if="!entry.isAccepted && !entry.isCompleted && !entry.isDismissed"
                  >
                    <Button
                      variant="outline"
                      size="sm"
                      class="cursor-pointer text-xs font-semibold hover:border-red-300 hover:text-red-700 hover:bg-red-50/50"
                      @click="handleDismissItem(entry.item.id)"
                    >
                      <template #leftIcon>
                        <X class="w-3.5 h-3.5 text-[#EF4444]" />
                      </template>
                      Bỏ qua
                    </Button>

                    <Button
                      variant="primary"
                      size="sm"
                      class="cursor-pointer text-xs font-bold"
                      @click="handleAcceptItem(entry.item.id)"
                    >
                      <template #leftIcon>
                        <CheckCircle2 class="w-3.5 h-3.5" />
                      </template>
                      Chấp nhận chặng
                    </Button>
                  </template>

                  <!-- Nếu chặng đã được chấp nhận (accepted) -->
                  <template v-if="entry.isAccepted && !entry.isCompleted">
                    <Button
                      variant="outline"
                      size="sm"
                      class="cursor-pointer text-xs text-[#64748B] hover:text-red-600"
                      @click="handleDismissItem(entry.item.id)"
                    >
                      Bỏ qua
                    </Button>
                    <Button
                      variant="secondary"
                      size="sm"
                      class="cursor-pointer text-xs font-bold"
                      @click="handleCompleteItem(entry.item.id)"
                    >
                      <template #leftIcon>
                        <CheckCircle2 class="w-4 h-4 text-emerald-600" />
                      </template>
                      Đánh dấu hoàn thành
                    </Button>
                  </template>

                  <!-- Nếu chặng đã hoàn thành (completed) -->
                  <Button
                    v-if="entry.isCompleted"
                    variant="outline"
                    size="sm"
                    class="cursor-pointer text-xs text-[#64748B]"
                    @click="handleRestoreItem(entry.item.id, 'accepted')"
                  >
                    Hoàn tác chặng
                  </Button>

                  <!-- Nếu chặng đã bị bỏ qua (dismissed) -->
                  <Button
                    v-if="entry.isDismissed"
                    variant="outline"
                    size="sm"
                    class="cursor-pointer text-xs font-bold text-[#7C3AED] hover:bg-[#EDE9FE]/50"
                    @click="handleAcceptItem(entry.item.id)"
                  >
                    <template #leftIcon>
                      <CheckCircle2 class="w-3.5 h-3.5 text-[#7C3AED]" />
                    </template>
                    Khôi phục chặng
                  </Button>
                </div>
              </div>
            </div>
          </div>
        </Card>
      </div>
    </div>

    <!-- 4. Modal "Tạo kế hoạch AI" -->
    <Modal
      :is-open="isModalOpen"
      title="Đề xuất Kế hoạch ôn tập AI"
      @close="closeModalIfIdle"
    >
      <form class="space-y-4" @submit.prevent="handleGeneratePlan">
        <Input
          v-model="formName"
          label="Tên kế hoạch ôn tập"
          placeholder="VD: Lộ trình tăng tốc 10 ngày ôn thi Giải thuật"
          :disabled="isGeneratingPlan"
        />

        <div class="grid grid-cols-1 sm:grid-cols-2 gap-4">
          <Input
            v-model="formStartDate"
            label="Ngày bắt đầu *"
            type="date"
            :disabled="isGeneratingPlan"
            required
          />
          <Input
            v-model="formEndDate"
            label="Ngày thi / kết thúc *"
            type="date"
            :disabled="isGeneratingPlan"
            required
          />
        </div>

        <div class="space-y-1.5">
          <label class="block text-sm font-medium text-[#334155]">
            Mục tiêu ôn tập &amp; Trọng tâm kiến thức
          </label>
          <textarea
            v-model="formGoals"
            :rows="3"
            :disabled="isGeneratingPlan"
            placeholder="VD: Ôn kỹ các thuật toán đồ thị, cây cân bằng AVL và luyện các dạng bài tập tự luận thường gặp..."
            class="w-full p-3 rounded-xl border border-[#E5E7EB] bg-[#F8FAFC] focus:bg-white text-xs sm:text-sm text-[#334155] focus:outline-none focus:ring-2 focus:ring-[#7C3AED]"
          />
          <p class="text-[11px] text-[#64748B]">
            AI sẽ phân bổ các chặng học tập dựa trên khoảng thời gian từ {{ formStartDate }} đến{{ ' ' }}
            {{ formEndDate }} và mục tiêu của bạn.
          </p>
        </div>

        <div
          v-if="isGeneratingPlan"
          class="p-3 bg-[#EDE9FE]/60 rounded-xl border border-[#DDD6FE] text-xs space-y-2"
        >
          <div class="flex items-center justify-between text-[#6D28D9] font-bold">
            <span class="flex items-center gap-1.5">
              <Sparkles class="w-4 h-4 animate-spin text-[#7C3AED]" />
              Đang phân tích thời khóa biểu &amp; lập lịch thông minh...
            </span>
            <span class="font-mono text-[#7C3AED]">{{ generationProgress }}%</span>
          </div>
          <div
            class="w-full bg-white/80 h-1.5 rounded-full overflow-hidden border border-[#DDD6FE]/60"
          >
            <div
              class="bg-[#7C3AED] h-full transition-all duration-300 rounded-full"
              :style="{ width: `${generationProgress}%` }"
            />
          </div>
        </div>

        <div class="pt-3 border-t border-[#E5E7EB] flex items-center justify-end gap-2.5">
          <Button
            type="button"
            variant="outline"
            size="sm"
            :disabled="isGeneratingPlan"
            class="cursor-pointer"
            @click="isModalOpen = false"
          >
            Hủy
          </Button>
          <Button
            type="submit"
            variant="primary"
            size="sm"
            :is-loading="isGeneratingPlan || generateMutation.isPending.value"
            class="cursor-pointer font-bold shadow-xs"
          >
            <template #leftIcon>
              <Sparkles class="w-4 h-4" />
            </template>
            {{
              isGeneratingPlan
                ? `Đang xử lý (${generationProgress}%)...`
                : 'Tạo lộ trình AI ngay'
            }}
          </Button>
        </div>
      </form>
    </Modal>
  </div>
</template>
