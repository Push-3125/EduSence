import type {
  DeleteSummaryResponse,
  SummaryCreateQueryParams,
  SummaryCreateRequest,
  SummaryDTO,
  SummaryOrJobData,
  SummaryUpdateRequest,
} from '../types';
import { requestData, requestEnvelope } from './httpClient';

export async function createDocumentSummary(
  document_id: string,
  params?: SummaryCreateQueryParams,
  payload?: SummaryCreateRequest | null
): Promise<SummaryOrJobData> {
  return requestData<SummaryOrJobData>(`/api/v1/documents/${document_id}/summaries`, {
    method: 'POST',
    query: {
      async_mode: params?.async_mode ?? false,
      summary_scope_mode: params?.summary_scope_mode ?? 'chapter_current',
    },
    body: payload ?? undefined,
  });
}

export async function listDocumentSummaries(document_id: string): Promise<SummaryDTO[]> {
  return requestData<SummaryDTO[]>(`/api/v1/documents/${document_id}/summaries`, {
    method: 'GET',
  });
}

export async function getSummary(summary_id: string): Promise<SummaryDTO> {
  return requestData<SummaryDTO>(`/api/v1/summaries/${summary_id}`, {
    method: 'GET',
  });
}

export async function updateSummaryInline(
  summary_id: string,
  payload: SummaryUpdateRequest
): Promise<SummaryDTO> {
  return requestData<SummaryDTO>(`/api/v1/summaries/${summary_id}`, {
    method: 'PATCH',
    body: payload,
  });
}

export async function deleteSummary(summary_id: string): Promise<DeleteSummaryResponse> {
  return requestEnvelope<DeleteSummaryResponse>(`/api/v1/summaries/${summary_id}`, {
    method: 'DELETE',
  });
}
