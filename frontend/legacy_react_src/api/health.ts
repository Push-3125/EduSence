import type { HealthLivenessResponse, HealthReadinessResponse } from '../types';
import { requestEnvelope } from './httpClient';

export async function healthLiveness(): Promise<HealthLivenessResponse> {
  return requestEnvelope<HealthLivenessResponse>('/health', {
    method: 'GET',
    requiresAuth: false,
    skipAuthRefresh: true,
  });
}

export async function healthReadiness(): Promise<HealthReadinessResponse> {
  return requestEnvelope<HealthReadinessResponse>('/health/ready', {
    method: 'GET',
    requiresAuth: false,
    skipAuthRefresh: true,
  });
}
