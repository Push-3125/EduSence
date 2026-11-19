import { useQuery, useMutation, useQueryClient } from '@tanstack/react-query';
import * as questionBanksApi from '../../api/questionBanks';
import * as practiceApi from '../../api/practice';
import * as documentsApi from '../../api/documents';
import * as coursesApi from '../../api/courses';
import * as notificationsApi from '../../api/notifications';
import type {
  AttemptListQueryParams,
  GenerateCourseQuestionsRequest,
  GenerateQuestionsRequest,
  QuestionBankListQueryParams,
  SubmitAttemptRequest,
} from '../../types';

export function useQuestionBanks(params?: QuestionBankListQueryParams) {
  return useQuery({
    queryKey: ['question-banks', params],
    queryFn: () => questionBanksApi.listQuestionBanks(params),
  });
}

export function useQuestionBankDetail(bankId: string | null | undefined) {
  return useQuery({
    queryKey: ['question-bank', bankId],
    queryFn: () => {
      if (!bankId) return null;
      return questionBanksApi.getQuestionBank(bankId);
    },
    enabled: Boolean(bankId),
  });
}

export function usePracticeAttempts(params?: AttemptListQueryParams) {
  return useQuery({
    queryKey: ['practice', 'attempts', params],
    queryFn: () => practiceApi.listAttempts(params),
  });
}

export function useBankStatistics(bankId: string | null | undefined) {
  return useQuery({
    queryKey: ['practice', 'statistics', bankId],
    queryFn: () => {
      if (!bankId) return null;
      return practiceApi.getBankStatistics(bankId);
    },
    enabled: Boolean(bankId),
  });
}

export function useAttemptDetail(
  attemptId: string | null | undefined,
  options?: { shouldPoll?: boolean }
) {
  const queryClient = useQueryClient();

  return useQuery({
    queryKey: ['practice', 'attempt', attemptId],
    queryFn: async () => {
      if (!attemptId) return null;
      const data = await practiceApi.getAttempt(attemptId);
      // Nếu vừa chấm xong (graded_at khác null), làm mới unread-count
      if (data && data.graded_at) {
        queryClient.invalidateQueries({ queryKey: ['notifications', 'unread-count'] });
      }
      return data;
    },
    enabled: Boolean(attemptId),
    refetchInterval: options?.shouldPoll ? 5000 : false,
  });
}

export function useGenerateDocQuestions() {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: (payload: GenerateQuestionsRequest) =>
      questionBanksApi.generateQuestionBank(payload),
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: ['question-banks'] });
    },
  });
}

export function useGenerateCourseQuestions() {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: ({
      courseId,
      payload,
    }: {
      courseId: string;
      payload: GenerateCourseQuestionsRequest;
    }) => questionBanksApi.generateCourseQuestionBank(courseId, payload),
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: ['question-banks'] });
    },
  });
}

export function useStartAttempt() {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: (bankId: string) => practiceApi.startAttempt(bankId),
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: ['practice', 'attempts'] });
    },
  });
}

export function useSubmitAttempt() {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: ({
      attemptId,
      payload,
    }: {
      attemptId: string;
      payload: SubmitAttemptRequest;
    }) => practiceApi.submitAttempt(attemptId, payload),
    onSuccess: (data, variables) => {
      queryClient.invalidateQueries({
        queryKey: ['practice', 'attempt', variables.attemptId],
      });
      queryClient.invalidateQueries({ queryKey: ['practice', 'attempts'] });
      if (data && data.graded_at) {
        queryClient.invalidateQueries({ queryKey: ['notifications', 'unread-count'] });
      }
    },
  });
}

export function useReadyDocuments() {
  return useQuery({
    queryKey: ['documents', 'embedded'],
    queryFn: () => documentsApi.listDocuments({ status: 'embedded' }),
  });
}

export function useCourses() {
  return useQuery({
    queryKey: ['courses'],
    queryFn: () => coursesApi.listCourses(),
  });
}

export function useCourseSummary(courseId: string | null | undefined) {
  return useQuery({
    queryKey: ['courses', courseId, 'summary'],
    queryFn: () => {
      if (!courseId) return null;
      return coursesApi.getCourseSummary(courseId);
    },
    enabled: Boolean(courseId),
  });
}

export function useRegradeAttempt() {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: (attemptId: string) => practiceApi.regradeAttempt(attemptId),
    onSuccess: (data, attemptId) => {
      queryClient.invalidateQueries({
        queryKey: ['practice', 'attempt', attemptId],
      });
      queryClient.invalidateQueries({ queryKey: ['practice', 'attempts'] });
    },
  });
}
