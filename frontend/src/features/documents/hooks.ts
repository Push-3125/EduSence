import { useQuery, useMutation, useQueryClient } from '@tanstack/react-query';
import * as documentsApi from '../../api/documents';
import * as coursesApi from '../../api/courses';
import type {
  Body_upload_document_api_v1_documents_upload_post,
  DocumentListQueryParams,
  TagCreateRequest,
} from '../../types';

export function useDocuments(params?: DocumentListQueryParams) {
  return useQuery({
    queryKey: ['documents', params],
    queryFn: () => documentsApi.listDocuments(params),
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
      queryClient.invalidateQueries({ queryKey: ['documents'] });
      if (variables.course_id) {
        queryClient.invalidateQueries({ queryKey: ['courses', variables.course_id] });
        queryClient.invalidateQueries({ queryKey: ['courses', variables.course_id, 'chapters'] });
        queryClient.invalidateQueries({ queryKey: ['courses', variables.course_id, 'summary'] });
      }
    },
  });
}

export function useDeleteDocument() {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: (documentId: string) => documentsApi.deleteDocument(documentId),
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: ['documents'] });
    },
  });
}

export function useAddDocumentTag() {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: ({ documentId, payload }: { documentId: string; payload: TagCreateRequest }) =>
      documentsApi.addTagToDocument(documentId, payload),
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: ['documents'] });
    },
  });
}

export function useRemoveDocumentTag() {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: ({ documentId, tagId }: { documentId: string; tagId: string }) =>
      documentsApi.removeTagFromDocument(documentId, tagId),
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: ['documents'] });
    },
  });
}

export function useRetryDocument() {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: (documentId: string) => documentsApi.retryDocument(documentId),
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: ['documents'] });
    },
  });
}
