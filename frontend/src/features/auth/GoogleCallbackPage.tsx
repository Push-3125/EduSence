import React, { useEffect, useRef, useState } from 'react';
import { useNavigate, useSearchParams } from 'react-router-dom';
import { Card } from '../../components/ui/Card';
import { Skeleton } from '../../components/ui/Skeleton';
import { useAuthStore } from '../../stores/auth';
import { useUIStore } from '../../stores/ui';
import * as authApi from '../../api/auth';

export const GoogleCallbackPage: React.FC = () => {
  const [searchParams] = useSearchParams();
  const [error, setError] = useState<string | null>(null);
  const { setSession } = useAuthStore();
  const { addToast } = useUIStore();
  const navigate = useNavigate();
  const hasExecutedRef = useRef(false);

  useEffect(() => {
    // Tránh gọi lặp do React 19 / StrictMode mounting 2 lần (Google authorization code chỉ dùng được 1 lần)
    if (hasExecutedRef.current) return;

    // Đọc các tham số Backend chuyển tiếp sang Frontend:
    // Thành công: ?code=...&state=... (backend/app/api/v1/auth.py dòng 632)
    // Thất bại: ?error=... (backend/app/api/v1/auth.py dòng 616)
    const errorParam = searchParams.get('error');
    const errorDesc = searchParams.get('error_description');
    const code = searchParams.get('code');
    const state = searchParams.get('state');

    if (errorParam || errorDesc) {
      setError(errorDesc || errorParam || 'Xác thực Google bị từ chối hoặc đã xảy ra lỗi.');
      return;
    }

    if (!code) {
      setError('Không nhận được mã ủy quyền (code) từ cổng Google.');
      return;
    }

    hasExecutedRef.current = true;

    // Gọi POST /api/v1/auth/google/callback để đổi lấy JWT Access & Refresh Token
    authApi
      .googleCallback({
        code: code.trim(),
        state: state ? state.trim() : null,
      })
      .then((res) => {
        setSession(res.user, {
          access_token: res.access_token,
          refresh_token: res.refresh_token,
        });
        addToast({
          title: 'Đăng nhập Google thành công',
          description: `Xin chào ${res.user.full_name}!`,
          variant: 'success',
        });
        if (res.user.role === 'admin') {
          navigate('/admin/users', { replace: true });
        } else {
          navigate('/dashboard', { replace: true });
        }
      })
      .catch((err) => {
        const errorMsg =
          err instanceof Error
            ? err.message
            : 'Xác thực mã Google không thành công. Vui lòng đăng nhập lại.';
        setError(errorMsg);
      });
  }, [searchParams, setSession, addToast, navigate]);

  return (
    <Card className="p-8 text-center max-w-md mx-auto">
      {error ? (
        <div className="space-y-3">
          <p className="text-sm font-semibold text-[#EF4444]">{error}</p>
          <button
            type="button"
            onClick={() => navigate('/login')}
            className="text-xs text-[#7C3AED] hover:underline cursor-pointer font-bold"
          >
            Quay lại trang Đăng nhập
          </button>
        </div>
      ) : (
        <div className="space-y-3">
          <p className="text-sm font-medium text-[#334155]">Đang hoàn tất đăng nhập Google...</p>
          <Skeleton className="h-4 w-40 mx-auto" />
        </div>
      )}
    </Card>
  );
};
