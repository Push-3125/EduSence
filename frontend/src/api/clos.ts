import type {
  CLOCreateRequest,
  CLOData,
  CLOExtractRequest,
  CLOUpdateRequest,
  CourseActionResponse,
} from '../types';
import { requestData, requestEnvelope } from './httpClient';

export async function listCourseCLOs(courseId: string): Promise<CLOData[]> {
  return requestData<CLOData[]>(`/api/v1/courses/${courseId}/clos`, {
    method: 'GET',
  });
}

export async function createCourseCLO(
  courseId: string,
  payload: CLOCreateRequest,
): Promise<CLOData> {
  return requestData<CLOData>(`/api/v1/courses/${courseId}/clos`, {
    method: 'POST',
    body: payload,
  });
}

export async function updateCourseCLO(
  courseId: string,
  cloId: string,
  payload: CLOUpdateRequest,
): Promise<CLOData> {
  return requestData<CLOData>(`/api/v1/courses/${courseId}/clos/${cloId}`, {
    method: 'PATCH',
    body: payload,
  });
}

export async function deleteCourseCLO(
  courseId: string,
  cloId: string,
): Promise<CourseActionResponse> {
  return requestEnvelope<CourseActionResponse>(`/api/v1/courses/${courseId}/clos/${cloId}`, {
    method: 'DELETE',
  });
}

export async function extractCourseCLOs(
  courseId: string,
  payload?: CLOExtractRequest,
): Promise<CLOData[]> {
  return requestData<CLOData[]>(`/api/v1/courses/${courseId}/clos/extract`, {
    method: 'POST',
    body: payload ?? {},
    timeoutMs: 120000,
  });
}

export async function autoMapCourseCLOs(
  courseId: string,
): Promise<Record<string, string[]>> {
  return requestData<Record<string, string[]>>(`/api/v1/courses/${courseId}/clos/auto-map`, {
    method: 'POST',
    timeoutMs: 120000,
  });
}

export async function getChapterCLOs(
  courseId: string,
  chapterId: string,
): Promise<CLOData[]> {
  return requestData<CLOData[]>(`/api/v1/courses/${courseId}/chapters/${chapterId}/clos`, {
    method: 'GET',
  });
}

export async function setChapterCLOs(
  courseId: string,
  chapterId: string,
  cloIds: string[],
): Promise<CLOData[]> {
  return requestData<CLOData[]>(`/api/v1/courses/${courseId}/chapters/${chapterId}/clos`, {
    method: 'PUT',
    body: { clo_ids: cloIds },
  });
}
