import type {
  ExamActionResponse,
  ExamCreateRequest,
  ExamData,
  ExamListData,
  ExamListQueryParams,
  ExamUpdateRequest,
} from '../types';
import { requestData, requestEnvelope } from './httpClient';

export async function createExam(payload: ExamCreateRequest): Promise<ExamData> {
  return requestData<ExamData>('/api/v1/exams', {
    method: 'POST',
    body: payload,
  });
}

export async function listExams(params?: ExamListQueryParams): Promise<ExamListData> {
  return requestData<ExamListData>('/api/v1/exams', {
    method: 'GET',
    query: {
      course_id: params?.course_id,
      upcoming_only: params?.upcoming_only ?? false,
      skip: params?.skip ?? 0,
      limit: params?.limit ?? 50,
    },
  });
}

export async function getExam(exam_id: string): Promise<ExamData> {
  return requestData<ExamData>(`/api/v1/exams/${exam_id}`, {
    method: 'GET',
  });
}

export async function updateExam(exam_id: string, payload: ExamUpdateRequest): Promise<ExamData> {
  return requestData<ExamData>(`/api/v1/exams/${exam_id}`, {
    method: 'PUT',
    body: payload,
  });
}

export async function patchExam(exam_id: string, payload: ExamUpdateRequest): Promise<ExamData> {
  return requestData<ExamData>(`/api/v1/exams/${exam_id}`, {
    method: 'PATCH',
    body: payload,
  });
}

export async function deleteExam(exam_id: string): Promise<ExamActionResponse> {
  return requestEnvelope<ExamActionResponse>(`/api/v1/exams/${exam_id}`, {
    method: 'DELETE',
  });
}
