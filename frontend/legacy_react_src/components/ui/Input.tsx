import React, { useId } from 'react';

export interface InputProps extends React.InputHTMLAttributes<HTMLInputElement> {
  label?: string;
  error?: string;
  helperText?: string;
  leftIcon?: React.ReactNode;
}

export const Input = React.forwardRef<HTMLInputElement, InputProps>(
  ({ label, error, helperText, leftIcon, className = '', id, ...props }, ref) => {
    const generatedId = useId();
    const inputId = id ?? generatedId;

    return (
      <div className="w-full space-y-1.5">
        {label && (
          <label htmlFor={inputId} className="block text-sm font-medium text-[#334155]">
            {label}
          </label>
        )}
        <div className="relative">
          {leftIcon && (
            <span className="absolute inset-y-0 left-0 pl-3.5 flex items-center text-[#64748B] pointer-events-none [&>svg]:w-4.5 [&>svg]:h-4.5 [&>svg]:stroke-[2.2]">
              {leftIcon}
            </span>
          )}
          <input
            ref={ref}
            id={inputId}
            aria-invalid={Boolean(error)}
            aria-describedby={error ? `${inputId}-error` : undefined}
            className={`w-full min-h-[42px] rounded-xl bg-white border px-3.5 py-2 text-sm text-[#334155] placeholder:text-[#94A3B8] transition-colors focus:outline-none focus:ring-2 focus:ring-[#7C3AED] focus:border-[#7C3AED] disabled:bg-[#F3F4F6] disabled:cursor-not-allowed ${
              leftIcon ? 'pl-10' : ''
            } ${error ? 'border-[#EF4444]' : 'border-[#E5E7EB]'} ${className}`}
            {...props}
          />
        </div>
        {error ? (
          <p id={`${inputId}-error`} className="text-xs font-medium text-[#EF4444]" role="alert">
            {error}
          </p>
        ) : (
          helperText && <p className="text-xs text-[#94A3B8]">{helperText}</p>
        )}
      </div>
    );
  }
);

Input.displayName = 'Input';
