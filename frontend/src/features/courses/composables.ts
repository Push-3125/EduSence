import { computed, toValue, type MaybeRefOrGetter } from 'vue';
import { useMutation, useQuery, useQueryClient } from '@tanstack/vue-query';
import * as coursesApi from '../../api/courses';
import * as closApi from '../../api/clos';
import * as documentsApi from '../../api/documents';
import * as questionBanksApi from '../../api/questionBanks';
import * as practiceApi from '../../api/practice';
import * as examsApi from '../../api/exams';
import type {
  AttemptDetailDTO,
  Body_upload_document_api_v1_documents_upload_post,
  ChapterDetailData,
  ChapterSummaryUpdateRequest,
  CLOCreateRequest,
  CLOData,
  CLOUpdateRequest,
  CourseChapterListData,
  CourseCreateRequest,
  CourseData,
  CourseListData,
  CourseListQueryParams,
  CourseSummaryData,
  CourseSummaryRequest,
  CourseSummaryUpdateRequest,
  CourseUpdateRequest,
  DocumentListData,
  ExamListData,
  GenerateCourseQuestionsRequest,
  GenerateCustomQuestionsRequest,
  PaginatedResult,
  PracticeQuestionBankDTO,
} from '../../types';

export function useCourses(params?: MaybeRefOrGetter<CourseListQueryParams | undefined>) {
  const resolvedParams = computed(() => toValue(params));
  return useQuery<CourseListData>({
    queryKey: computed(() => ['courses', resolvedParams.value]),
    queryFn: () => coursesApi.listCourses(resolvedParams.value),
    staleTime: 30 * 1000,
  });
}

export function useCourse(courseId: MaybeRefOrGetter<string | undefined>) {
  const resolvedId = computed(() => toValue(courseId));
  return useQuery<CourseData>({
    queryKey: computed(() => ['courses', resolvedId.value]),
    queryFn: () => coursesApi.getCourse(resolvedId.value!),
    enabled: computed(() => Boolean(resolvedId.value)),
  });
}

export function useCreateCourse() {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: (payload: CourseCreateRequest) => coursesApi.createCourse(payload),
    onSuccess: () => {
      void queryClient.invalidateQueries({ queryKey: ['courses'] });
    },
  });
}

export function useUpdateCourse() {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: ({
      courseId,
      payload,
    }: {
      courseId: string;
      payload: CourseUpdateRequest;
    }) => coursesApi.updateCoursePatch(courseId, payload),
    onSuccess: (_data, variables) => {
      void queryClient.invalidateQueries({ queryKey: ['courses'] });
      void queryClient.invalidateQueries({ queryKey: ['courses', variables.courseId] });
    },
  });
}

export function useArchiveCourse() {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: (courseId: string) => coursesApi.archiveCourse(courseId),
    onSuccess: (_data, courseId) => {
      void queryClient.invalidateQueries({ queryKey: ['courses'] });
      void queryClient.invalidateQueries({ queryKey: ['courses', courseId] });
    },
  });
}

export function useDeleteCourse() {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: (courseId: string) => coursesApi.deleteCourse(courseId),
    onSuccess: () => {
      void queryClient.invalidateQueries({ queryKey: ['courses'] });
    },
  });
}

const TERMINAL_DOC_STATUSES = new Set(['embedded', 'failed']);

export function useCourseDocuments(courseId: MaybeRefOrGetter<string | undefined>) {
  const resolvedId = computed(() => toValue(courseId));
  return useQuery<DocumentListData>({
    queryKey: computed(() => ['documents', { courseId: resolvedId.value }]),
    queryFn: () => documentsApi.listDocuments({ course_id: resolvedId.value }),
    enabled: computed(() => Boolean(resolvedId.value)),
    // Stop 3s polling once all documents finish embedding or fail (Audit #43)
    refetchInterval: (query) => {
      const items = query.state.data?.items;
      if (!items || items.length === 0) return false;
      const hasInFlight = items.some((doc) => !TERMINAL_DOC_STATUSES.has(doc.status));
      return hasInFlight ? 3000 : false;
    },
  });
}

export function useUploadCourseDocument() {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: (payload: Body_upload_document_api_v1_documents_upload_post) =>
      documentsApi.uploadDocument(payload),
    onSuccess: (_data, variables) => {
      void queryClient.invalidateQueries({ queryKey: ['documents'] });
      if (variables.course_id) {
        void queryClient.invalidateQueries({ queryKey: ['courses', variables.course_id] });
        void queryClient.invalidateQueries({
          queryKey: ['courses', variables.course_id, 'summary'],
        });
        void queryClient.invalidateQueries({
          queryKey: ['courses', variables.course_id, 'chapters'],
        });
      }
    },
  });
}

export function useRetryDocument() {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: (documentId: string) => documentsApi.retryDocument(documentId),
    onSuccess: () => {
      void queryClient.invalidateQueries({ queryKey: ['documents'] });
    },
  });
}

export function useCourseSummary(
  courseId: MaybeRefOrGetter<string | undefined>,
  options?: {
    enabled?: MaybeRefOrGetter<boolean>;
    refetchInterval?:
      | number
      | false
      | ((query: { state: { data: CourseSummaryData | null | undefined } }) => number | false | undefined);
  },
) {
  const resolvedId = computed(() => toValue(courseId));
  const resolvedEnabled = computed(() =>
    Boolean(resolvedId.value) && (options?.enabled !== undefined ? toValue(options.enabled) : true),
  );
  return useQuery<CourseSummaryData | null>({
    queryKey: computed(() => ['courses', resolvedId.value, 'summary']),
    queryFn: () => coursesApi.getCourseSummary(resolvedId.value!),
    enabled: resolvedEnabled,
    refetchInterval: options?.refetchInterval ?? false,
  });
}

export function useGenerateCourseSummary() {
  const queryClient = useQueryClient();
  return useMutation({
    retry: false,
    mutationFn: ({
      courseId,
      force_refresh = false,
      summary_scope_mode,
      chapter_ids,
      confirm_overwrite,
    }: {
      courseId: string;
    } & CourseSummaryRequest) =>
      coursesApi.generateCourseSummary(courseId, {
        force_refresh,
        summary_scope_mode,
        chapter_ids,
        confirm_overwrite,
      }),
    onSuccess: (_data, variables) => {
      void queryClient.invalidateQueries({
        queryKey: ['courses', variables.courseId, 'summary'],
      });
      void queryClient.invalidateQueries({
        queryKey: ['courses', variables.courseId, 'chapters'],
      });
    },
  });
}

export function useEditCourseSummary() {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: ({
      courseId,
      payload,
    }: {
      courseId: string;
      payload: CourseSummaryUpdateRequest;
    }) => coursesApi.editCourseSummary(courseId, payload),
    onSuccess: (_data, variables) => {
      void queryClient.invalidateQueries({
        queryKey: ['courses', variables.courseId, 'summary'],
      });
    },
  });
}

export function useSummarizeChapter() {
  const queryClient = useQueryClient();
  return useMutation({
    retry: false,
    mutationFn: ({
      courseId,
      chapterId,
      confirm_overwrite = false,
    }: {
      courseId: string;
      chapterId: string;
      confirm_overwrite?: boolean;
    }) => coursesApi.summarizeCourseChapter(courseId, chapterId, { confirm_overwrite }),
    onSuccess: (updated, variables) => {
      queryClient.setQueryData(
        ['courses', variables.courseId, 'chapters', variables.chapterId],
        updated,
      );
      void queryClient.invalidateQueries({
        queryKey: ['courses', variables.courseId, 'chapters'],
      });
      void queryClient.invalidateQueries({
        queryKey: ['courses', variables.courseId, 'summary'],
      });
      void queryClient.invalidateQueries({
        queryKey: ['courses', variables.courseId],
      });
    },
  });
}

export function useEditChapterSummary() {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: ({
      courseId,
      chapterId,
      payload,
    }: {
      courseId: string;
      chapterId: string;
      payload: ChapterSummaryUpdateRequest;
    }) => coursesApi.editCourseChapterSummary(courseId, chapterId, payload),
    onSuccess: (updated, variables) => {
      queryClient.setQueryData(
        ['courses', variables.courseId, 'chapters', variables.chapterId],
        updated,
      );
      void queryClient.invalidateQueries({
        queryKey: ['courses', variables.courseId, 'chapters'],
      });
    },
  });
}

export function useAcknowledgeFinalExamPrompt() {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: (courseId: string) => coursesApi.acknowledgeFinalExamPrompt(courseId),
    onSuccess: (updated, courseId) => {
      queryClient.setQueryData(['courses', courseId], updated);
      void queryClient.invalidateQueries({ queryKey: ['courses', courseId] });
    },
  });
}

export function useGenerateCustomQuestionBank() {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: (payload: GenerateCustomQuestionsRequest) =>
      questionBanksApi.generateCustomQuestionBank(payload),
    onSuccess: () => {
      void queryClient.invalidateQueries({ queryKey: ['question-banks'] });
    },
  });
}

export function useCourseCLOs(courseId: MaybeRefOrGetter<string | undefined>) {
  const resolvedId = computed(() => toValue(courseId));
  return useQuery<CLOData[]>({
    queryKey: computed(() => ['courses', resolvedId.value, 'clos']),
    queryFn: () => closApi.listCourseCLOs(resolvedId.value!),
    enabled: computed(() => Boolean(resolvedId.value)),
    staleTime: 30 * 1000,
  });
}

export function useCreateCourseCLO() {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: ({ courseId, payload }: { courseId: string; payload: CLOCreateRequest }) =>
      closApi.createCourseCLO(courseId, payload),
    onSuccess: (_data, variables) => {
      void queryClient.invalidateQueries({ queryKey: ['courses', variables.courseId, 'clos'] });
    },
  });
}

export function useUpdateCourseCLO() {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: ({
      courseId,
      cloId,
      payload,
    }: {
      courseId: string;
      cloId: string;
      payload: CLOUpdateRequest;
    }) => closApi.updateCourseCLO(courseId, cloId, payload),
    onSuccess: (_data, variables) => {
      void queryClient.invalidateQueries({ queryKey: ['courses', variables.courseId, 'clos'] });
    },
  });
}

export function useDeleteCourseCLO() {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: ({ courseId, cloId }: { courseId: string; cloId: string }) =>
      closApi.deleteCourseCLO(courseId, cloId),
    onSuccess: (_data, variables) => {
      void queryClient.invalidateQueries({ queryKey: ['courses', variables.courseId, 'clos'] });
      void queryClient.invalidateQueries({ queryKey: ['courses', variables.courseId, 'chapters'] });
    },
  });
}

export function useExtractCourseCLOs() {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: ({ courseId, documentId }: { courseId: string; documentId?: string | null }) =>
      closApi.extractCourseCLOs(courseId, documentId ? { document_id: documentId } : undefined),
    onSuccess: (_data, variables) => {
      void queryClient.invalidateQueries({ queryKey: ['courses', variables.courseId, 'clos'] });
      void queryClient.invalidateQueries({ queryKey: ['courses', variables.courseId] });
    },
  });
}

export function useAutoMapCourseCLOs() {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: (courseId: string) => closApi.autoMapCourseCLOs(courseId),
    onSuccess: (_data, courseId) => {
      void queryClient.invalidateQueries({ queryKey: ['courses', courseId, 'chapters'] });
    },
  });
}

export function useChapterCLOs(
  courseId: MaybeRefOrGetter<string | undefined>,
  chapterId: MaybeRefOrGetter<string | undefined>,
) {
  const resolvedCourseId = computed(() => toValue(courseId));
  const resolvedChapterId = computed(() => toValue(chapterId));
  return useQuery<CLOData[]>({
    queryKey: computed(() => [
      'courses',
      resolvedCourseId.value,
      'chapters',
      resolvedChapterId.value,
      'clos',
    ]),
    queryFn: () => closApi.getChapterCLOs(resolvedCourseId.value!, resolvedChapterId.value!),
    enabled: computed(() => Boolean(resolvedCourseId.value && resolvedChapterId.value)),
    staleTime: 30 * 1000,
  });
}

export function useSetChapterCLOs() {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: ({
      courseId,
      chapterId,
      cloIds,
    }: {
      courseId: string;
      chapterId: string;
      cloIds: string[];
    }) => closApi.setChapterCLOs(courseId, chapterId, cloIds),
    onSuccess: (updated, variables) => {
      queryClient.setQueryData(
        ['courses', variables.courseId, 'chapters', variables.chapterId, 'clos'],
        updated,
      );
      void queryClient.invalidateQueries({ queryKey: ['courses', variables.courseId, 'chapters'] });
    },
  });
}

export function useCourseQuestionBanks(courseId: MaybeRefOrGetter<string | undefined>) {
  const resolvedId = computed(() => toValue(courseId));
  return useQuery<PaginatedResult<PracticeQuestionBankDTO[], Record<string, unknown> | null>>({
    queryKey: computed(() => ['question-banks', { courseId: resolvedId.value }]),
    queryFn: () => questionBanksApi.listQuestionBanks({ course_id: resolvedId.value }),
    enabled: computed(() => Boolean(resolvedId.value)),
  });
}

export function useGenerateChapterQuestionBank() {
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
    },
  });
}

export function useBankAttempts(bankId: MaybeRefOrGetter<string | undefined>) {
  const resolvedId = computed(() => toValue(bankId));
  return useQuery<PaginatedResult<AttemptDetailDTO[], Record<string, unknown> | null>>({
    queryKey: computed(() => ['practice', 'attempts', { bankId: resolvedId.value }]),
    queryFn: () => practiceApi.listAttempts({ bank_id: resolvedId.value }),
    enabled: computed(() => Boolean(resolvedId.value)),
  });
}

export function useStartPracticeAttempt() {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: (bankId: string) => practiceApi.startAttempt(bankId),
    onSuccess: () => {
      void queryClient.invalidateQueries({ queryKey: ['practice', 'attempts'] });
    },
  });
}

export function useCourseChapters(courseId: MaybeRefOrGetter<string | undefined>) {
  const resolvedId = computed(() => toValue(courseId));
  return useQuery<CourseChapterListData>({
    queryKey: computed(() => ['courses', resolvedId.value, 'chapters']),
    queryFn: () => coursesApi.listCourseChapters(resolvedId.value!),
    enabled: computed(() => Boolean(resolvedId.value)),
    staleTime: 30 * 1000,
  });
}

export function useCourseChapterDetail(
  courseId: MaybeRefOrGetter<string | undefined>,
  chapterId: MaybeRefOrGetter<string | undefined>,
) {
  const resolvedCourseId = computed(() => toValue(courseId));
  const resolvedChapterId = computed(() => toValue(chapterId));

  return useQuery<ChapterDetailData>({
    queryKey: computed(() => ['courses', resolvedCourseId.value, 'chapters', resolvedChapterId.value]),
    queryFn: () => coursesApi.getCourseChapterDetail(resolvedCourseId.value!, resolvedChapterId.value!),
    enabled: computed(() => Boolean(resolvedCourseId.value && resolvedChapterId.value)),
    staleTime: 60 * 1000,
  });
}

export function useCourseExams(courseId: MaybeRefOrGetter<string | undefined>) {
  const resolvedId = computed(() => toValue(courseId));
  return useQuery<ExamListData>({
    queryKey: computed(() => ['exams', { courseId: resolvedId.value }]),
    queryFn: () => examsApi.listExams({ course_id: resolvedId.value }),
    enabled: computed(() => Boolean(resolvedId.value)),
  });
}
