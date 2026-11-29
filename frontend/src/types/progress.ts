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

export interface WeaknessProfileData {
  course_id: string;
  target_type: 'chapter' | 'clo' | string;
  chapter_id?: string | null;
  clo_id?: string | null;
  topic_name: string;
  weighted_score: number;
  weighted_score_pct: number;
  questions_answered: number;
  is_weak: boolean;
  priority_rank?: number | null;
  last_attempt_at?: string | null;
  summary_url: string;
  practice_url: string;
}

export interface CourseWeaknessAnalysisData {
  course_id: string;
  course_name: string;
  weak_chapters: WeaknessProfileData[];
  weak_clos: WeaknessProfileData[];
  all_profiles: WeaknessProfileData[];
  recommended_practice_url?: string | null;
  remediation_summary?: string | null;
}

export interface StudyPlanBoostData {
  study_plan_id?: string | null;
  items_added: number;
  added_titles: string[];
}
