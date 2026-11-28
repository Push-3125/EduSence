export type ConversationType = 'general' | 'rag';

export type ChatProvider = 'primary_rag' | 'notebooklm_fallback' | 'degraded';

export type ChatDegradationReason =
  | 'quota_or_service_error'
  | 'session_expired'
  | 'sync_in_progress'
  | 'cloud_outage'
  | 'budget_exceeded'
  | 'all_ai_providers_unavailable';

export const CONVERSATION_TYPES = {
  GENERAL: 'general' as ConversationType,
  RAG: 'rag' as ConversationType,
} as const;

export function resolveConversationType(courseId?: string | null): ConversationType {
  return courseId && courseId !== 'all' ? CONVERSATION_TYPES.RAG : CONVERSATION_TYPES.GENERAL;
}

export interface CitationItem {
  chunk_id: string;
  document_id: string;
  document_title: string;
  page_number?: number | null;
  excerpt?: string | null;
  relevance_score?: number;
  citation_order?: number;
}

export type CitationData = CitationItem;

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
  citations?: CitationItem[];
  provider?: ChatProvider | string | null;
  degraded?: boolean;
  reason?: ChatDegradationReason | string | null;
  degraded_message?: string | null;
  confidence_score?: number | null;
  confidence_level?: 'high' | 'medium' | 'low' | string | null;
  confidence_breakdown?: Record<string, unknown> | null;
  gate_decision?: 'answer' | 'caution' | 'abstain' | string | null;
}

export interface ConversationWithMessagesData {
  conversation: ConversationData;
  messages: MessageData[];
}

export interface SendMessageRequest {
  content: string;
  document_ids?: string[] | null;
  chapter_id?: string | null;
}

export interface ChatResponseData {
  message: MessageData | null;
  is_ai_generated?: boolean;
  disclaimer?: string;
  provider?: ChatProvider | string | null;
  citations?: CitationItem[];
  degraded?: boolean;
  reason?: ChatDegradationReason | string | null;
  degraded_message?: string | null;
  confidence_score?: number | null;
  confidence_level?: 'high' | 'medium' | 'low' | string | null;
  confidence_breakdown?: Record<string, unknown> | null;
  gate_decision?: 'answer' | 'caution' | 'abstain' | string | null;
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
