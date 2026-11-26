import type { ConfidenceBreakdown, ConfidenceLevel } from '../utils/confidence';
import type { JobDTO } from './jobs';

export type SummaryScopeMode = 'chapter_current' | 'chapter_cluster' | 'document_outline';

export interface SummaryCreateRequest {
  scope_mode?: SummaryScopeMode;
  chapter_id?: string | null;
  chapter_ids?: string[] | null;
  overwrite_edited?: boolean;
  summary_type?: string | null;
}

export interface SummaryUpdateRequest {
  content: string;
}

export interface SummaryCreateQueryParams {
  async_mode?: boolean;
  scope_mode?: SummaryScopeMode;
  chapter_id?: string;
  overwrite_edited?: boolean;
  summary_type?: string;
}

export interface SummaryDTO {
  id: string;
  document_id?: string | null;
  course_id?: string | null;
  user_id: string;
  summary_type: string;
  scope_mode?: SummaryScopeMode | string;
  chapter_id?: string | null;
  chapter_ids?: string[];
  scope_key?: string;
  content: string;
  is_edited?: boolean;
  model_name?: string | null;
  confidence_score?: number | null;
  confidence_level?: ConfidenceLevel | string | null;
  confidence_breakdown?: ConfidenceBreakdown | null;
  created_at: string;
  updated_at: string;
}

export interface SummaryResponse {
  success?: boolean;
  data: SummaryDTO;
  message?: string;
}

export interface SummaryListResponse {
  success?: boolean;
  data: SummaryDTO[];
  message?: string;
}

export interface DeleteSummaryResponse {
  success?: boolean;
  data?: Record<string, unknown> | null;
  message?: string;
}

export type SummaryOrJobData = SummaryDTO | JobDTO;
