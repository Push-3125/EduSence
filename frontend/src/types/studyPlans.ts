export interface GenerateStudyPlanRequest {
  name?: string | null;
  start_date: string;
  end_date: string;
  target_goals?: string | null;
}

export interface CreateStudyPlanRequest {
  name: string;
  start_date: string;
  end_date: string;
  description?: string | null;
}

export interface StudyPlanItemDTO {
  id: string;
  study_plan_id: string;
  course_id?: string | null;
  title: string;
  description?: string | null;
  scheduled_start: string;
  scheduled_end?: string | null;
  status?: string;
  completed_at?: string | null;
  accepted_at?: string | null;
  display_order?: number;
  created_at: string;
  updated_at: string;
}

export interface StudyPlanDTO {
  id: string;
  user_id: string;
  name: string;
  description?: string | null;
  start_date: string;
  end_date: string;
  status?: string;
  generated_by_ai?: boolean;
  created_at: string;
  updated_at: string;
  items?: StudyPlanItemDTO[];
}

export interface UpdatePlanItemStatusRequest {
  status: string;
}

export interface BulkItemActionRequest {
  action: string;
  item_ids?: string[] | null;
}

export interface BulkItemActionData {
  updated_count: number;
}

export interface StudyPlanListQueryParams {
  skip?: number;
  limit?: number;
  status?: string | null;
}

export interface StudyPlanResponse {
  success?: boolean;
  data: StudyPlanDTO;
  message?: string;
}

export interface StudyPlanListResponse {
  success?: boolean;
  data: StudyPlanDTO[];
  message?: string;
  meta?: Record<string, unknown> | null;
}

export interface StudyPlanItemResponse {
  success?: boolean;
  data: StudyPlanItemDTO;
  message?: string;
}

export interface BulkItemActionResponse {
  success?: boolean;
  data: BulkItemActionData;
  message?: string;
}

export interface app__api__v1__study_plans__DeleteResponse {
  success?: boolean;
  data?: Record<string, unknown> | null;
  message?: string;
}
