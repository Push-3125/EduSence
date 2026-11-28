export interface JobDTO {
  id: string;
  user_id?: string | null;
  job_type?: string;
  status: string;
  progress_percent?: number;
  completed_batches?: number;
  total_batches?: number;
  current_stage?: string;
  result_payload?: Record<string, unknown> | null;
  error_code?: string | null;
  error_message?: string | null;
  queued_at?: string | null;
  started_at?: string | null;
  completed_at?: string | null;
}

export interface JobResponse {
  success?: boolean;
  data: JobDTO;
  message?: string;
}

export interface JobStatusResponse {
  success?: boolean;
  data: JobDTO;
  message?: string;
}
