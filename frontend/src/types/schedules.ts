export interface ScheduleCreateRequest {
  course_id: string;
  day_of_week: number;
  start_time: string;
  end_time: string;
  start_date: string;
  end_date: string;
  location?: string | null;
}

export interface ScheduleData {
  id: string;
  course_id: string;
  day_of_week: number;
  start_time: string;
  end_time: string;
  start_date: string;
  end_date: string;
  location?: string | null;
  created_at: string;
  updated_at: string;
}

export interface ScheduleListData {
  items: ScheduleData[];
  total: number;
  skip: number;
  limit: number;
}

export interface ScheduleActionResponse {
  success?: boolean;
  message: string;
}

export interface SessionData {
  id: string;
  schedule_id: string;
  starts_at: string;
  ends_at: string;
  location?: string | null;
  status: string;
  created_at: string;
  updated_at: string;
}

export interface SessionListData {
  items: SessionData[];
  total: number;
}

export interface SessionStatusUpdateRequest {
  status: string;
}

export interface ScheduleListQueryParams {
  course_id?: string | null;
  skip?: number;
  limit?: number;
}

export interface SessionListQueryParams {
  schedule_id?: string | null;
  from_date?: string | null;
  to_date?: string | null;
  status?: string | null;
}

export interface ScheduleResponse {
  success?: boolean;
  data: ScheduleData;
  message?: string;
}

export interface ScheduleListResponse {
  success?: boolean;
  data: ScheduleListData;
  message?: string;
}

export interface SessionResponse {
  success?: boolean;
  data: SessionData;
  message?: string;
}

export interface SessionListResponse {
  success?: boolean;
  data: SessionListData;
  message?: string;
}
