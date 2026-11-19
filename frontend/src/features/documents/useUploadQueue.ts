import { useState, useRef, useCallback, useEffect } from 'react';
import { useQueryClient } from '@tanstack/react-query';
import { uploadDocument, getDocument } from '../../api/documents';
import { useUIStore } from '../../stores/ui';
import type { DocumentData, DocumentRole } from '../../types';

export const MAX_FILE_SIZE_BYTES = 20 * 1024 * 1024; // 20 MB
export const MAX_CONCURRENT_UPLOADS = 2;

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
  progress: number; // 0 to 100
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
  const [items, setItems] = useState<UploadQueueItem[]>([]);
  const itemsRef = useRef<UploadQueueItem[]>([]);
  itemsRef.current = items;

  const queryClient = useQueryClient();
  const addToast = useUIStore((state) => state.addToast);

  // Active polling intervals mapped by docId
  const pollingTimeoutsRef = useRef<Map<string, ReturnType<typeof setTimeout>>>(new Map());

  // Clean up polling intervals on unmount
  useEffect(() => {
    return () => {
      pollingTimeoutsRef.current.forEach((timeoutId) => clearTimeout(timeoutId));
      pollingTimeoutsRef.current.clear();
    };
  }, []);

  const updateItem = useCallback((id: string, patch: Partial<UploadQueueItem>) => {
    setItems((prev) =>
      prev.map((item) => (item.id === id ? { ...item, ...patch } : item))
    );
  }, []);

  // Poll Celery document embedding status until 'embedded' or 'failed'
  const startCeleryPolling = useCallback(
    (queueItemId: string, docId: string, filename: string) => {
      const startTime = Date.now();
      const MAX_POLL_MS = 180_000; // 3 minutes timeout

      const poll = async () => {
        try {
          const doc: DocumentData = await getDocument(docId);

          if (doc.status === 'embedded') {
            updateItem(queueItemId, {
              status: 'completed',
              progress: 100,
            });
            queryClient.invalidateQueries({ queryKey: ['documents'] });
            queryClient.invalidateQueries({ queryKey: ['course-materials'] });
            queryClient.invalidateQueries({ queryKey: ['courses'] });
            addToast({
              title: 'Xử lý hoàn tất',
              description: `Tài liệu "${filename}" đã được trích xuất và sẵn sàng hỏi đáp AI.`,
              variant: 'success',
            });
            pollingTimeoutsRef.current.delete(docId);
            return;
          }

          if (doc.status === 'failed') {
            updateItem(queueItemId, {
              status: 'failed',
              error: doc.processing_error_code || 'Bóc tách và tạo embedding thất bại.',
            });
            queryClient.invalidateQueries({ queryKey: ['documents'] });
            addToast({
              title: 'Bóc tách thất bại',
              description: `Tài liệu "${filename}" gặp lỗi khi trích xuất.`,
              variant: 'error',
            });
            pollingTimeoutsRef.current.delete(docId);
            return;
          }

          // Continue polling if still processing and within timeout limit
          if (Date.now() - startTime < MAX_POLL_MS) {
            const timer = setTimeout(poll, 2500);
            pollingTimeoutsRef.current.set(docId, timer);
          } else {
            updateItem(queueItemId, {
              status: 'failed',
              error: 'Quá thời gian chờ xử lý từ Celery (Timeout 3 phút).',
            });
            pollingTimeoutsRef.current.delete(docId);
          }
        } catch (err) {
          // If transient error, retry a few times
          if (Date.now() - startTime < MAX_POLL_MS) {
            const timer = setTimeout(poll, 3000);
            pollingTimeoutsRef.current.set(docId, timer);
          } else {
            updateItem(queueItemId, {
              status: 'failed',
              error: 'Không thể kiểm tra trạng thái xử lý.',
            });
            pollingTimeoutsRef.current.delete(docId);
          }
        }
      };

      // Start initial poll after 1.5s
      const timer = setTimeout(poll, 1500);
      pollingTimeoutsRef.current.set(docId, timer);
    },
    [addToast, queryClient, updateItem]
  );

  // Trigger next pending uploads respecting MAX_CONCURRENT_UPLOADS
  const triggerNextUploads = useCallback(() => {
    const currentList = itemsRef.current;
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

      // Simulate smooth progress ramp while waiting for API
      const progressInterval = setInterval(() => {
        setItems((prev) =>
          prev.map((it) => {
            if (it.id === item.id && it.status === 'uploading' && it.progress < 85) {
              return { ...it, progress: it.progress + 15 };
            }
            return it;
          })
        );
      }, 400);

      uploadDocument(
        {
          file: item.file,
          title: item.title,
          course_id: item.courseId,
          document_role: item.documentRole,
        },
        { signal: controller.signal }
      )
        .then((doc) => {
          clearInterval(progressInterval);
          updateItem(item.id, {
            status: 'processing',
            progress: 90,
            docId: doc.id,
          });

          // Invalidate list so newly uploaded doc appears in pending/processing state
          queryClient.invalidateQueries({ queryKey: ['documents'] });
          queryClient.invalidateQueries({ queryKey: ['course-materials'] });
          queryClient.invalidateQueries({ queryKey: ['courses'] });

          if (doc.status === 'embedded') {
            updateItem(item.id, {
              status: 'completed',
              progress: 100,
            });
          } else {
            startCeleryPolling(item.id, doc.id, item.file.name);
          }
        })
        .catch((err: any) => {
          clearInterval(progressInterval);
          if (controller.signal.aborted) {
            updateItem(item.id, {
              status: 'aborted',
              error: 'Đã hủy tải lên.',
            });
          } else {
            updateItem(item.id, {
              status: 'failed',
              error: err?.message || 'Tải lên thất bại. Vui lòng thử lại.',
            });
          }
        })
        .finally(() => {
          // Immediately try to start next queued item
          setTimeout(triggerNextUploads, 100);
        });
    });
  }, [queryClient, startCeleryPolling, updateItem]);

  // Enqueue multiple files
  const enqueueFiles = useCallback(
    (files: File[], courseId?: string | null, documentRole?: DocumentRole) => {
      if (!files || files.length === 0) return;

      const newItems: UploadQueueItem[] = files.map((file) => {
        const ext = file.name.slice(file.name.lastIndexOf('.')).toLowerCase();
        const isSupported = SUPPORTED_EXTENSIONS.includes(ext);
        const isTooLarge = file.size > MAX_FILE_SIZE_BYTES;

        let status: UploadQueueItem['status'] = 'pending';
        let error: string | undefined = undefined;

        if (!isSupported) {
          status = 'failed';
          error = `Định dạng '${ext}' không hỗ trợ. Cho phép: PDF, Word, Slide (.pptx), TXT, Ảnh.`;
        } else if (isTooLarge) {
          status = 'failed';
          error = `Dung lượng ${formatFileSize(file.size)} vượt quá giới hạn 20MB.`;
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

      setItems((prev) => [...prev, ...newItems]);
      // Trigger execution on next tick
      setTimeout(triggerNextUploads, 50);
    },
    [triggerNextUploads]
  );

  const removeItem = useCallback((id: string) => {
    setItems((prev) => {
      const item = prev.find((it) => it.id === id);
      if (item?.abortController) {
        item.abortController.abort();
      }
      if (item?.docId) {
        const timer = pollingTimeoutsRef.current.get(item.docId);
        if (timer) {
          clearTimeout(timer);
          pollingTimeoutsRef.current.delete(item.docId);
        }
      }
      return prev.filter((it) => it.id !== id);
    });
  }, []);

  const cancelItem = useCallback(
    (id: string) => {
      setItems((prev) =>
        prev.map((it) => {
          if (it.id === id && it.abortController) {
            it.abortController.abort();
            return { ...it, status: 'aborted', error: 'Người dùng đã hủy.' };
          }
          return it;
        })
      );
      setTimeout(triggerNextUploads, 100);
    },
    [triggerNextUploads]
  );

  const retryItem = useCallback(
    (id: string) => {
      setItems((prev) =>
        prev.map((it) => {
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
        })
      );
      setTimeout(triggerNextUploads, 50);
    },
    [triggerNextUploads]
  );

  const clearCompleted = useCallback(() => {
    setItems((prev) => prev.filter((it) => it.status !== 'completed'));
  }, []);

  const activeCount = items.filter(
    (it) => it.status === 'uploading' || it.status === 'processing' || it.status === 'pending'
  ).length;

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
