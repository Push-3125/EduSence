export interface ExamCreateRequest {
  course_id: string;
  title: string;
  exam_at: string;
  duration_minutes?: number | null;
  location?: string | null;
  notes?: string | null;
}

export interface ExamUpdateRequest {
  course_id?: string | null;
  title?: string | null;
  exam_at?: string | null;
  duration_minutes?: number | null;
  location?: string | null;
  notes?: string | null;
}

export interface ExamData {
  id: string;
  course_id: string;
  title: string;
  exam_at: string;
  duration_minutes?: number | null;
  location?: string | null;
  notes?: string | null;
  created_at: string;
  updated_at: string;
}

export interface ExamListData {
  items: ExamData[];
  total: number;
  skip: number;
  limit: number;
}

export interface ExamActionResponse {
  success?: boolean;
  message: string;
}

export interface ExamListQueryParams {
  course_id?: string | null;
  upcoming_only?: boolean;
  skip?: number;
  limit?: number;
}

export interface ExamResponse {
  success?: boolean;
  data: ExamData;
  message?: string;
}

export interface ExamListResponse {
  success?: boolean;
  data: ExamListData;
  message?: string;
}
