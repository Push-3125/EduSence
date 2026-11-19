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

  const normalizedMessage = data.message
    ? normalizeChatMessage({
        ...data.message,
        citations: data.message.citations?.length ? data.message.citations : citations,
        provider: data.message.provider ?? provider,
        degraded: data.message.degraded ?? degraded,
        reason: data.message.reason ?? reason,
        degraded_message: data.message.degraded_message ?? degradedMessage,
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
