import { describe, it } from 'node:test';
import assert from 'node:assert/strict';
import fs from 'node:fs';
import path from 'node:path';
import {
  normalizeChatMessage,
  normalizeChatResponse,
  normalizeConversationDetail,
} from '../../api/chat';
import type { ChatResponseData, CitationItem, MessageData } from '../../types/chat';
import {
  buildChatScopePath,
  getConfidenceBadgeMeta,
  getDegradationBannerMeta,
  getProviderBadgeMeta,
  getRagGateBannerMeta,
} from './chatPresentationUtils';

const SAMPLE_CITATIONS: CitationItem[] = [
  {
    chunk_id: 'chunk-1',
    document_id: 'doc-1',
    document_title: 'Giao trinh Mang may tinh.pdf',
    page_number: 42,
    excerpt: 'Giao thức TCP sử dụng cơ chế bắt tay 3 bước để thiết lập kết nối tin cậy.',
    relevance_score: 0.92,
    citation_order: 1,
  },
  {
    chunk_id: 'chunk-2',
    document_id: 'doc-2',
    document_title: 'Slide Chuong 4.pptx',
    page_number: 15,
    excerpt: 'Cửa sổ trượt (Sliding Window) giúp điều khiển luồng hiệu quả.',
    relevance_score: 0.85,
    citation_order: 2,
  },
];

describe('Task 6.1 Chat API Normalization (api/chat.ts)', () => {
  it('normalizes primary_rag ChatResponseData with citations and provider', () => {
    const raw: ChatResponseData = {
      message: {
        id: 'msg-1',
        conversation_id: 'conv-1',
        role: 'assistant',
        content: 'TCP là giao thức hướng kết nối.',
        model_name: 'gemini-2.5-flash',
        latency_ms: 480,
        created_at: '2026-11-16T10:00:00Z',
        citations: SAMPLE_CITATIONS,
        provider: 'primary_rag',
      },
      is_ai_generated: true,
      disclaimer: 'AI-Generated response grounded in study documents.',
      provider: 'primary_rag',
      citations: SAMPLE_CITATIONS,
      degraded: false,
    };

    const normalized = normalizeChatResponse(raw);
    assert.equal(normalized.provider, 'primary_rag');
    assert.equal(normalized.degraded, false);
    assert.equal(normalized.citations?.length, 2);
    assert.equal(normalized.message?.provider, 'primary_rag');
    assert.equal(normalized.message?.citations?.length, 2);
  });

  it('normalizes notebooklm_fallback response and syncs citations onto message', () => {
    const raw: ChatResponseData = {
      message: {
        id: 'msg-2',
        conversation_id: 'conv-1',
        role: 'assistant',
        content: 'Tổng hợp từ NotebookLM về TCP.',
        model_name: 'notebooklm-fallback',
        created_at: '2026-11-16T10:01:00Z',
      },
      provider: 'notebooklm_fallback',
      citations: [SAMPLE_CITATIONS[0]],
      degraded: false,
    };

    const normalized = normalizeChatResponse(raw);
    assert.equal(normalized.provider, 'notebooklm_fallback');
    assert.equal(normalized.citations?.length, 1);
    assert.equal(normalized.message?.provider, 'notebooklm_fallback');
    assert.equal(normalized.message?.citations?.length, 1);
    assert.equal(normalized.message?.citations?.[0].page_number, 42);
  });

  it('normalizes degraded responses both with message=null and persisted edusense-degraded message', () => {
    const nullMsgDegraded = normalizeChatResponse({
      message: null,
      is_ai_generated: false,
      degraded: true,
      reason: 'session_expired',
      degraded_message:
        'Hệ thống trợ lý AI đang được bảo trì kết nối. Bạn có thể tham khảo nội dung tại mục Tóm tắt chương trong lúc chờ đợi.',
    });

    assert.equal(nullMsgDegraded.message, null);
    assert.equal(nullMsgDegraded.degraded, true);
    assert.equal(nullMsgDegraded.reason, 'session_expired');
    assert.match(nullMsgDegraded.degraded_message ?? '', /Tóm tắt chương/);

    const persistedDegradedMsg = normalizeChatMessage({
      id: 'msg-deg',
      conversation_id: 'conv-1',
      role: 'assistant',
      content: 'Tài liệu của khóa học đang được đồng bộ lên hệ thống dự phòng.',
      model_name: 'edusense-degraded',
      created_at: '2026-11-16T10:02:00Z',
    });

    assert.equal(persistedDegradedMsg.degraded, true);
    assert.deepEqual(persistedDegradedMsg.citations, []);
  });

  it('normalizes conversation detail messages defaults cleanly', () => {
    const legacyMsg: MessageData = {
      id: 'msg-legacy',
      conversation_id: 'conv-1',
      role: 'assistant',
      content: 'Nội dung trả lời',
      created_at: '2026-11-16T09:00:00Z',
    };

    const detail = normalizeConversationDetail({
      conversation: {
        id: 'conv-1',
        user_id: 'user-1',
        course_id: 'course-42',
        created_at: '2026-11-16T09:00:00Z',
        updated_at: '2026-11-16T09:00:00Z',
      },
      messages: [legacyMsg],
    });

    assert.equal(detail.conversation.course_id, 'course-42');
    assert.deepEqual(detail.messages[0].citations, []);
    assert.equal(detail.messages[0].provider, null);
    assert.equal(detail.messages[0].degraded, false);
  });
});

describe('Task 6.1 Provider Indicator & Citations Chips Rendering', () => {
  it('renders Vietnamese provider badges without hardcoded legacy model names', () => {
    const primaryMeta = getProviderBadgeMeta('primary_rag', 'gemini-2.5-flash');
    assert.equal(primaryMeta?.label, 'Đối chiếu tài liệu');

    const fallbackMeta = getProviderBadgeMeta('notebooklm_fallback', 'notebooklm');
    assert.equal(fallbackMeta?.label, 'Tổng hợp dự phòng');

    const badgeSource = fs.readFileSync(
      path.resolve(process.cwd(), 'src/features/chat/ProviderIndicatorBadge.vue'),
      'utf8'
    );
    assert.ok(badgeSource.includes('getProviderBadgeMeta'));
    assert.ok(badgeSource.includes('rounded-full'));
    assert.ok(!badgeSource.includes('gemini-2.0-flash'));
  });

  it('renders citation chips identically for primary_rag & notebooklm_fallback with 44px hit targets and preview popover', () => {
    const chipsSource = fs.readFileSync(
      path.resolve(process.cwd(), 'src/features/chat/CitationChipsSection.vue'),
      'utf8'
    );

    assert.ok(chipsSource.includes('Nguồn trích dẫn'));
    assert.ok(chipsSource.includes('Tr.'));
    assert.ok(chipsSource.includes('rounded-full'));
    assert.ok(chipsSource.includes('min-w-[44px]'));
    assert.ok(chipsSource.includes('after:-inset-y-2.5'));
    assert.ok(chipsSource.includes('citation-popover-'));
    assert.ok(chipsSource.includes('z-60'));
    assert.ok(chipsSource.includes('Trang'));
    assert.ok(chipsSource.includes('/courses/'));
  });
});

describe('Task 6.1 Graceful Degradation UI States', () => {
  const bannerSource = fs.readFileSync(
    path.resolve(process.cwd(), 'src/features/chat/GracefulDegradationBanner.vue'),
    'utf8'
  );

  it('renders quota_or_service_error calmly without Tóm tắt chương CTA', () => {
    const msg =
      'Trợ lý AI hiện đang quá tải hoặc tạm hết hạn mức xử lý. Bạn vui lòng thử lại sau ít phút nhé.';
    const meta = getDegradationBannerMeta({
      reason: 'quota_or_service_error',
      message: msg,
      courseId: 'course-1',
    });
    assert.equal(meta.showSummaryCta, false);
    assert.equal(meta.isSyncing, false);
    assert.ok(meta.containerClassName.includes('bg-warning-container'));
    assert.ok(bannerSource.includes('role="status"'));
    assert.ok(bannerSource.includes('meta.containerClassName'));
  });

  it('renders session_expired with quick Tóm tắt chương link to course or /courses fallback', () => {
    const msg =
      'Hệ thống trợ lý AI đang được bảo trì kết nối. Bạn có thể tham khảo nội dung tại mục Tóm tắt chương trong lúc chờ đợi.';

    const withCourseMeta = getDegradationBannerMeta({
      reason: 'session_expired',
      message: msg,
      courseId: 'course-abc',
    });
    assert.equal(withCourseMeta.title, 'Trợ lý AI đang bảo trì kết nối');
    assert.equal(withCourseMeta.showSummaryCta, true);
    assert.equal(withCourseMeta.summaryCtaPath, '/courses/course-abc');

    const withoutCourseMeta = getDegradationBannerMeta({
      reason: 'session_expired',
      message: msg,
      courseId: null,
    });
    assert.equal(withoutCourseMeta.showSummaryCta, true);
    assert.equal(withoutCourseMeta.summaryCtaPath, '/courses');

    assert.ok(bannerSource.includes('Tóm tắt chương'));
    assert.ok(bannerSource.includes('meta.summaryCtaPath'));
  });

  it('renders sync_in_progress with calm info styling', () => {
    const msg =
      'Tài liệu của khóa học đang được đồng bộ lên hệ thống dự phòng. Vui lòng thử lại sau giây lát.';
    const meta = getDegradationBannerMeta({
      reason: 'sync_in_progress',
      message: msg,
      courseId: 'course-1',
    });
    assert.equal(meta.isSyncing, true);
    assert.equal(meta.showSummaryCta, false);
    assert.equal(meta.title, 'Đang đồng bộ tài liệu học phần');
    assert.ok(meta.containerClassName.includes('bg-info-container'));
  });
});

describe('T-M03 Chat Confidence Badges, Caution/Abstain Banners & Tier 4 Degraded Rendering', () => {
  it('preserves confidence_score, confidence_level, and gate_decision through normalization', () => {
    const normalized = normalizeChatResponse({
      message: {
        id: 'msg-conf',
        conversation_id: 'conv-1',
        role: 'assistant',
        content: 'Nội dung có căn cứ từ giáo trình.',
        model_name: 'gemini-2.5-flash',
        created_at: '2026-11-30T03:00:00Z',
        citations: SAMPLE_CITATIONS,
      },
      provider: 'primary_rag',
      citations: SAMPLE_CITATIONS,
      degraded: false,
      confidence_score: 0.84,
      confidence_level: 'high',
      gate_decision: 'answer',
    });

    assert.equal(normalized.confidence_score, 0.84);
    assert.equal(normalized.confidence_level, 'high');
    assert.equal(normalized.gate_decision, 'answer');
    assert.equal(normalized.message?.confidence_score, 0.84);
    assert.equal(normalized.message?.confidence_level, 'high');
    assert.equal(normalized.message?.gate_decision, 'answer');
  });

  it('maps high, medium, low confidence levels and forces low on caution/abstain gates', () => {
    const high = getConfidenceBadgeMeta('high', 0.88, 'answer');
    assert.equal(high?.level, 'high');
    assert.equal(high?.scoreLabel, '88%');
    assert.ok(high?.className.includes('bg-success-container'));

    const medium = getConfidenceBadgeMeta('medium', 0.62, 'answer');
    assert.equal(medium?.level, 'medium');
    assert.equal(medium?.scoreLabel, '62%');
    assert.ok(medium?.className.includes('bg-warning-container'));

    const caution = getConfidenceBadgeMeta('medium', 0.44, 'caution');
    assert.equal(caution?.level, 'low');
    assert.equal(caution?.label, 'Độ tin cậy thấp');
    assert.ok(caution?.className.includes('bg-error-container'));

    const abstain = getConfidenceBadgeMeta('low', 0.21, 'abstain');
    assert.equal(abstain?.level, 'low');
    assert.equal(abstain?.label, 'Không đủ căn cứ tài liệu');
    assert.ok(abstain?.className.includes('bg-error-container'));

    assert.equal(getConfidenceBadgeMeta(null, null, 'answer'), null);
  });

  it('returns prominent red alert banner for caution and abstain, and suppresses duplicate on degraded', () => {
    const cautionBanner = getRagGateBannerMeta('caution', false);
    assert.equal(cautionBanner?.gateDecision, 'caution');
    assert.ok(cautionBanner?.containerClassName.includes('bg-error-container'));

    const abstainBanner = getRagGateBannerMeta('abstain', false);
    assert.equal(abstainBanner?.gateDecision, 'abstain');
    assert.ok(abstainBanner?.containerClassName.includes('bg-error-container'));

    assert.equal(getRagGateBannerMeta('answer', false), null);
    assert.equal(getRagGateBannerMeta('caution', true), null);
  });

  it('verifies ChatPage renders Tier 4 degraded via FormattedMessage and preserves CitationChipsSection (Audit #31)', () => {
    const chatPageSource = fs.readFileSync(
      path.resolve(process.cwd(), 'src/features/chat/ChatPage.vue'),
      'utf8',
    );
    assert.ok(chatPageSource.includes('getMessageConfidenceBadge(m)'));
    assert.ok(chatPageSource.includes('getMessageGateBanner(m)'));
    assert.ok(chatPageSource.includes('role="alert"'));
    assert.ok(
      chatPageSource.includes('<FormattedMessage :content="m.content" :is-user="false" />'),
      'Degraded messages must render Markdown via FormattedMessage instead of plain <p>',
    );
    assert.ok(
      !chatPageSource.includes("!(m.degraded || m.model_name === 'edusense-degraded')"),
      'CitationChipsSection must NOT be hidden on Tier 4 degraded messages',
    );
  });

  it('builds chat scope routes and wires course scope switching + conversation sync in ChatPage', () => {
    assert.equal(buildChatScopePath('all'), '/chat');
    assert.equal(buildChatScopePath(null), '/chat');
    assert.equal(buildChatScopePath('course-123'), '/chat?course_id=course-123');

    const chatPageSource = fs.readFileSync(
      path.resolve(process.cwd(), 'src/features/chat/ChatPage.vue'),
      'utf8',
    );
    assert.ok(chatPageSource.includes('@change="handleCourseScopeChange"'));
    assert.ok(chatPageSource.includes(':disabled="isSending"'));
    assert.ok(chatPageSource.includes('const targetPath = buildChatScopePath(selectedCourseId.value)'));
    assert.ok(chatPageSource.includes('if (activeConvId.value || route.fullPath !== targetPath)'));
    assert.ok(chatPageSource.includes('const nextCourseId = conv.course_id || \'all\''));
  });
});
