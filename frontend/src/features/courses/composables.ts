import { computed, toValue, type MaybeRefOrGetter } from 'vue';
import { useMutation, useQuery, useQueryClient } from '@tanstack/vue-query';
import * as coursesApi from '../../api/courses';
import * as documentsApi from '../../api/documents';
import * as questionBanksApi from '../../api/questionBanks';
import * as practiceApi from '../../api/practice';
import * as assignmentsApi from '../../api/assignments';
import * as examsApi from '../../api/exams';
import type {
  AssignmentListData,
  AttemptDetailDTO,
  Body_upload_document_api_v1_documents_upload_post,
  ChapterDetailData,
  CourseChapterListData,
  CourseCreateRequest,
  CourseData,
  CourseListData,
  CourseListQueryParams,
  CourseSummaryData,
  CourseSummaryRequest,
  CourseSummaryResponse,
  CourseUpdateRequest,
  DocumentListData,
  ExamListData,
  GenerateCourseQuestionsRequest,
  PaginatedResult,
  PracticeQuestionBankDTO,
  SummaryDTO,
  SummaryScopeMode,
} from '../../types';
import * as summariesApi from '../../api/summaries';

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

export function useCourseDocuments(courseId: MaybeRefOrGetter<string | undefined>) {
  const resolvedId = computed(() => toValue(courseId));
  return useQuery<DocumentListData>({
    queryKey: computed(() => ['documents', { courseId: resolvedId.value }]),
    queryFn: () => documentsApi.listDocuments({ course_id: resolvedId.value }),
    enabled: computed(() => Boolean(resolvedId.value)),
    refetchInterval: 3000,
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
  return useMutation<
    CourseSummaryResponse,
    Error,
    { courseId: string } & CourseSummaryRequest
  >({
    retry: false,
    mutationFn: ({
      courseId,
      scope_mode = 'chapter_current',
      chapter_id = null,
      chapter_ids = null,
      document_id = null,
      force_refresh = true,
      overwrite_edited = false,
    }) =>
      coursesApi.generateProgressCourseSummary(courseId, {
        scope_mode,
        chapter_id,
        chapter_ids,
        document_id,
        force_refresh,
        overwrite_edited,
      }),
    onSuccess: (_data, variables) => {
      void queryClient.invalidateQueries({
        queryKey: ['courses', variables.courseId, 'summary'],
      });
      void queryClient.invalidateQueries({
        queryKey: ['courses', variables.courseId, 'scoped-summaries'],
      });
      void queryClient.invalidateQueries({
        queryKey: ['courses', variables.courseId, 'chapters'],
      });
    },
  });
}

export function useCourseScopedSummaries(
  courseId: MaybeRefOrGetter<string | undefined>,
  scopeMode?: MaybeRefOrGetter<SummaryScopeMode | undefined>,
) {
  const resolvedId = computed(() => toValue(courseId));
  const resolvedMode = computed(() => toValue(scopeMode));
  return useQuery<SummaryDTO[]>({
    queryKey: computed(() => [
      'courses',
      resolvedId.value,
      'scoped-summaries',
      resolvedMode.value ?? 'all',
    ]),
    queryFn: () => coursesApi.listCourseScopedSummaries(resolvedId.value!, resolvedMode.value),
    enabled: computed(() => Boolean(resolvedId.value)),
    staleTime: 15 * 1000,
  });
}

export function useGenerateChapterSummary() {
  const queryClient = useQueryClient();
  return useMutation({
    retry: false,
    mutationFn: ({
      courseId,
      chapterId,
      overwrite_edited = false,
    }: {
      courseId: string;
      chapterId: string;
      overwrite_edited?: boolean;
    }) => coursesApi.generateCourseChapterSummary(courseId, chapterId, { overwrite_edited }),
    onSuccess: (updated, variables) => {
      queryClient.setQueryData(
        ['courses', variables.courseId, 'chapters', variables.chapterId],
        updated,
      );
      queryClient.setQueryData(
        ['courses', variables.courseId, 'chapters', updated.id],
        updated,
      );
      void queryClient.invalidateQueries({
        queryKey: ['courses', variables.courseId, 'chapters'],
      });
      void queryClient.invalidateQueries({
        queryKey: ['courses', variables.courseId, 'summary'],
      });
    },
  });
}

export function useUpdateScopedSummary() {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: ({
      summaryId,
      content,
    }: {
      summaryId: string;
      courseId?: string;
      documentId?: string | null;
      content: string;
    }) => summariesApi.updateSummary(summaryId, { content }),
    onSuccess: (updated, variables) => {
      if (variables.courseId) {
        void queryClient.invalidateQueries({
          queryKey: ['courses', variables.courseId, 'scoped-summaries'],
        });
      }
      if (variables.documentId) {
        void queryClient.invalidateQueries({
          queryKey: ['documents', variables.documentId, 'summaries'],
        });
      }
      if (updated.course_id) {
        void queryClient.invalidateQueries({
          queryKey: ['courses', updated.course_id, 'scoped-summaries'],
        });
      }
    },
  });
}

export function useUpdateCourseSummary() {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: ({ courseId, content }: { courseId: string; content: string }) =>
      coursesApi.updateCourseSummary(courseId, { content }),
    onSuccess: (updated, variables) => {
      queryClient.setQueryData(['courses', variables.courseId, 'summary'], updated);
      void queryClient.invalidateQueries({
        queryKey: ['courses', variables.courseId, 'summary'],
      });
    },
  });
}

export function useUpdateChapterSummary() {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: ({
      courseId,
      chapterId,
      content,
    }: {
      courseId: string;
      chapterId: string;
      content: string;
    }) => coursesApi.updateCourseChapterSummary(courseId, chapterId, { content }),
    onSuccess: (updated, variables) => {
      queryClient.setQueryData(
        ['courses', variables.courseId, 'chapters', variables.chapterId],
        updated,
      );
      queryClient.setQueryData(
        ['courses', variables.courseId, 'chapters', updated.id],
        updated,
      );
      void queryClient.invalidateQueries({
        queryKey: ['courses', variables.courseId, 'chapters'],
      });
      void queryClient.invalidateQueries({
        queryKey: ['courses', variables.courseId, 'summary'],
      });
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

export function useCourseAssignments(courseId: MaybeRefOrGetter<string | undefined>) {
  const resolvedId = computed(() => toValue(courseId));
  return useQuery<AssignmentListData>({
    queryKey: computed(() => ['assignments', { courseId: resolvedId.value }]),
    queryFn: () => assignmentsApi.listAssignments({ course_id: resolvedId.value }),
    enabled: computed(() => Boolean(resolvedId.value)),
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
