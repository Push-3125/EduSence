export type BackendQuizPreset = 'chapter_review' | 'midterm' | 'final';
export type FrontendQuizPreset = 'chapter_quiz' | 'midterm_exam' | 'final_exam' | BackendQuizPreset;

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

export interface GenerateQuestionsRequest {
  document_id: string;
  num_questions?: number;
  question_type?: string;
  difficulty?: string;
}

export interface GenerateCourseQuestionsRequest {
  preset?: BackendQuizPreset | string;
  chapter_index?: number | null;
  chapter_name?: string | null;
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
}

export interface PracticeQuestionDTO {
  id: string;
  question_bank_id: string;
  question_type: string;
  content: string;
  options?: unknown[] | null;
  difficulty?: string;
  taxonomy_level?: string | null;
  chapter_index?: number | null;
  chapter_name?: string | null;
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
  chapter_index?: number | null;
  chapter_name?: string | null;
  questions?: PracticeQuestionDTO[];
  created_at: string;
  updated_at: string;
}

export interface QuestionBankListQueryParams {
  skip?: number;
  limit?: number;
  course_id?: string | null;
}

export interface QuestionBankResponse {
  success?: boolean;
  data: PracticeQuestionBankDTO;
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
