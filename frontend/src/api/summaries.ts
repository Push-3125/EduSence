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
  const scopeMode = payload?.scope_mode ?? params?.scope_mode ?? 'chapter_current';
  return requestData<SummaryOrJobData>(`/api/v1/documents/${document_id}/summaries`, {
    method: 'POST',
    query: {
      async_mode: params?.async_mode ?? false,
      scope_mode: scopeMode,
      chapter_id: params?.chapter_id,
      overwrite_edited: params?.overwrite_edited,
    },
    body: payload ?? {
      scope_mode: scopeMode,
      chapter_id: params?.chapter_id ?? null,
      overwrite_edited: params?.overwrite_edited ?? false,
    },
    timeoutMs: 120000,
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

export async function updateSummary(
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
