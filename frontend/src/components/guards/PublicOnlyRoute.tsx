import React from 'react';
import { Navigate, useSearchParams } from 'react-router-dom';
import { useAuthStore } from '../../stores/auth';

export const PublicOnlyRoute: React.FC<{ children: React.ReactNode }> = ({ children }) => {
  const { user, isAuthenticated, isInitialized } = useAuthStore();
  const [searchParams] = useSearchParams();

  if (isInitialized && isAuthenticated) {
    if (user?.role === 'admin') {
      return <Navigate to="/admin/users" replace />;
    }
    const redirectUrl = searchParams.get('redirect') || '/dashboard';
    return <Navigate to={redirectUrl} replace />;
  }

  return <>{children}</>;
};
