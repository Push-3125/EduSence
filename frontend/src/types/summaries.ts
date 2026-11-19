import type { JobDTO } from './jobs';

export interface SummaryCreateRequest {
  summary_type?: string | null;
}

export interface SummaryCreateQueryParams {
  async_mode?: boolean;
  summary_type?: string;
}

export interface SummaryDTO {
  id: string;
  document_id: string;
  user_id: string;
  summary_type: string;
  content: string;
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
