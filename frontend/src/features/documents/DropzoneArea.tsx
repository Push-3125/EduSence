import React, { useState, useRef } from 'react';
import { UploadCloud } from 'lucide-react';
import { DOCUMENT_ROLE_OPTIONS, type DocumentRole } from '../../types';

interface DropzoneAreaProps {
  onFilesSelected: (files: File[]) => void;
  documentRole?: DocumentRole;
  onDocumentRoleChange?: (role: DocumentRole) => void;
  disabled?: boolean;
  className?: string;
  courseTitle?: string | null;
}

export const DropzoneArea: React.FC<DropzoneAreaProps> = ({
  onFilesSelected,
  documentRole = 'lecture',
  onDocumentRoleChange,
  disabled = false,
  className = '',
  courseTitle,
}) => {
  const [isDragging, setIsDragging] = useState(false);
  const fileInputRef = useRef<HTMLInputElement>(null);

  const selectedRoleMeta =
    DOCUMENT_ROLE_OPTIONS.find((opt) => opt.value === documentRole) ?? DOCUMENT_ROLE_OPTIONS[0];

  const handleDragOver = (e: React.DragEvent<HTMLDivElement>) => {
    e.preventDefault();
    e.stopPropagation();
    if (disabled) return;
    setIsDragging(true);
  };

  const handleDragLeave = (e: React.DragEvent<HTMLDivElement>) => {
    e.preventDefault();
    e.stopPropagation();
    setIsDragging(false);
  };

  const handleDrop = (e: React.DragEvent<HTMLDivElement>) => {
    e.preventDefault();
    e.stopPropagation();
    setIsDragging(false);
    if (disabled) return;

    if (e.dataTransfer.files && e.dataTransfer.files.length > 0) {
      const fileList = Array.from(e.dataTransfer.files);
      onFilesSelected(fileList);
    }
  };

  const handleFileInputChange = (e: React.ChangeEvent<HTMLInputElement>) => {
    if (e.target.files && e.target.files.length > 0) {
      const fileList = Array.from(e.target.files);
      onFilesSelected(fileList);
    }
    if (fileInputRef.current) {
      fileInputRef.current.value = '';
    }
  };

  const handleTriggerPicker = () => {
    if (!disabled) {
      fileInputRef.current?.click();
    }
  };

  return (
    <div
      className={`rounded-2xl border border-border bg-surface p-4 sm:p-5 space-y-4 shadow-[var(--elevation-card)] ${className}`}
    >
      {onDocumentRoleChange && (
        <div
          className="space-y-2"
          onClick={(e) => e.stopPropagation()}
        >
          <div className="flex flex-wrap items-center justify-between gap-2">
            <span className="text-xs font-semibold text-text-primary">
              Phân loại tài liệu khi tải lên
            </span>
            <span className="text-xs text-text-muted">{selectedRoleMeta.description}</span>
          </div>

          <div
            role="radiogroup"
            aria-label="Chọn loại tài liệu tải lên"
            className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-4 gap-2"
          >
            {DOCUMENT_ROLE_OPTIONS.map((option) => {
              const isSelected = documentRole === option.value;
              return (
                <button
                  key={option.value}
                  type="button"
                  role="radio"
                  aria-checked={isSelected}
                  disabled={disabled}
                  onClick={() => onDocumentRoleChange(option.value)}
                  className={`min-h-[40px] max-sm:min-h-[44px] px-3 py-2 rounded-lg border text-left text-xs font-medium transition-colors motion-reduce:transition-none focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-primary cursor-pointer ${
                    isSelected
                      ? 'bg-primary-container text-on-primary-container border-primary shadow-[inset_0_0_0_1px_var(--primary)]'
                      : 'bg-surface text-text-primary border-outline hover:bg-purple-50 dark:hover:bg-surface-elevated hover:border-primary'
                  }`}
                >
                  {option.label}
                </button>
              );
            })}
          </div>
        </div>
      )}

      <div
        role="button"
        tabIndex={disabled ? -1 : 0}
        aria-disabled={disabled}
        aria-label="Chọn hoặc kéo thả tài liệu để tải lên"
        onDragOver={handleDragOver}
        onDragLeave={handleDragLeave}
        onDrop={handleDrop}
        onClick={handleTriggerPicker}
        onKeyDown={(e) => {
          if (e.key === 'Enter' || e.key === ' ') {
            e.preventDefault();
            handleTriggerPicker();
          }
        }}
        className={`relative group rounded-2xl border-2 border-dashed transition-all duration-200 motion-reduce:transition-none cursor-pointer p-6 sm:p-7 text-center flex flex-col items-center justify-center gap-3 focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-primary ${
          isDragging
            ? 'border-primary bg-primary-container/60 scale-[1.005]'
            : 'border-outline/70 hover:border-primary bg-surface-container-low hover:bg-surface'
        } ${disabled ? 'opacity-50 pointer-events-none' : ''}`}
      >
        <input
          ref={fileInputRef}
          type="file"
          multiple
          accept=".pdf,.docx,.pptx,.txt,.png,.jpg,.jpeg,.webp"
          onChange={handleFileInputChange}
          className="hidden"
        />

        <div
          aria-hidden="true"
          className={`w-12 h-12 rounded-xl flex items-center justify-center transition-transform group-hover:scale-105 motion-reduce:transition-none motion-reduce:group-hover:scale-100 duration-200 ${
            isDragging
              ? 'bg-primary text-on-primary'
              : 'bg-primary-container text-on-primary-container border border-primary-border'
          }`}
        >
          <UploadCloud className="w-6 h-6" />
        </div>

        <div className="space-y-1 max-w-md">
          <h3 className="text-sm sm:text-base font-semibold text-text-primary">
            {isDragging
              ? 'Thả tài liệu vào đây để nạp'
              : courseTitle
                ? `Kéo thả hoặc chọn nhiều tệp cho "${courseTitle}"`
                : 'Kéo thả hoặc chọn hàng loạt tài liệu học tập'}
          </h3>
          <p className="text-xs text-text-secondary leading-relaxed">
            Hỗ trợ tải lên nhiều tệp cùng lúc. Hệ thống tự động bóc tách, phân chương và tạo chỉ mục RAG.
          </p>
        </div>

        {/* Format badges */}
        <div className="flex flex-wrap items-center justify-center gap-1.5 pt-1">
          <span className="text-[11px] font-mono font-semibold px-2.5 py-0.5 rounded-full bg-error-container text-on-error-container border border-error-border">
            PDF
          </span>
          <span className="text-[11px] font-mono font-semibold px-2.5 py-0.5 rounded-full bg-info-container text-on-info-container border border-info-border">
            Word (.docx)
          </span>
          <span className="text-[11px] font-mono font-semibold px-2.5 py-0.5 rounded-full bg-warning-container text-on-warning-container border border-warning-border">
            Slide (.pptx)
          </span>
          <span className="text-[11px] font-mono font-semibold px-2.5 py-0.5 rounded-full bg-primary-container text-on-primary-container border border-primary-border">
            Ảnh (PNG/JPG)
          </span>
          <span className="text-[11px] font-mono font-semibold px-2.5 py-0.5 rounded-full bg-surface-container text-text-secondary border border-border">
            TXT
          </span>
          <span className="text-[11px] text-text-muted font-medium ml-1">
            (Tối đa 20MB/tệp)
          </span>
        </div>
      </div>
    </div>
  );
};

export default DropzoneArea;
