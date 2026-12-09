const FEATURE_LABELS: Record<string, string> = {
  chat: 'Chat hỏi đáp',
  rag: 'Hỏi đáp giáo trình (RAG)',
  grading: 'Chấm bài',
  chapter_summary: 'Tóm tắt chương',
  course_summary: 'Tóm tắt môn học',
  document_summary: 'Tóm tắt tài liệu',
  chapter_toc_split: 'Tách chương từ mục lục',
  question_generation_custom: 'Sinh đề tùy chỉnh',
  question_generation: 'Sinh câu hỏi',
  study_plan: 'Kế hoạch học tập',
  clo_extract: 'Trích xuất CLO',
};

export function formatFeatureLabel(feature: string): string {
  return FEATURE_LABELS[feature] ?? feature.replace(/_/g, ' ');
}

export function formatTokenCount(value: number): string {
  const safe = Number.isFinite(value) ? Math.max(0, Math.round(value)) : 0;
  return safe.toLocaleString('vi-VN');
}

export function formatUsdCost(value: number): string {
  const safe = Number.isFinite(value) ? Math.max(0, value) : 0;
  if (safe === 0) return '$0.00';
  if (safe < 0.01) return `$${safe.toFixed(4)}`;
  return `$${safe.toFixed(2)}`;
}

/** Percent of daily budget consumed, clamped to 0..100; 0 when budget is invalid. */
export function computeBudgetPercent(used: number, budget: number): number {
  if (!Number.isFinite(used) || !Number.isFinite(budget) || budget <= 0) return 0;
  return Math.min(100, Math.max(0, Math.round((used / budget) * 100)));
}

export function budgetBarTone(percent: number): 'success' | 'warning' | 'error' {
  if (percent >= 90) return 'error';
  if (percent >= 70) return 'warning';
  return 'success';
}
