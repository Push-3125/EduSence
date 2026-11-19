import { computed, toValue, type MaybeRefOrGetter } from 'vue';
import { useMutation, useQuery, useQueryClient } from '@tanstack/vue-query';
import * as chatApi from '../../api/chat';
import * as documentsApi from '../../api/documents';
import * as coursesApi from '../../api/courses';
import type {
  ConversationCreateRequest,
  ConversationListQueryParams,
  SendMessageRequest,
} from '../../types';

export function useConversations(params?: MaybeRefOrGetter<ConversationListQueryParams | undefined>) {
  const resolvedParams = computed(() => toValue(params));
  return useQuery({
    queryKey: computed(() => ['chat', 'conversations', resolvedParams.value]),
    queryFn: () => chatApi.listConversations(resolvedParams.value),
  });
}

export function useConversationDetail(conversationId: MaybeRefOrGetter<string | null | undefined>) {
  const resolvedId = computed(() => toValue(conversationId));
  return useQuery({
    queryKey: computed(() => ['chat', 'conversation', resolvedId.value]),
    queryFn: () => {
      if (!resolvedId.value) return null;
      return chatApi.getConversation(resolvedId.value);
    },
    enabled: computed(() => Boolean(resolvedId.value)),
  });
}

export function useReadyDocuments(courseId?: MaybeRefOrGetter<string | null | undefined>) {
  const resolvedCourseId = computed(() => toValue(courseId));
  return useQuery({
    queryKey: computed(() => ['documents', 'embedded', resolvedCourseId.value]),
    queryFn: () =>
      documentsApi.listDocuments({
        course_id:
          resolvedCourseId.value && resolvedCourseId.value !== 'all'
            ? resolvedCourseId.value
            : undefined,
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

export function useCourseSummary(courseId?: MaybeRefOrGetter<string | null | undefined>) {
  const resolvedCourseId = computed(() => toValue(courseId));
  return useQuery({
    queryKey: computed(() => ['courses', resolvedCourseId.value, 'summary']),
    queryFn: () => {
      if (!resolvedCourseId.value || resolvedCourseId.value === 'all') return null;
      return coursesApi.getCourseSummary(resolvedCourseId.value);
    },
    enabled: computed(() => Boolean(resolvedCourseId.value && resolvedCourseId.value !== 'all')),
  });
}

export function useCreateConversation() {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: (payload: ConversationCreateRequest) => chatApi.createConversation(payload),
    onSuccess: () => {
      void queryClient.invalidateQueries({ queryKey: ['chat', 'conversations'] });
    },
  });
}

export function useDeleteConversation() {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: (conversationId: string) => chatApi.deleteConversation(conversationId),
    onSuccess: () => {
      void queryClient.invalidateQueries({ queryKey: ['chat', 'conversations'] });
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
      void queryClient.invalidateQueries({
        queryKey: ['chat', 'conversation', variables.conversationId],
      });
      void queryClient.invalidateQueries({ queryKey: ['chat', 'conversations'] });
    },
  });
}
