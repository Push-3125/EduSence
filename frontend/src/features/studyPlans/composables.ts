import { computed, toValue, type MaybeRefOrGetter } from 'vue';
import { useMutation, useQuery, useQueryClient } from '@tanstack/vue-query';
import * as coursesApi from '../../api/courses';
import * as studyPlansApi from '../../api/studyPlans';
import type {
  BulkItemActionRequest,
  CreateStudyPlanRequest,
  GenerateStudyPlanRequest,
  StudyPlanDTO,
  StudyPlanListQueryParams,
  UpdatePlanItemStatusRequest,
} from '../../types/studyPlans';

export function useStudyPlans(
  params?: MaybeRefOrGetter<StudyPlanListQueryParams | undefined>
) {
  return useQuery<StudyPlanDTO[]>({
    queryKey: computed(() => ['study-plans', toValue(params)]),
    queryFn: async () => {
      const res = await studyPlansApi.listStudyPlans(toValue(params));
      return Array.isArray(res) ? res : res.data;
    },
  });
}

export function useStudyPlanDetail(
  planId: MaybeRefOrGetter<string | null | undefined>
) {
  return useQuery<StudyPlanDTO>({
    queryKey: computed(() => ['study-plans', 'detail', toValue(planId)]),
    queryFn: () => studyPlansApi.getStudyPlan(toValue(planId)!),
    enabled: computed(() => Boolean(toValue(planId))),
  });
}

export function useStudyPlanCourses() {
  return useQuery({
    queryKey: ['courses', { limit: 100 }],
    queryFn: () => coursesApi.listCourses({ limit: 100 }),
  });
}

export function useGenerateStudyPlan() {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: (payload: GenerateStudyPlanRequest) => studyPlansApi.generateStudyPlan(payload),
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: ['study-plans'] });
      queryClient.invalidateQueries({ queryKey: ['calendar'] });
    },
  });
}

export function useCreateStudyPlan() {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: (payload: CreateStudyPlanRequest) => studyPlansApi.createStudyPlan(payload),
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: ['study-plans'] });
      queryClient.invalidateQueries({ queryKey: ['calendar'] });
    },
  });
}

export function useDeleteStudyPlan() {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: (planId: string) => studyPlansApi.deleteStudyPlan(planId),
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: ['study-plans'] });
      queryClient.invalidateQueries({ queryKey: ['calendar'] });
    },
  });
}

export function useAcceptStudyPlanItem() {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: ({ planId, itemId }: { planId: string; itemId: string }) =>
      studyPlansApi.acceptStudyPlanItem(planId, itemId),
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: ['study-plans'] });
      queryClient.invalidateQueries({ queryKey: ['calendar'] });
    },
  });
}

export function useDismissStudyPlanItem() {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: ({ planId, itemId }: { planId: string; itemId: string }) =>
      studyPlansApi.dismissStudyPlanItem(planId, itemId),
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: ['study-plans'] });
      queryClient.invalidateQueries({ queryKey: ['calendar'] });
    },
  });
}

export function useCompleteStudyPlanItem() {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: ({ planId, itemId }: { planId: string; itemId: string }) =>
      studyPlansApi.completeStudyPlanItem(planId, itemId),
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: ['study-plans'] });
      queryClient.invalidateQueries({ queryKey: ['progress'] });
      queryClient.invalidateQueries({ queryKey: ['calendar'] });
    },
  });
}

export function useUpdateStudyPlanItemStatus() {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: ({
      planId,
      itemId,
      payload,
    }: {
      planId: string;
      itemId: string;
      payload: UpdatePlanItemStatusRequest;
    }) => studyPlansApi.updateStudyPlanItemStatus(planId, itemId, payload),
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: ['study-plans'] });
      queryClient.invalidateQueries({ queryKey: ['progress'] });
      queryClient.invalidateQueries({ queryKey: ['calendar'] });
    },
  });
}

export function useBulkStudyPlanItemsAction() {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: ({ planId, payload }: { planId: string; payload: BulkItemActionRequest }) =>
      studyPlansApi.bulkStudyPlanItemsAction(planId, payload),
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: ['study-plans'] });
      queryClient.invalidateQueries({ queryKey: ['progress'] });
      queryClient.invalidateQueries({ queryKey: ['calendar'] });
    },
  });
}
