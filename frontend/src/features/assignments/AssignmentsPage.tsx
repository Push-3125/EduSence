import React, { useRef, useState } from 'react';
import {
  Plus,
  CheckCircle2,
  ClipboardList,
  Pencil,
  Trash2,
  AlertCircle,
  BookOpen,
  Clock,
  Upload,
  FileText,
  Sparkles,
  Loader2,
  X,
} from 'lucide-react';
import { Card } from '../../components/ui/Card';
import { Button } from '../../components/ui/Button';
import { Badge } from '../../components/ui/Badge';
import { Tabs } from '../../components/ui/Tabs';
import { Input } from '../../components/ui/Input';
import { Modal } from '../../components/ui/Modal';
import { Skeleton } from '../../components/ui/Skeleton';
import { AIMarkdown } from '../../components/ui/AIMarkdown';
import { useUIStore } from '../../stores/ui';
import type { AssignmentData } from '../../types/assignments';

const isSystemProject = (item: AssignmentData): boolean =>
  Boolean(item.is_system_generated) || /^đồ\s*án(\s+môn\s+học)?:/i.test(item.title.trim());

const formatProjectTitle = (title: string): string => {
  const cleaned = title
    .trim()
    .replace(/^đồ\s*án(?:\s+(?:môn\s*học|cá\s*nhân|học\s*phần))?\s*[:\-–]?\s*/i, '')
    .trim();
  return cleaned ? `Đồ án: ${cleaned}` : 'Đồ án cá nhân';
};

const getShortProjectExcerpt = (description?: string | null): string => {
  if (!description) return '';
  const summaryMatch = description.match(/\*{0,2}Tóm tắt nội dung\s*:\*{0,2}\s*([^\n]+)/i);
  if (summaryMatch?.[1]) {
    return summaryMatch[1].replace(/[#>*`]+/g, '').trim();
  }
  const goalMatch = description.match(/\*{0,2}Mục tiêu\s*:\*{0,2}\s*([^\n]+)/i);
  if (goalMatch?.[1]) {
    return goalMatch[1].replace(/[#>*`]+/g, '').trim();
  }
  return description
    .replace(/```[\s\S]*?```/g, ' ')
    .replace(/^\s*\d+\)\s*[^\n]*$/gm, ' ')
    .replace(/\*{0,2}(Bối cảnh|Mục tiêu)\s*:\*{0,2}/gi, ' ')
    .replace(/[#>*`|_-]+/g, ' ')
    .replace(/\s+/g, ' ')
    .trim();
};
import {
  useAssignments,
  useAssignmentCourses,
  useCreateAssignment,
  useUpdateAssignment,
  usePatchAssignment,
  useDeleteAssignment,
  useUploadAssignmentFile,
  useDeleteAssignmentFile,
  useTriggerAssignmentAIReview,
} from './hooks';

export const AssignmentsPage: React.FC = () => {
  const [activeTab, setActiveTab] = useState<string>('all');
  const [selectedCourseId, setSelectedCourseId] = useState<string>('all');
  const [selectedPriority, setSelectedPriority] = useState<string>('all');

  // Create / Edit Modal state
  const [isFormOpen, setIsFormOpen] = useState(false);
  const [editingAssignment, setEditingAssignment] = useState<AssignmentData | null>(null);
  const [formTitle, setFormTitle] = useState('');
  const [formDesc, setFormDesc] = useState('');
  const [formCourseId, setFormCourseId] = useState('');
  const [formDueAt, setFormDueAt] = useState('');
  const [formPriority, setFormPriority] = useState<'low' | 'medium' | 'high'>('medium');
  const [formStatus, setFormStatus] = useState<'pending' | 'in_progress' | 'completed'>('pending');
  const [detailAssignment, setDetailAssignment] = useState<AssignmentData | null>(null);

  const addToast = useUIStore((state) => state.addToast);

  // Query parameters sent to GET /assignments
  const queryParams = {
    course_id: selectedCourseId !== 'all' ? selectedCourseId : undefined,
    status: activeTab !== 'all' ? activeTab : undefined,
    priority: selectedPriority !== 'all' ? selectedPriority : undefined,
    skip: 0,
    limit: 50,
  };

  const { data: assignmentsData, isLoading, isError, refetch } = useAssignments(queryParams);
  const { data: allAssignmentsData } = useAssignments({ skip: 0, limit: 100 });
  const { data: coursesData } = useAssignmentCourses();

  const createMutation = useCreateAssignment();
  const updateMutation = useUpdateAssignment();
  const patchMutation = usePatchAssignment();
  const deleteMutation = useDeleteAssignment();
  const uploadFileMutation = useUploadAssignmentFile();
  const deleteFileMutation = useDeleteAssignmentFile();
  const aiReviewMutation = useTriggerAssignmentAIReview();

  const fileInputRef = useRef<HTMLInputElement | null>(null);
  const [uploadTargetAssignmentId, setUploadTargetAssignmentId] = useState<string | null>(null);
  const [reviewModalAssignment, setReviewModalAssignment] = useState<AssignmentData | null>(null);

  const assignments = assignmentsData?.items || [];
  const allAssignments = allAssignmentsData?.items || assignments;
  const courses = coursesData?.items || [];

  const getCourseLabel = (courseId: string) => {
    const course = courses.find((c) => c.id === courseId);
    if (!course) return 'Học phần chung';
    return course.course_code ? `${course.course_code} • ${course.name}` : course.name;
  };

  const openCreateModal = () => {
    setEditingAssignment(null);
    setFormTitle('');
    setFormDesc('');
    setFormCourseId(courses[0]?.id || '');
    setFormDueAt('2026-11-20T16:59');
    setFormPriority('medium');
    setFormStatus('pending');
    setIsFormOpen(true);
  };

  const handleOpenProjectDetail = (item: AssignmentData) => {
    setDetailAssignment(item);
    const hasFiles = Boolean(item.files && item.files.length > 0);
    if (item.status === 'pending' && !hasFiles) {
      patchMutation.mutate({ id: item.id, payload: { status: 'in_progress' } });
    }
  };

  const openEditModal = (item: AssignmentData) => {
    setEditingAssignment(item);
    setFormTitle(item.title);
    setFormDesc(item.description || '');
    setFormCourseId(item.course_id);
    setFormDueAt(item.due_at ? item.due_at.slice(0, 16) : '');
    setFormPriority((item.priority as 'low' | 'medium' | 'high') || 'medium');
    setFormStatus((item.status as 'pending' | 'in_progress' | 'completed') || 'pending');
    setIsFormOpen(true);
  };

  const handleSubmitForm = (e: React.FormEvent) => {
    e.preventDefault();
    if (!formTitle.trim()) return;

    const targetCourseId = formCourseId || courses[0]?.id || '22222222-2222-4222-8222-222222222221';
    const dueIso = formDueAt ? new Date(formDueAt).toISOString() : null;

    if (editingAssignment) {
      updateMutation.mutate(
        {
          id: editingAssignment.id,
          payload: {
            title: formTitle.trim(),
            description: formDesc.trim() || null,
            due_at: dueIso,
            priority: formPriority,
            status: formStatus,
          },
        },
        {
          onSuccess: () => {
            setIsFormOpen(false);
            addToast({
              title: 'Đã cập nhật bài tập',
              description: `Bài tập "${formTitle.trim()}" đã được lưu thành công.`,
              variant: 'success',
            });
          },
          onError: () => {
            addToast({
              title: 'Không thể cập nhật bài tập',
              description: 'Đã xảy ra lỗi khi lưu bài tập. Vui lòng thử lại.',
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
          description: formDesc.trim() || null,
          due_at: dueIso,
          priority: formPriority,
          status: formStatus,
        },
        {
          onSuccess: (created) => {
            setIsFormOpen(false);
            addToast({
              title: 'Đã thêm bài tập mới',
              description: `Nhiệm vụ "${created.title}" đã được thêm vào danh sách.`,
              variant: 'success',
            });
          },
          onError: () => {
            addToast({
              title: 'Không thể tạo bài tập',
              description: 'Vui lòng kiểm tra lại thông tin và thử lại.',
              variant: 'error',
            });
          },
        }
      );
    }
  };

  const handleStatusChange = (item: AssignmentData, nextStatus: 'pending' | 'in_progress' | 'completed') => {
    patchMutation.mutate(
      { id: item.id, payload: { status: nextStatus } },
      {
        onSuccess: () => {
          const statusLabel =
            nextStatus === 'completed'
              ? 'Đã hoàn thành'
              : nextStatus === 'in_progress'
              ? 'Đang làm'
              : 'Chưa làm';
          addToast({
            title: 'Đã đổi trạng thái bài tập',
            description: `"${item.title}" chuyển sang trạng thái: ${statusLabel}.`,
            variant: 'success',
          });
        },
        onError: () => {
          addToast({
            title: 'Lỗi cập nhật trạng thái',
            description: 'Không thể cập nhật trạng thái bài tập lúc này.',
            variant: 'error',
          });
        },
      }
    );
  };

  const handleDelete = (item: AssignmentData) => {
    deleteMutation.mutate(item.id, {
      onSuccess: () => {
        addToast({
          title: 'Đã xóa bài tập',
          description: `Đã xóa "${item.title}" khỏi danh sách nhiệm vụ.`,
          variant: 'info',
        });
      },
      onError: () => {
        addToast({
          title: 'Không thể xóa bài tập',
          description: 'Đã xảy ra lỗi khi xóa bài tập.',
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
            Bài tập & Nhiệm vụ
          </h1>
          <p className="text-xs sm:text-sm text-[#64748B] mt-1">
            Theo dõi hạn nộp bài tập lớn, deadline bài tập tuần và trạng thái hoàn thành.
          </p>
        </div>

        <Button
          variant="primary"
          size="sm"
          leftIcon={<Plus className="w-4 h-4" />}
          onClick={openCreateModal}
        >
          Thêm bài tập
        </Button>
      </div>

      {/* Filters & Status Tabs */}
      <div className="flex flex-col lg:flex-row lg:items-center justify-between gap-4">
        <Tabs
          activeId={activeTab}
          onChange={setActiveTab}
          items={[
            { id: 'all', label: 'Tất cả', badgeCount: allAssignments.length },
            {
              id: 'pending',
              label: 'Chưa làm',
              badgeCount: allAssignments.filter((a) => a.status === 'pending').length,
            },
            {
              id: 'in_progress',
              label: 'Đang làm',
              badgeCount: allAssignments.filter((a) => a.status === 'in_progress').length,
            },
            {
              id: 'completed',
              label: 'Đã hoàn thành',
              badgeCount: allAssignments.filter((a) => a.status === 'completed').length,
            },
          ]}
        />

        <div className="flex flex-wrap items-center gap-2.5">
          <select
            aria-label="Lọc theo môn học"
            value={selectedCourseId}
            onChange={(e) => setSelectedCourseId(e.target.value)}
            className="px-3 py-2 rounded-xl border border-[#E5E7EB] bg-white text-xs font-medium text-[#334155] focus:outline-none focus:ring-2 focus:ring-[#7C3AED]"
          >
            <option value="all">Tất cả môn học</option>
            {courses.map((c) => (
              <option key={c.id} value={c.id}>
                {c.course_code ? `${c.course_code} - ${c.name}` : c.name}
              </option>
            ))}
          </select>

          <select
            aria-label="Lọc theo mức ưu tiên"
            value={selectedPriority}
            onChange={(e) => setSelectedPriority(e.target.value)}
            className="px-3 py-2 rounded-xl border border-[#E5E7EB] bg-white text-xs font-medium text-[#334155] focus:outline-none focus:ring-2 focus:ring-[#7C3AED]"
          >
            <option value="all">Mọi độ ưu tiên</option>
            <option value="high">Ưu tiên cao</option>
            <option value="medium">Ưu tiên vừa</option>
            <option value="low">Ưu tiên thấp</option>
          </select>
        </div>
      </div>

      {/* State 1: Loading */}
      {isLoading && (
        <div className="space-y-4">
          {[1, 2, 3].map((n) => (
            <Card key={n} className="p-5 space-y-3">
              <div className="flex items-center justify-between">
                <Skeleton className="h-5 w-40" />
                <Skeleton className="h-5 w-24" />
              </div>
              <Skeleton className="h-6 w-2/3" />
              <Skeleton className="h-4 w-1/2" />
            </Card>
          ))}
        </div>
      )}

      {/* State 2: Error */}
      {isError && !isLoading && (
        <Card className="p-8 text-center space-y-3 border-red-200 bg-red-50/40">
          <AlertCircle className="w-10 h-10 text-[#EF4444] mx-auto" />
          <h2 className="text-base font-bold text-[#334155]">Không thể tải danh sách bài tập</h2>
          <p className="text-xs text-[#64748B]">
            Đã xảy ra sự cố kết nối khi lấy dữ liệu bài tập. Vui lòng thử lại.
          </p>
          <div>
            <Button variant="primary" size="sm" onClick={() => refetch()}>
              Thử tải lại
            </Button>
          </div>
        </Card>
      )}

      {/* State 3: Empty */}
      {!isLoading && !isError && assignments.length === 0 && (
        <Card className="p-10 text-center space-y-3">
          <ClipboardList className="w-10 h-10 text-[#7C3AED] mx-auto" strokeWidth={2} />
          <h2 className="text-base font-bold text-[#334155]">Chưa có bài tập nào trong mục này</h2>
          <p className="text-xs text-[#64748B] max-w-md mx-auto">
            Hãy thêm bài tập mới hoặc điều chỉnh bộ lọc để theo dõi hạn nộp trực tuyến và tiến độ hoàn thành.
          </p>
          <div className="pt-1">
            <Button
              variant="primary"
              size="sm"
              leftIcon={<Plus className="w-4 h-4" />}
              onClick={openCreateModal}
            >
              Thêm bài tập đầu tiên
            </Button>
          </div>
        </Card>
      )}

      {/* State 4: Data List */}
      {!isLoading && !isError && assignments.length > 0 && (
        <div className="space-y-4">
          {assignments.map((item) => {
            const isDone = item.status === 'completed';
            const priorityVariant =
              item.priority === 'high'
                ? 'danger'
                : item.priority === 'medium'
                ? 'warning'
                : 'neutral';
            const priorityLabel =
              item.priority === 'high'
                ? 'Ưu tiên: Cao'
                : item.priority === 'medium'
                ? 'Ưu tiên: Trung bình'
                : 'Ưu tiên: Thấp';

            return (
              <Card
                key={item.id}
                hoverable
                className="flex flex-col lg:flex-row lg:items-center justify-between gap-4"
              >
                <div className="space-y-2 min-w-0 flex-1">
                  <div className="flex flex-wrap items-center gap-2">
                    <Badge variant={priorityVariant}>{priorityLabel}</Badge>
                    <Badge
                      variant={
                        isDone
                          ? 'success'
                          : item.status === 'in_progress'
                          ? 'lavender'
                          : 'neutral'
                      }
                    >
                      {isDone
                        ? 'Đã hoàn thành'
                        : item.status === 'in_progress'
                        ? 'Đang làm'
                        : 'Chưa làm'}
                    </Badge>
                    <span className="inline-flex items-center gap-1 text-xs font-medium text-[#6D28D9] bg-[#EDE9FE]/70 px-2.5 py-0.5 rounded-lg">
                      <BookOpen className="w-3.5 h-3.5" />
                      <span>{getCourseLabel(item.course_id)}</span>
                    </span>
                  </div>

                  <button
                    type="button"
                    onClick={() => handleOpenProjectDetail(item)}
                    className="block w-full text-left group cursor-pointer focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-primary rounded-lg"
                  >
                    <h2
                      className={`text-base font-bold group-hover:text-primary transition-colors ${
                        isDone ? 'text-[#94A3B8] line-through' : 'text-[#334155]'
                      }`}
                    >
                      {formatProjectTitle(item.title)}
                    </h2>
                    {item.description && (
                      <p className="text-xs text-[#64748B] leading-relaxed line-clamp-2 mt-1">
                        {getShortProjectExcerpt(item.description)}
                      </p>
                    )}
                  </button>

                  {/* Submitted Files & AI Review Status for Projects / Major Assignments */}
                  <div className="pt-2 space-y-2">
                    {item.files && item.files.length > 0 && (
                      <div className="flex flex-wrap gap-2">
                        {item.files.map((f) => (
                          <span
                            key={f.id}
                            className="inline-flex items-center gap-1.5 px-2.5 py-1 rounded-lg bg-surface-container-low border border-border text-xs font-medium text-text-primary"
                          >
                            <FileText className="w-3.5 h-3.5 text-primary-text shrink-0" />
                            <span className="max-w-[180px] truncate">{f.file_name}</span>
                            <span className="text-[10px] text-text-muted">
                              ({Math.max(1, Math.round(f.file_size_bytes / 1024))} KB)
                            </span>
                            <button
                              type="button"
                              aria-label={`Xóa tệp ${f.file_name}`}
                              onClick={() => {
                                deleteFileMutation.mutate(
                                  { assignmentId: item.id, fileId: f.id },
                                  {
                                    onSuccess: () =>
                                      addToast({
                                        title: 'Đã xóa tệp bài làm',
                                        variant: 'info',
                                      }),
                                    onError: (err) =>
                                      addToast({
                                        title: 'Không thể xóa tệp',
                                        description: err instanceof Error ? err.message : undefined,
                                        variant: 'error',
                                      }),
                                  }
                                );
                              }}
                              className="text-text-muted hover:text-error cursor-pointer"
                            >
                              <X className="w-3.5 h-3.5" />
                            </button>
                          </span>
                        ))}
                      </div>
                    )}

                    <div className="flex flex-wrap items-center gap-2">
                      <Button
                        type="button"
                        variant="outline"
                        size="sm"
                        leftIcon={<Upload className="w-3.5 h-3.5" />}
                        onClick={() => {
                          setUploadTargetAssignmentId(item.id);
                          fileInputRef.current?.click();
                        }}
                        isLoading={
                          uploadFileMutation.isPending && uploadTargetAssignmentId === item.id
                        }
                      >
                        Nộp file bài làm
                      </Button>

                      {item.files && item.files.length > 0 && (
                        <Button
                          type="button"
                          variant="secondary"
                          size="sm"
                          disabled={item.ai_review_status === 'grading'}
                          leftIcon={
                            item.ai_review_status === 'grading' ? (
                              <Loader2 className="w-3.5 h-3.5 animate-spin" />
                            ) : (
                              <Sparkles className="w-3.5 h-3.5" />
                            )
                          }
                          onClick={() => {
                            aiReviewMutation.mutate(item.id, {
                              onSuccess: () =>
                                addToast({
                                  title: 'Đã gửi AI chấm bài tập lớn',
                                  description: 'Hệ thống đang phân tích tệp bài làm của bạn.',
                                  variant: 'success',
                                }),
                              onError: (err) =>
                                addToast({
                                  title: 'Không thể chấm AI',
                                  description:
                                    err instanceof Error ? err.message : 'Vui lòng thử lại.',
                                  variant: 'error',
                                }),
                            });
                          }}
                        >
                          {item.ai_review_status === 'grading'
                            ? 'AI đang chấm...'
                            : item.ai_review_status === 'graded'
                            ? 'Chấm lại bằng AI'
                            : 'Chấm & Nhận xét AI'}
                        </Button>
                      )}

                      {item.ai_review_status === 'graded' && item.ai_score != null && (
                        <button
                          type="button"
                          onClick={() => setReviewModalAssignment(item)}
                          className="inline-flex items-center gap-1.5 px-3 py-1 rounded-lg bg-success-container text-on-success-container border border-success-border text-xs font-bold hover:opacity-90 cursor-pointer"
                        >
                          <span>
                            Điểm AI: {item.ai_score}/{item.ai_max_score ?? 10}
                          </span>
                          <span className="underline">Xem nhận xét</span>
                        </button>
                      )}

                      {item.ai_review_status === 'grading_failed' && (
                        <button
                          type="button"
                          onClick={() => setReviewModalAssignment(item)}
                          className="inline-flex items-center gap-1.5 px-3 py-1 rounded-lg bg-error-container text-on-error-container border border-error-border text-xs font-semibold cursor-pointer"
                        >
                          <span>Lỗi chấm AI — Xem chi tiết</span>
                        </button>
                      )}
                    </div>
                  </div>
                </div>

                <div className="flex flex-wrap items-center justify-between lg:justify-end gap-3 shrink-0 pt-3 lg:pt-0 border-t lg:border-t-0 border-[#E5E7EB]">
                  <div className="text-left lg:text-right text-xs">
                    <span className="text-[#64748B] inline-flex items-center gap-1">
                      <Clock className="w-3.5 h-3.5 text-[#7C3AED]" />
                      Hạn nộp:
                    </span>
                    <span className="font-mono font-bold text-[#EF4444] tabular-nums block">
                      {item.due_at
                        ? new Date(item.due_at).toLocaleDateString('vi-VN')
                        : 'Không thời hạn'}
                    </span>
                  </div>

                  {!isSystemProject(item) && (
                    <>
                      {/* Quick status selector */}
                      <select
                        aria-label={`Trạng thái của ${item.title}`}
                        value={item.status}
                        onChange={(e) =>
                          handleStatusChange(
                            item,
                            e.target.value as 'pending' | 'in_progress' | 'completed'
                          )
                        }
                        className="px-2.5 py-1.5 rounded-xl border border-[#E5E7EB] bg-[#F8FAFC] text-xs font-semibold text-[#334155] focus:outline-none focus:ring-2 focus:ring-[#7C3AED]"
                      >
                        <option value="pending">Chưa làm</option>
                        <option value="in_progress">Đang làm</option>
                        <option value="completed">Đã hoàn thành</option>
                      </select>

                      <Button
                        variant={isDone ? 'outline' : 'secondary'}
                        size="sm"
                        leftIcon={<CheckCircle2 className="w-4 h-4" />}
                        onClick={() =>
                          handleStatusChange(item, isDone ? 'in_progress' : 'completed')
                        }
                      >
                        {isDone ? 'Hoàn tác' : 'Hoàn thành'}
                      </Button>

                      <div className="flex items-center gap-1">
                        <button
                          type="button"
                          aria-label={`Sửa ${item.title}`}
                          onClick={() => openEditModal(item)}
                          className="p-2 rounded-xl text-[#64748B] hover:text-[#7C3AED] hover:bg-[#EDE9FE]/50 transition-colors cursor-pointer"
                        >
                          <Pencil className="w-4 h-4" />
                        </button>
                        <button
                          type="button"
                          aria-label={`Xóa ${item.title}`}
                          onClick={() => handleDelete(item)}
                          className="p-2 rounded-xl text-[#64748B] hover:text-[#EF4444] hover:bg-red-50 transition-colors cursor-pointer"
                        >
                          <Trash2 className="w-4 h-4" />
                        </button>
                      </div>
                    </>
                  )}
                </div>
              </Card>
            );
          })}
        </div>
      )}

      {/* Hidden file input for project / assignment file submission */}
      <input
        ref={fileInputRef}
        type="file"
        accept=".pdf,.docx,.pptx,.png,.jpg,.jpeg,.txt,.md,.py,.js,.ts,.java,.cpp,.c,.cs,.html,.css,.json,.sql"
        className="hidden"
        onChange={(e) => {
          const selectedFile = e.target.files?.[0];
          const targetId = uploadTargetAssignmentId;
          e.target.value = '';
          if (!selectedFile || !targetId) return;
          uploadFileMutation.mutate(
            { assignmentId: targetId, file: selectedFile },
            {
              onSuccess: (uploaded) =>
                addToast({
                  title: 'Đã nộp file bài làm',
                  description: `Tệp "${uploaded.file_name}" đã được lưu thành công.`,
                  variant: 'success',
                }),
              onError: (err) =>
                addToast({
                  title: 'Tải file lên thất bại',
                  description:
                    err instanceof Error
                      ? err.message
                      : 'Vui lòng kiểm tra định dạng/dung lượng tệp.',
                  variant: 'error',
                }),
            }
          );
        }}
      />

      {/* AI Review Result Modal */}
      <Modal
        isOpen={Boolean(reviewModalAssignment)}
        onClose={() => setReviewModalAssignment(null)}
        title={
          reviewModalAssignment
            ? `Đánh giá AI: ${reviewModalAssignment.title}`
            : 'Đánh giá AI'
        }
        maxWidthClass="max-w-2xl"
      >
        {reviewModalAssignment && (
          <div className="space-y-4">
            {reviewModalAssignment.ai_score != null && (
              <div className="p-4 rounded-xl bg-primary-container/50 border border-primary-border flex items-center justify-between">
                <span className="text-sm font-bold text-text-primary">
                  Điểm đánh giá tham khảo
                </span>
                <span className="text-xl font-extrabold text-primary-text tabular-nums">
                  {reviewModalAssignment.ai_score} / {reviewModalAssignment.ai_max_score ?? 10}
                </span>
              </div>
            )}

            {reviewModalAssignment.ai_rubric_breakdown &&
              reviewModalAssignment.ai_rubric_breakdown.length > 0 && (
                <div className="space-y-2">
                  <h3 className="text-xs font-bold uppercase tracking-wider text-text-secondary">
                    Chi tiết Rubric
                  </h3>
                  <div className="space-y-2">
                    {reviewModalAssignment.ai_rubric_breakdown.map((crit, idx) => (
                      <div
                        key={idx}
                        className="p-3 rounded-xl bg-surface-container-low border border-border space-y-1"
                      >
                        <div className="flex items-center justify-between gap-2 text-xs font-bold text-text-primary">
                          <span>{crit.criterion}</span>
                          <span className="text-primary-text tabular-nums">
                            {crit.score} / {crit.max_score}
                          </span>
                        </div>
                        <p className="text-xs text-text-secondary leading-relaxed">
                          {crit.comment}
                        </p>
                      </div>
                    ))}
                  </div>
                </div>
              )}

            {reviewModalAssignment.ai_feedback && (
              <div className="space-y-1.5">
                <h3 className="text-xs font-bold uppercase tracking-wider text-text-secondary">
                  Nhận xét chi tiết
                </h3>
                <div className="p-4 rounded-xl bg-surface border border-border">
                  <AIMarkdown content={reviewModalAssignment.ai_feedback} />
                </div>
              </div>
            )}
          </div>
        )}
      </Modal>

      {/* Modal Chi tiết nội dung Đồ án / Bài tập */}
      <Modal
        isOpen={Boolean(detailAssignment)}
        onClose={() => setDetailAssignment(null)}
        title={detailAssignment ? formatProjectTitle(detailAssignment.title) : 'Chi tiết đồ án'}
        maxWidthClass="max-w-4xl"
        footer={
          <Button variant="ghost" size="md" onClick={() => setDetailAssignment(null)}>
            Đóng
          </Button>
        }
      >
        {detailAssignment && (
          <div className="space-y-4">
            <div className="flex flex-wrap items-center gap-2 pb-3 border-b border-border">
              <Badge
                variant={
                  detailAssignment.priority === 'high'
                    ? 'danger'
                    : detailAssignment.priority === 'medium'
                      ? 'warning'
                      : 'neutral'
                }
              >
                Ưu tiên:{' '}
                {detailAssignment.priority === 'high'
                  ? 'Cao'
                  : detailAssignment.priority === 'medium'
                    ? 'Trung bình'
                    : detailAssignment.priority === 'low'
                      ? 'Thấp'
                      : detailAssignment.priority || 'Trung bình'}
              </Badge>
              <Badge variant={detailAssignment.status === 'completed' ? 'success' : 'lavender'}>
                {detailAssignment.status === 'completed'
                  ? 'Đã hoàn thành'
                  : detailAssignment.status === 'in_progress'
                    ? 'Đang làm'
                    : 'Chưa làm'}
              </Badge>
              <span className="text-xs font-mono text-text-secondary tabular-nums">
                Hạn:{' '}
                {detailAssignment.due_at
                  ? new Date(detailAssignment.due_at).toLocaleDateString('vi-VN')
                  : 'Không có'}
              </span>
            </div>

            {detailAssignment.description ? (
              <div className="text-sm text-text-primary leading-relaxed">
                <AIMarkdown content={detailAssignment.description} />
              </div>
            ) : (
              <p className="text-xs text-text-secondary italic">
                Chưa có nội dung mô tả chi tiết cho đồ án này.
              </p>
            )}
          </div>
        )}
      </Modal>

      {/* Modal Thêm / Chỉnh sửa Bài tập */}
      <Modal
        isOpen={isFormOpen}
        onClose={() => setIsFormOpen(false)}
        title={editingAssignment ? 'Chỉnh sửa Bài tập' : 'Thêm Bài tập mới'}
      >
        <form onSubmit={handleSubmitForm} className="space-y-4">
          {!editingAssignment && (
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
            label="Tiêu đề bài tập *"
            placeholder="VD: Bài tập lớn cài đặt thuật toán Dijkstra"
            value={formTitle}
            onChange={(e) => setFormTitle(e.target.value)}
            required
          />

          <Input
            label="Mô tả yêu cầu"
            placeholder="Ghi chú chi tiết về yêu cầu nộp bài..."
            value={formDesc}
            onChange={(e) => setFormDesc(e.target.value)}
          />

          <div className="grid grid-cols-1 sm:grid-cols-3 gap-3">
            <Input
              label="Hạn nộp"
              type="datetime-local"
              value={formDueAt}
              onChange={(e) => setFormDueAt(e.target.value)}
            />

            <div className="space-y-1.5">
              <label className="block text-sm font-medium text-[#334155]">
                Độ ưu tiên
              </label>
              <select
                value={formPriority}
                onChange={(e) =>
                  setFormPriority(e.target.value as 'low' | 'medium' | 'high')
                }
                className="w-full px-3 py-2.5 rounded-xl border border-[#E5E7EB] bg-white text-xs sm:text-sm text-[#334155] focus:outline-none focus:ring-2 focus:ring-[#7C3AED]"
              >
                <option value="low">Ưu tiên thấp</option>
                <option value="medium">Ưu tiên vừa</option>
                <option value="high">Ưu tiên cao</option>
              </select>
            </div>

            <div className="space-y-1.5">
              <label className="block text-sm font-medium text-[#334155]">
                Trạng thái
              </label>
              <select
                value={formStatus}
                onChange={(e) =>
                  setFormStatus(
                    e.target.value as 'pending' | 'in_progress' | 'completed'
                  )
                }
                className="w-full px-3 py-2.5 rounded-xl border border-[#E5E7EB] bg-white text-xs sm:text-sm text-[#334155] focus:outline-none focus:ring-2 focus:ring-[#7C3AED]"
              >
                <option value="pending">Chưa làm</option>
                <option value="in_progress">Đang làm</option>
                <option value="completed">Đã hoàn thành</option>
              </select>
            </div>
          </div>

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
              {editingAssignment ? 'Cập nhật bài tập' : 'Lưu bài tập'}
            </Button>
          </div>
        </form>
      </Modal>
    </div>
  );
};
