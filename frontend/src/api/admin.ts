import type {
  AdminAILogsQueryParams,
  AdminUserListQueryParams,
  AIAnalyticsData,
  AITelemetryLogData,
  OverrideStudentPlanRequest,
  PaginatedResult,
  PaginationMeta,
  QuotaPolicyData,
  StudentDetailData,
  StudentListItemData,
  SystemJobsData,
  SystemOverviewData,
  SystemStorageData,
  TopStorageUserData,
  TopUserItemData,
  UpdateQuotaPolicyRequest,
  UpdateStudentStatusRequest,
} from '../types';
import { requestData, requestDataWithMeta } from './httpClient';

export async function listStudents(
  params?: AdminUserListQueryParams
): Promise<PaginatedResult<StudentListItemData[], PaginationMeta>> {
  return requestDataWithMeta<StudentListItemData[], PaginationMeta>('/api/v1/admin/users', {
    method: 'GET',
    query: {
      page: params?.page ?? 1,
      page_size: params?.page_size ?? 20,
      search: params?.search,
      is_active: params?.is_active,
      plan_code: params?.plan_code,
    },
  });
}

export async function getStudentDetail(user_id: string): Promise<StudentDetailData> {
  return requestData<StudentDetailData>(`/api/v1/admin/users/${user_id}`, {
    method: 'GET',
  });
}

export async function updateStudentStatus(
  user_id: string,
  payload: UpdateStudentStatusRequest
): Promise<StudentDetailData> {
  return requestData<StudentDetailData>(`/api/v1/admin/users/${user_id}/status`, {
    method: 'PATCH',
    body: payload,
  });
}

export async function overrideStudentPlan(
  user_id: string,
  payload: OverrideStudentPlanRequest
): Promise<StudentDetailData> {
  return requestData<StudentDetailData>(`/api/v1/admin/users/${user_id}/plan`, {
    method: 'PATCH',
    body: payload,
  });
}

export async function listQuotaPolicies(): Promise<QuotaPolicyData[]> {
  return requestData<QuotaPolicyData[]>('/api/v1/admin/ai/quotas', {
    method: 'GET',
  });
}

export async function updateQuotaPolicy(
  plan_code: string,
  payload: UpdateQuotaPolicyRequest
): Promise<QuotaPolicyData> {
  return requestData<QuotaPolicyData>(`/api/v1/admin/ai/quotas/${plan_code}`, {
    method: 'PATCH',
    body: payload,
  });
}

export async function listQuotaPoliciesAlias(): Promise<QuotaPolicyData[]> {
  return requestData<QuotaPolicyData[]>('/api/v1/admin/quotas', {
    method: 'GET',
  });
}

export async function updateQuotaPolicyAlias(
  plan_code: string,
  payload: UpdateQuotaPolicyRequest
): Promise<QuotaPolicyData> {
  return requestData<QuotaPolicyData>(`/api/v1/admin/quotas/${plan_code}`, {
    method: 'PATCH',
    body: payload,
  });
}

export async function getAiAnalytics(params?: {
  days?: number;
}): Promise<PaginatedResult<AIAnalyticsData, Record<string, unknown> | null>> {
  return requestDataWithMeta<AIAnalyticsData, Record<string, unknown> | null>(
    '/api/v1/admin/ai/analytics',
    {
      method: 'GET',
      query: { days: params?.days ?? 30 },
    }
  );
}

export async function getTopAiUsers(params?: {
  limit?: number;
  days?: number;
}): Promise<PaginatedResult<TopUserItemData[], Record<string, unknown> | null>> {
  return requestDataWithMeta<TopUserItemData[], Record<string, unknown> | null>(
    '/api/v1/admin/ai/top-users',
    {
      method: 'GET',
      query: {
        limit: params?.limit ?? 10,
        days: params?.days ?? 30,
      },
    }
  );
}

export async function getAiTelemetryLogs(
  params?: AdminAILogsQueryParams
): Promise<PaginatedResult<AITelemetryLogData[], PaginationMeta>> {
  return requestDataWithMeta<AITelemetryLogData[], PaginationMeta>('/api/v1/admin/ai/logs', {
    method: 'GET',
    query: {
      page: params?.page ?? 1,
      page_size: params?.page_size ?? 50,
      feature: params?.feature,
      status: params?.status,
      request_status: params?.request_status,
      confidence_level: params?.confidence_level,
      user_id: params?.user_id,
    },
  });
}

export async function getSystemOverview(): Promise<
  PaginatedResult<SystemOverviewData, Record<string, unknown> | null>
> {
  return requestDataWithMeta<SystemOverviewData, Record<string, unknown> | null>(
    '/api/v1/admin/system/overview',
    {
      method: 'GET',
    }
  );
}

export async function getSystemStorage(): Promise<
  PaginatedResult<SystemStorageData, Record<string, unknown> | null>
> {
  return requestDataWithMeta<SystemStorageData, Record<string, unknown> | null>(
    '/api/v1/admin/system/storage',
    {
      method: 'GET',
    }
  );
}

export async function getTopStorageUsers(params?: {
  limit?: number;
}): Promise<PaginatedResult<TopStorageUserData[], Record<string, unknown> | null>> {
  return requestDataWithMeta<TopStorageUserData[], Record<string, unknown> | null>(
    '/api/v1/admin/system/storage/top-users',
    {
      method: 'GET',
      query: { limit: params?.limit ?? 10 },
    }
  );
}

export async function getSystemJobs(params?: {
  days?: number;
}): Promise<PaginatedResult<SystemJobsData, Record<string, unknown> | null>> {
  return requestDataWithMeta<SystemJobsData, Record<string, unknown> | null>(
    '/api/v1/admin/system/jobs',
    {
      method: 'GET',
      query: { days: params?.days ?? 30 },
    }
  );
}
