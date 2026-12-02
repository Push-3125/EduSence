export interface SubscriptionData {
  id?: string | null;
  plan_code: string;
  plan_name: string;
  status: string;
  starts_at?: string | null;
  ends_at?: string | null;
  is_active: boolean;
  days_remaining?: number;
}

export interface SubscriptionPlanData {
  code: string;
  name: string;
  price_vnd: number;
  duration_days?: number | null;
  is_active: boolean;
  request_limit_per_day: number;
  token_limit_per_day: number;
  question_gen_limit_per_day: number;
  max_file_mb: number;
  max_pages: number;
  max_courses?: number | null;
  features: Record<string, unknown>;
}

export interface SubscriptionResponse {
  success?: boolean;
  data: SubscriptionData;
  message?: string;
}

export interface SubscriptionHistoryResponse {
  success?: boolean;
  data: SubscriptionData[];
  message?: string;
}
