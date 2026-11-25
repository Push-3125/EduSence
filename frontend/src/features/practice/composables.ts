import { computed, toValue, type MaybeRefOrGetter } from 'vue';
import { useMutation, useQuery, useQueryClient } from '@tanstack/vue-query';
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
  ExportFileFormat,
  GenerateCourseQuestionsRequest,
  GenerateCustomQuestionsRequest,
  GenerateQuestionsRequest,
  PersonalQuestionBankListData,
  PersonalQuestionBankQueryParams,
  QuestionBankExportMode,
  QuestionBankListQueryParams,
  SubmitAttemptRequest,
} from '../../types';
import { downloadBlob } from '../../utils/download';

export function useQuestionBanks(params?: MaybeRefOrGetter<QuestionBankListQueryParams | undefined>) {
  const resolved = computed(() => toValue(params));
  return useQuery({
    queryKey: computed(() => ['question-banks', resolved.value]),
    queryFn: () => questionBanksApi.listQuestionBanks(resolved.value),
  });
}

export function useQuestionBankDetail(bankId: MaybeRefOrGetter<string | null | undefined>) {
  const resolvedId = computed(() => toValue(bankId));
  return useQuery({
    queryKey: computed(() => ['question-bank', resolvedId.value]),
    queryFn: () => {
      if (!resolvedId.value) return null;
      return questionBanksApi.getQuestionBank(resolvedId.value);
    },
    enabled: computed(() => Boolean(resolvedId.value)),
  });
}

export function useCourseQuestionBank(
  courseId: MaybeRefOrGetter<string | null | undefined>,
  params?: MaybeRefOrGetter<CourseQuestionBankQueryParams | undefined>,
) {
  const resolvedCourseId = computed(() => toValue(courseId));
  const resolvedParams = computed(() => toValue(params));
  return useQuery<CourseQuestionBankData>({
    queryKey: computed(() => ['course-question-bank', resolvedCourseId.value, resolvedParams.value]),
    queryFn: () => questionBanksApi.getCourseQuestionBank(resolvedCourseId.value!, resolvedParams.value),
    enabled: computed(() => Boolean(resolvedCourseId.value)),
    staleTime: 30 * 1000,
  });
}

export function usePracticeAttempts(params?: MaybeRefOrGetter<AttemptListQueryParams | undefined>) {
  const resolved = computed(() => toValue(params));
  return useQuery({
    queryKey: computed(() => ['practice', 'attempts', resolved.value]),
    queryFn: () => practiceApi.listAttempts(resolved.value),
  });
}

export function useBankStatistics(bankId: MaybeRefOrGetter<string | null | undefined>) {
  const resolvedId = computed(() => toValue(bankId));
  return useQuery({
    queryKey: computed(() => ['practice', 'statistics', resolvedId.value]),
    queryFn: () => {
      if (!resolvedId.value) return null;
      return practiceApi.getBankStatistics(resolvedId.value);
    },
    enabled: computed(() => Boolean(resolvedId.value)),
  });
}

export function useAttemptDetail(
  attemptId: MaybeRefOrGetter<string | null | undefined>,
  options?: { shouldPoll?: MaybeRefOrGetter<boolean> },
) {
  const queryClient = useQueryClient();
  const resolvedId = computed(() => toValue(attemptId));

  return useQuery({
    queryKey: computed(() => ['practice', 'attempt', resolvedId.value]),
    queryFn: async () => {
      if (!resolvedId.value) return null;
      const data = await practiceApi.getAttempt(resolvedId.value);
      if (data && data.graded_at) {
        void queryClient.invalidateQueries({ queryKey: ['notifications', 'unread-count'] });
      }
      return data;
    },
    enabled: computed(() => Boolean(resolvedId.value)),
    refetchInterval: computed(() => (toValue(options?.shouldPoll) ? 3000 : false)),
  });
}

export function useGenerateDocQuestions() {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: (payload: GenerateQuestionsRequest) =>
      questionBanksApi.generateQuestionBank(payload),
    onSuccess: () => {
      void queryClient.invalidateQueries({ queryKey: ['question-banks'] });
      void queryClient.invalidateQueries({ queryKey: ['course-question-bank'] });
    },
  });
}

export function useGenerateCustomQuestions() {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: (payload: GenerateCustomQuestionsRequest) =>
      questionBanksApi.generateCustomQuestionBank(payload),
    onSuccess: () => {
      void queryClient.invalidateQueries({ queryKey: ['question-banks'] });
      void queryClient.invalidateQueries({ queryKey: ['course-question-bank'] });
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
      void queryClient.invalidateQueries({ queryKey: ['question-banks'] });
      void queryClient.invalidateQueries({ queryKey: ['course-question-bank'] });
    },
  });
}

export function useStartAttempt() {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: (bankId: string) => practiceApi.startAttempt(bankId),
    onSuccess: () => {
      void queryClient.invalidateQueries({ queryKey: ['practice', 'attempts'] });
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
      void queryClient.invalidateQueries({
        queryKey: ['practice', 'attempt', variables.attemptId],
      });
      void queryClient.invalidateQueries({ queryKey: ['practice', 'attempts'] });
      if (data && data.graded_at) {
        void queryClient.invalidateQueries({ queryKey: ['notifications', 'unread-count'] });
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

export function useCourseDocuments(courseId?: MaybeRefOrGetter<string | null | undefined>) {
  const resolvedId = computed(() => toValue(courseId));
  return useQuery<DocumentListData>({
    queryKey: computed(() => ['documents', { courseId: resolvedId.value, status: 'embedded' }]),
    queryFn: () =>
      documentsApi.listDocuments({ course_id: resolvedId.value!, status: 'embedded', limit: 100 }),
    enabled: computed(() => Boolean(resolvedId.value)),
    staleTime: 30 * 1000,
  });
}

export function useCourses() {
  return useQuery({
    queryKey: ['courses'],
    queryFn: () => coursesApi.listCourses(),
  });
}

export function useCourseChapters(courseId?: MaybeRefOrGetter<string | null | undefined>) {
  const resolvedId = computed(() => toValue(courseId));
  return useQuery<CourseChapterListData>({
    queryKey: computed(() => ['courses', resolvedId.value, 'chapters']),
    queryFn: () => coursesApi.listCourseChapters(resolvedId.value!),
    enabled: computed(() => Boolean(resolvedId.value)),
    staleTime: 30 * 1000,
  });
}

export function useCourseSummary(courseId?: MaybeRefOrGetter<string | null | undefined>) {
  const resolvedId = computed(() => toValue(courseId));
  return useQuery({
    queryKey: computed(() => ['courses', resolvedId.value, 'summary']),
    queryFn: () => {
      if (!resolvedId.value) return null;
      return coursesApi.getCourseSummary(resolvedId.value);
    },
    enabled: computed(() => Boolean(resolvedId.value)),
  });
}

export function useRegradeAttempt() {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: (attemptId: string) => practiceApi.regradeAttempt(attemptId),
    onSuccess: (_data, attemptId) => {
      void queryClient.invalidateQueries({
        queryKey: ['practice', 'attempt', attemptId],
      });
      void queryClient.invalidateQueries({ queryKey: ['practice', 'attempts'] });
    },
  });
}

export function usePersonalQuestionBank(
  params?: MaybeRefOrGetter<PersonalQuestionBankQueryParams | undefined>,
) {
  const resolved = computed(() => toValue(params));
  return useQuery<PersonalQuestionBankListData>({
    queryKey: computed(() => ['personal-question-bank', resolved.value]),
    queryFn: () => questionBanksApi.listPersonalQuestionBank(resolved.value),
    staleTime: 20 * 1000,
  });
}

export function useSoftDeletePersonalQuestion() {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: (questionId: string) => questionBanksApi.softDeletePersonalQuestion(questionId),
    onSuccess: () => {
      void queryClient.invalidateQueries({ queryKey: ['personal-question-bank'] });
    },
  });
}

export function useCreateQuizFromPersonalBank() {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: (payload: CreateQuizFromBankRequest) =>
      questionBanksApi.createQuizFromPersonalBank(payload),
    onSuccess: () => {
      void queryClient.invalidateQueries({ queryKey: ['question-banks'] });
      void queryClient.invalidateQueries({ queryKey: ['practice', 'attempts'] });
    },
  });
}

export function useExportQuestionBank() {
  return useMutation({
    mutationFn: async ({
      bankId,
      format,
      mode,
    }: {
      bankId: string;
      format: ExportFileFormat;
      mode: QuestionBankExportMode;
    }) => {
      const result = await questionBanksApi.exportQuestionBank(bankId, { format, mode });
      downloadBlob(result.blob, result.filename);
      return result;
    },
  });
}

export function useExportPracticeAttempt() {
  return useMutation({
    mutationFn: async ({
      attemptId,
      format,
    }: {
      attemptId: string;
      format: ExportFileFormat;
    }) => {
      const result = await practiceApi.exportPracticeAttempt(attemptId, { format });
      downloadBlob(result.blob, result.filename);
      return result;
    },
  });
}
