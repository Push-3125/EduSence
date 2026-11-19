import React, { useState, useEffect } from 'react';
import { Link, useSearchParams } from 'react-router-dom';
import {
  BookOpen,
  Plus,
  ExternalLink,
  Search,
  UserCheck,
  Calendar,
  Archive,
  Trash2,
  Edit2,
  RotateCw,
  AlertCircle,
  MoreVertical,
} from 'lucide-react';
import { Card } from '../../components/ui/Card';
import { Button } from '../../components/ui/Button';
import { Badge } from '../../components/ui/Badge';
import { Tabs } from '../../components/ui/Tabs';
import { Input } from '../../components/ui/Input';
import { Modal } from '../../components/ui/Modal';
import { useUIStore } from '../../stores/ui';
import {
  useCourses,
  useCreateCourse,
  useUpdateCourse,
  useArchiveCourse,
  useDeleteCourse,
} from './hooks';
import {
  filterDisplayedCourses,
  getCourseEmptyStateMeta,
} from './courseFilterUtils';
import {
  CourseCoverBanner,
  EDUSENSE_3D_ASSETS,
} from '../../components/ui/EduSenseVisuals';
import type { CourseData } from '../../types';

export const CoursesPage: React.FC = () => {
  const addToast = useUIStore((state) => state.addToast);
  const [searchParams] = useSearchParams();

  // Server-side filter state
  const [statusFilter, setStatusFilter] = useState<'all' | 'active' | 'archived'>('active');
  const [semesterFilter, setSemesterFilter] = useState<string>('all');
  const [yearFilter, setYearFilter] = useState<string>('all');

  // Client-side search state
  const [searchQuery, setSearchQuery] = useState(() => searchParams.get('q') || '');

  useEffect(() => {
    const q = searchParams.get('q');
    if (q !== null && q !== searchQuery) {
      setSearchQuery(q);
    }
  }, [searchParams]);

  // Modals state
  const [isAddModalOpen, setIsAddModalOpen] = useState(false);
  const [editingCourse, setEditingCourse] = useState<CourseData | null>(null);
  const [deletingCourseId, setDeletingCourseId] = useState<string | null>(null);

  const [formData, setFormData] = useState({
    name: '',
    course_code: '',
    instructor: '',
    semester: 'HK1',
    academic_year: '2026-2027',
    description: '',
  });

  // Query server with status, semester, academic_year
  const {
    data: coursesData,
    isLoading,
    isError,
    error,
    refetch,
  } = useCourses({
    status: statusFilter === 'all' ? undefined : statusFilter,
    semester: semesterFilter === 'all' ? undefined : semesterFilter,
    academic_year: yearFilter === 'all' ? undefined : yearFilter,
    skip: 0,
    limit: 50,
  });

  const createMutation = useCreateCourse();
  const updateMutation = useUpdateCourse();
  const archiveMutation = useArchiveCourse();
  const deleteMutation = useDeleteCourse();

  // Toast on query error
  useEffect(() => {
    if (isError) {
      addToast({
        title: 'Lỗi tải danh sách môn học',
        description: (error as Error)?.message || 'Vui lòng kiểm tra lại kết nối.',
        variant: 'error',
      });
    }
  }, [isError, error, addToast]);

  const rawCourses = coursesData?.items ?? [];

  // Lọc chặt chẽ theo trạng thái tab và từ khóa tìm kiếm ở client
  const displayedCourses = filterDisplayedCourses(rawCourses, statusFilter, searchQuery);
  const emptyStateMeta = getCourseEmptyStateMeta(statusFilter, searchQuery);

  // Handle open add modal
  const handleOpenAdd = () => {
    setFormData({
      name: '',
      course_code: '',
      instructor: '',
      semester: 'HK1',
      academic_year: '2026-2027',
      description: '',
    });
    setIsAddModalOpen(true);
  };

  // Handle open edit modal
  const handleOpenEdit = (course: CourseData) => {
    setEditingCourse(course);
    setFormData({
      name: course.name,
      course_code: course.course_code || '',
      instructor: course.instructor || '',
      semester: course.semester || 'HK1',
      academic_year: course.academic_year || '2026-2027',
      description: course.description || '',
    });
  };

  // Submit Add
  const handleCreateCourse = (e: React.FormEvent) => {
    e.preventDefault();
    if (!formData.name.trim()) return;

    createMutation.mutate(
      {
        name: formData.name.trim(),
        course_code: formData.course_code.trim() || undefined,
        instructor: formData.instructor.trim() || undefined,
        semester: formData.semester,
        academic_year: formData.academic_year,
        description: formData.description.trim() || undefined,
      },
      {
        onSuccess: (created) => {
          setIsAddModalOpen(false);
          addToast({
            title: 'Thêm môn học thành công',
            description: `Đã khởi tạo môn học "${created.name}".`,
            variant: 'success',
          });
        },
        onError: (err) => {
          addToast({
            title: 'Thêm môn học thất bại',
            description: (err as Error)?.message || 'Đã có lỗi xảy ra.',
            variant: 'error',
          });
        },
      }
    );
  };

  // Submit Edit
  const handleUpdateCourse = (e: React.FormEvent) => {
    e.preventDefault();
    if (!editingCourse || !formData.name.trim()) return;

    updateMutation.mutate(
      {
        courseId: editingCourse.id,
        payload: {
          name: formData.name.trim(),
          course_code: formData.course_code.trim() || undefined,
          instructor: formData.instructor.trim() || undefined,
          semester: formData.semester,
          academic_year: formData.academic_year,
          description: formData.description.trim() || undefined,
        },
      },
      {
        onSuccess: (updated) => {
          setEditingCourse(null);
          addToast({
            title: 'Cập nhật môn học thành công',
            description: `Đã lưu thay đổi cho môn "${updated.name}".`,
            variant: 'success',
          });
        },
        onError: (err) => {
          addToast({
            title: 'Cập nhật thất bại',
            description: (err as Error)?.message || 'Đã có lỗi xảy ra.',
            variant: 'error',
          });
        },
      }
    );
  };

  // Handle Archive toggle
  const handleToggleArchive = (course: CourseData) => {
    archiveMutation.mutate(course.id, {
      onSuccess: (res) => {
        const isNowArchived = res.status === 'archived';
        addToast({
          title: isNowArchived ? 'Đã lưu trữ môn học' : 'Đã khôi phục môn học',
          description: `Môn "${course.name}" đã được chuyển sang trạng thái ${
            isNowArchived ? 'Lưu trữ' : 'Đang học'
          }.`,
          variant: 'success',
        });
      },
      onError: (err) => {
        addToast({
          title: 'Thao tác lưu trữ thất bại',
          description: (err as Error)?.message || 'Đã có lỗi xảy ra.',
          variant: 'error',
        });
      },
    });
  };

  // Handle Delete
  const handleConfirmDelete = () => {
    if (!deletingCourseId) return;
    deleteMutation.mutate(deletingCourseId, {
      onSuccess: () => {
        setDeletingCourseId(null);
        addToast({
          title: 'Đã xóa môn học',
          description: 'Học phần đã được gỡ bỏ hoàn toàn khỏi hệ thống.',
          variant: 'success',
        });
      },
      onError: (err) => {
        addToast({
          title: 'Xóa môn học thất bại',
          description: (err as Error)?.message || 'Đã có lỗi xảy ra.',
          variant: 'error',
        });
      },
    });
  };

  return (
    <div className="space-y-6">
      {/* Top Header */}
      <div className="bg-white p-6 rounded-3xl border border-[#E5E7EB] shadow-2xs flex flex-col sm:flex-row items-start sm:items-center justify-between gap-4">
        <div className="flex items-center gap-4">
          <img
            src={EDUSENSE_3D_ASSETS.hero}
            alt="Minh họa 3D môn học"
            className="hidden sm:block w-16 h-16 rounded-2xl object-cover border border-[#7C3AED]/20 shadow-2xs shrink-0"
          />
          <div>
            <div className="flex items-center gap-2.5 flex-wrap">
              <h1 className="text-xl sm:text-2xl font-extrabold text-[#334155] tracking-tight">
                Môn học của tôi
              </h1>
              <Badge variant="lavender">{displayedCourses.length} học phần</Badge>
            </div>
            <p className="text-xs sm:text-sm text-[#64748B] mt-1">
              Quản lý danh sách môn học, đề cương, slide bài giảng và tóm tắt kiến thức AI.
            </p>
          </div>
        </div>

        <Button
          variant="primary"
          size="sm"
          leftIcon={<Plus className="w-4 h-4" />}
          onClick={handleOpenAdd}
          className="shrink-0"
        >
          Thêm môn học mới
        </Button>
      </div>

      {/* Filter Tabs & Server Filters & Search */}
      <div className="flex flex-col lg:flex-row items-stretch lg:items-center justify-between gap-3">
        {/* Status Tabs (sent to server) */}
        <Tabs
          activeId={statusFilter}
          onChange={(id) => setStatusFilter(id as 'all' | 'active' | 'archived')}
          items={[
            { id: 'active', label: 'Đang học' },
            { id: 'archived', label: 'Đã lưu trữ' },
            { id: 'all', label: 'Tất cả' },
          ]}
        />

        {/* Server Filters: Semester & Year + Client Search */}
        <div className="flex flex-wrap items-center gap-2.5">
          {/* Semester Selector */}
          <select
            value={semesterFilter}
            onChange={(e) => setSemesterFilter(e.target.value)}
            aria-label="Lọc theo học kỳ"
            className="px-3 py-2 bg-white border border-[#E5E7EB] rounded-xl text-xs font-semibold text-[#334155] focus:outline-none focus:ring-2 focus:ring-[#7C3AED]"
          >
            <option value="all">Tất cả học kỳ</option>
            <option value="HK1">Học kỳ 1</option>
            <option value="HK2">Học kỳ 2</option>
            <option value="HK3">Học kỳ hè (HK3)</option>
          </select>

          {/* Academic Year Selector */}
          <select
            value={yearFilter}
            onChange={(e) => setYearFilter(e.target.value)}
            aria-label="Lọc theo năm học"
            className="px-3 py-2 bg-white border border-[#E5E7EB] rounded-xl text-xs font-semibold text-[#334155] focus:outline-none focus:ring-2 focus:ring-[#7C3AED]"
          >
            <option value="all">Tất cả năm học</option>
            <option value="2026-2027">2026-2027</option>
            <option value="2025-2026">2025-2026</option>
          </select>

          {/* Search Box (Client-side) */}
          <div className="relative w-full sm:w-60">
            <Search className="w-4 h-4 text-[#64748B] absolute left-3.5 top-1/2 -translate-y-1/2 pointer-events-none" />
            <input
              type="text"
              value={searchQuery}
              onChange={(e) => setSearchQuery(e.target.value)}
              placeholder="Tìm theo mã môn, tên..."
              aria-label="Tìm kiếm môn học"
              className="w-full pl-9 pr-3.5 py-2 bg-white border border-[#E5E7EB] rounded-xl text-xs text-[#334155] placeholder:text-[#94A3B8] focus:outline-none focus:ring-2 focus:ring-[#7C3AED]"
            />
          </div>
        </div>
      </div>

      {/* Loading Skeleton */}
      {isLoading && (
        <div className="grid grid-cols-1 md:grid-cols-2 lg:grid-cols-3 gap-6 animate-pulse">
          {[1, 2, 3, 4, 5, 6].map((i) => (
            <div key={i} className="h-64 bg-white rounded-3xl border border-[#E5E7EB] p-5 space-y-4">
              <div className="h-24 w-full bg-slate-200 rounded-2xl" />
              <div className="h-6 w-3/4 bg-slate-200 rounded-lg" />
              <div className="h-4 w-full bg-slate-200 rounded-md" />
            </div>
          ))}
        </div>
      )}

      {/* Error State */}
      {!isLoading && isError && (
        <div className="bg-white rounded-2xl p-8 border border-red-200 text-center space-y-3">
          <AlertCircle className="w-8 h-8 text-red-500 mx-auto" />
          <h2 className="text-base font-bold text-[#334155]">Lỗi tải danh sách môn học</h2>
          <p className="text-xs text-[#64748B]">
            {(error as Error)?.message || 'Không thể kết nối với máy chủ.'}
          </p>
          <Button
            variant="outline"
            size="sm"
            onClick={() => refetch()}
            leftIcon={<RotateCw className="w-3.5 h-3.5" />}
          >
            Thử lại
          </Button>
        </div>
      )}

      {/* Grid of Courses with 3D-inspired Cover Banners */}
      {!isLoading && !isError && displayedCourses.length > 0 && (
        <div className="grid grid-cols-1 md:grid-cols-2 lg:grid-cols-3 gap-6">
          {displayedCourses.map((course, idx) => (
            <Card key={course.id} hoverable className="flex flex-col justify-between h-full group rounded-3xl p-5">
              <div>
                <div className="mb-4">
                  <CourseCoverBanner
                    courseCode={course.course_code}
                    courseName={course.name}
                    status={course.status}
                    semester={course.semester}
                    academicYear={course.academic_year}
                    index={idx}
                  />
                </div>

                <Link to={`/courses/${course.id}`}>
                  <h2 className="text-base sm:text-lg font-extrabold text-[#334155] group-hover:text-[#7C3AED] transition-colors mb-2 leading-snug">
                    {course.name}
                  </h2>
                </Link>

                <p className="text-xs text-[#64748B] line-clamp-2 mb-4 leading-relaxed">
                  {course.description || 'Chưa có mô tả cho môn học này.'}
                </p>
              </div>

              <div className="pt-4 border-t border-[#E5E7EB] flex flex-col gap-3">
                <div className="flex items-center justify-between text-xs text-[#334155] font-semibold">
                  <div className="flex items-center gap-1.5 min-w-0">
                    <UserCheck className="w-4 h-4 text-[#6D28D9] shrink-0" />
                    <span className="truncate">{course.instructor || 'Người hướng dẫn / Tự học'}</span>
                  </div>
                </div>

                <div className="flex items-center justify-between gap-2 pt-1">
                  <div className="flex items-center gap-1">
                    <button
                      type="button"
                      onClick={() => handleOpenEdit(course)}
                      title="Chỉnh sửa môn học"
                      className="p-1.5 rounded-lg text-[#64748B] hover:text-[#7C3AED] hover:bg-[#EDE9FE]/50 transition-colors cursor-pointer"
                    >
                      <Edit2 className="w-3.5 h-3.5" />
                    </button>
                    <button
                      type="button"
                      onClick={() => handleToggleArchive(course)}
                      title={course.status === 'active' ? 'Lưu trữ môn học' : 'Hủy lưu trữ'}
                      className="p-1.5 rounded-lg text-[#64748B] hover:text-[#7C3AED] hover:bg-[#EDE9FE]/50 transition-colors cursor-pointer"
                    >
                      <Archive className="w-3.5 h-3.5" />
                    </button>
                    <button
                      type="button"
                      onClick={() => setDeletingCourseId(course.id)}
                      title="Xóa môn học"
                      className="p-1.5 rounded-lg text-[#64748B] hover:text-red-600 hover:bg-red-50 transition-colors cursor-pointer"
                    >
                      <Trash2 className="w-3.5 h-3.5" />
                    </button>
                  </div>

                  <Link to={`/courses/${course.id}`}>
                    <Button
                      variant="outline"
                      size="sm"
                      rightIcon={<ExternalLink className="w-3.5 h-3.5" />}
                    >
                      Chi tiết
                    </Button>
                  </Link>
                </div>
              </div>
            </Card>
          ))}
        </div>
      )}

      {/* Empty State */}
      {!isLoading && !isError && displayedCourses.length === 0 && (
        <Card className="p-10 text-center space-y-3 rounded-3xl">
          {emptyStateMeta.isArchivedTab ? (
            <Archive className="w-10 h-10 text-[#6D28D9] mx-auto" strokeWidth={2} />
          ) : (
            <BookOpen className="w-10 h-10 text-[#6D28D9] mx-auto" strokeWidth={2} />
          )}
          <h2 className="text-sm font-bold text-[#334155]">{emptyStateMeta.title}</h2>
          <p className="text-xs text-[#64748B] max-w-sm mx-auto leading-relaxed">
            {emptyStateMeta.description}
          </p>
          {(emptyStateMeta.showClearSearchButton || emptyStateMeta.showCreateButton) && (
            <div className="pt-2 flex justify-center gap-2">
              {emptyStateMeta.showClearSearchButton && (
                <Button variant="outline" size="sm" onClick={() => setSearchQuery('')}>
                  Xóa từ khóa
                </Button>
              )}
              {emptyStateMeta.showCreateButton && (
                <Button
                  variant="primary"
                  size="sm"
                  leftIcon={<Plus className="w-4 h-4" />}
                  onClick={handleOpenAdd}
                >
                  Thêm môn học mới
                </Button>
              )}
            </div>
          )}
        </Card>
      )}

      {/* Modal Thêm môn học mới */}
      <Modal
        isOpen={isAddModalOpen}
        onClose={() => setIsAddModalOpen(false)}
        title="Khởi tạo Môn học mới"
      >
        <form onSubmit={handleCreateCourse} className="space-y-4">
          <Input
            label="Tên môn học *"
            placeholder="VD: Trí tuệ Nhân tạo & Học sâu"
            value={formData.name}
            onChange={(e) => setFormData({ ...formData, name: e.target.value })}
            required
          />

          <div className="grid grid-cols-1 sm:grid-cols-2 gap-4">
            <Input
              label="Mã học phần"
              placeholder="VD: IT4060"
              value={formData.course_code}
              onChange={(e) => setFormData({ ...formData, course_code: e.target.value })}
            />
            <Input
              label="Giảng viên phụ trách"
              placeholder="VD: PGS.TS Lê Minh Hoàng"
              value={formData.instructor}
              onChange={(e) => setFormData({ ...formData, instructor: e.target.value })}
            />
          </div>

          <div className="grid grid-cols-1 sm:grid-cols-2 gap-4">
            <div className="space-y-1">
              <label className="text-xs font-semibold text-[#334155]">Học kỳ</label>
              <select
                value={formData.semester}
                onChange={(e) => setFormData({ ...formData, semester: e.target.value })}
                className="w-full px-3 py-2 bg-white border border-[#E5E7EB] rounded-xl text-xs text-[#334155] focus:outline-none focus:ring-2 focus:ring-[#7C3AED]"
              >
                <option value="HK1">Học kỳ 1</option>
                <option value="HK2">Học kỳ 2</option>
                <option value="HK3">Học kỳ 3 (Hè)</option>
              </select>
            </div>

            <div className="space-y-1">
              <label className="text-xs font-semibold text-[#334155]">Năm học</label>
              <select
                value={formData.academic_year}
                onChange={(e) => setFormData({ ...formData, academic_year: e.target.value })}
                className="w-full px-3 py-2 bg-white border border-[#E5E7EB] rounded-xl text-xs text-[#334155] focus:outline-none focus:ring-2 focus:ring-[#7C3AED]"
              >
                <option value="2026-2027">2026-2027</option>
                <option value="2025-2026">2025-2026</option>
              </select>
            </div>
          </div>

          <Input
            label="Mô tả tóm tắt đề cương"
            placeholder="Nội dung trọng tâm của học phần..."
            value={formData.description}
            onChange={(e) => setFormData({ ...formData, description: e.target.value })}
          />

          <div className="pt-2 flex justify-end gap-2">
            <Button
              type="button"
              variant="outline"
              size="sm"
              onClick={() => setIsAddModalOpen(false)}
            >
              Hủy
            </Button>
            <Button
              type="submit"
              variant="primary"
              size="sm"
              isLoading={createMutation.isPending}
            >
              Tạo môn học
            </Button>
          </div>
        </form>
      </Modal>

      {/* Modal Chỉnh sửa môn học */}
      {editingCourse && (
        <Modal
          isOpen={Boolean(editingCourse)}
          onClose={() => setEditingCourse(null)}
          title={`Chỉnh sửa: ${editingCourse.name}`}
        >
          <form onSubmit={handleUpdateCourse} className="space-y-4">
            <Input
              label="Tên môn học *"
              value={formData.name}
              onChange={(e) => setFormData({ ...formData, name: e.target.value })}
              required
            />

            <div className="grid grid-cols-1 sm:grid-cols-2 gap-4">
              <Input
                label="Mã học phần"
                value={formData.course_code}
                onChange={(e) => setFormData({ ...formData, course_code: e.target.value })}
              />
              <Input
                label="Giảng viên phụ trách"
                value={formData.instructor}
                onChange={(e) => setFormData({ ...formData, instructor: e.target.value })}
              />
            </div>

            <div className="grid grid-cols-1 sm:grid-cols-2 gap-4">
              <div className="space-y-1">
                <label className="text-xs font-semibold text-[#334155]">Học kỳ</label>
                <select
                  value={formData.semester}
                  onChange={(e) => setFormData({ ...formData, semester: e.target.value })}
                  className="w-full px-3 py-2 bg-white border border-[#E5E7EB] rounded-xl text-xs text-[#334155] focus:outline-none focus:ring-2 focus:ring-[#7C3AED]"
                >
                  <option value="HK1">Học kỳ 1</option>
                  <option value="HK2">Học kỳ 2</option>
                  <option value="HK3">Học kỳ 3 (Hè)</option>
                </select>
              </div>

              <div className="space-y-1">
                <label className="text-xs font-semibold text-[#334155]">Năm học</label>
                <select
                  value={formData.academic_year}
                  onChange={(e) => setFormData({ ...formData, academic_year: e.target.value })}
                  className="w-full px-3 py-2 bg-white border border-[#E5E7EB] rounded-xl text-xs text-[#334155] focus:outline-none focus:ring-2 focus:ring-[#7C3AED]"
                >
                  <option value="2026-2027">2026-2027</option>
                  <option value="2025-2026">2025-2026</option>
                </select>
              </div>
            </div>

            <Input
              label="Mô tả tóm tắt"
              value={formData.description}
              onChange={(e) => setFormData({ ...formData, description: e.target.value })}
            />

            <div className="pt-2 flex justify-end gap-2">
              <Button
                type="button"
                variant="outline"
                size="sm"
                onClick={() => setEditingCourse(null)}
              >
                Hủy
              </Button>
              <Button
                type="submit"
                variant="primary"
                size="sm"
                isLoading={updateMutation.isPending}
              >
                Lưu thay đổi
              </Button>
            </div>
          </form>
        </Modal>
      )}

      {/* Modal Xác nhận Xóa môn học */}
      {deletingCourseId && (
        <Modal
          isOpen={Boolean(deletingCourseId)}
          onClose={() => setDeletingCourseId(null)}
          title="Xác nhận xóa môn học"
        >
          <div className="space-y-4">
            <p className="text-xs text-[#64748B] leading-relaxed">
              Bạn có chắc chắn muốn xóa môn học này không? Toàn bộ tài liệu, đề cương và bài tập liên quan sẽ không thể phục hồi.
            </p>
            <div className="pt-2 flex justify-end gap-2">
              <Button
                variant="outline"
                size="sm"
                onClick={() => setDeletingCourseId(null)}
              >
                Hủy
              </Button>
              <Button
                variant="danger"
                size="sm"
                onClick={handleConfirmDelete}
                isLoading={deleteMutation.isPending}
              >
                Xóa môn học
              </Button>
            </div>
          </div>
        </Modal>
      )}
    </div>
  );
};
