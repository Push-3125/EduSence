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
