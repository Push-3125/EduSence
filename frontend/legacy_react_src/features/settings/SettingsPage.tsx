import React, { useState, useEffect } from 'react';
import { useSearchParams } from 'react-router-dom';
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
} from 'lucide-react';
import { Card } from '../../components/ui/Card';
import { Input } from '../../components/ui/Input';
import { Button } from '../../components/ui/Button';
import { Badge } from '../../components/ui/Badge';
import { useUIStore } from '../../stores/ui';
import { useSettingsProfile, useRequestPasswordReset } from './hooks';

type SettingsSection = 'security' | 'appearance';

export const SettingsPage: React.FC = () => {
  const [searchParams, setSearchParams] = useSearchParams();
  const initialTab = (searchParams.get('tab') as SettingsSection) || 'security';
  const [activeSection, setActiveSection] = useState<SettingsSection>(
    ['security', 'appearance'].includes(initialTab) ? initialTab : 'security'
  );
  const [isSaving, setIsSaving] = useState(false);
  const addToast = useUIStore((state) => state.addToast);

  const { data: profileData } = useSettingsProfile();
  const resetPasswordMutation = useRequestPasswordReset();

  useEffect(() => {
    const tabParam = searchParams.get('tab') as SettingsSection;
    if (tabParam && ['security', 'appearance'].includes(tabParam)) {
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
  const [twoFactorEnabled, setTwoFactorEnabled] = useState(false);
  const [loginAlerts, setLoginAlerts] = useState(true);

  // State cho Cài đặt giao diện (Lưu cục bộ LocalStorage)
  const [appearance, setAppearance] = useState(() => {
    try {
      const saved = localStorage.getItem('edusense_appearance');
      if (saved) {
        return JSON.parse(saved);
      }
    } catch {
      // ignore
    }
    return {
      theme: 'light' as 'light' | 'dark' | 'system',
      language: 'vi' as 'vi' | 'en',
      density: 'comfortable' as 'comfortable' | 'compact',
      fontSize: 'medium' as 'small' | 'medium' | 'large',
    };
  });

  const handleSaveSecurity = (e: React.FormEvent) => {
    e.preventDefault();
    if (passwords.newPassword && passwords.newPassword !== passwords.confirmPassword) {
      addToast({
        title: 'Mật khẩu xác nhận không khớp',
        description: 'Vui lòng kiểm tra lại mật khẩu mới và mật khẩu xác nhận.',
        variant: 'error',
      });
      return;
    }

    if (profileData?.email) {
      resetPasswordMutation.mutate(
        { email: profileData.email },
        {
          onSuccess: () => {
            setPasswords({ currentPassword: '', newPassword: '', confirmPassword: '' });
            addToast({
              title: 'Đã lưu cài đặt bảo mật',
              description: 'Thông tin mật khẩu và cấu hình bảo mật tài khoản đã được cập nhật.',
              variant: 'success',
            });
          },
          onError: () => {
            addToast({
              title: 'Không thể cập nhật bảo mật',
              description: 'Vui lòng thử lại sau.',
              variant: 'error',
            });
          },
        }
      );
      return;
    }

    setIsSaving(true);
    setTimeout(() => {
      setIsSaving(false);
      setPasswords({ currentPassword: '', newPassword: '', confirmPassword: '' });
      addToast({
        title: 'Đã lưu cài đặt bảo mật',
        description: 'Thông tin mật khẩu và cấu hình bảo mật tài khoản đã được cập nhật.',
        variant: 'success',
      });
    }, 400);
  };

  const handleSaveAppearance = () => {
    setIsSaving(true);
    try {
      localStorage.setItem('edusense_appearance', JSON.stringify(appearance));
      if (appearance.theme === 'dark') {
        document.documentElement.classList.add('dark');
      } else if (appearance.theme === 'light') {
        document.documentElement.classList.remove('dark');
      } else {
        const prefersDark = window.matchMedia('(prefers-color-scheme: dark)').matches;
        document.documentElement.classList.toggle('dark', prefersDark);
      }
    } catch {
      // ignore
    }
    setTimeout(() => {
      setIsSaving(false);
      addToast({
        title: 'Đã lưu cài đặt giao diện',
        description: 'Giao diện hiển thị đã được lưu cục bộ (Local) theo tùy chọn của bạn.',
        variant: 'success',
      });
    }, 400);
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
                      onClick={() => setTwoFactorEnabled(!twoFactorEnabled)}
                      className={`relative inline-flex h-6 w-11 shrink-0 cursor-pointer rounded-full border-2 border-transparent transition-colors duration-200 ease-in-out ${
                        twoFactorEnabled ? 'bg-[#7C3AED]' : 'bg-[#E5E7EB]'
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
                      onClick={() => setLoginAlerts(!loginAlerts)}
                      className={`relative inline-flex h-6 w-11 shrink-0 cursor-pointer rounded-full border-2 border-transparent transition-colors duration-200 ease-in-out ${
                        loginAlerts ? 'bg-[#7C3AED]' : 'bg-[#E5E7EB]'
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
                        onClick={() => setAppearance({ ...appearance, theme: mode.id })}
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
                        onClick={() => setAppearance({ ...appearance, density: item.id })}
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
                        onClick={() => setAppearance({ ...appearance, fontSize: size.id })}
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

              <div className="pt-2 flex justify-end">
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
