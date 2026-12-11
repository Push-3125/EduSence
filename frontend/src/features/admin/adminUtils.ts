import type { QuotaPolicyData, UpdateQuotaPolicyRequest } from '../../types/admin';

export interface QuotaDraftStrings {
  request_limit_per_day: string;
  token_limit_per_day: string;
  warning_threshold_percent: string;
}

export interface QuotaValidationResult {
  valid: boolean;
  errors: {
    request_limit_per_day?: string;
    token_limit_per_day?: string;
    warning_threshold_percent?: string;
  };
  payload: UpdateQuotaPolicyRequest | null;
}

const FEATURE_LABELS: Record<string, string> = {
  rag_chat: 'Hỏi đáp tài liệu (RAG)',
  rag: 'Hỏi đáp tài liệu (RAG)',
  question_generation: 'Tạo bộ câu hỏi AI',
  document_summarization: 'Tóm tắt tài liệu',
  essay_grading: 'Chấm bài tự luận AI',
  study_plan: 'Lập kế hoạch học tập',
  study_plan_generation: 'Lập kế hoạch học tập',
};

const LOG_STATUS_LABELS: Record<string, string> = {
  success: 'Thành công',
  failed: 'Thất bại',
};

export function formatTokens(tokens: number): string {
  if (!Number.isFinite(tokens) || tokens <= 0) return '0';
  if (tokens < 1000) return String(Math.round(tokens));
  if (tokens < 1_000_000) {
    return `${(tokens / 1000).toFixed(1).replace(/\.0$/, '')}k`;
  }
  return `${(tokens / 1_000_000).toFixed(2).replace(/\.?0+$/, '')}M`;
}

export function formatBytes(bytes: number): string {
  if (!Number.isFinite(bytes) || bytes <= 0) return '0 B';
  if (bytes < 1024) return `${Math.round(bytes)} B`;
  if (bytes < 1024 * 1024) return `${(bytes / 1024).toFixed(1)} KB`;
  if (bytes < 1024 * 1024 * 1024) return `${(bytes / (1024 * 1024)).toFixed(1)} MB`;
  return `${(bytes / (1024 * 1024 * 1024)).toFixed(2)} GB`;
}

export function formatFeatureLabel(feature: string): string {
  const key = feature.trim().toLowerCase();
  return FEATURE_LABELS[key] || feature.replace(/_/g, ' ');
}

export function formatLogStatusLabel(status: string): string {
  const key = status.trim().toLowerCase();
  return LOG_STATUS_LABELS[key] || status;
}

export function toQuotaDraftStrings(policy: QuotaPolicyData): QuotaDraftStrings {
  return {
    request_limit_per_day: String(policy.request_limit_per_day),
    token_limit_per_day:
      policy.token_limit_per_day !== null && policy.token_limit_per_day !== undefined
        ? String(policy.token_limit_per_day)
        : '',
    warning_threshold_percent: String(policy.warning_threshold_percent),
  };
}

export function isQuotaDraftDirty(
  draft: QuotaDraftStrings | undefined,
  original: QuotaPolicyData | undefined,
): boolean {
  if (!draft || !original) return false;
  const orig = toQuotaDraftStrings(original);
  return (
    draft.request_limit_per_day.trim() !== orig.request_limit_per_day ||
    draft.token_limit_per_day.trim() !== orig.token_limit_per_day ||
    draft.warning_threshold_percent.trim() !== orig.warning_threshold_percent
  );
}

export function validateQuotaDraft(draft: QuotaDraftStrings): QuotaValidationResult {
  const errors: QuotaValidationResult['errors'] = {};

  const reqRaw = draft.request_limit_per_day.trim();
  const reqVal = Number(reqRaw);
  if (!reqRaw || !Number.isInteger(reqVal) || reqVal < 1) {
    errors.request_limit_per_day = 'Nhập số nguyên tối thiểu 1 lượt/ngày.';
  }

  const tokRaw = draft.token_limit_per_day.trim();
  let tokVal: number | null = null;
  if (tokRaw !== '') {
    const parsedTok = Number(tokRaw);
    if (!Number.isInteger(parsedTok) || parsedTok < 1000) {
      errors.token_limit_per_day = 'Nhập từ 1.000 token trở lên hoặc để trống nếu không giới hạn.';
    } else {
      tokVal = parsedTok;
    }
  }

  const warnRaw = draft.warning_threshold_percent.trim();
  const warnVal = Number(warnRaw);
  if (!warnRaw || !Number.isInteger(warnVal) || warnVal < 10 || warnVal > 100) {
    errors.warning_threshold_percent = 'Ngưỡng cảnh báo phải là số nguyên từ 10 đến 100%.';
  }

  const valid = Object.keys(errors).length === 0;
  return {
    valid,
    errors,
    payload: valid
      ? {
          request_limit_per_day: reqVal,
          token_limit_per_day: tokVal,
          warning_threshold_percent: warnVal,
        }
      : null,
  };
}
