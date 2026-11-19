import React, { useState } from 'react';
import { Link, useNavigate, useSearchParams } from 'react-router-dom';
import { Lock, ArrowLeft } from 'lucide-react';
import { Card } from '../../components/ui/Card';
import { Input } from '../../components/ui/Input';
import { Button } from '../../components/ui/Button';
import { useUIStore } from '../../stores/ui';
import * as authApi from '../../api/auth';

export const ResetPasswordPage: React.FC = () => {
  const [searchParams] = useSearchParams();
  const tokenFromUrl = searchParams.get('token') || '';
  const [token, setToken] = useState(tokenFromUrl);
  const [newPassword, setNewPassword] = useState('');
  const [isLoading, setIsLoading] = useState(false);
  const { addToast } = useUIStore();
  const navigate = useNavigate();

  const handleSubmit = async (e: React.FormEvent) => {
    e.preventDefault();
    setIsLoading(true);
    try {
      await authApi.confirmPasswordReset({ token, new_password: newPassword });
      addToast({
        title: 'Đặt lại mật khẩu thành công',
        description: 'Bạn có thể đăng nhập với mật khẩu mới ngay bây giờ.',
        variant: 'success',
      });
      navigate('/login');
    } catch {
      addToast({
        title: 'Đặt lại mật khẩu thất bại',
        description: 'Mã OTP không hợp lệ hoặc đã hết hạn.',
        variant: 'error',
      });
    } finally {
      setIsLoading(false);
    }
  };

  return (
    <Card className="p-8">
      <div className="text-center mb-6">
        <Lock className="w-10 h-10 text-[#6D28D9] mx-auto mb-3" strokeWidth={2.2} />
        <h1 className="text-xl font-bold text-[#334155]">Đặt lại mật khẩu</h1>
        <p className="text-xs text-[#94A3B8] mt-1">Thiết lập mật khẩu mới cho tài khoản của bạn.</p>
      </div>

      <form onSubmit={handleSubmit} className="space-y-4">
        <Input
          label="Mã OTP 6 số"
          value={token}
          onChange={(e) => setToken(e.target.value.replace(/\D/g, '').slice(0, 6))}
          placeholder="Nhập mã OTP 6 chữ số"
          inputMode="numeric"
          maxLength={6}
          required
        />

        <Input
          label="Mật khẩu mới"
          type="password"
          value={newPassword}
          onChange={(e) => setNewPassword(e.target.value)}
          placeholder="Tối thiểu 8 ký tự"
          required
        />

        <Button type="submit" variant="primary" className="w-full mt-2" isLoading={isLoading}>
          Xác nhận đổi mật khẩu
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
