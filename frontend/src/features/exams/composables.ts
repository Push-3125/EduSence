import { computed, toValue, type MaybeRefOrGetter } from 'vue';
import { useMutation, useQuery, useQueryClient } from '@tanstack/vue-query';
import * as coursesApi from '../../api/courses';
import * as examsApi from '../../api/exams';
import type {
  ExamCreateRequest,
  ExamListQueryParams,
  ExamUpdateRequest,
} from '../../types/exams';

export function useExams(
  params?: MaybeRefOrGetter<ExamListQueryParams | undefined>
) {
  return useQuery({
    queryKey: computed(() => ['exams', toValue(params)]),
    queryFn: () => examsApi.listExams(toValue(params)),
  });
}

export function useExamCourses() {
  return useQuery({
    queryKey: ['courses', { limit: 100 }],
    queryFn: () => coursesApi.listCourses({ limit: 100 }),
  });
}

export function useCreateExam() {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: (payload: ExamCreateRequest) => examsApi.createExam(payload),
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: ['exams'] });
      queryClient.invalidateQueries({ queryKey: ['calendar'] });
    },
  });
}

export function useUpdateExam() {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: ({ id, payload }: { id: string; payload: ExamUpdateRequest }) =>
      examsApi.updateExam(id, payload),
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: ['exams'] });
      queryClient.invalidateQueries({ queryKey: ['calendar'] });
    },
  });
}

export function usePatchExam() {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: ({ id, payload }: { id: string; payload: ExamUpdateRequest }) =>
      examsApi.patchExam(id, payload),
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: ['exams'] });
      queryClient.invalidateQueries({ queryKey: ['calendar'] });
    },
  });
}

export function useDeleteExam() {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: (id: string) => examsApi.deleteExam(id),
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: ['exams'] });
      queryClient.invalidateQueries({ queryKey: ['calendar'] });
    },
  });
}
