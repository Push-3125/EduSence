import { computed, toValue, type MaybeRefOrGetter } from 'vue';
import { useMutation, useQuery, useQueryClient } from '@tanstack/vue-query';
import * as adminApi from '../../api/admin';
import type {
  AdminAILogsQueryParams,
  AdminUserListQueryParams,
  OverrideStudentPlanRequest,
  UpdateQuotaPolicyRequest,
  UpdateStudentStatusRequest,
} from '../../types/admin';

// --- Admin Users ---

export function useAdminStudents(
  params?: MaybeRefOrGetter<AdminUserListQueryParams | undefined>
) {
  return useQuery({
    queryKey: computed(() => ['admin', 'users', 'list', toValue(params)]),
    queryFn: () => adminApi.listStudents(toValue(params)),
  });
}

export function useAdminStudentDetail(
  userId: MaybeRefOrGetter<string | null | undefined>
) {
  return useQuery({
    queryKey: computed(() => ['admin', 'users', 'detail', toValue(userId)]),
    queryFn: () => adminApi.getStudentDetail(toValue(userId)!),
    enabled: computed(() => Boolean(toValue(userId))),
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

export function useTopStorageUsers(
  params?: MaybeRefOrGetter<{ limit?: number } | undefined>
) {
  return useQuery({
    queryKey: computed(() => ['admin', 'system', 'storage', 'top-users', toValue(params)]),
    queryFn: async () => {
      const res = await adminApi.getTopStorageUsers(toValue(params));
      return res.data;
    },
  });
}

export function useSystemJobs(
  params?: MaybeRefOrGetter<{ days?: number } | undefined>
) {
  return useQuery({
    queryKey: computed(() => ['admin', 'system', 'jobs', toValue(params)]),
    queryFn: async () => {
      const res = await adminApi.getSystemJobs(toValue(params));
      return res.data;
    },
  });
}

export function useAiAnalytics(
  params?: MaybeRefOrGetter<{ days?: number } | undefined>
) {
  return useQuery({
    queryKey: computed(() => ['admin', 'ai', 'analytics', toValue(params)]),
    queryFn: async () => {
      const res = await adminApi.getAiAnalytics(toValue(params));
      return res.data;
    },
  });
}

export function useTopAiUsers(
  params?: MaybeRefOrGetter<{ limit?: number; days?: number } | undefined>
) {
  return useQuery({
    queryKey: computed(() => ['admin', 'ai', 'top-users', toValue(params)]),
    queryFn: async () => {
      const res = await adminApi.getTopAiUsers(toValue(params));
      return res.data;
    },
  });
}

export function useAiTelemetryLogs(
  params?: MaybeRefOrGetter<AdminAILogsQueryParams | undefined>
) {
  return useQuery({
    queryKey: computed(() => ['admin', 'ai', 'logs', toValue(params)]),
    queryFn: () => adminApi.getAiTelemetryLogs(toValue(params)),
  });
}
