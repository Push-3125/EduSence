import React, { useEffect, useState } from 'react';
import { Link, useNavigate } from 'react-router-dom';
import { UserPlus, User, Mail, Lock, Eye, EyeOff, ShieldCheck } from 'lucide-react';
import { Button } from '../../components/ui/Button';
import { useUIStore } from '../../stores/ui';
import * as authApi from '../../api/auth';
import { ApiError } from '../../types';

export const RegisterPage: React.FC = () => {
  const [fullName, setFullName] = useState('');
  const [email, setEmail] = useState('');
  const [password, setPassword] = useState('');
  const [confirmPassword, setConfirmPassword] = useState('');
  const [showPassword, setShowPassword] = useState(false);
  const [showConfirmPassword, setShowConfirmPassword] = useState(false);
  const [agreeTerms, setAgreeTerms] = useState(true);
  const [isLoading, setIsLoading] = useState(false);
  const [step, setStep] = useState<'form' | 'otp'>('form');
  const [otp, setOtp] = useState('');
  const [resendCooldown, setResendCooldown] = useState(0);
  const { addToast } = useUIStore();
  const navigate = useNavigate();

  useEffect(() => {
    if (resendCooldown <= 0) return;
    const timer = window.setInterval(() => {
      setResendCooldown((prev) => (prev > 0 ? prev - 1 : 0));
    }, 1000);
    return () => window.clearInterval(timer);
  }, [resendCooldown]);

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
      setStep('otp');
      setResendCooldown(60);
      addToast({
        title: 'Đã gửi mã OTP 6 số',
        description: `Vui lòng kiểm tra email ${email} để nhập mã OTP xác thực tài khoản.`,
        variant: 'info',
      });
    } catch (err) {
      const description =
        err instanceof ApiError && err.status === 409
          ? 'Email này đã được đăng ký. Vui lòng đăng nhập hoặc sử dụng email khác.'
          : err instanceof Error && err.message
          ? err.message
          : 'Vui lòng kiểm tra lại thông tin và thử lại.';
      addToast({
        title: 'Đăng ký thất bại',
        description,
        variant: 'error',
      });
    } finally {
      setIsLoading(false);
    }
  };

  const handleVerifyOtp = async (e: React.FormEvent) => {
    e.preventDefault();
    const cleanOtp = otp.trim();
    if (cleanOtp.length !== 6 || !/^\d{6}$/.test(cleanOtp)) {
      addToast({
        title: 'Mã OTP không hợp lệ',
        description: 'Vui lòng nhập đầy đủ mã OTP gồm 6 chữ số.',
        variant: 'warning',
      });
      return;
    }
    setIsLoading(true);
    try {
      await authApi.verifyOtp({ email, otp: cleanOtp });
      addToast({
        title: 'Xác thực thành công',
        description: 'Tài khoản của bạn đã được kích hoạt. Vui lòng đăng nhập để bắt đầu tự học!',
        variant: 'success',
      });
      navigate('/login');
    } catch (err) {
      addToast({
        title: 'Xác thực OTP thất bại',
        description:
          err instanceof Error && err.message
            ? err.message
            : 'Mã OTP không đúng hoặc đã hết hạn.',
        variant: 'error',
      });
    } finally {
      setIsLoading(false);
    }
  };

  const handleResendOtp = async () => {
    if (resendCooldown > 0) return;
    setIsLoading(true);
    try {
      await authApi.resendOtp({ email });
      setResendCooldown(60);
      addToast({
        title: 'Đã gửi lại mã OTP',
        description: `Mã OTP 6 số mới đã được gửi tới ${email}.`,
        variant: 'success',
      });
    } catch {
      addToast({
        title: 'Không thể gửi lại mã OTP',
        description: 'Vui lòng thử lại sau ít phút.',
        variant: 'error',
      });
    } finally {
      setIsLoading(false);
    }
  };

  return (
    <div className="w-full bg-white rounded-3xl border border-[#E5E7EB] shadow-xl p-6 sm:p-9 space-y-6">
      {/* Header icon + Title + Subtitle */}
      <div className="text-center space-y-2">
        <div className="flex justify-center pb-1">
          {step === 'otp' ? (
            <ShieldCheck className="w-10 h-10 text-[#6D28D9]" strokeWidth={2.4} />
          ) : (
            <UserPlus className="w-10 h-10 text-[#6D28D9]" strokeWidth={2.4} />
          )}
        </div>
        <h1 className="text-2xl sm:text-3xl font-extrabold text-[#334155] tracking-tight">
          {step === 'otp' ? 'Xác thực mã OTP' : 'Tạo tài khoản'}
        </h1>
        <p className="text-xs sm:text-sm text-[#64748B]">
          {step === 'otp'
            ? `Nhập mã OTP 6 số đã được gửi tới ${email}`
            : 'Nền tảng tự học trực tuyến thông minh dành cho mọi người muốn học'}
        </p>
      </div>

      {step === 'otp' ? (
        <form onSubmit={handleVerifyOtp} className="space-y-4">
          <div className="space-y-1.5">
            <label className="block text-xs font-bold text-[#334155]">
              Mã OTP 6 chữ số
            </label>
            <input
              type="text"
              inputMode="numeric"
              maxLength={6}
              value={otp}
              onChange={(e) => setOtp(e.target.value.replace(/\D/g, '').slice(0, 6))}
              placeholder="••••••"
              required
              autoFocus
              className="w-full px-4 py-3 rounded-xl bg-white border border-[#E5E7EB] focus:border-[#7C3AED] text-center text-2xl font-extrabold font-mono tracking-[0.5em] text-[#334155] placeholder:text-[#CBD5E1] transition-all focus:outline-none focus:ring-2 focus:ring-[#7C3AED]/20"
            />
          </div>

          <Button
            type="submit"
            variant="primary"
            size="lg"
            className="w-full font-bold shadow-md hover:shadow-lg shadow-[#7C3AED]/20 cursor-pointer"
            isLoading={isLoading}
          >
            Xác nhận mã OTP
          </Button>

          <div className="flex items-center justify-between text-xs pt-1">
            <button
              type="button"
              onClick={handleResendOtp}
              disabled={resendCooldown > 0 || isLoading}
              className="font-bold text-[#7C3AED] hover:underline disabled:opacity-50 disabled:cursor-not-allowed cursor-pointer"
            >
              {resendCooldown > 0 ? `Gửi lại mã sau ${resendCooldown}s` : 'Gửi lại mã OTP'}
            </button>
            <Link
              to="/login"
              className="font-semibold text-[#64748B] hover:text-[#334155] hover:underline"
            >
              Về trang đăng nhập
            </Link>
          </div>
        </form>
      ) : (
        /* Form đăng ký */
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
      )}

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
