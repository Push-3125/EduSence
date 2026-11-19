import React, { useEffect } from 'react';
import { NavLink } from 'react-router-dom';
import {
  BookOpen,
  Calendar as CalendarIcon,
  ChevronRight,
  Target,
  Sparkles,
  Clock,
  AlertTriangle,
  CheckCircle,
  AlertCircle,
  Zap,
  ArrowRight,
  RotateCw,
} from 'lucide-react';
import { useAuthStore } from '../../stores/auth';
import { useUIStore } from '../../stores/ui';
import { Badge } from '../../components/ui/Badge';
import { Button } from '../../components/ui/Button';
import {
  useDashboardProgress,
  useDashboardCalendar,
  useDashboardSubscription,
} from './hooks';
import { getDeadlineUrgency } from './urgencyUtils';
import { EDUSENSE_3D_ASSETS } from '../../components/ui/EduSenseVisuals';

export const DashboardPage: React.FC = () => {
  const user = useAuthStore((state) => state.user);
  const addToast = useUIStore((state) => state.addToast);

  const {
    data: progress,
    isLoading: isProgressLoading,
    isError: isProgressError,
    error: progressError,
    refetch: refetchProgress,
  } = useDashboardProgress();

  const {
    data: calendarData,
    isLoading: isCalendarLoading,
    isError: isCalendarError,
    refetch: refetchCalendar,
  } = useDashboardCalendar();

  const {
    data: subscription,
  } = useDashboardSubscription();

  // Hiển thị toast khi có lỗi từ API
  useEffect(() => {
    if (isProgressError || isCalendarError) {
      addToast({
        title: 'Không thể tải dữ liệu trang chủ',
        description:
          (progressError as Error)?.message ||
          'Vui lòng kiểm tra kết nối mạng và thử lại.',
        variant: 'error',
      });
    }
  }, [isProgressError, isCalendarError, progressError, addToast]);

  const isLoading = isProgressLoading || isCalendarLoading;

  // Lấy tên hiển thị (ưu tiên Tên hiển thị trên toàn hệ thống)
  const getDisplayName = () => {
    const customDisplayName = user?.display_name?.trim();
    if (customDisplayName) return customDisplayName;
    if (!user?.full_name) return 'Bạn';
    const parts = user.full_name.trim().split(' ');
    return parts[parts.length - 1] || 'Bạn';
  };

  // Trạng thái Loading với Skeleton Bento
  if (isLoading) {
    return (
      <div className="space-y-6 animate-pulse" aria-label="Đang tải dữ liệu...">
        {/* Header Skeleton */}
        <div className="flex flex-col sm:flex-row items-start sm:items-center justify-between gap-4">
          <div className="space-y-2">
            <div className="h-8 w-64 bg-slate-200 rounded-xl" />
            <div className="h-4 w-96 bg-slate-200 rounded-lg" />
          </div>
          <div className="h-10 w-36 bg-slate-200 rounded-xl" />
        </div>

        {/* Hero Banner Skeleton */}
        <div className="h-48 w-full rounded-3xl bg-slate-200" />

        {/* 4 Stat Cards Skeleton */}
        <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-4 gap-4">
          {[1, 2, 3, 4].map((i) => (
            <div key={i} className="h-24 rounded-2xl bg-slate-200" />
          ))}
        </div>

        {/* 2 Column Bento Skeleton */}
        <div className="grid grid-cols-1 lg:grid-cols-12 gap-6">
          <div className="lg:col-span-7 h-80 rounded-2xl bg-slate-200" />
          <div className="lg:col-span-5 h-80 rounded-2xl bg-slate-200" />
        </div>
      </div>
    );
  }

  // Trạng thái Lỗi
  if (isProgressError && !progress) {
    return (
      <div className="bg-white rounded-3xl p-10 border border-[#E5E7EB] text-center space-y-4 max-w-lg mx-auto mt-8 shadow-xs">
        <div className="flex items-center justify-center mx-auto">
          <AlertCircle className="w-10 h-10 text-red-600" strokeWidth={2} />
        </div>
        <div>
          <h2 className="text-lg font-extrabold text-[#334155]">
            Không thể tải dữ liệu tiến độ học tập
          </h2>
          <p className="text-xs text-[#64748B] mt-1">
            Đã có lỗi xảy ra khi truy vấn dữ liệu từ máy chủ. Vui lòng thử lại.
          </p>
        </div>
        <Button
          variant="primary"
          size="sm"
          onClick={() => {
            refetchProgress();
            refetchCalendar();
          }}
          leftIcon={<RotateCw className="w-4 h-4" />}
        >
          Tải lại trang
        </Button>
      </div>
    );
  }

  const totalCourses = progress?.total_courses ?? 0;
  const overallPercent = Math.round(progress?.overall_progress_percent ?? 0);
  const onTrackCount = progress?.on_track_count ?? 0;
  const atRiskCount = progress?.at_risk_count ?? 0;
  const overdueCount = progress?.overdue_count ?? 0;
  const coursesList = progress?.courses ?? [];
  const upcomingUrgentCount =
    typeof progress?.upcoming_urgent_deadlines === 'number'
      ? progress.upcoming_urgent_deadlines
      : 0;
  const calendarEvents = calendarData?.events ?? [];

  // Các sự kiện bài tập hoặc kỳ thi từ calendar
  const urgentEvents = calendarEvents.filter(
    (e) => e.event_type === 'assignment' || e.event_type === 'exam'
  );

  // Lọc sự kiện sắp tới từ calendar
  const upcomingEvents = calendarEvents.slice(0, 3);

  // Trạng thái Rỗng hoàn toàn
  if (totalCourses === 0 && calendarEvents.length === 0) {
    return (
      <div className="bg-white rounded-3xl p-10 border border-[#E5E7EB] text-center space-y-5 max-w-lg mx-auto mt-8 shadow-xs">
        <div className="w-28 h-28 mx-auto rounded-2xl overflow-hidden border border-[#7C3AED]/20 shadow-xs">
          <img
            src={EDUSENSE_3D_ASSETS.hero}
            alt="Không gian tự học EduSense"
            className="w-full h-full object-cover"
          />
        </div>
        <div>
          <h2 className="text-xl font-extrabold text-[#334155]">
            Chào mừng {getDisplayName()} đến với EduSense!
          </h2>
          <p className="text-xs sm:text-sm text-[#64748B] mt-1.5 leading-relaxed">
            Bạn chưa đăng ký khóa học trực tuyến nào. Hãy khởi tạo khóa học đầu tiên để bắt đầu theo dõi tiến độ tự học và nhận hỗ trợ từ trợ lý AI.
          </p>
        </div>
        <div className="pt-2 flex justify-center gap-3">
          <NavLink to="/courses">
            <Button variant="primary" size="sm" rightIcon={<ArrowRight className="w-4 h-4" />}>
              Bắt đầu thêm khóa học
            </Button>
          </NavLink>
        </div>
      </div>
    );
  }

  return (
    <div className="space-y-6">
      {/* Top Header: Greeting & Subscription Info */}
      <div className="flex flex-col sm:flex-row items-start sm:items-center justify-between gap-4">
        <div>
          <div className="flex items-center gap-2.5 flex-wrap">
            <h1 className="text-2xl sm:text-3xl font-extrabold text-[#334155] tracking-tight">
              Góc tự học của {getDisplayName()}
            </h1>
            {subscription && (
              <Badge variant={subscription.plan_code === 'pro' ? 'primary' : 'lavender'}>
                {subscription.plan_code === 'pro' ? 'Gói Pro' : 'Gói Miễn phí'}
                {subscription.plan_code === 'pro' &&
                  typeof subscription.days_remaining === 'number' &&
                  ` • Còn ${subscription.days_remaining} ngày`}
              </Badge>
            )}
          </div>
          <p className="text-xs sm:text-sm text-[#64748B] mt-1 font-medium">
            Không gian tự học thông minh dành cho mọi người muốn học và phát triển kỹ năng.
          </p>
        </div>

        <div className="flex items-center gap-2.5">
          <NavLink to="/chat" className="shrink-0">
            <Button
              variant="primary"
              size="sm"
              leftIcon={<Sparkles className="w-4 h-4" />}
            >
              Hỏi đáp AI ngay
            </Button>
          </NavLink>
        </div>
      </div>

      {/* Hero Bento Banner: Tổng quan từ GET /progress/dashboard + 3D Knowledge Artwork */}
      <div className="relative overflow-hidden rounded-3xl bg-gradient-to-br from-[#6D28D9] via-[#7C3AED] to-[#5B21B6] p-6 sm:p-8 lg:p-9 text-white shadow-md border border-[#6D28D9]/30">
        <svg
          className="absolute -right-8 -bottom-12 w-64 sm:w-80 h-64 sm:h-80 text-white/10 pointer-events-none"
          viewBox="0 0 200 200"
          fill="currentColor"
          aria-hidden="true"
        >
          <path d="M100 0 C100 55 145 100 200 100 C145 100 100 145 100 200 C100 145 55 100 0 100 C55 100 100 55 100 0 Z" />
        </svg>

        <div className="relative z-10 grid grid-cols-1 lg:grid-cols-12 gap-6 items-center">
          <div className="lg:col-span-8 max-w-2xl">
            <div className="inline-flex items-center gap-1.5 px-3 py-1 rounded-full bg-white/15 backdrop-blur-xs border border-white/20 text-white text-[11px] font-bold tracking-wider uppercase mb-3">
              <Target className="w-4 h-4" strokeWidth={2.2} />
              <span>KHÔNG GIAN TỰ HỌC TRỰC TUYẾN</span>
            </div>

            <h2 className="text-xl sm:text-2xl lg:text-3xl font-extrabold text-white mb-2 leading-tight tracking-tight">
              {overallPercent >= 75
                ? 'Xuất sắc! Bạn đang duy trì nhịp độ tự học rất tốt'
                : overallPercent >= 50
                ? 'Bạn đã hoàn thành hơn một nửa chặng đường!'
                : 'Khởi đầu lộ trình tự học trực tuyến với mục tiêu rõ ràng!'}
            </h2>

            <p className="text-xs sm:text-sm text-white/90 mb-5 leading-relaxed max-w-xl">
              Hệ thống đã tổng hợp từ {totalCourses} khóa học trực tuyến đang theo dõi. Có {onTrackCount} khóa học đang đúng tiến độ
              {atRiskCount > 0 ? `, ${atRiskCount} khóa học cần tăng tốc ôn tập` : ''}
              {overdueCount > 0 ? ` và ${overdueCount} việc quá hạn cần xử lý ngay.` : '.'}
            </p>

            <div className="flex flex-wrap items-center gap-3">
              <NavLink
                to="/courses"
                className="hero-cta inline-flex items-center gap-2 px-5 py-2.5 rounded-xl bg-white text-[#5B34E6] font-extrabold text-xs sm:text-sm shadow-sm hover:bg-[#EDE9FE] transition-all cursor-pointer"
              >
                <span>Xem danh sách khóa học</span>
              </NavLink>
              <NavLink
                to="/calendar"
                className="inline-flex items-center gap-2 px-5 py-2.5 rounded-xl bg-white/15 hover:bg-white/25 border border-white/25 text-white font-bold text-xs sm:text-sm transition-all cursor-pointer"
              >
                <span>Xem lịch học trực tuyến</span>
              </NavLink>
            </div>
          </div>

          {/* Right 4 Cols: 3D Knowledge Visual Card */}
          <div className="hidden lg:flex lg:col-span-4 justify-end">
            <div className="relative w-full max-w-[270px] rounded-2xl overflow-hidden border border-white/25 shadow-lg bg-white/10 backdrop-blur-xs p-2">
              <img
                src={EDUSENSE_3D_ASSETS.hero}
                alt="Minh họa 3D không gian tri thức EduSense"
                className="w-full h-36 object-cover rounded-xl"
              />
              <div className="mt-2 px-2 py-1.5 rounded-xl bg-white/15 flex items-center justify-between text-[11px] font-semibold text-white">
                <span className="inline-flex items-center gap-1.5">
                  <Sparkles className="w-3.5 h-3.5 text-[#EDE9FE]" />
                  <span>Hệ sinh thái AI RAG</span>
                </span>
                <span className="font-mono font-bold text-[#EDE9FE]">{totalCourses} môn</span>
              </div>
            </div>
          </div>
        </div>
      </div>

      {/* 4 Stat Overview Cards */}
      <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-4 gap-4 sm:gap-6">
        {/* Card 1: Tổng số khóa học */}
        <NavLink
          to="/courses"
          className="bg-white p-5 rounded-2xl border border-[#E5E7EB] hover:border-[#7C3AED] hover:shadow-md transition-all flex items-center justify-between shadow-2xs group cursor-pointer"
        >
          <div className="flex items-center gap-3.5">
            <BookOpen className="w-7 h-7 text-[#7C3AED] shrink-0" strokeWidth={2.2} />
            <div>
              <p className="text-xs text-[#64748B] font-semibold">Khóa học</p>
              <p className="text-lg font-extrabold text-[#334155] mt-0.5 tabular-nums">
                {totalCourses} khóa học
              </p>
            </div>
          </div>
          <ChevronRight className="w-4.5 h-4.5 text-[#94A3B8] group-hover:text-[#7C3AED] group-hover:translate-x-0.5 transition-all" />
        </NavLink>

        {/* Card 2: Đúng tiến độ */}
        <div className="bg-white p-5 rounded-2xl border border-[#E5E7EB] shadow-2xs flex items-center justify-between">
          <div className="flex items-center gap-3.5">
            <CheckCircle className="w-7 h-7 text-emerald-600 shrink-0" strokeWidth={2.2} />
            <div>
              <p className="text-xs text-[#64748B] font-semibold">Đúng tiến độ</p>
              <p className="text-lg font-extrabold text-[#334155] mt-0.5 tabular-nums">
                {onTrackCount} khóa học
              </p>
            </div>
          </div>
        </div>

        {/* Card 3: Sự kiện thời khóa biểu */}
        <NavLink
          to="/calendar"
          className="bg-white p-5 rounded-2xl border border-[#E5E7EB] hover:border-[#7C3AED] hover:shadow-md transition-all flex items-center justify-between shadow-2xs group cursor-pointer"
        >
          <div className="flex items-center gap-3.5">
            <CalendarIcon className="w-7 h-7 text-sky-600 shrink-0" strokeWidth={2.2} />
            <div>
              <p className="text-xs text-[#64748B] font-semibold">Lịch học</p>
              <p className="text-lg font-extrabold text-[#334155] mt-0.5 tabular-nums">
                {calendarEvents.length} sự kiện
              </p>
            </div>
          </div>
          <ChevronRight className="w-4.5 h-4.5 text-[#94A3B8] group-hover:text-[#7C3AED] group-hover:translate-x-0.5 transition-all" />
        </NavLink>

        {/* Card 4: Gói cước */}
        <NavLink
          to="/pricing"
          className="bg-white p-5 rounded-2xl border border-[#E5E7EB] hover:border-[#7C3AED] hover:shadow-md transition-all flex items-center justify-between shadow-2xs group cursor-pointer"
        >
          <div className="flex items-center gap-3.5">
            <Zap className="w-7 h-7 text-[#7C3AED] shrink-0" strokeWidth={2.2} />
            <div>
              <p className="text-xs text-[#64748B] font-semibold">Gói đăng ký</p>
              <p className="text-base font-extrabold text-[#334155] mt-0.5 capitalize truncate">
                {subscription?.plan_code === 'pro' ? 'EduSense Pro' : 'Gói Miễn phí'}
              </p>
            </div>
          </div>
          <ChevronRight className="w-4.5 h-4.5 text-[#94A3B8] group-hover:text-[#7C3AED] group-hover:translate-x-0.5 transition-all" />
        </NavLink>
      </div>

      {/* 2-Column Asymmetric Bento: Tiến độ từng môn học & Việc khẩn cấp/Sự kiện */}
      <div className="grid grid-cols-1 lg:grid-cols-12 gap-6 pt-1">
        {/* Left Column (7 cols): Tiến độ môn học từ GET /progress/dashboard */}
        <div className="lg:col-span-7 bg-white p-6 rounded-3xl border border-[#E5E7EB] shadow-2xs space-y-5 flex flex-col justify-between">
          <div className="space-y-4">
            <div className="flex items-center justify-between">
              <div>
                <h2 className="text-base font-extrabold text-[#334155]">
                  Tiến độ làm chủ môn học
                </h2>
                <p className="text-xs text-[#64748B]">
                  Biểu đồ tiến độ bám sát mục tiêu học tập từng học phần trong kỳ
                </p>
              </div>
              <NavLink to="/courses" className="text-xs font-bold text-[#7C3AED] hover:underline">
                Tất cả môn học
              </NavLink>
            </div>

            {/* Mini Progress Distribution Bar */}
            {coursesList.length > 0 && (
              <div className="p-4 rounded-2xl bg-gradient-to-r from-[#EDE9FE]/60 via-[#F8FAFC] to-[#EDE9FE]/30 dark:from-surface-container dark:via-surface-container-low dark:to-surface-container border border-[#7C3AED]/15 dark:border-border flex flex-col sm:flex-row sm:items-center justify-between gap-3">
                <div className="flex items-center gap-3">
                  <img
                    src={EDUSENSE_3D_ASSETS.mastery}
                    alt="Minh họa tiến độ"
                    className="w-11 h-11 rounded-xl object-cover border border-[#7C3AED]/20 shrink-0"
                  />
                  <div>
                    <p className="text-xs font-extrabold text-[#334155]">
                      Phân bổ nhịp độ học tập ({coursesList.length} học phần)
                    </p>
                    <p className="text-[11px] text-[#64748B]">
                      {onTrackCount} môn đúng tiến độ • {atRiskCount} môn cần chú ý
                    </p>
                  </div>
                </div>
                <div className="flex items-center gap-2 text-[11px] font-mono font-bold">
                  <span className="px-2.5 py-1 rounded-lg bg-emerald-50 text-emerald-700 border border-emerald-200">
                    Ổn định: {onTrackCount}
                  </span>
                  {overdueCount > 0 && (
                    <span className="px-2.5 py-1 rounded-lg bg-rose-50 text-rose-700 border border-rose-200">
                      Trễ: {overdueCount}
                    </span>
                  )}
                </div>
              </div>
            )}

            <div className="space-y-3">
              {coursesList.length === 0 ? (
                <div className="p-8 text-center text-xs text-[#64748B] bg-[#F8FAFC] rounded-2xl border border-[#E5E7EB]">
                  Chưa có tiến độ ghi nhận cho môn học nào.
                </div>
              ) : (
                coursesList.map((c) => {
                  const percent = Math.round(c.progress_percent ?? 0);
                  return (
                    <NavLink
                      key={c.course_id}
                      to={`/courses/${c.course_id}`}
                      className="block p-4 rounded-2xl border border-[#E5E7EB] hover:border-[#7C3AED]/50 bg-[#F8FAFC]/60 hover:bg-white transition-all group"
                    >
                      <div className="flex items-center justify-between gap-2 mb-2">
                        <div className="flex items-center gap-2 min-w-0">
                          {c.course_code && (
                            <Badge variant="lavender">{c.course_code}</Badge>
                          )}
                          <span className="text-xs sm:text-sm font-bold text-[#334155] group-hover:text-[#7C3AED] transition-colors truncate">
                            {c.course_name}
                          </span>
                        </div>
                        <span className="text-xs font-mono font-extrabold text-[#6D28D9] tabular-nums shrink-0">
                          {percent}% hoàn thành
                        </span>
                      </div>
                      <div className="w-full h-2.5 bg-[#E5E7EB] rounded-full overflow-hidden">
                        <div
                          className="h-full bg-gradient-to-r from-[#6D28D9] to-[#7C3AED] rounded-full transition-all"
                          style={{ width: `${percent}%` }}
                        />
                      </div>
                    </NavLink>
                  );
                })
              )}
            </div>
          </div>
        </div>

        {/* Right Column (5 cols): Việc cần ưu tiên & Sự kiện sắp tới từ GET /progress/dashboard & GET /calendar */}
        <div className="lg:col-span-5 space-y-6">
          {/* Box 1: Việc cần ưu tiên & Deadlines khẩn cấp */}
          <div className="bg-white p-6 rounded-3xl border border-[#E5E7EB] shadow-2xs space-y-4">
            <div className="flex items-center justify-between">
              <div>
                <h2 className="text-base font-extrabold text-[#334155]">
                  Việc khẩn cấp & Hạn nộp
                </h2>
                <p className="text-xs text-[#64748B]">Hạn bài tập và việc cần ưu tiên</p>
              </div>
              <div className="flex items-center gap-1.5">
                {upcomingUrgentCount > 0 && (
                  <Badge variant="danger">{upcomingUrgentCount} khẩn cấp</Badge>
                )}
                {overdueCount > 0 && (
                  <Badge variant="warning">{overdueCount} quá hạn</Badge>
                )}
              </div>
            </div>

            <div className="space-y-2.5">
              {urgentEvents.length === 0 ? (
                <div className="p-5 text-center text-xs text-[#64748B] bg-[#F8FAFC] rounded-xl border border-[#E5E7EB]">
                  Không có việc học tập nào cần xử lý khẩn cấp hôm nay.
                </div>
              ) : (
                urgentEvents.map((ev) => {
                  const urgency = getDeadlineUrgency(ev.start_time, ev.status);
                  return (
                    <NavLink
                      key={ev.id}
                      to={ev.event_type === 'exam' ? '/exams' : '/assignments'}
                      title={urgency.label}
                      className="flex items-center gap-3.5 p-3.5 rounded-xl border border-[#E5E7EB] hover:border-[#7C3AED]/50 bg-[#F8FAFC]/40 hover:bg-white transition-all group"
                    >
                      <Clock
                        className={`w-5 h-5 shrink-0 ${urgency.iconColorClass}`}
                        strokeWidth={2.4}
                        aria-label={urgency.label}
                      />
                      <div className="min-w-0 flex-1">
                        <div className="flex items-center gap-1.5 mb-0.5">
                          <span className="text-[11px] font-mono font-semibold text-[#64748B] tabular-nums">
                            {ev.start_time ? new Date(ev.start_time).toLocaleDateString('vi-VN') : 'Sắp tới'}
                          </span>
                          {ev.course_name && (
                            <span className="text-[11px] text-[#94A3B8] truncate">• {ev.course_name}</span>
                          )}
                        </div>
                        <p className="text-xs font-bold text-[#334155] group-hover:text-[#7C3AED] transition-colors truncate">
                          {ev.title}
                        </p>
                      </div>
                    </NavLink>
                  );
                })
              )}
            </div>
          </div>

          {/* Box 2: Lịch sự kiện sắp tới từ GET /calendar */}
          <div className="bg-white p-6 rounded-2xl border border-[#E5E7EB] shadow-2xs space-y-4">
            <div className="flex items-center justify-between">
              <div>
                <h2 className="text-base font-extrabold text-[#334155]">
                  Lịch học & Sự kiện tới
                </h2>
                <p className="text-xs text-[#64748B]">Theo thời khóa biểu học kỳ</p>
              </div>
              <NavLink to="/calendar" className="text-xs font-bold text-[#7C3AED] hover:underline">
                Xem lịch đầy đủ
              </NavLink>
            </div>

            <div className="space-y-2.5">
              {upcomingEvents.length === 0 ? (
                <div className="p-5 text-center text-xs text-[#64748B] bg-[#F8FAFC] rounded-xl border border-[#E5E7EB]">
                  Chưa có sự kiện nào được xếp trong lịch.
                </div>
              ) : (
                upcomingEvents.map((ev) => (
                  <NavLink
                    key={ev.id}
                    to="/calendar"
                    className="flex items-start justify-between gap-3 p-3 rounded-xl border border-[#E5E7EB] hover:border-[#7C3AED]/40 hover:bg-[#F8FAFC] transition-all group"
                  >
                    <div className="min-w-0 flex-1">
                      <div className="flex items-center gap-1.5 mb-0.5">
                        <span
                          className="w-2 h-2 rounded-full shrink-0"
                          style={{ backgroundColor: ev.color || '#7C3AED' }}
                        />
                        <span className="text-[11px] font-mono font-medium text-[#64748B]">
                          {new Date(ev.start_time).toLocaleDateString('vi-VN', {
                            weekday: 'short',
                            day: '2-digit',
                            month: '2-digit',
                          })}
                        </span>
                        {ev.course_code && (
                          <span className="text-[10px] font-mono font-bold text-[#7C3AED]">
                            {ev.course_code}
                          </span>
                        )}
                      </div>
                      <p className="text-xs font-bold text-[#334155] group-hover:text-[#7C3AED] transition-colors truncate">
                        {ev.title}
                      </p>
                    </div>
                    <Badge
                      variant={ev.event_type === 'exam' ? 'danger' : 'lavender'}
                      className="shrink-0 whitespace-nowrap"
                    >
                      {ev.event_type === 'class_session'
                        ? 'Lớp'
                        : ev.event_type === 'exam'
                        ? 'Thi'
                        : ev.event_type === 'study_plan_item'
                        ? 'Chặng ôn'
                        : 'Bài tập'}
                    </Badge>
                  </NavLink>
                ))
              )}
            </div>
          </div>
        </div>
      </div>
    </div>
  );
};
