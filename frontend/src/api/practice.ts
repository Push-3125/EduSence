import type {
  AttemptDetailDTO,
  AttemptListQueryParams,
  AttemptResultDTO,
  BankStatisticsDTO,
  PaginatedResult,
  StartAttemptDTO,
  SubmitAttemptRequest,
} from '../types';
import { requestData, requestDataWithMeta } from './httpClient';
import { downloadAuthenticatedBlob } from './downloadBlob';

export async function startAttempt(bank_id: string): Promise<StartAttemptDTO> {
  return requestData<StartAttemptDTO>(`/api/v1/practice/banks/${bank_id}/attempts`, {
    method: 'POST',
  });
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

export async function exportPracticeAttempt(
  attempt_id: string,
  format: 'pdf' | 'docx' = 'pdf',
): Promise<{ filename: string; size: number }> {
  return downloadAuthenticatedBlob(`/api/v1/practice/attempts/${attempt_id}/export`, {
    query: { format },
    fallbackFilename: `xem_lai_bai_lam.${format}`,
  });
}
