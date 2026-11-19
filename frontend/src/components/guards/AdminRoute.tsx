import React from 'react';
import { Navigate, useLocation } from 'react-router-dom';
import { useAuthStore } from '../../stores/auth';
import { Skeleton } from '../ui/Skeleton';
import { Card } from '../ui/Card';
import { Button } from '../ui/Button';
import { ShieldAlert } from 'lucide-react';
import { Link } from 'react-router-dom';

export const AdminRoute: React.FC<{ children: React.ReactNode }> = ({ children }) => {
  const { user, isAuthenticated, isInitialized, isLoading } = useAuthStore();
  const location = useLocation();

  if (!isInitialized || isLoading) {
    return (
      <div className="min-h-screen bg-[#F3F4F6] flex flex-col items-center justify-center p-6 space-y-4">
        <div className="w-12 h-12 rounded-2xl bg-[#EDE9FE] animate-pulse flex items-center justify-center text-[#7C3AED] font-bold text-lg">
          ES
        </div>
        <Skeleton className="h-4 w-48" />
      </div>
    );
  }

  if (!isAuthenticated) {
    return <Navigate to={`/login?redirect=${encodeURIComponent(location.pathname)}`} replace />;
  }

  if (user?.role !== 'admin') {
    return (
      <div className="min-h-screen bg-[#F3F4F6] flex items-center justify-center p-6">
        <Card className="max-w-md w-full text-center">
          <ShieldAlert className="w-12 h-12 text-red-600 mx-auto mb-4" strokeWidth={2.2} />
          <h2 className="text-lg font-bold text-[#334155] mb-2">Không có quyền truy cập</h2>
          <p className="text-sm text-[#94A3B8] mb-6">
            Phân hệ Quản trị viên chỉ dành cho tài khoản có vai trò <strong>admin</strong>.
          </p>
          <div className="flex flex-col gap-2">
            <Link to="/dashboard">
              <Button variant="primary" className="w-full">
                Quay lại Bảng điều khiển người học
              </Button>
            </Link>
          </div>
        </Card>
      </div>
    );
  }

  return <>{children}</>;
};
