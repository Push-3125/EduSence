import { computed, toValue, type MaybeRefOrGetter } from 'vue';
import { useMutation, useQuery, useQueryClient } from '@tanstack/vue-query';
import * as documentsApi from '../../api/documents';
import * as coursesApi from '../../api/courses';
import type {
  Body_upload_document_api_v1_documents_upload_post,
  DocumentListQueryParams,
  TagCreateRequest,
} from '../../types';

export function useDocuments(params?: MaybeRefOrGetter<DocumentListQueryParams | undefined>) {
  const resolvedParams = computed(() => toValue(params));
  return useQuery({
    queryKey: computed(() => ['documents', resolvedParams.value]),
    queryFn: () => documentsApi.listDocuments(resolvedParams.value),
  });
}

export function useCourses() {
  return useQuery({
    queryKey: ['courses'],
    queryFn: () => coursesApi.listCourses(),
  });
}

export function useUploadDocument() {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: (payload: Body_upload_document_api_v1_documents_upload_post) =>
      documentsApi.uploadDocument(payload),
    onSuccess: (_data, variables) => {
      void queryClient.invalidateQueries({ queryKey: ['documents'] });
      if (variables.course_id) {
        void queryClient.invalidateQueries({ queryKey: ['courses', variables.course_id] });
        void queryClient.invalidateQueries({ queryKey: ['courses', variables.course_id, 'chapters'] });
        void queryClient.invalidateQueries({ queryKey: ['courses', variables.course_id, 'summary'] });
      }
    },
  });
}

export function useDeleteDocument() {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: (documentId: string) => documentsApi.deleteDocument(documentId),
    onSuccess: () => {
      void queryClient.invalidateQueries({ queryKey: ['documents'] });
    },
  });
}

export function useAddDocumentTag() {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: ({ documentId, payload }: { documentId: string; payload: TagCreateRequest }) =>
      documentsApi.addTagToDocument(documentId, payload),
    onSuccess: () => {
      void queryClient.invalidateQueries({ queryKey: ['documents'] });
    },
  });
}

export function useRemoveDocumentTag() {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: ({ documentId, tagId }: { documentId: string; tagId: string }) =>
      documentsApi.removeTagFromDocument(documentId, tagId),
    onSuccess: () => {
      void queryClient.invalidateQueries({ queryKey: ['documents'] });
    },
  });
}

export function useRetryDocument() {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: (documentId: string) => documentsApi.retryDocument(documentId),
    onSuccess: () => {
      void queryClient.invalidateQueries({ queryKey: ['documents'] });
    },
  });
}
