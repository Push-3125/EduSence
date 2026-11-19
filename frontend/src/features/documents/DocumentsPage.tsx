import React, { useState, useEffect } from 'react';
import { Link, useSearchParams } from 'react-router-dom';
import {
  FileText,
  Upload,
  Download,
  Tag as TagIcon,
  Folder,
  ChevronRight,
  ChevronDown,
  Trash2,
  Plus,
  X,
  Search,
  Filter,
  RotateCw,
  AlertCircle,
} from 'lucide-react';
import { Card } from '../../components/ui/Card';
import { Button } from '../../components/ui/Button';
import { Badge } from '../../components/ui/Badge';
import { Skeleton } from '../../components/ui/Skeleton';
import { Modal } from '../../components/ui/Modal';
import { Input } from '../../components/ui/Input';
import { useUIStore } from '../../stores/ui';
import {
  useDocuments,
  useCourses,
  useDeleteDocument,
  useRetryDocument,
  useAddDocumentTag,
  useRemoveDocumentTag,
} from './hooks';
import {
  DocumentPreviewThumbnail,
  EDUSENSE_3D_ASSETS,
} from '../../components/ui/EduSenseVisuals';
import {
  DOCUMENT_ROLE_OPTIONS,
  groupDocumentsByFolder,
  type DocumentData,
  type DocumentRole,
} from '../../types';
import { useUploadQueue } from './useUploadQueue';
import { UploadQueueTray } from './UploadQueueTray';
import { DropzoneArea } from './DropzoneArea';

export const DocumentsPage: React.FC = () => {
  const [searchParams] = useSearchParams();
  const [selectedCourseId, setSelectedCourseId] = useState<string>(searchParams.get('course_id') || 'all');
  const [selectedStatus, setSelectedStatus] = useState<string>('all');
  const [selectedFileType, setSelectedFileType] = useState<string>('all');
  const [selectedRoleFilter, setSelectedRoleFilter] = useState<string>('all');
  const [uploadRole, setUploadRole] = useState<DocumentRole>('lecture');
  const [uploadCourseId, setUploadCourseId] = useState<string>(searchParams.get('course_id') || '');
  const [isUploadModalOpen, setIsUploadModalOpen] = useState(false);
  const [searchQuery, setSearchQuery] = useState(searchParams.get('q') || '');
  const [debouncedQuery, setDebouncedQuery] = useState(searchQuery);
  const [expandedCourseIds, setExpandedCourseIds] = useState<Record<string, boolean>>({});
  const [expandedFolderKeys, setExpandedFolderKeys] = useState<Record<string, boolean>>({});

  const toggleCourseExpand = (courseId: string) => {
    setExpandedCourseIds((prev) => ({ ...prev, [courseId]: !prev[courseId] }));
  };

  const toggleFolderExpand = (courseId: string, roleKey: DocumentRole) => {
    const key = `${courseId}:${roleKey}`;
    setExpandedFolderKeys((prev) => ({ ...prev, [key]: !prev[key] }));
  };

  const uploadQueue = useUploadQueue();

  // Modal quản lý tag
  const [tagModalDoc, setTagModalDoc] = useState<DocumentData | null>(null);
  const [newTagName, setNewTagName] = useState('');

  // Modal xác nhận xóa tài liệu
  const [deletingDoc, setDeletingDoc] = useState<DocumentData | null>(null);

  const addToast = useUIStore((state) => state.addToast);

  // Debounce search query
  useEffect(() => {
    const timer = setTimeout(() => {
      setDebouncedQuery(searchQuery);
    }, 300);
    return () => clearTimeout(timer);
  }, [searchQuery]);

  // Sync query params
  useEffect(() => {
    const q = searchParams.get('q');
    if (q !== null && q !== searchQuery) {
      setSearchQuery(q);
      setDebouncedQuery(q);
    }
  }, [searchParams]);

  // API Queries & Mutations
  const { data: coursesData, isLoading: isLoadingCourses } = useCourses();
  const courses = coursesData?.items || [];

  const {
    data: documentsData,
    isLoading: isLoadingDocs,
    isError: isDocsError,
    refetch: refetchDocs,
  } = useDocuments({
    course_id: selectedCourseId !== 'all' ? selectedCourseId : undefined,
    status: selectedStatus !== 'all' ? selectedStatus : undefined,
    file_type: selectedFileType !== 'all' ? selectedFileType : undefined,
    document_role: selectedRoleFilter !== 'all' ? (selectedRoleFilter as DocumentRole) : undefined,
    q: debouncedQuery.trim() || undefined,
    sort_by: 'created_at',
    sort_order: 'desc',
    skip: 0,
    limit: 100,
  });

  const deleteMutation = useDeleteDocument();
  const retryDocMutation = useRetryDocument();
  const addTagMutation = useAddDocumentTag();
  const removeTagMutation = useRemoveDocumentTag();

  const handleRetry = (doc: DocumentData) => {
    retryDocMutation.mutate(doc.id, {
      onSuccess: () => {
        addToast({
          title: 'Thử lại bóc tách',
          description: `Đang kích hoạt xử lý lại tài liệu "${doc.original_file_name}".`,
          variant: 'info',
        });
      },
      onError: (err: any) => {
        addToast({
          title: 'Thử lại thất bại',
          description: err?.message || 'Không thể kích hoạt xử lý lại.',
          variant: 'error',
        });
      },
    });
  };

  const rawDocuments = documentsData?.items || [];
  const activeCourseIds = new Set(courses.map((c) => c.id));
  // Kho tài liệu chỉ ghi nhận những tài liệu hiện có trong các môn học đang tồn tại
  const documents = rawDocuments.filter(
    (doc) => Boolean(doc.course_id) && activeCourseIds.has(doc.course_id as string)
  );
  const readyCount = documents.filter(
    (d) => d.status === 'embedded'
  ).length;

  // Group tài liệu theo môn học
  const getCourse = (courseId?: string | null) => {
    if (!courseId) return null;
    return courses.find((c) => c.id === courseId) || null;
  };

  // Xử lý upload tài liệu mới (Hỗ trợ hàng loạt, PPTX & document_role)
  const handleFilesSelected = (files: File[], overrideCourseId?: string) => {
    if (!files || files.length === 0) return;

    const assignedCourseId =
      overrideCourseId ||
      (selectedCourseId !== 'all' ? selectedCourseId : courses[0]?.id);

    if (!assignedCourseId) {
      addToast({
        title: 'Chưa có môn học',
        description: 'Vui lòng tạo hoặc chọn một môn học trước khi tải tài liệu lên.',
        variant: 'warning',
      });
      return;
    }

    setIsUploadModalOpen(false);
    uploadQueue.enqueueFiles(files, assignedCourseId, uploadRole);
  };

  const openUploadModal = () => {
    const defaultCourse =
      selectedCourseId !== 'all' ? selectedCourseId : courses[0]?.id || '';
    setUploadCourseId(defaultCourse);
    setIsUploadModalOpen(true);
  };

  // Xử lý xóa tài liệu
  const handleDeleteDoc = async () => {
    if (!deletingDoc) return;
    try {
      await deleteMutation.mutateAsync(deletingDoc.id);
      addToast({
        title: 'Đã xóa tài liệu',
        description: `Tài liệu "${deletingDoc.title}" đã được xóa khỏi hệ thống.`,
        variant: 'success',
      });
      setDeletingDoc(null);
    } catch (err) {
      addToast({
        title: 'Lỗi xóa tài liệu',
        description: err instanceof Error ? err.message : 'Không thể xóa tài liệu.',
        variant: 'error',
      });
    }
  };

  // Xử lý thêm tag
  const handleAddTag = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!tagModalDoc || !newTagName.trim()) return;

    try {
      await addTagMutation.mutateAsync({
        documentId: tagModalDoc.id,
        payload: { name: newTagName.trim() },
      });
      addToast({
        title: 'Đã gắn nhãn',
        description: `Đã gắn nhãn "${newTagName.trim()}" cho tài liệu.`,
        variant: 'success',
      });
      setNewTagName('');
      // Cập nhật local state của modal
      setTagModalDoc((prev) =>
        prev
          ? {
              ...prev,
              tags: [...(prev.tags || []), newTagName.trim()],
            }
          : null
      );
    } catch (err) {
      addToast({
        title: 'Lỗi gắn nhãn',
        description: err instanceof Error ? err.message : 'Không thể gắn nhãn.',
        variant: 'error',
      });
    }
  };

  // Xử lý gỡ tag
  const handleRemoveTag = async (tagName: string) => {
    if (!tagModalDoc) return;
    try {
      await removeTagMutation.mutateAsync({
        documentId: tagModalDoc.id,
        tagId: tagName,
      });
      addToast({
        title: 'Đã gỡ nhãn',
        description: `Đã gỡ nhãn "${tagName}".`,
        variant: 'success',
      });
      setTagModalDoc((prev) =>
        prev
          ? {
              ...prev,
              tags: (prev.tags || []).filter((t) => t !== tagName),
            }
          : null
      );
    } catch (err) {
      addToast({
        title: 'Lỗi gỡ nhãn',
        description: err instanceof Error ? err.message : 'Không thể gỡ nhãn.',
        variant: 'error',
      });
    }
  };

  // Tải xuống tài liệu
  const handleDownload = (doc: DocumentData) => {
    if (doc.download_url && doc.download_url !== '#') {
      window.open(doc.download_url, '_blank');
    } else {
      addToast({
        title: 'Đang tải xuống',
        description: `Bắt đầu tải về tài liệu "${doc.title}".`,
        variant: 'success',
      });
    }
  };

  return (
    <div className="space-y-6">
      {/* Top Asymmetric Bento Header */}
      <div className="grid grid-cols-1 lg:grid-cols-12 gap-4 items-stretch">
        <div className="lg:col-span-8 flex flex-col sm:flex-row items-start sm:items-center justify-between gap-4 bg-surface p-6 rounded-2xl border border-border shadow-[var(--elevation-card)]">
          <div className="flex items-center gap-4">
            <img
              src={EDUSENSE_3D_ASSETS.rag}
              alt="Kho Tài liệu Học tập AI"
              className="hidden sm:block w-16 h-16 rounded-2xl object-cover border border-primary-border shadow-2xs shrink-0"
            />
            <div>
              <div className="flex items-center gap-2 flex-wrap">
                <h1 className="text-xl sm:text-2xl font-extrabold text-text-primary tracking-tight">
                  Kho Tài liệu Học tập
                </h1>
                <Badge variant="lavender">{documents.length} tài liệu</Badge>
              </div>
              <p className="text-xs sm:text-sm text-text-secondary mt-1">
                Tổng hợp toàn bộ giáo trình, slide bài giảng và đề cương được phân loại tự động theo từng môn học.
              </p>
            </div>
          </div>
        </div>

        {/* Right 4 Cols: Vector Indexing Summary Bento */}
        <div className="lg:col-span-4 rounded-2xl bg-primary-container/60 border border-primary-border p-5 flex items-center justify-between gap-4 shadow-[var(--elevation-card)]">
          <div className="space-y-1">
            <span className="text-[10px] font-mono uppercase tracking-wider text-on-primary-container font-bold">
              Trạng thái Vector RAG
            </span>
            <p className="text-lg font-extrabold text-text-primary tabular-nums">
              {readyCount} / {documents.length} tệp sẵn sàng
            </p>
            <p className="text-xs text-text-secondary">
              Đã phân rã đoạn văn &amp; sẵn sàng đối chiếu AI
            </p>
          </div>
          <FileText className="w-8 h-8 text-primary-text shrink-0" strokeWidth={2.2} aria-hidden="true" />
        </div>
      </div>

      {/* Drag & Drop Multi-file Upload Zone */}
      <DropzoneArea
        onFilesSelected={(files) => handleFilesSelected(files)}
        documentRole={uploadRole}
        onDocumentRoleChange={setUploadRole}
        courseTitle={selectedCourseId !== 'all' ? getCourse(selectedCourseId)?.name : null}
      />

      {/* Filter & Search Bar */}
      <div className="flex flex-col md:flex-row items-stretch md:items-center justify-between gap-3 bg-surface p-4 rounded-2xl border border-border shadow-[var(--elevation-card)]">
        <div className="relative flex-1">
          <Search className="w-4 h-4 absolute left-3.5 top-1/2 -translate-y-1/2 text-text-muted" aria-hidden="true" />
          <input
            type="text"
            value={searchQuery}
            onChange={(e) => setSearchQuery(e.target.value)}
            placeholder="Tìm tài liệu theo tên, tệp tin hoặc nhãn..."
            aria-label="Tìm tài liệu theo tên, tệp tin hoặc nhãn"
            className="w-full pl-9 pr-4 py-2 rounded-lg bg-surface border border-outline text-xs font-medium text-text-primary placeholder:text-text-muted focus:outline-none focus:ring-2 focus:ring-primary focus:border-primary"
          />
        </div>

        <div className="flex items-center gap-2 overflow-x-auto pb-1 md:pb-0">
          <div className="flex items-center gap-1.5 text-xs text-text-secondary font-bold shrink-0">
            <Filter className="w-3.5 h-3.5 text-primary-text" aria-hidden="true" />
            <span>Lọc:</span>
          </div>
          <select
            aria-label="Chọn môn học"
            value={selectedCourseId}
            onChange={(e) => setSelectedCourseId(e.target.value)}
            className="px-3 py-1.5 min-h-[36px] rounded-lg bg-surface border border-outline text-xs font-semibold text-text-primary focus:outline-none focus:ring-2 focus:ring-primary"
          >
            <option value="all">Tất cả môn</option>
            {courses.map((c) => (
              <option key={c.id} value={c.id}>
                {c.course_code ? `${c.course_code} - ` : ''}{c.name}
              </option>
            ))}
          </select>

          <select
            aria-label="Chọn loại tài liệu"
            value={selectedRoleFilter}
            onChange={(e) => setSelectedRoleFilter(e.target.value)}
            className="px-3 py-1.5 min-h-[36px] rounded-lg bg-surface border border-outline text-xs font-semibold text-text-primary focus:outline-none focus:ring-2 focus:ring-primary"
          >
            <option value="all">Mọi loại tài liệu</option>
            {DOCUMENT_ROLE_OPTIONS.map((opt) => (
              <option key={opt.value} value={opt.value}>
                {opt.label}
              </option>
            ))}
          </select>

          <select
            aria-label="Chọn trạng thái"
            value={selectedStatus}
            onChange={(e) => setSelectedStatus(e.target.value)}
            className="px-3 py-1.5 min-h-[36px] rounded-lg bg-surface border border-outline text-xs font-semibold text-text-primary focus:outline-none focus:ring-2 focus:ring-primary"
          >
            <option value="all">Mọi trạng thái</option>
            <option value="embedded">Sẵn sàng</option>
            <option value="processing">Đang xử lý</option>
          </select>

          <select
            aria-label="Chọn định dạng"
            value={selectedFileType}
            onChange={(e) => setSelectedFileType(e.target.value)}
            className="px-3 py-1.5 min-h-[36px] rounded-lg bg-surface border border-outline text-xs font-semibold text-text-primary focus:outline-none focus:ring-2 focus:ring-primary"
          >
            <option value="all">Mọi định dạng</option>
            <option value="application/pdf">PDF</option>
            <option value="application/vnd.openxmlformats-officedocument.wordprocessingml.document">Word (.docx)</option>
            <option value="application/vnd.openxmlformats-officedocument.presentationml.presentation">Slide (.pptx)</option>
            <option value="text/plain">Text (.txt)</option>
          </select>

          {(selectedCourseId !== 'all' ||
            selectedStatus !== 'all' ||
            selectedFileType !== 'all' ||
            selectedRoleFilter !== 'all' ||
            searchQuery.trim() !== '') && (
            <button
              type="button"
              onClick={() => {
                setSelectedCourseId('all');
                setSelectedStatus('all');
                setSelectedFileType('all');
                setSelectedRoleFilter('all');
                setSearchQuery('');
              }}
              className="text-xs text-primary-text hover:underline font-bold px-2 py-1 shrink-0 cursor-pointer"
            >
              Đặt lại
            </button>
          )}
        </div>
      </div>

      {/* Loading Skeleton */}
      {(isLoadingDocs || isLoadingCourses) && (
        <div className="space-y-6">
          <div className="space-y-3">
            <Skeleton className="h-6 w-48 rounded-lg" />
            <div className="grid grid-cols-1 md:grid-cols-2 lg:grid-cols-3 gap-4">
              <Skeleton className="h-44 rounded-3xl" />
              <Skeleton className="h-44 rounded-3xl" />
              <Skeleton className="h-44 rounded-3xl" />
            </div>
          </div>
        </div>
      )}

      {/* Error State */}
      {isDocsError && !isLoadingDocs && (
        <Card className="p-8 text-center space-y-3 rounded-3xl">
          <p className="text-sm font-semibold text-rose-600">
            Không thể tải danh sách tài liệu từ máy chủ.
          </p>
          <Button variant="outline" size="sm" onClick={() => refetchDocs()}>
            Thử tải lại
          </Button>
        </Card>
      )}

      {/* Main Content */}
      {!isLoadingDocs && !isDocsError && (
        <>
          {/* Chế độ xem toàn diện theo từng môn (khi không lọc môn cụ thể và không tìm kiếm) */}
          {selectedCourseId === 'all' &&
          searchQuery.trim() === '' &&
          selectedStatus === 'all' &&
          selectedRoleFilter === 'all' ? (
            <div className="space-y-3">
              {courses.map((course) => {
                const courseDocs = documents.filter((d) => d.course_id === course.id);
                const isExpanded = Boolean(expandedCourseIds[course.id]);

                return (
                  <div
                    key={course.id}
                    className="bg-surface rounded-2xl border border-border overflow-hidden shadow-[var(--elevation-card)]"
                  >
                    {/* Accordion Header */}
                    <div
                      role="button"
                      tabIndex={0}
                      aria-expanded={isExpanded}
                      onClick={() => toggleCourseExpand(course.id)}
                      onKeyDown={(e) => {
                        if (e.key === 'Enter' || e.key === ' ') {
                          e.preventDefault();
                          toggleCourseExpand(course.id);
                        }
                      }}
                      className="flex items-center justify-between gap-3 px-5 py-4 cursor-pointer hover:bg-surface-container-low/60 transition-colors"
                    >
                      <div className="flex items-center gap-3 min-w-0">
                        {isExpanded ? (
                          <ChevronDown
                            className="w-4 h-4 text-text-secondary shrink-0"
                            aria-hidden="true"
                          />
                        ) : (
                          <ChevronRight
                            className="w-4 h-4 text-text-secondary shrink-0"
                            aria-hidden="true"
                          />
                        )}
                        <Folder
                          className="w-5 h-5 text-primary-text shrink-0"
                          strokeWidth={2}
                          aria-hidden="true"
                        />
                        <div className="min-w-0">
                          <h2 className="text-sm sm:text-base font-extrabold text-text-primary truncate">
                            {course.name}
                          </h2>
                          <span className="text-xs text-text-secondary font-medium">
                            Mã khóa học:{' '}
                            <strong className="text-primary-text">
                              {course.course_code || 'Chung'}
                            </strong>{' '}
                            • {courseDocs.length} tài liệu
                          </span>
                        </div>
                      </div>

                      <Link
                        to={`/courses/${course.id}`}
                        onClick={(e) => e.stopPropagation()}
                        className="inline-flex items-center gap-1 text-xs font-semibold text-primary-text hover:underline shrink-0"
                      >
                        <span>Vào khóa học</span>
                        <ChevronRight className="w-3.5 h-3.5" aria-hidden="true" />
                      </Link>
                    </div>

                    {/* Các thư mục tài liệu của môn này (mặc định thu gọn) */}
                    {isExpanded && (
                      <div className="p-4 border-t border-border bg-surface-container-low/30 space-y-2.5">
                        {groupDocumentsByFolder(courseDocs).map((folder) => {
                          const folderKey = `${course.id}:${folder.key}`;
                          const isFolderExpanded = Boolean(expandedFolderKeys[folderKey]);

                          return (
                            <div
                              key={folder.key}
                              className="bg-surface rounded-xl border border-border overflow-hidden"
                            >
                              <div
                                role="button"
                                tabIndex={0}
                                aria-expanded={isFolderExpanded}
                                onClick={() => toggleFolderExpand(course.id, folder.key)}
                                onKeyDown={(e) => {
                                  if (e.key === 'Enter' || e.key === ' ') {
                                    e.preventDefault();
                                    toggleFolderExpand(course.id, folder.key);
                                  }
                                }}
                                className="flex items-center justify-between gap-3 px-4 py-3 cursor-pointer hover:bg-surface-container-low/60 transition-colors"
                              >
                                <div className="flex items-center gap-3 min-w-0">
                                  {isFolderExpanded ? (
                                    <ChevronDown
                                      className="w-4 h-4 text-text-secondary shrink-0"
                                      aria-hidden="true"
                                    />
                                  ) : (
                                    <ChevronRight
                                      className="w-4 h-4 text-text-secondary shrink-0"
                                      aria-hidden="true"
                                    />
                                  )}
                                  <Folder
                                    className="w-4 h-4 text-primary-text shrink-0"
                                    strokeWidth={2}
                                    aria-hidden="true"
                                  />
                                  <div className="min-w-0">
                                    <h3 className="text-sm font-bold text-text-primary truncate">
                                      {folder.label}
                                    </h3>
                                    <span className="text-xs text-text-secondary font-medium">
                                      {folder.docs.length} tài liệu
                                    </span>
                                  </div>
                                </div>
                              </div>

                              {isFolderExpanded && (
                                <div className="p-4 border-t border-border bg-surface-container-low/20">
                                  {folder.docs.length > 0 ? (
                                    <div className="grid grid-cols-1 md:grid-cols-2 lg:grid-cols-3 gap-4">
                                      {folder.docs.map((doc) => (
                                        <DocumentItemCard
                                          key={doc.id}
                                          doc={doc}
                                          onDownload={() => handleDownload(doc)}
                                          onManageTag={() => setTagModalDoc(doc)}
                                          onDelete={() => setDeletingDoc(doc)}
                                          onRetry={() => handleRetry(doc)}
                                          isRetrying={
                                            retryDocMutation.isPending &&
                                            retryDocMutation.variables === doc.id
                                          }
                                        />
                                      ))}
                                    </div>
                                  ) : (
                                    <div className="p-3 bg-surface rounded-lg border border-dashed border-border text-center text-xs text-text-muted">
                                      Chưa có tài liệu nào trong thư mục này.
                                    </div>
                                  )}
                                </div>
                              )}
                            </div>
                          );
                        })}
                      </div>
                    )}
                  </div>
                );
              })}
            </div>
          ) : (
            /* Chế độ xem theo kết quả lọc */
            <div className="space-y-4">
              <div className="flex items-center justify-between text-xs text-text-secondary">
                <span>
                  Tìm thấy <strong>{documents.length}</strong> tài liệu phù hợp
                </span>
              </div>

              {documents.length > 0 ? (
                <div className="grid grid-cols-1 md:grid-cols-2 lg:grid-cols-3 gap-4">
                  {documents.map((doc) => (
                    <DocumentItemCard
                      key={doc.id}
                      doc={doc}
                      courseName={getCourse(doc.course_id)?.name}
                      courseCode={getCourse(doc.course_id)?.course_code}
                      onDownload={() => handleDownload(doc)}
                      onManageTag={() => setTagModalDoc(doc)}
                      onDelete={() => setDeletingDoc(doc)}
                      onRetry={() => handleRetry(doc)}
                      isRetrying={retryDocMutation.isPending && retryDocMutation.variables === doc.id}
                    />
                  ))}
                </div>
              ) : (
                <Card className="p-8 text-center space-y-3 rounded-2xl">
                  <img
                    src={EDUSENSE_3D_ASSETS.rag}
                    alt="Không tìm thấy tài liệu"
                    className="w-20 h-20 rounded-2xl object-cover mx-auto border border-primary-border"
                  />
                  <p className="text-sm font-bold text-text-primary">
                    Không tìm thấy tài liệu nào phù hợp với bộ lọc
                  </p>
                  <p className="text-xs text-text-secondary">
                    Hãy thử thay đổi từ khóa tìm kiếm hoặc điều chỉnh điều kiện lọc môn học.
                  </p>
                  <Button
                    variant="primary"
                    size="md"
                    leftIcon={<Upload className="w-4 h-4" />}
                    onClick={openUploadModal}
                  >
                    Tải tài liệu mới lên
                  </Button>
                </Card>
              )}
            </div>
          )}
        </>
      )}

      {/* Modal Quản lý Nhãn (Tags) */}
      <Modal
        isOpen={Boolean(tagModalDoc)}
        onClose={() => setTagModalDoc(null)}
        title="Quản lý Nhãn Tài liệu"
      >
        {tagModalDoc && (
          <div className="space-y-4">
            <p className="text-xs text-text-secondary">
              Tài liệu: <strong className="text-text-primary">{tagModalDoc.title}</strong>
            </p>

            <div className="space-y-2">
              <label className="block text-xs font-bold text-text-primary">Các nhãn hiện có:</label>
              <div className="flex flex-wrap gap-1.5 min-h-[36px] p-2 bg-surface-container-low rounded-xl border border-border">
                {tagModalDoc.tags && tagModalDoc.tags.length > 0 ? (
                  tagModalDoc.tags.map((tag) => (
                    <span
                      key={tag}
                      className="inline-flex items-center gap-1 px-2.5 py-1 rounded-full bg-primary-container text-on-primary-container border border-primary-border text-xs font-semibold"
                    >
                      <span>{tag}</span>
                      <button
                        type="button"
                        onClick={() => handleRemoveTag(tag)}
                        aria-label={`Gỡ nhãn ${tag}`}
                        className="hover:text-error transition-colors cursor-pointer"
                        title="Gỡ nhãn này"
                      >
                        <X className="w-3 h-3" aria-hidden="true" />
                      </button>
                    </span>
                  ))
                ) : (
                  <span className="text-xs text-text-muted italic">Chưa gắn nhãn nào</span>
                )}
              </div>
            </div>

            <form onSubmit={handleAddTag} className="flex gap-2">
              <Input
                placeholder="Nhập tên nhãn mới..."
                value={newTagName}
                onChange={(e) => setNewTagName(e.target.value)}
                className="flex-1"
              />
              <Button
                type="submit"
                variant="primary"
                size="md"
                isLoading={addTagMutation.isPending}
                leftIcon={<Plus className="w-4 h-4" />}
              >
                Gắn nhãn
              </Button>
            </form>

            <div className="flex justify-end pt-2">
              <Button variant="outline" size="sm" onClick={() => setTagModalDoc(null)}>
                Đóng
              </Button>
            </div>
          </div>
        )}
      </Modal>

      {/* Modal Xác nhận Xóa Tài liệu */}
      <Modal
        isOpen={Boolean(deletingDoc)}
        onClose={() => setDeletingDoc(null)}
        title="Xác nhận Xóa Tài liệu"
      >
        {deletingDoc && (
          <div className="space-y-4">
            <p className="text-sm text-text-primary leading-relaxed">
              Bạn có chắc chắn muốn xóa vĩnh viễn tài liệu <strong>&ldquo;{deletingDoc.title}&rdquo;</strong>? Thao tác này không thể hoàn tác.
            </p>

            <div className="flex justify-end gap-2 pt-2">
              <Button variant="outline" size="sm" onClick={() => setDeletingDoc(null)}>
                Hủy
              </Button>
              <Button
                variant="danger"
                size="sm"
                isLoading={deleteMutation.isPending}
                leftIcon={<Trash2 className="w-4 h-4" />}
                onClick={handleDeleteDoc}
              >
                Xóa tài liệu
              </Button>
            </div>
          </div>
        )}
      </Modal>

      {/* Modal Tải tài liệu lên kèm chọn môn & phân loại */}
      <Modal
        isOpen={isUploadModalOpen}
        onClose={() => setIsUploadModalOpen(false)}
        title="Tải tài liệu học tập lên"
        maxWidthClass="max-w-2xl"
      >
        <div className="space-y-4">
          <div className="space-y-1.5">
            <label htmlFor="upload-course-select" className="block text-xs font-semibold text-text-primary">
              Gán vào môn học
            </label>
            <select
              id="upload-course-select"
              value={uploadCourseId}
              onChange={(e) => setUploadCourseId(e.target.value)}
              className="w-full min-h-[40px] max-sm:min-h-[44px] px-3 py-2 rounded-lg bg-surface border border-outline text-xs sm:text-sm font-medium text-text-primary focus:outline-none focus:ring-2 focus:ring-primary"
            >
              {courses.length === 0 ? (
                <option value="">Chưa có môn học nào — hãy tạo môn học trước</option>
              ) : (
                courses.map((c) => (
                  <option key={c.id} value={c.id}>
                    {c.course_code ? `${c.course_code} - ` : ''}{c.name}
                  </option>
                ))
              )}
            </select>
          </div>

          <DropzoneArea
            onFilesSelected={(files) => handleFilesSelected(files, uploadCourseId || undefined)}
            documentRole={uploadRole}
            onDocumentRoleChange={setUploadRole}
            courseTitle={getCourse(uploadCourseId)?.name}
          />
        </div>
      </Modal>

      {/* Floating Multi-file Upload Queue Tray */}
      <UploadQueueTray
        items={uploadQueue.items}
        onRemove={uploadQueue.removeItem}
        onCancel={uploadQueue.cancelItem}
        onRetry={uploadQueue.retryItem}
        onClearCompleted={uploadQueue.clearCompleted}
      />
    </div>
  );
};

// Component thẻ tài liệu với DocumentPreviewThumbnail
interface DocumentItemCardProps {
  doc: DocumentData;
  courseName?: string | null;
  courseCode?: string | null;
  onDownload: () => void;
  onManageTag: () => void;
  onDelete: () => void;
  onRetry?: () => void;
  isRetrying?: boolean;
}

const DocumentItemCard: React.FC<DocumentItemCardProps> = ({
  doc,
  courseName,
  courseCode,
  onDownload,
  onManageTag,
  onDelete,
  onRetry,
  isRetrying,
}) => {
  const isReady = doc.status === 'embedded';
  const roleLabel =
    DOCUMENT_ROLE_OPTIONS.find((opt) => opt.value === doc.document_role)?.label ??
    'Bài giảng từng buổi';

  return (
    <Card hoverable className="space-y-3 flex flex-col justify-between rounded-2xl">
      <div className="space-y-2.5">
        <DocumentPreviewThumbnail
          fileType={doc.file_type}
          status={doc.status}
          isReady={isReady}
          chunksProcessed={doc.chunks_processed}
          totalChunks={doc.total_chunks}
          pageCount={doc.page_count}
          fileSizeBytes={doc.file_size_bytes}
          processingErrorCode={doc.processing_error_code}
        />

        <div className="flex items-center justify-between gap-2 pt-0.5">
          {courseCode ? (
            <p className="text-[11px] font-mono font-bold text-primary-text truncate">
              {courseCode} {courseName ? `• ${courseName}` : ''}
            </p>
          ) : (
            <span />
          )}
          <Badge variant={doc.document_role === 'syllabus' ? 'primary' : 'lavender'} className="shrink-0">
            {roleLabel}
          </Badge>
        </div>

        <div className="flex items-start gap-2.5 pt-0.5">
          <FileText className="w-5 h-5 text-primary-text shrink-0 mt-0.5" strokeWidth={2.2} aria-hidden="true" />
          <div className="min-w-0">
            <h3 className="text-sm font-bold text-text-primary line-clamp-2 leading-snug" title={doc.title}>
              {doc.title}
            </h3>
            <p className="text-[11px] text-text-muted mt-0.5 truncate">{doc.original_file_name}</p>
          </div>
        </div>

        {doc.status === 'failed' && (
          <div className="rounded-xl bg-error-container border border-error-border p-2.5 text-xs text-on-error-container flex items-start gap-2">
            <AlertCircle className="w-4 h-4 shrink-0 mt-0.5 text-error" aria-hidden="true" />
            <div className="min-w-0">
              <p className="font-bold">
                {doc.processing_error_code === 'PAGE_LIMIT_EXCEEDED'
                  ? 'Vượt quá giới hạn số trang cho phép (tối đa 200 trang).'
                  : doc.processing_error_code === 'QUOTA_EXCEEDED'
                  ? 'Hạn mức AI tạm thời bị nghẽn (429 Rate Limit).'
                  : doc.processing_error_code === 'EMPTY_DOCUMENT'
                  ? 'Tài liệu không có văn bản có thể trích xuất.'
                  : doc.processing_error_code === 'CORRUPT_FILE'
                  ? 'Tệp tin bị hỏng hoặc mã hóa không đọc được.'
                  : 'Bóc tách tài liệu gặp lỗi trong quá trình xử lý.'}
              </p>
              <p className="text-[11px] mt-0.5 opacity-90">
                {doc.processing_error_code === 'PAGE_LIMIT_EXCEEDED'
                  ? 'Hệ thống đã nâng giới hạn xử lý lên 200 trang. Hãy bấm Thử lại để AI xử lý.'
                  : doc.processing_error_code === 'QUOTA_EXCEEDED'
                  ? 'Hệ thống đã có cơ chế tự động chờ quota. Hãy bấm Thử lại để AI hoàn tất nhúng vector.'
                  : 'Bạn có thể bấm nút Thử lại để kích hoạt xử lý lại tài liệu này.'}
              </p>
            </div>
          </div>
        )}
      </div>

      <div className="pt-3 border-t border-border flex items-center justify-between text-xs gap-2">
        <button
          type="button"
          onClick={onManageTag}
          className="flex items-center gap-1 text-primary-text hover:underline font-medium truncate cursor-pointer max-w-[140px]"
          title="Bấm để quản lý nhãn"
        >
          <TagIcon className="w-3.5 h-3.5 shrink-0" aria-hidden="true" />
          <span className="truncate">{doc.tags?.join(', ') || 'Gắn nhãn'}</span>
        </button>

        <div className="flex items-center gap-1 shrink-0">
          {doc.status === 'failed' && onRetry && (
            <Button
              variant="secondary"
              size="sm"
              isLoading={isRetrying}
              leftIcon={<RotateCw className="w-3.5 h-3.5" />}
              onClick={onRetry}
            >
              Thử lại
            </Button>
          )}

          <Button
            variant="outline"
            size="sm"
            leftIcon={<Download className="w-3.5 h-3.5" />}
            onClick={onDownload}
          >
            Tải về
          </Button>

          <button
            type="button"
            onClick={onDelete}
            aria-label={`Xóa tài liệu ${doc.title}`}
            className="relative p-1.5 rounded-lg text-text-muted hover:text-error hover:bg-error-container transition-colors cursor-pointer after:absolute after:-inset-2 sm:after:inset-0"
            title="Xóa tài liệu"
          >
            <Trash2 className="w-3.5 h-3.5" aria-hidden="true" />
          </button>
        </div>
      </div>
    </Card>
  );
};
