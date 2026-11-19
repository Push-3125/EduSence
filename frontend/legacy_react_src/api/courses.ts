import type {
  CourseActionResponse,
  CourseCreateRequest,
  CourseData,
  CourseListData,
  CourseListQueryParams,
  CourseSummaryData,
  CourseSummaryRequest,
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
  });
}
