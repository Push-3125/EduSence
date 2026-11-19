import React, { useState } from 'react';
import {
  Plus,
  MapPin,
  Clock,
  Calendar,
  Pencil,
  Trash2,
  GraduationCap,
  AlertCircle,
  BookOpen,
} from 'lucide-react';
import { Card } from '../../components/ui/Card';
import { Button } from '../../components/ui/Button';
import { Badge } from '../../components/ui/Badge';
import { Input } from '../../components/ui/Input';
import { Modal } from '../../components/ui/Modal';
import { Skeleton } from '../../components/ui/Skeleton';
import { useUIStore } from '../../stores/ui';
import type { ExamData } from '../../types/exams';
import {
  useExams,
  useExamCourses,
  useCreateExam,
  useUpdateExam,
  useDeleteExam,
} from './hooks';

export const ExamsPage: React.FC = () => {
  const [selectedCourseId, setSelectedCourseId] = useState<string>('all');
  const [upcomingOnly, setUpcomingOnly] = useState<boolean>(false);

  // Modal state for Add / Edit
  const [isFormOpen, setIsFormOpen] = useState(false);
  const [editingExam, setEditingExam] = useState<ExamData | null>(null);
  const [formCourseId, setFormCourseId] = useState('');
  const [formTitle, setFormTitle] = useState('');
  const [formExamAt, setFormExamAt] = useState('2026-11-25T08:30');
  const [formDuration, setFormDuration] = useState<number>(60);
  const [formLocation, setFormLocation] = useState('');
  const [formNotes, setFormNotes] = useState('');

  const addToast = useUIStore((state) => state.addToast);

  const queryParams = {
    course_id: selectedCourseId !== 'all' ? selectedCourseId : undefined,
    upcoming_only: upcomingOnly ? true : undefined,
    skip: 0,
    limit: 50,
  };

  const { data: examsData, isLoading, isError, refetch } = useExams(queryParams);
  const { data: coursesData } = useExamCourses();

  const createMutation = useCreateExam();
  const updateMutation = useUpdateExam();
  const deleteMutation = useDeleteExam();

  const exams = examsData?.items || [];
  const courses = coursesData?.items || [];

  const getCourseLabel = (courseId: string) => {
    const course = courses.find((c) => c.id === courseId);
    if (!course) return 'Học phần chung';
    return course.course_code ? `${course.course_code} • ${course.name}` : course.name;
  };

  const openCreateModal = () => {
    setEditingExam(null);
    setFormCourseId(courses[0]?.id || '');
    setFormTitle('');
    setFormExamAt('2026-11-25T08:30');
    setFormDuration(60);
    setFormLocation('');
    setFormNotes('');
    setIsFormOpen(true);
  };

  const openEditModal = (exam: ExamData) => {
    setEditingExam(exam);
    setFormCourseId(exam.course_id);
    setFormTitle(exam.title);
    setFormExamAt(exam.exam_at ? exam.exam_at.slice(0, 16) : '2026-11-25T08:30');
    setFormDuration(exam.duration_minutes ?? 60);
    setFormLocation(exam.location || '');
    setFormNotes(exam.notes || '');
    setIsFormOpen(true);
  };

  const handleSubmitExam = (e: React.FormEvent) => {
    e.preventDefault();
    if (!formTitle.trim() || !formExamAt) return;

    const examIso = new Date(formExamAt).toISOString();
    const targetCourseId =
      formCourseId || courses[0]?.id || '22222222-2222-4222-8222-222222222221';

    if (editingExam) {
      updateMutation.mutate(
        {
          id: editingExam.id,
          payload: {
            title: formTitle.trim(),
            exam_at: examIso,
            duration_minutes: Number(formDuration) || 60,
            location: formLocation.trim() || null,
            notes: formNotes.trim() || null,
          },
        },
        {
          onSuccess: () => {
            setIsFormOpen(false);
            addToast({
              title: 'Đã cập nhật lịch thi',
              description: `Kỳ thi "${formTitle.trim()}" đã được cập nhật.`,
              variant: 'success',
            });
          },
          onError: () => {
            addToast({
              title: 'Không thể cập nhật lịch thi',
              description: 'Đã xảy ra lỗi khi lưu thông tin lịch thi.',
              variant: 'error',
            });
          },
        }
      );
    } else {
      createMutation.mutate(
        {
          course_id: targetCourseId,
          title: formTitle.trim(),
          exam_at: examIso,
          duration_minutes: Number(formDuration) || 60,
          location: formLocation.trim() || null,
          notes: formNotes.trim() || null,
        },
        {
          onSuccess: (created) => {
            setIsFormOpen(false);
            addToast({
              title: 'Đã thêm lịch thi mới',
              description: `Kỳ thi "${created.title}" đã được ghi nhận.`,
              variant: 'success',
            });
          },
          onError: () => {
            addToast({
              title: 'Không thể thêm lịch thi',
              description: 'Vui lòng kiểm tra thông tin và thử lại.',
              variant: 'error',
            });
          },
        }
      );
    }
  };

  const handleDeleteExam = (exam: ExamData) => {
    deleteMutation.mutate(exam.id, {
      onSuccess: () => {
        addToast({
          title: 'Đã xóa lịch thi',
          description: `Kỳ thi "${exam.title}" đã được xóa khỏi danh sách.`,
          variant: 'info',
        });
      },
      onError: () => {
        addToast({
          title: 'Lỗi khi xóa lịch thi',
          description: 'Không thể xóa lịch thi lúc này. Vui lòng thử lại.',
          variant: 'error',
        });
      },
    });
  };

  return (
    <div className="space-y-6">
      {/* Header */}
      <div className="flex flex-col sm:flex-row items-start sm:items-center justify-between gap-4 bg-white p-6 rounded-2xl border border-[#E5E7EB] shadow-2xs">
        <div>
          <h1 className="text-xl sm:text-2xl font-extrabold text-[#334155] tracking-tight">
            Lịch kiểm tra & Đánh giá trực tuyến
          </h1>
          <p className="text-xs sm:text-sm text-[#64748B] mt-1">
            Lịch bài kiểm tra đánh giá trực tuyến và ghi chú chuẩn bị cho từng khóa học.
          </p>
        </div>

        <Button
          variant="primary"
          size="sm"
          leftIcon={<Plus className="w-4 h-4" />}
          onClick={openCreateModal}
        >
          Thêm lịch thi
        </Button>
      </div>

      {/* Filters */}
      <div className="flex flex-wrap items-center justify-between gap-3 bg-white p-4 rounded-xl border border-[#E5E7EB] shadow-2xs">
        <div className="flex flex-wrap items-center gap-3">
          <select
            aria-label="Lọc lịch thi theo môn học"
            value={selectedCourseId}
            onChange={(e) => setSelectedCourseId(e.target.value)}
            className="px-3 py-2 rounded-xl border border-[#E5E7EB] bg-[#F8FAFC] text-xs font-medium text-[#334155] focus:outline-none focus:ring-2 focus:ring-[#7C3AED]"
          >
            <option value="all">Tất cả môn học</option>
            {courses.map((c) => (
              <option key={c.id} value={c.id}>
                {c.course_code ? `${c.course_code} - ${c.name}` : c.name}
              </option>
            ))}
          </select>

          <label className="inline-flex items-center gap-2 text-xs font-medium text-[#334155] cursor-pointer select-none">
            <input
              type="checkbox"
              checked={upcomingOnly}
              onChange={(e) => setUpcomingOnly(e.target.checked)}
              className="rounded border-[#E5E7EB] text-[#7C3AED] focus:ring-[#7C3AED]"
            />
            <span>Chỉ hiện kỳ thi sắp tới</span>
          </label>
        </div>

        <span className="text-xs font-mono text-[#64748B]">
          Tổng số: <strong>{exams.length}</strong> kỳ thi
        </span>
      </div>

      {/* State 1: Loading */}
      {isLoading && (
        <div className="grid grid-cols-1 md:grid-cols-2 gap-6">
          {[1, 2].map((n) => (
            <Card key={n} className="p-6 space-y-4">
              <div className="flex justify-between">
                <Skeleton className="h-5 w-28" />
                <Skeleton className="h-5 w-20" />
              </div>
              <Skeleton className="h-6 w-3/4" />
              <Skeleton className="h-20 w-full rounded-xl" />
            </Card>
          ))}
        </div>
      )}

      {/* State 2: Error */}
      {isError && !isLoading && (
        <Card className="p-8 text-center space-y-3 border-red-200 bg-red-50/40">
          <AlertCircle className="w-10 h-10 text-[#EF4444] mx-auto" />
          <h2 className="text-base font-bold text-[#334155]">Không thể tải lịch thi</h2>
          <p className="text-xs text-[#64748B]">
            Đã xảy ra lỗi khi tải danh sách kỳ thi. Vui lòng thử lại.
          </p>
          <div>
            <Button variant="primary" size="sm" onClick={() => refetch()}>
              Thử tải lại
            </Button>
          </div>
        </Card>
      )}

      {/* State 3: Empty */}
      {!isLoading && !isError && exams.length === 0 && (
        <Card className="p-10 text-center space-y-3">
          <GraduationCap className="w-10 h-10 text-[#7C3AED] mx-auto" strokeWidth={2} />
          <h2 className="text-base font-bold text-[#334155]">Chưa có lịch kiểm tra trực tuyến nào</h2>
          <p className="text-xs text-[#64748B] max-w-md mx-auto">
            Hãy thêm lịch bài kiểm tra trực tuyến để hệ thống nhắc nhở và đồng bộ với lộ trình tự học.
          </p>
          <div className="pt-1">
            <Button
              variant="primary"
              size="sm"
              leftIcon={<Plus className="w-4 h-4" />}
              onClick={openCreateModal}
            >
              Thêm lịch thi đầu tiên
            </Button>
          </div>
        </Card>
      )}

      {/* State 4: Data Grid */}
      {!isLoading && !isError && exams.length > 0 && (
        <div className="grid grid-cols-1 md:grid-cols-2 gap-6">
          {exams.map((exam) => (
            <Card key={exam.id} hoverable className="space-y-4 flex flex-col justify-between">
              <div className="space-y-3">
                <div className="flex items-start justify-between gap-2">
                  <div className="flex flex-wrap items-center gap-2">
                    <Badge variant="primary">Kỳ thi</Badge>
                    <span className="inline-flex items-center gap-1 text-xs font-medium text-[#6D28D9] bg-[#EDE9FE]/70 px-2.5 py-0.5 rounded-lg">
                      <BookOpen className="w-3.5 h-3.5" />
                      <span>{getCourseLabel(exam.course_id)}</span>
                    </span>
                  </div>

                  <div className="flex items-center gap-1">
                    <button
                      type="button"
                      aria-label={`Sửa ${exam.title}`}
                      onClick={() => openEditModal(exam)}
                      className="p-1.5 rounded-lg text-[#64748B] hover:text-[#7C3AED] hover:bg-[#EDE9FE]/50 transition-colors cursor-pointer"
                    >
                      <Pencil className="w-4 h-4" />
                    </button>
                    <button
                      type="button"
                      aria-label={`Xóa ${exam.title}`}
                      onClick={() => handleDeleteExam(exam)}
                      className="p-1.5 rounded-lg text-[#64748B] hover:text-[#EF4444] hover:bg-red-50 transition-colors cursor-pointer"
                    >
                      <Trash2 className="w-4 h-4" />
                    </button>
                  </div>
                </div>

                <h2 className="text-base sm:text-lg font-extrabold text-[#334155]">
                  {exam.title}
                </h2>

                <div className="space-y-2 text-xs text-[#334155] bg-[#F8FAFC] p-3.5 rounded-xl border border-[#E5E7EB]">
                  <div className="flex items-center gap-2">
                    <Calendar className="w-4 h-4 text-[#7C3AED]" strokeWidth={2.2} />
                    <span className="font-mono tabular-nums">
                      Ngày giờ thi:{' '}
                      <strong className="text-[#EF4444]">
                        {new Date(exam.exam_at).toLocaleString('vi-VN', {
                          day: '2-digit',
                          month: '2-digit',
                          year: 'numeric',
                          hour: '2-digit',
                          minute: '2-digit',
                        })}
                      </strong>
                    </span>
                  </div>
                  <div className="flex items-center gap-2">
                    <Clock className="w-4 h-4 text-[#6D28D9]" strokeWidth={2.2} />
                    <span className="font-mono tabular-nums">
                      Thời gian làm bài: <strong>{exam.duration_minutes ?? 60} phút</strong>
                    </span>
                  </div>
                  <div className="flex items-center gap-2">
                    <MapPin className="w-4 h-4 text-[#6D28D9]" strokeWidth={2.2} />
                    <span>
                      Hình thức / Nền tảng: <strong>{exam.location || 'Làm bài trực tuyến trên EduSense Portal'}</strong>
                    </span>
                  </div>
                </div>
              </div>

              {exam.notes && (
                <p className="text-xs text-[#64748B] italic pt-2 border-t border-[#E5E7EB]">
                  Ghi chú: {exam.notes}
                </p>
              )}
            </Card>
          ))}
        </div>
      )}

      {/* Modal Thêm / Sửa Lịch thi */}
      <Modal
        isOpen={isFormOpen}
        onClose={() => setIsFormOpen(false)}
        title={editingExam ? 'Chỉnh sửa Lịch thi' : 'Thêm Lịch thi mới'}
      >
        <form onSubmit={handleSubmitExam} className="space-y-4">
          {!editingExam && (
            <div className="space-y-1.5">
              <label className="block text-sm font-medium text-[#334155]">
                Môn học *
              </label>
              <select
                value={formCourseId}
                onChange={(e) => setFormCourseId(e.target.value)}
                required
                className="w-full px-3.5 py-2.5 rounded-xl border border-[#E5E7EB] bg-white text-xs sm:text-sm text-[#334155] focus:outline-none focus:ring-2 focus:ring-[#7C3AED]"
              >
                {courses.map((c) => (
                  <option key={c.id} value={c.id}>
                    {c.course_code ? `[${c.course_code}] ${c.name}` : c.name}
                  </option>
                ))}
              </select>
            </div>
          )}

          <Input
            label="Tên kỳ thi *"
            placeholder="VD: Thi cuối kỳ Cấu trúc Dữ liệu & Giải thuật"
            value={formTitle}
            onChange={(e) => setFormTitle(e.target.value)}
            required
          />

          <div className="grid grid-cols-1 sm:grid-cols-2 gap-4">
            <Input
              label="Ngày & Giờ thi *"
              type="datetime-local"
              value={formExamAt}
              onChange={(e) => setFormExamAt(e.target.value)}
              required
            />
            <Input
              label="Thời lượng (phút)"
              type="number"
              min={15}
              max={300}
              value={String(formDuration)}
              onChange={(e) => setFormDuration(Number(e.target.value))}
            />
          </div>

          <Input
            label="Hình thức / Kênh thi trực tuyến"
            placeholder="VD: Làm bài trực tuyến trên EduSense Portal"
            value={formLocation}
            onChange={(e) => setFormLocation(e.target.value)}
          />

          <Input
            label="Ghi chú bài kiểm tra"
            placeholder="VD: Chuẩn bị kết nối mạng ổn định và đăng nhập trước 10 phút..."
            value={formNotes}
            onChange={(e) => setFormNotes(e.target.value)}
          />

          <div className="pt-2 flex justify-end gap-2">
            <Button
              type="button"
              variant="outline"
              size="sm"
              onClick={() => setIsFormOpen(false)}
            >
              Hủy
            </Button>
            <Button
              type="submit"
              variant="primary"
              size="sm"
              isLoading={createMutation.isPending || updateMutation.isPending}
            >
              {editingExam ? 'Cập nhật lịch thi' : 'Lưu lịch thi'}
            </Button>
          </div>
        </form>
      </Modal>
    </div>
  );
};
