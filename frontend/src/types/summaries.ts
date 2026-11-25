import type { SummaryScopeMode } from './courses';
import type { JobDTO } from './jobs';

export interface SummaryCreateRequest {
  summary_scope_mode?: SummaryScopeMode;
  chapter_id?: string | null;
  chapter_ids?: string[] | null;
}

export interface SummaryCreateQueryParams {
  async_mode?: boolean;
  summary_scope_mode?: SummaryScopeMode;
}

export interface SummaryUpdateRequest {
  content: string;
}

export interface SummaryDTO {
  id: string;
  document_id: string;
  user_id: string;
  summary_type: string;
  summary_scope_mode: SummaryScopeMode | string;
  content: string;
  is_edited: boolean;
  clo_ids?: string[];
  clo_codes?: string[];
  model_name?: string | null;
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
