export interface CourseCreateRequest {
  name: string;
  course_code?: string | null;
  description?: string | null;
  instructor?: string | null;
  semester?: string | null;
  academic_year?: string | null;
  status?: string;
}

export interface CourseUpdateRequest {
  name?: string | null;
  course_code?: string | null;
  description?: string | null;
  instructor?: string | null;
  semester?: string | null;
  academic_year?: string | null;
  status?: string | null;
}

export interface CourseData {
  id: string;
  user_id: string;
  course_code?: string | null;
  name: string;
  description?: string | null;
  instructor?: string | null;
  semester?: string | null;
  academic_year?: string | null;
  status: string;
  created_at: string;
  updated_at: string;
}

export interface CourseListData {
  items: CourseData[];
  total: number;
  skip: number;
  limit: number;
}

export interface CourseActionResponse {
  success?: boolean;
  message: string;
}

export interface CourseSummaryRequest {
  force_refresh?: boolean;
}

export interface CourseChapterItem {
  chapter_index: number;
  title: string;
  chapter_name?: string;
  description?: string;
  summary?: string;
  key_topics?: string[];
}

export interface CourseKeyConceptItem {
  concept?: string;
  term?: string;
  definition: string;
  chapter_index?: number;
}

export interface CourseSummaryData {
  id: string;
  course_id: string;
  overview: string;
  chapters: CourseChapterItem[];
  key_concepts: CourseKeyConceptItem[];
  status: string;
  source_document_ids: string[];
  created_at: string;
  updated_at: string;
}

export interface CourseListQueryParams {
  status?: string | null;
  semester?: string | null;
  academic_year?: string | null;
  skip?: number;
  limit?: number;
}

export interface CourseResponse {
  success?: boolean;
  data: CourseData;
  message?: string;
}

export interface CourseListResponse {
  success?: boolean;
  data: CourseListData;
  message?: string;
}

export interface CourseSummaryResponse {
  success?: boolean;
  data?: CourseSummaryData | null;
  message?: string;
}
