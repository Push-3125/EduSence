import type {
  AssignmentActionResponse,
  AssignmentCreateRequest,
  AssignmentData,
  AssignmentFileData,
  AssignmentListData,
  AssignmentListQueryParams,
  AssignmentUpdateRequest,
} from '../types';
import { requestData, requestEnvelope } from './httpClient';

export async function createAssignment(payload: AssignmentCreateRequest): Promise<AssignmentData> {
  return requestData<AssignmentData>('/api/v1/assignments', {
    method: 'POST',
    body: payload,
  });
}

export async function listAssignments(
  params?: AssignmentListQueryParams
): Promise<AssignmentListData> {
  return requestData<AssignmentListData>('/api/v1/assignments', {
    method: 'GET',
    query: {
      course_id: params?.course_id,
      status: params?.status,
      priority: params?.priority,
      skip: params?.skip ?? 0,
      limit: params?.limit ?? 50,
    },
  });
}

export async function getAssignment(assignment_id: string): Promise<AssignmentData> {
  return requestData<AssignmentData>(`/api/v1/assignments/${assignment_id}`, {
    method: 'GET',
  });
}

export async function updateAssignment(
  assignment_id: string,
  payload: AssignmentUpdateRequest
): Promise<AssignmentData> {
  return requestData<AssignmentData>(`/api/v1/assignments/${assignment_id}`, {
    method: 'PUT',
    body: payload,
  });
}

export async function patchAssignment(
  assignment_id: string,
  payload: AssignmentUpdateRequest
): Promise<AssignmentData> {
  return requestData<AssignmentData>(`/api/v1/assignments/${assignment_id}`, {
    method: 'PATCH',
    body: payload,
  });
}

export async function deleteAssignment(assignment_id: string): Promise<AssignmentActionResponse> {
  return requestEnvelope<AssignmentActionResponse>(`/api/v1/assignments/${assignment_id}`, {
    method: 'DELETE',
  });
}

export async function uploadAssignmentFile(
  assignment_id: string,
  file: File
): Promise<AssignmentFileData> {
  const formData = new FormData();
  formData.append('file', file);
  return requestData<AssignmentFileData>(`/api/v1/assignments/${assignment_id}/files`, {
    method: 'POST',
    body: formData,
  });
}

export async function deleteAssignmentFile(
  assignment_id: string,
  file_id: string
): Promise<AssignmentActionResponse> {
  return requestEnvelope<AssignmentActionResponse>(
    `/api/v1/assignments/${assignment_id}/files/${file_id}`,
    {
      method: 'DELETE',
    }
  );
}

export async function triggerAssignmentAIReview(assignment_id: string): Promise<AssignmentData> {
  return requestData<AssignmentData>(`/api/v1/assignments/${assignment_id}/ai-review`, {
    method: 'POST',
  });
}
