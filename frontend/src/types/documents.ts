export type DocumentRole = 'lecture' | 'textbook' | 'syllabus' | 'other';

export const DOCUMENT_ROLE_OPTIONS: ReadonlyArray<{
  value: DocumentRole;
  label: string;
  description: string;
}> = [
  {
    value: 'lecture',
    label: 'Bài giảng từng buổi',
    description: 'Mỗi tệp slide/bài giảng tạo 1 chương tương ứng',
  },
  {
    value: 'textbook',
    label: 'Giáo trình tổng hợp',
    description: 'Tự động tách mục lục thành các chương học phần',
  },
  {
    value: 'syllabus',
    label: 'Đề cương môn học - Syllabus',
    description: 'Chuẩn đầu ra (CLOs) và cấu trúc tham chiếu môn học',
  },
  {
    value: 'other',
    label: 'Tài liệu khác',
    description: 'Tài liệu tham khảo, bài tập mẫu hoặc ghi chú bổ trợ',
  },
];

export const DOCUMENT_FOLDER_CATEGORIES: ReadonlyArray<{
  key: DocumentRole;
  label: string;
}> = [
  { key: 'lecture', label: 'Bài giảng' },
  { key: 'syllabus', label: 'Đề cương' },
  { key: 'textbook', label: 'Giáo trình' },
  { key: 'other', label: 'Tài liệu khác' },
];

export const groupDocumentsByFolder = (
  docs: DocumentData[],
): Array<{ key: DocumentRole; label: string; docs: DocumentData[] }> => {
  return DOCUMENT_FOLDER_CATEGORIES.map((category) => ({
    ...category,
    docs: docs.filter((doc) => {
      const role = doc.document_role;
      if (category.key === 'other') {
        return !role || (role !== 'lecture' && role !== 'syllabus' && role !== 'textbook');
      }
      return role === category.key;
    }),
  }));
};

export interface Body_upload_document_api_v1_documents_upload_post {
  file: File | Blob;
  title?: string | null;
  course_id?: string | null;
  document_role?: DocumentRole | null;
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
  document_role?: DocumentRole | string;
  notebook_source_id?: string | null;
  notebook_sync_status?: string;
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
  document_role?: DocumentRole | null;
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
