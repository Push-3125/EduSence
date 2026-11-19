import type { TagActionResponse, TagCreateRequest, TagData, TagListData } from '../types';
import { requestData, requestEnvelope } from './httpClient';

export async function listTags(): Promise<TagListData> {
  return requestData<TagListData>('/api/v1/tags', {
    method: 'GET',
  });
}

export async function createTag(payload: TagCreateRequest): Promise<TagData> {
  return requestData<TagData>('/api/v1/tags', {
    method: 'POST',
    body: payload,
  });
}

export async function deleteTag(tag_id: string): Promise<TagActionResponse> {
  return requestEnvelope<TagActionResponse>(`/api/v1/tags/${tag_id}`, {
    method: 'DELETE',
  });
}
