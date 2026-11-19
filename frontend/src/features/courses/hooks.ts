import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import * as coursesApi from '../../api/courses';
import * as documentsApi from '../../api/documents';
import * as questionBanksApi from '../../api/questionBanks';
import * as practiceApi from '../../api/practice';
import * as assignmentsApi from '../../api/assignments';
import * as examsApi from '../../api/exams';
import type {
  Body_upload_document_api_v1_documents_upload_post,
  ChapterDetailData,
  CourseChapterListData,
  CourseCreateRequest,
  CourseData,
  CourseListData,
  CourseListQueryParams,
  CourseSummaryData,
  CourseUpdateRequest,
  DocumentListData,
  GenerateCourseQuestionsRequest,
  PaginatedResult,
  PracticeQuestionBankDTO,
  AttemptDetailDTO,
  AssignmentListData,
  ExamListData,
} from '../../types';

// Danh sách môn học với bộ lọc gửi lên server
export function useCourses(params?: CourseListQueryParams) {
  return useQuery<CourseListData>({
    queryKey: ['courses', params],
    queryFn: () => coursesApi.listCourses(params),
    staleTime: 30 * 1000,
  });
}

// Chi tiết một môn học
export function useCourse(courseId?: string) {
  return useQuery<CourseData>({
    queryKey: ['courses', courseId],
    queryFn: () => coursesApi.getCourse(courseId!),
    enabled: Boolean(courseId),
  });
}

// Tạo môn học mới
export function useCreateCourse() {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: (payload: CourseCreateRequest) => coursesApi.createCourse(payload),
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: ['courses'] });
    },
  });
}

// Cập nhật thông tin môn học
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
      queryClient.invalidateQueries({ queryKey: ['courses'] });
      queryClient.invalidateQueries({ queryKey: ['courses', variables.courseId] });
    },
  });
}

// Lưu trữ môn học
export function useArchiveCourse() {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: (courseId: string) => coursesApi.archiveCourse(courseId),
    onSuccess: (_data, courseId) => {
      queryClient.invalidateQueries({ queryKey: ['courses'] });
      queryClient.invalidateQueries({ queryKey: ['courses', courseId] });
    },
  });
}

// Xóa môn học
export function useDeleteCourse() {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: (courseId: string) => coursesApi.deleteCourse(courseId),
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: ['courses'] });
    },
  });
}

// Tài liệu theo môn học
export function useCourseDocuments(courseId?: string) {
  return useQuery<DocumentListData>({
    queryKey: ['documents', { courseId }],
    queryFn: () => documentsApi.listDocuments({ course_id: courseId }),
    enabled: Boolean(courseId),
    refetchInterval: 3000, // Tự động refetch để cập nhật trạng thái processing -> embedded
  });
}

// Tải tài liệu lên môn học
export function useUploadCourseDocument() {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: (payload: Body_upload_document_api_v1_documents_upload_post) =>
      documentsApi.uploadDocument(payload),
    onSuccess: (_data, variables) => {
      queryClient.invalidateQueries({ queryKey: ['documents'] });
      if (variables.course_id) {
        queryClient.invalidateQueries({ queryKey: ['courses', variables.course_id] });
        queryClient.invalidateQueries({
          queryKey: ['courses', variables.course_id, 'summary'],
        });
        queryClient.invalidateQueries({
          queryKey: ['courses', variables.course_id, 'chapters'],
        });
      }
    },
  });
}

// Thử lại bóc tách tài liệu bị lỗi
export function useRetryDocument() {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: (documentId: string) => documentsApi.retryDocument(documentId),
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: ['documents'] });
    },
  });
}

// Tóm tắt môn học (AI) kèm hỗ trợ polling khi đang chuẩn bị tóm tắt
export function useCourseSummary(
  courseId?: string,
  options?: {
    enabled?: boolean;
    refetchInterval?: number | false | ((query: any) => number | false | undefined);
  }
) {
  return useQuery<CourseSummaryData | null>({
    queryKey: ['courses', courseId, 'summary'],
    queryFn: () => coursesApi.getCourseSummary(courseId!),
    enabled: Boolean(courseId) && options?.enabled !== false,
    refetchInterval: options?.refetchInterval ?? false,
  });
}

// Kích hoạt sinh hoặc làm mới tóm tắt môn học
export function useGenerateCourseSummary() {
  const queryClient = useQueryClient();
  return useMutation({
    retry: false,
    mutationFn: ({
      courseId,
      force_refresh = false,
    }: {
      courseId: string;
      force_refresh?: boolean;
    }) => coursesApi.generateCourseSummary(courseId, { force_refresh }),
    onSuccess: (_data, variables) => {
      queryClient.invalidateQueries({
        queryKey: ['courses', variables.courseId, 'summary'],
      });
      queryClient.invalidateQueries({
        queryKey: ['courses', variables.courseId, 'chapters'],
      });
    },
  });
}

// Danh sách ngân hàng câu hỏi theo môn học
export function useCourseQuestionBanks(courseId?: string) {
  return useQuery<PaginatedResult<PracticeQuestionBankDTO[], Record<string, unknown> | null>>({
    queryKey: ['question-banks', { courseId }],
    queryFn: () => questionBanksApi.listQuestionBanks({ course_id: courseId }),
    enabled: Boolean(courseId),
  });
}

// Sinh bộ câu hỏi theo chương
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
      queryClient.invalidateQueries({ queryKey: ['question-banks'] });
    },
  });
}

// Lịch sử làm bài của bộ đề
export function useBankAttempts(bankId?: string) {
  return useQuery<PaginatedResult<AttemptDetailDTO[], Record<string, unknown> | null>>({
    queryKey: ['practice', 'attempts', { bankId }],
    queryFn: () => practiceApi.listAttempts({ bank_id: bankId }),
    enabled: Boolean(bankId),
  });
}

// Bắt đầu làm bài thi
export function useStartPracticeAttempt() {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: (bankId: string) => practiceApi.startAttempt(bankId),
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: ['practice', 'attempts'] });
    },
  });
}

// Danh sách bài tập môn học (Việc cần làm)
export function useCourseAssignments(courseId?: string) {
  return useQuery<AssignmentListData>({
    queryKey: ['assignments', { courseId }],
    queryFn: () => assignmentsApi.listAssignments({ course_id: courseId }),
    enabled: Boolean(courseId),
  });
}

// Danh sách chương đã bóc tách sẵn (0 AI tokens)
export function useCourseChapters(courseId?: string) {
  return useQuery<CourseChapterListData>({
    queryKey: ['courses', courseId, 'chapters'],
    queryFn: () => coursesApi.listCourseChapters(courseId!),
    enabled: Boolean(courseId),
    staleTime: 30 * 1000,
  });
}

// Chi tiết tóm tắt chương học phần (0 AI tokens)
export function useCourseChapterDetail(courseId?: string, chapterId?: string) {
  return useQuery<ChapterDetailData>({
    queryKey: ['courses', courseId, 'chapters', chapterId],
    queryFn: () => coursesApi.getCourseChapterDetail(courseId!, chapterId!),
    enabled: Boolean(courseId && chapterId),
    staleTime: 60 * 1000,
  });
}

// Lịch thi môn học
export function useCourseExams(courseId?: string) {
  return useQuery<ExamListData>({
    queryKey: ['exams', { courseId }],
    queryFn: () => examsApi.listExams({ course_id: courseId }),
    enabled: Boolean(courseId),
  });
}
