import React, { useEffect, useState, useRef } from 'react';
import { NavLink, Outlet, useLocation, useNavigate } from 'react-router-dom';
import {
  Star,
  LayoutGrid,
  BookOpen,
  GitBranch,
  Sparkles,
  ChevronDown,
  Search,
  Bell,
  Menu,
  X,
  LogOut,
  User,
  Zap,
  FileText,
  CheckSquare,
  GraduationCap,
  Calendar,
  HelpCircle,
  Settings,
  Shield,
  Palette,
} from 'lucide-react';
import { useAuthStore } from '../../stores/auth';
import { useUIStore } from '../../stores/ui';
import * as notificationsApi from '../../api/notifications';
import { MockBanner } from '../MockBanner';
import { ToastContainer } from '../ui/Toast';
import { Badge } from '../ui/Badge';

export const LearnerLayout: React.FC = () => {
  const { user, logoutSession } = useAuthStore();
  const { isMobileDrawerOpen, setMobileDrawerOpen } = useUIStore();
  const [unreadCount, setUnreadCount] = useState<number>(0);
  const [isProfileMenuOpen, setIsProfileMenuOpen] = useState(false);
  const [isAiToolsOpen, setIsAiToolsOpen] = useState(false);
  const [globalSearch, setGlobalSearch] = useState('');
  const profileMenuRef = useRef<HTMLDivElement>(null);
  const aiToolsRef = useRef<HTMLDivElement>(null);
  const location = useLocation();
  const navigate = useNavigate();

  const handleGlobalSearchSubmit = (e: React.FormEvent) => {
    e.preventDefault();
    if (!globalSearch.trim()) return;
    // Tìm kiếm / lọc ở client bằng query param, không gọi endpoint tìm kiếm từ xa
    navigate(`/documents?q=${encodeURIComponent(globalSearch.trim())}`);
  };

  // Đọc số thông báo chưa đọc từ GET /notifications/unread-count
  useEffect(() => {
    let isMounted = true;
    notificationsApi
      .getUnreadCount()
      .then((res) => {
        if (isMounted) {
          const count = typeof res?.unread_count === 'number' ? res.unread_count : 0;
          setUnreadCount(count);
        }
      })
      .catch(() => {
        if (isMounted) {
          setUnreadCount(0);
        }
      });
    return () => {
      isMounted = false;
    };
  }, [location.pathname]);

  // Đóng drawer và menus khi đổi route hoặc query
  useEffect(() => {
    setMobileDrawerOpen(false);
    setIsProfileMenuOpen(false);
    setIsAiToolsOpen(false);
  }, [location.pathname, location.search, setMobileDrawerOpen]);

  // Click outside để đóng profile & ai tools menu
  useEffect(() => {
    const handleClickOutside = (e: MouseEvent) => {
      if (profileMenuRef.current && !profileMenuRef.current.contains(e.target as Node)) {
        setIsProfileMenuOpen(false);
      }
      if (aiToolsRef.current && !aiToolsRef.current.contains(e.target as Node)) {
        setIsAiToolsOpen(false);
      }
    };
    document.addEventListener('mousedown', handleClickOutside);
    return () => document.removeEventListener('mousedown', handleClickOutside);
  }, []);

  const handleLogout = async () => {
    await logoutSession();
    navigate('/login');
  };

  // Lấy chữ cái đại diện avatar (chữ Q như thiết kế)
  const getUserInitial = () => {
    if (!user?.full_name) return 'Q';
    if (user.full_name.includes('Quang')) return 'Q';
    const parts = user.full_name.trim().split(' ');
    return parts[parts.length - 1].charAt(0).toUpperCase() || 'Q';
  };

  // Xác định nhãn trang hiện tại cho breadcrumb
  const getBreadcrumbLabel = () => {
    if (location.pathname === '/' || location.pathname === '/dashboard') return 'Trang chủ';
    if (location.pathname.startsWith('/courses')) return 'Khóa học';
    if (location.pathname.startsWith('/study-plans')) return 'Lộ trình học';
    if (location.pathname.startsWith('/chat')) return 'Trợ lý AI';
    if (location.pathname.startsWith('/documents')) return 'Kho tài liệu';
    if (location.pathname.startsWith('/practice')) return 'Luyện thi & Đề';
    if (location.pathname.startsWith('/assignments')) return 'Bài tập';
    if (location.pathname.startsWith('/exams')) return 'Lịch thi';
    if (location.pathname.startsWith('/calendar')) return 'Thời khóa biểu';
    if (location.pathname.startsWith('/pricing')) return 'Nâng cấp gói';
    if (location.pathname.startsWith('/profile')) return 'Hồ sơ cá nhân';
    if (location.pathname.startsWith('/settings')) return 'Cài đặt';
    if (location.pathname.startsWith('/notifications')) return 'Thông báo';
    return 'Trang chủ';
  };

  const isAiToolsActive = [
    '/chat',
    '/documents',
    '/practice',
    '/assignments',
    '/exams',
    '/pricing',
  ].some((path) => location.pathname.startsWith(path));

  return (
    <div className="min-h-screen bg-[#F3F4F6] flex flex-col font-sans text-[#334155]">
      <MockBanner />

      {/* Top Header Navbar */}
      <header className="h-16 bg-white/95 backdrop-blur-md border-b border-[#E5E7EB] sticky top-0 z-30 shadow-[0_1px_2px_0_rgba(15,23,42,0.03)]">
        <div className="max-w-7xl mx-auto px-4 sm:px-6 lg:px-8 h-full flex items-center justify-between gap-4">
          {/* Left: Brand Logo & Title */}
          <NavLink to="/dashboard" className="flex items-center gap-3 shrink-0 group">
            <div className="w-9 h-9 rounded-xl bg-gradient-to-br from-[#7C3AED] to-[#6D28D9] text-white flex items-center justify-center font-bold shadow-sm group-hover:scale-105 transition-transform">
              <Star className="w-4.5 h-4.5 fill-white text-white" />
            </div>
            <div>
              <span className="text-lg font-extrabold text-[#334155] tracking-tight block leading-tight">
                EduSense
              </span>
              <span className="text-[9.5px] font-mono font-bold text-[#7C3AED] tracking-widest block uppercase leading-none mt-0.5">
                STUDY BUDDY
              </span>
            </div>
          </NavLink>

          {/* Center: Navigation Tabs (Desktop) */}
          <nav className="hidden md:flex items-center gap-1 lg:gap-1.5 h-full" aria-label="Điều hướng chính">
            {/* Trang chủ */}
            <NavLink
              to="/dashboard"
              className={({ isActive }) =>
                `h-16 px-3.5 flex items-center gap-2 text-sm font-bold tracking-tight transition-all border-b-2 ${
                  isActive || location.pathname === '/'
                    ? 'text-[#7C3AED] border-[#7C3AED]'
                    : 'text-[#64748B] hover:text-[#7C3AED] border-transparent'
                }`
              }
            >
              <LayoutGrid className="w-5 h-5" strokeWidth={2.2} />
              <span>Trang chủ</span>
            </NavLink>

            {/* Khóa học */}
            <NavLink
              to="/courses"
              className={({ isActive }) =>
                `h-16 px-3.5 flex items-center gap-2 text-sm font-bold tracking-tight transition-all border-b-2 ${
                  isActive
                    ? 'text-[#7C3AED] border-[#7C3AED]'
                    : 'text-[#64748B] hover:text-[#7C3AED] border-transparent'
                }`
              }
            >
              <BookOpen className="w-5 h-5" strokeWidth={2.2} />
              <span>Khóa học</span>
            </NavLink>

            {/* Lộ trình học */}
            <NavLink
              to="/study-plans"
              className={({ isActive }) =>
                `h-16 px-3.5 flex items-center gap-2 text-sm font-bold tracking-tight transition-all border-b-2 ${
                  isActive
                    ? 'text-[#7C3AED] border-[#7C3AED]'
                    : 'text-[#64748B] hover:text-[#7C3AED] border-transparent'
                }`
              }
            >
              <GitBranch className="w-5 h-5" strokeWidth={2.2} />
              <span>Lộ trình học</span>
            </NavLink>

            {/* Thời khóa biểu (Quick Top Link) */}
            <NavLink
              to="/calendar"
              className={({ isActive }) =>
                `hidden lg:flex h-16 px-3.5 items-center gap-2 text-sm font-bold tracking-tight transition-all border-b-2 ${
                  isActive
                    ? 'text-[#7C3AED] border-[#7C3AED]'
                    : 'text-[#64748B] hover:text-[#7C3AED] border-transparent'
                }`
              }
            >
              <Calendar className="w-5 h-5" strokeWidth={2.2} />
              <span>Thời khóa biểu</span>
            </NavLink>

            {/* Công cụ AI Dropdown */}
            <div className="relative h-full flex items-center" ref={aiToolsRef}>
              <button
                type="button"
                aria-expanded={isAiToolsOpen}
                onClick={() => setIsAiToolsOpen(!isAiToolsOpen)}
                className={`h-16 px-3.5 flex items-center gap-1.5 text-sm font-bold tracking-tight transition-all border-b-2 cursor-pointer ${
                  isAiToolsActive
                    ? 'text-[#7C3AED] border-[#7C3AED]'
                    : 'text-[#64748B] hover:text-[#7C3AED] border-transparent'
                }`}
              >
                <Sparkles className="w-5 h-5 text-[#7C3AED]" strokeWidth={2.2} />
                <span>Công cụ AI</span>
                <ChevronDown className={`w-4 h-4 transition-transform duration-200 ${isAiToolsOpen ? 'rotate-180 text-[#7C3AED]' : ''}`} />
              </button>

              {/* Dropdown Menu */}
              {isAiToolsOpen && (
                <div className="absolute top-full left-0 w-72 bg-white rounded-2xl shadow-xl border border-[#E5E7EB] p-2 z-50 animate-in fade-in slide-in-from-top-2">
                  <div className="px-3 py-1.5 text-[10px] font-mono font-bold text-[#94A3B8] uppercase tracking-wider">
                    Không gian Tự học Trực tuyến & AI
                  </div>
                  <NavLink
                    to="/chat"
                    className="flex items-center gap-3 px-3 py-2.5 rounded-xl text-xs font-bold text-[#334155] hover:bg-[#EDE9FE]/60 hover:text-[#6D28D9] transition-colors"
                  >
                    <Sparkles className="w-5 h-5 text-[#7C3AED] shrink-0" strokeWidth={2.2} />
                    <div>
                      <span className="block">Trợ lý AI (Hỏi đáp Tài liệu)</span>
                      <span className="text-[10px] font-normal text-[#64748B]">Hỏi đáp trực tuyến bám sát tài liệu học</span>
                    </div>
                  </NavLink>
                  <NavLink
                    to="/documents"
                    className="flex items-center gap-3 px-3 py-2.5 rounded-xl text-xs font-bold text-[#334155] hover:bg-[#EDE9FE]/60 hover:text-[#6D28D9] transition-colors"
                  >
                    <FileText className="w-5 h-5 text-[#6D28D9] shrink-0" strokeWidth={2.2} />
                    <div>
                      <span className="block">Kho tài liệu trực tuyến</span>
                      <span className="text-[10px] font-normal text-[#64748B]">Quản lý tài liệu theo từng khóa học</span>
                    </div>
                  </NavLink>
                  <NavLink
                    to="/practice"
                    className="flex items-center gap-3 px-3 py-2.5 rounded-xl text-xs font-bold text-[#334155] hover:bg-[#EDE9FE]/60 hover:text-[#6D28D9] transition-colors"
                  >
                    <HelpCircle className="w-5 h-5 text-[#6D28D9] shrink-0" strokeWidth={2.2} />
                    <div>
                      <span className="block">Luyện đề & Kiểm tra AI</span>
                      <span className="text-[10px] font-normal text-[#64748B]">Sinh đề trắc nghiệm & chấm tự luận online</span>
                    </div>
                  </NavLink>
                  <div className="my-1.5 border-t border-[#E5E7EB]" />
                  <NavLink
                    to="/assignments"
                    className="flex items-center gap-3 px-3 py-2 rounded-xl text-xs font-semibold text-[#334155] hover:bg-[#F3F4F6] hover:text-[#7C3AED]"
                  >
                    <CheckSquare className="w-5 h-5 text-[#64748B]" strokeWidth={2.2} />
                    <span>Bài tập & Nhiệm vụ</span>
                  </NavLink>
                  <NavLink
                    to="/exams"
                    className="flex items-center gap-3 px-3 py-2 rounded-xl text-xs font-semibold text-[#334155] hover:bg-[#F3F4F6] hover:text-[#7C3AED]"
                  >
                    <GraduationCap className="w-5 h-5 text-[#64748B]" strokeWidth={2.2} />
                    <span>Lịch kiểm tra trực tuyến</span>
                  </NavLink>
                </div>
              )}
            </div>
          </nav>

          {/* Right: Search, Notifications & Avatar */}
          <div className="flex items-center gap-2.5 sm:gap-3 shrink-0">
            {/* Search Input Box */}
            <form onSubmit={handleGlobalSearchSubmit} className="relative hidden md:block">
              <Search className="w-4.5 h-4.5 text-[#64748B] absolute left-3 top-1/2 -translate-y-1/2 pointer-events-none" strokeWidth={2.2} />
              <input
                type="text"
                value={globalSearch}
                onChange={(e) => setGlobalSearch(e.target.value)}
                placeholder="Tìm kiếm khóa học, tài liệu..."
                aria-label="Tìm kiếm khóa học hoặc tài liệu"
                className="w-44 lg:w-60 pl-9.5 pr-3.5 py-1.5 bg-[#F8FAFC] hover:bg-white focus:bg-white border border-[#E5E7EB] rounded-xl text-xs text-[#334155] placeholder:text-[#94A3B8] transition-all focus:outline-none focus:ring-2 focus:ring-[#7C3AED] focus:border-[#7C3AED]"
              />
            </form>

            {/* Notification Bell */}
            <NavLink
              to="/notifications"
              aria-label={`Xem thông báo (${unreadCount} chưa đọc)`}
              className="relative p-2 rounded-xl border border-[#E5E7EB] bg-white text-[#334155] hover:text-[#7C3AED] hover:border-[#7C3AED]/40 transition-all"
            >
              <Bell className="w-5 h-5" strokeWidth={2.2} />
              {unreadCount > 0 && (
                <span className="absolute -top-1 -right-1 min-w-[16px] h-4 px-1 rounded-full bg-[#EF4444] text-white text-[10px] font-mono font-bold flex items-center justify-center tabular-nums">
                  {unreadCount > 99 ? '99+' : unreadCount}
                </span>
              )}
            </NavLink>

            {/* Profile Avatar */}
            <div className="relative" ref={profileMenuRef}>
              <button
                type="button"
                onClick={() => setIsProfileMenuOpen(!isProfileMenuOpen)}
                aria-label="Mở menu tài khoản"
                aria-expanded={isProfileMenuOpen}
                className="w-9 h-9 rounded-full bg-[#EDE9FE] text-[#6D28D9] border border-[#DDD6FE] font-extrabold text-xs flex items-center justify-center cursor-pointer hover:ring-2 hover:ring-[#7C3AED]/30 transition-all shadow-2xs"
              >
                {getUserInitial()}
              </button>

              {/* Profile Dropdown Menu */}
              {isProfileMenuOpen && (
                <div className="absolute right-0 top-full mt-2 w-68 bg-white rounded-2xl shadow-xl border border-[#E5E7EB] py-2 z-50 animate-in fade-in slide-in-from-top-2">
                  <div className="px-4 py-3 border-b border-[#E5E7EB] bg-[#F8FAFC]/60">
                    <p className="text-xs font-extrabold text-[#334155] truncate">{user?.full_name || 'Người muốn học'}</p>
                    <p className="text-[11px] font-mono text-[#64748B] truncate mt-0.5">{user?.email}</p>
                    <div className="mt-2">
                      <Badge variant={user?.current_plan_code === 'pro' ? 'primary' : 'lavender'}>
                        {user?.current_plan_code === 'pro' ? 'Gói Pro' : 'Gói Miễn phí'}
                      </Badge>
                    </div>
                  </div>

                  <div className="py-1.5 px-1.5 space-y-0.5">
                    <NavLink
                      to="/profile"
                      className="flex items-center gap-2.5 px-3 py-2 rounded-xl text-xs font-bold text-[#334155] hover:bg-[#EDE9FE]/60 hover:text-[#6D28D9] transition-colors"
                    >
                      <User className="w-5 h-5 text-[#6D28D9]" strokeWidth={2.2} />
                      <span>Hồ sơ cá nhân</span>
                    </NavLink>

                    <NavLink
                      to="/pricing"
                      className="flex items-center gap-2.5 px-3 py-2 rounded-xl text-xs font-bold text-[#334155] hover:bg-[#EDE9FE]/60 hover:text-[#6D28D9] transition-colors"
                    >
                      <Zap className="w-5 h-5 text-[#6D28D9]" strokeWidth={2.2} />
                      <span>Nâng cấp gói</span>
                    </NavLink>

                    <NavLink
                      to="/settings"
                      className="flex items-center gap-2.5 px-3 py-2 rounded-xl text-xs font-bold text-[#334155] hover:bg-[#EDE9FE]/60 hover:text-[#6D28D9] transition-colors"
                    >
                      <Settings className="w-5 h-5 text-[#6D28D9]" strokeWidth={2.2} />
                      <span>Cài đặt</span>
                    </NavLink>
                  </div>

                  <div className="my-1 border-t border-[#E5E7EB]" />
                  <div className="px-1.5">
                    <button
                      type="button"
                      onClick={handleLogout}
                      className="w-full flex items-center gap-2.5 px-3 py-2 rounded-xl text-xs font-bold text-[#EF4444] hover:bg-red-50 text-left cursor-pointer transition-colors"
                    >
                      <LogOut className="w-5 h-5" strokeWidth={2.2} />
                      <span>Đăng xuất</span>
                    </button>
                  </div>
                </div>
              )}
            </div>

            {/* Mobile menu toggle button */}
            <button
              type="button"
              onClick={() => setMobileDrawerOpen(!isMobileDrawerOpen)}
              className="md:hidden p-2 rounded-xl text-[#334155] hover:bg-[#F3F4F6] cursor-pointer"
              aria-label="Mở menu điều hướng"
            >
              <Menu className="w-5 h-5" strokeWidth={2.2} />
            </button>
          </div>
        </div>
      </header>

      {/* Mobile Drawer */}
      {isMobileDrawerOpen && (
        <div className="fixed inset-0 z-50 flex md:hidden bg-black/40 backdrop-blur-xs animate-in fade-in">
          <div className="w-72 bg-white h-full p-6 shadow-2xl flex flex-col justify-between overflow-y-auto">
            <div>
              <div className="flex items-center justify-between pb-4 border-b border-[#E5E7EB]">
                <div className="flex items-center gap-2.5">
                  <div className="w-8 h-8 rounded-xl bg-[#7C3AED] text-white flex items-center justify-center font-bold">
                    <Star className="w-4 h-4 fill-white" />
                  </div>
                  <div>
                    <span className="font-extrabold text-[#334155] text-base">EduSense</span>
                    <span className="text-[9px] font-bold text-[#7C3AED] block">STUDY BUDDY</span>
                  </div>
                </div>
                <button
                  type="button"
                  onClick={() => setMobileDrawerOpen(false)}
                  className="p-1.5 rounded-lg text-[#94A3B8] hover:text-[#334155]"
                >
                  <X className="w-5 h-5" />
                </button>
              </div>

              <nav className="py-4 space-y-1">
                <NavLink
                  to="/dashboard"
                  className={({ isActive }) =>
                    `flex items-center gap-3 px-3.5 py-2.5 rounded-xl text-sm font-semibold transition-colors ${
                      isActive ? 'bg-[#EDE9FE] text-[#7C3AED]' : 'text-[#334155] hover:bg-[#F3F4F6]'
                    }`
                  }
                >
                  <LayoutGrid className="w-4 h-4" />
                  <span>Trang chủ</span>
                </NavLink>

                <NavLink
                  to="/courses"
                  className={({ isActive }) =>
                    `flex items-center gap-3 px-3.5 py-2.5 rounded-xl text-sm font-semibold transition-colors ${
                      isActive ? 'bg-[#EDE9FE] text-[#7C3AED]' : 'text-[#334155] hover:bg-[#F3F4F6]'
                    }`
                  }
                >
                  <BookOpen className="w-4 h-4" />
                  <span>Khóa học</span>
                </NavLink>

                <NavLink
                  to="/study-plans"
                  className={({ isActive }) =>
                    `flex items-center gap-3 px-3.5 py-2.5 rounded-xl text-sm font-semibold transition-colors ${
                      isActive ? 'bg-[#EDE9FE] text-[#7C3AED]' : 'text-[#334155] hover:bg-[#F3F4F6]'
                    }`
                  }
                >
                  <GitBranch className="w-4 h-4" />
                  <span>Lộ trình học</span>
                </NavLink>

                <div className="pt-2 pb-1 px-3 text-[11px] font-bold text-[#94A3B8] uppercase">
                  Công cụ học tập & AI
                </div>

                <NavLink
                  to="/chat"
                  className={({ isActive }) =>
                    `flex items-center gap-3 px-3.5 py-2 rounded-xl text-xs font-semibold ${
                      isActive ? 'bg-[#EDE9FE] text-[#7C3AED]' : 'text-[#334155] hover:bg-[#F3F4F6]'
                    }`
                  }
                >
                  <Sparkles className="w-4 h-4 text-[#7C3AED]" />
                  <span>Trợ lý AI</span>
                </NavLink>

                <NavLink
                  to="/documents"
                  className={({ isActive }) =>
                    `flex items-center gap-3 px-3.5 py-2 rounded-xl text-xs font-semibold ${
                      isActive ? 'bg-[#EDE9FE] text-[#7C3AED]' : 'text-[#334155] hover:bg-[#F3F4F6]'
                    }`
                  }
                >
                  <FileText className="w-4 h-4" />
                  <span>Kho tài liệu</span>
                </NavLink>

                <NavLink
                  to="/practice"
                  className={({ isActive }) =>
                    `flex items-center gap-3 px-3.5 py-2 rounded-xl text-xs font-semibold ${
                      isActive ? 'bg-[#EDE9FE] text-[#7C3AED]' : 'text-[#334155] hover:bg-[#F3F4F6]'
                    }`
                  }
                >
                  <HelpCircle className="w-4 h-4" />
                  <span>Luyện thi & Đề</span>
                </NavLink>

                <NavLink
                  to="/assignments"
                  className={({ isActive }) =>
                    `flex items-center gap-3 px-3.5 py-2 rounded-xl text-xs font-semibold ${
                      isActive ? 'bg-[#EDE9FE] text-[#7C3AED]' : 'text-[#334155] hover:bg-[#F3F4F6]'
                    }`
                  }
                >
                  <CheckSquare className="w-4 h-4" />
                  <span>Bài tập</span>
                </NavLink>

                <NavLink
                  to="/exams"
                  className={({ isActive }) =>
                    `flex items-center gap-3 px-3.5 py-2 rounded-xl text-xs font-semibold ${
                      isActive ? 'bg-[#EDE9FE] text-[#7C3AED]' : 'text-[#334155] hover:bg-[#F3F4F6]'
                    }`
                  }
                >
                  <GraduationCap className="w-4 h-4" />
                  <span>Lịch thi</span>
                </NavLink>

                <NavLink
                  to="/calendar"
                  className={({ isActive }) =>
                    `flex items-center gap-3 px-3.5 py-2 rounded-xl text-xs font-semibold ${
                      isActive ? 'bg-[#EDE9FE] text-[#7C3AED]' : 'text-[#334155] hover:bg-[#F3F4F6]'
                    }`
                  }
                >
                  <Calendar className="w-4 h-4" />
                  <span>Thời khóa biểu</span>
                </NavLink>

                <NavLink
                  to="/pricing"
                  className={({ isActive }) =>
                    `flex items-center gap-3 px-3.5 py-2 rounded-xl text-xs font-semibold ${
                      isActive ? 'bg-[#EDE9FE] text-[#7C3AED]' : 'text-[#334155] hover:bg-[#F3F4F6]'
                    }`
                  }
                >
                  <Zap className="w-4 h-4 text-[#7C3AED]" />
                  <span>Gói cước Pro</span>
                </NavLink>
              </nav>
            </div>

            <div className="pt-4 border-t border-[#E5E7EB]">
              <button
                type="button"
                onClick={handleLogout}
                className="w-full flex items-center gap-2.5 p-2 rounded-xl text-xs font-bold text-red-600 hover:bg-red-50"
              >
                <LogOut className="w-4 h-4" />
                <span>Đăng xuất</span>
              </button>
            </div>
          </div>
          <div className="flex-1" onClick={() => setMobileDrawerOpen(false)} />
        </div>
      )}

      {/* Breadcrumb Row */}
      <div className="max-w-7xl mx-auto px-4 sm:px-6 lg:px-8 pt-4 pb-1 w-full">
        <div className="flex items-center gap-1.5 text-xs text-[#94A3B8]">
          <NavLink to="/dashboard" className="hover:text-[#7C3AED] transition-colors">
            Trang chủ
          </NavLink>
          <span>/</span>
          <span className="text-[#64748B] font-medium">{getBreadcrumbLabel()}</span>
        </div>
      </div>

      {/* Main Content Area */}
      <main className="max-w-7xl mx-auto px-4 sm:px-6 lg:px-8 py-4 w-full flex-1">
        <Outlet />
      </main>

      <ToastContainer />
    </div>
  );
};
