import React, { useState } from 'react';
import { Link } from 'react-router-dom';
import { KeyRound, ArrowLeft } from 'lucide-react';
import { Card } from '../../components/ui/Card';
import { Input } from '../../components/ui/Input';
import { Button } from '../../components/ui/Button';
import { useUIStore } from '../../stores/ui';
import * as authApi from '../../api/auth';

export const ForgotPasswordPage: React.FC = () => {
  const [email, setEmail] = useState('');
  const [isLoading, setIsLoading] = useState(false);
  const [devToken, setDevToken] = useState<string | null>(null);
  const { addToast } = useUIStore();

  const handleSubmit = async (e: React.FormEvent) => {
    e.preventDefault();
    setIsLoading(true);
    try {
      const res = await authApi.requestPasswordReset({ email });
      if (res.dev_token) {
        setDevToken(res.dev_token);
      }
      addToast({
        title: 'Đã gửi yêu cầu',
        description: res.message || 'Vui lòng kiểm tra hộp thư email của bạn.',
        variant: 'success',
      });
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
          Nhập email đăng ký của bạn để nhận liên kết khôi phục mật khẩu.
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

      {devToken && (
        <div className="mt-4 p-3 bg-amber-50 border border-amber-200 rounded-xl text-xs text-amber-900">
          <p className="font-semibold mb-1">Mã Dev Token (Môi trường phát triển):</p>
          <code className="block p-1.5 bg-white rounded border border-amber-200 break-all select-all">
            {devToken}
          </code>
          <Link
            to={`/reset-password?token=${devToken}`}
            className="inline-block mt-2 font-medium text-[#7C3AED] hover:underline"
          >
            Chuyển đến trang Đặt lại mật khẩu với token này &rarr;
          </Link>
        </div>
      )}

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
