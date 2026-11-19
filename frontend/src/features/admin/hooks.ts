import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import * as adminApi from '../../api/admin';
import type {
  AdminAILogsQueryParams,
  AdminUserListQueryParams,
  OverrideStudentPlanRequest,
  UpdateQuotaPolicyRequest,
  UpdateStudentStatusRequest,
} from '../../types/admin';

// --- Admin Users ---

export function useAdminStudents(params?: AdminUserListQueryParams) {
  return useQuery({
    queryKey: ['admin', 'users', 'list', params],
    queryFn: () => adminApi.listStudents(params),
  });
}

export function useAdminStudentDetail(userId: string | null) {
  return useQuery({
    queryKey: ['admin', 'users', 'detail', userId],
    queryFn: () => adminApi.getStudentDetail(userId!),
    enabled: Boolean(userId),
  });
}

export function useUpdateStudentStatus() {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: ({
      userId,
      payload,
    }: {
      userId: string;
      payload: UpdateStudentStatusRequest;
    }) => adminApi.updateStudentStatus(userId, payload),
    onSuccess: (_data, variables) => {
      queryClient.invalidateQueries({ queryKey: ['admin', 'users'] });
      queryClient.invalidateQueries({
        queryKey: ['admin', 'users', 'detail', variables.userId],
      });
    },
  });
}

export function useOverrideStudentPlan() {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: ({
      userId,
      payload,
    }: {
      userId: string;
      payload: OverrideStudentPlanRequest;
    }) => adminApi.overrideStudentPlan(userId, payload),
    onSuccess: (_data, variables) => {
      queryClient.invalidateQueries({ queryKey: ['admin', 'users'] });
      queryClient.invalidateQueries({
        queryKey: ['admin', 'users', 'detail', variables.userId],
      });
    },
  });
}

// --- Admin Quotas & AI Quotas ---

export function useQuotaPolicies() {
  return useQuery({
    queryKey: ['admin', 'quotas', 'ai'],
    queryFn: () => adminApi.listQuotaPolicies(),
  });
}

export function useQuotaPoliciesAlias() {
  return useQuery({
    queryKey: ['admin', 'quotas', 'alias'],
    queryFn: () => adminApi.listQuotaPoliciesAlias(),
  });
}

export function useUpdateQuotaPolicy() {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: ({
      planCode,
      payload,
    }: {
      planCode: string;
      payload: UpdateQuotaPolicyRequest;
    }) => adminApi.updateQuotaPolicy(planCode, payload),
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: ['admin', 'quotas'] });
    },
  });
}

export function useUpdateQuotaPolicyAlias() {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: ({
      planCode,
      payload,
    }: {
      planCode: string;
      payload: UpdateQuotaPolicyRequest;
    }) => adminApi.updateQuotaPolicyAlias(planCode, payload),
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: ['admin', 'quotas'] });
    },
  });
}

// --- Admin System & AI Analytics / Telemetry ---

export function useSystemOverview() {
  return useQuery({
    queryKey: ['admin', 'system', 'overview'],
    queryFn: async () => {
      const res = await adminApi.getSystemOverview();
      return res.data;
    },
  });
}

export function useSystemStorage() {
  return useQuery({
    queryKey: ['admin', 'system', 'storage'],
    queryFn: async () => {
      const res = await adminApi.getSystemStorage();
      return res.data;
    },
  });
}

export function useTopStorageUsers(params?: { limit?: number }) {
  return useQuery({
    queryKey: ['admin', 'system', 'storage', 'top-users', params],
    queryFn: async () => {
      const res = await adminApi.getTopStorageUsers(params);
      return res.data;
    },
  });
}

export function useSystemJobs(params?: { days?: number }) {
  return useQuery({
    queryKey: ['admin', 'system', 'jobs', params],
    queryFn: async () => {
      const res = await adminApi.getSystemJobs(params);
      return res.data;
    },
  });
}

export function useAiAnalytics(params?: { days?: number }) {
  return useQuery({
    queryKey: ['admin', 'ai', 'analytics', params],
    queryFn: async () => {
      const res = await adminApi.getAiAnalytics(params);
      return res.data;
    },
  });
}

export function useTopAiUsers(params?: { limit?: number; days?: number }) {
  return useQuery({
    queryKey: ['admin', 'ai', 'top-users', params],
    queryFn: async () => {
      const res = await adminApi.getTopAiUsers(params);
      return res.data;
    },
  });
}

export function useAiTelemetryLogs(params?: AdminAILogsQueryParams) {
  return useQuery({
    queryKey: ['admin', 'ai', 'logs', params],
    queryFn: () => adminApi.getAiTelemetryLogs(params),
  });
}
