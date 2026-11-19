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
