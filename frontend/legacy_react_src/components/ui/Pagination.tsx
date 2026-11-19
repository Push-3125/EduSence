import React from 'react';
import { ChevronLeft, ChevronRight } from 'lucide-react';
import { Button } from './Button';

export interface PaginationProps {
  currentPage: number;
  totalPages: number;
  onPageChange: (page: number) => void;
  pageSize?: number;
  totalCount?: number;
}

export const Pagination: React.FC<PaginationProps> = ({
  currentPage,
  totalPages,
  onPageChange,
  pageSize,
  totalCount,
}) => {
  if (totalPages <= 1 && !totalCount) return null;

  return (
    <div className="flex flex-col sm:flex-row items-center justify-between gap-4 py-3">
      {totalCount !== undefined && pageSize !== undefined && (
        <p className="text-xs text-[#94A3B8]">
          Hiển thị{' '}
          <span className="font-medium text-[#334155]">
            {Math.min((currentPage - 1) * pageSize + 1, totalCount)}
          </span>{' '}
          -{' '}
          <span className="font-medium text-[#334155]">
            {Math.min(currentPage * pageSize, totalCount)}
          </span>{' '}
          trong tổng số <span className="font-medium text-[#334155]">{totalCount}</span> mục
        </p>
      )}

      <div className="flex items-center gap-1.5 ml-auto">
        <Button
          variant="outline"
          size="sm"
          onClick={() => onPageChange(currentPage - 1)}
          disabled={currentPage <= 1}
          aria-label="Trang trước"
          leftIcon={<ChevronLeft className="w-4 h-4" />}
        >
          Trước
        </Button>

        <span className="px-3 py-1 text-xs font-medium text-[#334155] bg-white rounded-xl border border-[#E5E7EB]">
          {currentPage} / {Math.max(totalPages, 1)}
        </span>

        <Button
          variant="outline"
          size="sm"
          onClick={() => onPageChange(currentPage + 1)}
          disabled={currentPage >= totalPages}
          aria-label="Trang tiếp"
          rightIcon={<ChevronRight className="w-4 h-4" />}
        >
          Sau
        </Button>
      </div>
    </div>
  );
};
