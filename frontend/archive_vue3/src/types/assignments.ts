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
