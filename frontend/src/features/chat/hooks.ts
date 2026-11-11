import { useQuery, useMutation, useQueryClient } from '@tanstack/react-query';
import * as chatApi from '../../api/chat';
import * as documentsApi from '../../api/documents';
import * as coursesApi from '../../api/courses';
import type {
  ConversationCreateRequest,
  ConversationListQueryParams,
  SendMessageRequest,
} from '../../types';

export function useConversations(params?: ConversationListQueryParams) {
  return useQuery({
    queryKey: ['chat', 'conversations', params],
    queryFn: () => chatApi.listConversations(params),
  });
}

export function useConversationDetail(conversationId: string | null | undefined) {
  return useQuery({
    queryKey: ['chat', 'conversation', conversationId],
    queryFn: () => {
      if (!conversationId) return null;
      return chatApi.getConversation(conversationId);
    },
    enabled: Boolean(conversationId),
  });
}

export function useReadyDocuments(courseId?: string | null) {
  return useQuery({
    queryKey: ['documents', 'embedded', courseId],
    queryFn: () =>
      documentsApi.listDocuments({
        course_id: courseId && courseId !== 'all' ? courseId : undefined,
        status: 'embedded',
      }),
  });
}

export function useCourses() {
  return useQuery({
    queryKey: ['courses'],
    queryFn: () => coursesApi.listCourses(),
  });
}

export function useCourseSummary(courseId?: string | null) {
  return useQuery({
    queryKey: ['courses', courseId, 'summary'],
    queryFn: () => {
      if (!courseId || courseId === 'all') return null;
      return coursesApi.getCourseSummary(courseId);
    },
    enabled: Boolean(courseId && courseId !== 'all'),
  });
}

export function useCreateConversation() {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: (payload: ConversationCreateRequest) => chatApi.createConversation(payload),
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: ['chat', 'conversations'] });
    },
  });
}

export function useDeleteConversation() {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: (conversationId: string) => chatApi.deleteConversation(conversationId),
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: ['chat', 'conversations'] });
    },
  });
}

export function useSendMessage() {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: ({
      conversationId,
      payload,
    }: {
      conversationId: string;
      payload: SendMessageRequest;
    }) => chatApi.sendMessage(conversationId, payload),
    onSuccess: (_, variables) => {
      queryClient.invalidateQueries({
        queryKey: ['chat', 'conversation', variables.conversationId],
      });
      queryClient.invalidateQueries({ queryKey: ['chat', 'conversations'] });
    },
  });
}
