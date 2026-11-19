import React, { useState, useRef, useEffect } from 'react';
import { Link, useSearchParams } from 'react-router-dom';
import {
  FileText,
  Upload,
  Download,
  Tag as TagIcon,
  BookOpen,
  FolderOpen,
  ChevronRight,
  Trash2,
  Plus,
  X,
  Search,
  Filter,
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
  useUploadDocument,
  useDeleteDocument,
  useAddDocumentTag,
  useRemoveDocumentTag,
} from './hooks';
import {
  DocumentPreviewThumbnail,
  EDUSENSE_3D_ASSETS,
} from '../../components/ui/EduSenseVisuals';
import type { DocumentData } from '../../types';

export const DocumentsPage: React.FC = () => {
  const [searchParams] = useSearchParams();
  const [selectedCourseId, setSelectedCourseId] = useState<string>(searchParams.get('course_id') || 'all');
  const [selectedStatus, setSelectedStatus] = useState<string>('all');
  const [selectedFileType, setSelectedFileType] = useState<string>('all');
  const [searchQuery, setSearchQuery] = useState(searchParams.get('q') || '');
  const [debouncedQuery, setDebouncedQuery] = useState(searchQuery);

  // Modal quản lý tag
  const [tagModalDoc, setTagModalDoc] = useState<DocumentData | null>(null);
  const [newTagName, setNewTagName] = useState('');

  // Modal xác nhận xóa tài liệu
  const [deletingDoc, setDeletingDoc] = useState<DocumentData | null>(null);

  const fileInputRef = useRef<HTMLInputElement>(null);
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
    q: debouncedQuery.trim() || undefined,
    sort_by: 'created_at',
    sort_order: 'desc',
    skip: 0,
    limit: 100,
  });

  const uploadMutation = useUploadDocument();
  const deleteMutation = useDeleteDocument();
  const addTagMutation = useAddDocumentTag();
  const removeTagMutation = useRemoveDocumentTag();

  const documents = documentsData?.items || [];
  const readyCount = documents.filter(
    (d) => d.status === 'embedded'
  ).length;

  // Group tài liệu theo môn học
  const getCourse = (courseId?: string | null) => {
    if (!courseId) return null;
    return courses.find((c) => c.id === courseId) || null;
  };

  // Đếm số lượng tài liệu
  const unassignedCount = documents.filter((d) => !d.course_id).length;

  // Xử lý upload tài liệu mới
  const handleUpload = async (e: React.ChangeEvent<HTMLInputElement>) => {
    const file = e.target.files?.[0];
    if (!file) return;

    if (file.size > 20 * 1024 * 1024) {
      addToast({
        title: 'Tệp quá kích thước',
        description: 'Tài liệu tải lên không được vượt quá 20MB.',
        variant: 'error',
      });
      return;
    }

    const assignedCourseId =
      selectedCourseId !== 'all' && selectedCourseId !== 'unassigned'
        ? selectedCourseId
        : courses[0]?.id;

    try {
      await uploadMutation.mutateAsync({
        file,
        title: file.name,
        course_id: assignedCourseId,
      });

      addToast({
        title: 'Tải tài liệu lên thành công',
        description: `Tài liệu "${file.name}" đã được tải lên và đang được phân tích.`,
        variant: 'success',
      });
    } catch (err) {
      addToast({
        title: 'Lỗi tải tài liệu',
        description: err instanceof Error ? err.message : 'Không thể tải tài liệu lên.',
        variant: 'error',
      });
    } finally {
      if (fileInputRef.current) {
        fileInputRef.current.value = '';
      }
    }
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
      {/* Hidden File Input */}
      <input
        ref={fileInputRef}
        type="file"
        accept=".pdf,.docx,.txt"
        className="hidden"
        onChange={handleUpload}
      />

      {/* Top Asymmetric Bento Header */}
      <div className="grid grid-cols-1 lg:grid-cols-12 gap-4 items-stretch">
        <div className="lg:col-span-8 flex flex-col sm:flex-row items-start sm:items-center justify-between gap-4 bg-white p-6 rounded-3xl border border-[#E5E7EB] shadow-2xs">
          <div className="flex items-center gap-4">
            <img
              src={EDUSENSE_3D_ASSETS.rag}
              alt="Kho Tài liệu Học tập AI"
              className="hidden sm:block w-16 h-16 rounded-2xl object-cover border border-[#7C3AED]/20 shadow-2xs shrink-0"
            />
            <div>
              <div className="flex items-center gap-2 flex-wrap">
                <h1 className="text-xl sm:text-2xl font-extrabold text-[#334155] tracking-tight">
                  Kho Tài liệu Học tập
                </h1>
                <Badge variant="lavender">{documents.length} tài liệu</Badge>
              </div>
              <p className="text-xs sm:text-sm text-[#64748B] mt-1">
                Tổng hợp toàn bộ giáo trình, slide bài giảng và tài liệu ôn thi được phân loại tự động theo từng môn học.
              </p>
            </div>
          </div>

          <Button
            variant="primary"
            size="sm"
            isLoading={uploadMutation.isPending}
            leftIcon={<Upload className="w-4 h-4" />}
            onClick={() => fileInputRef.current?.click()}
            className="shrink-0"
          >
            Tải tài liệu lên (Tối đa 20MB)
          </Button>
        </div>

        {/* Right 4 Cols: Vector Indexing Summary Bento */}
        <div className="lg:col-span-4 rounded-3xl bg-gradient-to-br from-[#EDE9FE] via-white to-[#EDE9FE]/50 border border-[#7C3AED]/20 p-5 flex items-center justify-between gap-4 shadow-2xs">
          <div className="space-y-1">
            <span className="text-[10px] font-mono uppercase tracking-wider text-[#6D28D9] font-bold">
              Trạng thái Vector RAG
            </span>
            <p className="text-lg font-extrabold text-[#334155] tabular-nums">
              {readyCount} / {documents.length} tệp sẵn sàng
            </p>
            <p className="text-xs text-[#64748B]">
              Đã phân rã đoạn văn & sẵn sàng đối chiếu AI
            </p>
          </div>
          <FileText className="w-8 h-8 text-[#7C3AED] shrink-0" strokeWidth={2.2} />
        </div>
      </div>

      {/* Filter & Search Bar */}
      <div className="flex flex-col md:flex-row items-stretch md:items-center justify-between gap-3 bg-white p-4 rounded-2xl border border-[#E5E7EB] shadow-2xs">
        <div className="relative flex-1">
          <Search className="w-4 h-4 absolute left-3.5 top-1/2 -translate-y-1/2 text-[#94A3B8]" />
          <input
            type="text"
            value={searchQuery}
            onChange={(e) => setSearchQuery(e.target.value)}
            placeholder="Tìm tài liệu theo tên, tệp tin hoặc nhãn..."
            className="w-full pl-9 pr-4 py-2 rounded-xl bg-[#F8FAFC] border border-[#E5E7EB] text-xs font-medium text-[#334155] focus:bg-white focus:outline-none focus:ring-2 focus:ring-[#7C3AED]"
          />
        </div>

        <div className="flex items-center gap-2 overflow-x-auto pb-1 md:pb-0">
          <div className="flex items-center gap-1.5 text-xs text-[#64748B] font-bold shrink-0">
            <Filter className="w-3.5 h-3.5 text-[#7C3AED]" />
            <span>Môn:</span>
          </div>
          <select
            aria-label="Chọn môn học"
            value={selectedCourseId}
            onChange={(e) => setSelectedCourseId(e.target.value)}
            className="px-3 py-1.5 rounded-xl bg-[#F8FAFC] border border-[#E5E7EB] text-xs font-bold text-[#334155] focus:outline-none focus:ring-2 focus:ring-[#7C3AED]"
          >
            <option value="all">Tất cả môn</option>
            {courses.map((c) => (
              <option key={c.id} value={c.id}>
                {c.course_code ? `${c.course_code} - ` : ''}{c.name}
              </option>
            ))}
            <option value="unassigned">Chưa phân môn</option>
          </select>

          <select
            aria-label="Chọn trạng thái"
            value={selectedStatus}
            onChange={(e) => setSelectedStatus(e.target.value)}
            className="px-3 py-1.5 rounded-xl bg-[#F8FAFC] border border-[#E5E7EB] text-xs font-bold text-[#334155] focus:outline-none focus:ring-2 focus:ring-[#7C3AED]"
          >
            <option value="all">Mọi trạng thái</option>
            <option value="embedded">Sẵn sàng</option>
            <option value="processing">Đang xử lý</option>
          </select>

          {(selectedCourseId !== 'all' || selectedStatus !== 'all' || searchQuery.trim() !== '') && (
            <button
              type="button"
              onClick={() => {
                setSelectedCourseId('all');
                setSelectedStatus('all');
                setSelectedFileType('all');
                setSearchQuery('');
              }}
              className="text-xs text-[#7C3AED] hover:underline font-bold px-2 py-1 shrink-0 cursor-pointer"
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
          {selectedCourseId === 'all' && searchQuery.trim() === '' && selectedStatus === 'all' ? (
            <div className="space-y-8">
              {courses.map((course) => {
                const courseDocs = documents.filter((d) => d.course_id === course.id);

                return (
                  <div key={course.id} className="space-y-3">
                    {/* Tiêu đề nhóm khóa học */}
                    <div className="flex items-center justify-between pb-2 border-b border-[#E5E7EB]">
                      <div className="flex items-center gap-2.5">
                        <BookOpen className="w-6 h-6 text-[#7C3AED] shrink-0" strokeWidth={2.2} />
                        <div>
                          <h2 className="text-base font-extrabold text-[#334155]">
                            {course.name}
                          </h2>
                          <span className="text-xs text-[#64748B] font-medium">
                            Mã khóa học: <strong className="text-[#7C3AED]">{course.course_code || 'Chung'}</strong> • {courseDocs.length} tài liệu
                          </span>
                        </div>
                      </div>

                      <Link
                        to={`/courses/${course.id}`}
                        className="inline-flex items-center gap-1 text-xs font-semibold text-[#7C3AED] hover:underline"
                      >
                        <span>Vào khóa học</span>
                        <ChevronRight className="w-3.5 h-3.5" />
                      </Link>
                    </div>

                    {/* Grid tài liệu của môn này */}
                    {courseDocs.length > 0 ? (
                      <div className="grid grid-cols-1 md:grid-cols-2 lg:grid-cols-3 gap-4">
                        {courseDocs.map((doc) => (
                          <DocumentItemCard
                            key={doc.id}
                            doc={doc}
                            onDownload={() => handleDownload(doc)}
                            onManageTag={() => setTagModalDoc(doc)}
                            onDelete={() => setDeletingDoc(doc)}
                          />
                        ))}
                      </div>
                    ) : (
                      <div className="p-4 bg-[#F8FAFC] rounded-2xl border border-dashed border-[#E5E7EB] text-center text-xs text-[#94A3B8]">
                        Môn học này chưa có tài liệu nào.
                      </div>
                    )}
                  </div>
                );
              })}

              {/* Nhóm tài liệu chung / chưa phân môn */}
              {unassignedCount > 0 && (
                <div className="space-y-3 pt-2">
                  <div className="flex items-center justify-between pb-2 border-b border-[#E5E7EB]">
                    <div className="flex items-center gap-2.5">
                      <FolderOpen className="w-6 h-6 text-[#64748B] shrink-0" strokeWidth={2.2} />
                      <div>
                        <h2 className="text-base font-extrabold text-[#334155]">
                          Tài liệu chung & Kỹ năng
                        </h2>
                        <span className="text-xs text-[#64748B] font-medium">
                          {unassignedCount} tài liệu bổ trợ
                        </span>
                      </div>
                    </div>
                  </div>

                  <div className="grid grid-cols-1 md:grid-cols-2 lg:grid-cols-3 gap-4">
                    {documents
                      .filter((d) => !d.course_id)
                      .map((doc) => (
                        <DocumentItemCard
                          key={doc.id}
                          doc={doc}
                          onDownload={() => handleDownload(doc)}
                          onManageTag={() => setTagModalDoc(doc)}
                          onDelete={() => setDeletingDoc(doc)}
                        />
                      ))}
                  </div>
                </div>
              )}
            </div>
          ) : (
            /* Chế độ xem theo kết quả lọc */
            <div className="space-y-4">
              <div className="flex items-center justify-between text-xs text-[#64748B]">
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
                    />
                  ))}
                </div>
              ) : (
                <Card className="p-8 text-center space-y-3 rounded-3xl">
                  <img
                    src={EDUSENSE_3D_ASSETS.rag}
                    alt="Không tìm thấy tài liệu"
                    className="w-20 h-20 rounded-2xl object-cover mx-auto border border-[#7C3AED]/20"
                  />
                  <p className="text-sm font-bold text-[#334155]">
                    Không tìm thấy tài liệu nào phù hợp với bộ lọc
                  </p>
                  <p className="text-xs text-[#64748B]">
                    Hãy thử thay đổi từ khóa tìm kiếm hoặc điều chỉnh điều kiện lọc môn học.
                  </p>
                  <Button
                    variant="primary"
                    size="sm"
                    leftIcon={<Upload className="w-4 h-4" />}
                    onClick={() => fileInputRef.current?.click()}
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
            <p className="text-xs text-[#64748B]">
              Tài liệu: <strong className="text-[#334155]">{tagModalDoc.title}</strong>
            </p>

            <div className="space-y-2">
              <label className="block text-xs font-bold text-[#334155]">Các nhãn hiện có:</label>
              <div className="flex flex-wrap gap-1.5 min-h-[36px] p-2 bg-[#F8FAFC] rounded-xl border border-[#E5E7EB]">
                {tagModalDoc.tags && tagModalDoc.tags.length > 0 ? (
                  tagModalDoc.tags.map((tag) => (
                    <span
                      key={tag}
                      className="inline-flex items-center gap-1 px-2.5 py-1 rounded-lg bg-[#EDE9FE] text-[#6D28D9] text-xs font-bold"
                    >
                      <span>{tag}</span>
                      <button
                        type="button"
                        onClick={() => handleRemoveTag(tag)}
                        className="hover:text-rose-600 transition-colors cursor-pointer"
                        title="Gỡ nhãn này"
                      >
                        <X className="w-3 h-3" />
                      </button>
                    </span>
                  ))
                ) : (
                  <span className="text-xs text-[#94A3B8] italic">Chưa gắn nhãn nào</span>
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
            <p className="text-sm text-[#334155] leading-relaxed">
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
}

const DocumentItemCard: React.FC<DocumentItemCardProps> = ({
  doc,
  courseName,
  courseCode,
  onDownload,
  onManageTag,
  onDelete,
}) => {
  const isReady = doc.status === 'embedded';

  return (
    <Card hoverable className="space-y-3 flex flex-col justify-between rounded-3xl">
      <div className="space-y-2.5">
        <DocumentPreviewThumbnail
          fileType={doc.file_type}
          status={doc.status}
          isReady={isReady}
          chunksProcessed={doc.chunks_processed}
          totalChunks={doc.total_chunks}
          pageCount={doc.page_count}
          fileSizeBytes={doc.file_size_bytes}
        />

        {courseCode && (
          <p className="text-[11px] font-mono font-bold text-[#7C3AED] pt-0.5">
            {courseCode} {courseName ? `• ${courseName}` : ''}
          </p>
        )}

        <div className="flex items-start gap-2.5 pt-0.5">
          <FileText className="w-5 h-5 text-[#7C3AED] shrink-0 mt-0.5" strokeWidth={2.2} />
          <div className="min-w-0">
            <h3 className="text-sm font-bold text-[#334155] line-clamp-2 leading-snug" title={doc.title}>
              {doc.title}
            </h3>
            <p className="text-[11px] text-[#94A3B8] mt-0.5 truncate">{doc.original_file_name}</p>
          </div>
        </div>
      </div>

      <div className="pt-3 border-t border-[#E5E7EB] flex items-center justify-between text-xs gap-2">
        <button
          type="button"
          onClick={onManageTag}
          className="flex items-center gap-1 text-[#6D28D9] hover:underline font-medium truncate cursor-pointer max-w-[140px]"
          title="Bấm để quản lý nhãn"
        >
          <TagIcon className="w-3.5 h-3.5 shrink-0" />
          <span className="truncate">{doc.tags?.join(', ') || 'Gắn nhãn'}</span>
        </button>

        <div className="flex items-center gap-1 shrink-0">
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
            className="p-1.5 rounded-lg text-[#94A3B8] hover:text-rose-600 hover:bg-rose-50 transition-colors cursor-pointer"
            title="Xóa tài liệu"
          >
            <Trash2 className="w-3.5 h-3.5" />
          </button>
        </div>
      </div>
    </Card>
  );
};
