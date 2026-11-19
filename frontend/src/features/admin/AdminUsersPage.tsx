import React, { useState } from 'react';
import {
  Search,
  Eye,
  Lock,
  Unlock,
  Crown,
  Users,
  AlertCircle,
  ChevronLeft,
  ChevronRight,
  RotateCcw,
} from 'lucide-react';
import { Card } from '../../components/ui/Card';
import { Button } from '../../components/ui/Button';
import { Badge } from '../../components/ui/Badge';
import { Input } from '../../components/ui/Input';
import { Modal } from '../../components/ui/Modal';
import { Skeleton } from '../../components/ui/Skeleton';
import { useUIStore } from '../../stores/ui';
import type { StudentListItemData } from '../../types/admin';
import {
  useAdminStudents,
  useAdminStudentDetail,
  useUpdateStudentStatus,
  useOverrideStudentPlan,
} from './hooks';

export const AdminUsersPage: React.FC = () => {
  const addToast = useUIStore((state) => state.addToast);

  // Query filters for GET /admin/users
  const [page, setPage] = useState<number>(1);
  const [pageSize, setPageSize] = useState<number>(10);
  const [searchTerm, setSearchTerm] = useState<string>('');
  const [activeFilter, setActiveFilter] = useState<'all' | 'active' | 'locked'>('all');
  const [planFilter, setPlanFilter] = useState<'all' | 'free' | 'pro'>('all');

  // Detail Modal state
  const [detailUserId, setDetailUserId] = useState<string | null>(null);

  // Status Update Modal state ({ is_active, reason })
  const [statusTarget, setStatusTarget] = useState<StudentListItemData | null>(null);
  const [statusReason, setStatusReason] = useState<string>('');

  // Plan Override Modal state ({ plan_code, duration_days, reason })
  const [planTarget, setPlanTarget] = useState<StudentListItemData | null>(null);
  const [overridePlanCode, setOverridePlanCode] = useState<string>('pro');
  const [overrideDurationDays, setOverrideDurationDays] = useState<number>(30);
  const [overrideReason, setOverrideReason] = useState<string>('');

  const queryParams = {
    page,
    page_size: pageSize,
    search: searchTerm.trim() ? searchTerm.trim() : null,
    is_active:
      activeFilter === 'active'
        ? true
        : activeFilter === 'locked'
        ? false
        : null,
    plan_code: planFilter !== 'all' ? planFilter : null,
  };

  const {
    data: studentsResult,
    isLoading,
    isError,
    refetch,
  } = useAdminStudents(queryParams);

  const {
    data: studentDetail,
    isLoading: isDetailLoading,
  } = useAdminStudentDetail(detailUserId);

  const updateStatusMutation = useUpdateStudentStatus();
  const overridePlanMutation = useOverrideStudentPlan();

  const students = studentsResult?.data || [];
  const meta = studentsResult?.meta || {
    page,
    page_size: pageSize,
    total_count: students.length,
    total_pages: 1,
  };

  const openStatusModal = (student: StudentListItemData) => {
    setStatusTarget(student);
    setStatusReason(
      student.is_active
        ? 'Tạm khóa theo yêu cầu kiểm tra quản trị'
        : 'Kích hoạt lại tài khoản học viên'
    );
  };

  const handleConfirmStatusUpdate = (e: React.FormEvent) => {
    e.preventDefault();
    if (!statusTarget || !statusReason.trim()) return;
    const nextActive = !statusTarget.is_active;

    updateStatusMutation.mutate(
      {
        userId: statusTarget.id,
        payload: {
          is_active: nextActive,
          reason: statusReason.trim(),
        },
      },
      {
        onSuccess: () => {
          setStatusTarget(null);
          setStatusReason('');
          addToast({
            title: nextActive ? 'Đã mở khóa tài khoản' : 'Đã khóa tài khoản',
            description: `Tài khoản ${statusTarget.email} đã được cập nhật trạng thái.`,
            variant: nextActive ? 'success' : 'warning',
          });
        },
        onError: () => {
          addToast({
            title: 'Lỗi cập nhật trạng thái',
            description: 'Không thể cập nhật trạng thái tài khoản lúc này.',
            variant: 'error',
          });
        },
      }
    );
  };

  const openPlanModal = (student: StudentListItemData) => {
    setPlanTarget(student);
    setOverridePlanCode(student.current_plan_code === 'pro' ? 'free' : 'pro');
    setOverrideDurationDays(30);
    setOverrideReason('Nâng cấp / điều chỉnh gói dịch vụ bởi Quản trị viên');
  };

  const handleConfirmPlanOverride = (e: React.FormEvent) => {
    e.preventDefault();
    if (!planTarget) return;

    overridePlanMutation.mutate(
      {
        userId: planTarget.id,
        payload: {
          plan_code: overridePlanCode,
          duration_days: overridePlanCode === 'pro' ? Number(overrideDurationDays) || 30 : null,
          reason: overrideReason.trim() || undefined,
        },
      },
      {
        onSuccess: () => {
          setPlanTarget(null);
          addToast({
            title: 'Đã đổi gói dịch vụ thành công',
            description: `Tài khoản ${planTarget.email} đã chuyển sang gói ${overridePlanCode.toUpperCase()}.`,
            variant: 'success',
          });
        },
        onError: () => {
          addToast({
            title: 'Không thể đổi gói dịch vụ',
            description: 'Đã xảy ra lỗi khi cập nhật gói dịch vụ.',
            variant: 'error',
          });
        },
      }
    );
  };

  const handleResetFilters = () => {
    setSearchTerm('');
    setActiveFilter('all');
    setPlanFilter('all');
    setPage(1);
  };

  return (
    <div className="space-y-6">
      {/* Header & Filters */}
      <div className="bg-white p-6 rounded-2xl border border-[#E5E7EB] shadow-2xs space-y-4">
        <div className="flex flex-col sm:flex-row items-start sm:items-center justify-between gap-4">
          <div>
            <div className="flex items-center gap-2.5">
              <h1 className="text-xl sm:text-2xl font-extrabold text-[#334155] tracking-tight">
                Quản lý Người học
              </h1>
              <Badge variant="lavender">{meta.total_count} tài khoản</Badge>
            </div>
            <p className="text-xs sm:text-sm text-[#64748B] mt-1">
              Danh sách tài khoản học viên, xem chi tiết hồ sơ, khóa/mở khóa và đổi gói dịch vụ thủ công.
            </p>
          </div>

          <div className="w-full sm:w-72">
            <Input
              placeholder="Tìm theo tên hoặc email..."
              value={searchTerm}
              onChange={(e) => {
                setSearchTerm(e.target.value);
                setPage(1);
              }}
              leftIcon={<Search className="w-4 h-4" />}
            />
          </div>
        </div>

        {/* Filter Bar: is_active, plan_code, page_size */}
        <div className="flex flex-wrap items-center justify-between gap-3 pt-3 border-t border-[#E5E7EB]">
          <div className="flex flex-wrap items-center gap-2.5">
            <select
              aria-label="Lọc theo trạng thái tài khoản"
              value={activeFilter}
              onChange={(e) => {
                setActiveFilter(e.target.value as 'all' | 'active' | 'locked');
                setPage(1);
              }}
              className="px-3 py-2 rounded-xl border border-[#E5E7EB] bg-[#F8FAFC] text-xs font-medium text-[#334155] focus:outline-none focus:ring-2 focus:ring-[#7C3AED]"
            >
              <option value="all">Tất cả trạng thái</option>
              <option value="active">Đang hoạt động</option>
              <option value="locked">Đã khóa</option>
            </select>

            <select
              aria-label="Lọc theo gói dịch vụ"
              value={planFilter}
              onChange={(e) => {
                setPlanFilter(e.target.value as 'all' | 'free' | 'pro');
                setPage(1);
              }}
              className="px-3 py-2 rounded-xl border border-[#E5E7EB] bg-[#F8FAFC] text-xs font-medium text-[#334155] focus:outline-none focus:ring-2 focus:ring-[#7C3AED]"
            >
              <option value="all">Tất cả gói dịch vụ</option>
              <option value="free">Gói Free</option>
              <option value="pro">Gói Pro</option>
            </select>

            <select
              aria-label="Số dòng mỗi trang"
              value={pageSize}
              onChange={(e) => {
                setPageSize(Number(e.target.value));
                setPage(1);
              }}
              className="px-3 py-2 rounded-xl border border-[#E5E7EB] bg-[#F8FAFC] text-xs font-medium text-[#334155] focus:outline-none focus:ring-2 focus:ring-[#7C3AED]"
            >
              <option value={10}>10 / trang</option>
              <option value={20}>20 / trang</option>
              <option value={50}>50 / trang</option>
            </select>
          </div>

          <span className="text-xs font-mono text-[#64748B]">
            Trang <strong>{meta.page}</strong> / {meta.total_pages} ({meta.total_count} kết quả)
          </span>
        </div>
      </div>

      {/* State 1: Loading */}
      {isLoading && (
        <div className="grid grid-cols-1 md:grid-cols-2 gap-4">
          {[1, 2, 3, 4].map((n) => (
            <Card key={n} className="p-5 space-y-3.5">
              <div className="flex justify-between">
                <Skeleton className="h-5 w-40" />
                <Skeleton className="h-5 w-20" />
              </div>
              <Skeleton className="h-24 w-full rounded-xl" />
              <div className="flex justify-end gap-2">
                <Skeleton className="h-8 w-24 rounded-xl" />
                <Skeleton className="h-8 w-24 rounded-xl" />
              </div>
            </Card>
          ))}
        </div>
      )}

      {/* State 2: Error */}
      {isError && !isLoading && (
        <Card className="p-8 text-center space-y-3 border-red-200 bg-red-50/40">
          <AlertCircle className="w-10 h-10 text-[#EF4444] mx-auto" />
          <h2 className="text-base font-bold text-[#334155]">
            Không thể tải danh sách người học
          </h2>
          <p className="text-xs text-[#64748B]">
            Đã xảy ra lỗi khi truy vấn danh sách tài khoản học viên. Vui lòng thử lại.
          </p>
          <div>
            <Button variant="primary" size="sm" onClick={() => refetch()}>
              Thử tải lại
            </Button>
          </div>
        </Card>
      )}

      {/* State 3: Empty */}
      {!isLoading && !isError && students.length === 0 && (
        <Card className="p-10 text-center space-y-3">
          <Users className="w-10 h-10 text-[#7C3AED] mx-auto" />
          <h2 className="text-base font-bold text-[#334155]">
            Không tìm thấy tài khoản phù hợp
          </h2>
          <p className="text-xs text-[#64748B] max-w-md mx-auto">
            Không có học viên nào khớp với từ khóa hoặc bộ lọc hiện tại.
          </p>
          <div className="pt-1">
            <Button
              variant="outline"
              size="sm"
              leftIcon={<RotateCcw className="w-4 h-4" />}
              onClick={handleResetFilters}
            >
              Đặt lại bộ lọc
            </Button>
          </div>
        </Card>
      )}

      {/* State 4: Student Cards Grid */}
      {!isLoading && !isError && students.length > 0 && (
        <>
          <div className="grid grid-cols-1 md:grid-cols-2 gap-4">
            {students.map((s) => (
              <Card key={s.id} hoverable className="space-y-3.5 flex flex-col justify-between">
                <div className="space-y-3.5">
                  <div className="flex items-start justify-between gap-2">
                    <div>
                      <div className="flex flex-wrap items-center gap-2 mb-1">
                        <h2 className="text-base font-extrabold text-[#334155]">
                          {s.full_name}
                        </h2>
                        <Badge variant={s.roles.includes('admin') ? 'primary' : 'neutral'}>
                          {s.roles.includes('admin') ? 'Quản trị' : 'Học viên'}
                        </Badge>
                      </div>
                      <p className="text-xs font-mono text-[#64748B]">{s.email}</p>
                    </div>

                    <Badge variant={s.is_active ? 'success' : 'danger'}>
                      {s.is_active ? 'Hoạt động' : 'Đã khóa'}
                    </Badge>
                  </div>

                  <div className="bg-[#F8FAFC] p-3.5 rounded-xl border border-[#E5E7EB] text-xs space-y-1.5 text-[#334155]">
                    <div className="flex justify-between">
                      <span className="text-[#64748B]">Gói dịch vụ hiện tại:</span>
                      <span className="font-mono font-bold text-[#7C3AED] uppercase">
                        {s.current_plan_code}
                      </span>
                    </div>
                    <div className="flex justify-between">
                      <span className="text-[#64748B]">Đơn vị / Nền tảng học:</span>
                      <span className="font-semibold">
                        {s.university || 'Chưa cập nhật'}
                      </span>
                    </div>
                    <div className="flex justify-between">
                      <span className="text-[#64748B]">Chuyên ngành:</span>
                      <span className="font-semibold">{s.major || 'Chưa cập nhật'}</span>
                    </div>
                    <div className="flex justify-between">
                      <span className="text-[#64748B]">Đăng nhập gần nhất:</span>
                      <span className="font-mono text-[#64748B]">
                        {s.last_login_at
                          ? new Date(s.last_login_at).toLocaleDateString('vi-VN')
                          : 'Chưa ghi nhận'}
                      </span>
                    </div>
                  </div>
                </div>

                <div className="pt-1 flex flex-wrap items-center justify-end gap-2">
                  <Button
                    variant="outline"
                    size="sm"
                    leftIcon={<Eye className="w-3.5 h-3.5" />}
                    onClick={() => setDetailUserId(s.id)}
                  >
                    Chi tiết
                  </Button>
                  <Button
                    variant="secondary"
                    size="sm"
                    leftIcon={<Crown className="w-3.5 h-3.5 text-[#7C3AED]" />}
                    onClick={() => openPlanModal(s)}
                  >
                    Đổi gói
                  </Button>
                  <Button
                    variant={s.is_active ? 'outline' : 'primary'}
                    size="sm"
                    leftIcon={
                      s.is_active ? (
                        <Lock className="w-3.5 h-3.5 text-[#EF4444]" />
                      ) : (
                        <Unlock className="w-3.5 h-3.5" />
                      )
                    }
                    onClick={() => openStatusModal(s)}
                  >
                    {s.is_active ? 'Khóa tài khoản' : 'Mở khóa'}
                  </Button>
                </div>
              </Card>
            ))}
          </div>

          {/* Pagination using meta (page, page_size, total_count, total_pages) */}
          <div className="bg-white p-4 rounded-xl border border-[#E5E7EB] flex flex-col sm:flex-row items-center justify-between gap-3">
            <span className="text-xs text-[#64748B]">
              Hiển thị trang <strong>{meta.page}</strong> trên tổng số{' '}
              <strong>{meta.total_pages}</strong> trang ({meta.total_count} tài khoản)
            </span>
            <div className="flex items-center gap-2">
              <Button
                variant="outline"
                size="sm"
                disabled={meta.page <= 1}
                leftIcon={<ChevronLeft className="w-4 h-4" />}
                onClick={() => setPage((p) => Math.max(1, p - 1))}
              >
                Trang trước
              </Button>
              <Button
                variant="outline"
                size="sm"
                disabled={meta.page >= meta.total_pages}
                rightIcon={<ChevronRight className="w-4 h-4" />}
                onClick={() => setPage((p) => Math.min(meta.total_pages, p + 1))}
              >
                Trang sau
              </Button>
            </div>
          </div>
        </>
      )}

      {/* Modal 1: Chi tiết người dùng (GET /admin/users/{user_id}) */}
      <Modal
        isOpen={Boolean(detailUserId)}
        onClose={() => setDetailUserId(null)}
        title="Chi tiết tài khoản Người học"
      >
        {isDetailLoading || !studentDetail ? (
          <div className="space-y-3">
            <Skeleton className="h-6 w-1/2" />
            <Skeleton className="h-28 w-full rounded-xl" />
            <Skeleton className="h-24 w-full rounded-xl" />
          </div>
        ) : (
          <div className="space-y-4 text-xs text-[#334155]">
            <div className="flex items-center justify-between pb-3 border-b border-[#E5E7EB]">
              <div>
                <h3 className="text-base font-extrabold text-[#334155]">
                  {studentDetail.full_name}
                </h3>
                <p className="font-mono text-[#64748B]">{studentDetail.email}</p>
              </div>
              <div className="flex items-center gap-1.5">
                <Badge variant={studentDetail.is_active ? 'success' : 'danger'}>
                  {studentDetail.is_active ? 'Hoạt động' : 'Đã khóa'}
                </Badge>
                <Badge variant="primary">
                  {studentDetail.current_plan_code.toUpperCase()}
                </Badge>
              </div>
            </div>

            <div className="bg-[#F8FAFC] p-4 rounded-xl border border-[#E5E7EB] space-y-2">
              <p className="font-bold text-[#6D28D9] uppercase tracking-wider text-[11px]">
                Hồ sơ cá nhân (Profile)
              </p>
              <div className="grid grid-cols-2 gap-2">
                <div>
                  <span className="text-[#64748B] block">Tên hiển thị:</span>
                  <strong>{studentDetail.profile?.display_name || studentDetail.display_name || '—'}</strong>
                </div>
                <div>
                  <span className="text-[#64748B] block">Số điện thoại:</span>
                  <strong>{studentDetail.profile?.phone_number || '—'}</strong>
                </div>
                <div>
                  <span className="text-[#64748B] block">Đơn vị / Nền tảng học:</span>
                  <strong>{studentDetail.profile?.university || '—'}</strong>
                </div>
                <div>
                  <span className="text-[#64748B] block">Lĩnh vực / Cấp độ:</span>
                  <strong>
                    {studentDetail.profile?.major || '—'}{' '}
                    {studentDetail.profile?.academic_year
                      ? `(Cấp độ ${studentDetail.profile.academic_year})`
                      : ''}
                  </strong>
                </div>
              </div>
            </div>

            {studentDetail.subscription && (
              <div className="bg-[#F8FAFC] p-4 rounded-xl border border-[#E5E7EB] space-y-2">
                <p className="font-bold text-[#6D28D9] uppercase tracking-wider text-[11px]">
                  Thuê bao hiện tại (Subscription)
                </p>
                <div className="grid grid-cols-2 gap-2">
                  <div>
                    <span className="text-[#64748B] block">Tên gói:</span>
                    <strong>{studentDetail.subscription.plan_name}</strong>
                  </div>
                  <div>
                    <span className="text-[#64748B] block">Trạng thái:</span>
                    <strong>{studentDetail.subscription.status}</strong>
                  </div>
                  <div>
                    <span className="text-[#64748B] block">Số ngày còn lại:</span>
                    <strong>{studentDetail.subscription.days_remaining ?? 0} ngày</strong>
                  </div>
                  <div>
                    <span className="text-[#64748B] block">Xác thực Email:</span>
                    <strong>{studentDetail.is_email_verified ? 'Đã xác thực' : 'Chưa xác thực'}</strong>
                  </div>
                </div>
              </div>
            )}

            <div className="flex justify-end pt-2">
              <Button variant="outline" size="sm" onClick={() => setDetailUserId(null)}>
                Đóng
              </Button>
            </div>
          </div>
        )}
      </Modal>

      {/* Modal 2: Khóa hoặc Mở khóa tài khoản (PATCH /admin/users/{user_id}/status: { is_active, reason }) */}
      <Modal
        isOpen={Boolean(statusTarget)}
        onClose={() => setStatusTarget(null)}
        title={
          statusTarget?.is_active
            ? 'Khóa tài khoản người học'
            : 'Mở khóa tài khoản người học'
        }
      >
        {statusTarget && (
          <form onSubmit={handleConfirmStatusUpdate} className="space-y-4">
            <p className="text-xs text-[#64748B]">
              Bạn đang thực hiện{' '}
              <strong>{statusTarget.is_active ? 'khóa' : 'mở khóa'}</strong> tài khoản{' '}
              <strong className="text-[#334155]">{statusTarget.email}</strong>.
            </p>

            <Input
              label="Lý do thực hiện *"
              value={statusReason}
              onChange={(e) => setStatusReason(e.target.value)}
              placeholder="Nhập lý do khóa / mở khóa tài khoản..."
              required
            />

            <div className="pt-2 flex justify-end gap-2">
              <Button
                type="button"
                variant="outline"
                size="sm"
                onClick={() => setStatusTarget(null)}
              >
                Hủy
              </Button>
              <Button
                type="submit"
                variant="primary"
                size="sm"
                isLoading={updateStatusMutation.isPending}
              >
                Xác nhận {statusTarget.is_active ? 'khóa' : 'mở khóa'}
              </Button>
            </div>
          </form>
        )}
      </Modal>

      {/* Modal 3: Đổi gói thủ công (PATCH /admin/users/{user_id}/plan: { plan_code, duration_days, reason }) */}
      <Modal
        isOpen={Boolean(planTarget)}
        onClose={() => setPlanTarget(null)}
        title="Đổi gói dịch vụ thủ công"
      >
        {planTarget && (
          <form onSubmit={handleConfirmPlanOverride} className="space-y-4">
            <p className="text-xs text-[#64748B]">
              Cập nhật gói cước cho học viên{' '}
              <strong className="text-[#334155]">{planTarget.full_name}</strong> (
              {planTarget.email}).
            </p>

            <div className="space-y-1.5">
              <label className="block text-sm font-medium text-[#334155]">
                Gói dịch vụ mục tiêu *
              </label>
              <select
                value={overridePlanCode}
                onChange={(e) => setOverridePlanCode(e.target.value)}
                className="w-full px-3.5 py-2.5 rounded-xl border border-[#E5E7EB] bg-white text-xs sm:text-sm text-[#334155] focus:outline-none focus:ring-2 focus:ring-[#7C3AED]"
              >
                <option value="free">Gói Miễn Phí (free)</option>
                <option value="pro">Gói Nâng Cao (pro)</option>
              </select>
            </div>

            {overridePlanCode === 'pro' && (
              <Input
                label="Số ngày hiệu lực (duration_days)"
                type="number"
                min={1}
                max={365}
                value={String(overrideDurationDays)}
                onChange={(e) => setOverrideDurationDays(Number(e.target.value))}
                required
              />
            )}

            <Input
              label="Ghi chú / Lý do"
              value={overrideReason}
              onChange={(e) => setOverrideReason(e.target.value)}
              placeholder="VD: Cấp học bổng trải nghiệm gói Pro 30 ngày"
            />

            <div className="pt-2 flex justify-end gap-2">
              <Button
                type="button"
                variant="outline"
                size="sm"
                onClick={() => setPlanTarget(null)}
              >
                Hủy
              </Button>
              <Button
                type="submit"
                variant="primary"
                size="sm"
                isLoading={overridePlanMutation.isPending}
              >
                Lưu gói dịch vụ
              </Button>
            </div>
          </form>
        )}
      </Modal>
    </div>
  );
};
