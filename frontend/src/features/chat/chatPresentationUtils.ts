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

export interface ConfidenceBadgeMeta {
  level: 'high' | 'medium' | 'low';
  label: string;
  scoreLabel: string | null;
  className: string;
}

export interface RagGateBannerMeta {
  gateDecision: 'caution' | 'abstain';
  title: string;
  description: string;
  containerClassName: string;
}

export function getConfidenceBadgeMeta(
  confidenceLevel?: string | null,
  confidenceScore?: number | null,
  gateDecision?: string | null,
): ConfidenceBadgeMeta | null {
  const hasScore = typeof confidenceScore === 'number' && Number.isFinite(confidenceScore);
  const normalizedLevel =
    gateDecision === 'abstain' || gateDecision === 'caution'
      ? 'low'
      : confidenceLevel === 'high' || confidenceLevel === 'medium' || confidenceLevel === 'low'
        ? confidenceLevel
        : hasScore
          ? confidenceScore >= 0.75
            ? 'high'
            : confidenceScore >= 0.5
              ? 'medium'
              : 'low'
          : null;

  if (!normalizedLevel) return null;

  const scoreLabel = hasScore
    ? `${Math.round(Math.max(0, Math.min(1, confidenceScore)) * 100)}%`
    : null;

  if (normalizedLevel === 'high') {
    return {
      level: 'high',
      label: 'Độ tin cậy cao',
      scoreLabel,
      className: 'bg-success-container text-on-success-container border border-success-border',
    };
  }
  if (normalizedLevel === 'medium') {
    return {
      level: 'medium',
      label: 'Độ tin cậy trung bình',
      scoreLabel,
      className: 'bg-warning-container text-on-warning-container border border-warning-border',
    };
  }
  return {
    level: 'low',
    label: gateDecision === 'abstain' ? 'Không đủ căn cứ tài liệu' : 'Độ tin cậy thấp',
    scoreLabel,
    className: 'bg-error-container text-on-error-container border border-error-border',
  };
}

export function getRagGateBannerMeta(
  gateDecision?: string | null,
  isDegraded = false,
): RagGateBannerMeta | null {
  if (isDegraded) return null;

  if (gateDecision === 'caution') {
    return {
      gateDecision: 'caution',
      title: 'Cảnh báo độ tin cậy thấp — Cần đối chiếu tài liệu gốc',
      description:
        'Độ liên quan với tài liệu môn học còn thấp. Hãy đối chiếu kỹ các đoạn trích dẫn bên dưới trước khi sử dụng.',
      containerClassName: 'bg-error-container text-on-error-container border border-error-border',
    };
  }

  if (gateDecision === 'abstain') {
    return {
      gateDecision: 'abstain',
      title: 'Chưa đủ căn cứ trong tài liệu để trả lời',
      description:
        'Câu hỏi chưa khớp rõ với tài liệu đã chọn. Bạn có thể mở rộng phạm vi tài liệu hoặc hỏi cụ thể hơn theo nội dung môn học.',
      containerClassName: 'bg-error-container text-on-error-container border border-error-border',
    };
  }

  return null;
}

export function getProviderBadgeMeta(
  provider?: string | null,
  modelName?: string | null,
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
      label: 'Trợ lý AI',
      className: 'bg-surface-container text-text-secondary border border-border',
    };
  }
  return null;
}

export function getDegradationBannerMeta(
  notice: DegradationNoticeState,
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

export function buildChatScopePath(courseId?: string | null): string {
  if (courseId && courseId !== 'all') {
    const params = new URLSearchParams({ course_id: courseId });
    return `/chat?${params.toString()}`;
  }
  return '/chat';
}
