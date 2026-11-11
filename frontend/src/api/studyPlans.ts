import type {
  app__api__v1__study_plans__DeleteResponse,
  BulkItemActionData,
  BulkItemActionRequest,
  CreateStudyPlanRequest,
  GenerateStudyPlanRequest,
  PaginatedResult,
  StudyPlanDTO,
  StudyPlanItemDTO,
  StudyPlanListQueryParams,
  UpdatePlanItemStatusRequest,
} from '../types';
import { requestData, requestDataWithMeta, requestEnvelope } from './httpClient';

export type GeneratePlanResponse =
  | StudyPlanDTO
  | {
      job_id: string;
      status: string;
      plan_id?: string | null;
    };

export async function generateStudyPlan(
  payload: GenerateStudyPlanRequest,
  sync = false
): Promise<GeneratePlanResponse> {
  return requestData<GeneratePlanResponse>(
    `/api/v1/study-plans/generate${sync ? '?sync=true' : ''}`,
    {
      method: 'POST',
      body: payload,
    }
  );
}

export async function createStudyPlan(payload: CreateStudyPlanRequest): Promise<StudyPlanDTO> {
  return requestData<StudyPlanDTO>('/api/v1/study-plans', {
    method: 'POST',
    body: payload,
  });
}

export async function listStudyPlans(
  params?: StudyPlanListQueryParams
): Promise<PaginatedResult<StudyPlanDTO[], Record<string, unknown> | null>> {
  return requestDataWithMeta<StudyPlanDTO[], Record<string, unknown> | null>('/api/v1/study-plans', {
    method: 'GET',
    query: {
      skip: params?.skip ?? 0,
      limit: params?.limit ?? 50,
      status: params?.status,
    },
  });
}

export async function getStudyPlan(id: string): Promise<StudyPlanDTO> {
  return requestData<StudyPlanDTO>(`/api/v1/study-plans/${id}`, {
    method: 'GET',
  });
}

export async function deleteStudyPlan(
  id: string
): Promise<app__api__v1__study_plans__DeleteResponse> {
  return requestEnvelope<app__api__v1__study_plans__DeleteResponse>(`/api/v1/study-plans/${id}`, {
    method: 'DELETE',
  });
}

export async function updateStudyPlanItemStatus(
  id: string,
  item_id: string,
  payload: UpdatePlanItemStatusRequest
): Promise<StudyPlanItemDTO> {
  return requestData<StudyPlanItemDTO>(`/api/v1/study-plans/${id}/items/${item_id}`, {
    method: 'PATCH',
    body: payload,
  });
}

export async function acceptStudyPlanItem(
  plan_id: string,
  item_id: string
): Promise<StudyPlanItemDTO> {
  return requestData<StudyPlanItemDTO>(`/api/v1/study-plans/${plan_id}/items/${item_id}/accept`, {
    method: 'POST',
  });
}

export async function dismissStudyPlanItem(
  plan_id: string,
  item_id: string
): Promise<StudyPlanItemDTO> {
  return requestData<StudyPlanItemDTO>(`/api/v1/study-plans/${plan_id}/items/${item_id}/dismiss`, {
    method: 'POST',
  });
}

export async function completeStudyPlanItem(
  plan_id: string,
  item_id: string
): Promise<StudyPlanItemDTO> {
  return requestData<StudyPlanItemDTO>(
    `/api/v1/study-plans/${plan_id}/items/${item_id}/complete`,
    {
      method: 'POST',
    }
  );
}

export async function bulkStudyPlanItemsAction(
  plan_id: string,
  payload: BulkItemActionRequest
): Promise<BulkItemActionData> {
  return requestData<BulkItemActionData>(`/api/v1/study-plans/${plan_id}/items/bulk`, {
    method: 'POST',
    body: payload,
  });
}
