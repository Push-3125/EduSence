import { useQuery, useMutation, useQueryClient } from '@tanstack/react-query';
import * as questionBanksApi from '../../api/questionBanks';
import * as practiceApi from '../../api/practice';
import * as documentsApi from '../../api/documents';
import * as coursesApi from '../../api/courses';
import type {
  AttemptListQueryParams,
  CourseChapterListData,
  CourseQuestionBankData,
  CourseQuestionBankQueryParams,
  CreateQuizFromBankRequest,
  DocumentListData,
  GenerateCourseQuestionsRequest,
  GenerateCustomQuestionsRequest,
  GenerateQuestionsRequest,
  PersonalQuestionBankListData,
  PersonalQuestionBankQueryParams,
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

export function useCourseQuestionBank(
  courseId?: string | null,
  params?: CourseQuestionBankQueryParams
) {
  return useQuery<CourseQuestionBankData>({
    queryKey: ['course-question-bank', courseId, params],
    queryFn: () => questionBanksApi.getCourseQuestionBank(courseId!, params),
    enabled: Boolean(courseId),
    staleTime: 30 * 1000,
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
      queryClient.invalidateQueries({ queryKey: ['course-question-bank'] });
    },
  });
}

export function useGenerateCustomQuestions() {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: (payload: GenerateCustomQuestionsRequest) =>
      questionBanksApi.generateCustomQuestionBank(payload),
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: ['question-banks'] });
      queryClient.invalidateQueries({ queryKey: ['course-question-bank'] });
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
      queryClient.invalidateQueries({ queryKey: ['course-question-bank'] });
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

export function useCourseDocuments(courseId?: string | null) {
  return useQuery<DocumentListData>({
    queryKey: ['documents', { courseId, status: 'embedded' }],
    queryFn: () => documentsApi.listDocuments({ course_id: courseId!, status: 'embedded', limit: 100 }),
    enabled: Boolean(courseId),
    staleTime: 30 * 1000,
  });
}

export function useCourses() {
  return useQuery({
    queryKey: ['courses'],
    queryFn: () => coursesApi.listCourses(),
  });
}

export function useCourseChapters(courseId?: string | null) {
  return useQuery<CourseChapterListData>({
    queryKey: ['courses', courseId, 'chapters'],
    queryFn: () => coursesApi.listCourseChapters(courseId!),
    enabled: Boolean(courseId),
    staleTime: 30 * 1000,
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
    onSuccess: (_data, attemptId) => {
      queryClient.invalidateQueries({
        queryKey: ['practice', 'attempt', attemptId],
      });
      queryClient.invalidateQueries({ queryKey: ['practice', 'attempts'] });
    },
  });
}

export function usePersonalQuestionBank(params?: PersonalQuestionBankQueryParams) {
  return useQuery<PersonalQuestionBankListData>({
    queryKey: ['personal-question-bank', params],
    queryFn: () => questionBanksApi.listPersonalQuestionBank(params),
    staleTime: 20 * 1000,
  });
}

export function useSoftDeletePersonalQuestion() {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: (questionId: string) => questionBanksApi.softDeletePersonalQuestion(questionId),
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: ['personal-question-bank'] });
    },
  });
}

export function useCreateQuizFromPersonalBank() {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: (payload: CreateQuizFromBankRequest) =>
      questionBanksApi.createQuizFromPersonalBank(payload),
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: ['question-banks'] });
      queryClient.invalidateQueries({ queryKey: ['practice', 'attempts'] });
    },
  });
}
