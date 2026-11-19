import type {
  app__api__v1__question_banks__DeleteResponse,
  CreateQuestionBankRequest,
  CreateQuestionRequest,
  GenerateCourseQuestionsRequest,
  GenerateQuestionsRequest,
  PaginatedResult,
  PracticeQuestionBankDTO,
  PracticeQuestionDTO,
  QuestionBankListQueryParams,
} from '../types';
import { requestData, requestDataWithMeta, requestEnvelope } from './httpClient';

export async function generateQuestionBank(
  payload: GenerateQuestionsRequest
): Promise<PracticeQuestionBankDTO> {
  return requestData<PracticeQuestionBankDTO>('/api/v1/question-banks/generate', {
    method: 'POST',
    body: payload,
  });
}

export async function generateCourseQuestionBank(
  course_id: string,
  payload: GenerateCourseQuestionsRequest
): Promise<PracticeQuestionBankDTO> {
  return requestData<PracticeQuestionBankDTO>(
    `/api/v1/courses/${course_id}/question-banks/generate`,
    {
      method: 'POST',
      body: payload,
    }
  );
}

export async function createQuestionBank(
  payload: CreateQuestionBankRequest
): Promise<PracticeQuestionBankDTO> {
  return requestData<PracticeQuestionBankDTO>('/api/v1/question-banks', {
    method: 'POST',
    body: payload,
  });
}

export async function listQuestionBanks(
  params?: QuestionBankListQueryParams
): Promise<PaginatedResult<PracticeQuestionBankDTO[], Record<string, unknown> | null>> {
  return requestDataWithMeta<PracticeQuestionBankDTO[], Record<string, unknown> | null>(
    '/api/v1/question-banks',
    {
      method: 'GET',
      query: {
        skip: params?.skip ?? 0,
        limit: params?.limit ?? 50,
        course_id: params?.course_id,
      },
    }
  );
}

export async function getQuestionBank(bank_id: string): Promise<PracticeQuestionBankDTO> {
  return requestData<PracticeQuestionBankDTO>(`/api/v1/question-banks/${bank_id}`, {
    method: 'GET',
  });
}

export async function deleteQuestionBank(
  bank_id: string
): Promise<app__api__v1__question_banks__DeleteResponse> {
  return requestEnvelope<app__api__v1__question_banks__DeleteResponse>(
    `/api/v1/question-banks/${bank_id}`,
    {
      method: 'DELETE',
    }
  );
}

export async function addQuestionToBank(
  bank_id: string,
  payload: CreateQuestionRequest
): Promise<PracticeQuestionDTO> {
  return requestData<PracticeQuestionDTO>(`/api/v1/question-banks/${bank_id}/questions`, {
    method: 'POST',
    body: payload,
  });
}

export async function deleteQuestionFromBank(
  bank_id: string,
  question_id: string
): Promise<app__api__v1__question_banks__DeleteResponse> {
  return requestEnvelope<app__api__v1__question_banks__DeleteResponse>(
    `/api/v1/question-banks/${bank_id}/questions/${question_id}`,
    {
      method: 'DELETE',
    }
  );
}
