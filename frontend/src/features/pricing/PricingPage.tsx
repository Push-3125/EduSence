import React, { useState, useEffect } from 'react';
import { useQueryClient } from '@tanstack/react-query';
import {
  Zap,
  Check,
  History,
  AlertCircle,
  Loader2,
  XCircle,
  CheckCircle2,
} from 'lucide-react';
import { Card } from '../../components/ui/Card';
import { Button } from '../../components/ui/Button';
import { Badge } from '../../components/ui/Badge';
import { Modal } from '../../components/ui/Modal';
import { Skeleton } from '../../components/ui/Skeleton';
import { useUIStore } from '../../stores/ui';
import type { PaymentQRData } from '../../types/payments';
import {
  useCurrentSubscription,
  useSubscriptionHistory,
  useCancelSubscription,
  useCreatePaymentQr,
  usePaymentStatus,
} from './hooks';

export const PricingPage: React.FC = () => {
  const queryClient = useQueryClient();
  const addToast = useUIStore((state) => state.addToast);

  const {
    data: currentSub,
    isLoading: isSubLoading,
    isError: isSubError,
    refetch: refetchSub,
  } = useCurrentSubscription();
  const {
    data: historyList = [],
    isLoading: isHistoryLoading,
  } = useSubscriptionHistory();

  const cancelMutation = useCancelSubscription();
  const createQrMutation = useCreatePaymentQr();

  const [isQrModalOpen, setIsQrModalOpen] = useState(false);
  const [qrData, setQrData] = useState<PaymentQRData | null>(null);

  const { data: paymentStatusData } = usePaymentStatus(
    qrData?.payment_id || null,
    isQrModalOpen && Boolean(qrData?.payment_id)
  );

  const isProActive =
    currentSub?.plan_code === 'pro' && currentSub?.is_active !== false;

  // Khi trạng thái thanh toán hoàn tất hoặc thất bại: dừng polling (xử lý trong hook) và làm mới GET /subscriptions/current
  useEffect(() => {
    if (!paymentStatusData || !isQrModalOpen) return;
    const status = paymentStatusData.status;

    if (status === 'completed' || status === 'paid') {
      addToast({
        title: 'Thanh toán VietQR thành công!',
        description: 'Gói Nâng Cao (Pro) đã được kích hoạt cho tài khoản của bạn.',
        variant: 'success',
      });
      setIsQrModalOpen(false);
      setQrData(null);
      queryClient.invalidateQueries({ queryKey: ['subscriptions', 'current'] });
      queryClient.invalidateQueries({ queryKey: ['subscriptions'] });
      queryClient.invalidateQueries({ queryKey: ['auth', 'me'] });
    } else if (status === 'failed' || status === 'cancelled' || status === 'expired') {
      addToast({
        title: 'Giao dịch không thành công',
        description: 'Thanh toán đã bị hủy hoặc thất bại. Vui lòng tạo lại mã QR.',
        variant: 'error',
      });
    }
  }, [paymentStatusData, isQrModalOpen, addToast, queryClient]);

  const handleOpenUpgradeQr = () => {
    createQrMutation.mutate(
      { plan_code: 'pro' },
      {
        onSuccess: (data) => {
          setQrData(data);
          setIsQrModalOpen(true);
        },
        onError: () => {
          addToast({
            title: 'Không thể khởi tạo mã VietQR',
            description: 'Đã xảy ra lỗi khi tạo mã thanh toán. Vui lòng thử lại.',
            variant: 'error',
          });
        },
      }
    );
  };

  const handleCancelSubscription = () => {
    cancelMutation.mutate(undefined, {
      onSuccess: () => {
        addToast({
          title: 'Đã hủy gói Nâng Cao (Pro)',
          description: 'Tài khoản của bạn đã được chuyển về Gói Miễn Phí (Free).',
          variant: 'info',
        });
      },
      onError: () => {
        addToast({
          title: 'Không thể hủy gói cước',
          description: 'Vui lòng thử lại sau.',
          variant: 'error',
        });
      },
    });
  };

  return (
    <div className="space-y-6 max-w-4xl mx-auto">
      {/* Header */}
      <div className="text-center py-4">
        <Badge variant="lavender" className="mb-2">
          Gói cước EduSense
        </Badge>
        <h1 className="text-2xl sm:text-3xl font-extrabold text-[#334155]">
          Nâng tầm trải nghiệm tự học
        </h1>
        <p className="text-xs sm:text-sm text-[#64748B] max-w-lg mx-auto mt-2">
          Mở khóa toàn bộ sức mạnh của trợ lý AI RAG, phân tích tài liệu chuyên sâu và sinh đề ôn thi chuẩn xác.
        </p>
      </div>

      {/* State 1: Loading */}
      {isSubLoading && (
        <div className="grid grid-cols-1 md:grid-cols-2 gap-6">
          <Card className="p-8 space-y-4">
            <Skeleton className="h-6 w-40" />
            <Skeleton className="h-8 w-32" />
            <Skeleton className="h-24 w-full" />
            <Skeleton className="h-10 w-full rounded-xl" />
          </Card>
          <Card className="p-8 space-y-4">
            <Skeleton className="h-6 w-40" />
            <Skeleton className="h-8 w-32" />
            <Skeleton className="h-24 w-full" />
            <Skeleton className="h-10 w-full rounded-xl" />
          </Card>
        </div>
      )}

      {/* State 2: Error */}
      {isSubError && !isSubLoading && (
        <Card className="p-8 text-center space-y-3 border-red-200 bg-red-50/40">
          <AlertCircle className="w-10 h-10 text-[#EF4444] mx-auto" />
          <h2 className="text-base font-bold text-[#334155]">
            Không thể tải thông tin gói cước
          </h2>
          <p className="text-xs text-[#64748B]">
            Đã xảy ra lỗi khi kiểm tra gói thuê bao hiện tại. Vui lòng thử lại.
          </p>
          <div>
            <Button variant="primary" size="sm" onClick={() => refetchSub()}>
              Thử tải lại
            </Button>
          </div>
        </Card>
      )}

      {/* Current Subscription Summary Banner */}
      {!isSubLoading && !isSubError && currentSub && (
        <Card className="p-5 bg-white border border-[#E5E7EB] flex flex-col sm:flex-row sm:items-center justify-between gap-4">
          <div className="space-y-1">
            <div className="flex items-center gap-2">
              <span className="text-xs font-semibold text-[#64748B]">
                Gói hiện tại:
              </span>
              <Badge variant={isProActive ? 'primary' : 'neutral'}>
                {currentSub.plan_name}
              </Badge>
              <Badge variant={currentSub.is_active ? 'success' : 'warning'}>
                {currentSub.status === 'active' ? 'Đang hoạt động' : currentSub.status}
              </Badge>
            </div>
            <p className="text-xs text-[#64748B]">
              {isProActive
                ? `Còn lại ${currentSub.days_remaining} ngày sử dụng đặc quyền Pro.`
                : 'Bạn đang sử dụng Gói Miễn Phí (Free). Nâng cấp lên Pro bất kỳ lúc nào qua VietQR.'}
            </p>
          </div>

          {isProActive && (
            <Button
              variant="outline"
              size="sm"
              isLoading={cancelMutation.isPending}
              leftIcon={<XCircle className="w-4 h-4 text-[#EF4444]" />}
              onClick={handleCancelSubscription}
              className="text-[#EF4444] border-red-200 hover:bg-red-50"
            >
              Hủy gói Pro
            </Button>
          )}
        </Card>
      )}

      {/* Pricing Cards */}
      {!isSubLoading && !isSubError && (
        <div className="grid grid-cols-1 md:grid-cols-2 gap-6">
          {/* Free Plan */}
          <Card className="flex flex-col justify-between p-8">
            <div>
              <span className="text-xs font-semibold text-[#94A3B8] uppercase tracking-wider block mb-1">
                Học tập cơ bản
              </span>
              <h2 className="text-xl font-bold text-[#334155] mb-2">
                Gói Miễn Phí (Free)
              </h2>
              <div className="text-2xl font-extrabold text-[#334155] mb-6">
                0 <span className="text-sm font-normal text-[#94A3B8]">VNĐ / tháng</span>
              </div>

              <ul className="space-y-3 text-xs sm:text-sm text-[#334155] mb-8">
                <li className="flex items-center gap-2.5">
                  <Check className="w-5 h-5 text-emerald-700 shrink-0" strokeWidth={2.5} />
                  <span>20 lượt hỏi đáp AI mỗi ngày</span>
                </li>
                <li className="flex items-center gap-2.5">
                  <Check className="w-5 h-5 text-emerald-700 shrink-0" strokeWidth={2.5} />
                  <span>Upload tài liệu tối đa 20MB</span>
                </li>
                <li className="flex items-center gap-2.5">
                  <Check className="w-5 h-5 text-emerald-700 shrink-0" strokeWidth={2.5} />
                  <span>Luyện thi và chấm điểm trắc nghiệm</span>
                </li>
              </ul>
            </div>

            <Button variant="outline" className="w-full" disabled>
              {!isProActive ? 'Gói hiện tại của bạn' : 'Gói cơ bản'}
            </Button>
          </Card>

          {/* Pro Plan */}
          <Card className="flex flex-col justify-between p-8 border-2 border-[#7C3AED] relative shadow-md">
            <div className="absolute -top-3 right-6">
              <Badge variant="primary">Khuyên Dùng</Badge>
            </div>

            <div>
              <span className="text-xs font-semibold text-[#7C3AED] uppercase tracking-wider block mb-1">
                Tối đa hóa hiệu suất
              </span>
              <h2 className="text-xl font-bold text-[#334155] mb-2">
                Gói Nâng Cao (Pro)
              </h2>
              <div className="text-2xl font-extrabold text-[#7C3AED] mb-6">
                50.000 <span className="text-sm font-normal text-[#94A3B8]">VNĐ / tháng</span>
              </div>

              <ul className="space-y-3 text-xs sm:text-sm text-[#334155] mb-8">
                <li className="flex items-center gap-2.5">
                  <Check className="w-5 h-5 text-[#6D28D9] shrink-0" strokeWidth={2.5} />
                  <span>
                    <strong>200 lượt</strong> hỏi đáp AI mỗi ngày
                  </span>
                </li>
                <li className="flex items-center gap-2.5">
                  <Check className="w-5 h-5 text-[#6D28D9] shrink-0" strokeWidth={2.5} />
                  <span>Chấm điểm tự luận chuyên sâu bằng AI Rubric</span>
                </li>
                <li className="flex items-center gap-2.5">
                  <Check className="w-5 h-5 text-[#6D28D9] shrink-0" strokeWidth={2.5} />
                  <span>Tạo kế hoạch học tập AI cá nhân hóa</span>
                </li>
                <li className="flex items-center gap-2.5">
                  <Check className="w-5 h-5 text-[#6D28D9] shrink-0" strokeWidth={2.5} />
                  <span>Thanh toán VietQR tự động kích hoạt</span>
                </li>
              </ul>
            </div>

            {isProActive ? (
              <Button
                variant="secondary"
                className="w-full"
                leftIcon={<CheckCircle2 className="w-5 h-5 text-emerald-600" />}
                disabled
              >
                Đang sử dụng Gói Pro ({currentSub?.days_remaining ?? 30} ngày còn lại)
              </Button>
            ) : (
              <Button
                variant="primary"
                className="w-full"
                isLoading={createQrMutation.isPending}
                leftIcon={<Zap className="w-5 h-5" strokeWidth={2.2} />}
                onClick={handleOpenUpgradeQr}
              >
                Nâng cấp ngay với VietQR
              </Button>
            )}
          </Card>
        </div>
      )}

      {/* Subscription History (GET /subscriptions/history) */}
      <Card className="p-6 space-y-4">
        <div className="flex items-center gap-2 pb-3 border-b border-[#E5E7EB]">
          <History className="w-5 h-5 text-[#7C3AED]" />
          <h2 className="text-base font-bold text-[#334155]">Lịch sử gói cước</h2>
        </div>

        {isHistoryLoading ? (
          <div className="space-y-2">
            <Skeleton className="h-10 w-full rounded-xl" />
            <Skeleton className="h-10 w-full rounded-xl" />
          </div>
        ) : historyList.length === 0 ? (
          <p className="text-xs text-[#64748B] text-center py-4">
            Chưa có lịch sử thay đổi gói cước nào.
          </p>
        ) : (
          <div className="overflow-x-auto">
            <table className="w-full text-left border-collapse text-xs">
              <thead>
                <tr className="border-b border-[#E5E7EB] text-[#64748B]">
                  <th className="py-2.5 px-3 font-semibold">Tên gói</th>
                  <th className="py-2.5 px-3 font-semibold">Mã gói</th>
                  <th className="py-2.5 px-3 font-semibold">Ngày bắt đầu</th>
                  <th className="py-2.5 px-3 font-semibold">Ngày kết thúc</th>
                  <th className="py-2.5 px-3 font-semibold">Trạng thái</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-[#E5E7EB]">
                {historyList.map((item) => (
                  <tr key={item.id} className="hover:bg-[#F8FAFC]">
                    <td className="py-3 px-3 font-bold text-[#334155]">
                      {item.plan_name}
                    </td>
                    <td className="py-3 px-3 font-mono uppercase text-[#6D28D9]">
                      {item.plan_code}
                    </td>
                    <td className="py-3 px-3 font-mono text-[#64748B]">
                      {item.starts_at
                        ? new Date(item.starts_at).toLocaleDateString('vi-VN')
                        : '—'}
                    </td>
                    <td className="py-3 px-3 font-mono text-[#64748B]">
                      {item.ends_at
                        ? new Date(item.ends_at).toLocaleDateString('vi-VN')
                        : 'Không giới hạn'}
                    </td>
                    <td className="py-3 px-3">
                      <Badge variant={item.is_active ? 'success' : 'neutral'}>
                        {item.status === 'active' ? 'Hoạt động' : item.status}
                      </Badge>
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
      </Card>

      {/* Payment QR Modal (VietQR only, NO 15-minute countdown) */}
      <Modal
        isOpen={isQrModalOpen}
        onClose={() => setIsQrModalOpen(false)}
        title="Quét mã VietQR để nâng cấp Gói Pro"
      >
        {qrData && (
          <div className="text-center space-y-4">
            <div className="p-4 bg-white rounded-2xl border border-[#E5E7EB] inline-block shadow-2xs">
              <img
                src={qrData.qr_url}
                alt="Mã QR thanh toán VietQR"
                className="w-56 h-56 mx-auto object-contain rounded-xl"
              />
            </div>

            <div className="bg-[#F3F4F6] p-4 rounded-xl text-left text-xs space-y-2.5">
              <div className="flex justify-between">
                <span className="text-[#64748B]">Ngân hàng:</span>
                <span className="font-semibold text-[#334155]">{qrData.bank_name}</span>
              </div>
              <div className="flex justify-between">
                <span className="text-[#64748B]">Số tài khoản:</span>
                <span className="font-mono font-semibold text-[#334155]">
                  {qrData.account_number}
                </span>
              </div>
              <div className="flex justify-between">
                <span className="text-[#64748B]">Số tiền:</span>
                <span className="font-mono font-bold text-[#7C3AED]">
                  {qrData.amount_vnd.toLocaleString('vi-VN')} VNĐ
                </span>
              </div>
              <div className="flex justify-between">
                <span className="text-[#64748B]">Nội dung chuyển khoản:</span>
                <span className="font-mono font-bold text-[#334155]">
                  {qrData.reference_code}
                </span>
              </div>
            </div>

            <div className="flex items-center justify-center gap-2 text-xs font-medium text-[#7C3AED] bg-[#EDE9FE]/60 py-2.5 px-4 rounded-xl">
              <Loader2 className="w-4 h-4 animate-spin" />
              <span>
                Đang kiểm tra trạng thái giao dịch tự động ({paymentStatusData?.status || qrData.status})...
              </span>
            </div>

            <p className="text-[11px] text-[#64748B]">
              Hệ thống sẽ tự động kích hoạt gói Pro ngay sau khi nhận được xác nhận từ cổng SePay.
            </p>
          </div>
        )}
      </Modal>
    </div>
  );
};
