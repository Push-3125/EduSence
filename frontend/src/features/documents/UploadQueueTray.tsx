import React, { useState } from 'react';
import {
  ChevronUp,
  ChevronDown,
  X,
  Upload,
  Loader2,
  CheckCircle2,
  AlertCircle,
  RotateCw,
  Ban,
  Layers,
} from 'lucide-react';
import {
  type UploadQueueItem,
  formatFileSize,
  getFileTypeBadge,
} from './useUploadQueue';

interface UploadQueueTrayProps {
  items: UploadQueueItem[];
  onRemove: (id: string) => void;
  onCancel: (id: string) => void;
  onRetry: (id: string) => void;
  onClearCompleted: () => void;
}

export const UploadQueueTray: React.FC<UploadQueueTrayProps> = ({
  items,
  onRemove,
  onCancel,
  onRetry,
  onClearCompleted,
}) => {
  const [isExpanded, setIsExpanded] = useState(true);

  if (!items || items.length === 0) {
    return null;
  }

  const completedCount = items.filter((it) => it.status === 'completed').length;
  const activeCount = items.filter(
    (it) => it.status === 'uploading' || it.status === 'processing' || it.status === 'pending'
  ).length;
  const failedCount = items.filter((it) => it.status === 'failed' || it.status === 'aborted').length;

  return (
    <div className="fixed bottom-5 right-5 z-50 w-88 sm:w-96 max-w-[calc(100vw-2rem)] bg-white rounded-2xl shadow-2xl border border-slate-200/90 overflow-hidden transition-all duration-300 animate-in fade-in slide-in-from-bottom-4">
      {/* Header bar */}
      <div
        className="px-4 py-3 bg-gradient-to-r from-slate-900 to-slate-800 text-white flex items-center justify-between cursor-pointer select-none"
        onClick={() => setIsExpanded(!isExpanded)}
      >
        <div className="flex items-center gap-2.5 min-w-0">
          <div className="relative">
            <Layers className="w-4 h-4 text-[#A78BFA]" />
            {activeCount > 0 && (
              <span className="absolute -top-1 -right-1 w-2 h-2 rounded-full bg-emerald-400 animate-ping" />
            )}
          </div>
          <div className="min-w-0">
            <h4 className="text-xs font-bold truncate">
              {activeCount > 0
                ? `Đang xử lý ${activeCount} tệp (${completedCount}/${items.length})`
                : `Hoàn tất tải lên (${completedCount}/${items.length})`}
            </h4>
          </div>
        </div>

        <div className="flex items-center gap-1.5 shrink-0" onClick={(e) => e.stopPropagation()}>
          {completedCount > 0 && (
            <button
              type="button"
              onClick={onClearCompleted}
              className="text-[10px] font-semibold text-slate-300 hover:text-white px-2 py-0.5 rounded hover:bg-slate-700/60 transition-colors cursor-pointer"
              title="Xóa các tệp đã hoàn tất"
            >
              Dọn dẹp
            </button>
          )}

          <button
            type="button"
            onClick={() => setIsExpanded(!isExpanded)}
            className="p-1 text-slate-300 hover:text-white rounded hover:bg-slate-700/60 transition-colors cursor-pointer"
            aria-label={isExpanded ? 'Thu nhỏ' : 'Mở rộng'}
          >
            {isExpanded ? <ChevronDown className="w-4 h-4" /> : <ChevronUp className="w-4 h-4" />}
          </button>
        </div>
      </div>

      {/* Expanded items list */}
      {isExpanded && (
        <div className="max-h-72 overflow-y-auto divide-y divide-slate-100 p-2 space-y-1 bg-white">
          {items.map((item) => {
            const badge = getFileTypeBadge(item.file.name);

            return (
              <div
                key={item.id}
                className="p-2.5 rounded-xl hover:bg-slate-50 transition-colors space-y-1.5"
              >
                <div className="flex items-start justify-between gap-2">
                  <div className="flex items-center gap-2 min-w-0 flex-1">
                    <span
                      className={`text-[9px] font-mono font-bold px-1.5 py-0.5 rounded border shrink-0 ${badge.color}`}
                    >
                      {badge.label}
                    </span>
                    <span
                      className="text-xs font-semibold text-slate-800 truncate"
                      title={item.file.name}
                    >
                      {item.file.name}
                    </span>
                  </div>

                  {/* Actions according to status */}
                  <div className="flex items-center gap-1 shrink-0">
                    {item.status === 'pending' && (
                      <button
                        type="button"
                        onClick={() => onRemove(item.id)}
                        className="p-1 text-slate-400 hover:text-rose-600 rounded transition-colors cursor-pointer"
                        title="Xóa khỏi hàng đợi"
                      >
                        <X className="w-3.5 h-3.5" />
                      </button>
                    )}

                    {item.status === 'uploading' && (
                      <button
                        type="button"
                        onClick={() => onCancel(item.id)}
                        className="p-1 text-amber-600 hover:text-rose-600 rounded transition-colors cursor-pointer text-[10px] font-bold flex items-center gap-0.5"
                        title="Hủy tải lên"
                      >
                        <Ban className="w-3 h-3" />
                        <span>Hủy</span>
                      </button>
                    )}

                    {(item.status === 'failed' || item.status === 'aborted') && (
                      <div className="flex items-center gap-0.5">
                        <button
                          type="button"
                          onClick={() => onRetry(item.id)}
                          className="p-1 text-[#6D28D9] hover:bg-purple-50 rounded transition-colors cursor-pointer"
                          title="Thử lại"
                        >
                          <RotateCw className="w-3.5 h-3.5" />
                        </button>
                        <button
                          type="button"
                          onClick={() => onRemove(item.id)}
                          className="p-1 text-slate-400 hover:text-rose-600 rounded transition-colors cursor-pointer"
                          title="Bỏ qua"
                        >
                          <X className="w-3.5 h-3.5" />
                        </button>
                      </div>
                    )}

                    {item.status === 'completed' && (
                      <button
                        type="button"
                        onClick={() => onRemove(item.id)}
                        className="p-1 text-slate-300 hover:text-slate-600 rounded transition-colors cursor-pointer"
                        title="Đóng"
                      >
                        <X className="w-3 h-3" />
                      </button>
                    )}
                  </div>
                </div>

                {/* Status indicator and progress bar */}
                <div className="space-y-1">
                  <div className="flex items-center justify-between text-[11px] text-slate-500">
                    <span className="font-mono text-[10px]">
                      {formatFileSize(item.file.size)}
                    </span>

                    <span className="font-medium flex items-center gap-1">
                      {item.status === 'pending' && (
                        <span className="text-slate-400">Đang chờ lượt...</span>
                      )}

                      {item.status === 'uploading' && (
                        <span className="text-[#6D28D9] font-bold flex items-center gap-1">
                          <Loader2 className="w-3 h-3 animate-spin text-[#7C3AED]" />
                          Đang tải lên ({item.progress}%)
                        </span>
                      )}

                      {item.status === 'processing' && (
                        <span className="text-indigo-600 font-bold flex items-center gap-1 animate-pulse">
                          <Loader2 className="w-3 h-3 animate-spin text-indigo-600" />
                          Đang bóc tách & embedding...
                        </span>
                      )}

                      {item.status === 'completed' && (
                        <span className="text-emerald-600 font-bold flex items-center gap-1">
                          <CheckCircle2 className="w-3 h-3 text-emerald-600" />
                          Đã nhúng RAG thành công
                        </span>
                      )}

                      {item.status === 'failed' && (
                        <span className="text-rose-600 font-bold flex items-center gap-1">
                          <AlertCircle className="w-3 h-3 text-rose-600" />
                          Lỗi xử lý
                        </span>
                      )}

                      {item.status === 'aborted' && (
                        <span className="text-slate-500 font-medium">Đã hủy</span>
                      )}
                    </span>
                  </div>

                  {/* Progress bar */}
                  {item.status === 'uploading' && (
                    <div className="w-full bg-slate-100 rounded-full h-1.5 overflow-hidden">
                      <div
                        className="bg-[#7C3AED] h-full rounded-full transition-all duration-300"
                        style={{ width: `${item.progress}%` }}
                      />
                    </div>
                  )}

                  {item.status === 'processing' && (
                    <div className="w-full bg-indigo-50 rounded-full h-1.5 overflow-hidden">
                      <div className="bg-gradient-to-r from-indigo-500 via-[#7C3AED] to-purple-500 h-full rounded-full w-full animate-pulse" />
                    </div>
                  )}

                  {/* Error description if failed */}
                  {item.error && (
                    <p className="text-[10px] text-rose-600 font-medium leading-tight pt-0.5 truncate">
                      {item.error}
                    </p>
                  )}
                </div>
              </div>
            );
          })}
        </div>
      )}
    </div>
  );
};

export default UploadQueueTray;
