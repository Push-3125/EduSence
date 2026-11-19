export interface Body_upload_document_api_v1_documents_upload_post {
  file: File | Blob;
  title?: string | null;
  course_id?: string | null;
}

export type DocumentStatus = 'pending' | 'processing' | 'embedded' | 'failed' | string;

export interface DocumentData {
  id: string;
  user_id: string;
  course_id?: string | null;
  title: string;
  original_file_name: string;
  storage_object_key: string;
  file_type: string;
  file_size_bytes: number;
  page_count?: number | null;
  status: DocumentStatus;
  total_chunks?: number;
  chunks_processed?: number;
  processing_error_code?: string | null;
  created_at: string;
  updated_at: string;
  download_url?: string | null;
  tags?: string[];
}

export interface DocumentListData {
  items: DocumentData[];
  total: number;
  skip: number;
  limit: number;
}

export interface DocumentActionResponse {
  success?: boolean;
  message: string;
}

export interface DocumentListQueryParams {
  q?: string | null;
  tag?: string | null;
  file_type?: string | null;
  course_id?: string | null;
  status?: string | null;
  sort_by?: string;
  sort_order?: string;
  skip?: number;
  limit?: number;
}

export interface DocumentResponse {
  success?: boolean;
  data: DocumentData;
  message?: string;
}

export interface DocumentListResponse {
  success?: boolean;
  data: DocumentListData;
  message?: string;
}

export interface TagCreateRequest {
  name: string;
}

export interface TagData {
  id: string;
  name: string;
  document_count?: number;
  created_at?: string | null;
}

export interface TagListData {
  items: TagData[];
  total: number;
}

export interface TagActionResponse {
  success?: boolean;
  message: string;
}

export interface TagResponse {
  success?: boolean;
  data: TagData;
  message?: string;
}

export interface TagListResponse {
  success?: boolean;
  data: TagListData;
  message?: string;
}
