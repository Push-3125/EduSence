import type {
  ChatActionResponse,
  ChatResponseData,
  CitationItem,
  ConversationCreateRequest,
  ConversationData,
  ConversationListData,
  ConversationListQueryParams,
  ConversationUpdateTitleRequest,
  ConversationWithMessagesData,
  MessageData,
  SendMessageRequest,
} from '../types';
import { requestData, requestEnvelope } from './httpClient';

export function normalizeCitations(citations?: CitationItem[] | null): CitationItem[] {
  return Array.isArray(citations) ? citations : [];
}

export function normalizeChatMessage(message: MessageData): MessageData {
  return {
    ...message,
    citations: normalizeCitations(message.citations),
    provider: message.provider ?? null,
    degraded: Boolean(message.degraded || message.model_name === 'edusense-degraded'),
    reason: message.reason ?? null,
    degraded_message: message.degraded_message ?? null,
    confidence_score: message.confidence_score ?? null,
    confidence_level: message.confidence_level ?? null,
    confidence_breakdown: message.confidence_breakdown ?? null,
    low_confidence_warning: Boolean(message.low_confidence_warning),
    refused_due_to_low_retrieval: Boolean(
      message.refused_due_to_low_retrieval || message.model_name === 'edusense-rag-retrieval'
    ),
  };
}

export function normalizeConversationDetail(
  data: ConversationWithMessagesData
): ConversationWithMessagesData {
  return {
    conversation: data.conversation,
    messages: Array.isArray(data.messages) ? data.messages.map(normalizeChatMessage) : [],
  };
}

export function normalizeChatResponse(data: ChatResponseData): ChatResponseData {
  const citations = normalizeCitations(
    data.citations && data.citations.length > 0 ? data.citations : data.message?.citations
  );
  const provider = data.provider ?? data.message?.provider ?? null;
  const degraded = Boolean(data.degraded);
  const reason = data.reason ?? null;
  const degradedMessage = data.degraded_message ?? null;
  const confidenceScore = data.confidence_score ?? data.message?.confidence_score ?? null;
  const confidenceLevel = data.confidence_level ?? data.message?.confidence_level ?? null;
  const confidenceBreakdown =
    data.confidence_breakdown ?? data.message?.confidence_breakdown ?? null;
  const lowConfidenceWarning = Boolean(
    data.low_confidence_warning ?? data.message?.low_confidence_warning
  );
  const refusedDueToLowRetrieval = Boolean(
    data.refused_due_to_low_retrieval ??
      data.message?.refused_due_to_low_retrieval ??
      data.message?.model_name === 'edusense-rag-retrieval'
  );

  const normalizedMessage = data.message
    ? normalizeChatMessage({
        ...data.message,
        citations: data.message.citations?.length ? data.message.citations : citations,
        provider: data.message.provider ?? provider,
        degraded: data.message.degraded ?? degraded,
        reason: data.message.reason ?? reason,
        degraded_message: data.message.degraded_message ?? degradedMessage,
        confidence_score: data.message.confidence_score ?? confidenceScore,
        confidence_level: data.message.confidence_level ?? confidenceLevel,
        confidence_breakdown: data.message.confidence_breakdown ?? confidenceBreakdown,
        low_confidence_warning: data.message.low_confidence_warning ?? lowConfidenceWarning,
        refused_due_to_low_retrieval:
          data.message.refused_due_to_low_retrieval ?? refusedDueToLowRetrieval,
      })
    : null;

  return {
    ...data,
    message: normalizedMessage,
    provider,
    citations,
    degraded,
    reason,
    degraded_message: degradedMessage,
    confidence_score: confidenceScore,
    confidence_level: confidenceLevel,
    confidence_breakdown: confidenceBreakdown,
    low_confidence_warning: lowConfidenceWarning,
    refused_due_to_low_retrieval: refusedDueToLowRetrieval,
  };
}

export async function createConversation(
  payload: ConversationCreateRequest
): Promise<ConversationData> {
  return requestData<ConversationData>('/api/v1/chat/conversations', {
    method: 'POST',
    body: payload,
  });
}

export async function listConversations(
  params?: ConversationListQueryParams
): Promise<ConversationListData> {
  return requestData<ConversationListData>('/api/v1/chat/conversations', {
    method: 'GET',
    query: {
      skip: params?.skip ?? 0,
      limit: params?.limit ?? 50,
      course_id: params?.course_id,
    },
  });
}

export async function getConversation(
  conversation_id: string
): Promise<ConversationWithMessagesData> {
  const data = await requestData<ConversationWithMessagesData>(
    `/api/v1/chat/conversations/${conversation_id}`,
    {
      method: 'GET',
    }
  );
  return normalizeConversationDetail(data);
}

export async function updateConversationTitle(
  conversation_id: string,
  payload: ConversationUpdateTitleRequest
): Promise<ConversationData> {
  return requestData<ConversationData>(`/api/v1/chat/conversations/${conversation_id}`, {
    method: 'PATCH',
    body: payload,
  });
}

export async function deleteConversation(conversation_id: string): Promise<ChatActionResponse> {
  return requestEnvelope<ChatActionResponse>(`/api/v1/chat/conversations/${conversation_id}`, {
    method: 'DELETE',
  });
}

export async function sendMessage(
  conversation_id: string,
  payload: SendMessageRequest
): Promise<ChatResponseData> {
  const data = await requestData<ChatResponseData>(
    `/api/v1/chat/conversations/${conversation_id}/messages`,
    {
      method: 'POST',
      body: payload,
    }
  );

  return normalizeChatResponse(data);
}
