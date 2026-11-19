import type { SubscriptionData } from '../types';
import { requestData } from './httpClient';

export async function getCurrentSubscription(): Promise<SubscriptionData> {
  return requestData<SubscriptionData>('/api/v1/subscriptions/current', {
    method: 'GET',
  });
}

export async function listSubscriptionHistory(): Promise<SubscriptionData[]> {
  return requestData<SubscriptionData[]>('/api/v1/subscriptions/history', {
    method: 'GET',
  });
}

export async function cancelSubscription(): Promise<SubscriptionData> {
  return requestData<SubscriptionData>('/api/v1/subscriptions/cancel', {
    method: 'POST',
  });
}
