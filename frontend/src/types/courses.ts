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
  has_syllabus?: boolean;
  syllabus_clos?: unknown[];
  reference_mode?: 'syllabus' | 'content_driven' | string;
  syllabus_status_message?: string | null;
  final_exam_prompted_at?: string | null;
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
  summary_scope_mode?: 'chapter_current' | 'chapter_cluster' | 'document_outline' | string;
  chapter_ids?: string[] | null;
  confirm_overwrite?: boolean;
}

export interface CourseSummaryUpdateRequest {
  overview?: string | null;
  chapters?: CourseChapterItem[] | null;
  key_concepts?: CourseKeyConceptItem[] | null;
}

export interface ChapterSummarizeRequest {
  confirm_overwrite?: boolean;
}

export interface ChapterSummaryUpdateRequest {
  title?: string | null;
  short_description?: string | null;
  detailed_summary?: string | null;
  key_topics?: string[] | null;
  key_concepts?: CourseKeyConceptItem[] | null;
}

export interface CLOData {
  id: string;
  course_id: string;
  code: string;
  description: string;
  source: 'manual' | 'syllabus_ai' | string;
  created_at: string;
  updated_at: string;
}

export interface CLOCreateRequest {
  code: string;
  description: string;
}

export interface CLOUpdateRequest {
  code?: string | null;
  description?: string | null;
}

export interface CLOExtractRequest {
  document_id?: string | null;
}

export interface ChapterCLOMappingRequest {
  clo_ids: string[];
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
  is_edited?: boolean;
  clo_ids?: string[];
  summary_scope_mode?: string;
  has_syllabus?: boolean;
  reference_mode?: 'syllabus' | 'content_driven' | string;
  syllabus_status_message?: string | null;
  created_at: string;
  updated_at: string;
}

export interface ChapterListItemData {
  id: string;
  chapter_index: number;
  title: string;
  short_description: string;
  source_document_id?: string | null;
  start_page?: number | null;
  end_page?: number | null;
  source_mode?: 'lecture_1to1' | 'textbook_toc' | string;
  status?: string;
  is_edited?: boolean;
  has_summary?: boolean;
  clo_ids?: string[];
  summary_scope_mode?: string;
  updated_at: string;
}

export interface CourseChapterListData {
  items: ChapterListItemData[];
  total: number;
  has_syllabus: boolean;
  reference_mode: 'syllabus' | 'content_driven' | string;
  syllabus_status_message?: string | null;
}

export interface ChapterDetailData {
  id: string;
  course_id: string;
  course_title: string;
  chapter_index: number;
  title: string;
  short_description: string;
  detailed_summary: string;
  key_topics: string[];
  key_concepts: CourseKeyConceptItem[];
  source_document_id?: string | null;
  start_page?: number | null;
  end_page?: number | null;
  start_chunk_index?: number | null;
  end_chunk_index?: number | null;
  source_mode?: 'lecture_1to1' | 'textbook_toc' | string;
  status?: string;
  is_edited?: boolean;
  has_summary?: boolean;
  clo_ids?: string[];
  summary_scope_mode?: string;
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
  has_syllabus?: boolean;
  reference_mode?: string;
  syllabus_status_message?: string | null;
  message?: string;
}

export interface CourseChapterListResponse {
  success?: boolean;
  data: CourseChapterListData;
  message?: string;
}

export interface CourseChapterDetailResponse {
  success?: boolean;
  data: ChapterDetailData;
  message?: string;
}

export const DEFAULT_CONTENT_DRIVEN_SYLLABUS_MESSAGE =
  'Môn học chưa có Đề cương — nội dung AI đang được tổng hợp trực tiếp từ tài liệu bài giảng';

export interface DisplayChapterCardItem {
  linkId: string;
  chapter_index: number;
  title: string;
  short_description: string;
  status?: string;
  has_summary?: boolean;
  is_edited?: boolean;
  clo_ids?: string[];
}

export function normalizeCourseChaptersList(
  cachedChapters: ChapterListItemData[],
  summaryChapters: CourseChapterItem[] = []
): DisplayChapterCardItem[] {
  if (cachedChapters.length > 0) {
    return cachedChapters.map((chap) => ({
      linkId: chap.id,
      chapter_index: chap.chapter_index,
      title: chap.title || `Chương ${chap.chapter_index}`,
      short_description: chap.short_description,
      status: chap.status,
      has_summary: chap.has_summary ?? (chap.status === 'completed' || chap.status === 'ready'),
      is_edited: Boolean(chap.is_edited),
      clo_ids: Array.isArray(chap.clo_ids) ? chap.clo_ids : [],
    }));
  }
  return summaryChapters.map((chap, idx) => {
    const chapNum = typeof chap.chapter_index === 'number' ? chap.chapter_index : idx + 1;
    return {
      linkId: String(chapNum),
      chapter_index: chapNum,
      title: chap.title || `Chương ${chapNum}`,
      short_description: chap.description || chap.summary || '',
      status: 'completed',
      has_summary: true,
      is_edited: false,
      clo_ids: [],
    };
  });
}

export function resolveSyllabusBannerState(params: {
  course?: Pick<CourseData, 'has_syllabus' | 'syllabus_status_message'> | null;
  chapterList?: Pick<CourseChapterListData, 'has_syllabus' | 'syllabus_status_message'> | null;
  summary?: Pick<CourseSummaryData, 'has_syllabus' | 'syllabus_status_message'> | null;
}): { hasSyllabus: boolean; statusMessage: string } {
  const hasSyllabus = Boolean(
    params.course?.has_syllabus ??
      params.chapterList?.has_syllabus ??
      params.summary?.has_syllabus
  );
  const statusMessage =
    params.course?.syllabus_status_message ||
    params.chapterList?.syllabus_status_message ||
    params.summary?.syllabus_status_message ||
    DEFAULT_CONTENT_DRIVEN_SYLLABUS_MESSAGE;
  return { hasSyllabus, statusMessage };
}
