import React, { useState, useEffect } from 'react';
import { Link, useSearchParams } from 'react-router-dom';
import {
  Shield,
  Palette,
  Lock,
  KeyRound,
  Smartphone,
  Mail,
  Sun,
  Moon,
  Monitor,
  Check,
  Save,
  LayoutGrid,
  Type,
  Bell,
  Clock,
  Sparkles,
  Calendar,
  ArrowRight,
  RotateCcw,
} from 'lucide-react';
import { Card } from '../../components/ui/Card';
import { Input } from '../../components/ui/Input';
import { Button } from '../../components/ui/Button';
import { Badge } from '../../components/ui/Badge';
import { useUIStore } from '../../stores/ui';
import {
  type AppearanceSettings,
  DEFAULT_APPEARANCE,
  applyAppearance,
  loadAppearance,
  saveAppearance,
} from '../../lib/appearance';
import { useChangePassword } from './hooks';

type SettingsSection = 'security' | 'notifications' | 'appearance';

interface NotificationPreferences {
  studyReminderEnabled: boolean;
  reminderLeadMinutes: 15 | 30 | 60 | 1440;
  assignmentDeadlineAlert: boolean;
  aiCompletionAlert: boolean;
  weeklyDigestEmail: boolean;
  quietHoursEnabled: boolean;
}

const DEFAULT_NOTIFICATION_PREFS: NotificationPreferences = {
  studyReminderEnabled: true,
  reminderLeadMinutes: 30,
  assignmentDeadlineAlert: true,
  aiCompletionAlert: true,
  weeklyDigestEmail: false,
  quietHoursEnabled: false,
};

export const SettingsPage: React.FC = () => {
  const [searchParams, setSearchParams] = useSearchParams();
  const initialTab = (searchParams.get('tab') as SettingsSection) || 'security';
  const [activeSection, setActiveSection] = useState<SettingsSection>(
    ['security', 'notifications', 'appearance'].includes(initialTab) ? initialTab : 'security'
  );
  const [isSaving, setIsSaving] = useState(false);
  const addToast = useUIStore((state) => state.addToast);

  const changePasswordMutation = useChangePassword();

  useEffect(() => {
    const tabParam = searchParams.get('tab') as SettingsSection;
    if (tabParam && ['security', 'notifications', 'appearance'].includes(tabParam)) {
      setActiveSection(tabParam);
    }
  }, [searchParams]);

  const handleSectionChange = (section: SettingsSection) => {
    setActiveSection(section);
    setSearchParams({ tab: section });
  };

  // State cho Bảo mật & mật khẩu
  const [passwords, setPasswords] = useState({
    currentPassword: '',
    newPassword: '',
    confirmPassword: '',
  });
  const [twoFactorEnabled, setTwoFactorEnabled] = useState(() => {
    try {
      const saved = localStorage.getItem('edusense_security_prefs');
      return saved ? Boolean(JSON.parse(saved).twoFactorEnabled) : false;
    } catch {
      return false;
    }
  });
  const [loginAlerts, setLoginAlerts] = useState(() => {
    try {
      const saved = localStorage.getItem('edusense_security_prefs');
      return saved ? Boolean(JSON.parse(saved).loginAlerts ?? true) : true;
    } catch {
      return true;
    }
  });

  // State cho Cài đặt thông báo (Lưu cục bộ LocalStorage)
  const [notificationPrefs, setNotificationPrefs] = useState<NotificationPreferences>(() => {
    try {
      const saved = localStorage.getItem('edusense_notification_settings');
      if (saved) {
        return { ...DEFAULT_NOTIFICATION_PREFS, ...JSON.parse(saved) };
      }
    } catch {
      // ignore
    }
    return DEFAULT_NOTIFICATION_PREFS;
  });

  // State cho Cài đặt giao diện (Lưu cục bộ LocalStorage & áp dụng trực tiếp)
  const [appearance, setAppearance] = useState<AppearanceSettings>(() => loadAppearance());

  const persistSecurityPrefs = (nextTwoFactor: boolean, nextLoginAlerts: boolean) => {
    try {
      localStorage.setItem(
        'edusense_security_prefs',
        JSON.stringify({ twoFactorEnabled: nextTwoFactor, loginAlerts: nextLoginAlerts })
      );
    } catch {
      // ignore
    }
  };

  const handleSaveSecurity = async (e: React.FormEvent) => {
    e.preventDefault();
    const wantsPasswordChange =
      Boolean(passwords.currentPassword) ||
      Boolean(passwords.newPassword) ||
      Boolean(passwords.confirmPassword);

    if (wantsPasswordChange) {
      if (!passwords.currentPassword) {
        addToast({
          title: 'Thiếu mật khẩu hiện tại',
          description: 'Vui lòng nhập mật khẩu hiện tại để xác nhận đổi mật khẩu.',
          variant: 'warning',
        });
        return;
      }
      if (passwords.newPassword.length < 8) {
        addToast({
          title: 'Mật khẩu mới quá ngắn',
          description: 'Mật khẩu mới phải có tối thiểu 8 ký tự.',
          variant: 'error',
        });
        return;
      }
      if (passwords.newPassword !== passwords.confirmPassword) {
        addToast({
          title: 'Mật khẩu xác nhận không khớp',
          description: 'Vui lòng kiểm tra lại mật khẩu mới và mật khẩu xác nhận.',
          variant: 'error',
        });
        return;
      }
    }

    persistSecurityPrefs(twoFactorEnabled, loginAlerts);

    if (wantsPasswordChange) {
      setIsSaving(true);
      try {
        await changePasswordMutation.mutateAsync({
          current_password: passwords.currentPassword,
          new_password: passwords.newPassword,
        });
        setPasswords({ currentPassword: '', newPassword: '', confirmPassword: '' });
        addToast({
          title: 'Đổi mật khẩu thành công',
          description: 'Mật khẩu đăng nhập mới của bạn đã có hiệu lực ngay lập tức.',
          variant: 'success',
        });
      } catch (err) {
        addToast({
          title: 'Không thể đổi mật khẩu',
          description:
            err instanceof Error && err.message
              ? err.message
              : 'Mật khẩu hiện tại không đúng hoặc mật khẩu mới chưa đạt yêu cầu.',
          variant: 'error',
        });
      } finally {
        setIsSaving(false);
      }
      return;
    }

    addToast({
      title: 'Đã lưu cài đặt bảo mật',
      description: 'Cấu hình bảo vệ tài khoản của bạn đã được cập nhật.',
      variant: 'success',
    });
  };

  const handleSaveNotifications = () => {
    try {
      localStorage.setItem('edusense_notification_settings', JSON.stringify(notificationPrefs));
    } catch {
      // ignore
    }
    addToast({
      title: 'Đã lưu cài đặt thông báo',
      description: 'Tùy chọn nhắc học, cảnh báo hạn nộp và thông báo hệ thống đã được cập nhật.',
      variant: 'success',
    });
  };

  const handleResetNotifications = () => {
    setNotificationPrefs(DEFAULT_NOTIFICATION_PREFS);
    try {
      localStorage.setItem(
        'edusense_notification_settings',
        JSON.stringify(DEFAULT_NOTIFICATION_PREFS)
      );
    } catch {
      // ignore
    }
    addToast({
      title: 'Đã khôi phục mặc định',
      description: 'Cài đặt thông báo đã được đưa về cấu hình mặc định.',
      variant: 'info',
    });
  };

  const updateAppearanceLive = (next: AppearanceSettings) => {
    setAppearance(next);
    applyAppearance(next);
  };

  const handleSaveAppearance = () => {
    saveAppearance(appearance);
    addToast({
      title: 'Đã lưu cài đặt giao diện',
      description: 'Chủ đề màu sắc, cỡ chữ và mật độ hiển thị đã được áp dụng cho toàn hệ thống.',
      variant: 'success',
    });
  };

  const handleResetAppearance = () => {
    setAppearance(DEFAULT_APPEARANCE);
    saveAppearance(DEFAULT_APPEARANCE);
    addToast({
      title: 'Đã khôi phục giao diện mặc định',
      description: 'Giao diện đã trở về chế độ Sáng, cỡ chữ 14px và mật độ Tiêu chuẩn.',
      variant: 'info',
    });
  };

  const menuItems: {
    id: SettingsSection;
    label: string;
    description: string;
    icon: React.ReactNode;
  }[] = [
    {
      id: 'security',
      label: 'Bảo mật & mật khẩu',
      description: 'Đổi mật khẩu, xác thực 2 bước & phiên đăng nhập',
      icon: <Shield className="w-5 h-5" />,
    },
    {
      id: 'notifications',
      label: 'Cài đặt thông báo',
      description: 'Nhắc nhở lịch học, hạn bài tập & thông báo AI',
      icon: <Bell className="w-5 h-5" />,
    },
    {
      id: 'appearance',
      label: 'Cài đặt giao diện',
      description: 'Chủ đề màu sắc, cỡ chữ & bố cục hiển thị',
      icon: <Palette className="w-5 h-5" />,
    },
  ];

  return (
    <div className="space-y-6">
      {/* Page Header */}
      <div className="bg-white p-6 rounded-2xl border border-[#E5E7EB] shadow-xs flex flex-col sm:flex-row sm:items-center justify-between gap-4">
        <div>
          <h1 className="text-xl sm:text-2xl font-extrabold text-[#334155] tracking-tight">
            Cài đặt hệ thống
          </h1>
          <p className="text-xs sm:text-sm text-[#64748B] mt-1">
            Quản lý bảo mật tài khoản, tùy chỉnh thông báo nhắc học và giao diện cá nhân hóa.
          </p>
        </div>
        <Badge variant="lavender">Tài khoản Học viên</Badge>
      </div>

      {/* Main Content Layout: Left Sidebar Navigation + Right Panel */}
      <div className="grid grid-cols-1 lg:grid-cols-12 gap-6 items-start">
        {/* Left Navigation Menu (3 mục cài đặt) */}
        <div className="lg:col-span-4 bg-white p-3 rounded-2xl border border-[#E5E7EB] shadow-xs space-y-1.5">
          {menuItems.map((item) => {
            const isActive = activeSection === item.id;
            return (
              <button
                key={item.id}
                type="button"
                onClick={() => handleSectionChange(item.id)}
                className={`w-full flex items-start gap-3.5 p-3.5 rounded-xl text-left transition-all cursor-pointer ${
                  isActive
                    ? 'bg-[#EDE9FE] text-[#7C3AED] shadow-2xs'
                    : 'text-[#334155] hover:bg-[#F3F4F6]'
                }`}
              >
                <div
                  className={`mt-0.5 shrink-0 ${
                    isActive ? 'text-[#7C3AED]' : 'text-[#64748B]'
                  }`}
                >
                  {item.icon}
                </div>
                <div className="min-w-0 flex-1">
                  <p
                    className={`text-sm font-bold ${
                      isActive ? 'text-[#6D28D9]' : 'text-[#334155]'
                    }`}
                  >
                    {item.label}
                  </p>
                  <p className="text-xs text-[#64748B] mt-0.5 line-clamp-1">
                    {item.description}
                  </p>
                </div>
              </button>
            );
          })}
        </div>

        {/* Right Detail Panel */}
        <div className="lg:col-span-8">
          {/* 1. BẢO MẬT & MẬT KHẨU */}
          {activeSection === 'security' && (
            <Card className="space-y-6">
              <div className="flex items-center gap-3 pb-4 border-b border-[#E5E7EB]">
                <Shield className="w-6 h-6 text-[#7C3AED]" />
                <div>
                  <h2 className="text-base sm:text-lg font-bold text-[#334155]">
                    Bảo mật & mật khẩu
                  </h2>
                  <p className="text-xs text-[#64748B]">
                    Cập nhật mật khẩu định kỳ và bật bảo vệ nâng cao cho tài khoản của bạn.
                  </p>
                </div>
              </div>

              <form onSubmit={handleSaveSecurity} className="space-y-5">
                <div className="space-y-4">
                  <h3 className="text-xs font-bold uppercase tracking-wider text-[#64748B] flex items-center gap-1.5">
                    <KeyRound className="w-3.5 h-3.5 text-[#7C3AED]" />
                    <span>Đổi mật khẩu đăng nhập</span>
                  </h3>

                  <Input
                    label="Mật khẩu hiện tại"
                    type="password"
                    placeholder="Nhập mật khẩu hiện tại..."
                    value={passwords.currentPassword}
                    onChange={(e) =>
                      setPasswords({ ...passwords, currentPassword: e.target.value })
                    }
                  />

                  <div className="grid grid-cols-1 sm:grid-cols-2 gap-4">
                    <Input
                      label="Mật khẩu mới"
                      type="password"
                      placeholder="Ít nhất 8 ký tự..."
                      value={passwords.newPassword}
                      onChange={(e) =>
                        setPasswords({ ...passwords, newPassword: e.target.value })
                      }
                    />
                    <Input
                      label="Xác nhận mật khẩu mới"
                      type="password"
                      placeholder="Nhập lại mật khẩu mới..."
                      value={passwords.confirmPassword}
                      onChange={(e) =>
                        setPasswords({ ...passwords, confirmPassword: e.target.value })
                      }
                    />
                  </div>
                </div>

                {/* Tùy chọn bảo mật nâng cao */}
                <div className="pt-4 border-t border-[#E5E7EB] space-y-3">
                  <h3 className="text-xs font-bold uppercase tracking-wider text-[#64748B] flex items-center gap-1.5">
                    <Lock className="w-3.5 h-3.5 text-[#7C3AED]" />
                    <span>Bảo vệ tài khoản nâng cao</span>
                  </h3>

                  <div className="flex items-center justify-between p-4 rounded-xl bg-[#F3F4F6] border border-[#E5E7EB]">
                    <div className="flex items-start gap-3">
                      <Smartphone className="w-5 h-5 text-[#7C3AED] shrink-0 mt-0.5" />
                      <div>
                        <p className="text-sm font-bold text-[#334155]">
                          Xác thực hai yếu tố (2FA)
                        </p>
                        <p className="text-xs text-[#64748B] mt-0.5">
                          Yêu cầu mã xác nhận qua email hoặc ứng dụng Authenticator khi đăng nhập trên thiết bị lạ.
                        </p>
                      </div>
                    </div>
                    <button
                      type="button"
                      role="switch"
                      aria-checked={twoFactorEnabled}
                      onClick={() => {
                        const next = !twoFactorEnabled;
                        setTwoFactorEnabled(next);
                        persistSecurityPrefs(next, loginAlerts);
                      }}
                      className={`relative inline-flex h-6 w-11 shrink-0 cursor-pointer rounded-full border-2 border-transparent transition-colors duration-200 ease-in-out ${
                        twoFactorEnabled ? 'bg-[#7C3AED]' : 'bg-[#CBD5E1]'
                      }`}
                    >
                      <span
                        className={`pointer-events-none inline-block h-5 w-5 transform rounded-full bg-white shadow-sm transition duration-200 ease-in-out ${
                          twoFactorEnabled ? 'translate-x-5' : 'translate-x-0'
                        }`}
                      />
                    </button>
                  </div>

                  <div className="flex items-center justify-between p-4 rounded-xl bg-[#F3F4F6] border border-[#E5E7EB]">
                    <div className="flex items-start gap-3">
                      <Mail className="w-5 h-5 text-[#7C3AED] shrink-0 mt-0.5" />
                      <div>
                        <p className="text-sm font-bold text-[#334155]">
                          Cảnh báo đăng nhập mới
                        </p>
                        <p className="text-xs text-[#64748B] mt-0.5">
                          Gửi thông báo ngay khi phát hiện đăng nhập từ trình duyệt hoặc vị trí mới.
                        </p>
                      </div>
                    </div>
                    <button
                      type="button"
                      role="switch"
                      aria-checked={loginAlerts}
                      onClick={() => {
                        const next = !loginAlerts;
                        setLoginAlerts(next);
                        persistSecurityPrefs(twoFactorEnabled, next);
                      }}
                      className={`relative inline-flex h-6 w-11 shrink-0 cursor-pointer rounded-full border-2 border-transparent transition-colors duration-200 ease-in-out ${
                        loginAlerts ? 'bg-[#7C3AED]' : 'bg-[#CBD5E1]'
                      }`}
                    >
                      <span
                        className={`pointer-events-none inline-block h-5 w-5 transform rounded-full bg-white shadow-sm transition duration-200 ease-in-out ${
                          loginAlerts ? 'translate-x-5' : 'translate-x-0'
                        }`}
                      />
                    </button>
                  </div>
                </div>

                <div className="pt-2 flex justify-end">
                  <Button
                    type="submit"
                    variant="primary"
                    size="sm"
                    isLoading={isSaving}
                    leftIcon={<Save className="w-4 h-4" />}
                  >
                    Lưu cài đặt bảo mật
                  </Button>
                </div>
              </form>
            </Card>
          )}

          {/* 2. CÀI ĐẶT THÔNG BÁO */}
          {activeSection === 'notifications' && (
            <Card className="space-y-6">
              <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-3 pb-4 border-b border-[#E5E7EB]">
                <div className="flex items-center gap-3">
                  <Bell className="w-6 h-6 text-[#7C3AED]" />
                  <div>
                    <h2 className="text-base sm:text-lg font-bold text-[#334155]">
                      Cài đặt thông báo
                    </h2>
                    <p className="text-xs text-[#64748B]">
                      Tùy chỉnh nhắc nhở lịch học, cảnh báo hạn bài tập và thông báo xử lý AI.
                    </p>
                  </div>
                </div>
                <Link
                  to="/notifications"
                  className="inline-flex items-center gap-1 text-xs font-bold text-[#7C3AED] hover:underline shrink-0"
                >
                  <span>Mở hộp thư thông báo</span>
                  <ArrowRight className="w-3.5 h-3.5" aria-hidden="true" />
                </Link>
              </div>

              <div className="space-y-3">
                {/* Nhắc lịch học & chọn thời gian nhắc trước */}
                <div className="p-4 rounded-xl bg-[#F3F4F6] border border-[#E5E7EB] space-y-3">
                  <div className="flex items-center justify-between gap-3">
                    <div className="flex items-start gap-3">
                      <Calendar className="w-5 h-5 text-[#7C3AED] shrink-0 mt-0.5" />
                      <div>
                        <p className="text-sm font-bold text-[#334155]">
                          Nhắc nhở lịch học &amp; ôn tập
                        </p>
                        <p className="text-xs text-[#64748B] mt-0.5">
                          Gửi thông báo nhắc trước khi đến giờ học hoặc phiên ôn tập theo lộ trình.
                        </p>
                      </div>
                    </div>
                    <button
                      type="button"
                      role="switch"
                      aria-checked={notificationPrefs.studyReminderEnabled}
                      onClick={() =>
                        setNotificationPrefs((p) => ({
                          ...p,
                          studyReminderEnabled: !p.studyReminderEnabled,
                        }))
                      }
                      className={`relative inline-flex h-6 w-11 shrink-0 cursor-pointer rounded-full border-2 border-transparent transition-colors duration-200 ease-in-out ${
                        notificationPrefs.studyReminderEnabled ? 'bg-[#7C3AED]' : 'bg-[#CBD5E1]'
                      }`}
                    >
                      <span
                        className={`pointer-events-none inline-block h-5 w-5 transform rounded-full bg-white shadow-sm transition duration-200 ease-in-out ${
                          notificationPrefs.studyReminderEnabled
                            ? 'translate-x-5'
                            : 'translate-x-0'
                        }`}
                      />
                    </button>
                  </div>

                  {notificationPrefs.studyReminderEnabled && (
                    <div className="pt-2 border-t border-[#E5E7EB] flex flex-wrap items-center justify-between gap-2">
                      <span className="text-xs font-semibold text-[#475569] inline-flex items-center gap-1.5">
                        <Clock className="w-3.5 h-3.5 text-[#7C3AED]" />
                        Nhắc trước giờ học:
                      </span>
                      <div className="flex flex-wrap items-center gap-1.5">
                        {(
                          [
                            { value: 15, label: '15 phút' },
                            { value: 30, label: '30 phút' },
                            { value: 60, label: '1 giờ' },
                            { value: 1440, label: '1 ngày' },
                          ] as const
                        ).map((opt) => {
                          const active = notificationPrefs.reminderLeadMinutes === opt.value;
                          return (
                            <button
                              key={opt.value}
                              type="button"
                              onClick={() =>
                                setNotificationPrefs((p) => ({
                                  ...p,
                                  reminderLeadMinutes: opt.value,
                                }))
                              }
                              className={`px-3 py-1 rounded-lg text-xs font-bold border transition-colors cursor-pointer ${
                                active
                                  ? 'bg-[#7C3AED] text-white border-[#7C3AED]'
                                  : 'bg-white text-[#334155] border-[#E5E7EB] hover:bg-[#EDE9FE]'
                              }`}
                            >
                              {opt.label}
                            </button>
                          );
                        })}
                      </div>
                    </div>
                  )}
                </div>

                {/* Cảnh báo hạn nộp bài tập & lịch thi */}
                <div className="flex items-center justify-between p-4 rounded-xl bg-[#F3F4F6] border border-[#E5E7EB] gap-3">
                  <div className="flex items-start gap-3">
                    <Clock className="w-5 h-5 text-[#7C3AED] shrink-0 mt-0.5" />
                    <div>
                      <p className="text-sm font-bold text-[#334155]">
                        Cảnh báo hạn nộp bài tập &amp; lịch kiểm tra
                      </p>
                      <p className="text-xs text-[#64748B] mt-0.5">
                        Nhắc nhở tự động trước hạn nộp bài tập và kỳ thi sắp diễn ra.
                      </p>
                    </div>
                  </div>
                  <button
                    type="button"
                    role="switch"
                    aria-checked={notificationPrefs.assignmentDeadlineAlert}
                    onClick={() =>
                      setNotificationPrefs((p) => ({
                        ...p,
                        assignmentDeadlineAlert: !p.assignmentDeadlineAlert,
                      }))
                    }
                    className={`relative inline-flex h-6 w-11 shrink-0 cursor-pointer rounded-full border-2 border-transparent transition-colors duration-200 ease-in-out ${
                      notificationPrefs.assignmentDeadlineAlert ? 'bg-[#7C3AED]' : 'bg-[#CBD5E1]'
                    }`}
                  >
                    <span
                      className={`pointer-events-none inline-block h-5 w-5 transform rounded-full bg-white shadow-sm transition duration-200 ease-in-out ${
                        notificationPrefs.assignmentDeadlineAlert ? 'translate-x-5' : 'translate-x-0'
                      }`}
                    />
                  </button>
                </div>

                {/* Thông báo AI hoàn tất */}
                <div className="flex items-center justify-between p-4 rounded-xl bg-[#F3F4F6] border border-[#E5E7EB] gap-3">
                  <div className="flex items-start gap-3">
                    <Sparkles className="w-5 h-5 text-[#7C3AED] shrink-0 mt-0.5" />
                    <div>
                      <p className="text-sm font-bold text-[#334155]">
                        Thông báo kết quả chấm bài &amp; tóm tắt AI
                      </p>
                      <p className="text-xs text-[#64748B] mt-0.5">
                        Báo ngay khi AI xử lý xong tài liệu, sinh bộ đề hoặc hoàn tất chấm bài tự luận.
                      </p>
                    </div>
                  </div>
                  <button
                    type="button"
                    role="switch"
                    aria-checked={notificationPrefs.aiCompletionAlert}
                    onClick={() =>
                      setNotificationPrefs((p) => ({
                        ...p,
                        aiCompletionAlert: !p.aiCompletionAlert,
                      }))
                    }
                    className={`relative inline-flex h-6 w-11 shrink-0 cursor-pointer rounded-full border-2 border-transparent transition-colors duration-200 ease-in-out ${
                      notificationPrefs.aiCompletionAlert ? 'bg-[#7C3AED]' : 'bg-[#CBD5E1]'
                    }`}
                  >
                    <span
                      className={`pointer-events-none inline-block h-5 w-5 transform rounded-full bg-white shadow-sm transition duration-200 ease-in-out ${
                        notificationPrefs.aiCompletionAlert ? 'translate-x-5' : 'translate-x-0'
                      }`}
                    />
                  </button>
                </div>

                {/* Email tổng hợp hàng tuần */}
                <div className="flex items-center justify-between p-4 rounded-xl bg-[#F3F4F6] border border-[#E5E7EB] gap-3">
                  <div className="flex items-start gap-3">
                    <Mail className="w-5 h-5 text-[#7C3AED] shrink-0 mt-0.5" />
                    <div>
                      <p className="text-sm font-bold text-[#334155]">
                        Email tóm tắt tiến độ hàng tuần
                      </p>
                      <p className="text-xs text-[#64748B] mt-0.5">
                        Nhận báo cáo tổng kết số bài đã luyện, điểm trung bình và mục tiêu tuần tới qua email.
                      </p>
                    </div>
                  </div>
                  <button
                    type="button"
                    role="switch"
                    aria-checked={notificationPrefs.weeklyDigestEmail}
                    onClick={() =>
                      setNotificationPrefs((p) => ({
                        ...p,
                        weeklyDigestEmail: !p.weeklyDigestEmail,
                      }))
                    }
                    className={`relative inline-flex h-6 w-11 shrink-0 cursor-pointer rounded-full border-2 border-transparent transition-colors duration-200 ease-in-out ${
                      notificationPrefs.weeklyDigestEmail ? 'bg-[#7C3AED]' : 'bg-[#CBD5E1]'
                    }`}
                  >
                    <span
                      className={`pointer-events-none inline-block h-5 w-5 transform rounded-full bg-white shadow-sm transition duration-200 ease-in-out ${
                        notificationPrefs.weeklyDigestEmail ? 'translate-x-5' : 'translate-x-0'
                      }`}
                    />
                  </button>
                </div>

                {/* Giờ yên tĩnh */}
                <div className="flex items-center justify-between p-4 rounded-xl bg-[#F3F4F6] border border-[#E5E7EB] gap-3">
                  <div className="flex items-start gap-3">
                    <Moon className="w-5 h-5 text-[#7C3AED] shrink-0 mt-0.5" />
                    <div>
                      <p className="text-sm font-bold text-[#334155]">
                        Chế độ giờ yên tĩnh (22:00 – 07:00)
                      </p>
                      <p className="text-xs text-[#64748B] mt-0.5">
                        Tạm hoãn thông báo nhắc học vào ban đêm để không làm gián đoạn thời gian nghỉ ngơi.
                      </p>
                    </div>
                  </div>
                  <button
                    type="button"
                    role="switch"
                    aria-checked={notificationPrefs.quietHoursEnabled}
                    onClick={() =>
                      setNotificationPrefs((p) => ({
                        ...p,
                        quietHoursEnabled: !p.quietHoursEnabled,
                      }))
                    }
                    className={`relative inline-flex h-6 w-11 shrink-0 cursor-pointer rounded-full border-2 border-transparent transition-colors duration-200 ease-in-out ${
                      notificationPrefs.quietHoursEnabled ? 'bg-[#7C3AED]' : 'bg-[#CBD5E1]'
                    }`}
                  >
                    <span
                      className={`pointer-events-none inline-block h-5 w-5 transform rounded-full bg-white shadow-sm transition duration-200 ease-in-out ${
                        notificationPrefs.quietHoursEnabled ? 'translate-x-5' : 'translate-x-0'
                      }`}
                    />
                  </button>
                </div>
              </div>

              <div className="pt-2 flex flex-wrap items-center justify-between gap-2">
                <Button
                  type="button"
                  variant="outline"
                  size="sm"
                  leftIcon={<RotateCcw className="w-3.5 h-3.5" />}
                  onClick={handleResetNotifications}
                >
                  Khôi phục mặc định
                </Button>

                <Button
                  type="button"
                  variant="primary"
                  size="sm"
                  isLoading={isSaving}
                  leftIcon={<Save className="w-4 h-4" />}
                  onClick={handleSaveNotifications}
                >
                  Lưu cài đặt thông báo
                </Button>
              </div>
            </Card>
          )}

          {/* 2. CÀI ĐẶT GIAO DIỆN */}
          {activeSection === 'appearance' && (
            <Card className="space-y-6">
              <div className="flex items-center gap-3 pb-4 border-b border-[#E5E7EB]">
                <Palette className="w-6 h-6 text-[#7C3AED]" />
                <div>
                  <h2 className="text-base sm:text-lg font-bold text-[#334155]">
                    Cài đặt giao diện
                  </h2>
                  <p className="text-xs text-[#64748B]">
                    Tùy chỉnh chế độ màu sắc, mật độ hiển thị thẻ Bento và kích thước phông chữ.
                  </p>
                </div>
              </div>

              {/* Chế độ hiển thị (Theme) */}
              <div className="space-y-3">
                <label className="block text-xs font-bold uppercase tracking-wider text-[#64748B]">
                  Chế độ màu sắc
                </label>
                <div className="grid grid-cols-1 sm:grid-cols-3 gap-3">
                  {[
                    {
                      id: 'light' as const,
                      label: 'Sáng (Bento Light)',
                      icon: <Sun className="w-5 h-5" />,
                    },
                    {
                      id: 'dark' as const,
                      label: 'Tối (Dark Mode)',
                      icon: <Moon className="w-5 h-5" />,
                    },
                    {
                      id: 'system' as const,
                      label: 'Theo hệ thống',
                      icon: <Monitor className="w-5 h-5" />,
                    },
                  ].map((mode) => {
                    const isSelected = appearance.theme === mode.id;
                    return (
                      <button
                        key={mode.id}
                        type="button"
                        onClick={() => updateAppearanceLive({ ...appearance, theme: mode.id })}
                        className={`flex items-center justify-between p-4 rounded-xl border text-left transition-all cursor-pointer ${
                          isSelected
                            ? 'bg-[#EDE9FE] border-[#7C3AED] text-[#6D28D9] font-bold'
                            : 'bg-[#F3F4F6] border-[#E5E7EB] text-[#334155] hover:bg-white'
                        }`}
                      >
                        <div className="flex items-center gap-2.5">
                          <span className={isSelected ? 'text-[#7C3AED]' : 'text-[#64748B]'}>
                            {mode.icon}
                          </span>
                          <span className="text-xs sm:text-sm">{mode.label}</span>
                        </div>
                        {isSelected && <Check className="w-4 h-4 text-[#7C3AED]" />}
                      </button>
                    );
                  })}
                </div>
              </div>

              {/* Mật độ không gian học tập */}
              <div className="space-y-3 pt-2 border-t border-[#E5E7EB]">
                <label className="block text-xs font-bold uppercase tracking-wider text-[#64748B] flex items-center gap-1.5">
                  <LayoutGrid className="w-3.5 h-3.5 text-[#7C3AED]" />
                  <span>Bố cục thẻ Bento</span>
                </label>
                <div className="grid grid-cols-1 sm:grid-cols-2 gap-3">
                  {[
                    {
                      id: 'comfortable' as const,
                      label: 'Thoải mái (Tiêu chuẩn)',
                      desc: 'Khoảng cách rộng rãi, dễ tập trung đọc tài liệu',
                    },
                    {
                      id: 'compact' as const,
                      label: 'Thu gọn (Compact)',
                      desc: 'Hiển thị nhiều thông tin hơn trên một khung nhìn',
                    },
                  ].map((item) => {
                    const isSelected = appearance.density === item.id;
                    return (
                      <button
                        key={item.id}
                        type="button"
                        onClick={() => updateAppearanceLive({ ...appearance, density: item.id })}
                        className={`p-4 rounded-xl border text-left transition-all cursor-pointer ${
                          isSelected
                            ? 'bg-[#EDE9FE] border-[#7C3AED]'
                            : 'bg-[#F3F4F6] border-[#E5E7EB] hover:bg-white'
                        }`}
                      >
                        <div className="flex items-center justify-between">
                          <span className="text-sm font-bold text-[#334155]">{item.label}</span>
                          {isSelected && <Check className="w-4 h-4 text-[#7C3AED]" />}
                        </div>
                        <p className="text-xs text-[#64748B] mt-1">{item.desc}</p>
                      </button>
                    );
                  })}
                </div>
              </div>

              {/* Cỡ chữ hiển thị */}
              <div className="space-y-3 pt-2 border-t border-[#E5E7EB]">
                <label className="block text-xs font-bold uppercase tracking-wider text-[#64748B] flex items-center gap-1.5">
                  <Type className="w-3.5 h-3.5 text-[#7C3AED]" />
                  <span>Cỡ chữ bài giảng & Trợ lý AI</span>
                </label>
                <div className="grid grid-cols-3 gap-3">
                  {[
                    { id: 'small' as const, label: 'Nhỏ (13px)' },
                    { id: 'medium' as const, label: 'Vừa (14px - Chuẩn)' },
                    { id: 'large' as const, label: 'Lớn (16px)' },
                  ].map((size) => {
                    const isSelected = appearance.fontSize === size.id;
                    return (
                      <button
                        key={size.id}
                        type="button"
                        onClick={() => updateAppearanceLive({ ...appearance, fontSize: size.id })}
                        className={`py-2.5 px-3 rounded-xl border text-xs sm:text-sm text-center transition-all cursor-pointer ${
                          isSelected
                            ? 'bg-[#7C3AED] border-[#7C3AED] text-white font-bold'
                            : 'bg-[#F3F4F6] border-[#E5E7EB] text-[#334155] hover:bg-white'
                        }`}
                      >
                        {size.label}
                      </button>
                    );
                  })}
                </div>
              </div>

              <div className="pt-2 flex flex-wrap items-center justify-between gap-2">
                <Button
                  type="button"
                  variant="outline"
                  size="sm"
                  leftIcon={<RotateCcw className="w-3.5 h-3.5" />}
                  onClick={handleResetAppearance}
                >
                  Khôi phục mặc định
                </Button>

                <Button
                  type="button"
                  variant="primary"
                  size="sm"
                  isLoading={isSaving}
                  leftIcon={<Save className="w-4 h-4" />}
                  onClick={handleSaveAppearance}
                >
                  Lưu cài đặt giao diện
                </Button>
              </div>
            </Card>
          )}
        </div>
      </div>
    </div>
  );
};
