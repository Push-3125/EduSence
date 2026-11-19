import type {
  ScheduleActionResponse,
  ScheduleCreateRequest,
  ScheduleData,
  ScheduleListData,
  ScheduleListQueryParams,
  SessionData,
  SessionListData,
  SessionListQueryParams,
  SessionStatusUpdateRequest,
} from '../types';
import { requestData, requestEnvelope } from './httpClient';

export async function createSchedule(payload: ScheduleCreateRequest): Promise<ScheduleData> {
  return requestData<ScheduleData>('/api/v1/schedules', {
    method: 'POST',
    body: payload,
  });
}

export async function listSchedules(params?: ScheduleListQueryParams): Promise<ScheduleListData> {
  return requestData<ScheduleListData>('/api/v1/schedules', {
    method: 'GET',
    query: {
      course_id: params?.course_id,
      skip: params?.skip ?? 0,
      limit: params?.limit ?? 50,
    },
  });
}

export async function listSessions(params?: SessionListQueryParams): Promise<SessionListData> {
  return requestData<SessionListData>('/api/v1/schedules/sessions', {
    method: 'GET',
    query: {
      schedule_id: params?.schedule_id,
      from_date: params?.from_date,
      to_date: params?.to_date,
      status: params?.status,
    },
  });
}

export async function updateSessionStatus(
  session_id: string,
  payload: SessionStatusUpdateRequest
): Promise<SessionData> {
  return requestData<SessionData>(`/api/v1/schedules/sessions/${session_id}`, {
    method: 'PATCH',
    body: payload,
  });
}

export async function getSchedule(schedule_id: string): Promise<ScheduleData> {
  return requestData<ScheduleData>(`/api/v1/schedules/${schedule_id}`, {
    method: 'GET',
  });
}

export async function deleteSchedule(schedule_id: string): Promise<ScheduleActionResponse> {
  return requestEnvelope<ScheduleActionResponse>(`/api/v1/schedules/${schedule_id}`, {
    method: 'DELETE',
  });
}
