import React from 'react';
import { Button } from './Button';

export interface EmptyStateProps {
  icon: React.ReactNode;
  title: string;
  description: string;
  actionLabel?: string;
  onAction?: () => void;
}

export const EmptyState: React.FC<EmptyStateProps> = ({
  icon,
  title,
  description,
  actionLabel,
  onAction,
}) => {
  return (
    <div className="flex flex-col items-center justify-center text-center p-8 sm:p-12 rounded-2xl bg-white border border-[#E5E7EB] shadow-sm">
      <div className="text-[#6D28D9] mb-4 flex items-center justify-center [&>svg]:w-14 [&>svg]:h-14 [&>svg]:stroke-[2]">
        {icon}
      </div>
      <h3 className="text-base font-semibold text-[#334155] mb-1.5">{title}</h3>
      <p className="text-sm text-[#94A3B8] max-w-md mb-6 leading-relaxed">{description}</p>
      {actionLabel && onAction && (
        <Button variant="primary" onClick={onAction}>
          {actionLabel}
        </Button>
      )}
    </div>
  );
};
