import { describe, it } from 'node:test';
import assert from 'node:assert/strict';
import fs from 'node:fs';
import path from 'node:path';
import { normalizeChatMessage, normalizeChatResponse } from '../api/chat';
import {
  classifyConfidenceLevel,
  getConfidenceBadgeMeta,
  isRagLowConfidenceWarning,
  isRagRefusedMessage,
} from '../utils/confidence';

describe('AI Confidence classification & RAG gate helpers', () => {
  it('classifies confidence_score into 3 canonical thresholds (high, medium, low)', () => {
    assert.equal(classifyConfidenceLevel(0.86), 'high');
    assert.equal(classifyConfidenceLevel(0.75), 'high');
    assert.equal(classifyConfidenceLevel(0.749), 'medium');
    assert.equal(classifyConfidenceLevel(0.5), 'medium');
    assert.equal(classifyConfidenceLevel(0.49), 'low');
    assert.equal(classifyConfidenceLevel(0.18), 'low');
    assert.equal(classifyConfidenceLevel(null), null);
  });

  it('maps badge semantic variants and Vietnamese labels accurately', () => {
    const high = getConfidenceBadgeMeta(0.84);
    assert.equal(high?.variant, 'success');
    assert.ok(high?.label.includes('Độ tin cậy cao'));
    assert.equal(high?.formattedPercent, '84%');

    const med = getConfidenceBadgeMeta(0.62);
    assert.equal(med?.variant, 'warning');
    assert.ok(med?.label.includes('Độ tin cậy TB'));

    const low = getConfidenceBadgeMeta(0.41);
    assert.equal(low?.variant, 'danger');
    assert.ok(low?.label.includes('Độ tin cậy thấp'));
  });

  it('detects RAG refusal (< 0.35) and low-confidence warning (0.35..0.49) states', () => {
    assert.equal(
      isRagRefusedMessage({
        refused_due_to_low_retrieval: true,
        confidence_score: 0.21,
      }),
      true,
    );

    assert.equal(
      isRagRefusedMessage({
        confidence_breakdown: {
          rag_gate: { action: 'refuse', llm_called: false },
        },
      }),
      true,
    );

    assert.equal(
      isRagLowConfidenceWarning({
        low_confidence_warning: true,
        refused_due_to_low_retrieval: false,
        confidence_score: 0.42,
        confidence_breakdown: {
          retrieval_score: 0.42,
          rag_gate: { action: 'warn_low_confidence', llm_called: true },
        },
      }),
      true,
    );

    // Refused messages must use refusal card rather than warning banner
    assert.equal(
      isRagLowConfidenceWarning({
        low_confidence_warning: true,
        refused_due_to_low_retrieval: true,
      }),
      false,
    );
  });

  it('normalizes chat confidence fields and RAG gate flags across response and message', () => {
    const warningRes = normalizeChatResponse({
      message: {
        id: 'msg-low-conf',
        conversation_id: 'conv-1',
        role: 'assistant',
        content: 'Thông tin đối chiếu từ tài liệu chương 3.',
        model_name: 'gemini-2.5-flash',
        created_at: '2026-11-26T02:00:00Z',
      },
      confidence_score: 0.42,
      confidence_level: 'low',
      confidence_breakdown: {
        retrieval_score: 0.43,
        grounding_score: 0.68,
        rag_gate: { action: 'warn_low_confidence', llm_called: true },
      },
      low_confidence_warning: true,
      refused_due_to_low_retrieval: false,
      citations: [
        {
          chunk_id: 'chunk-1',
          document_id: 'doc-1',
          document_title: 'Giáo trình Hệ Điều Hành.pdf',
          page_number: 42,
          excerpt: 'Bảng trang nghịch đảo giữ đúng một mục cho mỗi khung trang vật lý.',
          relevance_score: 0.43,
          citation_order: 1,
        },
      ],
    });

    assert.equal(warningRes.message?.confidence_score, 0.42);
    assert.equal(warningRes.message?.confidence_level, 'low');
    assert.equal(warningRes.message?.low_confidence_warning, true);
    assert.equal(warningRes.message?.refused_due_to_low_retrieval, false);
    assert.equal(warningRes.message?.confidence_breakdown?.retrieval_score, 0.43);

    const persistedRefusal = normalizeChatMessage({
      id: 'msg-refused',
      conversation_id: 'conv-1',
      role: 'assistant',
      content: 'Tài liệu môn học không có thông tin liên quan.',
      model_name: 'edusense-rag-retrieval',
      created_at: '2026-11-26T02:01:00Z',
    });
    assert.equal(persistedRefusal.refused_due_to_low_retrieval, true);
  });
});

describe('ConfidenceBadge, Verbatim RAG Source Passages & Cross-Flow UI Contracts', () => {
  it('enforces design tokens (zero hex colors), accessible breakdown popover, and verbatim RAG quotes', () => {
    const badgeSrc = fs.readFileSync(
      path.resolve(process.cwd(), 'src/components/ui/ConfidenceBadge.vue'),
      'utf8',
    );
    const citationSrc = fs.readFileSync(
      path.resolve(process.cwd(), 'src/features/chat/CitationChipsSection.vue'),
      'utf8',
    );
    const chatSrc = fs.readFileSync(
      path.resolve(process.cwd(), 'src/features/chat/ChatPage.vue'),
      'utf8',
    );
    const practiceSrc = fs.readFileSync(
      path.resolve(process.cwd(), 'src/features/practice/PracticeAttemptPage.vue'),
      'utf8',
    );
    const summaryPanelSrc = fs.readFileSync(
      path.resolve(process.cwd(), 'src/features/courses/ProgressSummaryPanel.vue'),
      'utf8',
    );
    const chapterSrc = fs.readFileSync(
      path.resolve(process.cwd(), 'src/features/courses/ChapterDetailPage.vue'),
      'utf8',
    );
    const adminStatsSrc = fs.readFileSync(
      path.resolve(process.cwd(), 'src/features/admin/AdminStatsPage.vue'),
      'utf8',
    );

    // Zero hard-coded hex colors in ConfidenceBadge.vue and CitationChipsSection.vue
    assert.equal(/#[0-9A-Fa-f]{3,8}\b/.test(badgeSrc), false);
    assert.equal(/#[0-9A-Fa-f]{3,8}\b/.test(citationSrc), false);

    // ConfidenceBadge semantic classes & ARIA popover attributes
    assert.ok(badgeSrc.includes('bg-success-container'));
    assert.ok(badgeSrc.includes('bg-warning-container'));
    assert.ok(badgeSrc.includes('bg-error-container'));
    assert.ok(badgeSrc.includes('data-testid="confidence-badge"'));
    assert.ok(badgeSrc.includes('data-testid="confidence-breakdown-popover"'));
    assert.ok(badgeSrc.includes(':aria-expanded="isOpen"'));
    assert.ok(badgeSrc.includes(':aria-controls="popoverId"'));
    assert.ok(badgeSrc.includes('Retrieval Score'));
    assert.ok(badgeSrc.includes('Grounding Score'));

    // RAG Chat gates (< 0.35 refusal card + 0.35-0.49 red warning banner + auto-expanded verbatim quotes)
    assert.ok(chatSrc.includes('data-testid="rag-low-retrieval-refusal"'));
    assert.ok(chatSrc.includes('data-testid="rag-low-confidence-warning"'));
    assert.ok(chatSrc.includes(':force-expand-verbatim="isRagLowConfidenceWarning(m)"'));
    assert.ok(citationSrc.includes('data-testid="verbatim-source-passages"'));
    assert.ok(citationSrc.includes('forceExpandVerbatim'));

    // Integrated across Grading, Question Bank, Summaries, and Admin Telemetry
    assert.ok(practiceSrc.includes('ConfidenceBadge'));
    assert.ok(practiceSrc.includes('Cần đối chiếu lại'));
    assert.ok(summaryPanelSrc.includes('ConfidenceBadge'));
    assert.ok(chapterSrc.includes('ConfidenceBadge'));
    assert.ok(adminStatsSrc.includes('ConfidenceBadge'));
    assert.ok(adminStatsSrc.includes('confidence_level'));
    assert.ok(adminStatsSrc.includes('refused_low_retrieval'));
  });
});
