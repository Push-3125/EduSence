import type { SummaryDTO, SummaryScopeMode } from '../../types';

export interface ScopeModeOption {
  value: SummaryScopeMode;
  label: string;
  badge: string;
  description: string;
}

export const DEFAULT_PROGRESS_SCOPE_MODE: SummaryScopeMode = 'chapter_current';

export const FIXED_OUTPUT_FORMAT_LABEL =
  'Định dạng cố định: Chi tiết • Trọng tâm ôn tập (Thi, Kiểm tra)';

export const PROGRESS_SCOPE_OPTIONS: readonly ScopeModeOption[] = [
  {
    value: 'chapter_current',
    label: 'Tóm tắt chương hiện tại',
    badge: 'Mặc định',
    description:
      'Chỉ đọc các đoạn văn bản thuộc riêng chương đang chọn. Mỗi chương giữ đúng 1 bản tóm tắt hiện hành.',
  },
  {
    value: 'chapter_cluster',
    label: 'Tổng hợp cụm chương đã học',
    badge: '0 Raw PDF',
    description:
      'Tái sử dụng trực tiếp các bản tóm tắt chương sẵn có (ưu tiên bản đã chỉnh sửa thủ công), không đọc lại PDF gốc.',
  },
  {
    value: 'document_outline',
    label: 'Tổng quan khung tài liệu',
    badge: 'Mục lục & Mở đầu',
    description:
      'Chỉ đọc mục lục, hệ thống tiêu đề lớn và đoạn mở đầu để dựng khung kiến thức ôn tập tổng quan.',
  },
] as const;

export function isChapterSummarized(
  chapter?: { status?: string | null; detailed_summary?: string | null } | null,
): boolean {
  if (!chapter) return false;
  const st = (chapter.status || 'ready').toLowerCase();
  if (st === 'pending' || st === 'generating' || st === 'failed') {
    return false;
  }
  if (typeof chapter.detailed_summary === 'string') {
    return chapter.detailed_summary.trim().length > 0;
  }
  return true;
}

export function getChapterProgressBadge(chapter?: {
  status?: string | null;
  is_edited?: boolean | null;
  detailed_summary?: string | null;
} | null): {
  label: string;
  variant: 'success' | 'lavender' | 'neutral' | 'warning';
} {
  if (chapter?.is_edited) {
    return { label: 'Đã chỉnh sửa', variant: 'success' };
  }
  if (isChapterSummarized(chapter)) {
    return { label: 'Đã tóm tắt', variant: 'lavender' };
  }
  return { label: 'Chưa tóm tắt', variant: 'neutral' };
}

export function shouldConfirmOverwriteEdited(
  target?: { is_edited?: boolean | null } | null,
): boolean {
  return Boolean(target?.is_edited);
}

export function validateClusterSelection(
  selectedChapterIds: readonly string[],
  chapters: ReadonlyArray<{
    id: string;
    status?: string | null;
    detailed_summary?: string | null;
  }>,
): { valid: boolean; reason: string | null } {
  const uniqueIds = Array.from(new Set(selectedChapterIds.filter(Boolean)));
  if (uniqueIds.length < 2) {
    return {
      valid: false,
      reason: 'Hãy chọn tối thiểu 2 chương đã có bản tóm tắt để tổng hợp liên kết kiến thức.',
    };
  }
  const byId = new Map(chapters.map((ch) => [ch.id, ch]));
  for (const id of uniqueIds) {
    const ch = byId.get(id);
    if (!ch || !isChapterSummarized(ch)) {
      return {
        valid: false,
        reason: 'Chỉ có thể tổng hợp các chương đã có bản tóm tắt. Vui lòng tóm tắt từng chương trước.',
      };
    }
  }
  return { valid: true, reason: null };
}

export function findMatchingClusterSummary(
  summaries: readonly SummaryDTO[],
  selectedChapterIds: readonly string[],
): SummaryDTO | null {
  const targetSorted = Array.from(new Set(selectedChapterIds.filter(Boolean))).sort().join(',');
  if (!targetSorted) return null;
  for (const item of summaries) {
    if (item.scope_mode !== 'chapter_cluster') continue;
    const itemSorted = Array.from(new Set((item.chapter_ids ?? []).filter(Boolean)))
      .sort()
      .join(',');
    if (itemSorted === targetSorted) {
      return item;
    }
  }
  return null;
}

export function findMatchingOutlineSummary(
  summaries: readonly SummaryDTO[],
  documentId?: string | null,
): SummaryDTO | null {
  for (const item of summaries) {
    if (item.scope_mode !== 'document_outline') continue;
    if (documentId) {
      if (item.document_id === documentId || item.scope_key === `outline:doc:${documentId}`) {
        return item;
      }
    } else if (!item.document_id || item.scope_key?.startsWith('outline:course:')) {
      return item;
    }
  }
  return null;
}

export function getNextRovingTabIndex(
  currentIndex: number,
  total: number,
  key: string,
): number | null {
  if (total <= 0) return null;
  if (key === 'ArrowRight') {
    return (currentIndex + 1) % total;
  }
  if (key === 'ArrowLeft') {
    return (currentIndex - 1 + total) % total;
  }
  if (key === 'Home') {
    return 0;
  }
  if (key === 'End') {
    return total - 1;
  }
  return null;
}
