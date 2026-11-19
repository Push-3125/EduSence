import { computed, toValue, type MaybeRefOrGetter } from 'vue';
import { useMutation, useQuery, useQueryClient } from '@tanstack/vue-query';
import * as assignmentsApi from '../../api/assignments';
import * as coursesApi from '../../api/courses';
import type {
  AssignmentCreateRequest,
  AssignmentListQueryParams,
  AssignmentUpdateRequest,
} from '../../types/assignments';

export function useAssignments(
  params?: MaybeRefOrGetter<AssignmentListQueryParams | undefined>
) {
  return useQuery({
    queryKey: computed(() => ['assignments', toValue(params)]),
    queryFn: () => assignmentsApi.listAssignments(toValue(params)),
    refetchInterval: (query) => {
      const items = query.state.data?.items || [];
      return items.some((item) => item.ai_review_status === 'grading') ? 3000 : false;
    },
  });
}

export function useAssignmentCourses() {
  return useQuery({
    queryKey: ['courses', { limit: 100 }],
    queryFn: () => coursesApi.listCourses({ limit: 100 }),
  });
}

export function useCreateAssignment() {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: (payload: AssignmentCreateRequest) => assignmentsApi.createAssignment(payload),
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: ['assignments'] });
      queryClient.invalidateQueries({ queryKey: ['progress'] });
      queryClient.invalidateQueries({ queryKey: ['calendar'] });
    },
  });
}

export function useUpdateAssignment() {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: ({ id, payload }: { id: string; payload: AssignmentUpdateRequest }) =>
      assignmentsApi.updateAssignment(id, payload),
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: ['assignments'] });
      queryClient.invalidateQueries({ queryKey: ['progress'] });
      queryClient.invalidateQueries({ queryKey: ['calendar'] });
    },
  });
}

export function usePatchAssignment() {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: ({ id, payload }: { id: string; payload: AssignmentUpdateRequest }) =>
      assignmentsApi.patchAssignment(id, payload),
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: ['assignments'] });
      queryClient.invalidateQueries({ queryKey: ['progress'] });
      queryClient.invalidateQueries({ queryKey: ['calendar'] });
    },
  });
}

export function useDeleteAssignment() {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: (id: string) => assignmentsApi.deleteAssignment(id),
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: ['assignments'] });
      queryClient.invalidateQueries({ queryKey: ['progress'] });
      queryClient.invalidateQueries({ queryKey: ['calendar'] });
    },
  });
}

export function useUploadAssignmentFile() {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: ({ assignmentId, file }: { assignmentId: string; file: File }) =>
      assignmentsApi.uploadAssignmentFile(assignmentId, file),
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: ['assignments'] });
    },
  });
}

export function useDeleteAssignmentFile() {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: ({ assignmentId, fileId }: { assignmentId: string; fileId: string }) =>
      assignmentsApi.deleteAssignmentFile(assignmentId, fileId),
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: ['assignments'] });
    },
  });
}

export function useTriggerAssignmentAIReview() {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: (assignmentId: string) => assignmentsApi.triggerAssignmentAIReview(assignmentId),
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: ['assignments'] });
    },
  });
}
