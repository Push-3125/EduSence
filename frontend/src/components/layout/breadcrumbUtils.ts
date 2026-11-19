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
  },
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

  if (pathname === '/' || pathname === '/dashboard') {
    return [{ label: 'Trang chủ', isCurrent: true }];
  }

  return [
    { label: 'Trang chủ', to: '/dashboard' },
    { label: currentLabel, isCurrent: true },
  ];
}
