import type {
  CreatePaymentQRRequest,
  PaymentQRData,
  PaymentStatusData,
} from '../types';
import { requestData } from './httpClient';

export async function createPaymentQr(
  payload?: CreatePaymentQRRequest | null
): Promise<PaymentQRData> {
  return requestData<PaymentQRData>('/api/v1/payments/create-qr', {
    method: 'POST',
    body: payload ?? { plan_code: 'pro' },
  });
}

export async function getPaymentStatus(payment_id: string): Promise<PaymentStatusData> {
  return requestData<PaymentStatusData>(`/api/v1/payments/${payment_id}/status`, {
    method: 'GET',
  });
}
