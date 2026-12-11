import { computed, onUnmounted, ref } from 'vue';
import { useQueryClient } from '@tanstack/vue-query';
import { uploadDocument, getDocument } from '../../api/documents';
import { useAuthStore } from '../../stores/auth';
import { useUIStore } from '../../stores/ui';
import type {
  Body_upload_document_api_v1_documents_upload_post,
  DocumentData,
  DocumentRole,
} from '../../types';

export const MAX_FILE_SIZE_BYTES = 20 * 1024 * 1024; // 20 MB (Free default)
export const PRO_MAX_FILE_SIZE_BYTES = 50 * 1024 * 1024; // 50 MB (Pro cap)
export const MAX_CONCURRENT_UPLOADS = 2;
export const DEFAULT_RATE_LIMIT_RETRY_MS = 5_000;
export const MIN_RATE_LIMIT_WAIT_MS = 1_000;
export const MAX_RATE_LIMIT_WAIT_MS = 120_000;
export const RATE_LIMIT_RESUME_BUFFER_MS = 250;
export const MAX_RATE_LIMIT_RETRIES = 5;

export function getMaxFileSizeBytesForPlan(planCode?: string | null): number {
  return (planCode || '').trim().toLowerCase() === 'pro'
    ? PRO_MAX_FILE_SIZE_BYTES
    : MAX_FILE_SIZE_BYTES;
}

export const SUPPORTED_EXTENSIONS = [
  '.pdf',
  '.docx',
  '.pptx',
  '.txt',
  '.png',
  '.jpg',
  '.jpeg',
  '.webp',
];

export interface UploadQueueItem {
  id: string;
  file: File;
  title: string;
  courseId?: string | null;
  documentRole?: DocumentRole;
  status: 'pending' | 'uploading' | 'processing' | 'completed' | 'failed' | 'aborted';
  progress: number;
  docId?: string;
  error?: string;
  abortController?: AbortController;
  rateLimitRetries?: number;
  rateLimitUntil?: number;
  createdAt: number;
}

export function extractRateLimitRetryAfterMs(
  err: unknown,
  fallbackMs: number = DEFAULT_RATE_LIMIT_RETRY_MS,
): number | null {
  if (!err || typeof err !== 'object') {
    return null;
  }

  const candidate = err as {
    status?: unknown;
    code?: unknown;
    details?: unknown;
    retry_after?: unknown;
  };
  if (candidate.status !== 429) {
    return null;
  }
  if (
    candidate.code !== undefined &&
    candidate.code !== 'RATE_LIMIT_EXCEEDED' &&
    candidate.code !== 'HTTP_429'
  ) {
    return null;
  }

  let rawRetryAfter: unknown = candidate.retry_after;
  if (rawRetryAfter === undefined && candidate.details && typeof candidate.details === 'object') {
    rawRetryAfter = (candidate.details as Record<string, unknown>).retry_after;
  }

  if (typeof rawRetryAfter === 'number' && Number.isFinite(rawRetryAfter) && rawRetryAfter > 0) {
    const ms = Math.ceil(rawRetryAfter) * 1000;
    return Math.min(MAX_RATE_LIMIT_WAIT_MS, Math.max(MIN_RATE_LIMIT_WAIT_MS, ms));
  }

  return Math.min(MAX_RATE_LIMIT_WAIT_MS, Math.max(MIN_RATE_LIMIT_WAIT_MS, fallbackMs));
}

export function formatFileSize(bytes: number): string {
  if (bytes <= 0) return '0 B';
  const units = ['B', 'KB', 'MB', 'GB'];
  const i = Math.floor(Math.log(bytes) / Math.log(1024));
  return `${(bytes / Math.pow(1024, i)).toFixed(i === 0 ? 0 : 1)} ${units[i]}`;
}

export function getFileTypeBadge(filename: string): { label: string; color: string } {
  const ext = filename.slice(filename.lastIndexOf('.')).toLowerCase();
  switch (ext) {
    case '.pdf':
      return { label: 'PDF', color: 'bg-rose-100 text-rose-700 border-rose-200' };
    case '.docx':
      return { label: 'Word', color: 'bg-blue-100 text-blue-700 border-blue-200' };
    case '.pptx':
      return { label: 'Slide', color: 'bg-amber-100 text-amber-700 border-amber-200' };
    case '.txt':
      return { label: 'Text', color: 'bg-slate-100 text-slate-700 border-slate-200' };
    case '.png':
    case '.jpg':
    case '.jpeg':
    case '.webp':
      return { label: 'Ảnh', color: 'bg-purple-100 text-purple-700 border-purple-200' };
    default:
      return { label: 'Tệp', color: 'bg-gray-100 text-gray-700 border-gray-200' };
  }
}

export interface UploadQueueDeps {
  uploadFn: (
    payload: Body_upload_document_api_v1_documents_upload_post,
    options?: { signal?: AbortSignal },
  ) => Promise<DocumentData>;
  getDocumentFn: (documentId: string) => Promise<DocumentData>;
  getPlanCode: () => string;
  invalidateQueries: (keys: string[][]) => void;
  addToast: (toast: { title: string; description?: string; variant: 'success' | 'error' | 'info' | 'warning' }) => void;
  showUpgradePrompt: (payload: {
    title: string;
    message: string;
    limitType: string;
    ctaLabel: string;
  }) => void;
  now?: () => number;
  retryBufferMs?: number;
  maxRateLimitRetries?: number;
  nextUploadDelayMs?: number;
  enqueueDelayMs?: number;
  progressTickMs?: number;
}

export function createUploadQueue(deps: UploadQueueDeps) {
  const items = ref<UploadQueueItem[]>([]);
  const now = deps.now ?? (() => Date.now());
  const retryBufferMs = deps.retryBufferMs ?? RATE_LIMIT_RESUME_BUFFER_MS;
  const maxRateLimitRetries = deps.maxRateLimitRetries ?? MAX_RATE_LIMIT_RETRIES;
  const nextUploadDelayMs = deps.nextUploadDelayMs ?? 100;
  const enqueueDelayMs = deps.enqueueDelayMs ?? 50;
  const progressTickMs = deps.progressTickMs ?? 400;

  const pollingTimeouts = new Map<string, ReturnType<typeof setTimeout>>();
  const progressIntervals = new Map<string, ReturnType<typeof setInterval>>();
  let nextTriggerTimer: ReturnType<typeof setTimeout> | null = null;
  let rateLimitResumeTimer: ReturnType<typeof setTimeout> | null = null;
  let rateLimitPauseUntil = 0;
  let rateLimitScheduledUntil = 0;
  let disposed = false;

  const updateItem = (id: string, patch: Partial<UploadQueueItem>) => {
    items.value = items.value.map((item) => (item.id === id ? { ...item, ...patch } : item));
  };

  const clearProgressInterval = (itemId: string) => {
    const interval = progressIntervals.get(itemId);
    if (interval !== undefined) {
      clearInterval(interval);
      progressIntervals.delete(itemId);
    }
  };

  const scheduleTrigger = (delayMs: number) => {
    if (disposed) return;
    if (nextTriggerTimer !== null) {
      clearTimeout(nextTriggerTimer);
    }
    nextTriggerTimer = setTimeout(() => {
      nextTriggerTimer = null;
      triggerNextUploads();
    }, delayMs);
  };

  const scheduleRateLimitResume = (targetUntilMs: number) => {
    if (disposed) return;
    if (rateLimitResumeTimer !== null && targetUntilMs <= rateLimitScheduledUntil) {
      return;
    }
    if (rateLimitResumeTimer !== null) {
      clearTimeout(rateLimitResumeTimer);
    }
    rateLimitScheduledUntil = targetUntilMs;
    const delayMs = Math.max(0, targetUntilMs - now());
    rateLimitResumeTimer = setTimeout(() => {
      rateLimitResumeTimer = null;
      rateLimitScheduledUntil = 0;
      const remainingMs = rateLimitPauseUntil - now();
      if (remainingMs > 50) {
        scheduleRateLimitResume(rateLimitPauseUntil);
        return;
      }
      rateLimitPauseUntil = 0;
      items.value = items.value.map((it) =>
        it.status === 'pending' && it.rateLimitUntil !== undefined
          ? { ...it, rateLimitUntil: undefined }
          : it,
      );
      triggerNextUploads();
    }, delayMs);
  };

  const dispose = () => {
    disposed = true;
    pollingTimeouts.forEach((timeoutId) => clearTimeout(timeoutId));
    pollingTimeouts.clear();
    progressIntervals.forEach((intervalId) => clearInterval(intervalId));
    progressIntervals.clear();
    if (nextTriggerTimer !== null) {
      clearTimeout(nextTriggerTimer);
      nextTriggerTimer = null;
    }
    if (rateLimitResumeTimer !== null) {
      clearTimeout(rateLimitResumeTimer);
      rateLimitResumeTimer = null;
    }
    rateLimitPauseUntil = 0;
    rateLimitScheduledUntil = 0;
  };

  const startCeleryPolling = (queueItemId: string, docId: string, filename: string) => {
    const startTime = now();
    const MAX_POLL_MS = 180_000;

    const poll = async () => {
      if (disposed) return;
      try {
        const doc: DocumentData = await deps.getDocumentFn(docId);

        if (doc.status === 'embedded') {
          updateItem(queueItemId, {
            status: 'completed',
            progress: 100,
          });
          deps.invalidateQueries([['documents'], ['course-materials'], ['courses']]);
          deps.addToast({
            title: 'Xử lý hoàn tất',
            description: `Tài liệu "${filename}" đã được trích xuất và sẵn sàng hỏi đáp AI.`,
            variant: 'success',
          });
          pollingTimeouts.delete(docId);
          return;
        }

        if (doc.status === 'failed') {
          const isScanned = doc.processing_error_code === 'SCANNED_PDF_NOT_SUPPORTED';
          const friendlyError = isScanned
            ? 'Tài liệu dạng ảnh scan chưa được hỗ trợ. Vui lòng dùng PDF có thể chọn/copy được chữ.'
            : doc.processing_error_code || 'Bóc tách và tạo embedding thất bại.';
          updateItem(queueItemId, {
            status: 'failed',
            error: friendlyError,
          });
          deps.invalidateQueries([['documents']]);
          deps.addToast({
            title: isScanned ? 'Không hỗ trợ PDF dạng ảnh scan' : 'Bóc tách thất bại',
            description: isScanned
              ? `Tài liệu "${filename}" là PDF ảnh scan chưa có lớp chữ. Vui lòng dùng PDF có thể chọn/copy được chữ.`
              : `Tài liệu "${filename}" gặp lỗi khi trích xuất.`,
            variant: 'error',
          });
          pollingTimeouts.delete(docId);
          return;
        }

        if (now() - startTime < MAX_POLL_MS) {
          const timer = setTimeout(poll, 2500);
          pollingTimeouts.set(docId, timer);
        } else {
          updateItem(queueItemId, {
            status: 'failed',
            error: 'Quá thời gian chờ xử lý từ Celery (Timeout 3 phút).',
          });
          pollingTimeouts.delete(docId);
        }
      } catch {
        if (now() - startTime < MAX_POLL_MS) {
          const timer = setTimeout(poll, 3000);
          pollingTimeouts.set(docId, timer);
        } else {
          updateItem(queueItemId, {
            status: 'failed',
            error: 'Không thể kiểm tra trạng thái xử lý.',
          });
          pollingTimeouts.delete(docId);
        }
      }
    };

    const timer = setTimeout(poll, 1500);
    pollingTimeouts.set(docId, timer);
  };

  const triggerNextUploads = () => {
    if (disposed) return;

    const nowMs = now();
    if (nowMs < rateLimitPauseUntil) {
      scheduleRateLimitResume(rateLimitPauseUntil);
      return;
    }

    const currentList = items.value;
    const uploadingCount = currentList.filter((item) => item.status === 'uploading').length;
    const availableSlots = MAX_CONCURRENT_UPLOADS - uploadingCount;

    if (availableSlots <= 0) return;

    const pendingItems = currentList.filter((item) => item.status === 'pending');
    const toUpload = pendingItems.slice(0, availableSlots);

    toUpload.forEach((item) => {
      const controller = new AbortController();
      updateItem(item.id, {
        status: 'uploading',
        progress: 20,
        error: undefined,
        rateLimitUntil: undefined,
        abortController: controller,
      });

      const progressInterval = setInterval(() => {
        items.value = items.value.map((it) => {
          if (it.id === item.id && it.status === 'uploading' && it.progress < 85) {
            return { ...it, progress: it.progress + 15 };
          }
          return it;
        });
      }, progressTickMs);
      progressIntervals.set(item.id, progressInterval);

      deps
        .uploadFn(
          {
            file: item.file,
            title: item.title,
            course_id: item.courseId,
            document_role: item.documentRole,
          },
          { signal: controller.signal },
        )
        .then((doc) => {
          clearProgressInterval(item.id);
          updateItem(item.id, {
            status: 'processing',
            progress: 90,
            docId: doc.id,
            rateLimitRetries: 0,
            rateLimitUntil: undefined,
          });

          deps.invalidateQueries([['documents'], ['course-materials'], ['courses']]);

          if (doc.status === 'embedded') {
            updateItem(item.id, {
              status: 'completed',
              progress: 100,
            });
          } else {
            startCeleryPolling(item.id, doc.id, item.file.name);
          }
        })
        .catch((err: unknown) => {
          clearProgressInterval(item.id);
          if (controller.signal.aborted) {
            updateItem(item.id, {
              status: 'aborted',
              error: 'Đã hủy tải lên.',
              rateLimitUntil: undefined,
            });
            return;
          }

          const retryAfterMs = extractRateLimitRetryAfterMs(err);
          const currentItem = items.value.find((it) => it.id === item.id);
          const attempts = (currentItem?.rateLimitRetries ?? item.rateLimitRetries ?? 0) + 1;

          if (retryAfterMs !== null && attempts <= maxRateLimitRetries) {
            const waitMs = retryAfterMs + retryBufferMs;
            const resumeAt = Math.max(rateLimitPauseUntil, now() + waitMs);
            rateLimitPauseUntil = resumeAt;
            updateItem(item.id, {
              status: 'pending',
              progress: 0,
              error: undefined,
              abortController: undefined,
              rateLimitRetries: attempts,
              rateLimitUntil: resumeAt,
            });
            scheduleRateLimitResume(resumeAt);
            return;
          }

          const msg = err instanceof Error ? err.message : undefined;
          updateItem(item.id, {
            status: 'failed',
            error: msg || 'Tải lên thất bại. Vui lòng thử lại.',
            rateLimitUntil: undefined,
          });
        })
        .finally(() => {
          scheduleTrigger(nextUploadDelayMs);
        });
    });
  };

  const enqueueFiles = (files: File[], courseId?: string | null, documentRole?: DocumentRole) => {
    if (!files || files.length === 0) return;

    const planCode = (deps.getPlanCode() || 'free').trim().toLowerCase();
    const maxBytes = getMaxFileSizeBytesForPlan(planCode);
    const maxMb = Math.round(maxBytes / (1024 * 1024));
    let triggeredUpgradePrompt = false;

    const newItems: UploadQueueItem[] = files.map((file) => {
      const ext = file.name.slice(file.name.lastIndexOf('.')).toLowerCase();
      const isSupported = SUPPORTED_EXTENSIONS.includes(ext);
      const isTooLarge = file.size > maxBytes;

      let status: UploadQueueItem['status'] = 'pending';
      let error: string | undefined;

      if (!isSupported) {
        status = 'failed';
        error = `Định dạng '${ext}' không hỗ trợ. Cho phép: PDF, Word, Slide (.pptx), TXT, Ảnh.`;
      } else if (isTooLarge) {
        status = 'failed';
        error = `Dung lượng ${formatFileSize(file.size)} vượt quá giới hạn ${maxMb}MB của gói ${planCode.toUpperCase()}.`;
        if (planCode !== 'pro' && file.size <= PRO_MAX_FILE_SIZE_BYTES && !triggeredUpgradePrompt) {
          triggeredUpgradePrompt = true;
          deps.showUpgradePrompt({
            title: 'Tệp vượt giới hạn gói Free (20 MB)',
            message: `Tệp "${file.name}" (${formatFileSize(file.size)}) vượt quá giới hạn 20 MB của gói Free. Nâng cấp Pro để tải tệp tối đa 50 MB và 500 trang.`,
            limitType: 'file_size_mb',
            ctaLabel: 'Nâng cấp gói Pro',
          });
        }
      }

      return {
        id: `${now()}-${Math.random().toString(36).substring(2, 9)}`,
        file,
        title: file.name,
        courseId,
        documentRole,
        status,
        progress: 0,
        error,
        createdAt: now(),
      };
    });

    items.value = [...items.value, ...newItems];
    scheduleTrigger(enqueueDelayMs);
  };

  const removeItem = (id: string) => {
    const item = items.value.find((it) => it.id === id);
    if (item?.abortController) {
      item.abortController.abort();
    }
    clearProgressInterval(id);
    if (item?.docId) {
      const timer = pollingTimeouts.get(item.docId);
      if (timer) {
        clearTimeout(timer);
        pollingTimeouts.delete(item.docId);
      }
    }
    items.value = items.value.filter((it) => it.id !== id);
  };

  const cancelItem = (id: string) => {
    items.value = items.value.map((it) => {
      if (it.id === id && it.abortController) {
        it.abortController.abort();
        return { ...it, status: 'aborted', error: 'Người dùng đã hủy.', rateLimitUntil: undefined };
      }
      return it;
    });
    scheduleTrigger(nextUploadDelayMs);
  };

  const retryItem = (id: string) => {
    items.value = items.value.map((it) => {
      if (it.id === id) {
        return {
          ...it,
          status: 'pending',
          progress: 0,
          error: undefined,
          abortController: undefined,
          rateLimitRetries: 0,
          rateLimitUntil: undefined,
        };
      }
      return it;
    });
    scheduleTrigger(enqueueDelayMs);
  };

  const clearCompleted = () => {
    items.value = items.value.filter((it) => it.status !== 'completed');
  };

  const activeCount = computed(
    () =>
      items.value.filter(
        (it) => it.status === 'uploading' || it.status === 'processing' || it.status === 'pending',
      ).length,
  );

  return {
    items,
    activeCount,
    enqueueFiles,
    removeItem,
    cancelItem,
    retryItem,
    clearCompleted,
    dispose,
  };
}

export function useUploadQueue() {
  const queryClient = useQueryClient();
  const uiStore = useUIStore();

  const queue = createUploadQueue({
    uploadFn: uploadDocument,
    getDocumentFn: getDocument,
    getPlanCode: () => useAuthStore().user?.current_plan_code || 'free',
    invalidateQueries: (keys) => {
      keys.forEach((queryKey) => {
        void queryClient.invalidateQueries({ queryKey });
      });
    },
    addToast: (toast) => uiStore.addToast(toast),
    showUpgradePrompt: (payload) => uiStore.showUpgradePrompt(payload),
  });

  onUnmounted(() => {
    queue.dispose();
  });

  return {
    items: queue.items,
    activeCount: queue.activeCount,
    enqueueFiles: queue.enqueueFiles,
    removeItem: queue.removeItem,
    cancelItem: queue.cancelItem,
    retryItem: queue.retryItem,
    clearCompleted: queue.clearCompleted,
  };
}
