import React, { useEffect, useState, useRef, useMemo } from 'react';
import { NavLink, Outlet, useLocation, useMatch, useNavigate } from 'react-router-dom';
import { useQuery } from '@tanstack/react-query';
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
  Database,
} from 'lucide-react';
import { useAuthStore } from '../../stores/auth';
import { useUIStore } from '../../stores/ui';
import * as notificationsApi from '../../api/notifications';
import * as documentsApi from '../../api/documents';
import { useCourse, useCourses, useCourseChapterDetail } from '../../features/courses/hooks';
import { useCurrentSubscription } from '../../features/pricing/hooks';
import { MockBanner } from '../MockBanner';
import { ToastContainer } from '../ui/Toast';
import { Badge } from '../ui/Badge';

export interface BreadcrumbSegment {
  label: string;
  to?: string;
  title?: string;
  isCurrent?: boolean;
}

export function buildLearnerBreadcrumbItems(
  pathname: string,
  options?: {
    courseId?: string;
    courseName?: string;
    chapterId?: string;
    chapterIndex?: number;
    chapterTitle?: string;
  }
): BreadcrumbSegment[] {
  const chapterMatch = /^\/courses\/([^/]+)\/chapters\/([^/]+)\/?$/.exec(pathname);
  const courseMatch = /^\/courses\/([^/]+)\/?$/.exec(pathname);

  if (chapterMatch) {
    const cId = options?.courseId ?? chapterMatch[1];
    const chId = options?.chapterId ?? chapterMatch[2];
    const chapterLabel =
      options?.chapterIndex != null && options?.chapterTitle
        ? `Chương ${options.chapterIndex}: ${options.chapterTitle}`
        : `Chương ${chId}`;
    return [
      { label: 'Trang chủ', to: '/dashboard' },
      { label: 'Khóa học', to: '/courses' },
      { label: 'Chi tiết môn học', to: `/courses/${cId}`, title: options?.courseName },
      { label: chapterLabel, isCurrent: true },
    ];
  }

  if (courseMatch) {
    return [
      { label: 'Trang chủ', to: '/dashboard' },
      { label: 'Khóa học', to: '/courses' },
      { label: 'Chi tiết môn học', title: options?.courseName, isCurrent: true },
    ];
  }

  let currentLabel = 'Trang chủ';
  if (pathname.startsWith('/courses')) currentLabel = 'Khóa học';
  else if (pathname.startsWith('/study-plans')) currentLabel = 'Lộ trình học';
  else if (pathname.startsWith('/chat')) currentLabel = 'Trợ lý AI';
  else if (pathname.startsWith('/documents')) currentLabel = 'Kho tài liệu';
  else if (pathname.startsWith('/practice')) currentLabel = 'Luyện thi & Đề';
  else if (pathname.startsWith('/question-bank')) currentLabel = 'Ngân hàng câu hỏi';
  else if (pathname.startsWith('/assignments')) currentLabel = 'Bài tập';
  else if (pathname.startsWith('/exams')) currentLabel = 'Lịch thi';
  else if (pathname.startsWith('/calendar')) currentLabel = 'Thời khóa biểu';
  else if (pathname.startsWith('/pricing')) currentLabel = 'Nâng cấp gói';
  else if (pathname.startsWith('/profile')) currentLabel = 'Hồ sơ cá nhân';
  else if (pathname.startsWith('/settings')) currentLabel = 'Cài đặt';
  else if (pathname.startsWith('/notifications')) currentLabel = 'Thông báo';

  return [
    { label: 'Trang chủ', to: '/dashboard' },
    { label: currentLabel, isCurrent: true },
  ];
}

export const LearnerBreadcrumb: React.FC = () => {
  const location = useLocation();
  const chapterMatch = useMatch('/courses/:courseId/chapters/:chapterId');
  const courseMatch = useMatch('/courses/:id');
  const activeCourseId = chapterMatch?.params.courseId ?? courseMatch?.params.id;
  const activeChapterId = chapterMatch?.params.chapterId;

  const { data: activeCourse } = useCourse(activeCourseId);
  const { data: activeChapter } = useCourseChapterDetail(activeCourseId, activeChapterId);

  const items = buildLearnerBreadcrumbItems(location.pathname, {
    courseId: activeCourseId,
    courseName: activeCourse?.name,
    chapterId: activeChapterId,
    chapterIndex: activeChapter?.chapter_index,
    chapterTitle: activeChapter?.title,
  });

  return (
    <nav
      aria-label="Breadcrumb"
      className="sticky top-16 z-20 bg-surface/95 backdrop-blur-md border-b border-border"
    >
      <div className="max-w-7xl mx-auto px-4 sm:px-6 lg:px-8 py-2.5 w-full">
        <ol className="flex items-center gap-1.5 text-xs text-text-muted overflow-x-auto overflow-y-hidden whitespace-nowrap">
          {items.map((item, idx) => (
            <React.Fragment key={`${item.label}-${idx}`}>
              {idx > 0 && (
                <li aria-hidden="true" className="shrink-0">
                  /
                </li>
              )}
              <li className={item.isCurrent ? 'min-w-0' : 'shrink-0'}>
                {item.to && !item.isCurrent ? (
                  <NavLink
                    to={item.to}
                    title={item.title}
                    className="hover:text-primary-text transition-colors py-1"
                  >
                    {item.label}
                  </NavLink>
                ) : (
                  <span
                    aria-current={item.isCurrent ? 'page' : undefined}
                    title={item.title}
                    className="text-text-secondary font-semibold truncate block max-w-[180px] sm:max-w-[360px]"
                  >
                    {item.label}
                  </span>
                )}
              </li>
            </React.Fragment>
          ))}
        </ol>
      </div>
    </nav>
  );
};

export const LearnerLayout: React.FC = () => {
  const { user, logoutSession } = useAuthStore();
  const { isMobileDrawerOpen, setMobileDrawerOpen } = useUIStore();
  const [unreadCount, setUnreadCount] = useState<number>(0);
  const [isProfileMenuOpen, setIsProfileMenuOpen] = useState(false);
  const [isAiToolsOpen, setIsAiToolsOpen] = useState(false);
  const [globalSearch, setGlobalSearch] = useState('');
  const [debouncedSearch, setDebouncedSearch] = useState('');
  const [isSearchOpen, setIsSearchOpen] = useState(false);
  const profileMenuRef = useRef<HTMLDivElement>(null);
  const aiToolsRef = useRef<HTMLDivElement>(null);
  const searchContainerRef = useRef<HTMLDivElement>(null);
  const location = useLocation();
  const navigate = useNavigate();

  useEffect(() => {
    const timer = window.setTimeout(() => {
      setDebouncedSearch(globalSearch.trim());
    }, 250);
    return () => window.clearTimeout(timer);
  }, [globalSearch]);

  const { data: coursesListData } = useCourses();
  const { data: searchedDocsData, isFetching: isSearchingDocs } = useQuery({
    queryKey: ['global-search-docs', debouncedSearch],
    queryFn: () => documentsApi.listDocuments({ q: debouncedSearch, limit: 6 }),
    enabled: debouncedSearch.length >= 1,
  });

  const normalizeSearchText = (text: string) =>
    text
      .normalize('NFD')
      .replace(/[\u0300-\u036f]/g, '')
      .toLowerCase();

  const matchedCourses = useMemo(() => {
    const q = globalSearch.trim();
    if (!q) return [];
    const normQ = normalizeSearchText(q);
    return (coursesListData?.items || [])
      .filter(
        (c) =>
          normalizeSearchText(c.name).includes(normQ) ||
          normalizeSearchText(c.course_code || '').includes(normQ)
      )
      .slice(0, 4);
  }, [coursesListData, globalSearch]);

  const matchedDocs = useMemo(() => {
    if (!debouncedSearch) return [];
    return (searchedDocsData?.items || []).slice(0, 5);
  }, [searchedDocsData, debouncedSearch]);

  const handleGlobalSearchSubmit = (e: React.FormEvent) => {
    e.preventDefault();
    const q = globalSearch.trim();
    if (!q) return;
    setIsSearchOpen(false);
    if (matchedCourses.length > 0 && matchedDocs.length === 0) {
      navigate(`/courses?q=${encodeURIComponent(q)}`);
    } else {
      navigate(`/documents?q=${encodeURIComponent(q)}`);
    }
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

  const { data: currentSubscription } = useCurrentSubscription();
  const isProSubscribed = Boolean(
    currentSubscription &&
      currentSubscription.is_active &&
      currentSubscription.plan_code === 'pro' &&
      currentSubscription.id
  );

  // Đóng drawer và menus khi đổi route hoặc query
  useEffect(() => {
    setMobileDrawerOpen(false);
    setIsProfileMenuOpen(false);
    setIsAiToolsOpen(false);
    setIsSearchOpen(false);
  }, [location.pathname, location.search, setMobileDrawerOpen]);

  // Click outside để đóng profile, ai tools & search menu
  useEffect(() => {
    const handleClickOutside = (e: MouseEvent) => {
      if (profileMenuRef.current && !profileMenuRef.current.contains(e.target as Node)) {
        setIsProfileMenuOpen(false);
      }
      if (aiToolsRef.current && !aiToolsRef.current.contains(e.target as Node)) {
        setIsAiToolsOpen(false);
      }
      if (searchContainerRef.current && !searchContainerRef.current.contains(e.target as Node)) {
        setIsSearchOpen(false);
      }
    };
    document.addEventListener('mousedown', handleClickOutside);
    return () => document.removeEventListener('mousedown', handleClickOutside);
  }, []);

  const handleLogout = async () => {
    await logoutSession();
    navigate('/login');
  };

  const resolvedDisplayName =
    user?.display_name?.trim() || user?.full_name?.trim() || 'Người muốn học';

  // Lấy chữ cái đại diện avatar
  const getUserInitial = () => {
    if (!user?.display_name?.trim() && !user?.full_name?.trim()) return 'Q';
    const sourceName = (user?.display_name?.trim() || user?.full_name?.trim() || '').trim();
    const parts = sourceName.split(/\s+/);
    return parts[parts.length - 1].charAt(0).toUpperCase() || 'Q';
  };

  const isAiToolsActive = [
    '/chat',
    '/documents',
    '/practice',
    '/question-bank',
    '/assignments',
    '/exams',
    '/pricing',
  ].some((path) => location.pathname.startsWith(path));

  return (
    <div className="min-h-screen bg-background flex flex-col font-sans text-text-primary">
      <MockBanner />

      {/* Top Header Navbar */}
      <header className="h-16 bg-surface/95 backdrop-blur-md border-b border-border sticky top-0 z-30 shadow-[var(--elevation-card)]">
        <div className="max-w-7xl mx-auto px-4 sm:px-6 lg:px-8 h-full flex items-center justify-between gap-4">
          {/* Left: Brand Logo & Title */}
          <NavLink to="/dashboard" className="flex items-center gap-3 shrink-0 group">
            <div className="w-9 h-9 rounded-xl bg-[image:var(--gradient-brand)] text-on-primary flex items-center justify-center font-bold shadow-sm group-hover:scale-105 motion-reduce:group-hover:scale-100 transition-transform">
              <Star className="w-4.5 h-4.5 fill-current" aria-hidden="true" />
            </div>
            <div>
              <span className="text-lg font-extrabold text-text-primary tracking-tight block leading-tight">
                EduSense
              </span>
              <span className="text-[9.5px] font-mono font-bold text-primary-text tracking-widest block uppercase leading-none mt-0.5">
                STUDY BUDDY
              </span>
            </div>
          </NavLink>

          {/* Center: Navigation Tabs (Desktop) */}
          <nav className="hidden md:flex items-center gap-1 lg:gap-1.5 h-full" aria-label="Điều hướng chính">
            <NavLink
              to="/dashboard"
              className={({ isActive }) =>
                `h-16 px-3 lg:px-3.5 flex items-center gap-2 text-sm font-bold tracking-tight transition-colors border-b-2 whitespace-nowrap ${
                  isActive || location.pathname === '/'
                    ? 'text-primary-text border-primary'
                    : 'text-text-secondary hover:text-primary-text border-transparent'
                }`
              }
            >
              <LayoutGrid className="w-5 h-5" strokeWidth={2.2} aria-hidden="true" />
              <span>Trang chủ</span>
            </NavLink>

            <NavLink
              to="/courses"
              className={({ isActive }) =>
                `h-16 px-3 lg:px-3.5 flex items-center gap-2 text-sm font-bold tracking-tight transition-colors border-b-2 whitespace-nowrap ${
                  isActive
                    ? 'text-primary-text border-primary'
                    : 'text-text-secondary hover:text-primary-text border-transparent'
                }`
              }
            >
              <BookOpen className="w-5 h-5" strokeWidth={2.2} aria-hidden="true" />
              <span>Khóa học</span>
            </NavLink>

            <NavLink
              to="/study-plans"
              className={({ isActive }) =>
                `h-16 px-3 lg:px-3.5 flex items-center gap-2 text-sm font-bold tracking-tight transition-colors border-b-2 whitespace-nowrap ${
                  isActive
                    ? 'text-primary-text border-primary'
                    : 'text-text-secondary hover:text-primary-text border-transparent'
                }`
              }
            >
              <GitBranch className="w-5 h-5" strokeWidth={2.2} aria-hidden="true" />
              <span>Lộ trình học</span>
            </NavLink>

            <NavLink
              to="/calendar"
              className={({ isActive }) =>
                `hidden lg:flex h-16 px-3.5 items-center gap-2 text-sm font-bold tracking-tight transition-colors border-b-2 whitespace-nowrap ${
                  isActive
                    ? 'text-primary-text border-primary'
                    : 'text-text-secondary hover:text-primary-text border-transparent'
                }`
              }
            >
              <Calendar className="w-5 h-5" strokeWidth={2.2} aria-hidden="true" />
              <span>Thời khóa biểu</span>
            </NavLink>

            {/* Công cụ AI Dropdown */}
            <div className="relative h-full flex items-center" ref={aiToolsRef}>
              <button
                type="button"
                aria-expanded={isAiToolsOpen}
                onClick={() => setIsAiToolsOpen(!isAiToolsOpen)}
                className={`h-16 px-3 lg:px-3.5 flex items-center gap-1.5 text-sm font-bold tracking-tight transition-colors border-b-2 whitespace-nowrap cursor-pointer ${
                  isAiToolsActive
                    ? 'text-primary-text border-primary'
                    : 'text-text-secondary hover:text-primary-text border-transparent'
                }`}
              >
                <Sparkles className="w-5 h-5 text-primary-text" strokeWidth={2.2} aria-hidden="true" />
                <span>Công cụ AI</span>
                <ChevronDown
                  className={`w-4 h-4 transition-transform duration-200 motion-reduce:transition-none ${
                    isAiToolsOpen ? 'rotate-180 text-primary-text' : ''
                  }`}
                  aria-hidden="true"
                />
              </button>

              {isAiToolsOpen && (
                <div className="absolute top-full left-0 w-72 bg-surface-elevated rounded-2xl shadow-[var(--elevation-popover)] border border-border p-2 z-50 animate-in fade-in slide-in-from-top-2 motion-reduce:animate-none">
                  <div className="px-3 py-1.5 text-[10px] font-mono font-bold text-text-muted uppercase tracking-wider">
                    Không gian Tự học Trực tuyến & AI
                  </div>
                  <NavLink
                    to="/chat"
                    className="flex items-center gap-3 px-3 py-2.5 rounded-xl text-xs font-bold text-text-primary hover:bg-primary-container/60 hover:text-on-primary-container transition-colors"
                  >
                    <Sparkles className="w-5 h-5 text-primary-text shrink-0" strokeWidth={2.2} aria-hidden="true" />
                    <div>
                      <span className="block">Trợ lý AI (Hỏi đáp Tài liệu)</span>
                      <span className="text-[11px] font-normal text-text-secondary">
                        Hỏi đáp trực tuyến bám sát tài liệu học
                      </span>
                    </div>
                  </NavLink>
                  <NavLink
                    to="/documents"
                    className="flex items-center gap-3 px-3 py-2.5 rounded-xl text-xs font-bold text-text-primary hover:bg-primary-container/60 hover:text-on-primary-container transition-colors"
                  >
                    <FileText className="w-5 h-5 text-primary-text shrink-0" strokeWidth={2.2} aria-hidden="true" />
                    <div>
                      <span className="block">Kho tài liệu trực tuyến</span>
                      <span className="text-[11px] font-normal text-text-secondary">
                        Quản lý tài liệu theo từng khóa học
                      </span>
                    </div>
                  </NavLink>
                  <NavLink
                    to="/practice"
                    className="flex items-center gap-3 px-3 py-2.5 rounded-xl text-xs font-bold text-text-primary hover:bg-primary-container/60 hover:text-on-primary-container transition-colors"
                  >
                    <HelpCircle className="w-5 h-5 text-primary-text shrink-0" strokeWidth={2.2} aria-hidden="true" />
                    <div>
                      <span className="block">Luyện đề & Kiểm tra AI</span>
                      <span className="text-[11px] font-normal text-text-secondary">
                        Sinh đề trắc nghiệm & chấm tự luận online
                      </span>
                    </div>
                  </NavLink>
                  <NavLink
                    to="/question-bank"
                    className="flex items-center gap-3 px-3 py-2.5 rounded-xl text-xs font-bold text-text-primary hover:bg-primary-container/60 hover:text-on-primary-container transition-colors"
                  >
                    <Database className="w-5 h-5 text-primary-text shrink-0" strokeWidth={2.2} aria-hidden="true" />
                    <div>
                      <span className="block">Ngân hàng câu hỏi</span>
                      <span className="text-[11px] font-normal text-text-secondary">
                        Quản lý &amp; tạo đề từ câu hỏi đã tạo
                      </span>
                    </div>
                  </NavLink>
                  <div className="my-1.5 border-t border-border" />
                  <NavLink
                    to="/assignments"
                    className="flex items-center gap-3 px-3 py-2 rounded-xl text-xs font-semibold text-text-primary hover:bg-surface-container hover:text-primary-text"
                  >
                    <CheckSquare className="w-5 h-5 text-text-secondary" strokeWidth={2.2} aria-hidden="true" />
                    <span>Bài tập & Nhiệm vụ</span>
                  </NavLink>
                  <NavLink
                    to="/exams"
                    className="flex items-center gap-3 px-3 py-2 rounded-xl text-xs font-semibold text-text-primary hover:bg-surface-container hover:text-primary-text"
                  >
                    <GraduationCap className="w-5 h-5 text-text-secondary" strokeWidth={2.2} aria-hidden="true" />
                    <span>Lịch kiểm tra trực tuyến</span>
                  </NavLink>
                </div>
              )}
            </div>
          </nav>

          {/* Right: Search, Notifications & Avatar */}
          <div className="flex items-center gap-2 sm:gap-3 shrink-0">
            <div ref={searchContainerRef} className="relative hidden md:block">
              <form onSubmit={handleGlobalSearchSubmit} className="relative">
                <Search
                  className="w-4.5 h-4.5 text-text-muted absolute left-3 top-1/2 -translate-y-1/2 pointer-events-none"
                  strokeWidth={2.2}
                  aria-hidden="true"
                />
                <input
                  type="text"
                  value={globalSearch}
                  onFocus={() => {
                    if (globalSearch.trim()) setIsSearchOpen(true);
                  }}
                  onChange={(e) => {
                    setGlobalSearch(e.target.value);
                    setIsSearchOpen(Boolean(e.target.value.trim()));
                  }}
                  onKeyDown={(e) => {
                    if (e.key === 'Escape') setIsSearchOpen(false);
                  }}
                  placeholder="Tìm kiếm khóa học, tài liệu..."
                  aria-label="Tìm kiếm khóa học hoặc tài liệu"
                  className="w-40 lg:w-56 pl-9.5 pr-7 py-1.5 bg-surface border border-outline rounded-lg text-xs text-text-primary placeholder:text-text-muted transition-all focus:outline-none focus:ring-2 focus:ring-primary focus:border-primary"
                />
                {globalSearch && (
                  <button
                    type="button"
                    aria-label="Xóa từ khóa tìm kiếm"
                    onClick={() => {
                      setGlobalSearch('');
                      setDebouncedSearch('');
                      setIsSearchOpen(false);
                    }}
                    className="absolute right-2 top-1/2 -translate-y-1/2 text-text-muted hover:text-text-primary cursor-pointer"
                  >
                    <X className="w-3.5 h-3.5" />
                  </button>
                )}
              </form>

              {isSearchOpen && globalSearch.trim().length > 0 && (
                <div className="absolute right-0 top-full mt-2 w-80 sm:w-96 bg-surface-elevated rounded-2xl shadow-[var(--elevation-popover)] border border-border overflow-hidden z-50">
                  <div className="max-h-80 overflow-y-auto divide-y divide-border">
                    {matchedCourses.length > 0 && (
                      <div className="p-2">
                        <p className="px-2.5 py-1 text-[10px] font-bold uppercase tracking-wider text-text-muted">
                          Khóa học ({matchedCourses.length})
                        </p>
                        {matchedCourses.map((course) => (
                          <button
                            key={course.id}
                            type="button"
                            onClick={() => {
                              setIsSearchOpen(false);
                              navigate(`/courses/${course.id}`);
                            }}
                            className="w-full flex items-center gap-2.5 px-2.5 py-2 rounded-xl text-left hover:bg-surface-container-low transition-colors cursor-pointer"
                          >
                            <BookOpen className="w-4 h-4 text-primary-text shrink-0" />
                            <div className="min-w-0 flex-1">
                              <p className="text-xs font-bold text-text-primary truncate">
                                {course.name}
                              </p>
                              {course.course_code && (
                                <p className="text-[11px] font-mono text-text-secondary truncate">
                                  {course.course_code}
                                </p>
                              )}
                            </div>
                          </button>
                        ))}
                      </div>
                    )}

                    {matchedDocs.length > 0 && (
                      <div className="p-2">
                        <p className="px-2.5 py-1 text-[10px] font-bold uppercase tracking-wider text-text-muted">
                          Tài liệu ({matchedDocs.length})
                        </p>
                        {matchedDocs.map((doc) => (
                          <button
                            key={doc.id}
                            type="button"
                            onClick={() => {
                              setIsSearchOpen(false);
                              if (doc.course_id) {
                                navigate(`/courses/${doc.course_id}`);
                              } else {
                                navigate(`/documents?q=${encodeURIComponent(doc.title || doc.original_file_name)}`);
                              }
                            }}
                            className="w-full flex items-center gap-2.5 px-2.5 py-2 rounded-xl text-left hover:bg-surface-container-low transition-colors cursor-pointer"
                          >
                            <FileText className="w-4 h-4 text-primary-text shrink-0" />
                            <div className="min-w-0 flex-1">
                              <p className="text-xs font-semibold text-text-primary truncate">
                                {doc.title || doc.original_file_name}
                              </p>
                              <p className="text-[11px] text-text-secondary truncate">
                                {doc.original_file_name}
                              </p>
                            </div>
                          </button>
                        ))}
                      </div>
                    )}

                    {matchedCourses.length === 0 && matchedDocs.length === 0 && (
                      <div className="px-4 py-5 text-center text-xs text-text-secondary">
                        {isSearchingDocs
                          ? 'Đang tìm kiếm khóa học và tài liệu...'
                          : `Không tìm thấy kết quả cho "${globalSearch.trim()}".`}
                      </div>
                    )}
                  </div>

                  <div className="px-3 py-2 bg-surface-container-low border-t border-border flex items-center justify-between gap-2 text-[11px]">
                    <button
                      type="button"
                      onClick={() => {
                        setIsSearchOpen(false);
                        navigate(`/courses?q=${encodeURIComponent(globalSearch.trim())}`);
                      }}
                      className="font-bold text-primary-text hover:underline cursor-pointer"
                    >
                      Tìm trong Khóa học
                    </button>
                    <button
                      type="button"
                      onClick={() => {
                        setIsSearchOpen(false);
                        navigate(`/documents?q=${encodeURIComponent(globalSearch.trim())}`);
                      }}
                      className="font-bold text-primary-text hover:underline cursor-pointer"
                    >
                      Tìm trong Tài liệu
                    </button>
                  </div>
                </div>
              )}
            </div>

            <NavLink
              to="/notifications"
              aria-label={`Xem thông báo (${unreadCount} chưa đọc)`}
              className="relative p-2 rounded-lg text-text-primary hover:text-primary-text hover:bg-surface-container-low transition-colors after:absolute after:-inset-1.5 sm:after:inset-0"
            >
              <Bell className="w-5 h-5" strokeWidth={2.2} aria-hidden="true" />
              {unreadCount > 0 && (
                <span className="absolute -top-1 -right-1 min-w-[16px] h-4 px-1 rounded-full bg-error text-on-error text-[10px] font-mono font-bold flex items-center justify-center tabular-nums">
                  {unreadCount > 99 ? '99+' : unreadCount}
                </span>
              )}
            </NavLink>

            <div className="relative" ref={profileMenuRef}>
              <button
                type="button"
                onClick={() => setIsProfileMenuOpen(!isProfileMenuOpen)}
                aria-label="Mở menu tài khoản"
                aria-expanded={isProfileMenuOpen}
                className="relative w-9 h-9 rounded-full bg-primary-container text-on-primary-container border border-primary-border font-extrabold text-xs flex items-center justify-center cursor-pointer hover:ring-2 hover:ring-primary/30 transition-all after:absolute after:-inset-1.5 sm:after:inset-0"
              >
                {getUserInitial()}
              </button>

              {isProfileMenuOpen && (
                <div className="absolute right-0 top-full mt-2 w-64 bg-surface-elevated rounded-2xl shadow-[var(--elevation-popover)] border border-border overflow-hidden z-50 animate-in fade-in slide-in-from-top-2 motion-reduce:animate-none">
                  <div className="px-4 py-3.5 border-b border-border bg-surface-container-low">
                    <p className="text-xs font-extrabold text-text-primary truncate">
                      {resolvedDisplayName}
                    </p>
                    <p className="text-[11px] font-mono text-text-secondary truncate mt-0.5">
                      {user?.email}
                    </p>
                    <div className="mt-2">
                      <Badge variant={isProSubscribed ? 'primary' : 'lavender'}>
                        {isProSubscribed ? 'Gói Pro' : 'Gói Miễn phí'}
                      </Badge>
                    </div>
                  </div>

                  <div className="p-1.5 space-y-0.5">
                    <NavLink
                      to="/profile"
                      className="flex items-center gap-2.5 px-3 py-2 rounded-xl text-xs font-bold text-text-primary hover:bg-primary-container/60 hover:text-on-primary-container transition-colors"
                    >
                      <User className="w-4 h-4 text-primary-text shrink-0" strokeWidth={2.2} aria-hidden="true" />
                      <span>Hồ sơ cá nhân</span>
                    </NavLink>

                    <NavLink
                      to="/pricing"
                      className="flex items-center gap-2.5 px-3 py-2 rounded-xl text-xs font-bold text-text-primary hover:bg-primary-container/60 hover:text-on-primary-container transition-colors"
                    >
                      <Zap className="w-4 h-4 text-primary-text shrink-0" strokeWidth={2.2} aria-hidden="true" />
                      <span>{isProSubscribed ? 'Quản lý gói Pro' : 'Nâng cấp gói'}</span>
                    </NavLink>

                    <NavLink
                      to="/settings"
                      className="flex items-center gap-2.5 px-3 py-2 rounded-xl text-xs font-bold text-text-primary hover:bg-primary-container/60 hover:text-on-primary-container transition-colors"
                    >
                      <Settings className="w-4 h-4 text-primary-text shrink-0" strokeWidth={2.2} aria-hidden="true" />
                      <span>Cài đặt</span>
                    </NavLink>
                  </div>

                  <div className="border-t border-border p-1.5">
                    <button
                      type="button"
                      onClick={handleLogout}
                      className="w-full flex items-center gap-2.5 px-3 py-2 rounded-xl text-xs font-bold text-error hover:bg-error-container text-left cursor-pointer transition-colors"
                    >
                      <LogOut className="w-4 h-4 shrink-0" strokeWidth={2.2} aria-hidden="true" />
                      <span>Đăng xuất</span>
                    </button>
                  </div>
                </div>
              )}
            </div>

            <button
              type="button"
              onClick={() => setMobileDrawerOpen(!isMobileDrawerOpen)}
              className="relative md:hidden p-2 rounded-lg text-text-primary hover:bg-surface-container cursor-pointer after:absolute after:-inset-1"
              aria-label="Mở menu điều hướng"
            >
              <Menu className="w-5 h-5" strokeWidth={2.2} aria-hidden="true" />
            </button>
          </div>
        </div>
      </header>

      {/* Mobile Drawer */}
      {isMobileDrawerOpen && (
        <div className="fixed inset-0 z-30 flex md:hidden bg-[var(--scrim)] backdrop-blur-xs animate-in fade-in motion-reduce:animate-none">
          <div className="w-72 bg-surface-elevated h-full p-6 shadow-[var(--elevation-modal)] flex flex-col justify-between overflow-y-auto border-r border-border">
            <div>
              <div className="flex items-center justify-between pb-4 border-b border-border">
                <div className="flex items-center gap-2.5">
                  <div className="w-8 h-8 rounded-xl bg-primary text-on-primary flex items-center justify-center font-bold">
                    <Star className="w-4 h-4 fill-current" aria-hidden="true" />
                  </div>
                  <div>
                    <span className="font-extrabold text-text-primary text-base">EduSense</span>
                    <span className="text-[9px] font-bold text-primary-text block">STUDY BUDDY</span>
                  </div>
                </div>
                <button
                  type="button"
                  onClick={() => setMobileDrawerOpen(false)}
                  aria-label="Đóng menu điều hướng"
                  className="relative p-1.5 rounded-lg text-text-muted hover:text-text-primary hover:bg-surface-container after:absolute after:-inset-2 cursor-pointer"
                >
                  <X className="w-5 h-5" aria-hidden="true" />
                </button>
              </div>

              <nav className="py-4 space-y-1">
                <NavLink
                  to="/dashboard"
                  className={({ isActive }) =>
                    `flex items-center gap-3 px-3.5 py-2.5 rounded-xl text-sm font-semibold transition-colors ${
                      isActive
                        ? 'bg-primary-container text-on-primary-container'
                        : 'text-text-primary hover:bg-surface-container'
                    }`
                  }
                >
                  <LayoutGrid className="w-4 h-4" aria-hidden="true" />
                  <span>Trang chủ</span>
                </NavLink>

                <NavLink
                  to="/courses"
                  className={({ isActive }) =>
                    `flex items-center gap-3 px-3.5 py-2.5 rounded-xl text-sm font-semibold transition-colors ${
                      isActive
                        ? 'bg-primary-container text-on-primary-container'
                        : 'text-text-primary hover:bg-surface-container'
                    }`
                  }
                >
                  <BookOpen className="w-4 h-4" aria-hidden="true" />
                  <span>Khóa học</span>
                </NavLink>

                <NavLink
                  to="/study-plans"
                  className={({ isActive }) =>
                    `flex items-center gap-3 px-3.5 py-2.5 rounded-xl text-sm font-semibold transition-colors ${
                      isActive
                        ? 'bg-primary-container text-on-primary-container'
                        : 'text-text-primary hover:bg-surface-container'
                    }`
                  }
                >
                  <GitBranch className="w-4 h-4" aria-hidden="true" />
                  <span>Lộ trình học</span>
                </NavLink>

                <div className="pt-2 pb-1 px-3 text-[11px] font-bold text-text-muted uppercase">
                  Công cụ học tập & AI
                </div>

                <NavLink
                  to="/chat"
                  className={({ isActive }) =>
                    `flex items-center gap-3 px-3.5 py-2.5 rounded-xl text-xs font-semibold ${
                      isActive
                        ? 'bg-primary-container text-on-primary-container'
                        : 'text-text-primary hover:bg-surface-container'
                    }`
                  }
                >
                  <Sparkles className="w-4 h-4 text-primary-text" aria-hidden="true" />
                  <span>Trợ lý AI</span>
                </NavLink>

                <NavLink
                  to="/documents"
                  className={({ isActive }) =>
                    `flex items-center gap-3 px-3.5 py-2.5 rounded-xl text-xs font-semibold ${
                      isActive
                        ? 'bg-primary-container text-on-primary-container'
                        : 'text-text-primary hover:bg-surface-container'
                    }`
                  }
                >
                  <FileText className="w-4 h-4" aria-hidden="true" />
                  <span>Kho tài liệu</span>
                </NavLink>

                <NavLink
                  to="/practice"
                  className={({ isActive }) =>
                    `flex items-center gap-3 px-3.5 py-2.5 rounded-xl text-xs font-semibold ${
                      isActive
                        ? 'bg-primary-container text-on-primary-container'
                        : 'text-text-primary hover:bg-surface-container'
                    }`
                  }
                >
                  <HelpCircle className="w-4 h-4" aria-hidden="true" />
                  <span>Luyện thi & Đề</span>
                </NavLink>

                <NavLink
                  to="/assignments"
                  className={({ isActive }) =>
                    `flex items-center gap-3 px-3.5 py-2.5 rounded-xl text-xs font-semibold ${
                      isActive
                        ? 'bg-primary-container text-on-primary-container'
                        : 'text-text-primary hover:bg-surface-container'
                    }`
                  }
                >
                  <CheckSquare className="w-4 h-4" aria-hidden="true" />
                  <span>Bài tập</span>
                </NavLink>

                <NavLink
                  to="/exams"
                  className={({ isActive }) =>
                    `flex items-center gap-3 px-3.5 py-2.5 rounded-xl text-xs font-semibold ${
                      isActive
                        ? 'bg-primary-container text-on-primary-container'
                        : 'text-text-primary hover:bg-surface-container'
                    }`
                  }
                >
                  <GraduationCap className="w-4 h-4" aria-hidden="true" />
                  <span>Lịch thi</span>
                </NavLink>

                <NavLink
                  to="/calendar"
                  className={({ isActive }) =>
                    `flex items-center gap-3 px-3.5 py-2.5 rounded-xl text-xs font-semibold ${
                      isActive
                        ? 'bg-primary-container text-on-primary-container'
                        : 'text-text-primary hover:bg-surface-container'
                    }`
                  }
                >
                  <Calendar className="w-4 h-4" aria-hidden="true" />
                  <span>Thời khóa biểu</span>
                </NavLink>

                <NavLink
                  to="/pricing"
                  className={({ isActive }) =>
                    `flex items-center gap-3 px-3.5 py-2.5 rounded-xl text-xs font-semibold ${
                      isActive
                        ? 'bg-primary-container text-on-primary-container'
                        : 'text-text-primary hover:bg-surface-container'
                    }`
                  }
                >
                  <Zap className="w-4 h-4 text-primary-text" aria-hidden="true" />
                  <span>Gói cước Pro</span>
                </NavLink>
              </nav>
            </div>

            <div className="pt-4 border-t border-border">
              <button
                type="button"
                onClick={handleLogout}
                className="w-full flex items-center gap-2.5 p-2 rounded-xl text-xs font-bold text-error hover:bg-error-container cursor-pointer"
              >
                <LogOut className="w-4 h-4" aria-hidden="true" />
                <span>Đăng xuất</span>
              </button>
            </div>
          </div>
          <div className="flex-1" onClick={() => setMobileDrawerOpen(false)} />
        </div>
      )}

      {/* Sticky Breadcrumb Row */}
      <LearnerBreadcrumb />

      {/* Main Content Area */}
      <main className="max-w-7xl mx-auto px-4 sm:px-6 lg:px-8 py-4 w-full flex-1">
        <Outlet />
      </main>

      <ToastContainer />
    </div>
  );
};
