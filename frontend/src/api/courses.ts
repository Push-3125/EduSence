import type {
  ChapterCLOMappingRequest,
  ChapterDetailData,
  ChapterSummarizeRequest,
  CLOCreateRequest,
  CLOExtractRequest,
  CLOUpdateRequest,
  CourseActionResponse,
  CourseChapterListData,
  CourseCLODTO,
  CourseCLOListData,
  CourseCreateRequest,
  CourseData,
  CourseListData,
  CourseListQueryParams,
  CourseSummaryData,
  CourseSummaryRequest,
  CourseUpdateRequest,
  SummaryInlineEditRequest,
  SummarySessionCreateRequest,
  SummarySessionData,
  SummarySessionListData,
  SummarySessionRerunRequest,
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

export async function updateCourseSummaryInline(
  course_id: string,
  payload: SummaryInlineEditRequest
): Promise<CourseSummaryData> {
  return requestData<CourseSummaryData>(`/api/v1/courses/${course_id}/summary`, {
    method: 'PATCH',
    body: payload,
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

export async function updateChapterSummaryInline(
  course_id: string,
  chapter_id: string,
  payload: SummaryInlineEditRequest
): Promise<ChapterDetailData> {
  return requestData<ChapterDetailData>(
    `/api/v1/courses/${course_id}/chapters/${chapter_id}/summary`,
    {
      method: 'PATCH',
      body: payload,
    }
  );
}

export async function summarizeChapterCurrent(
  course_id: string,
  chapter_id: string,
  payload?: ChapterSummarizeRequest
): Promise<ChapterDetailData> {
  return requestData<ChapterDetailData>(
    `/api/v1/courses/${course_id}/chapters/${chapter_id}/summary`,
    {
      method: 'POST',
      body: payload ?? { confirm_overwrite: false },
      timeoutMs: 120000,
    }
  );
}

// ---------------------------------------------------------------------------
// Course Learning Outcomes (CLO) API (YC 5)
// ---------------------------------------------------------------------------

export async function listCourseCLOs(course_id: string): Promise<CourseCLOListData> {
  return requestData<CourseCLOListData>(`/api/v1/courses/${course_id}/clos`, {
    method: 'GET',
  });
}

export async function createCourseCLO(
  course_id: string,
  payload: CLOCreateRequest
): Promise<CourseCLODTO> {
  return requestData<CourseCLODTO>(`/api/v1/courses/${course_id}/clos`, {
    method: 'POST',
    body: payload,
  });
}

export async function updateCourseCLO(
  course_id: string,
  clo_id: string,
  payload: CLOUpdateRequest
): Promise<CourseCLODTO> {
  return requestData<CourseCLODTO>(`/api/v1/courses/${course_id}/clos/${clo_id}`, {
    method: 'PATCH',
    body: payload,
  });
}

export async function deleteCourseCLO(
  course_id: string,
  clo_id: string
): Promise<CourseActionResponse> {
  return requestEnvelope<CourseActionResponse>(`/api/v1/courses/${course_id}/clos/${clo_id}`, {
    method: 'DELETE',
  });
}

export async function extractCourseCLOs(
  course_id: string,
  payload?: CLOExtractRequest
): Promise<CourseCLOListData> {
  return requestData<CourseCLOListData>(`/api/v1/courses/${course_id}/clos/extract`, {
    method: 'POST',
    body: payload ?? {},
    timeoutMs: 120000,
  });
}

export async function listChapterCLOs(
  course_id: string,
  chapter_id: string
): Promise<CourseCLODTO[]> {
  return requestData<CourseCLODTO[]>(
    `/api/v1/courses/${course_id}/chapters/${chapter_id}/clos`,
    {
      method: 'GET',
    }
  );
}

export async function setChapterCLOs(
  course_id: string,
  chapter_id: string,
  payload: ChapterCLOMappingRequest
): Promise<CourseCLODTO[]> {
  return requestData<CourseCLODTO[]>(
    `/api/v1/courses/${course_id}/chapters/${chapter_id}/clos`,
    {
      method: 'PUT',
      body: payload,
    }
  );
}

// ---------------------------------------------------------------------------
// Document-Scoped Summary Sessions API (YC 1 + YC 4 + YC 5)
// ---------------------------------------------------------------------------

export async function listSummarySessions(course_id: string): Promise<SummarySessionListData> {
  return requestData<SummarySessionListData>(`/api/v1/courses/${course_id}/summary-sessions`, {
    method: 'GET',
  });
}

export async function createSummarySession(
  course_id: string,
  payload: SummarySessionCreateRequest
): Promise<SummarySessionData> {
  return requestData<SummarySessionData>(`/api/v1/courses/${course_id}/summary-sessions`, {
    method: 'POST',
    body: payload,
    timeoutMs: 120000,
  });
}

export async function rerunSummarySession(
  course_id: string,
  session_id: string,
  payload: SummarySessionRerunRequest
): Promise<SummarySessionData> {
  return requestData<SummarySessionData>(
    `/api/v1/courses/${course_id}/summary-sessions/${session_id}/rerun`,
    {
      method: 'POST',
      body: payload,
      timeoutMs: 120000,
    }
  );
}

export async function updateSummarySessionInline(
  course_id: string,
  session_id: string,
  payload: SummaryInlineEditRequest
): Promise<SummarySessionData> {
  return requestData<SummarySessionData>(
    `/api/v1/courses/${course_id}/summary-sessions/${session_id}`,
    {
      method: 'PATCH',
      body: payload,
    }
  );
}

export async function deleteSummarySession(
  course_id: string,
  session_id: string
): Promise<CourseActionResponse> {
  return requestEnvelope<CourseActionResponse>(
    `/api/v1/courses/${course_id}/summary-sessions/${session_id}`,
    {
      method: 'DELETE',
    }
  );
}
