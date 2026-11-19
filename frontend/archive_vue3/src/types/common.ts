export interface PaginationMeta {
  page: number;
  page_size: number;
  total_count: number;
  total_pages: number;
}

export interface ValidationError {
  loc: Array<string | number>;
  msg: string;
  type: string;
  input?: unknown;
  ctx?: Record<string, unknown>;
}

export interface HTTPValidationError {
  detail?: ValidationError[];
}

export interface RuntimeErrorDetail {
  code: string;
  message: string;
  details?: unknown;
}

export interface RuntimeErrorEnvelope {
  success: false;
  error: RuntimeErrorDetail;
}

export interface ApiSuccessEnvelope<T, M = Record<string, unknown> | null> {
  success?: boolean;
  data: T;
  meta?: M;
  message?: string;
}

export interface ApiActionResponse {
  success?: boolean;
  message: string;
}

export interface ApiDeleteResponse {
  success?: boolean;
  data?: Record<string, unknown> | null;
  message?: string;
}

export interface PaginatedResult<T, M = PaginationMeta> {
  data: T;
  meta: M;
  message?: string;
}

export interface ApiErrorShape {
  status: number;
  code: string;
  message: string;
  details?: unknown;
}

export class ApiError extends Error implements ApiErrorShape {
  public readonly status: number;
  public readonly code: string;
  public readonly details?: unknown;

  constructor(params: ApiErrorShape) {
    super(params.message);
    this.name = 'ApiError';
    this.status = params.status;
    this.code = params.code;
    this.details = params.details;
  }
}
