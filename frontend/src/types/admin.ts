import type { ConfidenceBreakdown, ConfidenceLevel } from '../utils/confidence';
import type { PaginationMeta } from './common';

export interface StudentListItemData {
  id: string;
  email: string;
  full_name: string;
  display_name?: string | null;
  avatar_url?: string | null;
  is_active: boolean;
  is_email_verified: boolean;
  current_plan_code: string;
  roles: string[];
  university?: string | null;
  major?: string | null;
  created_at: string;
  last_login_at?: string | null;
}

export interface StudentProfileData {
  id?: string | null;
  user_id: string;
  full_name: string;
  display_name?: string | null;
  avatar_url?: string | null;
  phone_number?: string | null;
  university?: string | null;
  major?: string | null;
  academic_year?: number | null;
  created_at?: string | null;
  updated_at?: string | null;
}

export interface StudentSubscriptionData {
  id?: string | null;
  plan_code: string;
  plan_name: string;
  status: string;
  starts_at?: string | null;
  ends_at?: string | null;
  is_active: boolean;
  days_remaining?: number;
}

export interface StudentDetailData {
  id: string;
  email: string;
  full_name: string;
  display_name?: string | null;
  avatar_url?: string | null;
  is_active: boolean;
  is_email_verified: boolean;
  current_plan_code: string;
  roles: string[];
  created_at: string;
  updated_at: string;
  last_login_at?: string | null;
  profile?: StudentProfileData | null;
  subscription?: StudentSubscriptionData | null;
}

export interface UpdateStudentStatusRequest {
  is_active: boolean;
  reason: string;
}

export interface OverrideStudentPlanRequest {
  plan_code: string;
  duration_days?: number | null;
  reason?: string;
}

export interface AdminUserListQueryParams {
  page?: number;
  page_size?: number;
  search?: string | null;
  is_active?: boolean | null;
  plan_code?: string | null;
}

export interface QuotaPolicyData {
  id: string;
  plan_id: string;
  plan_code: string;
  plan_name: string;
  request_limit_per_day: number;
  token_limit_per_day?: number | null;
  warning_threshold_percent: number;
  updated_by?: string | null;
  updater_email?: string | null;
  created_at: string;
  updated_at: string;
}

export interface UpdateQuotaPolicyRequest {
  request_limit_per_day: number;
  token_limit_per_day?: number | null;
  warning_threshold_percent?: number;
}

export interface FeatureAnalyticsData {
  feature: string;
  total_requests: number;
  prompt_tokens: number;
  completion_tokens: number;
  total_tokens: number;
  estimated_cost: number;
  average_latency_ms: number;
  average_confidence_score?: number | null;
}

export interface ModelAnalyticsData {
  model_name: string;
  total_requests: number;
  prompt_tokens: number;
  completion_tokens: number;
  total_tokens: number;
  estimated_cost: number;
}

export interface StatusAnalyticsData {
  request_status: string;
  total_requests: number;
}

export interface AIAnalyticsData {
  total_requests: number;
  prompt_tokens: number;
  completion_tokens: number;
  total_tokens: number;
  estimated_cost: number;
  average_latency_ms: number;
  by_feature: FeatureAnalyticsData[];
  by_model: ModelAnalyticsData[];
  by_status: StatusAnalyticsData[];
}

export interface TopUserItemData {
  user_id: string;
  email: string;
  full_name: string;
  total_requests: number;
  prompt_tokens: number;
  completion_tokens: number;
  total_tokens: number;
  estimated_cost: number;
}

export interface AITelemetryLogData {
  id: string;
  user_id: string;
  conversation_id?: string | null;
  message_id?: string | null;
  feature: string;
  provider: string;
  model_name: string;
  prompt_tokens: number;
  completion_tokens: number;
  total_tokens: number;
  estimated_cost: number;
  latency_ms?: number | null;
  request_status: string;
  error_message?: string | null;
  confidence_score?: number | null;
  confidence_level?: ConfidenceLevel | string | null;
  confidence_breakdown?: ConfidenceBreakdown | null;
  created_at: string;
}

export interface AdminAILogsQueryParams {
  page?: number;
  page_size?: number;
  feature?: string | null;
  status?: string | null;
  request_status?: string | null;
  user_id?: string | null;
  confidence_level?: ConfidenceLevel | string | null;
}

export interface SystemOverviewData {
  total_users: number;
  active_users: number;
  total_documents: number;
  total_bytes: number;
  total_chunks: number;
  embedded_chunks: number;
  total_ai_requests: number;
  total_jobs: number;
}

export interface StorageMimeTypeData {
  mime_type: string;
  count: number;
  total_bytes: number;
}

export interface StorageStatusData {
  status: string;
  count: number;
}

export interface SystemStorageData {
  total_documents: number;
  total_bytes: number;
  average_bytes: number;
  total_chunks: number;
  embedded_chunks: number;
  by_mime_type: StorageMimeTypeData[];
  by_status: StorageStatusData[];
}

export interface TopStorageUserData {
  user_id: string;
  email: string;
  full_name: string;
  document_count: number;
  total_bytes: number;
}

export interface JobTaskTypeData {
  task_type: string;
  count: number;
}

export interface JobStatusData {
  status: string;
  count: number;
}

export interface SystemJobsData {
  days: number;
  total_jobs: number;
  completed_jobs: number;
  failed_jobs: number;
  running_jobs: number;
  queued_jobs: number;
  cancelled_jobs: number;
  failure_rate: number;
  worker_status: string;
  by_task_type: JobTaskTypeData[];
  by_status: JobStatusData[];
}

export interface StudentListResponse {
  success?: boolean;
  data: StudentListItemData[];
  meta: PaginationMeta;
  message?: string;
}

export interface StudentDetailResponse {
  success?: boolean;
  data: StudentDetailData;
  message?: string;
}

export interface QuotaPolicyListResponse {
  success?: boolean;
  data: QuotaPolicyData[];
  message?: string;
}

export interface QuotaPolicySingleResponse {
  success?: boolean;
  data: QuotaPolicyData;
  message?: string;
}

export interface AIAnalyticsResponse {
  success?: boolean;
  data: AIAnalyticsData;
  meta?: Record<string, unknown> | null;
  message?: string;
}

export interface TopUsersResponse {
  success?: boolean;
  data: TopUserItemData[];
  meta?: Record<string, unknown> | null;
  message?: string;
}

export interface AITelemetryLogsResponse {
  success?: boolean;
  data: AITelemetryLogData[];
  meta: PaginationMeta;
  message?: string;
}

export interface SystemOverviewResponse {
  success?: boolean;
  data: SystemOverviewData;
  meta?: Record<string, unknown>;
  message?: string;
}

export interface SystemStorageResponse {
  success?: boolean;
  data: SystemStorageData;
  meta?: Record<string, unknown>;
  message?: string;
}

export interface TopStorageUsersResponse {
  success?: boolean;
  data: TopStorageUserData[];
  meta?: Record<string, unknown>;
  message?: string;
}

export interface SystemJobsResponse {
  success?: boolean;
  data: SystemJobsData;
  meta?: Record<string, unknown>;
  message?: string;
}
