import type {
  ChatActionResponse,
  ChatResponseData,
  ConversationCreateRequest,
  ConversationData,
  ConversationListData,
  ConversationListQueryParams,
  ConversationUpdateTitleRequest,
  ConversationWithMessagesData,
  SendMessageRequest,
} from '../types';
import { requestData, requestEnvelope } from './httpClient';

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
  return requestData<ConversationWithMessagesData>(
    `/api/v1/chat/conversations/${conversation_id}`,
    {
      method: 'GET',
    }
  );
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
  return requestData<ChatResponseData>(`/api/v1/chat/conversations/${conversation_id}/messages`, {
    method: 'POST',
    body: payload,
  });
}
