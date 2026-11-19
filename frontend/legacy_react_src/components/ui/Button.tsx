import React from 'react';
import { Loader2 } from 'lucide-react';

export type ButtonVariant = 'primary' | 'secondary' | 'outline' | 'ghost' | 'danger';
export type ButtonSize = 'sm' | 'md' | 'lg';

export interface ButtonProps extends React.ButtonHTMLAttributes<HTMLButtonElement> {
  variant?: ButtonVariant;
  size?: ButtonSize;
  isLoading?: boolean;
  leftIcon?: React.ReactNode;
  rightIcon?: React.ReactNode;
}

const variantClasses: Record<ButtonVariant, string> = {
  primary:
    'bg-[#7C3AED] text-white hover:bg-[#6D28D9] border border-[#6D28D9]/20 shadow-sm hover:shadow-[#7C3AED]/20',
  secondary:
    'bg-[#EDE9FE] text-[#6D28D9] hover:bg-[#DDD6FE] border border-[#DDD6FE]/80',
  outline:
    'bg-white text-[#334155] border border-[#E5E7EB] hover:bg-[#F8FAFC] hover:border-[#7C3AED]/40 hover:text-[#6D28D9] shadow-2xs',
  ghost:
    'bg-transparent text-[#334155] hover:bg-[#EDE9FE]/50 hover:text-[#6D28D9] border border-transparent',
  danger:
    'bg-[#EF4444] text-white hover:bg-[#DC2626] border border-transparent shadow-sm',
};

const sizeClasses: Record<ButtonSize, string> = {
  sm: 'min-h-[36px] px-3.5 py-1.5 text-xs rounded-xl gap-1.5',
  md: 'min-h-[42px] px-4.5 py-2 text-sm rounded-xl gap-2',
  lg: 'min-h-[48px] px-5.5 py-2.5 text-sm sm:text-base rounded-2xl gap-2.5',
};

export const Button = React.forwardRef<HTMLButtonElement, ButtonProps>(
  (
    {
      variant = 'primary',
      size = 'md',
      isLoading = false,
      leftIcon,
      rightIcon,
      children,
      className = '',
      disabled,
      type = 'button',
      ...props
    },
    ref
  ) => {
    return (
      <button
        ref={ref}
        type={type}
        disabled={disabled || isLoading}
        className={`inline-flex items-center justify-center font-semibold tracking-tight transition-all duration-150 active:scale-[0.985] focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-[#7C3AED] focus-visible:ring-offset-2 disabled:opacity-50 disabled:pointer-events-none cursor-pointer ${variantClasses[variant]} ${sizeClasses[size]} ${className}`}
        {...props}
      >
        {isLoading ? (
          <Loader2 className="w-4 h-4 animate-spin shrink-0" strokeWidth={2.2} aria-hidden="true" />
        ) : (
          leftIcon && <span className="shrink-0 flex items-center [&>svg]:w-4 [&>svg]:h-4 [&>svg]:stroke-[2.2]">{leftIcon}</span>
        )}
        {children && <span>{children}</span>}
        {!isLoading && rightIcon && <span className="shrink-0 flex items-center [&>svg]:w-4 [&>svg]:h-4 [&>svg]:stroke-[2.2]">{rightIcon}</span>}
      </button>
    );
  }
);

Button.displayName = 'Button';
