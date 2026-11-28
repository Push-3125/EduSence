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
  CLOCreateRequest,
  CLOUpdateRequest,
  CourseChapterListData,
  CourseCLOListData,
  CourseCreateRequest,
  CourseData,
  CourseListData,
  CourseListQueryParams,
  CourseSummaryData,
  CourseSummaryRequest,
  CourseUpdateRequest,
  DocumentListData,
  ExamListData,
  GenerateCourseQuestionsRequest,
  PaginatedResult,
  PracticeQuestionBankDTO,
  SummarySessionCreateRequest,
  SummarySessionData,
  SummarySessionListData,
  SummarySessionRerunRequest,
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
  return useMutation({
    retry: false,
    mutationFn: ({
      courseId,
      force_refresh = true,
      summary_scope_mode = 'document_outline',
      chapter_id = null,
      chapter_ids = null,
      confirm_overwrite = false,
      reuse_existing_chapters = true,
    }: {
      courseId: string;
    } & CourseSummaryRequest) =>
      coursesApi.generateCourseSummary(courseId, {
        force_refresh,
        summary_scope_mode,
        chapter_id,
        chapter_ids,
        confirm_overwrite,
        reuse_existing_chapters,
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

export function useUpdateCourseSummaryInline() {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: ({
      courseId,
      content,
      scope_mode = 'document_outline',
    }: {
      courseId: string;
      content: string;
      scope_mode?: 'document_outline' | 'chapter_cluster';
    }) => coursesApi.updateCourseSummaryInline(courseId, { content, scope_mode }),
    onSuccess: (_data, variables) => {
      void queryClient.invalidateQueries({
        queryKey: ['courses', variables.courseId, 'summary'],
      });
    },
  });
}

export function useSummarySessions(courseId: MaybeRefOrGetter<string | undefined>) {
  const resolvedId = computed(() => toValue(courseId));
  return useQuery<SummarySessionListData>({
    queryKey: computed(() => ['courses', resolvedId.value, 'summary-sessions']),
    queryFn: () => coursesApi.listSummarySessions(resolvedId.value!),
    enabled: computed(() => Boolean(resolvedId.value)),
    staleTime: 15 * 1000,
  });
}

export function useCreateSummarySession() {
  const queryClient = useQueryClient();
  return useMutation({
    retry: false,
    mutationFn: ({
      courseId,
      payload,
    }: {
      courseId: string;
      payload: SummarySessionCreateRequest;
    }): Promise<SummarySessionData> => coursesApi.createSummarySession(courseId, payload),
    onSuccess: (_data, variables) => {
      void queryClient.invalidateQueries({
        queryKey: ['courses', variables.courseId, 'summary-sessions'],
      });
      void queryClient.invalidateQueries({
        queryKey: ['courses', variables.courseId, 'summary'],
      });
      void queryClient.invalidateQueries({
        queryKey: ['courses', variables.courseId, 'chapters'],
      });
    },
  });
}

export function useRerunSummarySession() {
  const queryClient = useQueryClient();
  return useMutation({
    retry: false,
    mutationFn: ({
      courseId,
      sessionId,
      payload,
    }: {
      courseId: string;
      sessionId: string;
      payload: SummarySessionRerunRequest;
    }): Promise<SummarySessionData> => coursesApi.rerunSummarySession(courseId, sessionId, payload),
    onSuccess: (_data, variables) => {
      void queryClient.invalidateQueries({
        queryKey: ['courses', variables.courseId, 'summary-sessions'],
      });
      void queryClient.invalidateQueries({
        queryKey: ['courses', variables.courseId, 'summary'],
      });
      void queryClient.invalidateQueries({
        queryKey: ['courses', variables.courseId, 'chapters'],
      });
    },
  });
}

export function useUpdateSummarySessionInline() {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: ({
      courseId,
      sessionId,
      content,
      title,
    }: {
      courseId: string;
      sessionId: string;
      content: string;
      title?: string | null;
    }): Promise<SummarySessionData> =>
      coursesApi.updateSummarySessionInline(courseId, sessionId, { content, title }),
    onSuccess: (_data, variables) => {
      void queryClient.invalidateQueries({
        queryKey: ['courses', variables.courseId, 'summary-sessions'],
      });
      void queryClient.invalidateQueries({
        queryKey: ['courses', variables.courseId, 'summary'],
      });
      void queryClient.invalidateQueries({
        queryKey: ['courses', variables.courseId, 'chapters'],
      });
    },
  });
}

export function useDeleteSummarySession() {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: ({ courseId, sessionId }: { courseId: string; sessionId: string }) =>
      coursesApi.deleteSummarySession(courseId, sessionId),
    onSuccess: (_data, variables) => {
      void queryClient.invalidateQueries({
        queryKey: ['courses', variables.courseId, 'summary-sessions'],
      });
    },
  });
}

export function useUpdateChapterSummaryInline() {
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
    }) => coursesApi.updateChapterSummaryInline(courseId, chapterId, { content }),
    onSuccess: (_data, variables) => {
      void queryClient.invalidateQueries({
        queryKey: ['courses', variables.courseId, 'chapters', variables.chapterId],
      });
      void queryClient.invalidateQueries({
        queryKey: ['courses', variables.courseId, 'chapters'],
      });
      void queryClient.invalidateQueries({
        queryKey: ['courses', variables.courseId, 'summary'],
      });
    },
  });
}

export function useSummarizeChapterCurrent() {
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
    }) => coursesApi.summarizeChapterCurrent(courseId, chapterId, { confirm_overwrite }),
    onSuccess: (_data, variables) => {
      void queryClient.invalidateQueries({
        queryKey: ['courses', variables.courseId, 'chapters', variables.chapterId],
      });
      void queryClient.invalidateQueries({
        queryKey: ['courses', variables.courseId, 'chapters'],
      });
      void queryClient.invalidateQueries({
        queryKey: ['courses', variables.courseId, 'summary'],
      });
    },
  });
}

export function useCourseCLOs(courseId: MaybeRefOrGetter<string | undefined>) {
  const resolvedId = computed(() => toValue(courseId));
  return useQuery<CourseCLOListData>({
    queryKey: computed(() => ['courses', resolvedId.value, 'clos']),
    queryFn: () => coursesApi.listCourseCLOs(resolvedId.value!),
    enabled: computed(() => Boolean(resolvedId.value)),
    staleTime: 30 * 1000,
  });
}

export function useCreateCourseCLO() {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: ({ courseId, payload }: { courseId: string; payload: CLOCreateRequest }) =>
      coursesApi.createCourseCLO(courseId, payload),
    onSuccess: (_data, variables) => {
      void queryClient.invalidateQueries({ queryKey: ['courses', variables.courseId, 'clos'] });
      void queryClient.invalidateQueries({ queryKey: ['courses', variables.courseId, 'chapters'] });
      void queryClient.invalidateQueries({ queryKey: ['courses', variables.courseId] });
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
    }) => coursesApi.updateCourseCLO(courseId, cloId, payload),
    onSuccess: (_data, variables) => {
      void queryClient.invalidateQueries({ queryKey: ['courses', variables.courseId, 'clos'] });
      void queryClient.invalidateQueries({ queryKey: ['courses', variables.courseId, 'chapters'] });
      void queryClient.invalidateQueries({ queryKey: ['courses', variables.courseId] });
    },
  });
}

export function useDeleteCourseCLO() {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: ({ courseId, cloId }: { courseId: string; cloId: string }) =>
      coursesApi.deleteCourseCLO(courseId, cloId),
    onSuccess: (_data, variables) => {
      void queryClient.invalidateQueries({ queryKey: ['courses', variables.courseId, 'clos'] });
      void queryClient.invalidateQueries({ queryKey: ['courses', variables.courseId, 'chapters'] });
      void queryClient.invalidateQueries({ queryKey: ['courses', variables.courseId] });
    },
  });
}

export function useExtractCourseCLOs() {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: ({ courseId, documentId }: { courseId: string; documentId?: string | null }) =>
      coursesApi.extractCourseCLOs(courseId, { document_id: documentId ?? null }),
    onSuccess: (_data, variables) => {
      void queryClient.invalidateQueries({ queryKey: ['courses', variables.courseId, 'clos'] });
      void queryClient.invalidateQueries({ queryKey: ['courses', variables.courseId, 'chapters'] });
      void queryClient.invalidateQueries({ queryKey: ['courses', variables.courseId] });
    },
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
    }) => coursesApi.setChapterCLOs(courseId, chapterId, { clo_ids: cloIds }),
    onSuccess: (_data, variables) => {
      void queryClient.invalidateQueries({
        queryKey: ['courses', variables.courseId, 'chapters', variables.chapterId],
      });
      void queryClient.invalidateQueries({ queryKey: ['courses', variables.courseId, 'chapters'] });
      void queryClient.invalidateQueries({ queryKey: ['courses', variables.courseId, 'clos'] });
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
    mutationFn: (input: string | { bankId: string; resume?: boolean }) => {
      if (typeof input === 'string') {
        return practiceApi.startAttempt(input);
      }
      return practiceApi.startAttempt(input.bankId, { resume: input.resume });
    },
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
