import type { CourseData } from '../../types';

export type CourseStatusFilter = 'all' | 'active' | 'archived';

export interface CourseEmptyStateMeta {
  isArchivedTab: boolean;
  title: string;
  description: string;
  showCreateButton: boolean;
  showClearSearchButton: boolean;
}

export function filterDisplayedCourses(
  courses: CourseData[],
  statusFilter: CourseStatusFilter,
  searchQuery: string
): CourseData[] {
  const q = searchQuery.toLowerCase().trim();
  return courses.filter((c) => {
    if (statusFilter !== 'all' && c.status !== statusFilter) {
      return false;
    }
    if (!q) return true;
    return (
      c.name.toLowerCase().includes(q) ||
      (c.course_code ?? '').toLowerCase().includes(q) ||
      (c.instructor ?? '').toLowerCase().includes(q)
    );
  });
}

export function getCourseEmptyStateMeta(
  statusFilter: CourseStatusFilter,
  searchQuery: string
): CourseEmptyStateMeta {
  const trimmedSearch = searchQuery.trim();
  const isArchivedTab = statusFilter === 'archived';

  if (isArchivedTab) {
    return {
      isArchivedTab: true,
      title: trimmedSearch ? 'Không tìm thấy môn học lưu trữ phù hợp' : 'Kho lưu trữ trống',
      description: trimmedSearch
        ? `Không có môn học lưu trữ nào khớp với từ khóa "${trimmedSearch}". Hãy thử tìm kiếm khác.`
        : 'Chưa có môn học nào được chuyển vào mục lưu trữ. Các môn học sau khi lưu trữ sẽ xuất hiện tại đây.',
      showCreateButton: false,
      showClearSearchButton: Boolean(trimmedSearch),
    };
  }

  return {
    isArchivedTab: false,
    title: 'Không tìm thấy môn học phù hợp',
    description: trimmedSearch
      ? `Không có kết quả nào khớp với từ khóa "${trimmedSearch}". Hãy thử tìm kiếm khác.`
      : 'Chưa có môn học nào thỏa mãn điều kiện lọc. Hãy bấm "Thêm môn học mới" để tạo.',
    showCreateButton: true,
    showClearSearchButton: Boolean(trimmedSearch),
  };
}
