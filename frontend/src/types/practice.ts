import type { PracticeQuestionDTO } from './questionBanks';

export type PracticeAttemptStatus =
  | 'in_progress'
  | 'submitted'
  | 'grading'
  | 'graded'
  | 'failed'
  | 'grading_failed'
  | 'pending_regrade';

export interface StartAttemptDTO {
  attempt_id: string;
  bank_id: string;
  bank_name: string;
  status: PracticeAttemptStatus;
  started_at: string;
  max_score: number;
  question_count: number;
}

export interface RubricCriterionGrade {
  criterion_name: string;
  max_points: number;
  awarded_points: number;
  comment: string;
}

export interface AnswerResultDTO {
  id: string;
  attempt_id: string;
  question_id: string;
  question_type?: string | null;
  question_content?: string | null;
  answer_text?: string | null;
  score?: number | null;
  max_score?: number | null;
  feedback?: string | null;
  rationale?: string | null;
  rubric_breakdown?: Array<Record<string, unknown> | RubricCriterionGrade> | null;
  reference_answer?: string | null;
  grader_model?: string | null;
  confidence_score?: number | null;
  confidence_level?: 'high' | 'medium' | 'low' | string | null;
  confidence_breakdown?: Record<string, unknown> | null;
  grading_tier?: string | null;
  semantic_similarity?: number | null;
  needs_review?: boolean;
  cited_chunk_ids?: string[] | null;
  graded_at?: string | null;
}

export interface AttemptDetailDTO {
  id: string;
  user_id: string;
  bank_id: string;
  bank_name: string;
  status: PracticeAttemptStatus;
  total_score?: number | null;
  max_score: number;
  started_at: string;
  updated_at?: string | null;
  submitted_at?: string | null;
  graded_at?: string | null;
  questions?: PracticeQuestionDTO[];
  results?: AnswerResultDTO[];
}

export interface AnswerSubmissionDTO {
  question_id: string;
  answer_text?: string;
}

export interface SubmitAttemptRequest {
  answers?: AnswerSubmissionDTO[];
}

export interface SaveDraftAttemptRequest {
  answers: AnswerSubmissionDTO[];
}

export interface AttemptResultDTO {
  id: string;
  user_id: string;
  question_bank_id: string;
  status: PracticeAttemptStatus;
  total_score?: number | null;
  max_score?: number | null;
  percentage?: number | null;
  started_at: string;
  submitted_at?: string | null;
  graded_at?: string | null;
  results?: AnswerResultDTO[];
}

export interface BankStatisticsDTO {
  bank_id: string;
  total_attempts: number;
  completed_attempts: number;
  average_score: number;
  highest_score: number;
  max_possible_score: number;
}

export interface AttemptListQueryParams {
  bank_id?: string | null;
  skip?: number;
  limit?: number;
}

export interface StartAttemptResponse {
  success?: boolean;
  data: StartAttemptDTO;
  message?: string;
}

export interface AttemptListResponse {
  success?: boolean;
  data: AttemptDetailDTO[];
  message?: string;
  meta?: Record<string, unknown> | null;
}

export interface AttemptDetailResponse {
  success?: boolean;
  data: AttemptDetailDTO;
  message?: string;
}

export interface SubmitAttemptResponse {
  success?: boolean;
  data: AttemptResultDTO;
  message?: string;
}

export interface BankStatisticsResponse {
  success?: boolean;
  data: BankStatisticsDTO;
  message?: string;
}
