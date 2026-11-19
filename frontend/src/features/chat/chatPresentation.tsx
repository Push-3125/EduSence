import React from 'react';
import { Link } from 'react-router-dom';
import { BookOpen, FileText, Info, RefreshCw, X } from 'lucide-react';
import type { CitationItem } from '../../types';
import { cleanDocumentTitle } from './suggestedPromptsUtils';

export interface DegradationNoticeState {
  reason: string | null;
  message: string;
  courseId: string | null;
}

export interface ProviderBadgeMeta {
  label: string;
  className: string;
}

export interface DegradationBannerMeta {
  title: string;
  containerClassName: string;
  isSyncing: boolean;
  showSummaryCta: boolean;
  summaryCtaPath: string;
}

export function getProviderBadgeMeta(
  provider?: string | null,
  modelName?: string | null
): ProviderBadgeMeta | null {
  if (provider === 'primary_rag') {
    return {
      label: 'Đối chiếu tài liệu',
      className: 'bg-primary-container text-on-primary-container border border-primary-border',
    };
  }
  if (provider === 'notebooklm_fallback') {
    return {
      label: 'Tổng hợp dự phòng',
      className: 'bg-info-container text-on-info-container border border-info-border',
    };
  }
  if (modelName && modelName !== 'edusense-degraded') {
    return {
      label: modelName,
      className: 'bg-surface-container text-text-secondary border border-border',
    };
  }
  return null;
}

export function getDegradationBannerMeta(
  notice: DegradationNoticeState
): DegradationBannerMeta {
  const isSyncing = notice.reason === 'sync_in_progress';
  const showSummaryCta = notice.reason === 'session_expired';
  const summaryCtaPath = notice.courseId ? `/courses/${notice.courseId}` : '/courses';

  if (isSyncing) {
    return {
      title: 'Đang đồng bộ tài liệu học phần',
      containerClassName: 'bg-info-container border-info-border text-on-info-container',
      isSyncing: true,
      showSummaryCta: false,
      summaryCtaPath,
    };
  }

  return {
    title: showSummaryCta
      ? 'Trợ lý AI đang bảo trì kết nối'
      : 'Hệ thống AI đang tạm thời quá tải',
    containerClassName: 'bg-warning-container border-warning-border text-on-warning-container',
    isSyncing: false,
    showSummaryCta,
    summaryCtaPath,
  };
}

export interface ProviderIndicatorBadgeProps {
  provider?: string | null;
  modelName?: string | null;
}

export const ProviderIndicatorBadge: React.FC<ProviderIndicatorBadgeProps> = ({
  provider,
  modelName,
}) => {
  const meta = getProviderBadgeMeta(provider, modelName);
  if (!meta) return null;

  return (
    <span
      className={`inline-flex items-center px-2 py-0.5 rounded-full text-[11px] font-bold tracking-tight ${meta.className}`}
    >
      {meta.label}
    </span>
  );
};

export interface CitationChipsSectionProps {
  messageId: string;
  citations: CitationItem[];
  activeCitationKey: string | null;
  onToggleCitation: (citationKey: string) => void;
  onCloseCitation: () => void;
  effectiveCourseId?: string | null;
}

export const CitationChipsSection: React.FC<CitationChipsSectionProps> = ({
  messageId,
  citations,
  activeCitationKey,
  onToggleCitation,
  onCloseCitation,
  effectiveCourseId = null,
}) => {
  if (!citations || citations.length === 0) return null;

  const courseTarget = effectiveCourseId ? `/courses/${effectiveCourseId}` : '/documents';

  return (
    <div className="mt-3 pt-2.5 border-t border-border space-y-2">
      <div className="flex items-center gap-1.5 text-[11px] font-semibold text-text-secondary">
        <BookOpen className="w-3.5 h-3.5 text-primary-text shrink-0" aria-hidden="true" />
        <span>Nguồn trích dẫn ({citations.length})</span>
      </div>

      <div className="flex flex-wrap items-center gap-2">
        {citations.map((c, idx) => {
          const citationKey = `${messageId}-${c.chunk_id}-${idx}`;
          const isExpanded = activeCitationKey === citationKey;
          const shortTitle = cleanDocumentTitle(c.document_title) || c.document_title;
          return (
            <button
              key={citationKey}
              type="button"
              aria-expanded={isExpanded}
              aria-controls={`citation-popover-${citationKey}`}
              onClick={() => onToggleCitation(citationKey)}
              className={`relative inline-flex items-center justify-center gap-1 h-6 min-w-[44px] px-2.5 rounded-full text-[11px] font-semibold border transition-colors cursor-pointer after:content-[''] after:absolute after:-inset-y-2.5 after:-inset-x-1 focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-primary focus-visible:ring-offset-2 focus-visible:ring-offset-surface ${
                isExpanded
                  ? 'bg-purple-200 dark:bg-purple-850 border-primary text-on-primary-container'
                  : 'bg-primary-container border-primary-border text-on-primary-container hover:bg-purple-200 dark:hover:bg-purple-850'
              }`}
            >
              <span className="tabular-nums shrink-0">[{c.citation_order ?? idx + 1}]</span>
              <span className="max-w-[140px] sm:max-w-[190px] truncate">{shortTitle}</span>
              {c.page_number ? (
                <span className="tabular-nums shrink-0 opacity-85">· Tr. {c.page_number}</span>
              ) : null}
            </button>
          );
        })}
      </div>

      {citations.map((c, idx) => {
        const citationKey = `${messageId}-${c.chunk_id}-${idx}`;
        if (activeCitationKey !== citationKey) return null;

        const cleanTitle = cleanDocumentTitle(c.document_title) || c.document_title;
        const relevancePct =
          typeof c.relevance_score === 'number' && c.relevance_score > 0
            ? Math.round(c.relevance_score * 100)
            : null;

        return (
          <div
            key={`preview-${citationKey}`}
            id={`citation-popover-${citationKey}`}
            role="region"
            aria-label={`Chi tiết trích dẫn từ ${cleanTitle}`}
            className="relative z-60 mt-2 p-3 rounded-xl bg-surface-elevated border border-primary-border shadow-[var(--elevation-popover)] text-xs space-y-2"
          >
            <div className="flex items-start justify-between gap-2">
              <div className="min-w-0 flex items-center gap-1.5 flex-wrap">
                <FileText className="w-3.5 h-3.5 text-primary-text shrink-0" aria-hidden="true" />
                <span className="font-bold text-text-primary break-words">
                  [{c.citation_order ?? idx + 1}] {cleanTitle}
                </span>
                {c.page_number ? (
                  <span className="px-2 py-0.5 rounded-full bg-primary-container text-on-primary-container border border-primary-border text-[11px] font-semibold tabular-nums">
                    Trang {c.page_number}
                  </span>
                ) : null}
              </div>
              <button
                type="button"
                onClick={onCloseCitation}
                aria-label="Đóng trích dẫn"
                className="relative min-w-[32px] min-h-[32px] max-lg:after:content-[''] max-lg:after:absolute max-lg:after:-inset-1.5 flex items-center justify-center rounded-lg text-text-muted hover:text-text-primary hover:bg-surface-container-low focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-primary cursor-pointer shrink-0"
              >
                <X className="w-3.5 h-3.5" aria-hidden="true" />
              </button>
            </div>

            {c.excerpt ? (
              <p className="text-text-secondary leading-relaxed whitespace-pre-wrap bg-surface-container-low p-2.5 rounded-lg border border-border">
                {c.excerpt}
              </p>
            ) : (
              <p className="text-text-muted italic">
                Nguồn đối chiếu trực tiếp từ tài liệu học phần.
              </p>
            )}

            <div className="flex items-center justify-between gap-2 pt-0.5 flex-wrap">
              {relevancePct !== null ? (
                <span className="text-[11px] font-mono text-text-muted tabular-nums">
                  Độ khớp ngữ nghĩa: {relevancePct}%
                </span>
              ) : (
                <span className="text-[11px] text-text-muted">Tài liệu giáo trình</span>
              )}
              <Link
                to={courseTarget}
                className="inline-flex items-center gap-1 text-[11px] font-semibold text-primary-text hover:underline focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-primary rounded"
              >
                <BookOpen className="w-3 h-3" aria-hidden="true" />
                {effectiveCourseId ? 'Mở học phần' : 'Thư viện tài liệu'}
              </Link>
            </div>
          </div>
        );
      })}
    </div>
  );
};

export interface GracefulDegradationBannerProps {
  notice: DegradationNoticeState;
  onDismiss: () => void;
}

export const GracefulDegradationBanner: React.FC<GracefulDegradationBannerProps> = ({
  notice,
  onDismiss,
}) => {
  const meta = getDegradationBannerMeta(notice);

  return (
    <div
      role="status"
      aria-live="polite"
      className={`px-4 py-3 border-t flex flex-col sm:flex-row sm:items-center justify-between gap-3 text-xs ${meta.containerClassName}`}
    >
      <div className="flex items-start gap-2.5 min-w-0">
        {meta.isSyncing ? (
          <RefreshCw
            className="w-4 h-4 shrink-0 mt-0.5 animate-spin motion-reduce:animate-none"
            aria-hidden="true"
          />
        ) : (
          <Info className="w-4 h-4 shrink-0 mt-0.5" aria-hidden="true" />
        )}
        <div className="space-y-0.5 min-w-0">
          <p className="font-bold">{meta.title}</p>
          <p className="leading-relaxed">{notice.message}</p>
        </div>
      </div>

      <div className="flex items-center gap-2 shrink-0 self-end sm:self-center">
        {meta.showSummaryCta && (
          <Link
            to={meta.summaryCtaPath}
            className="inline-flex items-center gap-1.5 min-h-[44px] sm:min-h-[36px] px-3 py-1.5 rounded-lg bg-surface border border-warning-border text-text-primary hover:bg-surface-container-low text-xs font-semibold transition-colors whitespace-nowrap focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-primary"
          >
            <BookOpen className="w-3.5 h-3.5 text-primary-text" aria-hidden="true" />
            <span>Tóm tắt chương</span>
          </Link>
        )}
        <button
          type="button"
          onClick={onDismiss}
          aria-label="Đóng thông báo trạng thái"
          className="min-w-[44px] min-h-[44px] sm:min-w-[32px] sm:min-h-[32px] flex items-center justify-center rounded-lg hover:bg-surface/60 transition-colors cursor-pointer focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-primary"
        >
          <X className="w-4 h-4" aria-hidden="true" />
        </button>
      </div>
    </div>
  );
};
