import { computed, onUnmounted, ref } from 'vue';
import { useQueryClient } from '@tanstack/vue-query';
import { uploadDocument, getDocument } from '../../api/documents';
import { useAuthStore } from '../../stores/auth';
import { useUIStore } from '../../stores/ui';
import type { DocumentData, DocumentRole } from '../../types';

export const MAX_FILE_SIZE_BYTES = 20 * 1024 * 1024; // 20 MB (Free default)
export const PRO_MAX_FILE_SIZE_BYTES = 50 * 1024 * 1024; // 50 MB (Pro cap)
export const MAX_CONCURRENT_UPLOADS = 2;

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
  createdAt: number;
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

export function useUploadQueue() {
  const items = ref<UploadQueueItem[]>([]);
  const queryClient = useQueryClient();
  const uiStore = useUIStore();

  const pollingTimeouts = new Map<string, ReturnType<typeof setTimeout>>();

  onUnmounted(() => {
    pollingTimeouts.forEach((timeoutId) => clearTimeout(timeoutId));
    pollingTimeouts.clear();
  });

  const updateItem = (id: string, patch: Partial<UploadQueueItem>) => {
    items.value = items.value.map((item) => (item.id === id ? { ...item, ...patch } : item));
  };

  const startCeleryPolling = (queueItemId: string, docId: string, filename: string) => {
    const startTime = Date.now();
    const MAX_POLL_MS = 180_000;

    const poll = async () => {
      try {
        const doc: DocumentData = await getDocument(docId);

        if (doc.status === 'embedded') {
          updateItem(queueItemId, {
            status: 'completed',
            progress: 100,
          });
          void queryClient.invalidateQueries({ queryKey: ['documents'] });
          void queryClient.invalidateQueries({ queryKey: ['course-materials'] });
          void queryClient.invalidateQueries({ queryKey: ['courses'] });
          uiStore.addToast({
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
          void queryClient.invalidateQueries({ queryKey: ['documents'] });
          uiStore.addToast({
            title: isScanned ? 'Không hỗ trợ PDF dạng ảnh scan' : 'Bóc tách thất bại',
            description: isScanned
              ? `Tài liệu "${filename}" là PDF ảnh scan chưa có lớp chữ. Vui lòng dùng PDF có thể chọn/copy được chữ.`
              : `Tài liệu "${filename}" gặp lỗi khi trích xuất.`,
            variant: 'error',
          });
          pollingTimeouts.delete(docId);
          return;
        }

        if (Date.now() - startTime < MAX_POLL_MS) {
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
        if (Date.now() - startTime < MAX_POLL_MS) {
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
        abortController: controller,
      });

      const progressInterval = setInterval(() => {
        items.value = items.value.map((it) => {
          if (it.id === item.id && it.status === 'uploading' && it.progress < 85) {
            return { ...it, progress: it.progress + 15 };
          }
          return it;
        });
      }, 400);

      uploadDocument(
        {
          file: item.file,
          title: item.title,
          course_id: item.courseId,
          document_role: item.documentRole,
        },
        { signal: controller.signal },
      )
        .then((doc) => {
          clearInterval(progressInterval);
          updateItem(item.id, {
            status: 'processing',
            progress: 90,
            docId: doc.id,
          });

          void queryClient.invalidateQueries({ queryKey: ['documents'] });
          void queryClient.invalidateQueries({ queryKey: ['course-materials'] });
          void queryClient.invalidateQueries({ queryKey: ['courses'] });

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
          clearInterval(progressInterval);
          if (controller.signal.aborted) {
            updateItem(item.id, {
              status: 'aborted',
              error: 'Đã hủy tải lên.',
            });
          } else {
            const msg = err instanceof Error ? err.message : undefined;
            updateItem(item.id, {
              status: 'failed',
              error: msg || 'Tải lên thất bại. Vui lòng thử lại.',
            });
          }
        })
        .finally(() => {
          setTimeout(triggerNextUploads, 100);
        });
    });
  };

  const enqueueFiles = (files: File[], courseId?: string | null, documentRole?: DocumentRole) => {
    if (!files || files.length === 0) return;

    const authStore = useAuthStore();
    const planCode = (authStore.user?.current_plan_code || 'free').trim().toLowerCase();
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
          uiStore.showUpgradePrompt({
            title: 'Tệp vượt giới hạn gói Free (20 MB)',
            message: `Tệp "${file.name}" (${formatFileSize(file.size)}) vượt quá giới hạn 20 MB của gói Free. Nâng cấp Pro để tải tệp tối đa 50 MB và 500 trang.`,
            limitType: 'file_size_mb',
            ctaLabel: 'Nâng cấp gói Pro',
          });
        }
      }

      return {
        id: `${Date.now()}-${Math.random().toString(36).substring(2, 9)}`,
        file,
        title: file.name,
        courseId,
        documentRole,
        status,
        progress: 0,
        error,
        createdAt: Date.now(),
      };
    });

    items.value = [...items.value, ...newItems];
    setTimeout(triggerNextUploads, 50);
  };

  const removeItem = (id: string) => {
    const item = items.value.find((it) => it.id === id);
    if (item?.abortController) {
      item.abortController.abort();
    }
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
        return { ...it, status: 'aborted', error: 'Người dùng đã hủy.' };
      }
      return it;
    });
    setTimeout(triggerNextUploads, 100);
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
        };
      }
      return it;
    });
    setTimeout(triggerNextUploads, 50);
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
  };
}
