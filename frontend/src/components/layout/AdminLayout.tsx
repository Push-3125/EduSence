import React from 'react';
import { NavLink, Outlet, useNavigate } from 'react-router-dom';
import { Users, BarChart3, Sliders, LogOut, Shield, Activity } from 'lucide-react';
import { useAuthStore } from '../../stores/auth';
import { MockBanner } from '../MockBanner';
import { ToastContainer } from '../ui/Toast';
import { Badge } from '../ui/Badge';

export const AdminLayout: React.FC = () => {
  const { user, logoutSession } = useAuthStore();
  const navigate = useNavigate();

  const handleLogout = async () => {
    await logoutSession();
    navigate('/login');
  };

  return (
    <div className="min-h-screen bg-[#F3F4F6] flex flex-col font-sans text-[#334155]">
      <MockBanner />

      <div className="flex flex-1 relative">
        {/* Admin Sidebar */}
        <aside
          aria-label="Điều hướng quản trị"
          className="hidden md:flex flex-col w-68 bg-white border-r border-[#E5E7EB] shrink-0 sticky top-0 h-[calc(100vh-33px)] overflow-y-auto"
        >
          <div className="p-6 border-b border-[#E5E7EB] flex items-center justify-between">
            <div className="flex items-center gap-3">
              <Shield className="w-7 h-7 text-[#6D28D9] shrink-0" strokeWidth={2.2} />
              <div>
                <span className="text-base font-extrabold text-[#334155] tracking-tight block leading-tight">
                  EduSense Studio
                </span>
                <span className="text-[10px] font-mono font-bold text-[#7C3AED] uppercase tracking-widest block mt-0.5">
                  ADMIN CONSOLE
                </span>
              </div>
            </div>
          </div>

          <div className="px-6 pt-5 pb-2">
            <span className="text-[10px] font-mono font-bold uppercase tracking-wider text-[#94A3B8]">
              Quản trị vận hành
            </span>
          </div>

          <nav className="px-4 space-y-1.5 flex-1">
            <NavLink
              to="/admin/users"
              className={({ isActive }) =>
                `flex items-center gap-3 px-3.5 py-2.5 rounded-xl text-sm font-bold transition-all ${
                  isActive
                    ? 'bg-[#EDE9FE] text-[#6D28D9] shadow-2xs'
                    : 'text-[#334155] hover:bg-[#F3F4F6] hover:text-[#6D28D9]'
                }`
              }
            >
              <Users className="w-5 h-5" strokeWidth={2.2} />
              <span>Quản lý Người học</span>
            </NavLink>

            <NavLink
              to="/admin/stats"
              className={({ isActive }) =>
                `flex items-center gap-3 px-3.5 py-2.5 rounded-xl text-sm font-bold transition-all ${
                  isActive
                    ? 'bg-[#EDE9FE] text-[#6D28D9] shadow-2xs'
                    : 'text-[#334155] hover:bg-[#F3F4F6] hover:text-[#6D28D9]'
                }`
              }
            >
              <BarChart3 className="w-5 h-5" strokeWidth={2.2} />
              <span>Thống kê AI & Hệ thống</span>
            </NavLink>

            <NavLink
              to="/admin/quotas"
              className={({ isActive }) =>
                `flex items-center gap-3 px-3.5 py-2.5 rounded-xl text-sm font-bold transition-all ${
                  isActive
                    ? 'bg-[#EDE9FE] text-[#6D28D9] shadow-2xs'
                    : 'text-[#334155] hover:bg-[#F3F4F6] hover:text-[#6D28D9]'
                }`
              }
            >
              <Sliders className="w-5 h-5" strokeWidth={2.2} />
              <span>Hạn ngạch AI (Quotas)</span>
            </NavLink>
          </nav>

          <div className="p-4 border-t border-[#E5E7EB] space-y-3">
            <div className="px-3 py-2.5 rounded-xl bg-[#F8FAFC] border border-[#E5E7EB] flex items-center justify-between text-xs">
              <span className="text-[#64748B] font-medium flex items-center gap-1.5">
                <Activity className="w-3.5 h-3.5 text-emerald-600" strokeWidth={2.2} />
                API Gateway
              </span>
              <span className="font-mono font-bold text-emerald-700 text-[11px]">● ONLINE</span>
            </div>

            <button
              type="button"
              onClick={handleLogout}
              className="w-full flex items-center justify-center gap-2 text-xs font-bold text-red-600 p-2.5 rounded-xl hover:bg-red-50 transition-colors cursor-pointer border border-transparent hover:border-red-200"
            >
              <LogOut className="w-4.5 h-4.5" strokeWidth={2.2} />
              <span>Đăng xuất hệ thống</span>
            </button>
          </div>
        </aside>

        {/* Admin Content Area */}
        <div className="flex-1 flex flex-col min-w-0">
          <header className="h-16 bg-white/95 backdrop-blur-md border-b border-[#E5E7EB] px-4 sm:px-6 flex items-center justify-between shrink-0 sticky top-0 z-20">
            <div className="flex items-center gap-2.5">
              <Badge variant="primary">Admin Portal</Badge>
              <span className="text-xs text-[#E5E7EB] hidden sm:inline">|</span>
              <span className="text-xs text-[#64748B] hidden sm:inline">
                Phiên quản trị: <strong className="text-[#334155] font-mono">{user?.email}</strong>
              </span>
            </div>

            {/* Mobile Admin Nav Links */}
            <div className="flex md:hidden items-center gap-1">
              <NavLink
                to="/admin/users"
                className={({ isActive }) =>
                  `px-2.5 py-1.5 rounded-lg text-xs font-bold ${
                    isActive ? 'bg-[#EDE9FE] text-[#6D28D9]' : 'text-[#64748B]'
                  }`
                }
              >
                Học viên
              </NavLink>
              <NavLink
                to="/admin/stats"
                className={({ isActive }) =>
                  `px-2.5 py-1.5 rounded-lg text-xs font-bold ${
                    isActive ? 'bg-[#EDE9FE] text-[#6D28D9]' : 'text-[#64748B]'
                  }`
                }
              >
                Thống kê
              </NavLink>
              <NavLink
                to="/admin/quotas"
                className={({ isActive }) =>
                  `px-2.5 py-1.5 rounded-lg text-xs font-bold ${
                    isActive ? 'bg-[#EDE9FE] text-[#6D28D9]' : 'text-[#64748B]'
                  }`
                }
              >
                Quotas
              </NavLink>
            </div>

            <div className="flex items-center gap-3">
              <button
                type="button"
                onClick={handleLogout}
                className="text-xs font-bold text-[#EF4444] hover:underline cursor-pointer flex items-center gap-1.5"
              >
                <LogOut className="w-3.5 h-3.5" strokeWidth={2.2} />
                <span className="hidden sm:inline">Đăng xuất</span>
              </button>
            </div>
          </header>

          <main className="flex-1 p-4 sm:p-6 lg:p-8 max-w-7xl w-full mx-auto">
            <Outlet />
          </main>
        </div>
      </div>

      <ToastContainer />
    </div>
  );
};
