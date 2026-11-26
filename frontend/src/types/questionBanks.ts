import type { ConfidenceBreakdown, ConfidenceLevel } from '../utils/confidence';

export type BackendQuizPreset = 'chapter_review' | 'midterm' | 'final';
export type FrontendQuizPreset = 'chapter_quiz' | 'midterm_exam' | 'final_exam' | BackendQuizPreset;
export type QuestionType = 'multiple_choice' | 'short_answer' | 'essay';
export type DifficultyLevel = 'easy' | 'medium' | 'hard';
export type ExportFileFormat = 'pdf' | 'docx';
export type QuestionBankExportMode = 'questions_only' | 'with_answers';

export interface DownloadedExportFile {
  blob: Blob;
  filename: string;
}

export const QUIZ_PRESET_MAP: Record<string, BackendQuizPreset> = {
  chapter_quiz: 'chapter_review',
  chapter_review: 'chapter_review',
  midterm_exam: 'midterm',
  midterm: 'midterm',
  final_exam: 'final',
  final: 'final',
};

export function mapQuizPresetToBackend(preset: string): BackendQuizPreset {
  return QUIZ_PRESET_MAP[preset] || 'midterm';
}

export function formatQuizPresetLabel(preset?: string | null): string {
  if (!preset) return 'Đề tổng hợp';
  switch (preset) {
    case 'chapter_review':
    case 'chapter_quiz':
      return 'Ôn tập chương';
    case 'midterm':
    case 'midterm_exam':
      return 'Giữa kỳ';
    case 'final':
    case 'final_exam':
      return 'Cuối kỳ';
    default:
      return preset;
  }
}

export interface SystemPresetMatrix {
  preset: BackendQuizPreset;
  label: string;
  subtitle: string;
  totalQuestions: number;
  multipleChoice: number;
  shortAnswer: number;
  essay: number;
  difficultySummary: string;
  chapterWeighting: string;
}

export const SYSTEM_PRESET_MATRICES: Record<BackendQuizPreset, SystemPresetMatrix> = {
  chapter_review: {
    preset: 'chapter_review',
    label: 'Bài tập chương',
    subtitle: 'Ôn tập củng cố trọng tâm theo chương đã chọn',
    totalQuestions: 12,
    multipleChoice: 10,
    shortAnswer: 2,
    essay: 0,
    difficultySummary: '4 Nhận biết · 4 Thông hiểu · 3 Vận dụng · 1 Vận dụng cao',
    chapterWeighting: '100% nội dung thuộc chương được chọn',
  },
  midterm: {
    preset: 'midterm',
    label: 'Giữa kỳ',
    subtitle: 'Đề kiểm tra chuẩn ma trận giữa học phần',
    totalQuestions: 25,
    multipleChoice: 20,
    shortAnswer: 4,
    essay: 1,
    difficultySummary: '7 Nhận biết · 7 Thông hiểu · 7 Vận dụng · 4 Vận dụng cao',
    chapterWeighting: 'Phân bổ trọng số đồng đều trên các chương trọng tâm của môn',
  },
  final: {
    preset: 'final',
    label: 'Cuối kỳ',
    subtitle: 'Đề thi tổng hợp toàn diện kết thúc học phần',
    totalQuestions: 27,
    multipleChoice: 20,
    shortAnswer: 5,
    essay: 2,
    difficultySummary: '6 Nhận biết · 7 Thông hiểu · 9 Vận dụng · 5 Vận dụng cao',
    chapterWeighting: 'Tổng hợp toàn bộ các chương học phần theo chuẩn đầu ra',
  },
};

export interface GenerateQuestionsRequest {
  document_id?: string | null;
  num_questions?: number;
  question_type?: string;
  difficulty?: string;
  course_id?: string | null;
  document_ids?: string[] | null;
  chapter_ids?: string[] | null;
  num_multiple_choice?: number;
  num_short_answer?: number;
  num_essay?: number;
  quiz_set_id?: string | null;
}

export interface GenerateCustomQuestionsRequest {
  course_id: string;
  document_ids?: string[] | null;
  chapter_ids?: string[] | null;
  num_multiple_choice: number;
  num_short_answer: number;
  num_essay: number;
  difficulty: DifficultyLevel;
  quiz_set_id?: string | null;
}

export interface GenerateCourseQuestionsRequest {
  preset?: BackendQuizPreset | string;
  chapter_id?: string | null;
  chapter_index?: number | null;
  chapter_name?: string | null;
  quiz_set_id?: string | null;
}

export interface CreateQuestionBankRequest {
  name: string;
  description?: string | null;
  course_id?: string | null;
  document_id?: string | null;
}

export interface CreateQuestionRequest {
  question_type: string;
  content: string;
  options?: string[] | null;
  correct_answer?: string | null;
  explanation?: string | null;
  difficulty?: string;
  chapter_id?: string | null;
  chapter_index?: number | null;
  chapter_name?: string | null;
  taxonomy_level?: string | null;
}

export interface QuestionCitationMetadata {
  document_id?: string | null;
  document_name?: string | null;
  page_number?: number | string | null;
  quote_snippet?: string | null;
}

export interface PracticeQuestionDTO {
  id: string;
  question_bank_id: string;
  course_id?: string | null;
  chapter_id?: string | null;
  question_type: string;
  content: string;
  options?: unknown[] | null;
  correct_answer?: string | null;
  difficulty?: string;
  taxonomy_level?: string | null;
  chapter_index?: number | null;
  chapter_name?: string | null;
  explanation?: string | null;
  document_name?: string | null;
  page_number?: number | string | null;
  quote_snippet?: string | null;
  citation?: QuestionCitationMetadata | null;
  source_metadata?: QuestionCitationMetadata | null;
  metadata?: Record<string, unknown> | null;
  created_at: string;
  updated_at: string;
}

export interface PracticeQuestionBankDTO {
  id: string;
  user_id: string;
  course_id?: string | null;
  document_id?: string | null;
  name: string;
  description?: string | null;
  bank_type?: string;
  preset_type?: string | null;
  status?: string;
  question_count?: number;
  chapter_index?: number | null;
  chapter_name?: string | null;
  is_fallback?: boolean;
  fallback_message?: string | null;
  confidence_score?: number | null;
  confidence_level?: ConfidenceLevel | string | null;
  confidence_breakdown?: ConfidenceBreakdown | null;
  questions?: PracticeQuestionDTO[];
  created_at: string;
  updated_at: string;
}

export interface QuestionBankListQueryParams {
  skip?: number;
  limit?: number;
  course_id?: string | null;
}

export interface CourseQuestionBankQueryParams {
  question_type?: QuestionType | null;
  chapter_id?: string | null;
  difficulty?: DifficultyLevel | null;
  skip?: number;
  limit?: number;
}

export interface CourseQuestionBankData {
  course_id: string;
  items: PracticeQuestionDTO[];
  total: number;
  counts_by_type: {
    multiple_choice: number;
    short_answer: number;
    essay: number;
    [key: string]: number;
  };
}

export interface CourseQuestionBankResponse {
  success?: boolean;
  data: CourseQuestionBankData;
  message?: string;
  meta?: Record<string, unknown> | null;
}

export interface QuestionBankResponse {
  success?: boolean;
  data: PracticeQuestionBankDTO;
  is_fallback?: boolean;
  fallback_message?: string | null;
  message?: string;
}

export interface QuestionBankListResponse {
  success?: boolean;
  data: PracticeQuestionBankDTO[];
  message?: string;
  meta?: Record<string, unknown> | null;
}

export interface QuestionResponse {
  success?: boolean;
  data: PracticeQuestionDTO;
  message?: string;
}

export interface app__api__v1__question_banks__DeleteResponse {
  success?: boolean;
  data?: Record<string, unknown> | null;
  message?: string;
}

export const DEFAULT_QUESTION_BANK_FALLBACK_MESSAGE =
  'Hệ thống AI đang chạm hạn mức xử lý. Đề luyện tập đã được tổng hợp tự động từ Ngân hàng câu hỏi của môn học.';

export function filterChaptersBySelectedDocs<T extends { source_document_id?: string | null }>(
  chapters: T[],
  selectedDocIds: string[]
): T[] {
  if (selectedDocIds.length === 0) return [];
  const docSet = new Set(selectedDocIds);
  return chapters.filter(
    (chap) => !chap.source_document_id || docSet.has(chap.source_document_id)
  );
}

export function validateCustomQuestionConfig(config: {
  courseId: string;
  selectedDocIds?: string[];
  selectedChapterIds?: string[];
  numMultipleChoice: number;
  numShortAnswer: number;
  numEssay: number;
}): boolean {
  const total =
    (Number.isFinite(config.numMultipleChoice) ? config.numMultipleChoice : 0) +
    (Number.isFinite(config.numShortAnswer) ? config.numShortAnswer : 0) +
    (Number.isFinite(config.numEssay) ? config.numEssay : 0);
  const hasScope =
    config.selectedChapterIds !== undefined
      ? config.selectedChapterIds.length > 0
      : (config.selectedDocIds?.length ?? 0) > 0;
  return (
    Boolean(config.courseId) &&
    hasScope &&
    total >= 1 &&
    Number.isFinite(config.numMultipleChoice) &&
    config.numMultipleChoice >= 0 &&
    config.numMultipleChoice <= 50 &&
    Number.isFinite(config.numShortAnswer) &&
    config.numShortAnswer >= 0 &&
    config.numShortAnswer <= 20 &&
    Number.isFinite(config.numEssay) &&
    config.numEssay >= 0 &&
    config.numEssay <= 10
  );
}

export function shouldShowMode2ChapterScope(preset: BackendQuizPreset): boolean {
  return preset === 'chapter_review';
}

export interface PersonalQuestionBankItemDTO {
  id: string;
  course_id?: string | null;
  course_name?: string | null;
  chapter_id?: string | null;
  chapter_index?: number | null;
  chapter_name?: string | null;
  question_type: QuestionType | string;
  difficulty: DifficultyLevel | string;
  content: string;
  options?: unknown[] | null;
  correct_answer?: string | null;
  explanation?: string | null;
  usage_count: number;
  created_at: string;
}

export interface PersonalQuestionBankListData {
  items: PersonalQuestionBankItemDTO[];
  total: number;
  page: number;
  limit: number;
  counts_by_type?: {
    all?: number;
    multiple_choice?: number;
    short_answer?: number;
    essay?: number;
  };
}

export interface PersonalQuestionBankQueryParams {
  course_id?: string | null;
  chapter_id?: string | null;
  question_type?: QuestionType | null;
  difficulty?: DifficultyLevel | null;
  q?: string | null;
  page?: number;
  limit?: number;
}

export interface CreateQuizFromBankRequest {
  question_ids: string[];
  title?: string | null;
}

export interface CreateQuizFromBankData {
  bank: PracticeQuestionBankDTO;
  attempt_id: string;
}
