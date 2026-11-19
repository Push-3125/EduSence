import React, { useState, useMemo, useEffect, useRef } from 'react';
import { useQueryClient } from '@tanstack/react-query';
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
} from 'lucide-react';
import { Card } from '../../components/ui/Card';
import { Button } from '../../components/ui/Button';
import { Badge } from '../../components/ui/Badge';
import { Input } from '../../components/ui/Input';
import { Modal } from '../../components/ui/Modal';
import { Skeleton } from '../../components/ui/Skeleton';
import { AIMarkdown } from '../../components/ui/AIMarkdown';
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
} from './hooks';
import { formatDeadlineDateVN, getGoalDeadlineInfo } from './deadlineUtils';
import { EDUSENSE_3D_ASSETS } from '../../components/ui/EduSenseVisuals';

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

export const StudyPlansPage: React.FC = () => {
  const { data: plans = [], isLoading, isError, refetch } = useStudyPlans();
  const { data: coursesData } = useStudyPlanCourses();
  const courses = coursesData?.items || [];

  const [selectedPlanId, setSelectedPlanId] = useState<string>('');

  useEffect(() => {
    if (!selectedPlanId && plans.length > 0) {
      setSelectedPlanId(plans[0].id);
    } else if (selectedPlanId && plans.length > 0 && !plans.some((p) => p.id === selectedPlanId)) {
      setSelectedPlanId(plans[0].id);
    }
  }, [plans, selectedPlanId]);

  const { data: planDetail } = useStudyPlanDetail(selectedPlanId || null);

  const activePlan = useMemo(() => {
    if (planDetail && planDetail.id === selectedPlanId) {
      return planDetail;
    }
    return plans.find((p) => p.id === selectedPlanId) || plans[0] || null;
  }, [planDetail, plans, selectedPlanId]);

  // Modal tạo kế hoạch mới bằng AI (POST /study-plans/generate: name, start_date, end_date, target_goals)
  const [isModalOpen, setIsModalOpen] = useState(false);
  const [formName, setFormName] = useState('');
  const [formStartDate, setFormStartDate] = useState(() => getLocalDateOffsetISO(0));
  const [formEndDate, setFormEndDate] = useState(() => getLocalDateOffsetISO(10));
  const [formGoals, setFormGoals] = useState('');

  const addToast = useUIStore((state) => state.addToast);
  const queryClient = useQueryClient();

  const [isGeneratingPlan, setIsGeneratingPlan] = useState(false);
  const [generationProgress, setGenerationProgress] = useState(0);
  const isMountedRef = useRef(true);
  const pollTimerRef = useRef<ReturnType<typeof setTimeout> | null>(null);

  useEffect(() => {
    isMountedRef.current = true;
    return () => {
      isMountedRef.current = false;
      if (pollTimerRef.current) {
        clearTimeout(pollTimerRef.current);
      }
    };
  }, []);

  const generateMutation = useGenerateStudyPlan();
  const deleteMutation = useDeleteStudyPlan();
  const acceptItemMutation = useAcceptStudyPlanItem();
  const dismissItemMutation = useDismissStudyPlanItem();
  const completeItemMutation = useCompleteStudyPlanItem();
  const updateStatusMutation = useUpdateStudyPlanItemStatus();
  const bulkActionMutation = useBulkStudyPlanItemsAction();

  // Tính toán số liệu thống kê tổng thể từ kế hoạch hiện tại
  const stats = useMemo(() => {
    if (!activePlan || !activePlan.items) {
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
    const total = activePlan.items.length;
    const completed = activePlan.items.filter((it) => it.status === 'completed').length;
    const accepted = activePlan.items.filter((it) => it.status === 'accepted').length;
    const pending = activePlan.items.filter((it) => it.status === 'pending').length;
    const percent = total > 0 ? Math.round((completed / total) * 100) : 0;

    let totalMinutes = 0;
    activePlan.items.forEach((item) => {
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

    const deadlineInfo = getGoalDeadlineInfo(activePlan.end_date);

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
  }, [activePlan]);

  // Chấp nhận chặng (POST /study-plans/{plan_id}/items/{item_id}/accept)
  const handleAcceptItem = (itemId: string) => {
    if (!activePlan) return;
    acceptItemMutation.mutate(
      { planId: activePlan.id, itemId },
      {
        onSuccess: () => {
          addToast({
            title: 'Đã chấp nhận chặng học',
            description: 'Chặng học đã được đồng bộ vào lịch học cá nhân của bạn.',
            variant: 'success',
          });
        },
        onError: () => {
          addToast({
            title: 'Lỗi cập nhật chặng',
            description: 'Không thể chấp nhận chặng học lúc này.',
            variant: 'error',
          });
        },
      }
    );
  };

  // Bỏ qua chặng (POST /study-plans/{plan_id}/items/{item_id}/dismiss)
  const handleDismissItem = (itemId: string) => {
    if (!activePlan) return;
    dismissItemMutation.mutate(
      { planId: activePlan.id, itemId },
      {
        onSuccess: () => {
          addToast({
            title: 'Đã bỏ qua chặng học',
            description: 'Chặng học đã được chuyển sang trạng thái bỏ qua.',
            variant: 'info',
          });
        },
        onError: () => {
          addToast({
            title: 'Lỗi cập nhật chặng',
            description: 'Không thể bỏ qua chặng học lúc này.',
            variant: 'error',
          });
        },
      }
    );
  };

  // Hoàn thành chặng (POST /study-plans/{plan_id}/items/{item_id}/complete)
  const handleCompleteItem = (itemId: string) => {
    if (!activePlan) return;
    completeItemMutation.mutate(
      { planId: activePlan.id, itemId },
      {
        onSuccess: () => {
          addToast({
            title: 'Hoàn thành chặng ôn tập',
            description: 'Tiến độ lộ trình học tập của bạn đã được cập nhật.',
            variant: 'success',
          });
        },
        onError: () => {
          addToast({
            title: 'Lỗi cập nhật chặng',
            description: 'Không thể đánh dấu hoàn thành chặng học lúc này.',
            variant: 'error',
          });
        },
      }
    );
  };

  // Đổi trạng thái trực tiếp (PATCH /study-plans/{id}/items/{item_id})
  const handleRestoreItem = (itemId: string, status: string) => {
    if (!activePlan) return;
    updateStatusMutation.mutate(
      { planId: activePlan.id, itemId, payload: { status } },
      {
        onSuccess: () => {
          addToast({
            title: 'Đã cập nhật chặng học',
            description: 'Trạng thái chặng ôn tập đã được khôi phục.',
            variant: 'info',
          });
        },
      }
    );
  };

  // Nút "Chấp nhận tất cả" (POST /study-plans/{plan_id}/items/bulk)
  const handleAcceptAll = () => {
    if (!activePlan || !activePlan.items) return;
    const pendingItems = activePlan.items.filter((it) => it.status === 'pending');
    if (pendingItems.length === 0) {
      addToast({
        title: 'Không có chặng nào chờ duyệt',
        description: 'Tất cả các chặng học trong lộ trình đã được xử lý.',
        variant: 'info',
      });
      return;
    }

    bulkActionMutation.mutate(
      {
        planId: activePlan.id,
        payload: {
          action: 'accept',
          item_ids: pendingItems.map((it) => it.id),
        },
      },
      {
        onSuccess: (res) => {
          addToast({
            title: 'Đã chấp nhận toàn bộ lộ trình',
            description: `Đã đồng bộ ${res.updated_count} chặng học vào thời khóa biểu cá nhân.`,
            variant: 'success',
          });
        },
        onError: () => {
          addToast({
            title: 'Lỗi thao tác hàng loạt',
            description: 'Không thể chấp nhận tất cả chặng học lúc này.',
            variant: 'error',
          });
        },
      }
    );
  };

  // Xóa kế hoạch (DELETE /study-plans/{id})
  const handleDeletePlan = (planId: string, planName: string, e: React.MouseEvent) => {
    e.stopPropagation();
    deleteMutation.mutate(planId, {
      onSuccess: () => {
        addToast({
          title: 'Đã xóa kế hoạch ôn tập',
          description: `Lộ trình "${planName}" đã được xóa.`,
          variant: 'info',
        });
      },
      onError: () => {
        addToast({
          title: 'Không thể xóa kế hoạch',
          description: 'Đã xảy ra lỗi khi xóa kế hoạch ôn tập.',
          variant: 'error',
        });
      },
    });
  };

  // Tạo kế hoạch AI (POST /study-plans/generate với hỗ trợ bất đồng bộ)
  const handleGeneratePlan = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!formStartDate || !formEndDate) return;

    if (new Date(formStartDate) > new Date(formEndDate)) {
      addToast({
        title: 'Khoảng thời gian không hợp lệ',
        description: 'Ngày kết thúc phải lớn hơn hoặc bằng ngày bắt đầu.',
        variant: 'error',
      });
      return;
    }

    setIsGeneratingPlan(true);
    setGenerationProgress(15);

    try {
      const res = await studyPlansApi.generateStudyPlan({
        name: formName.trim() || null,
        start_date: formStartDate,
        end_date: formEndDate,
        target_goals: formGoals.trim() || null,
      });

      // Trường hợp phản hồi đồng bộ (201 Created)
      if ('id' in res && !('job_id' in res)) {
        setSelectedPlanId(res.id);
        setIsModalOpen(false);
        setFormName('');
        setFormGoals('');
        queryClient.invalidateQueries({ queryKey: ['study-plans'] });
        queryClient.invalidateQueries({ queryKey: ['calendar'] });
        addToast({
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

      addToast({
        title: 'Đang khởi tạo lộ trình AI...',
        description: 'Hệ thống đang phân tích thời khóa biểu và tạo các chặng học tối ưu.',
        variant: 'info',
      });

      const startTime = Date.now();
      const maxWaitMs = 120000; // 2 phút tối đa

      const poll = async (): Promise<void> => {
        if (!isMountedRef.current) return;
        if (Date.now() - startTime > maxWaitMs) {
          throw new Error('Quá thời gian chờ phản hồi từ AI. Lộ trình vẫn đang được xử lý ngầm, vui lòng làm mới trang sau.');
        }

        const job = await getJobStatus(jobId);
        if (job.progress_percent) {
          setGenerationProgress(Math.max(15, job.progress_percent));
        }

        if (job.status === 'completed' || job.status === 'succeeded') {
          queryClient.invalidateQueries({ queryKey: ['study-plans'] });
          queryClient.invalidateQueries({ queryKey: ['calendar'] });
          const planId = (job.result_payload?.plan_id as string) || null;
          if (planId) {
            setSelectedPlanId(planId);
          }
          setIsModalOpen(false);
          setFormName('');
          setFormGoals('');
          addToast({
            title: 'Khởi tạo lộ trình AI thành công',
            description: 'Kế hoạch học tập đã được AI lập lịch chi tiết theo thời khóa biểu của bạn.',
            variant: 'success',
          });
          return;
        }

        if (job.status === 'failed') {
          throw new Error(job.error_message || 'Có lỗi xảy ra khi tạo kế hoạch bằng AI.');
        }

        await new Promise((resolve) => {
          pollTimerRef.current = setTimeout(resolve, 2000);
        });
        return poll();
      };

      await poll();
    } catch (err: unknown) {
      const errorMsg =
        err instanceof Error
          ? err.message
          : 'Không thể sinh lộ trình AI. Vui lòng kiểm tra lại ngày và thử lại.';
      addToast({
        title: 'Lỗi sinh lộ trình AI',
        description: errorMsg,
        variant: 'error',
      });
    } finally {
      if (isMountedRef.current) {
        setIsGeneratingPlan(false);
        setGenerationProgress(0);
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
      return { dateStr: 'Sắp xếp linh hoạt', timeStr: '08:00 - 09:30', durationMins: 90 };
    }
  };

  // Helper lấy thông tin môn học
  const getCourseInfo = (courseId?: string | null) => {
    if (!courseId) return { name: 'Môn học chung', code: 'CHUNG' };
    const found = courses.find((c) => c.id === courseId);
    if (!found) return { name: 'Học phần chuyên ngành', code: 'HP' };
    return { name: found.name, code: found.course_code || 'HP' };
  };

  return (
    <div className="space-y-6">
      {/* 1. Bento Header & Nút hành động */}
      <div className="flex flex-col sm:flex-row items-start sm:items-center justify-between gap-4 bg-white p-6 rounded-3xl border border-[#E5E7EB] shadow-2xs">
        <div className="flex items-center gap-4">
          <img
            src={EDUSENSE_3D_ASSETS.mastery}
            alt="Minh họa 3D Lộ trình học tập thông minh"
            className="hidden sm:block w-16 h-16 rounded-2xl object-cover border border-[#7C3AED]/20 shadow-2xs shrink-0"
          />
          <div>
            <div className="flex items-center gap-2.5 flex-wrap">
              <h1 className="text-xl sm:text-2xl font-extrabold text-[#334155] tracking-tight">
                Lộ trình học tập thông minh
              </h1>
              <Badge variant="lavender">AI Roadmap</Badge>
            </div>
            <p className="text-xs sm:text-sm text-[#64748B] mt-1">
              Hệ thống tự động phân bổ khối lượng kiến thức theo từng chặng, bám sát hạn nộp và mục tiêu kỳ thi.
            </p>
          </div>
        </div>

        <Button
          variant="primary"
          size="sm"
          leftIcon={<Sparkles className="w-4 h-4" strokeWidth={2.2} />}
          onClick={() => setIsModalOpen(true)}
          className="shadow-xs cursor-pointer font-bold shrink-0"
        >
          Đề xuất kế hoạch mới
        </Button>
      </div>

      {/* 2. Bento Stats Overview (Thống kê đầu trang) */}
      <div className="grid grid-cols-1 md:grid-cols-3 gap-4 sm:gap-5">
        {/* Card 1: Tiến độ tổng thể với thanh progress bar màu tím #7C3AED */}
        <Card className="p-5 flex flex-col justify-between space-y-3 bg-white border border-[#E5E7EB] rounded-3xl shadow-2xs">
          <div className="flex items-center justify-between">
            <div className="flex items-center gap-3">
              <Target className="w-7 h-7 text-[#7C3AED] shrink-0" strokeWidth={2.2} />
              <div>
                <p className="text-xs font-semibold text-[#64748B]">Tiến độ lộ trình</p>
                <p className="text-lg font-extrabold text-[#334155] tabular-nums">
                  {stats.completed} / {stats.total} chặng hoàn thành
                </p>
              </div>
            </div>
            <span className="text-xl font-mono font-extrabold text-[#7C3AED] tabular-nums">
              {stats.percent}%
            </span>
          </div>

          <div className="space-y-1.5 pt-1">
            <div className="w-full h-2.5 bg-[#E5E7EB] rounded-full overflow-hidden">
              <div
                className="h-full bg-[#7C3AED] rounded-full transition-all duration-500"
                style={{ width: `${stats.percent}%` }}
              />
            </div>
            <div className="flex justify-between text-[11px] text-[#64748B] font-medium">
              <span>Đã nhận lịch: {stats.accepted}</span>
              <span>Đang chờ duyệt: {stats.pending}</span>
            </div>
          </div>
        </Card>

        {/* Card 2: Đếm ngược số ngày đến kỳ thi */}
        <Card className="p-5 flex items-center gap-4 bg-white border border-[#E5E7EB] rounded-3xl shadow-2xs">
          <GraduationCap className="w-7 h-7 text-amber-600 shrink-0" strokeWidth={2.2} />
          <div className="min-w-0">
            <p className="text-xs font-semibold text-[#64748B]">Đếm ngược mục tiêu</p>
            <div className="flex items-baseline gap-1.5 mt-0.5">
              <span className="text-2xl font-extrabold text-[#334155] font-mono tabular-nums">
                {stats.daysLeft}
              </span>
              <span className="text-xs font-bold text-[#64748B]">ngày còn lại</span>
            </div>
            <p className="text-[11px] text-[#94A3B8] truncate mt-0.5">
              Hạn chót: {stats.deadlineLabel}
            </p>
          </div>
        </Card>

        {/* Card 3: Tổng số giờ ôn tập */}
        <Card className="p-5 flex items-center gap-4 bg-white border border-[#E5E7EB] rounded-3xl shadow-2xs">
          <Clock className="w-7 h-7 text-[#6D28D9] shrink-0" strokeWidth={2.2} />
          <div className="min-w-0">
            <p className="text-xs font-semibold text-[#64748B]">Tổng thời lượng tự học</p>
            <div className="flex items-baseline gap-1.5 mt-0.5">
              <span className="text-2xl font-extrabold text-[#7C3AED] font-mono tabular-nums">
                {stats.totalHours}
              </span>
              <span className="text-xs font-bold text-[#64748B]">giờ ôn luyện</span>
            </div>
            <p className="text-[11px] text-[#94A3B8] truncate mt-0.5">
              Phân bổ đều qua các khung giờ học trực tuyến
            </p>
          </div>
        </Card>
      </div>

      {/* State 1: Loading */}
      {isLoading && (
        <div className="grid grid-cols-1 lg:grid-cols-12 gap-6">
          <div className="lg:col-span-4">
            <Card className="p-4 space-y-3 rounded-3xl">
              <Skeleton className="h-5 w-40" />
              <Skeleton className="h-24 w-full rounded-xl" />
              <Skeleton className="h-24 w-full rounded-xl" />
            </Card>
          </div>
          <div className="lg:col-span-8">
            <Card className="p-6 space-y-4 rounded-3xl">
              <Skeleton className="h-7 w-2/3" />
              <Skeleton className="h-32 w-full rounded-xl" />
              <Skeleton className="h-32 w-full rounded-xl" />
            </Card>
          </div>
        </div>
      )}

      {/* State 2: Error */}
      {isError && !isLoading && (
        <Card className="p-8 text-center space-y-3 border-red-200 bg-red-50/40 rounded-3xl">
          <AlertCircle className="w-10 h-10 text-[#EF4444] mx-auto" />
          <h2 className="text-base font-bold text-[#334155]">Không thể tải lộ trình học tập</h2>
          <p className="text-xs text-[#64748B]">
            Đã xảy ra sự cố kết nối khi lấy danh sách kế hoạch ôn tập. Vui lòng thử lại.
          </p>
          <div>
            <Button variant="primary" size="sm" onClick={() => refetch()}>
              Thử tải lại
            </Button>
          </div>
        </Card>
      )}

      {/* State 3: Empty */}
      {!isLoading && !isError && plans.length === 0 && (
        <Card className="p-10 text-center space-y-3 rounded-3xl">
          <img
            src={EDUSENSE_3D_ASSETS.mastery}
            alt="Chưa có kế hoạch ôn tập"
            className="w-24 h-24 rounded-2xl object-cover mx-auto border border-[#7C3AED]/20 shadow-xs"
          />
          <h2 className="text-base font-bold text-[#334155]">Chưa có kế hoạch ôn tập nào</h2>
          <p className="text-xs text-[#64748B] max-w-md mx-auto">
            Bấm nút bên dưới để AI tự động thiết lập lộ trình tự học trực tuyến theo mục tiêu của bạn.
          </p>
          <div className="pt-1">
            <Button
              variant="primary"
              size="sm"
              leftIcon={<Sparkles className="w-4 h-4" />}
              onClick={() => setIsModalOpen(true)}
            >
              Tạo kế hoạch AI đầu tiên
            </Button>
          </div>
        </Card>
      )}

      {/* State 4: Layout 2 cột Bento (Cột trái 30% | Cột phải 70%) */}
      {!isLoading && !isError && plans.length > 0 && (
        <div className="grid grid-cols-1 lg:grid-cols-12 gap-6 items-start">
          {/* CỘT TRÁI (30% - lg:col-span-4): Danh sách kế hoạch ôn tập */}
          <div className="lg:col-span-4 space-y-4">
            <Card className="p-5 bg-white border border-[#E5E7EB] rounded-3xl shadow-2xs space-y-3">
              <div className="flex items-center justify-between pb-2 border-b border-[#E5E7EB]">
                <div className="flex items-center gap-2">
                  <Layers className="w-4 h-4 text-[#7C3AED]" strokeWidth={2.2} />
                  <h2 className="text-xs font-mono font-bold uppercase tracking-wider text-[#334155]">
                    Kế hoạch ôn tập ({plans.length})
                  </h2>
                </div>
              </div>

              <div className="space-y-2.5">
                {plans.map((p) => {
                  const isSelected = p.id === activePlan?.id;
                  const pItems = p.items || [];
                  const pCompleted = pItems.filter((i) => i.status === 'completed').length;
                  const pTotal = pItems.length;

                  return (
                    <div
                      key={p.id}
                      role="button"
                      tabIndex={0}
                      onClick={() => setSelectedPlanId(p.id)}
                      onKeyDown={(e) => {
                        if (e.key === 'Enter' || e.key === ' ') {
                          e.preventDefault();
                          setSelectedPlanId(p.id);
                        }
                      }}
                      className={`w-full text-left p-3.5 rounded-xl border transition-all cursor-pointer flex flex-col justify-between gap-2.5 ${
                        isSelected
                          ? 'border-[#7C3AED] bg-[#EDE9FE]/40 dark:bg-primary-container/50 dark:border-primary shadow-xs'
                          : 'border-[#E5E7EB] bg-white hover:border-[#7C3AED]/50 hover:bg-[#F8FAFC]'
                      }`}
                    >
                      <div className="flex items-start justify-between gap-2">
                        <Badge
                          variant={isSelected ? 'lavender' : 'neutral'}
                          className="text-[10px]"
                        >
                          {p.generated_by_ai ? 'AI Lập lịch' : 'Tự tạo'}
                        </Badge>
                        <div className="flex items-center gap-1.5">
                          <span className="text-[11px] font-mono text-[#64748B] tabular-nums font-semibold">
                            {pCompleted}/{pTotal} xong
                          </span>
                          <button
                            type="button"
                            aria-label={`Xóa kế hoạch ${p.name}`}
                            onClick={(e) => handleDeletePlan(p.id, p.name, e)}
                            className="p-1 rounded-md text-[#94A3B8] hover:text-[#EF4444] hover:bg-red-50 transition-colors"
                          >
                            <Trash2 className="w-3.5 h-3.5" />
                          </button>
                        </div>
                      </div>

                      <div>
                        <h3
                          className={`text-xs sm:text-sm font-bold line-clamp-2 ${
                            isSelected ? 'text-[#6D28D9]' : 'text-[#334155]'
                          }`}
                        >
                          {p.name}
                        </h3>
                        <p className="text-[11px] text-[#64748B] line-clamp-1 mt-1">
                          {p.description || 'Chưa có mô tả mục tiêu.'}
                        </p>
                      </div>

                      <div className="pt-2 border-t border-[#E5E7EB]/70 flex items-center justify-between text-[11px] text-[#94A3B8]">
                        <span>
                          Hạn: {formatDeadlineDateVN(p.end_date, 'Chưa đặt hạn')}
                        </span>
                        <ChevronRight
                          className={`w-3.5 h-3.5 transition-transform ${
                            isSelected ? 'text-[#7C3AED] translate-x-0.5' : 'text-[#94A3B8]'
                          }`}
                        />
                      </div>
                    </div>
                  );
                })}
              </div>

              {/* Nút + Tạo kế hoạch mới ở cột trái */}
              <Button
                variant="outline"
                size="sm"
                leftIcon={<Plus className="w-4 h-4 text-[#7C3AED]" />}
                onClick={() => setIsModalOpen(true)}
                className="w-full mt-2 font-bold cursor-pointer border-dashed border-[#7C3AED]/40 hover:border-[#7C3AED] hover:bg-[#EDE9FE]/30 text-[#7C3AED]"
              >
                Tạo kế hoạch mới
              </Button>
            </Card>
          </div>

          {/* CỘT PHẢI (70% - lg:col-span-8): Timeline chi tiết các chặng */}
          <div className="lg:col-span-8 space-y-4">
            <Card className="p-5 sm:p-6 bg-white border border-[#E5E7EB] rounded-xl shadow-xs space-y-5">
              {/* Header của Kế hoạch đang chọn & Nút Chấp nhận tất cả */}
              <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-4 pb-4 border-b border-[#E5E7EB]">
                <div>
                  <div className="flex items-center gap-2 mb-1">
                    <Badge variant="lavender">
                      {activePlan?.name || 'Kế hoạch học tập'}
                    </Badge>
                    <span className="text-xs font-mono text-[#64748B]">
                      {activePlan?.items?.length || 0} chặng ôn luyện
                    </span>
                  </div>
                  <h2 className="text-base sm:text-lg font-extrabold text-[#334155]">
                    {activePlan?.name}
                  </h2>
                  <div className="text-xs sm:text-sm text-[#64748B] mt-2 leading-relaxed">
                    <AIMarkdown content={formatPlanDescriptionMarkdown(activePlan?.description)} />
                  </div>
                </div>

                {/* Nút "Chấp nhận tất cả" ở đầu danh sách chặng */}
                <div className="shrink-0 flex items-center gap-2">
                  <Button
                    variant="primary"
                    size="sm"
                    isLoading={bulkActionMutation.isPending}
                    leftIcon={<CheckCheck className="w-4 h-4" strokeWidth={2.2} />}
                    onClick={handleAcceptAll}
                    className="cursor-pointer font-bold whitespace-nowrap shadow-xs"
                  >
                    Chấp nhận tất cả
                  </Button>
                </div>
              </div>

              {/* Danh sách các chặng dạng Timeline */}
              <div className="space-y-4">
                {(!activePlan?.items || activePlan.items.length === 0) && (
                  <div className="p-8 text-center space-y-2 border border-dashed border-[#E5E7EB] rounded-xl">
                    <ListTodo className="w-8 h-8 text-[#94A3B8] mx-auto" />
                    <p className="text-xs font-bold text-[#334155]">
                      Kế hoạch này chưa có chặng học nào.
                    </p>
                    <p className="text-[11px] text-[#64748B]">
                      Hãy bấm &quot;Đề xuất kế hoạch mới&quot; để AI phân tích và tự động tạo chặng.
                    </p>
                  </div>
                )}

                {activePlan?.items?.map((item, idx) => {
                  const isCompleted = item.status === 'completed';
                  const isAccepted = item.status === 'accepted';
                  const isDismissed = item.status === 'dismissed';

                  const timeInfo = formatTimeSlot(item.scheduled_start, item.scheduled_end);
                  const courseInfo = getCourseInfo(item.course_id);

                  return (
                    <div
                      key={item.id}
                      className={`p-4 sm:p-5 rounded-xl border transition-all flex flex-col justify-between gap-4 ${
                        isCompleted
                          ? 'bg-emerald-50/40 border-emerald-200 dark:bg-emerald-950/30 dark:border-emerald-800/60'
                          : isAccepted
                          ? 'bg-white border-[#E5E7EB] hover:border-[#7C3AED]/40 shadow-xs'
                          : isDismissed
                          ? 'bg-[#F3F4F6]/60 border-[#E5E7EB] opacity-60'
                          : 'bg-[#F8FAFC] border-[#E5E7EB] hover:border-[#7C3AED]/50 hover:bg-white shadow-2xs'
                      }`}
                    >
                      {/* Top Row: Thứ tự chặng, Thẻ tên môn học, Khung giờ & Thời lượng */}
                      <div className="flex flex-wrap items-center justify-between gap-2.5">
                        <div className="flex flex-wrap items-center gap-2">
                          <span className="text-xs font-mono font-bold text-[#6D28D9] uppercase tracking-wider">
                            Chặng 0{idx + 1}
                          </span>

                          {/* Thẻ tên môn học */}
                          <span className="inline-flex items-center gap-1 px-2.5 py-0.5 rounded-lg bg-[#EDE9FE] border border-[#DDD6FE] text-[#6D28D9] text-[11px] font-bold">
                            <BookOpen className="w-3 h-3 text-[#7C3AED]" strokeWidth={2.2} />
                            <span>{courseInfo.code}</span>
                            <span className="hidden sm:inline font-medium text-[#4B5563]">
                              • {courseInfo.name}
                            </span>
                          </span>

                          {/* Badge trạng thái */}
                          <Badge
                            variant={
                              isCompleted
                                ? 'success'
                                : isAccepted
                                ? 'primary'
                                : isDismissed
                                ? 'neutral'
                                : 'warning'
                            }
                            className="text-[10px]"
                          >
                            {isCompleted
                              ? 'Đã hoàn thành'
                              : isAccepted
                              ? 'Đã vào lịch'
                              : isDismissed
                              ? 'Đã bỏ qua'
                              : 'Đề xuất mới'}
                          </Badge>
                        </div>

                        {/* Khung giờ & thời lượng */}
                        <div className="flex items-center gap-2 text-xs font-mono text-[#64748B] tabular-nums font-medium">
                          <span className="inline-flex items-center gap-1">
                            <Calendar className="w-3.5 h-3.5 text-[#7C3AED]" strokeWidth={2.2} />
                            <span>{timeInfo.dateStr}</span>
                          </span>
                          <span>•</span>
                          <span className="inline-flex items-center gap-1 text-[#334155] font-bold">
                            <Clock className="w-3.5 h-3.5 text-[#6D28D9]" strokeWidth={2.2} />
                            <span>{timeInfo.timeStr}</span>
                          </span>
                          <span className="px-2 py-0.5 rounded-md bg-[#F3F4F6] text-[10px] font-bold text-[#4B5563] border border-[#E5E7EB]">
                            ⏱ {timeInfo.durationMins} phút
                          </span>
                        </div>
                      </div>

                      {/* Middle: Tiêu đề & Mô tả nhiệm vụ */}
                      <div className="space-y-1">
                        <h3
                          className={`text-sm sm:text-base font-extrabold ${
                            isCompleted ? 'text-emerald-950 dark:text-emerald-300 line-through' : 'text-[#334155]'
                          }`}
                        >
                          {item.title}
                        </h3>
                        <div className="text-xs text-[#64748B] leading-relaxed">
                          <AIMarkdown content={item.description || 'Chưa có ghi chú cụ thể cho chặng này.'} />
                        </div>
                      </div>

                      {/* Bottom: Action Buttons */}
                      <div className="pt-3 border-t border-[#E5E7EB] flex flex-wrap items-center justify-between gap-3">
                        <div className="text-[11px] text-[#94A3B8] font-mono">
                          {item.accepted_at
                            ? `Đã xác nhận: ${new Date(item.accepted_at).toLocaleDateString('vi-VN')}`
                            : 'Gợi ý tự động bởi AI'}
                        </div>

                        <div className="flex items-center gap-2">
                          {/* Nếu chặng chưa duyệt (pending) */}
                          {!isAccepted && !isCompleted && !isDismissed && (
                            <>
                              <Button
                                variant="outline"
                                size="sm"
                                onClick={() => handleDismissItem(item.id)}
                                leftIcon={<X className="w-3.5 h-3.5 text-[#EF4444]" />}
                                className="cursor-pointer text-xs font-semibold hover:border-red-300 hover:text-red-700 hover:bg-red-50/50"
                              >
                                Bỏ qua
                              </Button>

                              <Button
                                variant="primary"
                                size="sm"
                                onClick={() => handleAcceptItem(item.id)}
                                leftIcon={<CheckCircle2 className="w-3.5 h-3.5" />}
                                className="cursor-pointer text-xs font-bold"
                              >
                                Chấp nhận chặng
                              </Button>
                            </>
                          )}

                          {/* Nếu chặng đã được chấp nhận (accepted) */}
                          {isAccepted && !isCompleted && (
                            <>
                              <Button
                                variant="outline"
                                size="sm"
                                onClick={() => handleDismissItem(item.id)}
                                className="cursor-pointer text-xs text-[#64748B] hover:text-red-600"
                              >
                                Bỏ qua
                              </Button>
                              <Button
                                variant="secondary"
                                size="sm"
                                onClick={() => handleCompleteItem(item.id)}
                                leftIcon={<CheckCircle2 className="w-4 h-4 text-emerald-600" />}
                                className="cursor-pointer text-xs font-bold"
                              >
                                Đánh dấu hoàn thành
                              </Button>
                            </>
                          )}

                          {/* Nếu chặng đã hoàn thành (completed) */}
                          {isCompleted && (
                            <Button
                              variant="outline"
                              size="sm"
                              onClick={() => handleRestoreItem(item.id, 'accepted')}
                              className="cursor-pointer text-xs text-[#64748B]"
                            >
                              Hoàn tác chặng
                            </Button>
                          )}

                          {/* Nếu chặng đã bị bỏ qua (dismissed) */}
                          {isDismissed && (
                            <Button
                              variant="outline"
                              size="sm"
                              onClick={() => handleAcceptItem(item.id)}
                              leftIcon={<CheckCircle2 className="w-3.5 h-3.5 text-[#7C3AED]" />}
                              className="cursor-pointer text-xs font-bold text-[#7C3AED] hover:bg-[#EDE9FE]/50"
                            >
                              Khôi phục chặng
                            </Button>
                          )}
                        </div>
                      </div>
                    </div>
                  );
                })}
              </div>
            </Card>
          </div>
        </div>
      )}

      {/* 4. Modal "Tạo kế hoạch AI" (POST /study-plans/generate: name, start_date, end_date, target_goals) */}
      <Modal
        isOpen={isModalOpen}
        onClose={() => {
          if (!isGeneratingPlan) {
            setIsModalOpen(false);
          }
        }}
        title="Đề xuất Kế hoạch ôn tập AI"
      >
        <form onSubmit={handleGeneratePlan} className="space-y-4">
          <Input
            label="Tên kế hoạch ôn tập"
            placeholder="VD: Lộ trình tăng tốc 10 ngày ôn thi Giải thuật"
            value={formName}
            onChange={(e) => setFormName(e.target.value)}
            disabled={isGeneratingPlan}
          />

          <div className="grid grid-cols-1 sm:grid-cols-2 gap-4">
            <Input
              label="Ngày bắt đầu *"
              type="date"
              value={formStartDate}
              onChange={(e) => setFormStartDate(e.target.value)}
              disabled={isGeneratingPlan}
              required
            />
            <Input
              label="Ngày thi / kết thúc *"
              type="date"
              value={formEndDate}
              onChange={(e) => setFormEndDate(e.target.value)}
              disabled={isGeneratingPlan}
              required
            />
          </div>

          <div className="space-y-1.5">
            <label className="block text-sm font-medium text-[#334155]">
              Mục tiêu ôn tập & Trọng tâm kiến thức
            </label>
            <textarea
              rows={3}
              value={formGoals}
              onChange={(e) => setFormGoals(e.target.value)}
              disabled={isGeneratingPlan}
              placeholder="VD: Ôn kỹ các thuật toán đồ thị, cây cân bằng AVL và luyện các dạng bài tập tự luận thường gặp..."
              className="w-full p-3 rounded-xl border border-[#E5E7EB] bg-[#F8FAFC] focus:bg-white text-xs sm:text-sm text-[#334155] focus:outline-none focus:ring-2 focus:ring-[#7C3AED]"
            />
            <p className="text-[11px] text-[#64748B]">
              AI sẽ phân bổ các chặng học tập dựa trên khoảng thời gian từ {formStartDate} đến{' '}
              {formEndDate} và mục tiêu của bạn.
            </p>
          </div>

          {isGeneratingPlan && (
            <div className="p-3 bg-[#EDE9FE]/60 rounded-xl border border-[#DDD6FE] text-xs space-y-2">
              <div className="flex items-center justify-between text-[#6D28D9] font-bold">
                <span className="flex items-center gap-1.5">
                  <Sparkles className="w-4 h-4 animate-spin text-[#7C3AED]" />
                  Đang phân tích thời khóa biểu & lập lịch thông minh...
                </span>
                <span className="font-mono text-[#7C3AED]">{generationProgress}%</span>
              </div>
              <div className="w-full bg-white/80 h-1.5 rounded-full overflow-hidden border border-[#DDD6FE]/60">
                <div
                  className="bg-[#7C3AED] h-full transition-all duration-300 rounded-full"
                  style={{ width: `${generationProgress}%` }}
                />
              </div>
            </div>
          )}

          <div className="pt-3 border-t border-[#E5E7EB] flex items-center justify-end gap-2.5">
            <Button
              type="button"
              variant="outline"
              size="sm"
              disabled={isGeneratingPlan}
              onClick={() => setIsModalOpen(false)}
              className="cursor-pointer"
            >
              Hủy
            </Button>
            <Button
              type="submit"
              variant="primary"
              size="sm"
              isLoading={isGeneratingPlan || generateMutation.isPending}
              leftIcon={<Sparkles className="w-4 h-4" />}
              className="cursor-pointer font-bold shadow-xs"
            >
              {isGeneratingPlan ? `Đang xử lý (${generationProgress}%)...` : 'Tạo lộ trình AI ngay'}
            </Button>
          </div>
        </form>
      </Modal>
    </div>
  );
};
