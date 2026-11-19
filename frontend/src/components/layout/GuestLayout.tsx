import React from 'react';
import { Link, Outlet } from 'react-router-dom';
import { Star } from 'lucide-react';
import { MockBanner } from '../MockBanner';
import { ToastContainer } from '../ui/Toast';

export const GuestLayout: React.FC = () => {
  return (
    <div className="min-h-screen bg-[#F3F4F6] studio-grid-bg flex flex-col font-sans text-[#334155]">
      <MockBanner />

      <header className="w-full max-w-7xl mx-auto px-4 sm:px-6 lg:px-8 pt-5 pb-2 flex items-center justify-between">
        <Link to="/" className="flex items-center gap-3 shrink-0 group">
          <div className="w-9 h-9 rounded-xl bg-gradient-to-br from-[#7C3AED] to-[#6D28D9] text-white flex items-center justify-center font-bold shadow-sm group-hover:scale-105 transition-transform">
            <Star className="w-4.5 h-4.5 fill-white text-white" />
          </div>
          <div>
            <span className="text-lg font-extrabold text-[#334155] tracking-tight block leading-tight">
              EduSense
            </span>
            <span className="text-[9.5px] font-mono font-bold text-[#7C3AED] tracking-widest block uppercase leading-none mt-0.5">
              STUDY BUDDY
            </span>
          </div>
        </Link>
        <Link
          to="/"
          className="text-xs font-bold text-[#64748B] hover:text-[#7C3AED] transition-colors"
        >
          Trang giới thiệu
        </Link>
      </header>

      <main className="flex-1 flex items-center justify-center p-4 sm:p-6 my-auto">
        <div className="w-full max-w-[480px]">
          <Outlet />
        </div>
      </main>

      <footer className="py-4 text-center text-xs text-[#64748B] font-medium">
        EduSense &copy; {new Date().getFullYear()} — Nền tảng tự học trực tuyến thông minh dành cho mọi người muốn học
      </footer>

      <ToastContainer />
    </div>
  );
};
