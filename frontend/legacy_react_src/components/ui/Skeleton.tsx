import React from 'react';

export interface SkeletonProps extends React.HTMLAttributes<HTMLDivElement> {
  className?: string;
}

export const Skeleton: React.FC<SkeletonProps> = ({ className = 'h-24 w-full', ...props }) => {
  return (
    <div
      aria-busy="true"
      aria-live="polite"
      className={`animate-pulse rounded-2xl bg-[#E5E7EB] ${className}`}
      {...props}
    />
  );
};
