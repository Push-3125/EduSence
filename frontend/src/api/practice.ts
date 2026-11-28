import type {
  AttemptDetailDTO,
  AttemptListQueryParams,
  AttemptResultDTO,
  BankStatisticsDTO,
  PaginatedResult,
  SaveDraftAttemptRequest,
  StartAttemptDTO,
  SubmitAttemptRequest,
} from '../types';
import { getApiBaseUrl, isMockEnabled } from '../lib/env';
import { resolveMockRequest } from '../mocks/handlers';
import { downloadAuthenticatedBlob } from './downloadBlob';
import { requestData, requestDataWithMeta } from './httpClient';
import { tokenStorage } from './tokenStorage';

export async function startAttempt(
  bank_id: string,
  options?: { resume?: boolean }
): Promise<StartAttemptDTO> {
  return requestData<StartAttemptDTO>(`/api/v1/practice/banks/${bank_id}/attempts`, {
    method: 'POST',
    query: options?.resume ? { resume: true } : undefined,
  });
}

export async function saveAttemptDraft(
  attempt_id: string,
  payload: SaveDraftAttemptRequest
): Promise<AttemptDetailDTO> {
  return requestData<AttemptDetailDTO>(`/api/v1/practice/attempts/${attempt_id}/draft`, {
    method: 'PATCH',
    body: payload,
  });
}

/**
 * Flush draft answers during pagehide/tab-close using fetch keepalive so the
 * browser does not cancel the request when the tab unloads.
 */
export function saveAttemptDraftKeepalive(
  attempt_id: string,
  payload: SaveDraftAttemptRequest
): void {
  const path = `/api/v1/practice/attempts/${attempt_id}/draft`;
  if (isMockEnabled()) {
    void resolveMockRequest({
      method: 'PATCH',
      path,
      body: payload,
    });
    return;
  }

  if (typeof fetch === 'undefined') return;
  const headers: Record<string, string> = {
    'Content-Type': 'application/json',
  };
  const token = tokenStorage.getAccessToken();
  if (token) {
    headers['Authorization'] = `Bearer ${token}`;
  }
  try {
    void fetch(`${getApiBaseUrl()}${path}`, {
      method: 'PATCH',
      headers,
      body: JSON.stringify(payload),
      keepalive: true,
    });
  } catch {
    // Ignore keepalive network errors during tab unload; localStorage backup remains intact
  }
}

export async function listAttempts(
  params?: AttemptListQueryParams
): Promise<PaginatedResult<AttemptDetailDTO[], Record<string, unknown> | null>> {
  return requestDataWithMeta<AttemptDetailDTO[], Record<string, unknown> | null>(
    '/api/v1/practice/attempts',
    {
      method: 'GET',
      query: {
        bank_id: params?.bank_id,
        skip: params?.skip ?? 0,
        limit: params?.limit ?? 50,
      },
    }
  );
}

export async function getAttempt(attempt_id: string): Promise<AttemptDetailDTO> {
  return requestData<AttemptDetailDTO>(`/api/v1/practice/attempts/${attempt_id}`, {
    method: 'GET',
  });
}

export async function submitAttempt(
  attempt_id: string,
  payload: SubmitAttemptRequest
): Promise<AttemptResultDTO> {
  return requestData<AttemptResultDTO>(`/api/v1/practice/attempts/${attempt_id}/submit`, {
    method: 'POST',
    body: payload,
  });
}

export async function regradeAttempt(attempt_id: string): Promise<AttemptResultDTO> {
  return requestData<AttemptResultDTO>(`/api/v1/practice/attempts/${attempt_id}/regrade`, {
    method: 'POST',
  });
}

export async function getBankStatistics(bank_id: string): Promise<BankStatisticsDTO> {
  return requestData<BankStatisticsDTO>(`/api/v1/practice/banks/${bank_id}/statistics`, {
    method: 'GET',
  });
}

export async function exportPracticeAttempt(attempt_id: string): Promise<void> {
  await downloadAuthenticatedBlob(
    `/api/v1/practice/attempts/${attempt_id}/export?format=docx`,
    'edusense_xem_lai_bai_lam.docx'
  );
}
