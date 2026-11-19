export interface CourseProgressResponseData {
  course_id: string;
  course_name: string;
  course_code: string;
  assignments_total: number;
  assignments_completed: number;
  study_items_total: number;
  study_items_completed: number;
  progress_percent: number;
  risk_status: string;
  last_calculated_at: string;
}

export interface DashboardProgressResponseData {
  total_courses: number;
  overall_progress_percent: number;
  on_track_count: number;
  at_risk_count: number;
  overdue_count: number;
  courses: CourseProgressResponseData[];
  upcoming_urgent_deadlines: number;
}

export interface DashboardProgressResponse {
  success?: boolean;
  data: DashboardProgressResponseData;
  message?: string;
}

export interface CourseProgressListResponse {
  success?: boolean;
  data: CourseProgressResponseData[];
  message?: string;
}

export interface CourseProgressResponse {
  success?: boolean;
  data: CourseProgressResponseData;
  message?: string;
}
