import React, { useState, useEffect, useRef, useMemo } from 'react';
import { useParams, useNavigate, useSearchParams } from 'react-router-dom';
import {
  Send,
  Bot,
  User as UserIcon,
  Plus,
  MessageSquare,
  Sparkles,
  FileCheck2,
  Trash2,
  Check,
  ChevronDown,
  Info,
  PanelLeftOpen,
  PanelLeftClose,
  X,
} from 'lucide-react';
import { Card } from '../../components/ui/Card';
import { Button } from '../../components/ui/Button';
import { Badge } from '../../components/ui/Badge';
import { Skeleton } from '../../components/ui/Skeleton';
import { useUIStore } from '../../stores/ui';
import {
  useConversations,
  useConversationDetail,
  useCreateConversation,
  useDeleteConversation,
  useSendMessage,
  useReadyDocuments,
  useCourses,
  useCourseSummary,
} from './hooks';
import { EDUSENSE_3D_ASSETS } from '../../components/ui/EduSenseVisuals';
import { FormattedMessage } from './FormattedMessage';
import { ApiError, type MessageData } from '../../types';
import { resolveConversationType } from '../../types/chat';
import { buildSuggestedPrompts } from './suggestedPromptsUtils';
import {
  CitationChipsSection,
  GracefulDegradationBanner,
  ProviderIndicatorBadge,
  getProviderBadgeMeta,
  type DegradationNoticeState,
} from './chatPresentation';

export const ChatPage: React.FC = () => {
  const { conversationId: urlConvId } = useParams<{ conversationId?: string }>();
  const [searchParams] = useSearchParams();
  const navigate = useNavigate();
  const addToast = useUIStore((state) => state.addToast);

  const urlCourseId = searchParams.get('course_id') || searchParams.get('courseId');
  const urlChapterId = searchParams.get('chapter_id');
  const urlChapterIndex = searchParams.get('chapter_index');
  const urlChapterTitle = searchParams.get('chapter_title');

  // Môn học được chọn (tự động chọn theo query ?course_id=... nếu có)
  const [selectedCourseId, setSelectedCourseId] = useState<string>(urlCourseId || 'all');
  const [selectedChapter, setSelectedChapter] = useState<{
    id: string;
    index?: string | null;
    title?: string | null;
  } | null>(
    urlChapterId
      ? { id: urlChapterId, index: urlChapterIndex, title: urlChapterTitle }
      : null
  );

  useEffect(() => {
    if (urlCourseId) {
      setSelectedCourseId(urlCourseId);
      setSelectedDocIds([]);
    }
  }, [urlCourseId]);

  useEffect(() => {
    if (urlChapterId) {
      setSelectedChapter({
        id: urlChapterId,
        index: urlChapterIndex,
        title: urlChapterTitle,
      });
    }
  }, [urlChapterId, urlChapterIndex, urlChapterTitle]);
  // Tài liệu được chọn đối chiếu RAG
  const [selectedDocIds, setSelectedDocIds] = useState<string[]>([]);
  const [isDocDropdownOpen, setIsDocDropdownOpen] = useState(false);
  // Collapsible sidebar on < lg (390px mobile / 820px tablet)
  const [isMobileSidebarOpen, setIsMobileSidebarOpen] = useState(false);

  // Input chat & trạng thái phản hồi
  const [input, setInput] = useState('');
  const [lastDisclaimer, setLastDisclaimer] = useState<string | null>(null);
  const [degradationNotice, setDegradationNotice] = useState<DegradationNoticeState | null>(null);
  const [activeCitationKey, setActiveCitationKey] = useState<string | null>(null);

  const messagesContainerRef = useRef<HTMLDivElement>(null);
  const docDropdownRef = useRef<HTMLDivElement>(null);

  // API Queries & Mutations
  const { data: coursesData } = useCourses();
  const courses = coursesData?.items || [];

  const {
    data: convListData,
    isLoading: isLoadingConvs,
    isError: isConvsError,
    refetch: refetchConvs,
  } = useConversations({
    course_id: selectedCourseId !== 'all' ? selectedCourseId : undefined,
  });
  const conversations = convListData?.items || [];

  // Active conversation ID: chỉ mở hội thoại khi có URL param convId (không tự động mở hội thoại cũ)
  const activeConvId = urlConvId || null;

  const {
    data: convDetailData,
    isLoading: isLoadingDetail,
    isError: isDetailError,
    refetch: refetchDetail,
  } = useConversationDetail(activeConvId);

  const { data: readyDocsData } = useReadyDocuments(
    selectedCourseId !== 'all' ? selectedCourseId : undefined
  );
  const readyDocuments = (readyDocsData?.items || []).filter((d) => d.status === 'embedded');

  const detailCourseId = convDetailData?.conversation?.course_id ?? null;

  // Khi vào /chat từ menu (không có convId và không có course_id), mặc định chọn "Tất cả môn học"
  useEffect(() => {
    if (!urlConvId && !urlCourseId) {
      setSelectedCourseId('all');
      setSelectedDocIds([]);
      setSelectedChapter(null);
    }
  }, [urlConvId, urlCourseId]);

  // Chỉ đồng bộ môn học khi người dùng chủ động mở một phiên hội thoại cụ thể
  useEffect(() => {
    if (urlConvId && detailCourseId && selectedCourseId === 'all') {
      setSelectedCourseId(detailCourseId);
    }
  }, [urlConvId, convDetailData?.conversation?.id, detailCourseId]);

  // Reset transient notices when switching conversation
  useEffect(() => {
    setDegradationNotice(null);
    setActiveCitationKey(null);
  }, [activeConvId]);

  const effectiveCourseId =
    detailCourseId || (selectedCourseId !== 'all' ? selectedCourseId : null);

  const selectedCourse = useMemo(() => {
    if (selectedCourseId === 'all') return null;
    return courses.find((c) => c.id === selectedCourseId) || null;
  }, [courses, selectedCourseId]);

  const { data: courseSummary } = useCourseSummary(selectedCourse?.id);

  // Sinh câu hỏi gợi ý thông minh từ dữ liệu môn học, tóm tắt giáo trình và tài liệu đối chiếu
  const suggestedPrompts = useMemo(() => {
    return buildSuggestedPrompts({
      selectedCourse,
      summary: courseSummary,
      documents: readyDocuments,
      courses,
    });
  }, [selectedCourse, courseSummary, readyDocuments, courses]);

  const createConvMutation = useCreateConversation();
  const deleteConvMutation = useDeleteConversation();
  const sendMessageMutation = useSendMessage();

  const messages: MessageData[] = convDetailData?.messages || [];

  // Determine active provider from latest non-degraded assistant message
  const latestAssistantProvider = useMemo(() => {
    for (let i = messages.length - 1; i >= 0; i -= 1) {
      const msg = messages[i];
      if (msg.role === 'assistant' && msg.model_name !== 'edusense-degraded' && !msg.degraded) {
        if (msg.provider || msg.model_name) {
          return { provider: msg.provider ?? null, modelName: msg.model_name ?? null };
        }
      }
    }
    return null;
  }, [messages]);

  const headerProviderBadge = useMemo(() => {
    if (!latestAssistantProvider) return null;
    return getProviderBadgeMeta(latestAssistantProvider.provider, latestAssistantProvider.modelName);
  }, [latestAssistantProvider]);

  // Cuộn khung tin nhắn xuống cuối khi có tin nhắn mới (không làm trôi thanh điều hướng trang)
  useEffect(() => {
    if (messagesContainerRef.current) {
      messagesContainerRef.current.scrollTop = messagesContainerRef.current.scrollHeight;
    }
  }, [messages, sendMessageMutation.isPending, degradationNotice]);

  // Click outside to close doc dropdown & Escape to close dropdown / citation popover
  useEffect(() => {
    const handleClickOutside = (e: MouseEvent) => {
      if (docDropdownRef.current && !docDropdownRef.current.contains(e.target as Node)) {
        setIsDocDropdownOpen(false);
      }
    };
    const handleKeyDown = (e: KeyboardEvent) => {
      if (e.key === 'Escape') {
        setIsDocDropdownOpen(false);
        setActiveCitationKey(null);
      }
    };
    document.addEventListener('mousedown', handleClickOutside);
    document.addEventListener('keydown', handleKeyDown);
    return () => {
      document.removeEventListener('mousedown', handleClickOutside);
      document.removeEventListener('keydown', handleKeyDown);
    };
  }, []);

  // Xử lý tạo cuộc hội thoại mới (chuyển về khung chat trống, chỉ lưu DB khi gửi tin nhắn đầu tiên)
  const handleCreateNewConversation = () => {
    setIsMobileSidebarOpen(false);
    setDegradationNotice(null);
    setActiveCitationKey(null);
    if (urlConvId) {
      const params = new URLSearchParams();
      if (selectedCourseId !== 'all') {
        params.set('course_id', selectedCourseId);
      }
      const query = params.toString();
      navigate(query ? `/chat?${query}` : '/chat');
    }
  };

  // Xử lý xóa cuộc hội thoại
  const handleDeleteConversation = async (convId: string, e: React.MouseEvent) => {
    e.stopPropagation();
    try {
      await deleteConvMutation.mutateAsync(convId);
      addToast({
        title: 'Đã xóa cuộc trò chuyện',
        description: 'Phiên hội thoại đã được xóa khỏi danh sách.',
        variant: 'success',
      });
      if (activeConvId === convId) {
        navigate('/chat');
      }
    } catch (err) {
      addToast({
        title: 'Lỗi xóa hội thoại',
        description: err instanceof Error ? err.message : 'Không thể xóa hội thoại.',
        variant: 'error',
      });
    }
  };

  // Toggle chọn tài liệu
  const toggleSelectDoc = (docId: string) => {
    setSelectedDocIds((prev) =>
      prev.includes(docId) ? prev.filter((id) => id !== docId) : [...prev, docId]
    );
  };

  // Xử lý gửi tin nhắn
  const handleSend = async (questionText: string) => {
    const text = questionText.trim();
    if (!text || sendMessageMutation.isPending) return;

    let targetConvId = activeConvId;

    // Nếu chưa có cuộc hội thoại nào, tự động tạo mới
    if (!targetConvId) {
      try {
        const hasCourse = selectedCourseId !== 'all' && Boolean(selectedCourseId);
        const newConv = await createConvMutation.mutateAsync({
          title: text.slice(0, 40),
          course_id: hasCourse ? selectedCourseId : null,
          conversation_type: resolveConversationType(selectedCourseId),
        });
        targetConvId = newConv.id;
        navigate(`/chat/${newConv.id}`);
      } catch (err) {
        addToast({
          title: 'Lỗi tạo hội thoại',
          description: err instanceof Error ? err.message : 'Không thể khởi tạo phiên trò chuyện.',
          variant: 'error',
        });
        return;
      }
    }

    setInput('');
    setDegradationNotice(null);
    setActiveCitationKey(null);

    try {
      const res = await sendMessageMutation.mutateAsync({
        conversationId: targetConvId,
        payload: {
          content: text,
          document_ids: selectedDocIds.length > 0 ? selectedDocIds : undefined,
          chapter_id: selectedChapter?.id || undefined,
        },
      });

      if (res?.degraded) {
        setDegradationNotice({
          reason: res.reason ?? null,
          message:
            res.degraded_message ||
            res.message?.content ||
            res.disclaimer ||
            'Trợ lý AI hiện tạm thời gián đoạn. Bạn vui lòng thử lại sau ít phút nhé.',
          courseId: effectiveCourseId,
        });
        setLastDisclaimer(null);
      } else {
        setDegradationNotice(null);
        if (res?.disclaimer) {
          setLastDisclaimer(res.disclaimer);
        }
      }
    } catch (err) {
      if (err instanceof ApiError && [429, 502, 503, 504].includes(err.status)) {
        setDegradationNotice({
          reason: err.status === 429 ? 'quota_or_service_error' : null,
          message:
            err.message ||
            'Trợ lý AI hiện đang quá tải hoặc tạm thời gián đoạn. Bạn vui lòng thử lại sau ít phút nhé.',
          courseId: effectiveCourseId,
        });
      } else {
        addToast({
          title: 'Lỗi gửi tin nhắn',
          description: err instanceof Error ? err.message : 'Không thể gửi câu hỏi đến AI.',
          variant: 'error',
        });
      }
    }
  };

  const onSubmitForm = (e: React.FormEvent) => {
    e.preventDefault();
    handleSend(input);
  };

  return (
    <div className="space-y-4 lg:space-y-6">
      {/* Bento Header */}
      <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-4 bg-surface p-5 sm:p-6 rounded-3xl border border-border shadow-[var(--elevation-card)]">
        <div className="flex items-center gap-4">
          <img
            src={EDUSENSE_3D_ASSETS.rag}
            alt="Trợ lý AI RAG"
            className="hidden sm:block w-16 h-16 rounded-2xl object-cover border border-primary-border shadow-2xs shrink-0"
          />
          <div>
            <div className="flex items-center gap-2 mb-1 flex-wrap">
              <Badge variant="lavender">Trợ lý Hỏi đáp Giáo trình RAG</Badge>
              {headerProviderBadge ? (
                <span
                  className={`inline-flex items-center gap-1 px-2.5 py-0.5 rounded-full text-[11px] font-bold tracking-tight ${headerProviderBadge.className}`}
                >
                  {headerProviderBadge.label}
                </span>
              ) : (
                <span className="text-xs font-medium text-text-muted">
                  {selectedCourse ? 'Ngữ cảnh học phần' : 'Hỏi đáp đa môn'}
                </span>
              )}
            </div>
            <h1 className="text-xl sm:text-2xl font-extrabold text-text-primary tracking-tight">
              Hỏi đáp Giáo trình Thông minh
            </h1>
            <p className="text-xs text-text-secondary mt-1">
              Đặt câu hỏi trực tiếp trên tài liệu học phần. Trợ lý AI sẽ tổng hợp và kèm nguồn trích dẫn đối chiếu.
            </p>
          </div>
        </div>

        <div className="flex items-center gap-2">
          <select
            aria-label="Chọn phạm vi môn học"
            value={selectedCourseId}
            onChange={(e) => {
              setSelectedCourseId(e.target.value);
              setSelectedDocIds([]);
              setSelectedChapter(null);
            }}
            className="w-full sm:w-auto min-h-[44px] sm:min-h-[38px] px-3.5 py-2 rounded-xl bg-surface-container-low border border-outline text-xs font-bold text-text-primary focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-primary"
          >
            <option value="all">Tất cả môn học</option>
            {courses.map((c) => (
              <option key={c.id} value={c.id}>
                {c.course_code ? `${c.course_code} — ` : ''}
                {c.name}
              </option>
            ))}
          </select>
        </div>
      </div>

      {/* Mobile Sidebar Toggle Bar (< 1024px) */}
      <div className="lg:hidden flex items-center justify-between gap-2">
        <Button
          variant="outline"
          size="md"
          className="w-full justify-between"
          onClick={() => setIsMobileSidebarOpen((prev) => !prev)}
          aria-expanded={isMobileSidebarOpen}
          leftIcon={
            isMobileSidebarOpen ? (
              <PanelLeftClose className="w-4 h-4" />
            ) : (
              <PanelLeftOpen className="w-4 h-4" />
            )
          }
        >
          <span>
            {isMobileSidebarOpen
              ? 'Ẩn danh sách hội thoại'
              : `Phiên hội thoại (${conversations.length})`}
          </span>
        </Button>
      </div>

      {/* Main Studio Grid */}
      <div className="grid grid-cols-1 lg:grid-cols-12 gap-5 items-stretch">
        {/* Left Sidebar: Conversations (collapsible on <lg) */}
        <div
          className={`${
            isMobileSidebarOpen ? 'block' : 'hidden'
          } lg:block lg:col-span-3`}
        >
          <Card className="p-4 flex flex-col gap-3 rounded-3xl bg-surface border-border lg:h-[calc(100vh-225px)] lg:min-h-[500px] lg:max-h-[680px]">
            <div className="flex items-center justify-between gap-2 shrink-0">
              <span className="text-[11px] font-mono font-bold uppercase tracking-wider text-text-secondary whitespace-nowrap">
                Phiên hội thoại
              </span>
              <Button
                variant="outline"
                size="sm"
                isLoading={createConvMutation.isPending}
                leftIcon={<Plus className="w-3.5 h-3.5" />}
                onClick={handleCreateNewConversation}
                className="whitespace-nowrap shrink-0"
              >
                Tạo mới
              </Button>
            </div>

            {isLoadingConvs && (
              <div className="space-y-2">
                <Skeleton className="h-14 rounded-xl" />
                <Skeleton className="h-14 rounded-xl" />
              </div>
            )}

            {isConvsError && !isLoadingConvs && (
              <p className="text-xs text-error text-center py-2">
                Lỗi tải danh sách hội thoại.{' '}
                <button
                  type="button"
                  onClick={() => refetchConvs()}
                  className="underline font-bold cursor-pointer focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-primary rounded"
                >
                  Thử lại
                </button>
              </p>
            )}

            {!isLoadingConvs && !isConvsError && conversations.length > 0 && (
              <div className="flex-1 min-h-0 space-y-2 overflow-y-auto pr-1">
                {conversations.map((conv) => {
                  const isActive = conv.id === activeConvId;
                  return (
                    <div
                      key={conv.id}
                      className={`group p-2.5 sm:p-3 rounded-2xl border flex items-center justify-between gap-2 transition-all ${
                        isActive
                          ? 'bg-primary-container border-primary-border shadow-2xs'
                          : 'bg-surface-container-low hover:bg-primary-container/40 border-border'
                      }`}
                    >
                      <button
                        type="button"
                        onClick={() => {
                          navigate(`/chat/${conv.id}`);
                          setIsMobileSidebarOpen(false);
                        }}
                        className="flex items-start gap-2.5 min-w-0 flex-1 text-left cursor-pointer focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-primary rounded-xl p-0.5"
                      >
                        <MessageSquare
                          className={`w-4 h-4 shrink-0 mt-0.5 ${
                            isActive ? 'text-primary-text' : 'text-text-secondary'
                          }`}
                          strokeWidth={2.2}
                          aria-hidden="true"
                        />
                        <div className="min-w-0 flex-1">
                          <p
                            className={`text-xs font-bold truncate ${
                              isActive ? 'text-on-primary-container' : 'text-text-primary'
                            }`}
                          >
                            {conv.title || 'Hội thoại không tên'}
                          </p>
                          <p
                            className={`text-[11px] truncate mt-0.5 ${
                              isActive ? 'text-on-primary-container/80' : 'text-text-muted'
                            }`}
                          >
                            {conv.last_message_preview || 'Chưa có tin nhắn'}
                          </p>
                        </div>
                      </button>

                      <button
                        type="button"
                        onClick={(e) => handleDeleteConversation(conv.id, e)}
                        aria-label={`Xóa hội thoại ${conv.title || 'không tên'}`}
                        title="Xóa hội thoại"
                        className="relative opacity-100 lg:opacity-0 lg:group-hover:opacity-100 lg:group-focus-within:opacity-100 focus-visible:opacity-100 min-w-[36px] min-h-[36px] max-lg:min-w-[44px] max-lg:min-h-[44px] flex items-center justify-center text-text-muted hover:text-error focus-visible:text-error rounded-lg transition-opacity cursor-pointer focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-primary shrink-0"
                      >
                        <Trash2 className="w-3.5 h-3.5" aria-hidden="true" />
                      </button>
                    </div>
                  );
                })}
              </div>
            )}

            {!isLoadingConvs && conversations.length === 0 && (
              <div className="p-4 bg-surface-container-low rounded-2xl border border-dashed border-border text-center text-xs text-text-muted">
                Chưa có phiên hội thoại nào. Nhấn &ldquo;Tạo mới&rdquo; để bắt đầu.
              </div>
            )}
          </Card>
        </div>

        {/* Right Chat Canvas */}
        <Card className="lg:col-span-9 flex flex-col h-[calc(100vh-210px)] min-h-[480px] lg:h-[calc(100vh-225px)] lg:min-h-[500px] lg:max-h-[680px] p-0 overflow-hidden rounded-3xl bg-surface border-border">
          {/* Top Bar: Multi-document selector */}
          <div className="p-3.5 sm:p-4 bg-surface border-b border-border flex items-center justify-between gap-3 relative">
            <div className="flex items-center gap-2 flex-wrap min-w-0">
              <span className="text-xs font-bold text-text-primary flex items-center gap-1.5 shrink-0">
                <FileCheck2 className="w-4 h-4 text-primary-text" aria-hidden="true" />
                Tài liệu đối chiếu:
              </span>

              {selectedDocIds.length === 0 ? (
                <span className="text-xs text-text-muted italic">Tất cả tài liệu môn học</span>
              ) : (
                <div className="flex items-center gap-1 flex-wrap">
                  <Badge variant="lavender">{selectedDocIds.length} tài liệu đã chọn</Badge>
                </div>
              )}
            </div>

            <div className="relative" ref={docDropdownRef}>
              <Button
                variant="outline"
                size="sm"
                disabled={readyDocuments.length === 0}
                rightIcon={<ChevronDown className="w-3.5 h-3.5" />}
                onClick={() => setIsDocDropdownOpen(!isDocDropdownOpen)}
                aria-expanded={isDocDropdownOpen}
                className="max-sm:min-h-[44px]"
              >
                {readyDocuments.length > 0
                  ? `Chọn tài liệu (${readyDocuments.length})`
                  : 'Chưa có tài liệu'}
              </Button>

              {isDocDropdownOpen && (
                <div className="absolute right-0 top-full mt-1.5 w-72 max-w-[calc(100vw-2rem)] bg-surface-elevated rounded-2xl shadow-[var(--elevation-popover)] border border-border p-2 z-50 space-y-1 max-h-64 overflow-y-auto">
                  <div className="flex items-center justify-between px-2 py-1 text-[11px] font-bold text-text-secondary border-b border-border">
                    <span>Tài liệu sẵn sàng ({readyDocuments.length})</span>
                    {selectedDocIds.length > 0 && (
                      <button
                        type="button"
                        onClick={() => setSelectedDocIds([])}
                        className="text-primary-text hover:underline cursor-pointer focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-primary rounded px-1"
                      >
                        Bỏ chọn hết
                      </button>
                    )}
                  </div>

                  {readyDocuments.length > 0 ? (
                    readyDocuments.map((doc) => {
                      const isSelected = selectedDocIds.includes(doc.id);
                      return (
                        <button
                          key={doc.id}
                          type="button"
                          onClick={() => toggleSelectDoc(doc.id)}
                          className={`w-full min-h-[40px] max-lg:min-h-[44px] flex items-center justify-between p-2 rounded-lg text-xs text-left cursor-pointer transition-colors focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-primary ${
                            isSelected
                              ? 'bg-primary-container text-on-primary-container font-bold'
                              : 'hover:bg-surface-container-low text-text-primary'
                          }`}
                        >
                          <span className="truncate pr-2">{doc.title}</span>
                          {isSelected && (
                            <Check className="w-3.5 h-3.5 shrink-0 text-primary-text" aria-hidden="true" />
                          )}
                        </button>
                      );
                    })
                  ) : (
                    <p className="p-3 text-xs text-text-muted text-center">Chưa có tài liệu</p>
                  )}
                </div>
              )}
            </div>
          </div>

          {/* Messages scroll area */}
          <div
            ref={messagesContainerRef}
            className="flex-1 p-4 sm:p-6 overflow-y-auto space-y-4 bg-surface-container-low/60"
          >
            {isLoadingDetail && (
              <div className="space-y-4">
                <Skeleton className="h-16 w-3/4 rounded-2xl" />
                <Skeleton className="h-24 w-4/5 ml-auto rounded-2xl" />
              </div>
            )}

            {isDetailError && !isLoadingDetail && (
              <div className="p-8 text-center space-y-2">
                <p className="text-sm font-semibold text-error">
                  Không thể tải nội dung hội thoại.
                </p>
                <Button variant="outline" size="sm" onClick={() => refetchDetail()}>
                  Tải lại
                </Button>
              </div>
            )}

            {!isLoadingDetail && !isDetailError && messages.length === 0 && (
              <div className="h-full flex flex-col items-center justify-center text-center p-4 sm:p-6 space-y-4">
                <div className="w-20 h-20 sm:w-24 sm:h-24 rounded-2xl overflow-hidden border border-primary-border shadow-xs">
                  <img
                    src={EDUSENSE_3D_ASSETS.rag}
                    alt="Bắt đầu hỏi đáp với AI RAG"
                    className="w-full h-full object-cover"
                  />
                </div>
                <div>
                  <h3 className="text-base font-extrabold text-text-primary">
                    {selectedCourse
                      ? `Sẵn sàng giải đáp môn ${selectedCourse.name}`
                      : 'Sẵn sàng giải đáp từ giáo trình của bạn'}
                  </h3>
                  <p className="text-xs text-text-secondary mt-1 max-w-md mx-auto leading-relaxed">
                    {selectedCourse
                      ? `Nhập câu hỏi bên dưới hoặc chọn chủ đề gợi ý để AI đối chiếu trực tiếp với tài liệu học phần ${selectedCourse.name}.`
                      : 'Nhập câu hỏi bên dưới hoặc chọn nhanh một chủ đề gợi ý để AI đối chiếu trực tiếp với tài liệu học phần.'}
                  </p>
                </div>
                <div className="grid grid-cols-1 sm:grid-cols-2 gap-2.5 w-full max-w-2xl pt-1">
                  {suggestedPrompts.slice(0, 2).map((prompt) => (
                    <button
                      key={prompt}
                      type="button"
                      onClick={() => handleSend(prompt)}
                      className="min-h-[44px] text-left p-3 rounded-2xl bg-surface border border-border hover:border-primary shadow-2xs text-xs font-semibold text-text-primary hover:text-primary-text transition-all cursor-pointer focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-primary"
                    >
                      <Sparkles className="w-3.5 h-3.5 text-primary-text inline mr-1 shrink-0" aria-hidden="true" />
                      <span>{prompt}</span>
                    </button>
                  ))}
                </div>
              </div>
            )}

            {!isLoadingDetail &&
              messages.map((m) => {
                const isUser = m.role === 'user';
                const isDegradedMessage = Boolean(
                  m.degraded || m.model_name === 'edusense-degraded'
                );
                const citations = Array.isArray(m.citations) ? m.citations : [];
                const providerBadge = !isDegradedMessage
                  ? getProviderBadgeMeta(m.provider, m.model_name)
                  : null;

                return (
                  <div
                    key={m.id}
                    className={`flex items-start gap-2.5 sm:gap-3 ${
                      isUser ? 'justify-end' : 'justify-start'
                    }`}
                  >
                    {!isUser && (
                      <Bot
                        className={`w-6 h-6 shrink-0 mt-1 ${
                          isDegradedMessage ? 'text-warning' : 'text-primary-text'
                        }`}
                        strokeWidth={2.2}
                        aria-hidden="true"
                      />
                    )}

                    <div
                      className={`max-w-[92%] sm:max-w-3xl p-4 rounded-2xl text-sm leading-relaxed ${
                        isUser
                          ? 'bg-primary text-on-primary rounded-tr-xs shadow-xs'
                          : isDegradedMessage
                          ? 'bg-warning-container text-on-warning-container border border-warning-border rounded-tl-xs shadow-xs'
                          : 'bg-surface text-text-primary border border-border border-l-[3px] border-l-primary rounded-tl-xs shadow-xs'
                      }`}
                    >
                      {isDegradedMessage ? (
                        <div className="space-y-2">
                          <div className="flex items-center gap-1.5 text-xs font-bold">
                            <Info className="w-4 h-4 shrink-0" aria-hidden="true" />
                            <span>Thông báo trạng thái hệ thống</span>
                          </div>
                          <p className="text-sm leading-relaxed">{m.content}</p>
                        </div>
                      ) : (
                        <FormattedMessage content={m.content} isUser={isUser} />
                      )}

                      {/* Citations chips for assistant messages (both primary_rag & notebooklm_fallback) */}
                      {!isUser && !isDegradedMessage && (
                        <CitationChipsSection
                          messageId={m.id}
                          citations={citations}
                          activeCitationKey={activeCitationKey}
                          onToggleCitation={(citationKey) =>
                            setActiveCitationKey((prev) =>
                              prev === citationKey ? null : citationKey
                            )
                          }
                          onCloseCitation={() => setActiveCitationKey(null)}
                          effectiveCourseId={effectiveCourseId}
                        />
                      )}

                      {/* Provider indicator badge & latency telemetry */}
                      {!isUser && !isDegradedMessage && (providerBadge || m.latency_ms) && (
                        <div className="mt-2.5 pt-2 border-t border-border flex items-center justify-between gap-2 flex-wrap text-[11px]">
                          <div className="flex items-center gap-1.5 flex-wrap">
                            <ProviderIndicatorBadge
                              provider={m.provider}
                              modelName={m.model_name}
                            />
                            {m.model_name &&
                              m.provider &&
                              m.model_name !== 'edusense-degraded' && (
                                <span className="font-mono text-text-muted">{m.model_name}</span>
                              )}
                          </div>
                          {m.latency_ms ? (
                            <span className="font-mono text-text-muted tabular-nums">
                              {m.latency_ms}ms
                            </span>
                          ) : null}
                        </div>
                      )}
                    </div>

                    {isUser && (
                      <UserIcon
                        className="w-6 h-6 text-text-secondary shrink-0 mt-1"
                        strokeWidth={2.2}
                        aria-hidden="true"
                      />
                    )}
                  </div>
                );
              })}

            {/* Trạng thái đang suy nghĩ khi gửi câu hỏi */}
            {sendMessageMutation.isPending && (
              <div className="flex items-start gap-3 justify-start">
                <Bot
                  className="w-6 h-6 text-primary-text shrink-0 mt-1 animate-pulse motion-reduce:animate-none"
                  strokeWidth={2.2}
                  aria-hidden="true"
                />
                <div className="p-4 rounded-2xl bg-surface border border-border rounded-tl-xs shadow-2xs text-xs font-semibold text-primary-text flex items-center gap-2">
                  <span className="inline-block w-2 h-2 rounded-full bg-primary animate-ping motion-reduce:animate-none" />
                  <span>Đang suy nghĩ...</span>
                </div>
              </div>
            )}
          </div>

          {/* Calm Inline Graceful Degradation Callout Banner */}
          {degradationNotice && (
            <GracefulDegradationBanner
              notice={degradationNotice}
              onDismiss={() => setDegradationNotice(null)}
            />
          )}

          {/* Disclaimer nếu có */}
          {lastDisclaimer && !degradationNotice && (
            <div className="px-4 py-1.5 bg-surface-container-low border-t border-border flex items-center gap-1.5 text-[11px] text-text-secondary">
              <Info className="w-3.5 h-3.5 text-primary-text shrink-0" aria-hidden="true" />
              <span className="truncate">{lastDisclaimer}</span>
            </div>
          )}

          {/* Chat input form */}
          <form
            onSubmit={onSubmitForm}
            className="p-3.5 sm:p-4 bg-surface border-t border-border flex flex-col gap-2"
          >
            {selectedChapter && (
              <div className="flex items-center justify-start">
                <span
                  className="inline-flex items-center gap-1.5 px-2.5 py-1 rounded-lg bg-primary-container text-on-primary-container border border-primary-border text-xs font-bold max-w-full"
                  title={
                    selectedChapter.title
                      ? `Đang hỏi trọng tâm Chương ${selectedChapter.index || ''}: ${selectedChapter.title}`
                      : 'Đang hỏi theo chương'
                  }
                >
                  <Sparkles className="w-3.5 h-3.5 shrink-0" aria-hidden="true" />
                  <span className="truncate max-w-[280px] sm:max-w-[420px]">
                    {selectedChapter.index ? `Chương ${selectedChapter.index}` : selectedChapter.title || 'Chương đang chọn'}
                    {selectedCourse ? ` · ${selectedCourse.name}` : ''}
                  </span>
                  <button
                    type="button"
                    onClick={() => setSelectedChapter(null)}
                    aria-label="Bỏ lọc theo chương"
                    className="p-0.5 rounded-md hover:bg-surface/40 transition-colors cursor-pointer shrink-0"
                  >
                    <X className="w-3.5 h-3.5" aria-hidden="true" />
                  </button>
                </span>
              </div>
            )}
            <div className="flex items-center gap-2.5">
              <input
                type="text"
                value={input}
                onChange={(e) => setInput(e.target.value)}
                disabled={sendMessageMutation.isPending}
                aria-label="Nhập câu hỏi cho trợ lý AI"
                placeholder="Hỏi bất kỳ điều gì về môn học hoặc tài liệu đã chọn..."
                className="flex-1 min-h-[44px] px-4 py-2.5 rounded-xl bg-surface-container-low focus:bg-surface border border-outline text-sm text-text-primary placeholder:text-text-muted focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-primary disabled:opacity-50"
              />
              <Button
                type="submit"
                variant="primary"
                size="md"
                isLoading={sendMessageMutation.isPending}
                rightIcon={<Send className="w-4 h-4" />}
              >
                Gửi
              </Button>
            </div>
          </form>
        </Card>
      </div>
    </div>
  );
};
