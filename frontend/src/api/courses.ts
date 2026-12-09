import type {
  ChapterDetailData,
  ChapterSummarizeRequest,
  ChapterSummaryUpdateRequest,
  CourseActionResponse,
  CourseChapterListData,
  CourseCreateRequest,
  CourseData,
  CourseListData,
  CourseListQueryParams,
  CourseSummaryData,
  CourseSummaryRequest,
  CourseSummaryUpdateRequest,
  CourseUpdateRequest,
} from '../types';
import { requestData, requestEnvelope } from './httpClient';

export async function createCourse(payload: CourseCreateRequest): Promise<CourseData> {
  return requestData<CourseData>('/api/v1/courses', {
    method: 'POST',
    body: payload,
  });
}

export async function listCourses(params?: CourseListQueryParams): Promise<CourseListData> {
  return requestData<CourseListData>('/api/v1/courses', {
    method: 'GET',
    query: {
      status: params?.status,
      semester: params?.semester,
      academic_year: params?.academic_year,
      skip: params?.skip ?? 0,
      limit: params?.limit ?? 50,
    },
  });
}

export async function getCourse(course_id: string): Promise<CourseData> {
  return requestData<CourseData>(`/api/v1/courses/${course_id}`, {
    method: 'GET',
  });
}

export async function updateCoursePut(
  course_id: string,
  payload: CourseUpdateRequest
): Promise<CourseData> {
  return requestData<CourseData>(`/api/v1/courses/${course_id}`, {
    method: 'PUT',
    body: payload,
  });
}

export async function updateCoursePatch(
  course_id: string,
  payload: CourseUpdateRequest
): Promise<CourseData> {
  return requestData<CourseData>(`/api/v1/courses/${course_id}`, {
    method: 'PATCH',
    body: payload,
  });
}

export async function deleteCourse(course_id: string): Promise<CourseActionResponse> {
  return requestEnvelope<CourseActionResponse>(`/api/v1/courses/${course_id}`, {
    method: 'DELETE',
  });
}

export async function archiveCourse(course_id: string): Promise<CourseData> {
  return requestData<CourseData>(`/api/v1/courses/${course_id}/archive`, {
    method: 'POST',
  });
}

export async function getCourseSummary(course_id: string): Promise<CourseSummaryData | null> {
  return requestData<CourseSummaryData | null>(`/api/v1/courses/${course_id}/summary`, {
    method: 'GET',
  });
}

export async function generateCourseSummary(
  course_id: string,
  payload: CourseSummaryRequest
): Promise<CourseSummaryData | null> {
  return requestData<CourseSummaryData | null>(`/api/v1/courses/${course_id}/summary`, {
    method: 'POST',
    body: payload,
    timeoutMs: 120000,
  });
}

export async function listCourseChapters(course_id: string): Promise<CourseChapterListData> {
  return requestData<CourseChapterListData>(`/api/v1/courses/${course_id}/chapters`, {
    method: 'GET',
  });
}

export async function getCourseChapterDetail(
  course_id: string,
  chapter_id: string
): Promise<ChapterDetailData> {
  return requestData<ChapterDetailData>(
    `/api/v1/courses/${course_id}/chapters/${chapter_id}`,
    {
      method: 'GET',
    }
  );
}

export async function editCourseSummary(
  course_id: string,
  payload: CourseSummaryUpdateRequest
): Promise<CourseSummaryData> {
  return requestData<CourseSummaryData>(`/api/v1/courses/${course_id}/summary`, {
    method: 'PATCH',
    body: payload,
  });
}

export async function summarizeCourseChapter(
  course_id: string,
  chapter_id: string,
  payload?: ChapterSummarizeRequest
): Promise<ChapterDetailData> {
  return requestData<ChapterDetailData>(
    `/api/v1/courses/${course_id}/chapters/${chapter_id}/summarize`,
    {
      method: 'POST',
      body: payload ?? { confirm_overwrite: false },
      timeoutMs: 120000,
    }
  );
}

export async function editCourseChapterSummary(
  course_id: string,
  chapter_id: string,
  payload: ChapterSummaryUpdateRequest
): Promise<ChapterDetailData> {
  return requestData<ChapterDetailData>(
    `/api/v1/courses/${course_id}/chapters/${chapter_id}/summary`,
    {
      method: 'PATCH',
      body: payload,
    }
  );
}

export async function acknowledgeFinalExamPrompt(course_id: string): Promise<CourseData> {
  return requestData<CourseData>(`/api/v1/courses/${course_id}/final-exam-prompt/ack`, {
    method: 'POST',
  });
}
