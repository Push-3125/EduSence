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

export interface WeakItemDTO {
  course_id: string;
  chapter_id?: string | null;
  chapter_index?: number | null;
  clo_id?: string | null;
  clo_code?: string | null;
  label: string;
  weighted_score: number;
  weighted_percentage: number;
  questions_answered: number;
  is_weak: boolean;
  priority_rank: number;
  summary_link: string;
  last_attempt_at?: string | null;
}

export interface WeaknessReviewPlanDTO {
  weak_ratio: number;
  reinforcement_ratio: number;
  recommended_difficulty: string;
  difficulty_progression: string[];
  weak_chapter_ids: string[];
  weak_clo_ids: string[];
  practice_url: string;
  summary_message: string;
}

export interface WeaknessAnalysisDTO {
  course_id?: string | null;
  weak_items: WeakItemDTO[];
  all_items: WeakItemDTO[];
  has_weaknesses: boolean;
  weakness_threshold: number;
  recovery_threshold: number;
  min_questions: number;
  review_plan?: WeaknessReviewPlanDTO | null;
}
