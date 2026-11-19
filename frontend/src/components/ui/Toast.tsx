import React from 'react';
import { CheckCircle2, AlertCircle, AlertTriangle, Info, X } from 'lucide-react';
import { useUIStore, type ToastVariant } from '../../stores/ui';

const toastIcons: Record<ToastVariant, React.ReactNode> = {
  success: <CheckCircle2 className="w-6 h-6 text-success shrink-0 mt-0.5" strokeWidth={2.2} aria-hidden="true" />,
  error: <AlertCircle className="w-6 h-6 text-error shrink-0 mt-0.5" strokeWidth={2.2} aria-hidden="true" />,
  warning: <AlertTriangle className="w-6 h-6 text-warning shrink-0 mt-0.5" strokeWidth={2.2} aria-hidden="true" />,
  info: <Info className="w-6 h-6 text-info shrink-0 mt-0.5" strokeWidth={2.2} aria-hidden="true" />,
};

export const ToastContainer: React.FC = () => {
  const toasts = useUIStore((state) => state.toasts);
  const removeToast = useUIStore((state) => state.removeToast);

  if (toasts.length === 0) return null;

  const toast = toasts[0];
  const queuedCount = toasts.length - 1;

  return (
    <div
      className="fixed bottom-4 right-4 z-70 flex flex-col gap-2.5 max-w-sm w-full pointer-events-none px-4 sm:px-0"
      aria-live="polite"
    >
      <div
        key={toast.id}
        role={toast.variant === 'error' ? 'alert' : 'status'}
        className="pointer-events-auto flex items-start justify-between gap-3 p-4 bg-surface-elevated rounded-2xl border border-border shadow-[var(--elevation-popover)] transition-all animate-in fade-in slide-in-from-bottom-2 motion-reduce:animate-none motion-reduce:transition-none"
      >
        <div className="flex items-start gap-3">
          {toastIcons[toast.variant]}
          <div>
            <div className="flex items-center gap-2 flex-wrap">
              <p className="text-sm font-semibold text-text-primary">{toast.title}</p>
              {queuedCount > 0 && (
                <span className="text-[10px] font-mono font-bold px-1.5 py-0.5 rounded-full bg-surface-container text-text-secondary">
                  +{queuedCount} chờ
                </span>
              )}
            </div>
            {toast.description && (
              <p className="text-xs text-text-muted mt-0.5 leading-relaxed">{toast.description}</p>
            )}
          </div>
        </div>
        <button
          type="button"
          onClick={() => removeToast(toast.id)}
          aria-label="Đóng thông báo"
          className="relative text-text-muted hover:text-text-primary p-1 rounded-lg hover:bg-surface-container focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-primary after:absolute after:-inset-2 sm:after:inset-0 cursor-pointer"
        >
          <X className="w-4 h-4" aria-hidden="true" />
        </button>
      </div>
    </div>
  );
};
