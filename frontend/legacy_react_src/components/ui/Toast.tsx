import React from 'react';
import { CheckCircle2, AlertCircle, AlertTriangle, Info, X } from 'lucide-react';
import { useUIStore, type ToastVariant } from '../../stores/ui';

const toastIcons: Record<ToastVariant, React.ReactNode> = {
  success: <CheckCircle2 className="w-6 h-6 text-emerald-700 shrink-0 mt-0.5" strokeWidth={2.2} />,
  error: <AlertCircle className="w-6 h-6 text-red-600 shrink-0 mt-0.5" strokeWidth={2.2} />,
  warning: <AlertTriangle className="w-6 h-6 text-amber-600 shrink-0 mt-0.5" strokeWidth={2.2} />,
  info: <Info className="w-6 h-6 text-[#6D28D9] shrink-0 mt-0.5" strokeWidth={2.2} />,
};

const toastBorderClasses: Record<ToastVariant, string> = {
  success: 'border-l-4 border-l-emerald-500',
  error: 'border-l-4 border-l-red-500',
  warning: 'border-l-4 border-l-amber-500',
  info: 'border-l-4 border-l-[#7C3AED]',
};

export const ToastContainer: React.FC = () => {
  const toasts = useUIStore((state) => state.toasts);
  const removeToast = useUIStore((state) => state.removeToast);

  if (toasts.length === 0) return null;

  return (
    <div
      className="fixed bottom-4 right-4 z-50 flex flex-col gap-2.5 max-w-sm w-full pointer-events-none px-4 sm:px-0"
      aria-live="polite"
    >
      {toasts.map((toast) => (
        <div
          key={toast.id}
          role={toast.variant === 'error' ? 'alert' : 'status'}
          className={`pointer-events-auto flex items-start justify-between gap-3 p-4 bg-white rounded-2xl border border-[#E5E7EB] shadow-lg ${toastBorderClasses[toast.variant]} transition-all animate-in fade-in slide-in-from-bottom-2`}
        >
          <div className="flex items-start gap-3">
            {toastIcons[toast.variant]}
            <div>
              <p className="text-sm font-semibold text-[#334155]">{toast.title}</p>
              {toast.description && (
                <p className="text-xs text-[#94A3B8] mt-0.5 leading-relaxed">{toast.description}</p>
              )}
            </div>
          </div>
          <button
            type="button"
            onClick={() => removeToast(toast.id)}
            aria-label="Đóng thông báo"
            className="text-[#94A3B8] hover:text-[#334155] p-1 rounded-lg hover:bg-[#F3F4F6] cursor-pointer"
          >
            <X className="w-4 h-4" />
          </button>
        </div>
      ))}
    </div>
  );
};
