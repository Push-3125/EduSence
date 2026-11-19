import React, { useState } from 'react';
import { Link, useNavigate } from 'react-router-dom';
import { KeyRound, ArrowLeft } from 'lucide-react';
import { Card } from '../../components/ui/Card';
import { Input } from '../../components/ui/Input';
import { Button } from '../../components/ui/Button';
import { useUIStore } from '../../stores/ui';
import * as authApi from '../../api/auth';

export const ForgotPasswordPage: React.FC = () => {
  const [email, setEmail] = useState('');
  const [isLoading, setIsLoading] = useState(false);
  const { addToast } = useUIStore();
  const navigate = useNavigate();

  const handleSubmit = async (e: React.FormEvent) => {
    e.preventDefault();
    setIsLoading(true);
    try {
      const res = await authApi.requestPasswordReset({ email });
      addToast({
        title: 'Đã gửi mã OTP',
        description: res.message || 'Vui lòng kiểm tra hộp thư email của bạn để lấy mã OTP 6 số.',
        variant: 'success',
      });
      navigate('/reset-password');
    } catch {
      addToast({
        title: 'Có lỗi xảy ra',
        description: 'Không thể gửi yêu cầu đặt lại mật khẩu.',
        variant: 'error',
      });
    } finally {
      setIsLoading(false);
    }
  };

  return (
    <Card className="p-8">
      <div className="text-center mb-6">
        <KeyRound className="w-10 h-10 text-[#6D28D9] mx-auto mb-3" strokeWidth={2.2} />
        <h1 className="text-xl font-bold text-[#334155]">Quên mật khẩu</h1>
        <p className="text-xs text-[#94A3B8] mt-1">
          Nhập email đăng ký của bạn để nhận mã OTP 6 số khôi phục mật khẩu.
        </p>
      </div>

      <form onSubmit={handleSubmit} className="space-y-4">
        <Input
          label="Địa chỉ Email"
          type="email"
          value={email}
          onChange={(e) => setEmail(e.target.value)}
          placeholder="ban@example.com"
          required
        />

        <Button type="submit" variant="primary" className="w-full mt-2" isLoading={isLoading}>
          Gửi yêu cầu khôi phục
        </Button>
      </form>

      <div className="mt-6 text-center text-xs">
        <Link
          to="/login"
          className="inline-flex items-center gap-1.5 text-[#7C3AED] hover:underline font-medium"
        >
          <ArrowLeft className="w-3.5 h-3.5" />
          Quay lại Đăng nhập
        </Link>
      </div>
    </Card>
  );
};
