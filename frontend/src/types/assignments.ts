export interface AssignmentCreateRequest {
  course_id: string;
  title: string;
  description?: string | null;
  due_at?: string | null;
  priority?: string;
  status?: string;
}

export interface AssignmentUpdateRequest {
  course_id?: string | null;
  title?: string | null;
  description?: string | null;
  due_at?: string | null;
  priority?: string | null;
  status?: string | null;
}

export interface AssignmentFileData {
  id: string;
  assignment_id: string;
  file_name: string;
  file_type: string;
  file_size_bytes: number;
  created_at: string;
  download_url: string;
}

export interface AssignmentRubricCriterion {
  criterion: string;
  score: number;
  max_score: number;
  comment: string;
}

export interface AssignmentData {
  id: string;
  course_id: string;
  title: string;
  description?: string | null;
  due_at?: string | null;
  priority: string;
  status: string;
  completed_at?: string | null;
  created_at: string;
  updated_at: string;
  ai_review_status?: 'none' | 'grading' | 'graded' | 'grading_failed' | string;
  ai_score?: number | null;
  ai_max_score?: number;
  ai_feedback?: string | null;
  ai_rubric_breakdown?: AssignmentRubricCriterion[] | null;
  ai_reviewed_at?: string | null;
  is_system_generated?: boolean;
  files?: AssignmentFileData[];
}

export interface AssignmentListData {
  items: AssignmentData[];
  total: number;
  skip: number;
  limit: number;
}

export interface AssignmentActionResponse {
  success?: boolean;
  message: string;
}

export interface AssignmentListQueryParams {
  course_id?: string | null;
  status?: string | null;
  priority?: string | null;
  skip?: number;
  limit?: number;
}

export interface AssignmentResponse {
  success?: boolean;
  data: AssignmentData;
  message?: string;
}

export interface AssignmentListResponse {
  success?: boolean;
  data: AssignmentListData;
  message?: string;
}
