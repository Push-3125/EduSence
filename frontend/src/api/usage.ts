import { requestData } from './httpClient';

export interface FeatureUsageItem {
  feature: string;
  total_requests: number;
  prompt_tokens: number;
  completion_tokens: number;
  total_tokens: number;
  estimated_cost: number;
}

export interface ProviderUsageItem {
  provider: string;
  total_requests: number;
  total_tokens: number;
  estimated_cost: number;
}

export interface UsageSummaryData {
  window_days: number;
  total_requests: number;
  total_prompt_tokens: number;
  total_completion_tokens: number;
  total_tokens: number;
  estimated_cost: number;
  daily_tokens_used: number;
  daily_token_budget: number;
  by_feature: FeatureUsageItem[];
  by_provider: ProviderUsageItem[];
}

export async function getUsageSummary(days = 30): Promise<UsageSummaryData> {
  return requestData<UsageSummaryData>('/api/v1/usage/summary', {
    method: 'GET',
    query: { days },
  });
}
