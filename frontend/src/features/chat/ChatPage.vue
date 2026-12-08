<script setup lang="ts">
import { computed, nextTick, onMounted, onUnmounted, ref, watch } from 'vue';
import { useRoute, useRouter } from 'vue-router';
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
  AlertTriangle,
  ShieldCheck,
  ShieldAlert,
  PanelLeftOpen,
  PanelLeftClose,
  X,
} from 'lucide-vue-next';
import Card from '../../components/ui/Card.vue';
import Button from '../../components/ui/Button.vue';
import Badge from '../../components/ui/Badge.vue';
import Skeleton from '../../components/ui/Skeleton.vue';
import { EDUSENSE_3D_ASSETS } from '../../components/ui/edusenseAssets';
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
} from './composables';
import FormattedMessage from './FormattedMessage.vue';
import CitationChipsSection from './CitationChipsSection.vue';
import GracefulDegradationBanner from './GracefulDegradationBanner.vue';
import ProviderIndicatorBadge from './ProviderIndicatorBadge.vue';
import {
  buildChatScopePath,
  getConfidenceBadgeMeta,
  getProviderBadgeMeta,
  getRagGateBannerMeta,
  type DegradationNoticeState,
} from './chatPresentationUtils';
import { ApiError, type MessageData } from '../../types';
import { resolveConversationType } from '../../types/chat';
import { buildSuggestedPrompts } from './suggestedPromptsUtils';

const route = useRoute();
const router = useRouter();
const uiStore = useUIStore();

const urlConvId = computed(() =>
  typeof route.params.conversationId === 'string' ? route.params.conversationId : undefined,
);
const urlCourseId = computed(() => {
  const c1 = route.query.course_id;
  const c2 = route.query.courseId;
  if (typeof c1 === 'string' && c1) return c1;
  if (typeof c2 === 'string' && c2) return c2;
  return null;
});
const urlChapterId = computed(() =>
  typeof route.query.chapter_id === 'string' ? route.query.chapter_id : null,
);
const urlChapterIndex = computed(() =>
  typeof route.query.chapter_index === 'string' ? route.query.chapter_index : null,
);
const urlChapterTitle = computed(() =>
  typeof route.query.chapter_title === 'string' ? route.query.chapter_title : null,
);

const selectedCourseId = ref<string>(urlCourseId.value || 'all');
const selectedChapter = ref<{
  id: string;
  index?: string | null;
  title?: string | null;
} | null>(
  urlChapterId.value
    ? { id: urlChapterId.value, index: urlChapterIndex.value, title: urlChapterTitle.value }
    : null,
);

watch(urlCourseId, (val) => {
  if (val) {
    selectedCourseId.value = val;
    selectedDocIds.value = [];
  }
});

watch([urlChapterId, urlChapterIndex, urlChapterTitle], ([chId, chIdx, chTitle]) => {
  if (chId) {
    selectedChapter.value = { id: chId, index: chIdx, title: chTitle };
  }
});

const selectedDocIds = ref<string[]>([]);
const isDocDropdownOpen = ref(false);
const isMobileSidebarOpen = ref(false);

const input = ref('');
const pendingUserMessage = ref<string | null>(null);
const lastDisclaimer = ref<string | null>(null);
const degradationNotice = ref<DegradationNoticeState | null>(null);
const activeCitationKey = ref<string | null>(null);

const messagesContainerRef = ref<HTMLElement | null>(null);
const docDropdownRef = ref<HTMLElement | null>(null);

const { data: coursesData } = useCourses();
const courses = computed(() => coursesData.value?.items || []);

const convParams = computed(() => ({
  course_id: selectedCourseId.value !== 'all' ? selectedCourseId.value : undefined,
}));

const {
  data: convListData,
  isLoading: isLoadingConvs,
  isError: isConvsError,
  refetch: refetchConvs,
} = useConversations(convParams);
const conversations = computed(() => convListData.value?.items || []);

const activeConvId = computed(() => urlConvId.value || null);

const {
  data: convDetailData,
  isLoading: isLoadingDetail,
  isError: isDetailError,
  refetch: refetchDetail,
} = useConversationDetail(activeConvId);

const readyDocsCourseId = computed(() =>
  selectedCourseId.value !== 'all' ? selectedCourseId.value : undefined,
);
const { data: readyDocsData } = useReadyDocuments(readyDocsCourseId);
const readyDocuments = computed(() => {
  const embedded = (readyDocsData.value?.items || []).filter((d) => d.status === 'embedded');
  let filtered = embedded;
  if (selectedCourseId.value === 'all') {
    const activeCourseIds = new Set(courses.value.map((c) => c.id));
    if (activeCourseIds.size > 0) {
      filtered = embedded.filter((d) => Boolean(d.course_id) && activeCourseIds.has(d.course_id as string));
    }
  }
  return [...filtered].sort((a, b) =>
    (a.original_file_name || a.title || '').localeCompare(
      b.original_file_name || b.title || '',
      undefined,
      { numeric: true, sensitivity: 'base' },
    ),
  );
});

const stripPreviewMarkdown = (text?: string | null): string => {
  if (!text) return 'Chưa có tin nhắn';
  return text
    .replace(/```[\s\S]*?```/g, ' ')
    .replace(/`([^`]+)`/g, '$1')
    .replace(/\*\*([^*]+)\*\*/g, '$1')
    .replace(/__([^_]+)__/g, '$1')
    .replace(/[*#_~>]+/g, ' ')
    .replace(/\s+/g, ' ')
    .trim() || 'Chưa có tin nhắn';
};

const detailCourseId = computed(() => convDetailData.value?.conversation?.course_id ?? null);

watch(
  () => convDetailData.value?.conversation,
  (conv) => {
    if (!conv || conv.id !== activeConvId.value) return;
    const nextCourseId = conv.course_id || 'all';
    if (selectedCourseId.value !== nextCourseId) {
      selectedCourseId.value = nextCourseId;
      selectedDocIds.value = [];
      selectedChapter.value = null;
    }
  },
  { immediate: true },
);

watch([urlConvId, urlCourseId], ([convId, cId]) => {
  if (!convId && !cId) {
    selectedCourseId.value = 'all';
    selectedDocIds.value = [];
    selectedChapter.value = null;
  }
});

watch(activeConvId, () => {
  degradationNotice.value = null;
  activeCitationKey.value = null;
  if (!sendMessageMutation.isPending.value && !createConvMutation.isPending.value) {
    pendingUserMessage.value = null;
  }
});

const effectiveCourseId = computed(
  () => detailCourseId.value || (selectedCourseId.value !== 'all' ? selectedCourseId.value : null),
);

const selectedCourse = computed(() => {
  if (selectedCourseId.value === 'all') return null;
  return courses.value.find((c) => c.id === selectedCourseId.value) || null;
});

const selectedCourseSummaryId = computed(() => selectedCourse.value?.id);
const { data: courseSummary } = useCourseSummary(selectedCourseSummaryId);

const suggestedPrompts = computed(() =>
  buildSuggestedPrompts({
    selectedCourse: selectedCourse.value,
    summary: courseSummary.value,
    documents: readyDocuments.value,
    courses: courses.value,
  }),
);

const createConvMutation = useCreateConversation();
const deleteConvMutation = useDeleteConversation();
const sendMessageMutation = useSendMessage();
const isSending = computed(
  () => createConvMutation.isPending.value || sendMessageMutation.isPending.value,
);

const localizeDisclaimer = (raw?: string | null): string | null => {
  if (!raw) return null;
  if (/ai-generated response grounded in study documents/i.test(raw)) {
    return 'Câu trả lời do AI tổng hợp dựa trên tài liệu học tập của bạn.';
  }
  return raw;
};

const messages = computed<MessageData[]>(() => convDetailData.value?.messages || []);

const latestAssistantProvider = computed(() => {
  const list = messages.value;
  for (let i = list.length - 1; i >= 0; i -= 1) {
    const msg = list[i];
    if (msg.role === 'assistant' && msg.model_name !== 'edusense-degraded' && !msg.degraded) {
      if (msg.provider || msg.model_name) {
        return { provider: msg.provider ?? null, modelName: msg.model_name ?? null };
      }
    }
  }
  return null;
});

const headerProviderBadge = computed(() => {
  if (!latestAssistantProvider.value) return null;
  return getProviderBadgeMeta(
    latestAssistantProvider.value.provider,
    latestAssistantProvider.value.modelName,
  );
});

const scrollToBottom = async () => {
  await nextTick();
  if (messagesContainerRef.value) {
    messagesContainerRef.value.scrollTop = messagesContainerRef.value.scrollHeight;
  }
};

watch([messages, isSending, pendingUserMessage, degradationNotice], () => {
  void scrollToBottom();
});

const handleClickOutside = (e: MouseEvent) => {
  if (docDropdownRef.value && !docDropdownRef.value.contains(e.target as Node)) {
    isDocDropdownOpen.value = false;
  }
};

const handleKeyDown = (e: KeyboardEvent) => {
  if (e.key === 'Escape') {
    isDocDropdownOpen.value = false;
    activeCitationKey.value = null;
  }
};

onMounted(() => {
  document.addEventListener('mousedown', handleClickOutside);
  document.addEventListener('keydown', handleKeyDown);
});

onUnmounted(() => {
  document.removeEventListener('mousedown', handleClickOutside);
  document.removeEventListener('keydown', handleKeyDown);
});

const handleCreateNewConversation = () => {
  isMobileSidebarOpen.value = false;
  degradationNotice.value = null;
  activeCitationKey.value = null;
  if (urlConvId.value) {
    void router.push(buildChatScopePath(selectedCourseId.value));
  }
};

const handleCourseScopeChange = () => {
  selectedDocIds.value = [];
  selectedChapter.value = null;
  degradationNotice.value = null;
  activeCitationKey.value = null;
  lastDisclaimer.value = null;

  // Switching scope exits the active conversation so the next message starts a session with the new course_id/type.
  const targetPath = buildChatScopePath(selectedCourseId.value);
  if (activeConvId.value || route.fullPath !== targetPath) {
    void router.push(targetPath);
  }
};

const handleDeleteConversation = async (convId: string) => {
  try {
    await deleteConvMutation.mutateAsync(convId);
    uiStore.addToast({
      title: 'Đã xóa cuộc trò chuyện',
      description: 'Phiên hội thoại đã được xóa khỏi danh sách.',
      variant: 'success',
    });
    if (activeConvId.value === convId) {
      void router.push('/chat');
    }
  } catch (err) {
    uiStore.addToast({
      title: 'Lỗi xóa hội thoại',
      description: err instanceof Error ? err.message : 'Không thể xóa hội thoại.',
      variant: 'error',
    });
  }
};

const toggleSelectDoc = (docId: string) => {
  selectedDocIds.value = selectedDocIds.value.includes(docId)
    ? selectedDocIds.value.filter((id) => id !== docId)
    : [...selectedDocIds.value, docId];
};

const handleSend = async (questionText: string) => {
  const text = questionText.trim();
  if (!text || isSending.value) return;

  pendingUserMessage.value = text;
  input.value = '';
  degradationNotice.value = null;
  activeCitationKey.value = null;

  let targetConvId = activeConvId.value;

  try {
    if (!targetConvId) {
      try {
        const hasCourse = selectedCourseId.value !== 'all' && Boolean(selectedCourseId.value);
        const newConv = await createConvMutation.mutateAsync({
          title: text.slice(0, 40),
          course_id: hasCourse ? selectedCourseId.value : null,
          conversation_type: resolveConversationType(selectedCourseId.value),
        });
        targetConvId = newConv.id;
        void router.push(`/chat/${newConv.id}`);
      } catch (err) {
        uiStore.addToast({
          title: 'Lỗi tạo hội thoại',
          description: err instanceof Error ? err.message : 'Không thể khởi tạo phiên trò chuyện.',
          variant: 'error',
        });
        return;
      }
    }

    const res = await sendMessageMutation.mutateAsync({
      conversationId: targetConvId,
      payload: {
        content: text,
        document_ids: selectedDocIds.value.length > 0 ? selectedDocIds.value : undefined,
        chapter_id: selectedChapter.value?.id || undefined,
      },
    });

    if (res?.degraded) {
      degradationNotice.value = {
        reason: res.reason ?? null,
        message:
          res.degraded_message ||
          res.message?.content ||
          res.disclaimer ||
          'Trợ lý AI hiện tạm thời gián đoạn. Bạn vui lòng thử lại sau ít phút nhé.',
        courseId: effectiveCourseId.value,
      };
      lastDisclaimer.value = null;
    } else {
      degradationNotice.value = null;
      if (res?.disclaimer) {
        lastDisclaimer.value = localizeDisclaimer(res.disclaimer);
      }
    }
  } catch (err) {
    if (err instanceof ApiError && [429, 502, 503, 504].includes(err.status)) {
      degradationNotice.value = {
        reason: err.status === 429 ? 'quota_or_service_error' : null,
        message:
          err.message ||
          'Trợ lý AI hiện đang quá tải hoặc tạm thời gián đoạn. Bạn vui lòng thử lại sau ít phút nhé.',
        courseId: effectiveCourseId.value,
      };
    } else {
      uiStore.addToast({
        title: 'Lỗi gửi tin nhắn',
        description: err instanceof Error ? err.message : 'Không thể gửi câu hỏi đến AI.',
        variant: 'error',
      });
    }
  } finally {
    pendingUserMessage.value = null;
  }
};

const handleInputKeydown = (e: KeyboardEvent) => {
  if (e.key === 'Enter' && !e.shiftKey) {
    e.preventDefault();
    void handleSend(input.value);
  }
};

const toggleCitation = (citationKey: string) => {
  activeCitationKey.value = activeCitationKey.value === citationKey ? null : citationKey;
};

const isDegradedMessage = (m: MessageData): boolean =>
  Boolean(m.degraded || m.model_name === 'edusense-degraded');

const getMessageConfidenceBadge = (m: MessageData) =>
  m.role === 'user'
    ? null
    : getConfidenceBadgeMeta(m.confidence_level, m.confidence_score, m.gate_decision);

const getMessageGateBanner = (m: MessageData) =>
  m.role === 'user' ? null : getRagGateBannerMeta(m.gate_decision, isDegradedMessage(m));
</script>

<template>
  <div class="space-y-4 lg:space-y-6">
    <!-- Bento Header -->
    <div class="flex flex-col sm:flex-row sm:items-center justify-between gap-4 bg-surface p-5 sm:p-6 rounded-3xl border border-border shadow-[var(--elevation-card)]">
      <div class="flex items-center gap-4">
        <img
          :src="EDUSENSE_3D_ASSETS.rag"
          alt="Trợ lý AI RAG"
          class="hidden sm:block w-16 h-16 rounded-2xl object-cover border border-primary-border shadow-2xs shrink-0"
        />
        <div>
          <div class="flex items-center gap-2 mb-1 flex-wrap">
            <Badge variant="lavender">Trợ lý Hỏi đáp Giáo trình RAG</Badge>
            <span
              v-if="headerProviderBadge"
              :class="`inline-flex items-center gap-1 px-2.5 py-0.5 rounded-full text-[11px] font-bold tracking-tight ${headerProviderBadge.className}`"
            >
              {{ headerProviderBadge.label }}
            </span>
            <span v-else class="text-xs font-medium text-text-muted">
              {{ selectedCourse ? 'Ngữ cảnh học phần' : 'Hỏi đáp đa môn' }}
            </span>
          </div>
          <h1 class="text-xl sm:text-2xl font-extrabold text-text-primary tracking-tight">
            Hỏi đáp Giáo trình Thông minh
          </h1>
          <p class="text-xs text-text-secondary mt-1">
            Đặt câu hỏi trực tiếp trên tài liệu học phần. Trợ lý AI sẽ tổng hợp và kèm nguồn trích dẫn đối chiếu.
          </p>
        </div>
      </div>

      <div class="flex items-center gap-2">
        <select
          v-model="selectedCourseId"
          :disabled="isSending"
          aria-label="Chọn phạm vi môn học"
          class="w-full sm:w-auto min-h-[44px] sm:min-h-[38px] px-3.5 py-2 rounded-xl bg-surface-container-low border border-outline text-xs font-bold text-text-primary focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-primary disabled:opacity-60 disabled:cursor-not-allowed"
          @change="handleCourseScopeChange"
        >
          <option value="all">Tất cả môn học</option>
          <option v-for="c in courses" :key="c.id" :value="c.id">
            {{ c.course_code ? `${c.course_code} — ` : '' }}{{ c.name }}
          </option>
        </select>
      </div>
    </div>

    <!-- Mobile Sidebar Toggle Bar -->
    <div class="lg:hidden flex items-center justify-between gap-2">
      <Button
        variant="outline"
        size="md"
        class="w-full justify-between"
        :aria-expanded="isMobileSidebarOpen"
        @click="isMobileSidebarOpen = !isMobileSidebarOpen"
      >
        <template #leftIcon>
          <PanelLeftClose v-if="isMobileSidebarOpen" class="w-4 h-4" />
          <PanelLeftOpen v-else class="w-4 h-4" />
        </template>
        <span>
          {{
            isMobileSidebarOpen
              ? 'Ẩn danh sách hội thoại'
              : `Phiên hội thoại (${conversations.length})`
          }}
        </span>
      </Button>
    </div>

    <!-- Main Studio Grid -->
    <div class="grid grid-cols-1 lg:grid-cols-12 gap-5 items-stretch">
      <!-- Left Sidebar -->
      <div :class="`${isMobileSidebarOpen ? 'block' : 'hidden'} lg:block lg:col-span-3`">
        <Card class="p-4 flex flex-col gap-3 rounded-3xl bg-surface border-border lg:h-[calc(100vh-225px)] lg:min-h-[500px] lg:max-h-[680px]">
          <div class="flex items-center justify-between gap-2 shrink-0">
            <span class="text-[11px] font-mono font-bold uppercase tracking-wider text-text-secondary whitespace-nowrap">
              Phiên hội thoại
            </span>
            <Button
              variant="outline"
              size="sm"
              :is-loading="createConvMutation.isPending.value"
              class="whitespace-nowrap shrink-0"
              @click="handleCreateNewConversation"
            >
              <template #leftIcon>
                <Plus class="w-3.5 h-3.5" />
              </template>
              Tạo mới
            </Button>
          </div>

          <div v-if="isLoadingConvs" class="space-y-2">
            <Skeleton class-name="h-14 rounded-xl" />
            <Skeleton class-name="h-14 rounded-xl" />
          </div>

          <p v-else-if="isConvsError" class="text-xs text-error text-center py-2">
            Lỗi tải danh sách hội thoại.
            <button
              type="button"
              class="underline font-bold cursor-pointer focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-primary rounded"
              @click="refetchConvs()"
            >
              Thử lại
            </button>
          </p>

          <div
            v-else-if="conversations.length > 0"
            class="flex-1 min-h-0 space-y-2 overflow-y-auto pr-1"
          >
            <div
              v-for="conv in conversations"
              :key="conv.id"
              :class="`group p-2.5 sm:p-3 rounded-2xl border flex items-center justify-between gap-2 transition-all ${
                conv.id === activeConvId
                  ? 'bg-primary-container border-primary-border shadow-2xs'
                  : 'bg-surface-container-low hover:bg-primary-container/40 border-border'
              }`"
            >
              <button
                type="button"
                class="flex items-start gap-2.5 min-w-0 flex-1 text-left cursor-pointer focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-primary rounded-xl p-0.5"
                @click="() => { router.push(`/chat/${conv.id}`); isMobileSidebarOpen = false; }"
              >
                <MessageSquare
                  :class="`w-4 h-4 shrink-0 mt-0.5 ${
                    conv.id === activeConvId ? 'text-primary-text' : 'text-text-secondary'
                  }`"
                  :stroke-width="2.2"
                  aria-hidden="true"
                />
                <div class="min-w-0 flex-1">
                  <p
                    :class="`text-xs font-bold truncate ${
                      conv.id === activeConvId ? 'text-on-primary-container' : 'text-text-primary'
                    }`"
                  >
                    {{ conv.title || 'Hội thoại không tên' }}
                  </p>
                  <p
                    :class="`text-[11px] truncate mt-0.5 ${
                      conv.id === activeConvId ? 'text-on-primary-container/80' : 'text-text-muted'
                    }`"
                  >
                    {{ stripPreviewMarkdown(conv.last_message_preview) }}
                  </p>
                </div>
              </button>

              <button
                type="button"
                :aria-label="`Xóa hội thoại ${conv.title || 'không tên'}`"
                title="Xóa hội thoại"
                class="relative opacity-100 lg:opacity-0 lg:group-hover:opacity-100 lg:group-focus-within:opacity-100 focus-visible:opacity-100 min-w-[36px] min-h-[36px] max-lg:min-w-[44px] max-lg:min-h-[44px] flex items-center justify-center text-text-muted hover:text-error focus-visible:text-error rounded-lg transition-opacity cursor-pointer focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-primary shrink-0"
                @click.stop="handleDeleteConversation(conv.id)"
              >
                <Trash2 class="w-3.5 h-3.5" aria-hidden="true" />
              </button>
            </div>
          </div>

          <div
            v-else
            class="p-4 bg-surface-container-low rounded-2xl border border-dashed border-border text-center text-xs text-text-muted"
          >
            Chưa có phiên hội thoại nào. Nhấn &ldquo;Tạo mới&rdquo; để bắt đầu.
          </div>
        </Card>
      </div>

      <!-- Right Chat Canvas -->
      <Card
        no-padding
        class="lg:col-span-9 flex flex-col h-[calc(100vh-210px)] min-h-[480px] lg:h-[calc(100vh-225px)] lg:min-h-[500px] lg:max-h-[680px] overflow-hidden rounded-3xl bg-surface border-border"
      >
        <!-- Top Bar -->
        <div class="p-3.5 sm:p-4 bg-surface border-b border-border flex items-center justify-between gap-3 relative">
          <div class="flex items-center gap-2 flex-wrap min-w-0">
            <span class="text-xs font-bold text-text-primary flex items-center gap-1.5 shrink-0">
              <FileCheck2 class="w-4 h-4 text-primary-text" aria-hidden="true" />
              Tài liệu đối chiếu:
            </span>

            <span v-if="selectedDocIds.length === 0" class="text-xs text-text-muted italic">
              Tất cả tài liệu môn học
            </span>
            <div v-else class="flex items-center gap-1 flex-wrap">
              <Badge variant="lavender">{{ selectedDocIds.length }} tài liệu đã chọn</Badge>
            </div>
          </div>

          <div ref="docDropdownRef" class="relative">
            <Button
              variant="outline"
              size="sm"
              :disabled="readyDocuments.length === 0"
              :aria-expanded="isDocDropdownOpen"
              class="max-sm:min-h-[44px]"
              @click="isDocDropdownOpen = !isDocDropdownOpen"
            >
              {{
                readyDocuments.length > 0
                  ? `Chọn tài liệu (${readyDocuments.length})`
                  : 'Chưa có tài liệu'
              }}
              <template #rightIcon>
                <ChevronDown class="w-3.5 h-3.5" />
              </template>
            </Button>

            <div
              v-if="isDocDropdownOpen"
              class="absolute right-0 top-full mt-1.5 w-72 max-w-[calc(100vw-2rem)] bg-surface-elevated rounded-2xl shadow-[var(--elevation-popover)] border border-border p-2 z-50 space-y-1 max-h-64 overflow-y-auto"
            >
              <div class="flex items-center justify-between px-2 py-1 text-[11px] font-bold text-text-secondary border-b border-border">
                <span>Tài liệu sẵn sàng ({{ readyDocuments.length }})</span>
                <button
                  v-if="selectedDocIds.length > 0"
                  type="button"
                  class="text-primary-text hover:underline cursor-pointer focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-primary rounded px-1"
                  @click="selectedDocIds = []"
                >
                  Bỏ chọn hết
                </button>
              </div>

              <template v-if="readyDocuments.length > 0">
                <button
                  v-for="doc in readyDocuments"
                  :key="doc.id"
                  type="button"
                  :class="`w-full min-h-[40px] max-lg:min-h-[44px] flex items-center justify-between p-2 rounded-lg text-xs text-left cursor-pointer transition-colors focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-primary ${
                    selectedDocIds.includes(doc.id)
                      ? 'bg-primary-container text-on-primary-container font-bold'
                      : 'hover:bg-surface-container-low text-text-primary'
                  }`"
                  @click="toggleSelectDoc(doc.id)"
                >
                  <span class="truncate pr-2">{{ doc.title }}</span>
                  <Check
                    v-if="selectedDocIds.includes(doc.id)"
                    class="w-3.5 h-3.5 shrink-0 text-primary-text"
                    aria-hidden="true"
                  />
                </button>
              </template>
              <p v-else class="p-3 text-xs text-text-muted text-center">Chưa có tài liệu</p>
            </div>
          </div>
        </div>

        <!-- Messages scroll area -->
        <div
          ref="messagesContainerRef"
          class="flex-1 p-4 sm:p-6 overflow-y-auto space-y-4 bg-surface-container-low/60"
        >
          <div v-if="isLoadingDetail" class="space-y-4">
            <Skeleton class-name="h-16 w-3/4 rounded-2xl" />
            <Skeleton class-name="h-24 w-4/5 ml-auto rounded-2xl" />
          </div>

          <div v-else-if="isDetailError" class="p-8 text-center space-y-2">
            <p class="text-sm font-semibold text-error">Không thể tải nội dung hội thoại.</p>
            <Button variant="outline" size="sm" @click="refetchDetail()">Tải lại</Button>
          </div>

          <div
            v-else-if="messages.length === 0 && !pendingUserMessage"
            class="h-full flex flex-col items-center justify-center text-center p-4 sm:p-6 space-y-4"
          >
            <div class="w-20 h-20 sm:w-24 sm:h-24 rounded-2xl overflow-hidden border border-primary-border shadow-xs">
              <img
                :src="EDUSENSE_3D_ASSETS.rag"
                alt="Bắt đầu hỏi đáp với AI RAG"
                class="w-full h-full object-cover"
              />
            </div>
            <div>
              <h3 class="text-base font-extrabold text-text-primary">
                {{
                  selectedCourse
                    ? `Sẵn sàng giải đáp môn ${selectedCourse.name}`
                    : 'Sẵn sàng giải đáp từ giáo trình của bạn'
                }}
              </h3>
              <p class="text-xs text-text-secondary mt-1 max-w-md mx-auto leading-relaxed">
                {{
                  selectedCourse
                    ? `Nhập câu hỏi bên dưới hoặc chọn chủ đề gợi ý để AI đối chiếu trực tiếp với tài liệu học phần ${selectedCourse.name}.`
                    : 'Nhập câu hỏi bên dưới hoặc chọn nhanh một chủ đề gợi ý để AI đối chiếu trực tiếp với tài liệu học phần.'
                }}
              </p>
            </div>
            <div class="grid grid-cols-1 sm:grid-cols-2 gap-2.5 w-full max-w-2xl pt-1">
              <button
                v-for="prompt in suggestedPrompts.slice(0, 2)"
                :key="prompt"
                type="button"
                class="min-h-[44px] text-left p-3 rounded-2xl bg-surface border border-border hover:border-primary shadow-2xs text-xs font-semibold text-text-primary hover:text-primary-text transition-all cursor-pointer focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-primary"
                @click="handleSend(prompt)"
              >
                <Sparkles class="w-3.5 h-3.5 text-primary-text inline mr-1 shrink-0" aria-hidden="true" />
                <span>{{ prompt }}</span>
              </button>
            </div>
          </div>

          <template v-else>
            <div
              v-for="m in messages"
              :key="m.id"
              :class="`flex items-start gap-2.5 sm:gap-3 ${m.role === 'user' ? 'justify-end' : 'justify-start'}`"
            >
              <Bot
                v-if="m.role !== 'user'"
                :class="`w-6 h-6 shrink-0 mt-1 ${
                  isDegradedMessage(m)
                    ? 'text-warning'
                    : m.gate_decision === 'caution' || m.gate_decision === 'abstain'
                      ? 'text-error'
                      : 'text-primary-text'
                }`"
                :stroke-width="2.2"
                aria-hidden="true"
              />

              <div
                :class="`max-w-[92%] sm:max-w-3xl p-4 rounded-2xl text-sm leading-relaxed ${
                  m.role === 'user'
                    ? 'bg-primary text-on-primary rounded-tr-xs shadow-xs'
                    : isDegradedMessage(m)
                      ? 'bg-warning-container text-on-warning-container border border-warning-border rounded-tl-xs shadow-xs'
                      : m.gate_decision === 'caution' || m.gate_decision === 'abstain'
                        ? 'bg-surface text-text-primary border border-error-border border-l-[3px] border-l-error rounded-tl-xs shadow-xs'
                        : 'bg-surface text-text-primary border border-border border-l-[3px] border-l-primary rounded-tl-xs shadow-xs'
                }`"
              >
                <div v-if="isDegradedMessage(m)" class="space-y-2">
                  <div class="flex items-center gap-1.5 text-xs font-bold">
                    <Info class="w-4 h-4 shrink-0" aria-hidden="true" />
                    <span>
                      {{
                        Array.isArray(m.citations) && m.citations.length > 0
                          ? 'Chế độ trích xuất dự phòng — Trợ lý AI tạm gián đoạn'
                          : 'Thông báo trạng thái hệ thống'
                      }}
                    </span>
                  </div>
                  <FormattedMessage :content="m.content" :is-user="false" />
                </div>
                <template v-else>
                  <div
                    v-if="getMessageGateBanner(m)"
                    role="alert"
                    :class="`mb-3 px-3 py-2 rounded-xl flex items-start gap-2 text-xs ${getMessageGateBanner(m)!.containerClassName}`"
                  >
                    <ShieldAlert
                      v-if="getMessageGateBanner(m)!.gateDecision === 'abstain'"
                      class="w-4 h-4 shrink-0 mt-0.5"
                      aria-hidden="true"
                    />
                    <AlertTriangle
                      v-else
                      class="w-4 h-4 shrink-0 mt-0.5"
                      aria-hidden="true"
                    />
                    <div class="space-y-0.5 min-w-0">
                      <p class="font-bold">{{ getMessageGateBanner(m)!.title }}</p>
                      <p class="leading-relaxed opacity-90">
                        {{ getMessageGateBanner(m)!.description }}
                      </p>
                    </div>
                  </div>
                  <FormattedMessage :content="m.content" :is-user="m.role === 'user'" />
                </template>

                <CitationChipsSection
                  v-if="m.role !== 'user' && Array.isArray(m.citations) && m.citations.length > 0"
                  :message-id="m.id"
                  :citations="m.citations"
                  :active-citation-key="activeCitationKey"
                  :effective-course-id="effectiveCourseId"
                  @toggle-citation="toggleCitation"
                  @close-citation="activeCitationKey = null"
                />

                <div
                  v-if="
                    m.role !== 'user' &&
                    ((!isDegradedMessage(m) && getProviderBadgeMeta(m.provider, m.model_name)) ||
                      getMessageConfidenceBadge(m))
                  "
                  class="mt-2.5 pt-2 border-t border-border flex items-center justify-between gap-2 flex-wrap text-[11px]"
                >
                  <div class="flex items-center gap-1.5 flex-wrap">
                    <ProviderIndicatorBadge
                      v-if="!isDegradedMessage(m)"
                      :provider="m.provider"
                      :model-name="m.model_name"
                    />
                    <span
                      v-if="getMessageConfidenceBadge(m)"
                      :class="`inline-flex items-center gap-1 px-2.5 py-0.5 rounded-full text-[11px] font-bold tracking-tight ${getMessageConfidenceBadge(m)!.className}`"
                    >
                      <ShieldCheck
                        v-if="getMessageConfidenceBadge(m)!.level === 'high'"
                        class="w-3 h-3 shrink-0"
                        aria-hidden="true"
                      />
                      <AlertTriangle
                        v-else-if="getMessageConfidenceBadge(m)!.level === 'medium'"
                        class="w-3 h-3 shrink-0"
                        aria-hidden="true"
                      />
                      <ShieldAlert
                        v-else
                        class="w-3 h-3 shrink-0"
                        aria-hidden="true"
                      />
                      <span>{{ getMessageConfidenceBadge(m)!.label }}</span>
                      <span
                        v-if="getMessageConfidenceBadge(m)!.scoreLabel"
                        class="font-mono opacity-85"
                      >
                        ({{ getMessageConfidenceBadge(m)!.scoreLabel }})
                      </span>
                    </span>
                  </div>
                </div>
              </div>

              <UserIcon
                v-if="m.role === 'user'"
                class="w-6 h-6 text-text-secondary shrink-0 mt-1"
                :stroke-width="2.2"
                aria-hidden="true"
              />
            </div>

            <div
              v-if="pendingUserMessage"
              class="flex items-start gap-2.5 sm:gap-3 justify-end"
            >
              <div class="max-w-[92%] sm:max-w-3xl p-4 rounded-2xl text-sm leading-relaxed bg-primary text-on-primary rounded-tr-xs shadow-xs">
                <FormattedMessage :content="pendingUserMessage" :is-user="true" />
              </div>
              <UserIcon
                class="w-6 h-6 text-text-secondary shrink-0 mt-1"
                :stroke-width="2.2"
                aria-hidden="true"
              />
            </div>
          </template>

          <div v-if="isSending" class="flex items-start gap-3 justify-start">
            <Bot
              class="w-6 h-6 text-primary-text shrink-0 mt-1 animate-pulse motion-reduce:animate-none"
              :stroke-width="2.2"
              aria-hidden="true"
            />
            <div class="p-4 rounded-2xl bg-surface border border-border rounded-tl-xs shadow-2xs text-xs font-semibold text-primary-text flex items-center gap-2">
              <span class="inline-block w-2 h-2 rounded-full bg-primary animate-ping motion-reduce:animate-none" />
              <span>Đang suy nghĩ...</span>
            </div>
          </div>
        </div>

        <!-- Graceful Degradation Callout Banner -->
        <GracefulDegradationBanner
          v-if="degradationNotice"
          :notice="degradationNotice"
          @dismiss="degradationNotice = null"
        />

        <!-- Disclaimer -->
        <div
          v-if="lastDisclaimer && !degradationNotice"
          class="px-4 py-1.5 bg-surface-container-low border-t border-border flex items-center gap-1.5 text-[11px] text-text-secondary"
        >
          <Info class="w-3.5 h-3.5 text-primary-text shrink-0" aria-hidden="true" />
          <span class="truncate">{{ lastDisclaimer }}</span>
        </div>

        <!-- Chat input form -->
        <form
          class="p-3.5 sm:p-4 bg-surface border-t border-border flex flex-col gap-2"
          @submit.prevent="handleSend(input)"
        >
          <div v-if="selectedChapter" class="flex items-center justify-start">
            <span
              class="inline-flex items-center gap-1.5 px-2.5 py-1 rounded-lg bg-primary-container text-on-primary-container border border-primary-border text-xs font-bold max-w-full"
              :title="
                selectedChapter.title
                  ? `Đang hỏi trọng tâm Chương ${selectedChapter.index || ''}: ${selectedChapter.title}`
                  : 'Đang hỏi theo chương'
              "
            >
              <Sparkles class="w-3.5 h-3.5 shrink-0" aria-hidden="true" />
              <span class="truncate max-w-[280px] sm:max-w-[420px]">
                {{ selectedChapter.index ? `Chương ${selectedChapter.index}` : selectedChapter.title || 'Chương đang chọn' }}
                {{ selectedCourse ? ` · ${selectedCourse.name}` : '' }}
              </span>
              <button
                type="button"
                aria-label="Bỏ lọc theo chương"
                class="p-0.5 rounded-md hover:bg-surface/40 transition-colors cursor-pointer shrink-0"
                @click="selectedChapter = null"
              >
                <X class="w-3.5 h-3.5" aria-hidden="true" />
              </button>
            </span>
          </div>

          <div class="flex items-center gap-2.5">
            <input
              v-model="input"
              type="text"
              :disabled="isSending"
              aria-label="Nhập câu hỏi cho trợ lý AI"
              placeholder="Hỏi bất kỳ điều gì về môn học hoặc tài liệu đã chọn..."
              class="flex-1 min-h-[44px] px-4 py-2.5 rounded-xl bg-surface-container-low focus:bg-surface border border-outline text-sm text-text-primary placeholder:text-text-muted focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-primary disabled:opacity-50"
              @keydown="handleInputKeydown"
            />
            <Button
              type="submit"
              variant="primary"
              size="md"
              :is-loading="isSending"
            >
              Gửi
              <template #rightIcon>
                <Send class="w-4 h-4" />
              </template>
            </Button>
          </div>
        </form>
      </Card>
    </div>
  </div>
</template>
