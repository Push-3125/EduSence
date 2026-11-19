import React from 'react';

export interface TabItem {
  id: string;
  label: string;
  badgeCount?: number;
}

export interface TabsProps {
  items: TabItem[];
  activeId: string;
  onChange: (id: string) => void;
  ariaLabel?: string;
}

export const Tabs: React.FC<TabsProps> = ({
  items,
  activeId,
  onChange,
  ariaLabel = 'Chuyển đổi tab',
}) => {
  return (
    <div
      role="tablist"
      aria-label={ariaLabel}
      className="inline-flex flex-wrap items-center gap-1 p-1.5 rounded-2xl bg-white border border-[#E5E7EB] shadow-2xs"
    >
      {items.map((item) => {
        const isActive = item.id === activeId;
        return (
          <button
            key={item.id}
            role="tab"
            type="button"
            aria-selected={isActive}
            onClick={() => onChange(item.id)}
            className={`min-h-[36px] px-4 py-1.5 rounded-xl text-xs sm:text-sm font-bold tracking-tight transition-all duration-150 focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-[#7C3AED] cursor-pointer ${
              isActive
                ? 'bg-[#7C3AED] text-white shadow-xs'
                : 'text-[#64748B] hover:text-[#334155] hover:bg-[#F3F4F6]'
            }`}
          >
            <span>{item.label}</span>
            {item.badgeCount !== undefined && (
              <span
                className={`ml-2 px-1.5 py-0.5 rounded-md text-[11px] font-mono font-bold tabular-nums ${
                  isActive ? 'bg-[#6D28D9] text-white' : 'bg-[#EDE9FE] text-[#6D28D9]'
                }`}
              >
                {item.badgeCount}
              </span>
            )}
          </button>
        );
      })}
    </div>
  );
};
