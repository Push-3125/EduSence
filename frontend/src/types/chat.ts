export type ConversationType = 'general' | 'rag';

export const CONVERSATION_TYPES = {
  GENERAL: 'general' as ConversationType,
  RAG: 'rag' as ConversationType,
} as const;

export function resolveConversationType(courseId?: string | null): ConversationType {
  return courseId && courseId !== 'all' ? CONVERSATION_TYPES.RAG : CONVERSATION_TYPES.GENERAL;
}

export interface ConversationCreateRequest {
  title?: string | null;
  course_id?: string | null;
  conversation_type?: ConversationType;
}

export interface ConversationUpdateTitleRequest {
  title: string;
}

export interface ConversationData {
  id: string;
  user_id: string;
  title?: string | null;
  course_id?: string | null;
  conversation_type?: ConversationType | string;
  created_at: string;
  updated_at: string;
  message_count?: number;
  last_message_preview?: string | null;
}

export interface ConversationListData {
  items: ConversationData[];
  total: number;
  skip: number;
  limit: number;
}

export interface MessageData {
  id: string;
  conversation_id: string;
  role: string;
  content: string;
  model_name?: string | null;
  prompt_tokens?: number;
  completion_tokens?: number;
  latency_ms?: number | null;
  created_at: string;
}

export interface ConversationWithMessagesData {
  conversation: ConversationData;
  messages: MessageData[];
}

export interface SendMessageRequest {
  content: string;
  document_ids?: string[] | null;
}

export interface ChatResponseData {
  message: MessageData;
  is_ai_generated?: boolean;
  disclaimer?: string;
}

export interface ChatActionResponse {
  success?: boolean;
  message: string;
}

export interface ConversationListQueryParams {
  skip?: number;
  limit?: number;
  course_id?: string | null;
}

export interface ConversationResponse {
  success?: boolean;
  data: ConversationData;
  message?: string;
}

export interface ConversationListResponse {
  success?: boolean;
  data: ConversationListData;
  message?: string;
}

export interface ConversationDetailResponse {
  success?: boolean;
  data: ConversationWithMessagesData;
  message?: string;
}

export interface SendMessageResponse {
  success?: boolean;
  data: ChatResponseData;
  message?: string;
}
