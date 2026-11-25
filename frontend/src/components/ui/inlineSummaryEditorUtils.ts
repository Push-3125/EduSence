export const DEFAULT_MAX_SUMMARY_CHARS = 100_000;

export function normalizeSummaryDraft(raw: string): string {
  return raw.replace(/\r\n/g, '\n').replace(/\r/g, '\n').trim();
}

export function validateSummaryDraft(
  raw: string,
  maxChars: number = DEFAULT_MAX_SUMMARY_CHARS,
): string | null {
  const trimmed = normalizeSummaryDraft(raw);
  if (!trimmed) {
    return 'Nội dung tóm tắt không được để trống. Vui lòng nhập ít nhất một ký tự.';
  }
  if (trimmed.length > maxChars) {
    return `Nội dung tóm tắt không được vượt quá ${maxChars.toLocaleString('vi-VN')} ký tự.`;
  }
  return null;
}

export function buildSummaryDescribedBy(
  hintId: string,
  errorId: string,
  hasActiveError: boolean,
): string {
  return hasActiveError ? `${hintId} ${errorId}` : hintId;
}

export function shouldBlockImeShortcut(params: {
  isComposing: boolean;
  eventTimeStamp: number;
  lastCompositionEndAt: number | null;
}): boolean {
  if (params.isComposing) {
    return true;
  }
  if (
    params.lastCompositionEndAt !== null &&
    Math.abs(params.eventTimeStamp - params.lastCompositionEndAt) < 50
  ) {
    return true;
  }
  return false;
}

export function applyMarkdownWrap(params: {
  source: string;
  selectionStart: number;
  selectionEnd: number;
  prefix: string;
  suffix?: string;
  placeholder?: string;
}): {
  text: string;
  nextSelectionStart: number;
  nextSelectionEnd: number;
} {
  const suffix = params.suffix ?? '';
  const placeholder = params.placeholder ?? 'văn bản';
  const clampedStart = Math.max(0, Math.min(params.selectionStart, params.source.length));
  const clampedEnd = Math.max(clampedStart, Math.min(params.selectionEnd, params.source.length));
  const selected = params.source.slice(clampedStart, clampedEnd) || placeholder;
  const replacement = `${params.prefix}${selected}${suffix}`;
  const text =
    params.source.slice(0, clampedStart) + replacement + params.source.slice(clampedEnd);
  const nextSelectionStart = clampedStart + params.prefix.length;
  const nextSelectionEnd = nextSelectionStart + selected.length;
  return {
    text,
    nextSelectionStart,
    nextSelectionEnd,
  };
}
