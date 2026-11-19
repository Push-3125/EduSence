import React from 'react';
import { Navigate, useLocation } from 'react-router-dom';
import { useAuthStore } from '../../stores/auth';
import { Skeleton } from '../ui/Skeleton';

export const ProtectedRoute: React.FC<{ children: React.ReactNode }> = ({ children }) => {
  const { user, isAuthenticated, isInitialized, isLoading } = useAuthStore();
  const location = useLocation();

  if (!isInitialized || isLoading) {
    return (
      <div className="min-h-screen bg-[#F3F4F6] flex flex-col items-center justify-center p-6 space-y-4">
        <div className="w-12 h-12 rounded-2xl bg-[#EDE9FE] animate-pulse flex items-center justify-center text-[#7C3AED] font-bold text-lg">
          ES
        </div>
        <p className="text-sm text-[#94A3B8]">Đang khởi tạo phiên làm việc...</p>
        <Skeleton className="h-4 w-48" />
      </div>
    );
  }

  if (!isAuthenticated) {
    return <Navigate to={`/login?redirect=${encodeURIComponent(location.pathname)}`} replace />;
  }

  // Tài khoản admin không dùng trang của người học, chuyển thẳng qua trang quản trị
  if (user?.role === 'admin') {
    return <Navigate to="/admin/users" replace />;
  }

  return <>{children}</>;
};
