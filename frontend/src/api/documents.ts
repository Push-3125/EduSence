import type {
  Body_upload_document_api_v1_documents_upload_post,
  DocumentActionResponse,
  DocumentData,
  DocumentListData,
  DocumentListQueryParams,
  TagCreateRequest,
  TagData,
  TagListData,
} from '../types';
import { requestData, requestEnvelope } from './httpClient';

export async function uploadDocument(
  payload: Body_upload_document_api_v1_documents_upload_post,
  options?: { signal?: AbortSignal }
): Promise<DocumentData> {
  const formData = new FormData();
  formData.append('file', payload.file);
  if (payload.title !== undefined && payload.title !== null) {
    formData.append('title', payload.title);
  }
  if (payload.course_id !== undefined && payload.course_id !== null) {
    formData.append('course_id', payload.course_id);
  }
  if (payload.document_role !== undefined && payload.document_role !== null) {
    formData.append('document_role', payload.document_role);
  }

  return requestData<DocumentData>('/api/v1/documents/upload', {
    method: 'POST',
    body: formData,
    signal: options?.signal,
  });
}

export async function listDocuments(params?: DocumentListQueryParams): Promise<DocumentListData> {
  return requestData<DocumentListData>('/api/v1/documents', {
    method: 'GET',
    query: {
      q: params?.q,
      tag: params?.tag,
      file_type: params?.file_type,
      course_id: params?.course_id,
      status: params?.status,
      document_role: params?.document_role,
      sort_by: params?.sort_by ?? 'created_at',
      sort_order: params?.sort_order ?? 'desc',
      skip: params?.skip ?? 0,
      limit: params?.limit ?? 50,
    },
  });
}

export async function getDocument(document_id: string): Promise<DocumentData> {
  return requestData<DocumentData>(`/api/v1/documents/${document_id}`, {
    method: 'GET',
  });
}

export async function deleteDocument(document_id: string): Promise<DocumentActionResponse> {
  return requestEnvelope<DocumentActionResponse>(`/api/v1/documents/${document_id}`, {
    method: 'DELETE',
  });
}

export async function addTagToDocument(
  document_id: string,
  payload: TagCreateRequest
): Promise<TagData> {
  return requestData<TagData>(`/api/v1/documents/${document_id}/tags`, {
    method: 'POST',
    body: payload,
  });
}

export async function getDocumentTags(document_id: string): Promise<TagListData> {
  return requestData<TagListData>(`/api/v1/documents/${document_id}/tags`, {
    method: 'GET',
  });
}

export async function removeTagFromDocument(
  document_id: string,
  tag_id: string
): Promise<DocumentActionResponse> {
  return requestEnvelope<DocumentActionResponse>(
    `/api/v1/documents/${document_id}/tags/${tag_id}`,
    {
      method: 'DELETE',
    }
  );
}

export async function retryDocument(document_id: string): Promise<DocumentData> {
  return requestData<DocumentData>(`/api/v1/documents/${document_id}/retry`, {
    method: 'POST',
  });
}
