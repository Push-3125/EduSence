export type ConfidenceLevel = 'high' | 'medium' | 'low';

export interface ConfidenceRagGateMeta {
  action?: 'refuse' | 'warn_low_confidence' | 'pass' | string;
  llm_called?: boolean;
  threshold_refuse?: number;
  threshold_warn_max?: number;
}

export interface ConfidenceBreakdown {
  version?: string;
  flow?: string;
  formula?: string;
  weights?: {
    retrieval?: number;
    grounding?: number;
  };
  embedding_model?: string;
  retrieval_score?: number | null;
  retrieval_detail?: {
    top1_similarity?: number;
    topk_mean_similarity?: number;
    retrieved_chunk_count?: number;
    effective_k?: number;
    source_chunk_ids?: string[];
    [key: string]: unknown;
  } | null;
  grounding_score?: number | null;
  grounding_detail?: {
    claim_count?: number;
    mean_claim_similarity?: number;
    min_claim_similarity?: number;
    max_claim_similarity?: number;
    weak_claim_count?: number;
    [key: string]: unknown;
  } | null;
  rag_gate?: ConfidenceRagGateMeta | null;
  [key: string]: unknown;
}

export interface ConfidenceBadgeMeta {
  level: ConfidenceLevel;
  variant: 'success' | 'warning' | 'danger';
  label: string;
  shortLabel: string;
  formattedPercent: string;
  formattedScore: string;
}

export const CONFIDENCE_HIGH_THRESHOLD = 0.75;
export const CONFIDENCE_MEDIUM_THRESHOLD = 0.5;
export const RAG_REFUSAL_THRESHOLD = 0.35;
export const RAG_WARNING_CEILING = 0.5;

export function classifyConfidenceLevel(
  score?: number | null,
  explicitLevel?: string | null,
): ConfidenceLevel | null {
  if (explicitLevel === 'high' || explicitLevel === 'medium' || explicitLevel === 'low') {
    return explicitLevel;
  }
  if (typeof score !== 'number' || Number.isNaN(score)) {
    return null;
  }
  const clamped = Math.max(0, Math.min(1, score));
  if (clamped >= CONFIDENCE_HIGH_THRESHOLD) return 'high';
  if (clamped >= CONFIDENCE_MEDIUM_THRESHOLD) return 'medium';
  return 'low';
}

export function getConfidenceBadgeMeta(
  score?: number | null,
  explicitLevel?: string | null,
): ConfidenceBadgeMeta | null {
  const level = classifyConfidenceLevel(score, explicitLevel);
  if (!level) return null;

  const hasNumericScore = typeof score === 'number' && !Number.isNaN(score);
  const clamped = hasNumericScore ? Math.max(0, Math.min(1, score as number)) : null;
  const formattedPercent = clamped !== null ? `${Math.round(clamped * 100)}%` : '';
  const formattedScore = clamped !== null ? clamped.toFixed(2) : '';

  if (level === 'high') {
    return {
      level: 'high',
      variant: 'success',
      label: formattedPercent ? `Độ tin cậy cao • ${formattedPercent}` : 'Độ tin cậy cao',
      shortLabel: 'Cao',
      formattedPercent,
      formattedScore,
    };
  }
  if (level === 'medium') {
    return {
      level: 'medium',
      variant: 'warning',
      label: formattedPercent ? `Độ tin cậy TB • ${formattedPercent}` : 'Độ tin cậy TB',
      shortLabel: 'Trung bình',
      formattedPercent,
      formattedScore,
    };
  }
  return {
    level: 'low',
    variant: 'danger',
    label: formattedPercent ? `Độ tin cậy thấp • ${formattedPercent}` : 'Độ tin cậy thấp',
    shortLabel: 'Thấp',
    formattedPercent,
    formattedScore,
  };
}

export function isRagRefusedMessage(message: {
  refused_due_to_low_retrieval?: boolean;
  model_name?: string | null;
  confidence_level?: string | null;
  confidence_score?: number | null;
  confidence_breakdown?: ConfidenceBreakdown | null;
}): boolean {
  if (message.refused_due_to_low_retrieval) return true;
  if (message.model_name === 'edusense-rag-retrieval') return true;
  return message.confidence_breakdown?.rag_gate?.action === 'refuse';
}

export function isRagLowConfidenceWarning(message: {
  low_confidence_warning?: boolean;
  refused_due_to_low_retrieval?: boolean;
  model_name?: string | null;
  confidence_level?: string | null;
  confidence_score?: number | null;
  confidence_breakdown?: ConfidenceBreakdown | null;
}): boolean {
  if (isRagRefusedMessage(message)) return false;
  if (message.low_confidence_warning) return true;
  const gateAction = message.confidence_breakdown?.rag_gate?.action;
  if (gateAction === 'warn_low_confidence') return true;
  const ret = message.confidence_breakdown?.retrieval_score;
  if (typeof ret === 'number' && ret >= RAG_REFUSAL_THRESHOLD && ret < RAG_WARNING_CEILING) {
    return true;
  }
  return false;
}
