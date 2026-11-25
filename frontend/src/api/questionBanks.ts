import type {
  app__api__v1__question_banks__DeleteResponse,
  CourseQuestionBankData,
  CourseQuestionBankQueryParams,
  CreateQuestionBankRequest,
  CreateQuestionRequest,
  CreateQuizFromBankData,
  CreateQuizFromBankRequest,
  DownloadedExportFile,
  ExportFileFormat,
  GenerateCourseQuestionsRequest,
  GenerateCustomQuestionsRequest,
  GenerateQuestionsRequest,
  PaginatedResult,
  PersonalQuestionBankListData,
  PersonalQuestionBankQueryParams,
  PracticeQuestionBankDTO,
  PracticeQuestionDTO,
  QuestionBankExportMode,
  QuestionBankListQueryParams,
  QuestionBankResponse,
} from '../types';
import { requestBlob, requestData, requestDataWithMeta, requestEnvelope } from './httpClient';

export function unwrapBankWithFallback(raw: QuestionBankResponse | PracticeQuestionBankDTO): PracticeQuestionBankDTO {
  if (raw && typeof raw === 'object' && 'data' in raw && raw.data) {
    const envelope = raw as QuestionBankResponse;
    return {
      ...envelope.data,
      is_fallback: envelope.is_fallback ?? envelope.data.is_fallback ?? false,
      fallback_message: envelope.fallback_message ?? envelope.data.fallback_message ?? null,
    };
  }
  return raw as PracticeQuestionBankDTO;
}

export async function generateQuestionBank(
  payload: GenerateQuestionsRequest
): Promise<PracticeQuestionBankDTO> {
  const raw = await requestEnvelope<QuestionBankResponse>('/api/v1/question-banks/generate', {
    method: 'POST',
    body: payload,
  });
  return unwrapBankWithFallback(raw);
}

export async function generateCustomQuestionBank(
  payload: GenerateCustomQuestionsRequest
): Promise<PracticeQuestionBankDTO> {
  const raw = await requestEnvelope<QuestionBankResponse>('/api/v1/question-banks/generate-custom', {
    method: 'POST',
    body: payload,
  });
  return unwrapBankWithFallback(raw);
}

export async function generateCourseQuestionBank(
  course_id: string,
  payload: GenerateCourseQuestionsRequest
): Promise<PracticeQuestionBankDTO> {
  const raw = await requestEnvelope<QuestionBankResponse>(
    `/api/v1/courses/${course_id}/question-banks/generate`,
    {
      method: 'POST',
      body: payload,
    }
  );
  return unwrapBankWithFallback(raw);
}

export async function getCourseQuestionBank(
  course_id: string,
  params?: CourseQuestionBankQueryParams
): Promise<CourseQuestionBankData> {
  return requestData<CourseQuestionBankData>(`/api/v1/question-banks/course/${course_id}`, {
    method: 'GET',
    query: {
      question_type: params?.question_type,
      chapter_id: params?.chapter_id,
      difficulty: params?.difficulty,
      skip: params?.skip ?? 0,
      limit: params?.limit ?? 50,
    },
  });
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

export async function listPersonalQuestionBank(
  params?: PersonalQuestionBankQueryParams
): Promise<PersonalQuestionBankListData> {
  return requestData<PersonalQuestionBankListData>('/api/v1/question-bank', {
    method: 'GET',
    query: {
      course_id: params?.course_id,
      chapter_id: params?.chapter_id,
      question_type: params?.question_type,
      difficulty: params?.difficulty,
      q: params?.q?.trim() || undefined,
      page: params?.page ?? 1,
      limit: params?.limit ?? 10,
    },
  });
}

export async function softDeletePersonalQuestion(
  question_id: string
): Promise<app__api__v1__question_banks__DeleteResponse> {
  return requestEnvelope<app__api__v1__question_banks__DeleteResponse>(
    `/api/v1/question-bank/${question_id}`,
    {
      method: 'DELETE',
    }
  );
}

export async function createQuizFromPersonalBank(
  payload: CreateQuizFromBankRequest
): Promise<CreateQuizFromBankData> {
  return requestData<CreateQuizFromBankData>('/api/v1/question-bank/create-quiz', {
    method: 'POST',
    body: payload,
  });
}

export async function exportQuestionBank(
  bank_id: string,
  params: { format: ExportFileFormat; mode: QuestionBankExportMode }
): Promise<DownloadedExportFile> {
  const fallback = `De-on-tap-${params.mode === 'with_answers' ? 'Kem-dap-an' : 'De-bai'}.${params.format}`;
  return requestBlob(
    `/api/v1/question-banks/${bank_id}/export`,
    {
      method: 'GET',
      query: {
        format: params.format,
        mode: params.mode,
      },
    },
    fallback
  );
}
