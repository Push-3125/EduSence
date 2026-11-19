export interface GenerateQuestionsRequest {
  document_id: string;
  num_questions?: number;
  question_type?: string;
  difficulty?: string;
}

export interface GenerateCourseQuestionsRequest {
  preset?: string;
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
