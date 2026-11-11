import React, { useState, useEffect, useRef, useMemo } from 'react';
import { useParams, useNavigate } from 'react-router-dom';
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
import type { MessageData } from '../../types';
import { resolveConversationType } from '../../types/chat';
import { buildSuggestedPrompts } from './suggestedPromptsUtils';

export const ChatPage: React.FC = () => {
  const { conversationId: urlConvId } = useParams<{ conversationId?: string }>();
  const navigate = useNavigate();
  const addToast = useUIStore((state) => state.addToast);

  // Môn học được chọn
  const [selectedCourseId, setSelectedCourseId] = useState<string>('all');
  // Tài liệu được chọn đối chiếu RAG
  const [selectedDocIds, setSelectedDocIds] = useState<string[]>([]);
  const [isDocDropdownOpen, setIsDocDropdownOpen] = useState(false);

  // Input chat
  const [input, setInput] = useState('');
  const [lastDisclaimer, setLastDisclaimer] = useState<string | null>(null);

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

  // Active conversation ID: lấy từ URL param, nếu không có lấy hội thoại đầu tiên
  const activeConvId = urlConvId || (conversations.length > 0 ? conversations[0].id : null);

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

  // Tự động đồng bộ môn học khi mở phiên hội thoại đã gắn liền với môn học cụ thể
  useEffect(() => {
    if (convDetailData?.course_id && selectedCourseId === 'all') {
      setSelectedCourseId(convDetailData.course_id);
    }
  }, [convDetailData?.course_id]);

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

  // Cuộn khung tin nhắn xuống cuối khi có tin nhắn mới (không làm trôi thanh điều hướng trang)
  useEffect(() => {
    if (messagesContainerRef.current) {
      messagesContainerRef.current.scrollTop = messagesContainerRef.current.scrollHeight;
    }
  }, [messages, sendMessageMutation.isPending]);

  // Click outside to close doc dropdown
  useEffect(() => {
    const handleClickOutside = (e: MouseEvent) => {
      if (docDropdownRef.current && !docDropdownRef.current.contains(e.target as Node)) {
        setIsDocDropdownOpen(false);
      }
    };
    document.addEventListener('mousedown', handleClickOutside);
    return () => document.removeEventListener('mousedown', handleClickOutside);
  }, []);

  // Xử lý tạo cuộc hội thoại mới
  const handleCreateNewConversation = async () => {
    try {
      const hasCourse = selectedCourseId !== 'all' && Boolean(selectedCourseId);
      const newConv = await createConvMutation.mutateAsync({
        title: 'Hội thoại học tập mới',
        course_id: hasCourse ? selectedCourseId : null,
        conversation_type: resolveConversationType(selectedCourseId),
      });
      addToast({
        title: 'Đã tạo phiên hội thoại mới',
        description: 'Bắt đầu đặt câu hỏi cho trợ lý AI.',
        variant: 'success',
      });
      navigate(`/chat/${newConv.id}`);
    } catch (err) {
      addToast({
        title: 'Lỗi tạo hội thoại',
        description: err instanceof Error ? err.message : 'Không thể tạo hội thoại.',
        variant: 'error',
      });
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

    try {
      const res = await sendMessageMutation.mutateAsync({
        conversationId: targetConvId,
        payload: {
          content: text,
          document_ids: selectedDocIds.length > 0 ? selectedDocIds : undefined,
        },
      });

      if (res?.disclaimer) {
        setLastDisclaimer(res.disclaimer);
      }
    } catch (err) {
      addToast({
        title: 'Lỗi gửi tin nhắn',
        description: err instanceof Error ? err.message : 'Không thể gửi câu hỏi đến AI.',
        variant: 'error',
      });
    }
  };

  const onSubmitForm = (e: React.FormEvent) => {
    e.preventDefault();
    handleSend(input);
  };

  return (
    <div className="space-y-6">
      {/* Bento Header */}
      <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-4 bg-white p-6 rounded-3xl border border-[#E5E7EB] shadow-2xs">
        <div className="flex items-center gap-4">
          <img
            src={EDUSENSE_3D_ASSETS.rag}
            alt="Trợ lý AI RAG"
            className="hidden sm:block w-16 h-16 rounded-2xl object-cover border border-[#7C3AED]/20 shadow-2xs shrink-0"
          />
          <div>
            <div className="flex items-center gap-2 mb-1 flex-wrap">
              <Badge variant="lavender">Trợ lý Hỏi đáp Giáo trình RAG</Badge>
              <span className="text-xs font-mono text-[#64748B]">Mô hình: gemini-2.0-flash</span>
            </div>
            <h1 className="text-xl sm:text-2xl font-extrabold text-[#334155] tracking-tight">
              Hỏi đáp Giáo trình Thông minh
            </h1>
            <p className="text-xs text-[#64748B] mt-1">
              Đặt câu hỏi trực tiếp trên tài liệu học phần. Trợ lý AI sẽ tổng hợp và giải đáp chuẩn xác.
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
            }}
            className="px-3.5 py-2 rounded-xl bg-[#F8FAFC] border border-[#E5E7EB] text-xs font-bold text-[#334155] focus:outline-none focus:ring-2 focus:ring-[#7C3AED]"
          >
            <option value="all">Tất cả môn học</option>
            {courses.map((c) => (
              <option key={c.id} value={c.id}>
                {c.course_code ? `${c.course_code} — ` : ''}{c.name}
              </option>
            ))}
          </select>
        </div>
      </div>

      {/* Main Studio Grid */}
      <div className="grid grid-cols-1 lg:grid-cols-12 gap-6">
        {/* Left Sidebar: Conversations & Suggested Prompts */}
        <div className="lg:col-span-4 space-y-4">
          <Card className="p-5 space-y-3 rounded-3xl">
            <div className="flex items-center justify-between">
              <span className="text-xs font-mono font-bold uppercase tracking-wider text-[#64748B]">
                Các phiên hội thoại
              </span>
              <Button
                variant="outline"
                size="sm"
                isLoading={createConvMutation.isPending}
                leftIcon={<Plus className="w-3.5 h-3.5" />}
                onClick={handleCreateNewConversation}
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
              <p className="text-xs text-rose-600 text-center py-2">
                Lỗi tải danh sách hội thoại.{' '}
                <button
                  type="button"
                  onClick={() => refetchConvs()}
                  className="underline font-bold"
                >
                  Thử lại
                </button>
              </p>
            )}

            {!isLoadingConvs && !isConvsError && conversations.length > 0 && (
              <div className="space-y-2 max-h-[280px] overflow-y-auto pr-1">
                {conversations.map((conv) => {
                  const isActive = conv.id === activeConvId;
                  return (
                    <div
                      key={conv.id}
                      onClick={() => navigate(`/chat/${conv.id}`)}
                      className={`group p-3 rounded-2xl border flex items-start justify-between gap-2.5 transition-all cursor-pointer ${
                        isActive
                          ? 'bg-[#EDE9FE]/70 border-[#C4B5FD] shadow-2xs'
                          : 'bg-[#F8FAFC] hover:bg-[#EDE9FE]/30 border-[#E5E7EB]'
                      }`}
                    >
                      <div className="flex items-start gap-2.5 min-w-0 flex-1">
                        <MessageSquare
                          className={`w-4 h-4 shrink-0 mt-0.5 ${
                            isActive ? 'text-[#7C3AED]' : 'text-[#64748B]'
                          }`}
                          strokeWidth={2.2}
                        />
                        <div className="min-w-0">
                          <p
                            className={`text-xs font-bold truncate ${
                              isActive ? 'text-[#6D28D9]' : 'text-[#334155]'
                            }`}
                          >
                            {conv.title || 'Hội thoại không tên'}
                          </p>
                          <p className="text-[11px] text-[#94A3B8] truncate mt-0.5">
                            {conv.last_message_preview || 'Chưa có tin nhắn'}
                          </p>
                        </div>
                      </div>

                      <button
                        type="button"
                        onClick={(e) => handleDeleteConversation(conv.id, e)}
                        className="opacity-0 group-hover:opacity-100 p-1 text-[#94A3B8] hover:text-rose-600 rounded-md transition-opacity cursor-pointer"
                        title="Xóa hội thoại"
                      >
                        <Trash2 className="w-3.5 h-3.5" />
                      </button>
                    </div>
                  );
                })}
              </div>
            )}

            {!isLoadingConvs && conversations.length === 0 && (
              <div className="p-4 bg-[#F8FAFC] rounded-2xl border border-dashed border-[#E5E7EB] text-center text-xs text-[#94A3B8]">
                Chưa có phiên hội thoại nào. Nhấn &ldquo;Tạo mới&rdquo; để bắt đầu.
              </div>
            )}
          </Card>

          {/* Câu hỏi gợi ý */}
          <Card className="p-5 space-y-3 rounded-3xl">
            <span className="text-xs font-mono font-bold uppercase tracking-wider text-[#64748B] block truncate">
              {selectedCourse ? `Gợi ý: ${selectedCourse.name}` : 'Câu hỏi gợi ý từ giáo trình'}
            </span>
            <div className="space-y-2">
              {suggestedPrompts.map((prompt) => (
                <button
                  key={prompt}
                  type="button"
                  disabled={sendMessageMutation.isPending}
                  onClick={() => handleSend(prompt)}
                  className="w-full text-left p-3 rounded-2xl bg-[#F8FAFC] hover:bg-[#EDE9FE]/50 border border-[#E5E7EB] hover:border-[#7C3AED]/40 text-xs font-semibold text-[#334155] hover:text-[#6D28D9] transition-all cursor-pointer disabled:opacity-50"
                >
                  <Sparkles className="w-3.5 h-3.5 text-[#7C3AED] inline mr-1.5 shrink-0" />
                  <span>{prompt}</span>
                </button>
              ))}
            </div>
          </Card>
        </div>

        {/* Right Chat Canvas */}
        <Card className="lg:col-span-8 flex flex-col h-[620px] p-0 overflow-hidden rounded-3xl">
          {/* Top Bar: Multi-document selector */}
          <div className="p-4 bg-white border-b border-[#E5E7EB] flex items-center justify-between gap-3 relative">
            <div className="flex items-center gap-2 flex-wrap min-w-0">
              <span className="text-xs font-bold text-[#334155] flex items-center gap-1.5 shrink-0">
                <FileCheck2 className="w-4 h-4 text-[#7C3AED]" />
                Tài liệu đối chiếu:
              </span>

              {selectedDocIds.length === 0 ? (
                <span className="text-xs text-[#94A3B8] italic">Tất cả tài liệu môn học</span>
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
              >
                {readyDocuments.length > 0
                  ? `Chọn tài liệu (${readyDocuments.length})`
                  : 'Chưa có tài liệu'}
              </Button>

              {isDocDropdownOpen && (
                <div className="absolute right-0 top-full mt-1.5 w-72 bg-white rounded-2xl shadow-lg border border-[#E5E7EB] p-2 z-30 space-y-1 max-h-64 overflow-y-auto">
                  <div className="flex items-center justify-between px-2 py-1 text-[11px] font-bold text-[#64748B] border-b border-[#E5E7EB]">
                    <span>Tài liệu sẵn sàng ({readyDocuments.length})</span>
                    {selectedDocIds.length > 0 && (
                      <button
                        type="button"
                        onClick={() => setSelectedDocIds([])}
                        className="text-[#7C3AED] hover:underline cursor-pointer"
                      >
                        Bỏ chọn hết
                      </button>
                    )}
                  </div>

                  {readyDocuments.length > 0 ? (
                    readyDocuments.map((doc) => {
                      const isSelected = selectedDocIds.includes(doc.id);
                      return (
                        <div
                          key={doc.id}
                          onClick={() => toggleSelectDoc(doc.id)}
                          className={`flex items-center justify-between p-2 rounded-lg text-xs cursor-pointer transition-colors ${
                            isSelected
                              ? 'bg-[#EDE9FE] text-[#6D28D9] font-bold'
                              : 'hover:bg-[#F8FAFC] text-[#334155]'
                          }`}
                        >
                          <span className="truncate pr-2">{doc.title}</span>
                          {isSelected && <Check className="w-3.5 h-3.5 shrink-0 text-[#7C3AED]" />}
                        </div>
                      );
                    })
                  ) : (
                    <p className="p-3 text-xs text-[#94A3B8] text-center">
                      Chưa có tài liệu
                    </p>
                  )}
                </div>
              )}
            </div>
          </div>

          {/* Messages scroll area */}
          <div
            ref={messagesContainerRef}
            className="flex-1 p-6 overflow-y-auto space-y-4 bg-[#F8FAFC]/40"
          >
            {isLoadingDetail && (
              <div className="space-y-4">
                <Skeleton className="h-16 w-3/4 rounded-2xl" />
                <Skeleton className="h-24 w-4/5 ml-auto rounded-2xl" />
              </div>
            )}

            {isDetailError && !isLoadingDetail && (
              <div className="p-8 text-center space-y-2">
                <p className="text-sm font-semibold text-rose-600">
                  Không thể tải nội dung hội thoại.
                </p>
                <Button variant="outline" size="sm" onClick={() => refetchDetail()}>
                  Tải lại
                </Button>
              </div>
            )}

            {!isLoadingDetail && !isDetailError && messages.length === 0 && (
              <div className="h-full flex flex-col items-center justify-center text-center p-6 space-y-4">
                <div className="w-24 h-24 rounded-2xl overflow-hidden border border-[#7C3AED]/20 shadow-xs">
                  <img
                    src={EDUSENSE_3D_ASSETS.rag}
                    alt="Bắt đầu hỏi đáp với AI RAG"
                    className="w-full h-full object-cover"
                  />
                </div>
                <div>
                  <h3 className="text-base font-extrabold text-[#334155]">
                    {selectedCourse
                      ? `Sẵn sàng giải đáp môn ${selectedCourse.name}`
                      : 'Sẵn sàng giải đáp từ giáo trình của bạn'}
                  </h3>
                  <p className="text-xs text-[#64748B] mt-1 max-w-md mx-auto leading-relaxed">
                    {selectedCourse
                      ? `Nhập câu hỏi bên dưới hoặc chọn chủ đề gợi ý để AI đối chiếu trực tiếp với tài liệu học phần ${selectedCourse.name}.`
                      : 'Nhập câu hỏi bên dưới hoặc chọn nhanh một chủ đề gợi ý để AI đối chiếu trực tiếp với tài liệu học phần.'}
                  </p>
                </div>
                <div className="grid grid-cols-1 sm:grid-cols-2 gap-2.5 w-full max-w-lg pt-1">
                  {suggestedPrompts.slice(0, 2).map((prompt) => (
                    <button
                      key={prompt}
                      type="button"
                      onClick={() => handleSend(prompt)}
                      className="text-left p-3 rounded-2xl bg-white border border-[#E5E7EB] hover:border-[#7C3AED] shadow-2xs text-xs font-semibold text-[#334155] hover:text-[#6D28D9] transition-all cursor-pointer"
                    >
                      <Sparkles className="w-3.5 h-3.5 text-[#7C3AED] inline mr-1 shrink-0" />
                      <span>{prompt}</span>
                    </button>
                  ))}
                </div>
              </div>
            )}

            {!isLoadingDetail &&
              messages.map((m) => (
                <div
                  key={m.id}
                  className={`flex items-start gap-3 ${
                    m.role === 'user' ? 'justify-end' : 'justify-start'
                  }`}
                >
                  {m.role === 'assistant' && (
                    <Bot className="w-6 h-6 text-[#6D28D9] shrink-0 mt-1" strokeWidth={2.2} />
                  )}

                  <div
                    className={`max-w-xl p-4 rounded-2xl text-sm leading-relaxed ${
                      m.role === 'user'
                        ? 'bg-[#7C3AED] text-white rounded-tr-xs shadow-xs'
                        : 'bg-white text-slate-900 border border-slate-200/90 rounded-tl-xs shadow-xs'
                    }`}
                  >
                    <FormattedMessage content={m.content} isUser={m.role === 'user'} />

                    {/* Hiển thị model_name và thông tin phản hồi (KHÔNG citations) */}
                    {m.role === 'assistant' && (
                      <div className="mt-2.5 pt-2 border-t border-slate-200 flex items-center justify-between text-[11px] font-mono text-slate-500 font-semibold">
                        <span>{m.model_name || 'gemini-2.0-flash'}</span>
                        {m.latency_ms ? <span>{m.latency_ms}ms</span> : null}
                      </div>
                    )}
                  </div>

                  {m.role === 'user' && (
                    <UserIcon className="w-6 h-6 text-[#334155] shrink-0 mt-1" strokeWidth={2.2} />
                  )}
                </div>
              ))}

            {/* Trạng thái đang suy nghĩ khi gửi câu hỏi */}
            {sendMessageMutation.isPending && (
              <div className="flex items-start gap-3 justify-start">
                <Bot className="w-6 h-6 text-[#6D28D9] shrink-0 mt-1 animate-pulse" strokeWidth={2.2} />
                <div className="p-4 rounded-2xl bg-white border border-[#E5E7EB] rounded-tl-xs shadow-2xs text-xs font-semibold text-[#7C3AED] flex items-center gap-2">
                  <span className="inline-block w-2 h-2 rounded-full bg-[#7C3AED] animate-ping" />
                  <span>Đang suy nghĩ...</span>
                </div>
              </div>
            )}
          </div>

          {/* Disclaimer nếu có */}
          {lastDisclaimer && (
            <div className="px-4 py-1.5 bg-[#F8FAFC] border-t border-[#E5E7EB] flex items-center gap-1.5 text-[11px] text-[#64748B]">
              <Info className="w-3.5 h-3.5 text-[#7C3AED] shrink-0" />
              <span className="truncate">{lastDisclaimer}</span>
            </div>
          )}

          {/* Chat input form */}
          <form
            onSubmit={onSubmitForm}
            className="p-4 bg-white border-t border-[#E5E7EB] flex items-center gap-2.5"
          >
            <input
              type="text"
              value={input}
              onChange={(e) => setInput(e.target.value)}
              disabled={sendMessageMutation.isPending}
              placeholder="Hỏi bất kỳ điều gì về môn học hoặc tài liệu đã chọn..."
              className="flex-1 px-4 py-2.5 rounded-xl bg-[#F8FAFC] focus:bg-white border border-[#E5E7EB] text-sm text-[#334155] focus:outline-none focus:ring-2 focus:ring-[#7C3AED] disabled:opacity-50"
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
          </form>
        </Card>
      </div>
    </div>
  );
};
