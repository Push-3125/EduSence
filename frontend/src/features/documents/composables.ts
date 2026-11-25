import { computed, toValue, type MaybeRefOrGetter } from 'vue';
import { useMutation, useQuery, useQueryClient } from '@tanstack/vue-query';
import * as documentsApi from '../../api/documents';
import * as coursesApi from '../../api/courses';
import * as summariesApi from '../../api/summaries';
import type {
  Body_upload_document_api_v1_documents_upload_post,
  DocumentListQueryParams,
  SummaryCreateQueryParams,
  SummaryCreateRequest,
  SummaryDTO,
  SummaryOrJobData,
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

export function useDocumentSummaries(documentId: MaybeRefOrGetter<string | undefined>) {
  const resolvedId = computed(() => toValue(documentId));
  return useQuery<SummaryDTO[]>({
    queryKey: computed(() => ['documents', resolvedId.value, 'summaries']),
    queryFn: () => summariesApi.listDocumentSummaries(resolvedId.value!),
    enabled: computed(() => Boolean(resolvedId.value)),
  });
}

export function useCreateDocumentSummary() {
  const queryClient = useQueryClient();
  return useMutation<
    SummaryOrJobData,
    Error,
    {
      documentId: string;
      courseId?: string | null;
      params?: SummaryCreateQueryParams;
      payload?: SummaryCreateRequest;
    }
  >({
    mutationFn: ({ documentId, params, payload }) => {
      const scopeMode = payload?.scope_mode ?? params?.scope_mode ?? 'chapter_current';
      return summariesApi.createDocumentSummary(documentId, params, {
        scope_mode: scopeMode,
        chapter_id: payload?.chapter_id ?? params?.chapter_id ?? null,
        chapter_ids: payload?.chapter_ids ?? null,
        overwrite_edited: payload?.overwrite_edited ?? params?.overwrite_edited ?? false,
      });
    },
    onSuccess: (_data, variables) => {
      void queryClient.invalidateQueries({
        queryKey: ['documents', variables.documentId, 'summaries'],
      });
      if (variables.courseId) {
        void queryClient.invalidateQueries({
          queryKey: ['courses', variables.courseId, 'chapters'],
        });
        void queryClient.invalidateQueries({
          queryKey: ['courses', variables.courseId, 'scoped-summaries'],
        });
      }
    },
  });
}

export function useUpdateDocumentSummary() {
  const queryClient = useQueryClient();
  return useMutation<
    SummaryDTO,
    Error,
    { summaryId: string; documentId: string; content: string }
  >({
    mutationFn: ({ summaryId, content }) =>
      summariesApi.updateSummary(summaryId, { content }),
    onSuccess: (updated, variables) => {
      queryClient.setQueryData<SummaryDTO[]>(
        ['documents', variables.documentId, 'summaries'],
        (prev) =>
          Array.isArray(prev)
            ? prev.map((item) => (item.id === updated.id ? updated : item))
            : [updated],
      );
      void queryClient.invalidateQueries({
        queryKey: ['documents', variables.documentId, 'summaries'],
      });
    },
  });
}

export function useDeleteDocumentSummary() {
  const queryClient = useQueryClient();
  return useMutation<unknown, Error, { summaryId: string; documentId: string }>({
    mutationFn: ({ summaryId }) => summariesApi.deleteSummary(summaryId),
    onSuccess: (_data, variables) => {
      void queryClient.invalidateQueries({
        queryKey: ['documents', variables.documentId, 'summaries'],
      });
    },
  });
}
