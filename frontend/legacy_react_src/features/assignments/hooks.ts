import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import * as assignmentsApi from '../../api/assignments';
import * as coursesApi from '../../api/courses';
import type {
  AssignmentCreateRequest,
  AssignmentListQueryParams,
  AssignmentUpdateRequest,
} from '../../types/assignments';

export function useAssignments(params?: AssignmentListQueryParams) {
  return useQuery({
    queryKey: ['assignments', params],
    queryFn: () => assignmentsApi.listAssignments(params),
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
