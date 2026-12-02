import type { SubscriptionData, SubscriptionPlanData } from '../types';
import { requestData } from './httpClient';

export async function getSubscriptionPlans(): Promise<SubscriptionPlanData[]> {
  return requestData<SubscriptionPlanData[]>('/api/v1/subscriptions/plans', {
    method: 'GET',
    requiresAuth: false,
  });
}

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
