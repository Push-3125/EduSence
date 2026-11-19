import React, { useState } from 'react';
import { Link, useNavigate } from 'react-router-dom';
import { UserPlus, User, Mail, Lock, Eye, EyeOff } from 'lucide-react';
import { Button } from '../../components/ui/Button';
import { useUIStore } from '../../stores/ui';
import * as authApi from '../../api/auth';

export const RegisterPage: React.FC = () => {
  const [fullName, setFullName] = useState('Nguyễn Văn An');
  const [email, setEmail] = useState('an.nguyen@example.com');
  const [password, setPassword] = useState('');
  const [confirmPassword, setConfirmPassword] = useState('');
  const [showPassword, setShowPassword] = useState(false);
  const [showConfirmPassword, setShowConfirmPassword] = useState(false);
  const [agreeTerms, setAgreeTerms] = useState(true);
  const [isLoading, setIsLoading] = useState(false);
  const { addToast } = useUIStore();
  const navigate = useNavigate();

  const handleSubmit = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!agreeTerms) {
      addToast({
        title: 'Chưa đồng ý điều khoản',
        description: 'Vui lòng đánh dấu đồng ý với Điều khoản Dịch vụ và Chính sách Bảo mật của EduSense.',
        variant: 'warning',
      });
      return;
    }

    if (password.length < 8) {
      addToast({
        title: 'Mật khẩu quá ngắn',
        description: 'Mật khẩu phải có tối thiểu 8 ký tự.',
        variant: 'error',
      });
      return;
    }

    if (password !== confirmPassword) {
      addToast({
        title: 'Mật khẩu không khớp',
        description: 'Mật khẩu xác nhận không trùng khớp với mật khẩu đã nhập.',
        variant: 'error',
      });
      return;
    }

    setIsLoading(true);
    try {
      await authApi.register({ email, password, full_name: fullName });
      addToast({
        title: 'Đăng ký thành công',
        description: 'Tài khoản của bạn đã được tạo. Vui lòng đăng nhập để bắt đầu tự học!',
        variant: 'success',
      });
      navigate('/login');
    } catch {
      addToast({
        title: 'Đăng ký thất bại',
        description: 'Vui lòng kiểm tra lại thông tin và thử lại.',
        variant: 'error',
      });
    } finally {
      setIsLoading(false);
    }
  };

  return (
    <div className="w-full bg-white rounded-3xl border border-[#E5E7EB] shadow-xl p-6 sm:p-9 space-y-6">
      {/* Header icon (không màu nền, icon đậm và to hơn) + Title + Subtitle */}
      <div className="text-center space-y-2">
        <div className="flex justify-center pb-1">
          <UserPlus className="w-10 h-10 text-[#6D28D9]" strokeWidth={2.4} />
        </div>
        <h1 className="text-2xl sm:text-3xl font-extrabold text-[#334155] tracking-tight">
          Tạo tài khoản
        </h1>
        <p className="text-xs sm:text-sm text-[#64748B]">
          Nền tảng tự học trực tuyến thông minh dành cho mọi người muốn học
        </p>
      </div>

      {/* Form đăng ký */}
      <form onSubmit={handleSubmit} className="space-y-4">
        {/* Họ và tên */}
        <div className="space-y-1.5">
          <label className="block text-xs font-bold text-[#334155]">
            Họ và tên
          </label>
          <div className="relative flex items-center">
            <User className="w-5 h-5 text-[#6D28D9] absolute left-3.5 pointer-events-none" strokeWidth={2.4} />
            <input
              type="text"
              value={fullName}
              onChange={(e) => setFullName(e.target.value)}
              placeholder="Nguyễn Văn An"
              required
              className="w-full pl-11 pr-3.5 py-2.5 rounded-xl bg-white hover:bg-[#F8FAFC] focus:bg-white border border-[#E5E7EB] focus:border-[#7C3AED] text-xs sm:text-sm font-medium text-[#334155] placeholder:text-[#94A3B8] transition-all focus:outline-none focus:ring-2 focus:ring-[#7C3AED]/20"
            />
          </div>
        </div>

        {/* Địa chỉ Email (không bắt buộc .edu.vn) */}
        <div className="space-y-1.5">
          <label className="block text-xs font-bold text-[#334155]">
            Địa chỉ Email
          </label>
          <div className="relative flex items-center">
            <Mail className="w-5 h-5 text-[#6D28D9] absolute left-3.5 pointer-events-none" strokeWidth={2.4} />
            <input
              type="email"
              value={email}
              onChange={(e) => setEmail(e.target.value)}
              placeholder="ban@example.com hoặc email cơ quan/học viện"
              required
              className="w-full pl-11 pr-3.5 py-2.5 rounded-xl bg-white hover:bg-[#F8FAFC] focus:bg-white border border-[#E5E7EB] focus:border-[#7C3AED] text-xs sm:text-sm font-medium text-[#334155] placeholder:text-[#94A3B8] transition-all focus:outline-none focus:ring-2 focus:ring-[#7C3AED]/20"
            />
          </div>
        </div>

        {/* Mật khẩu */}
        <div className="space-y-1.5">
          <label className="block text-xs font-bold text-[#334155]">
            Mật khẩu
          </label>
          <div className="relative flex items-center">
            <Lock className="w-5 h-5 text-[#6D28D9] absolute left-3.5 pointer-events-none" strokeWidth={2.4} />
            <input
              type={showPassword ? 'text' : 'password'}
              value={password}
              onChange={(e) => setPassword(e.target.value)}
              placeholder="Tối thiểu 8 ký tự"
              required
              className="w-full pl-11 pr-11 py-2.5 rounded-xl bg-white hover:bg-[#F8FAFC] focus:bg-white border border-[#E5E7EB] focus:border-[#7C3AED] text-xs sm:text-sm font-medium text-[#334155] placeholder:text-[#94A3B8] transition-all focus:outline-none focus:ring-2 focus:ring-[#7C3AED]/20 font-mono"
            />
            <button
              type="button"
              onClick={() => setShowPassword(!showPassword)}
              aria-label={showPassword ? 'Ẩn mật khẩu' : 'Hiện mật khẩu'}
              className="absolute right-3.5 text-[#64748B] hover:text-[#334155] p-1 cursor-pointer"
            >
              {showPassword ? (
                <EyeOff className="w-4.5 h-4.5" strokeWidth={2.2} />
              ) : (
                <Eye className="w-4.5 h-4.5" strokeWidth={2.2} />
              )}
            </button>
          </div>
        </div>

        {/* Xác nhận mật khẩu */}
        <div className="space-y-1.5">
          <label className="block text-xs font-bold text-[#334155]">
            Xác nhận mật khẩu
          </label>
          <div className="relative flex items-center">
            <Lock className="w-5 h-5 text-[#6D28D9] absolute left-3.5 pointer-events-none" strokeWidth={2.4} />
            <input
              type={showConfirmPassword ? 'text' : 'password'}
              value={confirmPassword}
              onChange={(e) => setConfirmPassword(e.target.value)}
              placeholder="Nhập lại mật khẩu"
              required
              className="w-full pl-11 pr-11 py-2.5 rounded-xl bg-white hover:bg-[#F8FAFC] focus:bg-white border border-[#E5E7EB] focus:border-[#7C3AED] text-xs sm:text-sm font-medium text-[#334155] placeholder:text-[#94A3B8] transition-all focus:outline-none focus:ring-2 focus:ring-[#7C3AED]/20 font-mono"
            />
            <button
              type="button"
              onClick={() => setShowConfirmPassword(!showConfirmPassword)}
              aria-label={showConfirmPassword ? 'Ẩn mật khẩu xác nhận' : 'Hiện mật khẩu xác nhận'}
              className="absolute right-3.5 text-[#64748B] hover:text-[#334155] p-1 cursor-pointer"
            >
              {showConfirmPassword ? (
                <EyeOff className="w-4.5 h-4.5" strokeWidth={2.2} />
              ) : (
                <Eye className="w-4.5 h-4.5" strokeWidth={2.2} />
              )}
            </button>
          </div>
        </div>

        {/* Đồng ý điều khoản dịch vụ & chính sách */}
        <div className="pt-1">
          <label className="flex items-start gap-2.5 text-xs text-[#475569] leading-relaxed cursor-pointer select-none">
            <input
              type="checkbox"
              checked={agreeTerms}
              onChange={(e) => setAgreeTerms(e.target.checked)}
              className="w-4 h-4 mt-0.5 rounded border-[#D1D5DB] text-[#7C3AED] focus:ring-[#7C3AED] cursor-pointer shrink-0"
            />
            <span>
              Tôi đồng ý với{' '}
              <a href="#terms" onClick={(e) => e.preventDefault()} className="font-bold text-[#7C3AED] hover:underline">
                Điều khoản Dịch vụ
              </a>{' '}
              và{' '}
              <a href="#privacy" onClick={(e) => e.preventDefault()} className="font-bold text-[#7C3AED] hover:underline">
                Chính sách Bảo mật
              </a>{' '}
              của EduSense
            </span>
          </label>
        </div>

        {/* Nút Tạo tài khoản miễn phí (không dùng ký tự mũi tên) */}
        <Button
          type="submit"
          variant="primary"
          size="lg"
          className="w-full font-bold shadow-md hover:shadow-lg shadow-[#7C3AED]/20 cursor-pointer"
          isLoading={isLoading}
        >
          Tạo tài khoản miễn phí
        </Button>
      </form>

      {/* Footer link: Đã có tài khoản? Đăng nhập ngay (bỏ mũi tên) */}
      <div className="text-center text-xs text-[#64748B] pt-1">
        Đã có tài khoản?{' '}
        <Link
          to="/login"
          className="font-bold text-[#7C3AED] hover:text-[#6D28D9] hover:underline ml-1"
        >
          Đăng nhập ngay
        </Link>
      </div>
    </div>
  );
};
