import React from 'react';
import { useNavigate } from 'react-router-dom';
import { Database, ShieldCheck, UserCheck } from 'lucide-react';
import { isMockEnabled } from '../lib/env';
import { useAuthStore } from '../stores/auth';

export const MockBanner: React.FC = () => {
  const user = useAuthStore((state) => state.user);
  const switchMockRole = useAuthStore((state) => state.switchMockRole);
  const navigate = useNavigate();

  if (!isMockEnabled()) return null;

  const handleRoleToggle = async () => {
    const nextRole = user?.role === 'admin' ? 'student' : 'admin';
    await switchMockRole(nextRole);
    if (nextRole === 'admin') {
      navigate('/admin/users');
    } else {
      navigate('/dashboard');
    }
  };

  return (
    <aside
      aria-label="Thông báo chế độ dữ liệu"
      className="bg-[#EDE9FE] border-b border-[#DDD6FE] text-[#6D28D9] px-4 py-1.5 text-xs font-medium flex items-center justify-between flex-wrap gap-2 sticky top-0 z-40"
    >
      <div className="flex items-center gap-2">
        <Database className="w-3.5 h-3.5 shrink-0" aria-hidden="true" />
        <span>Đang dùng dữ liệu mô phỏng (Mock Mode: VITE_USE_MOCK=true)</span>
      </div>

      <div className="flex items-center gap-2 text-xs">
        <span className="text-[#6D28D9]/80 hidden sm:inline">
          Đang xem với vai trò: <strong>{user?.role === 'admin' ? 'Quản trị viên (Admin)' : 'Người học (Student)'}</strong>
        </span>
        <button
          type="button"
          onClick={handleRoleToggle}
          className="inline-flex items-center gap-1 px-2 py-0.5 rounded-md bg-white border border-[#DDD6FE] text-[#7C3AED] hover:bg-[#F5F3FF] transition-colors cursor-pointer text-xs font-semibold shadow-xs"
        >
          {user?.role === 'admin' ? (
            <>
              <UserCheck className="w-3 h-3" />
              Chuyển sang Student
            </>
          ) : (
            <>
              <ShieldCheck className="w-3 h-3" />
              Chuyển sang Admin
            </>
          )}
        </button>
      </div>
    </aside>
  );
};
