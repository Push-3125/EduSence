import React, { useState } from 'react';
import { useNavigate } from 'react-router-dom';
import {
  Bell,
  CheckCheck,
  Trash2,
  Check,
  ExternalLink,
  AlertCircle,
  BellOff,
} from 'lucide-react';
import { Card } from '../../components/ui/Card';
import { Button } from '../../components/ui/Button';
import { Badge } from '../../components/ui/Badge';
import { Tabs } from '../../components/ui/Tabs';
import { Skeleton } from '../../components/ui/Skeleton';
import { useUIStore } from '../../stores/ui';
import type { NotificationData } from '../../types/notifications';
import {
  useNotifications,
  useMarkNotificationRead,
  useMarkAllNotificationsRead,
  useDeleteNotification,
} from './hooks';
import { resolveNotificationTargetUrl } from './notificationUtils';

export const NotificationsPage: React.FC = () => {
  const navigate = useNavigate();
  const addToast = useUIStore((state) => state.addToast);

  const [readFilter, setReadFilter] = useState<'all' | 'unread' | 'read'>('all');
  const [categoryFilter, setCategoryFilter] = useState<string>('all');

  const queryParams = {
    is_read:
      readFilter === 'unread' ? false : readFilter === 'read' ? true : undefined,
    category: categoryFilter !== 'all' ? categoryFilter : undefined,
    skip: 0,
    limit: 50,
  };

  const { data: notifData, isLoading, isError, refetch } = useNotifications(queryParams);
  const { data: allNotifData } = useNotifications({ skip: 0, limit: 100 });

  const markReadMutation = useMarkNotificationRead();
  const markAllReadMutation = useMarkAllNotificationsRead();
  const deleteMutation = useDeleteNotification();

  const notifications = notifData?.items || [];
  const allNotifications = allNotifData?.items || notifications;

  const handleMarkAllRead = () => {
    markAllReadMutation.mutate(undefined, {
      onSuccess: () => {
        addToast({
          title: 'Đã đọc tất cả thông báo',
          description: 'Mọi thông báo chưa đọc đã được đánh dấu hoàn tất.',
          variant: 'success',
        });
      },
      onError: () => {
        addToast({
          title: 'Không thể cập nhật thông báo',
          description: 'Đã xảy ra lỗi khi đánh dấu tất cả đã đọc.',
          variant: 'error',
        });
      },
    });
  };

  const handleMarkSingleRead = (n: NotificationData, e?: React.MouseEvent) => {
    if (e) e.stopPropagation();
    if (n.is_read) return;
    markReadMutation.mutate(n.id, {
      onSuccess: () => {
        addToast({
          title: 'Đã đánh dấu đã đọc',
          description: `"${n.title}" đã được đánh dấu đã đọc.`,
          variant: 'info',
        });
      },
    });
  };

  const handleClickNotification = (n: NotificationData) => {
    if (!n.is_read) {
      markReadMutation.mutate(n.id);
    }
    const targetUrl = resolveNotificationTargetUrl(n);
    navigate(targetUrl);
  };

  const handleDelete = (n: NotificationData, e: React.MouseEvent) => {
    e.stopPropagation();
    deleteMutation.mutate(n.id, {
      onSuccess: () => {
        addToast({
          title: 'Đã xóa thông báo',
          description: `Đã xóa thông báo "${n.title}".`,
          variant: 'info',
        });
      },
      onError: () => {
        addToast({
          title: 'Không thể xóa thông báo',
          description: 'Đã xảy ra lỗi khi xóa thông báo.',
          variant: 'error',
        });
      },
    });
  };

  const getCategoryLabel = (cat?: string | null) => {
    if (cat === 'assignments' || cat === 'deadline') return 'Bài tập';
    if (cat === 'exam') return 'Kiểm tra';
    if (cat === 'practice') return 'Luyện đề';
    if (cat === 'study_plan') return 'Lộ trình';
    if (cat === 'academic') return 'Học tập';
    if (cat === 'system') return 'Hệ thống';
    return cat || 'Chung';
  };

  return (
    <div className="space-y-6 max-w-4xl mx-auto">
      {/* Header */}
      <div className="flex flex-col sm:flex-row items-start sm:items-center justify-between gap-4 bg-white p-6 rounded-2xl border border-[#E5E7EB] shadow-2xs">
        <div>
          <h1 className="text-xl sm:text-2xl font-extrabold text-[#334155]">Thông báo</h1>
          <p className="text-xs sm:text-sm text-[#64748B] mt-0.5">
            Nhấn vào thông báo bất kỳ để chuyển thẳng đến nội dung bài tập, lịch kiểm tra hoặc khóa học tương ứng.
          </p>
        </div>

        <Button
          variant="outline"
          size="sm"
          onClick={handleMarkAllRead}
          isLoading={markAllReadMutation.isPending}
          disabled={allNotifications.every((n) => n.is_read)}
          leftIcon={<CheckCheck className="w-4.5 h-4.5 text-emerald-600" />}
        >
          Đánh dấu tất cả đã đọc
        </Button>
      </div>

      {/* Filters: is_read & category */}
      <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-3">
        <Tabs
          activeId={readFilter}
          onChange={(id) => setReadFilter(id as 'all' | 'unread' | 'read')}
          items={[
            { id: 'all', label: 'Tất cả', badgeCount: allNotifications.length },
            {
              id: 'unread',
              label: 'Chưa đọc',
              badgeCount: allNotifications.filter((n) => !n.is_read).length,
            },
            {
              id: 'read',
              label: 'Đã đọc',
              badgeCount: allNotifications.filter((n) => n.is_read).length,
            },
          ]}
        />

        <select
          aria-label="Lọc theo danh mục thông báo"
          value={categoryFilter}
          onChange={(e) => setCategoryFilter(e.target.value)}
          className="px-3.5 py-2 rounded-xl border border-[#E5E7EB] bg-white text-xs font-medium text-[#334155] focus:outline-none focus:ring-2 focus:ring-[#7C3AED]"
        >
          <option value="all">Tất cả danh mục</option>
          <option value="assignments">Bài tập & Hạn nộp</option>
          <option value="academic">Kết quả học tập</option>
          <option value="system">Hệ thống</option>
        </select>
      </div>

      {/* State 1: Loading */}
      {isLoading && (
        <div className="space-y-3">
          {[1, 2, 3].map((n) => (
            <Card key={n} className="p-5 flex items-start justify-between gap-4">
              <div className="space-y-2 flex-1">
                <Skeleton className="h-4 w-32" />
                <Skeleton className="h-5 w-2/3" />
                <Skeleton className="h-4 w-full" />
              </div>
              <Skeleton className="h-8 w-8 rounded-lg" />
            </Card>
          ))}
        </div>
      )}

      {/* State 2: Error */}
      {isError && !isLoading && (
        <Card className="p-8 text-center space-y-3 border-red-200 bg-red-50/40">
          <AlertCircle className="w-10 h-10 text-[#EF4444] mx-auto" />
          <h2 className="text-base font-bold text-[#334155]">Không thể tải thông báo</h2>
          <p className="text-xs text-[#64748B]">
            Đã xảy ra lỗi khi tải danh sách thông báo. Vui lòng thử lại.
          </p>
          <div>
            <Button variant="primary" size="sm" onClick={() => refetch()}>
              Thử tải lại
            </Button>
          </div>
        </Card>
      )}

      {/* State 3: Empty */}
      {!isLoading && !isError && notifications.length === 0 && (
        <Card className="p-10 text-center space-y-3">
          <BellOff className="w-10 h-10 text-[#7C3AED] mx-auto" strokeWidth={2} />
          <h2 className="text-base font-bold text-[#334155]">Không có thông báo nào</h2>
          <p className="text-xs text-[#64748B] max-w-md mx-auto">
            Bạn đã xem hết các thông báo trong bộ lọc hiện tại.
          </p>
          {readFilter !== 'all' || categoryFilter !== 'all' ? (
            <div className="pt-1">
              <Button
                variant="outline"
                size="sm"
                onClick={() => {
                  setReadFilter('all');
                  setCategoryFilter('all');
                }}
              >
                Xem tất cả thông báo
              </Button>
            </div>
          ) : null}
        </Card>
      )}

      {/* State 4: Data List */}
      {!isLoading && !isError && notifications.length > 0 && (
        <div className="space-y-3">
          {notifications.map((n) => {
            const targetUrl = resolveNotificationTargetUrl(n);
            return (
              <Card
                key={n.id}
                hoverable
                onClick={() => handleClickNotification(n)}
                className={`flex items-start justify-between gap-4 transition-all cursor-pointer ${
                  !n.is_read ? 'border-l-4 border-l-[#7C3AED] bg-white' : 'bg-white/80'
                }`}
              >
                <div className="flex items-start gap-3.5 min-w-0 flex-1">
                  <Bell
                    className={`w-6 h-6 shrink-0 mt-1 ${
                      !n.is_read ? 'text-[#7C3AED]' : 'text-[#64748B]'
                    }`}
                    strokeWidth={2.2}
                  />

                  <div className="min-w-0 flex-1">
                    <div className="flex flex-wrap items-center gap-2 mb-1">
                      <Badge variant={n.is_read ? 'neutral' : 'lavender'}>
                        {n.is_read ? 'Đã đọc' : 'Mới'}
                      </Badge>
                      <Badge variant="neutral">{getCategoryLabel(n.category)}</Badge>
                      <span className="text-xs font-mono text-[#94A3B8]">
                        {new Date(n.created_at).toLocaleDateString('vi-VN')}
                      </span>
                    </div>

                    <h2 className="text-sm sm:text-base font-bold text-[#334155] flex items-center gap-1.5 group-hover:text-[#7C3AED]">
                      <span>{n.title}</span>
                      {targetUrl && (
                        <ExternalLink className="w-4 h-4 text-[#7C3AED] shrink-0" />
                      )}
                    </h2>
                    <p className="text-xs text-[#64748B] mt-1 leading-relaxed">{n.content}</p>
                  </div>
                </div>

              <div className="flex items-center gap-1.5 shrink-0">
                {!n.is_read && (
                  <button
                    type="button"
                    aria-label={`Đánh dấu đã đọc ${n.title}`}
                    title="Đánh dấu đã đọc"
                    onClick={(e) => handleMarkSingleRead(n, e)}
                    className="text-[#7C3AED] hover:bg-[#EDE9FE] p-2 rounded-lg transition-colors cursor-pointer"
                  >
                    <Check className="w-4 h-4" />
                  </button>
                )}

                <button
                  type="button"
                  aria-label={`Xóa thông báo ${n.title}`}
                  title="Xóa thông báo"
                  onClick={(e) => handleDelete(n, e)}
                  className="text-[#94A3B8] hover:text-[#EF4444] p-2 rounded-lg hover:bg-red-50 transition-colors cursor-pointer"
                >
                  <Trash2 className="w-4.5 h-4.5" />
                </button>
              </div>
            </Card>
          );
          })}
        </div>
      )}
    </div>
  );
};
