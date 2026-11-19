export interface CreatePaymentQRRequest {
  plan_code?: string;
}

export interface PaymentQRData {
  payment_id: string;
  reference_code: string;
  amount_vnd: number;
  qr_url: string;
  account_number: string;
  bank_name: string;
  status: string;
}

export interface PaymentStatusData {
  payment_id: string;
  reference_code: string;
  amount_vnd: number;
  status: string;
  paid_at?: string | null;
  plan_code?: string;
}

export interface WebhookResultData {
  processed: boolean;
  status?: string | null;
  outcome?: string | null;
}

export interface PaymentQRResponse {
  success?: boolean;
  data: PaymentQRData;
  message?: string;
}

export interface PaymentStatusResponse {
  success?: boolean;
  data: PaymentStatusData;
  message?: string;
}

export interface WebhookResponse {
  success?: boolean;
  data: WebhookResultData;
  message?: string;
}
